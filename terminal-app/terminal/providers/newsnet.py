"""JARINGAN SUMBER BERITA (NEWS NET) - 2000+ sumber GRATIS yang relevan dengan terminal, tanpa akun / API key.

Dua lapisan supaya berita sampai di terminal dalam hitungan detik:

 1) PUSH (±1 dtk setelah diposting): Bluesky Jetstream - ratusan akun kantor berita, lembaga resmi, ekonom, analis pasar &
    geopolitik dalam SATU WebSocket (providers/bsky_stream.py mengambil daftar akunnya dari katalog ini).
 2) POLLING ADAPTIF: ratusan feed RSS/Atom resmi penerbit & lembaga (bank sentral, statistik, regulator, kantor berita,
    media bisnis, energi, kripto, pertahanan, maritim, siber, Indonesia), kueri Google News & Bing News per topik, dan
    channel Telegram publik. Setiap sumber punya jadwal SENDIRI:
      - jeda awal dari laju terbit sumber itu (diukur saat katalog dibangun), lalu menyesuaikan diri: ada berita baru ->
        diperiksa lebih sering (x0,6), tidak ada -> lebih jarang (x1,15), dalam batas bawah/atas per jenis sumber;
      - permintaan bersyarat (ETag / If-Modified-Since): bila belum ada yang baru, sumber menjawab 304 tanpa isi;
      - isi identik (hash sama) tidak diparse ulang;
      - batas sopan per host (jeda & jumlah koneksi) + anggaran permintaan global, menghormati 429 Retry-After;
      - sumber yang mati (404/410/403 berulang) diistirahatkan, tidak membebani.
    Setiap sumber yang selesai LANGSUNG masuk feed berita (news.ingest) tanpa menunggu sumber lain -> stream browser (SSE)
    dan notifikasi seketika.

Hanya berita RELEVAN yang masuk: sumber umum (kantor berita, berita regional, siaran pers, teknologi, Telegram) disaring
dengan pengklasifikasi terminal sendiri (kategori pasar/forex/komoditas/kripto/geopolitik/wilayah, prioritas, tag).
Notifikasi push hanya dari sumber tier-1 (resmi, kantor berita & media bisnis utama) agar tidak membanjiri; sumber
lain tetap tampil seketika di feed & papan berita.

Katalog (newsnet_sources.json) dibangun & DIVALIDASI berbasis data: hanya sumber yang hidup, aktif <= 14 hari, terparse,
dan relevan. Matikan seluruh jaringan dengan NEWS_NET=0 (tanpa mengubah sumber bawaan providers/news.py).
"""
import asyncio
import hashlib
import heapq
import json
import os
import random
import re
import statistics
import time
from collections import deque
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, urlparse

from .. import cpu, health
from ..analytics import sentiment as S

ENABLED = os.getenv("NEWS_NET", "1") != "0"
CONCURRENCY = max(2, min(64, int(os.getenv("NEWS_NET_WORKERS", "16") or 16)))
RPS = max(1.0, float(os.getenv("NEWS_NET_RPS", "12") or 12))       # anggaran permintaan rata-rata per detik (semua host)
CATALOG = Path(__file__).with_name("newsnet_sources.json")
START_DELAY = 6                     # server menyala dulu; sumber tier-1 mulai 6-16 dtk setelah start, sisanya menyebar
MAX_AGE = 12 * 3600                 # berita lebih tua dari ini tidak dimasukkan (fokus kabar segar)
KEEP = 24 * 3600                    # item jaringan di memori paling lama 24 jam (feed bawaan tetap 3 hari)
TIMEOUT = 20

GOOGLE = "https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={gl}:{ce}"
BING = "https://www.bing.com/news/search?q={q}&qft=sortbydate%3d%221%22&format=rss&setlang={hl}"
TELEGRAM = "https://t.me/s/{ch}"

# batas sopan per host: (jeda minimal antar permintaan dtk, koneksi bersamaan). Google News juga dipakai news.py.
HOST_RULES = {"news.google.com": (9.0, 1), "www.bing.com": (3.0, 1), "t.me": (0.5, 2), "www.sec.gov": (0.6, 2),
              "www.federalregister.gov": (2.0, 1), "feeds.bloomberg.com": (1.5, 2)}
DEFAULT_RULE = (1.0, 2)
# batas jeda per jenis sumber (dtk): (bawah, atas)
BOUNDS = {"rss": (20, 900), "gnews": (420, 2400), "bing": (240, 1800), "tg": (60, 900)}
FAST_LO = 5                          # feed cepat (squawk) yang mendukung permintaan bersyarat: tiap 5 dtk
TG_FAST = (4, 20)                    # channel Telegram cepat: ?after=<id terakhir> hanya berisi posting baru (±5 KB) -> tiap 4-20 dtk
T1_LO = 10                           # feed tier-1 dengan permintaan bersyarat: tiap 10 dtk
NOCOND_LO = 45                       # tanpa dukungan 304: tidak lebih sering dari 45 dtk (hemat kuota & bandwidth)
SLOW_GROUPS = {"RES", "OFF"}         # riset & lembaga: jarang terbit -> batas atas 30 menit
GATED_GROUPS = {"WIRE", "RGN", "PR", "TEC"}
GROUP_HINTS = {"CRY": ["CRYPTO"], "CMD": ["COMMODITIES"], "FX": ["FOREX"], "TEC": ["TECH"], "GEO": ["GEOPOLITICS"], "ID": ["INDONESIA"]}
REGION_HINTS = {"US": ["UNITED STATES"], "EU": ["EUROPE"], "UK": ["EUROPE"], "AS": ["ASIA"], "ME": ["MIDDLE EAST"], "ID": ["INDONESIA"]}
GROUP_LABEL = {"OFF": "Resmi (bank sentral, statistik, regulator, lembaga)", "WIRE": "Kantor berita & berita dunia", "MKT": "Bisnis & pasar",
               "FX": "Forex", "CMD": "Komoditas & energi", "CRY": "Kripto", "GEO": "Geopolitik & pertahanan", "TEC": "Teknologi & chip",
               "SUP": "Maritim, rantai pasok & penerbangan", "CYB": "Siber", "RES": "Riset & think tank", "PR": "Siaran pers emiten",
               "ID": "Indonesia", "RGN": "Berita regional", "AGG": "Agregator (Google/Bing News)", "SOC": "Media sosial"}
KIND_LABEL = {"rss": "RSS/Atom", "gnews": "Google News", "bing": "Bing News", "tg": "Telegram", "bsky": "Bluesky (push)"}

_SRC = {}                            # id -> Src
_BSKY = []                           # akun Bluesky katalog (dipakai bsky_stream)
_heap = []
_inflight = {}
_host_next = {}
_mine = {}                           # id berita yang dimasukkan jaringan -> ts (untuk dipangkas setelah KEEP)
EVENTS = deque(maxlen=400)           # log berita baru jaringan (untuk menu THINKING / panel sumber)
# Arus per sumber untuk PETA SISTEM THINKING: (t, id sumber, kode, berita baru, ms) tiap pemeriksaan terjadwal + push Bluesky.
# kode: 0 ada berita baru · 1 diparse tanpa baru · 2 = 304 · 3 isi sama · 4 gagal · 5 = 429. Hanya catatan, tidak mengubah jadwal.
FLOW = deque(maxlen=4000)
STATE = dict(started=None, loaded=0, polls=0, ok=0, n304=0, same=0, errors=0, new=0, backlog=0, bytes=0, inflight=0, catalog=None,
             built=None, error=None)
_win = deque(maxlen=4000)            # (t, kind) kejadian polling 10 menit terakhir: laju per menit
_kpoll = deque(maxlen=4000)          # (t, jenis sumber) tiap pemeriksaan: laju per jenis untuk menu THINKING
_client = None
_client_loop = None
_tokens = [RPS, time.time()]


class Src:
    __slots__ = ("id", "kind", "name", "url", "host", "group", "region", "hints", "tier", "squawk", "gate", "cond", "lo", "hi", "every",
                 "due", "etag", "lastmod", "hash", "polls", "ok", "n304", "same", "fail", "new", "last", "last_ok", "last_new", "err",
                 "lat", "bytes", "dead_until", "ms", "ch", "lang", "items", "last_id", "fastpoll")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))
        self.polls = self.ok = self.n304 = self.same = self.fail = self.new = self.bytes = self.items = 0
        self.lat = deque(maxlen=24)
        self.hints = list(self.hints or [])


def _sid(kind, key):
    return kind + ":" + hashlib.sha1(key.encode()).hexdigest()[:10]


def _bounds(kind, group, tier, squawk, cond, base, fast=False):
    lo, hi = BOUNDS.get(kind, (60, 900))
    if kind == "rss":
        if cond and (squawk or fast):
            lo = FAST_LO
        elif cond and tier == 1:
            lo = T1_LO
        elif not cond:
            lo = NOCOND_LO
        if group in SLOW_GROUPS and not squawk:
            hi = 1800
    elif kind == "tg" and (squawk or fast):
        lo, hi = TG_FAST
    every = min(hi, max(lo, float(base or hi / 3)))
    return lo, hi, every


def load(path=None):
    """Baca katalog -> sumber polling (_SRC) + akun Bluesky (_BSKY). Aman dipanggil ulang (status sumber lama dipertahankan)."""
    path = Path(path or CATALOG)
    try:
        d = json.loads(path.read_text("utf-8"))
    except Exception as exc:
        STATE["error"] = f"katalog tidak terbaca: {type(exc).__name__}: {str(exc)[:120]}"
        return 0
    old = dict(_SRC)
    _SRC.clear()
    for r in d.get("rss", []):
        url = r["u"]
        g = r.get("g", "MKT")
        hints = list(r.get("h") or GROUP_HINTS.get(g, []) or (REGION_HINTS.get(r.get("r"), []) if g == "OFF" else []))
        lo, hi, every = _bounds("rss", g, r.get("t", 2), bool(r.get("s")), bool(r.get("c")), r.get("i"), bool(r.get("p")))
        _add(Src(id=_sid("rss", url), kind="rss", name=r["n"], url=url, group=g, region=r.get("r", "GL"), hints=hints, tier=r.get("t", 2),
                 squawk=bool(r.get("s")), gate=g in GATED_GROUPS, cond=bool(r.get("c")), lo=lo, hi=hi, every=every, lang=r.get("l"),
                 fastpoll=bool(r.get("p"))), old)
    for q in d.get("q", []):
        eng = q.get("e", "google")
        lang = q.get("l", "en")
        if eng == "bing":
            url = BING.format(q=quote_plus(q["q"]), hl="id" if lang == "id" else "en")
        else:
            hl, gl, ce = ("id", "ID", "id") if lang == "id" else ("en-US", "US", "en")
            url = GOOGLE.format(q=quote_plus(q["q"] + " when:1d"), hl=hl, gl=gl, ce=ce)
        kind = "bing" if eng == "bing" else "gnews"
        name = q["n"] if q["n"].startswith(("Google", "Bing")) else ("Google: " if kind == "gnews" else "Bing: ") + q["n"]
        lo, hi, every = _bounds(kind, "AGG", 2, False, False, q.get("i"))
        _add(Src(id=_sid(kind, url), kind=kind, name=name, url=url, group="AGG", region=q.get("r", "GL"), hints=list(q.get("h") or []),
                 tier=2, squawk=False, gate=False, cond=False, lo=lo, hi=hi, every=every, lang=lang), old)
    for t in d.get("tg", []):
        ch = t["ch"]
        g = t.get("g", "SOC")
        lo, hi, every = _bounds("tg", g, t.get("t", 3), bool(t.get("s")), False, t.get("i"), bool(t.get("p")))
        _add(Src(id=_sid("tg", ch.lower()), kind="tg", name=t.get("n") or f"@{ch}", url=TELEGRAM.format(ch=ch), group=g, region=t.get("r", "GL"),
                 hints=list(t.get("h") or GROUP_HINTS.get(g, [])), tier=t.get("t", 3), squawk=bool(t.get("s")), gate=True, cond=False,
                 lo=lo, hi=hi, every=every, ch=ch, fastpoll=bool(t.get("p"))), old)
    _BSKY[:] = [b for b in d.get("bsky", []) if b.get("d") and b.get("h")]
    for s in _SRC.values():
        health.mark_optional(s.host)
    STATE.update(loaded=len(_SRC), catalog=str(path.name), built=d.get("built"), error=None)
    return len(_SRC)


def _add(s, old):
    s.host = urlparse(s.url).netloc
    prev = old.get(s.id)
    if prev is not None:                      # muat ulang katalog: statistik & validator lama dipertahankan
        for k in ("etag", "lastmod", "hash", "polls", "ok", "n304", "same", "fail", "new", "last", "last_ok", "last_new", "err", "lat",
                  "bytes", "dead_until", "ms", "items", "every", "due", "last_id"):
            setattr(s, k, getattr(prev, k))
    _SRC[s.id] = s


def bsky_accounts():
    """Akun Bluesky katalog: [{did, handle, name, role, tier, group, hints}] - dipakai providers/bsky_stream.py (langganan push).
    Kosong bila jaringan dimatikan (NEWS_NET=0)."""
    if not ENABLED:
        return []
    if not _SRC and not _BSKY:
        load()
    return [dict(did=b["d"], handle=b["h"], name=b.get("n") or b["h"], role=b.get("role", "net"), tier=b.get("t", 3), group=b.get("g", "SOC"),
                 hints=list(GROUP_HINTS.get(b.get("g", "SOC"), [])))
            for b in _BSKY]


def note_push(it, acc, seen=None):
    """Posting Bluesky (push Jetstream) dari akun katalog yang masuk feed: dicatat di log kejadian jaringan (menu THINKING)."""
    seen = seen or time.time()
    lat = max(0.0, seen - it.get("ts", seen))
    STATE["push"] = STATE.get("push", 0) + 1
    _win.append((seen, "new"))
    _mine[it["id"]] = it["ts"]
    EVENTS.append(dict(t=round(seen, 3), id=it["id"], src=f"{acc.get('name') or acc.get('handle')} (Bluesky)", kind="bsky", group=acc.get("group", "SOC"),
                       title=it["title"][:160], source=it.get("source"), lat=round(lat, 1), prio=it.get("prio") or "", tier=acc.get("tier", 3)))
    did = acc.get("did") or next((b["d"] for b in _BSKY if b.get("h", "").lower() == str(acc.get("handle") or "").lower()), None)
    if did:
        FLOW.append((round(seen, 3), "bsky:" + did, 0, 1, 0))


def counts():
    """Jumlah sumber per jenis (polling + push Bluesky)."""
    if not _SRC and not _BSKY:
        load()
    out = {}
    for s in _SRC.values():
        out[s.kind] = out.get(s.kind, 0) + 1
    out["bsky"] = len(_BSKY)
    return out


# ------------------------------------------------------------------------------------------------ jaringan
def client():
    """Klien HTTP sendiri (bukan klien bersama data pasar): koneksi tetap hidup ke host yang sering diperiksa dan
    antrean koneksi tidak berebut dengan sumber harga/chart."""
    global _client, _client_loop
    import httpx
    from ..config import UA
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if _client is not None and (_client.is_closed or (loop is not None and _client_loop is not loop)):
        _client = None
    if _client is None:
        _client = httpx.AsyncClient(headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}, follow_redirects=True,
                                    timeout=httpx.Timeout(TIMEOUT, connect=8.0, pool=30.0),
                                    limits=httpx.Limits(max_connections=CONCURRENCY * 2, max_keepalive_connections=48, keepalive_expiry=90))
        _client_loop = loop
    return _client


async def http_get(url, headers):
    """GET satu sumber -> (status, headers dict huruf kecil, bytes). Diganti di pengujian (tanpa jaringan)."""
    r = await client().get(url, headers=headers)
    return r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.content


_pool = dict(n=0, t=0.0)
_closing = set()


def _pool_trouble(exc):
    """httpx.PoolTimeout = antrean koneksi klien SENDIRI penuh, bukan kesalahan sumber. Bila berulang (>= 3 dalam 60 dtk)
    klien dibuat ulang: httpcore 1.0.x membocorkan slot pool bila TLS gagal setelah CONNECT lewat proxy HTTP (jaringan kantor /
    VPS dengan HTTPS_PROXY), dan tanpa pemulihan semua permintaan berikutnya akan PoolTimeout selamanya."""
    import httpx
    if not isinstance(exc, httpx.PoolTimeout):
        return False
    now = time.time()
    if now - _pool["t"] > 60:
        _pool.update(n=0, t=now)
    _pool["n"] += 1
    if _pool["n"] >= 3:
        _reset_client()
        _pool.update(n=0, t=now)
    return True


def _reset_client():
    global _client
    old, _client = _client, None
    STATE["client_resets"] = STATE.get("client_resets", 0) + 1
    if old is None:
        return

    async def close_later():
        await asyncio.sleep(30)                      # permintaan yang masih berjalan di klien lama dibiarkan selesai
        try:
            await old.aclose()
        except Exception:
            pass
    try:
        t = asyncio.get_running_loop().create_task(close_later())
        _closing.add(t)
        t.add_done_callback(_closing.discard)
    except RuntimeError:
        pass


def _take_token():
    """Anggaran permintaan global (token bucket): True bila boleh mengirim sekarang."""
    now = time.time()
    tok, t = _tokens
    tok = min(RPS * 2, tok + (now - t) * RPS)
    if tok >= 1:
        _tokens[0], _tokens[1] = tok - 1, now
        return True
    _tokens[0], _tokens[1] = tok, now
    return False


def _rule(host):
    return HOST_RULES.get(host, DEFAULT_RULE)


def _schedule(s, delay=None, now=None):
    now = now or time.time()
    if delay is None:
        delay = max(0.5, s.every * random.uniform(0.9, 1.1))
    s.due = now + max(0.005, delay)
    heapq.heappush(_heap, (s.due, s.id))


def _first_delay(s):
    """Sebaran awal: feed cepat & tier-1 dulu (6-16 dtk), sisanya menyebar dalam satu jeda (maks. 3 menit)."""
    if s.squawk or s.fastpoll or (s.tier == 1 and s.kind == "rss"):
        return START_DELAY + random.uniform(0, 10)
    return START_DELAY + 10 + random.uniform(0, min(s.every, 180))


# ------------------------------------------------------------------------------------------------ parsing
def _parse_bing(name, text, hints):
    import calendar
    import feedparser
    out, now = [], time.time()
    for e in feedparser.parse(text).entries[:40]:
        title = re.sub(r"\s+", " ", (e.get("title") or "")).strip()
        if len(title) < 12:
            continue
        link = e.get("link", "")
        try:
            real = parse_qs(urlparse(link).query).get("url", [None])[0]
            link = real or link
        except Exception:
            pass
        src = re.sub(r"\s+on MSN$", "", (e.get("news_source") or "").strip()) or name
        ts = now
        if e.get("published_parsed"):
            ts = calendar.timegm(e["published_parsed"])
        if ts > now + 600:
            ts = now
        summary = re.sub(r"<[^>]+>", " ", e.get("summary", "") or "")[:240].strip()
        out.append(dict(title=title, source=src, link=link, ts=int(ts), summary=summary, hints=list(hints), feed=name))
    return out


# siaran pers "laporan riset pasar" (Market Size / CAGR / forecast 2025-2032): memuat kata "market" tetapi bukan kabar pasar
NOISE = re.compile(r"\bmarket (?:size|share|report|research|study|forecast|analysis|outlook|trends?|growth|insights?|segmentation)\b|"
                   r"\bCAGR\b|\bforecast period\b|\b20\d\d\s*[-–]\s*20\d\d\b.{0,40}\bmarket\b|\bmarket\b.{0,60}\bby 20[3-4]\d\b", re.I)


# Bahasa: klasifikasi kata kunci terminal berbasis Inggris/Indonesia -> teks bahasa lain memberi positif palsu (data nyata:
# posting Jerman "...und war plötzlich arbeitslos" terbaca "war" = perang -> CRIT). Jaringan sumber hanya menerima en/id.
LANGS_OK = ("en", "id", "ms")
# kata fungsi khas bahasa lain (yang juga lazim di judul Inggris dibuang: die, der, das, dem, mit, aus, los, las, la, le, el, est, com, van, ...)
_FOREIGN = frozenset("""und ist nicht auf für sie ein eine einen einem einer bei beim wurde wird sind auch noch nach über zum zur zu im vom
 gegen unter wie oder aber dass haben nur schon durch ohne seit kein keine mehr sehr
 les une pour dans avec qui sur pas sont aux du ces cette été leur selon mais aussi nous vous ils elle très après avant chez sous
 sans depuis contre
 una por con para que está como pero más fue sus según tras sin del sobre desde hacia también muy entre
 il della che gli sono nel alla delle questo anche è nella degli sulla dopo più tra ancora
 não uma pelo pela pelos são mais foi sem ao nas muito após
 het een niet voor zijn ook naar werd wordt heeft maar nog deze tegen
 och att är för som inte på
 og ikke har
 się nie jest że""".split())
_ENID = frozenset("""the and of to in is for on with as at by from that this are was be has have will after over amid says said new
 yang dan di ke dari untuk dengan ini itu pada tidak akan adalah oleh dalam""".split())
_WORD = re.compile(r"[^\W\d_]+")


def lang_ok(text, langs=None):
    """Teks berbahasa Inggris/Indonesia? `langs` = label bahasa dari sumber (mis. record.langs Bluesky): bila ada dan tidak satu pun
    en/id -> ditolak. Lalu heuristik: huruf non-Latin dominan (CJK/Kiril/Arab/...) atau >=2 kata fungsi asing melebihi kata fungsi en/id
    -> ditolak."""
    if langs:
        if not any(str(x).lower().split("-")[0] in LANGS_OK for x in langs):
            return False
    t = text or ""
    letters = [ch for ch in t if ch.isalpha()]
    if letters and sum(ch <= "\u024f" for ch in letters) / len(letters) < 0.7:
        return False
    words = _WORD.findall(t.lower())
    foreign = sum(w in _FOREIGN for w in words)
    return not (foreign >= 2 and foreign > sum(w in _ENID for w in words))


def relevant(it):
    """Berita relevan dengan terminal? (kategori dari JUDUL saja - bukan dari petunjuk sumber - atau prioritas/kilat/tag)."""
    t = it.get("title") or ""
    if NOISE.search(t):
        return False
    return bool(S.categories(t)) or bool(it.get("prio") or S.priority(t)) or bool(it.get("flash")) or bool(S.tags(t))


_TG_TAIL = re.compile(r"\s*(?:\$[A-Z][A-Z0-9_]{1,12}\s*)*\|\s*FJ\s*$")      # "... $MACRO|FJ" (FinancialJuice) -> judul sama dengan feed RSS-nya


def _tg_id(link):
    try:
        return int(str(link).rstrip("/").rsplit("/", 1)[-1])
    except (TypeError, ValueError):
        return None


def _prepare(meta, text, known, now):
    """Di thread parser: teks sumber -> (item siap masuk feed, jumlah dibuang saringan, id posting Telegram terbesar).
    Hanya yang segar & relevan; klasifikasi hanya untuk judul baru."""
    from . import news, social
    kind, name, hints = meta["kind"], meta["name"], meta["hints"]
    top = None
    if kind == "bing":
        items = _parse_bing(name, text, hints)
    elif kind == "tg":
        items = social.parse_telegram(text, meta["ch"])
        for it in items:
            it.update(hints=list(hints), feed=name, fast=meta["squawk"], via=f"channel Telegram publik @{meta['ch']}")
            it["title"] = _TG_TAIL.sub("", it["title"]).strip()
            if not it["source"].endswith("(TG)"):
                it["source"] += " (TG)"
            pid = _tg_id(it.get("link"))
            if pid is not None and (top is None or pid > top):
                top = pid
        items = [it for it in items if len(it["title"]) >= 12]
    else:
        items = news._parse(name, text, hints)
    items = [it for it in items if now - it["ts"] <= MAX_AGE]
    if not items:
        return [], 0, top
    items = news._enrich_new(items, known)
    out, dropped = [], 0
    for it in items:
        new = "cats" in it
        if new and ((meta["gate"] and not relevant(it)) or NOISE.search(it["title"]) or not lang_ok(it["title"])):
            dropped += 1                                 # tidak relevan / laporan riset pasar / bukan en-id (semua sumber jaringan)
            continue
        it["net"] = 1
        it["fast"] = bool(meta["squawk"])               # hanya sumber squawk katalog yang menjadi headline cepat (menu SQUAWK)
        if new and meta["group"] == "OFF":
            it["off"] = True
            it["t1"] = True
        if new and meta.get("tier") == 1:               # sumber tier-1 katalog (kantor berita / media bisnis utama / resmi)
            it["t1"] = True
        if meta["quiet"] and not it.get("t1"):          # penerbit tier-1 lewat agregator (mis. Reuters di Google News) tetap boleh notifikasi
            it["quiet"] = 1
        out.append(it)
    return out, dropped, top


# ------------------------------------------------------------------------------------------------ satu pemeriksaan
async def poll(s):
    """Periksa satu sumber sekarang, masukkan berita barunya ke feed. Mengembalikan jumlah berita baru."""
    from . import news
    from .. import http as H
    now = time.time()
    # Pemeriksaan pertama sumber (sejak start) = BACKLOG: berita 12 jam terakhir tetap masuk feed, tetapi tidak dihitung
    # sebagai temuan realtime (latensi deteksi, arus temuan, berita baru/menit) - kita belum mengawasi sumber itu saat terbit.
    watched = s.last_ok is not None
    s.last = now
    s.polls += 1
    STATE["polls"] += 1
    _win.append((now, "poll"))
    _kpoll.append((now, s.kind))
    hdr = {"Accept": "text/html,*/*" if s.kind == "tg" else "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}
    if s.etag:
        hdr["If-None-Match"] = s.etag
    if s.lastmod:
        hdr["If-Modified-Since"] = s.lastmod
    added = 0
    t0 = time.perf_counter()
    try:
        th = H.throttled(s.host)                          # host sedang dibatasi (429) untuk modul lain: ikut menunggu
        if th:
            raise _Throttle(th)
        url = f"{s.url}?after={s.last_id}" if s.kind == "tg" and s.last_id else s.url    # Telegram: hanya posting baru
        status, headers, body = await http_get(url, hdr)
        s.ms = int((time.perf_counter() - t0) * 1000)
        s.bytes += len(body or b"")
        STATE["bytes"] += len(body or b"")
        if status == 304:
            s.n304 += 1
            STATE["n304"] += 1
            if not s.cond:                               # terbukti mendukung 304 -> boleh diperiksa lebih sering (murah)
                s.cond = True
                s.lo = _bounds(s.kind, s.group, s.tier, s.squawk, True, s.every, s.fastpoll)[0]
            _ok(s)
            _adapt(s, 0)
            return 0
        if status == 429:
            ra = _retry_after(headers.get("retry-after"))
            raise _Throttle(ra, own=True)
        if status >= 400:
            raise _HttpErr(status)
        s.etag, s.lastmod = headers.get("etag"), headers.get("last-modified")
        h = hashlib.sha1(body or b"").hexdigest()
        if h == s.hash:                                  # isi identik (server tanpa dukungan 304): tidak diparse ulang
            s.same += 1
            STATE["same"] += 1
            _ok(s)
            _adapt(s, 0)
            return 0
        s.hash = h
        text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body or "")
        meta = dict(kind=s.kind, name=s.name, hints=s.hints, gate=s.gate, squawk=s.squawk, group=s.group, ch=s.ch, tier=s.tier,
                    quiet=not (s.squawk or s.tier == 1))
        items, _, top = await cpu.parse(_prepare, meta, text, set(news._items), now)
        if top is not None and (s.last_id is None or top > s.last_id):
            s.last_id = top
        _ok(s)
        s.items = len(items)
        if items:
            before = set(news._items)
            added = news.ingest(items)
            if added and not watched:
                STATE["backlog"] = STATE.get("backlog", 0) + added      # backlog awal: di feed, bukan temuan realtime
                H.bump()
            elif added:
                seen = time.time()
                for it in items:
                    iid = it.get("id")
                    if iid and iid not in before and iid in news._items:
                        _mine[iid] = it["ts"]
                        lat = max(0.0, seen - it["ts"])
                        if lat <= 6 * 3600:
                            s.lat.append(lat)
                        EVENTS.append(dict(t=round(seen, 3), id=iid, src=s.name, kind=s.kind, group=s.group, title=it["title"][:160],
                                           source=it.get("source"), lat=round(lat, 1), prio=it.get("prio") or "", tier=s.tier))
                s.new += added
                s.last_new = seen
                STATE["new"] += added
                _win.append((seen, "new"))
                H.bump()
        _adapt(s, added if watched else 0)               # backlog awal bukan tanda sumber sedang ramai
        return added
    except asyncio.CancelledError:
        raise
    except _Throttle as t:
        s.err = f"429 dibatasi sumber ({int(t.sec)} dtk)"
        STATE["errors"] += 1
        _schedule(s, t.sec + random.uniform(1, 5))
        if t.own:
            # batas laju berlaku per IP untuk SELURUH host: semua sumber jaringan di host ini ikut menunggu, dan modul lain
            # (providers/news.py, ...) lewat penahan 429 bersama di terminal/http.py - tidak memperpanjang pembatasan
            until = time.time() + t.sec
            _host_next[s.host] = max(_host_next.get(s.host, 0.0), until)
            H._throttle[s.host] = max(H._throttle.get(s.host) or 0.0, until)
        return 0
    except Exception as exc:
        if _pool_trouble(exc):                           # masalah klien sendiri: bukan kegagalan sumber, coba lagi sebentar lagi
            s.err = "antrean koneksi penuh - klien dipulihkan"
            _schedule(s, random.uniform(5, 20))
            return 0
        s.fail += 1
        STATE["errors"] += 1
        st = getattr(exc, "status", None)
        s.err = f"HTTP {st}" if st else f"{type(exc).__name__}: {str(exc)[:100]}"
        if st in (404, 410, 401, 403) and s.fail >= 3:
            rest = 6 * 3600 if st in (404, 410) else 3600
            s.dead_until = time.time() + rest            # sumber mati/menolak: diistirahatkan, dicoba lagi nanti
            _schedule(s, rest)
        else:
            _schedule(s, min(max(s.hi, 300) * 2, 30 * 2 ** min(s.fail, 6)))
        return 0


class _Throttle(Exception):
    def __init__(self, sec, own=False):
        super().__init__(f"429 {sec}")
        self.sec = float(sec)
        self.own = own                                   # True = sumber menjawab 429 ke permintaan jaringan ini


class _HttpErr(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.status = status


def _retry_after(v):
    try:
        sec = float(v)
    except (TypeError, ValueError):
        sec = 300.0
    return max(20.0, min(3600.0, sec))


def _ok(s):
    s.ok += 1
    s.fail = 0
    s.err = None
    s.dead_until = None
    s.last_ok = time.time()
    STATE["ok"] += 1


def _adapt(s, added):
    """Jeda berikutnya menyesuaikan laju terbit: ada berita baru -> lebih sering; sepi -> lebih jarang."""
    s.every = max(s.lo, s.every * 0.6) if added else min(s.hi, s.every * 1.15)
    _schedule(s)


# ------------------------------------------------------------------------------------------------ penjadwal
async def run(sleep=asyncio.sleep):
    """Jalan terus: ambil sumber yang jatuh tempo (paling lama tertunda dulu), patuhi batas host & anggaran global."""
    if not ENABLED:
        STATE["error"] = "dimatikan (NEWS_NET=0)"
        return
    if not _SRC:
        load()
    STATE["started"] = time.time()
    _heap.clear()
    for s in _SRC.values():
        _schedule(s, _first_delay(s))
    sem = asyncio.Semaphore(CONCURRENCY)
    tasks = set()
    last_prune = time.time()
    try:
        while True:
            now = time.time()
            if now - last_prune > 300:
                last_prune = now
                prune()
            if not _heap:
                await sleep(1)
                continue
            due, sid = _heap[0]
            s = _SRC.get(sid)
            if s is None or s.due != due:                # entri basi (sumber dijadwal ulang / katalog dimuat ulang)
                heapq.heappop(_heap)
                continue
            if due > now:
                await sleep(min(due - now, 0.5))
                continue
            gap, cap = _rule(s.host)
            if _inflight.get(s.host, 0) >= cap:              # koneksi host penuh: cek lagi sebentar lagi
                heapq.heappop(_heap)
                _schedule(s, random.uniform(0.25, 0.5), now)
                continue
            if now < _host_next.get(s.host, 0):              # jeda sopan host belum lewat: tepat setelah jeda (+ sedikit acak)
                heapq.heappop(_heap)
                _schedule(s, _host_next[s.host] - now + random.uniform(0.005, 0.03), now)
                continue
            if not _take_token():
                await sleep(1.0 / RPS)
                continue
            heapq.heappop(_heap)
            await sem.acquire()
            _inflight[s.host] = _inflight.get(s.host, 0) + 1
            _host_next[s.host] = now + gap
            STATE["inflight"] += 1
            t = asyncio.create_task(_job(s, sem))
            tasks.add(t)
            t.add_done_callback(tasks.discard)
    finally:
        for t in list(tasks):
            t.cancel()


POLLING = {}                         # id sumber -> waktu mulai: pemeriksaan yang sedang berjalan (menu THINKING)


def _flow(s, mark, added, t0):
    """Catat hasil satu pemeriksaan (dibaca dari penghitung sumber sebelum/sesudah - poll() tidak diubah)."""
    try:
        if s.n304 > mark[0]:
            code = 2
        elif s.same > mark[1]:
            code = 3
        elif s.ok > mark[2]:
            code = 0 if added else 1
        elif str(s.err or "").startswith("429"):
            code = 5
        else:
            code = 4
        FLOW.append((round(time.time(), 3), s.id, code, int(added or 0), int((time.perf_counter() - t0) * 1000)))
    except Exception:
        pass


async def _job(s, sem):
    POLLING[s.id] = time.time()
    mark, t0, added = (s.n304, s.same, s.ok), time.perf_counter(), 0
    try:
        added = await poll(s)
    except asyncio.CancelledError:
        raise
    except Exception as exc:                            # tidak boleh menghentikan penjadwal
        s.err = f"{type(exc).__name__}: {str(exc)[:100]}"
        _schedule(s, 300)
    finally:
        _flow(s, mark, added, t0)
        POLLING.pop(s.id, None)
        _inflight[s.host] = max(0, _inflight.get(s.host, 1) - 1)
        STATE["inflight"] = max(0, STATE["inflight"] - 1)
        sem.release()


def prune(now=None):
    """Item jaringan yang lebih tua dari KEEP dibuang dari memori (feed bawaan tetap 3 hari): memori tidak terus naik."""
    from . import news
    now = now or time.time()
    old = [i for i, ts in _mine.items() if now - ts > KEEP]
    for i in old:
        _mine.pop(i, None)
        it = news._items.get(i)
        if it is not None and it.get("net"):
            news._items.pop(i, None)
    return len(old)


# ------------------------------------------------------------------------------------------------ status untuk UI
def _rate(kind, sec=60):
    now = time.time()
    return sum(1 for t, k in _win if k == kind and now - t <= sec)


def _pct(vals, p):
    if not vals:
        return None
    v = sorted(vals)
    return round(v[min(len(v) - 1, int(p * len(v)))], 1)


def _status_of(s, now):
    if s.dead_until and s.dead_until > now:
        return "dead"
    if s.err:
        return "err"
    if not s.polls:
        return "wait"
    return "ok"


def row(s, now=None):
    now = now or time.time()
    return dict(id=s.id, kind=s.kind, name=s.name, host=s.host, group=s.group, region=s.region, tier=s.tier, squawk=bool(s.squawk),
                cond=bool(s.cond), every=round(s.every, 1), lo=s.lo, hi=s.hi, due=round(s.due - now, 1) if s.due else None,
                polls=s.polls, ok=s.ok, n304=s.n304, same=s.same, new=s.new, items=s.items, err=s.err, ms=s.ms,
                last=round(now - s.last, 1) if s.last else None, last_new=round(now - s.last_new, 1) if s.last_new else None,
                lat=_pct(list(s.lat), 0.5), kb=round(s.bytes / 1024, 1), status=_status_of(s, now), url=s.url)


def summary(recent=60):
    """Ringkasan jaringan sumber: jumlah per jenis/kelompok, kesehatan, laju, latensi deteksi, berita terbaru jaringan."""
    from . import bsky_stream
    if not _SRC and not _BSKY:
        load()
    now = time.time()
    by_kind, by_group, health_ = {}, {}, {"ok": 0, "err": 0, "dead": 0, "wait": 0}
    lats, lat1 = [], []
    for s in _SRC.values():
        by_kind[s.kind] = by_kind.get(s.kind, 0) + 1
        by_group[s.group] = by_group.get(s.group, 0) + 1
        health_[_status_of(s, now)] += 1
        lats += list(s.lat)
        if s.tier == 1:
            lat1 += list(s.lat)
    js = bsky_stream.status()
    by_kind["bsky"] = len(_BSKY)
    for b in _BSKY:
        by_group[b.get("g", "SOC")] = by_group.get(b.get("g", "SOC"), 0) + 1
    fastest = sorted([s for s in _SRC.values() if len(s.lat) >= 2], key=lambda s: statistics.median(s.lat))[:12]
    busiest = sorted([s for s in _SRC.values() if s.new], key=lambda s: -s.new)[:12]
    up = (now - STATE["started"]) if STATE["started"] else 0
    return dict(enabled=ENABLED, running=bool(STATE["started"]), uptime=round(up), built=STATE["built"], error=STATE["error"],
                total=len(_SRC) + len(_BSKY), polled=len(_SRC), push=len(_BSKY), by_kind=by_kind, by_group=by_group,
                kind_label=KIND_LABEL, group_label=GROUP_LABEL, health=health_,
                polls=STATE["polls"], ok=STATE["ok"], n304=STATE["n304"], same=STATE["same"], errors=STATE["errors"], new=STATE["new"],
                backlog=STATE.get("backlog", 0),
                mb=round(STATE["bytes"] / 1048576, 2), inflight=STATE["inflight"], workers=CONCURRENCY, rps=RPS,
                polls_min=_rate("poll"), new_min=_rate("new", 600) / 10, req_s=round(_rate("poll", 10) / 10, 2),
                lat=dict(p50=_pct(lats, 0.5), p90=_pct(lats, 0.9), n=len(lats), t1_p50=_pct(lat1, 0.5)),
                jetstream=dict(connected=bool(js.get("connected")), host=js.get("host"), accounts=len(js.get("accounts") or {}),
                               posts=js.get("posts", 0), last_event=js.get("last_event"), error=js.get("error")),
                fastest=[dict(name=s.name, kind=s.kind, lat=round(statistics.median(s.lat), 1), new=s.new) for s in fastest],
                busiest=[dict(name=s.name, kind=s.kind, new=s.new, every=round(s.every)) for s in busiest],
                recent=list(EVENTS)[-max(0, min(400, recent)):], now=now)


def sources(kind="", group="", status="", q="", limit=300, offset=0):
    """Daftar sumber (polling) dengan status masing-masing; Bluesky (push) disertakan sebagai baris katalog."""
    if not _SRC and not _BSKY:
        load()
    now = time.time()
    rows = [row(s, now) for s in _SRC.values()]
    rows += [dict(id="bsky:" + b["d"][-10:], kind="bsky", name=b.get("n") or b["h"], host=b["h"], group=b.get("g", "SOC"), region=b.get("r", "GL"),
                  tier=b.get("t", 3), squawk=b.get("role") == "squawk", status="push", url=f"https://bsky.app/profile/{b['h']}",
                  followers=b.get("f")) for b in _BSKY]
    if kind:
        rows = [r for r in rows if r["kind"] == kind]
    if group:
        rows = [r for r in rows if r["group"] == group]
    if status:
        rows = [r for r in rows if r.get("status") == status]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r["name"].lower() or ql in (r.get("host") or "").lower()]
    rows.sort(key=lambda r: (r.get("tier", 3), r["kind"], r["name"].lower()))
    total = len(rows)
    return dict(total=total, rows=rows[offset:offset + max(1, min(3000, limit))])


def ops(limit=14):
    """Untuk menu THINKING: pemeriksaan yang sedang berjalan + jejak pemeriksaan terakhir (sumber, jenis, hasil, durasi)."""
    now = time.time()
    run = []
    for sid, t0 in sorted(POLLING.items(), key=lambda kv: kv[1])[:limit]:
        x = _SRC.get(sid)
        if x is not None:
            run.append(dict(name=x.name, kind=x.kind, host=x.host, sec=round(now - t0, 1)))
    last = sorted((x for x in _SRC.values() if x.last), key=lambda x: -x.last)[:limit]
    kinds = {}                                       # per jenis sumber: jumlah, kesehatan, pemeriksaan 60 dtk terakhir
    for x in _SRC.values():
        k = kinds.setdefault(x.kind, dict(n=0, ok=0, err=0, dead=0, wait=0, polls_min=0))
        k["n"] += 1
        st = _status_of(x, now)
        k[st] = k.get(st, 0) + 1
    for t, kind in list(_kpoll):
        if now - t <= 60 and kind in kinds:
            kinds[kind]["polls_min"] += 1
    return dict(running=run, inflight=STATE["inflight"], workers=CONCURRENCY, kinds=kinds,
                recent=[dict(t=round(x.last, 3), name=x.name, kind=x.kind, host=x.host, ms=x.ms, items=x.items, st=x.err or "ok")
                        for x in last])
