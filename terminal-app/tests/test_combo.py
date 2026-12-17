"""STRATEGI KOMBINASI (10 METODE + STRATEGI ONE): tanpa look-ahead, kunci/label terpisah, alur runner & menu SIGNAL."""

import pytest

import mockworld
from terminal import store, config, auth
from terminal.signals import combo, control, runner
from terminal.signals.one import service as OS, journal as J
from terminal.signals.one.engine import Engine
from terminal.signals import ctx as C


@pytest.fixture()
def fresh():
    store.execute("DELETE FROM kv WHERE k LIKE 'sig_%' OR k LIKE 'one_%'")
    store.execute("DELETE FROM one_log")
    combo._cache.clear()
    control.reload()
    runner.reset()
    yield
    store.execute("DELETE FROM kv WHERE k LIKE 'sig_%' OR k LIKE 'one_%'")
    store.execute("DELETE FROM one_log")
    control.reload()
    runner.reset()


def _df(mode="intraday", sym="EURUSD"):
    from terminal.signals.config import MODES
    cfg = MODES[mode]
    return C.prep(mockworld._ohlcv_sync(sym, cfg["yf_period"], cfg["yf_interval"]))


@pytest.mark.parametrize("mode", ["scalp", "intraday", "swing"])
def test_consensus_has_no_lookahead(mode):
    """Bias pada bar i hanya bergantung pada data <= i: hitung ulang dengan data terpotong harus identik."""
    df = _df(mode)
    full, _ = combo.build(df, mode)
    for cut in (len(df) - 1, len(df) - 37, len(df) - 120):
        part, _ = combo.build(df.iloc[:cut], mode)
        assert part == full[:cut], (mode, cut)


def test_consensus_rules_and_info():
    df = _df("intraday")
    bias, info = combo.build(df, "intraday")
    assert set(bias) <= {-1, 0, 1} and len(bias) == len(df)
    assert info["min_fam"] == 2 and len(info["families"]) == 6 and len(info["methods"]) == 10
    assert info["dir"] == bias[-1] and info["regime"] in ("TRENDING", "MEAN-REVERTING", "CAMPURAN", "TIDAK CUKUP DATA")
    assert combo.CONFIG["scalp"]["min_fam"] == 3 and combo.CONFIG["swing"]["min_fam"] == 2
    for mode in ("scalp", "intraday", "swing"):                    # v4: hanya setup O, arah wajib searah gerbang
        p = combo.params(mode)
        assert p["UseBiasFilter"] and p["Bias_Strict"] and p["Allowed_Types"] == "O" and p["Key_Prefix"] == "K|"
        assert "Fib_Exhaust" not in p and "Min_Score" not in p
    assert not hasattr(combo, "rules") and not hasattr(combo, "REPLAY")          # cara kerja strategi tidak disajikan ke website


def test_bias_filter_strict_and_soft_in_engine():
    """K5: ketat menolak setup yang tidak searah; lunak hanya menolak yang berlawanan; setup KOMBINASI berkunci 'K|'."""
    df = _df("intraday")
    ts = [int(t.timestamp()) for t in df.index]
    args = (df["o"].values, df["h"].values, df["l"].values, df["c"].values, ts)
    base = Engine(*args, bar_sec=3600).run()
    assert base.setups, "mesin ONE harus menghasilkan setup pada data uji"
    against = [-s.d if i % 2 else 0 for i, s in enumerate(base.setups)]
    bias = [0] * len(df)
    for s, b in zip(base.setups, against):
        bias[s.created] = b
    soft = Engine(*args, bar_sec=3600, bias=bias, params=dict(UseBiasFilter=True, Bias_Strict=False, Key_Prefix="K|")).run()
    strict = Engine(*args, bar_sec=3600, bias=bias, params=dict(UseBiasFilter=True, Bias_Strict=True, Key_Prefix="K|")).run()
    assert all(s.key.startswith("K|") for s in soft.setups + strict.setups)
    for s in strict.setups:
        assert bias[s.created] == s.d                                     # ketat: hanya searah konsensus
    for s in soft.setups:
        assert bias[s.created] != -s.d                                    # lunak: tidak pernah berlawanan
    assert len(strict.setups) <= len(soft.setups) <= len(base.setups) + 5


def test_analyze_frame_combo_payload_and_journal(fresh):
    df = mockworld._ohlcv_sync("EURUSD", "360d", "60m")
    p = OS.analyze_frame(df, "EURUSD", "intraday", None, None, False, None, None, False, True)
    assert p["strategy"] == "combo" and p["one"]["combo"]["families"]
    assert not {"rules", "replay", "min_fam", "margin", "strict", "tp1"} & set(p["one"]["combo"])               # tanpa aturan/parameter
    assert all(s["key"].startswith("K|") for s in p["one"]["setups"])
    q = OS.analyze_frame(df, "EURUSD", "intraday", None, None, False, None, None, False, False)
    assert q["strategy"] == "one" and "combo" not in q["one"] and not any(s["key"].startswith("K|") for s in q["one"]["setups"])
    # jurnal: setup KOMBINASI tercatat dengan strategi combo, label tabel KOMBO
    OS.analyze_frame(df, "EURUSD", "intraday", None, None, True, None, None, True, True)
    rows = J.recent(50, "EURUSD")
    if rows:
        assert all(r["key"].startswith("K|") and (r["plan"] or {}).get("strategy") == "combo" for r in rows)
        from terminal.signals.one import board as OB
        o = OB._row_out(rows[0], None)
        assert o["strategy"] == "combo" and o["strategy_label"] == "KOMBO"


def test_default_strategy_is_combo_and_legacy_migrates(fresh):
    assert control.get()["strategy"] == "combo"
    for old in ({"strategy": "one"}, {"strategy": "multi", "strategy_v": 2}, {}):                       # data versi lama
        store.kv_set(control.KEY, dict({"on": True, "be": True, "mode": "swing", "pairs": ["EURUSD"], "rev": 3}, **old))
        st = control.reload()
        assert st["strategy"] == "combo" and st["mode"] == "swing" and st["pairs"] == ["EURUSD"]


@pytest.fixture()
def keyed(monkeypatch, fresh):
    mockworld.install(monkeypatch)
    monkeypatch.setattr(config, "DEV_NO_AUTH", False)
    monkeypatch.setattr(auth, "DEV_NO_AUTH", False)
    monkeypatch.setattr(config, "ADMIN_KEY", "adm-key")
    monkeypatch.setattr(config, "USER_KEY", "usr-key")
    monkeypatch.setattr(config, "ACCESS_KEY", "")
    monkeypatch.setattr(config, "LLM_ENABLED", False)
    auth._cache.clear()
    from fastapi.testclient import TestClient
    from terminal import server
    with TestClient(server.app, follow_redirects=False) as c:
        yield c


def _login(client, key):
    client.cookies.clear()
    assert client.get(f"/?key={key}").status_code == 303


def _j(r):
    j = r.json()
    return j.get("data", j) if isinstance(j, dict) else j


def test_combo_via_api_runner_board_detail_and_info(keyed):
    _login(keyed, "adm-key")
    r = keyed.post("/api/signal/control", json={"strategy": "combo", "pairs": ["EURUSD", "Gold"], "mode": "intraday"})
    assert r.status_code == 200 and r.json()["state"]["strategy"] == "combo"
    for sym in ("EURUSD", "Gold"):
        assert keyed.portal.call(runner.analyze_one, sym), runner.ERRORS.get(sym)
    d = _j(keyed.get("/api/signal/detail", params={"symbol": "Gold"}))
    assert d["ready"] and d["result_strategy"] == "combo" and d["one"]["combo"]["families"]
    ov = {o["sym"]: o for o in _j(keyed.get("/api/signal/control"))["overview"]}
    assert ov["Gold"]["strategy"] == "combo" and "combo" in ov["Gold"] and ov["Gold"]["fresh"]
    b = _j(keyed.get("/api/signal/board"))
    assert b["strategy"] == "combo" and set(b["orders"]) == {"open", "limit", "closed", "stats"}
    assert keyed.get("/api/signal/strategy").status_code == 404                  # info strategi dihapus (rahasia pemilik)
    # user: isi analisa board tampil, cara kerja strategi tidak dikirim
    _login(keyed, "usr-key")
    assert keyed.get("/api/signal/strategy").status_code == 404
    ud = _j(keyed.get("/api/signal/detail", params={"symbol": "Gold"}))
    assert ud["result_strategy"] == "combo" and ud["one"]["combo"]["families"] and "layers" not in ud
    assert not {"checklist", "stats", "params", "diag", "blocked", "setups"} & set(ud["one"])
    assert not {"weight", "strength"} & set(ud["one"]["combo"]["families"][0])
    ub = _j(keyed.get("/api/signal/board"))
    assert ub["strategy"] == "combo" and "one" not in ub
