"""Uji perbaikan stabilitas sumber (#3) & riwayat retail saat start (#2) — tanpa jaringan.

  - status sumber: gangguan sesaat tidak masuk "Perlu perhatian"; 429 dihormati (bukan kegagalan)
  - snapshot: pembaruan yang gagal sesaat saat data masih segar tidak dihitung bermasalah
  - FRED: UA jujur pustaka HTTP + UA cadangan bila koneksi ditahan
  - ForexFactory: hasil gagal tidak menimpa kalender tersimpan; refresh paksa tidak menghantam sumber
  - ECB: satu permintaan untuk semua tenor
  - indeks CSI: riwayat dari Tencent / CSIndex bila Yahoo hanya 1 baris
  - retail: impor riwayat dari database terminal lain + riwayat trader kecil CFTC
"""
import asyncio
import pathlib
import sqlite3
import time

import httpx
import pytest

from terminal import health, store
from terminal import http as H
from terminal import snapshots as S


def run(c):
    return asyncio.run(c)


# ------------------------------------------------------------------------------------------------ status sumber
def test_transient_failures_recover_without_alarm():
    health.reset()
    for _ in range(5):
        health.host_fail("fred.example", httpx.ConnectTimeout("timed out"), "https://fred.example/x")
    h = next(x for x in health.snapshot()["hosts"] if x["host"] == "fred.example")
    assert h["level"] == "retry" and health.snapshot()["bad"] == 0          # baru sesaat: pulih otomatis
    health.host_ok("fred.example")
    assert health.snapshot()["hosts"][0]["level"] == "ok" and health._hosts["fred.example"]["streak_since"] == 0
    health.reset()


def test_persistent_failure_is_reported_after_grace():
    health.reset()
    health.host_fail("dead.example", RuntimeError("HTTP 500"))
    health.host_fail("dead.example", RuntimeError("HTTP 500"))
    health._hosts["dead.example"]["streak_since"] = time.time() - health.GRACE_SEC - 5
    assert health.snapshot()["bad"] == 1
    health.reset()


def test_429_is_throttled_not_failed(monkeypatch):
    health.reset()
    H._throttle.clear()
    calls = {"n": 0}

    class FC:
        async def request(self, method, url, **kw):
            calls["n"] += 1
            return httpx.Response(429, headers={"retry-after": "120"}, request=httpx.Request(method, url), text="slow down")
    monkeypatch.setattr(H, "client", lambda: FC())
    with pytest.raises(httpx.HTTPStatusError) as ei:
        run(H.fetch("https://limited.example/cal.json", retries=2))
    assert calls["n"] == 1                                                  # tidak diulang langsung
    assert ei.value.response.status_code == 429 and ei.value.response.headers["retry-after"] == "120"
    assert 100 < H.throttled("limited.example") <= 120
    with pytest.raises(H.HttpError):
        run(H.fetch("https://limited.example/cal.json"))                    # masa tahan: tanpa permintaan
    assert calls["n"] == 1
    snap = health.snapshot()
    h = next(x for x in snap["hosts"] if x["host"] == "limited.example")
    assert snap["bad"] == 0 and h["level"] == "ok" and h["throttled_now"]
    H._throttle.clear()
    health.reset()


def test_retry_after_parsing_bounds():
    mk = lambda v: httpx.Response(429, headers={"retry-after": v} if v is not None else {})
    assert H._retry_after_sec(mk("42")) == 42
    assert H._retry_after_sec(mk(None)) == H.THROTTLE_DEFAULT
    assert H._retry_after_sec(mk("1")) == H.THROTTLE_MIN
    assert H._retry_after_sec(mk("999999")) == H.THROTTLE_MAX


def test_force_floor_protects_rate_limited_source():
    H.clear_cache()
    calls = []

    @H.cached(900, force_floor=900)
    async def src():
        calls.append(1)
        return len(calls)

    @H.cached(900)
    async def normal():
        calls.append(2)
        return len(calls)

    async def go():
        await src()
        await normal()
        for k in list(H._cache):                                           # umur 60 dtk: > FORCE_MAX_AGE (30)
            ts, v = H._cache[k]
            H._cache[k] = (ts - 60, v)
        with H.force_refresh():
            await src()
            await normal()
    run(go())
    assert calls.count(1) == 1 and calls.count(2) == 2                      # sumber terbatas tidak diambil ulang
    H.clear_cache()


# ------------------------------------------------------------------------------------------------ snapshot
def test_snapshot_problem_only_when_data_missing_or_stale():
    j = S.Job("k", "p", {}, True, 1, "G", 100)
    assert not S.problem(j, None)                                           # belum gagal: hanya menunggu
    j.fails = 1
    assert S.problem(j, None)                                               # gagal & tanpa data
    fresh = S.Snap(b"{}", time.time() - 50, "h", 1)
    assert not S.problem(j, fresh)                                          # data masih segar: bukan masalah
    j.fails = 3
    assert not S.problem(j, fresh)
    old = S.Snap(b"{}", time.time() - 1000, "h", 1)
    assert S.problem(j, old)                                                # basi (> 3x TTL) & gagal berulang


# ------------------------------------------------------------------------------------------------ FRED
def test_fred_uses_honest_library_ua_and_fallback(monkeypatch):
    from terminal.providers import fred
    seen = []

    async def fake_fetch(url, params=None, headers=None, **kw):
        seen.append(headers["User-Agent"])
        if headers["User-Agent"] == fred.UAS[0]:
            raise httpx.ReadTimeout("timed out")                          # UA ditahan Akamai
        return httpx.Response(200, text="observation_date,DGS10\n2026-11-27,4.1\n", request=httpx.Request("GET", url))
    monkeypatch.setattr(fred, "fetch", fake_fetch)
    monkeypatch.setitem(fred._ua, "i", 0)
    r = run(fred._get({"id": "DGS10"}))
    assert r.status_code == 200 and seen[:2] == [fred.UAS[0], fred.UAS[1]] and fred._ua["i"] == 1
    seen.clear()
    run(fred._get({"id": "DGS10"}))
    assert seen == [fred.UAS[1]]                                            # UA yang berhasil dipakai lebih dulu
    assert fred.UAS[0].startswith("python-httpx/")

    async def gone(url, params=None, headers=None, **kw):
        raise H.HttpError(404, url)
    monkeypatch.setattr(fred, "fetch", gone)
    with pytest.raises(H.HttpError):
        run(fred._get({"id": "NOPE"}))                                      # 404: UA lain tidak dicoba


# ------------------------------------------------------------------------------------------------ ForexFactory
def test_ff_calendar_failure_keeps_stored_calendar(monkeypatch):
    from terminal.providers import calendar
    H.clear_cache()

    async def ok(url, **kw):
        return [dict(country="USD", date="2026-12-02T08:30:00-05:00", title="CPI m/m", impact="High", forecast="0.3%", previous="0.2%")]

    async def limited(url, **kw):
        req = httpx.Request("GET", url)
        raise httpx.HTTPStatusError("429", request=req, response=httpx.Response(429, request=req))
    monkeypatch.setattr(calendar, "get_json", ok)
    first = run(calendar.ff_calendar())
    assert len(first) == 1
    monkeypatch.setattr(calendar, "get_json", limited)
    with pytest.raises(httpx.HTTPStatusError):
        run(calendar.ff_calendar.__wrapped__())                             # gagal -> error, BUKAN daftar kosong
    for k in list(H._cache):
        ts, v = H._cache[k]
        H._cache[k] = (ts - 2000, v)
    assert run(calendar.ff_calendar()) == first                             # data tersimpan tetap dipakai
    H.clear_cache()


# ------------------------------------------------------------------------------------------------ ECB
def test_ecb_multi_series_csv():
    from terminal.providers import yields
    txt = ("KEY,FREQ,REF_AREA,CURRENCY,PROVIDER_FM,INSTRUMENT_FM,PROVIDER_FM_ID,DATA_TYPE_FM,TIME_PERIOD,OBS_VALUE\n"
           "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,B,U2,EUR,4F,G_N_A,SV_C_YM,SR_10Y,2026-11-27,3.305\n"
           "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,B,U2,EUR,4F,G_N_A,SV_C_YM,SR_10Y,2026-11-26,3.31\n"
           "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y,B,U2,EUR,4F,G_N_A,SV_C_YM,SR_2Y,2026-11-27,3.0157\n"
           "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y,B,U2,EUR,4F,G_N_A,SV_C_YM,SR_2Y,2026-11-27,\n")
    out = yields.parse_ecb_multi(txt)
    assert set(out) == {"10Y", "2Y"} and out["10Y"] == [("2026-11-26", 3.31), ("2026-11-27", 3.305)] and out["2Y"] == [("2026-11-27", 3.0157)]


# ------------------------------------------------------------------------------------------------ indeks CSI
def test_cn_index_parsers():
    from terminal.providers import yahoo
    tj = {"code": 0, "data": {"sh000300": {"day": [["2026-11-27", "3909.080", "4063.060", "4067.010", "3883.800", "256763815.000"],
                                                   ["2026-11-30", "4051.880", "4114.320", "4119.380", "4026.770", "273424267.000"]]}}}
    df = yahoo.cn_tencent_rows(tj, "000300", "day")
    assert list(df["Close"]) == [4063.06, 4114.32] and df["High"].iloc[0] == 4067.01 and df["Low"].iloc[0] == 3883.8 and df["Open"].iloc[1] == 4051.88
    assert str(df.index.tz) == "Asia/Shanghai"
    cj = {"code": "200", "data": [{"tradeDate": "20251101", "open": 4636.73, "high": 4653.4, "low": 4595.73, "close": 4653.4, "tradingVol": 2.4e10},
                                  {"tradeDate": "20251103", "open": 4636.73, "high": 4653.4, "low": 4595.73, "close": 4653.4, "tradingVol": 2.4e10},
                                  {"tradeDate": "20251104", "open": 4649.35, "high": 4660.0, "low": 4600.0, "close": 4618.7, "tradingVol": 2.1e10}]}
    dc = yahoo.cn_csindex_rows(cj)
    assert [d.strftime("%Y-%m-%d") for d in dc.index] == ["2025-11-03", "2025-11-04"]   # label Sabtu dibuang
    one = yahoo.pd.DataFrame({"Close": [1.0]})
    assert yahoo._cn_needs("000300.SS", one, "3y", "1d") and not yahoo._cn_needs("^GSPC", one, "3y", "1d")
    assert not yahoo._cn_needs("000300.SS", one, "1d", "5m")                # intraday tetap dari Yahoo


# ------------------------------------------------------------------------------------------------ retail
def _mkdb(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.execute("CREATE TABLE retail_snap(ts INTEGER, symbol TEXT, long_pct REAL, short_pct REAL, long_vol REAL, short_vol REAL, long_pos INTEGER, short_pos INTEGER, avg_long REAL, avg_short REAL)")
    con.executemany("INSERT INTO retail_snap VALUES(?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()


def test_retail_history_imported_from_previous_install(tmp_path, monkeypatch):
    from terminal.providers import myfxbook
    now = int(time.time())
    old_rows = [(now - 86400 * 3 + i * 1200, "XAUUSD", 40.0 + i, 60.0 - i, 100.0, 120.0, 10, 12, 2400.0, 2410.0) for i in range(30)]
    old_rows.append((now - 86400 * 400, "XAUUSD", 50, 50, 1, 1, 1, 1, 1, 1))                 # di luar masa simpan: dilewati
    downloads = tmp_path / "home" / "Downloads"
    _mkdb(downloads / "Terminal (2)" / "terminal-app" / "data" / "terminal.db", old_rows)
    new_root = downloads / "Terminal (3)" / "Terminal" / "terminal-app"
    (new_root / "data").mkdir(parents=True)
    me = new_root / "data" / "terminal.db"
    found = myfxbook.candidate_dbs(root=new_root, me=me, home=tmp_path / "home", extra="")
    assert [f.parent.parent.parent.name for f in found] == ["Terminal (2)"]                 # DB sendiri tidak ikut
    store.execute("DELETE FROM retail_snap")
    store.execute("DELETE FROM kv WHERE k='retail_import_seen'")
    store.execute("INSERT INTO retail_snap VALUES(?,?,?,?,?,?,?,?,?,?)", old_rows[0])          # sudah ada: tidak digandakan
    n = myfxbook.import_previous(paths=found)
    assert n == 29
    assert len(myfxbook.history("XAUUSD", 7)) == 30
    assert myfxbook.import_previous(paths=found) == 0                                          # berkas tidak berubah: dilewati
    assert myfxbook.status()["imported"]["rows"] >= 29
    store.execute("DELETE FROM retail_snap")


def test_cftc_small_traders_orientation():
    from terminal.providers import cftc
    raw = [{"report_date_as_yyyy_mm_dd": "2026-11-24T00:00:00.000", "nonrept_positions_long_all": "30", "nonrept_positions_short_all": "70", "open_interest_all": "500"},
           {"report_date_as_yyyy_mm_dd": "2026-11-17T00:00:00.000", "nonrept_positions_long_all": "60", "nonrept_positions_short_all": "40", "open_interest_all": "500"},
           {"report_date_as_yyyy_mm_dd": "2026-11-10T00:00:00.000", "nonrept_positions_long_all": None, "nonrept_positions_short_all": "40"}]
    up = cftc.small_rows(raw, 1)
    assert [r["date"] for r in up] == ["2026-11-17", "2026-11-24"] and up[-1]["long_pct"] == 30.0 and up[-1]["net"] == -40
    inv = cftc.small_rows(raw, -1)                                                             # JPY futures -> USDJPY
    assert inv[-1]["long_pct"] == 70.0 and inv[-1]["net"] == 40
    assert cftc.RETAIL_COT["USDJPY"][2] == -1 and "EURJPY" not in cftc.RETAIL_COT
