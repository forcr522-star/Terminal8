"""Alat uji replay tools/signal_replay.py: memakai mesin live tanpa mengubah keputusan, membaca CSV chart & MT5, statistik
(win rate, drawdown, rugi beruntun, peluang beruntun), varian & verdict OOS, dan CLI ujung ke ujung."""
import math

import pandas as pd
import pytest

import mockworld
from terminal.signals import combo as CB, ctx as C
from terminal.signals.config import MODES
from terminal.signals.one import service as OS
from terminal.universe import BY_SYM
from test_one_orphan_orders import walk                          # data uji (bukan tes)
from tools import signal_replay as R


def _same(E1, E2, need_setups=True, need_shadows=True):
    a = [s.as_dict(E1.ts) for s in E1.setups]
    b = [s.as_dict(E2.ts) for s in E2.setups]
    assert a == b and (len(a) > 0 or not need_setups)
    sa = [(s.created, s.type, s.d, s.status, s.reason, s.closed_bar) for s in E1.shadow_done]
    sb = [(s.created, s.type, s.d, s.status, s.reason, s.closed_bar) for s in E2.shadow_done]
    assert sa == sb and (len(sa) > 0 or not need_shadows)


def test_probe_reads_filters_without_changing_any_decision():
    df = walk(1500, 2)
    a = BY_SYM["GBPUSD"]
    E0 = OS._engine(df, a, "scalp", set(), False)
    E1 = R.replay(df, a, "scalp", combo=False)
    _same(E0, E1)
    gates = {getattr(s, "gate", None) for s in E1.shadow_done + E1.shadow_active}
    assert None not in gates and "OK" in gates                    # setiap kandidat punya catatan filter


def test_probe_parity_combo_strategy():
    """KOMBINASI v4 (setup O, order market tanpa salinan bayangan): alat replay = mesin live, dengan bar D1 gerbang tren."""
    cfg, sw = MODES["intraday"], MODES["swing"]
    df = C.prep(mockworld._ohlcv_sync("GC=F", cfg["yf_period"], cfg["yf_interval"]))
    d1 = C.prep(mockworld._ohlcv_sync("GC=F", sw["yf_period"], sw["yf_interval"]))
    a = BY_SYM["GOLD"]
    _same(OS._engine(df, a, "intraday", set(), True, d1=d1, hist=df), R.replay(df, a, "intraday", combo=True, d1=d1), need_setups=False,
          need_shadows=False)


def _csv(tmp_path, df):
    p = tmp_path / "GBPUSD_M5.csv"
    out = pd.DataFrame({"time_utc": df.index.strftime("%Y-%m-%d %H:%M:%S"), "open": df["o"], "high": df["h"], "low": df["l"], "close": df["c"],
                        "volume": df["v"]})
    out.to_csv(p, index=False, float_format="%.6f")
    return p


def test_load_chart_csv_and_mt5_export_with_server_time(tmp_path):
    df = walk(400, 3)
    a = R.load_csv(_csv(tmp_path, df))
    assert list(a.columns) == ["o", "h", "l", "c", "v"] and a.index.equals(df.index)
    assert abs(a["c"] - df["c"]).max() < 1e-6
    t = df.index + pd.Timedelta(hours=3)                         # jam server MT5 UTC+3
    mt5 = pd.DataFrame({"<DATE>": t.strftime("%Y.%m.%d"), "<TIME>": t.strftime("%H:%M:%S"), "<OPEN>": df["o"].values, "<HIGH>": df["h"].values,
                        "<LOW>": df["l"].values, "<CLOSE>": df["c"].values, "<TICKVOL>": 100, "<VOL>": 0, "<SPREAD>": 9})
    p = tmp_path / "mt5.csv"
    mt5.to_csv(p, sep="\t", index=False, float_format="%.6f")
    b = R.load_csv(p, tz_offset=3)
    assert b.index.equals(df.index) and abs(b["h"] - df["h"]).max() < 1e-6 and (b["v"] == 100).all()
    with pytest.raises(SystemExit, match="M5"):
        R.check_frame(b.iloc[::12], "scalp", "uji")                # bar H1 untuk gaya M5 ditolak
    with pytest.raises(SystemExit, match="minimal"):
        R.check_frame(b.iloc[:100], "scalp", "uji")


def test_overrides_types_and_unknown_keys():
    eng, cmb = R.overrides(R.parse_pairs(["Session_Filter=1,Max_NewSetups_Per_Day=5", "combo.hold_d=10", "combo.mode_filter=soft", "TP1_Min_RR=0.6"]))
    assert eng == dict(Session_Filter=True, Max_NewSetups_Per_Day=5, TP1_Min_RR=0.6) and cmb == dict(hold_d=10.0, mode_filter="soft")
    with pytest.raises(SystemExit, match="Max_NewSetups_Per_Day"):
        R.overrides({"Max_NewSetup_Per_Day": "5"})                 # salah ketik -> saran ejaan
    with pytest.raises(SystemExit, match="combo.hold_d"):
        R.overrides({"combo.hold_dd": "1"})
    with pytest.raises(SystemExit, match="format"):
        R.parse_pairs(["Session_Filter"])


def test_combo_config_is_temporary():
    from terminal.signals import orb as ORB
    before, before_orb = dict(CB.CONFIG["scalp"]), dict(ORB.CONFIG["scalp"])
    with R.combo_config("scalp", dict(min_fam=2, hold_d=5.0)):
        assert CB.CONFIG["scalp"]["min_fam"] == 2 and ORB.CONFIG["scalp"]["hold_d"] == 5.0 and "hold_d" not in CB.CONFIG["scalp"]
    assert CB.CONFIG["scalp"] == before and ORB.CONFIG["scalp"] == before_orb


def test_statistics():
    assert R.max_dd([1, -1, -1, 2, -3, 1]) == 3 and R.longest_loss([-1, -1, 0.5, -1, -1, -1, 2]) == 3
    assert R.p_loss_run(3, 0.5) == pytest.approx(0.125) and R.p_loss_run(4, 0.5) == pytest.approx(3 / 16)
    assert R.p_loss_run(50, 0.6) > 0.9                              # rugi 60%: 3x SL beruntun hampir pasti terjadi dalam 50 trade
    t = lambda st, r, k: dict(sym="X", bar=k, status=st, filled=st in R.DONE + ("OPEN",), done=st in R.DONE, win=st in R.WIN, r=r, closed=k,  # noqa: E731
                              seg="IS", reason="")
    s = R.summary([t("TP2", 2.0, 1), t("SL", -1.0, 2), t("TP1", 0.3, 3), t("SL", -1.0, 4), t("MISSED", 0.0, 5), t("PENDING", 0.0, 6)], 2)
    assert (s["placed"], s["filled"], s["trades"]) == (6, 4, 4) and s["fill"] == pytest.approx(4 / 5)      # PENDING belum dihitung
    assert s["win"] == 0.5 and s["avg"] == pytest.approx(0.075) and s["pf"] == pytest.approx(1.15) and s["dd"] == pytest.approx(1.7)
    assert s["per_day"] == 2 and s["streak"] == 1


def test_verdict_requires_more_trades_same_win_rate_out_of_sample():
    seg = lambda n, pd_, w, avg: dict(OOS=dict(trades=n, per_day=pd_, win=w, avg=avg))  # noqa: E731
    base = seg(40, 1.0, 0.50, 0.20)
    assert R.verdict(base, seg(60, 1.5, 0.49, 0.15)).startswith("LOLOS")
    assert "win rate turun" in R.verdict(base, seg(60, 1.5, 0.40, 0.10))
    assert "frekuensi" in R.verdict(base, seg(42, 1.02, 0.55, 0.30))
    assert R.verdict(base, seg(12, 1.5, 0.60, 0.50)).startswith("BELUM")


def test_cli_end_to_end(tmp_path, capsys):
    df = walk(2500, 1)
    out = tmp_path / "trades.csv"
    assert R.main(["--sym", "GBPUSD", "--mode", "scalp", "--strategy", "one", "--csv", str(_csv(tmp_path, df)), "--variant", "Session_Filter=1",
                   "--out", str(out)]) == 0
    txt = capsys.readouterr().out
    for part in ("UJI REPLAY SIGNAL", "BAWAAN", "Session_Filter=1", "Verdict varian", "Dampak filter", "lolos filter -> dipasang", "Per jam keputusan"):
        assert part in txt, part
    rows = pd.read_csv(out)
    assert len(rows) > 0 and {"status_teks", "r", "bagian"} <= set(rows.columns)
    assert not rows.loc[rows["status"] == "CANCEL", "status_teks"].eq("Dibatalkan").any()   # alasan batal selalu tertulis
    assert math.isfinite(rows["r"].sum())
