"""Uji UI: dialog pengaturan gambar gaya TradingView (chart/props.js) + "setelan terakhir" per alat (tools.js · CT.last).

Yang diuji (browser sungguhan, mouse & keyboard):
  - tab Gaya · Teks · Koordinat · Visibilitas, pemilih warna (hex, kepekatan -> rgba), tebal & gaya garis, ujung panah,
    titik tengah, statistik + posisi, teks (isi, tebal), visibilitas per kelompok timeframe; pratinjau langsung, OK menyimpan
    1 langkah undo, Esc mengembalikan
  - gambar BARU alat yang sama memakai setelan terakhir (termasuk timeframe tersembunyi) TANPA isi teks; perubahan lewat
    toolbar melayang juga tercatat; "Kembalikan gaya pabrik" -> gambar baru kembali ke gaya pabrik
  - bertahan setelah muat ulang (localStorage) dan dari server (workspace "laststyle") saat localStorage kosong
  - per pemilik: user (IP) tidak mewarisi setelan admin
  - Fibonacci: grid level dua kolom, "Satu warna" menonaktifkan warna per level; alat teks: warna lengket, isi tidak

    MOCK_KEYS=1 python tests/run_mock_server.py 8765 &
    python tests/ui_chart_props_check.py [folder-screenshot]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright  # noqa: E402

from ui_chart_check import BASE, check, fails, open_chart, plot, reset_workspace, shot, watch  # noqa: E402

EMPTY = dict(format="terminal-chart", version=1, kind="backup", scope="all", tpl_scope="all", drawings={}, templates=[])
WIPE = """async f=>{const r=await fetch('/api/chart/import?mode=replace&parts=drawings,templates',{method:'POST',
  headers:{'X-Terminal-Chart':'1'},body:new Blob([JSON.stringify(f)])});
  await fetch('/api/chart/workspace',{method:'POST',headers:{'Content-Type':'application/json','X-Terminal-Chart':'1'},
    body:JSON.stringify({k:'laststyle',u:Date.now(),ws:{v:1,tools:{}}})});
  for(const k of Object.keys(localStorage))if(k.startsWith('tm.chart.'))localStorage.removeItem(k);return r.status}"""
SEL = "()=>{const D=T.CA.cur.panes[0].layer.selected();return D?JSON.parse(JSON.stringify({s:D.s||{},tfh:D.tfh||null,txt:D.txt??null,tool:D.tool})):null}"
LAST = "t=>{const x=T.CT.last.get(t);return x?JSON.parse(JSON.stringify(x)):null}"
SRV_LAST = "async()=>{const r=await fetch('/api/chart/workspace?k=laststyle',{headers:{'X-Terminal-Chart':'1'}});const j=await r.json();return j.ws?j.ws.tools:null}"
ADD = """([tool,txt])=>{const p=T.CA.cur.panes[0],c=p.chart,b=c.bars,n=b.length,L=p.layer,tl=T.CT.TOOLS[tool];
  const pts=tool.startsWith('fib')?[{t:b[n-60][0],p:b[n-60][3]},{t:b[n-12][0],p:b[n-12][2]}]:[{t:b[n-40][0],p:b[n-40][4]},{t:b[n-10][0],p:b[n-10][4]}];
  const D=T.CT.newStyle({id:T.CS.newId(),tool,pts:pts.slice(0,Math.max(1,tl.n)),c:Date.now()},c.tf);if(txt!=null)D.txt=txt;
  L.store.add(D);L.select(D.id);return D.id}"""
GEAR = ".ca-flt button[title^='Pengaturan gambar']"


def pick_color(pg, btn, hexv, alpha=None):
    """Klik tombol warna -> pemilih warna: isi kode hex (+ kepekatan %), lalu tutup dengan Esc."""
    btn.click()
    pg.wait_for_selector(".ca-pop.cp-pop")
    pg.fill(".cp-pop .cp-hex", hexv)
    pg.press(".cp-pop .cp-hex", "Enter")
    if alpha is not None:
        pg.locator(".cp-pop .cp-op input[type=range]").fill(str(alpha))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(120)


def pick_line(pg, scope, key, value):
    pg.click(f"{scope} .cp-lb[data-k='{key}']")
    pg.wait_for_selector(".ca-pop.cp-lm")
    pg.click(f".ca-pop.cp-lm .ca-mi[data-v='{value}']")
    pg.wait_for_timeout(80)


def tab(pg, name):
    pg.locator(".ct-props .cp-tabs button", has_text=name).click()
    pg.wait_for_timeout(80)


def run(b, out):
    errs = []
    ctx = b.new_context(viewport={"width": 1500, "height": 900})
    pg = ctx.new_page()
    watch(pg, errs)
    pg.goto(BASE + "/?key=admin-test#dashboard")
    pg.wait_for_timeout(1000)
    check(pg.evaluate(WIPE, EMPTY) == 200, "persiapan: database CHART + setelan terakhir dikosongkan")
    reset_workspace(pg)
    open_chart(pg)
    r = plot(pg)
    X = lambda f: r["l"] + r["w"] * f  # noqa: E731
    Y = lambda f: r["t"] + r["h"] * f  # noqa: E731

    # ---------------------------------------------------------------- gambar pertama: gaya pabrik
    pg.evaluate("()=>T.CA.cur.useTool('trend')")
    pg.mouse.click(X(.30), Y(.60))
    pg.mouse.click(X(.55), Y(.40))
    pg.wait_for_timeout(200)
    d0 = pg.evaluate(SEL)
    check(d0 and d0["tool"] == "trend" and d0["s"] == {} and d0["tfh"] is None, f"garis tren pertama memakai gaya pabrik ({d0 and d0['s']})")

    # ---------------------------------------------------------------- dialog: semua tab + kontrol TradingView
    pg.click(GEAR)
    pg.wait_for_selector(".tm-modal.ct-props")
    tabs = pg.locator(".ct-props .cp-tabs button").all_inner_texts()
    check([t.upper() for t in tabs] == ["GAYA", "TEKS", "KOORDINAT", "VISIBILITAS"], f"tab dialog garis tren {tabs}")
    shot(pg, "props_trend.png")
    pick_color(pg, pg.locator(".ct-props .cp-cb[data-k='c']").first, "ff0000")
    check(pg.evaluate(SEL)["s"].get("c") == "#ff0000" and pg.locator(".tm-modal.ct-props").count() == 1,
          "warna lewat kode hex = pratinjau langsung; Esc menutup pemilih saja")
    pg.locator(".ct-props .cp-cb[data-k='c']").first.click()
    pg.wait_for_selector(".ca-pop.cp-pop")
    on_top = pg.evaluate("""()=>{const p=document.querySelector('.ca-pop.cp-pop'),r=p.getBoundingClientRect();
      const e=document.elementFromPoint(r.left+r.width/2,r.top+12);return !!e&&p.contains(e)}""")
    check(on_top, "pemilih warna tampil di atas dialog")
    pg.locator(".cp-pop .cp-op input[type=range]").fill("50")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(100)
    check(pg.evaluate(SEL)["s"].get("c") == "rgba(255,0,0,0.5)", f"kepekatan 50% -> rgba ({pg.evaluate(SEL)['s'].get('c')})")
    pick_line(pg, ".ct-props", "w", 4)
    pick_line(pg, ".ct-props", "d", 2)
    pg.click(".ct-props .cp-seg[data-k='ar'] button[data-v='true']")
    pg.click(".ct-props .cp-ck[data-k='mp'] input")
    pg.click(".ct-props .cp-ck[data-k='st'] input")
    pg.click(".ct-props .cp-seg[data-k='stp'] button[data-v='c']")
    sub_on = pg.evaluate("()=>!document.querySelector(\".ct-props .cp-ck[data-k='stA'] input\").disabled")
    pg.click(".ct-props .cp-ck[data-k='stA'] input")
    s1 = pg.evaluate(SEL)["s"]
    check(s1.get("w") == 4 and s1.get("d") == 2 and s1.get("ar") is True and s1.get("mp") is True and s1.get("st") is True
          and s1.get("stp") == "c" and s1.get("stA") is False and sub_on, f"tebal/gaya garis, panah, titik tengah, statistik ({s1})")
    tab(pg, "Teks")
    pg.fill(".ct-props textarea", "Halo dunia")
    pg.click(".ct-props .cp-tg[data-k='b']")
    tab(pg, "Visibilitas")
    pg.locator(".ct-props .cp-vg", has_text="Menit").locator(".cp-ck input").click()
    vis = pg.evaluate(SEL)
    check(vis["tfh"] == ["M1", "M3", "M5", "M15", "M30"] and vis["txt"] == "Halo dunia" and vis["s"].get("b") is True,
          f"teks + tebal + sembunyikan kelompok Menit ({vis['tfh']})")
    tab(pg, "Koordinat")
    n_pts = pg.locator(".ct-props .cp-tab[data-tab='coord'] .ct-row").count()
    check(n_pts == 2, "tab Koordinat: 2 titik (harga & waktu)")
    shot(pg, "props_trend_vis.png")
    pg.click(".ct-props button:has-text('OK')")
    pg.wait_for_timeout(200)
    saved = pg.evaluate(SEL)
    check(pg.locator(".tm-modal.ct-props").count() == 0 and saved["s"] == vis["s"] and saved["txt"] == "Halo dunia", "OK menyimpan & menutup")
    last = pg.evaluate(LAST, "trend")
    check(last and last["s"] == saved["s"] and last.get("tfh") == saved["tfh"] and "txt" not in last["s"], "OK -> menjadi setelan terakhir garis tren (tanpa isi teks)")

    # ---------------------------------------------------------------- gambar baru = setelan terakhir, tanpa isi teks
    pg.evaluate("()=>T.CA.cur.useTool('trend')")
    pg.mouse.click(X(.35), Y(.75))
    pg.mouse.click(X(.60), Y(.70))
    pg.wait_for_timeout(200)
    d1 = pg.evaluate(SEL)
    check(d1["s"] == saved["s"] and d1["tfh"] == saved["tfh"] and not d1["txt"], f"garis tren BARU memakai setelan terakhir, isi teks tidak ikut ({d1['txt']!r})")

    # ---------------------------------------------------------------- Esc / Batal = tidak mengubah setelan terakhir
    pg.click(GEAR)
    pg.wait_for_selector(".tm-modal.ct-props")
    pick_color(pg, pg.locator(".ct-props .cp-cb[data-k='c']").first, "00ff00")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    check(pg.locator(".tm-modal").count() == 0 and pg.evaluate(SEL)["s"]["c"] == saved["s"]["c"] and pg.evaluate(LAST, "trend")["s"] == saved["s"],
          "Esc membatalkan pratinjau; setelan terakhir tetap")

    # ---------------------------------------------------------------- toolbar melayang juga tercatat
    pick_line(pg, ".ca-flt", "w", 1)
    pick_color(pg, pg.locator(".ca-flt .cp-cb[data-k='c']"), "2962ff", alpha=100)   # kepekatan 50% sebelumnya ikut bila tidak diubah
    pg.wait_for_timeout(150)
    fl = pg.evaluate(LAST, "trend")
    check(fl["s"]["w"] == 1 and fl["s"]["c"] == "#2962ff" and pg.evaluate(SEL)["s"]["c"] == "#2962ff",
          "toolbar melayang (tebal & warna) -> setelan terakhir")
    undo_ok = pg.evaluate("()=>{const s=T.CA.cur.panes[0].layer.store;s.undoOne();return T.CA.cur.panes[0].layer.selected().s.c}")
    check(undo_ok == "rgba(255,0,0,0.5)", f"warna dari toolbar melayang = 1 langkah undo ({undo_ok})")
    pg.evaluate("()=>T.CA.cur.panes[0].layer.store.redoOne()")

    # ---------------------------------------------------------------- muat ulang: dari localStorage
    pg.wait_for_timeout(1600)                                      # kirim ke server (jeda 1,2 dtk)
    srv = pg.evaluate(SRV_LAST)
    check(srv and srv.get("trend", {}).get("s", {}).get("c") == "#2962ff", "setelan terakhir tersimpan di server (workspace 'laststyle')")
    open_chart(pg)
    did = pg.evaluate(ADD, ["trend", None])
    d2 = pg.evaluate(SEL)
    check(did and d2["s"].get("c") == "#2962ff" and d2["s"].get("w") == 1 and d2["s"].get("ar") is True, "setelah muat ulang: gambar baru tetap memakai setelan terakhir")
    # ---------------------------------------------------------------- localStorage kosong: diambil dari server
    pg.evaluate("()=>{for(const k of Object.keys(localStorage))if(k.startsWith('tm.chart.last'))localStorage.removeItem(k)}")
    open_chart(pg)
    pg.wait_for_function("()=>!!T.CT.last.get('trend')", timeout=8000)
    pg.evaluate(ADD, ["trend", None])
    d3 = pg.evaluate(SEL)
    check(d3["s"].get("c") == "#2962ff" and d3["s"].get("st") is True, "perangkat lain (localStorage kosong): setelan terakhir diambil dari server")

    # ---------------------------------------------------------------- Fibonacci: grid level 2 kolom, satu warna
    pg.evaluate(ADD, ["fibret", None])
    pg.click(GEAR)
    pg.wait_for_selector(".tm-modal.ct-props")
    cols = pg.evaluate("()=>getComputedStyle(document.querySelector('.ct-props .cp-lvs')).gridTemplateColumns.split(' ').length")
    lv_ok = pg.evaluate("""()=>{const r=document.querySelector('.ct-props .cp-lvg'),n=r.nextElementSibling;
      return r.scrollHeight<=r.clientHeight+1&&(!n||r.getBoundingClientRect().bottom<=n.getBoundingClientRect().top+1)}""")
    check(cols == 2 and lv_ok, f"Fibonacci: grid level dua kolom tidak menumpuk ({cols} kolom)")
    pick_color(pg, pg.locator(".ct-props .cp-lvg .cp-cb").first, "00bcd4")
    pg.click(".ct-props .cp-ck[data-k='one'] input")
    dis = pg.evaluate("()=>[...document.querySelectorAll('.ct-props .cp-lvg .cp-cb')].every(b=>b.disabled)")
    pg.click(".ct-props .cp-seg[data-k='pct'] button[data-v='true']")
    pg.click(".ct-props button:has-text('OK')")
    pg.wait_for_timeout(150)
    fb = pg.evaluate(SEL)["s"]
    check(dis and fb["lv"][0]["c"] == "#00bcd4" and fb.get("one") is True and fb.get("pct") is True, "Fibonacci: warna level, satu warna (warna level nonaktif), nilai persen")
    pg.evaluate(ADD, ["fibret", None])
    check(pg.evaluate(SEL)["s"] == fb, "Fibonacci baru memakai setelan terakhir (level ikut)")
    shot(pg, "props_fib.png")

    # ---------------------------------------------------------------- alat teks: warna lengket, isi teks tidak
    pg.evaluate(ADD, ["text", "ABC rahasia"])
    pg.click(GEAR)
    pg.wait_for_selector(".tm-modal.ct-props")
    tabs_t = pg.locator(".ct-props .cp-tabs button").all_inner_texts()
    pick_color(pg, pg.locator(".ct-props .cp-cb[data-k='tc']").first, "ffeb3b")
    pg.click(".ct-props .cp-ck[data-k='bgon'] input")
    pg.click(".ct-props button:has-text('OK')")
    pg.wait_for_timeout(150)
    pg.evaluate("()=>T.CA.cur.useTool('text')")
    pg.mouse.click(X(.2), Y(.3))
    pg.wait_for_timeout(300)
    if pg.locator(".tm-modal.ct-txtm").count():
        pg.click(".ct-txtm button:has-text('OK')")
        pg.wait_for_timeout(150)
    tx = pg.evaluate(SEL)
    check([t.upper() for t in tabs_t] == ["TEKS", "KOORDINAT", "VISIBILITAS"] and tx["s"].get("tc") == "#ffeb3b" and tx["s"].get("bgon") is True
          and tx["s"].get("bg") and tx["txt"] != "ABC rahasia", f"teks baru: warna & latar lengket, isi teks tidak ({tx['txt']!r})")

    # ---------------------------------------------------------------- kembalikan gaya pabrik -> gambar baru gaya pabrik
    pg.evaluate(ADD, ["trend", None])
    pg.click(".ca-flt button[title^='Template']")
    pg.wait_for_selector(".ca-pop.cd-menu")
    pg.click(".ca-pop .ca-mi:has-text('Kembalikan gaya pabrik')")
    pg.wait_for_timeout(150)
    pg.evaluate(ADD, ["trend", None])
    check(pg.evaluate(SEL)["s"] == {}, "Kembalikan gaya pabrik -> garis tren baru kembali ke gaya pabrik")

    # ---------------------------------------------------------------- per pemilik: user tidak mewarisi setelan admin
    pg.evaluate(ADD, ["hline", None])
    pg.click(GEAR)
    pg.wait_for_selector(".tm-modal.ct-props")
    pick_color(pg, pg.locator(".ct-props .cp-cb[data-k='c']").first, "e91e63")
    pg.click(".ct-props button:has-text('OK')")
    pg.wait_for_timeout(1700)
    cu = b.new_context(viewport={"width": 1400, "height": 860})
    pu = cu.new_page()
    watch(pu, errs)
    open_chart(pu, "user-test")
    pu.wait_for_timeout(600)
    pu.evaluate(ADD, ["hline", None])
    hu = pu.evaluate(SEL)
    check(hu["s"].get("c") != "#e91e63", f"user (IP) tidak mewarisi setelan terakhir admin ({hu['s']})")
    cu.close()

    check(not errs, f"tanpa error JavaScript / HTTP ({errs[:4]})")
    ctx.close()


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.environ.setdefault("SHOTS", out)
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            run(b, out)
        finally:
            b.close()
    print(f"\n{'SEMUA LULUS' if not fails else str(len(fails)) + ' GAGAL'}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
