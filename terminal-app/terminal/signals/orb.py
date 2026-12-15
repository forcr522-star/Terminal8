"""STRATEGI KOMBINASI v4 = KOMBINASI (10 METODE + STRATEGI ONE) digabung dengan ORB (opening range breakout, riset MT5 pemilik).
Cara kerja & setelan strategi TIDAK ditampilkan di website / README (rahasia pemilik).

Semua keputusan diambil pada bar TERTUTUP; tidak ada data masa depan dan tidak ada repaint:
  1. GERBANG TREN D1 - empat suara dari bar D1 yang SUDAH tutup sebelum waktu keputusan (bar D1 dipakai mulai tanggal
     bar + 1 hari): (a) arah konsensus 10 METODE pada D1 (signals/combo, setelan swing), (b) arah HTF mingguan (minggu
     tutup), (c) tren EMA20/EMA50 D1, (d) momentum 12 bulan (close vs close 250 bar D1 sebelumnya).
     Arah gerbang = +1/-1 bila minimal `agree` dari 4 suara searah, selain itu 0 (tidak trading).
  2. ARAH PER KELAS ASET (uji 10 tahun, lihat CONFIG): indeks, komoditas, kripto hanya BUY - SELL searah tren pun rugi di
     semua kelas & periode uji; obligasi (yield) dua arah; FX tidak diperdagangkan (ribuan varian, tidak ada edge); indeks
     tunai Eropa (NOT_TRADED) juga tidak - uji walk-forward: rugi di in-sample 2016-2022 (M5/H1) dan tetap rugi di
     out-of-sample 2023-2026 di ketiga gaya (korelasi hasil per simbol IS vs OOS lemah, jadi yang dipakai aturan kelompok,
     bukan pilihan per simbol).
  3. FILTER KONSENSUS GAYA (`mode_filter`): konsensus 10 METODE pada timeframe gaya tidak berlawanan ("soft") / searah
     ("strict") / tidak dipakai (None).
  4. PEMICU ORB - M5/H1: range pembukaan sesi (bar yang MULAI di [buka, buka + or_min) waktu lokal bursa / sesi utama
     aset); sinyal = close pertama di luar range pada bar yang mulai sebelum buka + or_min + win_min (maks. 1 per arah,
     `max_per_day` per sesi per hari). D1: range = `or_n` bar D1 pertama tiap minggu/bulan, sinyal sampai bar ke-`cut`.
  5. ORDER - siklus STRATEGI ONE (signals/one/engine, setup "O"): entry MARKET di open bar berikutnya; SL = yang lebih
     jauh dari sisi seberang range dan k x ATR D1; TP1 = tp1 x R (50% ditutup, sisa SL ke breakeven + 0,05 ATR), TP2 =
     tp2 x R; batas waktu `hold_d` hari (ditutup di close bar terakhir sebelum batas). Satu posisi per pair (K3).
"""
import threading
from collections import OrderedDict

import numpy as np
import pandas as pd

from .config import MODES

# sesi: zona waktu bursa + menit buka lokal
ANCH = {"london": ("Europe/London", 480), "ny8": ("America/New_York", 480), "ny": ("America/New_York", 570), "tokyo": ("Asia/Tokyo", 540),
        "cet": ("Europe/Berlin", 540), "sydney": ("Australia/Sydney", 600), "hk": ("Asia/Hong_Kong", 570), "utc0": ("UTC", 0),
        "shanghai": ("Asia/Shanghai", 570), "seoul": ("Asia/Seoul", 540), "taipei": ("Asia/Taipei", 540), "india": ("Asia/Kolkata", 555),
        "auckland": ("Pacific/Auckland", 600), "jakarta": ("Asia/Jakarta", 540), "saopaulo": ("America/Sao_Paulo", 600),
        "singapore": ("Asia/Singapore", 540)}
SESS_SYM = {"US500": ("ny",), "US100": ("ny",), "US30": ("ny",), "US2000": ("ny",), "IXIC": ("ny",), "TSX": ("ny",), "DAX30": ("cet",),
            "CAC40": ("cet",), "EU50": ("cet",), "CH20": ("cet",), "AEX": ("cet",), "IBEX35": ("cet",), "FTSE100": ("london",),
            "Nikkei225": ("tokyo",), "HK50": ("hk",), "SSEC": ("shanghai",), "CSI300": ("shanghai",), "CSI1000": ("shanghai",),
            "KOSPI": ("seoul",), "TWII": ("taipei",), "SENSEX": ("india",), "NIFTY50": ("india",), "ASX200": ("sydney",),
            "NZ50": ("auckland",), "IDX Composite": ("jakarta",), "IDX LQ45": ("jakarta",), "BOVESPA": ("saopaulo",), "STI": ("singapore",)}
SESS_CLS = {"INDEX": ("ny",), "COMMODITY": ("london", "ny8"), "CRYPTO": ("utc0", "ny"), "BOND": ("ny8", "ny")}
SIDES = {"INDEX": (1,), "COMMODITY": (1,), "CRYPTO": (1,), "BOND": (1, -1)}      # kelas tanpa entri (FX) = tidak diperdagangkan
NOT_TRADED = frozenset({"FTSE100", "CAC40", "EU50", "AEX", "DAX30", "IBEX35", "CH20"})   # indeks tunai Eropa (lihat docstring no. 2)
VOTES = ("side", "htf", "ema", "m250")

CONFIG = {
    "scalp": dict(sessions="all", or_min=60, win_min=120, agree=3, mode_filter="strict", k=2.0, tp1=0.5, tp2=5.0, hold_d=20),
    "intraday": dict(sessions="all", or_min=120, win_min=240, agree=3, mode_filter="strict", k=2.0, tp1=0.5, tp2=5.0, hold_d=20),
    "swing": dict(period="W", or_n=1, cut=4, agree=3, mode_filter=None, k=2.0, tp1=0.5, tp2=5.0, hold_d=60),
}
MIN_OR_FRAC = 0.8          # range sah bila >= 80% bar range ada (data bolong / pasar buka terlambat -> tidak ada sinyal hari itu)
MAX_PER_DAY = 2            # sinyal per sesi per hari (satu per arah)
_cache = OrderedDict()
_lock = threading.Lock()
CACHE_MAX = 64


def tradable(cls, sym=None):
    return bool(SIDES.get(cls)) and sym not in NOT_TRADED


def sessions(sym, cls, which="all"):
    s = SESS_SYM.get(sym) or SESS_CLS.get(cls) or ()
    return s[:1] if which == "first" else s


def epochs(index):
    return np.asarray(pd.DatetimeIndex(index).values.astype("datetime64[s]").astype(np.int64), dtype=np.int64)


# ------------------------------------------------------------------------------------------------ pemicu ORB
def _local(ts, tz):
    idx = pd.to_datetime(ts, unit="s", utc=True).tz_convert(tz).tz_localize(None)
    day = idx.values.astype("datetime64[D]").astype(np.int64)
    return day, (idx.hour * 60 + idx.minute).values.astype(np.int64)


def session_triggers(ts, h, l, c, bar_sec, tz, open_m, or_min, win_min, min_or_frac=MIN_OR_FRAC, max_per_day=MAX_PER_DAY):
    """Sinyal ORB satu sesi. Kembalikan (d, hi, lo) per bar: d = +1/-1 pada bar sinyal (close di luar range), selain itu 0."""
    n = len(ts)
    d = np.zeros(n, dtype=np.int64)
    hi = np.full(n, np.nan)
    lo = np.full(n, np.nan)
    if n == 0:
        return d, hi, lo
    day, mins = _local(ts, tz)
    tf = max(1, int(bar_sec) // 60)
    need = max(1, int(min_or_frac * ((or_min + tf - 1) // tf)))
    cut = open_m + or_min + win_min
    cur, orh, orl, orn, dl, ds, cnt = None, -np.inf, np.inf, 0, False, False, 0
    for i in range(n):
        if day[i] != cur:
            cur, orh, orl, orn, dl, ds, cnt = day[i], -np.inf, np.inf, 0, False, False, 0
        m = mins[i]
        if open_m <= m < open_m + or_min:
            orh = max(orh, h[i])
            orl = min(orl, l[i])
            orn += 1
            continue
        if orn < need or m < open_m + or_min or m >= cut or cnt >= max_per_day:
            continue
        if c[i] > orh and not dl:
            d[i], hi[i], lo[i] = 1, orh, orl
            dl = True
            cnt += 1
        elif c[i] < orl and not ds:
            d[i], hi[i], lo[i] = -1, orh, orl
            ds = True
            cnt += 1
    return d, hi, lo


def period_triggers(ts, h, l, c, period="W", or_n=2, cut=5, max_per_period=MAX_PER_DAY):
    """D1: range = or_n bar pertama minggu ("W", Senin) / bulan ("M"); sinyal = close pertama di luar range pada bar ke or_n..cut-1."""
    n = len(ts)
    d = np.zeros(n, dtype=np.int64)
    hi = np.full(n, np.nan)
    lo = np.full(n, np.nan)
    if n == 0:
        return d, hi, lo
    idx = pd.to_datetime(ts, unit="s")
    if period == "W":
        pid = (idx - pd.to_timedelta(idx.dayofweek, unit="D")).normalize().values.astype("datetime64[D]").astype(np.int64)
    else:
        pid = (idx.year * 12 + idx.month).values.astype(np.int64)
    cur, pos, orh, orl, dl, ds, cnt = None, 0, -np.inf, np.inf, False, False, 0
    for i in range(n):
        if pid[i] != cur:
            cur, pos, orh, orl, dl, ds, cnt = pid[i], 0, -np.inf, np.inf, False, False, 0
        p = pos
        pos += 1
        if p < or_n:
            orh = max(orh, h[i])
            orl = min(orl, l[i])
            continue
        if p >= cut or cnt >= max_per_period or not np.isfinite(orh):
            continue
        if c[i] > orh and not dl:
            d[i], hi[i], lo[i] = 1, orh, orl
            dl = True
            cnt += 1
        elif c[i] < orl and not ds:
            d[i], hi[i], lo[i] = -1, orh, orl
            ds = True
            cnt += 1
    return d, hi, lo


def triggers(sym, cls, mode, ts, h, l, c, cfg=None):
    """Sinyal ORB gaya ini untuk seluruh bar (semua sesi aset digabung; bila dua sesi memicu di bar yang sama, sesi pertama)."""
    cfg = cfg or CONFIG[mode]
    ts = np.asarray(ts, dtype=np.int64)
    h, l, c = (np.asarray(v, dtype=float) for v in (h, l, c))
    if mode == "swing":
        return period_triggers(ts, h, l, c, cfg["period"], cfg["or_n"], cfg["cut"])
    bar_sec = MODES[mode]["minutes"] * 60
    d = np.zeros(len(ts), dtype=np.int64)
    hi = np.full(len(ts), np.nan)
    lo = np.full(len(ts), np.nan)
    for name in sessions(sym, cls, cfg.get("sessions", "all")):
        tz, open_m = ANCH[name]
        sd, shi, slo = session_triggers(ts, h, l, c, bar_sec, tz, open_m, cfg["or_min"], cfg["win_min"])
        new = (sd != 0) & (d == 0)
        d[new], hi[new], lo[new] = sd[new], shi[new], slo[new]
    return d, hi, lo


# ------------------------------------------------------------------------------------------------ gerbang tren D1
def atr_sma(h, l, c, period=14):
    """ATR seperti engine ONE (one.core.atr_mt5): rata-rata sederhana True Range; NaN sebelum bar ke-`period`."""
    h, l, c = (np.asarray(v, dtype=float) for v in (h, l, c))
    n = len(c)
    tr = h - l
    if n > 1:
        tr[1:] = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    out = np.full(n, np.nan)
    if n > period:
        cs = np.cumsum(tr)
        out[period:] = (cs[period:] - cs[:-period]) / period
    return out


def d1_votes(d1, key=None):
    """Suara tren per bar D1 (data bar D1 TERTUTUP). Kembalikan dict array: avail (detik epoch bar boleh dipakai =
    tanggal bar + 1 hari), side, htf, ema, m250, atr. Di-cache per (kunci, jumlah bar, bar terakhir)."""
    if d1 is None or len(d1) < 60:
        return None
    ck = (key, len(d1), str(d1.index[-1])) if key is not None else None
    if ck is not None:
        with _lock:
            hit = _cache.get(ck)
            if hit is not None:
                _cache.move_to_end(ck)
                return hit
    from . import ctx as C, combo as CB
    x = C.build(d1, "swing")
    labels = CB.regime_labels(x)
    cs = CB.CONFIG["swing"]
    side, det = CB.consensus(x, labels, cs["min_fam"], cs["margin"])
    close = pd.Series(np.asarray(x.c, dtype=float))
    e20 = close.ewm(span=20, adjust=False).mean().values
    e50 = close.ewm(span=50, adjust=False).mean().values
    c = close.values
    ema = np.where((c > e50) & (e20 > e50), 1, np.where((c < e50) & (e20 < e50), -1, 0))
    m250 = np.zeros(len(c))
    if len(c) > 250:
        m250[250:] = np.sign(c[250:] - c[:-250])
    out = dict(avail=epochs(x.df.index) + 86400, side=np.asarray(side, dtype=np.int64), htf=np.nan_to_num(np.asarray(det["htf"], dtype=float)).astype(np.int64),
               ema=ema.astype(np.int64), m250=m250.astype(np.int64), atr=atr_sma(x.h, x.l, x.c, 14))
    if ck is not None:
        with _lock:
            _cache[ck] = out
            while len(_cache) > CACHE_MAX:
                _cache.popitem(last=False)
    return out


def gate_series(votes, ts, bar_sec, agree=3):
    """Gerbang per bar gaya: (arah +1/-1/0, ATR D1, jumlah suara) dari bar D1 terakhir yang sudah boleh dipakai saat bar tutup."""
    n = len(ts)
    if votes is None or n == 0:
        return np.zeros(n, dtype=np.int64), np.full(n, np.nan), np.zeros(n, dtype=np.int64)
    te = np.asarray(ts, dtype=np.int64) + int(bar_sec)
    j = np.searchsorted(votes["avail"], te, side="right") - 1
    ok = j >= 0
    jj = np.maximum(j, 0)
    s = sum(votes[v][jj] for v in VOTES)
    s = np.where(ok, s, 0)
    g = np.where(s >= agree, 1, np.where(s <= -agree, -1, 0))
    return g.astype(np.int64), np.where(ok, votes["atr"][jj], np.nan), s.astype(np.int64)


def bias(cls, gate, mode_side=None, mode_filter=None):
    """Arah yang diizinkan per bar (filter K5 mesin ONE): gerbang D1 x arah kelas aset x filter konsensus gaya."""
    g = np.asarray(gate, dtype=np.int64).copy()
    sides = SIDES.get(cls, ())
    if not sides:
        return np.zeros(len(g), dtype=np.int64)
    if 1 not in sides:
        g[g > 0] = 0
    if -1 not in sides:
        g[g < 0] = 0
    if mode_filter and mode_side is not None:
        ms = np.asarray(mode_side, dtype=np.int64)
        g = np.where((ms == g) if mode_filter == "strict" else (ms != -g), g, 0)
    return g


def inputs(df, d1, a, mode, mode_side=None, cfg=None, key=None, hist=None):
    """Masukan setup ORB untuk mesin ONE pada bar df (bar tertutup gaya ini): pemicu, ATR D1 & arah yang diizinkan per bar.
    d1 = bar D1 tertutup aset yang sama (gaya swing: df itu sendiri). hist = seluruh bar tertutup (df = ekornya): range pembukaan
    dihitung dari data lengkap supaya hari pertama jendela putar ulang tidak memakai range terpotong."""
    cfg = dict(CONFIG[mode], **(cfg or {}))
    ts = epochs(df.index)
    bar_sec = MODES[mode]["minutes"] * 60
    src = hist if hist is not None and len(hist) > len(df) else df
    sts = epochs(src.index)
    d, hi, lo = triggers(a["sym"], a["cls"], mode, sts, src["h"].values, src["l"].values, src["c"].values, cfg)
    if src is not df:
        j = np.searchsorted(sts, ts)
        ok = (j < len(sts)) & (sts[np.minimum(j, len(sts) - 1)] == ts)
        j = np.minimum(j, len(sts) - 1)
        d, hi, lo = np.where(ok, d[j], 0), np.where(ok, hi[j], np.nan), np.where(ok, lo[j], np.nan)
    votes = d1_votes(d1, key=key) if d1 is not None else None
    g, datr, nv = gate_series(votes, ts, bar_sec, cfg["agree"])
    b = bias(a["cls"], g, mode_side, cfg.get("mode_filter"))
    tr = tradable(a["cls"], a["sym"])
    if not tr:                                                     # aset tanpa edge: dianalisa & ditampilkan, tanpa pemicu/arah
        d, b = np.zeros_like(d), np.zeros_like(b)
    return dict(d=d, hi=hi, lo=lo, datr=datr, gate=g, votes=nv, bias=b, cfg=cfg, tradable=tr, d1=votes is not None)
