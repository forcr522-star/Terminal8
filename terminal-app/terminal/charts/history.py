"""Riwayat OHLC menu CHART, per sumber, dengan muat-mundur bertahap (scroll ke kiri = bar lebih lama).

Prinsip data:
  - SATU sumber per pair untuk riwayat DAN realtime (harga riwayat & tick tidak dicampur dari penyedia berbeda).
    Pengecualian yang jujur (selalu ditulis di legenda chart): pair forex Pyth yang sedang tidak bisa dijangkau memakai
    Yahoo untuk keduanya, dan perpetual Binance yang sedang tidak terjangkau memakai harga spot Binance (pair yang sama)
    untuk keduanya. Keduanya dicoba lagi ke sumber utama setiap 10 menit.
  - Pair futures yang dikutip terbalik (USDJPY = 1 / 6J): setiap bar dibalik utuh -> open' = 1/open, high' = 1/low,
    low' = 1/high, close' = 1/close (fungsi 1/x menurun, jadi urutan harga di dalam bar tetap benar). Volume tetap.
  - Timeframe yang tidak tersedia langsung di sumber dibentuk dari timeframe lebih kecil (M3 dari M1, H4 dari H1, ...)
    dengan batas waktu UTC. Bucket pertama yang tidak lengkap dibuang -> tidak ada bar "setengah" di awal data.
  - Bar dengan `t` (waktu buka) >= `before` tidak pernah dikirim untuk permintaan mundur: tidak ada data masa depan.
    Bar agregat yang terpotong `before` (sebagian isinya sesudah `before`) juga tidak dikirim (cut_tail).
  - Hanya bar terakhir (bar berjalan) yang bisa berubah; bar yang sudah tutup sama persis dengan sumber.
"""
import asyncio
import collections
import datetime as dt
import time

from . import net, settings as C, symbols

TF_SEC = C.TF_SEC


class HistoryError(ValueError):
    pass


# ------------------------------------------------------------------------------------------------ waktu & agregasi
def bucket(t, tf, phase=0):
    """Waktu buka bar (UTC) yang memuat detik `t`. W1 = Senin 00:00 UTC, MN = tanggal 1 00:00 UTC.
    phase (intraday): bar sumber yang tidak dimulai di awal jam UTC, mis. indeks AS per 60m di 13:30 -> phase 1800."""
    t = int(t)
    if tf == "MN":
        d = dt.datetime.fromtimestamp(t, dt.timezone.utc)
        return int(dt.datetime(d.year, d.month, 1, tzinfo=dt.timezone.utc).timestamp())
    if tf == "W1":
        return (t - 345600) // 604800 * 604800 + 345600       # 1970-01-01 = Kamis -> geser 4 hari ke Senin
    sec = TF_SEC[tf]
    phase = int(phase) % sec
    return (t - phase) // sec * sec + phase


def phase_of(rows, tf):
    """Fase dominan bar intraday sumber (detik dari awal bucket UTC). 0 = selaras jam UTC (Binance, Pyth, kebanyakan Yahoo).
    Yahoo 60m indeks saham AS dimulai 13:30/14:30 UTC -> 1800. Titik terakhir diabaikan (bisa "harga terkini" berdetik acak)."""
    if tf in ("D1", "W1", "MN") or len(rows) < 4:
        return 0
    sec = TF_SEC[tf]
    body = rows[:-1]
    ph, n = collections.Counter(int(r[0]) % sec for r in body).most_common(1)[0]
    return ph if n >= 0.6 * len(body) else 0


def next_bucket(t, tf):
    if tf == "MN":
        d = dt.datetime.fromtimestamp(int(t), dt.timezone.utc)
        y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
        return int(dt.datetime(y, m, 1, tzinfo=dt.timezone.utc).timestamp())
    return bucket(t, tf) + TF_SEC[tf]


def clean(rows):
    """Urutkan, buang baris rusak/duplikat, jaga high >= max(open, close) dan low <= min(open, close)."""
    by_t = {}
    for r in rows:
        try:
            t, o, h, l, c = int(r[0]), r[1], r[2], r[3], r[4]
            v = float(r[5] or 0.0) if len(r) > 5 and r[5] is not None else 0.0
            if c is None:
                continue
            c = float(c)
            o = float(o) if o is not None else c
            h = float(h) if h is not None else max(o, c)
            l = float(l) if l is not None else min(o, c)
        except (TypeError, ValueError, IndexError):
            continue
        if not all(x == x and abs(x) != float("inf") for x in (o, h, l, c, v)) or c <= 0:
            continue
        prev = by_t.get(t)
        if prev:                                   # dua titik di bucket sama (titik "harga terkini" Yahoo): gabungkan
            by_t[t] = [t, prev[1], max(prev[2], h, o, c), min(prev[3], l, o, c), c, max(prev[5], v)]
        else:
            by_t[t] = [t, o, max(h, o, c), min(l, o, c), c, max(0.0, v)]
    return [by_t[t] for t in sorted(by_t)]


def resample(rows, tf, drop_partial_head=True, phase=0):
    """Bar kecil -> bar `tf` (UTC, dengan fase yang sama dengan bar kecil). Bucket pertama dibuang bila bar kecil pertama
    bukan awal bucket (tidak lengkap) -> tidak ada bar agregat setengah jadi di awal riwayat."""
    out = []
    for t, o, h, l, c, v in rows:
        b = bucket(t, tf, phase)
        if out and out[-1][0] == b:
            x = out[-1]
            x[2], x[3], x[4], x[5] = max(x[2], h), min(x[3], l), c, x[5] + v
        else:
            out.append([b, o, h, l, c, v])
    if drop_partial_head and out and rows and rows[0][0] != out[0][0]:
        out = out[1:]
    return out


def cut_tail(rows, tf, before):
    """Bar agregat terakhir yang terpotong `before` (bar kecil sesudah `before` belum ikut) dibuang. Jendela replay boleh
    berakhir di tengah bar; bar setengah jadi tidak boleh terkirim karena saat replay maju bar itu tidak dimuat ulang.
    Pengecualian: `before` di masa depan -> bar terakhir adalah bar yang sedang berjalan (diperbarui tick)."""
    if rows and before and before <= time.time():
        t = rows[-1][0]
        if (next_bucket(t, tf) if tf == "MN" else t + TF_SEC[tf]) > before:
            return rows[:-1]
    return rows


def align(rows, tf, phase=0):
    """Timeframe intraday: waktu bar dibulatkan ke awal bucket (titik "harga terkini" Yahoo bisa bertanda 10:37:42).
    Fase sumber dipertahankan (bar 13:30 tetap 13:30), jadi bar realtime di browser dibentuk dengan batas yang sama."""
    if tf in ("D1", "W1", "MN"):
        return rows
    return clean([[bucket(r[0], tf, phase)] + list(r[1:]) for r in rows])


# ------------------------------------------------------------------------------------------------ Binance Spot
BINANCE_IV = {"M1": "1m", "M3": "3m", "M5": "5m", "M15": "15m", "M30": "30m", "H1": "1h", "H2": "2h", "H4": "4h", "H6": "6h",
              "H12": "12h", "D1": "1d", "W1": "1w", "MN": "1M"}


async def _binance(entry, tf, before, limit, fut=False):
    """Klines Binance Spot (maks. 1000 per halaman) atau USDS-M Futures (fut=True, maks. 1500 per halaman)."""
    page = 1500 if fut else 1000
    params = {"symbol": entry["ref"], "interval": BINANCE_IV[tf], "limit": min(page, limit)}
    if before:
        params["endTime"] = int(before) * 1000 - 1
    raw = await (net.binancef("/fapi/v1/klines", params) if fut else net.binance("/api/v3/klines", params))
    rows = clean([[int(k[0]) // 1000, k[1], k[2], k[3], k[4], k[5]] for k in raw])
    if limit > page and len(raw) >= page and rows:         # permintaan lebih dari satu halaman: satu halaman lagi ke belakang
        more_rows, _ = await _binance(entry, tf, rows[0][0], limit - page, fut)
        rows = more_rows + rows
    return rows, len(raw) >= min(page, limit)


# ------------------------------------------------------------------------------------------------ Pyth Benchmarks (UDF)
PYTH_RES = {"M1": ["1"], "M5": ["5"], "M15": ["15"], "M30": ["30"], "H1": ["60"], "H2": ["120"], "H4": ["240"], "H6": ["360"],
            "H12": ["720"], "D1": ["1D", "D"], "W1": ["1W", "W"], "MN": ["1M", "M"]}
AGG_FROM = {"M3": "M1", "H2": "H1", "H4": "H1", "H6": "H1", "H12": "H1", "W1": "D1", "MN": "D1"}
_pyth_res_ok = {}            # tf -> resolusi yang diterima server Pyth (dicoba sekali)
_pyth_res_bad = set()        # tf yang tidak didukung Pyth -> dibentuk dari timeframe lebih kecil
GAP_FACTOR = 1.55            # forex/logam tutup akhir pekan: jendela waktu diperlebar agar jumlah bar tercapai


def gap_factor(cls, tf, kind=""):
    """Perbandingan waktu kalender : waktu pasar buka. Kripto 24/7; forex, logam & futures CME ±23 jam x 5 hari; indeks
    saham CASH hanya ±6,5 jam sehari (intraday perlu jendela kalender ±5x lebih panjang untuk jumlah bar yang sama).
    Futures indeks (E-mini) diperdagangkan hampir 24 jam -> tidak perlu jendela selebar indeks cash."""
    if cls == "crypto":
        return 1.05
    if cls == "index" and kind != "fut" and TF_SEC[tf] < 86400:
        return 5.5
    return GAP_FACTOR


async def _pyth_udf(sym, res, frm, to):
    j = await net.pyth("/v1/shims/tradingview/history", {"symbol": sym, "resolution": res, "from": int(frm), "to": int(to)})
    st = (j or {}).get("s")
    if st == "ok":
        rows = list(zip(j.get("t") or [], j.get("o") or [], j.get("h") or [], j.get("l") or [], j.get("c") or [],
                        j.get("v") or [0.0] * len(j.get("t") or [])))
        return clean(rows), None
    if st == "no_data":
        return [], j.get("nextTime")
    raise HistoryError(f"Pyth: {(j or {}).get('errmsg') or st or 'respons tidak dikenal'}")


async def _pyth_native(entry, tf, before, limit, cap=None):
    sec = TF_SEC[tf]
    to = (int(before) - 1) if before else int(time.time()) + sec
    want = min(limit, cap or C.HISTORY_LIMIT)
    rows, more, hops = [], True, 0
    cands = [_pyth_res_ok[tf]] if tf in _pyth_res_ok else PYTH_RES[tf]
    while len(rows) < want and hops < 6:
        span = int(min(want - len(rows), 1500) * sec * gap_factor(entry["cls"], tf, entry.get("kind"))) + sec
        frm = to - span
        got, nxt, last_exc = None, None, None
        for res in cands:
            try:
                got, nxt = await _pyth_udf(entry["ref"], res, frm, to)
                _pyth_res_ok[tf] = res
                cands = [res]
                break
            except HistoryError as exc:
                last_exc = exc
        if got is None:
            raise last_exc or HistoryError("Pyth: resolusi tidak didukung")
        got = [r for r in got if not before or r[0] < before]
        rows = got + [r for r in rows if not got or r[0] > got[-1][0]]
        hops += 1
        if got:
            to = got[0][0] - 1
        elif nxt and int(nxt) < frm:
            to = int(nxt) + sec                               # lompat ke bar terdekat sebelumnya (libur/akhir pekan panjang)
        elif nxt:
            to = frm - 1
        else:
            more = False                                      # tidak ada data lebih lama: awal riwayat
            break
    return clean(rows)[-want:], more and bool(rows)


async def _pyth(entry, tf, before, limit):
    if tf in PYTH_RES and tf not in _pyth_res_bad:
        try:
            return await _pyth_native(entry, tf, before, limit)
        except HistoryError:
            if tf not in AGG_FROM:
                raise
            _pyth_res_bad.add(tf)
    base = AGG_FROM[tf]
    ratio = max(1, (TF_SEC[tf] // TF_SEC[base]) if tf != "MN" else 31)
    base_rows, more = await _pyth_native(entry, base, before, limit * ratio, cap=3000)
    return cut_tail(resample(base_rows, tf), tf, before), more


# ------------------------------------------------------------------------------------------------ Yahoo Finance
YAHOO_IV = {"M1": "1m", "M5": "5m", "M15": "15m", "M30": "30m", "H1": "60m", "D1": "1d", "W1": "1wk", "MN": "1mo"}
YAHOO_AGG = {"M3": "M1", "H2": "H1", "H4": "H1", "H6": "H1", "H12": "H1"}
YAHOO_MAX_AGE = {"1m": 29 * 86400, "5m": 59 * 86400, "15m": 59 * 86400, "30m": 59 * 86400, "60m": 729 * 86400}
YAHOO_SPAN = {"1m": 7 * 86400}                               # 1m: maks. 7 hari per permintaan


def parse_yahoo(res):
    ts = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    cols = [q.get(k) or [None] * len(ts) for k in ("open", "high", "low", "close", "volume")]
    return clean([[t, cols[0][i], cols[1][i], cols[2][i], cols[3][i], cols[4][i]] for i, t in enumerate(ts)])


async def _yahoo_native(ysym, cls, tf, before, limit, kind=""):
    """Satu jendela waktu [period1, period2) yang cukup untuk `limit` bar (dibatasi umur maksimum data intraday Yahoo)."""
    iv = YAHOO_IV[tf]
    now = int(time.time())
    end = int(before) if before else now + TF_SEC[tf]
    oldest = now - YAHOO_MAX_AGE[iv] if iv in YAHOO_MAX_AGE else 0
    if end <= oldest + TF_SEC[tf]:
        return [], False                                      # Yahoo tidak menyimpan intraday selama itu
    span = int(limit * (TF_SEC[tf] if tf != "MN" else 2629800) * gap_factor(cls, tf, kind))
    span = min(span, YAHOO_SPAN.get(iv, span))
    p1 = max(oldest + 60, end - span)
    res = await net.yahoo_chart(ysym, {"interval": iv, "period1": p1, "period2": end})
    raw = parse_yahoo(res)
    rows = align(raw, tf, phase_of(raw, tf))
    if before:
        rows = [r for r in rows if r[0] < before]
    return rows[-limit:], p1 > oldest + 60 and bool(rows)


async def _yahoo(ysym, cls, tf, before, limit, kind=""):
    if tf in YAHOO_IV:
        return await _yahoo_native(ysym, cls, tf, before, limit, kind)
    base = YAHOO_AGG[tf]
    ratio = TF_SEC[tf] // TF_SEC[base]
    rows, more = await _yahoo_native(ysym, cls, base, before, min(4000, limit * ratio), kind)
    return cut_tail(resample(rows, tf, phase=phase_of(rows, base)), tf, before), more


def invert(rows):
    """Bar harga kebalikan (USDJPY dari kontrak 6J = JPY/USD): open' = 1/open, high' = 1/low, low' = 1/high,
    close' = 1/close. Volume tetap (jumlah kontrak). Dilakukan SESUDAH agregasi timeframe: hasilnya sama persis dengan
    membalik bar kecil dulu (maks/min bertukar), dan tidak ada bar yang memakai data sesudah waktunya."""
    out = []
    for t, o, h, l, c, v in rows:
        if o > 0 and h > 0 and l > 0 and c > 0:
            out.append([t, 1.0 / o, 1.0 / l, 1.0 / h, 1.0 / c, v])
    return out


# ------------------------------------------------------------------------------------------------ cadangan
FALLBACK_SEC = 600
_fallback = {}               # sid -> sampai kapan pair dilayani sumber cadangan (forex Pyth -> Yahoo, perpetual -> spot)


def source_of(entry):
    """('binance'|'binancef'|'pyth'|'yahoo', kode di sumber) yang SEDANG dipakai pair ini (riwayat & realtime selalu sama)."""
    if entry["src"] == "pyth" and entry.get("alt") and _fallback.get(entry["id"], 0) > time.time():
        return "yahoo", entry["alt"]
    if entry["src"] == "pyth":
        return "pyth", entry.get("fid")
    if entry["src"] == "binancef" and _fallback.get(entry["id"], 0) > time.time():
        return "binance", entry["ref"]                         # perpetual sementara memakai harga spot pair yang sama
    return entry["src"], entry["ref"]


# ------------------------------------------------------------------------------------------------ API
_cache = collections.OrderedDict()
_inflight = {}
CACHE_MAX = 400
TTL_LATEST = 2.0             # empat chart pair sama dibuka bersamaan -> satu permintaan ke sumber
TTL_OLD = 900.0              # riwayat lama tidak berubah


async def _fetch(entry, tf, before, limit):
    src, _ = source_of(entry)
    if src == "binancef":
        try:
            return src, await _binance(entry, tf, before, limit, fut=True)
        except Exception as exc:
            try:                                              # fapi tidak terjangkau (mis. diblokir): harga spot pair yang sama
                got = await _binance(entry, tf, before, limit)
            except Exception:
                raise exc from None
            _fallback[entry["id"]] = time.time() + FALLBACK_SEC
            return "binance", got
    if src == "binance":
        return src, await _binance(entry, tf, before, limit)
    if src == "pyth":
        try:
            return src, await _pyth(entry, tf, before, limit)
        except Exception:
            if not entry.get("alt"):
                raise
            _fallback[entry["id"]] = time.time() + FALLBACK_SEC
            return "yahoo", await _yahoo(entry["alt"], entry["cls"], tf, before, limit)
    ysym = entry["ref"] if entry["src"] == "yahoo" else entry.get("alt") or entry["ref"]
    rows, more = await _yahoo(ysym, entry["cls"], tf, before, limit, entry.get("kind"))
    return src, (invert(rows) if entry.get("inv") and entry["src"] == "yahoo" else rows, more)


async def bars(sid, tf, before=0, limit=None):
    """Riwayat satu pair: {bars: [[t,o,h,l,c,v], ...] (t = waktu buka, detik UTC), more, src, prec, vol, ...}."""
    if tf not in TF_SEC:
        raise HistoryError(f"timeframe tidak dikenal: {tf}")
    entry = await symbols.get(sid)
    if entry is None:
        raise HistoryError(f"pair tidak dikenal: {sid}")
    limit = max(10, min(int(limit or C.HISTORY_LIMIT), 2000))
    before = max(0, int(before or 0))
    key = (sid, tf, before, limit, source_of(entry)[0])
    hit = _cache.get(key)
    old = before and before < time.time() - 2 * TF_SEC[tf]      # halaman lama (tidak memuat bar yang masih terbentuk)
    if hit and time.time() - hit[0] < (TTL_OLD if old else TTL_LATEST):
        _cache.move_to_end(key)
        return hit[1]
    fut = _inflight.get(key)
    if fut is None:
        fut = asyncio.ensure_future(_build(entry, tf, before, limit))
        _inflight[key] = fut
        fut.add_done_callback(lambda _f, k=key: _inflight.pop(k, None))
    out = await asyncio.shield(fut)
    _cache[key] = (time.time(), out)
    while len(_cache) > CACHE_MAX:
        _cache.popitem(last=False)
    return out


async def _build(entry, tf, before, limit):
    src, (rows, more) = await _fetch(entry, tf, before, limit)
    if before:
        rows = [r for r in rows if r[0] < before]            # jaminan: tidak ada bar >= before
    rows = rows[-limit:]
    last = rows[-1][4] if rows else None
    prec = entry.get("prec") if entry.get("prec") is not None else symbols.price_prec(last or 0, entry["cls"])
    return dict(sid=entry["id"], sym=entry["sym"], desc=entry["desc"], cls=entry["cls"], tf=tf, sec=TF_SEC[tf], src=src,
                bars=rows, more=bool(more), prec=int(prec), vol=any(r[5] > 0 for r in rows), note=note_of(entry, src),
                kind=entry.get("kind") or "", ts=time.time())


def note_of(entry, src):
    """Keterangan data di legenda chart (tanpa detail teknis: aman ditampilkan ke user)."""
    kind, ref = entry.get("kind"), str(entry.get("ref") or "")
    if entry.get("legacy"):
        return f"SPOT versi lama: gambar yang dibuat sebelum katalog futures ada di pair ini · pair futures-nya: {entry['legacy']}"
    if entry["src"] == "binancef" and src == "binance":
        return "Data futures sementara tidak tersedia: menampilkan harga SPOT Binance (dicoba lagi otomatis)"
    if src == "yahoo" and entry["src"] == "pyth":
        return "Harga spot dari sumber cadangan (Yahoo)"
    if kind == "fut" and src == "yahoo":
        code = ref.removesuffix("=F")
        what = f"{entry['sym']} = 1 / {code}" if entry.get("inv") else code
        return f"Futures {entry.get('exch') or ''} {what} · kontrak kontinu · harga tertunda ±10 menit".replace("  ", " ")
    if kind == "spot" and C.MARKET == "futures":
        return "SPOT: pair ini tidak punya data futures gratis" + (" · indeks bisa tertunda" if entry["cls"] == "index" else "")
    if src == "yahoo" and entry["cls"] in ("commodity", "index"):
        return "Yahoo: harga bursa berjangka/indeks bisa tertunda"
    return None


def reset():
    _cache.clear()
    _inflight.clear()
    _fallback.clear()
    _pyth_res_ok.clear()
    _pyth_res_bad.clear()
