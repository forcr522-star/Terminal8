"""CRYPTO FEAR & GREED INDEX (alternative.me, gratis, tanpa key) — konteks sentimen kripto, tidak dipakai SIGNAL.

Indeks 0-100 harian (volatilitas, momentum/volume, media sosial, dominasi BTC, tren pencarian) dari alternative.me.
0-24 Extreme Fear · 25-44 Fear · 45-55 Neutral · 56-75 Greed · 76-100 Extreme Greed (label sumber, diterjemahkan).
"""
import math

from ..http import get_json, cached
from .. import health

URL = "https://api.alternative.me/fng/"
health.mark_optional("api.alternative.me")
HDR = {"User-Agent": "MarketTerminal/1.0 (open-data client)", "Accept": "application/json"}
ID = {"extreme fear": "Takut ekstrem", "fear": "Takut", "neutral": "Netral", "greed": "Serakah", "extreme greed": "Serakah ekstrem"}


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def parse(j):
    """Respons alternative.me -> {value, label, ts, chg1, chg7, hist:[[ts, nilai], ...] lama->baru}. Format salah -> None."""
    rows = (j or {}).get("data") if isinstance(j, dict) else None
    if not isinstance(rows, list):
        return None
    pts = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        v, ts = _num(r.get("value")), _num(r.get("timestamp"))
        if v is None or ts is None or not 0 <= v <= 100:
            continue
        pts.append((ts, v, str(r.get("value_classification") or "").strip()))
    if not pts:
        return None
    pts.sort()
    ts, v, lab = pts[-1]

    def back(n):
        return v - pts[-1 - n][1] if len(pts) > n else None

    return dict(value=round(v), label=ID.get(lab.lower(), lab or "?"), label_en=lab or None, ts=ts, chg1=back(1), chg7=back(7),
                hist=[[p[0], p[1]] for p in pts[-30:]], source="alternative.me")


@cached(1800, persist=True, stale_ok=48 * 3600)
async def crypto_fng():
    j = await get_json(URL, params={"limit": 30, "format": "json"}, headers=HDR, retries=1, quiet=True)
    out = parse(j)
    if out is None:
        raise ValueError("Fear & Greed: format tidak dikenal")
    return out
