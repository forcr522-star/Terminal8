"""Menu SIGNAL - tab order bawah & kecepatan:
  * order bot berpindah tab dengan benar: LIMIT (menunggu entry) -> TERBUKA (terisi) -> TERTUTUP (TP/SL/batal)
  * limit yang entry-nya tersentuh di bar BERJALAN langsung tampil di TERBUKA (sementara; jurnal final saat bar tutup)
  * order strategi lain (ONE <-> 10 METODE) tetap tampil di tab yang sama setelah strategi diganti (mesin warisan; produk kini
    hanya KOMBINASI, order lama kedua mesin tetap dipantau sampai selesai)
  * board dilayani dari data tersimpan (tidak menunggu unduhan Yahoo yang lambat)."""
import asyncio
import datetime as dt
import time
import types

import numpy as np
import pandas as pd
import pytest

from terminal import store
from terminal.providers import yahoo
from terminal.signals import board, control, journal, runner
from terminal.signals.config import TP_WEIGHTS
from terminal.signals.one import board as one_board, journal as OJ, service as OS

FLAT = [(100.0, 100.2, 99.8, 100.0)] * 100
PLAN = dict(d=1, entry=99.5, sl=99.0, tp=[100.5, 101.0, 102.0], w=list(TP_WEIGHTS), expiry=30, max_hold=200, cost=0.0)


@pytest.fixture(autouse=True)
def _legacy(monkeypatch):
    import mockworld
    mockworld.legacy_engines(monkeypatch)        # order lama 10 METODE / ONE tetap dilacak & tampil di board KOMBINASI
    yield
    store.execute("DELETE FROM kv WHERE k LIKE 'sig_%'")
    control.reload()


def frame(path, end=None):
    idx = pd.date_range("2024-03-04", periods=len(path), freq="60min") if end is None else pd.date_range(end=end, periods=len(path), freq="60min")
    o, h, l, c = map(np.array, zip(*path))
    return pd.DataFrame({"o": o, "h": h, "l": l, "c": c, "v": np.full(len(o), 500.0)}, index=idx)


@pytest.fixture()
def world(monkeypatch):
    cur = {}

    async def live(y, period, interval):
        return cur["df"]

    async def quotes(syms):
        return {}

    async def ohlcv(y, period, interval):
        return cur["df"]
    monkeypatch.setattr(board.yahoo, "live_ohlcv", live)
    monkeypatch.setattr(board.yahoo, "quotes", quotes)
    monkeypatch.setattr(runner.yahoo, "ohlcv", ohlcv)
    store.execute("DELETE FROM signal_log")
    store.execute("DELETE FROM one_log")
    runner.reset()
    OS.LIVE.clear()
    control.update(pairs=["EURUSD", "GBPUSD"], mode="intraday", be=True, on=True, strategy="multi")
    yield cur
    control.update(strategy="multi")


def tabs(b):
    return {k: [(o["id"], o["status"], o["kind"]) for o in b["orders"][k]] for k in ("limit", "open", "closed")}


def test_order_moves_limit_then_open_then_closed(world):
    df0 = frame(FLAT)
    sid = journal.create("EURUSD", "intraday", True, "BUY", str(df0.index[-1]), PLAN)

    def step(path):
        df = frame(path)
        world["df"] = df
        runner._track_rows(journal.active_all(), df, True, df)
        return asyncio.run(board.build("EURUSD"))
    p = FLAT + [(100.0, 100.2, 99.7, 100.0)] * 5
    b = step(p)
    assert tabs(b) == {"limit": [(sid, "PENDING", "BUY LIMIT")], "open": [], "closed": []}
    assert b["pairs"][0]["limit"] == 1 and b["chart"]["order"]["status"] == "PENDING"
    p += [(100.0, 100.0, 99.4, 99.8)]                                     # entry 99,5 tersentuh
    b = step(p)
    assert tabs(b) == {"limit": [], "open": [(sid, "OPEN", "BUY")], "closed": []} and b["pairs"][0]["open"] == 1
    p += [(99.8, 100.6, 99.7, 100.4)]                                     # TP1
    b = step(p)
    assert b["orders"]["open"][0]["hits"] == 1
    p += [(100.4, 102.2, 100.3, 102.0)]                                   # TP2 + TP MAX
    b = step(p)
    t = tabs(b)
    assert t["limit"] == [] and t["open"] == [] and t["closed"] == [(sid, "TPMAX", "BUY")]
    assert b["orders"]["closed"][0]["status_txt"] == "TP MAX tercapai" and b["orders"]["stats"]["n"] == 1


def test_stop_loss_goes_to_closed_with_minus_one_r(world):
    sid = journal.create("EURUSD", "intraday", True, "BUY", str(frame(FLAT).index[-1]), PLAN)
    p = FLAT + [(100.0, 100.0, 99.4, 99.6), (99.6, 99.7, 98.9, 99.0)]
    df = frame(p)
    world["df"] = df
    runner._track_rows(journal.active_all(), df, True, df)
    b = asyncio.run(board.build("EURUSD"))
    assert tabs(b)["closed"] == [(sid, "SL", "BUY")] and b["orders"]["closed"][0]["r"] == pytest.approx(-1.0)


def test_fill_in_running_bar_shows_in_open_tab_for_every_selected_pair(world):
    now = pd.Timestamp(dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)).floor("60min")
    df = frame(FLAT + [(100.0, 100.1, 99.4, 99.6)], end=now)           # bar terakhir masih berjalan dan menyentuh entry
    world["df"] = df
    sid = journal.create("EURUSD", "intraday", True, "BUY", str(df.index[-3]), PLAN)
    asyncio.run(runner.track_once())
    assert journal.get(sid)["status"] == "PENDING"                      # jurnal: final hanya pada bar tutup (tanpa repaint)
    for sel in ("EURUSD", "GBPUSD"):
        b = asyncio.run(board.build(sel))
        assert tabs(b)["limit"] == [] and tabs(b)["open"] == [(sid, "OPEN", "BUY")], sel
        o = b["orders"]["open"][0]
        assert o["db_status"] == "PENDING" and "bar berjalan" in o["prov"]
    b = asyncio.run(board.build("EURUSD"))
    assert b["chart"]["order"]["status"] == "OPEN"                       # chart & tabel konsisten


def _one_row(sym="GBPUSD", side="BUY"):
    plan = dict(E1=1.2500, E2=1.2480, SL=1.2450, TP1=1.2560, TP2=1.2620, digits=5, tf="H1", tf_minutes=60, created_ts=time.time(), expiry_bars=36)
    rid = OJ.create(f"k-{sym}-{side}", sym, "intraday", "A", side, "2024-03-04 00:00:00", plan)
    return rid


def test_switching_strategy_keeps_other_strategy_orders_visible(world):
    df = frame(FLAT + [(100.0, 100.2, 99.7, 100.0)])
    world["df"] = df
    sid = journal.create("EURUSD", "intraday", True, "BUY", str(df.index[-2]), PLAN)
    rid = _one_row()
    b = asyncio.run(board.build("EURUSD"))                               # 10 METODE aktif
    lim = {(o["strategy"], o["id"]) for o in b["orders"]["limit"]}
    assert ("multi", sid) in lim and ("one", rid) in lim
    one = next(o for o in b["orders"]["limit"] if o["strategy"] == "one")
    assert one["strategy_label"] == "ONE" and one["entry"] == pytest.approx(1.25) and len(one["tp"]) == 3
    assert next(p for p in b["pairs"] if p["sym"] == "GBPUSD")["limit"] == 1
    control.update(strategy="one")
    b = asyncio.run(board.build("EURUSD"))                               # STRATEGI ONE aktif
    lim = {(o.get("strategy"), o["id"]) for o in b["orders"]["limit"]}
    assert b["strategy"] == "one" and ("multi", sid) in lim and ("one", rid) in lim
    m = next(o for o in b["orders"]["limit"] if o.get("strategy") == "multi")
    assert m["type"] == "10M" and m["E1"] == pytest.approx(99.5) and m["TP1"] == pytest.approx(100.5)


def test_one_provisional_running_bar_rules():
    run = pd.DataFrame({"h": [1.2530], "l": [1.2495]})
    s = types.SimpleNamespace(d=1, status="PENDING", E1n=1.2500, TP1n=1.2560, TP2n=1.2620, sl_now_n=1.2450, tp1_done=False)
    assert OS.provisional(s, run) == "OPEN"
    assert OS.provisional(s, pd.DataFrame({"h": [1.2570], "l": [1.2495]})) is None       # E1 + TP1 di bar sama: tunggu bar tutup (C2)
    assert OS.provisional(s, run.iloc[:0]) is None
    s.status = "OPEN"
    assert OS.provisional(s, pd.DataFrame({"h": [1.2510], "l": [1.2440]})) == "SL"
    s.tp1_done = True
    assert OS.provisional(s, pd.DataFrame({"h": [1.2510], "l": [1.2440]})) == "BE"
    assert OS.provisional(s, pd.DataFrame({"h": [1.2625], "l": [1.2500]})) == "TP2"
    sell = types.SimpleNamespace(d=-1, status="PENDING", E1n=-1.2500, TP1n=-1.2440, TP2n=-1.2380, sl_now_n=-1.2550, tp1_done=False)
    assert OS.provisional(sell, pd.DataFrame({"h": [1.2505], "l": [1.2470]})) == "OPEN"   # SELL: high menyentuh E1


def test_one_board_moves_touched_limit_to_open(world):
    rid = _one_row()
    key = OJ.recent(1)[0]["key"]
    OS.LIVE[key] = dict(status="PENDING", price=1.2499, prov="OPEN")
    world["df"] = frame(FLAT)
    control.update(strategy="one")
    b = asyncio.run(one_board.build("GBPUSD"))
    o = next(o for o in b["orders"]["open"] if o["id"] == rid)
    assert o["status"] == "OPEN" and o["kind"] == "BUY" and "E1 tersentuh" in o["prov"] and not [x for x in b["orders"]["limit"] if x["id"] == rid]


# ------------------------------------------------------------------------------------------------ kecepatan
def test_board_served_from_stored_chart_without_waiting_for_slow_source(monkeypatch):
    """Chart tersimpan (berapa pun umurnya) langsung dipakai; unduhan baru berjalan di latar."""
    from terminal import http as H
    store.execute("DELETE FROM signal_log")
    control.update(pairs=["EURUSD"], mode="intraday", be=True, on=True, strategy="multi")
    df = frame(FLAT)
    calls = {"n": 0}

    def slow(symbol, period, interval):
        calls["n"] += 1
        time.sleep(2.5)
        return df
    monkeypatch.setattr(yahoo, "_ohlcv_sync", slow)
    monkeypatch.setattr(yahoo, "_quotes_sync", lambda syms: {s: dict(price=1.1, pct=0.1) for s in syms})

    async def scenario():
        H.clear_cache()
        t0 = time.time()
        first = await board.build("EURUSD")                          # belum ada data sama sekali: menunggu (maks. CHART_WAIT)
        t_first = time.time() - t0
        assert first["chart"] and not first["stale"] and t_first >= 2.4
        k = next(k for k in H._cache if "live_ohlcv" in k[0])
        H._cache[k] = (time.time() - 3600, H._cache[k][1])           # data tersimpan 1 jam lalu
        t0 = time.time()
        b = await board.build("EURUSD")
        fast = time.time() - t0
        assert fast < 1.0 and b["chart"] and b["stale"] is True and b["chart"]["stale"] is True
        await asyncio.sleep(2.8)                                      # pembaruan latar selesai
        b2 = await board.build("EURUSD")
        assert b2["stale"] is False and calls["n"] == 2
    asyncio.run(scenario())


def test_board_uses_bot_analysis_frame_when_chart_never_loaded(monkeypatch):
    from terminal import http as H
    from terminal.universe import BY_SYM
    from terminal.signals.config import MODES
    store.execute("DELETE FROM signal_log")
    control.update(pairs=["EURUSD"], mode="intraday", be=True, on=True, strategy="multi")
    df = frame(FLAT)

    def slow(symbol, period, interval):
        time.sleep(1.5)
        return df
    monkeypatch.setattr(yahoo, "_ohlcv_sync", slow)
    monkeypatch.setattr(yahoo, "_quotes_sync", lambda syms: {})

    async def scenario():
        H.clear_cache()
        a, cfg = BY_SYM["EURUSD"], MODES["intraday"]
        await yahoo.ohlcv(a["y"], cfg["yf_period"], cfg["yf_interval"])     # data yang sudah diunduh bot (analisa/pelacak)
        t0 = time.time()
        b = await board.build("EURUSD")
        assert time.time() - t0 < 1.0 and b["chart"] and len(b["chart"]["candles"]) == len(df) and b["stale"]
        await asyncio.sleep(1.7)
    asyncio.run(scenario())
