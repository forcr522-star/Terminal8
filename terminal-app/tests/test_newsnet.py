"""JARINGAN SUMBER BERITA (providers/newsnet.py): katalog 2000+ sumber, penjadwal adaptif per sumber, permintaan bersyarat,
batas sopan per host, saringan relevansi, notifikasi hanya tier-1, Telegram ?after=, Bluesky Jetstream dengan requireHello.
Semua tanpa internet: sumber dijawab fungsi tiruan / server WebSocket lokal."""
import asyncio
import datetime as dt
import json
import time
from collections import deque
from email.utils import formatdate
from urllib.parse import urlparse

import pytest

from terminal import notify, stream
from terminal.providers import bsky_stream as B, news, newsnet as N

CAT = {
    "built": "2026-12-16",
    "rss": [
        {"n": "Wire Fast", "u": "https://a.example/fast.xml", "g": "WIRE", "r": "GL", "t": 1, "s": 1, "c": 1, "i": 30},
        {"n": "Biz Daily", "u": "https://a.example/biz.xml", "g": "MKT", "r": "US", "t": 2, "c": 0, "i": 300},
        {"n": "Central Bank X", "u": "https://cb.example/press.xml", "g": "OFF", "r": "EU", "t": 1, "c": 1, "i": 900},
        {"n": "Regional Post", "u": "https://b.example/rgn.xml", "g": "RGN", "r": "AS", "t": 3, "c": 1, "i": 600},
    ],
    "q": [
        {"n": "Fed officials", "e": "google", "q": '"Fed governor" rates', "l": "en", "h": ["UNITED STATES"], "i": 600},
        {"n": "Nvidia", "e": "bing", "q": '"Nvidia" stock', "l": "en", "h": ["MARKETS"], "i": 600},
        {"n": "Rupiah", "e": "google", "q": "rupiah", "l": "id", "h": ["INDONESIA"]},
    ],
    "tg": [
        {"ch": "squawkchan", "n": "Squawk Chan", "g": "MKT", "t": 1, "s": 1},
        {"ch": "fastdata", "n": "Fast Data", "g": "MKT", "t": 1, "p": 1},
        {"ch": "geonews", "n": "Geo News", "g": "GEO", "t": 3, "i": 300},
    ],
    "bsky": [
        {"d": "did:plc:net1", "h": "wire.example", "n": "Wire Example", "t": 1, "g": "WIRE"},
        {"d": "did:plc:net2", "h": "analyst.bsky.social", "n": "Some Analyst", "t": 3, "g": "MKT"},
    ],
}


@pytest.fixture()
def net(monkeypatch, tmp_path):
    """Modul jaringan bersih + katalog uji kecil."""
    for k, v in dict(_SRC={}, _BSKY=[], _heap=[], _inflight={}, _host_next={}, _mine={}, EVENTS=deque(maxlen=400), _win=deque(maxlen=4000), _kpoll=deque(maxlen=4000),
                     _tokens=[N.RPS, time.time()]).items():
        monkeypatch.setattr(N, k, v)
    monkeypatch.setattr(N, "STATE", dict(started=None, loaded=0, polls=0, ok=0, n304=0, same=0, errors=0, new=0, backlog=0, bytes=0,
                                         inflight=0, catalog=None, built=None, error=None))
    monkeypatch.setattr(N, "ENABLED", True)
    monkeypatch.setattr(news, "_items", {})
    stream.reset()
    p = tmp_path / "cat.json"
    p.write_text(json.dumps(CAT))
    assert N.load(p) == 4 + 3 + 3
    for src in N._SRC.values():              # keadaan tunak: semua sumber sudah pernah diperiksa (bukan backlog awal)
        src.last_ok = time.time() - 120
    yield N
    stream.reset()


def by_name(name):
    return next(s for s in N._SRC.values() if s.name == name)


def rss(items):
    body = "".join(f"<item><title>{t}</title><link>https://x.example/{i}</link><pubDate>{formatdate(ts, usegmt=True)}</pubDate></item>"
                   for i, (t, ts) in enumerate(items))
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


def tg_html(ch, posts):
    return ("<html><body>" + "".join(
        f'<div class="tgme_widget_message" data-post="{ch}/{pid}"><div class="tgme_widget_message_text">{t}</div>'
        f'<a class="tgme_widget_message_date"><time datetime="{dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()}"></time></a></div>'
        for pid, t, ts in posts) + "</body></html>").encode()


class Fake:
    """Pengganti newsnet.http_get: jawaban per URL (status, headers, body) + catatan permintaan."""
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    async def __call__(self, url, headers):
        self.calls.append((url, dict(headers), time.time()))
        a = self.answers(url, headers) if callable(self.answers) else self.answers[url]
        return a


# ------------------------------------------------------------------------------------------------ katalog & batas jadwal
def test_catalog_load_bounds_and_urls(net):
    c = N.counts()
    assert c == {"rss": 4, "gnews": 2, "bing": 1, "tg": 3, "bsky": 2}
    fast, biz, cb, rgn = by_name("Wire Fast"), by_name("Biz Daily"), by_name("Central Bank X"), by_name("Regional Post")
    assert (fast.lo, fast.squawk, fast.tier) == (N.FAST_LO, True, 1)            # squawk + 304: tiap 5 dtk
    assert biz.lo == N.NOCOND_LO and not biz.cond                                 # tanpa 304: tidak lebih sering dari 45 dtk
    assert cb.lo == N.T1_LO and cb.hi == 1800 and cb.hints == ["EUROPE"]           # lembaga resmi: jarang terbit, wilayah -> kategori
    assert rgn.gate and fast.gate and not biz.gate                                 # berita umum disaring relevansi
    g = by_name("Google: Fed officials")
    assert g.kind == "gnews" and (g.lo, g.hi) == N.BOUNDS["gnews"]
    u = urlparse(g.url)
    assert u.netloc == "news.google.com" and "when%3A1d" in g.url and g.url.endswith("hl=en-US&gl=US&ceid=US:en")
    gi = by_name("Google: Rupiah")
    assert gi.url.endswith("hl=id&gl=ID&ceid=ID:id")
    b = by_name("Bing: Nvidia")
    assert b.url.startswith("https://www.bing.com/news/search?q=%22Nvidia%22+stock") and "format=rss" in b.url and "sortbydate" in b.url
    sq, fd, geo = by_name("Squawk Chan"), by_name("Fast Data"), by_name("Geo News")
    assert (sq.lo, sq.hi) == N.TG_FAST and (fd.lo, fd.hi) == N.TG_FAST and not fd.squawk     # polling cepat tanpa status squawk
    assert (geo.lo, geo.hi) == N.BOUNDS["tg"] and geo.url == "https://t.me/s/geonews"
    acc = N.bsky_accounts()
    assert [a["did"] for a in acc] == ["did:plc:net1", "did:plc:net2"] and acc[1]["hints"] == []
    assert N.bsky_accounts.__doc__ and N.summary()["total"] == 12


def test_bsky_accounts_empty_when_network_disabled(net, monkeypatch):
    monkeypatch.setattr(N, "ENABLED", False)
    assert N.bsky_accounts() == []


# ------------------------------------------------------------------------------------------------ satu pemeriksaan
async def test_poll_ingests_only_fresh_relevant_items_with_flags(net, monkeypatch):
    now = time.time()
    body = rss([("Oil prices jump as OPEC+ agrees deeper output cuts", now - 3),
                ("The best hiking trails to explore this autumn season", now - 3),            # tidak relevan: dibuang (grup WIRE disaring)
                ("Stocks slide as Treasury yields climb to new highs", now - 13 * 3600)])     # > 12 jam: bukan kabar segar
    fake = Fake(lambda u, h: (200, {"etag": '"v1"'}, body))
    monkeypatch.setattr(N, "http_get", fake)
    pushed = []
    monkeypatch.setattr(notify, "on_news", lambda items, now=None: pushed.extend(items) or 0)
    s = by_name("Wire Fast")
    added = await N.poll(s)
    assert added == 1
    it = next(iter(news._items.values()))
    assert it["title"].startswith("Oil prices jump") and it["net"] == 1 and it["fast"] is True and it["t1"] is True
    assert not it.get("quiet")                                                     # tier-1: boleh notifikasi
    assert s.etag == '"v1"' and s.new == 1 and s.ok == 1 and len(s.lat) == 1 and 0 <= s.lat[0] < 10
    ev = N.EVENTS[-1]
    assert ev["src"] == "Wire Fast" and ev["kind"] == "rss" and ev["lat"] < 10 and pushed and pushed[0]["id"] == ev["id"]
    assert s.every < 30 and s.every >= s.lo                                        # ada berita baru -> lebih sering


async def test_first_poll_backlog_is_in_feed_but_not_realtime(net, monkeypatch):
    # pemeriksaan PERTAMA sumber sejak start: berita 12 jam terakhir masuk feed, tetapi bukan "temuan realtime" (kita belum
    # mengawasi sumber itu saat terbit) -> tidak mengisi latensi deteksi, arus temuan, berita baru/menit, maupun mempercepat jadwal
    now = time.time()
    body = rss([("Oil prices jump as OPEC+ agrees deeper output cuts", now - 3 * 3600),
                ("Stocks slide as Treasury yields climb to new highs", now - 40)])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, body)))
    s = by_name("Biz Daily")
    s.last_ok = None
    every = s.every
    assert await N.poll(s) == 2 and len(news._items) == 2
    assert N.STATE["backlog"] == 2 and N.STATE["new"] == 0 and s.new == 0 and len(s.lat) == 0 and len(N.EVENTS) == 0
    assert s.every >= every * 0.9                                                  # tidak dipercepat oleh backlog
    body2 = rss([("Gold hits record high as dollar slides after jobs data", time.time() - 2)])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, body2)))
    assert await N.poll(s) == 1                                                    # pemeriksaan berikutnya: temuan realtime
    assert N.STATE["new"] == 1 and s.new == 1 and len(s.lat) == 1 and s.lat[0] < 10 and N.EVENTS[-1]["title"].startswith("Gold hits")
    assert N.summary()["backlog"] == 2


async def test_tier2_items_are_quiet_and_do_not_notify(net, monkeypatch):
    now = time.time()
    body = rss([("Breaking: missile strike hits fuel depot near the border", now - 2)])          # CRIT dari sumber tier-2
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, body)))
    sent = []
    monkeypatch.setattr(notify, "emit", lambda *a, **k: sent.append((a, k)) or True)
    s = by_name("Biz Daily")
    assert await N.poll(s) == 1
    it = next(iter(news._items.values()))
    assert it["quiet"] == 1 and it["fast"] is False and it["prio"] == "CRIT"
    assert sent == []                                                              # tampil di feed, tanpa notifikasi
    # tier-1 dengan berita penting -> notifikasi tetap terkirim
    body2 = rss([("ECB raises interest rates unexpectedly to fight inflation", now - 1)])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, body2)))
    assert await N.poll(by_name("Central Bank X")) == 1
    assert sent and sent[0][0][0] in ("news", "squawk")


async def test_market_research_press_releases_are_noise(net, monkeypatch):
    now = time.time()
    body = rss([("Effervescent Tablet Market Size Is Projected To Reach USD 3.2 Billion By 2032", now - 2),
                ("Global Lithium Market Report 2025-2032: Trends, Share and Growth Analysis", now - 2),
                ("Lithium prices jump as Chile tightens export rules", now - 2)])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, body)))
    assert await N.poll(by_name("Biz Daily")) == 1                               # grup MKT (tidak disaring) pun membuang derau ini
    assert next(iter(news._items.values()))["title"].startswith("Lithium prices jump")
    assert N.NOISE.search("Copper Market Size, Share & CAGR Forecast") and not N.NOISE.search("Stock market slides as yields jump")


async def test_non_english_indonesian_items_are_dropped(net, monkeypatch):
    # data nyata: "...und war plötzlich arbeitslos" (Jerman) terbaca "war" = perang -> CRIT. Jaringan hanya menerima en/id.
    now = time.time()
    body = rss([("Sie ist eine Topspielerin, wurde schwanger und war plötzlich arbeitslos", now - 2),
                ("La BCE mantiene los tipos de interés sin cambios por tercera vez", now - 2),
                ("Банк России сохранил ключевую ставку на уровне 16%", now - 2),
                ("Bank Indonesia pertahankan suku bunga acuan untuk menjaga rupiah", now - 2),
                ("Von der Leyen says EU will respond to US tariffs with countermeasures", now - 2)])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, body)))
    s = by_name("Biz Daily")
    assert await N.poll(s) == 2
    assert sorted(it["title"][:12] for it in news._items.values()) == ["Bank Indones", "Von der Leye"]
    assert N.lang_ok("Las Vegas Sands jumps; El Salvador buys bitcoin; Dem senators and MIT economists weigh in")   # nama, bukan bahasa asing
    assert not N.lang_ok("Fed holds rates steady", ["de"]) and N.lang_ok("Fed holds rates steady", ["en-US"])


async def test_aggregator_item_from_tier1_publisher_is_not_quiet(net, monkeypatch):
    now = time.time()
    body = rss([("ECB raises interest rates unexpectedly to fight inflation - Reuters", now - 4)])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, body)))
    assert await N.poll(by_name("Google: Fed officials")) == 1
    it = next(iter(news._items.values()))
    assert it["source"] == "Reuters" and it["t1"] and not it.get("quiet")


async def test_conditional_get_304_and_identical_body_are_cheap(net, monkeypatch):
    now = time.time()
    body = rss([("Gold edges higher as dollar slips ahead of US data", now - 5)])
    state = {"n": 0}

    def ans(url, headers):
        state["n"] += 1
        if headers.get("If-None-Match") == '"v1"':
            return 304, {}, b""
        return 200, {"etag": '"v1"'}, body
    fake = Fake(ans)
    monkeypatch.setattr(N, "http_get", fake)
    parsed = []
    real = N.cpu.parse

    async def spy(fn, *a):
        parsed.append(fn.__name__)
        return await real(fn, *a)
    monkeypatch.setattr(N.cpu, "parse", spy)
    s = by_name("Wire Fast")
    await N.poll(s)
    await N.poll(s)
    assert fake.calls[1][1]["If-None-Match"] == '"v1"' and s.n304 == 1 and parsed == ["_prepare"]   # 304: tidak diparse
    # sumber tanpa ETag yang mengirim isi identik: hash sama -> tidak diparse ulang
    s2 = by_name("Biz Daily")
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, body)))
    await N.poll(s2)
    await N.poll(s2)
    assert s2.same == 1 and parsed == ["_prepare", "_prepare"]


async def test_source_learns_conditional_get_support_at_runtime(net, monkeypatch):
    s = by_name("Biz Daily")                                                       # katalog: tanpa 304 -> batas bawah 45 dtk
    assert s.lo == N.NOCOND_LO
    body = rss([("Gold edges higher as dollar slips ahead of US data", time.time() - 5)])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (304, {}, b"") if h.get("If-None-Match") else (200, {"etag": '"a"'}, body)))
    await N.poll(s)
    await N.poll(s)
    assert s.cond and s.n304 == 1 and s.lo == N.BOUNDS["rss"][0]                   # terbukti 304 -> boleh lebih sering


def test_adaptive_interval_bounds(net):
    s = by_name("Biz Daily")
    s.every = 300
    N._adapt(s, 3)
    assert s.every == 180
    for _ in range(40):
        N._adapt(s, 2)
    assert s.every == s.lo
    for _ in range(80):
        N._adapt(s, 0)
    assert s.every == s.hi


async def test_429_and_errors_back_off_and_dead_sources_rest(net, monkeypatch):
    s = by_name("Biz Daily")
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (429, {"retry-after": "120"}, b"")))
    t0 = time.time()
    await N.poll(s)
    assert "429" in s.err and t0 + 120 < s.due < t0 + 127
    from terminal import http as H                                               # batas per IP: seluruh host menunggu
    assert N._host_next["a.example"] >= t0 + 119 and 115 < H.throttled("a.example") <= 120
    H._throttle.pop("a.example", None)
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (500, {}, b"")))
    await N.poll(s)
    assert s.fail == 1 and s.err == "HTTP 500" and s.due - time.time() >= 59 and not s.dead_until
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (404, {}, b"")))
    for _ in range(3):
        await N.poll(s)
    assert s.dead_until and s.dead_until - time.time() > 5 * 3600 and N._status_of(s, time.time()) == "dead"
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, rss([("Copper hits record on China demand outlook", time.time())]))))
    await N.poll(s)
    assert s.fail == 0 and s.dead_until is None and s.err is None                  # pulih -> status bersih


async def test_pool_timeout_is_local_trouble_and_recreates_client(net, monkeypatch):
    """PoolTimeout (antrean koneksi klien sendiri, mis. bocor lewat proxy) bukan kesalahan sumber; berulang -> klien baru."""
    import httpx

    async def boom(url, headers):
        raise httpx.PoolTimeout("pool penuh")
    monkeypatch.setattr(N, "http_get", boom)
    monkeypatch.setattr(N, "_pool", dict(n=0, t=0.0))
    sentinel = object()
    monkeypatch.setattr(N, "_client", sentinel)
    s = by_name("Biz Daily")
    for _ in range(3):
        await N.poll(s)
    assert s.fail == 0 and "antrean" in s.err and N.STATE["errors"] == 0
    assert N._client is None and N.STATE["client_resets"] == 1                    # klien lama dilepas, berikutnya dibuat baru
    assert 4 < s.due - time.time() <= 21


async def test_host_throttled_elsewhere_is_respected(net, monkeypatch):
    from terminal import http as H
    s = by_name("Biz Daily")
    fake = Fake(lambda u, h: (200, {}, b""))
    monkeypatch.setattr(N, "http_get", fake)
    monkeypatch.setattr(H, "throttled", lambda host: 90 if host == "a.example" else 0)
    await N.poll(s)
    assert fake.calls == [] and "429" in s.err and s.due - time.time() > 90


# ------------------------------------------------------------------------------------------------ Telegram
async def test_telegram_after_param_dedups_with_financialjuice_rss(net, monkeypatch):
    now = time.time()
    page1 = tg_html("squawkchan", [(10, "UK CPI YOY ACTUAL 3.2% (FORECAST 3.4%, PREVIOUS 3.6%) $MACRO|FJ", now - 2),
                                   (11, "FED'S WALLER: OPEN TO A DECEMBER CUT|FJ", now - 1)])
    page2 = tg_html("squawkchan", [(12, "US INITIAL JOBLESS CLAIMS 198K; EST. 215K $MACRO|FJ", now)])
    fake = Fake(lambda u, h: (200, {}, page2 if "after=11" in u else page1))
    monkeypatch.setattr(N, "http_get", fake)
    s = by_name("Squawk Chan")
    assert await N.poll(s) == 2 and s.last_id == 11 and fake.calls[0][0] == "https://t.me/s/squawkchan"
    titles = {v["title"] for v in news._items.values()}
    assert "UK CPI YOY ACTUAL 3.2% (FORECAST 3.4%, PREVIOUS 3.6%)" in titles          # sufiks "$MACRO|FJ" dibuang
    assert all(v["fast"] and v["source"].endswith("(TG)") for v in news._items.values())
    assert await N.poll(s) == 1 and fake.calls[1][0] == "https://t.me/s/squawkchan?after=11" and s.last_id == 12
    # feed RSS FinancialJuice bawaan (judul berawalan "FinancialJuice: ") -> duplikat, tidak dobel di SQUAWK
    n = len(news._items)
    items = news._parse("FinancialJuice", rss([("FinancialJuice: UK CPI YOY ACTUAL 3.2% (FORECAST 3.4%, PREVIOUS 3.6%)", now)]).decode(), ["MARKETS"])
    assert news.ingest(items) == 0 and len(news._items) == n


async def test_telegram_non_squawk_is_gated_and_not_fast(net, monkeypatch):
    now = time.time()
    page = tg_html("geonews", [(5, "Seeing a great movie tonight with friends", now - 3),
                               (6, "Ukrainian authorities: 4 killed in ballistic missile attack on Kyiv", now - 2)])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, page)))
    s = by_name("Geo News")
    assert await N.poll(s) == 1
    it = next(iter(news._items.values()))
    assert "Kyiv" in it["title"] and it["fast"] is False and it["quiet"] == 1 and "GEOPOLITICS" in it["cats"]


# ------------------------------------------------------------------------------------------------ penjadwal
async def test_scheduler_respects_host_gap_concurrency_and_budget(net, monkeypatch):
    srcs = {}
    for i in range(6):
        for host in ("slow.example", "free.example"):
            u = f"https://{host}/f{i}.xml"
            s = N.Src(id=f"rss:{host}{i}", kind="rss", name=f"{host}{i}", url=u, group="MKT", region="GL", hints=[], tier=2, squawk=False,
                      gate=False, cond=True, lo=30, hi=900, every=300)
            s.host = host
            srcs[s.id] = s
    monkeypatch.setattr(N, "_SRC", srcs)
    monkeypatch.setattr(N, "HOST_RULES", {"slow.example": (0.25, 1)})
    monkeypatch.setattr(N, "DEFAULT_RULE", (0.0, 2))
    monkeypatch.setattr(N, "RPS", 200.0)
    monkeypatch.setattr(N, "_tokens", [200.0, time.time()])
    monkeypatch.setattr(N, "_first_delay", lambda s: 0.0)
    live, peak, starts = {}, {}, {}

    async def http_get(url, headers):
        h = urlparse(url).netloc
        starts.setdefault(h, []).append(time.time())
        live[h] = live.get(h, 0) + 1
        peak[h] = max(peak.get(h, 0), live[h])
        await asyncio.sleep(0.05)
        live[h] -= 1
        return 304, {}, b""
    monkeypatch.setattr(N, "http_get", http_get)
    task = asyncio.create_task(N.run(sleep=lambda s: asyncio.sleep(min(s, 0.02))))
    await asyncio.sleep(1.9)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert len(starts["slow.example"]) == 6 and len(starts["free.example"]) == 6       # semua sumber terperiksa
    gaps = [b - a for a, b in zip(starts["slow.example"], starts["slow.example"][1:])]
    assert min(gaps) >= 0.22 and peak["slow.example"] == 1                            # jeda & koneksi per host dipatuhi
    assert peak["free.example"] <= 2
    assert all(s.due - time.time() > 20 for s in srcs.values())                       # 304 -> jadwal berikutnya menjauh


def test_token_bucket_limits_global_rate(net, monkeypatch):
    monkeypatch.setattr(N, "RPS", 5.0)
    monkeypatch.setattr(N, "_tokens", [0.0, time.time()])
    got = sum(N._take_token() for _ in range(50))
    assert got <= 1
    N._tokens[:] = [10.0, time.time()]
    assert sum(N._take_token() for _ in range(50)) == 10


def test_prune_drops_only_old_network_items(net):
    now = time.time()
    news._items.update({"a": dict(title="old net", net=1, ts=now - 30 * 3600), "b": dict(title="old builtin", ts=now - 30 * 3600),
                        "c": dict(title="fresh net", net=1, ts=now - 60)})
    N._mine.update({"a": now - 30 * 3600, "c": now - 60})
    assert N.prune(now) == 1 and set(news._items) == {"b", "c"}


def test_summary_and_sources_shape(net):
    s = N.summary(recent=5)
    assert s["total"] == 12 and s["polled"] == 10 and s["push"] == 2 and s["by_kind"]["tg"] == 3 and s["health"]["wait"] == 10
    assert set(s["group_label"]) >= {"OFF", "WIRE", "MKT"} and s["lat"]["p50"] is None
    rows = N.sources(kind="tg")
    assert rows["total"] == 3 and {r["status"] for r in rows["rows"]} == {"wait"}
    assert N.sources(q="wire")["total"] == 2                                          # RSS "Wire Fast" + akun Bluesky "Wire Example"
    assert N.sources(kind="bsky")["rows"][0]["url"].startswith("https://bsky.app/profile/")


async def test_ops_reports_running_polls_and_per_kind_rates(net, monkeypatch):
    """Menu THINKING: pemeriksaan yang sedang berjalan, jejak cek terakhir, dan laju + kesehatan per jenis sumber."""
    now = time.time()
    monkeypatch.setattr(N, "http_get", Fake(lambda url, h: (200, {}, rss([("Fed holds rates steady as inflation cools", now - 30)]))))
    await N.poll(by_name("Wire Fast"))
    await N.poll(by_name("Biz Daily"))
    N.POLLING[by_name("Squawk Chan").id] = now - 1.5               # seolah sedang dicek
    try:
        o = N.ops()
    finally:
        N.POLLING.clear()
    assert [r["name"] for r in o["running"]] == ["Squawk Chan"] and o["running"][0]["kind"] == "tg" and o["running"][0]["sec"] >= 1.4
    assert {r["name"] for r in o["recent"][:2]} == {"Wire Fast", "Biz Daily"} and o["recent"][0]["st"] == "ok"
    k = o["kinds"]
    assert k["rss"]["n"] == 4 and k["rss"]["polls_min"] == 2 and k["tg"]["polls_min"] == 0 and k["gnews"]["n"] == 2 and k["bing"]["n"] == 1
    assert sum(k["rss"][x] for x in ("ok", "err", "dead", "wait")) == 4 and k["rss"]["ok"] >= 2


# ------------------------------------------------------------------------------------------------ Bluesky Jetstream (akun katalog)
NETACCS = {"did:plc:net1": dict(handle="wire.example", name="Wire Example", squawk=False, net=True, tier=1, group="WIRE", hints=[]),
           "did:plc:net2": dict(handle="analyst.bsky.social", name="Some Analyst", squawk=False, net=True, tier=3, group="CMD",
                                hints=["COMMODITIES"])}


def jet(did, text, created=None):
    return json.dumps({"did": did, "time_us": int(time.time() * 1e6), "kind": "commit",
                       "commit": {"operation": "create", "collection": "app.bsky.feed.post", "rkey": "3kx" + str(abs(hash(text)) % 10 ** 6),
                                  "record": {"text": text, "createdAt": created or dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")}}})


def test_jetstream_net_accounts_relevance_and_flags():
    assert B.parse_event(jet("did:plc:net2", "Had a lovely walk in the park with my dog today"), NETACCS) is None     # tidak relevan
    it = B.parse_event(jet("did:plc:net2", "Brent crude spikes 4% after pipeline outage in the North Sea"), NETACCS)
    assert it["net"] == 1 and it["quiet"] == 1 and it["fast"] is False and it["cats"][0] == "COMMODITIES" and it["feed"] == "BSKY"
    w = B.parse_event(jet("did:plc:net1", "ECB raises interest rates unexpectedly to fight inflation"), NETACCS)
    assert w["t1"] is True and not w.get("quiet") and w["fast"] is False
    news._items.clear()
    assert news.ingest([w]) == 1 and next(iter(news._items.values()))["t1"] is True   # status tier-1 tidak tertimpa saat masuk feed


def test_jetstream_net_accounts_only_english_or_indonesian_posts():
    de = json.loads(jet("did:plc:net1", "Sie ist eine Topspielerin, wurde schwanger und war plötzlich arbeitslos: So erging es ihr beim Club"))
    assert B.parse_event(de, NETACCS) is None                                        # tanpa label bahasa: heuristik kata fungsi
    en = json.loads(jet("did:plc:net1", "Brent crude spikes 4% after pipeline outage in the North Sea"))
    assert B.parse_event(en, NETACCS) is not None
    en["commit"]["record"]["langs"] = ["de"]                                         # label bahasa dari posting: bukan en/id
    assert B.parse_event(en, NETACCS) is None
    en["commit"]["record"]["langs"] = ["en"]
    assert B.parse_event(en, NETACCS)["net"] == 1


def test_jetstream_hello_url_and_options_message():
    big = {f"did:plc:n{i:04d}": dict(handle=f"h{i}", name=f"N{i}", squawk=False, net=True, tier=3, group="MKT") for i in range(150)}
    u = B.url_for("jetstream2.us-east.bsky.network", big, 1_700_000_000_000_000, hello=True)
    assert "requireHello=true" in u and "wantedDids" not in u and u.endswith("cursor=1700000000000000") and len(u) < 300
    m = json.loads(B.options_msg(big))
    assert m["type"] == "options_update" and len(m["payload"]["wantedDids"]) == 150 and m["payload"]["wantedCollections"] == ["app.bsky.feed.post"]


def test_jetstream_large_account_set_uses_hello_end_to_end(monkeypatch, net):
    """Server WebSocket lokal: klien terminal mengirim options_update berisi 150 DID, lalu posting akun jaringan masuk feed."""
    import socket
    import websockets
    got = {}
    accs = {f"did:plc:n{i:04d}": dict(handle=f"h{i}.example", name=f"Net {i}", squawk=False, net=True, tier=3, group="CMD",
                                      hints=["COMMODITIES"]) for i in range(150)}

    async def handler(ws, *a):
        req = getattr(ws, "request", None)
        got["path"] = req.path if req is not None else (a[0] if a else getattr(ws, "path", ""))
        got["hello"] = json.loads(await asyncio.wait_for(ws.recv(), 3))
        got["t"] = time.perf_counter()
        await ws.send(jet("did:plc:n0007", "Copper prices hit record high as China demand surges"))
        await asyncio.sleep(5)

    def free_port():
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    async def main():
        port = free_port()
        async with websockets.serve(handler, "127.0.0.1", port):
            monkeypatch.setattr(B, "HOSTS", [f"ws://127.0.0.1:{port}"])
            monkeypatch.setattr(B, "ENABLED", True)

            async def fake_accounts():
                return accs
            monkeypatch.setattr(B, "accounts", fake_accounts)
            stream.bind()
            task = asyncio.create_task(B.run(sleep=lambda s: asyncio.sleep(min(s, 0.01))))
            hit = []
            for _ in range(300):
                hit = [v for v in news._items.values() if "Copper" in v["title"]]
                if hit:
                    break
                await asyncio.sleep(0.01)
            took = time.perf_counter() - got.get("t", time.perf_counter())
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            return hit, took
    hit, took = asyncio.run(main())
    assert "requireHello=true" in got["path"] and "wantedDids" not in got["path"]
    assert got["hello"]["type"] == "options_update" and len(got["hello"]["payload"]["wantedDids"]) == 150
    assert hit and hit[0]["net"] == 1 and hit[0]["quiet"] == 1 and took < 0.5, took
    assert N.EVENTS and N.EVENTS[-1]["kind"] == "bsky" and "Copper" in N.EVENTS[-1]["title"]


# ------------------------------------------------------------------------------------------------ katalog sungguhan
def test_real_catalog_is_valid_and_large():
    raw = json.loads(N.CATALOG.read_text("utf-8"))
    rss_urls = [r["u"] for r in raw["rss"]]
    assert all(u.startswith(("https://", "http://")) for u in rss_urls) and len(set(rss_urls)) == len(rss_urls)
    builtin = {u for _, u, _ in news.FEEDS}
    assert not (set(rss_urls) & builtin)                                             # tidak menggandakan feed bawaan news.py
    assert all(r["g"] in N.GROUP_LABEL for r in raw["rss"]) and all(t["ch"] for t in raw["tg"])
    assert all(b["d"].startswith("did:") for b in raw["bsky"]) and len({b["d"] for b in raw["bsky"]}) == len(raw["bsky"])
    assert all(q["e"] in ("google", "bing") and q["q"] for q in raw["q"])
    total = len(raw["rss"]) + len(raw["q"]) + len(raw["tg"]) + len(raw["bsky"])
    assert total >= 2000, total
    text = N.CATALOG.read_text("utf-8").lower()
    for bad in ("tradingeconomics", "api_key", "apikey=", "token="):                 # tanpa layanan berbayar / kunci API
        assert bad not in text, bad


def test_api_endpoints(client):
    d = client.get("/api/news/net").json()
    assert d["total"] >= 2000 and d["by_kind"]["rss"] > 300 and d["enabled"] is False       # tes: NEWS_NET=0 (tanpa internet)
    rows = client.get("/api/news/net/sources", params={"kind": "tg", "limit": 5}).json()
    assert rows["total"] >= 10 and len(rows["rows"]) == 5 and rows["rows"][0]["kind"] == "tg"
