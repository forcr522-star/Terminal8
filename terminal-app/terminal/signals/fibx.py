"""FIBONACCI EKSPANSI (setelan pribadi pemilik terminal) untuk STRATEGI KOMBINASI.

Fib ditarik dari ujung leg ke ujung yang diharapkan ditembus (tren turun: HIGH -> LOW, level 1 = HIGH, level 0 = LOW). Level negatif
= proyeksi ekspansi sesudah breakout di luar LOW (tren naik dicerminkan di atas HIGH):
  zona 1   0 · -0.03 · -0.07 · -0.13 · -0.17   sapuan / false breakout (sering lanjut MSS)
  golden   -0.35 · -0.41 · -0.46               area retest harga; merah -0.6 = proyeksi maksimal "biasa"
  maks     -0.8 · -0.87 · -0.93                ekspansi maksimal (harga cenderung kembali retest)

Deteksi KAUSAL (tanpa repaint, tanpa data masa depan): swing fractal F bar kiri/kanan terkonfirmasi F bar sesudahnya. Leg turun
terbentuk saat swing LOW terkonfirmasi: HIGH = high tertinggi sejak swing HIGH terakhir, LOW harus terendah di leg itu, panjang
>= MIN x ATR. Leg menunggu breakout (low < LOW) maks. W bar; batal bila harga melewati HIGH dulu atau leg searah baru terbentuk.
Sesudah breakout, ekspansi (satuan panjang leg) diukur sampai harga kembali ke level 0 (retest) — leg lalu selesai.

Hasil uji data asli (11 instrumen, 3 gaya, ribuan breakout; scratchpad riset): zona-zona ini BUKAN level pantul yang lebih kuat dari
level lain (peluang pantul 0,1 leg sebelum lanjut 0,1 leg ±1/3 di kedalaman mana pun), dan beli limit di golden zone sendirian
rugi sesudah biaya. Yang terbukti: (1) PETA PROYEKSI — breakout mencapai zona 1 / golden / -0.6 / zona maks dengan peluang menurun
(±55% / 30% / 18% / 11-15%); (2) zona maks = KELELAHAN — sesudah menyentuh -0.8, harga akhirnya kembali ke -0.6 pada ±90-93%
kasus dan ke level 0 pada ±79-83% kasus, dan entry SEARAH ekspansi di zona ini rugi; (3) sapuan dangkal zona 1 lebih sering
berlanjut MSS (±71% vs rata-rata ±65%). Karena itu terminal memakai fib ini sebagai PROYEKSI target & PENYARING kelelahan.
"""
import math

import numpy as np

LEVELS = (0.0, 0.03, 0.07, 0.13, 0.17, 0.35, 0.41, 0.46, 0.6, 0.8, 0.87, 0.93)
GROUP = {0.0: "zona1", 0.03: "zona1", 0.07: "zona1", 0.13: "zona1", 0.17: "zona1", 0.35: "golden", 0.41: "golden", 0.46: "golden",
         0.6: "merah", 0.8: "maks", 0.87: "maks", 0.93: "maks"}
F_DEFAULT, MIN_DEFAULT, WAIT_DEFAULT = 3, 1.5, 120


def _arr(x):
    return np.asarray([np.nan if v is None else float(v) for v in x], float)


def legs(h, l, atr, F=F_DEFAULT, MIN=MIN_DEFAULT, W=WAIT_DEFAULT):
    """Breakout leg (kausal). Tiap item: d (+1 = leg TURUN, ekspansi ke bawah; -1 = leg NAIK), i0/i1 (bar HIGH/LOW leg), H, L,
    conf (bar konfirmasi leg), b (bar breakout)."""
    h, l, atr = _arr(h), _arr(l), _arr(atr)
    n = len(h)
    is_hi = np.zeros(n, bool)
    is_lo = np.zeros(n, bool)
    for i in range(F, n - F):
        if h[i] > h[i - F:i].max() and h[i] >= h[i + 1:i + F + 1].max():
            is_hi[i] = True
        if l[i] < l[i - F:i].min() and l[i] <= l[i + 1:i + F + 1].min():
            is_lo[i] = True
    out, last_hi, last_lo = [], None, None
    pend = {1: None, -1: None}
    for t in range(n):
        i = t - F
        if i >= F:
            if is_hi[i]:
                last_hi = i
                if last_lo is not None and last_lo < i:
                    seg = l[last_lo:i + 1]
                    Lp, Hp = seg.min(), h[i]
                    if h[last_lo:i + 1].max() <= Hp and not math.isnan(atr[i]) and Hp - Lp >= MIN * atr[i]:
                        pend[-1] = dict(d=-1, i0=last_lo + int(np.argmin(seg)), i1=i, H=float(Hp), L=float(Lp), conf=t)
            if is_lo[i]:
                last_lo = i
                if last_hi is not None and last_hi < i:
                    seg = h[last_hi:i + 1]
                    Hp, Lp = seg.max(), l[i]
                    if l[last_hi:i + 1].min() >= Lp and not math.isnan(atr[i]) and Hp - Lp >= MIN * atr[i]:
                        pend[1] = dict(d=1, i0=last_hi + int(np.argmax(seg)), i1=i, H=float(Hp), L=float(Lp), conf=t)
        for d in (1, -1):
            p = pend[d]
            if p is None or t <= p["conf"]:
                continue
            if t - p["conf"] > W:
                pend[d] = None
                continue
            if d == 1:
                if h[t] > p["H"]:
                    pend[d] = None
                    continue
                brk = l[t] < p["L"]
            else:
                if l[t] < p["L"]:
                    pend[d] = None
                    continue
                brk = h[t] > p["H"]
            if brk:
                out.append(dict(p, b=t))
                pend[d] = None
    return out


def track(h, l, atr, F=F_DEFAULT, MIN=MIN_DEFAULT, W=WAIT_DEFAULT):
    """Leg aktif per bar (kausal): (dir[n], mx[n], legs_by_bar). dir +1 = ekspansi turun aktif, -1 = ekspansi naik, 0 = tidak ada;
    mx = ekspansi maksimum sejauh ini (satuan panjang leg); act[t] = leg aktif pada bar t (dict) atau None."""
    hh, ll = _arr(h), _arr(l)
    n = len(hh)
    ev = legs(hh, ll, atr, F, MIN, W)
    starts = {}
    for e in ev:
        starts.setdefault(e["b"], []).append(e)
    dirv = np.zeros(n, int)
    mxv = np.zeros(n)
    act_by = [None] * n
    act = None
    for t in range(n):
        for e in starts.get(t, []):
            act = dict(e, mx=0.0)
        if act is not None:
            R = act["H"] - act["L"]
            if act["d"] == 1:
                far, back = (act["L"] - ll[t]) / R, (act["L"] - hh[t]) / R
            else:
                far, back = (hh[t] - act["H"]) / R, (ll[t] - act["H"]) / R
            if t > act["b"] and back <= 0.0:
                act = None                                  # retest level 0: ekspansi selesai
            else:
                act["mx"] = max(act["mx"], far)
                dirv[t], mxv[t], act_by[t] = act["d"], act["mx"], act
    return dirv, mxv, act_by


def price(leg, x):
    """Harga level x (ekspansi; 0 = level 0, 1 = ujung awal leg di sisi lain)."""
    R = leg["H"] - leg["L"]
    return leg["L"] - x * R if leg["d"] == 1 else leg["H"] + x * R


def zone_of(mx):
    if mx < 0.17 + 1e-9:
        return "zona1"
    if mx < 0.35:
        return "antara"
    if mx < 0.6:
        return "golden"
    if mx < 0.8:
        return "merah"
    return "maks"


ZONE_TXT = {"zona1": "zona 1 (sapuan / false breakout)", "antara": "di antara zona 1 & golden", "golden": "golden zone (-0.35~-0.46) s/d -0.6",
            "merah": "melewati -0.6 (proyeksi maks biasa)", "maks": "zona ekspansi maks (-0.8~-0.93)"}
def snapshot(h, l, c, atr, ts, F=F_DEFAULT, MIN=MIN_DEFAULT):
    """Fib aktif di bar terakhir (untuk chart & panel): level, zona harga sekarang, arah. None bila tidak ada leg aktif."""
    if len(c) < 30:
        return None
    dirv, mxv, act_by = track(h, l, atr, F, MIN)
    a = act_by[-1]
    if a is None:
        return None
    R = a["H"] - a["L"]
    cur = (a["L"] - float(c[-1])) / R if a["d"] == 1 else (float(c[-1]) - a["H"]) / R
    return dict(dir="TURUN" if a["d"] == 1 else "NAIK", d=a["d"], H=a["H"], L=a["L"], start_ts=int(ts[a["i0"]]), end_ts=int(ts[a["i1"]]),
                break_ts=int(ts[a["b"]]), mx=round(float(mxv[-1]), 3), now=round(cur, 3), zone=zone_of(float(mxv[-1])),
                zone_txt=ZONE_TXT[zone_of(float(mxv[-1]))],
                levels=[dict(x=-x, price=price(a, x), group=GROUP[x]) for x in LEVELS] + [dict(x=1, price=a["H"] if a["d"] == 1 else a["L"], group="leg")])
