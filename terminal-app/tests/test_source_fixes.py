"""Perbaikan sumber data (tanpa jaringan): semua data snapshot bisa dimuat walau sebagian sumber gagal / diblokir jaringan.

  - geo/cyber    : satu dari empat permintaan ransomware.live gagal TIDAK lagi menggagalkan seluruh layer; layer hanya gagal bila
                   tidak ada data siber sama sekali (korban, pers, maupun berita), sebabnya tetap terlihat admin (src_error).
  - etf/holdings : hasil kosong sesaat dari Yahoo tidak lagi di-cache 1 jam sebagai "berhasil" (KXI kosong 4x berturut-turut).
  - live/cam     : titik tanpa siaran live (Fujairah) memakai siaran titik katalog terdekat, berlabel tempat & jaraknya.
  - Binance      : host cadangan (api.binance.com, diblokir DNS penyedia internet) yang gagal ditandai "ditutup cadangan"
                   begitu host setara (data-api.binance.vision) berhasil -> tidak tampil di "Perlu perhatian".
  - DoH          : bila nama resolver DoH sendiri diblokir, resolver lewat alamat IP literal dicoba.
  - Pizza Index  : tanpa angka keramaian live, panel memakai DOUGHCON resmi PizzINT + keramaian NORMAL jam ini per gerai.
"""
import asyncio
import json
import time
import types
from datetime import datetime, timezone

import httpx
import pytest

import fixtures_sources as F
from terminal import health, http as H
from terminal.providers import cyber, livecam, livecat, pizza as PZ, yahoo


def run(c):
    return asyncio.run(c)


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc).timestamp()


# ------------------------------------------------------------------------------------------------ geo/cyber
def _victims(now):
    iso = datetime.fromtimestamp(now - 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return [dict(victim="acme.de", group="qilin", country="DE", discovered=iso, description="Manufacturing · x",
                 url="https://www.ransomware.live/id/abc")]


def test_cyber_layer_survives_partial_source_failure(monkeypatch):
    now = time.time()

    async def fake(url, **kw):
        if "/victims/" in url:                                   # berkas bulanan besar: timeout / host dijeda
            raise H.HttpError(503, url + " (host tidak menjawab, dijeda 600 dtk)")
        if "recentcyberattacks" in url:
            return [dict(title="Hospital hit by cyberattack", victim="Mock Hospital", domain="mock.fr", country="FR",
                         date=datetime.fromtimestamp(now - 7200, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), url="https://news.example/a")]
        return _victims(now)
    monkeypatch.setattr(cyber, "get_json", fake)
    monkeypatch.setattr(cyber, "cyber_news", lambda *a, **k: [])
    H.clear_cache()
    d = run(cyber.layer())
    assert d["error"] is None and len(d["victims"]) == 1 and len(d["press"]) == 1        # layer tetap terisi
    assert d["src_error"].startswith("HttpError: HTTP 503") and "dijeda" in d["src_error"]  # sebab tetap terlihat admin


def test_cyber_layer_fails_only_without_any_cyber_data(monkeypatch):
    async def down(url, **kw):
        raise H.HttpError(503, url + " (host tidak menjawab, dijeda 600 dtk)")
    monkeypatch.setattr(cyber, "get_json", down)
    monkeypatch.setattr(cyber, "cyber_news", lambda *a, **k: [])
    H.clear_cache()
    d = run(cyber.layer())
    assert d["error"] and d["error"].startswith("HttpError") and d["src_error"] is None
    news = [dict(id="n1", title="Ransomware attack hits port", source="Reuters", link="https://x", ts=time.time(), prio=None,
                 place=None, lat=None, lon=None)]
    monkeypatch.setattr(cyber, "cyber_news", lambda *a, **k: news)
    H.clear_cache()
    d = run(cyber.layer())
    assert d["error"] is None and d["news"] == news and "HttpError" in d["src_error"]   # berita siber saja = layer tetap ada


def test_cyber_snapshot_accepts_any_cyber_data():
    from terminal import snapshots as S
    import terminal.api  # noqa: F401  (mendaftarkan endpoint)
    ep = S.ENDPOINTS["geo/cyber"]
    assert not ep.valid(dict(victims=[], press=[], news=[]))
    assert ep.valid(dict(victims=[1], press=[], news=[])) and ep.valid(dict(victims=[], press=[1], news=[]))
    assert ep.valid(dict(victims=[], press=[], news=[1]))


def test_cyber_partial_error_is_hidden_from_user_role():
    from terminal import privacy
    d = privacy.scrub(dict(victims=[1], error=None, src_error="HttpError: HTTP 503 untuk https://api.ransomware.live/v2/x"))
    assert d["src_error"] == privacy.SHORT and d["victims"] == [1]


# ------------------------------------------------------------------------------------------------ etf/holdings
class _Top:
    def __init__(self, rows):
        self.rows = rows
        self.empty = not rows

    def iterrows(self):
        for sym, name, pct in self.rows:
            yield sym, {"Name": name, "Holding Percent": pct}


def test_etf_holdings_empty_answer_is_an_error_not_cached(monkeypatch):
    calls = []

    def ticker(etf):
        calls.append(etf)
        top = None if len(calls) == 1 else _Top([("WMT", "Walmart Inc", 0.0772), ("COST", "Costco", 0.0638)])
        return type("T", (), {"funds_data": type("F", (), {"top_holdings": top})()})()
    monkeypatch.setattr(yahoo.yf, "Ticker", ticker)
    rows = yahoo._holdings_sync("KXI", pause=0)                       # kosong sesaat -> dicoba ulang sekali
    assert [r["symbol"] for r in rows] == ["WMT", "COST"] and rows[0]["weight"] == pytest.approx(7.72) and len(calls) == 2
    calls.clear()
    monkeypatch.setattr(yahoo.yf, "Ticker", lambda etf: calls.append(etf) or type("T", (), {"funds_data": type("F", (), {"top_holdings": None})()})())
    with pytest.raises(RuntimeError, match="KXI"):
        yahoo._holdings_sync("KXI", pause=0)
    assert len(calls) == 2


def test_etf_holdings_endpoint_reports_error_instead_of_caching_empty(client, monkeypatch):
    def fail(etf, *a, **k):
        raise RuntimeError(f"Yahoo tidak mengirim holdings {etf}")
    monkeypatch.setattr(yahoo, "_holdings_sync", fail)
    H.clear_cache()
    d = client.get("/api/etf/holdings", params={"etf": "TESTX"}).json()          # ETF di luar rencana muat (tanpa snapshot awal)
    assert d.get("rows") in ([], None)
    # bila Yahoo pulih, permintaan berikutnya langsung berisi (hasil kosong tidak ditahan cache)
    monkeypatch.setattr(yahoo, "_holdings_sync", lambda etf, *a, **k: [dict(symbol="WMT", name="Walmart", weight=7.7)])
    d = client.get("/api/etf/holdings", params={"etf": "TESTX"}).json()
    assert [r["symbol"] for r in d["rows"]] == ["WMT"]


# ------------------------------------------------------------------------------------------------ live/cam (Fujairah)
def test_cam_without_own_live_stream_uses_nearest_catalog_spot(monkeypatch):
    res = {"Dubai Marina live cam": [dict(video="dubaiMarin1", title="Dubai Marina live cam 4K", channel="Cam Co", viewers=120, live=True)]}
    asked = []

    async def search(q):
        asked.append(q)
        return res.get(q, [])
    monkeypatch.setattr(livecam, "search", search)
    monkeypatch.setattr(livecam, "watch", lambda vid: asyncio.sleep(0, dict(state="none")))
    monkeypatch.setattr(livecam, "windy_key", lambda: "")
    H.clear_cache()
    livecam._dead.clear()
    st = run(livecam.resolve.__wrapped__("ae-fujairah"))
    assert st["cands"] and st["cands"][0]["vid"] == "dubaiMarin1" and st["cands"][0]["src"] == "sekitar"
    assert st["cands"][0]["near"] == "ae-dubai-marina" and 100 <= st["cands"][0]["km"] <= 130
    assert st["cands"][0]["title"].startswith("[Dubai Marina ±") and "km]" in st["cands"][0]["title"]
    assert asked[0] == "Fujairah live cam" and len(asked) <= 1 + livecam.NEAR_SEARCH
    assert "ae-fujairah" in livecam.dead_spots()                   # hotspot otomatis tetap melewati titik tanpa siaran sendiri
    s, d = livecat.SPOT["ae-fujairah"], livecat.SPOT["ae-dubai-marina"]
    assert livecam._km(s, d) == pytest.approx(120, abs=10)


def test_cam_nearby_fallback_respects_radius(monkeypatch):
    async def search(q):
        return []
    monkeypatch.setattr(livecam, "search", search)
    monkeypatch.setattr(livecam, "watch", lambda vid: asyncio.sleep(0, dict(state="none")))
    monkeypatch.setattr(livecam, "windy_key", lambda: "")
    H.clear_cache()
    st = run(livecam.resolve.__wrapped__("ae-fujairah"))
    assert st["cands"] == [] and st["error"] is None


# ------------------------------------------------------------------------------------------------ Binance / host setara
def test_fallback_host_failure_is_covered_when_equivalent_host_works():
    health.reset()
    health.host_fail("api.binance.com", httpx.ConnectError("[Errno 11001] getaddrinfo failed"), "https://api.binance.com/api/v3/klines")
    health.host_fail("api.binance.com", httpx.ConnectError("[Errno 11001] getaddrinfo failed"), "https://api.binance.com/api/v3/klines")
    health._hosts["api.binance.com"]["streak_since"] -= health.GRACE_SEC + 1
    assert health.snapshot()["bad"] == 1
    H.cover_others(["https://data-api.binance.vision", "https://api.binance.com"], "https://data-api.binance.vision")
    snap = health.snapshot()
    h = next(x for x in snap["hosts"] if x["host"] == "api.binance.com")
    assert snap["bad"] == 0 and h["level"] == "covered" and h["covered_by"] == "data-api.binance.vision"
    health.reset()


def test_chart_and_heatmap_rest_mark_backup_host_covered(monkeypatch):
    from terminal.charts import net
    from terminal.heatmap import binance as HB
    seen = []

    async def fetch(url, **kw):
        seen.append(url)
        if url.startswith("https://api.binance.com"):
            raise httpx.ConnectError("getaddrinfo failed")
        return httpx.Response(200, json=[[1, "1", "2", "0.5", "1.5", "10", 2, "15", 3, "4", "5", "0"]], request=httpx.Request("GET", url))
    monkeypatch.setattr(H, "fetch", fetch)
    health.reset()
    health.host_fail("api.binance.com", httpx.ConnectError("getaddrinfo failed"))
    monkeypatch.setitem(net._order, "binance", ["https://data-api.binance.vision", "https://api.binance.com"])
    run(net.binance("/api/v3/klines", {"symbol": "BTCUSDT"}))
    assert health._hosts["api.binance.com"]["covered_by"] == "data-api.binance.vision"
    health.host_fail("api.binance.com", httpx.ConnectError("getaddrinfo failed"))
    monkeypatch.setattr(HB, "_order", ["https://api.binance.com", "https://data-api.binance.vision"])
    run(HB.get("/api/v3/klines", {"symbol": "BTCUSDT"}))
    assert HB._order[0] == "https://data-api.binance.vision" and health._hosts["api.binance.com"]["covered_by"] == "data-api.binance.vision"
    health.reset()


# ------------------------------------------------------------------------------------------------ DoH lewat IP literal
def test_doh_falls_back_to_ip_literal_resolvers(monkeypatch):
    tried = []

    class C:
        async def get(self, base, **kw):
            tried.append(base)
            if "1.1.1.1" not in base:
                raise httpx.ConnectError("getaddrinfo failed")     # nama resolver ikut diblokir DNS penyedia internet
            return httpx.Response(200, json={"Answer": [{"type": 1, "data": "203.0.113.7"}]}, request=httpx.Request("GET", base))
    monkeypatch.setattr(H, "client", lambda: C())
    H._doh_ip.clear()
    assert run(H._doh_resolve("api.ransomware.live")) == ["203.0.113.7"]
    assert tried[:2] == ["https://cloudflare-dns.com/dns-query", "https://dns.google/resolve"] and "https://1.1.1.1/dns-query" in tried
    H._doh_ip.clear()


# ------------------------------------------------------------------------------------------------ Pizza Index tanpa angka live
NOW = utc(2026, 12, 10, 17, 30)          # Kamis 12:30 ET


def test_pizza_week_curve_uses_sunday_first_days_and_after_midnight_hours():
    base = {"4": [dict(hour=12, popularity=40), dict(hour=23, popularity=55), dict(hour=1, popularity=33)],   # 4 = Kamis
            "0": [dict(hour=11, popularity=20)], "x": [dict(hour=1, popularity=9)], "5": "rusak"}
    w = PZ.week_curve(base)
    assert w[4 * 24 + 12] == 40 and w[4 * 24 + 23] == 55
    assert w[5 * 24 + 1] == 33                    # jam 01 di daftar Kamis = Jumat dini hari
    assert w[0 * 24 + 11] == 20 and sum(v is not None for v in w) == 4
    assert PZ.usual_at(w, NOW) == 40              # Kamis 12:30 ET
    assert PZ.usual_at(w, utc(2026, 12, 11, 6, 10)) == 33        # Jumat 01:10 ET
    assert PZ.week_curve({}) is None and PZ.week_curve(None) is None and PZ.usual_at(None, NOW) is None


def test_pizza_source_level_is_parsed_from_real_shape():
    j = F.pizza_nolive(NOW)
    j["defcon_details"].update(reason="compute_doughcon_v9: quiet", at_time="2026-12-10T17:00:00.000Z", places_above_150=0)
    src = PZ.parse_src(j)
    assert src["doughcon"] == 5 and src["reason"] == "quiet" and src["total"] == 6 and src["at"] == utc(2026, 12, 10, 17)
    assert PZ.parse_src(dict(defcon_level=9)) is None or PZ.parse_src(dict(defcon_level=9))["doughcon"] is None
    assert PZ.parse_src("x") is None


def test_pizza_index_without_live_values_shows_doughcon_and_normal_busyness(monkeypatch):
    async def nolive(url, *a, **k):
        return F.pizza_nolive(NOW)
    mem = {}
    monkeypatch.setattr(PZ, "get_json", nolive)
    monkeypatch.setattr(PZ, "time", types.SimpleNamespace(time=lambda: NOW))      # jam modul pizza = NOW (data fixture segar)
    monkeypatch.setattr(PZ.store, "kv_get", lambda k, d=None: mem.get(k, d))
    monkeypatch.setattr(PZ.store, "kv_set", mem.__setitem__)
    H.clear_cache()
    d = run(PZ.index(NOW))
    assert d["ok"] and d["index"] is None and d["level"] == "TIDAK ADA DATA" and d["why"] == "nolive"
    assert d["doughcon"] == 5 and d["open_now"] == 6 and d["src"]["reason"] == "quiet"
    # fixture: jam >= 11 -> 30 + (jam*7 + i) % 40; Kamis 12 ET -> (84 + i) % 40 = 4+i -> 35..40
    assert sorted(v["usual"] for v in d["venues"]) == [35, 36, 37, 38, 39, 40] and d["usual_now"] in (37, 38)
    assert all("week" not in v for v in d["venues"])                 # kurva mingguan tidak ikut dikirim ke browser
    json.dumps(d)


def test_pizza_endpoint_payload_has_doughcon(client, monkeypatch):
    async def nolive(url, *a, **k):
        return F.pizza_nolive()
    monkeypatch.setattr(PZ, "get_json", nolive)
    H.clear_cache()
    d = client.get("/api/geo/pizza").json()
    assert d["ok"] and d["doughcon"] == 5 and d["open_now"] == 6 and all("usual" in v and "week" not in v for v in d["venues"])
