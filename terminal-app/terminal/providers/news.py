import asyncio
import hashlib
import re
import time
import calendar
import json
from urllib.parse import quote_plus
import feedparser
from .. import cpu
from ..http import fetch
from .. import store
from ..analytics import sentiment as S

G = "https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
GID = "https://news.google.com/rss/search?q={q}&hl=id&gl=ID&ceid=ID:id"


def gn(q, lang="en", when="1d"):
    base = GID if lang == "id" else G
    return base.format(q=quote_plus(f"{q} when:{when}"))


FEEDS = [
    # ---- jalur CEPAT (squawk / kabar kilat): ditarik tiap 20-60 dtk, tampil di menu SQUAWK
    ("FinancialJuice", "https://www.financialjuice.com/feed.ashx?xy=rss", ["MARKETS"]),
    ("Bloomberg Markets", "https://feeds.bloomberg.com/markets/news.rss", ["MARKETS"]),
    ("Bloomberg Economics", "https://feeds.bloomberg.com/economics/news.rss", ["MARKETS"]),
    ("Bloomberg Politics", "https://feeds.bloomberg.com/politics/news.rss", ["GEOPOLITICS"]),
    ("Bloomberg Technology", "https://feeds.bloomberg.com/technology/news.rss", ["TECH"]),
    ("Bloomberg Industries", "https://feeds.bloomberg.com/industries/news.rss", ["MARKETS"]),
    # ---- feed reguler
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", ["GEOPOLITICS"]),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", ["MARKETS"]),
    ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", ["TECH"]),
    ("BBC Middle East", "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml", ["MIDDLE EAST"]),
    ("BBC Asia", "https://feeds.bbci.co.uk/news/world/asia/rss.xml", ["ASIA"]),
    ("BBC Europe", "https://feeds.bbci.co.uk/news/world/europe/rss.xml", ["EUROPE"]),
    ("BBC US & Canada", "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml", ["UNITED STATES"]),
    # CNBC: feed RSS search.cnbc.com sering menolak (403) / macet -> diganti pencarian Google News per situs
    ("Google: CNBC Markets", gn("site:cnbc.com markets OR economy OR stocks"), ["MARKETS"]),
    ("Google: CNBC World", gn("site:cnbc.com world OR geopolitics OR energy"), ["GEOPOLITICS"]),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss", ["CRYPTO"]),
    ("Cointelegraph", "https://cointelegraph.com/rss", ["CRYPTO"]),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", ["GEOPOLITICS"]),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", ["MARKETS"]),
    ("MarketWatch Pulse", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse", ["MARKETS"]),
    ("Investing.com Forex", "https://www.investing.com/rss/news_1.rss", ["FOREX"]),
    ("MarketWatch Markets", "https://feeds.a.dj.com/rss/RSSMarketsMain.xml", ["MARKETS"]),
    ("Investing.com", "https://www.investing.com/rss/news.rss", ["MARKETS"]),
    ("EIA Today in Energy", "https://www.eia.gov/rss/todayinenergy.xml", ["COMMODITIES"]),
    ("Rigzone", "https://www.rigzone.com/news/rss/rigzone_latest.aspx", ["COMMODITIES"]),
    ("CNBC Indonesia", "https://www.cnbcindonesia.com/news/rss", ["INDONESIA"]),
    ("Kontan", "https://www.kontan.co.id/rss", ["INDONESIA"]),
    ("Antara Ekonomi", "https://www.antaranews.com/rss/ekonomi.xml", ["INDONESIA"]),
    ("CNBC Indonesia Market", "https://www.cnbcindonesia.com/market/rss", ["INDONESIA"]),
    ("Tempo Bisnis", "https://rss.tempo.co/bisnis", ["INDONESIA"]),
    ("Google: Markets", gn("stock market OR Wall Street"), ["MARKETS"]),
    ("Google: Oil", gn("oil prices OPEC crude"), ["COMMODITIES"]),
    ("Google: Gold", gn("gold price OR silver price OR copper"), ["COMMODITIES"]),
    ("Google: Forex", gn("forex dollar euro yen sterling"), ["FOREX"]),
    ("Google: Fed", gn("Federal Reserve OR FOMC OR Treasury yields"), ["UNITED STATES"]),
    ("Google: ECB", gn("ECB OR Bank of England OR eurozone"), ["EUROPE"]),
    ("Google: Crypto", gn("bitcoin OR ethereum OR crypto"), ["CRYPTO"]),
    ("Google: MidEast", gn("Iran OR Israel OR Houthi OR Gaza OR Yemen"), ["MIDDLE EAST", "GEOPOLITICS"]),
    ("Google: Ukraine", gn("Ukraine Russia"), ["EUROPE", "GEOPOLITICS"]),
    ("Google: Asia", gn("China economy OR Japan economy OR Asia markets"), ["ASIA"]),
    ("Google: Tech", gn("AI OR semiconductor OR Nvidia OR Big Tech"), ["TECH"]),
    ("Google: Indonesia", gn("IHSG OR rupiah OR Bank Indonesia OR ekonomi Indonesia", "id"), ["INDONESIA"]),
    ("Google: Indonesia Saham", gn("saham OR obligasi OR emas Indonesia", "id"), ["INDONESIA"]),
    # Media utama lewat pencarian Google News per situs (satu host andal; penerbit diambil dari akhiran judul)
    ("Google: Reuters Markets", gn("site:reuters.com markets OR economy OR business"), ["MARKETS"]),
    ("Google: Reuters World", gn("site:reuters.com world"), ["GEOPOLITICS"]),
    ("Google: Bloomberg", gn("site:bloomberg.com markets OR economy"), ["MARKETS"]),
    ("Google: Financial Times", gn("site:ft.com markets OR economy"), ["MARKETS"]),
    ("Google: WSJ", gn("site:wsj.com markets OR economy"), ["MARKETS"]),
    ("Google: Nikkei Asia", gn("site:asia.nikkei.com"), ["ASIA"]),
    ("Google: SCMP", gn("site:scmp.com economy OR china"), ["ASIA"]),
    ("Google: FXStreet", gn("site:fxstreet.com"), ["FOREX"]),
    ("Google: investingLive", gn("site:forexlive.com OR site:investinglive.com"), ["FOREX"]),
    ("Google: Kitco", gn("site:kitco.com gold"), ["COMMODITIES"]),
    ("Google: OilPrice", gn("site:oilprice.com"), ["COMMODITIES"]),
    ("Google: The Block / Decrypt", gn("site:theblock.co OR site:decrypt.co"), ["CRYPTO"]),
    ("Google: Bisnis.com", gn("site:bisnis.com", "id"), ["INDONESIA"]),
    # Rilis resmi bank sentral
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", ["UNITED STATES"]),
    ("Fed Speeches", "https://www.federalreserve.gov/feeds/speeches.xml", ["UNITED STATES"]),
    ("ECB Press", "https://www.ecb.europa.eu/rss/press.html", ["EUROPE"]),
    ("Bank of England", "https://www.bankofengland.co.uk/rss/news", ["EUROPE"]),
    ("Bank of Canada", "https://www.bankofcanada.ca/content_type/press-releases/feed/", ["MARKETS"]),
    # ================================================================================================================
    # GUDANG INFORMASI TAMBAHAN (semua gratis, tanpa akun/API key) - bahan bot: katalis, kejadian mendadak, fundamental.
    # ---- rilis resmi bank sentral & lembaga statistik (sumber paling akurat: angka resmi, bukan opini)
    ("Bank of Japan", "https://www.boj.or.jp/en/rss/whatsnew.xml", ["ASIA"]),
    ("Reserve Bank of Australia", "https://www.rba.gov.au/rss/rss-cb-media-releases.xml", ["MARKETS"]),
    ("BIS Press", "https://www.bis.org/doclist/all_pressrels.rss", ["MARKETS"]),
    ("BIS Central Bank Speeches", "https://www.bis.org/doclist/cbspeeches.rss", ["MARKETS"]),
    ("US BLS Releases", "https://www.bls.gov/feed/bls_latest.rss", ["UNITED STATES"]),
    ("US BEA Releases", "https://apps.bea.gov/rss/rss.xml", ["UNITED STATES"]),
    ("NY Fed Liberty Street", "https://libertystreeteconomics.newyorkfed.org/feed/", ["UNITED STATES"]),
    # ---- media ekonomi/bisnis besar (RSS resmi penerbit)
    ("NYT Business", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml", ["MARKETS"]),
    ("NYT Economy", "https://rss.nytimes.com/services/xml/rss/nyt/Economy.xml", ["UNITED STATES"]),
    ("Guardian Business", "https://www.theguardian.com/uk/business/rss", ["MARKETS"]),
    ("Guardian Economics", "https://www.theguardian.com/business/economics/rss", ["EUROPE"]),
    ("The Economist Finance", "https://www.economist.com/finance-and-economics/rss.xml", ["MARKETS"]),
    ("FT Markets", "https://www.ft.com/markets?format=rss", ["MARKETS"]),
    ("WSJ US Business", "https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness", ["UNITED STATES"]),
    ("WSJ Economy", "https://feeds.content.dowjones.io/public/rss/socialeconomyfeed", ["UNITED STATES"]),
    ("WSJ World", "https://feeds.content.dowjones.io/public/rss/RSSWorldNews", ["GEOPOLITICS"]),
    ("MarketWatch Real-time", "https://feeds.content.dowjones.io/public/rss/mw_realtimeheadlines", ["MARKETS"]),
    ("Sky News Business", "https://feeds.skynews.com/feeds/rss/business.xml", ["EUROPE"]),
    ("DW Business", "https://rss.dw.com/rdf/rss-en-bus", ["EUROPE"]),
    ("NPR Economy", "https://feeds.npr.org/1017/rss.xml", ["UNITED STATES"]),
    ("Fox Business Economy", "https://moxie.foxbusiness.com/google-publisher/economy.xml", ["UNITED STATES"]),
    ("Politico Economy", "https://rss.politico.com/economy.xml", ["UNITED STATES"]),
    ("Nikkei Asia", "https://asia.nikkei.com/rss/feed/nar", ["ASIA"]),
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", ["ASIA"]),
    ("Economic Times Economy", "https://economictimes.indiatimes.com/news/economy/rssfeeds/1373380680.cms", ["ASIA"]),
    # ---- data makro, komoditas, kripto (FXStreet langsung menolak program/403 -> tetap lewat Google News per situs di atas)
    ("Investing.com Economy", "https://www.investing.com/rss/news_14.rss", ["MARKETS"]),
    ("Investing.com Indicators", "https://www.investing.com/rss/news_95.rss", ["MARKETS"]),
    ("Investing.com Commodities", "https://www.investing.com/rss/news_11.rss", ["COMMODITIES"]),
    ("Calculated Risk", "https://www.calculatedriskblog.com/feeds/posts/default?alt=rss", ["UNITED STATES"]),
    ("Mining.com", "https://www.mining.com/feed/", ["COMMODITIES"]),
    ("Decrypt", "https://decrypt.co/feed", ["CRYPTO"]),
    # ---- Indonesia
    ("CNN Indonesia Ekonomi", "https://www.cnnindonesia.com/ekonomi/rss", ["INDONESIA"]),
    ("Liputan6 Bisnis", "https://feed.liputan6.com/rss/bisnis", ["INDONESIA"]),
    ("Detik Finance", "https://finance.detik.com/rss", ["INDONESIA"]),
    # ---- Google News per topik ekonomi (satu host andal; penerbit asli diambil dari akhiran judul)
    ("Google: US Data", gn('CPI OR PCE OR "nonfarm payrolls" OR "jobless claims" OR "retail sales" OR GDP economy'), ["UNITED STATES"]),
    ("Google: Central Banks", gn('"rate decision" OR "holds rates" OR "cuts rates" OR "raises rates" central bank'), ["MARKETS"]),
    ("Google: BOJ / PBOC", gn('"Bank of Japan" OR PBOC OR "People\'s Bank of China"'), ["ASIA"]),
    ("Google: RBA / RBNZ / SNB / BoC", gn('"Reserve Bank of Australia" OR RBNZ OR "Swiss National Bank" OR "Bank of Canada"'), ["MARKETS"]),
    ("Google: Bonds", gn('"Treasury yields" OR "bond yields" OR "bond market"'), ["MARKETS"]),
    ("Google: Tariffs & Trade", gn('tariffs OR "trade war" OR "trade deal" OR "export controls"'), ["GEOPOLITICS"]),
    ("Google: IMF / World Bank / OECD", gn('IMF OR "World Bank" OR OECD economic outlook'), ["MARKETS"]),
    ("Google: China Data", gn('"China PMI" OR "China GDP" OR "China exports" OR "China inflation"'), ["ASIA"]),
    ("Google: Europe Data", gn('"eurozone inflation" OR "eurozone PMI" OR "German economy" OR "UK inflation"'), ["EUROPE"]),
    ("Google: Natural Gas", gn('"natural gas" OR "LNG prices"'), ["COMMODITIES"]),
    ("Google: AP Business", gn("site:apnews.com business OR economy"), ["MARKETS"]),
    ("Google: Yahoo Finance", gn("site:finance.yahoo.com markets OR economy"), ["MARKETS"]),
    ("Google: Barron's", gn("site:barrons.com"), ["MARKETS"]),
    ("Google: Bank Indonesia / BPS", gn('"Bank Indonesia" OR "BI-Rate" OR "BPS" inflasi OR "neraca perdagangan"', "id"), ["INDONESIA"]),
    ("Google: IDX Channel / Investor / Katadata", gn("site:idxchannel.com OR site:investor.id OR site:katadata.co.id", "id"), ["INDONESIA"]),
]
OFFICIAL = {"Federal Reserve", "Fed Speeches", "ECB Press", "Bank of England", "Bank of Canada", "Bank of Japan", "Reserve Bank of Australia",
            "BIS Press", "BIS Central Bank Speeches", "US BLS Releases", "US BEA Releases", "NY Fed Liberty Street"}
# Media/blog yang tidak perlu ditarik tiap 90 dtk (jarang terbit): cukup tiap 5 menit.
SLOW = {"NYT Business", "NYT Economy", "Guardian Business", "Guardian Economics", "The Economist Finance", "FT Markets", "WSJ US Business", "WSJ Economy",
        "WSJ World", "Sky News Business", "DW Business", "NPR Economy", "Fox Business Economy", "Politico Economy", "Nikkei Asia", "Economic Times Markets",
        "Economic Times Economy", "Investing.com Economy", "Investing.com Indicators", "Investing.com Commodities", "Calculated Risk", "Mining.com", "Decrypt",
        "CNN Indonesia Ekonomi", "Liputan6 Bisnis", "Detik Finance"}
# Satu putaran (tiap 15 dtk) paling banyak menarik sekian feed dari host yang sama: puluhan kueri Google News tidak dikirim
# sekaligus (menghindari pembatasan 429/503); sisanya ikut putaran berikutnya.
MAX_PER_HOST = 8
# Google News: 43 kueri dari satu IP. Dulu sampai 8 kueri serentak per putaran -> Google sesekali menahan/memutus koneksi
# (terlihat "news.google.com ConnectTimeout" yang datang & pergi). Kini paling banyak 4 per putaran 15 dtk (16/menit),
# tetap cukup untuk menyegarkan ke-43 kueri tiap ±5 menit sesuai jadwalnya (satu siklus penuh ±3 menit).
HOST_CAP = {"news.google.com": 4}
# Gangguan SESAAT (timeout / koneksi putus / 5xx) pada satu feed: dicoba lagi lebih cepat (30 dtk, berlipat sampai
# jadwal normalnya) daripada menunggu jadwal penuh (Google 5 menit) -> data tetap segar dan pulih sendiri.
_fails = {}


def host_cap(host):
    return HOST_CAP.get(host, MAX_PER_HOST)


# Jalur cepat: jeda pendek. FinancialJuice adalah feed squawk real-time; Bloomberg RSS resmi diperbarui per menit.
# FinancialJuice membatasi ~1 permintaan/menit per IP (429 + Retry-After) -> 60 dtk dan Retry-After dihormati.
# Feed cepat diperiksa di loop tersendiri (tiap 3 dtk, server.py) memakai permintaan bersyarat (ETag / If-Modified-Since):
# bila belum ada posting baru, server sumber hanya menjawab 304 tanpa isi -> bisa diperiksa sering tanpa membebani.
FAST = {"FinancialJuice": 60, "Bloomberg Markets": 15, "Bloomberg Economics": 15, "Bloomberg Politics": 20,
        "Bloomberg Technology": 30, "Bloomberg Industries": 30}
# Awalan nama sumber di judul feed tertentu ("FinancialJuice: Fed's Waller ...") dibuang agar judul bersih.
PREFIX = {"FinancialJuice": re.compile(r"^\s*FinancialJuice:\s*", re.I)}


def _every(name):
    """Jeda minimal antar pengambilan per feed (detik): cepat 20-90 dtk, Google News 5 menit, bank sentral 15 menit."""
    if name in FAST:
        return FAST[name]
    if name.startswith("Google"):
        return 300
    if name in OFFICIAL:
        return 900
    if name in SLOW:
        return 300
    return 90


def is_fast(it):
    return bool(it.get("fast")) or it.get("feed") in FAST or it.get("feed") in ("X", "TG", "CAL")

# Feed dihapus karena endpoint sudah mati/ditolak (terlihat di "Status sumber data"):
#   finance.yahoo.com/news/rssindex (404), oilprice.com/rss/main (500), bisnis.com/rss (403 anti-bot),
#   search.cnbc.com (403 / timeout). OilPrice, Bisnis.com & CNBC kini lewat pencarian Google News per situs.
# Puluhan feed saling menggantikan, jadi kegagalan satu feed tidak boleh memunculkan lencana "sumber bermasalah".
from urllib.parse import urlparse as _up
from .. import health as _health
from ..universe import CB_FEEDS as _CBF
for _n, _u, _h in FEEDS:
    if _up(_u).netloc != "news.google.com":
        _health.mark_optional(_up(_u).netloc)
for _u in _CBF.values():
    _health.mark_optional(_up(_u).netloc)

SECTIONS = ["FAST NEWS", "MARKETS", "GEOPOLITICS", "CRYPTO", "COMMODITIES", "FOREX", "TECH", "UNITED STATES", "EUROPE", "ASIA", "MIDDLE EAST", "INDONESIA"]
_items = {}
_state = dict(last_fetch=0, new_last=0, errors={}, ok={}, pending=[])
_pulled = {}               # nama feed -> waktu pengambilan terakhir
_valid = {}                # nama feed -> (ETag, Last-Modified) untuk permintaan bersyarat
_G_SPLIT = re.compile(r"\s+-\s+([^-]{2,40})$")


def _norm(title):
    return re.sub(r"[^a-z0-9 ]", "", title.lower())[:90].strip()


def _parse(name, text, hints):
    fp = feedparser.parse(text)
    out = []
    now = time.time()
    for e in fp.entries[:60]:
        title = (e.get("title") or "").strip()
        if name in PREFIX:
            title = PREFIX[name].sub("", title)
        if not title or len(title) < 12:
            continue
        src = name
        if name.startswith("Google"):
            m = _G_SPLIT.search(title)
            if m:
                src = m.group(1).strip()
                title = title[: m.start()].strip()
            elif getattr(e, "source", None):
                src = e.source.get("title", name)
        ts = now
        for k in ("published_parsed", "updated_parsed"):
            if e.get(k):
                ts = calendar.timegm(e[k])
                break
        if ts > now + 600:
            ts = now
        if now - ts > 3 * 86400:
            continue
        summary = re.sub(r"<[^>]+>", " ", e.get("summary", "") or "")[:240].strip()
        out.append(dict(title=title, source=src, link=e.get("link", ""), ts=int(ts), summary=summary, hints=list(hints), feed=name))
    return out


def _id(title):
    return hashlib.sha1(_norm(title).encode()).hexdigest()[:16]


def _enrich(it):
    title = it["title"]
    cats = S.categories(title, it["hints"])
    it["cats"] = cats
    it["sent"] = S.sentiment_label(title)
    it["prio"] = S.priority(title)
    it["flash"] = S.is_flash(title, it["source"])
    it["off"] = it.get("feed") in OFFICIAL or S.official(it["source"])          # rilis resmi bank sentral / lembaga statistik
    it["t1"] = it["off"] or S.tier1(it["source"]) or S.tier1(it["feed"])
    it["tags"] = S.tags(title)
    it["id"] = _id(title)
    return it


def _enrich_new(items, known):
    """Klasifikasi (kategori, sentimen, prioritas, tag: regex berat) HANYA untuk judul yang belum ada di feed.
    Dipanggil di thread parser (bukan event loop): dulu setiap putaran mengklasifikasi ulang ribuan judul duplikat
    di event loop (±0,4 dtk per putaran dengan 110 feed -> PING melonjak)."""
    seen = set()
    out = []
    for it in items:
        iid = _id(it["title"])
        if iid in known or iid in seen:
            out.append(dict(it, id=iid))
            continue
        seen.add(iid)
        out.append(_enrich(it))
    return out


def _retry_after(exc):
    resp = getattr(exc, "response", None)
    try:
        return float(resp.headers.get("retry-after"))
    except Exception:
        return None


async def _pull(name, url, hints):
    try:
        hdr = {"Accept": "application/rss+xml, application/xml, text/xml, */*"}
        etag, lastmod = _valid.get(name, (None, None))
        if etag:
            hdr["If-None-Match"] = etag
        if lastmod:
            hdr["If-Modified-Since"] = lastmod
        # feed cepat: tanpa pengulangan otomatis (pengulangan langsung hanya memperpanjang pembatasan 429)
        r = await fetch(url, retries=0 if name in FAST else 1, headers=hdr, ok_status=(304,))
        if r.status_code == 304:                        # belum ada yang baru (respons kosong, sangat ringan)
            _state["ok"][name] = _state["ok"].get(name, 0)
            _state["errors"].pop(name, None)
            return []
        v = (r.headers.get("etag"), r.headers.get("last-modified"))
        if v[0] or v[1]:
            _valid[name] = v
        items = await cpu.parse(_parse, name, r.text, hints)
        _state["ok"][name] = len(items)
        _state["errors"].pop(name, None)
        _fails.pop(name, None)
        return items
    except Exception as exc:
        _state["errors"][name] = str(exc)[:120]
        _state["ok"].pop(name, None)
        ra = _retry_after(exc)
        if ra:                                          # 429: tunggu sesuai permintaan server sebelum mencoba lagi
            _pulled[name] = time.time() + ra + 2 - _every(name)
        elif _transient(exc):                           # gangguan sesaat: coba lagi segera (30 dtk, 60, 120, ... <= jadwal)
            n = _fails[name] = _fails.get(name, 0) + 1
            wait = min(_every(name), 30 * 2 ** min(n - 1, 5))
            _pulled[name] = time.time() + wait - _every(name)
        return []


def _transient(exc):
    import httpx
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError)):
        return True
    st = getattr(getattr(exc, "response", None), "status_code", None) or getattr(exc, "status", None)
    return st in (500, 502, 503, 504)


PUSH_MAX_AGE = 1800        # hanya berita <= 30 menit yang didorong realtime (muatan awal saat start tidak membanjiri browser)
PUSH_MAX = 60


def ingest(items):
    """Masukkan item baru ke feed (dipakai RSS & X). Dedup per judul; 'seen' = kapan terminal PERTAMA melihatnya
    (dipakai untuk mengukur kecepatan sumber). Penulisan DB di thread. Mengembalikan jumlah item baru."""
    added, rows, now = 0, [], int(time.time())
    for it in items:
        if now - it.get("ts", now) > 3 * 86400:            # posting lama (mis. akun yang lama tidak aktif) tidak dianggap baru
            continue
        iid = it.get("id") or _id(it["title"])
        old = _items.get(iid)
        if old:                                             # duplikat: cukup cek sumbernya (murah), tanpa klasifikasi ulang
            off = it.get("off") if "cats" in it else (it.get("feed") in OFFICIAL or S.official(it["source"]))
            it["off"] = off
            it["t1"] = it["t1"] if "cats" in it else (off or S.tier1(it["source"]) or S.tier1(it.get("feed")))
            if it["t1"] and not old["t1"]:
                old["t1"] = True
            if it.get("off") and not old.get("off"):        # judul sama juga dirilis sumber resmi: tandai resmi
                old["off"] = True
            if it["source"] != old["source"]:               # konfirmasi lintas sumber (dipakai bot: lebih banyak sumber = lebih yakin)
                srcs = old.setdefault("srcs", [old["source"]])
                if it["source"] not in srcs and len(srcs) < 12:
                    srcs.append(it["source"])
            if is_fast(it) and not old.get("fast"):     # judul sama dari sumber cepat: tandai cepat, simpan sumber tercepat
                old["fast"] = True
            continue
        if "cats" not in it:                                # belum diklasifikasi di thread (mis. X / Telegram): sekarang
            it = _enrich(it)
        it["seen"] = now
        it["fast"] = is_fast(it)
        _items[it["id"]] = it
        added += 1
        rows.append((it["id"], it["ts"], it["source"], it["title"], it["link"],
                     json.dumps({k: it.get(k) for k in ("cats", "sent", "prio", "flash", "t1", "off", "tags", "fast", "seen")})))
    if rows:
        _state["pending"].extend(rows)
        fresh = [_items[r[0]] for r in rows]
        try:
            from .. import stream
            push = sorted([it for it in fresh if now - it["ts"] <= PUSH_MAX_AGE], key=lambda it: it["ts"])[-PUSH_MAX:]
            for it in push:                                 # berita baru -> semua browser yang terbuka, seketika (SSE)
                stream.publish("news", dict(_public(it), seen=it["seen"], feed=it.get("feed"), summary=(it.get("summary") or "")[:200]))
        except Exception:
            pass
        try:
            from .. import notify
            notify.on_news(fresh)                           # berita HIGH IMPACT baru -> notifikasi
        except Exception:
            pass
    return added


async def _flush():
    rows, _state["pending"] = _state["pending"], []
    if rows:
        try:
            await asyncio.to_thread(store.executemany, "INSERT OR IGNORE INTO news(id,ts,source,title,link,payload) VALUES(?,?,?,?,?,?)", rows)
        except Exception:
            pass


def _due(now, force=False, fast=None):
    """Feed yang jatuh tempo, paling lama tertunda dulu; maks. MAX_PER_HOST per host per putaran (kecuali force).
    fast=True: hanya feed cepat (loop 3 dtk) · fast=False: selain feed cepat (loop 15 dtk) · None: semua."""
    cand = [(n, u, h) for n, u, h in FEEDS if (fast is None or (n in FAST) == fast) and (force or now - _pulled.get(n, 0) >= _every(n))]
    if force:
        return cand
    cand.sort(key=lambda f: -((now - _pulled.get(f[0], 0)) / _every(f[0])))
    per, out = {}, []
    for f in cand:
        host = _up(f[1]).netloc
        if per.get(host, 0) >= host_cap(host):
            continue
        per[host] = per.get(host, 0) + 1
        out.append(f)
    return out


async def refresh(force=False, fast=None):
    now = time.time()
    due = _due(now, force, fast)
    for n, _, _ in due:
        _pulled[n] = now
    results = await asyncio.gather(*[_pull(n, u, h) for n, u, h in due])
    batch = [it for items in results for it in items]
    if batch:
        batch = await cpu.parse(_enrich_new, batch, set(_items))
    added = ingest(batch)
    cutoff = time.time() - 3 * 86400
    for k in [k for k, v in _items.items() if v["ts"] < cutoff]:
        _items.pop(k, None)
    await _flush()
    _state["last_fetch"] = int(time.time())
    if due:
        _state["new_last"] = added
    return added


def squawk(since=0, n=80, max_age=86400):
    """Headline tercepat (X/FinancialJuice/Bloomberg + kabar kilat sumber lain), urut waktu pertama terlihat.
    since: hanya item yang terlihat SETELAH waktu ini (detik epoch) - jawaban polling sangat kecil."""
    now = time.time()
    pool = [v for v in _items.values() if now - v["ts"] <= max_age and (v.get("fast") or v["flash"] or v["prio"] == "CRIT")]
    if since:
        pool = [v for v in pool if v.get("seen", v["ts"]) > since]
    pool.sort(key=lambda v: (-(v.get("seen") or v["ts"]), -v["ts"]))
    return [dict(_public(v), seen=v.get("seen") or v["ts"], fast=bool(v.get("fast")), feed=v.get("feed")) for v in pool[:n]]


# Sumber yang pernah disuntikkan ke feed berita tetapi kini hanya dipakai sebagai data pendukung bot (tidak ditampilkan).
RETIRED_SOURCES = ("Polymarket",)


def load_cached():
    try:
        # sisa baris lama dari sumber yang sudah tidak ditampilkan dihapus sekali saat mulai
        store.execute(f"DELETE FROM news WHERE source IN ({','.join('?' * len(RETIRED_SOURCES))})", RETIRED_SOURCES)
    except Exception:
        pass
    try:
        rows = store.query("SELECT * FROM news WHERE ts>? ORDER BY ts DESC LIMIT 1500", (int(time.time()) - 2 * 86400,))
    except Exception:
        return
    for r in rows:
        if r["source"] in RETIRED_SOURCES:
            continue
        try:
            p = json.loads(r["payload"])
        except Exception:
            continue
        _items[r["id"]] = dict(id=r["id"], ts=r["ts"], source=r["source"], title=r["title"], link=r["link"], summary="", hints=[], feed=r["source"], **p)


def all_items(max_age=86400):
    now = time.time()
    return sorted([v for v in _items.values() if now - v["ts"] <= max_age], key=lambda x: -x["ts"])


def _public(it):
    return dict(id=it["id"], ts=it["ts"], title=it["title"], source=it["source"], link=it["link"], sent=it["sent"], prio=it["prio"], flash=it["flash"], t1=it["t1"], tags=it["tags"],
                fast=bool(it.get("fast")), off=bool(it.get("off")), n_src=len(it.get("srcs") or [it["source"]]))


def session_label():
    h = time.gmtime().tm_hour
    if 0 <= h < 7:
        return "ASIA MKT"
    if 7 <= h < 13:
        return "EUROPE MKT"
    if 13 <= h < 21:
        return "US MKT"
    return "ASIA MKT"


def board(per=14):
    items = all_items()
    now = time.time()
    sections = {}
    for sec in SECTIONS:
        if sec == "FAST NEWS":
            pool = [i for i in items if i.get("fast") or i["flash"] or i["prio"] == "CRIT" or (i["t1"] and i["prio"])]
        else:
            pool = [i for i in items if sec in i["cats"]]
        recent = [i for i in pool if now - i["ts"] < 600]
        base = max(1, len([i for i in pool if now - i["ts"] < 86400]) / 144)
        sections[sec] = dict(items=[_public(i) for i in pool[:per]], total=len(pool), recent=len(recent), spike=int(len(recent) >= max(3, 2 * base)) * len(recent))
    last30 = [i for i in items if now - i["ts"] < 1800]
    stats = dict(session=session_label(), articles=len(items), flow=round(len(last30) / 30, 1), spikes=sum(1 for s in sections.values() if s["spike"]),
                 priority=sum(1 for i in items if i["prio"] or i["flash"]), delta=_state["new_last"], last_fetch=_state["last_fetch"], feeds_ok=len(_state["ok"]), feeds_total=len(FEEDS))
    return dict(sections=sections, stats=stats)


def ticker_alert():
    for i in all_items(6 * 3600):
        if i["prio"] == "CRIT" and i["t1"]:
            return _public(i)
    for i in all_items(6 * 3600):
        if i["prio"]:
            return _public(i)
    return None


def live_feed(n=40):
    return [_public(i) for i in all_items(12 * 3600)[:n]]


def search(q, n=40):
    q = q.lower()
    return [_public(i) for i in all_items(3 * 86400) if q in i["title"].lower()][:n]


def status():
    return dict(ok=_state["ok"], errors=_state["errors"], items=len(_items), last_fetch=_state["last_fetch"])


async def fetch_feed_url(url, name="feed", hints=(), n=15):
    try:
        r = await fetch(url, retries=1)
        items = await cpu.parse(_parse, name, r.text, list(hints))
        return [_public(_enrich(i)) for i in sorted(items, key=lambda x: -x["ts"])[:n]]
    except Exception:
        return []
