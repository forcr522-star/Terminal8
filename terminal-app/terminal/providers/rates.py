import asyncio
import csv
import io
import re
import datetime as dt
import pandas as pd
from .. import cpu
from ..http import fetch, get_text, cached
from ..universe import COUNTRIES, COUNTRY_ORDER, CB_FEEDS, CB_NEWS_QUERY
from . import fred, annual, yields
from . import news as N

BIS = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/D.{codes}"
FRED_POLICY = {"US": "DFEDTARU", "EU": "ECBDFR", "JP": "IRSTCB01JPM156N", "GB": "IUDSOIA", "CA": "IRSTCB01CAM156N", "AU": "IRSTCB01AUM156N"}
FRED_BS = {"US": ("WALCL", 1e6, "USD"), "EU": ("ECBASSETSW", 1e6, "EUR"), "JP": ("JPNASSETS", 1e8, "JPY")}
# BIS "Central bank total assets" (WS_CBTA): total aset bank sentral BULANAN, mata uang lokal, untuk ke-10 negara.
BIS_CBTA = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBTA/1.0/M.{codes}"
BS_NOTE = "Data neraca bank sentral negara ini belum tersedia dari BIS / sumber resmi gratis saat ini."


def parse_cbta(text):
    """CSV BIS WS_CBTA -> {kode_area_BIS: (mata_uang, [(YYYY-MM-01, nilai_absolut)])}. Hanya mata uang lokal (XDC), tanpa
    penyesuaian patahan (TRANSFORMATION=N; bila tidak ada, pakai B). UNIT_MULT = pangkat 10 (9 = miliar)."""
    rows = list(csv.DictReader(io.StringIO(text)))
    best = {}
    for r in rows:
        if r.get("UNIT_MEASURE") != "XDC" or not r.get("OBS_VALUE") or r.get("FREQ", "M") != "M":
            continue
        try:
            v = float(r["OBS_VALUE"]) * 10 ** int(r.get("UNIT_MULT") or 0)
        except ValueError:
            continue
        area, tr = r["REF_AREA"].split(":")[0].strip(), r.get("TRANSFORMATION") or "N"
        best.setdefault(area, {}).setdefault(tr, (r.get("CURRENCY") or "", []))[1].append((r["TIME_PERIOD"][:7] + "-01", v))
    out = {}
    for area, by in best.items():
        ccy, pts = by.get("N") or by.get("B") or next(iter(by.values()))
        out[area] = (ccy, sorted(set(pts)))
    return out


@cached(12 * 3600, persist=True, stale_ok=60 * 86400)
async def cbta_all():
    codes = "+".join(COUNTRIES[c]["bis"] for c in COUNTRY_ORDER)
    start = (dt.date.today() - dt.timedelta(days=365 * 5)).strftime("%Y-%m")
    r = await fetch(BIS_CBTA.format(codes=codes), params={"startPeriod": start, "format": "csv"}, headers={"Accept": "text/csv"}, retries=1)
    out = await cpu.parse(parse_cbta, r.text)
    if not out:
        raise ValueError("BIS WS_CBTA kosong")
    inv = {COUNTRIES[c]["bis"]: c for c in COUNTRY_ORDER}
    return {inv[a]: v for a, v in out.items() if a in inv}


def parse_policy_csv(text):
    """CSV kebijakan suku bunga BIS -> {cc: [(tanggal, nilai)]}."""
    df = pd.read_csv(io.StringIO(text))
    cols = {c.upper(): c for c in df.columns}
    area = cols.get("REF_AREA") or next(c for c in df.columns if "REF_AREA" in c.upper())
    per = cols.get("TIME_PERIOD") or next(c for c in df.columns if "TIME_PERIOD" in c.upper())
    val = cols.get("OBS_VALUE") or next(c for c in df.columns if "OBS_VALUE" in c.upper())
    df[area] = df[area].astype(str).str.split(":").str[0].str.strip()
    out = {}
    inv = {COUNTRIES[c]["bis"]: c for c in COUNTRY_ORDER}
    for a, g in df.groupby(area):
        cc = inv.get(a)
        if not cc:
            continue
        g = g.sort_values(per)
        out[cc] = [(str(d)[:10], float(v)) for d, v in zip(g[per], g[val]) if pd.notna(v)]
    return out


@cached(6 * 3600, persist=True, stale_ok=30 * 86400)
async def policy_all():
    codes = "+".join(COUNTRIES[c]["bis"] for c in COUNTRY_ORDER)
    start = (dt.date.today() - dt.timedelta(days=365 * 6)).isoformat()
    r = await fetch(BIS.format(codes=codes), params={"startPeriod": start, "format": "csv"}, headers={"Accept": "text/csv"}, retries=1)
    out = await cpu.parse(parse_policy_csv, r.text)        # pandas: bukan di event loop
    if not out:
        raise ValueError("BIS kosong")
    return out


async def policy(cc):
    try:
        allp = await policy_all()
        if cc in allp and allp[cc]:
            return allp[cc]
    except Exception:
        pass
    sid = FRED_POLICY.get(cc)
    if sid:
        try:
            return await fred.series(sid, start=str(dt.date.today().year - 6) + "-01-01")
        except Exception:
            return []
    return []


async def policy_map():
    """Suku bunga kebijakan semua negara; bila BIS gagal, lengkapi dari FRED per negara."""
    try:
        return await policy_all()
    except Exception:
        res = await asyncio.gather(*[policy(c) for c in COUNTRY_ORDER], return_exceptions=True)
        return {c: r for c, r in zip(COUNTRY_ORDER, res) if not isinstance(r, Exception) and r}


def decisions(rows):
    out = []
    prev = None
    for d, v in rows:
        if prev is None or abs(v - prev) > 1e-9:
            out.append(dict(date=d, rate=v, change=(v - prev) if prev is not None else None))
        prev = v
    return out[-14:]


@cached(1800, persist=True, stale_ok=14 * 86400)
async def yields_for(cc):
    return await yields.collect(cc)


async def _yields(cc):
    return await yields_for(cc)


def _by(curve, tenor):
    return next((c for c in curve if c["tenor"] == tenor), None)


@cached(21600, persist=True, stale_ok=30 * 86400)
async def cds(cc):
    wgb = COUNTRIES[cc]["wgb"]
    html = await get_text(f"https://www.worldgovernmentbonds.com/cds-historical-data/{wgb}/5-years/", retries=0)
    m = re.search(r"5 Years CDS[^0-9]{0,80}([0-9]+(?:\.[0-9]+)?)", re.sub(r"<[^>]+>", " ", html))
    if not m:
        raise ValueError("CDS tidak ditemukan di halaman")
    return float(m.group(1))


CDS_ENABLED = False   # halaman CDS worldgovernmentbonds kini diisi JavaScript (angka "----"): permintaannya selalu gagal


async def _cds(cc):
    """CDS 5Y best-effort. Sumbernya tidak lagi bisa dibaca tanpa JavaScript -> dimatikan agar tidak membuang 10
    permintaan per pembaruan (kolom/kartu CDS otomatis disembunyikan saat kosong)."""
    if not CDS_ENABLED:
        return None
    try:
        return await cds(cc)
    except Exception:
        return None


async def _bs_ecb():
    """Neraca konsolidasi Eurosystem (total aset, mingguan, juta EUR) langsung dari ECB Data Portal."""
    start = (dt.date.today() - dt.timedelta(days=3 * 365)).isoformat()
    txt = await get_text("https://data-api.ecb.europa.eu/service/data/ILM/W.U2.C.T000000.Z5.Z01", params={"format": "csvdata", "startPeriod": start}, retries=1)
    rows = yields.parse_ecb_csv(txt)
    if not rows:
        raise ValueError("ECB ILM kosong")
    return [(d, v * 1e6) for d, v in rows], "EUR"


async def _bs_fred(cc):
    sid, scale, ccy = FRED_BS[cc]
    rows = await fred.series(sid, start=str(dt.date.today().year - 3) + "-01-01")
    if not rows:
        raise ValueError("FRED kosong")
    return [(d, v * scale) for d, v in rows], ccy


async def _bs_bis(cc):
    allb = await cbta_all()
    if cc not in allb or not allb[cc][1]:
        raise ValueError("BIS WS_CBTA tanpa data untuk " + cc)
    ccy, rows = allb[cc]
    return rows, ccy or COUNTRIES[cc]["currency"]


@cached(21600, persist=True, stale_ok=30 * 86400)
async def balance_sheet(cc):
    """Total aset bank sentral, SAMA untuk semua negara. Rantai: (EU) ECB mingguan -> (US/EU/JP) FRED mingguan -> BIS bulanan
    (ke-10 negara). Bila semua gagal: series kosong + alasan (UI menampilkan alasannya)."""
    chain = (([("ECB Data Portal", _bs_ecb)] if cc == "EU" else []) + ([("FRED", lambda: _bs_fred(cc))] if cc in FRED_BS else [])
             + [("BIS", lambda: _bs_bis(cc))])
    err = None
    for name, fn in chain:
        try:
            rows, ccy = await fn()
            from .. import health
            if err and cc in FRED_BS:
                health.cover("fred.stlouisfed.org", name)
            return dict(series=rows[-60:], latest=rows[-1][1], unit=ccy, reason=None, src=name, freq="bulanan" if name == "BIS" else "mingguan")
        except Exception as exc:
            err = exc
    return dict(series=[], latest=None, unit=None, reason=BS_NOTE, src=None, error=f"{type(err).__name__}: {str(err)[:120]}")


async def inflation(cc):
    """Inflasi CPI YoY terbaru: AS dari FRED (bulanan), negara lain dari IMF/World Bank (tahunan)."""
    try:
        if cc == "US":
            rows = await fred.series("CPIAUCSL", start=str(dt.date.today().year - 3) + "-01-01")
            if len(rows) > 13:
                return dict(value=(rows[-1][1] / rows[-13][1] - 1) * 100, asof=rows[-1][0], src="FRED (bulanan)")
        s = await annual.series("PCPIPCH", cc)
        y, v = annual.latest(s)
        if v is not None:
            return dict(value=v, asof=str(y), src="IMF/World Bank (tahunan)")
    except Exception:
        pass
    return None


@cached(900)
async def overview():
    pol = await policy_map()
    ys = await asyncio.gather(*[_yields(c) for c in COUNTRY_ORDER], return_exceptions=True)
    cs = await asyncio.gather(*[_cds(c) for c in COUNTRY_ORDER])
    us10 = None
    if not isinstance(ys[0], Exception):
        c = _by(ys[0]["curve"], "10Y")
        us10 = c["y"] if c else None
    rows = []
    for i, cc in enumerate(COUNTRY_ORDER):
        rate = pol.get(cc, [])[-1][1] if pol.get(cc) else None
        y10 = y2 = None
        ysrc, ynote = None, None
        if not isinstance(ys[i], Exception):
            c10, c2 = _by(ys[i]["curve"], "10Y"), _by(ys[i]["curve"], "2Y")
            y10, y2 = (c10["y"] if c10 else None), (c2["y"] if c2 else None)
            ysrc = ys[i]["src"]
            if y10 is None or y2 is None:
                ynote = "; ".join(f"{k}: {v}" for k, v in ys[i]["missing"].items())
        else:
            ynote = str(ys[i])[:120]
        # ujung pendek & spread: aturan yang SAMA dengan tampilan negara (2s10s; bila 2Y tidak ada -> tenor terpendek)
        short_t = y_short = sp_lbl = None
        spread = ((y10 - y2) * 100) if y10 is not None and y2 is not None else None
        if not isinstance(ys[i], Exception):
            curve = ys[i]["curve"]
            sc = _by(curve, "2Y") or next((c for c in curve if c["tenor"] != "10Y"), None)
            short_t, y_short = (sc["tenor"], sc["y"]) if sc else (None, None)
            hist = {t: v for t, v in (ys[i].get("hist") or {}).items() if len(v) > 1}
            pair = spread_pair(hist)
            sp_lbl = spread_label(pair)
            if spread is None:
                sh = spread_series(hist, pair)
                spread = sh[-1][1] if sh else None
        rows.append(dict(cc=cc, name=COUNTRIES[cc]["name"], cb=COUNTRIES[cc]["cb"], policy=rate, y10=y10, y2=y2, spread_us=((y10 - us10) * 100) if y10 is not None and us10 is not None else None,
                         curve=spread, curve_label=sp_lbl or ("2s10s" if spread is not None else None), short_tenor=short_t, y_short=y_short,
                         cds=cs[i], ysrc=ysrc, ynote=ynote))
    rates = [r["policy"] for r in rows if r["policy"] is not None]
    y10s = [r["y10"] for r in rows if r["y10"] is not None]
    inv = len([r for r in rows if r["curve"] is not None and r["curve"] < 0 and r["curve_label"] == "2s10s"])
    n_curve = len([r for r in rows if r["curve"] is not None and r["curve_label"] == "2s10s"])
    cd = [r["cds"] for r in rows if r["cds"] is not None]
    return dict(rows=rows, avg_policy=sum(rates) / len(rates) if rates else None, avg_y10=sum(y10s) / len(y10s) if y10s else None, inverted=inv, n_curve=n_curve,
                avg_cds=sum(cd) / len(cd) if cd else None, n_yield=len(y10s), n_policy=len(rates))


TENOR_ORDER = {t: i for i, t in enumerate(yields.TENORS)}


def spread_pair(hist):
    """Pasangan tenor untuk grafik spread kurva, SAMA aturannya untuk semua negara: 2Y-10Y bila ada; bila tidak, 10Y
    (atau tenor terpanjang) dikurangi tenor terpendek yang punya riwayat. Mengembalikan (panjang, pendek) atau None."""
    ok = sorted((t for t, v in hist.items() if len(v) > 1), key=TENOR_ORDER.get)
    if "10Y" in ok and "2Y" in ok:
        return "10Y", "2Y"
    if len(ok) < 2:
        return None
    long = "10Y" if "10Y" in ok else ok[-1]
    short = next(t for t in ok if t != long)
    return long, short


def spread_series(hist, pair):
    """Spread (bps) per tanggal yang sama-sama ada di kedua tenor (tanpa isi-ke-depan: tidak ada nilai rekaan)."""
    if not pair:
        return []
    m = dict(hist[pair[1]])
    return [(d, round((v - m[d]) * 100, 1)) for d, v in hist[pair[0]] if d in m]


def spread_label(pair):
    if not pair:
        return None
    lo, sh = pair
    return "2s10s" if pair == ("10Y", "2Y") else f"{sh}–{lo}"


@cached(900)
async def country(cc):
    pol, yl, bs, cd, infl = await asyncio.gather(policy(cc), _yields(cc), balance_sheet(cc), _cds(cc), inflation(cc), return_exceptions=True)
    pol = [] if isinstance(pol, Exception) else pol
    yl = dict(curve=[], h10=[], h2=[], hist={}, src=None, notes=[], missing={"2Y": "sumber gagal", "10Y": "sumber gagal"}) if isinstance(yl, Exception) else yl
    bs = dict(series=[], latest=None, unit=None, reason=BS_NOTE, src=None) if isinstance(bs, Exception) else bs
    cd = None if isinstance(cd, Exception) else cd
    infl = None if isinstance(infl, Exception) else infl
    c10, c2 = _by(yl["curve"], "10Y"), _by(yl["curve"], "2Y")
    spread = ((c10["y"] - c2["y"]) * 100) if c10 and c2 else None
    hist = {t: v[-250:] for t, v in (yl.get("hist") or {}).items() if len(v) > 1}
    pair = spread_pair(hist)
    sp_hist = spread_series(hist, pair)
    if spread is None and sp_hist:
        spread = sp_hist[-1][1]
    # ujung pendek kurva untuk kartu KPI: 2Y bila ada, jika tidak tenor terpendek yang tersedia
    short = c2 or next((c for c in yl["curve"] if c["tenor"] != "10Y"), None)
    official = []
    if cc in CB_FEEDS:
        official = await N.fetch_feed_url(CB_FEEDS[cc], COUNTRIES[cc]["cb"], [], 6)
    wire = await N.fetch_feed_url(N.gn(CB_NEWS_QUERY[cc], "id" if cc == "ID" else "en", "3d"), "Google", ["MARKETS"], 16)
    stmt = official[0] if official else (wire[0] if wire else None)
    cat = wire[1] if len(wire) > 1 else (wire[0] if wire else None)
    ds = decisions(pol)
    ph = pol[-1500:]
    if len(ph) > 400:
        step = len(ph) // 400 + 1
        ph = ph[::step] + [ph[-1]]
    rate = pol[-1][1] if pol else None
    chg12 = None
    if pol:
        cut = (dt.date.fromisoformat(pol[-1][0]) - dt.timedelta(days=365)).isoformat()
        old = [v for d, v in pol if d <= cut]
        chg12 = rate - old[-1] if old else None
    real = rate - infl["value"] if rate is not None and infl else None
    return dict(cc=cc, name=COUNTRIES[cc]["name"], cb=COUNTRIES[cc]["cb"], policy=rate, policy_asof=pol[-1][0] if pol else None, policy_chg_12m=chg12, spread_2s10s=spread,
                y10=c10["y"] if c10 else None, y2=c2["y"] if c2 else None, y10_chg=(c10["y"] - c10["prev"]) if c10 and c10["prev"] is not None else None, cds=cd,
                inflation=infl, real_rate=real, curve=yl["curve"], h10=yl["h10"][-250:], h2=yl["h2"][-250:], ysrc=yl.get("src"), ymissing=yl.get("missing", {}), ynotes=yl.get("notes", []),
                hist=hist, spread_label=spread_label(pair) or "2s10s", spread_hist=sp_hist,
                short_tenor=short["tenor"] if short else None, y_short=short["y"] if short else None,
                policy_hist=ph, decisions=ds, balance=bs, statement=stmt, catalyst=cat, wire=wire, official=official)
