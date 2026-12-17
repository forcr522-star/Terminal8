"""LIVE TV & WEBCAM dunia + indeks HOTSPOT pasar + gempa signifikan USGS (tanpa jaringan).

Katalog (livecat), pengurai webcam (livecam), skor hotspot (murni, tanpa data masa depan), AUTO webcam (histeresis,
pin, titik mati), gempa USGS (pengurai, tingkat, zona), log THINKING, dan endpoint API-nya.
"""
import asyncio
import json
import math
import time

import pytest

from terminal.analytics import hotspots as HS
from terminal.providers import livecam, livecat as C, livetv as L, quakes as Q


def run(c):
    return asyncio.run(c)


# ------------------------------------------------------------------------------------------------ katalog
def test_catalog_ids_unique_and_references_valid():
    ids = [s["id"] for s in C.SPOTS]
    assert len(ids) == len(set(ids)) and len(ids) >= 250
    assert len(C.COUNTRIES) >= 190 and len({c["cc"] for c in C.COUNTRIES}) == len(C.COUNTRIES)
    regions = {r for r, _ in C.REGIONS}
    for s in C.SPOTS:
        assert s["cc"] in C.COUNTRY and s["region"] in regions
        assert -90 <= s["lat"] <= 90 and -180 <= s["lon"] <= 180
        assert len(s["q"]) >= 3
    tv_ids = {c["id"] for c in L.world_channels()}
    assert len(tv_ids) == len(L.world_channels())                     # tanpa duplikat id channel
    for t in C.WORLD_TV:
        assert t["handle"] or t["cid"]
    zids = [z["id"] for z in C.ZONES]
    assert len(zids) == len(set(zids)) == 24
    for z in C.ZONES:
        assert z["cams"] and all(c in C.SPOT for c in z["cams"]), z["id"]
        assert all(t in tv_ids for t in z["tv"]), z["id"]
        assert z["kw"] and z["radius"] > 0
    assert all(c in C.SPOT for c in C.DEFAULT_CAMS)


# ------------------------------------------------------------------------------------------------ webcam: pengurai
def _vr(vid, title, live=True, viewers=None, length=None, owner=None):
    r = {"videoId": vid, "title": {"runs": [{"text": title}]}}
    if live:
        r["badges"] = [{"metadataBadgeRenderer": {"style": "BADGE_STYLE_TYPE_LIVE_NOW", "label": "LIVE"}}]
    if viewers is not None:
        r["viewCountText"] = {"runs": [{"text": f"{viewers:,} watching"}]}
    if length:
        r["lengthText"] = {"simpleText": length}
    if owner:
        r["ownerText"] = {"runs": [{"text": owner}]}
    return {"videoRenderer": r}


def _search_page(items):
    data = {"contents": {"twoColumnSearchResultsRenderer": {"primaryContents": {"sectionListRenderer": {"contents": [
        {"itemSectionRenderer": {"contents": items}}]}}}}}
    return '<html><script>var ytInitialData = ' + json.dumps(data) + ';</script></html>'


def test_parse_search_reads_live_flag_viewers_channel_and_dedups():
    page = _search_page([_vr("AAAAAAAAAAA", "Fujairah port live cam 24/7", viewers=1234, owner="Port Cams"),
                         _vr("BBBBBBBBBBB", "Breaking news live: Gulf tensions", viewers=50),
                         _vr("CCCCCCCCCCC", "Fujairah harbour webcam (recorded)", live=False, length="10:00"),
                         _vr("AAAAAAAAAAA", "duplikat", viewers=1)])
    res = livecam.parse_search(page)
    assert [r["video"] for r in res] == ["AAAAAAAAAAA", "BBBBBBBBBBB", "CCCCCCCCCCC"]
    assert res[0] == dict(video="AAAAAAAAAAA", title="Fujairah port live cam 24/7", channel="Port Cams", live=True, viewers=1234)
    assert res[1]["live"] is True and res[2]["live"] is False


def test_parse_search_consent_page_is_an_error_not_an_empty_result():
    with pytest.raises(ValueError):
        livecam.parse_search('<html><form action="https://consent.youtube.com/save">')


def test_rank_results_only_live_non_news_webcams_first_then_place_mentions():
    res = [dict(video="AAAAAAAAAAA", title="Fujairah port live cam", channel="x", live=True, viewers=10),
           dict(video="BBBBBBBBBBB", title="Fujairah news live", channel="x", live=True, viewers=9000),
           dict(video="CCCCCCCCCCC", title="Fujairah harbour webcam", channel="x", live=False, viewers=None),
           dict(video="DDDDDDDDDDD", title="Fujairah today", channel="x", live=True, viewers=5),
           dict(video="EEEEEEEEEEE", title="Dubai skyline 4K cam", channel="x", live=True, viewers=500),
           dict(video="FFFFFFFFFFF", title="Minecraft live stream", channel="x", live=True, viewers=99999)]
    out = livecam.rank_results(res, {"name": "Fujairah · Selat Hormuz"})
    assert [r["vid"] for r in out] == ["EEEEEEEEEEE", "AAAAAAAAAAA", "DDDDDDDDDDD"]    # webcam (urut penonton), lalu sebut tempat
    assert all(r["src"] == "cari" for r in out)


def test_parse_windy_validates_ids_player_urls_and_https_images():
    d = {"webcams": [
        {"webcamId": 1234567890, "title": "Dubai Marina", "location": {"city": "Dubai"},
         "player": {"live": "https://webcams.windy.com/webcams/public/embed/player/1234567890/live"},
         "images": {"current": {"preview": "https://images-webcams.windy.com/x.jpg"}}},
        {"webcamId": "12", "player": {"day": "https://webcams.windy.com/webcams/public/embed/player/12/day"}},
        {"webcamId": 2234567890, "player": {"day": "https://evil.example.com/webcams/public/embed/player/2234567890/day"},
         "images": {"current": {"preview": "http://insecure.example.com/x.jpg"}}},
        {"webcamId": 3234567890, "player": {"day": "https://webcams.windy.com/webcams/public/embed/player/3234567890/day"}}]}
    out = livecam.parse_windy(d)
    assert [w["id"] for w in out] == ["1234567890", "3234567890"]
    assert out[0]["live"] is True and out[0]["image"].startswith("https://") and out[0]["city"] == "Dubai"
    assert out[1]["live"] is False and out[1]["image"] is None


class _Peek:
    def __init__(self, val):
        self.val = val

    def peek(self, *a, **k):
        return self.val


def test_peek_unpacks_cached_tuple_for_webcam_and_tv(monkeypatch):
    # H.cached.peek -> (nilai, waktu): dulu nilai tuple dipakai sebagai dict -> AttributeError di /api/live/cams
    monkeypatch.setattr(livecam, "resolve", _Peek(({"cands": [1, 2], "windy": []}, 123.0)))
    assert livecam.peek("ae-fujairah") == {"cands": [1, 2], "windy": []}
    assert livecam.spot_public(C.SPOT["ae-fujairah"], livecam.peek("ae-fujairah"))["n"] == 2
    monkeypatch.setattr(livecam, "resolve", _Peek((None, None)))
    assert livecam.peek("ae-fujairah") is None
    monkeypatch.setattr(L, "resolve", _Peek(({"state": "live", "video": "AAAAAAAAAAA"}, 1.0)))
    assert L._peek({"cid": "", "handle": "euronews"})["state"] == "live"
    monkeypatch.setattr(L, "resolve", _Peek((None, None)))
    assert L._peek({"cid": "", "handle": "euronews"}) is None
    rows = L.world_overview(want=False)["channels"]
    assert rows and all(r["state"] == "unknown" for r in rows)


def test_resolve_marks_spot_dead_only_when_search_finds_nothing(monkeypatch):
    import mockworld
    monkeypatch.setattr(livecam, "search", mockworld.livecam_search)
    monkeypatch.setattr(livecam, "watch", mockworld.livecam_watch)
    monkeypatch.setattr(livecam, "windy_key", lambda: "")
    dead = next(s for s in C.SPOTS if "Kabul" in s["q"])
    live = C.SPOT["ae-fujairah"]
    a = run(livecam.resolve(live["id"]))
    assert a["cands"] and a["error"] is None and not any("news" in (c["title"] or "").lower() for c in a["cands"])
    b = run(livecam.resolve(dead["id"]))
    assert dead["id"] in livecam.dead_spots() and live["id"] not in livecam.dead_spots()
    # pencarian titik itu sendiri kosong -> tetap ditandai mati (hotspot otomatis melewatinya); yang tampil hanya kamera
    # TERDEKAT dari katalog (<= NEAR_KM, bertanda jarak), bukan siaran milik titik itu
    assert all(c["src"] == "sekitar" and c["near"] != dead["id"] and c["km"] <= livecam.NEAR_KM and c["title"].startswith("[")
               for c in b["cands"])


# ------------------------------------------------------------------------------------------------ hotspot: skor murni
NOW = 1_800_000_000.0


def _no_fx(e):
    return {}


def _w(e, now):
    return 0.5


def _score(items=(), shocks=(), **kw):
    return {z["id"]: z for z in HS.score(now=NOW, items=list(items), shocks=list(shocks), effects=kw.get("effects", _no_fx), weight=kw.get("weight", _w),
                                          chokes=kw.get("chokes"), risk=kw.get("risk"))}


def test_level_thresholds():
    assert [HS.level_of(x) for x in (60, 59.9, 35, 15, 14.9, 0)] == ["CRITICAL", "HIGH", "HIGH", "ELEVATED", "NORMAL", "NORMAL"]


def test_score_ignores_future_and_stale_news_no_future_leak():
    it = dict(title="Tanker seized in Strait of Hormuz", ts=NOW - 600, prio="CRIT", source="Reuters")
    base = _score([it])["hormuz"]
    assert base["parts"]["news"] > 0 and base["n24"] == 1
    future = dict(it, ts=NOW + 3600, title="Strait of Hormuz closed")
    stale = dict(it, ts=NOW - 25 * 3600, title="Strait of Hormuz old")
    again = _score([it, future, stale])["hormuz"]
    assert again["score"] == base["score"] and again["n24"] == 1
    assert _score([future])["hormuz"]["parts"]["news"] == 0


def test_shock_in_zone_adds_event_points_and_expected_impact():
    sh = dict(type="MARITIME", sev="CRIT", title="Tanker seized in Strait of Hormuz", place="iran", ts=NOW - 60, sources=["Reuters"])
    r = _score(shocks=[sh], effects=lambda e: {"Brent Oil": 1.0})
    assert r["hormuz"]["parts"]["shock"] == pytest.approx(22.5) and r["hormuz"]["impact"] == [["Brent Oil", 0.5]]
    assert r["taiwan"]["parts"]["shock"] == 0
    future = dict(sh, ts=NOW + 60)
    assert _score(shocks=[future])["hormuz"]["parts"]["shock"] == 0           # kejadian sesudah 'now' tidak dihitung


def test_trend_needs_burst_in_last_two_hours():
    calm = [dict(title=f"Taiwan strait patrol {i}", ts=NOW - (3 + i) * 3600, prio=None) for i in range(6)]
    burst = calm + [dict(title=f"Taiwan strait drills {i}", ts=NOW - 600 - i * 300, prio=None) for i in range(5)]
    assert _score(calm)["taiwan"]["parts"]["trend"] == 0 and not _score(calm)["taiwan"]["trending"]
    b = _score(burst)["taiwan"]
    assert b["parts"]["trend"] > 0 and b["trending"] and b["n2h"] == 5


def test_hotspot_index_is_context_only_signal_modules_do_not_import_it():
    # Indeks hotspot belum punya bukti backtest -> tidak boleh dipakai keputusan sinyal (hanya UI, webcam AUTO, log THINKING).
    import pathlib
    root = pathlib.Path(HS.__file__).resolve().parents[1] / "signals"
    for p in root.rglob("*.py"):
        src = p.read_text(encoding="utf-8")
        assert "hotspots" not in src and "quakes" not in src, p


# ------------------------------------------------------------------------------------------------ AUTO webcam
def _rank(**scores):
    return sorted([dict(id=z["id"], score=scores.get(z["id"], 0.0), cams=list(z["cams"])) for z in C.ZONES], key=lambda r: -r["score"])


def test_allocate_hottest_zone_first_second_round_only_for_close_runner_up():
    h, r = C.ZONE["hormuz"]["cams"], C.ZONE["redsea"]["cams"]
    out = HS.allocate(_rank(hormuz=50, redsea=30, taiwan=16), 4)
    assert out[:3] == [(h[0], "hormuz"), (r[0], "redsea"), (C.ZONE["taiwan"]["cams"][0], "taiwan")]
    assert out[3] == (h[1], "hormuz")                                   # putaran 2: taiwan 16 < 50% x 50 -> tidak dapat
    calm = HS.allocate(_rank(), 4)
    assert [z for _, z in calm] == [None] * 4 and [c for c, _ in calm] == C.DEFAULT_CAMS[:4]


def test_allocate_skips_dead_spots():
    h = C.ZONE["hormuz"]["cams"]
    out = HS.allocate(_rank(hormuz=50), 2, dead={h[0]})
    assert out[0] == (h[1], "hormuz") and h[0] not in [c for c, _ in out]


def test_plan_keeps_pins_and_hysteresis():
    h = C.ZONE["hormuz"]["cams"]
    first = HS.plan(_rank(hormuz=50), [], n=2)
    assert first["tiles"][0] == h[0] and first["zone"][h[0]] == "hormuz"
    # zona turun ke 12 (di bawah ambang masuk 15, di atas ambang bertahan 10): webcam yang tampil tidak diganti
    kept = HS.plan(_rank(hormuz=12, redsea=20), first["tiles"], n=2)
    assert h[0] in kept["tiles"]
    # webcam yang dipin tetap di layarnya walau zonanya tenang
    pinned = HS.plan(_rank(redsea=60), ["us-wall-street", None], n=2, pinned=["us-wall-street"])
    assert pinned["tiles"][0] == "us-wall-street" and pinned["tiles"][1] == C.ZONE["redsea"]["cams"][0]
    assert pinned["changed"] == [1]


# ------------------------------------------------------------------------------------------------ gempa USGS
def _feat(qid, mag, place, lat, lon, depth=10.0, ago_s=600, alert=None, typ="earthquake", url=None, now=NOW):
    return dict(type="Feature", id=qid, geometry=dict(type="Point", coordinates=[lon, lat, depth]),
                properties=dict(mag=mag, place=place, time=int((now - ago_s) * 1000), alert=alert, tsunami=0, type=typ,
                                url=url if url is not None else f"https://earthquake.usgs.gov/earthquakes/eventpage/{qid}"))


def test_quake_parse_drops_bad_rows_and_foreign_links():
    j = dict(features=[_feat("a", 6.6, "23 km ESE of Hualien City, Taiwan", 23.9, 121.75, ago_s=300),
                       _feat("b", 5.0, "quarry", 10, 10, typ="quarry blast"),
                       _feat("c", None, "x", 10, 10),
                       _feat("d", 5.9, "Somewhere", 95.0, 10),
                       _feat("e", 5.6, "Kermadec Islands, New Zealand", -30.2, -177.9, ago_s=7200, url="https://evil.example.com/x"),
                       _feat("a", 6.6, "dup", 23.9, 121.75),
                       "rusak"])
    out = Q.parse(j)
    assert [q["id"] for q in out] == ["a", "e"]                           # terbaru dulu, tanpa duplikat / rusak / bukan gempa
    assert out[0]["country"] == "Taiwan" and out[0]["ts"] == pytest.approx(NOW - 300, abs=1)
    assert out[0]["link"].startswith("https://earthquake.usgs.gov/") and out[1]["link"] is None
    assert Q.parse(None) == [] and Q.parse({"features": None}) == []


def test_quake_country_of_place():
    assert Q.country_of("23 km ESE of Hualien City, Taiwan") == "Taiwan"
    assert Q.country_of("Izu Islands, Japan region") == "Japan"
    assert Q.country_of("10 km NE of Ridgecrest, CA") == "United States of America"
    assert Q.country_of("5 km S of Elbistan, Turkiye") == "Turkey"
    assert Q.country_of("Fiji region") is None and Q.country_of("") is None and Q.country_of(None) is None


@pytest.mark.parametrize("mag,alert,depth,expect", [
    (7.2, None, 10, "CRIT"), (6.2, None, 10, "HIGH"), (5.9, None, 10, None),
    (6.5, None, 600, None), (7.1, None, 600, "HIGH"),                      # fokus-dalam: hanya M7+
    (6.5, "green", 10, None), (7.1, "green", 10, "HIGH"),                  # PAGER hijau: USGS memperkirakan dampak kecil
    (5.7, "yellow", 10, "HIGH"), (7.0, "yellow", 10, "CRIT"), (5.6, "orange", 10, "CRIT"), (5.5, "red", 600, "CRIT")])
def test_quake_severity_uses_pager_then_magnitude(mag, alert, depth, expect):
    assert Q.severity(dict(mag=mag, alert=alert, depth=depth)) == expect


def test_quake_feeds_only_the_nearest_hotspot_zone_and_never_the_future():
    tw = Q.parse(dict(features=[_feat("tw", 6.6, "23 km ESE of Hualien City, Taiwan", 23.9, 121.75, ago_s=1800, alert="yellow")]))
    far = Q.parse(dict(features=[_feat("far", 7.4, "South Sandwich Islands region", -56.0, -27.0, ago_s=1800)]))
    fut = Q.parse(dict(features=[_feat("fut", 7.5, "near Tokyo, Japan", 35.6, 139.8, ago_s=-3600)]))
    sh = Q.as_shocks(tw + far + fut, now=NOW)
    assert [e["mag"] for e in sh] == [6.6, 7.4]                            # gempa 'masa depan' dibuang
    assert all(e["geo_only"] and e["type"] == "DISASTER" and e["sources"] == ["USGS"] for e in sh)
    r = {z["id"]: z for z in HS.score(now=NOW, items=[], shocks=sh)}
    assert r["taiwan"]["parts"]["shock"] > 0
    assert r["china"]["parts"]["shock"] == 0                               # gempa Taiwan tidak dihitung dua kali di zona China
    assert sum(1 for z in r.values() if z["parts"]["shock"] > 0) == 1      # gempa laut jauh tidak masuk zona mana pun
    assert HS.zone_at(23.9, 121.75, "Taiwan", Q.NEAR_X) == "taiwan"
    assert HS.zone_at(43.0, 145.0, "Japan", Q.NEAR_X) == "japan"           # Hokkaido timur: di luar radius, tapi negara zona
    assert HS.zone_at(43.0, 145.0, None, 1.0) is None
    assert HS.zone_at(-56.0, -27.0, None, Q.NEAR_X) is None


def test_quake_latest_reads_cache_without_waiting_for_network(monkeypatch):
    calls = []

    async def slow_json(url, **kw):
        calls.append(url)
        await asyncio.sleep(0.05)
        return dict(features=[_feat("x", 6.1, "Izu Islands, Japan region", 33.0, 139.8, ago_s=600, now=time.time())])

    monkeypatch.setattr(Q, "get_json", slow_json)

    async def go():
        first = Q.latest()                     # cache kosong: langsung [] (tidak menunggu USGS), pengambilan berjalan di latar
        await asyncio.sleep(0.3)
        return first, Q.latest()
    first, second = run(go())
    assert first == [] and [q["id"] for q in second] == ["x"] and calls == [Q.URL]


# ------------------------------------------------------------------------------------------------ THINKING: log perubahan level
def test_hotspot_changes_first_observation_only_high_then_level_changes():
    from terminal.agents import run as R
    rank = [dict(id="a", level="CRITICAL"), dict(id="b", level="ELEVATED"), dict(id="c", level="HIGH")]
    first = R.hotspot_changes(rank, {})
    assert [(z["id"], o, n) for z, o, n in first] == [("a", None, "CRITICAL"), ("c", None, "HIGH")]
    prev = {"a": "CRITICAL", "b": "ELEVATED", "c": "HIGH"}
    nxt = [dict(id="a", level="HIGH"), dict(id="b", level="ELEVATED"), dict(id="c", level="CRITICAL")]
    assert [(z["id"], o, n) for z, o, n in R.hotspot_changes(nxt, prev)] == [("a", "CRITICAL", "HIGH"), ("c", "HIGH", "CRITICAL")]


# ------------------------------------------------------------------------------------------------ API
def test_api_live_hotspots_tags_and_tv_names(client):
    d = client.get("/api/live/hotspots").json()
    assert len(d["zones"]) == 24 and d["zones"] == sorted(d["zones"], key=lambda z: (-z["score"], z["id"]))
    assert set(d["tags"]) == {z["id"] for z in C.ZONES} and all(t["kw"] for t in d["tags"].values())
    tv_ids = {t for z in C.ZONES for t in z["tv"]}
    assert set(d["tv"]) == tv_ids and all(v["name"] for v in d["tv"].values())
    assert all(s in d["spots"] for z in C.ZONES for s in z["cams"])
    z = d["zones"][0]
    assert set(z["parts"]) == {"shock", "news", "trend", "choke", "country", "prior"} and z["level"] in ("CRITICAL", "HIGH", "ELEVATED", "NORMAL")


def test_api_live_cams_catalog_public_fields_only(client):
    d = client.get("/api/live/cams").json()
    assert d["total"] == len(C.SPOTS) and d["n_countries"] == len(C.COUNTRIES) and d["windy"] in (True, False)
    for s in d["spots"]:
        assert "q" not in s and "vids" not in s                              # kueri & id video internal tidak dikirim


def test_api_live_cam_and_auto(client):
    d = client.get("/api/live/cam", params={"id": "ae-fujairah"}).json()
    assert d["id"] == "ae-fujairah" and d["cands"] and d["search_url"].startswith("https://www.youtube.com/results?")
    bad = client.get("/api/live/cam", params={"id": "tidak-ada"})
    assert bad.status_code >= 400 or "error" in bad.json()
    a = client.get("/api/live/auto", params={"cur": "", "n": 4}).json()
    assert len(a["tiles"]) == 4 and len(set(a["tiles"])) == 4 and a["top"]
    for c in a["tiles"]:
        w = a["why"][c]
        assert w is None or (w["zone"] in C.ZONE and w["level"] in ("CRITICAL", "HIGH", "ELEVATED", "NORMAL"))
    p = client.get("/api/live/auto", params={"cur": "us-wall-street,,,", "pin": "us-wall-street", "n": 4}).json()
    assert p["tiles"][0] == "us-wall-street"


def test_api_geo_overview_and_thinking_carry_quakes_and_hotspots(client):
    first = client.get("/api/geo/overview").json()
    assert isinstance(first.get("quakes"), list)
    th = client.get("/api/thinking/state").json()
    hot = th["world"].get("hot") or []
    assert all(z["score"] >= HS.HOT_MIN and z["level"] != "NORMAL" for z in hot) and len(hot) <= 4
