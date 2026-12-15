"""STRATEGI KOMBINASI v4 = konsensus 10 METODE + STRATEGI ONE + ORB (opening range breakout, riset MT5 pemilik).
Cara kerja & setelan strategi TIDAK ditampilkan di website / README (rahasia pemilik).

Bagian dari file ini: konsensus 10 METODE per bar (dipakai dua kali oleh KOMBINASI v4, lihat signals/orb):
  1. 10 METODE dihitung vektor (signals/ctx + methods): tiap metode memberi arah & kekuatan per bar.
  2. Suara digabung per KELUARGA faktor (TREND, BREAKOUT, REVERSION, STRUCTURE, LIQUIDITY, PROFILE) dan diberi bobot
     PLAYBOOK REZIM 10 METODE (config.REGIME_W). Rezim dihitung dari data sampai bar itu (Hurst / variance ratio,
     signals/quant.regime) dan diperbarui tiap REGIME_STEP bar.
  3. Arah konsensus = +1/-1 bila minimal `min_fam` keluarga searah, unggul `margin` keluarga, jumlah berbobot searah, dan
     tidak berlawanan dengan tren timeframe lebih tinggi (HTF, bar HTF yang sudah tutup).
Pemakaian di v4: (a) konsensus D1 (setelan swing) = salah satu dari empat suara GERBANG TREN D1; (b) konsensus timeframe gaya
(M5 / H1) = filter arah setup (harus searah). Mesin STRATEGI ONE menjalankan siklus order setup O (signals/one/engine.setup_o):
entry market, SL, TP1 parsial + breakeven, TP2, batas waktu posisi, satu posisi per pair, batas harian, jam pasar.

Riwayat: v1-v3 memakai setup A-E STRATEGI ONE dengan filter konsensus. Uji 10 tahun (2016-11 s/d 2026-11, data M5/H1/D1
asli, biaya + swap) menunjukkan setup A-E rugi di ketiga gaya (D1: win 32%, -0,16R per trade; dengan gerbang tren baru pun
-0,05R) -> v4 hanya memakai setup O. Ringkasan hasil uji v4: tools/combo_backtest.py (laporan pemilik).
Ini estimasi statistik masa lalu, BUKAN jaminan: pasar berubah, biaya broker berbeda.
"""
import threading
from collections import OrderedDict

import numpy as np

from . import ctx as C
from . import quant as Q
from .config import FAMILY, FAMILIES, REGIME_W, MODES
from .methods import NAMES, LABEL

REGIME_STEP = 12
# Konsensus per gaya: min_fam = jumlah keluarga faktor searah minimum, margin = selisih keluarga searah vs berlawanan.
CONFIG = {
    "scalp": dict(min_fam=3, margin=1),
    "intraday": dict(min_fam=2, margin=1),
    "swing": dict(min_fam=2, margin=1),
}
_cache = OrderedDict()
_lock = threading.Lock()
CACHE_MAX = 64


def params(mode):
    """Parameter mesin ONE untuk KOMBINASI v4 pada gaya ini: hanya setup O (signals/orb). Filter K5 = arah yang diizinkan per bar
    (signals/orb.bias: gerbang tren D1 x arah kelas aset x konsensus gaya) dan WAJIB searah - netral = tidak ada order."""
    return dict(UseBiasFilter=True, Bias_Strict=True, Allowed_Types="O", Key_Prefix="K|",
                Bias_Label_Against="gerbang tren D1 / konsensus 10 METODE berlawanan arah",
                Bias_Label_Neutral="gerbang tren D1 / konsensus 10 METODE belum searah (atau arah ini tidak dipakai untuk aset ini)")


def regime_labels(x, step=REGIME_STEP):
    """Label rezim per bar (kausal: dihitung dari data sampai bar itu, dipakai sampai titik berikutnya).

    Titik hitung = bar pertama tiap blok `step` bar WAKTU ABSOLUT (profile.anchor_marks), bukan kelipatan `step` dari awal jendela:
    dulu tiap bar baru menggeser awal jendela 4000 bar sehingga rezim (dan arah konsensus) bar lama ikut berubah -> setup yang
    sudah terbit bisa hilang dari putar ulang engine dan order-nya tidak lagi dipantau."""
    from .profile import anchor_marks
    lab = ["TIDAK CUKUP DATA"] * x.n
    cur = "TIDAK CUKUP DATA"
    df, cfg = getattr(x, "df", None), getattr(x, "cfg", None)
    marks = anchor_marks(df.index, cfg["minutes"], step) if df is not None and cfg else None
    for i in range(x.n):
        if (marks[i] if marks is not None else i % step == 0) and i >= 60:
            try:
                cur = Q.regime(x, i)["label"]
            except Exception:
                pass
        lab[i] = cur
    return lab


def family_scores(x):
    sc = {f: np.zeros(x.n) for f in FAMILIES}
    for m in NAMES:
        o = x.out[m]
        f = FAMILY.get(m)
        if f not in sc:
            continue
        sc[f] += np.nan_to_num(np.asarray(o["d"], float)) * np.nan_to_num(np.asarray(o["q"], float))
    return sc


def consensus(x, labels, min_fam=2, margin=1):
    """Arah konsensus per bar (+1/-1/0) + rincian (untuk tampilan). Hanya memakai data sampai bar itu."""
    sc = family_scores(x)
    w = np.array([[REGIME_W.get(labels[i], REGIME_W["CAMPURAN"]).get(f, .8) for i in range(x.n)] for f in FAMILIES])
    raw = np.array([sc[f] for f in FAMILIES])
    v = np.sign(raw) * (w > 0)
    s = (raw * w).sum(0)
    bull, bear = (v > 0).sum(0), (v < 0).sum(0)
    side = np.where((bull - bear >= margin) & (s > 0), 1, np.where((bear - bull >= margin) & (s < 0), -1, 0))
    side = np.where(np.maximum(bull, bear) >= min_fam, side, 0)
    h = np.nan_to_num(np.asarray(x.htf, float))
    side = np.where((h != 0) & (h != side), 0, side)
    return side.astype(int), dict(raw=raw, w=w, bull=bull, bear=bear, htf=h)


def build(df, mode, key=None):
    """Bias konsensus untuk seluruh bar df (bar tertutup) + info bar terakhir. Di-cache per (kunci, jumlah bar, bar terakhir)."""
    ck = (key, mode, len(df), str(df.index[-1])) if key is not None and len(df) else None
    if ck is not None:
        with _lock:
            hit = _cache.get(ck)
            if hit is not None:
                _cache.move_to_end(ck)
                return hit
    c = CONFIG.get(mode, CONFIG["intraday"])
    x = C.build(df, mode)
    labels = regime_labels(x)
    side, det = consensus(x, labels, c["min_fam"], c["margin"])
    i = x.n - 1
    fams = []
    for k, f in enumerate(FAMILIES):
        val, wt = float(det["raw"][k][i]), float(det["w"][k][i])
        fams.append(dict(family=f, vote=(0 if wt <= 0 else int(np.sign(val))), strength=round(abs(val), 3), weight=round(wt, 2), active=wt > 0))
    methods = []
    for m in NAMES:
        o = x.out[m]
        d = int(np.nan_to_num(o["d"][i]))
        methods.append(dict(key=m, label=LABEL[m], family=FAMILY.get(m), dir=d, q=round(float(np.nan_to_num(o["q"][i])), 2)))
    hist = [int(v) for v in side[-60:]]
    info = dict(mode=mode, tf=MODES[mode]["tf"], dir=int(side[i]), regime=labels[i], htf=int(det["htf"][i]), htf_label=MODES[mode]["htf_label"],
                bull=int(det["bull"][i]), bear=int(det["bear"][i]), min_fam=c["min_fam"], margin=c["margin"],
                families=fams, methods=methods, recent=hist, flips=int(np.sum(np.abs(np.diff(side[-60:])) > 0)) if len(side) > 1 else 0)
    out = (side.tolist(), info)
    if ck is not None:
        with _lock:
            _cache[ck] = out
            while len(_cache) > CACHE_MAX:
                _cache.popitem(last=False)
    return out
