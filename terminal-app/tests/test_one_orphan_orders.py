"""Order STRATEGI ONE / KOMBINASI yang sudah terbit tidak boleh "membeku".

Laporan: di menu SIGNAL ada SELL LIMIT berstatus "Menunggu E1/E2" padahal harga sudah naik melewati SL-nya, masa berlaku
36 bar sudah lewat, dan ada dua limit B aktif sekaligus di GBPUSD. Penyebab:
  * status order jurnal hanya diperbarui bila putar ulang engine menghasilkan setup dengan KUNCI yang sama; setup bisa hilang
    dari putar ulang (sumber data merevisi bar, jendela 4000 bar bergeser) -> status lama dipertahankan selamanya;
  * KOMBINASI: rezim & profil volume dihitung ulang tiap 12 bar DIHITUNG DARI AWAL JENDELA, jadi arah konsensus bar lama
    berubah setiap ada bar baru (repaint) -> setup yang sudah terbit bisa hilang dari putar ulang.
Perbaikan: order yang tidak lagi cocok dengan putar ulang dilacak dari level jurnalnya sendiri dengan aturan order engine
(signals/one/tracker.py), setup yang sama tidak diterbitkan dua kali, K3 berlaku di tingkat jurnal, dan titik hitung ulang
rezim/profil memakai jangkar waktu absolut."""
import math
import random

import pandas as pd
import pytest

from terminal import store
from terminal.signals import combo as CB
from terminal.signals.one import journal as J, service as OS
from terminal.universe import BY_SYM

A = BY_SYM["GBPUSD"]


@pytest.fixture(autouse=True)
def _clean():
    for q in ("DELETE FROM one_log", "DELETE FROM signal_log", "DELETE FROM kv WHERE k LIKE 'one_veto:%'"):   # batas risiko portofolio ikut jurnal lain
        store.execute(q)
    OS.LIVE.clear()
    yield
    store.execute("DELETE FROM one_log")
    store.execute("DELETE FROM kv WHERE k LIKE 'one_veto:%'")
    OS.LIVE.clear()


def walk(n, seed, p0=1.3000, vol=0.00035):
    rnd = random.Random(seed)
    rows, p = [], p0
    for i in range(n):
        drift = 0.00005 * math.sin(i / 70.0) + 0.00004 * math.sin(i / 700.0)
        v = vol * (1.7 if (i // 300) % 4 == 0 else 1.0)
        op = p
        cl = op + rnd.gauss(drift, v)
        rows.append((op, max(op, cl) + abs(rnd.gauss(0, v / 2)), min(op, cl) - abs(rnd.gauss(0, v / 2)), cl, 0.0))
        p = cl
    return pd.DataFrame(rows, columns=["o", "h", "l", "c", "v"], index=pd.date_range("2026-10-05 00:00", periods=n, freq="5min"))


def flat(n=400, path=None, base=1.30000):
    """Pasar datar (tanpa setup) + jalur harga buatan {bar: (o, h, l, c)}."""
    rnd = random.Random(5)
    rows = []
    for i in range(n):
        p = base + rnd.uniform(-0.00004, 0.00004)
        rows.append([p, p + 0.00003, p - 0.00003, p, 0.0])
    for i, ohlc in (path or {}).items():
        rows[i][:4] = list(ohlc)
    return pd.DataFrame(rows, columns=["o", "h", "l", "c", "v"], index=pd.date_range("2026-01-05 00:00", periods=n, freq="5min"))


def ts(df, i):
    return int(df.index[i].timestamp())


def live_feed(df):
    """Seperti sumber live: bar terakhir df sudah tutup dan sumber sudah mengirim bar berikutnya (masih berjalan, harga =
    close terakhir) -> bar terakhir df FINAL (signals/market.final_bars). Mengembalikan (df_all, now)."""
    nxt = df.index[-1] + pd.Timedelta(minutes=5)
    c = float(df["c"].iloc[-1])
    run = pd.DataFrame([[c, c, c, c, 0.0]], columns=["o", "h", "l", "c", "v"], index=[nxt])
    return pd.concat([df[["o", "h", "l", "c", "v"]], run]), nxt + pd.Timedelta(minutes=1)


def analyze(df, issue=False, combo=False):
    live, now = live_feed(df)
    return OS.analyze_frame(live, "GBPUSD", "scalp", None, now, True, None, 13.0, issue, combo)


def orphan(df, t, side="SELL", E1=1.30100, SL=1.30200, TP1=1.29900, TP2=1.29800, typ="B", combo=False, status="PENDING", fill_t=None):
    """Order jurnal yang tidak dihasilkan lagi oleh putar ulang engine (kunci & level berbeda, seperti sesudah data direvisi)."""
    d = 1 if side == "BUY" else -1
    plan = dict(E1=E1, E2=E1 - 0.32 * (E1 - SL), SL=SL, TP1=TP1, TP2=TP2, atr=0.0005, created_ts=ts(df, t), expiry_bars=36, digits=5,
                tf="M5", tf_minutes=5, invalidation=None, strategy="combo" if combo else "one")
    key = ("K|" if combo else "") + f"{typ}|{'B' if d > 0 else 'S'}|{ts(df, t)}|{d * E1 + 3e-6:.8f}"
    rid = J.create(key, "GBPUSD", "scalp", typ, side, str(df.index[t]), plan)
    if status == "OPEN":
        J.update(rid, "OPEN", 0.0, plan=dict(plan, fill_ts=ts(df, fill_t)))
    return rid


def row(rid):
    return [r for r in J.recent(50, "GBPUSD") if r["id"] == rid][0]


# --------------------------------------------------------------------------------------- order dilacak dari level jurnal
@pytest.mark.parametrize("combo", [False, True])
def test_sell_limit_closes_at_sl_when_price_runs_through_entry_and_sl(combo):
    """Kasus laporan: SELL LIMIT, harga naik melewati E1 lalu SL -> order terisi lalu kena SL (bukan tetap 'Menunggu')."""
    df = flat(path={360: (1.30000, 1.30250, 1.29990, 1.30220)})
    rid = orphan(df, 350, combo=combo)
    analyze(df, combo=combo)
    r = row(rid)
    assert r["status"] == "SL", r["note"]
    assert float(r["r"]) <= -0.99                                    # kedua leg terisi lalu kena SL = -1R (+ biaya)
    assert r["plan"]["tracked"] == "jurnal" and r["plan"]["fill_ts"] == ts(df, 360) and r["plan"]["closed_ts"] == ts(df, 360)
    assert abs(float(r["closed"]) - (ts(df, 360) + 300)) < 1e-6        # waktu tutup = akhir bar SL, bukan saat dicek
    assert r["key"] not in OS.LIVE


def test_untouched_limit_expires_after_36_bars():
    df = flat()
    rid = orphan(df, 350)
    analyze(df.iloc[:380])                                           # baru 29 bar: masih menunggu, harga live diperbarui
    r = row(rid)
    assert r["status"] == "PENDING" and OS.LIVE[r["key"]]["price"] == pytest.approx(float(df["c"].iloc[379]))
    analyze(df)
    r = row(rid)
    assert r["status"] == "EXPIRED" and r["note"].startswith("C1") and float(r["r"]) == 0.0
    assert r["plan"]["closed_ts"] == ts(df, 386)                      # bar ke-36 sesudah bar pembuatan


def test_limit_is_missed_when_tp1_is_touched_before_entry():
    df = flat(path={360: (1.30000, 1.30010, 1.29880, 1.29900)})
    rid = orphan(df, 350)
    analyze(df)
    r = row(rid)
    assert r["status"] == "MISSED" and r["note"].startswith("C2")


def test_recorded_fill_is_never_undone_and_trade_runs_to_tp2():
    """Isi yang sudah tercatat (OPEN) tidak kembali ke 'Menunggu' walau data revisi tidak lagi menyentuh E1."""
    df = flat(path={370: (1.30000, 1.30005, 1.29890, 1.29895), 380: (1.30000, 1.30005, 1.29790, 1.29795)})
    rid = orphan(df, 350, status="OPEN", fill_t=355)
    analyze(df.iloc[:365])
    assert row(rid)["status"] == "OPEN"
    analyze(df)
    r = row(rid)
    assert r["status"] == "TP2" and float(r["r"]) > 1.0


def test_board_limit_tab_no_longer_lists_stopped_order():
    from terminal.signals.one import board as OB
    df = flat(path={360: (1.30000, 1.30250, 1.29990, 1.30220)})
    rid = orphan(df, 350)
    assert [o["id"] for o in OB.orders()[1]] == [rid]                # sebelum dilacak: masih di tab LIMIT
    analyze(df)
    opens, limits, closed = OB.orders()
    assert not limits and not opens and [o["id"] for o in closed] == [rid] and closed[0]["status_txt"] == "Kena SL"


# --------------------------------------------------------------------------------------- penerbitan setup baru
def _fresh_setup():
    df = walk(900, 1).iloc[:529]                                     # setup B BUY dibuat di bar terakhir (528), tanpa batas jam sesi
    E = OS._engine(df, A, "scalp", set(), False)
    s = [x for x in E.active if x.status == "PENDING" and x.created == E.n - 1]
    assert s, "data uji harus menghasilkan setup di bar terakhir"
    return df, s[0]


def test_engine_setup_is_issued_normally():
    df, s = _fresh_setup()
    analyze(df, issue=True)
    r = J.by_key(s.key)
    assert r and r["status"] == "PENDING" and r["key"] in OS.LIVE


def test_same_setup_with_revised_levels_is_not_issued_twice():
    df, s = _fresh_setup()
    side = "BUY" if s.d > 0 else "SELL"
    E1, SL = s.px(s.E1n), s.px(s.info["SL0n"])
    rid = orphan(df, len(df) - 1, side=side, E1=E1 + s.d * 0.00002, SL=SL, TP1=s.px(s.TP1n), TP2=s.px(s.TP2n), typ=s.type)
    analyze(df, issue=True)
    assert J.by_key(s.key) is None                                  # versi revisi dari setup yang sama tidak terbit lagi
    assert [r["id"] for r in J.active_all("GBPUSD")] == [rid]


def test_active_journal_order_unknown_to_engine_blocks_second_setup_k3():
    df, s = _fresh_setup()
    last = float(df["c"].iloc[-1])
    rid = orphan(df, len(df) - 6, side="SELL", E1=last + 0.0030, SL=last + 0.0040, TP1=last - 0.0040, TP2=last - 0.0060)
    analyze(df, issue=True)
    assert J.by_key(s.key) is None
    assert [r["id"] for r in J.active_all("GBPUSD")] == [rid]
    veto = {v["key"]: v["reason"] for v in OS.veto_get("GBPUSD", "scalp")}
    assert veto[s.key].startswith(f"K3: order #{rid}")


# --------------------------------------------------------------------------------------- KOMBINASI tanpa repaint
def test_combo_consensus_of_past_bars_does_not_change_when_window_shifts():
    """Bar yang sama harus punya arah konsensus yang sama berapa pun awal jendela datanya (dulu: beda tiap geser 1..11 bar)."""
    df = walk(1620, 7)
    base, _ = CB.build(df.iloc[0:1600], "scalp")
    for sh in (1, 5, 7, 13):
        side, _ = CB.build(df.iloc[sh:1600 + sh], "scalp")
        diff = [i for i in range(1000, 1600) if base[i] != side[i - sh]]
        assert not diff, f"geser {sh} bar: arah konsensus bar lama berubah di {len(diff)} bar"
