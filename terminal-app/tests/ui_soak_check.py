"""Uji ketahanan UI (Chromium): bolak-balik DASHBOARD <-> menu lain berkali-kali (seperti pemakaian seharian).
Memastikan pemutar Live TV & Live Cam (dashboard dan menu LIVE) dihentikan, listener tidak menumpuk, timer tidak berlipat, dan memori JS tidak terus naik.

    python tests/run_mock_server.py 8765 &   lalu:   python tests/ui_soak_check.py [putaran]
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://127.0.0.1:8765")
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 25
ok = []


def check(name, cond, info=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, info)


FAKE_API = r"""
window.__yt={players:0,alive:0};
window.YT={Player:function(el,opts){window.__yt.players++;window.__yt.alive++;this.mute=()=>{};this.unMute=()=>{};this.setVolume=()=>{};this.playVideo=()=>{};
  this.destroy=()=>{window.__yt.alive--};setTimeout(()=>opts.events.onReady&&opts.events.onReady({target:this}),30)}};
setTimeout(()=>window.onYouTubeIframeAPIReady&&window.onYouTubeIframeAPIReady(),10);
"""

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None, args=["--enable-precise-memory-info", "--js-flags=--expose-gc"])
    ctx = b.new_context(viewport={"width": 1600, "height": 950})
    ctx.route("https://www.youtube.com/iframe_api", lambda r: r.fulfill(status=200, content_type="text/javascript", body=FAKE_API))
    ctx.route("https://www.youtube.com/embed/**", lambda r: r.fulfill(status=200, content_type="text/html", body="<html><body>tv</body></html>"))
    pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    cdp = ctx.new_cdp_session(pg)
    pg.goto(BASE + "/#dashboard"); pg.wait_for_timeout(4000)

    def listeners():
        doc = cdp.send("Runtime.evaluate", {"expression": "document"})["result"]["objectId"]
        win = cdp.send("Runtime.evaluate", {"expression": "window"})["result"]["objectId"]
        return len(cdp.send("DOMDebugger.getEventListeners", {"objectId": doc})["listeners"]) + len(cdp.send("DOMDebugger.getEventListeners", {"objectId": win})["listeners"])

    def heap():
        pg.evaluate("()=>{if(window.gc)window.gc()}")
        pg.wait_for_timeout(300)
        return pg.evaluate("()=>performance.memory.usedJSHeapSize") / 1048576

    base_l, base_t = listeners(), pg.evaluate("()=>T.timers.length")
    heaps = []
    for i in range(ROUNDS):
        for menu in ("#signal", "#live", "#macro", "#intel", "#dashboard"):   # #live: 4 webcam + 4 TV harus ikut dihentikan
            pg.evaluate(f"location.hash='{menu}'")
            pg.wait_for_timeout(700 if menu != "#dashboard" else 1600)
        if i in (2, ROUNDS - 1):
            heaps.append(heap())
    st = pg.evaluate("()=>({alive:window.__yt.alive,players:window.__yt.players,ifr:document.querySelectorAll('iframe[src*=\"youtube.com/embed\"]').length,timers:T.timers.length,tiles:document.querySelectorAll('.ltv-tile').length})")
    # dashboard bawaan TV+CAM = 4 layar LIVE NEWS TV + 2 layar webcam
    check(f"{ROUNDS} putaran: hanya pemutar dashboard yang hidup (6), sisanya dihentikan", st["alive"] == 6 and st["ifr"] == 6 and st["tiles"] == 6 and st["players"] >= 6 * ROUNDS, st)
    lst = listeners()
    check("listener document/window tidak menumpuk", lst <= base_l + 2, (base_l, lst))
    check("timer menu tidak berlipat", st["timers"] <= base_t + 2, (base_t, st["timers"]))
    growth = heaps[-1] - heaps[0]
    check("memori JS stabil (kenaikan < 15 MB setelah semua putaran)", growth < 15, [round(x, 1) for x in heaps])
    check("tanpa error JavaScript", not errs, errs[:3])
    b.close()

print(f"\n{sum(ok)}/{len(ok)} lulus")
sys.exit(0 if all(ok) else 1)
