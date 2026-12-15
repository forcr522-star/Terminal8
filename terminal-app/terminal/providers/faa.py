"""STATUS BANDARA AS (FAA NAS Status, XML publik, tanpa key) — KONTEKS layer AIRPLANE.

Program resmi FAA: Ground Stop (penerbangan ke bandara dihentikan), Ground Delay Program (penundaan terjadwal),
keterlambatan kedatangan/keberangkatan, dan penutupan bandara. Penyebab umum: cuaca, volume, peralatan, keamanan.
Ground stop massal / penutupan bandara besar = gangguan logistik & perjalanan (maskapai, kargo udara).
Sumber opsional: gagal -> daftar kosong + keterangan.
"""
import re

from lxml import etree

from ..http import get_text, cached
from .. import health

URL = "https://nasstatus.faa.gov/api/airport-status-information"
health.mark_optional("nasstatus.faa.gov")
HDR = {"User-Agent": "MarketTerminal/1.0 (open-data client)", "Accept": "application/xml, text/xml, */*"}
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, recover=True)
KIND = {"GS": "Ground stop", "GDP": "Ground delay", "DLY": "Keterlambatan", "CLS": "Penutupan"}
RANK = {"CLS": 3, "GS": 2, "GDP": 1, "DLY": 0}
_NARROW = re.compile(r"NON-?SCHED|TRANSIENT|GENERAL AVIATION|\bGA\b|PPR", re.I)
# koordinat bandara besar AS (FAA Core 30 + bandara sibuk lain) -> penanda tetap tampil walau daftar bandara dunia gagal dimuat
COORD = {
    "ATL": (33.641, -84.428), "BOS": (42.366, -71.010), "BWI": (39.175, -76.668), "CLT": (35.214, -80.947), "DCA": (38.851, -77.040),
    "DEN": (39.856, -104.674), "DFW": (32.900, -97.040), "DTW": (42.216, -83.355), "EWR": (40.690, -74.175), "FLL": (26.074, -80.151),
    "HNL": (21.319, -157.923), "IAD": (38.953, -77.457), "IAH": (29.990, -95.337), "JFK": (40.641, -73.778), "LAS": (36.084, -115.154),
    "LAX": (33.942, -118.409), "LGA": (40.777, -73.874), "MCO": (28.431, -81.308), "MDW": (41.787, -87.752), "MEM": (35.042, -89.977),
    "MIA": (25.796, -80.287), "MSP": (44.885, -93.222), "ORD": (41.974, -87.907), "PHL": (39.874, -75.242), "PHX": (33.435, -112.010),
    "SAN": (32.734, -117.193), "SEA": (47.450, -122.309), "SFO": (37.621, -122.379), "SLC": (40.790, -111.979), "TPA": (27.976, -82.533),
    "AUS": (30.198, -97.666), "BNA": (36.126, -86.677), "STL": (38.750, -90.375), "PDX": (45.590, -122.595), "OAK": (37.713, -122.220),
    "SJC": (37.364, -121.929), "SMF": (38.695, -121.591), "MSY": (29.993, -90.258), "RDU": (35.880, -78.788), "CLE": (41.406, -81.854),
    "PIT": (40.492, -80.233), "IND": (39.717, -86.294), "CMH": (39.998, -82.892), "MCI": (39.298, -94.714), "SAT": (29.534, -98.470),
    "HOU": (29.645, -95.279), "DAL": (32.847, -96.852), "BDL": (41.939, -72.683), "PBI": (26.683, -80.096), "RSW": (26.536, -81.755),
    "JAX": (30.494, -81.688), "CVG": (39.049, -84.668), "MKE": (42.947, -87.897), "ANC": (61.174, -149.996), "SNA": (33.676, -117.868),
    "BUR": (34.201, -118.359), "ONT": (34.056, -117.601), "ABQ": (35.040, -106.609), "TUS": (32.116, -110.941), "OGG": (20.899, -156.431),
    "TEB": (40.850, -74.061), "HPN": (41.067, -73.708), "ISP": (40.795, -73.100), "SWF": (41.504, -74.105), "BUF": (42.940, -78.732),
    "SDF": (38.174, -85.736), "RIC": (37.505, -77.320), "ORF": (36.895, -76.201), "CHS": (32.899, -80.041), "SAV": (32.127, -81.202),
    "OMA": (41.303, -95.894), "OKC": (35.393, -97.601), "TUL": (36.198, -95.888), "BOI": (43.564, -116.223), "RNO": (39.499, -119.768),
    "ELP": (31.807, -106.378), "BHM": (33.564, -86.752), "ALB": (42.748, -73.802), "PVD": (41.724, -71.428), "SJU": (18.439, -66.002),
}


def minutes(s, default=None):
    """'1 hour and 15 minutes' / '45 minutes' / '2 hours' / '30' -> menit."""
    s = str(s or "")
    h = re.search(r"(\d+)\s*hour", s, re.I)
    m = re.search(r"(\d+)\s*min", s, re.I)
    if not h and not m:
        n = re.match(r"\s*(\d+)", s)
        return int(n.group(1)) if n else default
    return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0)


def _t(el, tag):
    x = el.find(".//" + tag)
    return (x.text or "").strip() if x is not None and x.text else ""


def parse(text):
    """XML FAA -> daftar {arpt, kind, reason, avg, max, end} (satu baris per bandara, jenis terberat). Rusak -> None."""
    if not text or "<" not in text:
        return None
    try:
        root = etree.fromstring(text.encode("utf-8", "replace"), parser=_PARSER)
    except etree.XMLSyntaxError:
        return None
    if root is None:
        return None
    out = {}

    def put(arpt, kind, reason, avg=None, mx=None, end=None):
        arpt = arpt.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{3,4}", arpt):
            return
        cur = out.get(arpt)
        if cur is None or RANK[kind] > RANK[cur["kind"]]:
            out[arpt] = dict(arpt=arpt, kind=kind, label=KIND[kind], reason=reason[:120] or None, avg=avg, max=mx, end=end or None)

    for el in root.iter("Ground_Delay"):
        put(_t(el, "ARPT"), "GDP", _t(el, "Reason"), minutes(_t(el, "Avg")), minutes(_t(el, "Max")))
    for el in root.iter("Program"):
        if el.getparent() is not None and el.getparent().tag == "Ground_Stop_List":
            put(_t(el, "ARPT"), "GS", _t(el, "Reason"), end=_t(el, "End_Time"))
    for el in root.iter("Ground_Stop"):
        put(_t(el, "ARPT"), "GS", _t(el, "Reason"), end=_t(el, "End_Time"))
    for el in root.iter("Delay"):
        mn, mx = minutes(_t(el, "Min")), minutes(_t(el, "Max"))
        avg = round((mn + mx) / 2) if mn is not None and mx is not None else (mx or mn)
        put(_t(el, "ARPT"), "DLY", _t(el, "Reason"), avg, mx)
    for el in root.iter("Airport"):
        if el.getparent() is None or el.getparent().tag != "Airport_Closure_List":
            continue
        reason = _t(el, "Reason")
        if _NARROW.search(reason):                     # penutupan sempit (mis. hanya GA tak terjadwal) bukan gangguan maskapai
            continue
        put(_t(el, "ARPT"), "CLS", reason, end=_t(el, "Reopen"))
    upd = _t(root, "Update_Time") if root.tag != "Update_Time" else (root.text or "")
    return dict(items=sorted(out.values(), key=lambda x: (-RANK[x["kind"]], -(x["avg"] or 0), x["arpt"])), updated=upd[:60] or None)


@cached(300, persist=True, stale_ok=3 * 3600)
async def status():
    txt = await get_text(URL, headers=HDR, retries=1, quiet=True)
    out = parse(txt)
    if out is None:
        raise ValueError("FAA: format tidak dikenal")
    return out
