"""CCTV & WEBCAM RESMI MULTI-SUMBER (gratis, TANPA key) — melengkapi webcam YouTube/Windy agar menu LIVE CAM & globe GEO
punya kamera publik yang lebih rapat di banyak negara.

Hanya kamera yang DIPUBLIKASIKAN PEMILIKNYA (dinas perhubungan / operator jalan / badan cuaca) lewat API data terbuka.
Tidak pernah memakai daftar kamera tak-terlindungi (mis. insecam) atau perangkat pribadi.

Sumber (urut negara):                                                    gambar diperbarui sumber
  GB  TfL JamCams London            api.tfl.gov.uk/Place/Type/JamCam          +-5 menit (klip 10 dtk tersedia)
  SG  LTA Singapura                 api.data.gov.sg/v1/transport/traffic-images  +-1 menit
  FI  Fintraffic / Digitraffic      tie.digitraffic.fi/api/weathercam/v1/stations  +-10 menit (CC BY 4.0)
  HK  Transport Department HK       static.data.gov.hk/td/traffic-snapshot-images  +-2 menit
  US  NYC DOT (New York)            webcams.nyctmc.org/api/cameras            +-beberapa detik
  US  Caltrans (California, D1-12)  cwwp2.dot.ca.gov/data/dN/cctv/cctvStatusDNN.json  +-1-5 menit (+HLS)
  CA  DriveBC (British Columbia)    images.drivebc.ca/webcam/api/v1/webcams   +-5 menit
  CA  511 Ontario                   511on.ca/api/v2/get/cameras               +-5 menit
  CA  511 Alberta                   511.alberta.ca/api/v2/get/cameras         +-5 menit
  NZ  NZTA / Waka Kotahi            trafficnz.info/service/traffic/rest/4/cameras/all  +-1-5 menit
  DE  Autobahn GmbH                 verkehr.autobahn.de/o/autobahn/<jalan>/services/webcam
  dunia  OpenStreetMap (tautan)     overpass-api.de — titik ber-tag webcam publik (tautan ke halaman pemilik; tidak di-embed)

Gambar CCTV diambil SERVER (proxy, /api/camsnap?id=...) hanya dari host resmi sumbernya (daftar putih per sumber; id kamera
-> URL dari data sumber, bukan dari browser -> tidak bisa dipakai mengambil URL lain). Hemat: satu gambar per kamera di-cache
beberapa detik, berapa pun penonton. Semua sumber opsional (gagal -> dilewati, tidak dihitung "sumber bermasalah").
Format diambil dari dokumentasi resmi tiap sumber; BELUM diuji ke situs aslinya (lingkungan pengembangan memblokir semuanya).
"""
import asyncio
import contextlib
import math
import re
import time
from urllib.parse import urlparse

from lxml import etree

from .. import health
from .. import http as H

HDR = {"User-Agent": "MarketTerminal/1.0 (open-data client)", "Accept": "application/json, application/xml;q=0.9, */*;q=0.5"}
_XML = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, recover=True)
INDEX_TTL = 6 * 3600
SNAP_TTL = 8                    # detik: gambar yang sama dipakai bersama semua penonton
SNAP_MAX = 2_500_000            # byte
_RE_ID = re.compile(r"[^A-Za-z0-9_.\-]")

# id: (nama, negara cc, label negara, region, halaman resmi, atribusi, host gambar yang diizinkan, detik refresh tipikal)
SOURCES = {
    "tfl": ("TfL JamCams", "GB", "United Kingdom", "EU", "https://tfl.gov.uk/traffic/status/", "Powered by TfL Open Data",
            ("s3-eu-west-1.amazonaws.com", "jamcams.tfl.gov.uk"), 60),
    "sg": ("LTA Singapura", "SG", "Singapore", "AS", "https://onemotoring.lta.gov.sg/content/onemotoring/home/driving/traffic_information/traffic-cameras.html",
           "LTA / data.gov.sg (Singapore Open Data Licence)", ("images.data.gov.sg",), 30),
    "fi": ("Fintraffic Digitraffic", "FI", "Finland", "EU", "https://liikennetilanne.fintraffic.fi/", "Fintraffic / digitraffic.fi, CC BY 4.0",
           ("weathercam.digitraffic.fi",), 120),
    "hk": ("Transport Dept. Hong Kong", "HK", "Hong Kong", "AS", "https://www.td.gov.hk/en/transport_in_hong_kong/its/",
           "Transport Department HKSAR (DATA.GOV.HK)", ("tdcctv.data.one.gov.hk",), 60),
    "nyc": ("NYC DOT", "US", "United States", "AM", "https://webcams.nyctmc.org/", "NYC Department of Transportation",
            ("webcams.nyctmc.org",), 10),
    "ca": ("Caltrans", "US", "United States", "AM", "https://quickmap.dot.ca.gov/", "Caltrans (California DOT)", ("cwwp2.dot.ca.gov",), 60),
    "bc": ("DriveBC", "CA", "Canada", "AM", "https://www.drivebc.ca/", "DriveBC, Open Government Licence – British Columbia",
           ("images.drivebc.ca",), 120),
    "on": ("511 Ontario", "CA", "Canada", "AM", "https://511on.ca/", "511 Ontario (Ministry of Transportation)", ("511on.ca",), 120),
    "ab": ("511 Alberta", "CA", "Canada", "AM", "https://511.alberta.ca/", "511 Alberta", ("511.alberta.ca",), 120),
    "nz": ("NZTA Waka Kotahi", "NZ", "New Zealand", "OC", "https://www.journeys.nzta.govt.nz/", "NZ Transport Agency Waka Kotahi, CC BY 4.0",
           ("www.trafficnz.info", "trafficnz.info"), 120),
    "de": ("Autobahn GmbH", "DE", "Germany", "EU", "https://verkehr.autobahn.de/", "Die Autobahn GmbH des Bundes", (".autobahn.de",), 300),
}
URLS = {
    "tfl": "https://api.tfl.gov.uk/Place/Type/JamCam",
    "sg": "https://api.data.gov.sg/v1/transport/traffic-images",
    "fi": "https://tie.digitraffic.fi/api/weathercam/v1/stations",
    "hk": "https://static.data.gov.hk/td/traffic-snapshot-images/code/Traffic_Camera_Locations_En.xml",
    "nyc": "https://webcams.nyctmc.org/api/cameras",
    "ca": "https://cwwp2.dot.ca.gov/data/d{d}/cctv/cctvStatusD{d:02d}.json",
    "bc": "https://images.drivebc.ca/webcam/api/v1/webcams",
    "on": "https://511on.ca/api/v2/get/cameras",
    "ab": "https://511.alberta.ca/api/v2/get/cameras",
    "nz": "https://www.trafficnz.info/service/traffic/rest/4/cameras/all",
    "de": "https://verkehr.autobahn.de/o/autobahn/",
}
OVERPASS = "https://overpass-api.de/api/interpreter"
for _u in list(URLS.values()) + [OVERPASS]:
    health.mark_optional(urlparse(_u.format(d=1)).netloc)
for _s in SOURCES.values():
    for _h in _s[6]:
        if not _h.startswith("."):
            health.mark_optional(_h)


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _sid(v):
    return _RE_ID.sub("", str(v or ""))[:48]


def host_ok(src, url):
    """URL gambar hanya dari host resmi sumber itu (https/http; tanpa kredensial/port aneh)."""
    try:
        u = urlparse(str(url or ""))
    except ValueError:
        return False
    if u.scheme not in ("https", "http") or not u.hostname or u.username or u.password or (u.port not in (None, 80, 443)):
        return False
    hosts = SOURCES[src][6]
    h = u.hostname.lower()
    if not any(h == x or (x.startswith(".") and h.endswith(x)) for x in hosts):
        return False
    if src == "tfl" and "jamcams" not in (h + u.path).lower():
        return False
    return True


def cam(src, nid, name, lat, lon, img=None, video=None, hls=None, page=None, extra=None):
    """Satu kamera dalam bentuk seragam; None bila koordinat/id/gambar tidak sah."""
    nid = _sid(nid)
    lat, lon = _num(lat), _num(lon)
    if not nid or lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return None
    if img and not host_ok(src, img):
        img = None
    if not img and not page:
        return None
    s = SOURCES[src]
    d = dict(id=f"cc:{src}:{nid}", src=src, name=re.sub(r"\s+", " ", str(name or nid)).strip()[:90], cc=s[1], country=s[2], region=s[3],
             lat=round(lat, 5), lon=round(lon, 5), img=img, video=video if video and host_ok(src, video) else None,
             hls=hls if hls and str(hls).startswith("https://") else None, page=page or s[4], every=s[7])
    if extra:
        d.update(extra)
    return d


# ---------------------------------------------------------------- pengurai per sumber (toleran terhadap variasi format)
def parse_tfl(j):
    out = []
    for p in j if isinstance(j, list) else []:
        if not isinstance(p, dict):
            continue
        pr = {a.get("key"): a.get("value") for a in p.get("additionalProperties") or [] if isinstance(a, dict)}
        if str(pr.get("available", "true")).lower() == "false":
            continue
        c = cam("tfl", str(p.get("id") or "").replace("JamCams_", ""), p.get("commonName"), p.get("lat"), p.get("lon"),
                img=pr.get("imageUrl"), video=pr.get("videoUrl"))
        if c and c["img"]:
            out.append(c)
    return out


def parse_sg(j):
    items = (j or {}).get("items") if isinstance(j, dict) else None
    cams = (items[0] or {}).get("cameras") if items and isinstance(items[0], dict) else None
    out = []
    for c in cams or []:
        if not isinstance(c, dict):
            continue
        loc = c.get("location") or {}
        x = cam("sg", c.get("camera_id"), f"Lalu lintas #{_sid(c.get('camera_id'))}", loc.get("latitude"), loc.get("longitude"), img=c.get("image"))
        if x and x["img"]:
            out.append(x)
    return out


def parse_fi(j):
    out = []
    for f in (j or {}).get("features") or [] if isinstance(j, dict) else []:
        if not isinstance(f, dict):
            continue
        pr = f.get("properties") or {}
        if str(pr.get("collectionStatus") or "GATHERING").upper() in ("REMOVED_PERMANENTLY", "REMOVED_TEMPORARILY"):
            continue
        presets = [p for p in pr.get("presets") or [] if isinstance(p, dict) and p.get("inCollection", True) is not False and p.get("id")]
        co = (f.get("geometry") or {}).get("coordinates") or []
        if not presets or len(co) < 2:
            continue
        pid = _sid(presets[0]["id"])
        x = cam("fi", pid, pr.get("name") or pid, co[1], co[0], img=f"https://weathercam.digitraffic.fi/{pid}.jpg")
        if x:
            out.append(x)
    return out


def _xml(text):
    if not text or "<" not in str(text):
        return None
    try:
        return etree.fromstring(str(text).encode("utf-8", "replace"), parser=_XML)
    except etree.XMLSyntaxError:
        return None


def _kids(el):
    """Anak elemen -> {nama-lokal-huruf-kecil: teks} (namespace diabaikan)."""
    out = {}
    for c in el:
        if isinstance(c.tag, str):
            out[etree.QName(c).localname.lower()] = (c.text or "").strip()
    return out


def parse_hk(text):
    root = _xml(text)
    out = []
    if root is None:
        return out
    for el in root.iter():
        if not isinstance(el.tag, str) or etree.QName(el).localname.lower() != "image":
            continue
        k = _kids(el)
        x = cam("hk", k.get("key"), " · ".join(v for v in (k.get("description"), k.get("district")) if v), k.get("latitude"), k.get("longitude"),
                img=k.get("url"))
        if x and x["img"]:
            out.append(x)
    return out


def parse_nyc(j):
    out = []
    for c in j if isinstance(j, list) else []:
        if not isinstance(c, dict) or str(c.get("isOnline", "true")).lower() == "false":
            continue
        x = cam("nyc", c.get("id"), " · ".join(v for v in (c.get("name"), c.get("area")) if v), c.get("latitude"), c.get("longitude"),
                img=c.get("imageUrl"))
        if x and x["img"]:
            out.append(x)
    return out


def parse_caltrans(j):
    out = []
    for d in (j or {}).get("data") or [] if isinstance(j, dict) else []:
        c = (d or {}).get("cctv") if isinstance(d, dict) else None
        if not isinstance(c, dict) or str(c.get("inService", "true")).lower() == "false":
            continue
        loc = c.get("location") or {}
        im = c.get("imageData") or {}
        img = (im.get("static") or {}).get("currentImageURL")
        hls = im.get("streamingVideoURL") or None
        name = " · ".join(v for v in (loc.get("locationName"), loc.get("route"), loc.get("nearbyPlace")) if v)
        x = cam("ca", f"{loc.get('district')}-{c.get('index')}", name, loc.get("latitude"), loc.get("longitude"), img=img,
                hls=hls if hls and "wzmedia.dot.ca.gov" in str(hls) else None)
        if x and x["img"]:
            out.append(x)
    return out


def parse_bc(j):
    rows = j.get("webcams") if isinstance(j, dict) else j
    out = []
    for w in rows if isinstance(rows, list) else []:
        if not isinstance(w, dict) or w.get("isOn") is False or w.get("shouldAppear") is False:
            continue
        loc = w.get("location") or {}
        links = w.get("links") or {}
        wid = w.get("id")
        img = links.get("imageDisplay") or links.get("imageThumbnail") or (f"https://images.drivebc.ca/bchighwaycam/pub/cameras/{_sid(wid)}.jpg" if wid else None)
        x = cam("bc", wid, w.get("camName") or w.get("name") or w.get("caption"), loc.get("latitude", loc.get("lat")),
                loc.get("longitude", loc.get("long", loc.get("lng"))), img=img)
        if x and x["img"]:
            out.append(x)
    return out


def parse_511(j, src):
    """Platform 511 (IBI): Ontario & Alberta. Format v2: Views[{Url, Status}], format lama: Url langsung."""
    out = []
    for c in j if isinstance(j, list) else []:
        if not isinstance(c, dict):
            continue
        img = None
        for v in c.get("Views") or []:
            if isinstance(v, dict) and v.get("Url") and str(v.get("Status") or "Enabled").lower() in ("enabled", "active", ""):
                img = v["Url"]
                break
        img = img or c.get("Url")
        name = " · ".join(v for v in (c.get("Location") or c.get("Name") or c.get("Description"), c.get("Roadway")) if v)
        x = cam(src, c.get("Id") or c.get("ID"), name, c.get("Latitude"), c.get("Longitude"), img=img)
        if x and x["img"]:
            out.append(x)
    return out


def parse_nz(text):
    root = _xml(text)
    out = []
    if root is None:
        return out
    for el in root.iter():
        if not isinstance(el.tag, str) or etree.QName(el).localname.lower() != "camera":
            continue
        k = _kids(el)
        if k.get("offline", "false").lower() == "true" or k.get("undermaintenance", "false").lower() == "true":
            continue
        x = cam("nz", k.get("id"), " · ".join(v for v in (k.get("name"), k.get("description")) if v)[:90],
                k.get("lat", k.get("latitude")), k.get("lon", k.get("longitude")), img=k.get("imageurl"))
        if x and x["img"]:
            out.append(x)
    return out


def parse_de(j, road):
    out = []
    for w in (j or {}).get("webcam") or [] if isinstance(j, dict) else []:
        if not isinstance(w, dict):
            continue
        co = w.get("coordinate") or {}
        img, link = w.get("imageurl"), w.get("linkurl")
        page = link if isinstance(link, str) and link.startswith("https://") else None
        x = cam("de", w.get("identifier"), " · ".join(v for v in (w.get("title"), w.get("subtitle")) if v) or road,
                co.get("lat"), co.get("long", co.get("lon")), img=img, page=page)
        if x:
            out.append(x)
    return out


# ---------------------------------------------------------------- pengambilan per sumber (cache 6 jam, persist)
async def _json(url, **kw):
    return (await H.fetch(url, headers=HDR, retries=1, quiet=True, timeout=25, **kw)).json()


async def _text(url, **kw):
    return (await H.fetch(url, headers=HDR, retries=1, quiet=True, timeout=25, **kw)).text


async def _load(src):
    if src == "tfl":
        return parse_tfl(await _json(URLS["tfl"]))
    if src == "sg":
        return parse_sg(await _json(URLS["sg"]))
    if src == "fi":                                          # Digitraffic meminta header identitas aplikasi (bukan kunci)
        r = await H.fetch(URLS["fi"], headers=dict(HDR, **{"Digitraffic-User": "MarketTerminal"}), retries=1, quiet=True, timeout=25)
        return parse_fi(r.json())
    if src == "hk":
        return parse_hk(await _text(URLS["hk"]))
    if src == "nyc":
        return parse_nyc(await _json(URLS["nyc"]))
    if src == "ca":
        out = []
        for d in range(1, 13):
            try:
                out += parse_caltrans(await _json(URLS["ca"].format(d=d)))
            except Exception:
                continue
            await asyncio.sleep(0.2)
        return out
    if src == "bc":
        return parse_bc(await _json(URLS["bc"], params={"format": "json"}))
    if src in ("on", "ab"):
        return parse_511(await _json(URLS[src], params={"format": "json"}), src)
    if src == "nz":
        return parse_nz(await _text(URLS["nz"]))
    if src == "de":
        roads = (await _json(URLS["de"])).get("roads") or []
        out = []
        for r in roads[:140]:
            r = _sid(r)
            if not r:
                continue
            try:
                out += parse_de(await _json(f"{URLS['de']}{r}/services/webcam"), r)
            except Exception:
                continue
            await asyncio.sleep(0.15)
        return out
    raise ValueError("sumber tidak dikenal")


_IDX = {}                       # src -> dict(ts, cams, err)
_BUSY = {}
SG_FRESH = 75                   # LTA mengganti URL gambar tiap menit: indeks SG disegarkan lebih sering


def _stale(src, now):
    e = _IDX.get(src)
    if e is None:
        return True
    ttl = SG_FRESH if src == "sg" else INDEX_TTL
    return now - e["ts"] > (ttl if e["cams"] else 900)        # gagal -> dicoba lagi 15 menit kemudian


async def refresh(src):
    try:
        cams = await _load(src)
        err = None if cams else "kosong"
    except Exception as exc:
        cams, err = None, type(exc).__name__
    old = _IDX.get(src) or {}
    if not cams and old.get("cams"):                         # pertahankan data lama bila penyegaran gagal
        cams = old["cams"]
    _IDX[src] = dict(ts=time.time(), cams=cams or [], err=err, by={c["id"]: c for c in cams or []})
    _save(src)
    return _IDX[src]


def ensure(srcs=None):
    """Mulai penyegaran latar untuk sumber yang basi (tidak menunggu). Mengembalikan sumber yang sedang dimuat."""
    now = time.time()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return []
    busy = []
    for s in srcs or SOURCES:
        t = _BUSY.get(s)
        if t is not None and not t.done():
            busy.append(s)
            continue
        if _stale(s, now):
            _restore(s)
            if _stale(s, now):
                _BUSY[s] = loop.create_task(refresh(s))
                busy.append(s)
    return busy


async def wait(srcs, timeout=10.0):
    """Tunggu (maks. `timeout` detik) penyegaran latar sumber-sumber ini selesai; tidak pernah melempar."""
    ts = [t for t in (_BUSY.get(s) for s in srcs or ()) if t is not None and not t.done()]
    if ts:
        with contextlib.suppress(Exception):
            await asyncio.wait(ts, timeout=timeout)


# ---- simpan indeks ke SQLite (start ulang terminal tidak perlu memuat ulang 11 sumber)
def _save(src):
    try:
        from .. import store
        e = _IDX[src]
        if e["cams"]:
            store.kv_set("cctv_idx_" + src, dict(ts=e["ts"], cams=e["cams"]))
    except Exception:
        pass


def _restore(src):
    if src in _IDX:
        return
    try:
        from .. import store
        d = store.kv_get("cctv_idx_" + src)
    except Exception:
        d = None
    if isinstance(d, dict) and isinstance(d.get("cams"), list) and d["cams"]:
        _IDX[src] = dict(ts=float(d.get("ts") or 0), cams=d["cams"], err=None, by={c["id"]: c for c in d["cams"]})


def all_cams():
    out = []
    for s in SOURCES:
        _restore(s)
        out += (_IDX.get(s) or {}).get("cams") or []
    return out


def get(cam_id):
    try:
        _, src, _nid = str(cam_id).split(":", 2)
    except ValueError:
        return None
    if src not in SOURCES:
        return None
    _restore(src)
    return ((_IDX.get(src) or {}).get("by") or {}).get(cam_id)


def public(c):
    s = SOURCES[c["src"]]
    return dict(id=c["id"], kind="cctv", src=c["src"], srcname=s[0], name=c["name"], cc=c["cc"], country=c["country"], region=c["region"],
                lat=c["lat"], lon=c["lon"], snap=bool(c.get("img")), video=c.get("video"), hls=c.get("hls"), page=c.get("page"),
                every=c.get("every"), attrib=s[5])


def summary():
    ensure()
    rows = []
    for k, s in SOURCES.items():
        e = _IDX.get(k) or {}
        rows.append(dict(id=k, name=s[0], cc=s[1], country=s[2], region=s[3], n=len(e.get("cams") or []), attrib=s[5], page=s[4]))
    # tanpa status hidup/mati per sumber (privasi: user tidak melihat status sumber); jumlah kamera = data
    return dict(providers=rows, total=sum(r["n"] for r in rows), countries=sorted({r["cc"] for r in rows if r["n"]}), ts=int(time.time()))


# ---------------------------------------------------------------- area (globe GEO saat diperbesar) + pencarian
def in_box(lat, lon, s, w, n, e):
    if not (s <= lat <= n):
        return False
    return (w <= lon <= e) if w <= e else (lon >= w or lon <= e)        # melintasi garis tanggal


def area(s, w, n, e, limit=300, extra=()):
    """Kamera di dalam kotak (CCTV resmi + `extra` = titik katalog lain). Lebih dari `limit` -> dikelompokkan per sel grid
    (cluster: jumlah + titik tengah) supaya globe tetap ringan."""
    pts = [c for c in all_cams() if in_box(c["lat"], c["lon"], s, w, n, e)]
    pts += [x for x in extra if in_box(x["lat"], x["lon"], s, w, n, e)]
    if len(pts) <= limit:
        return dict(cams=[public(c) if c.get("src") in SOURCES else c for c in pts], clusters=[])
    span = max(n - s, ((e - w) % 360) or 360)
    cell = max(span / 18.0, 0.02)
    groups = {}
    for c in pts:
        groups.setdefault((int(c["lat"] // cell), int(c["lon"] // cell)), []).append(c)
    singles, clusters = [], []
    for g in groups.values():
        if len(g) == 1:
            singles.append(g[0])
        else:
            clusters.append(dict(lat=round(sum(c["lat"] for c in g) / len(g), 4), lon=round(sum(c["lon"] for c in g) / len(g), 4), n=len(g),
                                 srcs=sorted({c.get("src", "yt") for c in g})[:4]))
    return dict(cams=[public(c) if c.get("src") in SOURCES else c for c in singles[:limit]], clusters=clusters)


def search(q, limit=60):
    q = str(q or "").strip().lower()
    if len(q) < 2:
        return []
    out = []
    for c in all_cams():
        if q in (c["name"] + " " + c["country"] + " " + SOURCES[c["src"]][0]).lower():
            out.append(public(c))
            if len(out) >= limit:
                break
    return out


# ---------------------------------------------------------------- proxy gambar (snapshot)
_SNAP = {}                       # id -> (ts, bytes, ctype)
_SNAP_LOCK = {}


async def _fetch_img(url):
    r = await H.fetch(url, headers={"User-Agent": HDR["User-Agent"], "Accept": "image/*"}, retries=0, quiet=True, timeout=10)
    return r.content, (r.headers.get("content-type") or "").split(";")[0].strip().lower()


async def snapshot(cam_id):
    """Gambar terbaru satu kamera -> (bytes, content-type). Hanya dari host resmi sumbernya. Gagal -> ValueError."""
    c = get(cam_id)
    if c is None:
        ensure([str(cam_id).split(":")[1]] if str(cam_id).count(":") >= 2 else None)
        raise ValueError("kamera tidak dikenal")
    if c["src"] == "sg" and _stale("sg", time.time()):     # URL gambar SG berganti tiap menit
        ensure(["sg"])
    now = time.time()
    hit = _SNAP.get(cam_id)
    if hit and now - hit[0] < SNAP_TTL:
        return hit[1], hit[2]
    lock = _SNAP_LOCK.setdefault(cam_id, asyncio.Lock())
    async with lock:
        hit = _SNAP.get(cam_id)
        if hit and time.time() - hit[0] < SNAP_TTL:
            return hit[1], hit[2]
        url = c.get("img")
        if not url or not host_ok(c["src"], url):
            raise ValueError("kamera ini hanya punya tautan halaman (tanpa gambar)")
        body, ct = await _fetch_img(url)
        if ct not in ("image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif") or not body or len(body) > SNAP_MAX:
            raise ValueError("bukan gambar")
        _SNAP[cam_id] = (time.time(), body, ct)
        if len(_SNAP) > 400:                               # buang yang paling lama
            for k, _v in sorted(_SNAP.items(), key=lambda kv: kv[1][0])[:100]:
                _SNAP.pop(k, None)
                _SNAP_LOCK.pop(k, None)
        return body, ct


# ---------------------------------------------------------------- OpenStreetMap: tautan webcam publik (seluruh dunia)
_BAD_HOST = re.compile(r"(^|\.)(insecam|opentopia|camhacker|camvista-hack|shodan|lookcam)\.", re.I)
_BAD_PATH = re.compile(r"(cgi-bin|axis-cgi|mjpg|/view/index\.shtml|/video\.cgi|/snapshot\.cgi|viewer/live)", re.I)
_IPHOST = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$|^\[?[0-9a-f:]+\]?$", re.I)


def safe_link(url):
    """Tautan webcam publik yang wajar: domain bernama (bukan IP mentah perangkat), port standar, bukan agregator kamera
    tak-terlindungi, bukan antarmuka perangkat (cgi/mjpg)."""
    try:
        u = urlparse(str(url or "").strip())
    except ValueError:
        return None
    if u.scheme not in ("https", "http") or not u.hostname or u.username or u.password or u.port not in (None, 80, 443):
        return None
    if _IPHOST.match(u.hostname) or _BAD_HOST.search(u.hostname + ".") or _BAD_PATH.search(u.path + "?" + (u.query or "")):
        return None
    return u.geturl()[:300]


def parse_osm(j):
    out = []
    for el in (j or {}).get("elements") or [] if isinstance(j, dict) else []:
        if not isinstance(el, dict):
            continue
        tg = el.get("tags") or {}
        link = next((safe_link(tg.get(k)) for k in ("contact:webcam", "webcam", "url", "website", "contact:website") if safe_link(tg.get(k))), None)
        lat, lon = _num(el.get("lat", (el.get("center") or {}).get("lat"))), _num(el.get("lon", (el.get("center") or {}).get("lon")))
        if not link or lat is None or lon is None:
            continue
        name = tg.get("name") or tg.get("description") or urlparse(link).hostname
        out.append(dict(id=f"osm:{_sid(el.get('type', 'n'))[:1]}{_sid(el.get('id'))}", kind="link", src="osm", srcname="OpenStreetMap",
                        name=str(name)[:90], lat=round(lat, 5), lon=round(lon, 5), page=link, attrib="© OpenStreetMap contributors (ODbL)"))
    return out


def osm_query(s, w, n, e):
    bb = f"{s:.3f},{w:.3f},{n:.3f},{e:.3f}"
    return (f'[out:json][timeout:20];(node["contact:webcam"]({bb});node["webcam"]({bb});'
            f'node["surveillance"="webcam"]({bb});node["tourism"="viewpoint"]["contact:webcam"]({bb}););out center 250;')


@H.cached(24 * 3600, stale_ok=7 * 86400)
async def osm_tile(ts, tw):
    """Tautan webcam OSM untuk satu ubin 2x2 derajat (cache 24 jam)."""
    s, w = ts * 2.0, tw * 2.0
    r = await H.fetch(OVERPASS, method="POST", data={"data": osm_query(s, w, s + 2, w + 2)}, headers=HDR, retries=0, quiet=True, timeout=30)
    return parse_osm(r.json())


async def osm_area(s, w, n, e, max_tiles=6):
    """Tautan OSM di kotak (hanya saat sangat diperbesar: maks. 6 ubin 2 derajat per permintaan)."""
    tiles = [(a, b) for a in range(int(math.floor(s / 2)), int(math.floor(n / 2)) + 1)
             for b in range(int(math.floor(w / 2)), int(math.floor(e / 2)) + 1)]
    if len(tiles) > max_tiles:
        return None
    out = []
    for a, b in tiles:
        try:
            out += [x for x in await osm_tile(a, b) if in_box(x["lat"], x["lon"], s, w, n, e)]
        except Exception:
            continue
    return out
