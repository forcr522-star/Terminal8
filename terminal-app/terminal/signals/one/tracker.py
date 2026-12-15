"""Order STRATEGI ONE / KOMBINASI yang sudah terbit, dilacak dari level jurnalnya sendiri bila putar ulang engine tidak lagi
menghasilkan setup yang sama.

Status order di jurnal diperbarui dari putar ulang engine (service.analyze_frame) dengan mencocokkan kunci setup. Setup itu
bisa hilang dari putar ulang - sumber data merevisi bar terakhir sesudah order terbit (kunci memuat harga E1), jendela 4000
bar bergeser, veto berubah. Dulu order seperti itu dibiarkan apa adanya: limit tetap "Menunggu E1/E2" selamanya walau harga
sudah melewati SL atau masa berlakunya habis, dan engine (yang tidak lagi "melihat" order itu) bisa menerbitkan setup kedua
di pair yang sama.

Order yang sudah terbit adalah order sungguhan: nasibnya ditentukan harga, bukan oleh apakah sinyal akan muncul lagi. Di sini
order diputar dari level jurnal (E1/E2/SL/TP1/TP2, bar pembuatan) bar demi bar dengan aturan order engine yang SAMA
(Engine.life: isi E1/E2 - atau order market di open bar berikutnya -, SL lebih dulu bila satu bar menyentuh SL & TP, TP1
parsial + breakeven, TP2, batas waktu posisi, C2 TP1 lebih dulu, C3 harga membuka di luar SL) ditambah pembatalan saat close: C1 kedaluwarsa, C3 close di luar SL, C4 level invalidasi,
C5 BOS berlawanan (dari struktur putar ulang), dan PASAR TUTUP (celah >= Market_Gap_Min menit di antara dua bar, sama
dengan Engine.step). Hanya bar tertutup: tanpa repaint, tanpa data masa depan.
"""
import bisect

import numpy as np

from .. import market as MK
from .engine import FINAL, Engine, Setup


def epochs(index):
    """Detik epoch per bar (indeks tanpa zona waktu dianggap UTC, sama dengan Engine.ts)."""
    return [int(x) for x in np.asarray(index.values.astype("datetime64[s]").astype(np.int64))]


def setup_from_plan(row, t0, P):
    """Setup engine dari baris jurnal (harga ternormalisasi arah: *_n = d x harga)."""
    pl = row["plan"] or {}
    d = 1 if row["side"] == "BUY" else -1

    def n(v):
        return None if v is None else d * float(v)
    E1n, SLn = n(pl.get("E1")), n(pl.get("SL"))
    inv = n(pl.get("invalidation"))
    market = pl.get("entry") == "market"                     # setup O (KOMBINASI v4): order market + batas waktu posisi
    info = dict(split=1.0 if market else P["Ladder_Lot_Split"], SL0n=SLn, inv_n=SLn if inv is None else inv, reentry_no=pl.get("reentry_no") or 0)
    if market:
        info.update(market=True, flat_ts=pl.get("flat_ts"))
    s = Setup(row["type"], d, t0, float(pl.get("atr") or 0.0), E1n, SLn, n(pl.get("TP1")), n(pl.get("TP2")), info)
    s.E2n = E1n if pl.get("E2") is None else n(pl.get("E2"))
    s.key, s.id = row["key"], row["id"]
    return s


def _force_fill(X, s, k, fill_px=None):
    """Isi yang sudah tercatat di jurnal (status OPEN) tetap dihormati walau data sumber direvisi: bar pengisian diproses
    seperti Engine.life (E2 dan SL pada bar yang sama). Order market: harga isi tercatat (atau open bar pengisian)."""
    sp = s.info["split"]
    lo, hi = X.S.low_n(k, s.d), X.S.high_n(k, s.d)
    if s.info.get("market"):
        op = s.d * float(fill_px) if fill_px is not None else s.d * X.o[k]
        s.legs = [dict(entry_n=op, frac=1.0, filled_bar=k, open=1.0)]
        s.fill_bar, s.status, s.e2_active = k, "OPEN", False
        X._open_bar(s, k, op, lo, hi, True)
        return
    s.legs = [dict(entry_n=s.E1n, frac=sp, filled_bar=k, open=sp)]
    s.fill_bar, s.status = k, "OPEN"
    if lo <= s.E2n:
        s.legs.append(dict(entry_n=s.E2n, frac=1 - sp, filled_bar=k, open=1 - sp))
        s.e2_active = False
    if lo <= s.SLn:
        X._close(s, s.open_frac(), s.SLn)
        s.exit_reason = "SL"
        X._final(s, k, "SL", "SL tersentuh pada bar pengisian")
        return
    X._excursion(s, lo, hi)


def track(row, o, h, l, c, ts, P, cost=0.0, swap_bar=0.0, bos=(), bar_sec=300):
    """Putar order jurnal `row` pada bar TERTUTUP o/h/l/c (ts = detik epoch, naik).

    Mengembalikan (Setup dengan status terkini/akhir, X engine pembantu) atau (None, None) bila bar pembuatannya tidak ada
    di data. bos = [(arah, detik epoch bar BOS)] dari putar ulang engine (untuk C5)."""
    pl = row["plan"] or {}
    cts = pl.get("created_ts")
    if cts is None or not len(c):
        return None, None
    t0 = bisect.bisect_right(ts, int(cts)) - 1              # bar pembuatan (bila bar itu hilang dari data: bar terakhir sebelumnya)
    if t0 < 0:
        return None, None
    P = dict(P, Fib_Exhaust=None, Fib_TP=False)              # tidak perlu fib (hanya untuk setup baru), hemat waktu
    X = Engine(o, h, l, c, ts, params=P, atr=[0.0] * len(c), cost=cost, swap_bar=swap_bar, bar_sec=bar_sec, apply_terminal=False)
    s = setup_from_plan(row, t0, X.P)
    exp = int(pl.get("expiry_bars") or X.P["Pending_Expiry_Bars"])
    bos_at = {}
    for dr, bt in bos:
        bos_at.setdefault(int(bt), set()).add(dr)
    must_fill = row["status"] == "OPEN"                      # isi yang sudah tercatat tidak boleh "batal" karena revisi data
    fill_ts = pl.get("fill_ts") if must_fill else None
    gap_min = int(X.P.get("Market_Gap_Min") or 0)
    gaps = MK.gap_flags(ts, bar_sec, gap_min * 60) if gap_min > 0 and X.P.get("Market_Close_Cancel") and not must_fill else None
    for k in range(t0 + 1, len(c)):
        if gaps is not None and gaps[k] and s.status == "PENDING":   # pasar tutup sebelum bar k: limit batal saat tutup
            X._final(s, k - 1, "CANCEL", MK.close_reason(ts[k - 1] + bar_sec, gap_min))
            break
        if must_fill and s.status == "PENDING":
            if fill_ts is not None and ts[k] < int(fill_ts):
                continue                                     # sebelum waktu isi tercatat: order masih menunggu, tanpa pembatalan
            _force_fill(X, s, k, pl.get("fill_px"))
        else:
            X.life(s, k)
        if s.status in FINAL:
            break
        if s.status == "PENDING":                            # pembatalan berbasis close (urutan sama dengan Engine.step)
            cl = s.d * c[k]
            if k - t0 >= exp:
                X._final(s, k, "EXPIRED", f"C1: tidak terisi dalam {exp} bar")
            elif cl < s.SLn:
                X._final(s, k, "CANCEL", "C3: close di luar SL sebelum terisi (zona jebol)")
            elif cl < s.info["inv_n"]:
                X._final(s, k, "CANCEL", "C4: level invalidasi (K6) ditembus")
            elif -s.d in bos_at.get(ts[k], ()):
                X._final(s, k, "CANCEL", "C5: BOS berlawanan arah sebelum terisi")
            if s.status in FINAL:
                break
    return s, X


def plan_update(pl, s, ts):
    """Plan jurnal dengan keadaan order terbaru; level (E1/E2/SL/TP) tetap seperti saat terbit."""
    out = dict(pl or {})
    out.update(status=s.status, reason=s.reason, exit_reason=s.exit_reason, tp1_done=s.tp1_done, sl_now=s.px(s.sl_now_n),
               fill_ts=ts[s.fill_bar] if s.fill_bar is not None else out.get("fill_ts"),
               fill_px=s.px(s.legs[0]["entry_n"]) if s.legs else out.get("fill_px"),
               closed_ts=ts[s.closed_bar] if s.closed_bar is not None else None, fill_bar=None, closed_bar=None,
               mfe=s.mfe, mae=s.mae, tracked="jurnal")
    return out
