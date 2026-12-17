"""Harga realtime menu CHART (per tick) -> browser lewat Server-Sent Events: GET /api/chart/stream?s=ID,ID,...

Sumber (gratis, tanpa API key), masing-masing SATU koneksi untuk semua pair yang sedang dibuka:
  Binance F  WebSocket aggTrade USDS-M Futures (fstream): setiap transaksi perpetual (tick asli bursa)
  Binance    WebSocket aggTrade Spot: sama, untuk pair spot (mode spot / cadangan perpetual)
  Pyth       stream Hermes (SSE): pembaruan harga forex & logam spot ±0,4 dtk
  Yahoo      polling chart API (bar 1 menit) tiap CHART_YAHOO_POLL dtk: futures CME/COMEX/NYMEX/CBOT/ICE (tertunda
             ±10 menit) & indeks cash. Pair futures terbalik (USDJPY = 1/6J) dibalik per bar sebelum dikirim.

Tick digabung per CHART_PUSH_MS (bawaan 100 ms) DAN per menit, sehingga high/low satu bar tidak pernah tercampur
dengan bar berikutnya (semua timeframe kelipatan 1 menit). Isi kiriman: [id, t_ms, open, high, low, close, volume, n].
Feed hanya berjalan selama ada chart yang membuka pair itu (+ masa tenggang CHART_LIVE_GRACE dtk).
"""
import asyncio
import json
import time
import traceback

from ..config import UA
from . import history, net, settings as C, symbols

_CLOSE = object()


class Client:
    __slots__ = ("syms", "q", "dropped")

    def __init__(self, syms):
        self.syms = set(syms)
        self.q = asyncio.Queue(maxsize=600)
        self.dropped = 0

    def put(self, item):
        if self.q.full():
            self.dropped += 1
            try:
                self.q.get_nowait()                 # browser lambat: buang kiriman tertua, jangan menahan yang lain
            except Exception:
                pass
        try:
            self.q.put_nowait(item)
        except Exception:
            pass


# ------------------------------------------------------------------------------------------------ feed dasar
class Feed:
    kind = "?"

    def __init__(self, hub):
        self.hub = hub
        self.want = {}                               # sid -> kode di sumber
        self.task = None
        self.changed = asyncio.Event()
        self.state = dict(connected=False, err=None, since=None, ticks=0, last=None)

    def set(self, want):
        if want == self.want:
            return
        old = self.want
        self.want = dict(want)
        self.on_change(old, self.want)
        self.changed.set()
        if self.want and (self.task is None or self.task.done()):
            self.task = asyncio.ensure_future(self._guard())

    def on_change(self, old, new):
        pass

    async def _guard(self):
        while True:
            try:
                await self.run()
                return
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.state.update(connected=False, err=f"{type(exc).__name__}: {str(exc)[:160]}")
                traceback.print_exc()
                await asyncio.sleep(5)

    async def wait_change(self, timeout=None):
        try:
            await asyncio.wait_for(self.changed.wait(), timeout)
            return True
        except asyncio.TimeoutError:
            return False

    def stop(self):
        if self.task is not None:
            self.task.cancel()
            self.task = None
        self.state["connected"] = False

    def status(self):
        return dict(self.state, pairs=len(self.want))


class BinanceFeed(Feed):
    """aggTrade Binance Spot / USDS-M Futures (isi pesan sama). Perubahan pair: pesan SUBSCRIBE/UNSUBSCRIBE di koneksi
    yang sama (tanpa putus)."""
    kind = "binance"

    def __init__(self, hub, kind="binance", hosts=None):
        super().__init__(hub)
        self.kind = kind
        self.hosts = list(hosts or C.BINANCE_WS)
        self.ws = None
        self.subs = set()                            # stream yang sudah dilanggan di koneksi aktif
        self.broken = False
        self.by_sym = {}
        self.msg_id = 0

    def streams(self):
        return {s.lower() + "@aggTrade" for s in self.want.values()}

    def on_change(self, old, new):
        self.by_sym = {}
        for sid, sym in new.items():
            self.by_sym.setdefault(sym.upper(), []).append(sid)
        self.reconcile()

    def reconcile(self):
        """Samakan langganan koneksi aktif dengan daftar pair terbaru (juga pair yang berubah saat koneksi dibuka)."""
        ws = self.ws
        if ws is None or not self.want:
            return
        want = self.streams()
        add, rem = sorted(want - self.subs), sorted(self.subs - want)
        self.subs = want
        for method, params in (("UNSUBSCRIBE", rem), ("SUBSCRIBE", add)):
            if params:
                self.msg_id += 1
                asyncio.ensure_future(self._send(ws, json.dumps({"method": method, "params": params, "id": self.msg_id})))

    async def _send(self, ws, text):
        try:
            await ws.send(text)
        except Exception:
            self.broken = True                       # koneksi bermasalah: dibuka ulang dengan daftar pair terbaru
            self.changed.set()

    def on_message(self, raw):
        msg = json.loads(raw)
        d = msg.get("data") if isinstance(msg, dict) and "data" in msg else msg
        if not isinstance(d, dict) or d.get("e") != "aggTrade":
            return
        sids = self.by_sym.get(d.get("s"))
        if not sids:
            return
        p, q, t = float(d["p"]), float(d["q"]), int(d["T"])
        self.state["ticks"] += 1
        self.state["last"] = t / 1000
        for sid in sids:
            self.hub.push(sid, t, p, p, p, p, q, 1)

    async def _reader(self, ws):
        async for raw in ws:
            try:
                self.on_message(raw)
            except (ValueError, KeyError, TypeError):
                pass

    async def _close_needed(self):
        """Selesai bila koneksi harus ditutup: tidak ada pair lagi, atau pengiriman SUBSCRIBE gagal."""
        while True:
            await self.changed.wait()
            self.changed.clear()
            if not self.want or self.broken:
                return

    async def run(self):
        import websockets
        hosts, hi, backoff = list(self.hosts), 0, 2
        while True:
            if not self.want:
                self.changed.clear()
                self.state["connected"] = False
                await self.changed.wait()
                continue
            self.changed.clear()
            streams = self.streams()
            url = f"{hosts[hi]}/stream?streams=" + "/".join(sorted(streams))
            closed_by_server = False
            try:
                async with websockets.connect(url, max_size=2 ** 22, open_timeout=15, ping_interval=20, ping_timeout=40,
                                              close_timeout=3, compression=None) as ws:
                    self.ws, self.subs, self.broken = ws, streams, False
                    self.reconcile()                 # pair yang berubah selama handshake ikut dilanggan
                    self.state.update(connected=True, err=None, since=time.time(), host=hosts[hi])
                    backoff = 2
                    reader = asyncio.ensure_future(self._reader(ws))
                    stop = asyncio.ensure_future(self._close_needed())
                    try:
                        done, _ = await asyncio.wait({reader, stop}, return_when=asyncio.FIRST_COMPLETED)
                    finally:                         # juga saat feed dihentikan: tidak ada task yatim
                        for t in (reader, stop):
                            if not t.done():
                                t.cancel()
                    if reader in done and not reader.cancelled():
                        if reader.exception() is not None:
                            raise reader.exception()
                        closed_by_server = True
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.state.update(connected=False, err=f"{type(exc).__name__}: {str(exc)[:160]}")
                hi = (hi + 1) % len(hosts)
                await self.wait_change(backoff)
                backoff = min(60, backoff * 2)
            finally:
                self.ws, self.subs = None, set()
                self.state["connected"] = False
            if closed_by_server:
                await self.wait_change(1)            # server menutup koneksi (mis. batas 24 jam): sambung lagi tanpa membanjiri


class PythFeed(Feed):
    """Stream Hermes Pyth (SSE). Daftar pair berubah -> koneksi dibuka ulang dengan daftar baru."""
    kind = "pyth"

    def __init__(self, hub):
        super().__init__(hub)
        self.by_fid = {}

    def on_change(self, old, new):
        self.by_fid = {}
        for sid, fid in new.items():
            if fid:
                self.by_fid.setdefault(str(fid).lower().removeprefix("0x"), []).append(sid)

    def on_data(self, text):
        d = json.loads(text)
        for p in (d.get("parsed") or []) if isinstance(d, dict) else []:
            sids = self.by_fid.get(str(p.get("id") or "").lower().removeprefix("0x"))
            pr = p.get("price") or {}
            if not sids or pr.get("price") is None:
                continue
            price = int(pr["price"]) * 10.0 ** int(pr.get("expo") or 0)
            t = int(pr.get("publish_time") or time.time()) * 1000
            if price <= 0:
                continue
            self.state["ticks"] += 1
            self.state["last"] = t / 1000
            for sid in sids:
                self.hub.push(sid, t, price, price, price, price, 0.0, 1)

    async def _read(self, ids):
        import httpx
        params = [("ids[]", i) for i in ids] + [("parsed", "true"), ("encoding", "hex"), ("ignore_invalid_price_ids", "true")]
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, read=120.0), headers={"User-Agent": UA, "Accept": "text/event-stream"}) as cl:
            async with cl.stream("GET", C.PYTH_HERMES + "/v2/updates/price/stream", params=params) as r:
                r.raise_for_status()
                self.state.update(connected=True, err=None, since=time.time())
                async for line in r.aiter_lines():
                    if line.startswith("data:"):
                        try:
                            self.on_data(line[5:].strip())
                        except (ValueError, KeyError, TypeError):
                            pass

    async def run(self):
        backoff = 2
        while True:
            if not self.want:
                self.changed.clear()
                self.state["connected"] = False
                await self.changed.wait()
                continue
            self.changed.clear()
            ids = sorted({str(f).lower().removeprefix("0x") for f in self.want.values() if f})
            if not ids:
                await self.changed.wait()
                continue
            reader = asyncio.ensure_future(self._read(ids))
            chg = asyncio.ensure_future(self.changed.wait())
            try:
                done, _ = await asyncio.wait({reader, chg}, return_when=asyncio.FIRST_COMPLETED)
            finally:                                 # pair berubah -> stream lama ditutup; feed dihentikan -> keduanya
                for t in (reader, chg):
                    if not t.done():
                        t.cancel()
            if chg in done:                          # daftar pair berubah: buka ulang dengan daftar baru
                backoff = 2
                continue
            exc = reader.exception() if not reader.cancelled() else None
            self.state["connected"] = False
            if exc is not None:
                import httpx
                quiet = isinstance(exc, httpx.ReadTimeout)   # pasar tutup (akhir pekan): tidak ada data = bukan error
                if not quiet:
                    self.state["err"] = f"{type(exc).__name__}: {str(exc)[:160]}"
                await self.wait_change(1 if quiet else backoff)
                backoff = 2 if quiet else min(60, backoff * 2)
            else:
                await self.wait_change(1)            # Hermes menutup stream (maks. 24 jam): sambung lagi


class YahooFeed(Feed):
    """Polling bar 1 menit Yahoo. Setiap bar baru/berubah dikirim dengan open/high/low/close-nya sendiri (high/low di
    antara dua polling tidak hilang). Volume tidak dikirim (bar berjalan Yahoo kumulatif); dilengkapi saat bar tutup."""
    kind = "yahoo"

    def __init__(self, hub):
        super().__init__(hub)
        self.seen = {}                               # sid -> waktu bar 1m terakhir yang sudah dikirim

    def on_change(self, old, new):
        for sid in list(self.seen):
            if sid not in new:
                self.seen.pop(sid, None)

    def emit(self, sid, res, inv=False):
        rows = history.parse_yahoo(res)
        if inv:
            rows = history.invert(rows)
        if not rows:
            return 0
        last = self.seen.get(sid)
        new = [r for r in rows if r[0] >= last] if last is not None else rows[-1:]
        for t, o, h, l, c, _v in new:
            self.hub.push(sid, t * 1000, o, h, l, c, 0.0, 1)
        self.seen[sid] = rows[-1][0]
        self.state["ticks"] += len(new)
        self.state["last"] = rows[-1][0]
        return len(new)

    async def run(self):
        while True:
            if not self.want:
                self.changed.clear()
                self.state["connected"] = False
                await self.changed.wait()
                continue
            self.changed.clear()
            items = list(self.want.items())
            ok = 0
            for sid, ysym in items:
                inv = ysym.startswith("1/")                  # pair futures terbalik (USDJPY = 1/6J)
                try:
                    self.emit(sid, await net.yahoo_chart(ysym[2:] if inv else ysym, {"interval": "1m", "range": "1d"}, timeout=15), inv)
                    ok += 1
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    self.state["err"] = f"{type(exc).__name__}: {str(exc)[:160]}"
            if ok:
                self.state.update(connected=True, err=None, since=self.state.get("since") or time.time())
            await self.wait_change(max(C.YAHOO_POLL, 2.5 * len(items)))


# ------------------------------------------------------------------------------------------------ hub
class Hub:
    def __init__(self):
        self.clients = set()
        self.pending = {}                            # sid -> [[menit, t_ms, o, h, l, c, v, n], ...]
        self.last = {}                               # sid -> (t_ms, harga)
        self.route = {}                              # sid -> (jenis feed, kode di sumber)
        self.keep = {}                               # sid -> masa tenggang (feed tetap jalan sesudah chart ditutup)
        self.feeds = None
        self.loop = None
        self.flusher = None
        self.stats = dict(pushed=0, stale=0, sent=0, clients_total=0)

    def _ensure(self):
        loop = asyncio.get_running_loop()
        if self.loop is not loop or self.feeds is None:
            self.loop = loop
            self.feeds = {"binancef": BinanceFeed(self, "binancef", C.BINANCE_FWS), "binance": BinanceFeed(self),
                          "pyth": PythFeed(self), "yahoo": YahooFeed(self)}

    async def resolve(self, sids):
        out = []
        for sid in sids:
            entry = await symbols.get(sid)
            if entry is None:
                continue
            kind, ref = history.source_of(entry)
            if kind == "pyth" and not ref:
                continue
            if kind == "yahoo" and entry.get("inv") and entry["src"] == "yahoo":
                ref = "1/" + ref
            self.route[sid] = (kind, ref)
            out.append(sid)
        return out

    async def add(self, sids):
        self._ensure()
        if len(self.clients) >= C.MAX_CLIENTS:
            raise RuntimeError("terlalu banyak koneksi chart realtime")
        ok = await self.resolve(list(dict.fromkeys(sids))[:C.MAX_STREAM_SYMS])
        c = Client(ok)
        self.clients.add(c)
        self.stats["clients_total"] += 1
        self.sync()
        if self.flusher is None or self.flusher.done():
            self.flusher = asyncio.ensure_future(self._flush_loop())
        return c

    def remove(self, c):
        self.clients.discard(c)
        now = time.time()
        for sid in c.syms:
            if not any(sid in x.syms for x in self.clients):
                self.keep[sid] = now + C.LIVE_GRACE
        self.sync()
        if self.loop is not None and C.LIVE_GRACE:
            self.loop.call_later(C.LIVE_GRACE + 1, self._sync_safe)

    def _sync_safe(self):
        try:
            self.sync()
        except Exception:
            traceback.print_exc()

    def wanted(self):
        now = time.time()
        w = set()
        for c in self.clients:
            w |= c.syms
        for sid, until in list(self.keep.items()):
            if until > now:
                w.add(sid)
            else:
                self.keep.pop(sid, None)
        return w

    def sync(self):
        if self.feeds is None:
            return
        per = {k: {} for k in self.feeds}
        for sid in self.wanted():
            kind, ref = self.route.get(sid, (None, None))
            if kind in per:
                per[kind][sid] = ref
        for k, f in self.feeds.items():
            f.set(per[k] if C.LIVE else {})

    def push(self, sid, t, o, h, l, c, v=0.0, n=1):
        """Satu tick (atau bar 1 menit Yahoo) masuk. Digabung per menit sampai kiriman berikutnya.
        Antrean per pair: [menit, t_ms terakhir, open, high, low, close, volume, jumlah tick].
        Tick yang lebih tua dari tick terakhir pair itu dibuang: harga lama tidak boleh menimpa close terbaru."""
        t = int(t)
        prev = self.last.get(sid)
        if prev and t < prev[0]:
            self.stats["stale"] += 1
            return False
        m = t // 60000
        lst = self.pending.setdefault(sid, [])
        if lst and lst[-1][0] == m:
            a = lst[-1]
            a[1] = t
            if h > a[3]:
                a[3] = h
            if l < a[4]:
                a[4] = l
            a[5] = c
            a[6] += v
            a[7] += n
        else:
            lst.append([m, t, o, h, l, c, v, n])
        self.last[sid] = (t, c)
        self.stats["pushed"] += 1
        return True

    def flush(self):
        if not self.pending:
            return 0
        batch, self.pending = self.pending, {}
        sent = 0
        for cl in list(self.clients):
            # item ke browser: [sid, t_ms, open, high, low, close, volume, jumlah tick] — sama dengan snapshot()
            items = [[sid, a[1], a[2], a[3], a[4], a[5], round(a[6], 8), a[7]]
                     for sid in cl.syms if sid in batch for a in batch[sid]]
            if items:
                cl.put(items)
                sent += 1
        self.stats["sent"] += sent
        return sent

    async def _flush_loop(self):
        while self.clients or self.pending:
            await asyncio.sleep(C.PUSH_MS / 1000)
            try:
                self.flush()
            except Exception:
                traceback.print_exc()

    def snapshot(self, c):
        return [[sid, t, p, p, p, p, 0.0, 0] for sid in c.syms for t, p in [self.last.get(sid) or (None, None)] if t]

    def status(self):
        fs = {k: f.status() for k, f in (self.feeds or {}).items()}
        return dict(clients=len(self.clients), feeds=fs, pairs=sorted(self.wanted()), **self.stats)

    def feed_state(self, c):
        """Status singkat per pair untuk browser: sumber, tersambung, umur tick terakhir."""
        out = {}
        now = time.time()
        for sid in c.syms:
            kind, _ = self.route.get(sid, (None, None))
            f = (self.feeds or {}).get(kind)
            t = (self.last.get(sid) or (None,))[0]
            out[sid] = dict(src=kind, ok=bool(f and f.state.get("connected")), age=round(now - t / 1000, 1) if t else None,
                            live=C.LIVE)
        return out

    def close_all(self):
        for c in list(self.clients):
            c.put(_CLOSE)
        for f in (self.feeds or {}).values():
            f.stop()

    def reset(self):
        self.close_all()
        self.__init__()


hub = Hub()


def _fmt(event, data):
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def sse(sids, disconnected=None, heartbeat=15):
    """Generator teks SSE untuk satu browser (semua chart di halaman itu memakai satu koneksi)."""
    c = await hub.add(sids)
    try:
        yield "retry: 2000\n: tersambung\n\n"
        yield _fmt("st", hub.feed_state(c))
        snap = hub.snapshot(c)
        if snap:
            yield _fmt("t", snap)
        last_st = time.time()
        while True:
            try:
                item = await asyncio.wait_for(c.q.get(), heartbeat)
                if item is _CLOSE:
                    break
                yield _fmt("t", item)
                if time.time() - last_st > heartbeat:
                    last_st = time.time()
                    yield _fmt("st", hub.feed_state(c))
            except asyncio.TimeoutError:
                if disconnected is not None and await disconnected():
                    break
                last_st = time.time()
                yield ": hb\n\n" + _fmt("st", hub.feed_state(c))
    finally:
        hub.remove(c)
