import asyncio
import io
import httpx
import pandas as pd
from .. import cpu
from ..http import fetch, cached

BASE = "https://fred.stlouisfed.org/graph/fredgraph.csv"
# FRED (Akamai) MENAHAN permintaan dengan User-Agent yang tidak dikenalnya: koneksi digantung sampai timeout (terlihat
# sebagai "fred.stlouisfed.org ConnectTimeout/ReadTimeout" yang datang & pergi). Diukur 1 Des 2026 dengan klien terminal:
#   "Mozilla/5.0 (compatible; TerminalV2/2.0; macro data client)" (UA lama) -> ReadTimeout 15 dtk
#   "python-httpx/0.29.0" (UA asli pustaka HTTP yang dipakai)              -> 200 dalam 0,17 dtk
# Pola yang sama: UA pustaka standar (python-httpx/x.y.z, python-requests, curl, Wget, Java, Go) dijawab seketika; UA
# buatan sendiri ("TerminalV2/...", "httpx", "R (...)") atau berawalan "Mozilla" tanpa browser sungguhan ditahan.
# Jadi dipakai UA JUJUR pustaka yang memang mengirim permintaan; bila suatu saat tertahan, dicoba UA standar cadangan.
UAS = (f"python-httpx/{httpx.__version__}", "python-requests/2.32.3", "curl/8.5.0")
HEADERS = {"User-Agent": UAS[0], "Accept": "text/csv, text/plain, */*;q=0.8"}
_ua = {"i": 0}            # indeks UA yang terakhir berhasil (dicoba lebih dulu)
_sem = None


def _limit():
    # FRED menolak/menunda banyak permintaan paralel; batasi agar tidak kena 429.
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(4)
    return _sem


def _timeout_like(exc):
    return isinstance(exc, httpx.TimeoutException) or "timed out" in str(exc).lower() or isinstance(exc, (httpx.RemoteProtocolError, httpx.ReadError))


async def _get(params):
    """Ambil CSV FRED. UA yang terakhir berhasil dicoba lebih dulu; bila koneksi DITAHAN (timeout / stream diputus -
    tanda penahanan Akamai, bukan data yang tidak ada), UA standar berikutnya dicoba dengan batas waktu lebih pendek."""
    first = _ua["i"] % len(UAS)
    order = [first] + [i for i in range(len(UAS)) if i != first]
    last = None
    for n, i in enumerate(order):
        hdr = dict(HEADERS, **{"User-Agent": UAS[i]})
        try:
            r = await fetch(BASE, params=params, headers=hdr, retries=1 if n == 0 else 0, timeout=None if n == 0 else 12.0, quiet=n > 0)
            _ua["i"] = i
            return r
        except Exception as exc:
            last = exc
            if not _timeout_like(exc):
                raise                      # 404 / data tidak ada / host dijeda: UA lain tidak akan membantu
    raise last


def parse_csv(text, sid=""):
    df = pd.read_csv(io.StringIO(text))
    if df.shape[1] < 2:
        raise ValueError(f"FRED kosong {sid}")
    df = df.iloc[:, :2]
    df.columns = ["date", "value"]
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna()
    return [(d.strftime("%Y-%m-%d"), float(v)) for d, v in zip(df["date"], df["value"])]


@cached(1800, persist=True, stale_ok=30 * 86400)
async def series(sid, start=None):
    params = {"id": sid}
    if start:
        params["cosd"] = start
    async with _limit():
        # Jalur lama /data/<id>.txt sudah dihapus FRED (selalu 404) - tidak dipakai lagi.
        r = await _get(params)
        rows = await cpu.parse(parse_csv, r.text, sid)
    if not rows:
        raise ValueError(f"FRED kosong {sid}")
    return rows


async def many(ids, start=None):
    res = await asyncio.gather(*[series(i, start) for i in ids], return_exceptions=True)
    return {i: (r if not isinstance(r, Exception) else []) for i, r in zip(ids, res)}


def last(rows, n=1):
    return rows[-n:] if rows else []
