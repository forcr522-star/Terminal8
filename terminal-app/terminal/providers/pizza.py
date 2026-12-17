"""PENTAGON PIZZA INDEX — konteks OSINT "pangkalan sedang lembur?" (BUKAN sinyal trading).

Ide OSINT lama: saat krisis / operasi militer, staf Pentagon (Arlington, Virginia) bekerja lembur dan memesan makanan ->
gerai pizza di sekitarnya lebih ramai dari BIASANYA, terutama malam hari & akhir pekan. Terminal memakai keramaian gerai
sebagai HIPOTESIS lembur, bukan bukti.

Sumber: dashboard publik PizzINT (pizzint.watch, gratis, tanpa key). Datanya = tingkat keramaian gerai ("popular times":
persen dari keramaian biasa pada jam yang sama), BUKAN jumlah pesanan. Situs ini bisa menolak IP pusat data; bila gagal,
panel menulis "tidak tersedia" dan terminal tetap berjalan (sumber opsional, tidak dihitung "sumber bermasalah").
Format nyata (dicek 9 Des 2026): gerai bisa "buka & segar" tetapi current_popularity / percentage_of_usual = null
(data_source "none") — sumber belum punya angka keramaian live. Gerai seperti itu berstatus "nolive" (bukan tutup / basi)
dan panel menulis alasannya; 'address' berisi tautan Google Maps (bukan alamat) sehingga diabaikan.
Dicek lagi 10 Des 2026: angka live KOSONG di sumbernya sendiri selama 24 jam penuh (sparkline_24h semua null), jadi indeks
lonjakan terminal tidak bisa dihitung. Data NYATA lain di respons yang sama dipakai supaya panel tetap bernilai:
  - DOUGHCON = level resmi PizzINT (defcon_level 1-5; 5 = normal ... 1 = maksimum) + rinciannya (defcon_details),
  - is_closed_now per gerai (buka / tutup sekarang),
  - baseline_popular_times = keramaian NORMAL per jam per hari (Google popular times, 0-100; kunci hari 0 = Minggu ala JS,
    jam 0-5 di akhir daftar = dini hari sesudah hari itu) -> "biasanya jam ini" per gerai.
Indeks lonjakan terminal (di bawah) otomatis kembali dihitung begitu angka live tersedia lagi.

Skor (dibuat terminal, transparan, BELUM diuji-balik -> tidak dipakai keputusan SIGNAL / bot):
  rasio gerai  = persen dari biasa / 100 (1,0 = normal); hanya gerai BUKA dengan data segar (<= 3 jam)
  indeks       = median rasio gerai (satu gerai yang aneh tidak menggerakkan indeks)
  lonjakan     = gerai dengan rasio >= 1,5
  jam lembur   = 19:00-06:00 waktu Washington (ET, DST dihitung) atau Sabtu/Minggu
  level        = EKSTREM (indeks >= 2,0 & >= 2 gerai lonjakan) · LONJAKAN (>= 1,5 & >= 2 gerai lonjakan)
                 · RAMAI (>= 1,2) · NORMAL · TIDAK ADA DATA (< 2 gerai sah)
  hipotesis    = KUAT (LONJAKAN/EKSTREM di jam lembur) · SEDANG (LONJAKAN/EKSTREM di jam kerja, atau RAMAI di jam lembur)
                 · LEMAH (RAMAI di jam kerja) · TIDAK ADA
  pembanding   = riwayat indeks milik terminal sendiri per JAM-MINGGU (ET): z-score jam ini terhadap jam-minggu yang sama
                 pada minggu-minggu SEBELUMNYA (min. 3 sampel; tanpa data masa depan). Disimpan 35 hari di SQLite.
"""
import math
import re
import statistics
import time
from datetime import datetime, timedelta, timezone

from ..http import get_json, cached
from .. import health, store

URL = "https://www.pizzint.watch/api/dashboard-data"
HOST = "www.pizzint.watch"
health.mark_optional(HOST)

TTL = 600                       # keramaian gerai berubah per jam; 10 menit cukup & ramah bagi situs sumber
PENTAGON = (38.8719, -77.0563)  # titik di globe (lat, lon)
FRESH_S = 3 * 3600
SPIKE = 1.5
LEVELS = ("TIDAK ADA DATA", "NORMAL", "RAMAI", "LONJAKAN", "EKSTREM")
HIST_KEY = "pizza_hist_v1"
HIST_DAYS = 35
MIN_SAMPLES = 3


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


_FRAC = re.compile(r"\.(\d+)(?=[+-]\d{2}:\d{2}$|$)")


def _ts(v):
    """ISO-8601 ('2026-12-09T01:20:00Z' / '+00:00' / tanpa zona = UTC) atau epoch -> epoch detik; gagal -> None.
    Pecahan detik berapa pun digitnya ('...27.72+00:00' ada di data nyata) dijadikan 6 digit: Python 3.10 hanya menerima 3/6."""
    if v is None or v == "":
        return None
    n = _num(v)
    if n is not None:
        return n / 1000.0 if n > 1e11 else n
    s = _FRAC.sub(lambda m: "." + (m.group(1) + "000000")[:6], str(v).strip().replace("Z", "+00:00"))
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _bool(v):
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "y")


# ---------------------------------------------------------------- waktu Washington (ET) tanpa tzdata (aman di Windows)
def _nth_sunday(year, month, n):
    d = datetime(year, month, 1, tzinfo=timezone.utc)
    d += timedelta(days=(6 - d.weekday()) % 7)          # Minggu pertama
    return d + timedelta(days=7 * (n - 1))


def et_offset_h(ts):
    """Selisih ET terhadap UTC (jam): -4 saat DST (Minggu ke-2 Maret 02:00 lokal .. Minggu pertama Nov 02:00 lokal), selain itu -5."""
    y = datetime.fromtimestamp(ts, timezone.utc).year
    start = _nth_sunday(y, 3, 2) + timedelta(hours=7)    # 02:00 EST = 07:00 UTC
    end = _nth_sunday(y, 11, 1) + timedelta(hours=6)     # 02:00 EDT = 06:00 UTC
    return -4 if start.timestamp() <= ts < end.timestamp() else -5


def et_time(ts):
    return datetime.fromtimestamp(ts, timezone.utc) + timedelta(hours=et_offset_h(ts))


def overtime_hours(ts):
    """True bila jam lembur di Washington: 19:00-06:00 ET atau Sabtu/Minggu."""
    d = et_time(ts)
    return d.weekday() >= 5 or d.hour >= 19 or d.hour < 6


def how(ts):
    """Jam-minggu ET (0 = Senin 00:00 .. 167 = Minggu 23:00)."""
    d = et_time(ts)
    return d.weekday() * 24 + d.hour


def wk_js(ts):
    """Jam-minggu ET dengan Minggu = hari 0 (konvensi baseline_popular_times PizzINT): 0 = Minggu 00:00 .. 167 = Sabtu 23:00."""
    d = et_time(ts)
    return ((d.weekday() + 1) % 7) * 24 + d.hour


def week_curve(base):
    """baseline_popular_times {hari: [{hour, popularity}]} -> 168 nilai keramaian normal (indeks wk_js; None = tidak diketahui).
    Jam 0-5 di daftar suatu hari adalah dini hari SESUDAH hari itu (gerai buka lewat tengah malam) -> slot hari berikutnya."""
    if not isinstance(base, dict):
        return None
    out = [None] * 168
    for dk, hours in base.items():
        try:
            day = int(dk)
        except (TypeError, ValueError):
            continue
        if not 0 <= day <= 6 or not isinstance(hours, list):
            continue
        for e in hours:
            if not isinstance(e, dict):
                continue
            hr, pop = _num(e.get("hour")), _num(e.get("popularity"))
            if hr is None or pop is None or not 0 <= hr <= 23 or not 0 <= pop <= 100:
                continue
            d = day if hr >= 6 else (day + 1) % 7
            out[d * 24 + int(hr)] = int(round(pop))
    return out if any(v is not None for v in out) else None


def usual_at(week, ts):
    """Keramaian NORMAL gerai pada jam ET `ts` (0-100) dari kurva mingguan; None bila tidak diketahui."""
    return week[wk_js(ts)] if week else None


def parse_src(j):
    """Level resmi sumber: DOUGHCON PizzINT (1-5, 5 = normal) + rincian. Ada walau angka keramaian live gerai kosong."""
    if not isinstance(j, dict):
        return None
    lv = _num(j.get("defcon_level"))
    lv = int(lv) if lv is not None and 1 <= lv <= 5 and lv == int(lv) else None
    d = j.get("defcon_details") if isinstance(j.get("defcon_details"), dict) else {}
    reason = str(d.get("reason") or "").strip()
    reason = reason.split(":", 1)[1].strip() if ":" in reason else reason

    def n(k, lo=0, hi=1e6):
        v = _num(d.get(k))
        return v if v is not None and lo <= v <= hi else None
    ev = j.get("events") if isinstance(j.get("events"), list) else []
    if lv is None and not d:
        return None
    return dict(doughcon=lv, index=_num(j.get("overall_index")), open=n("open_places", 0, 100), total=n("total_places", 0, 100),
                above150=n("places_above_150", 0, 100), above200=n("places_above_200", 0, 100), max_pct=n("max_pct", 0, 5000),
                reason=reason[:60] or None, at=_ts(d.get("at_time")) or _ts(j.get("timestamp")), events=len(ev),
                spikes=n("active_spikes", 0, 100) if "active_spikes" in d else _num(j.get("active_spikes")))


# ---------------------------------------------------------------- pengurai & skor
def parse(j, now=None):
    """Respons PizzINT -> daftar gerai {name, address, ratio, pop, closed, fresh, ts, src}. Baris rusak dibuang."""
    now = time.time() if now is None else now
    rows = (j or {}).get("data") if isinstance(j, dict) else None
    if not isinstance(rows, list):
        return []
    out, seen = [], set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        name = str(r.get("name") or "").strip()[:80]
        if not name:
            continue
        key = str(r.get("place_id") or name)
        if key in seen:
            continue
        seen.add(key)
        pct, pop = _num(r.get("percentage_of_usual")), _num(r.get("current_popularity"))
        ts = _ts(r.get("recorded_at"))
        if ts is not None and ts > now + 300:            # cap waktu dari masa depan = tidak sah
            ts = None
        fresh_flag = str(r.get("data_freshness") or "").strip().lower()
        fresh = (ts is not None and now - ts <= FRESH_S) and fresh_flag in ("", "fresh", "live", "recent")
        addr = str(r.get("address") or "").strip()
        if addr.lower().startswith(("http://", "https://")):          # PizzINT: tautan Google Maps, bukan alamat
            addr = ""
        out.append(dict(name=name, address=addr[:120],
                        ratio=round(pct / 100.0, 3) if pct is not None and 0 <= pct <= 2000 else None,
                        pop=round(pop) if pop is not None and 0 <= pop <= 100 else None,
                        closed=_bool(r.get("is_closed_now")), fresh=bool(fresh), ts=ts,
                        src=str(r.get("data_source") or "")[:30] or None, week=week_curve(r.get("baseline_popular_times"))))
    return out


def counted(v, now):
    """Gerai ikut dihitung: ada rasio, sedang buka, data segar. Segar dihitung ulang terhadap `now` (data dari cache bisa
    sudah menua sejak diambil)."""
    return (v.get("ratio") is not None and not v.get("closed") and bool(v.get("fresh"))
            and v.get("ts") is not None and now - v["ts"] <= FRESH_S)


def state(v, now):
    """Status gerai untuk tampilan: ok (dihitung) · closed (tutup) · stale (data > 3 jam / ditandai basi oleh sumber)
    · nolive (buka & segar, tetapi sumber belum punya angka keramaian live untuk gerai ini)."""
    if v.get("closed"):
        return "closed"
    if not v.get("fresh") or v.get("ts") is None or now - v["ts"] > FRESH_S:
        return "stale"
    return "nolive" if v.get("ratio") is None else "ok"


def why_none(venues, n_valid, now):
    """Alasan indeks belum bisa dihitung (< 2 gerai sah): none · few · closed · stale · nolive."""
    if not venues:
        return "none"
    if n_valid == 1:
        return "few"
    st = [state(v, now) for v in venues]
    if all(s == "closed" for s in st):
        return "closed"
    if all(s in ("closed", "stale") for s in st):
        return "stale"
    return "nolive"


def score(venues, now=None, hist=None):
    """Gerai -> indeks + level + hipotesis lembur (lihat docstring modul). hist = riwayat {jam_epoch: [indeks, n]}."""
    now = time.time() if now is None else now
    valid = [v for v in venues if counted(v, now)]
    ratios = [v["ratio"] for v in valid]
    spikes = [v for v in valid if v["ratio"] >= SPIKE]
    ot = overtime_hours(now)
    et = et_time(now)
    res = dict(n=len(venues), n_valid=len(valid), n_spike=len(spikes), overtime=ot, et=et.strftime("%a %H:%M ET"),
               index=None, level=LEVELS[0], hypothesis="TIDAK ADA", z=None, base=None, base_n=0, why=None,
               top=max(valid, key=lambda v: v["ratio"])["name"] if valid else None)
    if len(valid) < 2:
        res["why"] = why_none(venues, len(valid), now)
        return res
    idx = statistics.median(ratios)
    res["index"] = round(idx, 3)
    if idx >= 2.0 and len(spikes) >= 2:
        lvl = "EKSTREM"
    elif idx >= SPIKE and len(spikes) >= 2:
        lvl = "LONJAKAN"
    elif idx >= 1.2:
        lvl = "RAMAI"
    else:
        lvl = "NORMAL"
    res["level"] = lvl
    if lvl in ("EKSTREM", "LONJAKAN"):
        res["hypothesis"] = "KUAT" if ot else "SEDANG"
    elif lvl == "RAMAI":
        res["hypothesis"] = "SEDANG" if ot else "LEMAH"
    # pembanding riwayat sendiri: jam-minggu yang sama, minggu-minggu SEBELUMNYA saja
    if hist:
        cur_h, slot = int(now // 3600), how(now)
        same = [v[0] for k, v in hist.items() if int(k) <= cur_h - 24 * 6 and how(int(k) * 3600 + 1800) == slot and v and v[0] is not None]
        res["base_n"] = len(same)
        if len(same) >= MIN_SAMPLES:
            mu = statistics.fmean(same)
            sd = statistics.pstdev(same) or 0.05
            res["base"] = round(mu, 3)
            res["z"] = round((idx - mu) / max(sd, 0.05), 2)
    return res


def hist_add(hist, now, idx):
    """Tambah indeks ke ember jam (rata-rata berjalan), buang > 35 hari. Mengubah & mengembalikan dict."""
    hist = dict(hist or {})
    if idx is None:
        return hist
    k = str(int(now // 3600))
    m, n = (hist.get(k) or [None, 0])
    hist[k] = [round(idx, 4), 1] if m is None else [round((m * n + idx) / (n + 1), 4), n + 1]
    cut = int(now // 3600) - HIST_DAYS * 24
    return {kk: vv for kk, vv in hist.items() if int(kk) >= cut}


def series(hist, now=None, hours=72):
    """Riwayat indeks per jam untuk sparkline (lama -> baru), jam tanpa data = None."""
    now = time.time() if now is None else now
    h0 = int(now // 3600)
    return [((hist or {}).get(str(h)) or [None])[0] for h in range(h0 - hours + 1, h0 + 1)]


@cached(TTL, persist=True, stale_ok=6 * 3600)
async def dashboard():
    """Satu respons PizzINT -> {venues: gerai, src: level resmi sumber (DOUGHCON)}."""
    j = await get_json(URL, retries=1, quiet=True)
    out = parse(j)
    if not out:
        raise ValueError("PizzINT: data kosong")
    return dict(venues=out, src=parse_src(j))


async def venues():
    return (await dashboard())["venues"]


async def index(now=None):
    """Indeks lengkap untuk endpoint GEO. Sumber gagal -> {'ok': False} (UI menulis 'tidak tersedia')."""
    now = time.time() if now is None else now
    try:
        dash = await dashboard()
    except Exception:
        dash = None
    vs, src = (dash or {}).get("venues"), (dash or {}).get("src")
    hist = store.kv_get(HIST_KEY, {}) or {}
    if not vs:
        return dict(ok=False, lat=PENTAGON[0], lon=PENTAGON[1], spark=series(hist, now), source="PizzINT (pizzint.watch)")
    # keramaian NORMAL jam ini per gerai (dihitung saat diminta: data cache bisa berumur beberapa jam)
    vs = [dict({k: x for k, x in v.items() if k != "week"}, usual=usual_at(v.get("week"), now)) for v in vs]
    res = score(vs, now, hist)
    op = [v for v in vs if not v.get("closed")]
    us = [v["usual"] for v in (op or vs) if v.get("usual") is not None]
    res.update(doughcon=(src or {}).get("doughcon"), src=src, open_now=len(op),
               usual_now=round(statistics.median(us)) if us else None, usual_scope="buka" if op else "semua")
    if res["index"] is not None:
        hist = hist_add(hist, now, res["index"])
        try:
            store.kv_set(HIST_KEY, hist)
        except Exception:
            pass
    res.update(ok=True, lat=PENTAGON[0], lon=PENTAGON[1], spark=series(hist, now), source="PizzINT (pizzint.watch)",
               venues=sorted((dict(v, counted=counted(v, now), state=state(v, now)) for v in vs),
                             key=lambda v: (not v["counted"], -(v["ratio"] or 0)))[:10])
    return res
