"""GEMPA SIGNIFIKAN (USGS): gempa M4.5+ 24 jam terakhir dari feed GeoJSON publik USGS (gratis, tanpa key).

Dipakai sebagai KONTEKS pasar, bukan pemicu sinyal:
  - indeks HOTSPOT pasar (analytics/hotspots): gempa M>=6 atau peringatan PAGER kuning ke atas menjadi kejadian
    mendadak berkoordinat pasti -> zona yang dekat (mis. Jepang, Selat Taiwan, Indonesia) naik -> webcam AUTO
    berpindah ke zona itu. Pencocokan zona HANYA dengan jarak (bukan kata di nama tempat).
  - globe GEOPOLITICAL RISK / DASHBOARD: penanda gempa M>=5.5 + daftar di feed peristiwa.
Berita gempa di feed berita tetap diproses seperti biasa (analytics/shocks); modul ini tidak mengubah keputusan SIGNAL.

Tingkat (PAGER = perkiraan korban & kerugian ekonomi resmi USGS; muncul +-30 menit sesudah gempa):
  PAGER oranye / merah              -> CRIT
  PAGER kuning                      -> HIGH (CRIT bila M >= 7)
  PAGER hijau atau gempa dalam      -> diabaikan kecuali M >= 7 (HIGH): USGS memperkirakan dampaknya kecil
  belum ada PAGER                   -> M >= 7 CRIT, M >= 6 HIGH
"""
import asyncio
import math
import re
import time

from ..http import get_json, cached
from .. import health

URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
HOST = "earthquake.usgs.gov"
health.mark_optional(HOST)

TTL = 300                     # feed USGS diperbarui tiap menit; 5 menit cukup untuk konteks
WINDOW_H = 24
MIN_SHOW = 5.5                # ditampilkan di globe / feed
MIN_SHOCK = 6.0               # menjadi kejadian mendadak untuk indeks hotspot
HALF_LIFE_H = 12.0            # sama dengan jenis DISASTER di analytics/shocks
NEAR_X = 2.5                  # gempa di negara zona boleh sampai 2,5x radius zona (Hokkaido / Kyushu, Papua, ...)
DEEP_KM = 300                 # gempa fokus-dalam jarang merusak
PAGER = ("green", "yellow", "orange", "red")
PAGER_ID = {"green": "hijau", "yellow": "kuning", "orange": "oranye", "red": "merah"}

# nama negara di ujung teks tempat USGS ("23 km E of Hualien City, Taiwan") -> nama negara peta (world.geojson)
_ALIAS = {"turkiye": "Turkey", "türkiye": "Turkey", "ca": "United States of America", "california": "United States of America",
          "alaska": "United States of America", "hawaii": "United States of America", "nevada": "United States of America",
          "oregon": "United States of America", "washington": "United States of America", "idaho": "United States of America",
          "montana": "United States of America", "utah": "United States of America", "wyoming": "United States of America",
          "puerto rico": "Puerto Rico", "usa": "United States of America", "u.s.": "United States of America",
          "dr congo": "Dem. Rep. Congo", "democratic republic of the congo": "Dem. Rep. Congo", "myanmar (burma)": "Myanmar",
          "east timor": "Timor-Leste", "timor leste": "Timor-Leste", "south korea": "South Korea", "north korea": "North Korea"}
# nama negara peta -> kunci analytics/shocks.COUNTRY_CC (indeks & mata uang lokal)
_CC_KEY = {"United States of America": "united states"}


def country_of(place):
    """'23 km E of Hualien City, Taiwan' -> 'Taiwan'; 'Izu Islands, Japan region' -> 'Japan'; tanpa koma -> None."""
    s = str(place or "").strip()
    if "," not in s:
        return None
    c = s.rsplit(",", 1)[1].strip()
    c = re.sub(r"\s+region$", "", c, flags=re.I).strip()
    if not c:
        return None
    return _ALIAS.get(c.lower(), c)


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def parse(j, now=None):
    """GeoJSON USGS -> daftar gempa (terbaru dulu). Hanya jenis 'earthquake' dengan magnitudo & koordinat sah."""
    now = time.time() if now is None else now
    out, seen = [], set()
    for f in (j or {}).get("features") or []:
        if not isinstance(f, dict):
            continue
        p = f.get("properties") or {}
        g = (f.get("geometry") or {}).get("coordinates") or []
        if (p.get("type") or "earthquake") != "earthquake" or len(g) < 2:
            continue
        mag, lon, lat = _num(p.get("mag")), _num(g[0]), _num(g[1])
        t = _num(p.get("time"))
        if mag is None or lon is None or lat is None or t is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        ts = t / 1000.0
        qid = str(f.get("id") or p.get("code") or f"{lat:.2f},{lon:.2f},{int(ts)}")
        if qid in seen:
            continue
        seen.add(qid)
        url = str(p.get("url") or "")
        alert = str(p.get("alert") or "").lower() or None
        place = str(p.get("place") or "").strip()[:140]
        out.append(dict(id=qid, mag=round(mag, 1), place=place, country=country_of(place), lat=round(lat, 3), lon=round(lon, 3),
                        depth=None if len(g) < 3 or _num(g[2]) is None else round(_num(g[2]), 1), ts=ts,
                        alert=alert if alert in PAGER else None, tsunami=bool(p.get("tsunami")),
                        felt=int(p["felt"]) if _num(p.get("felt")) is not None else None,
                        link=url if url.startswith("https://" + HOST + "/") else None))
    out.sort(key=lambda q: -q["ts"])
    return out


def severity(q):
    """'CRIT' / 'HIGH' / None (lihat docstring modul)."""
    m, a, deep = q["mag"], q.get("alert"), (q.get("depth") or 0) > DEEP_KM
    if a in ("orange", "red"):
        return "CRIT"
    if a == "yellow":
        return "CRIT" if m >= 7.0 else "HIGH"
    if a == "green" or deep:
        return "HIGH" if m >= 7.0 else None
    return "CRIT" if m >= 7.0 else "HIGH" if m >= MIN_SHOCK else None


def title_of(q):
    return f"Gempa M{q['mag']:.1f} — {q['place'] or 'lokasi tidak disebut'} (USGS)"


def as_shocks(qs, now=None, hours=WINDOW_H):
    """Gempa bertingkat CRIT/HIGH -> bentuk kejadian mendadak (analytics/shocks) untuk indeks hotspot.
    Tanpa data masa depan: hanya ts <= now dan <= `hours` jam."""
    now = time.time() if now is None else now
    out = []
    for q in qs or []:
        if q["ts"] > now or now - q["ts"] > hours * 3600:
            continue
        sev = severity(q)
        if not sev:
            continue
        t = title_of(q)
        out.append(dict(type="DISASTER", sub="QUAKE", half_life_h=HALF_LIFE_H, sev=sev, title=t, titles=[t], place=None,
                        cc=_cc(q.get("country")), country=q.get("country"), lat=q["lat"], lon=q["lon"], ts=q["ts"], last_ts=q["ts"],
                        n=1, sources=["USGS"], link=q.get("link"), geo_only=True, near_x=NEAR_X, mag=q["mag"]))
    return out


def _cc(country):
    if not country:
        return None
    from ..analytics import shocks as SH
    return SH.COUNTRY_CC.get(_CC_KEY.get(country, country).lower())


@cached(TTL, persist=True, stale_ok=6 * 3600)
async def recent():
    """Gempa M4.5+ 24 jam terakhir (USGS)."""
    j = await get_json(URL, retries=1, quiet=True)
    return parse(j)


_bg = {"task": None}


async def _refresh():
    try:
        await recent()
    except Exception:
        pass


def latest(min_mag=MIN_SHOW, now=None, hours=WINDOW_H):
    """Gempa dari cache TANPA menunggu jaringan (pengambilan berjalan di latar; hasilnya dipakai pada hitungan berikut).
    Dipanggil dari event loop (endpoint / hotspot). Sumber mati -> daftar kosong, terminal tetap jalan."""
    now = time.time() if now is None else now
    val, _ts = recent.peek()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    t = _bg["task"]
    if loop is not None and (t is None or t.done() or t.get_loop() is not loop):
        _bg["task"] = loop.create_task(_refresh())
    return [q for q in (val or []) if q["mag"] >= min_mag and q["ts"] <= now and now - q["ts"] <= hours * 3600]


def brief(q, zone=None):
    """Bentuk ringkas untuk UI (globe / feed GEO)."""
    return dict(id=q["id"], mag=q["mag"], place=q["place"], country=q.get("country"), lat=q["lat"], lon=q["lon"], depth=q.get("depth"),
                ts=q["ts"], alert=q.get("alert"), alert_id=PAGER_ID.get(q.get("alert") or ""), tsunami=q.get("tsunami"), felt=q.get("felt"),
                sev=severity(q), link=q.get("link"), zone=zone)
