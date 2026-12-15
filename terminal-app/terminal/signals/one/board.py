"""Menu SIGNAL saat strategi ONE aktif (admin & user): list pair, chart live, order ONE terbuka / limit / tertutup.
Sama seperti board 10 metode: TIDAK memuat isi analisa (zona, struktur, checklist) - itu hanya di signal/detail (admin).
Chart & harga diambil dari data tersimpan dulu (lihat signals/board.py); order 10 METODE yang masih aktif ikut tampil."""
import asyncio
import time

from ...universe import BY_SYM
from .. import control
from ..board import CHART_BARS, CLOSED_SHOWN, STRATEGY_LABEL, _epoch, _num, _closed_key, frame, quotes
from ..config import MODES
from . import journal as J, service as OS

STATUS_TXT = {"TP2": "TP2 tercapai", "TP1": "TP1 lalu breakeven", "SL": "Kena SL", "TIME": "Ditutup (batas waktu)", "CANCEL": "Dibatalkan",
              "EXPIRED": "Batal (tidak terisi 36 bar)", "MISSED": "Batal (TP1 tersentuh lebih dulu)", "PENDING": "Menunggu E1/E2", "OPEN": "Berjalan"}
# Alasan pembatalan ditulis di kolom Status (dulu hanya "Dibatalkan" + tooltip -> di HP terlihat "batal tanpa alasan").
CANCEL_TXT = (("PASAR TUTUP", "Batal: pasar tutup"), ("C1", "Batal: tidak terisi sampai kedaluwarsa"), ("C2", "Batal: TP1 tersentuh sebelum entry"),
              ("C3", "Batal: harga tembus SL sebelum entry"), ("C4", "Batal: level invalidasi ditembus"), ("C5", "Batal: BOS berlawanan arah"),
              ("C6", "Batal: pivot setup berganti (high/low baru)"))


def status_text(status, reason):
    if status in J.CANCELLED and reason:
        for code, txt in CANCEL_TXT:
            if str(reason).startswith(code):
                return txt
    return STATUS_TXT.get(status, status)
PROV_TXT = {"OPEN": "E1 tersentuh di bar berjalan · dikonfirmasi saat bar tutup", "SL": "SL tersentuh di bar berjalan · final saat bar tutup",
            "BE": "SL breakeven tersentuh di bar berjalan · final saat bar tutup", "TP2": "TP2 tersentuh di bar berjalan · final saat bar tutup",
            "MKT": "order market terisi di open bar berjalan · dikonfirmasi saat bar tutup"}


def _row_out(r, quotes_map):
    """summary_row + keadaan sementara bar berjalan (LIVE['prov']): limit yang E1-nya tersentuh -> tab TERBUKA."""
    o = OS.summary_row(r)
    st = r["status"]
    if st in J.ACTIVE:
        if o.get("price") is None:
            q = (quotes_map or {}).get((BY_SYM.get(r["sym"].upper()) or {}).get("y"))
            if q and q.get("price") is not None:
                o["price"] = _num(q["price"], o["digits"])
        pv = (OS.LIVE.get(r["key"]) or {}).get("prov")
        o["db_status"] = st
        if pv:
            o["prov"] = PROV_TXT.get(pv, pv) if not (pv == "OPEN" and o.get("entry") == "market") else PROV_TXT["MKT"]
            if st == "PENDING" and pv == "OPEN":
                o["status"] = "OPEN"
                o["kind"] = "BUY" if o["side"] == "LONG" else "SELL"
                o.pop("dist_r", None)
    o["status_txt"] = status_text(o["status"], o.get("reason"))
    st_ = o.get("strategy") or "one"
    o["strategy"], o["strategy_label"] = st_, STRATEGY_LABEL.get(st_, "ONE")
    return o


def orders(quotes_map=None, rows=None):
    """(terbuka, limit, tertutup) order ONE dalam format tabel ONE. Dipakai board ONE dan board 10 METODE."""
    rows = J.recent(2000) if rows is None else rows
    opens, limits, closed = [], [], []
    for r in rows:
        if r["status"] in J.ACTIVE:
            o = _row_out(r, quotes_map)
            (limits if o["status"] == "PENDING" else opens).append(o)
        elif len(closed) < CLOSED_SHOWN:
            closed.append(_row_out(r, quotes_map))
    return opens, limits, closed


def from_multi(o):
    """Order 10 METODE dalam format kolom tabel ONE (dipakai saat STRATEGI ONE aktif)."""
    rr = list(o.get("rr") or [None, None])
    return dict(o, E1=o.get("entry"), E2=None, SL=o.get("sl"), TP1=(o.get("tp") or [None])[0], TP2=(o.get("tp") or [None, None])[1], rr=rr[:2],
                type=STRATEGY_LABEL["multi"], lots=None, tp1_done=(o.get("hits") or 0) >= 1, e2_filled=False, reentry_no=None, reason=o.get("prov"))


def multi_orders(quotes_map):
    """Order 10 METODE yang masih aktif + riwayatnya (dipakai board ONE). Tidak pernah melempar error."""
    try:
        from .. import board as mb, journal as MJ, runner
        opens, limits, closed = [], [], []
        for r in MJ.recent(2000):
            if r["status"] in ("PENDING", "OPEN"):
                o = mb.order_out(r, runner.LIVE.get(r["id"]))
                if o["price"] is None:
                    q = (quotes_map or {}).get((BY_SYM.get(r["sym"].upper()) or {}).get("y"))
                    if q and q.get("price") is not None:
                        o["price"] = _num(q["price"], o["digits"])
                (limits if o["status"] == "PENDING" else opens).append(from_multi(o))
            elif len(closed) < CLOSED_SHOWN:
                closed.append(from_multi(mb.order_out(r)))
        return opens, limits, closed
    except Exception:
        return [], [], []


async def chart(sym, mode):
    a = BY_SYM[sym.upper()]
    cfg = MODES[mode]
    df, stale = await frame(a, mode)
    if df is None:
        return None, True
    if len(df) == 0:
        raise ValueError(f"data harga {a['sym']} tidak tersedia dari sumber")
    price = float(df["c"].iloc[-1])
    nd = OS.digits(price)
    tail = df.iloc[-CHART_BARS:]
    candles = [[_epoch(t), _num(o, nd), _num(h, nd), _num(l, nd), _num(c, nd)] for t, o, h, l, c in zip(tail.index, tail["o"].values, tail["h"].values, tail["l"].values, tail["c"].values)]
    prev = float(df["c"].iloc[-2]) if len(df) > 1 else price
    act = [r for r in J.active_all(a["sym"]) if r["mode"] == mode]
    orders_ = [_row_out(r, None) for r in act]
    for o in orders_:
        if o.get("price") is None:
            o["price"] = _num(price, nd)
    return dict(symbol=a["sym"], name=a["name"], tf=cfg["tf"], minutes=cfg["minutes"], digits=nd, price=_num(price, nd), prev=_num(prev, nd),
                candles=candles, asof=_epoch(df.index[-1]), orders=orders_, order=orders_[-1] if orders_ else None, stale=bool(stale)), stale


def _bot():
    """Status kerja bot untuk tabel order kosong (admin & user, tanpa isi analisa) + jam entry."""
    from .. import runner
    from .params import PARAMS
    try:
        b = runner.bot_summary()
    except Exception:
        return None
    if PARAMS.get("Session_Filter"):
        s, e, tz = PARAMS["Session_Start_Min"], PARAMS["Session_End_Min"], PARAMS["Session_TZ_Hours"]
        b["session"] = f"entry baru {s // 60:02d}:{s % 60:02d}-{e // 60:02d}:{e % 60:02d} UTC{tz:+d}, order berjalan dipantau 24 jam"
    return b


async def build(symbol=""):
    ctl = control.get()
    mode = ctl["mode"]
    cfg = MODES[mode]
    assets = [BY_SYM[s.upper()] for s in ctl["pairs"] if s.upper() in BY_SYM]
    syms = [a["sym"] for a in assets]
    want = BY_SYM.get(str(symbol).strip().upper(), {}).get("sym")
    sel = want if want in syms else (syms[0] if syms else None)
    qt = asyncio.ensure_future(quotes(assets))
    ch, err, stale = None, None, False
    if sel:
        try:
            ch, stale = await chart(sel, mode)
        except Exception as exc:
            err = f"{type(exc).__name__}: {str(exc)[:160]}"
    try:
        qmap = await qt
    except Exception:
        qmap = {}
    opens, limits, closed = orders(qmap)
    m_open, m_limit, m_closed = multi_orders(qmap)
    opens += m_open
    limits += m_limit
    if m_closed:
        closed = sorted(closed + m_closed, key=_closed_key)[:CLOSED_SHOWN]
    marks = {}
    for tab, lst in (("open", opens), ("limit", limits)):
        for o in lst:
            m = marks.setdefault(o["sym"], dict(open=0, limit=0, side=o["side"], type=o.get("type")))
            m[tab] += 1
            if tab == "open":
                m["side"], m["type"] = o["side"], o.get("type")
    st = J.stats()
    stats = dict(n=st["n"], win=st["win"], sum_r=round(st["sum_r"], 2), avg_r=round(st["avg_r"], 2) if st["avg_r"] is not None else None,
                 float_r=round(sum((o.get("r") or 0.0) for o in opens), 2), cancelled=st["signals"] - st["n"],
                 fill_rate=round(st["fill_rate"], 3) if st["fill_rate"] is not None else None, by_type=st["by_type"], strategy=ctl.get("strategy", "one"))
    from .. import runner
    ov = {o["sym"]: o for o in runner.overview()}
    pairs = []
    for a in assets:
        q = qmap.get(a["y"]) or {}
        price = ch["price"] if ch and a["sym"] == sel else q.get("price")
        m = marks.get(a["sym"])
        o = ov.get(a["sym"]) or {}
        fr = bool(o.get("fresh"))          # ringkasan analisa terbaru (admin & user): arah konsensus, tren struktur, setup
        pairs.append(dict(sym=a["sym"], name=a["name"], cls=a["cls"], price=price, pct=q.get("pct"), digits=OS.digits(price) if price else 5,
                          open=m["open"] if m else 0, limit=m["limit"] if m else 0, side=m["side"] if m else None, type=m["type"] if m else None,
                          dom=o.get("dom") if fr else None, combo=o.get("combo") if fr else None, trend=o.get("trend") if fr else None,
                          setup=o.get("one") if fr else None, shock=o.get("shock")))
    strat = ctl.get("strategy") if ctl.get("strategy") in ("one", "combo") else "one"
    return dict(strategy=strat, now=int(time.time()), mode=mode, mode_label=cfg["label"], tf=cfg["tf"], symbol=sel, pairs=pairs, chart=ch, chart_error=err,
                stale=bool(stale or (sel and ch is None and not err)), orders=dict(open=opens, limit=limits, closed=closed, stats=stats), bot=_bot())
