"""Dunia tiruan untuk pengujian: mengganti semua sumber eksternal dengan data deterministik yang BERBEDA per negara.

Dipakai oleh tests/test_world.py (pytest) dan tests/ui_check.py (Playwright). Tidak ada akses jaringan.
Beberapa sumber sengaja dibuat gagal (World Bank, NZ yield, ID 2Y) agar jalur cadangan & pesan 'tidak tersedia' ikut teruji.
"""
import hashlib
import time
import datetime as dt
import numpy as np
import pandas as pd

from terminal.universe import COUNTRIES, COUNTRY_ORDER


def _h(*parts):
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def _rng(*parts):
    return np.random.default_rng(_h(*parts))


def _days(n):
    end = dt.date.today()
    return [(end - dt.timedelta(days=n - i)).isoformat() for i in range(n + 1)]


# ------------------------------------------------------------------ yahoo
def _download(symbols, period, interval):
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=260)
    cols, data = [], []
    for s in symbols:
        r = _rng("px", s)
        base = 20 + (_h(s) % 4000) / 10
        c = base * np.exp(np.cumsum(r.normal(0.0003, 0.01, len(idx))))
        for name, arr in (("Open", c * 0.998), ("High", c * 1.006), ("Low", c * 0.994), ("Close", c), ("Adj Close", c), ("Volume", np.full(len(idx), 1e6))):
            cols.append((s, name))
            data.append(arr)
    df = pd.DataFrame(np.array(data).T, index=idx, columns=pd.MultiIndex.from_tuples(cols))
    return df


def _download_frames(symbols, period, interval):
    syms = list(dict.fromkeys(symbols))
    df = _download(syms, period, interval)
    return {s: df[s] for s in syms}


def _history_sync(symbol, period, interval):
    df = _download([symbol], period, interval)[symbol]
    out = []
    for ts, r in df.iterrows():
        out.append(dict(t=int(ts.timestamp() * 1000), d=ts.strftime("%Y-%m-%d"), o=r["Open"], h=r["High"], l=r["Low"], c=r["Close"], v=r["Volume"]))
    return out


def _ohlcv_sync(symbol, period, interval):
    """OHLCV tiruan untuk menu SIGNAL: harga berganti-ganti rezim tren/range supaya setiap metode punya kesempatan memberi sinyal."""
    n, step = {"5m": (1800, "5min"), "60m": (1500, "60min"), "1d": (1000, "1D")}[interval]
    end = pd.Timestamp.utcnow().tz_localize(None).floor(step)
    idx = pd.date_range(end=end, periods=n, freq=step)
    r = _rng("ohlcv", symbol, interval)
    base = 20 + (_h(symbol) % 4000) / 10
    vol = 0.0015 if interval != "1d" else 0.009
    drift = np.zeros(n)
    k = 0
    while k < n:
        seg = int(r.integers(60, 220))
        drift[k:k + seg] = r.choice([-1.0, 0.0, 1.0], p=[0.35, 0.3, 0.35]) * vol * 0.12
        k += seg
    ret = drift + r.normal(0, vol, n)
    c = base * np.exp(np.cumsum(ret))
    o = np.concatenate([[c[0]], c[:-1]])
    wick = np.abs(r.normal(0, vol * 0.6, n)) * c
    h = np.maximum(o, c) + wick
    l = np.minimum(o, c) - np.abs(r.normal(0, vol * 0.6, n)) * c
    v = r.integers(100, 1000, n).astype(float)
    return pd.DataFrame({"o": o, "h": h, "l": l, "c": c, "v": v}, index=idx)


def _financials_sync(ticker):
    cols = ["Q1 2025", "Q2 2025", "Q3 2025", "Q4 2025"]
    row = lambda m, v: dict(metric=m, values=v, change=5.0, basis="qoq")
    st = dict(cols=cols, rows=[row("Total Revenue", [100, 110, 120, 130]), row("Net Income", [10, 11, 12, 13])])
    return dict(ticker=ticker, profile=dict(name=f"{ticker} Corp", summary="Mock", sector="Tech", industry="Soft", currency="USD", country="US"),
                metrics=dict(market_cap=1e12, ev=1e12, pe=25, pb=5, insiders=0.01, institutions=0.7, eps=5, price=150),
                analyst=dict(target=170, low=120, high=200, rec="BUY", count=30), insiders=[], income=st, balance=st, cashflow=st,
                chart=dict(cols=cols, revenue=[100, 110, 120, 130], net=[10, 11, 12, 13]), price=[dict(t=1700000000000 + i * 86400000, c=100 + i) for i in range(200)])


# ------------------------------------------------------------------ yields (adapter sintetis)
TEN = {"1M": 0, "3M": 0, "6M": 0.1, "1Y": 0.2, "2Y": 0.3, "5Y": 0.5, "10Y": 0.7, "30Y": 1.0}


def _yield_rows(cc, tenor, base):
    r = _rng("y", cc, tenor)
    vals = base + TEN[tenor] + np.cumsum(r.normal(0, 0.02, 90))
    return list(zip(_days(89), [round(float(v), 3) for v in vals]))


def make_adapter(cc, drop=(), fail=False):
    async def ad(_cc):
        if fail:
            raise ValueError("sumber tiruan gagal")
        base = 1.0 + (_h("base", cc) % 400) / 100
        return {t: _yield_rows(cc, t, base) for t in TEN if t not in drop}
    return ad


# ------------------------------------------------------------------ makro tahunan
NO_FISCAL_IMF = {"CHN"}  # kode IMF negara yang sengaja tanpa data (dunia tiruan)
def imf_fetch_factory():
    async def _imf(indicator, codes):
        out = {}
        for c in codes:
            if c in NO_FISCAL_IMF:
                continue
            r = _rng("imf", indicator, c)
            base = {"NGDP_RPCH": 2.5, "PCPIPCH": 3.0, "LUR": 5.0, "BCA_NGDPD": 0.0, "GGXWDG_NGDP": 80.0, "GGXCNL_NGDP": -4.0}.get(indicator, 1.0)
            scale = 1 + (_h(c) % 30) / 10
            out[c] = [(y, round(float(base * scale / 2 + r.normal(0, 0.8)), 2)) for y in range(2015, 2031)]
        return out
    return _imf


def policy_all_factory():
    async def policy_all():
        out = {}
        for i, cc in enumerate(COUNTRY_ORDER):
            base = 0.5 + (_h("pol", cc) % 500) / 100
            days = _days(900)
            vals = []
            for k, d in enumerate(days):
                step = 0.25 * (k // 150)
                vals.append((d, round(base + (step if k < 450 else 0.75 - step / 2), 2)))
            out[cc] = vals
        return out
    return policy_all


def cbta_all_factory():
    """Neraca bank sentral BIS (bulanan) tiruan untuk semua negara kecuali NZ (menguji jalur 'tidak tersedia')."""
    async def cbta_all():
        out = {}
        for cc in COUNTRY_ORDER:
            if cc == "NZ":
                continue
            r = _rng("cbta", cc)
            base = 1e11 * (1 + _h("cbta", cc) % 50)
            months = [f"{2022 + (i // 12)}-{i % 12 + 1:02d}-01" for i in range(48)]
            out[cc] = (COUNTRIES[cc]["currency"], [(m, float(base * (1 + 0.004 * k + r.normal(0, 0.01)))) for k, m in enumerate(months)])
        return out
    return cbta_all


async def fred_series(sid, start="2020-01-01", **kw):
    r = _rng("fred", sid)
    n = 60
    vals = 100 + np.cumsum(r.normal(0.3, 0.5, n))
    dates = [(dt.date.today().replace(day=1) - dt.timedelta(days=30 * (n - i))).isoformat() for i in range(n)]
    return list(zip(dates, [round(float(v), 3) for v in vals]))


# ------------------------------------------------------------------ CFTC, berita, geo
async def cftc_get_json(url, **kw):
    r = _rng("cftc", str(kw.get("params")))
    rows = []
    # posisi kelompok selain leveraged fund berjalan acak (bukan konstan) supaya grafik uji mirip data CFTC asli
    walk = {k: r.normal(0, 1500, 30).cumsum() for k in ("am_l", "am_s", "dl_l", "dl_s", "ot_l", "ot_s", "mm_l", "mm_s", "pm_l", "pm_s", "sw_l", "sw_s", "nr_l", "nr_s")}
    w = lambda k, base, i: str(int(max(500, base + walk[k][i])))
    for i in range(30):
        d = (dt.date.today() - dt.timedelta(days=7 * i)).isoformat() + "T00:00:00.000"
        rows.append({"report_date_as_yyyy_mm_dd": d, "cftc_contract_market_code": "099741", "market_and_exchange_names": "MOCK - CME",
                     "open_interest_all": "100000", "lev_money_positions_long_all": str(int(30000 + r.integers(0, 9000))), "lev_money_positions_short_all": str(int(20000 + r.integers(0, 9000))),
                     "asset_mgr_positions_long_all": w("am_l", 40000, i), "asset_mgr_positions_short_all": w("am_s", 10000, i),
                     "dealer_positions_long_all": w("dl_l", 5000, i), "dealer_positions_short_all": w("dl_s", 20000, i),
                     "other_rept_positions_long_all": w("ot_l", 8000, i), "other_rept_positions_short_all": w("ot_s", 7000, i),
                     "m_money_positions_long_all": w("mm_l", 30000, i), "m_money_positions_short_all": w("mm_s", 12000, i),
                     "prod_merc_positions_long_all": w("pm_l", 9000, i), "prod_merc_positions_short_all": w("pm_s", 30000, i),
                     "swap_positions_long_all": w("sw_l", 7000, i), "swap__positions_short_all": w("sw_s", 3000, i),
                     "nonrept_positions_long_all": w("nr_l", 9000, i), "nonrept_positions_short_all": w("nr_s", 7000, i)})
    return rows


HEADLINES = [
    ("Israeli airstrike in Gaza kills 12 civilians", "BBC", ["MIDDLE EAST"]),
    ("Russia launches missile attack on Kyiv overnight", "Reuters", ["GEOPOLITICS"]),
    ("Protesters riot in Paris over pension changes", "Reuters", ["EUROPE"]),
    ("Houthi attack disrupts shipping in Red Sea", "Reuters", ["MIDDLE EAST"]),
    ("Fed signals rate cut as inflation cools", "Bloomberg", ["CENTRAL BANKS"]),
    ("Oil prices tumble as OPEC output rises", "Reuters", ["COMMODITIES"]),
    ("Bitcoin ETF inflow surges to record high", "CoinDesk", ["CRYPTO"]),
    ("China military drills near Taiwan raise tensions", "Reuters", ["ASIA"]),
    ("Gold climbs as dollar weakens", "Reuters", ["COMMODITIES"]),
    ("Tanker seized in Strait of Hormuz", "Reuters", ["MIDDLE EAST"]),
]


async def news_pull(name, url, hints):
    from terminal.providers import news
    now = int(time.time())
    out = []
    for i, (t, src, h) in enumerate(HEADLINES):
        it = dict(title=t, source=src, link="#", ts=now - 60 * (i + 1), summary="", hints=list(h) + list(hints), feed=name)
        out.append(it)
    news._state["ok"][name] = len(out)
    return out


async def fetch_feed_url(url, name="feed", hints=(), n=15):
    now = int(time.time())
    return [dict(title=f"{name}: {t}", source=src, link="#", ts=now - 120 * (i + 1), summary="", hints=list(h), feed=name) for i, (t, src, h) in enumerate(HEADLINES[:n])]


async def gdelt():
    return [dict(lat=31.4, lon=34.4, name="Gaza", count=40), dict(lat=50.4, lon=30.5, name="Kyiv", count=55), dict(lat=15.3, lon=44.2, name="Sanaa", count=20)]


async def gpr_daily():
    return dict(latest=135.0, change=2.0, change_pct=1.5, level="HIGH", asof=dt.date.today().isoformat(), avg30=120.0, avg90=110.0, hi180=160.0, lo180=80.0,
                series=[dict(d=d, v=100 + (i % 40)) for i, d in enumerate(_days(200))])


async def pw_summary():
    from terminal.providers import portwatch as P
    out = []
    for nm, la, lo in (("Strait of Hormuz", 26.5, 56.3), ("Suez Canal", 30.5, 32.3), ("Bab el-Mandeb Strait", 12.6, 43.3), ("Strait of Malacca", 2.5, 101.5)):
        rows = [dict(date=d, total=50 + (_h(nm, d) % 20), tanker=12, cargo=30, name=nm) for d in _days(40)]
        out.append(dict(portid=nm, name=nm, lat=la, lon=lo, **P._stats(rows)))
    return out


# ------------------------------------------------------------------ lelang tiruan
def _auc(cc, name, offset, src, status, rate=None, btc=None, amount=None, time_=None):
    d = (dt.date.today() + dt.timedelta(days=offset)).isoformat()
    return dict(date=d, cc=cc, name=name, status=status, src=src, term=None, type=None, amount=amount, rate=rate, btc=btc, forecast=None, previous=None, unit="%" if rate is not None else None,
                importance=None, **({"time": time_} if time_ else {}))


def auctions_world():
    """US: jadwal + riwayat penuh; JP/GB/AU: kalender TV; EU: hanya mendatang; ID: hanya riwayat; CN/CA/CH/NZ: tanpa data."""
    tv = {
        "JP": [_auc("JP", "10-Year JGB Auction", 6, "TradingView Calendar", "upcoming", time_="03:35")] + [_auc("JP", f"{t}-Year JGB Auction", -9 * i - 3, "TradingView Calendar", "done", rate=0.9 + i / 20, time_="03:35") for i, t in enumerate((10, 30, 5, 20, 40, 10))],
        "GB": [_auc("GB", "10-Year Gilt Auction", 4, "TradingView Calendar", "upcoming", time_="09:30"), _auc("GB", "30-Year Gilt Auction", -5, "TradingView Calendar", "done", rate=4.9, time_="09:30")],
        "AU": [_auc("AU", "10-Year Bond Auction", 8, "TradingView Calendar", "upcoming"), _auc("AU", "10-Year Bond Auction", -14, "TradingView Calendar", "done", rate=4.35)],
        "EU": [_auc("EU", "German 10-Year Bund Auction", 5, "TradingView Calendar", "upcoming", time_="10:30")],
        "ID": [_auc("ID", "10-Year Bond Auction", -12, "TradingView Calendar", "done", rate=6.7), _auc("ID", "5-Year Bond Auction", -26, "TradingView Calendar", "done", rate=6.4)],
    }
    us = [_auc("US", "10-Year Note", 6, "US Treasury FiscalData", "upcoming", amount=39e9)] + \
         [_auc("US", t, -7 * i - 2, "US Treasury FiscalData", "done", rate=4.0 + i / 40, btc=2.4 + (i % 3) / 10, amount=40e9) for i, t in enumerate(("2-Year Note", "10-Year Note", "30-Year Bond", "5-Year Note", "7-Year Note", "13-Week Bill"))]
    return us, tv


async def no_cal_dict(*a, **k):
    return {}


# ------------------------------------------------------------------ perdagangan (OEC/BACI) & holding ETF tiruan
def _oec_id(iso3):
    from terminal.providers import trade
    code = trade._CODE_BY_ISO3.get(iso3)
    iso2 = trade.STATIC[code][1] if code in trade.STATIC else ""
    return trade._CONT.get(iso2, "eu") + iso3.lower()          # seperti OEC: <benua><iso3>


def _bilateral(a, b, year):
    """Nilai arus a -> b (iso3) yang sama dari sisi mana pun ditanya (seperti BACI yang sudah direkonsiliasi)."""
    r = _rng("flow", a, b)
    base = float(r.uniform(1e8, 2e11)) * (1.0 if r.random() > 0.3 else 0.05)
    return base * (1 + 0.04 * (int(year) - 2020))


async def oec_query(drill, exporter=None, importer=None, year=None, limit=500):
    """Pengganti OEC Tesseract: setiap negara di STATIC berdagang dengan semua negara lain, nilai deterministik."""
    from terminal.providers import trade
    isos = sorted(set(trade.ISO3.values()))
    # seperti OEC: beberapa negara dipisah koma = nilainya dijumlahkan
    exs = [x[2:].upper() for x in (exporter or "").split(",") if x]
    ims = [x[2:].upper() for x in (importer or "").split(",") if x]
    if drill == "HS2":
        r = _rng("hs2", ",".join(exs), ",".join(ims), year)
        return [{"HS2 ID": 100 + int(c), "HS2": n, "Trade Value": float(r.uniform(1e7, 9e9))} for c, n in list(trade.HS2.items())[:30]]
    if drill == "Importer Country":
        return [{"Importer Country ID": _oec_id(b), "Importer Country": b, "Trade Value": sum(_bilateral(a, b, year) for a in exs if a != b)} for b in isos]
    return [{"Exporter Country ID": _oec_id(a), "Exporter Country": a, "Trade Value": sum(_bilateral(a, b, year) for b in ims if a != b)} for a in isos]


async def air_get_json(url, **kw):
    """Bentuk respons adsb.lol /v2/mil."""
    r = _rng("air")
    types = ["K35R", "R135", "C17", "H60", "B52", "P8", "C30J", "TEX2", "F16", "A400"]
    ac = []
    for i in range(40):
        ac.append(dict(hex=f"ae{i:04x}", flight=f"MOCK{i:02d} ", r=f"{i:02d}-0{i}", t=types[i % len(types)], lat=float(r.uniform(-50, 65)), lon=float(r.uniform(-170, 170)),
                       alt_baro=int(r.uniform(0, 40000)), gs=float(r.uniform(100, 500)), track=float(r.uniform(0, 360)), seen=float(r.uniform(0, 30)), squawk="7700" if i == 3 else "1200"))
    ac.append(dict(hex="ae9999", flight="NOPOS", t="C17"))                       # tanpa posisi -> dibuang
    return dict(ac=ac, now=time.time() * 1000, total=len(ac))


async def cyber_get_json(url, **kw):
    """Bentuk respons ransomware.live /v2/recentvictims."""
    now = dt.datetime.now(dt.timezone.utc)
    ccs = ["US", "US", "DE", "IT", "GB", "", "ID", "BR"]
    return [dict(victim=f"Mock Company {i}", group=["play", "safepay", "akira"][i % 3], country=ccs[i % len(ccs)], description=f"manufacturing · Country | x",
                 discovered=(now - dt.timedelta(hours=6 * i)).isoformat(), attackdate=(now - dt.timedelta(hours=6 * i + 3)).isoformat(),
                 url=f"https://www.ransomware.live/id/mock{i}", claim_url="http://mockonionaddress.onion") for i in range(24)]


async def quakes_get_json(url, **kw):
    """Bentuk respons feed GeoJSON USGS (4.5_day): gempa di Taiwan (PAGER kuning), Kermadec (hijau), Fiji (fokus-dalam),
    satu M4.9 (di bawah ambang tampil) dan satu fitur rusak (tanpa magnitudo) yang harus dibuang."""
    now_ms = time.time() * 1000

    def f(qid, mag, place, lat, lon, depth, ago_h, alert=None, tsunami=0):
        return dict(type="Feature", id=qid, geometry=dict(type="Point", coordinates=[lon, lat, depth]),
                    properties=dict(mag=mag, place=place, time=int(now_ms - ago_h * 3600e3), alert=alert, tsunami=tsunami, type="earthquake",
                                    url=f"https://earthquake.usgs.gov/earthquakes/eventpage/{qid}", felt=None))
    feats = [f("us7000mock1", 6.6, "23 km ESE of Hualien City, Taiwan", 23.9, 121.75, 18.0, 1.5, alert="yellow", tsunami=1),
             f("us7000mock2", 5.8, "Kermadec Islands, New Zealand", -30.2, -177.9, 35.0, 4.0, alert="green"),
             f("us7000mock3", 6.1, "Fiji region", -18.1, -178.4, 580.0, 6.0),
             f("us7000mock4", 4.9, "Andreanof Islands, Aleutian Islands, Alaska", 51.5, -175.0, 30.0, 2.0),
             dict(type="Feature", id="bad", geometry=dict(type="Point", coordinates=[10, 10, 10]), properties=dict(mag=None, time=int(now_ms)))]
    return dict(type="FeatureCollection", metadata=dict(count=len(feats)), features=feats)


async def pw_ports():
    r = _rng("ports")
    names = [("Rotterdam", "Netherlands", "NLD", 51.95, 4.14), ("Singapore", "Singapore", "SGP", 1.26, 103.84), ("Shanghai", "China", "CHN", 31.35, 121.6),
             ("Los Angeles", "United States", "USA", 33.74, -118.26), ("Tanjung Priok", "Indonesia", "IDN", -6.1, 106.88), ("Jebel Ali", "United Arab Emirates", "ARE", 25.01, 55.06)]
    return [dict(id=f"port{i}", name=n, country=c, iso3=iso, lat=lat, lon=lon, yearly=int(r.uniform(2000, 30000)), industry="Machinery") for i, (n, c, iso, lat, lon) in enumerate(names)]


async def pw_activity():
    r = _rng("pwact")
    ps = await pw_ports()
    return dict(date="2026-11-20", ports={p["id"]: dict(d7=float(r.uniform(5, 80)), d28=40.0, chg=float(r.uniform(-30, 30))) for p in ps},
                countries={p["iso3"]: dict(d7=50.0, d28=45.0, chg=float(r.uniform(-20, 20))) for p in ps})


async def pw_routes():
    return dict(type="MultiLineString", coordinates=[[[4.1, 51.9], [-5.0, 48.0], [-9.0, 38.0], [-5.6, 35.9], [12.0, 37.0], [32.3, 31.2]], [[103.8, 1.3], [80.0, 6.0], [55.0, 13.0], [43.3, 12.6]]])


async def pw_airports():
    return [[51.47, -0.45, "LHR", "London Heathrow", "United Kingdom"], [-6.13, 106.65, "CGK", "Soekarno-Hatta", "Indonesia"], [40.64, -73.78, "JFK", "John F Kennedy", "United States"]]


def holdings_sync(etf):
    r = _rng("hold", etf)
    names = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "JPM", "XOM", "UNH", "V"]
    return [dict(symbol=n, name=n + " Inc", weight=float(8 - i * 0.6 + r.uniform(0, 0.3))) for i, n in enumerate(names)]


# ------------------------------------------------------------------ LIVE NEWS TV (YouTube) tiruan
# ID video 11 karakter. Uji UI mengganti www.youtube.com dengan pemutar tiruan (lihat tests/ui_livetv_check.py).
LIVETV_MOCK = {
    "UCIALMKvObZNtJ6AmdCLP7Lg": dict(state="live", video="BBGlive0001", title="Bloomberg Business News Live", embed=True),
    "UCEAZeUIeJs0IjQiqTCdVSIg": dict(state="live", video="YAHlive0001", title="Yahoo Finance Live: Market Coverage", embed=True),
    "UCrp_UI8XtuYfpiqluWLD7Lw": dict(state="none", video=None, title=None, embed=None),
    "UCGN9JsnkvK05v2lnTI_-uGA": dict(state="live", video="CNIlive0001", title="CNBC Indonesia Live", embed=True),
    "UCmRbHAgG2k2vDUvb3xsEunQ": dict(state="live", video="NOEMBED0001", title="CNBC-TV18 Live (embed ditolak)", embed=False),
    "UCoMdktPbSTixAyNGwb-UYkQ": dict(state="live", video="ERRskylive1", title="Sky News Live (pemutar menolak -> video terbaru)", embed=True),
}


async def livetv_resolve(cid="", handle=""):
    key = cid or ("@" + handle)
    if handle == "broken":
        raise RuntimeError("HTTP 404 channel tiruan")
    st = dict(LIVETV_MOCK.get(key) or dict(state="none", video=None, title=None, embed=None))
    vods = [dict(video=(cid or handle or "x")[-7:].ljust(7, "x") + f"vod{i}", title=f"Video terbaru {i + 1}", ts=int(time.time()) - 3600 * (i + 1))
             for i in range(3)]
    return dict(st, cid=st.get("cid") or cid or None, vods=vods, checked=int(time.time()), author=None)


# ------------------------------------------------------------------ LIVE CAM (webcam publik) tiruan
# Pencarian live YouTube per titik webcam: 2 siaran webcam + 1 siaran berita (harus tersaring). Titik "mati" (tanpa siaran)
# untuk menguji kartu cadangan & AUTO mengganti webcam. ID berawalan ERR -> pemutar tiruan menolak embed (kandidat berikutnya).
LIVECAM_DEAD = ("Pyongyang", "Kabul", "Naypyidaw")


def _cam_vid(q, i):
    import hashlib
    return ("CAM" + hashlib.md5(f"{q}|{i}".encode()).hexdigest()[:8])


async def livecam_search(q):
    if any(k in q for k in LIVECAM_DEAD):
        return []
    city = q.replace(" live cam", "")
    first = dict(video="ERRcam" + _cam_vid(q, 9)[3:8], title=f"{city} live webcam 24/7 (embed ditolak)", channel="Cam Mock", live=True, viewers=120) \
        if "Fujairah" in q else None
    out = [dict(video=_cam_vid(q, 0), title=f"{city} LIVE Webcam 24/7 - city view", channel="Mock Cams", live=True, viewers=812),
           dict(video=_cam_vid(q, 1), title=f"Live: {city} harbour & skyline cam", channel="Skyline Mock", live=True, viewers=233),
           dict(video=_cam_vid(q, 2), title=f"{city} breaking news live", channel="News Mock", live=True, viewers=5000)]
    return ([first] if first else []) + out


async def livecam_watch(vid):
    return dict(state="live", video=vid, title="Webcam katalog " + vid, embed=True, author="Catalog Mock", vods=[])


# ------------------------------------------------------------------ pasang
def legacy_engines(monkeypatch):
    """Mesin 10 METODE murni & STRATEGI ONE murni (warisan). Sejak KOMBINASI menjadi strategi tunggal, keduanya tidak bisa
    dipilih dari menu/API; diaktifkan HANYA di uji komponen mesin & pelacakan order lama."""
    from terminal.signals import control
    monkeypatch.setattr(control, "STRATEGIES", {"combo": "KOMBINASI", "multi": "10 METODE", "one": "STRATEGI ONE"})


def install(monkeypatch):
    from terminal import http as H
    from terminal.providers import yahoo, yields, annual, worldbank, rates, fred, cftc, news, geo, gpr, portwatch, macro, calendar

    monkeypatch.setattr(yahoo, "_download_frames", _download_frames)
    monkeypatch.setattr(yahoo, "_history_sync", _history_sync)
    monkeypatch.setattr(yahoo, "_ohlcv_sync", _ohlcv_sync)
    monkeypatch.setattr(yahoo, "_financials_sync", _financials_sync)
    monkeypatch.setattr(yahoo, "_holdings_sync", holdings_sync)
    from terminal.providers import trade
    monkeypatch.setattr(trade, "_query", oec_query)

    chain = {}
    for cc in COUNTRY_ORDER:
        if cc == "NZ":
            chain[cc] = [("MockNZ", make_adapter(cc, fail=True))]
        elif cc == "ID":
            chain[cc] = [("MockID", make_adapter(cc, drop=("2Y",)))]
        else:
            chain[cc] = [("Mock" + cc, make_adapter(cc))]
    monkeypatch.setattr(yields, "CHAIN", chain)

    monkeypatch.setattr(annual, "_imf_fetch", imf_fetch_factory())

    async def wb_fail(*a, **k):
        raise RuntimeError("World Bank tiruan gagal")
    monkeypatch.setattr(worldbank, "indicator", wb_fail)

    # policy_all dibungkus cached; ganti seluruh fungsi
    monkeypatch.setattr(rates, "policy_all", policy_all_factory())
    monkeypatch.setattr(rates, "cbta_all", cbta_all_factory())
    monkeypatch.setattr(fred, "series", fred_series)
    monkeypatch.setattr(macro, "fred", fred, raising=False)
    monkeypatch.setattr(cftc, "get_json", cftc_get_json)
    monkeypatch.setattr(news, "_pull", news_pull)
    monkeypatch.setattr(news, "fetch_feed_url", fetch_feed_url)
    monkeypatch.setattr(rates.N, "fetch_feed_url", fetch_feed_url, raising=False)
    monkeypatch.setattr(geo, "gdelt_hotspots", gdelt)
    # layer globe: pesawat militer & korban ransomware tiruan (tanpa jaringan)
    from terminal.providers import airtraffic, cyber
    monkeypatch.setattr(airtraffic, "get_json", air_get_json)
    monkeypatch.setattr(cyber, "get_json", cyber_get_json)
    from terminal.providers import quakes
    monkeypatch.setattr(quakes, "get_json", quakes_get_json)
    monkeypatch.setattr(portwatch, "ports", pw_ports)
    monkeypatch.setattr(portwatch, "port_activity", pw_activity)
    monkeypatch.setattr(portwatch, "routes", pw_routes)
    monkeypatch.setattr(portwatch, "airports", pw_airports)
    monkeypatch.setattr(gpr, "daily", gpr_daily)
    monkeypatch.setattr(portwatch, "summary", pw_summary)

    async def no_cal(*a, **k):
        return []
    from terminal.providers import auctions
    us_rows, tv_rows = auctions_world()

    async def _us_mock():
        return us_rows, ["US Treasury FiscalData"]

    async def _tv_mock():
        return tv_rows
    monkeypatch.setattr(auctions, "_us", _us_mock)
    monkeypatch.setattr(auctions, "tv_by_country", _tv_mock)
    monkeypatch.setattr(auctions, "_ff_by_country", no_cal_dict)

    async def bs_ecb_fail():
        raise RuntimeError("ECB ILM tiruan gagal")  # memaksa jalur cadangan FRED
    monkeypatch.setattr(rates, "_bs_ecb", bs_ecb_fail)

    async def bis_fail(codes):
        raise RuntimeError("BIS tiruan gagal")
    monkeypatch.setattr(annual, "_bis_debt", bis_fail)

    monkeypatch.setattr(calendar, "tv_calendar", no_cal)
    monkeypatch.setattr(calendar, "ff_calendar", no_cal)
    from terminal.providers import livetv
    monkeypatch.setattr(livetv, "resolve", livetv_resolve)
    from terminal.providers import livecam
    monkeypatch.setattr(livecam, "search", livecam_search)
    monkeypatch.setattr(livecam, "watch", livecam_watch)
    install_world_sources(monkeypatch)
    install_chart(monkeypatch)
    install_newsnet(monkeypatch)
    H.clear_cache()


# ------------------------------------------------------------------ sumber ala World Monitor (tanpa key) & CCTV resmi tiruan
def install_world_sources(monkeypatch):
    """Pizza Index, EONET/GDACS/SWPC, IODA/KEV, travel advisory, FAA, Fear & Greed, 11 sumber CCTV + OSM: contoh respons
    berformat resmi (tests/fixtures_sources.py), tanpa jaringan."""
    from tests import fixtures_sources as F
    from terminal.providers import pizza, hazards, netwatch, advisory, faa, sentiment, cctv

    async def pizza_get_json(url, *a, **k):
        return F.pizza()

    async def hazards_get_json(url, params=None, *a, **k):
        if url == hazards.EONET_URL:
            return F.eonet()
        if url == hazards.GDACS_URL:
            return F.gdacs((params or {}).get("eventtype", "EQ"))
        if url == hazards.SWPC_URL:
            return F.swpc()
        raise RuntimeError("url tak dikenal")

    async def net_get_json(url, *a, **k):
        if url == netwatch.IODA_URL:
            return F.ioda()
        if url == netwatch.KEV_URL:
            return F.kev()
        raise RuntimeError("url tak dikenal")

    async def adv_get_text(url, *a, **k):
        return F.advisory_rss()

    async def faa_get_text(url, *a, **k):
        return F.faa_xml()

    async def fng_get_json(url, *a, **k):
        return F.fng()

    monkeypatch.setattr(pizza, "get_json", pizza_get_json)
    monkeypatch.setattr(hazards, "get_json", hazards_get_json)
    monkeypatch.setattr(netwatch, "get_json", net_get_json)
    monkeypatch.setattr(advisory, "get_text", adv_get_text)
    monkeypatch.setattr(faa, "get_text", faa_get_text)
    monkeypatch.setattr(sentiment, "get_json", fng_get_json)

    async def cctv_load(src):
        return F.cctv_catalog(src)
    pngs = {}

    async def cctv_img(url):
        k = (_h(url) + int(time.time() // 10)) % 6                 # gambar "berganti" tiap 10 detik (uji penyegaran)
        if k not in pngs:
            pngs[k] = F.png(seed=k)
        return pngs[k], "image/png"

    async def osm_tile(ts, tw):
        return F.osm_tile_items(ts, tw)
    monkeypatch.setattr(cctv, "_load", cctv_load)
    monkeypatch.setattr(cctv, "_fetch_img", cctv_img)
    monkeypatch.setattr(cctv, "osm_tile", osm_tile)
    monkeypatch.setattr(cctv, "_IDX", {})
    monkeypatch.setattr(cctv, "_BUSY", {})
    monkeypatch.setattr(cctv, "_SNAP", {})
    monkeypatch.setattr(cctv, "_SNAP_LOCK", {})

    # GOD EYES: pesawat area tiruan (format adsb.fi), deterministik di sekitar pusat yang diminta; posisi bergerak menurut waktu
    from terminal.providers import flights

    async def flights_get_json(url, *a, **k):
        import math, random, re
        m = re.search(r"lat/(-?[\d.]+)/lon/(-?[\d.]+)/dist/(\d+)", url) or re.search(r"point/(-?[\d.]+)/(-?[\d.]+)/(\d+)", url)
        lat, lon, r = float(m.group(1)), float(m.group(2)), float(m.group(3))
        rnd = random.Random(f"{lat:.2f},{lon:.2f},{r:.0f}")
        now = time.time()
        out = []
        for i in range(36):
            d, b = rnd.uniform(0.05, 0.9) * r / 60.0, rnd.uniform(0, 360)
            trk, gs = rnd.uniform(0, 360), rnd.choice((140, 220, 310, 450, 480))
            mv = (now % 120) / 120.0 * 0.08 * r / 60.0 * gs / 480.0         # bergerak pelan, tetap di dalam radius permintaan
            la = lat + d * math.cos(math.radians(b)) + mv * math.cos(math.radians(trk))
            lo = lon + (d * math.sin(math.radians(b)) + mv * math.sin(math.radians(trk))) / max(0.2, math.cos(math.radians(lat)))
            mil = i % 9 == 4
            out.append({"hex": f"{0x400000 + i * 4099 + int(abs(lat) * 7):06x}", "flight": ("RCH" if mil else rnd.choice(("BAW", "DLH", "AFR", "UAE", "GIA"))) + str(100 + i),
                        "r": f"MK-{i:03d}", "t": "C17" if mil else rnd.choice(("A320", "B738", "B77W", "A359", "E190")),
                        "desc": "BOEING C-17 Globemaster III" if mil else "Airliner (tiruan)", "ownOp": "Mock Air",
                        "alt_baro": "ground" if i % 17 == 3 else rnd.choice((2500, 9000, 24000, 36000, 39000)), "gs": gs, "track": round(trk, 1),
                        "squawk": "7700" if i == 7 else f"{rnd.randint(1000, 6777):04d}", "category": "A3", "lat": round(la, 5), "lon": round(lo, 5),
                        "seen_pos": round(rnd.uniform(0, 4), 1), "dbFlags": 1 if mil else 0})
        return {"now": now, "aircraft": out, "resultCount": len(out)}
    monkeypatch.setattr(flights, "get_json", flights_get_json)


# ------------------------------------------------------------------ retail sentiment (Myfxbook) tiruan
RETAIL_MOCK_SYMBOLS = (["ADAUSD", "AUDCAD", "AUDCHF", "AUDJPY", "AUDNZD", "AUDSGD", "AUDUSD", "AXSUSD", "BCHUSD", "BTCJPY", "BTCUSD", "CADCHF", "CADJPY", "CHFJPY",
                        "EURAUD", "EURCAD", "EURCHF", "EURGBP", "EURJPY", "EURNZD", "EURUSD", "GBPAUD", "GBPCAD", "GBPCHF", "GBPJPY", "GBPNZD", "GBPUSD",
                        "NZDCAD", "NZDCHF", "NZDJPY", "NZDUSD", "USDCAD", "USDCHF", "USDJPY", "XAUUSD", "XAGUSD", "USOIL", "ETHUSD", "SOLUSD", "XRPUSD"]
                       + [f"MOCK{i:03d}USD" for i in range(70)])


def seed_retail(snapshots=2, interval=1200, symbols=None):
    """Isi tabel retail_snap dengan `snapshots` snapshot berjarak `interval` detik (yang terakhir = sekarang)."""
    from terminal import store
    syms = symbols or RETAIL_MOCK_SYMBOLS
    now = int(time.time())
    store.execute("DELETE FROM retail_snap")
    rows = []
    for sym in syms:
        r = _rng("retail", sym)
        lv = float(r.uniform(5, 1800)) if sym != "XAUUSD" else 1750.0
        sv = float(r.uniform(5, 1800)) if sym != "XAUUSD" else 1700.0
        lp = int(r.integers(1, 9000))
        sp = int(r.integers(1, 9000))
        al = float(r.uniform(0.5, 4400)) if sym != "XAUUSD" else 4344.1723
        ash = float(r.uniform(0.5, 4400)) if sym != "XAUUSD" else 3954.1414
        for k in range(snapshots):
            ts = now - (snapshots - 1 - k) * interval
            lv = max(1.0, lv + float(r.normal(0, lv * 0.01)))
            sv = max(1.0, sv + float(r.normal(0, sv * 0.01)))
            lp = max(1, lp + int(r.integers(-40, 40)))
            sp = max(1, sp + int(r.integers(-40, 40)))
            tot = lv + sv
            # sengaja TIDAK dibulatkan (seperti data mentah API) agar bug 'float panjang' ikut teruji
            rows.append((ts, sym, lv / tot * 100, sv / tot * 100, lv, sv, lp, sp, al + float(r.normal(0, 0.5)), ash + float(r.normal(0, 0.5))))
    store.executemany("INSERT INTO retail_snap VALUES(?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def install_retail(monkeypatch, snapshots=2):
    from terminal.providers import myfxbook
    monkeypatch.setattr(myfxbook, "enabled", lambda: True)

    async def poll_once():
        myfxbook._session["error"] = None
        myfxbook._session["last_ok"] = int(time.time())
        return 0
    monkeypatch.setattr(myfxbook, "poll_once", poll_once)
    seed_retail(snapshots)


# ------------------------------------------------------------------ menu CHART tiruan (Binance / Pyth / Yahoo tanpa jaringan)
# Harga = fungsi waktu yang deterministik (bukan acak per panggilan), jadi halaman riwayat mana pun (muat mundur) selalu
# konsisten dan tick realtime tiruan melanjutkan bar terakhir. Forex/logam tiruan libur Sabtu-Minggu (menguji celah akhir pekan).
import math as _math

CHART_BASES = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "TRX", "AVAX", "LINK", "DOT", "LTC", "BCH", "NEAR", "APT", "ARB", "OP", "SUI",
               "PEPE", "SHIB", "TON", "UNI", "ATOM", "FIL", "ETC", "XLM", "HBAR", "ICP", "INJ", "RENDER", "SEI", "TIA", "WLD", "AAVE", "LDO",
               "IMX", "GRT", "FET", "PAXG", "ENA"] + [f"MK{i:03d}" for i in range(80)]
CHART_QUOTES = ["USDT", "USDC", "FDUSD", "BTC"]
CHART_BASE_PX = {"BTCUSDT": 64000.0, "ETHUSDT": 3200.0, "SOLUSDT": 150.0, "XRPUSDT": 0.6, "BNBUSDT": 580.0, "EURUSD": 1.08, "GBPUSD": 1.27,
                 "USDJPY": 150.2, "USDCHF": 0.88, "USDCAD": 1.36, "AUDUSD": 0.66, "NZDUSD": 0.61, "XAUUSD": 2650.0, "XAGUSD": 31.2,
                 "GC=F": 2668.0, "CL=F": 71.5, "^GSPC": 5900.0, "USOILSPOT": 71.0,
                 # futures (Yahoo "=F"): forex CME dikutip xxx/USD -> USDJPY = 1/6J, USDCAD = 1/6C, USDCHF = 1/6S
                 "6E=F": 1.0835, "6B=F": 1.2712, "6J=F": 1 / 150.2, "6S=F": 1 / 0.8795, "6C=F": 1 / 1.3610, "6A=F": 0.6605,
                 "6N=F": 0.6105, "RY=F": 162.9, "PJY=F": 190.8, "SI=F": 31.4, "ES=F": 5920.0, "NQ=F": 20800.0, "YM=F": 43000.0,
                 "ZN=F": 110.5, "ZB=F": 118.2}
CHART_FUT_BASIS = 1.0003                         # perpetual tiruan = harga spot x basis kecil
CHART_PYTH_SKIP = {"USDIDR", "USDTRY"}          # tidak ada di Pyth tiruan -> pair ini memakai Yahoo
CHART_IV = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "8h": 28800,
            "12h": 43200, "1d": 86400, "3d": 259200, "1w": 604800, "1M": 2592000, "60m": 3600, "1wk": 604800, "1mo": 2592000}
CHART_RES = {"1": 60, "2": 120, "5": 300, "15": 900, "30": 1800, "60": 3600, "120": 7200, "240": 14400, "360": 21600, "720": 43200,
             "1D": 86400, "D": 86400, "1W": 604800, "W": 604800}


def chart_price(key, t):
    base = CHART_BASE_PX.get(key) or (0.05 + (_h("cp", key) % 200000) / 40.0)
    ph = (_h("ph", key) % 1000) / 37.0
    x = t / 3600.0
    return base * _math.exp(0.05 * _math.sin(x / 41.0 + ph) + 0.02 * _math.sin(x / 6.1 + ph) + 0.006 * _math.sin(x * 1.3 + ph)
                            + 0.0025 * _math.sin(x * 9.7 + ph) + 0.0012 * _math.sin(x * 61.0 + ph))


def chart_bar(key, t0, sec, vol=True):
    pts = [chart_price(key, t0 + sec * i / 6.0) for i in range(7)]
    j = (_h("bar", key, t0, sec) % 1000) / 1000.0
    o, c = pts[0], pts[-1]
    h = max(pts) * (1 + 0.0006 * j)
    l = min(pts) * (1 - 0.0006 * (1 - j))
    v = (50 + _h("v", key, t0) % 950) * (sec / 60.0) ** 0.5 if vol else 0.0
    return [t0, o, h, l, c, v]


def _chart_fx_open(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).weekday() < 5     # Senin-Jumat (tiruan sederhana)


def chart_series(key, sec, frm, to, fx=False, vol=True):
    """Bar dengan waktu buka di [frm, to], sejajar UTC; bulanan memakai sec 30 hari (cukup untuk uji)."""
    out = []
    t = int(to) // sec * sec                 # dari yang terbaru ke belakang: batas 6000 bar memotong bagian TERLAMA
    while t >= frm and len(out) < 6000:
        if not fx or _chart_fx_open(t):
            out.append(chart_bar(key, t, sec, vol))
        t -= sec
    return out[::-1]


def _chart_binance_info():
    syms = []
    for b in CHART_BASES:
        for q in CHART_QUOTES:
            if b == q or (q == "BTC" and b in ("BTC",)):
                continue
            syms.append({"symbol": b + q, "status": "TRADING", "baseAsset": b, "quoteAsset": q, "isSpotTradingAllowed": True,
                         "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.01000000" if q != "BTC" else "0.00000100"}]})
    syms.append({"symbol": "OLDUSDT", "status": "BREAK", "baseAsset": "OLD", "quoteAsset": "USDT", "filters": []})
    return {"symbols": syms}


async def chart_binance(path, params=None, timeout=25):
    params = params or {}
    if path == "/api/v3/exchangeInfo":
        return _chart_binance_info()
    if path == "/api/v3/ticker/24hr":
        return [{"symbol": s["symbol"], "lastPrice": str(chart_price(s["symbol"], time.time())), "quoteVolume": str(1e9 / (1 + i))}
                for i, s in enumerate(_chart_binance_info()["symbols"])]
    if path == "/api/v3/klines":
        sec = CHART_IV[params["interval"]]
        limit = int(params.get("limit") or 500)
        end = (int(params["endTime"]) // 1000) if params.get("endTime") else int(time.time())
        rows = chart_series(params["symbol"], sec, end - sec * (limit - 1) - sec, end)[-limit:]
        return [[t * 1000, f"{o:.8f}", f"{h:.8f}", f"{l:.8f}", f"{c:.8f}", f"{v:.4f}", t * 1000 + sec * 1000 - 1, "0", 10, "0", "0", "0"]
                for t, o, h, l, c, v in rows]
    raise RuntimeError("path Binance tiruan tidak dikenal: " + path)


CHART_PYTH_IDS = {}


def _chart_pyth_feeds(asset_type):
    from terminal.charts import symbols as CS
    out = []
    if asset_type == "fx":
        pairs = [p for p in CS.FX_STATIC if p not in CHART_PYTH_SKIP] + ["USDSGD", "EURCAD"]
        for p in dict.fromkeys(pairs):
            out.append((f"FX.{p[:3]}/{p[3:]}", p[:3], p))
        out.append(("FX.EUR/USD.RR", "EUR", "EURUSD_RR"))           # varian turunan: harus diabaikan katalog
    elif asset_type == "metal":
        out += [("Metal.XAU/USD", "XAU", "XAUUSD"), ("Metal.XAG/USD", "XAG", "XAGUSD")]
    elif asset_type == "commodities":
        out += [("Commodities.USOILSPOT", "USOILSPOT", "USOILSPOT")]
    feeds = []
    for sym, base, generic in out:
        fid = hashlib.sha256(sym.encode()).hexdigest()
        CHART_PYTH_IDS[fid] = generic
        feeds.append({"id": fid, "attributes": {"asset_type": asset_type, "base": base, "symbol": sym, "generic_symbol": generic,
                                                "description": sym.split(".", 1)[1]}})
    return feeds


def _chart_binancef_info():
    syms = []
    for b in CHART_BASES:
        for q in ("USDT", "USDC"):
            if q == "USDC" and b not in ("BTC", "ETH", "SOL"):
                continue
            syms.append({"symbol": b + q, "pair": b + q, "contractType": "PERPETUAL", "status": "TRADING", "baseAsset": b, "quoteAsset": q,
                         "marginAsset": q, "pricePrecision": 2,
                         "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.10" if b == "BTC" else "0.0010"}]})
    syms.append({"symbol": "BTCUSDT_261225", "pair": "BTCUSDT", "contractType": "CURRENT_QUARTER", "status": "TRADING", "baseAsset": "BTC",
                 "quoteAsset": "USDT", "filters": []})                 # kontrak kuartalan: bukan perpetual -> diabaikan
    syms.append({"symbol": "OLDUSDT", "pair": "OLDUSDT", "contractType": "PERPETUAL", "status": "SETTLING", "baseAsset": "OLD",
                 "quoteAsset": "USDT", "filters": []})                 # tidak diperdagangkan -> diabaikan
    return {"symbols": syms}


async def chart_binancef(path, params=None, timeout=25):
    """Binance USDS-M Futures tiruan: harga perpetual = harga spot tiruan x basis kecil (klines & tick konsisten)."""
    params = params or {}
    if path == "/fapi/v1/exchangeInfo":
        return _chart_binancef_info()
    if path == "/fapi/v1/ticker/24hr":
        return [{"symbol": s["symbol"], "lastPrice": str(chart_price(s["symbol"], time.time()) * CHART_FUT_BASIS),
                 "quoteVolume": str(2e9 / (1 + i))} for i, s in enumerate(_chart_binancef_info()["symbols"])]
    if path == "/fapi/v1/klines":
        assert int(params.get("limit") or 500) <= 1500
        rows = await chart_binance("/api/v3/klines", params)
        return [[k[0]] + [f"{float(x) * CHART_FUT_BASIS:.8f}" for x in k[1:5]] + k[5:] for k in rows]
    raise RuntimeError("path Binance Futures tiruan tidak dikenal: " + path)


async def chart_pyth(path, params, timeout=25, base=None):
    if path == "/v2/price_feeds":
        return _chart_pyth_feeds(params.get("asset_type"))
    if path == "/v1/shims/tradingview/history":
        sym = params["symbol"]
        key = sym.split(".", 1)[1].replace("/", "")
        res = params["resolution"]
        if res not in CHART_RES:
            return {"s": "error", "errmsg": "Unsupported resolution"}
        sec = CHART_RES[res]
        frm, to = int(params["from"]), int(params["to"])
        rows = [r for r in chart_series(key, sec, frm, to, fx=True, vol=False) if r[0] <= min(to, time.time())]
        if not rows:
            nxt = [r for r in chart_series(key, sec, frm - 7 * 86400, frm - 1, fx=True, vol=False)]
            return {"s": "no_data", "nextTime": nxt[-1][0]} if nxt else {"s": "no_data"}
        return {"s": "ok", "t": [r[0] for r in rows], "o": [r[1] for r in rows], "h": [r[2] for r in rows], "l": [r[3] for r in rows],
                "c": [r[4] for r in rows], "v": [0 for _ in rows]}
    raise RuntimeError("path Pyth tiruan tidak dikenal: " + path)


async def chart_yahoo(ysym, params, timeout=25):
    iv = params["interval"]
    sec = CHART_IV[iv]
    now = int(time.time())
    if params.get("range"):
        days = {"1d": 1, "7d": 7, "60d": 60, "730d": 730, "10y": 3650, "max": 7000}[params["range"]]
        frm, to = now - days * 86400, now
    else:
        frm, to = int(params["period1"]), int(params["period2"])
    key = ysym.replace("=X", "")
    fx = ysym.endswith("=X")
    rows = chart_series(key, sec, frm, min(to, now), fx=fx, vol=not fx)
    return {"meta": {"symbol": ysym, "regularMarketPrice": rows[-1][4] if rows else None, "regularMarketTime": now},
            "timestamp": [r[0] for r in rows],
            "indicators": {"quote": [{"open": [r[1] for r in rows], "high": [r[2] for r in rows], "low": [r[3] for r in rows],
                                      "close": [r[4] for r in rows], "volume": [r[5] for r in rows]}]}}


def chart_key(sid):
    return sid.split(":", 1)[1].replace("=X", "")


def chart_live_price(sid, t):
    """Harga tick tiruan yang sama dengan riwayat tiruan pair itu (perpetual x basis, futures terbalik = 1/kontrak)."""
    from terminal.charts import symbols as CS
    pre, code = sid.split(":", 1)
    if pre == "BINANCE" and code.endswith(".P"):
        return chart_price(code[:-2], t) * CHART_FUT_BASIS
    if pre == "FUT":
        y = next(y for pair, y, inv, *_ in CS.FUT_FX if pair == code)
        return 1.0 / chart_price(y, t)
    return chart_price(chart_key(sid), t)


async def chart_feed_run(self):
    """Feed realtime tiruan: tiap 0,25 dtk satu tick per pair, melanjutkan harga fungsi waktu (dengan derau kecil)."""
    import asyncio
    self.state.update(connected=True, err=None, since=time.time())
    n = 0
    while True:
        if not self.want:
            self.changed.clear()
            await self.changed.wait()
            continue
        now = time.time()
        for sid in list(self.want):
            n += 1
            p = chart_live_price(sid, now) * (1 + 0.0002 * _math.sin(n * 1.7))
            self.hub.push(sid, int(now * 1000), p, p, p, p, 0.5 if self.kind in ("binance", "binancef") else 0.0, 1)
            self.state["ticks"] += 1
            self.state["last"] = now
        await asyncio.sleep(0.25)


def install_chart(monkeypatch):
    from terminal.charts import net as CN, live as CL, symbols as CS, history as CH
    monkeypatch.setattr(CN, "binance", chart_binance)
    monkeypatch.setattr(CN, "binancef", chart_binancef)
    monkeypatch.setattr(CN, "pyth", chart_pyth)
    monkeypatch.setattr(CN, "yahoo_chart", chart_yahoo)
    for cls in (CL.BinanceFeed, CL.PythFeed, CL.YahooFeed):
        monkeypatch.setattr(cls, "run", chart_feed_run)
    CS.reset()
    CH.reset()


# ------------------------------------------------------------------ JARINGAN SUMBER BERITA tiruan (tanpa internet)
NET_HEAD = ["{c} central bank holds rates steady, signals patience on inflation", "Oil prices climb as {c} supply outlook tightens",
            "{c} inflation cools more than expected in latest reading", "Gold edges higher as dollar slips ahead of {c} data",
            "{c} stocks rally as earnings beat estimates", "Shipping rates jump on {c} port congestion", "{c} PMI rises to six-month high",
            "Bitcoin steadies as ETF inflows resume in {c}", "{c} government bond yields fall after weak jobs report",
            "{c} imposes new tariffs on steel imports", "Copper hits record on {c} demand outlook", "{c} currency weakens against the dollar"]
NET_PLACE = ["US", "Euro zone", "UK", "Japan", "China", "Germany", "India", "Indonesia", "Brazil", "Canada", "Australia", "Korea"]


def install_newsnet(monkeypatch):
    """Sumber jaringan tiruan: sebagian besar menjawab 304 (belum ada yang baru), sesekali headline baru yang 'baru saja'
    dirilis (0,5-8 dtk lalu), kadang 404/429. Format RSS, Bing RSS, atau HTML t.me/s sesuai jenis sumber."""
    import asyncio
    import random
    from email.utils import formatdate
    from terminal.providers import newsnet
    rnd = random.Random(11)
    feeds = {}

    def rss(items):
        body = "".join(f"<item><title>{t}</title><link>https://example.org/{i}</link><pubDate>{formatdate(ts, usegmt=True)}</pubDate>"
                       f"<description>{t}</description></item>" for i, (t, ts) in enumerate(items))
        return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()

    def tg(ch, items):
        body = "".join(f'<div class="tgme_widget_message" data-post="{ch}/{i}"><div class="tgme_widget_message_text">{t}</div>'
                       f'<a class="tgme_widget_message_date"><time datetime="{dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()}"></time></a></div>'
                       for i, (t, ts) in enumerate(items))
        return f"<html><body>{body}</body></html>".encode()

    async def http_get(url, headers):
        await asyncio.sleep(rnd.uniform(0.02, 0.2))
        f = feeds.setdefault(url, dict(v=0, items=[]))
        r = rnd.random()
        if r < 0.004:
            return 404, {}, b""
        if r < 0.006:
            return 429, {"retry-after": "60"}, b""
        if f["items"] and r < 0.86 and headers.get("If-None-Match") == f'"{f["v"]}"':
            return 304, {}, b""
        if not f["items"] or r > 0.93:
            now = time.time()
            t = rnd.choice(NET_HEAD).format(c=rnd.choice(NET_PLACE)) + f" ({rnd.randint(100, 999)})"
            f["items"] = ([(t, now - rnd.uniform(0.5, 8))] + f["items"])[:5]
            f["v"] += 1
        items = f["items"]
        body = tg(url.rsplit("/", 1)[-1], items[::-1]) if "t.me/s/" in url else rss(items)
        return 200, {"etag": f'"{f["v"]}"'}, body
    monkeypatch.setattr(newsnet, "http_get", http_get)
