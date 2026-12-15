"""Uji UI MARKET > Chart (admin & user) di Chromium: tab Chart di menu MARKET, pair futures, realtime per tick, pemilih pair,
tombol gaya harga (Candle/Bar/Line/Area/HA), timeframe, 4 chart, Bar Replay tanpa future leak, 80 alat gambar lewat mouse, dialog
properti, menu klik kanan, daftar objek, pengaturan tema/warna, layar penuh, SAVE manual & auto-save, persistensi sesudah reload,
tampilan HP (sentuh), dan chart user TANPA login: data per alamat IP (IP lain & admin tidak melihatnya, perangkat lain di IP
yang sama melihat data yang sama), IP berganti saat halaman terbuka (tidak tercampur), admin: daftar per IP, unduh, hapus.
Pengganti tab Overview (dihapus): Chart = tab bawaan MARKET, Tabel data historis + CSV bar tertutup, Bandingkan (garis %,
tanpa bocoran masa depan termasuk saat replay, tersimpan), aset dari ticker / menu lain terbuka sebagai pair setara di chart.
Tombol BEBAS (pergerakan bebas: seret harga & waktu, tersimpan per chart) dan pintasan gambar gaya TradingView: tahan Ctrl =
titik presisi di O/H/L/C candle, tahan Shift = garis lurus mendatar / tegak & geser gambar lurus.

Jalankan server dengan dua kunci tiruan (admin 'admin-test', user 'user-test'):
    MOCK_KEYS=1 python tests/run_mock_server.py 8765 &
    python tests/ui_chart_check.py ./shots [scale]
"""
import calendar
import json
import os
import sys
import time
import uuid
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://127.0.0.1:8765")
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
SCALE = float(sys.argv[2]) if len(sys.argv) > 2 else 1
fails = []

# Satu pane: bar terakhir yang tampil harus sudah tutup pada waktu replay, bar sesudahnya belum (tanpa replay: bar terakhir).
NO_LEAK = """()=>T.CA.cur.panes.map(p=>{const c=p.chart,b=c.bars,L=c.lim,co=i=>T.CE.closeOf(b[i][0],c.tf);
  const ok=c.rpl==null?L===b.length-1:(L<0||co(L)<=c.rpl)&&(L+1>=b.length||co(L+1)>c.rpl)&&c.vis()[1]<=L;
  return {sym:p.cfg.sym,tf:c.tf,lim:L,n:b.length,rpl:c.rpl,ok}})"""
# Pembanding (Bandingkan): nilai yang tergambar di bar utama i = close bar pembanding terakhir yang dibuka <= waktu buka bar i
# (TF sama: sudah tutup saat bar i tutup), tidak melewati lim (titik replay). [id, jumlah nilai, pelanggaran] per pembanding.
CMP_LEAK = """()=>T.CA.cur.panes.flatMap(p=>{const c=p.chart,B=c.bars;return c._cmpV.map(x=>{const Q=x.s.bars;let bad=0,cnt=0;
  if(x.a0+x.v.length-1>c.lim)bad++;
  for(let k=0;k<x.v.length;k++){const i=x.a0+k,q=x.v[k];if(!(q>0))continue;cnt++;
    const j=T.CE.asOf(Q,B[i][0]);if(j<0||Q[j][4]!==q){bad++;continue}
    const cl=T.CE.closeOf(Q[j][0],c.tf);if(cl>T.CE.closeOf(B[i][0],c.tf)||(c.rpl!=null&&cl>c.rpl))bad++}
  return [x.s.id,cnt,bad]})})"""


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg, flush=True)
    if not cond:
        fails.append(msg)


def shot(pg, name):
    os.makedirs(OUT, exist_ok=True)
    pg.screenshot(path=os.path.join(OUT, name))


def plot(pg, i=0):
    return pg.evaluate("i=>{const c=T.CA.cur.panes[i].chart,r=c.ov.getBoundingClientRect();return {l:r.left,t:r.top,w:c.pw,h:c.ph}}", i)


def srv_count(pg, sym):
    return pg.evaluate("async s=>{const r=await T.rawFetch('chart/drawings',{sym:s},{bg:true});return (r.items||[]).length}", sym)


def reset_workspace(pg):
    """Workspace server ke keadaan awal (1 chart BTCUSDT.P H1, tema bawaan, AUTO aktif): versi terbaru menang."""
    pg.evaluate("""async()=>{localStorage.removeItem('tm.chart.ws.v1');localStorage.removeItem('tm.chart.autosave.v1');
      await fetch('/api/chart/workspace',{method:'POST',headers:{'Content-Type':'application/json','X-Terminal-Chart':'1'},
        body:JSON.stringify({k:'main',u:Date.now(),ws:{v:1,layout:'1',panes:[{sym:'BINANCE:BTCUSDT.P',tf:'H1',type:'candles'}],thName:'obsidian'}})})}""")


def wait_chart(pg):
    pg.wait_for_selector(".ca-pane canvas", timeout=20000)
    pg.wait_for_function("()=>T.CA&&T.CA.cur&&!T.CA.cur.dead&&T.CA.cur.panes.every(p=>p.chart.bars.length>0)", timeout=20000)
    pg.wait_for_timeout(800)


def open_chart(pg, key="admin-test"):
    pg.goto(BASE + f"/?key={key}#market/chart")
    wait_chart(pg)


def watch(pg, errs, http=True):
    """Error JavaScript + kegagalan berkas/API CHART sendiri. Sumber luar yang diblokir jaringan (mis. video DASHBOARD) diabaikan.
    http=False: halaman yang sengaja memicu 409 (token halaman tidak sah) - hanya error JavaScript yang dicatat."""
    ours = (BASE + "/chart/", BASE + "/api/chart/")
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
    if http:
        pg.on("response", lambda r: errs.append(f"HTTP {r.status} {r.url}") if r.url.startswith(ours) and r.status >= 400 else None)
    pg.on("requestfailed", lambda r: errs.append(f"gagal {r.failure} {r.url}")
          if r.url.startswith(ours) and "ERR_ABORTED" not in (r.failure or "") else None)


def desktop(b, errs):
    ctx = b.new_context(viewport={"width": 1500, "height": 860}, device_scale_factor=SCALE)
    pg = ctx.new_page()
    watch(pg, errs)
    pg.goto(BASE + "/?key=admin-test#dashboard")
    pg.wait_for_timeout(1200)
    reset_workspace(pg)
    open_chart(pg)
    check(pg.locator("#title").inner_text().strip().upper() == "MARKET", "Chart ada di dalam menu MARKET")
    tabs = pg.evaluate("()=>[...document.querySelectorAll('#view .tabs button')].map(b=>[b.dataset.id,b.classList.contains('on')])")
    check(tabs == [["chart", True], ["heatmap", False]], f"tab MARKET: Chart (aktif) / Heatmap, tanpa Overview {tabs}")
    check(pg.locator("#rail a[data-id=chart]").count() == 0, "tidak ada menu CHART terpisah di sidebar")
    check(pg.evaluate("()=>[T.CA.cur.panes.length,T.CA.cur.panes[0].cfg.sym]") == [1, "BINANCE:BTCUSDT.P"], "workspace awal: 1 chart BTCUSDT.P")
    lg = pg.evaluate("()=>document.querySelector('.cx-lt').innerText")
    check("BTCUSDT.P" in lg and "PERP" in lg, f"legenda: pair perpetual + label PERP ({lg[:60]!r})")
    geo = pg.evaluate("""()=>{const v=document.getElementById('view'),c=document.querySelector('.ca').getBoundingClientRect(),r=v.getBoundingClientRect();
      return [Math.round(r.bottom-c.bottom),Math.round(parseFloat(getComputedStyle(v).paddingBottom)),v.scrollHeight-v.clientHeight]}""")
    check(abs(geo[0] - geo[1]) <= 2 and geo[2] <= 1, f"chart mengisi sisa tinggi layar (sampai padding menu) tanpa scroll {geo}")

    # ---------------------------------------------------------------- realtime per tick
    pg.wait_for_function("()=>T.CA.cur.live.ok", timeout=10000)
    c0 = pg.evaluate("()=>{const c=T.CA.cur.panes[0].chart;return c.bars[c.bars.length-1][4]}")
    pg.wait_for_timeout(3000)
    age, c1 = pg.evaluate("()=>{const c=T.CA.cur.panes[0].chart;return [(Date.now()-c.lastTick)/1000,c.bars[c.bars.length-1][4]]}")
    check(age < 3 and c1 != c0, f"harga bergerak per tick (tick terakhir {age:.1f} dtk lalu, close {c0:.2f} -> {c1:.2f})")
    check(pg.locator(".ca-live.on").count() == 1, "lampu LIVE hijau")

    # ---------------------------------------------------------------- pemilih pair: ketik langsung di chart
    r = plot(pg)
    pg.mouse.click(r["l"] + r["w"] * 0.5, r["t"] + r["h"] * 0.5)
    pg.keyboard.type("ethu", delay=15)
    pg.wait_for_selector(".tm-modal.ca-pick")
    check(pg.evaluate("()=>document.querySelector('.ca-pick input').value") == "ethu", "ketik di chart: semua huruf masuk kolom cari")
    rows = pg.evaluate("()=>document.querySelectorAll('.ca-pick .ca-pr').length")
    pg.keyboard.press("Enter")
    pg.wait_for_function("()=>T.CA.cur.panes[0].cfg.sym==='BINANCE:ETHUSDT.P'&&T.CA.cur.panes[0].chart.bars.length>0", timeout=10000)
    check(rows >= 1, f"hasil pencarian 'ethu' ({rows} baris) -> Enter memilih ETHUSDT.P (perpetual)")
    pg.click(".ca-sym")
    pg.wait_for_selector(".tm-modal.ca-pick")
    pg.keyboard.type("emas")
    pg.wait_for_timeout(250)
    first = pg.evaluate("()=>{const r=document.querySelector('.ca-pick .ca-pr');return r&&r.textContent}")
    check(bool(first) and "XAU" in first, f"alias 'emas' menemukan XAUUSD ({(first or '')[:40]})")
    pg.fill(".ca-pick input", "")
    pg.wait_for_timeout(200)
    tabs = pg.locator(".ca-pick .ca-ptabs button, .ca-pick [data-k]").all_inner_texts()
    check(all(t in " ".join(tabs) for t in ("Kripto", "Forex", "Logam", "Komoditas", "Indeks", "Obligasi")), "tab kelas pair di pemilih")
    kinds = pg.evaluate("()=>[...document.querySelectorAll('.ca-pick .ca-pr .ca-k')].slice(0,40).map(e=>e.textContent)")
    check(len(kinds) >= 20 and set(kinds) <= {"PERP", "FUT", "SPOT"} and "PERP" in kinds, f"kolom jenis kontrak di pemilih ({sorted(set(kinds))})")
    pg.keyboard.press("Escape")

    # ---------------------------------------------------------------- timeframe
    pg.click(".ca-tfs button:has-text('4H')")
    pg.wait_for_timeout(1200)
    check(pg.evaluate("()=>T.CA.cur.panes[0].cfg.tf") == "H4", "tombol timeframe cepat (4H)")
    pg.click(".ca-tfm")
    pg.click(".ca-tfmenu button:has-text('30 menit')")
    pg.wait_for_timeout(1200)
    check(pg.evaluate("()=>T.CA.cur.panes[0].cfg.tf") == "M30", "menu semua timeframe (M30)")

    # ---------------------------------------------------------------- gaya harga (tombol di bilah atas) & skala
    got = []
    for t in ("line", "area", "bars", "heikin", "candles"):
        pg.click(f".ca-st[data-t={t}]")
        pg.wait_for_timeout(150)
        got.append(pg.evaluate("()=>[T.CA.cur.panes[0].chart.type,[...document.querySelectorAll('.ca-st.on')].map(b=>b.dataset.t)]"))
    check(got == [[t, [t]] for t in ("line", "area", "bars", "heikin", "candles")], f"tombol gaya harga Line/Area/Bar/HA/Candle {got}")
    pg.click(".ca-tym")
    items = pg.locator(".ca-pop .ca-mi").all_inner_texts()
    types = len(items) - 2                                      # + "Tabel data historis…" & "Bandingkan dengan pair lain…"
    pg.click(".ca-pop .ca-mi:has-text('Baseline')")
    st = pg.evaluate("()=>[T.CA.cur.panes[0].chart.type,document.querySelectorAll('.ca-st.on').length,document.querySelector('.ca-tym').classList.contains('on')]")
    check(types == 10 and items[-2].startswith("Tabel data historis") and items[-1].startswith("Bandingkan dengan pair lain")
          and st == ["baseline", 0, True], f"menu semua jenis chart ({types}) + Tabel & Bandingkan: Baseline aktif di tombol menu {st}")
    pg.click(".ca-st[data-t=candles]")
    pg.click("button[title^='Skala harga']")
    pg.click(".ca-pop .ca-mi:has-text('Logaritmik')")
    check(pg.evaluate("()=>T.CA.cur.panes[0].chart.ps.log"), "skala logaritmik")
    pg.click("button[title^='Skala harga']")
    pg.click(".ca-pop .ca-mi:has-text('Logaritmik')")

    # ---------------------------------------------------------------- 4 chart
    for _ in range(3):
        pg.click("button[title^='Tambah chart']")
        pg.wait_for_timeout(300)
    pg.wait_for_function("()=>T.CA.cur.panes.length===4&&T.CA.cur.panes.every(p=>p.chart.bars.length>0)", timeout=20000)
    lay = pg.evaluate("()=>T.CA.cur.ws.layout")
    sizes = pg.evaluate("()=>T.CA.cur.panes.map(p=>[p.el.clientWidth,p.el.clientHeight])")
    check(lay == "4" and len({tuple(s) for s in sizes}) == 1, f"4 chart = grid 2x2 sama besar {sizes[0]}")
    check(pg.locator("button[title^='Tambah chart']").is_disabled() or pg.evaluate("()=>T.CA.cur.panes.length") == 4, "maksimal 4 chart")
    pg.wait_for_timeout(2500)
    ages = pg.evaluate("()=>T.CA.cur.panes.map(p=>(Date.now()-p.chart.lastTick)/1000)")
    check(all(a < 3 for a in ages), f"keempat chart menerima tick ({', '.join(f'{a:.1f}' for a in ages)} dtk)")
    shot(pg, "chart_4.png")

    # ---------------------------------------------------------------- Bar Replay tanpa future leak
    pg.evaluate("()=>{const a=T.CA.cur;a.setTF(a.panes[1],'D1');a.setTF(a.panes[2],'M15');a.activate(a.panes[0])}")
    pg.wait_for_timeout(2000)
    pg.click("button.ca-b:has-text('REPLAY')")
    pos = pg.evaluate("()=>{const c=T.CA.cur.panes[0].chart,i=c.lim-60,r=c.ov.getBoundingClientRect();return {x:r.left+c.xOf(i),y:r.top+c.ph*0.5,t:T.CE.closeOf(c.bars[i][0],c.tf)}}")
    pg.mouse.click(pos["x"], pos["y"])
    pg.wait_for_timeout(1500)
    st = pg.evaluate(NO_LEAK)
    check(pg.evaluate("()=>T.CA.cur.rp.end") == pos["t"], "klik bar: replay mulai dari penutupan bar itu")
    check(all(x["ok"] for x in st), "replay: semua chart (H1, D1, M15, H1) hanya menampilkan bar yang sudah tutup " + str([(x['tf'], x['lim']) for x in st]))
    lim0 = st[0]["lim"]
    pg.keyboard.press("Shift+ArrowRight")
    pg.keyboard.press("Shift+ArrowRight")
    pg.keyboard.press("Shift+ArrowLeft")
    pg.wait_for_timeout(200)
    check(pg.evaluate("()=>T.CA.cur.panes[0].chart.lim") == lim0 + 1, "Shift+→ x2, Shift+← x1 = maju 1 bar")
    pg.select_option(".ca-rsp", "10")
    pg.keyboard.press("Shift+ArrowDown")
    pg.wait_for_timeout(1250)
    pg.keyboard.press("Shift+ArrowDown")
    lim2 = pg.evaluate("()=>T.CA.cur.panes[0].chart.lim")
    check(lim2 >= lim0 + 8 and all(x["ok"] for x in pg.evaluate(NO_LEAK)), f"putar 10x: {lim2 - lim0 - 1} bar dalam ±1,2 dtk, tetap tanpa bocor")
    pg.evaluate("()=>{const a=T.CA.cur;a.setTF(a.panes[3],'H4')}")
    pg.wait_for_timeout(1500)
    check(all(x["ok"] for x in pg.evaluate(NO_LEAK)), "ganti timeframe saat replay: tetap tanpa bocor")
    l1 = pg.evaluate("()=>T.CA.cur.panes.map(p=>p.chart.lim)")
    pg.wait_for_timeout(1500)
    check(pg.evaluate("()=>T.CA.cur.panes.map(p=>p.chart.lim)") == l1, "tick realtime tidak mengubah tampilan replay")
    shot(pg, "chart_replay.png")
    pg.click(".ca-rx")
    pg.wait_for_timeout(2000)
    st = pg.evaluate(NO_LEAK)
    check(all(x["ok"] and x["rpl"] is None for x in st), "Keluar: semua chart kembali realtime")
    pg.evaluate("()=>T.CA.cur.setLayout('1')")
    pg.wait_for_timeout(500)

    # ---------------------------------------------------------------- 80 alat gambar lewat mouse
    sym = "BINANCE:SOLUSDT.P"
    pg.evaluate("s=>T.CA.cur.setSym(T.CA.cur.panes[0],s)", sym)
    pg.wait_for_function("s=>T.CA.cur.panes[0].cfg.sym===s&&T.CA.cur.panes[0].chart.bars.length>0", arg=sym, timeout=15000)
    pg.evaluate("()=>{const s=T.CA.cur.panes[0].layer.store;if(s.count())s.clearAll()}")
    pg.wait_for_timeout(1200)
    tools = pg.evaluate("()=>Object.entries(T.CT.TOOLS).filter(([k,t])=>!t.hidden).map(([k,t])=>[k,t.n,!!t.create,!!t.edit&&t.askText!==false])")
    r = plot(pg)
    X = lambda f: r["l"] + r["w"] * f
    Y = lambda f: r["t"] + r["h"] * f
    bad = []
    for k, n, cr, ed in tools:
        before, e0 = pg.evaluate("()=>T.CA.cur.panes[0].layer.store.count()"), len(errs)
        pg.evaluate("k=>T.CA.cur.useTool(k)", k)
        if n == 0:
            pg.mouse.move(X(.3), Y(.5))
            pg.mouse.down()
            for i in range(12):
                pg.mouse.move(X(.3 + i * .03), Y(.5 - (i % 4) * .03))
            pg.mouse.up()
        elif n == 1 or cr:
            pg.mouse.click(X(.45), Y(.45))
        elif n == -1:
            for fx, fy in ((.3, .6), (.4, .4), (.5, .55), (.6, .35), (.6, .35)):
                pg.mouse.click(X(fx), Y(fy))
                pg.wait_for_timeout(30)
        else:
            for fx, fy in [(.25, .65), (.35, .35), (.45, .6), (.55, .4), (.65, .6), (.75, .3), (.85, .55)][:n]:
                pg.mouse.click(X(fx), Y(fy))
                pg.wait_for_timeout(30)
        pg.wait_for_timeout(100)
        if ed:
            pg.wait_for_selector(".tm-modal.ct-txtm", timeout=3000)
            pg.wait_for_timeout(60)
            pg.keyboard.type("uji " + k)
            pg.keyboard.press("Control+Enter")
            pg.wait_for_timeout(60)
        D = pg.evaluate("""()=>{const L=T.CA.cur.panes[0].layer,a=L.store.list(),D=a[a.length-1];if(!D)return null;const g=L.geo(D,L.E());
          return {tool:D.tool,txt:D.txt||'',prims:g.prims.length,nan:JSON.stringify(g.prims,(k,v)=>typeof v==='number'&&!isFinite(v)?'NaN!':v).includes('NaN!')}}""")
        after = pg.evaluate("()=>T.CA.cur.panes[0].layer.store.count()")
        ok = after == before + 1 and D and D["tool"] == k and D["prims"] > 0 and not D["nan"] and len(errs) == e0
        if ed and D:
            ok = ok and D["txt"] == "uji " + k
        if not ok:
            bad.append(k)
        if pg.evaluate("()=>!!document.querySelector('.tm-modal')"):
            pg.keyboard.press("Escape")
        pg.keyboard.press("Escape")
    check(len(tools) >= 80 and not bad, f"{len(tools)} alat gambar dibuat dengan mouse (gagal: {bad or '-'})")
    pg.wait_for_timeout(2500)
    loc = pg.evaluate("()=>T.CA.cur.panes[0].layer.store.count()")
    check(srv_count(pg, sym) == loc == len(tools), f"auto-save: {loc} gambar tersimpan di database")
    check("null" not in pg.evaluate("()=>{const L=T.CA.cur.panes[0].layer,a=L.store.list();L.select(a[a.length-1].id);return T.CA.cur.flt.textContent}"),
          "toolbar melayang tanpa teks 'null'")
    shot(pg, "chart_tools.png")
    pg.evaluate("()=>T.CA.cur.panes[0].layer.store.clearAll()")
    pg.wait_for_timeout(1200)

    # ---------------------------------------------------------------- dialog properti: Esc = batal, OK = simpan
    pg.evaluate("()=>T.CA.cur.useTool('trend')")
    pg.mouse.click(X(.3), Y(.6))
    pg.mouse.click(X(.6), Y(.4))
    pg.wait_for_timeout(200)
    pg.click(".ca-flt button[title^='Pengaturan gambar']")
    pg.wait_for_selector(".tm-modal.ct-props")
    blur = pg.evaluate("()=>getComputedStyle(document.querySelector('.tm-modal.ct-props')).backdropFilter")
    pg.locator(".ct-props .cp-cb[data-k='c']").first.click()          # pemilih warna ala TradingView: kode hex + Enter
    pg.fill(".cp-pop .cp-hex", "ff0000")
    pg.press(".cp-pop .cp-hex", "Enter")
    live = pg.evaluate("()=>T.CA.cur.panes[0].layer.selected().s.c")
    pg.keyboard.press("Escape")                                         # Esc pertama: pemilih warna saja
    pg.wait_for_timeout(100)
    pg.locator(".ct-props .cp-cb[data-k='c']").first.focus()
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(200)
    after = pg.evaluate("()=>T.CA.cur.panes[0].layer.selected().s.c||null")
    check(live == "#ff0000" and after != "#ff0000" and pg.locator(".tm-modal").count() == 0, "dialog properti: pratinjau langsung, Esc menutup & membatalkan")
    check(blur in ("none", ""), "dialog properti tidak memburamkan chart")
    pg.click(".ca-flt button[title^='Pengaturan gambar']")
    pg.locator(".ct-props .cp-cb[data-k='c']").first.click()
    pg.fill(".cp-pop .cp-hex", "00ff00")
    pg.press(".cp-pop .cp-hex", "Enter")
    pg.keyboard.press("Escape")
    pg.click(".ct-props button:has-text('OK')")
    check(pg.evaluate("()=>T.CA.cur.panes[0].layer.selected().s.c") == "#00ff00", "dialog properti: OK menyimpan")

    # ---------------------------------------------------------------- klik kanan, hapus/undo, daftar objek, hapus semua
    pg.mouse.click(X(.5), Y(.25), button="right")
    pg.wait_for_selector(".ca-pop")
    pg.click(".ca-pop .ca-mi:has-text('Garis horizontal')")
    n1 = pg.evaluate("()=>T.CA.cur.panes[0].layer.store.count()")
    pg.keyboard.press("Delete")
    n2 = pg.evaluate("()=>T.CA.cur.panes[0].layer.store.count()")
    pg.keyboard.press("Control+z")
    n3 = pg.evaluate("()=>T.CA.cur.panes[0].layer.store.count()")
    check((n1, n2, n3) == (2, 1, 2), f"klik kanan -> garis horizontal, Delete, Ctrl+Z ({n1}/{n2}/{n3})")
    pg.click("button[title='Daftar objek gambar pair ini']")
    pg.wait_for_selector(".ca-objm")
    check(pg.locator(".ca-objm .ca-obj").count() == 2, "daftar objek menampilkan semua gambar")
    pg.keyboard.press("Escape")
    pg.mouse.click(X(.5), Y(.8), button="right")
    pg.click(".ca-pop .ca-mi:has-text('Hapus semua gambar')")
    pg.click(".ca-cfm button:has-text('Hapus semua')")
    z = pg.evaluate("()=>T.CA.cur.panes[0].layer.store.count()")
    pg.mouse.click(X(.9), Y(.9))
    pg.keyboard.press("Control+z")
    check(z == 0 and pg.evaluate("()=>T.CA.cur.panes[0].layer.store.count()") == 2, "hapus semua gambar + Undo")

    # ---------------------------------------------------------------- pengaturan: tema, warna candle, latar
    pg.click("button[title^='Pengaturan chart']")
    pg.wait_for_selector(".ca-setm")
    check(pg.locator(".ca-th").count() == 6, "6 tema siap pakai")
    pg.locator(".ca-th").nth(1).click()
    check(pg.evaluate("()=>T.CA.cur.ws.thName") == "midnight", "pilih tema Midnight")
    pg.click(".ca-setm button:has-text('Candle')")
    pg.locator(".ca-setm .ct-tab:visible input[type=color]").first.fill("#2962ff")
    up = pg.evaluate("()=>{const t=T.CA.cur.theme;return [t.up,t.upB,t.upW]}")
    check(up == ["#2962ff"] * 3, "warna candle naik (badan, tepi & sumbu ikut)")
    pg.click(".ca-setm button:has-text('Latar & grid')")
    pg.locator(".ca-setm .ct-tab:visible input[type=color]").first.fill("#101820")
    pg.wait_for_timeout(250)
    # warna terbanyak di kotak 24x24 kiri atas (satu piksel bisa jatuh tepat di garis grid)
    px = pg.evaluate("""()=>{const c=T.CA.cur.panes[0].chart,d=c.el.querySelector('canvas').getContext('2d').getImageData(2,2,24,24).data,n={};
      for(let i=0;i<d.length;i+=4){const k=d[i]+','+d[i+1]+','+d[i+2];n[k]=(n[k]||0)+1}
      return Object.entries(n).sort((a,b)=>b[1]-a[1])[0][0].split(',').map(Number)}""")
    check(px == [16, 24, 32], f"warna latar langsung terlihat di chart {px}")
    shot(pg, "chart_settings.png")
    pg.click(".ca-setm button:has-text('Selesai')")
    pg.wait_for_timeout(2200)
    th = pg.evaluate("async()=>{const r=await T.rawFetch('chart/workspace',{k:'main'},{bg:true});return [r.ws.th.bg,r.ws.th.up]}")
    check(th == ["#101820", "#2962ff"], "tema & warna tersimpan di server")

    # ---------------------------------------------------------------- layar penuh
    pg.click("button[title^='Layar penuh']")
    pg.wait_for_timeout(400)
    fs = pg.evaluate("()=>{const r=document.querySelector('.ca').getBoundingClientRect();return [document.querySelector('.ca').classList.contains('fs'),Math.round(r.width),Math.round(r.height)]}")
    check(fs == [True, 1500, 860], f"layar penuh mengisi seluruh layar {fs}")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(400)
    check(not pg.evaluate("()=>document.querySelector('.ca').classList.contains('fs')"), "Esc keluar dari layar penuh")

    # ---------------------------------------------------------------- SAVE manual
    n_srv = srv_count(pg, sym)
    pg.click(".ca-auto input")
    check(not pg.evaluate("()=>T.CS.mgr.auto"), "AUTO dimatikan")
    pg.mouse.click(X(.5), Y(.3), button="right")
    pg.click(".ca-pop .ca-mi:has-text('Garis horizontal')")
    pg.wait_for_timeout(1800)
    stt = pg.locator(".ca-sst").inner_text()
    check("belum disimpan" in stt and srv_count(pg, sym) == n_srv, f"mode manual: perubahan menunggu SAVE ('{stt}')")
    pg.click(".ca-save")
    pg.wait_for_timeout(1200)
    check(srv_count(pg, sym) == n_srv + 1 and "Tersimpan" in pg.locator(".ca-sst").inner_text(), "tombol SAVE mengirim ke database")
    pg.click(".ca-auto input")
    pg.mouse.click(X(.5), Y(.35), button="right")
    pg.click(".ca-pop .ca-mi:has-text('Garis horizontal')")
    pg.keyboard.press("Control+s")
    pg.wait_for_timeout(800)
    check(srv_count(pg, sym) == n_srv + 2, "Ctrl+S / auto-save mengirim perubahan berikutnya")

    # ---------------------------------------------------------------- reload: semuanya bertahan
    pg.reload()
    open_chart(pg)
    st = pg.evaluate("()=>{const a=T.CA.cur;return [a.panes[0].cfg.sym,a.panes[0].cfg.tf,a.theme.bg,a.panes[0].layer.store.count(),T.CS.mgr.auto]}")
    check(st == [sym, "M30", "#101820", n_srv + 2, True], f"sesudah reload: pair, timeframe, tema, gambar, AUTO bertahan {st}")
    pg.evaluate("()=>T.CA.cur.panes[0].layer.store.clearAll()")
    pg.wait_for_timeout(1200)
    ctx.close()


def free_and_keys(b, errs):
    """Tombol BEBAS (pergerakan bebas per chart: seret harga & waktu, skala harga manual, tersimpan) + pintasan gambar gaya
    TradingView: tahan Ctrl = titik presisi tepat di O/H/L/C candle (crosshair ikut menempel), tahan Shift = garis lurus
    (mendatar / tegak, pratinjau langsung berubah saat tombol ditekan) dan geser gambar hanya mendatar / tegak."""
    ctx = b.new_context(viewport={"width": 1500, "height": 860}, device_scale_factor=SCALE)
    pg = ctx.new_page()
    watch(pg, errs)
    pg.goto(BASE + "/?key=admin-test#dashboard")
    pg.wait_for_timeout(800)
    reset_workspace(pg)
    open_chart(pg)
    pg.evaluate("()=>{const s=T.CA.cur.panes[0].layer.store;if(s.count())s.clearAll()}")
    ST = """()=>{const p=T.CA.cur.activePane(),c=p.chart;return {free:c.free,auto:c.ps.auto,lo:c.sc.lo,hi:c.sc.hi,h:c.sc.h,rOff:c.rOff,
      cfg:!!p.cfg.free,on:document.querySelector('.ca-free').classList.contains('on')}}"""
    r = plot(pg)
    cx, cy = r["l"] + r["w"] * .5, r["t"] + r["h"] * .5

    def drag(dx, dy):
        pg.mouse.move(cx, cy)
        pg.mouse.down()
        pg.mouse.move(cx + dx / 2, cy + dy / 2, steps=5)
        pg.mouse.move(cx + dx, cy + dy, steps=5)
        pg.mouse.up()
        pg.wait_for_timeout(150)

    s0 = pg.evaluate(ST)
    drag(0, 100)
    s1 = pg.evaluate(ST)
    check(not s0["free"] and s1["auto"] and abs(s1["lo"] - s0["lo"]) < 1e-9, "mode biasa: seret tegak tidak menggeser harga (skala otomatis)")
    pg.click(".ca-free")
    pg.wait_for_timeout(200)
    s2 = pg.evaluate(ST)
    check(s2["free"] and not s2["auto"] and s2["on"] and s2["cfg"] and abs(s2["lo"] - s0["lo"]) < 1e-6,
          "tombol BEBAS: aktif, rentang harga yang sedang tampil dipertahankan")
    drag(80, 100)
    s3 = pg.evaluate(ST)
    k = 100 / s2["h"] * (s2["hi"] - s2["lo"])
    check(abs((s3["lo"] - s2["lo"]) - k) < k * 0.02 and s3["rOff"] < s2["rOff"],
          f"BEBAS: seret ke kanan-bawah menggeser waktu & harga sekaligus, candle ikut ke kanan (harga {s3['lo'] - s2['lo']:.1f} ≈ {k:.1f})")
    shot(pg, "chart_free.png")
    pg.evaluate("()=>T.CA.cur.setTF(T.CA.cur.activePane(),'H4')")
    pg.wait_for_function("()=>{const p=T.CA.cur.activePane(),c=p.chart;return p.cfg.tf==='H4'&&c.tf==='H4'&&c.bars.length>0&&!c.loading}", timeout=15000)
    pg.wait_for_timeout(500)
    s4 = pg.evaluate(ST)
    rng = pg.evaluate("""()=>{const c=T.CA.cur.activePane().chart,[a,b]=c.vis();let mn=1e18,mx=-1e18;
      for(let i=a;i<=b;i++){mn=Math.min(mn,c.bars[i][3]);mx=Math.max(mx,c.bars[i][2])}return [mn,mx]}""")
    check(s4["free"] and not s4["auto"] and s4["lo"] <= rng[0] and s4["hi"] >= rng[1],
          "BEBAS: ganti timeframe -> harga dipas-kan sekali ke bar yang tampil, mode bebas tetap aktif")
    pg.wait_for_timeout(1800)                                  # tata letak tersimpan (jeda 1,5 dtk)
    pg.reload()
    wait_chart(pg)
    s5 = pg.evaluate(ST)
    check(s5["free"] and s5["on"] and not s5["auto"] and s5["hi"] > s5["lo"], "BEBAS tersimpan per chart (sesudah reload tetap aktif)")
    pg.click("button[title^='Skala harga']")
    items = pg.evaluate("()=>[...document.querySelectorAll('.ca-pop .ca-mi')].map(b=>[b.querySelector('.l').textContent,b.classList.contains('on')])")
    check(["Pergerakan bebas", True] in items and ["Skala otomatis", False] in items, f"menu Skala harga: Pergerakan bebas tercentang {items[:2]}")
    pg.click(".ca-pop .ca-mi:has-text('Skala otomatis')")
    pg.wait_for_timeout(200)
    s6 = pg.evaluate(ST)
    check(not s6["free"] and s6["auto"] and not s6["on"] and not s6["cfg"], "Skala otomatis mematikan mode bebas")

    # ---------------------------------------------------------------- Ctrl = titik presisi O/H/L/C · Shift = garis lurus
    LAST = "()=>{const a=T.CA.cur.activePane().layer.store.list(),D=a[a.length-1];return D&&{tool:D.tool,id:D.id,pts:D.pts.map(q=>[q.t,q.p])}}"
    SNAP = "()=>{const c=T.CA.cur.activePane().chart,s=c.layer.crossSnap(c.cross);return s&&{snap:s.snap,p:c.fromY(s.y)}}"
    pg.evaluate("()=>{T.CA.cur.useTool('trend',true);T.CT.set('magnet',0)}")
    c = pg.evaluate("""()=>{const c=T.CA.cur.activePane().chart,r=c.ov.getBoundingClientRect();
      for(let i=c.lim-40;i>c.lim-240;i--){const b=c.bars[i],yh=c.toY(b[2]);if(yh>120&&yh<c.ph-240)return {x:r.left+c.xOf(i)+1,y:r.top+yh-30,exp:b[2]}}
      return null}""")
    pg.mouse.move(c["x"], c["y"], steps=3)
    pg.wait_for_timeout(80)
    sn0 = pg.evaluate(SNAP)
    pg.keyboard.down("Control")                                # ditekan tanpa menggeser mouse: crosshair langsung menempel
    pg.wait_for_timeout(80)
    sn1 = pg.evaluate(SNAP)
    shot(pg, "chart_ctrl_snap.png")
    pg.mouse.down()
    pg.mouse.up()
    pg.keyboard.up("Control")
    d1 = pg.evaluate("()=>{const L=T.CA.cur.activePane().layer;return L.draft?L.draft.pts.map(q=>q.p):null}")
    check(sn0 is not None and not sn0["snap"] and sn1 and sn1["snap"] and abs(sn1["p"] - c["exp"]) < 1e-6 and d1 and d1[0] == c["exp"],
          f"Ctrl: titik presisi tepat di High candle ({c['exp']}), crosshair ikut menempel, klik tidak langsung menutup garis")
    pg.mouse.move(c["x"] + 220, c["y"] + 80, steps=4)
    pg.keyboard.down("Shift")
    pg.wait_for_timeout(60)
    d2 = pg.evaluate("()=>T.CA.cur.activePane().layer.draft.pts.map(q=>q.p)")
    pg.keyboard.up("Shift")
    pg.wait_for_timeout(60)
    d3 = pg.evaluate("()=>T.CA.cur.activePane().layer.draft.pts.map(q=>q.p)")
    check(d2[1] == d2[0] and d3[1] != d3[0], "Shift ditekan / dilepas tanpa menggeser mouse: pratinjau garis langsung lurus / kembali")
    pg.keyboard.down("Shift")
    pg.mouse.move(c["x"] + 240, c["y"] + 70, steps=3)
    pg.mouse.down()
    pg.mouse.up()
    pg.keyboard.up("Shift")
    pg.wait_for_timeout(150)
    h1 = pg.evaluate(LAST)
    check(h1 and h1["tool"] == "trend" and h1["pts"][0][1] == h1["pts"][1][1] == c["exp"] and h1["pts"][1][0] > h1["pts"][0][0],
          "Shift: garis mendatar (harga kedua titik sama)")
    pg.evaluate("()=>T.CA.cur.useTool('trend',true)")
    pg.mouse.move(c["x"] - 200, c["y"] + 60, steps=3)
    pg.mouse.down()
    pg.mouse.up()
    pg.keyboard.down("Shift")
    pg.mouse.move(c["x"] - 194, c["y"] + 220, steps=4)
    pg.mouse.down()
    pg.mouse.up()
    pg.keyboard.up("Shift")
    pg.wait_for_timeout(150)
    v1 = pg.evaluate(LAST)
    check(v1 and v1["id"] != h1["id"] and v1["pts"][0][0] == v1["pts"][1][0] and v1["pts"][0][1] != v1["pts"][1][1],
          "Shift: garis tegak (waktu kedua titik sama)")
    shot(pg, "chart_shift_lines.png")
    pg.evaluate("()=>T.CT.set('tool','cursor')")
    m = pg.evaluate("""id=>{const L=T.CA.cur.activePane().layer,c=L.c,D=L.store.get(id),r=c.ov.getBoundingClientRect();
      return {x:r.left+(c.xOfT(D.pts[0].t)+c.xOfT(D.pts[1].t))/2,y:r.top+c.toY(D.pts[0].p)}}""", h1["id"])
    pg.mouse.move(m["x"], m["y"])
    pg.mouse.down()
    pg.keyboard.down("Shift")
    pg.mouse.move(m["x"] + 60, m["y"] + 25, steps=4)
    pg.mouse.move(m["x"] + 120, m["y"] + 45, steps=4)
    pg.mouse.up()
    pg.keyboard.up("Shift")
    pg.wait_for_timeout(150)
    mv = pg.evaluate("id=>T.CA.cur.activePane().layer.store.get(id).pts.map(q=>[q.t,q.p])", h1["id"])
    check([q[1] for q in mv] == [q[1] for q in h1["pts"]] and mv[0][0] > h1["pts"][0][0],
          "Shift + geser gambar: hanya mendatar (harga tetap, waktu bergeser)")
    tip = pg.evaluate("()=>T.CA.cur.tb.magnet.title")
    check("Ctrl" in tip and "Shift" in tip, "tooltip magnet menjelaskan Ctrl (titik presisi) & Shift (garis lurus)")
    pg.evaluate("()=>T.CA.cur.activePane().layer.store.clearAll()")
    pg.wait_for_timeout(1200)
    reset_workspace(pg)
    ctx.close()


def until(pg, js, arg=None, timeout=10000):
    try:
        pg.wait_for_function(js, arg=arg, timeout=timeout)
        return True
    except Exception:
        return False


def overview(b, errs):
    """Isi tab Overview lama di chart: Tabel data historis + CSV, Bandingkan (garis %), aset dari ticker / menu lain."""
    ctx = b.new_context(viewport={"width": 1500, "height": 860}, device_scale_factor=SCALE, accept_downloads=True)
    pg = ctx.new_page()
    watch(pg, errs)
    pg.goto(BASE + "/?key=admin-test#dashboard")
    pg.wait_for_timeout(1200)
    reset_workspace(pg)
    pg.goto(BASE + "/?key=admin-test#market")
    wait_chart(pg)
    st = pg.evaluate("()=>[location.hash,[...document.querySelectorAll('#view .tabs button')].map(b=>[b.dataset.id,b.classList.contains('on')])]")
    check(st == ["#market/chart", [["chart", True], ["heatmap", False]]], f"#market langsung membuka tab Chart (Overview dihapus) {st}")

    # ---------------------------------------------------------------- Tabel data historis (bar terbaru di atas) + CSV
    pg.locator(".ca-xs .ca-st").nth(0).click()
    pg.wait_for_selector(".tm-modal.ca-histm")
    t = pg.evaluate("""async()=>{const c=T.CA.cur.panes[0].chart,m=document.querySelector('.ca-histm'),L=m.querySelector('.ca-hlist');
      const R=()=>L.querySelectorAll('.ca-hr:not(.hd)'),r0=R()[0],n0=R().length,run=T.CE.closeOf(c.bars[c.lim][0],c.tf)>Date.now()/1000,k=run?1:0;
      const top=[r0.classList.contains('run'),R()[k].querySelector('.c').textContent,T.CE.fmtPrice(c.bars[c.lim-k][4],c.prec)];
      L.scrollTop=L.scrollHeight;await new Promise(f=>setTimeout(f,300));
      const hd=L.querySelector('.ca-hr.hd').getBoundingClientRect().top-L.getBoundingClientRect().top;
      return {title:m.querySelector('.tm-head b').textContent,head:m.querySelector('.ca-hinfo b').textContent,lim:c.lim,run,n0,n1:R().length,
        top,hd:Math.round(hd)}}""")
    exp = f"{t['lim']} bar tertutup + 1 berjalan" if t["run"] else f"{t['lim'] + 1} bar tertutup"
    check(t["title"] == "DATA HISTORIS · BTCUSDT.P · 1H" and t["head"] == exp, f"Tabel: judul & jumlah bar ({t['title']} · {t['head']})")
    check(t["top"][0] == t["run"] and t["top"][1] == t["top"][2] and t["n0"] == 150 and t["n1"] == 300 and 0 <= t["hd"] <= 1,
          f"Tabel: bar terbaru di atas (berjalan ditandai), 150 baris + 150 saat digulir, judul kolom tetap di atas {t}")
    shot(pg, "chart_table.png")
    with pg.expect_download() as dl:
        pg.click(".ca-histm button:has-text('Unduh CSV')")
    lines = open(dl.value.path()).read().strip().split("\n")
    bars = pg.evaluate("()=>{const c=T.CA.cur.panes[0].chart;return c.bars.slice(0,c.lim+1).map(b=>[b[0],b[1],b[2],b[3],b[4]])}")
    nc = len(bars) - (1 if t["run"] else 0)
    rows = [r.split(",") for r in lines[1:]]
    tcsv = [calendar.timegm(time.strptime(r[0], "%Y-%m-%d %H:%M:%S")) for r in rows]
    ohlc_ok = all(float(r[3]) <= min(float(r[1]), float(r[4])) and float(r[2]) >= max(float(r[1]), float(r[4])) for r in rows)
    check(lines[0] == "time_utc,open,high,low,close,volume" and tcsv == [x[0] for x in bars[:nc]] and ohlc_ok
          and all(x + 3600 <= time.time() for x in tcsv) and dl.value.suggested_filename.startswith("BTCUSDT.P_H1_"),
          f"CSV: {len(rows)} bar TERTUTUP saja (bar berjalan tidak ikut), waktu UTC = bar chart, OHLC valid ({dl.value.suggested_filename})")
    pg.keyboard.press("Escape")

    # ---------------------------------------------------------------- Bandingkan: pemilih pair mode pembanding
    pg.locator(".ca-xs .ca-st").nth(1).click()
    pg.wait_for_selector(".tm-modal.ca-pick")
    title = pg.locator(".ca-pick .tm-head b").inner_text()
    pg.keyboard.type("ethu", delay=15)
    pg.wait_for_timeout(200)
    pg.keyboard.press("Enter")
    pg.wait_for_function("()=>{const p=T.CA.cur.panes[0];return (p.cfg.cmp||[]).length===1&&p.chart.cmp[0].bars.length>0}", timeout=15000)
    st = pg.evaluate("()=>{const p=T.CA.cur.panes[0];return [p.cfg.sym,p.cfg.cmp,T.CA.cur.bCmp.classList.contains('on')]}")
    check(title.startswith("BANDINGKAN DENGAN") and st == ["BINANCE:BTCUSDT.P", ["BINANCE:ETHUSDT.P"], True],
          f"Bandingkan: pair dipilih jadi pembanding, pair chart tetap ({title} {st})")
    menu(pg, ".ca-xs .ca-st >> nth=1", "Tambah pembanding")
    pg.wait_for_selector(".tm-modal.ca-pick")
    pg.keyboard.type("emas")
    pg.wait_for_timeout(250)
    pg.keyboard.press("Enter")
    pg.wait_for_function("()=>{const p=T.CA.cur.panes[0];return p.cfg.cmp.length===2&&p.chart.cmp.every(s=>s.bars.length>0)}", timeout=15000)
    gold = pg.evaluate("()=>T.CA.cur.panes[0].chart.cmp[1].sym")
    n_main = pg.evaluate("()=>{const a=T.CA.cur,p=a.panes[0];a.addCmp(p,p.cfg.sym);a.addCmp(p,p.cfg.cmp[0]);return p.cfg.cmp.length}")
    pg.evaluate("()=>{const a=T.CA.cur,p=a.panes[0];a.addCmp(p,'YAHOO:ES=F');a.addCmp(p,'YAHOO:CL=F')}")
    pg.wait_for_function("()=>T.CA.cur.panes[0].chart.cmp.every(s=>s.bars.length>0)", timeout=15000)
    until(pg, "()=>T.CA.cur.live.key.split(',').length===4", timeout=3000)    # stream disambung ulang ±250 ms sesudah perubahan
    st = pg.evaluate("""()=>{const p=T.CA.cur.panes[0];return [p.cfg.cmp.length,[...document.querySelectorAll('#toasts .toast b')].some(b=>b.textContent==='Maksimal 3 pembanding'),
      [...document.querySelectorAll('.cx-lx .cx-cm')].map(e=>e.querySelector('b').textContent),T.CA.cur.live.key.split(',').length,
      [p.chart.meta.sym,...p.chart.cmp.map(s=>s.sym)],document.querySelectorAll('.cx-lx .cx-cm button[data-cx]').length,
      [...document.querySelectorAll('.cx-lx .cx-cm em')].every(e=>/^[+-]\\d+\\.\\d\\d%$/.test(e.textContent))]}""")
    check(gold.startswith("XAU") and n_main == 2 and st[0] == 3 and st[1], f"pembanding: alias 'emas' ({gold}), pair utama/duplikat ditolak, maks. 3 {st[:2]}")
    check(st[2] == st[4] and st[2][:3] == ["BTCUSDT.P", "ETHUSDT.P", gold] and st[5] == 3 and st[6] and st[3] == 4,
          f"legenda: pair utama + 3 pembanding (%, tombol ×); stream realtime 1 + 3 pair {st[2:]}")
    pg.wait_for_function("()=>T.CA.cur.live.ok", timeout=10000)
    last = "()=>{const s=T.CA.cur.panes[0].chart.cmp[0];return s.bars[s.bars.length-1].slice(0,5).join()}"
    c0 = pg.evaluate(last)
    check(until(pg, f"c0=>({last})()!==c0", c0), "pembanding ikut bergerak per tick realtime")
    lk = pg.evaluate(CMP_LEAK)
    check(len(lk) == 3 and all(x[1] > 0 and x[2] == 0 for x in lk), f"pembanding realtime: nilai as-of bar utama, tanpa bocoran masa depan {lk}")
    shot(pg, "chart_compare.png")

    # ---------------------------------------------------------------- replay: pembanding & tabel berhenti di titik replay
    pg.evaluate("()=>{const a=T.CA.cur,p=a.panes[0],c=p.chart;c.toRealtime();a.rpPickMode();a.rpPick(p,c.lim-150)}")
    pg.wait_for_timeout(1500)
    ok1 = all(x["ok"] for x in pg.evaluate(NO_LEAK)) and all(x[1] > 0 and x[2] == 0 for x in pg.evaluate(CMP_LEAK))
    for _ in range(5):
        pg.evaluate("()=>T.CA.cur.rpStep(1)")
        pg.wait_for_timeout(120)
    lk = pg.evaluate(CMP_LEAK)
    check(ok1 and all(x["ok"] for x in pg.evaluate(NO_LEAK)) and all(x[1] > 0 and x[2] == 0 for x in lk),
          f"replay + maju 5 bar: chart & pembanding hanya memakai bar yang sudah tutup {lk}")
    pg.evaluate("()=>T.CA.cur.history()")
    pg.wait_for_selector(".tm-modal.ca-histm")
    h = pg.evaluate("()=>[document.querySelector('.ca-hinfo b').textContent,!!document.querySelector('.ca-hrp'),T.CA.cur.panes[0].chart.lim]")
    check(h[0] == f"{h[2] + 1} bar tertutup" and h[1], f"Tabel saat replay: hanya sampai titik replay, bertanda REPLAY {h}")
    pg.keyboard.press("Escape")
    pg.evaluate("()=>T.CA.cur.rpExit()")
    pg.wait_for_timeout(1500)
    check(all(x["ok"] and x["rpl"] is None for x in pg.evaluate(NO_LEAK)), "keluar replay: kembali realtime")

    # ---------------------------------------------------------------- tersimpan, hapus lewat × dan menu
    cm = pg.evaluate("()=>T.CA.cur.panes[0].cfg.cmp")
    pg.wait_for_timeout(2200)
    pg.reload()
    wait_chart(pg)
    pg.wait_for_function("()=>{const c=T.CA.cur.panes[0].chart;return c.cmp.length===3&&c.cmp.every(s=>s.bars.length>0)}", timeout=15000)
    check(pg.evaluate("()=>T.CA.cur.panes[0].cfg.cmp") == cm, f"sesudah reload: pembanding bertahan {cm}")
    pg.click(f".cx-lx button[data-cx='{cm[2]}']")
    pg.wait_for_timeout(300)
    st = pg.evaluate("()=>[T.CA.cur.panes[0].cfg.cmp,T.CA.cur.panes[0].chart.cmp.length,T.CA.cur.live.key.split(',').length]")
    check(st == [cm[:2], 2, 3], f"× di legenda menghapus satu pembanding (stream ikut berkurang) {st}")
    menu(pg, ".ca-xs .ca-st >> nth=1", "Hapus semua pembanding")
    pg.wait_for_timeout(300)
    st = pg.evaluate("()=>[T.CA.cur.panes[0].cfg.cmp,document.querySelectorAll('.cx-lx .cx-cm').length,T.CA.cur.bCmp.classList.contains('on')]")
    check(st == [[], 0, False], f"menu Bandingkan: hapus semua pembanding {st}")

    # ---------------------------------------------------------------- aset dari menu lain (ticker, dashboard) -> chart
    pg.evaluate("()=>{location.hash='#dashboard'}")
    pg.wait_for_timeout(800)
    pg.evaluate("()=>T.openAsset('Gold')")
    pg.wait_for_function("()=>location.hash==='#market/chart'&&T.CA&&T.CA.cur&&!T.CA.cur.dead&&T.CA.cur.panes[0].cfg.sym==='YAHOO:GC=F'&&T.CA.cur.panes[0].chart.bars.length>0",
                         timeout=15000)
    check(True, "T.openAsset('Gold') (ticker / dashboard / pencarian) membuka XAUUSD futures di MARKET › Chart")
    tk = pg.evaluate("""async()=>{const u=(await (await fetch('/api/chart/symbols')).json()).uni||{};
      const e=[...document.querySelectorAll('#ticker .tk')].find(e=>{const id=u[e.dataset.sym.toUpperCase()];return id&&id!=='YAHOO:GC=F'});
      return e?[e.dataset.sym,u[e.dataset.sym.toUpperCase()]]:null}""")
    if tk:
        pg.locator(f'#ticker .tk[data-sym="{tk[0]}"]').first.dispatch_event("click")
        pg.wait_for_function("s=>T.CA&&T.CA.cur&&!T.CA.cur.dead&&T.CA.cur.panes[0].cfg.sym===s&&T.CA.cur.panes[0].chart.bars.length>0", arg=tk[1], timeout=15000)
    check(bool(tk), f"klik ticker {tk and tk[0]} membuka {tk and tk[1]} di chart")
    s0 = pg.evaluate("()=>T.CA.cur.panes[0].cfg.sym")
    pg.evaluate("()=>T.openAsset('US 13W')")
    pg.wait_for_function("()=>[...document.querySelectorAll('#toasts .toast b')].some(b=>b.textContent==='US 13W belum ada di Chart')", timeout=10000)
    wait_chart(pg)
    check(pg.evaluate("()=>T.CA.cur.panes[0].cfg.sym") == s0, "aset tanpa pair chart (US 13W): pemberitahuan, chart tetap")
    ctx.close()


LAST_X = "()=>{const c=T.CA.cur.activePane().chart;return c.xOf(c.lim)}"


def touch_drag(pg, cdp, x0, y0, dx, dy, steps=12):
    """Seret satu jari lewat CDP (pointerType 'touch' sungguhan, bukan mouse tiruan)."""
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x0, "y": y0, "id": 1}]})
    for k in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x0 + dx * k / steps, "y": y0 + dy * k / steps, "id": 1}]})
        pg.wait_for_timeout(16)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    pg.wait_for_timeout(250)


def pan_direction(b, errs):
    """Arah geser mengikuti jari/pointer: geser ke kanan = candle ke kanan, ke kiri = ke kiri (tablet sentuh, mouse, touchpad)."""
    ctx = b.new_context(viewport={"width": 1180, "height": 820}, has_touch=True, is_mobile=True)
    pg = ctx.new_page()
    watch(pg, errs)
    open_chart(pg)
    cdp = ctx.new_cdp_session(pg)
    r = plot(pg)
    cx, cy = r["l"] + r["w"] * .5, r["t"] + r["h"] * .5
    x0 = pg.evaluate(LAST_X)
    touch_drag(pg, cdp, cx, cy, 200, 0)
    x1 = pg.evaluate(LAST_X)
    check(abs((x1 - x0) - 200) < 6, f"sentuh: geser ke KANAN 200 px -> candle ikut ke kanan ({x1 - x0:+.0f} px)")
    touch_drag(pg, cdp, cx, cy, -300, 0)
    x2 = pg.evaluate(LAST_X)
    check(abs((x2 - x1) + 300) < 6, f"sentuh: geser ke KIRI 300 px -> candle ikut ke kiri ({x2 - x1:+.0f} px)")
    ctx.close()
    ctx = b.new_context(viewport={"width": 1500, "height": 860})
    pg = ctx.new_page()
    watch(pg, errs)
    open_chart(pg)
    r = plot(pg)
    cx, cy = r["l"] + r["w"] * .5, r["t"] + r["h"] * .5
    x0 = pg.evaluate(LAST_X)
    pg.mouse.move(cx, cy)
    pg.mouse.down()
    pg.mouse.move(cx + 150, cy, steps=8)
    pg.mouse.up()
    pg.wait_for_timeout(200)
    x1 = pg.evaluate(LAST_X)
    check(abs((x1 - x0) - 150) < 6, f"mouse: seret ke kanan 150 px -> candle ikut ke kanan ({x1 - x0:+.0f} px)")
    pg.mouse.move(cx, cy)
    pg.mouse.wheel(120, 0)                                      # touchpad/roda miring: gulir ke kanan = isi bergeser ke kiri
    pg.wait_for_timeout(200)
    x2 = pg.evaluate(LAST_X)
    check(x2 < x1 - 20, f"touchpad: gulir mendatar ke kanan -> isi chart bergeser ke kiri ({x2 - x1:+.0f} px)")
    ctx.close()


def mobile(p, b, errs):
    ctx = b.new_context(**p.devices["iPhone 13"])
    pg = ctx.new_page()
    watch(pg, errs)
    open_chart(pg)
    pg.evaluate("()=>T.CA.cur.setLayout('2h')")
    pg.wait_for_timeout(1500)
    vis = pg.evaluate("()=>T.CA.cur.panes.map(p=>getComputedStyle(p.el).display)")
    check(vis == ["block", "none"] and pg.locator(".ca-tabs button").count() == 2, "HP: satu chart per layar + tab chart")
    pg.locator(".ca-tabs button").nth(1).tap()
    pg.wait_for_timeout(400)
    check(pg.evaluate("()=>T.CA.cur.panes.map(p=>getComputedStyle(p.el).display)") == ["none", "block"], "HP: tab berpindah chart")
    # toolbar HP membungkus ke beberapa baris: semua tombol terlihat tanpa digeser ke samping
    tb = pg.evaluate("""()=>{const t=document.querySelector('.ca-top'),r=t.getBoundingClientRect();
      const k=[...t.children].filter(e=>e.offsetWidth>0),R=e=>e.getBoundingClientRect();
      const out=k.filter(e=>{const b=R(e);return b.left<r.left-1||b.right>r.right+1||b.right>innerWidth+1}).length;
      const cy=k.map(e=>{const b=R(e);return (b.top+b.bottom)/2}).sort((a,b)=>a-b);
      return {over:t.scrollWidth-t.clientWidth,out,rows:cy.filter((y,i)=>!i||y-cy[i-1]>12).length}}""")
    check(tb["over"] <= 1 and tb["out"] == 0 and tb["rows"] >= 2,
          f"HP: semua tombol toolbar terlihat (membungkus {tb['rows']} baris, tanpa geser) {tb}")
    # Tabel & Bandingkan: di HP tidak di bilah atas (hemat tempat), tetap ada di menu jenis chart ▾ dan klik kanan / tekan lama
    pg.locator(".ca-tym").tap()
    pg.locator(".ca-pop .ca-mi", has_text="Tabel data historis").tap()
    pg.wait_for_selector(".tm-modal.ca-histm")
    hm = pg.evaluate("""()=>{const L=document.querySelector('.ca-hlist'),b=document.querySelector('.ca-histm .tm-box').getBoundingClientRect();
      return [getComputedStyle(document.querySelector('.ca-xs')).display,L.scrollWidth-L.clientWidth,Math.round(b.left),Math.round(innerWidth-b.right)]}""")
    check(hm[0] == "none" and hm[1] <= 1 and hm[2] >= 0 and hm[3] >= 0, f"HP: tabel data historis dari menu ▾, muat selebar layar {hm}")
    shot(pg, "chart_mobile_table.png")
    pg.keyboard.press("Escape")
    pg.evaluate("()=>T.CA.cur.useTool('trend')")
    n0 = pg.evaluate("()=>T.CA.cur.activePane().layer.store.count()")
    r = pg.evaluate("()=>{const c=T.CA.cur.activePane().chart,r=c.ov.getBoundingClientRect();return {l:r.left,t:r.top,w:c.pw,h:c.ph}}")
    pg.touchscreen.tap(r["l"] + r["w"] * .25, r["t"] + r["h"] * .6)
    pg.wait_for_timeout(200)
    pg.touchscreen.tap(r["l"] + r["w"] * .75, r["t"] + r["h"] * .3)
    pg.wait_for_timeout(400)
    check(pg.evaluate("()=>T.CA.cur.activePane().layer.store.count()") == n0 + 1, "HP: garis tren digambar dengan 2 ketukan")
    fl = pg.evaluate("()=>{const f=T.CA.cur.flt,b=f.getBoundingClientRect(),p=T.CA.cur.activePane().el.getBoundingClientRect();return [Math.round(b.height),b.bottom<=p.bottom,b.top>p.top+p.height/2]}")
    check(fl[0] <= 44 and fl[1] and fl[2], f"HP: toolbar gambar satu baris di bawah chart {fl}")
    shot(pg, "chart_mobile.png")
    pg.evaluate("()=>{const L=T.CA.cur.activePane().layer;L.store.clearAll();T.CA.cur.setLayout('1')}")
    pg.wait_for_timeout(1200)
    ctx.close()


def tools_of(pg):
    return pg.evaluate("()=>T.CA.cur.panes[0].layer.store.list().map(d=>d.tool).sort()")


def draw(pg, tool, pts):
    pg.evaluate("k=>T.CA.cur.useTool(k)", tool)
    r = plot(pg)
    for fx, fy in pts:
        pg.mouse.click(r["l"] + r["w"] * fx, r["t"] + r["h"] * fy)
        pg.wait_for_timeout(60)
    pg.keyboard.press("Escape")


def menu(pg, opener, label):
    pg.click(opener)
    pg.wait_for_selector(".ca-pop")
    pg.click(f".ca-pop .ca-mi:has-text('{label}')")


def n_at(ctx, ip, sym):
    """Jumlah gambar pair `sym` milik alamat IP `ip` di server (lewat sesi user konteks ini)."""
    r = ctx.request.get(BASE + f"/api/chart/drawings?sym={sym}", headers={"CF-Connecting-IP": ip})
    return len(r.json().get("items") or [])


def user(b, errs):
    # Tanpa login: data chart per alamat IP. Server tiruan di 127.0.0.1 = cloudflared -> header CF-Connecting-IP dipercaya,
    # jadi tiap konteks browser bisa "datang" dari alamat IP berbeda. IP unik per jalan: server tiruan bisa dipakai berulang.
    n = uuid.uuid4().int % 150 + 50
    ipa, ipb, ipc = f"203.0.113.{n}", f"198.51.100.{n}", f"192.0.2.{n}"
    sym, vp = "BINANCE:BTCUSDT.P", {"width": 1366, "height": 768}
    # ---------------------------------------------------------------- user A: tab Chart langsung terbuka (tanpa login)
    ca = b.new_context(viewport=vp, extra_http_headers={"CF-Connecting-IP": ipa})
    pa = ca.new_page()
    watch(pa, errs)
    pa.goto(BASE + "/?key=user-test#market/chart")
    wait_chart(pa)
    check(pa.evaluate("()=>[T.role,location.hash,!!document.querySelector('.ca-gate,.ca-gin')]") == ["user", "#market/chart", False],
          "user: MARKET › Chart langsung terbuka tanpa login profil")
    tabs = pa.evaluate("()=>[...document.querySelectorAll('#view .tabs button')].map(b=>b.dataset.id)")
    check(tabs == ["chart", "heatmap"], f"user: tab Chart / Heatmap (Overview dihapus) {tabs}")
    me = pa.evaluate("()=>[T.CS.owner,T.CA.me.ip,(T.CS.tok||'').split('|')[0],T.CA.cur.panes[0].cfg.sym]")
    check(me == ["ip:" + ipa, ipa, "ip:" + ipa, sym], f"user A: data chart milik alamat IP-nya {me}")
    pa.click(".ca-data")
    pa.wait_for_selector(".ca-pop")
    head = pa.locator(".ca-pop").inner_text()
    pa.keyboard.press("Escape")
    check("IP " + ipa in head and "Profil" not in head and "PIN" not in head, "menu Data: menampilkan alamat IP, tanpa menu profil/PIN")
    shot(pa, "chart_user.png")
    code = lambda u: ca.request.get(BASE + u).status                            # noqa: E731
    st = [code(u) for u in ("/chart/app.js", "/api/chart/symbols", f"/api/chart/history?sym={sym}&tf=H1&limit=50",
                            f"/api/chart/drawings?sym={sym}", "/api/chart/drawn", "/api/chart/status", "/api/chart/owners")]
    check(st == [200, 200, 200, 200, 200, 403, 403], f"user: pair, riwayat & gambar IP-nya terbuka; status & daftar IP admin saja {st}")
    draw(pa, "fibret", [(.3, .7), (.6, .3)])
    pa.wait_for_timeout(2600)
    check(tools_of(pa) == ["fibret"] and n_at(ca, ipa, sym) == 1, "user A: Fibonacci digambar & tersimpan untuk IP A")
    shot(pa, "chart_user_a.png")
    # ---------------------------------------------------------------- user B (alamat IP lain): gambar A tidak terlihat
    cb = b.new_context(viewport=vp, extra_http_headers={"CF-Connecting-IP": ipb})
    pb = cb.new_page()
    watch(pb, errs)
    pb.goto(BASE + "/?key=user-test#market/chart")
    wait_chart(pb)
    check(pb.evaluate("()=>T.CA.cur.panes[0].cfg.sym") == sym and tools_of(pb) == [] and n_at(cb, ipb, sym) == 0,
          "user B (IP lain): pair yang sama kosong (Fibonacci IP A tidak terlihat)")
    draw(pb, "trend", [(.2, .6), (.8, .4)])
    pb.wait_for_timeout(2600)
    check(tools_of(pb) == ["trend"] and n_at(cb, ipb, sym) == 1, "user B: gambarnya sendiri tersimpan untuk IP B")
    pa.reload()
    wait_chart(pa)
    check(tools_of(pa) == ["fibret"], "user A sesudah reload: hanya gambar IP A (garis tren B tidak ikut)")
    # ---------------------------------------------------------------- perangkat lain di IP yang sama: data yang sama
    ca2 = b.new_context(viewport=vp)
    pa2 = ca2.new_page()
    pa2.set_extra_http_headers({"CF-Connecting-IP": ipa})
    watch(pa2, errs, http=False)                                   # 409 di bawah memang disengaja
    pa2.goto(BASE + "/?key=user-test#market/chart")
    wait_chart(pa2)
    check(tools_of(pa2) == ["fibret"], "perangkat kedua di IP A: gambar yang sama tanpa login")
    # ---------------------------------------------------------------- IP berganti saat halaman terbuka (HP pindah jaringan)
    pa2.set_extra_http_headers({"CF-Connecting-IP": ipc})
    draw(pa2, "hline", [(.5, .2)])
    pa2.wait_for_timeout(2600)
    check(n_at(ca2, ipa, sym) == 2 and n_at(ca2, ipc, sym) == 0,
          "IP berganti di tengah jalan: halaman yang terbuka tetap menyimpan ke IP A (tidak tercampur ke IP baru)")
    pa2.reload()
    wait_chart(pa2)
    check(pa2.evaluate("()=>T.CS.owner") == "ip:" + ipc and tools_of(pa2) == [], "muat ulang di IP baru: data IP baru (kosong)")
    # token halaman tidak sah lagi (mis. rahasia server berganti) -> 409 -> chart dibuka ulang, gambar tertahan ikut terkirim
    pa2.evaluate("()=>{T.CS.tok='ip:198.51.100.250|1|'+'0'.repeat(40)}")
    draw(pa2, "vline", [(.5, .5)])
    pa2.wait_for_function("()=>(T.CS.tok||'').startsWith('ip:" + ipc + "|')&&T.CA.cur&&!T.CA.cur.dead", timeout=15000)
    pa2.wait_for_timeout(2600)
    check(n_at(ca2, ipc, sym) == 1 and tools_of(pa2) == ["vline"] and "berubah" in pa2.locator("body").inner_text(),
          "token tidak sah: chart dibuka ulang (pemberitahuan), gambar yang tertahan tetap tersimpan untuk IP sekarang")
    # ---------------------------------------------------------------- admin: data sendiri + Data chart per IP
    cx = b.new_context(viewport=vp)
    px = cx.new_page()
    watch(px, errs)
    open_chart(px)
    px.evaluate("s=>T.CA.cur.setSym(T.CA.cur.panes[0],s)", sym)
    px.wait_for_function("s=>T.CA.cur.panes[0].cfg.sym===s&&T.CA.cur.panes[0].chart.bars.length>0", arg=sym, timeout=15000)
    px.wait_for_timeout(800)
    check(tools_of(px) == [] and srv_count(px, sym) == 0, "admin: gambar user tidak tercampur ke chart admin")
    menu(px, ".ca-data", "Data chart per IP")
    px.wait_for_selector(".tm-modal.cd-prm .cd-pr", timeout=10000)
    rows = px.evaluate("()=>[...document.querySelectorAll('.cd-prm .cd-pr')].map(r=>r.querySelector('b').textContent+' | '+r.querySelector('small').textContent)")
    ra, rb = next((r for r in rows if r.startswith("IP " + ipa + " |")), ""), next((r for r in rows if r.startswith("IP " + ipb + " |")), "")
    check(ra.startswith(f"IP {ipa} | 2 gambar") and rb.startswith(f"IP {ipb} | 1 gambar"), f"admin: daftar data per IP + jumlah gambar ({ra[:44]} / {rb[:44]})")
    shot(px, "chart_admin_ips.png")
    with px.expect_download() as dl:
        px.locator(".cd-prm .cd-pr", has_text="IP " + ipa + " ").locator("button:has-text('Unduh')").click()
    got = json.loads(open(dl.value.path(), encoding="utf-8").read())
    check(got["counts"]["drawings"] == 2 and ipa in dl.value.suggested_filename,
          f"admin: unduh cadangan data IP A ({got['counts']}, {dl.value.suggested_filename})")
    px.locator(".cd-prm .cd-pr", has_text="IP " + ipb + " ").locator("button:has-text('Hapus')").click()
    px.click(".cd-cfmm button:has-text('Hapus permanen')")
    px.wait_for_function("t=>![...document.querySelectorAll('.cd-prm .cd-pr b')].some(b=>b.textContent===t)", arg="IP " + ipb, timeout=10000)
    pb.reload()
    wait_chart(pb)
    check(tools_of(pb) == [] and n_at(cb, ipb, sym) == 0, "admin: data IP B dihapus; user B tetap bisa membuka chart (kosong)")
    px.keyboard.press("Escape")
    for c in (ca, cb, ca2):
        c.close()
    # ---------------------------------------------------------------- admin: header CSRF wajib untuk simpan
    # lewat request konteks (cookie sesi admin yang sama): 403 yang memang diharapkan tidak tercatat sebagai error halaman
    body = json.dumps({"sym": sym, "upsert": []})
    post = lambda hd: cx.request.post(BASE + "/api/chart/drawings", data=body, headers={"Content-Type": "application/json", **hd}).status   # noqa: E731
    st = [post({}), post({"X-Terminal-Chart": "1"})]
    check(st == [403, 200], f"admin: simpan tanpa header CSRF ditolak, dengan header diterima {st}")
    cx.close()


def main():
    t0 = time.time()
    with sync_playwright() as p:
        root = hasattr(os, "geteuid") and os.geteuid() == 0
        b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None, args=["--no-sandbox"] if root else [])
        errs = []
        desktop(b, errs)
        free_and_keys(b, errs)
        pan_direction(b, errs)
        overview(b, errs)
        mobile(p, b, errs)
        user(b, errs)
        check(not errs, f"tanpa error JavaScript ({errs[:3]})")
        b.close()
    print(f"\n{'SEMUA LULUS' if not fails else str(len(fails)) + ' GAGAL'} ({time.time() - t0:.0f} dtk)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
