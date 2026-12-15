"""BENCANA ALAM & CUACA ANTARIKSA (gratis, tanpa key) — KONTEKS pasar, bukan pemicu sinyal.

  NASA EONET v3   peristiwa alam yang masih berlangsung (kebakaran hutan, badai, gunung api, banjir, es laut, debu, ...)
                  eonet.gsfc.nasa.gov/api/v3/events?status=open&days=N — koordinat titik terbaru tiap peristiwa
  GDACS           peringatan bencana PBB/Komisi Eropa dengan tingkat Green/Orange/Red (EQ gempa, TC siklon, FL banjir,
                  VO gunung api, DR kekeringan, WF kebakaran) — www.gdacs.org/gdacsapi/api/events/geteventlist/MAP
  NOAA SWPC       skala cuaca antariksa resmi NOAA: R (gangguan radio), S (radiasi matahari), G (badai geomagnetik) 0-5
                  services.swpc.noaa.gov/products/noaa-scales.json — G4-G5 mengganggu GPS, penerbangan kutub, jaringan listrik

Pemakaian:
  - globe GEOPOLITICAL RISK / DASHBOARD: layer RISK (titik EONET = bintang, GDACS = segitiga; dulu layer HAZARD terpisah)
    + kartu BENCANA ALAM di feed GEO (cuaca antariksa, peringatan GDACS, peristiwa EONET)
  - indeks HOTSPOT pasar: peringatan GDACS ORANGE/RED (selain gempa: gempa sudah dari USGS) menjadi kejadian mendadak
    berkoordinat pasti (sama seperti gempa) -> zona dekat naik -> webcam AUTO. Tidak mengubah keputusan SIGNAL.
Semua sumber opsional: gagal -> daftar kosong + keterangan, terminal tetap berjalan.
"""
import asyncio
import math
import time
from datetime import datetime, timezone

from ..http import get_json, cached
from .. import health

EONET_URL = "https://eonet.gsfc.nasa.gov/api/v3/events"
GDACS_URL = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/MAP"
SWPC_URL = "https://services.swpc.noaa.gov/products/noaa-scales.json"
for _h in ("eonet.gsfc.nasa.gov", "www.gdacs.org", "services.swpc.noaa.gov"):
    health.mark_optional(_h)
HDR = {"User-Agent": "MarketTerminal/1.0 (open-data client)", "Accept": "application/json"}

EONET_DAYS = 20
WILDFIRE_MAX_H = 72               # kebakaran: hanya yang titiknya diperbarui <= 3 hari (EONET menyimpan ribuan titik lama)
GDACS_TYPES = ("EQ", "TC", "FL", "VO", "DR", "WF")
GDACS_LEVEL = {"green": 0, "orange": 1, "red": 2}
GDACS_NAME = {"EQ": "Gempa", "TC": "Siklon tropis", "FL": "Banjir", "VO": "Gunung api", "DR": "Kekeringan", "WF": "Kebakaran hutan"}
GDACS_HALF_LIFE = {"TC": 18.0, "FL": 24.0, "VO": 24.0, "DR": 72.0, "WF": 24.0, "EQ": 12.0}
NEAR_X = 2.5
EONET_CAT = {"wildfires": "Kebakaran hutan", "severeStorms": "Badai", "volcanoes": "Gunung api", "floods": "Banjir",
             "seaLakeIce": "Es laut/danau", "dustHaze": "Debu & kabut asap", "drought": "Kekeringan", "landslides": "Longsor",
             "snow": "Salju", "tempExtremes": "Suhu ekstrem", "waterColor": "Warna air", "manmade": "Buatan manusia",
             "earthquakes": "Gempa"}
G_TEXT = {0: "tidak ada", 1: "minor", 2: "moderat", 3: "kuat", 4: "parah", 5: "ekstrem"}


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _ts(v):
    if v in (None, ""):
        return None
    n = _num(v)
    if n is not None:
        return n / 1000.0 if n > 1e11 else n
    s = str(v).strip().replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _ll(lon, lat):
    lon, lat = _num(lon), _num(lat)
    if lon is None or lat is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return round(lon, 3), round(lat, 3)


def _point(geom):
    """Point -> (lon, lat); Polygon -> titik tengah cincin luar (perkiraan cukup untuk penanda)."""
    if not isinstance(geom, dict):
        return None
    c, t = geom.get("coordinates"), geom.get("type")
    try:
        if t == "Point":
            return _ll(c[0], c[1])
        if t == "Polygon":
            ring = c[0]
            return _ll(sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring))
    except (TypeError, IndexError, ZeroDivisionError):
        return None
    return None


# ---------------------------------------------------------------- NASA EONET
def parse_eonet(j, now=None):
    now = time.time() if now is None else now
    out = []
    for e in (j or {}).get("events") or []:
        if not isinstance(e, dict):
            continue
        cats = e.get("categories") or []
        cat = (cats[0] or {}).get("id") if cats and isinstance(cats[0], dict) else None
        if not cat or cat == "earthquakes":               # gempa: dari USGS (lebih lengkap)
            continue
        geo = [g for g in (e.get("geometry") or []) if isinstance(g, dict)]
        if not geo:
            continue
        g = max(geo, key=lambda x: _ts(x.get("date")) or 0)
        p, ts = _point(g), _ts(g.get("date"))
        if not p or ts is None or ts > now + 600:
            continue
        if cat == "wildfires" and now - ts > WILDFIRE_MAX_H * 3600:
            continue
        src = (e.get("sources") or [{}])[0] or {}
        url = str(src.get("url") or "")
        out.append(dict(id=str(e.get("id") or f"eonet-{p[0]}-{p[1]}"), src="EONET", cat=cat, kind=EONET_CAT.get(cat, cat),
                        title=str(e.get("title") or "").strip()[:140], lon=p[0], lat=p[1], ts=ts,
                        mag=_num(g.get("magnitudeValue")), unit=str(g.get("magnitudeUnit") or "")[:12] or None,
                        level=None, link=url if url.startswith("https://") else None, by=str(src.get("id") or "")[:20] or None))
    out.sort(key=lambda x: -x["ts"])
    return out


@cached(1800, persist=True, stale_ok=12 * 3600)
async def eonet():
    j = await get_json(EONET_URL, params={"status": "open", "days": EONET_DAYS}, headers=HDR, retries=1, quiet=True)
    if not isinstance((j or {}).get("events"), list):
        raise ValueError("EONET: format tidak dikenal")
    return parse_eonet(j)


# ---------------------------------------------------------------- GDACS
def parse_gdacs(j, now=None):
    """FeatureCollection GDACS -> peringatan (hanya titik, semua tingkat untuk globe; indeks hotspot hanya ORANGE/RED)."""
    now = time.time() if now is None else now
    out, seen = [], set()
    for f in (j or {}).get("features") or []:
        if not isinstance(f, dict):
            continue
        p = f.get("properties") or {}
        g = f.get("geometry") or {}
        if g.get("type") != "Point":
            continue
        typ = str(p.get("eventtype") or "").upper()
        lvl = str(p.get("alertlevel") or "").strip().lower()
        if typ not in GDACS_TYPES or lvl not in GDACS_LEVEL:
            continue
        key = f"{typ}-{p.get('eventid')}"
        if p.get("eventid") in (None, "") or key in seen:
            continue
        ll = _point(g)
        ts = _ts(p.get("fromdate"))
        if not ll or ts is None or ts > now + 600:
            continue
        if str(p.get("iscurrent", "true")).lower() == "false":
            continue
        seen.add(key)
        sev = (p.get("severitydata") or {}) if isinstance(p.get("severitydata"), dict) else {}
        url = (p.get("url") or {}).get("report") if isinstance(p.get("url"), dict) else None
        out.append(dict(id="gdacs-" + key, src="GDACS", cat=typ, kind=GDACS_NAME.get(typ, typ), level=lvl.upper(),
                        title=str(p.get("name") or p.get("eventname") or GDACS_NAME.get(typ, typ)).strip()[:140],
                        country=str(p.get("country") or "").strip()[:60] or None, lon=ll[0], lat=ll[1], ts=ts,
                        last_ts=_ts(p.get("todate")) or ts, sevtext=str(sev.get("severitytext") or "").strip()[:90] or None,
                        link=url if isinstance(url, str) and url.startswith("https://www.gdacs.org/") else None))
    out.sort(key=lambda x: (-GDACS_LEVEL[x["level"].lower()], -x["ts"]))
    return out


@cached(1200, persist=True, stale_ok=12 * 3600)
async def gdacs():
    """Satu permintaan per jenis (API MAP hanya menerima satu jenis); jenis yang gagal dilewati."""
    feats = []
    ok = 0
    for t in GDACS_TYPES:
        try:
            j = await get_json(GDACS_URL, params={"eventtype": t}, headers=HDR, retries=1, quiet=True)
        except Exception:
            continue
        if isinstance((j or {}).get("features"), list):
            ok += 1
            feats += j["features"]
        await asyncio.sleep(0.3)
    if not ok:
        raise ValueError("GDACS tidak menjawab")
    return parse_gdacs({"features": feats})


def gdacs_shocks(alerts, now=None, hours=72):
    """Peringatan GDACS ORANGE/RED (bukan gempa: gempa dari USGS) -> kejadian mendadak berkoordinat untuk indeks hotspot.
    Tanpa data masa depan: hanya ts <= now; peringatan lebih lama dari `hours` jam (sejak pembaruan terakhir) dibuang."""
    now = time.time() if now is None else now
    out = []
    for a in alerts or []:
        if a["cat"] == "EQ" or a["level"] not in ("ORANGE", "RED"):
            continue
        last = min(a.get("last_ts") or a["ts"], now)
        if a["ts"] > now or now - last > hours * 3600:
            continue
        t = f"GDACS {a['level']}: {a['kind']} — {a['title']}"
        out.append(dict(type="DISASTER", sub=a["cat"], half_life_h=GDACS_HALF_LIFE.get(a["cat"], 24.0),
                        sev="CRIT" if a["level"] == "RED" else "HIGH", title=t, titles=[t], place=None, cc=None,
                        country=a.get("country"), lat=a["lat"], lon=a["lon"], ts=last, last_ts=last, n=1, sources=["GDACS"],
                        link=a.get("link"), geo_only=True, near_x=NEAR_X))
    return out


# ---------------------------------------------------------------- NOAA SWPC (skala R / S / G)
def _scale(d, k):
    v = (d or {}).get(k) or {}
    n = _num(v.get("Scale")) if isinstance(v, dict) else None
    return None if n is None else int(n)


def parse_swpc(j):
    """noaa-scales.json -> {now:{R,S,G}, past24:{R,S,G}, fc:[{day,G,Rp_minor,Rp_major,Sp}], ts}. Format salah -> None."""
    if not isinstance(j, dict) or "0" not in j:
        return None
    cur, past = j.get("0") or {}, j.get("-1") or {}

    def three(d):
        return {k: _scale(d, k) for k in ("R", "S", "G")}

    fc = []
    for k in ("1", "2", "3"):
        d = j.get(k)
        if not isinstance(d, dict):
            continue
        r, s = d.get("R") or {}, d.get("S") or {}
        fc.append(dict(day=str(d.get("DateStamp") or "")[:10], G=_scale(d, "G"),
                       r_minor=_num(r.get("MinorProb")), r_major=_num(r.get("MajorProb")), s_prob=_num(s.get("Prob"))))
    ts = _ts(f"{cur.get('DateStamp', '')}T{cur.get('TimeStamp', '00:00:00')}") if cur.get("DateStamp") else None
    now3, past3 = three(cur), three(past)
    top = max([v for v in list(now3.values()) + list(past3.values()) if v is not None] or [0])
    return dict(now=now3, past24=past3, fc=fc, ts=ts, level=("TENANG" if top <= 1 else "WASPADA" if top <= 2 else "TINGGI" if top <= 3 else "PARAH"),
                gtext=G_TEXT.get(now3.get("G") or 0, "?"))


@cached(900, persist=True, stale_ok=12 * 3600)
async def space():
    j = await get_json(SWPC_URL, headers=HDR, retries=1, quiet=True)
    out = parse_swpc(j)
    if out is None:
        raise ValueError("SWPC: format tidak dikenal")
    return out


# ---------------------------------------------------------------- akses tanpa menunggu jaringan (untuk hotspot)
_bg = {"task": None}


async def _refresh():
    for fn in (gdacs, eonet, space):
        try:
            await fn()
        except Exception:
            pass


def latest_gdacs(now=None):
    """Peringatan GDACS dari cache TANPA menunggu jaringan (pengambilan berjalan di latar)."""
    val, _ts0 = gdacs.peek()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    t = _bg["task"]
    if loop is not None and (t is None or t.done() or t.get_loop() is not loop):
        _bg["task"] = loop.create_task(_refresh())
    return list(val or [])


async def layer():
    """Data bencana untuk layer RISK (globe + feed): EONET + GDACS + cuaca antariksa; tiap sumber boleh gagal sendiri-sendiri."""
    res = {}
    for name, fn in (("eonet", eonet), ("gdacs", gdacs), ("space", space)):
        try:
            res[name] = await fn()
        except Exception:
            res[name] = None
    return res
