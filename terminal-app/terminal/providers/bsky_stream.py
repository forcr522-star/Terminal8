"""Bluesky JETSTREAM - berita PUSH realtime (±1 dtk setelah diposting), GRATIS tanpa akun / API key.

Jetstream adalah layanan resmi Bluesky yang mengalirkan setiap posting lewat WebSocket. Terminal hanya berlangganan akun
tertentu (`wantedDids`), jadi lalu lintasnya kecil. Dibanding polling (Bluesky tiap 2 menit, Telegram tiap 10 dtk), posting
langsung masuk feed, menu SQUAWK, notifikasi, dan browser (SSE) dalam hitungan detik.

  - Akun SQUAWK (BSKY_ACCOUNTS, bawaan Walter Bloomberg) : setiap posting = headline cepat.
  - Akun MEDIA (BSKY_STREAM_ACCOUNTS, bawaan Reuters, AP, Bloomberg, WSJ, FT, ...): posting masuk gudang berita bot; hanya
    yang relevan pasar (kategori pasar/forex/komoditas/kripto, prioritas HIGH/CRIT, FLASH) dijadikan headline cepat,
    supaya berita gaya hidup/olahraga tidak membanjiri SQUAWK & notifikasi.
  - Akun JARINGAN SUMBER (katalog providers/newsnet_sources.json: ratusan kantor berita, lembaga, ekonom & analis): hanya
    posting yang RELEVAN (kategori/prioritas/tag dari judul) yang masuk feed; bukan headline cepat, dan notifikasi hanya dari
    akun tier-1. DID sudah ada di katalog (tanpa resolve). Daftar besar dikirim lewat pesan `options_update` setelah
    tersambung (requireHello), bukan di URL.
Handle -> DID lewat API publik Bluesky (disimpan 7 hari). Putus -> tersambung ulang otomatis (berpindah host) dan
melanjutkan dari posisi terakhir (cursor) sehingga posting selama putus tidak hilang.
"""
import asyncio
import datetime as dt
import json
import os
import time
from urllib.parse import urlencode

from .. import config, health
from .. import http as H
from ..analytics import sentiment as S
from . import social

ENABLED = os.getenv("BSKY_STREAM", "1") != "0"
HOSTS = [h.strip() for h in os.getenv("BSKY_JETSTREAM", "jetstream2.us-east.bsky.network,jetstream1.us-east.bsky.network,"
                                                         "jetstream1.us-west.bsky.network,jetstream2.us-west.bsky.network").split(",") if h.strip()]
NEWS = {"reuters.com": "Reuters", "apnews.com": "AP", "bloomberg.com": "Bloomberg", "wsj.com": "WSJ", "ft.com": "Financial Times",
        "economist.com": "The Economist", "nytimes.com": "NYT", "cnbc.com": "CNBC", "axios.com": "Axios", "politico.com": "Politico"}
MEDIA = [a.strip().lstrip("@").lower() for a in os.getenv("BSKY_STREAM_ACCOUNTS", ",".join(NEWS)).split(",") if a.strip()]
RESOLVE = "https://public.api.bsky.app/xrpc/com.atproto.identity.resolveHandle"
REFRESH_ACCOUNTS = 6 * 3600
MARKET_CATS = {"MARKETS", "FOREX", "COMMODITIES", "CRYPTO"}
URL_DIDS_MAX = 100                   # lebih dari ini: DID dikirim lewat pesan options_update (URL tetap pendek); batas Jetstream 10.000
for _h in HOSTS:
    health.mark_optional(_h)

STATE = dict(connected=False, host=None, since=None, last_event=None, last_post=None, posts=0, fast=0, error=None, reconnects=0,
             accounts={}, unresolved=[])


@H.cached(7 * 86400, persist=True, stale_ok=30 * 86400)
async def resolve(handle):
    """Handle Bluesky -> DID (did:plc:...)."""
    r = await H.fetch(RESOLVE, params={"handle": handle}, retries=1, quiet=True)
    did = (r.json() or {}).get("did")
    if not did or not str(did).startswith("did:"):
        raise ValueError(f"handle {handle} tidak ditemukan")
    return did


async def accounts():
    """{did: dict(handle, name, squawk)} untuk akun squawk + media. Handle yang gagal dicatat (dicoba lagi nanti)."""
    want = [(a.strip().lstrip("@").lower(), True) for a in config.BSKY_ACCOUNTS] + [(m, False) for m in MEDIA]
    out, bad = {}, []
    for handle, squawk in want:
        try:
            did = await resolve(handle)
        except Exception:
            bad.append(handle)
            continue
        name = social.KNOWN.get(handle, (None,))[0] or NEWS.get(handle) or handle
        if did in out:
            out[did]["squawk"] = out[did]["squawk"] or squawk
            continue
        out[did] = dict(handle=handle, name=name, squawk=squawk)
    try:                                                # akun jaringan sumber berita (katalog, DID sudah diketahui)
        from . import newsnet
        for b in newsnet.bsky_accounts():
            if b["did"] not in out:
                out[b["did"]] = dict(handle=b["handle"], name=b["name"], squawk=False, net=True, tier=b["tier"], group=b["group"],
                                     hints=b["hints"])
    except Exception as exc:
        STATE["error"] = f"katalog jaringan: {type(exc).__name__}"
    STATE["accounts"] = {v["handle"]: ("squawk" if v["squawk"] else "net" if v.get("net") else "media") for v in out.values()}
    STATE["unresolved"] = bad
    return out


def url_for(host, accs, cursor=None, hello=False):
    """URL langganan. hello=True: daftar DID tidak di URL - dikirim lewat options_update setelah tersambung (requireHello)."""
    if hello:
        q = [("wantedCollections", "app.bsky.feed.post"), ("requireHello", "true")]
    else:
        q = [("wantedCollections", "app.bsky.feed.post")] + [("wantedDids", d) for d in sorted(accs)]
    if cursor:
        q.append(("cursor", str(int(cursor))))
    base = host if "://" in host else f"wss://{host}"         # host boleh berupa URL lengkap (mis. ws://127.0.0.1:9000 untuk uji)
    return f"{base.rstrip('/')}/subscribe?{urlencode(q)}"


def options_msg(accs):
    """Pesan options_update Jetstream: filter koleksi + daftar DID (dipakai saat requireHello)."""
    return json.dumps({"type": "options_update", "payload": {"wantedCollections": ["app.bsky.feed.post"], "wantedDids": sorted(accs),
                                                             "maxMessageSizeBytes": 1_000_000}})


def market_relevant(title):
    return bool(MARKET_CATS & set(S.categories(title))) or S.priority(title) in ("HIGH", "CRIT") or S.is_flash(title)


def parse_event(msg, accs, now=None):
    """Satu pesan Jetstream -> item berita (atau None). Hanya posting BARU (bukan balasan/hapus/repost) dari akun yang diikuti."""
    try:
        d = json.loads(msg) if isinstance(msg, (str, bytes, bytearray)) else msg
    except Exception:
        return None
    if not isinstance(d, dict) or d.get("kind") != "commit":
        return None
    c = d.get("commit") or {}
    acc = accs.get(d.get("did"))
    if acc is None or c.get("operation") != "create" or c.get("collection") != "app.bsky.feed.post":
        return None
    rec = c.get("record") or {}
    if rec.get("reply"):
        return None
    title, summary = social.headline(rec.get("text"))
    if len(title) < 12:
        return None
    now = now or time.time()
    try:
        ts = int(dt.datetime.fromisoformat(str(rec.get("createdAt")).replace("Z", "+00:00")).timestamp())
    except Exception:
        ts = int(now)
    if ts > now + 60:                                   # jam pengirim maju: pakai waktu terima
        ts = int(now)
    if acc.get("net"):
        from . import newsnet
        if not newsnet.lang_ok(rec.get("text"), rec.get("langs")):
            return None                                 # akun jaringan: hanya posting en/id (klasifikasi kata kunci en/id)
        return _net_item(acc, title, summary, ts, c.get("rkey", ""))
    fast = bool(acc["squawk"]) or market_relevant(title)
    return dict(title=title, source=f"{acc['name']} (Bluesky)", link=f"https://bsky.app/profile/{acc['handle']}/post/{c.get('rkey', '')}", ts=ts,
                summary=summary, hints=["MARKETS"] if fast else [], feed="BSKY", fast=fast,
                via=f"Bluesky Jetstream realtime · {acc['handle']}")


def _net_item(acc, title, summary, ts, rkey):
    """Posting akun jaringan sumber: hanya yang relevan (kategori/prioritas/kilat/tag dari JUDUL). Diklasifikasi di sini sekali
    (news._enrich) supaya status tier-1 akun katalog tidak tertimpa; bukan headline cepat; tanpa notifikasi kecuali tier-1."""
    from . import news
    it = news._enrich(dict(title=title, source=f"{acc['name']} (Bluesky)", link=f"https://bsky.app/profile/{acc['handle']}/post/{rkey}", ts=ts,
                           summary=summary, hints=[], feed="BSKY", fast=False, via=f"Bluesky Jetstream realtime · {acc['handle']}"))
    if not (it["cats"] or it["prio"] or it["flash"] or it["tags"]):
        return None
    hints = list(acc.get("hints") or [])
    it["hints"] = hints
    it["cats"] = hints + [c for c in it["cats"] if c not in hints]      # = S.categories(title, hints), tanpa regex ulang
    if acc.get("tier") == 1:
        it["t1"] = True
    if not it["t1"]:
        it["quiet"] = 1
    it["net"] = 1
    return it


def on_message(msg, accs):
    """Proses satu pesan: posisi cursor + masukkan item ke feed berita. Mengembalikan item (atau None)."""
    from . import news
    try:
        d = json.loads(msg) if isinstance(msg, (str, bytes, bytearray)) else msg
    except Exception:
        return None
    if isinstance(d, dict) and d.get("time_us"):
        STATE["cursor"] = int(d["time_us"])
    STATE["last_event"] = time.time()
    it = parse_event(d, accs)
    if it is None:
        return None
    STATE["posts"] += 1
    STATE["fast"] += int(it["fast"])
    STATE["last_post"] = it["ts"]
    if news.ingest([it]):
        H.bump()
        if it.get("net"):
            try:
                from . import newsnet
                newsnet.note_push(it, accs.get(d.get("did")) or {})
            except Exception:
                pass
    return it


async def run(connect=None, sleep=asyncio.sleep):
    """Tersambung terus ke Jetstream. connect: pengganti websockets.connect (pengujian)."""
    if not ENABLED:
        STATE["error"] = "dimatikan (BSKY_STREAM=0)"
        return
    if connect is None:
        import websockets
        connect = websockets.connect
    await sleep(3)
    hi, fails, accs, accs_at = 0, 0, {}, 0.0
    while True:
        if not accs or time.time() - accs_at > REFRESH_ACCOUNTS:
            try:
                accs, accs_at = await accounts(), time.time()
            except Exception as exc:
                STATE["error"] = f"{type(exc).__name__}: {str(exc)[:100]}"
        if not accs:
            STATE.update(connected=False, error=STATE.get("error") or "akun Bluesky belum terbaca (dicoba lagi 5 menit)")
            await sleep(300)
            accs_at = 0
            continue
        host = HOSTS[hi % len(HOSTS)]
        cur = STATE.get("cursor")
        if cur and time.time() - cur / 1e6 > 3600:     # putus lama: tidak memutar ulang lebih dari 1 jam
            cur = None
        hello = len(accs) > URL_DIDS_MAX
        try:
            async with connect(url_for(host, accs, cur - 2_000_000 if cur else None, hello=hello), max_size=2 ** 20, open_timeout=15,
                               ping_interval=20, ping_timeout=40, close_timeout=3) as ws:
                if hello:
                    await ws.send(options_msg(accs))
                STATE.update(connected=True, host=host, since=time.time(), error=None)
                fails = 0
                async for msg in ws:
                    on_message(msg, accs)
                    if time.time() - accs_at > REFRESH_ACCOUNTS:
                        break                           # daftar akun diperbarui: sambung ulang dengan DID terbaru
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            STATE["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
            fails += 1
            hi += 1                                     # coba host Jetstream lain
        STATE["connected"] = False
        STATE["reconnects"] += 1
        await sleep(min(60, 2 ** min(fails, 6)))


def status():
    s = dict(STATE)
    s.pop("cursor", None)
    return s
