"""Jam pasar dari DATA (signals/market): limit dibatalkan saat pasar tutup, tanpa batas jam sesi, bar final, perkiraan tutup.

Laporan pengguna:
  1. Bot memasang limit lalu jam trading habis -> limit tidak pindah ke TERTUTUP (tetap "Menunggu E1/E2").
     Penyebab: K2 (07:00-23:00 UTC+7) hanya menahan entry BARU; tidak ada aturan yang membatalkan limit saat sesi/pasar
     tutup, dan bot tidak tahu pasar sedang tutup.
  2. Backtest bagus, live buruk, order "dibatalkan tanpa alasan": status batal hanya "Dibatalkan" (alasan di tooltip), dan
     bar terakhir yang belum final (sumber tertunda) ikut dianalisa live padahal tidak pernah ada di uji replay (repaint).
  3. Minta analisa & trading 24 jam selama pasar buka, tanpa batas sesi; bot harus mendeteksi pasar tutup.
Semua aturan kausal: putar ulang (backtest) dan live memberi keputusan yang sama pada data yang sama.
"""
import pandas as pd
import pytest

from terminal import store
from terminal.signals import market as MK, runner, service as MS, tracker as MT
from terminal.signals.one import board as OB, journal as J, service as OS
from terminal.signals.one.engine import Engine, Setup
from terminal.signals.one.params import PARAMS
from test_one_orphan_orders import A, flat, live_feed, orphan, row, ts, walk      # data uji (bukan tes)
from test_strategy_one import T0, TV, vector


@pytest.fixture(autouse=True)
def _clean():
    for q in ("DELETE FROM one_log", "DELETE FROM signal_log", "DELETE FROM kv WHERE k LIKE 'one_veto:%'"):
        store.execute(q)
    OS.LIVE.clear()
    yield
    store.execute("DELETE FROM one_log")
    store.execute("DELETE FROM kv WHERE k LIKE 'one_veto:%'")
    OS.LIVE.clear()


def epoch(t):
    return int(pd.Timestamp(t).tz_localize("UTC").timestamp())


def fx_weeks(weeks=3, start="2026-01-05 00:00"):
    """Indeks bar M5 seperti FX: pasar buka Minggu 22:00 UTC, tutup Jumat 21:00 UTC."""
    t0 = pd.Timestamp(start)
    idx = pd.date_range(t0, t0 + pd.Timedelta(weeks=weeks), freq="5min", inclusive="left")
    return pd.DatetimeIndex([t for t in idx if not ((t.weekday() == 4 and t.hour >= 21) or t.weekday() == 5 or (t.weekday() == 6 and t.hour < 22))])


def bars(n=10, start="2026-03-02 10:00"):
    return pd.DataFrame({"o": 1.0, "h": 1.0, "l": 1.0, "c": 1.0, "v": 0.0}, index=pd.date_range(start, periods=n, freq="5min"))


def call(df, now, feed_at=None, issue=True, journal=True):
    return OS.analyze_frame(df, "GBPUSD", "scalp", None, now, journal, None, 13.0, issue, False, feed_at)


# --------------------------------------------------------------------------------------- signals/market: unit
def test_gap_flags_and_closures_seen_in_data():
    t = [0, 300, 600, 600 + 300 + 3600, 600 + 300 + 3600 + 300]                 # 60 mnt tanpa bar sebelum bar 3
    assert MK.gap_flags(t, 300, 1800) == [False, False, False, True, False]
    assert MK.closure_index(t, 300, 1800) == ([3], [900])
    assert MK.gap_flags([0, 300, 600 + 1700], 300, 1800) == [False, False, False]   # 28 mnt: bukan pasar tutup


def test_next_close_is_learned_from_past_closures_only():
    idx = fx_weeks(3)
    t = MK.epochs(idx)
    clos = MK.closure_index(t, 300)
    pos = {x: i for i, x in enumerate(idx)}

    def soon(when, bars_=6):
        i = pos[pd.Timestamp(when)]
        return MK.expected_close(clos, t[i] + 300, i, bars_ * 300)
    assert soon("2026-01-16 20:30") == epoch("2026-01-16 21:00")                # minggu ke-2: pola Jumat 21:00 dari minggu lalu
    assert soon("2026-01-16 20:55") == epoch("2026-01-16 21:00")                # bar terakhir sebelum tutup
    assert soon("2026-01-16 20:20") is None                                     # 35 mnt lagi > 6 bar
    assert soon("2026-01-09 20:50") is None                                     # minggu pertama: penutupan di depan belum terlihat
    assert soon("2026-01-14 20:50") is None                                     # Rabu: tidak ada pola tutup


def test_final_bars_only_bars_the_source_has_moved_past():
    df = bars(10)                                                               # bar terakhir 10:45
    assert MK.final_bars(df, 5, "2026-03-02 10:47").index[-1] == pd.Timestamp("2026-03-02 10:40")   # 10:45 masih berjalan
    # sumber tertunda: 10:45 "sudah lewat jam" (10:51) tetapi belum disusul bar berikutnya -> belum final
    assert MS.completed(df, 5, pd.Timestamp("2026-03-02 10:51")).index[-1] == pd.Timestamp("2026-03-02 10:45")   # aturan lama: dipakai
    assert MK.final_bars(df, 5, "2026-03-02 10:51").index[-1] == pd.Timestamp("2026-03-02 10:40")
    assert MK.final_bars(df, 5, "2026-03-02 11:20").index[-1] == pd.Timestamp("2026-03-02 10:45")   # pasar sepi >= 30 mnt: final
    odd = pd.DataFrame({"o": [1.0], "h": [1.0], "l": [1.0], "c": [1.0], "v": [0.0]}, index=[pd.Timestamp("2026-03-02 10:47:31")])
    assert MK.final_bars(pd.concat([df, odd]), 5, "2026-03-02 10:48").index[-1] == pd.Timestamp("2026-03-02 10:40")  # baris live tak sejajar


def test_market_closed_only_with_fresh_feed_evidence():
    df = bars(10)
    end = pd.Timestamp("2026-03-02 10:50")
    now = end + pd.Timedelta(minutes=45)
    s = MK.state(df.index, 5, now, epoch(now) - 20)
    assert s["open"] is False and s["since"] == epoch(end) and s["idle_min"] == 45.0
    assert MK.state(df.index, 5, now, epoch(now) - 3600)["open"] is None        # sumber gagal: tidak diketahui, tidak membatalkan
    assert MK.state(df.index, 5, now, None)["open"] is None
    assert MK.state(df.index, 5, end + pd.Timedelta(minutes=10), epoch(now))["open"] is True   # sumber tertunda 10 mnt: masih buka


# --------------------------------------------------------------------------------------- engine (putar ulang = backtest)
def gap_engine(extra, gap_sec, **params):
    """Data uji dokumen bar 0..15 (setup A BUY dibuat di bar 15: E1 100.9, E2 100.596, SL 99.95) + bar sesudah celah."""
    o, h, l, c = (x[:16] for x in vector())
    for r in extra:
        o.append(r[0]); h.append(r[1]); l.append(r[2]); c.append(r[3])
    t = [T0 + 300 * i for i in range(16)] + [T0 + 300 * 16 + gap_sec + 300 * j for j in range(len(extra))]
    P = dict(TV, Market_Gap_Min=30, Market_Close_Cancel=True, Market_PreClose_Bars=0)
    P.update(params)
    return Engine(o, h, l, c, t, params=P, atr=[1.0] * len(c), apply_terminal=False).run()


REOPEN = [(100.8, 101.0, 100.5, 100.9), (100.9, 101.2, 100.6, 101.1)]           # bar pertama sesudah buka menembus E1 & E2


def test_engine_cancels_unfilled_limit_at_market_close_before_reopen_prices():
    E = gap_engine(REOPEN, 2 * 86400)
    s = E.setups[0]
    assert (s.type, s.d, s.created) == ("A", 1, 15)
    assert s.status == "CANCEL" and s.closed_bar == 15 and s.fill_bar is None and not s.legs
    assert s.reason == MK.close_reason(T0 + 300 * 16) and "08:20 UTC" in s.reason
    assert all(x.status == "CANCEL" and x.reason.startswith("PASAR TUTUP") for x in E.shadow_done if x.created == 15)
    assert gap_engine(REOPEN, 20 * 60).setups[0].fill_bar == 16                 # jeda 20 mnt bukan pasar tutup: terisi
    assert gap_engine(REOPEN, 2 * 86400, Market_Close_Cancel=False).setups[0].fill_bar == 16   # gaya D1: limit tetap berlaku


def test_filled_position_keeps_running_through_market_close():
    o, h, l, c = (x[:16] for x in vector())
    for r in ((101.7, 101.8, 100.85, 101.0), (101.0, 101.5, 100.95, 101.4)):   # bar 16 mengisi E1, bar 17 sesudah pasar tutup 2 hari
        o.append(r[0]); h.append(r[1]); l.append(r[2]); c.append(r[3])
    t = [T0 + 300 * i for i in range(17)] + [T0 + 300 * 17 + 2 * 86400]
    E = Engine(o, h, l, c, t, params=dict(TV, Market_Gap_Min=30, Market_Close_Cancel=True), atr=[1.0] * 18, apply_terminal=False).run()
    s = E.setups[0]
    assert s.fill_bar == 16 and s.status == "OPEN" and s.reason is None       # posisi terisi tidak dibatalkan, tetap dipantau


def test_no_session_limit_by_default_and_doc_session_is_optional():
    assert PARAMS["Session_Filter"] is False
    idx = pd.date_range("2026-01-06 15:00", periods=61, freq="5min")             # bar n-2 tutup 20:00 UTC = 03:00 UTC+7
    px = [1.1] * len(idx)
    t = MK.epochs(idx)
    E = Engine(px, px, px, px, t, atr=[0.001] * len(t), apply_terminal=False)
    assert E._session_ok(len(t) - 2) is True
    E2 = Engine(px, px, px, px, t, params=dict(Session_Filter=True), atr=[0.001] * len(t), apply_terminal=False)
    assert E2._session_ok(len(t) - 2) is False and "07:00-23:00" in E2._session_text()


def test_preclose_guard_blocks_new_limit_right_before_learned_close():
    idx = fx_weeks(3)
    px = [1.1] * len(idx)
    E = Engine(px, px, px, px, MK.epochs(idx), params=dict(Market_PreClose_Bars=6), atr=[0.001] * len(idx), apply_terminal=False)
    pos = {x: i for i, x in enumerate(idx)}
    t1 = pos[pd.Timestamp("2026-01-16 20:30")]
    assert E.close_soon(t1) == epoch("2026-01-16 21:00")
    s = Setup("B", 1, t1, 0.001, 1.099, 1.098, 1.101, 1.102, dict(split=0.5, SL0n=1.098))
    s.key = "uji"
    code, msg = E.context(t1, s)
    assert code == "K2" and msg == MK.preclose_reason(epoch("2026-01-16 21:00"))
    t2 = pos[pd.Timestamp("2026-01-16 12:00")]
    s2 = Setup("B", 1, t2, 0.001, 1.099, 1.098, 1.101, 1.102, dict(split=0.5, SL0n=1.098))
    r2 = E.context(t2, s2)
    assert E.close_soon(t2) is None and s2.filters["market"] == dict(ok=True, close_at=None) and (r2 is None or r2[0] != "K2")


# --------------------------------------------------------------------------------------- live (jurnal & menu SIGNAL)
def flat_gap(n1=380, n2=40, gap=2 * 86400, path=None):
    """flat(): bar >= n1 digeser `gap` detik (pasar tutup di antara bar n1-1 dan n1)."""
    df = flat(n1 + n2, path)
    df.index = pd.DatetimeIndex(list(df.index[:n1]) + [x + pd.Timedelta(seconds=gap) for x in df.index[n1:]])
    return df


def test_journal_limit_cancelled_at_close_not_filled_by_reopen_gap():
    """Order jurnal (dilacak dari levelnya sendiri): harga sesudah pasar buka menembus E1 -> tetap BATAL pada saat tutup."""
    df = flat_gap(path={380: (1.30000, 1.30150, 1.29990, 1.30120)})
    rid = orphan(df, 350)                                                        # SELL LIMIT E1 1.30100
    live, now = live_feed(df)
    call(live, now, issue=False)
    r = row(rid)
    assert r["status"] == "CANCEL" and r["note"] == MK.close_reason(ts(df, 379) + 300) and float(r["r"]) == 0.0
    assert abs(float(r["closed"]) - (ts(df, 379) + 300)) < 1e-6 and r["plan"]["fill_ts"] is None


def test_live_market_close_moves_limit_to_closed_tab_with_reason():
    df = flat().iloc[:380]
    rid = orphan(df, 350)
    end = df.index[-1] + pd.Timedelta(minutes=5)
    now = end + pd.Timedelta(minutes=45)
    call(df, now, feed_at=epoch(now) - 3600)                                      # sumber gagal: TIDAK dibatalkan
    assert row(rid)["status"] == "PENDING"
    out = call(df, now, feed_at=epoch(now) - 15)
    r = row(rid)
    assert r["status"] == "CANCEL" and r["note"].startswith("PASAR TUTUP") and abs(float(r["closed"]) - epoch(end)) < 1e-6
    assert out["market"]["open"] is False and out["reason"].startswith("PASAR TUTUP") and r["key"] not in OS.LIVE
    opens, limits, closed = OB.orders()
    assert not limits and not opens and [o["id"] for o in closed] == [rid] and closed[0]["status_txt"] == "Batal: pasar tutup"


def test_issued_setup_live_close_equals_replay_after_reopen_and_no_new_orders_while_closed():
    full = walk(900, 1)
    df = full.iloc[:529]                                                          # setup B BUY dibuat di bar terakhir (528)
    E0 = OS._engine(df, A, "scalp", set(), False)
    s = next(x for x in E0.active if x.status == "PENDING" and x.created == 528)
    end = df.index[-1] + pd.Timedelta(minutes=5)
    now = end + pd.Timedelta(minutes=45)
    out = call(df, now, feed_at=epoch(now) - 5)                                   # pasar sudah tutup: setup baru TIDAK diterbitkan
    assert J.by_key(s.key) is None and out["market"]["open"] is False
    live, n2 = live_feed(df)
    call(live, n2)                                                                # pasar buka: terbit normal
    assert J.by_key(s.key)["status"] == "PENDING"
    call(df, now, feed_at=epoch(now) - 5)                                         # lalu pasar tutup >= 30 mnt: limit batal (live)
    r = J.by_key(s.key)
    assert r["status"] == "CANCEL" and abs(float(r["closed"]) - epoch(end)) < 1e-6
    rest = full.iloc[529:560].copy()                                              # pasar buka 2 hari kemudian, bar pertama menembus E1
    rest.index = rest.index + pd.Timedelta(days=2)
    E1, SL = s.px(s.E1n), s.px(s.info["SL0n"])
    f0 = rest.index[0]
    rest.loc[f0, "l"] = min(rest.loc[f0, "o"], rest.loc[f0, "c"], (E1 + SL) / 2)
    df2 = pd.concat([df, rest])
    E = OS._engine(df2, A, "scalp", set(), False)
    rs = next(x for x in E.setups if x.key == s.key)
    assert rs.status == "CANCEL" and rs.closed_bar == 528 and rs.fill_bar is None and rs.reason == r["note"]   # replay = live
    live2, n3 = live_feed(df2)
    call(live2, n3)
    assert J.by_key(s.key)["status"] == "CANCEL" and len([x for x in J.recent(50, "GBPUSD") if x["key"] == s.key]) == 1


def test_partial_last_bar_of_delayed_feed_is_not_analyzed():
    df = walk(900, 1).iloc[:529]
    now = df.index[-1] + pd.Timedelta(minutes=8)                                  # bar 528 "sudah lewat jam" tetapi belum disusul
    assert call(df, now, issue=False, journal=False)["bars"] == 528
    live, n2 = live_feed(df)                                                     # sumber sudah mengirim bar berikutnya
    assert call(live, n2, issue=False, journal=False)["bars"] == 529


def test_cancel_reason_is_visible_in_status_column():
    assert OB.status_text("CANCEL", "C5: BOS berlawanan arah sebelum terisi") == "Batal: BOS berlawanan arah"
    assert OB.status_text("CANCEL", MK.close_reason(0)) == "Batal: pasar tutup"
    assert OB.status_text("EXPIRED", "C1: tidak terisi dalam 36 bar") == "Batal: tidak terisi sampai kedaluwarsa"
    assert OB.status_text("MISSED", "C2: TP1 tersentuh sebelum E1 terisi") == "Batal: TP1 tersentuh sebelum entry"
    assert OB.status_text("SL", "kena SL") == "Kena SL" and OB.status_text("CANCEL", None) == "Dibatalkan"


# --------------------------------------------------------------------------------------- 10 METODE
def test_multi_strategy_pending_cancel_at_close_and_market_gate():
    plan = dict(d=1, entry=99.0, sl=98.0, tp=[100.0, 101.0, 102.0], w=[0.4, 0.3, 0.3], expiry=10, max_hold=20)
    o, h, l, c = [99.8] * 6, [99.9] * 6, [99.5] * 6, [99.8] * 6
    l[3] = 98.9                                                                  # bar 3 menyentuh entry
    res = MT.simulate(plan, o, h, l, c, 0, True, gaps=[False, False, False, True, False, False])
    assert res["status"] == "NOFILL" and res["mkt"] == 3 and res["fill"] is None
    assert MT.simulate(plan, o, h, l, c, 0, True)["fill"] == 3
    act = dict(mode="scalp", plan=plan)
    lab, r2 = MS.close_now(act, "PENDING", {}, dict(open=False, since=epoch("2026-01-09 21:00"), gap_min=30))
    assert lab == "EXPIRED" and r2["note"] == MK.close_reason(epoch("2026-01-09 21:00"))
    assert MS.close_now(dict(act, mode="swing"), "PENDING", {}, dict(open=False, since=0))[0] == "PENDING"
    assert MS.close_now(act, "OPEN", {}, dict(open=False, since=0))[0] == "OPEN"
    assert MS.market_gate(dict(open=True)) is None and MS.market_gate(None) is None
    assert MS.market_gate(dict(open=False, gap_min=30)).startswith("pasar tutup")
    assert MS.market_gate(dict(open=True, close_soon=epoch("2026-01-09 21:00"))) == MK.preclose_reason(epoch("2026-01-09 21:00"))
    ok, why = MS.entry_allowed("EURUSD", "scalp", 0.5, market=dict(open=False, gap_min=30))
    assert not ok and why.startswith("pasar tutup")


def test_no_fixed_session_hours_anywhere():
    from terminal.signals import config
    assert not hasattr(MS, "session_ok") and not hasattr(config, "SESSION_UTC") and not hasattr(config, "FRIDAY_CUTOFF_UTC")
    for mode in ("scalp", "intraday"):
        txt = runner.session_text(mode)
        assert "24 jam" in txt and "UTC Senin-Jumat" not in txt and "dibatalkan saat pasar tutup" in txt
    assert "melewati akhir pekan" in runner.session_text("swing")
    assert MK.params("scalp") == dict(Market_Gap_Min=30, Market_Close_Cancel=True, Market_PreClose_Bars=6)
    assert MK.params("swing")["Market_Close_Cancel"] is False and MK.params("swing")["Market_PreClose_Bars"] == 0
