"""INTERNET & SIBER (gratis, tanpa key) — KONTEKS untuk layer CYBER, bukan pemicu sinyal.

  IODA (Georgia Tech)  gangguan internet per negara 24 jam terakhir (BGP, ping aktif, teleskop darknet). Pemadaman
                       internet nasional sering menyertai kerusuhan, kudeta, ujian nasional, perang, atau bencana.
                       api.ioda.inetintel.cc.gatech.edu/v2/outages/summary?from=..&until=..&entityType=country
  CISA KEV             katalog resmi AS kerentanan yang SUDAH dieksploitasi (vendor & produk; ditandai bila dipakai
                       ransomware). Kerentanan baru pada vendor besar (Microsoft, Cisco, Fortinet, Ivanti, ...) = risiko
                       berita siber. www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json
Sumber opsional: gagal -> daftar kosong + keterangan, terminal tetap berjalan.
"""
import math
import time
from datetime import datetime, timezone

from ..http import get_json, cached
from .. import health

IODA_URL = "https://api.ioda.inetintel.cc.gatech.edu/v2/outages/summary"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
for _h in ("api.ioda.inetintel.cc.gatech.edu", "www.cisa.gov"):
    health.mark_optional(_h)
HDR = {"User-Agent": "MarketTerminal/1.0 (open-data client)", "Accept": "application/json"}
IODA_WINDOW_H = 24
KEV_DAYS = 30


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


# ---------------------------------------------------------------- IODA
def parse_ioda(j):
    """Ringkasan IODA -> [{cc, name, score, events, by:{sumber: skor}}] (skor terbesar dulu). Hanya entitas negara."""
    data = (j or {}).get("data") if isinstance(j, dict) else None
    if isinstance(data, dict):                       # beberapa versi API membungkus daftar di dalam objek
        data = next((v for v in data.values() if isinstance(v, list)), None)
    if not isinstance(data, list):
        return None
    out = {}
    for r in data:
        if not isinstance(r, dict):
            continue
        ent = r.get("entity") or {}
        if str(ent.get("type") or "country").lower() != "country":
            continue
        cc = str(ent.get("code") or "").strip().upper()
        if len(cc) != 2 or not cc.isalpha():
            continue
        sc = r.get("scores") or {}
        overall = _num(sc.get("overall"))
        if overall is None:
            vals = [_num(v) for v in sc.values()]
            vals = [v for v in vals if v is not None]
            overall = max(vals) if vals else None
        if overall is None or overall <= 0:
            continue
        by = {str(k)[:20]: round(_num(v)) for k, v in sc.items() if k != "overall" and _num(v) is not None}
        ev = _num(r.get("event_cnt"))
        cur = out.get(cc)
        if cur is None or overall > cur["score"]:
            out[cc] = dict(cc=cc, name=str(ent.get("name") or cc).strip()[:60], score=round(overall), events=int(ev) if ev else None, by=by)
    return sorted(out.values(), key=lambda x: -x["score"])


def ioda_level(score):
    """Skor IODA bersifat relatif (besar = gangguan luas/lama). Ambang dibuat terminal untuk tampilan saja."""
    return "BERAT" if score >= 100000 else "SEDANG" if score >= 10000 else "RINGAN"


@cached(900, persist=True, stale_ok=12 * 3600)
async def outages():
    now = int(time.time())
    j = await get_json(IODA_URL, params={"from": now - IODA_WINDOW_H * 3600, "until": now, "entityType": "country"},
                       headers=HDR, retries=1, quiet=True)
    out = parse_ioda(j)
    if out is None:
        raise ValueError("IODA: format tidak dikenal")
    for o in out:
        o["level"] = ioda_level(o["score"])
    return out


# ---------------------------------------------------------------- CISA KEV
def _day(s):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def parse_kev(j, now=None, days=KEV_DAYS):
    """Katalog KEV -> entri yang DITAMBAHKAN <= `days` hari terakhir (terbaru dulu) + jumlah per vendor. Format salah -> None."""
    now = time.time() if now is None else now
    vs = (j or {}).get("vulnerabilities") if isinstance(j, dict) else None
    if not isinstance(vs, list):
        return None
    items, vendors = [], {}
    for v in vs:
        if not isinstance(v, dict):
            continue
        cve = str(v.get("cveID") or "").strip()
        ts = _day(v.get("dateAdded"))
        # tanggal CISA (zona waktu AS, di belakang UTC) jatuh pada 00:00 UTC hari itu -> entri sah tidak pernah > now;
        # tanggal sesudah `now` dibuang (tanpa data masa depan saat diputar ulang)
        if not cve.startswith("CVE-") or ts is None or ts > now or now - ts > days * 86400:
            continue
        vendor = str(v.get("vendorProject") or "?").strip()[:40]
        items.append(dict(cve=cve, vendor=vendor, product=str(v.get("product") or "").strip()[:50],
                          name=str(v.get("vulnerabilityName") or "").strip()[:120], ts=ts,
                          ransomware=str(v.get("knownRansomwareCampaignUse") or "").strip().lower() == "known",
                          due=str(v.get("dueDate") or "")[:10] or None,
                          link="https://nvd.nist.gov/vuln/detail/" + cve))
        vendors[vendor] = vendors.get(vendor, 0) + 1
    items.sort(key=lambda x: (-x["ts"], x["cve"]))
    return dict(items=items, vendors=sorted(vendors.items(), key=lambda kv: -kv[1])[:12], total=len(vs),
                version=str((j or {}).get("catalogVersion") or "")[:20] or None)


@cached(6 * 3600, persist=True, stale_ok=72 * 3600)
async def kev():
    j = await get_json(KEV_URL, headers=HDR, retries=1, quiet=True)
    out = parse_kev(j)
    if out is None:
        raise ValueError("CISA KEV: format tidak dikenal")
    return out
