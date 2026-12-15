"""Pengaturan menu CHART. Semua bisa diubah lewat .env tanpa menyentuh kode (lihat README bagian Menu CHART)."""
import os

from ..heatmap import settings as _hm


def _int(name, default, lo=None, hi=None):
    try:
        v = int(os.getenv(name, str(default)).strip())
    except ValueError:
        v = default
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def _hosts(name, default):
    raw = os.getenv(name, "").strip()
    items = [h.strip().rstrip("/") for h in raw.split(",") if h.strip()] if raw else []
    return items or list(default)


# ---------------------------------------------------------------------------------------------------------- timeframe
# Detik per bar. MN (bulanan) panjangnya berubah-ubah: dihitung per kalender (lihat history.bucket).
TF_SEC = {
    "M1": 60, "M3": 180, "M5": 300, "M15": 900, "M30": 1800,
    "H1": 3600, "H2": 7200, "H4": 14400, "H6": 21600, "H12": 43200,
    "D1": 86400, "W1": 604800, "MN": 2592000,
}
TF_ORDER = list(TF_SEC)

# ---------------------------------------------------------------------------------------------------------- sumber
# Kripto: Binance Spot (data pasar publik, tanpa API key). Host sama dengan menu HEATMAP (domain data resmi lebih dulu).
BINANCE_REST = _hosts("CHART_BINANCE_REST", _hm.REST_HOSTS)
BINANCE_WS = _hosts("CHART_BINANCE_WS", _hm.WS_HOSTS)
# Forex & logam spot: Pyth Network (gratis, tanpa API key). Hermes = harga realtime (±0,4 dtk), Benchmarks = riwayat OHLC.
PYTH_HERMES = os.getenv("CHART_PYTH_HERMES", "https://hermes.pyth.network").strip().rstrip("/")
PYTH_BENCH = os.getenv("CHART_PYTH_BENCHMARKS", "https://benchmarks.pyth.network").strip().rstrip("/")
# Jenis aset Pyth yang dimasukkan ke katalog (asset_type Hermes).
PYTH_TYPES = [t.strip().lower() for t in os.getenv("CHART_PYTH_TYPES", "fx,metal,commodities").split(",") if t.strip()]
# Indeks & komoditas berjangka: Yahoo Finance chart API (tanpa cookie/crumb).
YAHOO_HOSTS = _hosts("CHART_YAHOO", ["https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com"])

# Pasar yang dipakai katalog pair:
#   futures (bawaan) semua pair bernilai kontrak futures: kripto = Binance USD(S)-M perpetual (realtime per tick); forex, logam,
#                    indeks, komoditas & obligasi = kontrak CME/COMEX/NYMEX/CBOT/ICE terdekat (Yahoo, tertunda +-10 menit).
#                    Pair yang tidak punya futures gratis (mis. EURCAD, AUDJPY, USDIDR, DAX, FTSE) tetap ada dengan label SPOT.
#   spot             katalog lama: kripto Binance Spot, forex & logam spot Pyth (realtime), indeks spot Yahoo.
MARKET = "spot" if os.getenv("CHART_MARKET", "futures").strip().lower() == "spot" else "futures"
# Binance USD(S)-M Futures (data pasar publik, tanpa API key)
BINANCE_FAPI = _hosts("CHART_BINANCE_FAPI", ["https://fapi.binance.com"])
BINANCE_FWS = _hosts("CHART_BINANCE_FWS", ["wss://fstream.binance.com"])

# ---------------------------------------------------------------------------------------------------------- realtime
LIVE = os.getenv("CHART_LIVE", "1") != "0"                      # 0 = tanpa feed realtime (dipakai pengujian)
PUSH_MS = _int("CHART_PUSH_MS", 100, 40, 1000)                  # tick digabung per N ms sebelum dikirim ke browser
YAHOO_POLL = _int("CHART_YAHOO_POLL", 5, 2, 120)                # detik antar pengambilan harga Yahoo per pair
LIVE_GRACE = _int("CHART_LIVE_GRACE", 45, 0, 3600)              # detik feed tetap dibuka setelah chart terakhir ditutup
MAX_STREAM_SYMS = 16                                            # pair per koneksi browser (4 chart x (1 + 3 pembanding))
MAX_CLIENTS = _int("CHART_MAX_CLIENTS", 64, 1, 1000)                # koneksi realtime (tab browser) admin + user

# ---------------------------------------------------------------------------------------------------------- data
CATALOG_TTL = _int("CHART_CATALOG_TTL_H", 12, 1, 168) * 3600    # katalog pair diperbarui tiap N jam
HISTORY_LIMIT = _int("CHART_HISTORY_BARS", 1000, 100, 2000)      # bar per permintaan riwayat
# Penyimpanan gambar: TIDAK ada batas 30 seperti TradingView gratis. Batas di bawah hanya pengaman database.
MAX_DRAWINGS = _int("CHART_MAX_DRAWINGS", 20000, 100, 200000)    # gambar aktif per pair
MAX_DRAWING_BYTES = _int("CHART_MAX_DRAWING_KB", 256, 4, 4096) * 1024
TOMBSTONE_DAYS = _int("CHART_TOMBSTONE_DAYS", 30, 1, 3650)        # jejak gambar yang dihapus (penggabungan antar-perangkat)
MAX_TEMPLATES = _int("CHART_MAX_TEMPLATES", 2000, 10, 100000)     # template gambar (gaya tersimpan per alat), semua alat
IMPORT_MAX_MB = _int("CHART_IMPORT_MAX_MB", 32, 1, 512)           # ukuran maks. file cadangan yang diimpor (setelah ekstrak .gz)
# 1 = saat start, bila database CHART masih kosong (folder versi baru), ambil data CHART dari instalasi terminal sebelumnya
IMPORT_PREVIOUS = os.getenv("CHART_IMPORT_PREVIOUS", "1") != "0"

# ---------------------------------------------------------------------------------------------------------- pemilik data
# Tanpa login: gambar, template & tata letak CHART disimpan per ALAMAT IP pengunjung (lihat owners.py).
# Admin memakai satu set data di semua perangkatnya (termasuk data lama). 1 = admin juga per alamat IP seperti user.
ADMIN_PER_IP = os.getenv("CHART_ADMIN_PER_IP", "0").strip() == "1"
USER_MAX_DRAWINGS = _int("CHART_USER_MAX_DRAWINGS", 20000, 100, 1000000)  # gambar aktif per alamat IP (semua pair)
USER_MAX_MB = _int("CHART_USER_MAX_MB", 64, 1, 4096)                   # ukuran total gambar per alamat IP
USER_MAX_TEMPLATES = _int("CHART_USER_MAX_TEMPLATES", 500, 10, 100000)  # template gambar per alamat IP
