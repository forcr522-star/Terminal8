import asyncio
import collections
import contextlib
import contextvars
import hashlib
import sys
import time
import functools
from urllib.parse import urlparse
import httpx
from .config import UA
from . import threads
from . import health

_client = None
_client_loop = None
_cache = {}
_locks = {}
_inflight = set()
_bg = set()
_host_sems = {}
_rev = {"n": 0}

HOST_CONCURRENCY = 6
# Pool koneksi klien bersama. pool=60: antre koneksi bebas bukan kesalahan sumber; pool lebih besar supaya satu sumber
# lambat (koneksi tertahan 25 dtk) tidak menghabiskan koneksi untuk semua sumber lain.
MAX_CONNECTIONS, MAX_KEEPALIVE, POOL_TIMEOUT = 100, 20, 60.0
# Pemulihan pool: httpcore 1.0.x TIDAK mengembalikan slot pool bila TLS gagal SETELAH CONNECT lewat proxy HTTP
# (HTTPS_PROXY kantor/VPS; terowongan diputus -> ConnectError). Slot bocor menumpuk sampai pool habis, lalu SEMUA
# permintaan ke SEMUA host menunggu POOL_TIMEOUT dtk dan gagal PoolTimeout - selamanya (terukur, lihat
# tests/test_http_pool.py). >= POOL_RESET_AFTER PoolTimeout dalam POOL_RESET_WINDOW dtk -> klien bersama diganti baru;
# klien lama ditutup POOL_CLOSE_GRACE dtk kemudian (permintaan yang masih berjalan di klien lama dibiarkan selesai).
POOL_RESET_AFTER, POOL_RESET_WINDOW, POOL_CLOSE_GRACE = 3, 300.0, 60.0     # jendela > 4x POOL_TIMEOUT: permintaan berurutan pun terhitung
POOL = {"timeouts": 0, "resets": 0, "last_reset": None}
_pool_to = []
# Batas entri cache di memori. Tanpa batas, terminal yang berjalan berhari-hari (semua simbol x semua parameter)
# menumpuk puluhan ribu entri dan memori terus naik. Entri tertua dibuang saat melewati batas; nilai ber-persist
# tetap tersedia di SQLite sehingga pembuangan hanya memicu satu baca ulang.
MAX_CACHE_KEYS = 4000
MAX_LOCKS = 4000

# Mode "segarkan paksa": dipakai pembaruan latar belakang snapshot. Di dalam blok ini, data ber-cache yang umurnya
# lebih dari FORCE_MAX_AGE detik diambil ulang dari sumber (bukan dikembalikan basi sambil menyegarkan diam-diam).
# Batas FORCE_MAX_AGE mencegah banyak endpoint yang berbagi satu sumber mengambilnya berulang kali dalam satu putaran.
_force = contextvars.ContextVar("force_refresh", default=False)
FORCE_MAX_AGE = 30


@contextlib.contextmanager
def force_refresh():
    tok = _force.set(True)
    try:
        yield
    finally:
        _force.reset(tok)


def rev():
    """Naik setiap kali ada data ber-cache yang nilainya berubah (dipakai klien untuk tahu kapan perlu menyegarkan)."""
    return _rev["n"]


def bump():
    _rev["n"] += 1


def client():
    """Klien HTTP bersama. Dibuat ulang bila event loop berganti (mis. server restart di dalam proses yang sama
    atau pengujian) supaya koneksi lama tidak menempel pada loop yang sudah ditutup."""
    global _client, _client_loop
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if _client is not None and (_client.is_closed or (loop is not None and _client_loop is not loop)):
        _client = None
        _host_sems.clear()
    if _client is None:
        _client = httpx.AsyncClient(
            headers={"User-Agent": UA, "Accept": "application/json, text/csv, text/plain, */*;q=0.8", "Accept-Language": "en-US,en;q=0.9"},
            timeout=httpx.Timeout(25.0, connect=10.0, pool=POOL_TIMEOUT),
            follow_redirects=True,
            limits=httpx.Limits(max_connections=MAX_CONNECTIONS, max_keepalive_connections=MAX_KEEPALIVE),
        )
        _client_loop = loop
    return _client


def _pool_timeout():
    """Satu PoolTimeout (antrean pool klien SENDIRI penuh). Berulang -> pool dianggap bocor: klien bersama dibuat ulang.
    Mengembalikan True bila klien baru saja diganti."""
    global _client
    now = time.time()
    POOL["timeouts"] += 1
    _pool_to[:] = [t for t in _pool_to if now - t < POOL_RESET_WINDOW] + [now]
    if len(_pool_to) < POOL_RESET_AFTER or _client is None:
        return False
    old, _client = _client, None
    _pool_to.clear()
    POOL["resets"] += 1
    POOL["last_reset"] = now

    async def _close_later(c):
        await asyncio.sleep(POOL_CLOSE_GRACE)
        with contextlib.suppress(Exception):
            await c.aclose()
    try:
        t = asyncio.get_running_loop().create_task(_close_later(old))
        _bg.add(t)
        t.add_done_callback(_bg.discard)
    except RuntimeError:
        pass
    return True


async def close():
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()


def _sem(host):
    s = _host_sems.get(host)
    if s is None:
        s = _host_sems[host] = asyncio.Semaphore(HOST_CONCURRENCY)
    return s


class HttpError(Exception):
    """Dipakai untuk respons error dari jalur penyamaran TLS (curl_cffi)."""

    def __init__(self, status, url):
        super().__init__(f"HTTP {status} untuk {url[:120]}")
        self.status = status


def _status(exc):
    resp = getattr(exc, "response", None)
    if resp is not None and getattr(resp, "status_code", None):
        return resp.status_code
    return getattr(exc, "status", None)


# 403/406 pada host yang menolak klien non-browser (RBA, IMF, FRED, bisnis.com, ...) biasanya karena sidik jari TLS,
# bukan karena User-Agent. Percobaan terakhir dilakukan dengan TLS Chrome sungguhan (curl_cffi) bila terpasang.
# 429 TIDAK termasuk: itu permintaan sumber untuk memperlambat (berlaku per IP), jadi dihormati lewat _throttle di bawah.
_IMPERSONATE_STATUS = (401, 403, 406, 503)
# HTTP 429 (terlalu sering): host ditahan sampai waktu Retry-After (bawaan THROTTLE_DEFAULT dtk). Selama itu permintaan ke
# host tersebut langsung gagal tanpa menyentuh jaringan -> pemanggil memakai data tersimpan, dan status sumber TIDAK
# dihitung bermasalah (dulu: 429 langsung diulang 1,2 dtk kemudian + dicoba lewat TLS Chrome, memperpanjang pembatasan
# dan memunculkan "nfs.faireconomy.media HTTP 429" di "Perlu perhatian").
THROTTLE_DEFAULT, THROTTLE_MIN, THROTTLE_MAX = 300, 20, 3600
_throttle = {}
_PERMANENT = (404, 410)
STRIKES_TO_DISABLE = 3
_strikes = {}
# Host yang tidak menjawab (timeout / koneksi gagal) COOL_AFTER kali berturut-turut dijeda sementara: permintaan
# berikutnya langsung gagal (pemanggil memakai data tersimpan/cadangan) alih-alih menahan pekerjaan 25-100 dtk.
COOL_AFTER = 3
COOL_MIN, COOL_MAX = 120, 1800
_cool = {}


def _is_timeout(exc):
    return isinstance(exc, httpx.TimeoutException) or "timed out" in str(exc).lower()


def _local_trouble(exc, t0):
    """Kegagalan karena terminal/PC sendiri (antrean pool penuh, event loop sempat macet), bukan karena sumbernya."""
    if isinstance(exc, httpx.PoolTimeout):
        return True
    if not _is_timeout(exc):
        return False
    from . import watchdog
    return watchdog.stalled_since(t0)


# DNS-over-HTTPS: bila host GAGAL TERSAMBUNG (ConnectError - sering karena DNS penyedia internet memblokir/mengalihkan
# domain, mis. pasar prediksi), alamat IP asli dicari lewat DoH lalu disambung ke IP itu dengan SNI & verifikasi
# sertifikat tetap atas nama host aslinya. Host yang berhasil lewat DoH langsung memakai jalur ini selama DOH_TTL.
# Alamat IP literal (sertifikat resolver memuat IP-nya) dipakai bila nama resolver DoH sendiri ikut diblokir/dialihkan DNS
# penyedia internet - tanpa itu cadangan DoH ikut gagal ("getaddrinfo failed" tetap muncul untuk host yang diblokir DNS).
DOH = ("https://cloudflare-dns.com/dns-query", "https://dns.google/resolve", "https://1.1.1.1/dns-query", "https://8.8.8.8/resolve")
DOH_TTL = 3600
_doh_ip = {}        # host -> (kedaluwarsa, [ip])
_doh_hosts = {}     # host -> kedaluwarsa (pakai DoH langsung)


async def _doh_resolve(host):
    hit = _doh_ip.get(host)
    if hit and hit[0] > time.time():
        return hit[1]
    for base in DOH:
        try:
            r = await client().get(base, params={"name": host, "type": "A"}, headers={"Accept": "application/dns-json"}, timeout=8.0)
            ips = [a["data"] for a in (r.json().get("Answer") or []) if a.get("type") == 1]
            if ips:
                _doh_ip[host] = (time.time() + DOH_TTL, ips)
                return ips
        except Exception:
            continue
    return []


async def _via_doh(method, url, params, headers, json, data, timeout):
    p = urlparse(url)
    host = p.hostname
    last = None
    for ip in (await _doh_resolve(host))[:3]:
        netloc = ip + (f":{p.port}" if p.port else "")
        alt = p._replace(netloc=netloc).geturl()
        kw = {"timeout": timeout} if timeout else {}
        try:
            r = await client().request(method, alt, params=params, headers={**(headers or {}), "Host": p.netloc}, json=json, data=data,
                                       extensions={"sni_hostname": host}, **kw)
            r.raise_for_status()
            return r
        except Exception as exc:
            last = exc
    if last is not None:
        raise last
    return None


def cooling(host):
    c = _cool.get(host)
    return c if c and c["until"] > time.time() else None


def throttled(host):
    """Detik tersisa masa tahan 429 untuk host ini (0 bila tidak ditahan)."""
    until = _throttle.get(host) or 0.0
    left = until - time.time()
    if left <= 0:
        _throttle.pop(host, None)
        return 0.0
    return left


def _retry_after_sec(resp):
    """Detik tunggu dari header Retry-After (angka detik atau tanggal HTTP); tanpa header -> THROTTLE_DEFAULT."""
    v = (resp.headers.get("retry-after") or "").strip() if resp is not None else ""
    sec = None
    if v:
        try:
            sec = float(v)
        except ValueError:
            try:
                from email.utils import parsedate_to_datetime
                sec = parsedate_to_datetime(v).timestamp() - time.time()
            except Exception:
                sec = None
    if sec is None:
        sec = THROTTLE_DEFAULT
    return max(THROTTLE_MIN, min(THROTTLE_MAX, sec))


def _no_answer(host):
    """Satu percobaan ke host tidak dijawab (timeout / koneksi gagal). Dihitung PER PERCOBAAN supaya permintaan paralel
    lain ke host yang sama langsung berhenti, bukan masing-masing menunggu 25 dtk x ulangan."""
    cs = _cool.setdefault(host, dict(n=0, until=0.0))
    cs["n"] += 1
    if cs["n"] >= COOL_AFTER:
        cs["until"] = time.time() + min(COOL_MAX, COOL_MIN * 2 ** min(6, cs["n"] - COOL_AFTER))


def _impersonated_sync(method, url, params, headers, json, data, timeout):
    from curl_cffi import requests as creq
    hdr = {k: v for k, v in (headers or {}).items() if k.lower() != "user-agent"}
    r = creq.request(method, url, params=params, headers=hdr or None, json=json, data=data, timeout=timeout or 25,
                     allow_redirects=True, impersonate="chrome")
    if r.status_code >= 400:
        raise HttpError(r.status_code, url)
    return r


async def _impersonated(method, url, params, headers, json, data, timeout):
    """Percobaan dengan sidik jari TLS Chrome (curl_cffi). Dijalankan di THREAD dengan sesi sinkron: AsyncSession
    curl_cffi memproses soket di event loop (di Windows terukur menahan server hingga 34 dtk)."""
    try:
        import curl_cffi  # noqa: F401
    except Exception:
        return None
    return await threads.net(_impersonated_sync, method, url, params, headers, json, data, timeout)


def _key(url, params=None):
    """Kunci pemutus = SUMBER DAYA yang diminta: host + path + query. Banyak API membedakan seri hanya lewat query
    (fredgraph.csv?id=..., datamapper?...). Dulu kuncinya tanpa query, sehingga satu seri yang tidak ada (404) mematikan
    SEMUA seri di path yang sama selama 6 jam."""
    p = urlparse(url)
    q = p.query
    if params:
        q = (q + "&" if q else "") + "&".join(f"{k}={params[k]}" for k in sorted(params))
    return p.netloc + p.path + ("?" + q if q else "")


# Jejak permintaan untuk menu THINKING (arus data server <-> sumber): host + path saja (TANPA query string, segmen panjang /
# mirip token disamarkan), status, durasi, ukuran. Hanya dibaca untuk tampilan; tidak memengaruhi permintaan.
RECENT = collections.deque(maxlen=160)
OPS = {"req": 0, "ok": 0, "fail": 0, "bytes": 0, "inflight": 0}
_REQ_T = collections.deque(maxlen=6000)


def _safe_path(url):
    p = urlparse(url)
    segs = ["…" if (len(x) > 28 or ":" in x or sum(ch.isdigit() for ch in x) > 12) else x for x in p.path.split("/")]
    path = "/".join(segs)
    return p.netloc, (path if len(path) <= 64 else path[:63] + "…")


SEEN_PAIRS = set()          # (host, modul peminta) yang pernah terjadi - peta sistem THINKING (dibatasi 4000 pasangan)


def caller(skip=("terminal.http", "terminal.snapshots")):
    """Modul terminal yang memulai permintaan ini (frame pertama di luar lapisan http), mis. "providers.yahoo". Hanya label
    untuk peta sistem THINKING; None bila tidak terlihat (permintaan di task terpisah)."""
    try:
        f = sys._getframe(1)
        for _ in range(40):
            if f is None:
                return None
            n = f.f_globals.get("__name__", "")
            if n.startswith("terminal.") and n not in skip:
                return n[9:]
            f = f.f_back
    except Exception:
        return None
    return None


def _note(url, r, t0, exc=None):
    try:
        host, path = _safe_path(url)
        mod = caller()
        ms = int((time.perf_counter() - t0) * 1000)
        if r is not None:
            st = getattr(r, "status_code", None)
            try:
                nb = len(r.content or b"")
            except Exception:
                nb = 0
            OPS["ok"] += 1
        else:
            st = _status(exc) or type(exc).__name__
            nb = 0
            OPS["fail"] += 1
        OPS["req"] += 1
        OPS["bytes"] += nb
        now = time.time()
        _REQ_T.append(now)
        RECENT.append(dict(t=round(now, 3), host=host, path=path, st=st, ms=ms, kb=round(nb / 1024, 1), mod=mod))
        if mod and len(SEEN_PAIRS) < 4000:
            SEEN_PAIRS.add((host, mod))
    except Exception:
        pass


def ops():
    """Ringkasan arus permintaan untuk menu THINKING."""
    now = time.time()
    return dict(OPS, req_min=sum(1 for t in _REQ_T if now - t <= 60), cache=len(_cache), rev=_rev["n"],
                cooling=sum(1 for c in _cool.values() if c["until"] > now), throttled=sum(1 for u in _throttle.values() if u > now),
                pool=dict(POOL), recent=list(RECENT)[-60:])


async def fetch(url, params=None, headers=None, retries=2, method="GET", json=None, data=None, timeout=None, quiet=False, ok_status=()):
    """GET/POST dengan retry (lihat _fetch) + jejak arus data untuk menu THINKING."""
    t0 = time.perf_counter()
    OPS["inflight"] += 1
    try:
        r = await _fetch(url, params=params, headers=headers, retries=retries, method=method, json=json, data=data, timeout=timeout,
                         quiet=quiet, ok_status=ok_status)
    except Exception as exc:
        _note(url, None, t0, exc)
        raise
    finally:
        OPS["inflight"] -= 1
    _note(url, r, t0)
    return r


async def _fetch(url, params=None, headers=None, retries=2, method="GET", json=None, data=None, timeout=None, quiet=False, ok_status=()):
    """GET/POST dengan retry. quiet=True: kegagalan tidak dicatat sebagai masalah host (dipakai saat mencoba beberapa URL kandidat).
    ok_status: kode non-2xx yang tetap dianggap berhasil (mis. 304 untuk permintaan bersyarat ETag/If-Modified-Since)."""
    host = urlparse(url).netloc
    ukey = _key(url, params)
    if health.is_disabled(ukey):
        raise HttpError(410, url + " (dinonaktifkan sementara)")
    c = cooling(host)
    if c:
        raise HttpError(503, f"{url} (host tidak menjawab, dijeda {int(c['until'] - time.time())} dtk)")
    th = throttled(host)
    if th:
        raise HttpError(429, f"{url} (dibatasi sumber, dicoba lagi dalam {int(th)} dtk)")
    t0 = time.time()
    if _doh_hosts.get(host, 0) > t0:          # host ini sebelumnya hanya bisa dijangkau lewat DoH
        try:
            r = await _via_doh(method, url, params, headers, json, data, timeout)
            if r is not None:
                health.host_ok(host, via="DoH")
                return r
        except Exception:
            _doh_hosts.pop(host, None)
    last = None
    limited = None
    for attempt in range(retries + 1):
        try:
            async with _sem(host):
                kw = {}
                if timeout:
                    kw["timeout"] = timeout
                r = await client().request(method, url, params=params, headers=headers, json=json, data=data, **kw)
            if r.status_code == 429 and 429 not in ok_status:
                limited = r                          # dihormati: tanpa pengulangan langsung (lihat _throttle)
                break
            if r.status_code in (500, 502, 503, 504) and attempt < retries:
                await asyncio.sleep(1.2 * (attempt + 1))
                continue
            if r.status_code in ok_status:
                health.host_ok(host)
                _strikes.pop(ukey, None)
                _cool.pop(host, None)
                return r
            r.raise_for_status()
            health.host_ok(host)
            _strikes.pop(ukey, None)
            _cool.pop(host, None)
            return r
        except Exception as exc:
            last = exc
            if isinstance(exc, httpx.PoolTimeout):
                _pool_timeout()                      # pool sendiri penuh/bocor: bila berulang klien diganti (ulangan memakai klien baru)
            if _status(exc) in _PERMANENT:
                break  # URL mati: retry tidak berguna
            if (_is_timeout(exc) or isinstance(exc, httpx.ConnectError)) and not _local_trouble(exc, t0):
                _no_answer(host)
                if cooling(host):
                    break  # host dijeda (sumber lain/cadangan dipakai pemanggil)
            if _is_timeout(exc) and attempt >= min(retries, 1):
                break  # timeout: paling banyak satu ulangan (tiap percobaan bisa 25 dtk)
            if attempt < retries:
                await asyncio.sleep(0.8 * (attempt + 1))
    if limited is not None:
        until = time.time() + _retry_after_sec(limited)
        _throttle[host] = until
        _strikes.pop(ukey, None)
        _cool.pop(host, None)
        exc = httpx.HTTPStatusError(f"HTTP 429 (dibatasi sumber, jeda {int(until - time.time())} dtk) untuk {url[:120]}",
                                    request=limited.request, response=limited)
        health.host_throttled(host, until, exc)
        raise exc
    # Percobaan terakhir: sidik jari TLS Chrome (hanya untuk penolakan anti-bot / koneksi diputus; BUKAN timeout -
    # server yang tidak menjawab tidak akan menjawab browser palsu juga, dan itu menambah 25 dtk tunggu lagi)
    st = _status(last)
    local = _local_trouble(last, t0)
    if isinstance(last, httpx.ConnectError) and not local:
        try:
            r = await _via_doh(method, url, params, headers, json, data, timeout)
            if r is not None:
                _doh_hosts[host] = time.time() + DOH_TTL
                _cool.pop(host, None)
                health.host_ok(host, via="DoH")
                return r
        except Exception:
            pass
    transport = isinstance(last, (httpx.ReadError, httpx.RemoteProtocolError, httpx.WriteError))
    if not local and (st in _IMPERSONATE_STATUS or transport):
        try:
            r = await _impersonated(method, url, params, headers, json, data, timeout)
            if r is not None:
                health.host_ok(host, via="tls-chrome")
                _strikes.pop(ukey, None)
                return r
        except Exception as exc:
            last = exc
            st = _status(exc) or st
    # Circuit breaker: URL yang terus 404/410/403 dinonaktifkan sementara agar tidak mengotori status dan membuang waktu.
    if st in _PERMANENT or st in (401, 403):
        n = _strikes[ukey] = _strikes.get(ukey, 0) + 1
        if n >= STRIKES_TO_DISABLE:
            health.disable(ukey, f"HTTP {st} berulang", 6 * 3600 if st in _PERMANENT else 3600)
            _strikes.pop(ukey, None)
    if quiet:
        pass
    elif local:
        health.host_local(host, last)    # dicatat, tetapi bukan "sumber bermasalah"
    else:
        health.host_fail(host, last, url)
    raise last


async def get_json(url, **kw):
    r = await fetch(url, **kw)
    return r.json()


def cover_others(bases, ok_base):
    """Satu host dari daftar host setara (mis. data-api.binance.vision / api.binance.com) berhasil: kegagalan host lain di
    daftar itu ditandai "ditutup cadangan" - datanya tetap ada, jadi tidak tampil di "Perlu perhatian" (dulu host cadangan
    yang sekali gagal - mis. diblokir DNS penyedia internet - tetap merah selamanya karena tidak pernah dicoba lagi)."""
    by = urlparse(ok_base).netloc
    for b in bases:
        if b != ok_base:
            health.cover(urlparse(b).netloc, by)


async def get_text(url, **kw):
    r = await fetch(url, **kw)
    return r.text


def _name(fn):
    return f"{fn.__module__.rsplit('.', 1)[-1]}.{fn.__name__}"


def _ckey(fn, key, args, kwargs):
    # Penting: kunci memuat modul. Sebelumnya hanya __qualname__, sehingga fiscal.overview()
    # dan rates.overview() berbagi satu entri cache dan saling menimpa hasil.
    return (key or f"{fn.__module__}.{fn.__qualname__}", args, tuple(sorted(kwargs.items())))


def _disk_key(k):
    return hashlib.sha1(repr(k).encode()).hexdigest()


def _changed(old, new):
    try:
        return bool(old != new)
    except Exception:
        return True


async def _disk_load(k):
    from . import store
    try:
        return await asyncio.to_thread(store.cache_get, _disk_key(k))
    except Exception:
        return None


def _prune_cache():
    if len(_cache) <= MAX_CACHE_KEYS:
        return
    drop = max(1, len(_cache) - MAX_CACHE_KEYS + MAX_CACHE_KEYS // 10)
    for k, _ in sorted(_cache.items(), key=lambda kv: kv[1][0])[:drop]:
        _cache.pop(k, None)
    if len(_locks) > MAX_LOCKS:
        for k in [k for k, lk in _locks.items() if not lk.locked()][: len(_locks) - MAX_LOCKS]:
            _locks.pop(k, None)


def _put(k, val, persist):
    old = _cache.get(k)
    ts = time.time()
    _cache[k] = (ts, val)
    _prune_cache()
    if old is None or _changed(old[1], val):
        bump()
    if persist:
        from . import store
        t = asyncio.get_running_loop().run_in_executor(None, store.cache_set, _disk_key(k), ts, val)
        _bg.add(t)
        t.add_done_callback(_bg.discard)


def background(aw):
    """Future latar untuk pola asyncio.wait_for(asyncio.shield(...)): pengambilan tetap selesai walau penunggu berhenti,
    dan error yang datang sesudah batas waktu tetap "diambil" (tidak muncul 'Task exception was never retrieved' di log)."""
    fut = asyncio.ensure_future(aw)
    fut.add_done_callback(lambda f: f.cancelled() or f.exception())
    return fut


def cached(ttl, key=None, stale_on_error=True, persist=False, stale_ok=None, force_floor=None):
    """Cache hasil coroutine.

    - Kunci cache menyertakan nama modul (bug tabrakan kunci sudah diperbaiki).
    - stale-while-revalidate: data kedaluwarsa tetap langsung dikembalikan sambil disegarkan di latar belakang
      (selama umurnya < stale_ok), sehingga pindah menu tidak menunggu sumber lambat.
    - persist=True: disimpan di SQLite sehingga data tetap ada setelah bot restart.
    - Jika sumber error, nilai lama (seberapa pun umurnya) dikembalikan.
    - force_floor: umur minimum (dtk) sebelum mode "segarkan paksa" boleh mengambil ulang dari sumber. Untuk sumber
      yang membatasi frekuensi (mis. kalender ForexFactory: 429 bila diminta beberapa kali dalam beberapa menit) -
      tanpa ini setiap snapshot yang memakainya mengambil ulang sumber bila umurnya > FORCE_MAX_AGE (30 dtk).
    """
    def deco(fn):
        name = _name(fn)
        max_stale = stale_ok if stale_ok is not None else (7 * 86400 if persist else ttl * 3)
        fresh_force = max(min(ttl, FORCE_MAX_AGE), min(ttl, force_floor or 0))

        async def _compute(k, a, kw, force=False):
            lock = _locks.setdefault(k, asyncio.Lock())
            async with lock:
                hit = _cache.get(k)
                if hit and time.time() - hit[0] < (fresh_force if force else ttl):
                    return hit[1]
                try:
                    val = await fn(*a, **kw)
                except Exception as exc:
                    health.func_fail(name, exc)
                    if stale_on_error and hit:
                        return hit[1]
                    raise
                health.func_ok(name)
                _put(k, val, persist)
                return val

        async def _refresh(k, a, kw):
            try:
                await _compute(k, a, kw)
            except Exception:
                pass
            finally:
                _inflight.discard(k)

        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            k = _ckey(fn, key, args, kwargs)
            now = time.time()
            hit = _cache.get(k)
            if hit is None and persist:
                disk = await _disk_load(k)
                if disk:
                    hit = _cache[k] = (disk[0], disk[1])
            if hit:
                age = now - hit[0]
                if _force.get():
                    if age < fresh_force:
                        return hit[1]
                    return await _compute(k, args, kwargs, force=True)
                if age < ttl:
                    return hit[1]
                if age < max_stale:
                    if k not in _inflight:
                        _inflight.add(k)
                        t = asyncio.create_task(_refresh(k, args, kwargs))
                        _bg.add(t)
                        t.add_done_callback(_bg.discard)
                    return hit[1]
            return await _compute(k, args, kwargs, force=_force.get())
        def peek(*args, **kwargs):
            """Nilai di cache memori (berapa pun umurnya) tanpa mengambil dari sumber; None bila belum pernah diambil."""
            hit = _cache.get(_ckey(fn, key, args, kwargs))
            return (hit[1], hit[0]) if hit else (None, None)
        wrapper._ttl = ttl
        wrapper.peek = peek
        return wrapper
    return deco


def clear_cache():
    _cache.clear()
    _inflight.clear()
