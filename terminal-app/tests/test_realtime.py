"""Berita REALTIME (hitungan detik): stream SSE ke browser, Bluesky Jetstream (WebSocket push), feed cepat dengan
permintaan bersyarat (ETag/304), dan burst kalender di jam rilis data ekonomi. Diuji dengan server SUNGGUHAN lokal
(uvicorn, WebSocket, HTTP) - tanpa internet."""
import asyncio
import datetime as dt
import http.server
import json
import socket
import threading
import time

import httpx
import pytest

from terminal import notify, notify_watch as W, stream
from terminal.providers import bsky_stream as B, news


def run(c):
    return asyncio.run(c)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(autouse=True)
def _iso(monkeypatch):
    monkeypatch.setattr(news, "_items", {})
    stream.reset()
    yield
    stream.reset()


# ------------------------------------------------------------------------------------------------ stream SSE
def test_stream_publish_from_thread_reaches_subscriber_fast_and_replays_missed():
    async def main():
        stream.bind()
        gen = stream.sse(None, heartbeat=5)
        assert (await gen.__anext__()).startswith("retry:")
        nxt = asyncio.ensure_future(gen.__anext__())
        await asyncio.sleep(0.05)
        t0 = time.perf_counter()
        threading.Thread(target=stream.publish, args=("news", {"id": "a1", "title": "Fed cuts rates"})).start()   # dari thread lain
        chunk = await asyncio.wait_for(nxt, 2)
        dt_ = time.perf_counter() - t0
        assert "event: news" in chunk and '"Fed cuts rates"' in chunk and dt_ < 0.2
        sid = int(chunk.split("id: ")[1].split("\n")[0])
        await gen.aclose()
        stream.publish("notify", {"id": "n1", "title": "terlewat 1"})
        stream.publish("notify", {"id": "n2", "title": "terlewat 2"})
        g2 = stream.sse(str(sid), heartbeat=5)                       # tersambung ulang: Last-Event-ID
        await g2.__anext__()
        got = [await g2.__anext__(), await g2.__anext__()]
        await g2.aclose()
        assert "terlewat 1" in got[0] and "terlewat 2" in got[1]
    run(main())


def test_heartbeat_keeps_connection_alive():
    async def main():
        stream.bind()
        g = stream.sse(None, heartbeat=0.1)
        await g.__anext__()
        assert (await asyncio.wait_for(g.__anext__(), 1)).startswith(": hb")
        await g.aclose()
    run(main())


def test_new_news_and_notifications_are_published():
    now = int(time.time())
    news.ingest([dict(title="Breaking: ECB raises rates unexpectedly", source="Reuters", link="#", ts=now - 5, summary="", hints=[], feed="Google: X"),
                 dict(title="Old archived story from last week about markets", source="Reuters", link="#", ts=now - 7200, summary="", hints=[], feed="Google: X")])
    ev = notify.emit("news", "Uji realtime", "isi", key=f"rt-{now}")
    with stream._lock:
        rec = list(stream._recent)
    kinds = [(k, d.get("title")) for _, k, d, _ in rec]
    assert ("news", "Breaking: ECB raises rates unexpectedly") in kinds
    assert not any(t and t.startswith("Old archived") for _, t in kinds)          # berita lama (muatan awal) tidak didorong
    assert ("notify", "Uji realtime") in kinds and ev


# ------------------------------------------------------------------------------------------------ server sungguhan: /api/stream
@pytest.fixture()
def live_server(monkeypatch):
    import uvicorn
    import mockworld
    from terminal import auth, config, server
    monkeypatch.setattr(config, "DEV_NO_AUTH", True)
    monkeypatch.setattr(auth, "DEV_NO_AUTH", True)
    monkeypatch.setattr(config, "ACCESS_KEY", "none")
    monkeypatch.setattr(config, "LLM_ENABLED", False)
    monkeypatch.setattr(B, "ENABLED", False)
    mockworld.install(monkeypatch)
    port = free_port()
    srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning", loop="asyncio"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    th.join(10)


def test_sse_endpoint_pushes_news_in_under_a_second_without_gzip(live_server):
    got = []

    def reader():
        with httpx.Client(timeout=10, trust_env=False) as c:
            with c.stream("GET", live_server + "/api/stream", headers={"Accept-Encoding": "gzip"}) as r:
                got.append(dict(r.headers))
                for line in r.iter_lines():
                    if line.startswith("data:") and "Realtime test headline" in line:
                        got.append(time.perf_counter())
                        return
    th = threading.Thread(target=reader, daemon=True)
    th.start()
    time.sleep(0.6)
    from terminal import server  # noqa: F401
    loop = stream._loop
    t0 = time.perf_counter()
    loop.call_soon_threadsafe(news.ingest, [dict(title="Realtime test headline: OPEC agrees surprise output cut", source="Bloomberg Markets",
                                                 link="#", ts=int(time.time()), summary="", hints=["COMMODITIES"], feed="Bloomberg Markets")])
    th.join(5)
    assert len(got) == 2, got
    hdr, t1 = got
    assert hdr.get("content-type", "").startswith("text/event-stream") and "content-encoding" not in hdr
    assert t1 - t0 < 1.0, f"terlambat {t1 - t0:.2f} dtk"


# ------------------------------------------------------------------------------------------------ Bluesky Jetstream
ACCS = {"did:plc:walter": dict(handle="walterbloomberg.bsky.social", name="Walter Bloomberg", squawk=True),
        "did:plc:reuters": dict(handle="reuters.com", name="Reuters", squawk=False)}


def jet(did, text, op="create", reply=False, created=None, tus=None, coll="app.bsky.feed.post"):
    rec = {"text": text, "createdAt": created or dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")}
    if reply:
        rec["reply"] = {"parent": {}}
    return json.dumps({"did": did, "time_us": tus or int(time.time() * 1e6), "kind": "commit",
                       "commit": {"operation": op, "collection": coll, "rkey": "3k" + str(abs(hash(text)) % 10 ** 6), "record": rec}})


def test_jetstream_parser_rules():
    w = B.parse_event(jet("did:plc:walter", "FED'S WALLER: OPEN TO A DECEMBER CUT"), ACCS)
    assert w["fast"] and w["source"] == "Walter Bloomberg (Bluesky)" and w["link"].startswith("https://bsky.app/profile/walterbloomberg.bsky.social/post/")
    assert B.parse_event(jet("did:plc:reuters", "Oil prices jump as OPEC+ agrees deeper output cuts"), ACCS)["fast"] is True
    lifestyle = B.parse_event(jet("did:plc:reuters", "The best hiking trails to explore this autumn season"), ACCS)
    assert lifestyle is not None and lifestyle["fast"] is False                 # masuk gudang berita, bukan SQUAWK
    assert B.parse_event(jet("did:plc:walter", "replying to someone about markets today", reply=True), ACCS) is None
    assert B.parse_event(jet("did:plc:walter", "deleted post text here", op="delete"), ACCS) is None
    assert B.parse_event(jet("did:plc:walter", "a like or repost record", coll="app.bsky.feed.like"), ACCS) is None
    assert B.parse_event(jet("did:plc:stranger", "FED'S WALLER: OPEN TO A DECEMBER CUT"), ACCS) is None
    fut = B.parse_event(jet("did:plc:walter", "TIME TRAVEL HEADLINE FROM THE FUTURE", created="2099-01-01T00:00:00Z"), ACCS, now=1_800_000_000)
    assert fut["ts"] == 1_800_000_000
    assert B.parse_event("not json", ACCS) is None


def test_jetstream_url_has_filters_and_resume_cursor():
    u = B.url_for("jetstream2.us-east.bsky.network", ACCS, 1_700_000_000_000_000)
    assert u.startswith("wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post")
    assert "wantedDids=did%3Aplc%3Areuters" in u and "wantedDids=did%3Aplc%3Awalter" in u and u.endswith("cursor=1700000000000000")
    assert B.url_for("ws://127.0.0.1:9", ACCS).startswith("ws://127.0.0.1:9/subscribe?")


def test_jetstream_real_websocket_end_to_end_latency(monkeypatch):
    """Server WebSocket lokal mengirim posting -> klien terminal -> feed berita + SQUAWK + stream browser, diukur waktunya."""
    import websockets
    sent = {}

    async def handler(ws, *a):
        req = getattr(ws, "request", None)
        sent["path"] = req.path if req is not None else (a[0] if a else getattr(ws, "path", ""))
        await asyncio.sleep(0.3)
        sent["t"] = time.perf_counter()
        await ws.send(jet("did:plc:walter", "*US INITIAL JOBLESS CLAIMS 198K; EST. 215K"))
        await asyncio.sleep(5)

    async def main():
        port = free_port()
        async with websockets.serve(handler, "127.0.0.1", port):
            monkeypatch.setattr(B, "HOSTS", [f"ws://127.0.0.1:{port}"])
            monkeypatch.setattr(B, "ENABLED", True)

            async def accs():
                return ACCS
            monkeypatch.setattr(B, "accounts", accs)
            stream.bind()
            task = asyncio.create_task(B.run(sleep=lambda s: asyncio.sleep(min(s, 0.01))))
            for _ in range(300):
                hit = [v for v in news._items.values() if "JOBLESS" in v["title"]]
                if hit:
                    break
                await asyncio.sleep(0.01)
            took = time.perf_counter() - sent["t"]
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            return hit, took
    hit, took = run(main())
    assert "wantedDids=did%3Aplc%3Awalter" in sent["path"]
    assert hit and hit[0]["fast"] and hit[0]["feed"] == "BSKY" and took < 0.5, took
    assert news.squawk()[0]["title"].startswith("*US INITIAL JOBLESS CLAIMS")
    assert B.STATE["posts"] >= 1 and B.STATE.get("cursor")


def test_jetstream_reconnects_and_rotates_host(monkeypatch):
    tried = []

    class Boom:
        def __init__(self, url, **kw):
            tried.append(url.split("/subscribe")[0])

        async def __aenter__(self):
            raise OSError("koneksi ditolak")

        async def __aexit__(self, *a):
            return False

    async def accs():
        return ACCS
    monkeypatch.setattr(B, "HOSTS", ["wss://a.example", "wss://b.example"])
    monkeypatch.setattr(B, "ENABLED", True)
    monkeypatch.setattr(B, "accounts", accs)
    sleeps = []

    async def fake_sleep(s):
        sleeps.append(s)
        if len(tried) >= 4:
            raise asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        run(B.run(connect=Boom, sleep=fake_sleep))
    assert tried[:4] == ["wss://a.example", "wss://b.example", "wss://a.example", "wss://b.example"]
    assert sleeps[1:4] == [2, 4, 8] and "OSError" in B.STATE["error"]          # mundur bertahap: 2, 4, 8 dtk ...


# ------------------------------------------------------------------------------------------------ feed cepat: ETag / 304
def test_fast_feed_conditional_get_304_is_cheap_and_not_an_error():
    from terminal import health, http as H
    rss = ("<?xml version='1.0'?><rss version='2.0'><channel><title>t</title><item><title>Bloomberg: Treasury yields climb after strong data</title>"
           f"<link>https://x</link><pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime())}</pubDate></item></channel></rss>").encode()
    hits = []

    class Hd(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.headers.get("If-None-Match"))
            if self.headers.get("If-None-Match") == '"v1"':
                self.send_response(304)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("ETag", '"v1"')
            self.send_header("Content-Type", "application/rss+xml")
            self.send_header("Content-Length", str(len(rss)))
            self.end_headers()
            self.wfile.write(rss)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hd)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/feed"
    try:
        news._valid.pop("UJI CEPAT", None)
        H.clear_cache()

        async def main():
            a = await news._pull("UJI CEPAT", url, ["MARKETS"])
            b = await news._pull("UJI CEPAT", url, ["MARKETS"])
            return a, b
        first, second = run(main())
        assert len(first) == 1 and second == [] and hits == [None, '"v1"']
        assert "UJI CEPAT" not in news._state["errors"] and health.snapshot()["bad"] == 0
    finally:
        srv.shutdown()
        news._valid.pop("UJI CEPAT", None)


def test_fast_feeds_polled_in_their_own_quick_loop():
    news._pulled.clear()
    now = time.time()
    fast = {n for n, _, _ in news._due(now, fast=True)}
    slow = {n for n, _, _ in news._due(now, force=True, fast=False)}
    assert fast == set(news.FAST) and not (fast & slow) and news._every("Bloomberg Markets") <= 15
    from terminal import config
    assert config.TG_POLL_SEC <= 10


# ------------------------------------------------------------------------------------------------ kalender: burst jam rilis
def _ev(t, actual=None, event="CPI YoY", fc=3.1, pv=3.0, impact="HIGH"):
    return dict(date=time.strftime("%Y-%m-%d %H:%M", time.gmtime(t)), country="US", cc="US", cur="USD", event=event, impact=impact,
                actual=actual, forecast=fc, previous=pv, unit="%")


def test_release_schedule_skips_speeches_and_done_events():
    now = time.time() // 60 * 60 + 30
    evs = [_ev(now + 600), _ev(now - 30, event="Fed Chair Speaks", fc=None, pv=None), _ev(now - 60, actual=3.3, event="GDP")]
    assert W._schedule(evs, now) == [now + 600 - 30]
    assert not W.burst_due(evs, now)                       # pidato (tanpa angka) & rilis yang sudah ada angkanya tidak memicu burst
    assert W.next_release(evs, now) is not None


def test_release_burst_delivers_number_within_seconds(monkeypatch):
    """Angka CPI muncul di sumber -> notifikasi kalender + headline SQUAWK dalam satu putaran burst (detik)."""
    from terminal.providers import calendar
    W.reset()
    monkeypatch.setattr(W, "_save", lambda: None)
    t_rel = time.time() // 60 * 60                          # jadwal rilis = menit ini (sudah lewat beberapa detik)
    base = [_ev(t_rel)]
    calls = {"n": 0}

    async def events():
        return base

    async def fresh():
        calls["n"] += 1
        if calls["n"] < 3:
            return [_ev(t_rel)]                             # angka belum masuk
        appear.setdefault("t", time.perf_counter())
        return [_ev(t_rel, actual=3.4)]
    appear = {}
    monkeypatch.setattr(calendar, "events", events)
    W._load()["started"] = time.time() - 3600              # bukan pengamatan pertama
    t0 = time.perf_counter()
    run(W.release_loop(fetch=fresh, every=0.05, rounds=6, sleep=lambda s: asyncio.sleep(min(s, 0.05))))
    rel = [e for e in notify.events_since(0, ("calendar",)) if "3.4" in e["title"]]
    head = [v for v in news._items.values() if v.get("feed") == "CAL"]
    assert calls["n"] >= 3 and rel and head
    assert head[0]["title"] == "US CPI YoY: 3.4% vs 3.1% forecast, above forecast (prev 3%)" and head[0]["fast"]
    assert time.perf_counter() - t0 < 2.0
    assert not [e for e in notify.events_since(0, ("squawk",)) if "CPI YoY" in e["title"]]   # tidak dobel sebagai notifikasi squawk


def test_server_shutdown_does_not_wait_for_open_streams(monkeypatch):
    """Ctrl+C dengan browser masih tersambung stream: stream ditutup pertama -> server berhenti seketika (bukan menunggu 5 dtk)."""
    import uvicorn
    import mockworld
    import main
    from terminal import auth, config, server
    monkeypatch.setattr(config, "DEV_NO_AUTH", True)
    monkeypatch.setattr(auth, "DEV_NO_AUTH", True)
    monkeypatch.setattr(config, "ACCESS_KEY", "none")
    monkeypatch.setattr(B, "ENABLED", False)
    mockworld.install(monkeypatch)
    port = free_port()
    srv = main.TerminalServer(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning", loop="asyncio", timeout_graceful_shutdown=5))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    while not srv.started:
        time.sleep(0.05)
    ends = []

    def cli():
        try:
            with httpx.Client(timeout=30, trust_env=False) as c, c.stream("GET", f"http://127.0.0.1:{port}/api/stream") as r:
                for _ in r.iter_lines():
                    pass
        except Exception:
            pass
        ends.append(time.perf_counter())
    cs = [threading.Thread(target=cli, daemon=True) for _ in range(3)]
    [c.start() for c in cs]
    time.sleep(1.0)
    t0 = time.perf_counter()
    srv.should_exit = True
    th.join(10)
    assert not th.is_alive() and len(ends) == 3
    assert max(ends) - t0 < 2.0 and time.perf_counter() - t0 < 3.0
