"""HOTSPOT PASAR: zona mana yang beritanya SEKARANG berpotensi mengguncang pasar (skor 0-100) + rencana AUTO webcam.

Skor per zona (providers/livecat.ZONES) - hanya data yang sudah terjadi (ts <= sekarang, jendela mundur 24 jam):
  KEJADIAN   0-45 : kejadian mendadak (analytics/shocks: rudal, kapal diserang, selat ditutup, ...) di zona itu,
                    bobot = keparahan x jumlah sumber x peluruhan per jenis kejadian; beberapa kejadian digabung 1-prod(1-w).
                    + gempa signifikan USGS (providers/quakes, berkoordinat: dicocokkan ke zona dengan jarak saja)
  BERITA     0-30 : jumlah judul berita yang menyebut zona (CRIT x3, HIGH x2, sumber tier-1 x1,25, paruh-hidup 3 jam)
  TREN       0-10 : lonjakan sebutan 2 jam terakhir dibanding rata-rata 22 jam sebelumnya (min. 3 judul)
  CHOKE      0-10 : level choke point zona (CRITICAL 10 / HIGH 6 / ELEVATED 3) dari menu GEOPOLITICAL RISK
  NEGARA     0-5  : level risk map negara di zona (CRITICAL 5 / HIGH 3 / ELEVATED 1,5)
  STRATEGIS  0-3  : bobot tetap zona (hanya pemecah seri saat pasar tenang)
Level: >= 60 CRITICAL, >= 35 HIGH, >= 15 ELEVATED, selain itu NORMAL.

AUTO webcam (plan): dinding 1-4 layar diisi webcam zona terpanas (zona terpanas boleh mengisi beberapa layar), sisanya
titik strategis default. Histeresis: layar yang sedang tampil dipertahankan selama zonanya masih termasuk kelompok
teratas dengan ambang lebih rendah, jadi webcam tidak berganti-ganti hanya karena skor naik-turun tipis.
Layar yang DIPIN pengguna tidak pernah diganti otomatis.
"""
import math
import re
import time

from ..providers import livecat as C

LEVELS = [(60.0, "CRITICAL"), (35.0, "HIGH"), (15.0, "ELEVATED"), (0.0, "NORMAL")]
PRIO_W = {"CRIT": 3.0, "HIGH": 2.0}
NEWS_HL_H = 3.0
WINDOW_H = 24
TREND_H = 2
CHOKE_PTS = {"CRITICAL": 10.0, "HIGH": 6.0, "ELEVATED": 3.0}
COUNTRY_PTS = {"CRITICAL": 5.0, "HIGH": 3.0, "ELEVATED": 1.5}
HOT_MIN = 15.0          # zona dianggap panas (ELEVATED ke atas) -> boleh mengambil alih dinding webcam
HOT_KEEP = 10.0         # ambang bertahan (histeresis): webcam zona yang sudah tampil tetap selama skor >= ini
SECOND_SHARE = 0.5      # zona ke-2 dst. mendapat layar tambahan bila skornya >= 50% skor zona teratas
MAX_DRIVERS = 4

_RX = {z["id"]: re.compile(r"(?<![a-z])(?:" + "|".join(re.escape(k) for k in sorted(z["kw"], key=len, reverse=True)) + r")(?![a-z])") for z in C.ZONES}


def level_of(score):
    for th, name in LEVELS:
        if score >= th:
            return name
    return "NORMAL"


def zones_of(title):
    """Zona yang disebut sebuah judul berita (dipakai untuk menandai live feed)."""
    t = (title or "").lower()
    return [z["id"] for z in C.ZONES if _RX[z["id"]].search(t)]


def zone_at(lat, lon, country=None, near_x=1.0):
    """Zona hotspot yang mencakup satu titik (paling dekat ke pusatnya, relatif radius) atau None. Dipakai penanda gempa."""
    best = None
    for z in C.ZONES:
        d = _km(lat, lon, z["lat"], z["lon"])
        if d <= z["radius"] or (country and country in z["countries"] and d <= z["radius"] * near_x):
            k = d / z["radius"]
            if best is None or k < best[0]:
                best = (k, z["id"])
    return best[1] if best else None


def _km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(a)))


def _shock_in_zone(e, z, low):
    if e.get("geo_only"):          # kejadian berkoordinat pasti (gempa USGS): SATU zona, yang paling dekat ke pusatnya
        return e.get("lat") is not None and zone_at(e["lat"], e["lon"], e.get("country"), e.get("near_x") or 1.0) == z["id"]
    if (e.get("place") or "") in z["places"]:
        return True
    if _RX[z["id"]].search(low):
        return True
    return e.get("lat") is not None and _km(e["lat"], e["lon"], z["lat"], z["lon"]) <= z["radius"]


def score(now=None, items=None, shocks=None, chokes=None, risk=None, effects=None, weight=None):
    """Peringkat zona (skor menurun). Fungsi murni: semua masukan bisa diberikan (uji / replay), tanpa jaringan.

    items  : berita (dict title, ts, prio, t1, source, link) - hanya ts <= now dan <= 24 jam yang dipakai
    shocks : kejadian mendadak (analytics/shocks.events) ; chokes: {id choke point: level} ; risk: {negara: level}
    effects/weight: fungsi analytics/shocks (disuntikkan agar modul ini bisa diuji tanpa sumber data)
    """
    now = time.time() if now is None else now
    if effects is None or weight is None:
        from . import shocks as SH
        effects, weight = effects or SH.effects, weight or SH.weight
    rows = []
    for it in items or []:
        ts = it.get("ts") or 0
        if ts > now or now - ts > WINDOW_H * 3600:            # tanpa data masa depan, jendela mundur saja
            continue
        rows.append((it, (it.get("title") or "").lower(), (now - ts) / 3600.0))
    shocks = [e for e in (shocks or []) if (e.get("ts") or 0) <= now]
    chokes, risk = chokes or {}, risk or {}
    out = []
    for z in C.ZONES:
        rx = _RX[z["id"]]
        h, n2, n24, drivers = 0.0, 0, 0, []
        for it, low, age in rows:
            if not rx.search(low):
                continue
            w = PRIO_W.get(it.get("prio"), 1.0) * (1.25 if it.get("t1") else 1.0)
            h += w * 0.5 ** (age / NEWS_HL_H)
            n24 += 1
            n2 += 1 if age <= TREND_H else 0
            drivers.append((w * 0.5 ** (age / NEWS_HL_H), it))
        s_news = 30.0 * (1.0 - math.exp(-h / 8.0))
        base = (n24 - n2) / ((WINDOW_H - TREND_H) / TREND_H)
        ratio = n2 / max(1.0, base)
        s_trend = 10.0 * min(1.0, max(0.0, (ratio - 1.5) / 3.0)) if n2 >= 3 else 0.0
        comb, impact, zs = 1.0, {}, []
        for e in shocks:
            if not _shock_in_zone(e, z, (e.get("title") or "").lower()):
                continue
            w = max(0.0, min(1.0, weight(e, now)))
            comb *= 1.0 - w
            for k, v in effects(e).items():
                impact[k] = impact.get(k, 0.0) + v * w
            zs.append(dict(type=e.get("type"), sev=e.get("sev"), title=e.get("title"), ts=e.get("ts"), n=len(e.get("sources") or []), w=round(w, 3)))
        s_shock = 45.0 * (1.0 - comb)
        s_choke = CHOKE_PTS.get(chokes.get(z.get("choke")), 0.0) if z.get("choke") else 0.0
        s_country = max([COUNTRY_PTS.get(risk.get(c), 0.0) for c in z["countries"]] or [0.0])
        s_prior = min(3.0, z.get("prior", 0.0))
        total = min(100.0, s_news + s_trend + s_shock + s_choke + s_country + s_prior)
        drivers.sort(key=lambda x: -x[0])
        zs.sort(key=lambda x: -x["w"])
        out.append(dict(id=z["id"], name=z["name"], lat=z["lat"], lon=z["lon"], score=round(total, 1), level=level_of(total),
                        parts=dict(shock=round(s_shock, 1), news=round(s_news, 1), trend=round(s_trend, 1), choke=round(s_choke, 1),
                                   country=round(s_country, 1), prior=round(s_prior, 1)),
                        trending=n2 >= 3 and ratio >= 2.0, n2h=n2, n24=n24,
                        drivers=[dict(title=it.get("title"), source=it.get("source"), ts=it.get("ts"), link=it.get("link"), prio=it.get("prio"))
                                 for _, it in drivers[:MAX_DRIVERS]],
                        shocks=zs[:3], impact=[[k, round(v, 3)] for k, v in sorted(impact.items(), key=lambda kv: -abs(kv[1]))[:5] if abs(v) >= 0.01],
                        assets=list(z["assets"]), cams=list(z["cams"]), tv=list(z["tv"]), choke=z.get("choke")))
    out.sort(key=lambda r: (-r["score"], r["id"]))
    return out


# ------------------------------------------------------------------------------------------------ AUTO webcam
def allocate(rank, n, dead=(), hot_min=HOT_MIN, defaults=None):
    """Isi n layar: putaran 1 = satu webcam per zona panas (urut skor); putaran berikutnya = webcam tambahan untuk zona
    yang skornya >= SECOND_SHARE x zona teratas; sisa layar = titik strategis default. -> [(spot, zona|None)]"""
    dead = set(dead or ())
    hot = [z for z in rank if z["score"] >= hot_min]
    out, used = [], set()
    top = hot[0]["score"] if hot else 0.0
    r = 0
    while len(out) < n and hot:
        progress = False
        for z in hot:
            if len(out) >= n:
                break
            if r > 0 and z["score"] < SECOND_SHARE * top:
                continue
            cams = [c for c in z["cams"] if c in C.SPOT and c not in dead and c not in used]
            if not cams:
                continue
            # putaran r mengambil webcam berikutnya yang belum dipakai dari zona ini
            out.append((cams[0], z["id"]))
            used.add(cams[0])
            progress = True
        if not progress:
            break
        r += 1
    for c in (defaults or C.DEFAULT_CAMS):
        if len(out) >= n:
            break
        if c in C.SPOT and c not in dead and c not in used:
            out.append((c, None))
            used.add(c)
    return out


def plan(rank, cur, n=4, pinned=(), dead=()):
    """Susunan dinding webcam berikutnya. cur = webcam yang sedang tampil per layar (None = kosong);
    pinned = webcam yang dipilih manual (tidak pernah diganti). -> dict(tiles, zone, changed)"""
    n = max(1, min(4, int(n)))
    cur = list(cur or [])[:n] + [None] * max(0, n - len(cur or []))
    pinned = {p for p in pinned or () if p in C.SPOT}
    target = allocate(rank, n, dead)
    keep = dict(allocate(rank, n + 2, dead, hot_min=HOT_KEEP))
    zone_of = dict(target)
    zone_of.update(keep)
    out = [None] * n
    for i, c in enumerate(cur):
        if c in pinned and c not in out:
            out[i] = c
    for i, c in enumerate(cur):
        if out[i] is None and c and c in keep and c not in out:
            out[i] = c
    queue = [c for c, _ in target if c not in out]
    for i in range(n):
        if out[i] is None and queue:
            out[i] = queue.pop(0)
    zone = {c: zone_of.get(c) for c in out if c}
    return dict(tiles=out, zone=zone, changed=[i for i in range(n) if out[i] != cur[i]])


# ------------------------------------------------------------------------------------------------ data live (terminal)
_memo = {"ts": 0.0, "rank": None}
MEMO_S = 30


def _inputs(now):
    from ..providers import news as N, geo
    from . import shocks as SH
    items = N.all_items(WINDOW_H * 3600)
    try:
        shocks = SH.events(now=now, items=items)
    except Exception:
        shocks = []
    try:
        chokes = {c["id"]: c["level"] for c in geo.chokepoints()}
    except Exception:
        chokes = {}
    try:
        risk = {k: v["level"] for k, v in geo.risk_map(geo.events()).items()}
    except Exception:
        risk = {}
    return items, shocks, chokes, risk


def compute(now=None, quakes=None, disasters=None):
    now = time.time() if now is None else now
    items, shocks, chokes, risk = _inputs(now)
    if quakes:                     # gempa signifikan USGS (berkoordinat) ikut sebagai kejadian mendadak
        from ..providers import quakes as Q
        shocks = list(shocks) + Q.as_shocks(quakes, now)
    if disasters:                  # peringatan bencana GDACS ORANGE/RED (siklon, banjir, gunung api, ...) - konteks hotspot saja
        from ..providers import hazards as HZ
        shocks = list(shocks) + HZ.gdacs_shocks(disasters, now)
    return score(now=now, items=items, shocks=shocks, chokes=chokes, risk=risk)


async def ranking(force=False):
    """Peringkat zona dari data terminal saat ini (di-memo 30 dtk; dihitung di jalur komputasi, bukan event loop)."""
    if not force and _memo["rank"] is not None and time.time() - _memo["ts"] < MEMO_S:
        return _memo["rank"]
    from .. import cpu
    qs = []
    try:                           # dari cache saja (pengambilan USGS berjalan di latar) -> hotspot tidak menunggu jaringan
        from ..providers import quakes as Q
        qs = Q.latest(min_mag=0)
    except Exception:
        qs = []
    ds = []
    try:                           # GDACS juga dari cache saja (disegarkan di latar)
        from ..providers import hazards as HZ
        ds = HZ.latest_gdacs()
    except Exception:
        ds = []
    rank = await cpu.run(compute, None, qs, ds)
    _memo.update(ts=time.time(), rank=rank)
    return rank


def summary(rank, n=6):
    """Ringkas untuk panel kecil / agen: zona teratas saja."""
    return [dict(id=z["id"], name=z["name"], score=z["score"], level=z["level"], trending=z["trending"],
                 top=(z["drivers"][0]["title"] if z["drivers"] else (z["shocks"][0]["title"] if z["shocks"] else None))) for z in rank[:n]]
