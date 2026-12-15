"""GPR (Geopolitical Risk) index.

RESMI  : AI-GPR harian (Caldara & Iacoviello / Iacoviello & Tong) dari matteoiacoviello.com. Indeks ini dihitung dari artikel
         koran dan DIRILIS DENGAN JEDA (bukan realtime) -> tanggal data (`asof`) & umurnya selalu ditampilkan; data yang umurnya
         > STALE_DAYS ditandai `stale` dan tidak dipakai bot.
LIVE   : estimasi realtime dari arus berita terminal sendiri (110 feed): porsi berita geopolitik (perang, militer, rudal, nuklir,
         teror, invasi, ...) 24 jam terakhir. Dikalibrasi ke skala GPR resmi dengan regresi harian (porsi berita vs GPR resmi
         pada hari yang sama); bila riwayat belum cukup dipakai rasio terhadap rata-rata 30 hari. Hanya memakai berita yang
         sudah terbit (tanpa data masa depan).
"""
import asyncio
import calendar
import io
import math
import re
import time

import pandas as pd

from .. import cpu, store
from ..http import fetch, cached

URL = "https://www.matteoiacoviello.com/ai_gpr_files/ai_gpr_data_daily.csv"
STALE_DAYS = 7            # data resmi lebih tua dari ini: ditandai terlambat, bot beralih ke GPR LIVE
LIVE_TTL = 600            # estimasi LIVE dihitung ulang paling cepat tiap 10 menit
MIN_DAY_ARTICLES = 40     # hari dengan berita lebih sedikit tidak dipakai kalibrasi
MIN_FIT_DAYS = 20


def level(v):
    if v is None:
        return "N/A"
    if v >= 150:
        return "EXTREME"
    if v >= 120:
        return "HIGH"
    if v >= 90:
        return "ELEVATED"
    return "MODERATE"


# ------------------------------------------------------------------------------------------------ RESMI (CSV AI-GPR)
_EXCL = re.compile(r"act|threat|_ma|ma\d|avg|mean|n10|count|article|share|year|month|week|^n_|^n$|_n$|^nd?$|std|lag|ret", re.I)
_EXACT = ("gpr_ai", "ai_gpr", "gpr_ai_daily", "ai_gpr_daily", "gpr", "gprd", "gpr_daily")


def _today(today=None):
    return pd.Timestamp(today) if today is not None else pd.Timestamp(int(time.time()), unit="s")


def _dates(col):
    if pd.api.types.is_numeric_dtype(col):                       # 20251127 (format arsip GPR klasik)
        s = pd.to_numeric(col, errors="coerce")
        return pd.to_datetime(s.dropna().astype("int64").astype(str).reindex(col.index), format="%Y%m%d", errors="coerce")
    return pd.to_datetime(col, errors="coerce")


def pick_date(df, today=None):
    """Kolom tanggal = kolom bernama date/day/time dengan tanggal valid terbanyak (1980..besok)."""
    hi = _today(today) + pd.Timedelta(days=2)
    best = None
    for c in df.columns:
        if not any(k in str(c).lower() for k in ("date", "day", "time")):
            continue
        d = _dates(df[c])
        ok = int(((d >= "1980-01-01") & (d <= hi)).sum())
        if best is None or ok > best[0]:
            best = (ok, c, d)
    if best is None or best[0] < 10:
        d = _dates(df[df.columns[0]])
        best = (int(d.notna().sum()), df.columns[0], d)
    if best[0] < 10:
        raise ValueError("kolom tanggal GPR tidak ditemukan")
    return best[1], best[2]


def pick_value(df, dcol):
    """Kolom nilai GPR: nama mengandung 'gpr' (bukan komponen act/threat/rata-rata/jumlah artikel) dan besarnya wajar."""
    best = None
    for c in df.columns:
        if c == dcol:
            continue
        name = str(c).strip().lower()
        x = pd.to_numeric(df[c], errors="coerce")
        if x.notna().sum() < max(10, 0.5 * len(df)):
            continue
        med = float(x.median())
        score = (3 if "gpr" in name else 0) + (1 if "ai" in name else 0) + (4 if name in _EXACT else 0)
        if _EXCL.search(name):
            score -= 5
        if not 5 <= med <= 2000:
            score -= 5
        if best is None or score > best[0]:
            best = (score, c)
    if best is None or best[0] < 1:
        raise ValueError(f"kolom nilai GPR tidak dikenali: {[str(c) for c in df.columns][:12]}")
    return best[1]


def parse(text, today=None):
    df = pd.read_csv(io.StringIO(text))
    df.columns = [str(c).strip() for c in df.columns]
    dcol, dates = pick_date(df, today)
    vcol = pick_value(df, dcol)
    hi = _today(today)
    s = pd.Series(pd.to_numeric(df[vcol], errors="coerce").values, index=dates.values)
    s = s[s.index.notna() & s.notna()]
    s = s[(s.index >= "1980-01-01") & (s.index <= hi + pd.Timedelta(days=1))]
    s = s[~s.index.duplicated(keep="last")].sort_index().astype(float)
    if len(s) < 30:
        raise ValueError(f"data GPR terlalu sedikit ({len(s)} baris)")
    tail = s.iloc[-400:]
    last = float(s.iloc[-1])
    prev = float(s.iloc[-2])
    return dict(
        latest=last, change=last - prev, change_pct=(last - prev) / prev * 100 if prev else 0, level=level(last), asof=str(s.index[-1])[:10],
        avg30=float(s.iloc[-30:].mean()), avg90=float(s.iloc[-90:].mean()), hi180=float(s.iloc[-180:].max()), lo180=float(s.iloc[-180:].min()),
        series=[dict(d=str(i)[:10], v=round(float(v), 2)) for i, v in tail.items()], col=str(vcol), src="AI-GPR (Iacoviello)",
    )


@cached(3600, persist=True, stale_ok=30 * 86400)
async def daily():
    """AI-GPR harian resmi. Diperiksa ulang tiap jam (sumber biasanya memperbarui sekali sehari)."""
    r = await fetch(URL)
    return await cpu.parse(parse, r.text)


# ------------------------------------------------------------------------------------------------ LIVE (arus berita terminal)
# Kategori GPR: ancaman/awal/eskalasi perang, penumpukan militer, ancaman nuklir, ancaman & aksi teror.
_W = lambda words: re.compile(r"(?<![a-z])(" + words + r")(?![a-z])")
_STRONG = _W(r"war|wars|warfare|wartime|military|militar\w*|troops?|soldiers|army|navy|warships?|missiles?|nuclear|terror\w*|invasion|invad\w+|"
             r"airstrikes?|air strikes?|bomb\w*|shelling|drone strikes?|armed|insurgen\w+|militants?|hostages?|ceasefire|truce|blockade|"
             r"mobiliz\w+|geopolitic\w*|hezbollah|hamas|houthis?|perang|militer|rudal|nuklir|teroris\w*|gencatan senjata")
_WEAK = _W(r"attack(s|ed)?|conflict|escalat\w+|rockets?|clash(es)?|hostilit\w+|retaliat\w+|serangan|tensions?|threat(s|ens)?")
_NOT_GEO = re.compile(r"(trade|price|tariff|currency|bidding|talent|culture|streaming|console|chip|fare|rate|subsidy)[ -]wars?|heart attack|panic attack|"
                      r"cyber ?attacks?|nuclear (power|plant|energy|reactor|fuel)|war chest|star wars|warner|army of", re.I)


def is_geo(title):
    """Judul berita geopolitik (kategori GPR): minimal 1 kata kuat atau 2 kata lemah, setelah frasa ekonomi ("trade war") dibuang."""
    t = _NOT_GEO.sub(" ", (title or "").lower())
    if _STRONG.search(t):
        return True
    return len({m.group(0) for m in _WEAK.finditer(t)}) >= 2


def nowcast(rows, official=None, now=None):
    """rows = [(ts, judul)] berita (sudah terbit). Mengembalikan estimasi GPR LIVE (dict) atau None.
    share = porsi judul geopolitik. Kalibrasi: OLS GPR_resmi = a + b*share pada hari yang sama (>= MIN_FIT_DAYS hari, b > 0, r >= 0,2);
    bila belum memenuhi: GPR_rata2_30hari x share_24jam / share_rata2_30hari."""
    now = now or time.time()
    day_n, day_g = {}, {}
    n24 = g24 = 0
    top = []
    for ts, title in sorted(rows, key=lambda r: -r[0]):
        if ts > now + 600:
            continue
        geo = is_geo(title)
        if now - ts <= 86400:
            n24 += 1
            if geo:
                g24 += 1
                if len(top) < 4:
                    top.append(dict(ts=int(ts), title=title))
        d = time.strftime("%Y-%m-%d", time.gmtime(ts))
        day_n[d] = day_n.get(d, 0) + 1
        day_g[d] = day_g.get(d, 0) + (1 if geo else 0)
    if n24 < MIN_DAY_ARTICLES:
        return None
    share24 = g24 / n24
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    days = {d: day_g[d] / n for d, n in day_n.items() if n >= MIN_DAY_ARTICLES and d != today}
    out = dict(share24=round(share24, 4), n24=n24, geo24=g24, top=top, days=len(days))
    off = {p["d"]: p["v"] for p in ((official or {}).get("series") or [])}
    pairs = [(days[d], off[d]) for d in days if d in off]
    value, method, r = None, None, None
    if len(pairs) >= MIN_FIT_DAYS:
        xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sxx = sum((x - mx) ** 2 for x in xs)
        syy = sum((y - my) ** 2 for y in ys)
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        if sxx > 0 and syy > 0:
            b = sxy / sxx
            r = sxy / math.sqrt(sxx * syy)
            if b > 0 and r >= 0.2:
                value, method = my + b * (share24 - mx), "regresi"
    base = [days[d] for d in sorted(days)[-30:]]
    if value is None and len(base) >= 7 and (official or {}).get("avg30"):
        bs = sum(base) / len(base)
        if bs > 0:
            value, method = official["avg30"] * share24 / bs, "rasio"
    if value is None:
        return dict(out, value=None, method=None, r=None, base=round(sum(base) / len(base), 4) if base else None)
    cap = 5 * max([p["v"] for p in (official or {}).get("series") or []] or [400])
    value = max(0.0, min(cap, value))
    return dict(out, value=round(value, 1), level=level(value), method=method, r=None if r is None else round(r, 2),
                base=round(sum(base) / len(base), 4) if base else None, fit_days=len(pairs))


_live = dict(at=0.0, key=None, val=None)


async def live(official=None):
    """GPR LIVE dari berita 35 hari terakhir di database (dihitung di jalur komputasi, paling cepat tiap LIVE_TTL)."""
    key = (official or {}).get("asof")
    if _live["val"] is not None and time.time() - _live["at"] < LIVE_TTL and _live["key"] == key:
        return _live["val"]
    since = int(time.time()) - 35 * 86400
    try:
        rows = await asyncio.to_thread(store.query, "SELECT ts, title FROM news WHERE ts>=?", (since,))
    except Exception:
        return None
    val = await cpu.run(nowcast, [(int(r["ts"]), r["title"]) for r in rows], official)
    _live.update(at=time.time(), key=key, val=val)
    return val


def age_days(asof, now=None):
    try:
        t = calendar.timegm(time.strptime(asof[:10], "%Y-%m-%d"))
    except Exception:
        return None
    return max(0, int(((now or time.time()) - t) // 86400))


async def overview():
    """GPR untuk dashboard, globe & bot: data resmi + umur/terlambat + estimasi LIVE dari berita."""
    off, err = None, None
    try:
        off = await daily()
    except Exception as exc:
        err = f"{type(exc).__name__}: {str(exc)[:120]}"
    lv = None
    try:
        lv = await live(off)
    except Exception:
        lv = None
    if off is None and not (lv and lv.get("value") is not None):
        raise ValueError(f"GPR tidak tersedia ({err or 'data berita belum cukup'})")
    out = dict(off or dict(latest=None, level="N/A", series=[], asof=None))
    out["age_days"] = age_days(out.get("asof")) if out.get("asof") else None
    out["stale"] = out["age_days"] is None or out["age_days"] > STALE_DAYS
    out["stale_after"] = STALE_DAYS
    out["live"] = lv
    if err:
        out["error"] = err
    return out


def effective(g):
    """Nilai GPR yang dipakai bot: resmi bila segar; bila terlambat > STALE_DAYS -> GPR LIVE (berita 24 jam); selain itu None.
    Mengembalikan (nilai, label) atau None. Butuh avg90 resmi sebagai pembanding."""
    if not g or not g.get("avg90"):
        return None
    if g.get("latest") is not None and not g.get("stale"):
        return float(g["latest"]), "GPR"
    lv = g.get("live") or {}
    if lv.get("value") is not None:
        return float(lv["value"]), "GPR live (berita 24 jam)"
    return None
