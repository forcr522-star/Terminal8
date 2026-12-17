"""Data untuk menu SIGNAL tampilan baru (chart live + list pair + order terbuka / limit / tertutup).

Dipakai oleh admin DAN user, jadi di sini TIDAK ADA isi analisa bot (suara 10 metode, alasan, fundamental, quant) — hanya yang boleh dilihat user:
daftar pair yang dianalisa, harga, chart, dan order (entry, SL, TP, arah, RR).

Kecepatan menu: chart & kutipan harga diambil dari data yang SUDAH tersimpan (stale-while-revalidate) lalu diperbarui di latar,
sehingga membuka menu SIGNAL / memilih pair tidak menunggu unduhan Yahoo. Order selalu dibaca langsung dari database.

Tab order:
  LIMIT    = order menunggu entry (PENDING)
  TERBUKA  = posisi berjalan (OPEN) — termasuk limit yang entry-nya SUDAH tersentuh di bar yang masih berjalan (ditandai
             "sementara"; jurnal & statistik baru final saat bar tutup, aturan konservatif tanpa repaint)
  TERTUTUP = hasil akhir (TP/SL/waktu habis/batal)
Order strategi lain (STRATEGI ONE saat 10 METODE aktif, dan sebaliknya) tetap tampil di tab yang sama dengan lencana strateginya,
karena pelacak order memantau keduanya terus."""
import asyncio
import time

import pandas as pd

from ..providers import yahoo
from ..universe import BY_SYM
from . import control, journal, runner, service
from .config import MODES

CHART_PERIOD = {"scalp": "7d", "intraday": "60d", "swing": "2y"}   # cukup untuk chart + order yang masih hidup
CHART_BARS = 220
CLOSED_SHOWN = 150
# Hanya bila BELUM PERNAH ada data sama sekali, board menunggu sumber paling lama sekian detik (order tidak ikut tertahan).
CHART_WAIT = 6.0
QUOTE_WAIT = 3.0
STATUS_TXT = {"TP1": "TP1 tercapai", "TP2": "TP2 tercapai", "TPMAX": "TP MAX tercapai", "SL": "Kena SL", "TIME": "Ditutup (waktu habis)",
              "EXPIRED": "Batal (tidak terisi)", "MISSED": "Batal (TP1 tersentuh)", "PENDING": "Menunggu entry", "OPEN": "Berjalan"}
CANCELLED = ("EXPIRED", "MISSED")
FILLED = ("OPEN", "TP1", "TP2", "TPMAX", "SL", "TIME")
STRATEGY_LABEL = {"multi": "10M", "one": "ONE", "combo": "KOMBO"}


def _epoch(ts):
    return int(pd.Timestamp(ts).timestamp())


def _num(v, nd):
    return None if v is None else round(float(v), nd)


# ------------------------------------------------------------------------------------------------ data tersimpan dulu
_pending = {}


def _swallow(f):
    if not f.cancelled():
        f.exception()


def shared(key, make):
    """Satu pengambilan per kunci (permintaan serentak berbagi satu future; future dari event loop lain diabaikan)."""
    loop = asyncio.get_running_loop()
    f = _pending.get(key)
    if f is None or f.done() or f.get_loop() is not loop:
        f = asyncio.ensure_future(make())
        _pending[key] = f
        f.add_done_callback(_swallow)
        f.add_done_callback(lambda done, k=key: _pending.pop(k, None) if _pending.get(k) is done else None)
    return f


def _peek(fn, *args):
    p = getattr(fn, "peek", None)
    if p is None:
        return None, None
    try:
        return p(*args)
    except Exception:
        return None, None


async def quotes(assets):
    """Kutipan harga list pair: yang tersimpan langsung dipakai (berapa pun umurnya) + pembaruan latar."""
    if not assets:
        return {}
    ys = tuple(a["y"] for a in assets)
    q, ts = _peek(yahoo.quotes, ys)
    if q:
        if time.time() - ts >= getattr(yahoo.quotes, "_ttl", 60):
            shared(("quotes", ys), lambda: yahoo.quotes(ys))
        return q
    try:
        return await asyncio.wait_for(asyncio.shield(shared(("quotes", ys), lambda: yahoo.quotes(ys))), QUOTE_WAIT) or {}
    except Exception:
        return {}


async def frame(a, mode):
    """OHLCV chart -> (df, stale). Urutan: chart live tersimpan -> data analisa bot (periode lebih panjang, sudah diunduh
    pelacak/analisa) -> unduh (maks. CHART_WAIT dtk). stale=True: data lama ditampilkan sementara versi baru diambil di latar."""
    cfg = MODES[mode]
    args = (a["y"], CHART_PERIOD[mode], cfg["yf_interval"])
    if getattr(yahoo.live_ohlcv, "peek", None) is None:            # sumber diganti (pengujian): perilaku lama
        return await yahoo.live_ohlcv(*args), False
    df, ts = _peek(yahoo.live_ohlcv, *args)
    if df is not None and len(df):
        if time.time() - ts < getattr(yahoo.live_ohlcv, "_ttl", 10):
            return df, False
        shared(("live",) + args, lambda: yahoo.live_ohlcv(*args))
        return df, True
    fut = shared(("live",) + args, lambda: yahoo.live_ohlcv(*args))
    alt, _ = _peek(yahoo.ohlcv, a["y"], cfg["yf_period"], cfg["yf_interval"])
    if alt is not None and len(alt):
        return alt.iloc[-max(3 * CHART_BARS, 600):], True
    try:
        return await asyncio.wait_for(asyncio.shield(fut), CHART_WAIT), False
    except asyncio.TimeoutError:
        return None, True


async def warm(pairs=None, mode=None, concurrency=2):
    """Isi cache chart semua pair terpilih (sekali setelah muat-awal) supaya kunjungan pertama ke menu SIGNAL langsung tampil."""
    c = control.get()
    mode = mode or c["mode"]
    assets = [BY_SYM[s.upper()] for s in (pairs or c["pairs"]) if s.upper() in BY_SYM]
    cfg = MODES[mode]
    sem = asyncio.Semaphore(max(1, concurrency))

    async def one(a):
        args = (a["y"], CHART_PERIOD[mode], cfg["yf_interval"])
        async with sem:
            try:
                await shared(("live",) + args, lambda: yahoo.live_ohlcv(*args))
            except Exception:
                pass
    await quotes(assets)
    await asyncio.gather(*[one(a) for a in assets])
    return len(assets)


async def warm_loop(first=30):
    await asyncio.sleep(first)
    try:
        from .. import preload
        await preload.wait_done(600)
    except Exception:
        pass
    try:
        await warm()
    except Exception:
        pass


# ------------------------------------------------------------------------------------------------ order
def _prov_text(db_status, pv):
    if db_status == "PENDING" and pv == "OPEN":
        return "Entry tersentuh di bar berjalan · dikonfirmasi saat bar tutup"
    if db_status == "PENDING" and pv in FILLED:
        return f"Terisi lalu {STATUS_TXT.get(pv, pv).lower()} di bar berjalan · final saat bar tutup"
    return f"{STATUS_TXT.get(pv, pv)} di bar berjalan · final saat bar tutup"


def order_out(row, live=None):
    """Satu order untuk tabel & chart. SL = 1R; TP = kelipatan R (rr).
    live['status'] = keadaan sementara pada data terbaru (termasuk bar berjalan): limit yang entry-nya sudah tersentuh
    ditampilkan sebagai posisi berjalan (tab TERBUKA) dengan keterangan "sementara"."""
    pl = row["plan"]
    mode = row["mode"]
    cfg = MODES.get(mode, MODES["intraday"])
    e, sl = float(pl["entry"]), float(pl["sl"])
    risk = abs(e - sl)
    nd = service.digits(e)
    d = int(pl["d"])
    rr = [round(abs(float(t) - e) / risk, 2) if risk > 0 else None for t in pl["tp"]]
    live = live or {}
    db_status = status = row["status"]
    pv = live.get("status")
    prov = None
    if status in ("PENDING", "OPEN") and pv and pv != status:
        prov = _prov_text(status, pv)
        if status == "PENDING" and pv in FILLED:
            status = "OPEN"
    issued = _epoch(row["bar_ts"]) + cfg["minutes"] * 60
    out = dict(id=row["id"], sym=row["sym"], name=(BY_SYM.get(row["sym"].upper()) or {}).get("name", row["sym"]), digits=nd, mode=mode, tf=cfg["tf"], side="LONG" if d > 0 else "SHORT",
               kind=("BUY LIMIT" if d > 0 else "SELL LIMIT") if status == "PENDING" else ("BUY" if d > 0 else "SELL"),
               entry=_num(e, nd), sl=_num(sl, nd), tp=[_num(t, nd) for t in pl["tp"]], rr=rr, risk=_num(risk, nd), weights=list(pl.get("w") or []),
               status=status, db_status=db_status, prov=prov, status_txt=STATUS_TXT.get(status, status), be=bool(row.get("be")), created=row["created"], closed=row["closed"],
               issued=issued, expiry_bars=pl.get("expiry"), max_hold=pl.get("max_hold"), tf_minutes=cfg["minutes"], strategy="multi", strategy_label=STRATEGY_LABEL["multi"])
    if db_status in ("PENDING", "OPEN"):
        out.update(price=_num(live.get("price"), nd), hits=live.get("hits", 0), sl_now=_num(live.get("sl_now", sl), nd), r=_num(live.get("r_total"), 2) if live else None,
                   r_real=_num(live.get("r_real"), 2) if live else None, fill_ts=live.get("fill_ts"), live_at=live.get("asof"))
        if status == "PENDING" and live.get("price") is not None and risk > 0:
            out["dist_r"] = round(abs(live["price"] - e) / risk, 2)
    else:
        out.update(hits=row.get("tp_hits", 0), r=None if status in CANCELLED else round(float(row["r"]), 2))
        note = row.get("note") or ""
        if status in CANCELLED and note.startswith("PASAR TUTUP"):  # limit dibatalkan karena pasar tutup (signals/market)
            out.update(status_txt="Batal (pasar tutup)", reason=note)
    return out


def from_one(o):
    """Order STRATEGI ONE dalam format kolom tabel 10 METODE (dipakai saat 10 METODE aktif)."""
    rr = list(o.get("rr") or [None, None])[:2] + [None]
    st = o.get("strategy") or "one"
    return dict(o, entry=o.get("E1"), sl=o.get("SL"), tp=[o.get("TP1"), o.get("TP2"), None], rr=rr, hits=1 if o.get("tp1_done") else 0, be=True,
                strategy=st, strategy_label=STRATEGY_LABEL.get(st, "ONE"))


def _closed_key(o):
    return -(o.get("closed") or o.get("created") or 0)


def one_orders(quotes_map):
    """Order STRATEGI ONE yang masih aktif + riwayatnya (dipakai board 10 METODE). Tidak pernah melempar error."""
    try:
        from .one import board as one_board
        return one_board.orders(quotes_map)
    except Exception:
        return [], [], []


async def chart(sym, mode, be):
    """Chart live satu pair: candle terbaru (bar yang sedang berjalan ikut), harga sekarang, dan order aktif pair itu pada gaya ini.
    Mengembalikan (chart|None, live order|None, stale)."""
    a = BY_SYM[sym.upper()]
    cfg = MODES[mode]
    df, stale = await frame(a, mode)
    if df is None:
        return None, None, True
    if len(df) == 0:
        raise ValueError(f"data harga {a['sym']} tidak tersedia dari sumber")
    price = float(df["c"].iloc[-1])
    nd = service.digits(price)
    tail = df.iloc[-CHART_BARS:]
    candles = [[_epoch(t), _num(o, nd), _num(h, nd), _num(l, nd), _num(c, nd)] for t, o, h, l, c in zip(tail.index, tail["o"].values, tail["h"].values, tail["l"].values, tail["c"].values)]
    prev = float(df["c"].iloc[-2]) if len(df) > 1 else price
    out = dict(symbol=a["sym"], name=a["name"], tf=cfg["tf"], minutes=cfg["minutes"], digits=nd, price=_num(price, nd), prev=_num(prev, nd), candles=candles,
               asof=_epoch(df.index[-1]), order=None, stale=bool(stale))
    act = journal.active(a["sym"], mode)
    live = None
    if act:
        _label, res, live = service.live_state(act, df, be)
        if res is None:                      # bar order di luar data chart: pakai keadaan dari pelacak (bukan dianggap batal)
            live = runner.LIVE.get(act["id"])
        out["order"] = order_out(act, live)
    return out, live, stale


async def build(symbol=""):
    ctl = control.get()
    if ctl.get("strategy") in ("one", "combo"):
        from .one import board as one_board
        return await one_board.build(symbol)
    mode, be = ctl["mode"], ctl["be"]
    cfg = MODES[mode]
    assets = [BY_SYM[s.upper()] for s in ctl["pairs"] if s.upper() in BY_SYM]
    syms = [a["sym"] for a in assets]
    want = BY_SYM.get(str(symbol).strip().upper(), {}).get("sym")
    sel = want if want in syms else (syms[0] if syms else None)
    qt = asyncio.ensure_future(quotes(assets))
    ch, ch_live, err, stale = None, None, None, False
    if sel:
        try:
            ch, ch_live, stale = await chart(sel, mode, be)
        except Exception as exc:
            err = f"{type(exc).__name__}: {str(exc)[:160]}"
    try:
        qmap = await qt
    except Exception:
        qmap = {}
    rows = journal.recent(2000)
    opens, limits, closed = [], [], []
    marks = {}

    def mark(o, tab):
        m = marks.setdefault(o["sym"], dict(open=0, limit=0, side=o["side"]))
        m[tab] += 1
        if tab == "open":
            m["side"] = o["side"]

    for r in rows:
        st = r["status"]
        if st in ("PENDING", "OPEN"):
            live = runner.LIVE.get(r["id"])
            if ch_live is not None and ch and ch.get("order") and ch["order"]["id"] == r["id"]:
                live = ch_live
            o = order_out(r, live)
            if o["price"] is None:
                q = qmap.get((BY_SYM.get(r["sym"].upper()) or {}).get("y"))
                if q and q.get("price") is not None:
                    o["price"] = _num(q["price"], o["digits"])
            tab = "limit" if o["status"] == "PENDING" else "open"
            (limits if tab == "limit" else opens).append(o)
            mark(o, tab)
        elif len(closed) < CLOSED_SHOWN:
            closed.append(order_out(r))
    o_open, o_limit, o_closed = one_orders(qmap)
    for o in o_open:
        opens.append(from_one(o))
        mark(o, "open")
    for o in o_limit:
        limits.append(from_one(o))
        mark(o, "limit")
    if o_closed:
        closed = sorted(closed + [from_one(o) for o in o_closed], key=_closed_key)[:CLOSED_SHOWN]
    done = [r for r in rows if r["status"] in ("TP1", "TP2", "TPMAX", "SL", "TIME")]
    # Metrik jujur: "menang" = R bersih POSITIF, bukan sekadar TP1 tersentuh (TP1 lalu sisa kena SL bisa negatif).
    wins = [r for r in done if float(r["r"]) > 0]
    sum_r = sum(float(r["r"]) for r in done)
    cancelled = sum(1 for r in rows if r["status"] in CANCELLED)
    stats = dict(n=len(done), win=(len(wins) / len(done)) if done else None, sum_r=round(sum_r, 2), avg_r=round(sum_r / len(done), 2) if done else None,
                 float_r=round(sum((o["r"] or 0.0) for o in opens), 2), cancelled=cancelled,
                 fill_rate=round(len(done) / (len(done) + cancelled), 3) if (len(done) + cancelled) else None, strategy="multi")
    pairs = []
    for a in assets:
        q = qmap.get(a["y"]) or {}
        price = q.get("price")
        if ch and a["sym"] == sel:
            price = ch["price"]
        m = marks.get(a["sym"])
        pairs.append(dict(sym=a["sym"], name=a["name"], cls=a["cls"], price=price, pct=q.get("pct"), digits=service.digits(price) if price else 5, open=m["open"] if m else 0,
                          limit=m["limit"] if m else 0, side=m["side"] if m else None))
    return dict(now=int(time.time()), mode=mode, mode_label=cfg["label"], tf=cfg["tf"], symbol=sel, pairs=pairs, chart=ch, chart_error=err,
                stale=bool(stale or (sel and ch is None and not err)), orders=dict(open=opens, limit=limits, closed=closed, stats=stats), bot=runner.bot_summary())
