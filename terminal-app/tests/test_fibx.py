"""Fibonacci ekspansi pemilik (signals/fibx) + pemakaiannya di STRATEGI KOMBINASI: level, kausalitas (tanpa repaint), penyaring kelelahan."""
import numpy as np
import pytest

import mockworld
from terminal.signals import fibx, combo
from terminal.signals import ctx as C
from terminal.signals.one.core import atr_mt5
from terminal.signals.one.engine import Engine


def _leg_down():
    """Leg turun jelas: naik ke HIGH 110, turun ke LOW 100, pantul, lalu breakout ke bawah sampai ekspansi -0.9."""
    path = list(np.linspace(100, 110, 20)) + list(np.linspace(110, 100, 20)) + [101, 102, 103, 102.5, 102, 101.5] + list(np.linspace(101, 91, 25))
    c = np.array(path, float)
    h, l = c + 0.15, c - 0.15
    return h, l, c


def test_levels_and_zones_match_owner_setting():
    assert fibx.LEVELS == (0.0, 0.03, 0.07, 0.13, 0.17, 0.35, 0.41, 0.46, 0.6, 0.8, 0.87, 0.93)
    assert {fibx.GROUP[x] for x in (0.35, 0.41, 0.46)} == {"golden"} and fibx.GROUP[0.6] == "merah"
    assert {fibx.GROUP[x] for x in (0.8, 0.87, 0.93)} == {"maks"} and {fibx.GROUP[x] for x in (0.0, 0.03, 0.07, 0.13, 0.17)} == {"zona1"}
    leg = dict(d=1, H=110.0, L=100.0)
    assert fibx.price(leg, 0.0) == 100.0 and fibx.price(leg, 0.41) == pytest.approx(95.9) and fibx.price(leg, 0.93) == pytest.approx(90.7)
    up = dict(d=-1, H=110.0, L=100.0)
    assert fibx.price(up, 0.46) == pytest.approx(114.6)                       # tren naik: proyeksi di atas HIGH
    assert [fibx.zone_of(x) for x in (0.1, 0.2, 0.4, 0.7, 0.85)] == ["zona1", "antara", "golden", "merah", "maks"]


def test_breakout_leg_and_expansion_tracking():
    h, l, c = _leg_down()
    a = atr_mt5(list(h), list(l), list(c), 14)
    ev = fibx.legs(h, l, a)
    downs = [e for e in ev if e["d"] == 1]
    assert downs, "leg turun dengan breakout harus terdeteksi"
    e = downs[-1]
    assert e["H"] == pytest.approx(110.15, abs=0.2) and e["L"] == pytest.approx(99.85, abs=0.2) and e["b"] > e["conf"] > e["i1"] > e["i0"]
    dirv, mxv, act = fibx.track(h, l, a)
    assert dirv[-1] == 1 and 0.8 <= mxv[-1] <= 1.0 and fibx.zone_of(mxv[-1]) == "maks"
    snap = fibx.snapshot(h, l, c, a, list(range(len(c))))
    assert snap["dir"] == "TURUN" and snap["zone"] == "maks" and len(snap["levels"]) == len(fibx.LEVELS) + 1


@pytest.mark.parametrize("sym", ["EURUSD", "Gold", "Bitcoin"])
def test_no_repaint_truncated_history_gives_same_context(sym):
    """Konteks fib pada bar t hanya bergantung pada data <= t: dihitung ulang dengan data terpotong harus identik."""
    df = C.prep(mockworld._ohlcv_sync(sym, "360d", "60m"))
    h, l = df["h"].values, df["l"].values
    a = atr_mt5(list(h), list(l), list(df["c"].values), 14)
    d_full, m_full, _ = fibx.track(h, l, a)
    for cut in (len(df) - 1, len(df) - 50, len(df) - 333):
        d_cut, m_cut, _ = fibx.track(h[:cut], l[:cut], a[:cut])
        assert np.array_equal(d_cut, d_full[:cut]) and np.allclose(m_cut, m_full[:cut]), (sym, cut)


def test_engine_exhaustion_filter_blocks_only_continuation_in_max_zone():
    df = C.prep(mockworld._ohlcv_sync("GBPUSD", "360d", "60m"))
    ts = [int(t.timestamp()) for t in df.index]
    args = (df["o"].values, df["h"].values, df["l"].values, df["c"].values, ts)
    base = Engine(*args, bar_sec=3600).run()
    filt = Engine(*args, bar_sec=3600, params=dict(Fib_Exhaust=0.8)).run()
    dirv, mxv, _ = filt.fib
    for s in filt.setups:                                                    # tidak ada setup searah ekspansi di zona maks
        assert not (dirv[s.created] and s.d == -dirv[s.created] and mxv[s.created] >= 0.8)
    blocked = [e for e in filt.events if e.get("kind") == "blocked" and e.get("code") == "K6"]
    assert all("fib ekspansi" in e["msg"] for e in blocked)
    assert len(filt.setups) <= len(base.setups) + 3


def test_combo_v4_does_not_use_fib_filters():
    for mode in ("scalp", "intraday", "swing"):                             # v4: setup O tanpa penyaring fib (peta proyeksi saja)
        p = combo.params(mode)
        assert "Fib_Exhaust" not in p and "Fib_TP" not in p
