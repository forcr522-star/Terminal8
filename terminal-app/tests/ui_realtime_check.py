"""Uji UJUNG-KE-UJUNG berita realtime di Chromium: berita masuk server -> tampil di layar, diukur dalam milidetik.

Server terminal SUNGGUHAN (uvicorn, dunia tiruan, tanpa internet) dijalankan di proses ini; headline disuntikkan langsung ke
feed berita server (seperti saat Bluesky Jetstream / RSS / kalender menerima berita), lalu diukur kapan muncul di:
  - menu MARKET INTELLIGENCE -> SQUAWK
  - DASHBOARD -> Live Feed
  - kartu notifikasi (pusat notifikasi aktif)
Juga: bila stream realtime diblokir, polling cadangan tetap mengantar berita.

    python tests/ui_realtime_check.py
"""
import asyncio
import os
import socket
import sys
import tempfile
import threading
import time

os.environ.setdefault("DB_PATH", os.path.join(tempfile.mkdtemp(), "rt.db"))
os.environ.setdefault("DEV_NO_AUTH", "1")
os.environ.setdefault("LLM_ENABLED", "0")
os.environ["SIGNAL_RUNNER"] = "0"
os.environ["HEATMAP_COLLECTOR"] = "0"
os.environ["BSKY_STREAM"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pytest  # noqa: E402
import uvicorn  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import mockworld  # noqa: E402

mp = pytest.MonkeyPatch()
mockworld.install(mp)
from terminal import server, stream  # noqa: E402
from terminal.providers import news  # noqa: E402

ok = []


def check(name, cond, info=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, info)


with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
srv = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=PORT, log_level="warning", loop="asyncio"))
threading.Thread(target=srv.run, daemon=True).start()
while not srv.started:
    time.sleep(0.05)
BASE = f"http://127.0.0.1:{PORT}"


def inject(title, source="FinancialJuice", feed="FinancialJuice"):
    """Seperti sumber cepat menerima headline: masuk feed server (di event loop server). Mengembalikan waktu (ms epoch)."""
    t = time.time() * 1000
    stream._loop.call_soon_threadsafe(news.ingest, [dict(title=title, source=source, link="#", ts=int(time.time()), summary="", hints=["MARKETS"], feed=feed)])
    return t


WATCH = """(txt)=>{window.__seen=window.__seen||{};const mark=()=>{if(!window.__seen[txt]&&document.body.innerText.includes(txt))window.__seen[txt]=Date.now()};
  new MutationObserver(mark).observe(document.body,{childList:true,subtree:true,characterData:true});mark()}"""
SEEN = "(txt)=>(window.__seen||{})[txt]||null"

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
    ctx = b.new_context(viewport={"width": 1600, "height": 950})
    ctx.grant_permissions(["notifications"], origin=BASE)
    ctx.route("https://www.youtube.com/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=""))
    errs = []
    # halaman 1: SQUAWK
    sq = ctx.new_page()
    sq.on("pageerror", lambda e: errs.append(str(e)))
    sq.goto(BASE + "/#intel"); sq.wait_for_timeout(2500)
    if sq.locator(".sq-list").count() == 0:
        sq.locator(".tabs button", has_text="Squawk").click(); sq.wait_for_timeout(1500)
    # halaman 2: DASHBOARD dengan notifikasi aktif (headline cepat)
    db = ctx.new_page()
    db.on("pageerror", lambda e: errs.append(str(e)))
    db.goto(BASE + "/#dashboard"); db.wait_for_timeout(500)
    db.evaluate("""()=>{const k='tm.notify.v2.'+(window.__ROLE==='admin'?'admin':'user');
      localStorage.setItem(k,JSON.stringify({on:true,kinds:['news','squawk','calendar','rates','curve','signal','liq','alert'],sound:false,speak:false,min:'low',bg:true}))}""")
    db.reload(); db.wait_for_timeout(3500)
    for pg in (sq, db):
        pg.wait_for_function("()=>T.stream&&T.stream.connected()", timeout=15000)
    check("stream realtime tersambung di kedua halaman", True)
    check("indikator SQUAWK: ● REALTIME", "REALTIME" in sq.locator(".sq-main .ph").inner_text())

    lat = {"squawk": [], "feed": [], "notif": []}
    for i in range(5):
        title = f"*OPEC+ AGREES SURPRISE OUTPUT CUT OF {i + 1}00K BPD - SOURCES #{i}"
        sq.evaluate(WATCH, title)
        db.evaluate(WATCH, title)
        t0 = inject(title)
        for _ in range(100):
            a, d = sq.evaluate(SEEN, title), db.evaluate(SEEN, title)
            n = db.locator(".ntf", has_text=title[:30]).count()
            if a and d and n:
                break
            time.sleep(0.05)
        lat["squawk"].append(a - t0 if a else None)
        lat["feed"].append(d - t0 if d else None)
        lat["notif"].append(0 if n else None)
        time.sleep(0.4)
    print("latensi (ms) SQUAWK:", [round(x) if x is not None else None for x in lat["squawk"]], " Live Feed:", [round(x) if x is not None else None for x in lat["feed"]])
    check("SQUAWK: headline tampil < 1 dtk setelah server menerima", all(x is not None and x < 1000 for x in lat["squawk"]), lat["squawk"])
    check("DASHBOARD Live Feed: headline tampil < 1 dtk (dulu sampai 60 dtk)", all(x is not None and x < 1000 for x in lat["feed"]), lat["feed"])
    check("kartu notifikasi headline cepat muncul (tanpa menunggu polling 8 dtk)", all(x is not None for x in lat["notif"]))
    check("headline baru disorot di Live Feed", db.locator(".feed.feed-new").count() >= 1)
    check("tidak dobel di SQUAWK walau polling cadangan juga mengambil", sq.locator(".sq-row", has_text="#0").count() == 1)

    # cadangan: stream diblokir -> polling tetap mengantar berita
    fb = ctx.new_page()
    fb.on("pageerror", lambda e: errs.append(str(e)))
    fb.route("**/api/stream*", lambda r: r.abort())
    fb.goto(BASE + "/#intel"); fb.wait_for_timeout(3000)
    if fb.locator(".sq-list").count() == 0:
        fb.locator(".tabs button", has_text="Squawk").click(); fb.wait_for_timeout(1500)
    check("stream diblokir: indikator 'polling'", "polling" in fb.locator(".sq-main .ph").inner_text().lower())
    title = "*US TREASURY SAYS NO PLANS TO CHANGE AUCTION SIZES - FALLBACK"
    fb.evaluate(WATCH, title)
    t0 = inject(title)
    for _ in range(200):
        a = fb.evaluate(SEEN, title)
        if a:
            break
        time.sleep(0.05)
    check("polling cadangan tetap mengantar headline (< 7 dtk)", a is not None and a - t0 < 7000, round(a - t0) if a else None)
    check("tanpa error JavaScript", not errs, errs[:3])
    b.close()

srv.should_exit = True
print(f"\n{sum(ok)}/{len(ok)} lulus")
sys.exit(0 if all(ok) else 1)
