import asyncio
import datetime as dt
import io
import zipfile

import pandas as pd

from .. import cpu, health
from ..http import fetch, get_json, cached
from ..universe import COT_TFF, COT_DISAGG, COT_ASSET_CLASSES

DS = {"tff": "gpe5-46if", "disagg": "72hh-3qpy"}
URL = "https://publicreporting.cftc.gov/resource/{}.json"
# Cadangan: arsip resmi per tahun di www.cftc.gov (isi & nama kolom sama dengan API Socrata di atas). Dipakai bila
# publicreporting.cftc.gov tidak menjawab (terukur: ConnectTimeout terus-menerus dari sebagian VPS).
HIST = "https://www.cftc.gov/files/dea/history/{f}_{y}.zip"
HIST_FILE = {"tff": "fut_fin_txt", "disagg": "fut_disagg_txt"}
KEEP = ("report_date_as_yyyy_mm_dd", "cftc_contract_market_code", "market_and_exchange_names", "open_interest_all")
EXCL = ("change", "pct", "traders", "spread", "conc", "chg")

GROUPS = {
    "tff": [("lev", "Leveraged Fund", ("lev_money",)), ("asset", "Asset Manager", ("asset_mgr",)), ("dealer", "Dealer", ("dealer",)), ("other", "Other Reportable", ("other_rept",))],
    "disagg": [("mm", "Managed Money", ("m_money",)), ("prod", "Producer/Merchant", ("prod_merc",)), ("swap", "Swap Dealer", ("swap",)), ("other", "Other Reportable", ("other_rept",))],
}


def _f(v):
    try:
        return float(v)
    except Exception:
        return None


def pick(row, tokens, side):
    for k, v in row.items():
        kk = k.lower()
        if all(t in kk for t in tokens) and side in kk and not any(e in kk for e in EXCL):
            return _f(v)
    return None


def _norm(kind, row):
    out = dict(date=str(row.get("report_date_as_yyyy_mm_dd", ""))[:10], oi=_f(row.get("open_interest_all")), code=row.get("cftc_contract_market_code"), name=row.get("market_and_exchange_names"))
    for gid, _, tokens in GROUPS[kind]:
        lo, sh = pick(row, tokens, "long"), pick(row, tokens, "short")
        out[gid + "_long"], out[gid + "_short"] = lo, sh
        out[gid + "_net"] = (lo - sh) if lo is not None and sh is not None else None
    return out


def _choose(rows):
    best = {}
    for r in rows:
        c = r.get("cftc_contract_market_code")
        best[c] = max(best.get(c, 0), _f(r.get("open_interest_all")) or 0)
    if not best:
        return None
    return max(best, key=best.get)


def hist_frame(content):
    """Zip arsip tahunan CFTC -> DataFrame ringkas dengan nama kolom gaya API Socrata (huruf kecil, '_' saja)."""
    z = zipfile.ZipFile(io.BytesIO(content))
    with z.open(z.namelist()[0]) as f:
        df = pd.read_csv(f, low_memory=False, dtype={"CFTC_Contract_Market_Code": str})
    df.columns = [c.strip().lower().replace("-", "_").replace("__", "_") for c in df.columns]
    pos = [c for c in df.columns if "positions" in c and c.endswith("_all") and ("long" in c or "short" in c) and "spread" not in c]
    df = df[[c for c in KEEP if c in df.columns] + pos].copy()
    df["cftc_contract_market_code"] = df["cftc_contract_market_code"].astype(str).str.strip()
    df["report_date_as_yyyy_mm_dd"] = df["report_date_as_yyyy_mm_dd"].astype(str).str[:10]
    return df


@cached(6 * 3600, persist=True, stale_ok=14 * 86400)
async def history(kind):
    """Laporan COT tahun ini + tahun lalu dari arsip www.cftc.gov (±1 & ±4 MB)."""
    y = dt.date.today().year
    frames, err = [], None
    for yy in (y, y - 1):
        try:
            r = await fetch(HIST.format(f=HIST_FILE[kind], y=yy), retries=1, timeout=60)
            frames.append(await cpu.run(hist_frame, r.content))
        except Exception as exc:          # awal Januari arsip tahun berjalan belum ada: tahun lalu saja cukup
            err = exc
    if not frames:
        raise err or ValueError("arsip CFTC kosong")
    return pd.concat(frames, ignore_index=True)


def _from_frame(df, code, like, limit):
    sub = df[df["cftc_contract_market_code"] == code] if code else df.iloc[0:0]
    if sub.empty and like:
        sub = df[df["market_and_exchange_names"].astype(str).str.upper().str.contains(like, regex=False)]
        if not sub.empty:
            recent = sub.sort_values("report_date_as_yyyy_mm_dd", ascending=False).head(30).to_dict("records")
            sub = sub[sub["cftc_contract_market_code"] == _choose(recent)]
    sub = sub.sort_values("report_date_as_yyyy_mm_dd", ascending=False).head(limit)
    return sub.to_dict("records")


async def _socrata(kind, code, like, limit):
    url = URL.format(DS[kind])
    rows = []
    if code:
        rows = await get_json(url, params={"$where": f"cftc_contract_market_code='{code}'", "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": limit})
    if not rows and like:
        rows = await get_json(url, params={"$where": f"upper(market_and_exchange_names) like '%{like}%'", "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": limit * 3})
        pick_code = _choose(rows[:30])
        rows = [r for r in rows if r.get("cftc_contract_market_code") == pick_code][:limit]
    return rows


@cached(3600)
async def instrument(kind, name, limit=104):
    table = COT_TFF if kind == "tff" else COT_DISAGG
    code, like, cls = table[name]
    try:
        rows = await _socrata(kind, code, like, limit)
        if not rows:
            raise ValueError("API CFTC kosong")
    except Exception:
        rows = await cpu.run(_from_frame, await history(kind), code, like, limit)   # pandas: tidak di event loop
        if not rows:
            raise
        health.cover("publicreporting.cftc.gov", "arsip CFTC (www.cftc.gov)")
    data = [_norm(kind, r) for r in rows]
    for i, d in enumerate(data):
        nxt = data[i + 1] if i + 1 < len(data) else None
        for gid, _, _ in GROUPS[kind]:
            cur, prev = d.get(gid + "_net"), (nxt or {}).get(gid + "_net")
            d[gid + "_chg"] = (cur - prev) if cur is not None and prev is not None else None
    return dict(kind=kind, name=name, cls=cls, groups=[dict(id=g, label=l) for g, l, _ in GROUPS[kind]], rows=data)


def kind_of(name):
    return "tff" if name in COT_TFF else "disagg"


async def asset_class_table(cls):
    names = COT_ASSET_CLASSES[cls]
    res = await asyncio.gather(*[instrument(kind_of(n), n, 30) for n in names], return_exceptions=True)
    out = []
    for n, r in zip(names, res):
        if isinstance(r, Exception) or not r["rows"]:
            continue
        out.append(r)
    return out


@cached(3600)
async def spec_net_commodities(weeks=6):
    names = ["Aluminum", "Copper", "Corn", "Crude Oil (WTI)", "Gold", "Natural Gas", "Silver", "Wheat", "Soybeans", "Coffee", "Cocoa", "Cotton", "Sugar", "Platinum", "Palladium"]
    res = await asyncio.gather(*[instrument("disagg", n, weeks + 2) for n in names], return_exceptions=True)
    out = []
    for n, r in zip(names, res):
        if isinstance(r, Exception) or not r["rows"]:
            continue
        nets = [x.get("mm_net") for x in r["rows"][:weeks]]
        out.append(dict(name=f"CFTC {n} speculative net positions", values=nets, dates=[x["date"] for x in r["rows"][:weeks]]))
    nas = await instrument("tff", "Nasdaq 100", weeks + 2)
    out.append(dict(name="CFTC Nasdaq 100 speculative net positions", values=[x.get("lev_net") for x in nas["rows"][:weeks]], dates=[x["date"] for x in nas["rows"][:weeks]]))
    return out


# ------------------------------------------------------------------------------------------------ RETAIL FUTURES (trader kecil)
# Posisi "non-reportable" = trader di bawah ambang pelaporan CFTC (spekulan kecil / ritel). Riwayat MINGGUAN resmi bertahun-
# tahun, gratis, tanpa key -> grafik riwayat sentimen retail langsung tersedia saat terminal dijalankan (riwayat Myfxbook
# hanya terbentuk dari snapshot yang dikumpulkan terminal sendiri; API Myfxbook tidak menyediakan riwayat).
# Arah: +1 = long kontrak = long pair (EUR futures ~ EURUSD), -1 = long kontrak = SHORT pair (JPY futures ~ USDJPY terbalik).
RETAIL_COT = {
    "EURUSD": ("tff", "Euro FX", 1), "GBPUSD": ("tff", "British Pound", 1), "AUDUSD": ("tff", "Australian Dollar", 1),
    "NZDUSD": ("tff", "New Zealand Dollar", 1), "USDJPY": ("tff", "Japanese Yen", -1), "USDCAD": ("tff", "Canadian Dollar", -1),
    "USDCHF": ("tff", "Swiss Franc", -1), "BTCUSD": ("tff", "Bitcoin", 1), "ETHUSD": ("tff", "Ether", 1),
    "XAUUSD": ("disagg", "Gold", 1), "XAGUSD": ("disagg", "Silver", 1), "USOIL": ("disagg", "Crude Oil (WTI)", 1),
}


def small_rows(rows, sign=1):
    """Baris COT mentah (Socrata / arsip) -> [{date, long, short, net, long_pct, short_pct, oi}] urut naik, sudut pandang PAIR."""
    out = {}
    for r in rows:
        lo = _f(r.get("nonrept_positions_long_all"))
        sh = _f(r.get("nonrept_positions_short_all"))
        d = str(r.get("report_date_as_yyyy_mm_dd", ""))[:10]
        if lo is None or sh is None or len(d) != 10 or lo + sh <= 0:
            continue
        if sign < 0:
            lo, sh = sh, lo
        out[d] = dict(date=d, long=lo, short=sh, net=lo - sh, long_pct=round(lo / (lo + sh) * 100, 2), short_pct=round(sh / (lo + sh) * 100, 2),
                      oi=_f(r.get("open_interest_all")))
    return [out[k] for k in sorted(out)]


@cached(6 * 3600, persist=True, stale_ok=21 * 86400)
async def small_traders(symbol, limit=260):
    """Riwayat posisi trader kecil (non-reportable) CFTC untuk satu pair retail (maks. `limit` minggu, bawaan ±5 tahun)."""
    m = RETAIL_COT.get(symbol.upper())
    if not m:
        raise ValueError(f"tidak ada kontrak CFTC tunggal untuk {symbol}")
    kind, name, sign = m
    table = COT_TFF if kind == "tff" else COT_DISAGG
    code, like, _ = table[name]
    try:
        rows = await _socrata(kind, code, like, limit)
        if not rows:
            raise ValueError("API CFTC kosong")
    except Exception:
        rows = await cpu.run(_from_frame, await history(kind), code, like, limit)
        if not rows:
            raise
        health.cover("publicreporting.cftc.gov", "arsip CFTC (www.cftc.gov)")
    data = small_rows(rows, sign)
    if len(data) < 2:
        raise ValueError(f"riwayat trader kecil CFTC kosong untuk {symbol}")
    return dict(symbol=symbol.upper(), contract=name, kind=kind, inverted=sign < 0, rows=data)
