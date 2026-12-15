"""LIVE NEWS TV (YouTube gratis, tanpa API key) + sumber berita ekonomi tambahan (gudang informasi bot)."""
import asyncio
import time
from collections import Counter
from urllib.parse import urlparse

import pytest

from terminal import http as H
from terminal.analytics import catalyst, sentiment as S
from terminal.providers import livetv as L, news


def run(c):
    return asyncio.run(c)


LIVE_PAGE = ('<html><link rel="canonical" href="https://www.youtube.com/watch?v=dQw4w9WgXcQ"><meta name="title" content="Bloomberg &amp; Markets LIVE">'
             '<script>var ytInitialPlayerResponse={"videoDetails":{"videoId":"dQw4w9WgXcQ","isLive":true,"channelId":"UCIALMKvObZNtJ6AmdCLP7Lg",'
             '"author":"Bloomberg Television"},"playabilityStatus":{"status":"OK","playableInEmbed":true},"microformat":{"liveBroadcastDetails":{"isLiveNow":true}}}</script>')
CHANNEL_PAGE = ('<html><link rel="canonical" href="https://www.youtube.com/channel/UCIALMKvObZNtJ6AmdCLP7Lg">'
                '<meta itemprop="identifier" content="UCIALMKvObZNtJ6AmdCLP7Lg"><script>{"browseId":"UCxxxxxxxxxxxxxxxxxxxxxx"}</script>')
RSS = ('<?xml version="1.0"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">'
       '<entry><yt:videoId>AAAAAAAAAAA</yt:videoId><title>Fed decision explained</title><link rel="alternate" href="https://www.youtube.com/watch?v=AAAAAAAAAAA"/>'
       '<published>2026-11-27T10:00:00+00:00</published></entry>'
       '<entry><yt:videoId>BBBBBBBBBBB</yt:videoId><title>Short</title><link rel="alternate" href="https://www.youtube.com/shorts/BBBBBBBBBBB"/>'
       '<published>2026-11-27T09:00:00+00:00</published></entry></feed>')


# ------------------------------------------------------------------------------------------------ LIVE TV: pengurai
def test_live_page_detects_live_video_title_embed_and_channel():
    d = L.parse_live_page(LIVE_PAGE)
    assert d == dict(state="live", video="dQw4w9WgXcQ", title="Bloomberg & Markets LIVE", embed=True, cid="UCIALMKvObZNtJ6AmdCLP7Lg", author="Bloomberg Television")


def test_channel_page_when_not_live_and_channel_id_from_canonical_not_other_channels():
    d = L.parse_live_page(CHANNEL_PAGE)
    assert d["state"] == "none" and d["video"] is None and d["cid"] == "UCIALMKvObZNtJ6AmdCLP7Lg"


def test_upcoming_and_embed_blocked():
    d = L.parse_live_page('<link rel="canonical" href="https://www.youtube.com/watch?v=abcdefghijk">{"isUpcoming":true,"isLive":true,"playableInEmbed":false}')
    assert d["state"] == "upcoming" and d["embed"] is False
    past = L.parse_live_page('<link rel="canonical" href="https://www.youtube.com/watch?v=abcdefghijk">{"isLiveContent":true,"playableInEmbed":true}')
    assert past["state"] == "video"
    with pytest.raises(ValueError):
        L.parse_live_page('<html><form action="https://consent.youtube.com/save">')


def test_rss_latest_videos_without_shorts():
    assert L.parse_rss(RSS) == [dict(video="AAAAAAAAAAA", title="Fed decision explained", ts=1795773600)]


@pytest.mark.parametrize("q,exp", [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=1", ("video", "dQw4w9WgXcQ")), ("https://youtu.be/dQw4w9WgXcQ", ("video", "dQw4w9WgXcQ")),
    ("https://www.youtube.com/live/dQw4w9WgXcQ?si=x", ("video", "dQw4w9WgXcQ")), ("@CNBCIndonesia", ("handle", "CNBCIndonesia")),
    ("https://www.youtube.com/@markets/live", ("handle", "markets")), ("UCIALMKvObZNtJ6AmdCLP7Lg", ("cid", "UCIALMKvObZNtJ6AmdCLP7Lg")),
    ("https://www.youtube.com/channel/UCIALMKvObZNtJ6AmdCLP7Lg/videos", ("cid", "UCIALMKvObZNtJ6AmdCLP7Lg")),
    ("https://evil.example.com/x", (None, None)), ("javascript:alert(1)", (None, None)), ("../../etc/passwd", (None, None)), ("", (None, None)),
])
def test_user_input_is_strictly_validated(q, exp):
    assert L.parse_ref(q) == exp


# ------------------------------------------------------------------------------------------------ LIVE TV: pengambilan
class _R:
    def __init__(self, text):
        self.text = text


def test_resolve_only_fetches_youtube_live_page_then_rss(monkeypatch):
    seen = []

    async def fake_fetch(url, params=None, headers=None, **kw):
        seen.append((url, params))
        return _R(RSS if "feeds/videos.xml" in url else CHANNEL_PAGE)
    monkeypatch.setattr(L.H, "fetch", fake_fetch)
    H.clear_cache()
    d = run(L.resolve("", "markets"))
    assert seen[0][0] == "https://www.youtube.com/@markets/live"
    assert seen[1] == ("https://www.youtube.com/feeds/videos.xml", {"channel_id": "UCIALMKvObZNtJ6AmdCLP7Lg"})
    assert d["state"] == "none" and d["cid"] == "UCIALMKvObZNtJ6AmdCLP7Lg" and d["vods"][0]["video"] == "AAAAAAAAAAA"
    assert all(urlparse(u).netloc == "www.youtube.com" for u, _ in seen)
    seen.clear()
    H.clear_cache()
    with pytest.raises(ValueError):
        run(L.resolve("", "bad/../handle"))
    assert seen == []                                                   # tidak ada URL bebas yang diambil


def test_live_channel_skips_rss_and_overview_survives_one_failure(monkeypatch):
    calls = []

    async def fake_fetch(url, params=None, headers=None, **kw):
        calls.append(url)
        if "UCoMdktPbSTixAyNGwb-UYkQ" in url:
            raise RuntimeError("HTTP 503")
        return _R(LIVE_PAGE if "/live" in url else RSS)
    monkeypatch.setattr(L.H, "fetch", fake_fetch)
    H.clear_cache()
    d = run(L.overview())
    ids = [c["id"] for c in d["channels"]]
    assert ids[:4] == d["default"] == ["bloomberg", "yahoo", "cnbc", "cnbcid"] and len(ids) == len(L.CHANNELS)
    sky = next(c for c in d["channels"] if c["id"] == "sky")
    assert sky["state"] == "error" and sky["cid"] == "UCoMdktPbSTixAyNGwb-UYkQ"
    bbg = next(c for c in d["channels"] if c["id"] == "bloomberg")
    assert bbg["state"] == "live" and bbg["video"] == "dQw4w9WgXcQ" and bbg["vods"] == []
    assert not [u for u in calls if "feeds/videos.xml" in u]             # channel live: RSS tidak perlu diambil


def test_channels_have_valid_ids_and_env_extra(monkeypatch):
    for c in L.CHANNELS:
        assert (c["cid"] and L.RE_CID.match(c["cid"])) or L.RE_HANDLE.match(c["handle"]), c
    assert len({c["id"] for c in L.CHANNELS}) == len(L.CHANNELS)
    monkeypatch.setenv("LIVETV_EXTRA", "Kanal A|UCaaaaaaaaaaaaaaaaaaaaaa, Kanal B|@kanalb, rusak|http://evil")
    ex = L._extra()
    assert [(e["name"], e["cid"], e["handle"]) for e in ex] == [("Kanal A", "UCaaaaaaaaaaaaaaaaaaaaaa", ""), ("Kanal B", "", "kanalb")]


def test_livetv_api(client):
    d = client.get("/api/livetv").json()
    assert d["default"] == ["bloomberg", "yahoo", "cnbc", "cnbcid"] and len(d["channels"]) == len(L.CHANNELS)
    assert next(c for c in d["channels"] if c["id"] == "bloomberg")["state"] == "live"
    assert client.get("/api/livetv/lookup", params={"q": "https://youtu.be/dQw4w9WgXcQ"}).json()["video"] == "dQw4w9WgXcQ"
    assert "error" in client.get("/api/livetv/lookup", params={"q": "https://evil.example.com"}).json()


# ------------------------------------------------------------------------------------------------ sumber berita tambahan
def test_feed_list_is_large_unique_https_and_has_official_sources():
    names = [n for n, _, _ in news.FEEDS]
    assert len(names) == len(set(names)) and len(names) >= 108 and "FXStreet News" not in names   # FXStreet menolak program (403)
    assert all(urlparse(u).scheme == "https" for _, u, _ in news.FEEDS)
    assert {"Bank of Japan", "US BLS Releases", "US BEA Releases", "BIS Central Bank Speeches"} <= news.OFFICIAL <= set(names)
    assert news.SLOW <= set(names)
    for n, u, h in news.FEEDS:
        assert h and all(x in news.SECTIONS for x in h), (n, h)
    for host in {urlparse(u).netloc for _, u, _ in news.FEEDS} - {"news.google.com"}:
        assert host in news._health._optional                         # satu feed gagal tidak memunculkan "sumber bermasalah"


def test_due_spreads_google_queries_across_rounds():
    news._pulled.clear()
    now = time.time()
    first = news._due(now)
    per = Counter(urlparse(u).netloc for _, u, _ in first)
    assert per["news.google.com"] == news.host_cap("news.google.com") < news.MAX_PER_HOST and max(per.values()) <= news.MAX_PER_HOST
    assert len(news._due(now, force=True)) == len(news.FEEDS)


def test_official_and_cross_source_confirmation():
    news._items.clear()
    now = int(time.time())
    base = dict(link="#", summary="", hints=["UNITED STATES"])
    news.ingest([dict(base, title="Consumer prices rose 0.3 percent in October, inflation report shows", source="US BLS Releases", feed="US BLS Releases", ts=now - 60)])
    it = next(iter(news._items.values()))
    assert it["off"] and it["t1"]
    news.ingest([dict(base, title="Consumer prices rose 0.3 percent in October, inflation report shows", source="Reuters", feed="Google: US Data", ts=now - 30)])
    assert len(news._items) == 1 and it["srcs"] == ["US BLS Releases", "Reuters"]
    pub = news._public(it)
    assert pub["off"] and pub["n_src"] == 2
    assert S.official("Federal Reserve") and S.official("Bank of Japan") and not S.official("Reuters")
    assert S.tier1("NYT Economy") and S.tier1("DW Business") and S.tier1("The Guardian") and not S.tier1("Random Blog")
    catalyst._memo["key"] = None
    cats = catalyst.build()
    infl = next(c for c in cats if c["id"] == "us_inflation")
    assert infl["official"] == 1 and infl["sources"] == 2
    news._items.clear()


def test_refresh_classifies_only_new_titles_off_the_event_loop(monkeypatch):
    """Judul duplikat tidak diklasifikasi ulang; klasifikasi judul baru berjalan di thread parser (bukan event loop)."""
    import threading
    calls, threads = [], set()
    real = S.categories

    def counting(title, hints=()):
        calls.append(title)
        threads.add(threading.current_thread().name)
        return real(title, hints)
    monkeypatch.setattr(S, "categories", counting)
    now = int(time.time())

    async def pull(name, url, hints):
        return [dict(title=f"{name} headline {k} market update", source=name, link="#", ts=now - k * 60, summary="", hints=list(hints), feed=name)
                for k in range(5)]
    monkeypatch.setattr(news, "_pull", pull)
    news._items.clear()
    news._pulled.clear()
    run(news.refresh(force=True))
    first = len(calls)
    assert first == len(news._items) == 5 * len(news.FEEDS)                  # tiap judul baru tepat sekali
    assert threads and all(t.startswith("parse") for t in threads)
    calls.clear()
    try:
        run(news.refresh(force=True))                                         # semua duplikat
        assert calls == [] and len(news._items) == 5 * len(news.FEEDS)
    finally:
        from terminal import store
        ids = list(news._items)
        for i in range(0, len(ids), 500):                                     # judul uji tidak boleh terbaca tes lain
            store.execute(f"DELETE FROM news WHERE id IN ({','.join('?' * len(ids[i:i + 500]))})", tuple(ids[i:i + 500]))
        news._items.clear()
        news._pulled.clear()
