"""STRATEGI KOMBINASI v4 (signals/orb + setup O mesin ONE): pemicu ORB & gerbang tren D1 kausal (tanpa repaint / data masa
depan), order market + batas waktu posisi, pelacak jurnal identik dengan engine, lot satu entry, aset tanpa edge tidak
diperdagangkan, teks order market di tabel & notifikasi."""
import math
import random

import numpy as np
import pandas as pd

import mockworld
from terminal import notify
from terminal.signals import combo as CB, ctx as C, market as MK, orb as ORB
from terminal.signals.config import MODES
from terminal.signals.one import service as OS, tracker as TR
from terminal.signals.one.engine import Engine, lots
from terminal.signals.one.params import PARAMS
from terminal.universe import BY_SYM


def _walk(n, seed, freq="5min", start="2026-03-02 00:00", p0=100.0, vol=0.08):
    rnd = random.Random(seed)
    rows, p = [], p0
    for i in range(n):
        op = p
        cl = op + rnd.gauss(0.002 * math.sin(i / 90.0), vol)
        rows.append((op, max(op, cl) + abs(rnd.gauss(0, vol / 2)), min(op, cl) - abs(rnd.gauss(0, vol / 2)), cl, 0.0))
        p = cl
    return pd.DataFrame(rows, columns=["o", "h", "l", "c", "v"], index=pd.date_range(start, periods=n, freq=freq))


# ------------------------------------------------------------------------------------------------ pemicu & gerbang
def test_orb_triggers_are_causal_and_one_per_direction_per_session():
    df = _walk(288 * 6, 1)
    ts = ORB.epochs(df.index)
    h, l, c = df["h"].values, df["l"].values, df["c"].values
    d, hi, lo = ORB.triggers("US500", "INDEX", "scalp", ts, h, l, c)
    assert (d != 0).sum() > 0 and set(np.unique(d)) <= {-1, 0, 1}
    for cut in (len(df) - 1, len(df) - 200, 700):                  # bar <= cut tidak berubah bila data sesudahnya dibuang
        d2, hi2, lo2 = ORB.triggers("US500", "INDEX", "scalp", ts[:cut], h[:cut], l[:cut], c[:cut])
        assert (d2 == d[:cut]).all() and np.allclose(np.nan_to_num(hi2), np.nan_to_num(hi[:cut]))
    k = np.flatnonzero(d)
    for i in k:                                                    # sinyal = close di luar range pembukaan
        assert (c[i] > hi[i]) if d[i] > 0 else (c[i] < lo[i])
    day = pd.to_datetime(ts[k], unit="s").tz_localize("UTC").tz_convert("America/New_York").date
    seen = set()
    for dd, side in zip(day, d[k]):                                # maks. satu sinyal per arah per sesi per hari
        assert (dd, side) not in seen
        seen.add((dd, side))


def test_inputs_with_hist_use_full_opening_range():
    full = _walk(288 * 5, 2)
    tail = full.iloc[-700:]                                        # jendela mulai di tengah hari (range pembukaan terpotong)
    a = BY_SYM["US500"]
    x = ORB.inputs(tail, None, a, "scalp", hist=full)
    d, hi, lo = ORB.triggers(a["sym"], a["cls"], "scalp", ORB.epochs(full.index), full["h"].values, full["l"].values, full["c"].values)
    assert (x["d"] == d[-700:]).all() and np.allclose(np.nan_to_num(x["hi"]), np.nan_to_num(hi[-700:]))
    assert x["tradable"] and not x["d1"] and (x["gate"] == 0).all() and (x["bias"] == 0).all()   # tanpa D1: tidak ada arah


def test_d1_gate_uses_only_closed_daily_bars():
    sw = MODES["swing"]
    d1 = C.prep(mockworld._ohlcv_sync("^GSPC", sw["yf_period"], sw["yf_interval"]))
    votes = ORB.d1_votes(d1)
    assert votes is not None and (votes["avail"] == ORB.epochs(d1.index) + 86400).all()
    t_dec = ORB.epochs(d1.index[-5:]) + 3600 * 12 - 3600           # keputusan bar H1 di tengah hari D1 itu
    g, atr, nv = ORB.gate_series(votes, t_dec, 3600, 3)
    j = np.searchsorted(votes["avail"], t_dec + 3600, side="right") - 1
    assert (j == np.arange(len(d1) - 6, len(d1) - 1)).all()        # bar D1 hari itu sendiri belum tutup -> bar sebelumnya
    bump = d1.copy()
    bump.iloc[-1, bump.columns.get_loc("c")] *= 1.5                # ubah bar D1 terakhir (masa depan bagi keputusan sebelumnya)
    g2, atr2, _ = ORB.gate_series(ORB.d1_votes(bump), t_dec[:-1], 3600, 3)
    assert (g2 == g[:-1]).all() and np.allclose(atr2, atr[:-1])
    assert set(np.unique(g)) <= {-1, 0, 1} and (np.abs(nv) <= 4).all()


def test_bias_by_asset_class_and_mode_filter():
    g = np.array([1, -1, 0, 1, 1])
    assert ORB.bias("INDEX", g).tolist() == [1, 0, 0, 1, 1]        # indeks / komoditas / kripto: BUY saja
    assert ORB.bias("BOND", g).tolist() == [1, -1, 0, 1, 1]         # yield obligasi: dua arah
    assert ORB.bias("FX", g).tolist() == [0, 0, 0, 0, 0] and not ORB.tradable("FX") and ORB.sessions("EURUSD", "FX") == ()
    ms = np.array([1, -1, 1, 0, -1])
    assert ORB.bias("BOND", g, ms, "strict").tolist() == [1, -1, 0, 0, 0]
    assert ORB.bias("BOND", g, ms, "soft").tolist() == [1, -1, 0, 1, 0]


# ------------------------------------------------------------------------------------------------ setup O di mesin ONE
def _path():
    """H1 datar di 100, sinyal breakout di bar 50 (close 101), lalu naik ke TP1 dan bertahan sampai batas waktu."""
    n = 120
    rnd = random.Random(7)
    o, h, l, c = [], [], [], []
    for i in range(n):
        if i < 50:
            op, cl = 100.0 + rnd.uniform(-.05, .05), 100.0 + rnd.uniform(-.05, .05)
        elif i == 50:
            op, cl = 100.2, 101.0
        elif i == 51:
            op, cl = 101.2, 101.4
        elif i < 60:
            op, cl = c[-1], c[-1] + 0.2
        else:
            op, cl = c[-1], 103.2 + rnd.uniform(-.05, .05)
        o.append(op)
        c.append(cl)
        h.append(max(op, cl) + 0.05)
        l.append(min(op, cl) - 0.05)
    ts = [int(x) for x in ORB.epochs(pd.date_range("2026-03-02 00:00", periods=n, freq="60min"))]
    orb = dict(d=np.zeros(n, int), hi=np.full(n, np.nan), lo=np.full(n, np.nan), datr=np.full(n, 2.0),
               cfg=dict(ORB.CONFIG["intraday"], k=2.0, tp1=0.5, tp2=5.0, hold_d=1.0), tradable=True, d1=True)
    orb["d"][50], orb["hi"][50], orb["lo"][50] = 1, 100.5, 99.5
    return o, h, l, c, ts, orb


def _engine():
    o, h, l, c, ts, orb = _path()
    P = dict(MK.params("intraday"), **CB.params("intraday"))
    return Engine(o, h, l, c, ts, params=P, bar_sec=3600, bias=[1] * len(c), orb=orb).run()


def test_setup_o_market_entry_levels_and_time_exit():
    E = _engine()
    assert len(E.setups) == 1
    s = E.setups[0]
    d = s.as_dict(E.ts)
    assert s.type == "O" and s.key.startswith("K|O|B|") and d["entry"] == "market" and d["E2"] is None and d["split"] == 1.0
    assert d["E1"] == 101.0 and d["SL"] == 97.0                    # SL = min(sisi seberang range 99.5, E1 - 2 x ATR D1 2.0)
    assert math.isclose(d["TP1"], 103.0) and math.isclose(d["TP2"], 121.0)
    assert s.fill_bar == 51 and math.isclose(d["fill_px"], 101.2)  # terisi di open bar berikutnya
    assert d["flat_ts"] == E.ts[50] + 3600 + 86400
    assert s.status == "TIME" and s.tp1_done and s.closed_bar == 74 and s.reason == "batas waktu posisi tercapai (sesudah TP1)"
    exp = 0.5 * (103.0 - 101.2) / 4.0 + 0.5 * (E.c[74] - 101.2) / 4.0
    assert math.isclose(s.pnl, exp, rel_tol=1e-9)


def test_setup_o_needs_aligned_bias_and_single_position():
    o, h, l, c, ts, orb = _path()
    P = dict(MK.params("intraday"), **CB.params("intraday"))
    assert not Engine(o, h, l, c, ts, params=P, bar_sec=3600, bias=[0] * len(c), orb=orb).run().setups     # gerbang netral
    assert not Engine(o, h, l, c, ts, params=P, bar_sec=3600, bias=[-1] * len(c), orb=orb).run().setups    # berlawanan
    orb["d"][55], orb["hi"][55], orb["lo"][55] = 1, 100.5, 99.5
    E = Engine(o, h, l, c, ts, params=P, bar_sec=3600, bias=[1] * len(c), orb=orb).run()
    assert len(E.setups) == 1                                      # K3: posisi pertama masih berjalan
    assert any(e.get("code") == "K3" for e in E.events if e.get("kind") == "blocked")


def test_tracker_replays_market_order_like_engine():
    E = _engine()
    s = E.setups[0]
    plan = OS._plan_of(s, E, BY_SYM["US500"], "intraday", 2, None, "combo")
    plan.update(created_ts=E.ts[s.created])
    row = dict(id=1, key=s.key, type="O", side="BUY", status="PENDING", plan=plan)
    P = dict(PARAMS, **MK.params("intraday"), **CB.params("intraday"))
    t, _x = TR.track(row, E.o, E.h, E.l, E.c, E.ts, P, bar_sec=3600)
    assert t.status == "TIME" and t.tp1_done and t.fill_bar == 51 and math.isclose(t.pnl, s.pnl, rel_tol=1e-12)
    row.update(status="OPEN", plan=dict(plan, fill_ts=E.ts[51], fill_px=101.2))      # isi yang sudah tercatat dihormati
    t2, _x = TR.track(row, E.o, E.h, E.l, E.c, E.ts, P, bar_sec=3600)
    assert t2.status == "TIME" and math.isclose(t2.pnl, s.pnl, rel_tol=1e-12)
    up = TR.plan_update(plan, t2, E.ts)
    assert up["status"] == "TIME" and math.isclose(up["fill_px"], 101.2)


def test_lots_single_entry_for_market_orders():
    lt = lots(10000, 1.0, 101.0, None, 97.0, 1.0, split=1.0)
    assert lt["ok"] and lt["lot1"] == 25.0 and lt["lot2"] == 0.0 and lt["only_e1"] and "note" not in lt
    assert lots(10000, 1.0, 101.0, 100.0, 97.0, 1.0)["lot2"] > 0     # setup limit E1/E2 tidak berubah


# ------------------------------------------------------------------------------------------------ live: pair, tabel, notifikasi
def test_fx_pairs_are_not_traded_with_clear_reason():
    cfg, sw = MODES["intraday"], MODES["swing"]
    df = C.prep(mockworld._ohlcv_sync("EURUSD=X", cfg["yf_period"], cfg["yf_interval"]))
    d1 = C.prep(mockworld._ohlcv_sync("EURUSD=X", sw["yf_period"], sw["yf_interval"]))
    a = BY_SYM["EURUSD"]
    E = OS._engine(df, a, "intraday", set(), True, d1=d1, hist=df)
    assert not E.setups and E.orb["tradable"] is False and not E.orb["d"].any()
    out = OS.build_payload(E, df, df, a, "intraday", None, 5, None, [], [], [], "combo")
    assert out["signal"] == "WAIT" and "tidak diperdagangkan" in out["reason"]
    assert set(out["one"]["stats"]["types"]) == {"O"}


def test_european_cash_indices_are_not_traded():
    """Indeks tunai Eropa: tanpa edge di uji walk-forward 10 tahun -> tidak ada pemicu / arah walau gerbang D1 naik."""
    assert ORB.tradable("INDEX", "US500") and not ORB.tradable("INDEX", "FTSE100") and not ORB.tradable("INDEX", "DAX30")
    assert ORB.tradable("INDEX") and ORB.NOT_TRADED >= {"FTSE100", "CAC40", "EU50", "AEX", "DAX30", "IBEX35", "CH20"}
    df = _walk(288 * 5, 3)
    sw = MODES["swing"]
    d1 = C.prep(mockworld._ohlcv_sync("^GDAXI", sw["yf_period"], sw["yf_interval"]))
    for sym in ("DAX30", "US500"):
        x = ORB.inputs(df, d1, BY_SYM[sym], "scalp", hist=df)
        if sym == "DAX30":
            assert x["tradable"] is False and not x["d"].any() and not x["bias"].any()
        else:
            assert x["tradable"] is True and x["d"].any()


def test_market_order_row_and_notification_text():
    row = dict(id=7, key="K|O|B|1|5000.0", sym="US500", type="O", side="BUY", status="PENDING", note=None, created=0, closed=None, r=0.0,
               plan=dict(E1=5000.0, SL=4900.0, TP1=5050.0, TP2=5500.0, entry="market", flat_ts=1800000000, digits=2, tf="H1", tf_minutes=60))
    o = OS.summary_row(row)
    assert o["kind"] == "BUY" and o["entry"] == "market" and o["flat_ts"] == 1800000000 and o["rr"] == [0.5, 5.0]
    lim = OS.summary_row(dict(row, plan=dict(row["plan"], entry="limit")))
    assert lim["kind"] == "BUY LIMIT"
    ev = notify.signal_new("orb-test-1", "US500", "BUY", dict(entry=5000.0, sl=4900.0, tp=[5050.0, 5500.0], strategy="combo", kind="market"))
    assert ev["title"] == "US500 BUY MARKET 5,000.00" and ev["body"].startswith("Order market baru") and "LIMIT" not in ev["title"]


# ------------------------------------------------------------------------------------------------ live: posisi hantu (K3)
def _ghost_path(n=345, first=305):
    """H1: datar di 100, breakout BUY di bar `first` (posisi naik ke TP1 lalu bertahan di atas BE sampai akhir data), dan
    breakout BUY kedua di bar terakhir."""
    rnd = random.Random(11)
    rows, c = [], 100.0
    for i in range(n):
        if i < first:
            op, cl = 100.0 + rnd.uniform(-.05, .05), 100.0 + rnd.uniform(-.05, .05)
        elif i == first:
            op, cl = 100.2, 101.0
        elif i < first + 10:
            op, cl = c, c + 0.22
        else:
            op, cl = c, 103.2 + rnd.uniform(-.05, .05)
        rows.append([op, max(op, cl) + 0.05, min(op, cl) - 0.05, cl, 0.0])
        c = cl
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c", "v"], index=pd.date_range("2026-03-02 00:00", periods=n, freq="60min"))
    trig = {first: (100.5, 99.5), n - 1: (103.0, 102.5)}
    return df, trig


def _fake_engine(trig):
    def _engine(df, a, mode, veto_keys, combo=False, extra=None, cls=Engine, d1=None, hist=None, orb_cfg=None):
        n = len(df)
        orb = dict(d=np.zeros(n, int), hi=np.full(n, np.nan), lo=np.full(n, np.nan), datr=np.full(n, 2.0),
                   cfg=dict(ORB.CONFIG[mode], hold_d=30.0), tradable=True, d1=True, gate=np.ones(n, int), bias=np.ones(n, int))
        t0 = df.index[0]
        for i, (hi, lo) in trig.items():
            j = i - int((t0 - pd.Timestamp("2026-03-02 00:00")) / pd.Timedelta(hours=1))
            if 0 <= j < n:
                orb["d"][j], orb["hi"][j], orb["lo"][j] = 1, hi, lo
        P = dict(MK.params(mode), **CB.params(mode))
        E = cls(df["o"].values, df["h"].values, df["l"].values, df["c"].values, [int(x) for x in ORB.epochs(df.index)],
                bar_sec=3600, veto=veto_keys, bias=[1] * n, params=P, orb=orb)
        E.combo = dict(gate=dict(dir=1, allowed=1, d1=True, tradable=True))
        return E.run()
    return _engine


def _live(df):
    nxt = df.index[-1] + pd.Timedelta(hours=1)
    c = float(df["c"].iloc[-1])
    run = pd.DataFrame([[c, c, c, c, 0.0]], columns=["o", "h", "l", "c", "v"], index=[nxt])
    now = nxt + pd.Timedelta(minutes=1)
    return pd.concat([df, run]), now, now.tz_localize("UTC").timestamp()


def _journal_clean():
    from terminal import store
    for q in ("DELETE FROM one_log", "DELETE FROM signal_log", "DELETE FROM kv WHERE k LIKE 'one_veto:%'"):
        store.execute(q)
    OS.LIVE.clear()
    OS.GHOST.clear()


def test_live_k3_ignores_replay_positions_that_were_never_issued(monkeypatch):
    """Bot baru berjalan: putar ulang jendela berisi posisi BUY yang lahir sebelum bot hidup (tidak pernah diterbitkan) dan
    masih 'terbuka' -> dulu menahan breakout baru (K3) padahal tidak ada order nyata. Kini slot K3 = order jurnal aktif."""
    from terminal.signals.one import journal as J
    _journal_clean()
    df, trig = _ghost_path()
    monkeypatch.setattr(OS, "_engine", _fake_engine(trig))
    try:
        live, now, feed = _live(df)
        out = OS.analyze_frame(live, "US500", "intraday", None, now, True, None, 1.0, True, True, feed)
        rows = [r for r in J.recent(20, "US500", "intraday") if r["key"].startswith("K|O|")]
        assert len(rows) == 1 and rows[0]["bar_ts"] == str(df.index[-1]) and rows[0]["side"] == "BUY"
        ghost = [k for k in OS.GHOST[("US500", "intraday")]]
        assert len(ghost) == 1 and ghost[0] not in {r["key"] for r in rows}
        shown = [s for s in out["one"]["setups"] if s["key"] == ghost[0]]
        assert shown and shown[0]["status"] == "OPEN"               # riwayat analisa di menu tetap = putar ulang biasa
    finally:
        _journal_clean()


def test_live_k3_still_blocks_while_issued_order_is_open(monkeypatch):
    """Order yang BENAR-BENAR diterbitkan (ada di jurnal) tetap menahan breakout berikutnya sampai posisinya selesai."""
    from terminal.signals.one import journal as J
    _journal_clean()
    df, trig = _ghost_path()
    monkeypatch.setattr(OS, "_engine", _fake_engine(trig))
    try:
        first = 305
        live, now, feed = _live(df.iloc[:first + 1])                # bot berjalan saat breakout pertama -> order terbit
        OS.analyze_frame(live, "US500", "intraday", None, now, True, None, 1.0, True, True, feed)
        rows = J.recent(20, "US500", "intraday")
        assert len(rows) == 1 and rows[0]["bar_ts"] == str(df.index[first])
        live, now, feed = _live(df)
        out = OS.analyze_frame(live, "US500", "intraday", None, now, True, None, 1.0, True, True, feed)
        rows = J.recent(20, "US500", "intraday")
        assert len(rows) == 1 and rows[0]["status"] == "OPEN"         # breakout kedua ditahan K3 oleh order nyata
        assert not OS.GHOST.get(("US500", "intraday"))
        assert [s["key"] for s in out["one"]["setups"]] == [rows[0]["key"]]
    finally:
        _journal_clean()
