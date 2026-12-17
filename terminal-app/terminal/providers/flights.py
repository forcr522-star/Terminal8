"""GOD EYES: SEMUA pesawat (sipil + militer) di area peta yang sedang dilihat — jaringan ADS-B terbuka (gratis, tanpa key).

Sumber utama: adsb.fi opendata  /api/v2/lat/{lat}/lon/{lon}/dist/{nm}  (radius maks. 250 NM, batas 1 permintaan/dtk/IP).
Cadangan   : airplanes.live     /v2/point/{lat}/{lon}/{nm}            (gratis non-komersial, batas yang sama).
(adsb.lol TIDAK dipakai di sini: kuota 500/hari-nya sudah dipakai layer pesawat militer.)

- Pusat & radius dibulatkan (grid menurut radius, tangga radius tetap) -> semua pengguna yang melihat area yang sama
  berbagi satu hasil; geser peta sedikit tidak memicu permintaan baru.
- Pembatas global: paling sering satu permintaan per MIN_GAP detik ke sumber. Bila antrean penuh / sumber gagal,
  hasil terakhir untuk area itu dikembalikan (ditandai stale) — tidak pernah menembak sumber lebih cepat dari batasnya.
- Posisi = posisi terakhir yang DILAPORKAN pesawat (umurnya dikirim), tanpa perkiraan / ekstrapolasi.
"""
import asyncio
import math
import time

from ..http import get_json
from .. import health
from .airtraffic import role_of

SOURCES = (
    ("adsb.fi", "https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{r}"),
    ("airplanes.live", "https://api.airplanes.live/v2/point/{lat}/{lon}/{r}"),
)
for _n, _u in SOURCES:
    health.mark_optional(_u.split("/")[2])

STEPS = (10, 25, 50, 100, 175, 250)   # tangga radius (NM)
FRESH = 5.0                           # detik: hasil satu area dipakai bersama selama ini
STALE = 90.0                          # detik: umur maksimum hasil lama yang masih boleh ditampilkan bila sumber sibuk/gagal
MIN_GAP = 1.15                        # detik antar-permintaan ke sumber (batas 1/dtk + cadangan)
MAX_WAIT = 2.5                        # detik maksimum menunggu giliran sebelum memakai hasil lama
MAX_SEEN = 60.0                       # posisi lebih tua dari ini dibuang
MAX_KEYS = 64

_cache = {}                           # key -> (ts_ambil, hasil)
_inflight = {}                        # key -> asyncio.Task
_gate = {"next": 0.0, "loop": None, "lock": None}
_stats = {"calls": 0, "fail": 0, "stale": 0, "src": None, "err": None}


def quantize(lat, lon, r):
    """(lat, lon, radius) yang dibulatkan: radius naik ke tangga berikutnya, pusat ke grid ±(radius/4)."""
    lat = max(-85.0, min(85.0, float(lat)))
    lon = ((float(lon) + 180.0) % 360.0) - 180.0
    r = max(1.0, float(r))
    step = next((s for s in STEPS if s >= r), STEPS[-1])
    g = max(0.05, step / 60.0 / 4.0)          # 1° lintang = 60 NM; grid = seperempat radius
    q = lambda v: round(round(v / g) * g, 3)
    qlon = q(lon)
    if qlon >= 180.0:
        qlon -= 360.0
    return q(lat), qlon, step


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _alt(v):
    if v == "ground":
        return 0
    f = _num(v)
    return None if f is None else int(f)


def compact(j):
    """Respons readsb/adsbx (adsb.fi: 'aircraft', airplanes.live: 'ac') -> baris ringkas.
    [hex, lat, lon, alt_ft(0=darat), gs_kt, arah°, callsign, tipe, registrasi, militer(0/1), squawk, umur_dtk, deskripsi, operator, kategori,
     peran militer (BOMBER/ISR/TANKER/... sama dengan layer AIRPLANE; None untuk sipil)]"""
    rows = []
    for a in (j.get("aircraft") or j.get("ac") or []):
        lat, lon = _num(a.get("lat")), _num(a.get("lon"))
        if lat is None or lon is None:
            continue
        seen = _num(a.get("seen_pos", a.get("seen")))
        if seen is not None and seen > MAX_SEEN:
            continue
        trk = _num(a.get("track"))
        if trk is None:
            trk = _num(a.get("true_heading"))
        if trk is None:
            trk = _num(a.get("mag_heading"))
        t = str(a.get("t") or "").upper() or None
        sq = str(a.get("squawk") or "") or None
        mil = 1 if (int(_num(a.get("dbFlags")) or 0) & 1) else 0
        gs = _num(a.get("gs"))
        rows.append([str(a.get("hex") or "").lower(), round(lat, 5), round(lon, 5), _alt(a.get("alt_baro")),
                     None if gs is None else round(gs), None if trk is None else round(trk, 1),
                     (a.get("flight") or "").strip() or None, t, a.get("r") or None, mil, sq,
                     round(seen or 0.0, 1), (a.get("desc") or None), (a.get("ownOp") or None), a.get("category") or None,
                     role_of(t) if mil else None])
    return rows


def _now_of(j):
    n = _num(j.get("now"))
    if not n:
        return time.time()
    return n / 1000.0 if n > 1e11 else n


def _lock():
    """Kunci pembatas milik event loop yang sedang berjalan (aman bila loop berganti, mis. di pytest)."""
    loop = asyncio.get_running_loop()
    if _gate["loop"] is not loop:
        _gate["loop"], _gate["lock"] = loop, asyncio.Lock()
    return _gate["lock"]


async def _turn():
    """Giliran ke sumber (pembatas global). False = antrean terlalu panjang -> pemanggil memakai hasil lama."""
    async with _lock():
        now = time.monotonic()
        wait = _gate["next"] - now
        if wait > MAX_WAIT:
            return False
        _gate["next"] = max(now, _gate["next"]) + MIN_GAP
    if wait > 0:
        await asyncio.sleep(wait)
    return True


async def _pull(lat, lon, r):
    last = None
    for name, url in SOURCES:
        if not await _turn():
            raise RuntimeError("antrean sumber ADS-B penuh")
        _stats["calls"] += 1
        try:
            j = await get_json(url.format(lat=lat, lon=lon, r=r), retries=0, quiet=True, timeout=12)
            _stats["src"], _stats["err"] = name, None
            return name, _now_of(j), compact(j)
        except Exception as exc:              # sumber berikutnya
            last = exc
            _stats["fail"] += 1
    _stats["err"] = type(last).__name__ if last else "gagal"
    raise last or RuntimeError("sumber ADS-B gagal")


def _prune():
    if len(_cache) <= MAX_KEYS:
        return
    for k, _ in sorted(_cache.items(), key=lambda kv: kv[1][0])[:len(_cache) - MAX_KEYS]:
        _cache.pop(k, None)


async def _fetch(key):
    lat, lon, r = key
    name, ts, rows = await _pull(lat, lon, r)
    res = dict(ac=rows, ts=round(ts, 2), src=name, c=[lat, lon], r=r, n=len(rows))
    _cache[key] = (time.time(), res)
    _prune()
    return res


async def area(lat, lon, r):
    """Pesawat di sekitar (lat, lon) dalam radius r NM (dibulatkan). Hasil bersama, aman dipanggil sering."""
    key = quantize(lat, lon, r)
    hit = _cache.get(key)
    now = time.time()
    if hit and now - hit[0] < FRESH:
        return dict(hit[1], age=round(now - hit[0], 1), stale=False)
    task = _inflight.get(key)
    if task is None or task.done() or task.get_loop() is not asyncio.get_running_loop():
        task = _inflight[key] = asyncio.ensure_future(_fetch(key))
        task.add_done_callback(lambda t, k=key: (_inflight.pop(k, None) if _inflight.get(k) is t else None, t.exception() if not t.cancelled() else None))
    try:
        res = await asyncio.shield(task)
        return dict(res, age=0.0, stale=False)
    except Exception as exc:
        if hit and now - hit[0] < STALE:
            _stats["stale"] += 1
            return dict(hit[1], age=round(time.time() - hit[0], 1), stale=True, error=type(exc).__name__)
        c = list(key[:2])
        return dict(ac=[], ts=None, src=None, c=c, r=key[2], n=0, age=None, stale=True, error=str(exc)[:120] or type(exc).__name__)


def stats():
    return dict(_stats, keys=len(_cache))
