"""Satu terminal = satu agent. Dijalankan oleh start.bat:

  python -m terminal.agents.run news
  python -m terminal.agents.run technical
  python -m terminal.agents.run fundamental
  python -m terminal.agents.run volume
  python -m terminal.agents.run quant
  python -m terminal.agents.run febrian

Setiap agent memperbarui status di bus (dibaca menu THINKING) dan mencetak baris status di terminalnya sendiri.
Agent FEBRIAN (pengontrol) punya jendela sendiri (baris 3, kolom 1 grid); server & Cloudflare ada di jendela
TERMINAL SERVER (UTAMA). Lihat terminal/layout.py.
"""
import asyncio
import os
import sys
import time
import traceback

from . import bus
from .bus import META, IDS
from .. import layout


def _say(agent, line):
    # Tanpa emoji: font konsol Windows (Consolas/Raster) menampilkannya sebagai kotak kosong.
    a = META[agent]
    print(f"{time.strftime('%H:%M:%S')} {a['name']} - {line}", flush=True)


async def _news():
    from terminal.providers import news
    from terminal.analytics import catalyst
    bus.update("news", "work", activity="merangkum feed berita & katalis", task="news/catalyst")
    if bus.INPROC:
        # Satu terminal: feed diperbarui server tiap 90 dtk (server._news_job). Agent hanya merangkum - dulu agent ini
        # mengunduh 42 feed SENDIRI tiap ±6 dtk (±7 permintaan/detik), memicu pembatasan & "sumber bermasalah".
        if not news._items:
            news.load_cached()
    else:
        await news.refresh()
    cats = await catalyst.build_async()
    n = len(getattr(news, "_items", []) or [])
    # konteks dunia (globe, maritim, pesawat, siber, pelabuhan) + kejadian mendadak dari berita cepat
    from terminal.analytics import world as WD, shocks as SH
    w = await WD.snapshot()
    evs = w.get("shocks") or []
    bus.update("news", "ok", activity=f"{n} berita · {len(cats or [])} katalis · {len(evs)} kejadian mendadak 12 jam", task=None, progress=1.0)
    bus.log("news", f"feed diperbarui: {n} berita, {len(cats or [])} katalis, {len(evs)} kejadian mendadak")
    await _shock_trigger(evs)
    await _hotspot_log()
    bus.pulse("news", "fundamental", "data", "feed berita, katalis & konteks dunia")
    bus.pulse("news", "febrian", "data", "ringkasan berita")


_SEEN_SHOCK = {}


async def _shock_trigger(evs):
    """Kejadian BARU (belum pernah dilihat) -> catat di log agent; bila memengaruhi pair aktif -> runner menganalisa ulang
    pair itu segera, sehingga penahan entry & skor SHOCK di menu SIGNAL langsung berlaku."""
    from terminal.analytics import shocks as SH
    from terminal.signals import control, runner
    now = time.time()
    for k in [k for k, t in _SEEN_SHOCK.items() if now - t > 24 * 3600]:
        _SEEN_SHOCK.pop(k, None)
    c = control.get()
    for e in evs:
        key = (e["type"], e["place"], int(e["ts"]) // 60)
        if key in _SEEN_SHOCK:
            continue
        _SEEN_SHOCK[key] = now
        fresh = now - e["ts"] < 3 * 3600
        hit = []
        for sym in c["pairs"]:
            a = SH.for_asset(sym, [e], now=now, mode=c["mode"])
            if a and abs(a["score"]) >= 0.05:
                hit.append((sym, "↑" if a["score"] > 0 else "↓"))
        lvl = "warn" if e["sev"] == "CRIT" and fresh else "info"
        bus.log("news", f"KEJADIAN {e['type']} {e['sev']} {e['place'] or ''} ({len(e['sources'])} sumber): {e['title'][:110]}"
                + (f" -> pair terdampak: {', '.join(f'{s} {d}' for s, d in hit)}" if hit else " -> tidak memengaruhi pair aktif"), level=lvl)
        if hit and fresh:
            woke = runner.wake([s for s, _ in hit], reason=f"{e['type']}: {e['title'][:80]}")
            if woke:
                bus.pulse("news", "technical", "request", "analisa ulang: " + ", ".join(woke))
                bus.log("febrian", f"kejadian {e['type']} -> analisa ulang segera: {', '.join(woke)}")


_HOT_LV = {}
_HOT_ORDER = {"NORMAL": 0, "ELEVATED": 1, "HIGH": 2, "CRITICAL": 3}


def hotspot_changes(rank, prev):
    """Perubahan level zona HOTSPOT dibanding pengamatan sebelumnya -> [(zona, level_lama, level_baru)].
    Pengamatan pertama hanya melaporkan zona yang sudah HIGH/CRITICAL (bukan banjir log saat start)."""
    out = []
    for z in rank:
        cur, old = z["level"], prev.get(z["id"])
        if old is None:
            if _HOT_ORDER[cur] >= 2:
                out.append((z, None, cur))
        elif cur != old:
            out.append((z, old, cur))
    return out


async def _hotspot_log():
    """Indeks HOTSPOT pasar (zona yang beritanya berpotensi mengguncang pasar; dipakai webcam AUTO): zona yang naik / turun
    level dicatat di log agent BERITA (menu THINKING). Hanya informasi - TIDAK mengubah keputusan sinyal."""
    from terminal.analytics import hotspots
    try:
        rank = await hotspots.ranking()
    except Exception:
        return
    for z, old, cur in hotspot_changes(rank, _HOT_LV):
        top = (z["drivers"][0]["title"] if z["drivers"] else (z["shocks"][0]["title"] if z["shocks"] else ""))[:90]
        imp = ", ".join(f"{a} {'↑' if v > 0 else '↓'}" for a, v in (z.get("impact") or [])[:3])
        if old is None or _HOT_ORDER[cur] > _HOT_ORDER[old]:
            bus.log("news", f"HOTSPOT {z['name']}: {old + ' -> ' if old else ''}{cur} (skor {z['score']:.0f}"
                    + (", berita melonjak" if z.get("trending") else "") + ")" + (f" · {top}" if top else "")
                    + (f" · dampak: {imp}" if imp else "") + " · webcam AUTO mengikuti zona ini",
                    level="warn" if cur == "CRITICAL" else "info")
        else:
            bus.log("news", f"HOTSPOT {z['name']} mereda: {old} -> {cur} (skor {z['score']:.0f})")
    for z in rank:
        _HOT_LV[z["id"]] = z["level"]


async def _technical():
    from terminal.signals import runner, control, service
    from terminal import snapshots as S
    c = control.get()
    res = runner.RESULTS
    if not c["pairs"]:
        bus.update("technical", "idle", activity="belum ada pair dipilih")
        return
    sym = c["pairs"][0]
    r = res.get(sym)
    if r and (r.get("mode") != c["mode"] or bool(r.get("be")) != bool(c["be"])):
        r = None
    if r is None and time.time() - _own.get(("technical", sym, c["mode"]), 0) < OWN_EVERY:
        bus.update("technical", "idle", activity=f"menunggu analisa runner {sym}")
        return
    if r is None:
        # Hanya bila runner sinyal belum menganalisa pair ini (mis. SINYAL OFF): sendiri, maks. sekali per OWN_EVERY.
        _own[("technical", sym, c["mode"])] = time.time()
        bus.update("technical", "work", activity=f"analisa teknikal {sym}", task=f"{sym} {c['mode']}")
        try:
            payload = await asyncio.wait_for(service.analyze(sym, c["mode"], c["be"], new_ok=control.is_on), 120)
            res[sym] = payload
            r = payload
        except Exception as exc:
            bus.update("technical", "error", activity=f"gagal analisa {sym}: {str(exc)[:120]}")
            return
    v = r.get("votes") or {}
    bus.update("technical", "ok", activity=f"{sym}: {v.get('method_bull', 0)} bullish / {v.get('method_bear', 0)} bearish (metode)", task=None, progress=1.0)
    bus.log("technical", f"{sym} {c['mode']}: {v.get('bull', 0)} keluarga bullish, {v.get('bear', 0)} bearish")
    bus.pulse("technical", "volume", "data", f"hipotesis {sym}")
    bus.pulse("technical", "febrian", "data", f"analisa teknikal {sym}")


async def _fundamental():
    from terminal.signals import fundamental, control
    c = control.get()
    if not c["pairs"]:
        bus.update("fundamental", "idle", activity="belum ada pair dipilih")
        return
    sym = c["pairs"][0]
    from terminal.signals import runner
    r = runner.RESULTS.get(sym) or {}
    f = ((r.get("layers") or {}).get("fundamental")) if r.get("mode") == c["mode"] else None
    if f is None:
        # hasil runner belum ada: hitung sendiri, maks. sekali per OWN_EVERY (dulu tiap 45 dtk, di proses server)
        key = ("fundamental", sym, c["mode"])
        if time.time() - _own.get(key, 0) < OWN_EVERY:
            bus.update("fundamental", "idle", activity=f"menunggu analisa runner {sym}")
            return
        _own[key] = time.time()
        bus.update("fundamental", "work", activity=f"menyaring fundamental {sym}", task=sym)
        f = await fundamental.gather(sym, c["mode"])
    score = (f or {}).get("score", 0.0)
    conf = (f or {}).get("conf", 0.0)
    ev = [d for d in (f or {}).get("drivers") or [] if d.get("key") in ("shock", "world")]
    extra = " · " + " · ".join(f"{d['key'].upper()} {d['score']:+.2f}" for d in ev) if ev else ""
    bus.update("fundamental", "ok", activity=f"{sym}: skor {score:+.2f} (cakupan {conf*100:.0f}%){extra}", task=None, progress=1.0)
    bus.log("fundamental", f"{sym}: skor fundamental {score:+.2f}, kepercayaan {conf:.2f}" + "".join(f"; {d['key'].upper()} {d['score']:+.2f}: {d['text'][:120]}" for d in ev))
    if (f or {}).get("block"):
        bus.log("fundamental", f"{sym}: entry ditahan — {f['block'][:160]}", level="warn")
    bus.pulse("fundamental", "quant", "data", "filter fundamental")
    bus.pulse("fundamental", "febrian", "data", f"fundamental {sym} {score:+.2f}")


async def _volume():
    from terminal.signals import runner, control
    c = control.get()
    r = runner.RESULTS.get(c["pairs"][0]) if c["pairs"] else None
    if not r:
        bus.update("volume", "idle", activity="menunggu hasil analisa teknikal")
        return
    prof = ((r.get("layers") or {}).get("profile") or {})
    poc, vah, val = prof.get("poc"), prof.get("vah"), prof.get("val")
    bus.update("volume", "work", activity="validasi volume profile & level likuiditas", task=r.get("symbol"))
    await asyncio.sleep(0.2)
    bus.update("volume", "ok", activity=f"{r.get('symbol')}: POC {poc} · VAH {vah} · VAL {val}", task=None, progress=1.0)
    bus.log("volume", f"level {r.get('symbol')}: POC {poc}, VAH {vah}, VAL {val}")
    bus.pulse("volume", "quant", "data", "validasi level")
    bus.pulse("volume", "febrian", "data", "level volume/likuiditas")


async def _quant():
    from terminal.signals import runner, control, learn
    c = control.get()
    r = runner.RESULTS.get(c["pairs"][0]) if c["pairs"] else None
    if not r:
        bus.update("quant", "idle", activity="menunggu data teknikal + volume")
        return
    q = ((r.get("layers") or {}).get("quant") or {})
    reg = (q.get("regime") or {}).get("label")
    bus.update("quant", "work", activity="menghitung probabilitas & rezim", task=r.get("symbol"))
    lv = learn.verdict(dict(r, signal=r.get("signal"), mode=r.get("mode")), r.get("symbol"))
    bus.update("quant", "ok", activity=f"{r.get('symbol')}: rezim {reg} · p(TP1) {q.get('p_tp1')} · EV {q.get('ev')}R", task=None, progress=1.0)
    bus.log("quant", f"{r.get('symbol')}: rezim {reg}, p(TP1)={q.get('p_tp1')}, EV={q.get('ev')}R, pengalaman={'menolak' if lv['block'] else (lv['note'] or 'netral')}")
    bus.pulse("quant", "febrian", "data", "konfirmasi kuantitatif")


async def _febrian():
    from terminal.signals import runner, control
    from terminal.agents import bus as B
    c = control.get()
    st = B.state()
    alive = st.get("active") or []
    for a in ("news", "technical", "fundamental", "volume", "quant"):
        if a not in alive:
            B.pulse("febrian", a, "request", "aktifkan agent")
    rows = []
    for sym in c["pairs"][:8]:
        r = runner.RESULTS.get(sym)
        if r and r.get("mode") == c["mode"]:
            rows.append(f"{sym}:{r.get('signal')}")
    decisions = [x for x in rows if not x.endswith("WAIT")]
    txt = f"{len(decisions)} sinyal aktif dari {len(rows)} pair" if rows else "menunggu analisa agent"
    bus.update("febrian", "work", activity=txt, task="orchestrasi agent", progress=min(1.0, len(alive) / 6))
    for a in ("technical", "fundamental", "volume", "quant"):
        if a in alive:
            B.pulse("febrian", a, "request", "minta konfirmasi")
    bus.log("febrian", f"status agent: {len(alive)}/6 hidup · {txt}")
    if rows:
        bus.log("febrian", "posisi: " + ", ".join(rows[:8]))
    bus.update("febrian", "ok", activity=txt, task=None, progress=1.0)


TASKS = dict(news=_news, technical=_technical, fundamental=_fundamental, volume=_volume, quant=_quant, febrian=_febrian)


async def main(agent):
    if agent not in META:
        print("Agent tidak dikenal. Pilih: " + ", ".join(IDS), flush=True)
        return 2
    layout.set_console_title(layout.AGENT_TITLES.get(agent, agent.upper()))
    bus.update(agent, "work", activity="memulai", pid=os.getpid())
    _say(agent, "siap")
    try:
        while True:
            try:
                await TASKS[agent]()
            except NotImplementedError:
                bus.update(agent, "idle", activity="menunggu")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                bus.update(agent, "error", activity=f"{type(exc).__name__}: {str(exc)[:140]}")
                bus.log(agent, f"error: {type(exc).__name__}: {exc}", level="error")
                traceback.print_exc()
            _say(agent, bus.state()["agents"][agent].get("activity") or "—")
            await asyncio.sleep(6 if agent != "febrian" else 4)
    except KeyboardInterrupt:
        pass
    finally:
        bus.update(agent, "off", activity="terminal ditutup")
    return 0


# Agent memakai hasil analisa runner sinyal; analisa sendiri (bila runner belum punya hasil) paling sering sekali per ini.
OWN_EVERY = 600
_own = {}
# Jeda antar putaran tiap agent pada mode SATU TERMINAL (detik). Tugas ringan; analisa berat dikerjakan runner sinyal.
INTERVAL = dict(news=30, technical=10, fundamental=45, volume=10, quant=10, febrian=8)


async def run_all(log=None):
    """Jalankan ke-6 agent di dalam proses server (satu terminal). Berbagi hasil analisa, berita & cache dengan server."""
    bus.INPROC = True

    async def one(agent):
        bus.update(agent, "work", activity="memulai", pid=os.getpid())
        await asyncio.sleep(IDS.index(agent) * 1.5)          # mulai bergiliran, tidak serentak
        while True:
            try:
                await TASKS[agent]()
            except NotImplementedError:
                bus.update(agent, "idle", activity="menunggu")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                bus.update(agent, "error", activity=f"{type(exc).__name__}: {str(exc)[:140]}")
                bus.log(agent, f"error: {type(exc).__name__}: {exc}", level="error")
            await asyncio.sleep(INTERVAL.get(agent, 10))

    async def flusher():
        while True:
            await asyncio.sleep(bus.SAVE_EVERY)
            await asyncio.to_thread(bus.flush)
    try:
        await asyncio.gather(flusher(), *(one(a) for a in IDS))
    finally:
        for a in IDS:
            bus.update(a, "off", activity="terminal ditutup")
        bus.flush()


def cli():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    agent = (sys.argv[1] if len(sys.argv) > 1 else "febrian").strip().lower()
    try:
        return asyncio.run(main(agent))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(cli() or 0)