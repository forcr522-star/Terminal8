"""Jam pasar dari DATA aset itu sendiri (tanpa kalender/jam sesi tetap) untuk menu SIGNAL.

Tiga pertanyaan, semuanya dijawab hanya dengan data yang sudah ada pada saat keputusan (kausal, tanpa melihat masa depan):

1. PASAR TUTUP?  Tidak ada perdagangan (bar baru) selama >= GAP_MIN menit sesudah akhir bar terakhir. Satu aturan untuk
   semua kelas aset: akhir pekan FX/emas/indeks/energi, jeda harian futures CME, malam bursa saham, hari libur; kripto
   (24/7) praktis tidak pernah tutup. Pada data historis aturan yang sama = celah >= GAP_MIN menit di antara dua bar.
   Live: dinilai dengan jam dinding hanya bila sumber data masih segar (pengambilan terakhir <= FEED_MAX_AGE detik);
   bila sumber gagal, keadaan pasar "tidak diketahui" dan tidak ada order yang dibatalkan karena pasar tutup.

2. BAR MANA YANG FINAL?  Bar yang sudah disusul bar berikutnya oleh sumber, atau bar terakhir sebelum pasar tutup.
   Bar terakhir yang "secara jam sudah lewat" belum tentu final: sumber tertunda (mis. futures CME di Yahoo, tertunda
   +-10 menit) masih mengisi bar itu sesudahnya, dan bar terakhir bisa direvisi. Setup dari bar setengah jadi tidak
   akan pernah muncul di uji replay (data final) - itu repaint: live berbeda dengan backtest.

3. KAPAN TUTUP BERIKUTNYA?  Dipelajari dari penutupan yang SUDAH terjadi di data aset itu (jam-dalam-minggu yang sama,
   maks. HISTORY_WEEKS minggu terakhir). Entry baru tidak dipasang bila pasar diperkirakan tutup sebelum order sempat
   bekerja (PRECLOSE_BARS bar) - order seperti itu hanya akan dibatalkan saat pasar tutup.

Limit (order menunggu) DIBATALKAN saat pasar tutup pada gaya intraday (M5/H1): sesudah pasar buka lagi harga bisa
melompat (gap) dan struktur yang menjadi dasar setup sudah basi. Posisi yang sudah terisi tetap berjalan (SL/TP tetap
dipantau; gap melewati SL ditutup di harga open). Gaya SWING (D1): satu bar = satu hari perdagangan, akhir pekan adalah
bagian normal data harian, jadi limit D1 tetap berlaku sampai masa berlakunya (dalam bar) habis.
"""
import bisect
import datetime as dt
import time

import numpy as np
import pandas as pd

GAP_MIN = 30                 # menit tanpa perdagangan = pasar tutup
FEED_MAX_AGE = 600           # detik: pengambilan data lebih tua dari ini = sumber gagal -> keadaan pasar tidak diketahui
WEEK = 7 * 86400
HISTORY_WEEKS = 6
CANCEL_ON_CLOSE = {"scalp": True, "intraday": True, "swing": False}
PRECLOSE_BARS = {"scalp": 6, "intraday": 2, "swing": 0}          # M5: 30 menit, H1: 2 jam sebelum perkiraan tutup


def params(mode):
    """Parameter pasar untuk mesin ONE / KOMBINASI pada gaya ini."""
    return dict(Market_Gap_Min=GAP_MIN, Market_Close_Cancel=CANCEL_ON_CLOSE.get(mode, True), Market_PreClose_Bars=PRECLOSE_BARS.get(mode, 0))


# ------------------------------------------------------------------------------------------------ waktu
def _now(now=None):
    """pd.Timestamp UTC tanpa zona waktu (sama dengan indeks data SIGNAL)."""
    if now is None:
        return pd.Timestamp(dt.datetime.now(dt.timezone.utc).replace(tzinfo=None))
    t = pd.Timestamp(now)
    return t.tz_convert("UTC").tz_localize(None) if t.tzinfo is not None else t


def epochs(index):
    """Detik epoch per bar (indeks tanpa zona waktu dianggap UTC)."""
    return [int(x) for x in np.asarray(pd.DatetimeIndex(index).values.astype("datetime64[s]").astype(np.int64))]


def hhmm(epoch):
    return time.strftime("%H:%M", time.gmtime(int(epoch)))


def close_reason(start, gap_min=GAP_MIN):
    """Alasan pembatalan limit karena pasar tutup (dipakai engine, pelacak jurnal dan live)."""
    return f"PASAR TUTUP: limit dibatalkan, tidak ada perdagangan >= {gap_min} mnt sejak {hhmm(start)} UTC"


# ------------------------------------------------------------------------------------------------ 1. penutupan pada data
def gap_flags(ts, bar_sec, gap_sec=GAP_MIN * 60):
    """flags[k] = True bila pasar tutup di antara bar k-1 dan bar k (celah >= gap_sec sesudah akhir bar k-1)."""
    n = len(ts)
    out = [False] * n
    if n > 1:
        a = np.asarray(ts, dtype=np.int64)
        for k in np.nonzero(a[1:] - (a[:-1] + int(bar_sec)) >= int(gap_sec))[0]:
            out[int(k) + 1] = True
    return out


def closure_index(ts, bar_sec, gap_sec=GAP_MIN * 60, flags=None):
    """([k bar sesudah celah], [detik mulai tutup = akhir bar k-1]) - penutupan yang terlihat di data, urut waktu."""
    flags = gap_flags(ts, bar_sec, gap_sec) if flags is None else flags
    ks = [k for k, f in enumerate(flags) if f]
    return ks, [int(ts[k - 1]) + int(bar_sec) for k in ks]


def expected_close(clos, T, t, horizon_sec, weeks=HISTORY_WEEKS):
    """Perkiraan waktu tutup berikutnya dalam (T, T + horizon] - atau tepat T - dari penutupan yang sudah selesai terlihat
    sampai bar t (bar sesudah celah <= t), pada jam-dalam-minggu yang sama dalam `weeks` minggu terakhir. None bila tidak ada.
    T = waktu keputusan (akhir bar t)."""
    if not clos or horizon_sec <= 0:
        return None
    ks, starts = clos
    j = bisect.bisect_right(ks, t)
    lo = T - weeks * WEEK
    best = None
    for i in range(j - 1, -1, -1):
        st = starts[i]
        if st < lo:
            break
        dlt = (st - T) % WEEK
        if dlt <= horizon_sec and (best is None or dlt < best):
            best = dlt
    return None if best is None else int(T + best)


def preclose_reason(at):
    return f"pasar diperkirakan tutup {hhmm(at)} UTC (pola penutupan data aset ini): limit baru tidak sempat bekerja"


# ------------------------------------------------------------------------------------------------ 2. bar final
def final_bars(df, minutes, now=None, gap_min=GAP_MIN, feed_at=None):
    """Bar yang SUDAH FINAL. Dibuang dari ekor data:
      - bar yang masih berjalan (akhir bar > sekarang), termasuk baris "live" sumber yang tidak sejajar;
      - bar terbaru yang secara jam sudah lewat tetapi belum disusul bar berikutnya, selama pasar belum >= gap_min menit
        sepi: sumber tertunda / revisi bisa masih mengubahnya. Sesudah pasar tutup, bar terakhir itu final.
    feed_at = detik epoch data diambil dari sumber (bila diketahui). Data hanya lengkap sampai saat itu: saat sumber gagal,
    cache mengembalikan data lama, dan bar yang masih berjalan ketika data itu diambil (setengah jadi) tidak boleh menjadi
    "final" hanya karena jam dinding sudah lewat - itu repaint. Waktu acuan = yang lebih awal dari sekarang dan feed_at."""
    n = len(df)
    if n == 0:
        return df
    now = _now(now)
    if feed_at is not None:
        try:
            now = min(now, pd.Timestamp(float(feed_at), unit="s"))
        except Exception:
            pass
    bar = pd.Timedelta(minutes=minutes)
    idx = df.index
    k = n
    while k > 0 and idx[k - 1] + bar > now:
        k -= 1
    if k == n and now - (idx[n - 1] + bar) < pd.Timedelta(minutes=gap_min):
        k -= 1
    return df if k == n else df.iloc[:k]


# ------------------------------------------------------------------------------------------------ 3. keadaan live
def state(index, minutes, now=None, feed_at=None, gap_min=GAP_MIN):
    """Keadaan pasar SEKARANG dari data terbaru (termasuk bar berjalan). open: True (buka), False (tutup), None (tidak
    diketahui: data sudah sepi >= gap_min menit tetapi pengambilan data terakhir gagal / basi / waktunya tidak diketahui).
    feed_at = detik epoch pengambilan data dari sumber. TUTUP hanya dinyatakan dengan bukti sumber masih segar - sumber yang
    gagal tidak boleh membatalkan order."""
    if index is None or not len(index):
        return dict(open=None, last_end=None, idle_min=None, since=None, feed_stale=True, gap_min=gap_min)
    now = _now(now)
    end = pd.Timestamp(index[-1]) + pd.Timedelta(minutes=minutes)
    idle = (now - end).total_seconds()
    now_s = now.timestamp() if now.tzinfo else now.tz_localize("UTC").timestamp()
    stale = feed_at is None or now_s - float(feed_at) > FEED_MAX_AGE
    end_s = int(end.tz_localize("UTC").timestamp()) if end.tzinfo is None else int(end.timestamp())
    if idle >= gap_min * 60:
        op = None if stale else False
    else:
        op = True
    return dict(open=op, last_end=end_s, idle_min=round(max(0.0, idle) / 60.0, 1), since=end_s if op is False else None, feed_stale=bool(stale), gap_min=gap_min)


def fetched_at(fn, *args):
    """Waktu pengambilan data di cache `fn` (http.cached: fn.peek) - None bila tidak diketahui."""
    try:
        val, at = fn.peek(*args)
        return float(at) if at else None
    except Exception:
        return None
