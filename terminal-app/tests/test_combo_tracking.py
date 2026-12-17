"""Order KOMBINASI v4 (order market setup O) harus tetap dipantau walau analisa penuh tertahan.

Laporan: bot berjalan > 1 minggu, dua sinyal pertama terbit lalu tidak ada sinyal lagi, dan posisi pertama tetap "berjalan"
walau harga sudah melewati SL. Penyebab: pelacak order KOMBINASI menjalankan ANALISA PENUH (berita, fundamental, dunia,
konsensus 10 METODE, putar ulang engine) hanya untuk memeriksa SL/TP, dengan batas 180 dtk di jalur CPU tunggal. Satu sumber
berita/fundamental yang lambat (atau antrean jalur CPU) -> batas waktu terlewati -> jurnal tidak pernah diperbarui; posisi yang
"masih berjalan" menahan slot K3 (satu posisi per pair) sehingga tidak ada sinyal baru di pair itu.

Perbaikan yang diuji di sini:
  * pelacak harga (one/service.track_market_rows) = hasil analisa penuh untuk order market (status, R, waktu tutup, plan, live);
  * runner memakai pelacak harga untuk grup KOMBINASI yang semua ordernya order market (fundamental tidak diambil);
  * analisa penuh tidak lagi menunggu fundamental tanpa batas (FUND_TIMEOUT, hasil terakhir dipakai);
  * order yang sudah terisi tidak dikembalikan ke PENDING oleh data yang lebih lama (notifikasi terisi tidak dobel);
  * bar yang masih berjalan saat data diambil tidak menjadi "final" saat sumber gagal (tanpa repaint);
  * katalis berita tidak dihitung ulang di setiap pemanggilan async (antrean jalur CPU)."""
import asyncio
import json
import random

import numpy as np
import pandas as pd
import pytest

from terminal import notify, store
from terminal.analytics import catalyst
from terminal.providers import news as N, yahoo
from terminal.signals import fundamental, market as MK, runner
from terminal.signals.one import journal as J, service as OS

SYM, MODE = "US500", "intraday"
BAR = pd.Timedelta(hours=1)


@pytest.fixture(autouse=True)
def _clean():
    for q in ("DELETE FROM one_log", "DELETE FROM signal_log", "DELETE FROM kv WHERE k LIKE 'one_veto:%'"):
        store.execute(q)
    OS.LIVE.clear()
    OS.GHOST.clear()
    OS._FUND.clear()
    runner._one_tracked.clear()
    yield
    store.execute("DELETE FROM one_log")
    store.execute("DELETE FROM kv WHERE k LIKE 'one_veto:%'")
    OS.LIVE.clear()
    OS._FUND.clear()
    runner._one_tracked.clear()


def walk(n, seed, p0=5000.0, vol=6.0):
    """Bar H1 24 jam (tanpa celah) dengan arah yang berganti-ganti."""
    rnd = random.Random(seed)
    rows, p = [], p0
    for i in range(n):
        drift = 1.2 * np.sin(i / 40.0)
        op = p
        cl = op + rnd.gauss(drift, vol)
        rows.append((op, max(op, cl) + abs(rnd.gauss(0, vol / 2)), min(op, cl) - abs(rnd.gauss(0, vol / 2)), cl, 100.0))
        p = cl
    return pd.DataFrame(rows, columns=["o", "h", "l", "c", "v"], index=pd.date_range("2026-09-01 00:00", periods=n, freq="60min"))


def live_feed(df):
    """Seperti sumber live: bar terakhir df sudah tutup dan bar berikutnya baru dibuka (o=h=l=c) -> bar terakhir df FINAL."""
    nxt = df.index[-1] + BAR
    c = float(df["c"].iloc[-1])
    run = pd.DataFrame([[c, c, c, c, 0.0]], columns=["o", "h", "l", "c", "v"], index=[nxt])
    return pd.concat([df[["o", "h", "l", "c", "v"]], run]), nxt + pd.Timedelta(minutes=2)


def ts(df, i):
    return int(df.index[i].timestamp())


def market_row(df, t, side="BUY", risk=20.0, tp1_r=0.5, tp2_r=5.0, hold_bars=480, status="PENDING"):
    """Order market KOMBINASI v4 di jurnal seperti diterbitkan bot (one/service._plan_of): dibuat di bar t, terisi di open bar t+1."""
    d = 1 if side == "BUY" else -1
    e1 = float(df["c"].iloc[t])
    sl, tp1, tp2 = e1 - d * risk, e1 + d * tp1_r * risk, e1 + d * tp2_r * risk
    plan = dict(type="O", side=side, E1=e1, E2=None, SL=sl, sl_now=sl, TP1=tp1, TP2=tp2, rr_final=tp2_r, atr=risk / 2, created_ts=ts(df, t),
                expiry_bars=36, digits=2, tf="H1", tf_minutes=60, entry="market", flat_ts=ts(df, t) + 3600 + hold_bars * 3600, split=1.0,
                strategy="combo", invalidation=None, status="PENDING")
    key = f"K|O|{'B' if d > 0 else 'S'}|{ts(df, t)}|{d * e1:.8f}"
    rid = J.create(key, SYM, MODE, "O", side, str(df.index[t]), plan)
    if status == "OPEN" and t + 1 < len(df):
        J.update(rid, "OPEN", 0.0, plan=dict(plan, status="OPEN", fill_ts=ts(df, t + 1), fill_px=float(df["o"].iloc[t + 1])))
    return rid


def rows():
    return {r["id"]: r for r in J.recent(500, SYM, MODE)}


def snapshot():
    return {rid: (r["status"], float(r["r"]), r["closed"], r["note"], json.dumps(r["plan"], sort_keys=True)) for rid, r in rows().items()}


def restore(snap):
    for rid, (st, r, closed, note, plan) in snap.items():
        store.execute("UPDATE one_log SET status=?, r=?, closed=?, note=?, plan=? WHERE id=?", (st, r, closed, note, plan, rid))
    OS.LIVE.clear()


def live_view():
    return {k: {kk: vv for kk, vv in v.items() if kk != "asof"} for k, v in OS.LIVE.items()}


# --------------------------------------------------------------------------------- pelacak harga = analisa penuh
@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_price_tracker_equals_full_analysis_for_market_orders(seed):
    df = walk(720, seed)
    rnd = random.Random(seed * 7)
    made = []
    for t in sorted(rnd.sample(range(320, 715), 9)):
        side = rnd.choice(("BUY", "SELL"))
        made.append(market_row(df, t, side, risk=rnd.choice((4.0, 10.0, 25.0, 60.0)), tp2_r=rnd.choice((1.5, 3.0, 5.0)),
                               hold_bars=rnd.choice((6, 48, 480)), status=rnd.choice(("PENDING", "OPEN"))))
    for t, side, st in ((705, "BUY", "OPEN"), (712, "SELL", "PENDING"), (719, "BUY", "PENDING")):    # masih berjalan / baru terbit
        made.append(market_row(df, t, side, risk=400.0, status=st))
    live, now = live_feed(df)
    before = snapshot()
    OS.analyze_frame(live, SYM, MODE, None, now, True, None, 1.0, False, True)          # analisa penuh (pelacak lama)
    full, full_live = snapshot(), live_view()
    restore(before)
    assert OS.track_market_rows(live, SYM, MODE, now) == 0                               # pelacak harga
    light, light_live = snapshot(), live_view()
    assert light == full
    assert light_live == full_live and len(light_live) >= 2
    sts = {v[0] for v in light.values()}
    assert sts - {"PENDING", "OPEN"} and "OPEN" in sts, sts                              # kasus benar-benar bergerak (SL/TP/waktu) + berjalan


def test_price_tracker_covers_every_exit_like_the_engine():
    df = walk(720, 11)
    a = market_row(df, 400, "BUY", risk=3.0, tp2_r=5.0)                                   # SL sempit
    b = market_row(df, 420, "SELL", risk=3.0, tp2_r=5.0)
    c = market_row(df, 440, "BUY", risk=400.0, tp2_r=5.0, hold_bars=5)                   # batas waktu 5 bar sesudah isi
    d = market_row(df, 717, "BUY", risk=400.0, tp2_r=5.0)                                 # baru terisi: masih berjalan
    live, now = live_feed(df)
    OS.track_market_rows(live, SYM, MODE, now)
    r = rows()
    assert r[a]["status"] in ("SL", "TP1", "TP2") and r[b]["status"] in ("SL", "TP1", "TP2")
    assert r[c]["status"] == "TIME" and r[c]["note"].startswith("batas waktu")
    assert r[d]["status"] == "OPEN" and r[d]["key"] in OS.LIVE and OS.LIVE[r[d]["key"]]["status"] == "OPEN"
    for rid in (a, b, c):
        assert r[rid]["closed"] is not None and r[rid]["key"] not in OS.LIVE and r[rid]["plan"]["tracked"] == "jurnal"


def test_price_tracker_cancels_unfilled_market_order_when_market_closes():
    """Pasar tutup (>= 30 mnt tanpa bar baru, sumber segar) sebelum order market sempat terisi -> batal, sama dengan analisa penuh."""
    df = walk(720, 5)
    rid = market_row(df, 719, "BUY", risk=30.0)
    end = df.index[-1] + BAR
    now = end + pd.Timedelta(minutes=45)
    feed_at = now.tz_localize("UTC").timestamp() - 5
    before = snapshot()
    OS.analyze_frame(df, SYM, MODE, None, now, True, None, 1.0, False, True, feed_at)
    full = snapshot()
    restore(before)
    OS.track_market_rows(df, SYM, MODE, now, feed_at)
    assert snapshot() == full and rows()[rid]["status"] == "CANCEL" and rows()[rid]["note"].startswith("PASAR TUTUP")


def test_filled_order_is_not_reverted_by_older_data(monkeypatch):
    """Dua penulis jurnal dengan data berbeda umur: data lama (isi belum terlihat) tidak boleh mengembalikan OPEN -> PENDING
    (dulu order lalu "terisi" lagi dan notifikasi terisi terkirim dua kali)."""
    sent = []
    monkeypatch.setattr(notify, "signal_filled", lambda *a, **k: sent.append(a))
    df = walk(720, 8)
    rid = market_row(df, 700, "BUY", risk=400.0)
    new, n_new = live_feed(df)
    OS.track_market_rows(new, SYM, MODE, n_new)
    assert rows()[rid]["status"] == "OPEN" and len(sent) == 1
    keep = snapshot()
    old, n_old = live_feed(df.iloc[:701])                                                   # data sebelum bar isi tutup
    OS.track_market_rows(old, SYM, MODE, n_old)
    OS.analyze_frame(old, SYM, MODE, None, n_old, True, None, 1.0, False, True)
    assert snapshot() == keep
    OS.track_market_rows(new, SYM, MODE, n_new)
    assert rows()[rid]["status"] == "OPEN" and len(sent) == 1


# --------------------------------------------------------------------------------- runner: tanpa analisa penuh
def _feed_patch(monkeypatch, df, now):
    async def ohlcv(y, period, interval):
        return df
    ohlcv.peek = lambda *a: (df, now.tz_localize("UTC").timestamp())
    monkeypatch.setattr(yahoo, "ohlcv", ohlcv)
    monkeypatch.setattr(MK, "_now", lambda t=None: pd.Timestamp(now) if t is None else pd.Timestamp(t))


async def test_runner_tracks_combo_market_orders_without_full_analysis(monkeypatch):
    calls = []

    async def heavy(*a, **k):
        calls.append(a)
        await asyncio.sleep(3600)                                                           # analisa penuh tertahan
    monkeypatch.setattr(OS, "analyze", heavy)
    df = walk(720, 9)
    rid = market_row(df, 600, "BUY", risk=1.0, status="OPEN")                               # SL 1 poin: pasti tersentuh
    live, now = live_feed(df)
    _feed_patch(monkeypatch, live, now)
    await asyncio.wait_for(runner.track_one(), 30)
    r = rows()[rid]
    assert r["status"] in ("SL", "TP1", "TP2") and r["closed"] is not None and not calls


async def test_runner_still_runs_full_analysis_for_legacy_limit_rows(monkeypatch):
    calls = []

    async def heavy(sym, mode, **k):
        calls.append((sym, mode, k.get("combo")))
    monkeypatch.setattr(OS, "analyze", heavy)
    df = walk(720, 10)
    market_row(df, 650, "BUY", risk=400.0)
    plan = dict(E1=5000.0, E2=4990.0, SL=4950.0, TP1=5050.0, TP2=5100.0, atr=10.0, created_ts=ts(df, 660), expiry_bars=8, digits=2, tf="H1",
                tf_minutes=60, strategy="combo", invalidation=None)
    J.create(f"K|B|B|{ts(df, 660)}|5000.00000300", SYM, MODE, "B", "BUY", str(df.index[660]), plan)   # limit KOMBINASI versi lama
    live, now = live_feed(df)
    _feed_patch(monkeypatch, live, now)
    await runner.track_one()
    assert calls == [(SYM, MODE, True)]


# --------------------------------------------------------------------------------- fundamental dibatasi waktunya
async def test_fundamentals_wait_is_capped_and_last_result_reused(monkeypatch):
    gate = asyncio.Event()
    n = []

    async def gather(sym, mode):
        n.append(sym)
        await gate.wait()
        return dict(score=0.5, block=None, drivers=[], note="ok")
    monkeypatch.setattr(fundamental, "gather", gather)
    monkeypatch.setattr(OS, "FUND_TIMEOUT", 0.05)
    with pytest.raises(asyncio.TimeoutError):
        await OS._fund(SYM, MODE)                                                           # belum ada hasil sama sekali
    with pytest.raises(asyncio.TimeoutError):
        await OS._fund(SYM, MODE)
    assert len(n) == 1                                                                      # satu pengambilan di latar, tidak menumpuk
    gate.set()
    await asyncio.sleep(0.01)
    assert (await OS._fund(SYM, MODE))["note"] == "ok" and len(n) == 2
    gate.clear()
    got = await OS._fund(SYM, MODE)                                                         # pengambilan baru menggantung
    assert got["note"] == "ok" and len(n) == 3
    monkeypatch.setattr(OS, "FUND_KEEP", 0)
    await asyncio.sleep(0.01)
    with pytest.raises(asyncio.TimeoutError):
        await OS._fund(SYM, MODE)                                                           # hasil terlalu lama: tidak dipakai
    gate.set()


async def test_analysis_finishes_when_fundamentals_hang(monkeypatch):
    async def gather(sym, mode):
        await asyncio.sleep(3600)
    monkeypatch.setattr(fundamental, "gather", gather)
    monkeypatch.setattr(OS, "FUND_TIMEOUT", 0.1)
    df = walk(720, 12)
    live, now = live_feed(df)
    d1 = live.resample("1D").agg(dict(o="first", h="max", l="min", c="last", v="sum")).dropna()

    async def ohlcv(y, period, interval):
        return d1 if interval == "1d" else live
    ohlcv.peek = lambda *a: (None, now.tz_localize("UTC").timestamp())
    monkeypatch.setattr(yahoo, "ohlcv", ohlcv)
    monkeypatch.setattr(MK, "_now", lambda t=None: pd.Timestamp(now) if t is None else pd.Timestamp(t))
    out = await asyncio.wait_for(OS.analyze(SYM, MODE, issue=False, combo=True), 60)
    assert out["symbol"] == SYM and out["strategy"] == "combo"


# --------------------------------------------------------------------------------- bar final saat sumber gagal
def test_partial_bar_is_not_final_when_the_feed_is_stale():
    idx = pd.date_range("2026-03-02 10:00", periods=10, freq="5min")                       # bar terakhir 10:45 (setengah jadi saat diambil 10:47)
    df = pd.DataFrame({"o": 1.0, "h": 1.0, "l": 1.0, "c": 1.0, "v": 0.0}, index=idx)
    fetched = pd.Timestamp("2026-03-02 10:47").tz_localize("UTC").timestamp()
    late = "2026-03-02 11:30"                                                               # sumber gagal sejak 10:47
    assert MK.final_bars(df, 5, late).index[-1] == pd.Timestamp("2026-03-02 10:45")         # tanpa waktu ambil: aturan lama
    assert MK.final_bars(df, 5, late, feed_at=fetched).index[-1] == pd.Timestamp("2026-03-02 10:40")
    fresh = pd.Timestamp("2026-03-02 11:29").tz_localize("UTC").timestamp()
    assert MK.final_bars(df, 5, late, feed_at=fresh).index[-1] == pd.Timestamp("2026-03-02 10:45")   # sumber segar: tidak berubah
    assert MK.final_bars(df, 5, "2026-03-02 10:51", feed_at=fresh).index[-1] == pd.Timestamp("2026-03-02 10:40")


# --------------------------------------------------------------------------------- katalis: antrean jalur CPU
async def test_catalyst_async_reuses_a_recent_result(monkeypatch):
    built = []
    monkeypatch.setattr(catalyst, "_build", lambda hours: built.append(hours) or [dict(id="x")])
    catalyst._memo.update(key=None, at=0.0, val=None)
    monkeypatch.setitem(N._state, "last_fetch", 1)
    assert await catalyst.build_async() == [dict(id="x")] and len(built) == 1
    monkeypatch.setitem(N._state, "last_fetch", 2)                                         # feed cepat diperiksa tiap 3 dtk
    await catalyst.build_async()
    assert len(built) == 1
    catalyst._memo["at"] -= catalyst.MEMO_MIN_SEC + 1
    await catalyst.build_async()
    assert len(built) == 2
    monkeypatch.setitem(N._state, "last_fetch", 3)
    catalyst.build()                                                                        # pemanggil sinkron: aturan memo lama
    assert len(built) == 3
    catalyst._memo.update(key=None, at=0.0, val=None)
