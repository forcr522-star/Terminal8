"""Sumber data dunia tambahan (tanpa key, tanpa jaringan): Pentagon Pizza Index, NASA EONET, GDACS, NOAA SWPC, IODA,
CISA KEV, travel advisory AS, FAA, Crypto Fear & Greed, CCTV resmi multi-sumber + tautan webcam OpenStreetMap,
pencarian live cam tempat bebas, dan endpoint API-nya.

Semua sumber ini KONTEKS saja: tidak ada modul SIGNAL yang memakainya (belum ada bukti backtest). Uji di sini memastikan
pengurai toleran, tanpa data masa depan (no future leak), privasi status sumber, dan daftar putih host gambar CCTV.
"""
import asyncio
import pathlib
import time
from datetime import datetime, timezone

import pytest

import fixtures_sources as F
from terminal.analytics import hotspots as HS
from terminal.providers import advisory as ADV, cctv as CC, faa as FAA, hazards as HZ, livecam, netwatch as NW, pizza as PZ, \
    sentiment as FG


def run(c):
    return asyncio.run(c)


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc).timestamp()


NOW = utc(2026, 12, 9, 17, 0)          # Rabu 12:00 ET (jam kerja)
NOW_OT = utc(2026, 12, 9, 6, 0)        # Rabu 01:00 ET (jam lembur)


# ------------------------------------------------------------------------------------------------ konteks saja
def test_new_sources_are_context_only_signal_modules_do_not_import_them():
    root = pathlib.Path(HS.__file__).resolve().parents[1] / "signals"
    banned = ("pizza", "hazards", "netwatch", "advisory", "faa", "sentiment", "cctv", "livecam")
    for p in root.rglob("*.py"):
        src = p.read_text(encoding="utf-8")
        for b in banned:
            assert f"providers import {b}" not in src and f"providers.{b}" not in src and f"import {b}" not in src, (p, b)


# ------------------------------------------------------------------------------------------------ Pentagon Pizza Index
def test_pizza_parse_drops_broken_rows_and_scores_only_fresh_open_venues():
    vs = PZ.parse(F.pizza(NOW), now=NOW)
    assert [v["name"] for v in vs][:4] == ["Extreme Pizza", "District Pizza Palace", "We, The Pizza", "Pizzato Pizza"]
    assert len(vs) == 7                                                     # baris tanpa nama dibuang
    old = next(v for v in vs if v["name"] == "Data Lama Pizza")
    assert old["fresh"] is False                                            # 9 jam lalu + "stale"
    r = PZ.score(vs, now=NOW)
    # dihitung: 2.45, 1.90, 1.60, 1.20 (Domino's tutup, Papa Johns tanpa rasio, data basi tidak dihitung)
    assert (r["n"], r["n_valid"], r["n_spike"]) == (7, 4, 3)
    assert r["index"] == pytest.approx(1.75) and r["level"] == "LONJAKAN"
    assert r["overtime"] is False and r["hypothesis"] == "SEDANG"           # siang hari kerja -> hipotesis lembur sedang
    r2 = PZ.score(PZ.parse(F.pizza(NOW_OT), now=NOW_OT), now=NOW_OT)
    assert r2["overtime"] is True and r2["hypothesis"] == "KUAT"            # malam hari + lonjakan -> hipotesis kuat
    calm = PZ.score(PZ.parse(F.pizza(NOW, spike=False), now=NOW), now=NOW)
    assert calm["level"] == "NORMAL" and calm["hypothesis"] == "TIDAK ADA"


def test_pizza_future_timestamps_are_rejected_and_staleness_is_rechecked_against_now():
    j = F.pizza(NOW)
    j["data"][0]["recorded_at"] = F.iso(NOW + 3600)                         # cap waktu dari masa depan
    vs = PZ.parse(j, now=NOW)
    assert vs[0]["ts"] is None and vs[0]["fresh"] is False and not PZ.counted(vs[0], NOW)
    fresh = PZ.parse(F.pizza(NOW), now=NOW)
    assert PZ.counted(fresh[0], NOW)
    assert not PZ.counted(fresh[0], NOW + PZ.FRESH_S + 3600)                # data dari cache yang sudah menua
    assert PZ.score(fresh, now=NOW + PZ.FRESH_S + 3600)["level"] == "TIDAK ADA DATA"


def test_pizza_washington_time_dst_and_overtime_hours():
    assert PZ.et_offset_h(utc(2026, 3, 8, 6, 59)) == -5 and PZ.et_offset_h(utc(2026, 3, 8, 7, 0)) == -4
    assert PZ.et_offset_h(utc(2026, 11, 1, 5, 59)) == -4 and PZ.et_offset_h(utc(2026, 11, 1, 6, 0)) == -5
    assert PZ.overtime_hours(NOW) is False                                  # Rabu 12:00 ET
    assert PZ.overtime_hours(utc(2026, 12, 10, 1, 0)) is True               # Rabu 20:00 ET
    assert PZ.overtime_hours(utc(2026, 12, 9, 10, 59)) is True              # Rabu 05:59 ET
    assert PZ.overtime_hours(utc(2026, 12, 9, 11, 0)) is False              # Rabu 06:00 ET
    assert PZ.overtime_hours(utc(2026, 12, 12, 17, 0)) is True              # Sabtu
    assert PZ.how(utc(2026, 12, 7, 5, 0)) == 0                              # Senin 00:00 ET
    assert PZ.how(utc(2026, 12, 14, 4, 0)) == 167                           # Minggu 23:00 ET


def test_pizza_baseline_uses_only_previous_weeks_no_future_leak():
    vs = PZ.parse(F.pizza(NOW), now=NOW)
    h0 = int(NOW // 3600)
    hist = {str(h0 - 168): [1.0, 3], str(h0 - 336): [1.2, 2], str(h0 - 504): [1.1, 1],     # jam-minggu sama, minggu lalu
            str(h0 - 24): [5.0, 1], str(h0): [9.9, 1]}                                      # kemarin & jam ini: bukan pembanding
    r = PZ.score(vs, now=NOW, hist=hist)
    assert r["base_n"] == 3 and r["base"] == pytest.approx(1.1)
    z = r["z"]
    assert z is not None and z > 3
    leak = dict(hist, **{str(h0): [0.1, 9], str(h0 + 1): [0.1, 9], str(h0 + 168): [0.1, 9]})   # isi jam ini / masa depan diubah
    assert PZ.score(vs, now=NOW, hist=leak)["z"] == z
    few = {k: v for k, v in hist.items() if k != str(h0 - 504)}
    assert PZ.score(vs, now=NOW, hist=few)["z"] is None                     # < 3 minggu pembanding -> tanpa z-score


def test_pizza_history_buckets_running_mean_and_retention():
    h = PZ.hist_add({}, NOW, 1.0)
    h = PZ.hist_add(h, NOW + 60, 2.0)
    assert h[str(int(NOW // 3600))] == [1.5, 2]
    h = PZ.hist_add(h, NOW + 36 * 86400, 1.2)                                # > 35 hari -> ember lama dibuang
    assert str(int(NOW // 3600)) not in h and len(h) == 1
    sp = PZ.series({str(int(NOW // 3600)): [1.3, 1]}, now=NOW, hours=72)
    assert len(sp) == 72 and sp[-1] == 1.3 and sp[0] is None


def test_pizza_real_format_without_live_values_is_nolive_not_closed():
    # bentuk nyata PizzINT (9 Des 2026): gerai buka & segar, tetapi angka keramaian live = null untuk semua gerai
    vs = PZ.parse(F.pizza_nolive(NOW), now=NOW)
    assert len(vs) == 6 and all(v["ratio"] is None and v["pop"] is None for v in vs)
    assert all(v["fresh"] and not v["closed"] and v["ts"] is not None for v in vs)   # '...41.016Z' terbaca
    assert all(v["address"] == "" for v in vs)                                      # tautan Google Maps bukan alamat
    assert {PZ.state(v, NOW) for v in vs} == {"nolive"}
    r = PZ.score(vs, now=NOW)
    assert (r["index"], r["level"], r["n_valid"], r["why"]) == (None, "TIDAK ADA DATA", 0, "nolive")


def test_pizza_reason_when_index_cannot_be_computed():
    vs = PZ.parse(F.pizza(NOW), now=NOW)
    closed = [dict(v, closed=True) for v in vs]
    assert PZ.score(closed, now=NOW)["why"] == "closed"
    stale = [dict(v, fresh=False) for v in vs]
    assert PZ.score(stale, now=NOW)["why"] == "stale"
    one = [v for v in vs if PZ.counted(v, NOW)][:1] + [dict(v, ratio=None) for v in vs[4:]]
    assert PZ.score(one, now=NOW)["why"] == "few"
    assert PZ.score([], now=NOW)["why"] == "none"
    assert PZ.score(vs, now=NOW)["why"] is None                                     # indeks terhitung -> tanpa alasan


def test_pizza_timestamps_with_any_fraction_digits_parse_on_every_python():
    base = utc(2026, 12, 9, 13, 8, 27)
    assert PZ._ts("2026-12-09T13:08:27.72+00:00") == pytest.approx(base + 0.72)
    assert PZ._ts("2026-12-09T13:08:27.016Z") == pytest.approx(base + 0.016)
    assert PZ._ts("2026-12-09T13:08:27.1234567+00:00") == pytest.approx(base + 0.123456)
    assert PZ._ts("2026-12-09T13:08:27Z") == base and PZ._ts("2026-12-09T13:08:27") == base
    assert PZ._ts("2026-12-09T08:08:27.5-05:00") == pytest.approx(base + 0.5)
    assert PZ._ts(base * 1000) == base and PZ._ts("bukan waktu") is None


def test_pizza_endpoint_without_live_values_explains_why(client, monkeypatch):
    async def nolive(url, *a, **k):
        return F.pizza_nolive()
    monkeypatch.setattr(PZ, "get_json", nolive)
    d = client.get("/api/geo/pizza").json()
    assert d["ok"] and d["index"] is None and d["level"] == "TIDAK ADA DATA" and d["why"] == "nolive"
    assert len(d["venues"]) == 6 and {v["state"] for v in d["venues"]} == {"nolive"}


def test_pizza_endpoint_lists_counted_venues_first(client):
    d = client.get("/api/geo/pizza").json()
    assert d["ok"] and d["level"] in PZ.LEVELS and d["lat"] == PZ.PENTAGON[0]
    flags = [v["counted"] for v in d["venues"]]
    assert flags == sorted(flags, reverse=True) and flags.count(True) == d["n_valid"]
    assert len(d["spark"]) == 72


# ------------------------------------------------------------------------------------------------ bencana alam
def test_eonet_parse_latest_point_drops_quakes_stale_fires_and_broken():
    ev = HZ.parse_eonet(F.eonet(NOW), now=NOW)
    ids = [e["id"] for e in ev]
    assert set(ids) == {"EONET_9001", "EONET_9002", "EONET_9003"}
    fire = next(e for e in ev if e["id"] == "EONET_9001")
    assert (fire["lon"], fire["lat"], fire["mag"]) == (-120.0, 38.5, 18500)     # geometri terbaru
    volc = next(e for e in ev if e["id"] == "EONET_9003")
    assert 110.4 <= volc["lon"] <= 110.5 and -7.6 <= volc["lat"] <= -7.5          # poligon -> titik tengah
    assert all(e["ts"] <= NOW for e in ev) and ids == [e["id"] for e in sorted(ev, key=lambda x: -x["ts"])]


def _gdacs_all(now):
    out = []
    for t in HZ.GDACS_TYPES:
        out += HZ.parse_gdacs(F.gdacs(t, now), now=now)
    return sorted(out, key=lambda x: (-HZ.GDACS_LEVEL[x["level"].lower()], -x["ts"]))


def test_gdacs_parse_points_only_current_and_deduplicated():
    al = _gdacs_all(NOW)
    assert [(a["cat"], a["level"]) for a in al] == [("TC", "RED"), ("VO", "ORANGE"), ("FL", "ORANGE"), ("EQ", "GREEN"), ("WF", "GREEN")]
    assert all(a["link"].startswith("https://www.gdacs.org/") for a in al)
    tc = al[0]
    assert tc["sevtext"].startswith("Category 4") and tc["country"] == "Taiwan, Philippines"


def test_gdacs_shocks_orange_red_only_and_never_from_the_future():
    al = _gdacs_all(NOW)
    sh = HZ.gdacs_shocks(al, now=NOW)
    assert [(s["sub"], s["sev"]) for s in sh] == [("TC", "CRIT"), ("VO", "HIGH"), ("FL", "HIGH")]   # gempa & hijau tidak
    assert all(s["type"] == "DISASTER" and s["geo_only"] and s["ts"] <= NOW for s in sh)
    past = NOW - 30 * 3600                                                    # replay 30 jam lalu
    sp = HZ.gdacs_shocks(al, now=past)
    assert [s["sub"] for s in sp] == ["FL"] and sp[0]["ts"] == past          # siklon (20 jam lalu) belum terjadi
    assert HZ.gdacs_shocks(al, now=NOW + 10 * 86400) == []                  # kedaluwarsa > 72 jam
    r = {z["id"]: z for z in HS.score(now=NOW, items=[], shocks=sh)}
    assert any(z["parts"]["shock"] > 0 for z in r.values())
    r0 = {z["id"]: z for z in HS.score(now=past, items=[], shocks=sp)}
    hit = [k for k, z in r.items() if z["parts"]["shock"] > 0]
    assert all(r0[k]["parts"]["shock"] <= r[k]["parts"]["shock"] for k in hit)


def test_swpc_scales_and_forecast():
    sw = HZ.parse_swpc(F.swpc())
    assert sw["now"] == {"R": 0, "S": 0, "G": 2} and sw["past24"]["G"] == 3
    assert sw["level"] == "TINGGI" and sw["gtext"] == "moderat"
    assert [f["G"] for f in sw["fc"]] == [1, 0] and sw["fc"][0]["r_minor"] == 35
    assert HZ.parse_swpc({"x": 1}) is None and HZ.parse_swpc(None) is None


# ------------------------------------------------------------------------------------------------ internet & siber
def test_ioda_countries_only_with_levels_and_wrapped_format():
    o = NW.parse_ioda(F.ioda())
    assert [x["cc"] for x in o] == ["IR", "SY", "PK"]
    assert [NW.ioda_level(x["score"]) for x in o] == ["BERAT", "SEDANG", "RINGAN"]
    wrapped = NW.parse_ioda(dict(data=dict(outages=F.ioda()["data"])))
    assert [x["cc"] for x in wrapped] == ["IR", "SY", "PK"]
    assert NW.parse_ioda({"data": "x"}) is None


def test_kev_recent_only_with_ransomware_flag_and_vendor_counts():
    k = NW.parse_kev(F.kev(NOW), now=NOW)
    assert [x["cve"] for x in k["items"]] == ["CVE-2026-1111", "CVE-2026-2222"]   # 90 hari & id rusak dibuang
    assert k["items"][0]["ransomware"] is True and k["items"][1]["ransomware"] is False
    assert dict(k["vendors"]) == {"Microsoft": 1, "Fortinet": 1} and k["total"] == 4
    assert k["items"][0]["link"] == "https://nvd.nist.gov/vuln/detail/CVE-2026-1111"
    assert NW.parse_kev(F.kev(NOW), now=NOW - 2 * 86400)["items"][0]["cve"] == "CVE-2026-2222"   # replay 2 hari lalu: entri bertanggal sesudahnya belum ada


# ------------------------------------------------------------------------------------------------ travel advisory & FAA & F&G
def test_advisory_parse_levels_and_track_changes():
    lv = ADV.parse(F.advisory_rss(NOW))
    assert len(lv) == 6 and "Worldwide Caution" not in lv
    assert lv["Iran"]["level"] == 4 and lv["Iran"]["label"] == "Jangan bepergian"
    assert lv["Israel, the West Bank and Gaza"]["level"] == 3
    assert lv["Mexico"]["link"].startswith("https://travel.state.gov/")
    st = ADV.track(ADV.parse(F.advisory_rss(NOW - 86400 * 3, iran_level=3)), {}, now=NOW - 86400 * 3)
    assert st["changes"] == []                                              # kunjungan pertama: tanpa perubahan
    st2 = ADV.track(lv, st, now=NOW)
    ch = [c for c in st2["changes"] if c["country"] == "Iran"]
    assert len(ch) == 1 and ch[0]["frm"] == 3 and ch[0]["to"] == 4 and ch[0]["up"] and ch[0]["ts"] <= NOW
    assert ADV.track(lv, st2, now=NOW + 60)["changes"] == st2["changes"]    # level sama -> tidak dicatat ulang


def test_faa_parse_kinds_minutes_and_narrow_closures():
    f = FAA.parse(F.faa_xml())
    assert [(x["arpt"], x["kind"]) for x in f["items"]] == [("BOS", "CLS"), ("JFK", "GS"), ("SFO", "GDP"), ("ORD", "DLY")]
    sfo = next(x for x in f["items"] if x["arpt"] == "SFO")
    assert (sfo["avg"], sfo["max"]) == (72, 125)
    assert next(x for x in f["items"] if x["arpt"] == "ORD")["avg"] == 23
    assert "LAX" not in {x["arpt"] for x in f["items"]}                    # penutupan sempit (GA tak terjadwal)
    assert FAA.minutes("45") == 45 and FAA.minutes("2 hours") == 120 and FAA.minutes("") is None
    assert FAA.parse("bukan xml") is None


def test_fear_greed_parse():
    d = FG.parse(F.fng(NOW))
    assert d["value"] == 72 and d["label"] == "Serakah" and d["chg1"] == 8 and d["chg7"] == 34
    assert [p[1] for p in d["hist"]][-2:] == [64, 72]                        # lama -> baru
    assert FG.parse({"data": [{"value": "150", "timestamp": "1"}]}) is None   # di luar 0-100


# ------------------------------------------------------------------------------------------------ CCTV resmi
def test_cctv_host_whitelist():
    ok = "https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/00001.01234.jpg"
    assert CC.host_ok("tfl", ok)
    assert not CC.host_ok("tfl", "https://evil.example.com/x.jpg")
    assert not CC.host_ok("tfl", "https://s3-eu-west-1.amazonaws.com/other-bucket/x.jpg")     # bukan jamcams
    assert not CC.host_ok("tfl", "https://user:pw@s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/x.jpg")
    assert not CC.host_ok("tfl", "https://s3-eu-west-1.amazonaws.com:8443/jamcams.tfl.gov.uk/x.jpg")
    assert not CC.host_ok("tfl", "ftp://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/x.jpg")
    assert not CC.host_ok("fi", ok)                                          # host sumber lain


@pytest.mark.parametrize("src", sorted(CC.SOURCES))
def test_cctv_parsers_produce_valid_whitelisted_cameras(src):
    cams = F.cctv_parsed(src, NOW)
    assert cams, src
    for c in cams:
        assert c["id"].startswith(f"cc:{src}:") and c["src"] == src
        assert -90 <= c["lat"] <= 90 and -180 <= c["lon"] <= 180 and not (c["lat"] == 0 and c["lon"] == 0)
        assert c["img"] is None or CC.host_ok(src, c["img"])
        assert c["img"] or c["page"]
    assert len({c["id"] for c in cams}) == len(cams)


def test_cctv_rejects_foreign_image_hosts_and_bad_coordinates():
    assert all("evil" not in (c["img"] or "") for c in CC.parse_tfl(F.tfl()))
    assert CC.cam("tfl", "x1", "Null Island", 0, 0, img="https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/a.jpg") is None
    assert CC.cam("tfl", "x2", "Bad", 95, 0, img="https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/a.jpg") is None
    assert CC.cam("tfl", "x3", "Evil", 51.5, -0.1, img="https://evil.example.com/a.jpg") is None   # tanpa gambar sah & halaman
    c = CC.cam("tfl", "x4", "Ok", 51.5, -0.1, img="https://evil.example.com/a.jpg", page="https://tfl.gov.uk/")
    assert c["img"] is None and c["page"] == "https://tfl.gov.uk/"


def test_osm_links_reject_device_interfaces_raw_ips_and_unsecured_aggregators():
    assert CC.safe_link("https://www.jungfrau.ch/en-gb/live/webcams/")
    for bad in ("http://192.168.1.20:8080/view/index.shtml", "http://203.0.113.5/", "http://www.insecam.org/en/view/1/",
                "https://cam.example.org/cgi-bin/snapshot.cgi", "https://cam.example.org/video.mjpg", "https://a:b@cam.example.org/",
                "https://cam.example.org:8443/", "javascript:alert(1)", "", None):
        assert CC.safe_link(bad) is None, bad
    links = CC.parse_osm(F.overpass())
    assert [x["name"] for x in links] == ["Jungfraujoch webcam"] and links[0]["kind"] == "link"


def test_cctv_area_dateline_clusters_and_public_fields(monkeypatch):
    cams = F.cctv_catalog("nz", NOW) + F.cctv_catalog("tfl", NOW)
    monkeypatch.setattr(CC, "all_cams", lambda: cams)
    assert CC.in_box(-36.8, 174.7, -50, 170, -30, -170)                     # kotak melintasi garis tanggal
    assert not CC.in_box(51.5, -0.1, -50, 170, -30, -170)
    nz = CC.area(-50, 170, -30, -170, limit=500)
    assert nz["cams"] and all(c["cc"] == "NZ" for c in nz["cams"]) and not nz["clusters"]
    assert all("img" not in c for c in nz["cams"])                           # URL gambar sumber tidak dikirim ke browser
    big = CC.area(-90, -180, 90, 180, limit=20)
    assert big["clusters"] and sum(c["n"] for c in big["clusters"]) + len(big["cams"]) == len(cams)
    ex = [dict(id="xx", lat=51.5, lon=-0.12, name="Katalog", kind="yt", src="yt")]
    assert any(c["id"] == "xx" for c in CC.area(51, -1, 52, 1, limit=500, extra=ex)["cams"])


def test_cctv_snapshot_only_images_from_the_official_host_and_cached(monkeypatch):
    cam = CC.cam("tfl", "s1", "Snap", 51.5, -0.1, img="https://s3-eu-west-1.amazonaws.com/jamcams.tfl.gov.uk/s1.jpg")
    monkeypatch.setattr(CC, "get", lambda i: cam if i == cam["id"] else None)
    monkeypatch.setattr(CC, "ensure", lambda srcs=None: {})
    CC._SNAP.clear()
    calls = []

    async def img(url):
        calls.append(url)
        return F.png(16, 9), "image/png"
    monkeypatch.setattr(CC, "_fetch_img", img)
    body, ct = run(CC.snapshot(cam["id"]))
    assert ct == "image/png" and body.startswith(b"\x89PNG")
    run(CC.snapshot(cam["id"]))
    assert calls == [cam["img"]]                                             # gambar dipakai bersama (cache singkat)

    async def html(url):
        return b"<html>login</html>", "text/html"
    CC._SNAP.clear()
    monkeypatch.setattr(CC, "_fetch_img", html)
    with pytest.raises(ValueError):
        run(CC.snapshot(cam["id"]))
    with pytest.raises(ValueError):
        run(CC.snapshot("cc:tfl:tidak-ada"))
    CC._SNAP.clear()


# ------------------------------------------------------------------------------------------------ live cam tempat bebas
def test_clean_place_and_find_rate_limit(monkeypatch):
    assert livecam.clean_place("  Bandung <script>  ") == "Bandung script"
    assert livecam.clean_place("ab") is None and livecam.clean_place(None) is None
    assert len(livecam.clean_place("x" * 200)) == 60
    seen = []

    async def search(q):
        seen.append(q)
        return []
    monkeypatch.setattr(livecam, "search", search)
    monkeypatch.setitem(livecam._FIND, "win", [])
    monkeypatch.setitem(livecam._FIND, "max", 2)
    d = run(livecam.find("Shibuya crossing"))
    assert d["id"] == "q:Shibuya crossing" and d["cands"] == [] and "search_query=Shibuya+crossing+live+cam" in d["search_url"]
    run(livecam.find("Times Square webcam"))
    assert seen == ["Shibuya crossing live cam", "Times Square webcam"]      # sudah ada 'webcam' -> tidak ditambah
    with pytest.raises(ValueError):
        run(livecam.find("Bandung"))                                         # batas pencarian bebas tercapai
    with pytest.raises(ValueError):
        run(livecam.find("a"))


# ------------------------------------------------------------------------------------------------ endpoint API
def test_world_source_endpoints_with_mock_world(client):
    hz = client.get("/api/geo/hazard").json()
    assert hz["eonet"] and hz["gdacs"] and hz["space"]["now"]["G"] == 2 and "have" not in hz
    assert "quakes" not in hz                                                # gempa USGS sudah di geo/overview (layer RISK), tidak diulang
    assert next(a for a in hz["gdacs"] if a["cat"] == "TC")["zone"]           # siklon -> zona hotspot terdekat
    net = client.get("/api/geo/net").json()
    assert [o["cc"] for o in net["outages"]] == ["IR", "SY", "PK"] and all(o["lat"] is not None for o in net["outages"])
    assert net["kev"]["items"] and "have" not in net
    adv = client.get("/api/geo/advisory").json()
    assert adv["ok"] and {x["country"] for x in adv["l4"]} == {"Afghanistan", "Burma (Myanmar)", "Iran"}
    fa = client.get("/api/geo/faa").json()
    assert {x["arpt"] for x in fa["items"]} == {"BOS", "JFK", "SFO", "ORD"} and all(x["lat"] is not None for x in fa["items"])
    assert client.get("/api/market/fng").json()["value"] == 72


def test_faa_unavailable_is_null_items_not_a_status_flag(client, monkeypatch):
    async def down():
        raise RuntimeError("FAA down")
    monkeypatch.setattr(FAA, "status", down)
    fa = client.get("/api/geo/faa", params={"_": "x"}).json()
    assert fa["items"] is None and "have" not in fa and "error" not in fa


def test_cctv_endpoints_summary_list_one_area_and_snapshot(client):
    s = client.get("/api/live/cctv").json()
    assert len(s["providers"]) == len(CC.SOURCES) and s["total"] > 400
    for p in s["providers"]:                                                  # privasi: tanpa status hidup/mati per sumber
        assert set(p) == {"id", "name", "cc", "country", "region", "n", "attrib", "page"}
    lst = client.get("/api/live/cctv/list", params={"src": "tfl", "limit": 5}).json()
    assert len(lst["cams"]) == 5 and lst["n"] > 5 and all("img" not in c for c in lst["cams"])
    q = client.get("/api/live/cctv/list", params={"q": "Main St", "limit": 40}).json()
    assert q["cams"] and all("main st" in c["name"].lower() for c in q["cams"])
    cid = lst["cams"][0]["id"]
    one = client.get("/api/live/cctv/one", params={"id": cid}).json()
    assert one["id"] == cid and one["snap"] is True and "img" not in one
    r = client.get("/api/camsnap", params={"id": cid})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content.startswith(b"\x89PNG")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/camsnap", params={"id": "cc:tfl:tidak-ada"}).status_code == 404
    assert client.get("/api/camsnap", params={"id": "../../etc/passwd"}).status_code == 404
    eu = client.get("/api/live/area", params={"s": 48, "w": -2, "n": 53, "e": 9, "limit": 600}).json()
    srcs = {c["src"] for c in eu["cams"]}
    assert {"tfl", "de", "yt"} <= srcs and eu["loading"] is False
    full = client.get("/api/live/area", params={"s": -11, "w": -180, "n": 90, "e": 180, "limit": 350}).json()
    assert full["box"][1] == -180 and full["box"][3] == 180                    # seluruh bujur (bukan kotak kosong)
    assert full["clusters"] and sum(c["n"] for c in full["clusters"]) + len(full["cams"]) > 500
    osm = client.get("/api/live/area", params={"s": 46.0, "w": 7.0, "n": 47.5, "e": 9.0, "osm": 1}).json()
    assert any(x["name"] == "Jungfraujoch webcam" for x in osm["links"])
    wide = client.get("/api/live/area", params={"s": 30, "w": -10, "n": 60, "e": 30, "osm": 1}).json()
    assert "links" not in wide                                                # area lebar: tanpa kueri Overpass


def test_live_cam_find_endpoint(client):
    d = client.get("/api/live/cam/find", params={"q": "Bandung"}).json()
    assert d["id"] == "q:Bandung" and isinstance(d["cands"], list)
    r = client.get("/api/live/cam/find", params={"q": "ab"})
    assert r.status_code == 422
