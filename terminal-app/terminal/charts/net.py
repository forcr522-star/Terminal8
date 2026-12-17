"""Akses jaringan bersama menu CHART (REST publik, tanpa API key). Memakai klien HTTP terminal (terminal/http.py):
retry, jeda otomatis saat sumber membatasi (HTTP 429), cadangan DNS, dan pencatatan status sumber."""
from .. import http as H
from . import settings as C

_order = {"binance": list(C.BINANCE_REST), "binancef": list(C.BINANCE_FAPI), "yahoo": list(C.YAHOO_HOSTS)}


async def _first_ok(kind, path, params, timeout):
    """Coba host berurutan. Host yang berhasil dipindah ke depan (permintaan berikutnya langsung ke host yang berfungsi)."""
    hosts = _order[kind]
    last = None
    for i, host in enumerate(list(hosts)):
        try:
            r = await H.fetch(host + path, params=params, retries=1, quiet=i < len(hosts) - 1, timeout=timeout)
            if i:
                hosts.remove(host)
                hosts.insert(0, host)
            H.cover_others(hosts, host)
            return r.json()
        except Exception as exc:          # host berikutnya (mis. 451 = Binance diblokir di lokasi server)
            last = exc
    raise last or RuntimeError(f"tidak ada host {kind}")


async def binance(path, params=None, timeout=25):
    return await _first_ok("binance", path, params, timeout)


async def binancef(path, params=None, timeout=25):
    """Binance USDS-M Futures (fapi): katalog perpetual, ticker 24 jam, klines."""
    return await _first_ok("binancef", path, params, timeout)


async def yahoo_chart(ysym, params, timeout=25):
    """Yahoo Finance chart API v8 (tanpa cookie/crumb). Mengembalikan result[0] (meta, timestamp, indicators)."""
    from urllib.parse import quote
    j = await _first_ok("yahoo", "/v8/finance/chart/" + quote(ysym, safe="=^-."), dict(params, includePrePost="false"), timeout)
    chart = (j or {}).get("chart") or {}
    if chart.get("error"):
        e = chart["error"]
        raise ValueError(f"Yahoo: {e.get('code') or ''} {e.get('description') or e}".strip())
    res = (chart.get("result") or [None])[0]
    if not res:
        raise ValueError(f"Yahoo: data kosong untuk {ysym}")
    return res


async def pyth(path, params, timeout=25, base=None):
    r = await H.fetch((base or C.PYTH_BENCH) + path, params=params, retries=1, timeout=timeout)
    return r.json()
