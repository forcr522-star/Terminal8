"""LIVE NEWS TV (menu DASHBOARD): siaran langsung / video terbaru channel berita ekonomi besar di YouTube.

GRATIS, tanpa API key & tanpa akun:
  1. https://www.youtube.com/channel/<id>/live (atau /@handle/live) -> bila channel sedang LIVE, halaman itu adalah halaman
     video siarannya: ID video, judul, status live, dan boleh-tidaknya diputar di website lain (playableInEmbed).
  2. Tidak live -> feed RSS publik channel (https://www.youtube.com/feeds/videos.xml?channel_id=<id>): video terbaru
     (Shorts dibuang) sebagai cadangan "VIDEO TERBARU".
Pemutar di browser memakai embed resmi YouTube (IFrame API) - juga gratis.

Keamanan: server hanya mengambil URL www.youtube.com yang disusun dari ID channel / handle yang tervalidasi (regex),
tidak pernah URL bebas dari pengguna.
"""
import asyncio
import calendar
import html
import os
import re
import time

import feedparser

from .. import cpu, health
from .. import http as H

YT = "https://www.youtube.com"
HEADERS = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9",
           # lewati halaman persetujuan cookie (consent.youtube.com) yang muncul untuk alamat IP Eropa
           "Cookie": "CONSENT=YES+cb.20240101-00-p0.en+FX+000; SOCS=CAI"}
LIVE_TTL = int(os.getenv("LIVETV_TTL", "900") or 900)       # detik antar pemeriksaan status live per channel
RSS_TTL = 1800

# Channel berita ekonomi/bisnis besar. live=True: biasanya siaran 24 jam / harian; selain itu sering menyiarkan liputan pasar
# langsung, dan bila tidak live ditampilkan video terbarunya. Urutan = urutan tampil; DEFAULT = 4 layar pertama.
CHANNELS = [
    dict(id="bloomberg", name="Bloomberg Television", cid="UCIALMKvObZNtJ6AmdCLP7Lg", handle="markets", region="GLOBAL", lang="en",
         desc="Bloomberg TV: pasar global, bank sentral, ekonomi (siaran langsung harian)"),
    dict(id="yahoo", name="Yahoo Finance", cid="UCEAZeUIeJs0IjQiqTCdVSIg", handle="YahooFinance", region="US", lang="en",
         desc="Liputan pasar saham AS langsung saat jam bursa"),
    dict(id="cnbc", name="CNBC Television", cid="UCrp_UI8XtuYfpiqluWLD7Lw", handle="CNBCtelevision", region="US", lang="en",
         desc="CNBC: Wall Street, The Fed, laporan keuangan"),
    # handle lama @CNBCIndonesia sudah tidak ada (HTTP 404 berulang); kanal resmi = @CNBC_ID (dicek 10 Des 2026, 2,9 jt pelanggan)
    dict(id="cnbcid", name="CNBC Indonesia", cid="UCGN9JsnkvK05v2lnTI_-uGA", handle="CNBC_ID", region="ID", lang="id",
         desc="CNBC Indonesia: IHSG, rupiah, Bank Indonesia"),
    dict(id="reuters", name="Reuters", cid="UChqUTb7kYRX8-EiaN3XFrSQ", handle="Reuters", region="GLOBAL", lang="en",
         desc="Reuters: berita ekonomi & geopolitik dunia"),
    dict(id="cnbctv18", name="CNBC-TV18", cid="UCmRbHAgG2k2vDUvb3xsEunQ", handle="cnbctv18", region="IN", lang="en",
         desc="CNBC-TV18: siaran bisnis 24 jam (Asia/India)"),
    dict(id="sky", name="Sky News", cid="UCoMdktPbSTixAyNGwb-UYkQ", handle="SkyNews", region="UK", lang="en",
         desc="Sky News: siaran 24 jam, ekonomi Inggris & dunia"),
    dict(id="dw", name="DW News", cid="UCknLrEdhRCp1aegoMqRaCZg", handle="dwnews", region="EU", lang="en",
         desc="DW News: siaran 24 jam, Eropa & bisnis"),
    dict(id="aljazeera", name="Al Jazeera English", cid="UCNye-wNBqNL5ZzHSJj3l8Bg", handle="aljazeeraenglish", region="GLOBAL", lang="en",
         desc="Al Jazeera: siaran 24 jam, Timur Tengah & energi"),
    dict(id="france24", name="FRANCE 24 English", cid="UCQfwfsi5VrQ8yKZ-UWmAEFg", handle="France24_en", region="EU", lang="en",
         desc="FRANCE 24: siaran 24 jam, Eropa & dunia"),
    dict(id="wsj", name="The Wall Street Journal", cid="UCK7tptUDHh-RYDsdxO1-5QQ", handle="wsj", region="US", lang="en",
         desc="WSJ: analisa ekonomi & pasar (video)"),
    dict(id="ft", name="Financial Times", cid="UCoUxsWakJucWg46KW5RsvPw", handle="FinancialTimes", region="GLOBAL", lang="en",
         desc="Financial Times: analisa ekonomi & pasar (video)"),
]
DEFAULT = ["bloomberg", "yahoo", "cnbc", "cnbcid"]

RE_CID = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
RE_HANDLE = re.compile(r"^[A-Za-z0-9._-]{3,100}$")
RE_VID = re.compile(r"^[A-Za-z0-9_-]{11}$")

for _u in ("www.youtube.com",):
    health.mark_optional(_u)


def _extra():
    """Channel tambahan dari .env: LIVETV_EXTRA=Nama|UCxxxxxxxxxxxxxxxxxxxxxx, Nama Lain|@handle (pisahkan dengan koma)."""
    out = []
    for i, part in enumerate([p.strip() for p in os.getenv("LIVETV_EXTRA", "").split(",") if p.strip()]):
        name, _, ref = part.partition("|")
        ref = (ref or name).strip()
        kind, val = parse_ref(ref)
        if kind not in ("cid", "handle"):
            continue
        out.append(dict(id=f"env{i + 1}", name=(name.strip() if ref != name else val) or val, cid=val if kind == "cid" else "",
                        handle=val if kind == "handle" else "", region="", lang="", desc="Channel tambahan (.env LIVETV_EXTRA)"))
    return out


def channels():
    return CHANNELS + _extra()


# ------------------------------------------------------------------------------------------------ input pengguna
def parse_ref(q):
    """Teks pengguna (URL / @handle / ID) -> (jenis, nilai): ('video', id11) | ('cid', UC..) | ('handle', nama) | (None, None)."""
    q = (q or "").strip()
    if not q or len(q) > 300:
        return None, None
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|live/|embed/|shorts/|v/)|youtu\.be/)([A-Za-z0-9_-]{11})", q)
    if m:
        return "video", m.group(1)
    m = re.search(r"youtube\.com/channel/(UC[A-Za-z0-9_-]{22})", q)
    if m:
        return "cid", m.group(1)
    m = re.search(r"youtube\.com/@([A-Za-z0-9._-]{3,100})", q)
    if m:
        return "handle", m.group(1)
    if q.startswith("@") and RE_HANDLE.match(q[1:]):
        return "handle", q[1:]
    if RE_CID.match(q):
        return "cid", q
    if RE_VID.match(q):
        return "video", q
    if RE_HANDLE.match(q) and not q.startswith("http"):
        return "handle", q
    return None, None


# ------------------------------------------------------------------------------------------------ pengurai (thread parse)
_CANON_V = re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})"')
_CANON_C = re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[A-Za-z0-9_-]{22})"')
_ITEMPROP_C = re.compile(r'<meta itemprop="(?:channelId|identifier)" content="(UC[A-Za-z0-9_-]{22})"')
_EXTERNAL = re.compile(r'"externalId"\s*:\s*"(UC[A-Za-z0-9_-]{22})"')
_CHANNEL = re.compile(r'"channelId"\s*:\s*"(UC[A-Za-z0-9_-]{22})"')
_LIVE_NOW = re.compile(r'"isLiveNow"\s*:\s*true')
_IS_LIVE = re.compile(r'"isLive"\s*:\s*true')
_UPCOMING = re.compile(r'"isUpcoming"\s*:\s*true')
_EMBED = re.compile(r'"playableInEmbed"\s*:\s*(true|false)')
_TITLE = re.compile(r'<meta name="title" content="([^"]*)"')
_OGTITLE = re.compile(r'<meta property="og:title" content="([^"]*)"')
_AUTHOR = re.compile(r'"author"\s*:\s*"((?:[^"\\]|\\.){1,120})"')


def parse_live_page(text):
    """Halaman /live sebuah channel -> dict(state=live|upcoming|none, video, title, embed, cid).
    Bila channel tidak live, YouTube menampilkan halaman channel (canonical = URL channel) -> state 'none'."""
    text = text or ""
    if "consent.youtube.com" in text[:4000] and "<link rel=\"canonical\"" not in text:
        raise ValueError("halaman persetujuan YouTube (consent)")
    cid = None
    for rx in (_CANON_C, _ITEMPROP_C, _EXTERNAL, _CHANNEL):
        m = rx.search(text)
        if m:
            cid = m.group(1)
            break
    m = _CANON_V.search(text)
    if not m:
        return dict(state="none", video=None, title=None, embed=None, cid=cid)
    vid = m.group(1)
    up = bool(_UPCOMING.search(text))
    live = bool(_LIVE_NOW.search(text)) or (bool(_IS_LIVE.search(text)) and not up)
    e = _EMBED.search(text)
    t = _TITLE.search(text) or _OGTITLE.search(text)
    title = html.unescape(t.group(1)).strip() if t else None
    a = _AUTHOR.search(text)
    return dict(state="live" if live else ("upcoming" if up else "video"), video=vid, title=title or None,
                embed=None if not e else e.group(1) == "true", cid=cid, author=a.group(1) if a else None)


def parse_rss(text, n=6):
    """Feed RSS channel YouTube -> daftar video terbaru (tanpa Shorts): [dict(video, title, ts)]."""
    fp = feedparser.parse(text or "")
    out = []
    for e in fp.entries:
        vid = e.get("yt_videoid") or ""
        link = e.get("link") or ""
        if not RE_VID.match(vid) or "/shorts/" in link:
            continue
        ts = calendar.timegm(e["published_parsed"]) if e.get("published_parsed") else None
        out.append(dict(video=vid, title=(e.get("title") or "").strip(), ts=ts))
        if len(out) >= n:
            break
    return out


# ------------------------------------------------------------------------------------------------ pengambilan
def _live_url(cid, handle):
    if cid and RE_CID.match(cid):
        return f"{YT}/channel/{cid}/live"
    if handle and RE_HANDLE.match(handle):
        return f"{YT}/@{handle}/live"
    raise ValueError("channel tanpa ID / handle yang valid")


@H.cached(RSS_TTL, stale_ok=24 * 3600)
async def latest(cid):
    """Video terbaru channel (RSS publik, gratis)."""
    if not RE_CID.match(cid or ""):
        raise ValueError("ID channel tidak valid")
    r = await H.fetch(f"{YT}/feeds/videos.xml", params={"channel_id": cid}, headers={"Accept": "application/atom+xml, application/xml, */*"}, retries=1)
    return await cpu.parse(parse_rss, r.text)


@H.cached(LIVE_TTL, stale_ok=6 * 3600)
async def resolve(cid="", handle=""):
    """Status satu channel: LIVE (video siaran) / upcoming / tidak live (+ video terbaru dari RSS)."""
    r = await H.fetch(_live_url(cid, handle), headers=HEADERS, retries=1)
    info = await cpu.parse(parse_live_page, r.text)
    cid = cid or info.get("cid") or ""
    vods = []
    if cid and info["state"] != "live":
        try:
            vods = await latest(cid)
        except Exception:
            vods = []
    return dict(info, cid=cid or None, vods=vods, checked=int(time.time()))


async def channel_state(ch):
    """Satu channel untuk dashboard (tidak pernah melempar error)."""
    base = {k: ch.get(k) for k in ("id", "name", "region", "lang", "desc", "handle")}
    base["cid"] = ch.get("cid") or None
    try:
        st = await resolve(ch.get("cid") or "", ch.get("handle") or "")
    except Exception as exc:
        return dict(base, state="error", video=None, title=None, embed=None, vods=[], error=f"{type(exc).__name__}: {str(exc)[:120]}")
    return dict(base, **{k: v for k, v in st.items() if k != "cid"}, cid=base["cid"] or st.get("cid"))


async def overview(concurrency=4):
    chs = channels()
    sem = asyncio.Semaphore(max(1, concurrency))

    async def one(ch):
        async with sem:
            return await channel_state(ch)
    rows = await asyncio.gather(*[one(c) for c in chs])
    return dict(channels=rows, default=[d for d in DEFAULT if any(c["id"] == d for c in chs)], checked=int(time.time()),
                live=sum(1 for r in rows if r["state"] == "live"))


async def lookup(q):
    """Channel / video tambahan dari pengguna (URL, @handle, ID channel, atau ID/URL video)."""
    kind, val = parse_ref(q)
    if kind is None:
        raise ValueError("Masukkan URL YouTube, @handle, ID channel (UC…), atau URL video")
    if kind == "video":
        return dict(kind="video", state="video", video=val, title=None, embed=None, vods=[], cid=None, name="Video YouTube")
    st = await resolve(val if kind == "cid" else "", val if kind == "handle" else "")
    return dict(st, kind=kind, name=st.get("author") or (("@" + val) if kind == "handle" else val), handle=val if kind == "handle" else None)


# ------------------------------------------------------------------------------------------------ KATALOG TV DUNIA
# ± 140 channel berita dari semua region (providers/livecat.WORLD_TV) di samping 12 channel inti di atas. Statusnya TIDAK
# dicek sekaligus (terlalu banyak permintaan ke YouTube): daftar dunia memakai status terakhir dari cache, sementara
# penyapu latar memeriksa channel satu per satu dengan jeda (hanya selama ada yang membuka katalog dunia). Channel yang
# dipasang di layar diperiksa langsung lewat one().
WORLD_TTL = int(os.getenv("LIVETV_WORLD_TTL", "2700") or 2700)   # umur status channel dunia sebelum dicek ulang (dtk)
SWEEP_GAP = 8.0                                                   # jeda antar pemeriksaan penyapu latar
SWEEP_IDLE = 1200                                                 # penyapu berhenti bila katalog dunia tidak dibuka 20 menit
_sweep = {"task": None, "want": 0.0, "i": 0}


def world_channels():
    """12 channel inti (+ negara asalnya) lalu katalog dunia. Tanpa duplikat id."""
    from . import livecat as C
    out, seen = [], set()
    for ch in channels():
        cc, flags = C.CORE_CC.get(ch["id"], ("", ""))
        c = C.COUNTRY.get(cc) or {}
        out.append(dict(ch, cc=cc or None, country=c.get("name"), region=c.get("region"), flags=[f for f in flags.split(",") if f], core=True))
        seen.add(ch["id"])
    out += [dict(t, core=False) for t in C.WORLD_TV if t["id"] not in seen]
    return out


def world_get(cid):
    return next((c for c in world_channels() if c["id"] == cid), None)


def _peek(ch):
    """Status terakhir dari cache memori (tanpa jaringan) atau None. H.cached.peek -> (nilai, waktu)."""
    try:
        val, _ts = resolve.peek(ch.get("cid") or "", ch.get("handle") or "")
    except Exception:
        return None
    return val if isinstance(val, dict) else None


def _row(ch, st):
    base = {k: ch.get(k) for k in ("id", "name", "cc", "country", "region", "lang", "desc", "handle", "flags", "core")}
    base["cid"] = ch.get("cid") or (st or {}).get("cid") or None
    if not st:
        return dict(base, state="unknown", video=None, title=None, embed=None, vods=[], checked=None)
    if st.get("state") == "error":
        return dict(base, state="error", video=None, title=None, embed=None, vods=[], checked=st.get("checked"))
    return dict(base, state=st.get("state"), video=st.get("video"), title=st.get("title"), embed=st.get("embed"),
                vods=(st.get("vods") or [])[:3], checked=st.get("checked"))


async def _sweeper():
    while True:
        try:
            if time.time() - _sweep["want"] > SWEEP_IDLE:
                await asyncio.sleep(15)
                continue
            chs = [c for c in world_channels() if not c.get("core")]
            if not chs:
                await asyncio.sleep(60)
                continue
            ch = chs[_sweep["i"] % len(chs)]
            _sweep["i"] += 1
            st = _peek(ch)
            if st and time.time() - (st.get("checked") or 0) < WORLD_TTL:
                await asyncio.sleep(0.05)
                continue
            try:
                await resolve(ch.get("cid") or "", ch.get("handle") or "")
            except Exception:
                pass
            await asyncio.sleep(SWEEP_GAP)
        except asyncio.CancelledError:
            raise
        except Exception:
            await asyncio.sleep(30)


def _ensure_sweeper():
    t = _sweep["task"]
    if t is None or t.done():
        try:
            _sweep["task"] = asyncio.get_running_loop().create_task(_sweeper())
        except RuntimeError:
            pass


def world_overview(want=True):
    """Katalog TV dunia + status terakhir (tanpa jaringan). want=True: nyalakan penyapu latar."""
    from . import livecat as C
    if want:
        _sweep["want"] = time.time()
        _ensure_sweeper()
    rows = [_row(ch, _peek(ch)) for ch in world_channels()]
    return dict(channels=rows, regions=[dict(id=r, name=n) for r, n in C.REGIONS], checked=int(time.time()),
                live=sum(1 for r in rows if r["state"] == "live"), known=sum(1 for r in rows if r["state"] != "unknown"), total=len(rows))


async def one(cid):
    """Satu channel katalog dunia/inti, diperiksa sekarang (cache 15 menit). Tidak pernah melempar error untuk id dikenal."""
    ch = world_get(cid)
    if not ch:
        raise ValueError("channel tidak dikenal")
    st = await channel_state(ch)
    return dict(_row(ch, st if st.get("state") != "error" else None), **({"state": "error"} if st.get("state") == "error" else {}))
