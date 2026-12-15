"""LIVE CAM: webcam publik di seluruh dunia (semua negara) - GRATIS, tanpa API key.

Cara kerja (per titik webcam di katalog providers/livecat.SPOTS, dimuat HANYA saat dibutuhkan):
  1. Video awal katalog (bila ada) dicek lewat halaman watch YouTube: masih LIVE dan boleh diputar di website lain?
  2. Pencarian YouTube dengan filter "Live" untuk tempat itu ("<kota> <negara> live cam") -> siaran webcam yang sedang
     live sekarang. ID siaran webcam sering berganti (stream dimulai ulang), jadi pencarian membuat katalog selalu segar.
  3. Opsional: WINDY_API_KEY di .env -> webcam Windy di sekitar titik itu (gambar live + timelapse), pelengkap tempat yang
     tidak punya siaran YouTube. Tanpa kunci, fitur ini mati tanpa error.

Batas sopan: pencarian di-cache 30 menit per tempat, maksimal 1 permintaan YouTube bersamaan dari modul ini dengan jeda
minimal antar permintaan. Server hanya menyusun URL dari ID katalog / ID video tervalidasi (regex), tidak pernah URL bebas.
"""
import asyncio
import json
import os
import re
import time
from urllib.parse import quote_plus

from .. import cpu, health
from .. import http as H
from . import livecat as C
from . import livetv as TV

YT = TV.YT
SEARCH_TTL = int(os.getenv("LIVECAM_TTL", "1800") or 1800)
WATCH_TTL = 1200
SPOT_TTL = 900
GAP_S = 1.2                    # jeda minimal antar permintaan YouTube dari modul ini
SP_LIVE = "EgJAAQ%3D%3D"       # parameter filter hasil pencarian YouTube: hanya siaran LIVE
MAX_CANDS = 6
WINDY = "https://api.windy.com/webcams/api/v3/webcams"
RE_WEBCAM_ID = re.compile(r"^\d{6,14}$")
RE_PLAYER = re.compile(r"^https://webcams\.windy\.com/webcams/(?:public/)?embed/player/\d{6,14}/(?:live|day|month|year|lifetime)/?$")

for _u in ("api.windy.com",):
    health.mark_optional(_u)

# judul yang tampak seperti webcam vs. bukan webcam (siaran berita, game, musik ...)
CAM_RX = re.compile(r"(live ?cam|webcam|web cam|\bcam\b|camera|live view|\b4k\b|24/7|cctv|skyline|harbou?r|\bport\b|beach|street|walk|view of|"
                    r"panorama|cityscape|traffic|canal|bridge|square|plaza|tower|strait|bosphorus|marina)", re.I)
NOT_CAM = re.compile(r"(\bnews\b|breaking|press conference|gameplay|gaming|minecraft|fortnite|roblox|\bmusic\b|lofi|lo-fi|radio|podcast|sermon|"
                     r"\bmass\b|church service|bingo|casino|asmr|sleep|study|relax(?:ing)? music|karaoke|concert)", re.I)

_gate = {"lock": None, "last": 0.0}
_dead = {}                     # spot id -> waktu terakhir tidak ditemukan siaran (dipakai hotspot auto: lewati titik kosong)


def windy_key():
    return (os.getenv("WINDY_API_KEY") or "").strip()


async def _yt(url, params=None):
    """Satu permintaan ke YouTube dengan jeda sopan (maks. 1 bersamaan dari modul ini)."""
    if _gate["lock"] is None:
        _gate["lock"] = asyncio.Lock()
    async with _gate["lock"]:
        wait = GAP_S - (time.time() - _gate["last"])
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            return await H.fetch(url, params=params, headers=TV.HEADERS, retries=1)
        finally:
            _gate["last"] = time.time()


# ------------------------------------------------------------------------------------------------ pengurai (thread parse)
def _json_after(text, marker):
    """Objek JSON yang ditetapkan setelah `marker` (mis. 'ytInitialData = {'), dipindai dengan penghitung kurung."""
    i = text.find(marker)
    if i < 0:
        return None
    i = text.find("{", i)
    if i < 0:
        return None
    depth, ins, esc = 0, False, False
    for j in range(i, min(len(text), i + 6_000_000)):
        ch = text[j]
        if ins:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                ins = False
            continue
        if ch == '"':
            ins = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[i:j + 1])
                except ValueError:
                    return None
    return None


def _txt(node):
    if not isinstance(node, dict):
        return ""
    if "simpleText" in node:
        return str(node.get("simpleText") or "")
    return "".join(str(r.get("text") or "") for r in node.get("runs") or [] if isinstance(r, dict))


def _renderers(node, out, depth=0):
    if depth > 60 or len(out) >= 80:
        return
    if isinstance(node, dict):
        vr = node.get("videoRenderer")
        if isinstance(vr, dict) and vr.get("videoId"):
            out.append(vr)
        for v in node.values():
            if isinstance(v, (dict, list)):
                _renderers(v, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            if isinstance(v, (dict, list)):
                _renderers(v, out, depth + 1)


def _viewers(s):
    m = re.search(r"([\d.,\s]+)\s*(?:watching|menonton|ditonton)", s or "", re.I)
    if not m:
        return None
    d = re.sub(r"[^\d]", "", m.group(1))
    return int(d) if d else None


def _is_live(vr):
    for b in vr.get("badges") or []:
        mb = (b or {}).get("metadataBadgeRenderer") or {}
        if "LIVE" in str(mb.get("style", "")).upper() or str(mb.get("label", "")).upper() == "LIVE":
            return True
    for o in vr.get("thumbnailOverlays") or []:
        ts = (o or {}).get("thumbnailOverlayTimeStatusRenderer") or {}
        if str(ts.get("style", "")).upper() == "LIVE":
            return True
    return "watching" in _txt(vr.get("viewCountText")).lower() and not vr.get("lengthText")


def parse_search(text, n=12):
    """Halaman hasil pencarian YouTube -> [dict(video, title, channel, live, viewers)] (urut sesuai halaman)."""
    text = text or ""
    if "consent.youtube.com" in text[:4000] and "ytInitialData" not in text:
        raise ValueError("halaman persetujuan YouTube (consent)")
    data = _json_after(text, "ytInitialData")
    out, seen = [], set()
    if data is not None:
        rs = []
        _renderers(data, rs)
        for vr in rs:
            vid = vr.get("videoId") or ""
            if not TV.RE_VID.match(vid) or vid in seen:
                continue
            seen.add(vid)
            chan = _txt(vr.get("ownerText")) or _txt(vr.get("longBylineText")) or _txt(vr.get("shortBylineText"))
            out.append(dict(video=vid, title=_txt(vr.get("title")).strip(), channel=chan.strip() or None, live=_is_live(vr),
                            viewers=_viewers(_txt(vr.get("viewCountText")))))
            if len(out) >= n:
                break
        return out
    # cadangan kasar bila struktur JSON tidak terbaca: videoId + judul terdekat
    for m in re.finditer(r'"videoRenderer"\s*:\s*\{\s*"videoId"\s*:\s*"([A-Za-z0-9_-]{11})"', text):
        vid = m.group(1)
        if vid in seen:
            continue
        seen.add(vid)
        chunk = text[m.end():m.end() + 4000]
        t = re.search(r'"title"\s*:\s*\{\s*"runs"\s*:\s*\[\s*\{\s*"text"\s*:\s*"((?:[^"\\]|\\.){1,200})"', chunk)
        title = json.loads('"' + t.group(1) + '"') if t else ""
        live = "BADGE_STYLE_TYPE_LIVE_NOW" in chunk or '"style":"LIVE"' in chunk
        out.append(dict(video=vid, title=title, channel=None, live=live, viewers=None))
        if len(out) >= n:
            break
    return out


def cam_like(title):
    t = title or ""
    return bool(CAM_RX.search(t)) and not NOT_CAM.search(t)


def rank_results(res, spot, n=MAX_CANDS):
    """Hasil pencarian -> kandidat webcam: hanya yang LIVE, judul mirip webcam dulu, lalu yang menyebut tempatnya."""
    city = (spot.get("name") or "").split("·")[0].strip().lower()
    good, okay = [], []
    for r in res:
        if not r.get("live"):
            continue
        t = r.get("title") or ""
        if NOT_CAM.search(t):
            continue
        row = dict(vid=r["video"], title=t or None, channel=r.get("channel"), viewers=r.get("viewers"), src="cari")
        (good if cam_like(t) else okay if city and city in t.lower() else []).append(row)
    good.sort(key=lambda r: -(r.get("viewers") or 0))
    return (good + okay)[:n]


# ------------------------------------------------------------------------------------------------ pengambilan
@H.cached(SEARCH_TTL, stale_ok=6 * 3600)
async def search(q):
    """Siaran LIVE di YouTube untuk kueri bebas (hanya dipanggil dengan kueri katalog / tempat tervalidasi)."""
    q = re.sub(r"\s+", " ", (q or "").strip())[:120]
    if len(q) < 3:
        raise ValueError("kueri terlalu pendek")
    r = await _yt(f"{YT}/results?search_query={quote_plus(q)}&sp={SP_LIVE}")
    return await cpu.parse(parse_search, r.text, 15)


@H.cached(WATCH_TTL, stale_ok=6 * 3600)
async def watch(vid):
    """Status satu video: LIVE? boleh di-embed? (halaman watch, pengurai yang sama dengan LIVE NEWS TV)."""
    if not TV.RE_VID.match(vid or ""):
        raise ValueError("ID video tidak valid")
    r = await _yt(f"{YT}/watch", params={"v": vid})
    return await cpu.parse(TV.parse_live_page, r.text)


def parse_windy(d):
    """Respons Windy Webcams API v3 -> [dict(id, title, city, player, image, live)] (URL pemutar divalidasi)."""
    out = []
    for w in (d or {}).get("webcams") or []:
        wid = str(w.get("webcamId") or w.get("id") or "")
        if not RE_WEBCAM_ID.match(wid):
            continue
        pl = w.get("player") or {}
        player = next((pl.get(k) for k in ("live", "day", "month", "year", "lifetime") if isinstance(pl.get(k), str) and RE_PLAYER.match(pl.get(k))), None)
        img = ((w.get("images") or {}).get("current") or {})
        image = img.get("preview") or img.get("thumbnail")
        if image and not str(image).startswith("https://"):
            image = None
        loc = w.get("location") or {}
        if not player and not image:
            continue
        la, lo = loc.get("latitude"), loc.get("longitude")
        out.append(dict(id=wid, title=(w.get("title") or "").strip()[:120] or None, city=loc.get("city"), player=player, image=image,
                        live=bool(isinstance(pl.get("live"), str) and pl.get("live") == player),
                        lat=float(la) if isinstance(la, (int, float)) else None, lon=float(lo) if isinstance(lo, (int, float)) else None))
    return out


@H.cached(6 * 3600, stale_ok=24 * 3600)
async def windy_near(lat, lon, radius=40, limit=8):
    key = windy_key()
    if not key:
        return []
    r = await H.fetch(WINDY, params={"nearby": f"{float(lat):.3f},{float(lon):.3f},{int(radius)}", "limit": int(limit), "include": "location,images,player"},
                      headers={"x-windy-api-key": key, "Accept": "application/json"}, retries=1)
    return parse_windy(r.json())


NEAR_KM = 400                  # cadangan: titik tanpa siaran live -> siaran titik katalog terdekat dalam radius ini
NEAR_SEARCH = 3                # maks. pencarian YouTube tambahan per resolve untuk cadangan itu (sopan ke YouTube)


def _km(a, b):
    import math
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(x)))


async def _nearby(s):
    """Titik yang sedang TANPA siaran live (mis. Fujairah: pencarian YouTube 0 hasil) -> siaran dari titik katalog TERDEKAT
    (<= NEAR_KM) yang punya siaran. Hasil cache titik lain dipakai lebih dulu (tanpa jaringan); pencarian baru paling banyak
    NEAR_SEARCH. Judul diberi nama tempat & jaraknya supaya jelas ini kamera SEKITAR, bukan kamera titik itu sendiri."""
    near = sorted(((_km(s, o), o) for o in C.SPOTS if o["id"] != s["id"]), key=lambda x: x[0])
    searched = 0
    for d, o in near:
        if d > NEAR_KM:
            break
        st = peek(o["id"]) or {}
        cands = [c for c in st.get("cands") or [] if c.get("src") != "sekitar"]
        if not cands and searched < NEAR_SEARCH:
            searched += 1
            try:
                cands = rank_results(await search(o["q"]), o)
            except Exception:
                cands = []
        if cands:
            tag = f"{o['name'].split('·')[0].strip()} ±{d:.0f} km"
            return [dict(c, src="sekitar", near=o["id"], km=round(d), title=f"[{tag}] {c.get('title') or ''}".strip()) for c in cands[:3]]
    return []


@H.cached(SPOT_TTL, stale_ok=6 * 3600)
async def resolve(spot_id):
    """Kandidat siaran untuk satu titik webcam: video katalog yang masih live + hasil pencarian live terbaru (+ Windy)."""
    s = C.SPOT.get(spot_id)
    if not s:
        raise ValueError("titik webcam tidak dikenal")
    cands, errs = [], []
    for vid in s["vids"][:3]:
        try:
            st = await watch(vid)
        except Exception as exc:
            errs.append(type(exc).__name__)
            continue
        if st.get("state") == "live" and st.get("embed") is not False:
            cands.append(dict(vid=vid, title=st.get("title"), channel=st.get("author"), viewers=None, src="katalog"))
    try:
        res = await search(s["q"])
        known = {c["vid"] for c in cands}
        cands += [c for c in rank_results(res, s) if c["vid"] not in known]
    except Exception as exc:
        errs.append(f"{type(exc).__name__}: {str(exc)[:80]}")
    windy = []
    if windy_key():
        try:
            windy = await windy_near(s["lat"], s["lon"])
        except Exception as exc:
            errs.append(f"windy {type(exc).__name__}")
    now = int(time.time())
    own = bool(cands or windy)
    if own:
        _dead.pop(spot_id, None)
    elif not errs:
        _dead[spot_id] = now           # hotspot otomatis tetap melewati titik tanpa siaran sendiri (tidak berubah)
    if not own:
        try:
            cands = await _nearby(s)
        except Exception as exc:
            errs.append(f"sekitar {type(exc).__name__}")
    return dict(id=spot_id, cands=cands[:MAX_CANDS], windy=windy[:6], checked=now, error="; ".join(errs) if errs and not cands else None)


# ---- tempat bebas (kota / kawasan mana pun di dunia, di luar katalog): pencarian siaran LIVE YouTube "<tempat> live cam"
_RE_Q = re.compile(r"[^\w\s,.'()\-]", re.U)
_FIND = {"win": [], "max": 60, "span": 600}        # batas sopan seluruh server: maks. 60 pencarian bebas / 10 menit


def clean_place(q):
    """Nama tempat dari pengguna -> teks aman (huruf/angka/spasi/tanda baca dasar, 3-60 karakter) atau None."""
    q = re.sub(r"\s+", " ", _RE_Q.sub(" ", str(q or ""))).strip(" ,.-")[:60].strip()
    return q if len(q) >= 3 else None


async def find(q):
    """Siaran webcam LIVE di tempat bebas. Bentuk hasil sama dengan spot() agar layar webcam memakainya apa adanya."""
    place = clean_place(q)
    if not place:
        raise ValueError("nama tempat minimal 3 huruf")
    query = place if re.search(r"\b(cam|webcam|cctv)\b", place, re.I) else place + " live cam"
    now = time.time()
    _FIND["win"] = [t for t in _FIND["win"] if now - t < _FIND["span"]]
    if len(_FIND["win"]) >= _FIND["max"]:
        raise ValueError("terlalu banyak pencarian tempat; coba lagi beberapa menit lagi")
    _FIND["win"].append(now)
    try:
        cands = rank_results(await search(query), {"name": place})
        err = None
    except Exception as exc:
        cands, err = [], f"{type(exc).__name__}"
    return dict(id="q:" + place, name=place, cc=None, country=None, region=None, cands=cands, windy=[], checked=int(now),
                error=err if not cands else None, search_url=f"{YT}/results?search_query={quote_plus(query)}&sp={SP_LIVE}")


def dead_spots(max_age=3 * 3600):
    """Titik yang pada pengecekan terakhir (<= max_age) tidak punya siaran sama sekali."""
    now = time.time()
    return {k for k, t in _dead.items() if now - t <= max_age}


def peek(spot_id):
    """Status terakhir dari cache (tanpa jaringan) atau None. H.cached.peek -> (nilai, waktu)."""
    try:
        val, _ts = resolve.peek(spot_id)
    except Exception:
        return None
    return val if isinstance(val, dict) else None


def spot_public(s, state=None):
    out = {k: s[k] for k in ("id", "name", "cc", "country", "region", "lat", "lon", "tags")}
    if state:
        out["n"] = len(state.get("cands") or []) + len(state.get("windy") or [])
    return out


def catalog():
    """Katalog lengkap untuk browser webcam: region -> negara -> titik (tanpa jaringan)."""
    spots = [spot_public(s, peek(s["id"])) for s in C.SPOTS]
    countries = [dict(cc=c["cc"], name=c["name"], region=c["region"], n=sum(1 for s in C.SPOTS if s["cc"] == c["cc"])) for c in C.COUNTRIES]
    return dict(regions=[dict(id=r, name=n) for r, n in C.REGIONS], countries=countries, spots=spots, windy=bool(windy_key()),
                total=len(spots), n_countries=len(countries))


async def spot(spot_id):
    """Satu titik + kandidat siarannya (tidak pernah melempar error untuk titik yang dikenal)."""
    s = C.SPOT.get(spot_id)
    if not s:
        raise ValueError("titik webcam tidak dikenal")
    try:
        st = await resolve(spot_id)
    except Exception as exc:
        st = dict(id=spot_id, cands=[], windy=[], checked=int(time.time()), error=f"{type(exc).__name__}: {str(exc)[:100]}")
    return dict(spot_public(s), **{k: v for k, v in st.items() if k != "id"},
                search_url=f"{YT}/results?search_query={quote_plus(s['q'])}&sp={SP_LIVE}")
