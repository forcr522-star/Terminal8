"""Katalog pair menu MARKET > Chart: ratusan pair dari sumber GRATIS tanpa API key.

ID pair = "<SUMBER>:<SIMBOL>". ID ini juga kunci gambar (drawing) di database, jadi gambar selalu melekat ke pair-nya
dan tampil di semua timeframe & semua chart yang membuka pair itu.

MODE FUTURES (bawaan, CHART_MARKET=futures) - setiap pair bernilai kontrak futures bila futures gratisnya ada:
  BINANCE:BTCUSDT.P  kripto: SEMUA perpetual Binance USDS-M (fapi exchangeInfo, status TRADING), urut volume 24 jam.
                     Harga realtime per transaksi (fstream aggTrade).
  YAHOO:6E=F         forex futures CME (EURUSD = Euro FX 6E, GBPUSD = 6B, EURJPY = RY, GBPJPY = PJY, ...)
  FUT:USDJPY         pair USD/xxx dari futures CME yang dikutip terbalik: USDJPY = 1 / 6J (open/high/low/close dibalik
                     dengan benar: high = 1/low, low = 1/high)
  YAHOO:GC=F         logam (COMEX/NYMEX), energi (NYMEX), pertanian (CBOT/ICE US), indeks (E-mini CME/CBOT), obligasi
                     AS (CBOT). Kontrak kontinu Yahoo "=F" (kontrak aktif; harga melompat saat roll), tertunda ±10 menit.
  Pair yang TIDAK punya futures gratis (mis. EURCAD, AUDJPY, USDIDR, DAX, FTSE) tetap ada dengan label SPOT:
  FX:<PAIR> (Pyth realtime, cadangan Yahoo "=X") dan YAHOO:^<INDEKS> (indeks cash).
MODE SPOT (CHART_MARKET=spot) - katalog lama: Binance Spot, forex & logam spot Pyth, komoditas berjangka & indeks Yahoo.

Setiap baris punya "kind": perp (perpetual kripto), fut (futures bursa), spot (tanpa futures). "aka" = ID pasar yang
sama di mode lain (BINANCE:BTCUSDT <-> BINANCE:BTCUSDT.P, FX:EURUSD <-> YAHOO:6E=F); browser memakainya untuk membuka
pasangan yang setara bila tata letak tersimpan masih memakai ID mode lain. Gambar TIDAK dipindah otomatis (harga futures
berbeda dengan spot), gambar lama tetap tersimpan di ID lamanya. "uni" (universe_map) = aset menu lain (ticker, dashboard,
pencarian: "US500", "Gold", "Bitcoin") -> ID pair chart, dipakai saat aset dibuka dari luar tab Chart.

Katalog disimpan di database (tabel kv) dan diperbarui tiap CHART_CATALOG_TTL_H jam. Sumber yang sedang gagal TIDAK
menghapus daftar lama (dipakai salinan terakhir yang baik); forex mayor/minor, logam & indeks utama selalu ada di daftar.
"""
import asyncio
import hashlib
import json
import math
import re
import time
import traceback

from .. import store
from ..universe import ALL_ASSETS, COMMODITIES, INDICES, _FX_PAIRS
from . import net, settings as C

KV = "chart_catalog_v2_" + C.MARKET
CLS_ORDER = ("crypto", "forex", "metal", "commodity", "index", "bond")
SID_RE = re.compile(r"^(BINANCE|FX|FUT|PYTH|YAHOO):[A-Za-z0-9=^._/\-]{1,40}$")

FX_MAJOR = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD"]
# Pair forex yang selalu ada di daftar (Pyth bila tersedia, jika tidak Yahoo "<PAIR>=X").
FX_STATIC = list(dict.fromkeys(_FX_PAIRS + [
    "EURSEK", "EURNOK", "EURPLN", "EURHUF", "EURTRY", "EURCZK", "GBPSGD", "SGDJPY", "AUDSGD", "NZDSGD",
    "USDSEK", "USDNOK", "USDDKK", "USDPLN", "USDHUF", "USDCZK", "USDHKD", "USDTHB", "USDPHP", "USDKRW", "USDTWD",
    "USDBRL", "USDMYR", "USDILS", "USDCNH", "USDCLP", "USDCOP",
]))
METALS_STATIC = ["XAUUSD", "XAGUSD"]          # spot: hanya dari Pyth (Yahoo tidak punya harga spot emas yang andal)
CURRENCY_NAMES = {
    "USD": "U.S. Dollar", "EUR": "Euro", "GBP": "British Pound", "JPY": "Japanese Yen", "CHF": "Swiss Franc", "CAD": "Canadian Dollar",
    "AUD": "Australian Dollar", "NZD": "New Zealand Dollar", "IDR": "Indonesian Rupiah", "CNY": "Chinese Yuan", "CNH": "Chinese Yuan (offshore)",
    "SGD": "Singapore Dollar", "MXN": "Mexican Peso", "ZAR": "South African Rand", "TRY": "Turkish Lira", "INR": "Indian Rupee",
    "SEK": "Swedish Krona", "NOK": "Norwegian Krone", "DKK": "Danish Krone", "PLN": "Polish Zloty", "HUF": "Hungarian Forint",
    "CZK": "Czech Koruna", "HKD": "Hong Kong Dollar", "THB": "Thai Baht", "PHP": "Philippine Peso", "KRW": "South Korean Won",
    "TWD": "Taiwan Dollar", "BRL": "Brazilian Real", "MYR": "Malaysian Ringgit", "ILS": "Israeli Shekel", "CLP": "Chilean Peso",
    "COP": "Colombian Peso", "XAU": "Gold", "XAG": "Silver", "XPT": "Platinum", "XPD": "Palladium",
}
STABLE = {"USDT", "USDC", "FDUSD", "TUSD", "DAI", "BUSD", "USDP", "USD1", "USDE"}

_cat = {"ts": 0.0, "items": [], "by_id": {}, "src": {}, "v": "", "legacy": {}}
_lock = asyncio.Lock()
_refreshing = {"task": None}


# ------------------------------------------------------------------------------------------------ util
def valid_sid(sid):
    return isinstance(sid, str) and bool(SID_RE.match(sid))


def decimals_of_step(step):
    """'0.01000000' -> 2, '1.00000000' -> 0 (ukuran tick Binance -> jumlah desimal harga)."""
    s = str(step).rstrip("0")
    return len(s.split(".")[1]) if "." in s else 0


def price_prec(price, cls):
    """Jumlah desimal tampilan dari besaran harga (bila sumber tidak memberi ukuran tick).
    Forex: EURUSD 5, USDJPY 3, USDIDR 2. Logam: XAUUSD 2. Lainnya: GC=F 2, NG=F 4."""
    if not price or price <= 0 or not math.isfinite(price):
        return 2
    mag = math.floor(math.log10(price))
    if cls in ("forex", "metal"):
        return max(2, min(8, 5 - max(0, mag)))
    return max(2, min(8, 4 - mag))


def fx_desc(pair):
    b, q = pair[:3], pair[3:]
    return f"{CURRENCY_NAMES.get(b, b)} / {CURRENCY_NAMES.get(q, q)}"


def _row(sid, sym, desc, cls, src, ref, prec=None, fid=None, alt=None, rank=0.0, kind="", inv=False, aka=(), exch=None):
    return dict(id=sid, sym=sym, desc=desc, cls=cls, src=src, ref=ref, prec=prec, fid=fid, alt=alt, rank=rank, kind=kind, inv=inv,
                aka=list(aka), exch=exch)


# ------------------------------------------------------------------------------------------------ Binance
def parse_binance(info, tickers=None):
    """exchangeInfo (+ ticker 24 jam MINI) -> baris katalog kripto, diurutkan volume 24 jam (setara USD)."""
    vol, last = {}, {}
    for t in tickers or []:
        try:
            last[t["symbol"]] = float(t.get("lastPrice") or 0)
            vol[t["symbol"]] = float(t.get("quoteVolume") or 0)
        except (TypeError, ValueError, KeyError):
            continue

    def usd(quote):
        if quote in STABLE:
            return 1.0
        if last.get(quote + "USDT"):
            return last[quote + "USDT"]
        if last.get("USDT" + quote):
            return 1.0 / last["USDT" + quote]
        return 0.0

    out = []
    for s in (info or {}).get("symbols", []):
        if s.get("status") != "TRADING" or s.get("isSpotTradingAllowed") is False:
            continue
        sym, base, quote = s.get("symbol"), s.get("baseAsset"), s.get("quoteAsset")
        if not sym or not base or not quote or not re.fullmatch(r"[A-Z0-9]{2,30}", sym):
            continue
        tick = None
        for f in s.get("filters", []):
            if f.get("filterType") == "PRICE_FILTER" and f.get("tickSize"):
                tick = f["tickSize"]
        prec = decimals_of_step(tick) if tick else None
        out.append(_row(f"BINANCE:{sym}", sym, f"{base} / {quote}", "crypto", "binance", sym, prec=prec,
                        rank=vol.get(sym, 0.0) * usd(quote)))
    out.sort(key=lambda r: (-r["rank"], r["sym"]))
    return out


async def load_binance():
    try:
        info = await net.binance("/api/v3/exchangeInfo", {"symbolStatus": "TRADING"}, timeout=40)
    except Exception:
        info = await net.binance("/api/v3/exchangeInfo", timeout=40)     # host lama tanpa parameter symbolStatus
    try:
        tickers = await net.binance("/api/v3/ticker/24hr", {"type": "MINI"}, timeout=40)
    except Exception:
        tickers = []                                          # tanpa urutan volume: tetap lengkap
    rows = parse_binance(info, tickers)
    if not rows:
        raise ValueError("exchangeInfo Binance kosong")
    return rows


# ------------------------------------------------------------------------------------------------ Binance USDS-M (perpetual)
def parse_binancef(info, tickers=None):
    """fapi exchangeInfo (+ ticker 24 jam) -> baris perpetual USDS-M berstatus TRADING, urut volume 24 jam (USDT/USDC)."""
    vol = {}
    for t in tickers or []:
        try:
            vol[t["symbol"]] = float(t.get("quoteVolume") or 0)
        except (TypeError, ValueError, KeyError):
            continue
    out = []
    for s in (info or {}).get("symbols", []):
        if s.get("contractType") != "PERPETUAL" or s.get("status") != "TRADING":
            continue
        sym, base, quote = s.get("symbol"), s.get("baseAsset"), s.get("quoteAsset")
        if not sym or not base or not quote or not re.fullmatch(r"[A-Z0-9]{2,30}", sym):
            continue
        tick = None
        for f in s.get("filters", []):
            if f.get("filterType") == "PRICE_FILTER" and f.get("tickSize"):
                tick = f["tickSize"]
        prec = decimals_of_step(tick) if tick else (s.get("pricePrecision") if isinstance(s.get("pricePrecision"), int) else None)
        out.append(_row(f"BINANCE:{sym}.P", f"{sym}.P", f"{base} / {quote} Perpetual", "crypto", "binancef", sym, prec=prec,
                        rank=vol.get(sym, 0.0) * (1.0 if quote in STABLE else 0.0), kind="perp", aka=[f"BINANCE:{sym}"],
                        exch="Binance USDS-M"))
    out.sort(key=lambda r: (-r["rank"], r["sym"]))
    return out


async def load_binancef():
    info = await net.binancef("/fapi/v1/exchangeInfo", timeout=40)
    try:
        tickers = await net.binancef("/fapi/v1/ticker/24hr", timeout=40)
    except Exception:
        tickers = []                                          # tanpa urutan volume: tetap lengkap
    rows = parse_binancef(info, tickers)
    if not rows:
        raise ValueError("exchangeInfo Binance Futures kosong")
    return rows


# ------------------------------------------------------------------------------------------------ Pyth
_PYTH_PAT = {
    "fx": re.compile(r"^FX\.([A-Z]{3})/([A-Z]{3})$"),
    "metal": re.compile(r"^Metal\.([A-Z]{3})/([A-Z]{3})$"),
    "commodities": re.compile(r"^Commodities\.([A-Z0-9]{2,24})$"),
}


def parse_pyth(feeds, asset_type):
    """Hasil Hermes /v2/price_feeds?asset_type=... -> baris katalog (hanya simbol baku, tanpa varian/turunan)."""
    pat = _PYTH_PAT.get(asset_type)
    out = []
    for f in feeds or []:
        a = (f or {}).get("attributes") or {}
        fid = str((f or {}).get("id") or "").lower().removeprefix("0x")
        sym = a.get("symbol") or ""
        m = pat.match(sym) if pat else None
        if not m or not re.fullmatch(r"[0-9a-f]{64}", fid):
            continue
        if asset_type in ("fx", "metal"):
            pair = m.group(1) + m.group(2)
            cls = "metal" if asset_type == "metal" or m.group(1) in ("XAU", "XAG", "XPT", "XPD") else "forex"
            out.append(_row(f"FX:{pair}", pair, fx_desc(pair), cls, "pyth", sym, fid=fid, alt=f"{pair}=X" if cls == "forex" else None))
        else:
            name = m.group(1)
            out.append(_row(f"PYTH:{name}", name, a.get("description") or name, "commodity", "pyth", sym, fid=fid))
    return out


async def load_pyth():
    rows, errors = [], []
    for t in C.PYTH_TYPES:
        try:
            rows += parse_pyth(await net.pyth("/v2/price_feeds", {"asset_type": t}, timeout=30, base=C.PYTH_HERMES), t)
        except Exception as exc:
            errors.append(f"{t}: {type(exc).__name__}: {str(exc)[:120]}")
    if not rows:
        raise RuntimeError("katalog Pyth kosong" + (" (" + "; ".join(errors) + ")" if errors else ""))
    return rows


# ------------------------------------------------------------------------------------------------ futures bursa (Yahoo "=F")
# (pair, kode Yahoo, terbalik?, desimal atau None, nama kontrak, bursa). Hanya kode yang benar-benar tersedia di Yahoo
# (diperiksa satu per satu; HUF/CZK/INR/TRY tidak punya data futures yang layak -> tetap SPOT).
FUT_FX = [
    ("EURUSD", "6E=F", False, 5, "Euro FX", "CME"), ("GBPUSD", "6B=F", False, 4, "British Pound", "CME"),
    ("USDJPY", "6J=F", True, None, "Japanese Yen", "CME"), ("USDCHF", "6S=F", True, None, "Swiss Franc", "CME"),
    ("USDCAD", "6C=F", True, None, "Canadian Dollar", "CME"), ("AUDUSD", "6A=F", False, 5, "Australian Dollar", "CME"),
    ("NZDUSD", "6N=F", False, 5, "New Zealand Dollar", "CME"), ("EURGBP", "RP=F", False, 5, "Euro / British Pound", "CME"),
    ("EURJPY", "RY=F", False, 3, "Euro / Japanese Yen", "CME"), ("EURCHF", "RF=F", False, 5, "Euro / Swiss Franc", "CME"),
    ("GBPJPY", "PJY=F", False, 3, "British Pound / Japanese Yen", "CME"), ("GBPCHF", "PSF=F", False, 5, "British Pound / Swiss Franc", "CME"),
    ("USDMXN", "6M=F", True, None, "Mexican Peso", "CME"), ("USDBRL", "6L=F", True, None, "Brazilian Real", "CME"),
    ("USDZAR", "6Z=F", True, None, "South African Rand", "CME"), ("USDCNH", "CNH=F", False, 4, "USD / Offshore RMB", "CME"),
    ("USDKRW", "KRW=F", True, None, "Korean Won", "CME"), ("USDSEK", "SEK=F", True, None, "Swedish Krona", "CME"),
    ("USDNOK", "NOK=F", True, None, "Norwegian Krone", "CME"), ("USDPLN", "PLN=F", True, None, "Polish Zloty", "CME"),
    ("USDILS", "ILS=F", True, None, "Israeli Shekel", "CME"),
]
# (simbol, kode Yahoo, kelas, desimal, nama, bursa, ID spot lama yang setara)
FUT_OTHER = [
    ("XAUUSD", "GC=F", "metal", 2, "Gold", "COMEX", "FX:XAUUSD"), ("XAGUSD", "SI=F", "metal", 3, "Silver", "COMEX", "FX:XAGUSD"),
    ("XPTUSD", "PL=F", "metal", 2, "Platinum", "NYMEX", "FX:XPTUSD"), ("XPDUSD", "PA=F", "metal", 2, "Palladium", "NYMEX", "FX:XPDUSD"),
    ("COPPER", "HG=F", "metal", 4, "Copper", "COMEX", None), ("ALUMINUM", "ALI=F", "metal", 2, "Aluminum", "COMEX", None),
    ("USOIL", "CL=F", "commodity", 2, "Crude Oil WTI", "NYMEX", None), ("UKOIL", "BZ=F", "commodity", 2, "Brent Crude", "NYMEX", None),
    ("NATGAS", "NG=F", "commodity", 3, "Natural Gas", "NYMEX", None), ("GASOLINE", "RB=F", "commodity", 4, "RBOB Gasoline", "NYMEX", None),
    ("HEATOIL", "HO=F", "commodity", 4, "Heating Oil", "NYMEX", None),
    ("CORN", "ZC=F", "commodity", 2, "Corn", "CBOT", None), ("WHEAT", "ZW=F", "commodity", 2, "Chicago SRW Wheat", "CBOT", None),
    ("KCWHEAT", "KE=F", "commodity", 2, "KC HRW Wheat", "CBOT", None), ("SOYBEAN", "ZS=F", "commodity", 2, "Soybeans", "CBOT", None),
    ("SOYOIL", "ZL=F", "commodity", 2, "Soybean Oil", "CBOT", None), ("SOYMEAL", "ZM=F", "commodity", 1, "Soybean Meal", "CBOT", None),
    ("OATS", "ZO=F", "commodity", 2, "Oats", "CBOT", None), ("RICE", "ZR=F", "commodity", 3, "Rough Rice", "CBOT", None),
    ("COFFEE", "KC=F", "commodity", 2, "Coffee C", "ICE US", None), ("COCOA", "CC=F", "commodity", 0, "Cocoa", "ICE US", None),
    ("COTTON", "CT=F", "commodity", 2, "Cotton No.2", "ICE US", None), ("SUGAR", "SB=F", "commodity", 2, "Sugar No.11", "ICE US", None),
    ("ORANGEJUICE", "OJ=F", "commodity", 2, "Orange Juice", "ICE US", None),
    ("LIVECATTLE", "LE=F", "commodity", 3, "Live Cattle", "CME", None), ("FEEDERCATTLE", "GF=F", "commodity", 3, "Feeder Cattle", "CME", None),
    ("LEANHOGS", "HE=F", "commodity", 3, "Lean Hogs", "CME", None), ("LUMBER", "LBR=F", "commodity", 1, "Lumber", "CME", None),
    ("MILK", "DC=F", "commodity", 2, "Class III Milk", "CME", None),
    ("US500", "ES=F", "index", 2, "E-mini S&P 500", "CME", "YAHOO:^GSPC"), ("US100", "NQ=F", "index", 2, "E-mini Nasdaq 100", "CME", "YAHOO:^NDX"),
    ("US30", "YM=F", "index", 0, "E-mini Dow Jones", "CBOT", "YAHOO:^DJI"), ("US2000", "RTY=F", "index", 1, "E-mini Russell 2000", "CME", "YAHOO:^RUT"),
    ("US400", "EMD=F", "index", 1, "E-mini S&P MidCap 400", "CME", None), ("JP225", "NKD=F", "index", 0, "Nikkei 225 (USD)", "CME", "YAHOO:^N225"),
    ("US02Y", "ZT=F", "bond", 5, "2-Year T-Note", "CBOT", None), ("US05Y", "ZF=F", "bond", 5, "5-Year T-Note", "CBOT", None),
    ("US10Y", "ZN=F", "bond", 5, "10-Year T-Note", "CBOT", None), ("US10YU", "TN=F", "bond", 5, "Ultra 10-Year T-Note", "CBOT", None),
    ("US30Y", "ZB=F", "bond", 5, "U.S. Treasury Bond (30Y)", "CBOT", None), ("US30YU", "UB=F", "bond", 5, "Ultra U.S. Treasury Bond", "CBOT", None),
    ("FEDFUNDS", "ZQ=F", "bond", 4, "30-Day Fed Funds", "CBOT", None), ("SOFR3M", "SR3=F", "bond", 4, "3-Month SOFR", "CME", None),
    ("BTC.CME", "BTC=F", "crypto", 0, "Bitcoin Futures", "CME", None), ("ETH.CME", "ETH=F", "crypto", 2, "Ether Futures", "CME", None),
]
SPOT_EXTRA_INDEX = [("DXY", "DX-Y.NYB", "US Dollar Index (ICE, indeks)")]


def futures_rows():
    """Baris futures bursa (Yahoo, kontrak kontinu). Forex USD/xxx dari kontrak xxx/USD -> ID FUT:<PAIR> (dibalik)."""
    out = []
    for pair, y, inv, prec, name, exch in FUT_FX:
        code = y.removesuffix("=F")
        if inv:
            out.append(_row(f"FUT:{pair}", pair, f"{fx_desc(pair)} · 1/{code} {exch} futures", "forex", "yahoo", y, prec=prec,
                            kind="fut", inv=True, aka=[f"FX:{pair}"], exch=exch))
        else:
            out.append(_row(f"YAHOO:{y}", pair, f"{fx_desc(pair)} · {code} {exch} futures", "forex", "yahoo", y, prec=prec,
                            kind="fut", aka=[f"FX:{pair}"], exch=exch))
    for sym, y, cls, prec, name, exch, old in FUT_OTHER:
        code = y.removesuffix("=F")
        out.append(_row(f"YAHOO:{y}", sym, f"{name} · {code} {exch} futures", cls, "yahoo", y, prec=prec, kind="fut",
                        aka=[old] if old else [], exch=exch))
    return out


def spot_index_rows(skip=()):
    rows = []
    for sym, y, name in INDICES:
        if f"YAHOO:{y}" in skip:
            continue
        rows.append(_row(f"YAHOO:{y}", sym.upper().replace(" ", ""), f"{name} (indeks cash)", "index", "yahoo", y, kind="spot"))
    for sym, y, name in SPOT_EXTRA_INDEX:
        rows.append(_row(f"YAHOO:{y}", sym, name, "index", "yahoo", y, kind="spot"))
    return rows


# ------------------------------------------------------------------------------------------------ Yahoo (statis, mode spot)
def yahoo_rows():
    rows = []
    for sym, y, name in COMMODITIES:
        rows.append(_row(f"YAHOO:{y}", sym.upper().replace(" ", ""), f"{name} (berjangka)", "commodity", "yahoo", y, kind="fut"))
    for sym, y, name in INDICES:
        rows.append(_row(f"YAHOO:{y}", sym.upper().replace(" ", ""), name, "index", "yahoo", y, kind="spot"))
    return rows


# ------------------------------------------------------------------------------------------------ gabung
def _spot_aka():
    """ID spot -> ID futures yang setara (untuk tata letak tersimpan di mode futures, dan sebaliknya)."""
    out = {f"FX:{pair}": (f"FUT:{pair}" if inv else f"YAHOO:{y}") for pair, y, inv, _p, _n, _e in FUT_FX}
    out.update({old: f"YAHOO:{y}" for _s, y, _c, _p, _n, _e, old in FUT_OTHER if old})
    return out


def merge(binance_rows, pyth_rows):
    """MODE SPOT. Satu daftar urut: kripto -> forex (mayor dulu) -> logam -> komoditas -> indeks. FX & logam dari Pyth bila ada."""
    aka = _spot_aka()
    by_id = {}
    for r in pyth_rows:
        by_id.setdefault(r["id"], r)
    fx = []
    for pair in FX_STATIC:
        sid = f"FX:{pair}"
        fx.append(by_id.pop(sid, None) or _row(sid, pair, fx_desc(pair), "forex", "yahoo", f"{pair}=X"))
    fx += [r for r in list(by_id.values()) if r["cls"] == "forex"]
    metals = [by_id.pop(f"FX:{m}", None) for m in METALS_STATIC]
    metals = [m for m in metals if m] + [r for r in by_id.values() if r["cls"] == "metal"]
    pyth_com = [r for r in by_id.values() if r["cls"] == "commodity"]
    major = {p: i for i, p in enumerate(FX_MAJOR)}
    fx.sort(key=lambda r: (major.get(r["sym"], 99), 0 if "USD" not in r["sym"] else 1, r["sym"]))
    seen, out = set(), []
    for r in list(binance_rows) + fx + metals + pyth_com + yahoo_rows():
        if r and r["id"] not in seen:
            seen.add(r["id"])
            extra = dict(kind=r.get("kind") or "spot")
            if r["src"] == "binance":
                extra["aka"] = [r["id"] + ".P"]
            elif r["id"] in aka:
                extra["aka"] = [aka[r["id"]]]
            out.append(dict(r, **extra))
    return out


def merge_futures(perp_rows, pyth_rows, spot_crypto=()):
    """MODE FUTURES. kripto perpetual -> forex futures (mayor dulu) -> forex SPOT tanpa futures -> logam -> komoditas ->
    indeks futures -> indeks cash (SPOT) -> obligasi. Tanpa daftar perpetual (fapi belum pernah terjangkau) kripto memakai
    daftar Binance Spot berlabel SPOT supaya menu tetap lengkap."""
    fut = futures_rows()
    have_fx = {r["sym"] for r in fut if r["cls"] == "forex"}
    covered = {a for r in fut for a in r["aka"]}
    by_id = {}
    for r in pyth_rows:
        by_id.setdefault(r["id"], r)
    spot_fx = []
    for pair in FX_STATIC:
        sid = f"FX:{pair}"
        r = by_id.pop(sid, None)
        if pair in have_fx:
            continue
        spot_fx.append(dict(r or _row(sid, pair, fx_desc(pair), "forex", "yahoo", f"{pair}=X"), kind="spot"))
    spot_fx += [dict(r, kind="spot") for r in by_id.values() if r["cls"] == "forex" and r["sym"] not in have_fx]
    spot_metal = [dict(r, kind="spot") for r in by_id.values() if r["cls"] == "metal" and r["id"] not in covered]
    major = {p: i for i, p in enumerate(FX_MAJOR)}

    def key(r):
        return major.get(r["sym"], 99), 0 if "USD" not in r["sym"] else 1, r["sym"]

    of = lambda cls: [r for r in fut if r["cls"] == cls]                     # noqa: E731
    crypto = list(perp_rows) or [dict(r, kind="spot", aka=[r["id"] + ".P"]) for r in spot_crypto]
    seen, out = set(), []
    for r in (crypto + of("crypto") + sorted(of("forex"), key=key) + sorted(spot_fx, key=key) + of("metal") + spot_metal
              + of("commodity") + of("index") + spot_index_rows(covered) + of("bond")):
        if r and r["id"] not in seen:
            seen.add(r["id"])
            out.append(r)
    return out


def legacy_rows(items, pyth_rows=()):
    """MODE FUTURES: ID spot dari katalog versi sebelumnya (BINANCE:BTCUSDT, FX:EURUSD, FX:XAUUSD, YAHOO:^GSPC, ...) yang di
    katalog ini diganti pasangan futures-nya. Baris ini TIDAK tampil di pemilih pair (tata letak & favorit lama dibuka
    sebagai futures lewat alias), tetapi riwayat & harganya tetap bisa dimuat bila pair itu dibuka dari tab "Digambar":
    gambar yang dibuat di pair spot tidak hilang dan bisa disalin (Ctrl+C / Ctrl+V) ke pair futures-nya.
    legacy = simbol futures penggantinya (ditampilkan di keterangan chart)."""
    pyth = {r["id"]: r for r in pyth_rows or ()}
    idx = {f"YAHOO:{y}": (sym, name) for sym, y, name in INDICES}
    out = {}
    for r in items:
        for a in r.get("aka") or ():
            if a in out or not valid_sid(a):
                continue
            ref = a.split(":", 1)[1]
            if r["src"] == "binancef" and a.startswith("BINANCE:"):
                row = _row(a, ref, r["desc"].replace(" Perpetual", "") + " (spot)", "crypto", "binance", ref, prec=r.get("prec"))
            elif a in pyth:
                row = dict(pyth[a])
            elif a.startswith("FX:") and r["cls"] == "forex":
                row = _row(a, ref, fx_desc(ref), "forex", "yahoo", f"{ref}=X")
            elif a in idx:
                row = _row(a, idx[a][0].upper().replace(" ", ""), f"{idx[a][1]} (indeks cash)", "index", "yahoo", ref)
            else:
                continue                                    # mis. FX:XAUUSD tanpa daftar Pyth: tidak ada sumber spot yang andal
            out[a] = dict(row, kind="spot", aka=[], legacy=r["sym"])
    return list(out.values())


# ------------------------------------------------------------------------------------------------ aset menu MARKET -> pair chart
# Ticker berjalan, dashboard, pencarian & CMAP membuka aset universe ("US500", "Gold", "Bitcoin", "EURUSD", "US 10Y") di tab
# MARKET › Chart. Dipetakan lewat ID setara mode spot (BINANCE:BTCUSDT, FX:EURUSD, YAHOO:^GSPC) lalu alias katalog (futures).
# Imbal hasil obligasi AS (indeks yield Yahoo) -> kontrak T-Note / T-Bond berjangka dengan tenor yang sama.
BOND_FUT = {"^FVX": "ZF=F", "^TNX": "ZN=F", "^TYX": "ZB=F"}


def universe_map(by_id, alias):
    """{SIMBOL ASET (huruf besar): ID pair chart} untuk aset universe yang ada di katalog ini. Aset tanpa pasangan dilewati."""
    out = {}
    for a in ALL_ASSETS:
        y, cls = a["y"], a["cls"]
        if cls == "CRYPTO":
            sid = f"BINANCE:{y.split('-')[0]}USDT"
        elif cls == "FX" and y.endswith("=X"):
            sid = f"FX:{y[:-2]}"
        else:
            sid = f"YAHOO:{BOND_FUT.get(y, y)}"
        sid = sid if sid in by_id else alias.get(sid)
        if sid:
            out[a["sym"].upper()] = sid
    return out


def _publish(items, src, ts, legacy=None):
    pub = [[r["id"], r["sym"], r["desc"], r["cls"], r["src"], r.get("prec"), r.get("kind") or ""] for r in items]
    by_id = {r["id"]: r for r in items}
    alias = {}
    for r in items:                                           # ID mode lain -> ID di katalog ini (hanya yang tidak bentrok)
        for a in r.get("aka") or ():
            if a not in by_id and a not in alias:
                alias[a] = r["id"]
    uni = universe_map(by_id, alias)
    v = hashlib.sha1(json.dumps([pub, sorted(alias.items()), sorted(uni.items())], separators=(",", ":")).encode()).hexdigest()[:12]
    leg = {r["id"]: r for r in legacy or () if isinstance(r, dict) and valid_sid(r.get("id")) and r["id"] not in by_id}
    _cat.update(ts=ts, items=items, by_id=by_id, src=src, v=v, pub=pub, alias=alias, uni=uni, legacy=leg)


def _load_saved():
    try:
        saved = store.kv_get(KV)
    except Exception:
        saved = None
    if isinstance(saved, dict) and isinstance(saved.get("items"), list) and saved["items"]:
        legacy = saved.get("legacy")
        if not isinstance(legacy, list):                      # salinan dari versi tanpa daftar ini: susun dari katalog (tanpa Pyth)
            legacy = legacy_rows(saved["items"]) if C.MARKET == "futures" else []
        _publish(saved["items"], saved.get("src") or {}, float(saved.get("ts") or 0), legacy)
        return True
    return False


def _status(r, old):
    if isinstance(r, BaseException):
        return old, dict(ok=False, n=len(old), error=f"{type(r).__name__}: {str(r)[:160]}", stale=bool(old))
    return r, dict(ok=True, n=len(r), error=None)


async def _build():
    prev = _cat["items"]
    old = {k: [r for r in prev if r["src"] == k] for k in ("binancef", "binance", "pyth")}
    src, rows = {}, {}
    if C.MARKET == "futures":
        res = await asyncio.gather(load_binancef(), load_pyth(), return_exceptions=True)
        for name, r in zip(("binancef", "pyth"), res):
            rows[name], src[name] = _status(r, old[name])     # gagal: pakai daftar lama yang baik
        rows["binance"] = []
        if not rows["binancef"]:                              # perpetual belum pernah terjangkau: kripto spot berlabel SPOT
            try:
                r = await load_binance()
            except Exception as exc:
                r = exc
            rows["binance"], src["binance"] = _status(r, old["binance"])
        items = merge_futures(rows["binancef"], rows["pyth"], rows["binance"])
    else:
        res = await asyncio.gather(load_binance(), load_pyth(), return_exceptions=True)
        for name, r in zip(("binance", "pyth"), res):
            rows[name], src[name] = _status(r, old[name])
        items = merge(rows["binance"], rows["pyth"])
    src["yahoo"] = dict(ok=True, n=sum(1 for r in items if r["src"] == "yahoo"), error=None)
    now = time.time()
    # Sumber yang gagal tidak dianggap "segar": dicoba lagi dalam 10 menit, bukan 12 jam.
    ts = now if all(v["ok"] for v in src.values()) else now - C.CATALOG_TTL + 600
    legacy = legacy_rows(items, rows["pyth"]) if C.MARKET == "futures" else []
    _publish(items, src, ts, legacy)
    try:
        await asyncio.to_thread(store.kv_set, KV, dict(ts=ts, items=items, src=src, legacy=legacy))
    except Exception:
        traceback.print_exc()
    return _cat


async def catalog(force=False):
    """Katalog terbaru. Salinan DB dipakai langsung; pembaruan berjalan di latar bila sudah lewat TTL."""
    if not _cat["items"]:
        await asyncio.to_thread(_load_saved)
    stale = time.time() - _cat["ts"] > C.CATALOG_TTL
    if _cat["items"] and not force:
        if stale:
            _refresh_bg()
        return _cat
    async with _lock:
        if _cat["items"] and not force and time.time() - _cat["ts"] <= C.CATALOG_TTL:
            return _cat
        return await _build()


def _refresh_bg():
    t = _refreshing["task"]
    if t is not None and not t.done():
        return

    async def go():
        async with _lock:
            if time.time() - _cat["ts"] > C.CATALOG_TTL:
                await _build()
    _refreshing["task"] = asyncio.ensure_future(go())


async def get(sid):
    """Baris katalog untuk satu ID pair (None bila tidak dikenal). ID spot versi lama (lihat legacy_rows) tetap dikenali."""
    if not valid_sid(sid):
        return None
    cat = await catalog()
    return cat["by_id"].get(sid) or (cat.get("legacy") or {}).get(sid)


def public(cat):
    """Katalog untuk browser (admin & user): tanpa status per sumber (diagnosa admin ada di chart/status)."""
    return dict(v=cat["v"], ts=cat["ts"], items=cat["pub"], alias=cat.get("alias") or {}, uni=cat.get("uni") or {},
                classes=list(CLS_ORDER), market=C.MARKET)


def reset():
    """Dipakai pengujian."""
    global KV
    KV = "chart_catalog_v2_" + C.MARKET
    _cat.update(ts=0.0, items=[], by_id={}, src={}, v="", pub=[], alias={}, uni={}, legacy={})
