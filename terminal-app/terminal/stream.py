"""Dorongan REALTIME ke browser (Server-Sent Events, GET /api/stream).

Dulu browser bertanya ke server secara berkala (SQUAWK tiap 5 dtk, notifikasi tiap 8 dtk, Live Feed dashboard tiap 60 dtk),
jadi berita yang sudah masuk server baru tampil beberapa detik s.d. 1 menit kemudian. Kini setiap berita baru & notifikasi
langsung didorong ke semua browser yang terbuka (< 1 dtk; lewat Cloudflare Tunnel pun bekerja). Polling lama tetap ada
sebagai cadangan bila koneksi stream putus.

Jenis kejadian:
  news    - headline baru (dengan id, judul, sumber, waktu terbit, waktu terlihat terminal, prioritas)
  notify  - kejadian pusat notifikasi (sama dengan /api/notify/events)
Setiap kejadian punya id berurutan; browser yang tersambung ulang mengirim Last-Event-ID dan menerima yang terlewat.
"""
import asyncio
import collections
import json
import threading
import time

HEARTBEAT = 15          # detik: komentar ":" agar koneksi tidak dianggap diam (Cloudflare memutus setelah ±100 dtk)
REPLAY = 300            # kejadian terakhir yang disimpan untuk klien yang tersambung ulang
QMAX = 500

_lock = threading.Lock()
_recent = collections.deque(maxlen=REPLAY)
_subs = set()
_loop = None
_seq = [0]
_stats = dict(published=0, dropped=0, clients_total=0)


def bind(loop=None):
    """Dipanggil saat server start (event loop yang melayani /api/stream)."""
    global _loop
    _loop = loop or asyncio.get_running_loop()


_CLOSE = object()


def close_all():
    """Server berhenti: akhiri semua stream SEKARANG (tanpa ini penutupan server menunggu browser yang masih tersambung)."""
    loop = _loop

    def _go():
        for q in list(_subs):
            try:
                q.put_nowait(_CLOSE)
            except Exception:
                pass
    if loop is None or loop.is_closed():
        return
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if running is loop:
        _go()
    else:
        loop.call_soon_threadsafe(_go)


def _dispatch(ev):
    for q in list(_subs):
        if q.full():
            _stats["dropped"] += 1
            try:
                q.get_nowait()                        # klien lambat: buang yang tertua, jangan menahan yang lain
            except Exception:
                pass
        try:
            q.put_nowait(ev)
        except Exception:
            pass


def publish(kind, data):
    """Kirim kejadian ke semua browser. Aman dipanggil dari thread mana pun (jurnal sinyal berjalan di thread)."""
    with _lock:
        _seq[0] += 1
        ev = (_seq[0], kind, data, time.time())
        _recent.append(ev)
        _stats["published"] += 1
    loop = _loop
    if loop is None or not _subs:
        return ev[0]
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if running is loop:
        _dispatch(ev)
    elif not loop.is_closed():
        loop.call_soon_threadsafe(_dispatch, ev)
    return ev[0]


def _fmt(ev):
    sid, kind, data, _ = ev
    return f"id: {sid}\nevent: {kind}\ndata: {json.dumps(data, separators=(',', ':'), ensure_ascii=False, default=str)}\n\n"


async def sse(last_id=None, disconnected=None, heartbeat=HEARTBEAT):
    """Generator teks SSE untuk satu browser."""
    if _loop is None:
        bind()
    q = asyncio.Queue(maxsize=QMAX)
    _subs.add(q)
    _stats["clients_total"] += 1
    try:
        yield f"retry: 3000\n: tersambung {int(time.time())}\n\n"
        try:
            lid = int(last_id) if last_id not in (None, "") else None
        except ValueError:
            lid = None
        if lid is not None:
            with _lock:
                miss = [e for e in _recent if e[0] > lid]
            for e in miss:
                yield _fmt(e)
        while True:
            try:
                ev = await asyncio.wait_for(q.get(), heartbeat)
                if ev is _CLOSE:
                    break
                yield _fmt(ev)
            except asyncio.TimeoutError:
                if disconnected is not None and await disconnected():
                    break
                yield f": hb {int(time.time())}\n\n"
    finally:
        _subs.discard(q)


def status():
    return dict(clients=len(_subs), last_id=_seq[0], **_stats)


def reset():
    """Dipakai pengujian."""
    global _loop
    with _lock:
        _recent.clear()
        _seq[0] = 0
    _subs.clear()
    _loop = None
