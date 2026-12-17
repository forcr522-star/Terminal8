"""Uji UI MARKET > Chart · Data (cadangan) & Template gambar di Chromium:
template dari dialog pengaturan (simpan, timpa, Esc bertumpuk), pakai template dari toolbar melayang + undo, bawaan (★) untuk
gambar baru, kelola template (ganti nama, hapus, unduh), unduh cadangan, database dikosongkan (impor GANTI + cadangan otomatis
sebelum mengganti), dipulihkan dari file (GABUNGKAN), impor ulang tanpa perubahan, file .json.gz, file rusak, impor template saja,
template garis tren & Elliott (teks & posisi gambar tetap), tampilan HP, dan user: tanpa profil chart ditolak (403), dengan profil
hanya cadangan & template miliknya sendiri (data admin tidak ikut).

Jalankan server dengan dua kunci tiruan (admin 'admin-test', user 'user-test'):
    MOCK_KEYS=1 python tests/run_mock_server.py 8765 &
    python tests/ui_chart_data_check.py ./shots [scale]
"""
import gzip
import json
import os
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

from ui_chart_check import BASE, check, fails, open_chart, plot, reset_workspace, shot, watch

SYM = "BINANCE:BTCUSDT.P"
TMP = tempfile.mkdtemp(prefix="chart-data-")
EMPTY = dict(format="terminal-chart", version=1, kind="backup", scope="all", tpl_scope="all", drawings={}, templates=[])

# database CHART dikosongkan lewat API (impor GANTI dengan cadangan kosong) -> uji bisa diulang pada server yang sama
WIPE = """async f=>{const r=await fetch('/api/chart/import?mode=replace&parts=drawings,templates',{method:'POST',
  headers:{'X-Terminal-Chart':'1'},body:new Blob([JSON.stringify(f)])});
  await fetch('/api/chart/workspace',{method:'POST',headers:{'Content-Type':'application/json','X-Terminal-Chart':'1'},
    body:JSON.stringify({k:'laststyle',u:Date.now(),ws:{v:1,tools:{}}})});            // setelan terakhir alat gambar ikut dikosongkan
  return r.status}"""
ADD_FIB = """()=>{const p=T.CA.cur.panes[0],c=p.chart,b=c.bars,n=b.length,L=p.layer;
  const D=T.CT.newStyle({id:T.CS.newId(),tool:'fibret',pts:[{t:b[n-60][0],p:b[n-60][3]},{t:b[n-12][0],p:b[n-12][2]}],c:Date.now()},c.tf);
  L.store.add(D);L.select(D.id);return D.id}"""
# gaya gambar terpilih / template: tebal garis + warna level Fibonacci pertama (Fibonacci tidak punya warna garis utama)
SEL = "()=>{const D=T.CA.cur.panes[0].layer.selected();return D?{w:D.s.w,c:D.s.lv?D.s.lv[0].c:null}:null}"
TPLS = "t=>T.CS.tpl.list(t||null).map(x=>[x.name,x.s.w,x.s.lv?x.s.lv[0].c:null,!!x.def])"
LV0 = "()=>T.CT.TOOLS.fibret.def.lv[0].c"
SRV_TPLS = "async()=>(await T.rawFetch('chart/templates',{},{bg:true})).items.map(x=>x.name).sort()"


def file(name, data):
    p = os.path.join(TMP, name)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else json.dumps(data).encode())
    return p


def pick_w(pg, v):
    """Tebal garis di dialog pengaturan gambar (tombol garis ala TradingView)."""
    pg.click(".ct-props .cp-lb[data-k='w']")
    pg.wait_for_selector(".ca-pop.cp-lm")
    pg.click(f".ca-pop.cp-lm .ca-mi[data-v='{v}']")
    pg.wait_for_timeout(60)


def pick_lv0(pg, hexv):
    """Warna level pertama Fibonacci lewat pemilih warna (kode hex + Enter, Esc menutup pemilih saja)."""
    pg.locator(".ct-props .cp-lvg .cp-cb").first.click()
    pg.wait_for_selector(".ca-pop.cp-pop")
    pg.fill(".cp-pop .cp-hex", hexv)
    pg.press(".cp-pop .cp-hex", "Enter")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(100)


def ask_ready(pg):
    pg.wait_for_selector(".tm-modal.cd-askm")
    pg.wait_for_function("()=>document.activeElement&&document.activeElement.matches('.cd-askm input')", timeout=5000)


def menu_item(pg, text):
    pg.locator(".ca-pop .ca-mi .l", has_text=text).first.click()


def tpl_menu_on_top(pg):
    return pg.evaluate("""()=>{const m=document.querySelector('.ca-pop.cd-menu');if(!m)return false;const r=m.getBoundingClientRect();
      const e=document.elementFromPoint(r.left+r.width/2,r.top+Math.min(40,r.height/2));return m.contains(e)}""")


def importing(pg, path, mode=None):
    """Pilih file di dialog Impor (sudah terbuka) dan tunggu pratinjau server."""
    pg.locator(".cd-imp input[type=file]").set_input_files(path)
    pg.wait_for_function("()=>!document.querySelector('.cd-imp .cd-wait')&&document.querySelector('.cd-imp .cd-modes, .cd-imp .cd-pre .cd-note.err')",
                         timeout=10000)
    if mode:
        pg.locator(f".cd-imp .cd-mode input[value={mode}]").check()


def open_import(pg):
    pg.click(".ca-data")
    menu_item(pg, "Impor cadangan")
    pg.wait_for_selector(".tm-modal.cd-imp")


def desktop(b, errs):
    ctx = b.new_context(viewport={"width": 1500, "height": 860}, accept_downloads=True)
    pg = ctx.new_page()
    watch(pg, errs)
    pg.goto(BASE + "/?key=admin-test#dashboard")
    pg.wait_for_timeout(1000)
    check(pg.evaluate(WIPE, EMPTY) == 200, "persiapan: database CHART dikosongkan")
    pg.evaluate("()=>{for(const k of Object.keys(localStorage))if(k.startsWith('tm.chart.'))localStorage.removeItem(k)}")
    reset_workspace(pg)
    open_chart(pg)
    check(pg.locator(".ca-data").count() == 1, "tombol DATA di toolbar atas")

    # ---------------------------------------------------------------- template dari dialog pengaturan gambar
    pg.evaluate(ADD_FIB)
    pg.wait_for_timeout(200)
    pg.click(".ca-flt button[title^='Pengaturan gambar']")
    pg.wait_for_selector(".tm-modal.ct-props")
    lv_ok = pg.evaluate("""()=>{const r=document.querySelector('.ct-props .ct-rowc'),n=r.nextElementSibling;
      return r.scrollHeight<=r.clientHeight+1&&r.getBoundingClientRect().bottom<=n.getBoundingClientRect().top+1}""")
    check(lv_ok, "dialog Fibonacci: daftar level tidak menumpuk baris di bawahnya")
    pick_w(pg, 3)
    pg.click(".ct-props .ct-tplb")
    pg.wait_for_selector(".ca-pop.cd-menu")
    up = pg.evaluate("()=>document.querySelector('.ca-pop.cd-menu').getBoundingClientRect().bottom<=document.querySelector('.ct-props .ct-tplb').getBoundingClientRect().top+1")
    check(up, "menu Template terbuka ke atas (tombolnya tidak tertutup)")
    check(tpl_menu_on_top(pg), "menu Template tampil DI ATAS dialog pengaturan")
    shot(pg, "chart_tpl_menu.png")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    check(pg.locator(".ca-pop").count() == 0 and pg.locator(".tm-modal.ct-props").count() == 1, "Esc menutup menu saja, dialog pengaturan tetap")
    pg.click(".ct-props .ct-tplb")
    menu_item(pg, "Simpan setelan sebagai template")
    ask_ready(pg)
    name0 = pg.input_value(".cd-askm input")
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(150)
    lv0 = pg.evaluate(LV0)
    check(name0 == "Setelan 1" and pg.evaluate(TPLS, "fibret") == [["Setelan 1", 3, lv0, False]],
          f"simpan template 'Setelan 1' (tebal 3) dari dialog [{name0}]")
    pick_w(pg, 1)
    pick_lv0(pg, "ff0000")
    pg.click(".ct-props .ct-tplb")
    menu_item(pg, "Simpan setelan sebagai template")
    ask_ready(pg)
    pg.fill(".cd-askm input", "setelan 1")
    warn = pg.locator(".cd-askm .cd-note").inner_text()
    btn = pg.locator(".cd-askm .btn.on").inner_text()
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    check("ditimpa" in warn and btn.lower() == "timpa" and pg.locator(".tm-modal.cd-askm").count() == 0
          and pg.locator(".tm-modal.ct-props").count() == 1, "nama ganda -> peringatan 'Timpa'; Esc menutup dialog nama saja")
    pg.click(".ct-props .ct-tplb")
    menu_item(pg, "Simpan setelan sebagai template")
    ask_ready(pg)
    pg.fill(".cd-askm input", "Setelan 2")
    pg.click(".cd-askm .btn.on")
    pg.wait_for_timeout(100)
    pg.click(".ct-props .ct-tplb")
    menu_item(pg, "Setelan 1")
    prev = pg.evaluate(SEL)
    pg.click(".ct-props button:has-text('Batal')")
    pg.wait_for_timeout(150)
    after = pg.evaluate(SEL)
    check(prev["w"] == 3 and after["w"] != 3, f"pakai template di dialog = pratinjau, Batal mengembalikan ({prev['w']} -> {after['w']})")
    pg.click(".ca-flt button[title^='Pengaturan gambar']")
    pg.click(".ct-props .ct-tplb")
    menu_item(pg, "Setelan 2")
    pg.click(".ct-props button:has-text('OK')")
    pg.wait_for_timeout(900)
    check(pg.evaluate(SEL)["c"] == "#ff0000" and sorted(pg.evaluate(SRV_TPLS)) == ["Setelan 1", "Setelan 2"],
          "template 'Setelan 2' dipakai + OK; kedua template tersimpan di database")

    # ---------------------------------------------------------------- pakai template dari toolbar melayang + undo
    pg.click(".ca-flt button[title^='Template']")
    pg.wait_for_selector(".ca-pop.cd-menu")
    names = pg.locator(".ca-pop .ca-mi .l").all_inner_texts()
    menu_item(pg, "Setelan 1")
    w1 = pg.evaluate(SEL)["w"]
    r = plot(pg)
    pg.mouse.move(r["l"] + 20, r["t"] + 20)
    pg.keyboard.press("Control+z")
    pg.wait_for_timeout(100)
    w0 = pg.evaluate(SEL)
    check("Setelan 1" in names and "Setelan 2" in names and w1 == 3 and w0 and w0["w"] == 1 and w0["c"] == "#ff0000",
          f"toolbar melayang: pakai 'Setelan 1' lalu Ctrl+Z kembali ({w1} -> {w0 and w0['w']})")

    # ---------------------------------------------------------------- kelola template: bawaan, ganti nama, hapus, unduh
    pg.evaluate("()=>T.CS.tpl.put({id:T.CS.tplId(),tool:'trend',name:'Hapus saya',s:{c:'#00ff00',w:2}})")
    pg.click(".ca-data")
    menu_item(pg, "Template gambar")
    pg.wait_for_selector(".tm-modal.cd-tpm")
    check(pg.locator(".cd-tpm .cd-tr").count() == 3 and pg.locator(".cd-tpm .cd-tg").count() == 2, "kelola template: 3 template dalam 2 grup alat")
    pg.locator(".cd-tpm .cd-tr", has_text="Setelan 2").locator(".cd-star").click()
    pg.wait_for_timeout(100)
    check(pg.evaluate("()=>(T.CS.tpl.defaultFor('fibret')||{}).name") == "Setelan 2", "★ menjadikan 'Setelan 2' bawaan Fibonacci")
    pg.locator(".cd-tpm .cd-tr", has_text="Setelan 1").locator("button[title='Ganti nama']").click()
    ask_ready(pg)
    pg.fill(".cd-askm input", "Fibo Tebal")
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(100)
    d = pg.locator(".cd-tpm .cd-tr", has_text="Hapus saya").locator(".cd-del")
    d.click()
    armed = pg.evaluate("()=>T.CS.tpl.count()")
    d.click()
    pg.wait_for_timeout(100)
    check(armed == 3 and pg.evaluate(TPLS, "") == [["Fibo Tebal", 3, lv0, False], ["Setelan 2", 1, "#ff0000", True]],
          "ganti nama + hapus (klik dua kali) di kelola template")
    shot(pg, "chart_tpl_manager.png")
    with pg.expect_download() as dl:
        pg.click(".cd-tpm button:has-text('Unduh')")
    tfile = dl.value.path()
    tj = json.load(open(tfile))
    check(tj["format"] == "terminal-chart" and tj["kind"] == "templates" and tj["tpl_scope"] == "all"
          and sorted(t["name"] for t in tj["templates"]) == ["Fibo Tebal", "Setelan 2"] and dl.value.suggested_filename.endswith(".json"),
          f"unduh template -> {dl.value.suggested_filename}")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)

    # ---------------------------------------------------------------- gambar baru memakai bawaan (★)
    pg.evaluate("()=>T.CA.cur.useTool('fibret')")
    pg.mouse.click(r["l"] + r["w"] * .3, r["t"] + r["h"] * .7)
    pg.mouse.click(r["l"] + r["w"] * .6, r["t"] + r["h"] * .3)
    pg.wait_for_timeout(150)
    nd = pg.evaluate("()=>{const a=T.CA.cur.panes[0].layer.store.list(),D=a[a.length-1];return [a.length,D.tool,D.s.w,D.s.lv[0].c]}")
    check(nd == [2, "fibret", 1, "#ff0000"], f"Fibonacci baru otomatis memakai bawaan 'Setelan 2' {nd}")
    pg.keyboard.press("Escape")

    # ---------------------------------------------------------------- unduh cadangan
    pg.wait_for_timeout(1200)                                    # auto-save
    pg.click(".ca-data")
    menu_item(pg, "Unduh cadangan")
    pg.wait_for_selector(".tm-modal.cd-exp")
    pg.wait_for_function("()=>document.querySelector('.cd-exp .cd-sum .cd-kv')", timeout=8000)
    summary = pg.locator(".cd-exp .cd-sum").inner_text()
    shot(pg, "chart_backup_export.png")
    with pg.expect_download() as dl:
        pg.click(".cd-exp .cd-go")
    bfile = dl.value.path()
    bj = json.load(open(bfile))
    pg.wait_for_timeout(200)
    check(bj["kind"] == "backup" and bj["scope"] == "all" and len(bj["drawings"].get(SYM, [])) == 2 and len(bj["templates"]) == 2
          and bj["workspace"]["ws"]["panes"][0]["sym"] == SYM and pg.locator(".tm-modal.cd-exp").count() == 0,
          f"unduh cadangan: 2 gambar + 2 template + workspace ({dl.value.suggested_filename}; {' '.join(summary.split())})")
    pg.click(".ca-data")
    menu_item(pg, "Unduh cadangan")
    pg.wait_for_function("()=>document.querySelector('.cd-exp .cd-sum .cd-kv')", timeout=8000)
    pg.locator(".cd-exp .cd-opt", has_text="Pair aktif saja").locator("input").check()
    pg.locator(".cd-exp .cd-opt", has_text="Template gambar").locator("input").uncheck()
    with pg.expect_download() as dl:
        pg.click(".cd-exp .cd-go")
    one = json.load(open(dl.value.path()))
    check(one["scope"] == [SYM] and "templates" not in one and "BTCUSDT" in dl.value.suggested_filename,
          f"unduh cadangan pair aktif saja ({dl.value.suggested_filename})")

    # ---------------------------------------------------------------- database dikosongkan: impor GANTI (dengan cadangan dulu)
    open_import(pg)
    importing(pg, file("kosong.json", EMPTY))
    merge_off = pg.locator(".cd-imp .cd-go").is_disabled() and "Tidak ada yang berubah" in pg.locator(".cd-imp .cd-note").last.inner_text()
    pg.locator(".cd-imp .cd-mode input[value=replace]").check()
    rep = pg.locator(".cd-imp .cd-mode.rep").inner_text()
    check(merge_off and "dihapus" in rep, "cadangan kosong: GABUNGKAN tidak mengubah apa pun, GANTI akan menghapus")
    pg.click(".cd-imp .cd-go")
    pg.wait_for_selector(".tm-modal.cd-cfmm")
    cfm = pg.locator(".cd-cfmm").inner_text()
    with pg.expect_download() as dl:
        pg.click(".cd-cfmm .btn.on")
    pre_backup = json.load(open(dl.value.path()))
    pg.wait_for_selector(".tm-modal.cd-imp", state="detached", timeout=10000)
    pg.wait_for_timeout(500)
    st = pg.evaluate("()=>[T.CA.cur.panes[0].layer.store.count(),T.CS.tpl.count()]")
    check("DIHAPUS" in cfm and len(pre_backup["drawings"].get(SYM, [])) == 2 and st == [0, 0],
          f"GANTI: konfirmasi + cadangan otomatis diunduh dulu, lalu chart kosong {st}")

    # ---------------------------------------------------------------- dipulihkan dari file cadangan (GABUNGKAN)
    open_import(pg)
    importing(pg, bfile)
    info = pg.locator(".cd-imp .cd-pre").inner_text()
    check("null" not in info.lower(), "pratinjau impor tanpa teks 'null'")
    ws_on = pg.locator(".cd-imp .cd-opt", has_text="Workspace").locator("input").is_checked()
    shot(pg, "chart_backup_import.png")
    pg.click(".cd-imp .cd-go")
    pg.wait_for_selector(".tm-modal.cd-imp", state="detached", timeout=10000)
    pg.wait_for_timeout(600)
    st = pg.evaluate("""()=>{const L=T.CA.cur.panes[0].layer;return [L.store.count(),T.CS.tpl.count(),(T.CS.tpl.defaultFor('fibret')||{}).name,
      L.store.list().every(D=>L.geo(D,L.E()).prims.length>0)]}""")
    check(st == [2, 2, "Setelan 2", True] and "2 dipulihkan" in info, f"GABUNGKAN memulihkan gambar & template dari file {st}")
    check(not ws_on, "workspace tidak dicentang otomatis bila server sudah punya workspace")
    open_import(pg)
    importing(pg, bfile)
    check(pg.locator(".cd-imp .cd-go").is_disabled() and "sudah sama" in pg.locator(".cd-imp .cd-modes").inner_text(),
          "impor ulang file yang sama: tidak ada perubahan, tombol nonaktif")
    importing(pg, file("cadangan.json.gz", gzip.compress(open(bfile, "rb").read())))
    gz = pg.locator(".cd-imp .cd-pre").inner_text()
    importing(pg, file("rusak.json", b"{bukan json"))
    bad = pg.locator(".cd-imp .cd-pre").inner_text()
    check("2 gambar" in gz and "JSON" in bad and pg.locator(".cd-imp .cd-go").is_disabled(), "file .json.gz terbaca; file rusak ditolak dengan pesan")
    errs[:] = [e for e in errs if not (e.startswith("HTTP 422") and "/api/chart/import?dry=1" in e)]     # 422 file rusak memang diharapkan
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    pg.evaluate("""t=>{const dt=new DataTransfer();dt.items.add(new File([t],'cadangan.json',{type:'application/json'}));
      const el=document.querySelector('.ca-grid');for(const k of ['dragover','drop'])el.dispatchEvent(new DragEvent(k,{dataTransfer:dt,bubbles:true,cancelable:true}))}""",
                open(bfile).read())
    pg.wait_for_function("()=>document.querySelector('.cd-imp .cd-modes')", timeout=10000)
    check("cadangan.json" in pg.locator(".cd-imp .cd-drop").inner_text() and "BTCUSDT.P (2)" in pg.locator(".cd-imp .cd-pre").inner_text(),
          "file dijatuhkan ke chart -> dialog Impor langsung memeriksa file (pair & jumlah gambar)")
    pg.keyboard.press("Escape")

    # ---------------------------------------------------------------- impor template saja (dari kelola template)
    pg.evaluate("()=>{for(const t of T.CS.tpl.list())T.CS.tpl.del(t.id)}")
    pg.wait_for_timeout(700)
    pg.click(".ca-data")
    menu_item(pg, "Template gambar")
    pg.wait_for_selector(".tm-modal.cd-tpm")
    pg.click(".cd-tpm button:has-text('Impor')")
    pg.wait_for_selector(".tm-modal.cd-imp")
    title = pg.locator(".cd-imp .tm-head b").inner_text()
    importing(pg, tfile)
    parts = pg.evaluate("()=>[...document.querySelectorAll('.cd-imp .cd-opt input')].map(i=>i.checked)")
    pg.click(".cd-imp .cd-go")
    pg.wait_for_selector(".tm-modal.cd-imp", state="detached", timeout=10000)
    pg.wait_for_timeout(500)
    rows = pg.locator(".cd-tpm .cd-tr").count()
    check(title == "IMPOR TEMPLATE GAMBAR" and parts == [False, True, False] and rows == 2 and pg.evaluate("()=>T.CS.tpl.count()") == 2,
          f"impor file template dari kelola template: hanya template {parts}, {rows} baris kembali")
    pg.keyboard.press("Escape")
    ctx.close()


# gambar n titik (zig-zag di 70 bar terakhir) dengan gaya bawaan alat; txt = isi teks gambar (bukan bagian gaya)
ADD = """([tool,n,txt])=>{const p=T.CA.cur.panes[0],c=p.chart,b=c.bars,m=b.length,L=p.layer,pts=[];
  for(let i=0;i<n;i++){const k=m-70+i*10;pts.push({t:b[k][0],p:b[k][i%2?2:3]})}
  const D=T.CT.newStyle({id:T.CS.newId(),tool,pts,c:Date.now()},c.tf);if(txt)D.txt=txt;L.store.add(D);L.select(D.id);return D.id}"""
STYLE = """s=>{const L=T.CA.cur.panes[0].layer,D=L.selected(),before=T.CS.clone(T.CS.pack(D));D.s=Object.assign({},D.s||{},s);
  L.store.commit(D,before);L.select(D.id);return D.id}"""
CUR = "()=>{const D=T.CA.cur.panes[0].layer.selected();return D?{tool:D.tool,s:D.s||{},txt:D.txt||null,pts:JSON.stringify(D.pts)}:null}"


def tpl_from_toolbar(pg, item, name=None):
    """Menu Template di toolbar melayang gambar terpilih -> pilih item; name: isi dialog nama lalu Enter."""
    pg.click(".ca-flt button[title^='Template']")
    pg.wait_for_selector(".ca-pop.cd-menu")
    menu_item(pg, item)
    if name:
        ask_ready(pg)
        pg.fill(".cd-askm input", name)
        pg.keyboard.press("Enter")
    pg.wait_for_timeout(150)


def other_tools(b, errs):
    """Template berlaku untuk setiap alat (yang disebut pengguna: garis tren & Elliott), bukan hanya Fibonacci."""
    ctx = b.new_context(viewport={"width": 1500, "height": 860})
    pg = ctx.new_page()
    watch(pg, errs)
    pg.goto(BASE + "/?key=admin-test#dashboard")
    pg.wait_for_timeout(1000)
    pg.evaluate(WIPE, EMPTY)
    reset_workspace(pg)
    open_chart(pg)

    # garis tren: simpan gaya (pink, tebal 4, diperpanjang ke kiri) -> pakai ke garis tren lain yang punya teks
    pg.evaluate(ADD, ["trend", 2, None])
    pg.evaluate(STYLE, {"c": "#ff00aa", "w": 4, "el": True})
    tpl_from_toolbar(pg, "Simpan setelan", "Trend Pink")
    pg.evaluate(ADD, ["trend", 2, "Support kuat"])
    inh = pg.evaluate(CUR)["s"]                  # garis tren baru mewarisi setelan terakhir alat ini (tanpa teks)
    pg.evaluate(STYLE, {"c": "#00ff00", "w": 1, "el": False})
    before = pg.evaluate(CUR)
    tpl_from_toolbar(pg, "Trend Pink")
    after = pg.evaluate(CUR)
    check(inh.get("c") == "#ff00aa" and inh.get("w") == 4 and before["s"].get("c") == "#00ff00"
          and after["s"].get("c") == "#ff00aa" and after["s"].get("w") == 4 and after["s"].get("el") is True
          and after["txt"] == "Support kuat" and after["pts"] == before["pts"],
          "garis tren: garis baru mewarisi setelan terakhir; template 'Trend Pink' dipakai (warna, tebal, perpanjang); teks & posisi gambar tetap")

    # Elliott impuls: simpan "EW Kuning" -> pakai -> jadikan bawaan -> Elliott baru (digambar dengan klik) memakai bawaan
    pg.evaluate(ADD, ["ew_imp", 6, None])
    pg.evaluate(STYLE, {"c": "#ffd600", "w": 3, "d": 2})
    tpl_from_toolbar(pg, "Simpan setelan", "EW Kuning")
    pg.evaluate(ADD, ["ew_imp", 6, None])
    tpl_from_toolbar(pg, "EW Kuning")
    ew = pg.evaluate(CUR)["s"]
    tpl_from_toolbar(pg, "Jadikan bawaan")
    pg.keyboard.press("Escape")
    r = plot(pg)
    pg.evaluate("()=>T.CA.cur.useTool('ew_imp')")
    for i in range(6):
        pg.mouse.click(r["l"] + r["w"] * (.2 + i * .1), r["t"] + r["h"] * (.7 if i % 2 == 0 else .3))
        pg.wait_for_timeout(60)
    pg.wait_for_timeout(200)
    nd = pg.evaluate("()=>{const a=T.CA.cur.panes[0].layer.store.list().filter(D=>D.tool==='ew_imp'),D=a[a.length-1];return [a.length,D.s.c,D.s.w,D.s.d]}")
    check(ew.get("c") == "#ffd600" and ew.get("w") == 3 and ew.get("d") == 2 and nd == [3, "#ffd600", 3, 2]
          and (pg.evaluate("()=>(T.CS.tpl.defaultFor('ew_imp')||{}).name") or "") == "Bawaan",
          f"Elliott: template 'EW Kuning' dipakai, lalu jadi bawaan -> Elliott baru memakai gaya itu {nd}")

    pg.keyboard.press("Escape")
    pg.wait_for_timeout(900)
    pg.click(".ca-data")
    menu_item(pg, "Template gambar")
    pg.wait_for_selector(".tm-modal.cd-tpm")
    groups = pg.locator(".cd-tpm .cd-tg").all_inner_texts()
    check(sorted(pg.evaluate(SRV_TPLS)) == ["Bawaan", "EW Kuning", "Trend Pink"] and len(groups) == 2,
          f"template garis tren & Elliott tersimpan di database, dikelompokkan per alat {groups}")
    pg.keyboard.press("Escape")
    ctx.close()                                     # template dibiarkan: uji HP berikutnya memeriksa baris sungguhan


def mobile(p, b, errs):
    ctx = b.new_context(**p.devices["iPhone 13"])
    pg = ctx.new_page()
    watch(pg, errs)
    open_chart(pg)
    pg.click(".ca-data")
    menu_item(pg, "Template gambar")
    pg.wait_for_selector(".tm-modal.cd-tpm")
    over = pg.evaluate("()=>{const b=document.querySelector('.cd-tpm .tm-box').getBoundingClientRect();return b.right<=innerWidth+1&&b.left>=-1}")
    rows = pg.evaluate("()=>{const a=[...document.querySelectorAll('.cd-tpm .cd-tr')];return a.length>0&&a.every(r=>r.scrollWidth<=r.clientWidth+1)}")
    shot(pg, "chart_tpl_manager_hp.png")
    check(over and rows, "HP: kelola template muat di layar tanpa terpotong")
    pg.keyboard.press("Escape")
    ctx.close()


def user(b, errs):
    # tanpa login: data chart per alamat IP (server tiruan di 127.0.0.1 = cloudflared, header CF-Connecting-IP dipercaya)
    ctx = b.new_context(extra_http_headers={"CF-Connecting-IP": "198.51.100.77"})
    pg = ctx.new_page()
    pg.goto(BASE + "/?key=user-test#dashboard")
    pg.wait_for_timeout(1500)
    probe = """async()=>{const g=async(u,o)=>(await fetch(u,o)).status,H={'Content-Type':'application/json','X-Terminal-Chart':'1'};
      return [await g('/api/chart/export'),await g('/api/chart/datainfo'),await g('/api/chart/templates'),
              await g('/api/chart/templates',{method:'POST',headers:H,body:'{"upsert":[]}'}),await g('/api/chart/import?dry=1',{method:'POST',headers:H,body:'{}'}),
              await g('/chart/data.js'),await g('/api/chart/owners'),await g('/api/chart/profile',{method:'POST',headers:H,body:'{}'})]}"""
    st = pg.evaluate(probe)
    check(st[:6] == [200, 200, 200, 200, 422, 200] and st[6] == 403 and st[7] in (404, 405),
          f"user tanpa login: unduh/impor/template untuk data IP-nya sendiri, daftar per IP khusus admin {st}")
    own = pg.evaluate("""async()=>[(await (await fetch('/api/chart/templates')).json()).items.length,
      (await (await fetch('/api/chart/export')).json()).counts,(await (await fetch('/api/chart/me')).json()).owner]""")
    check(own[:2] == [0, {"pairs": 0, "drawings": 0, "templates": 0, "workspace": False}] and own[2] == "ip:198.51.100.77",
          f"user: gambar & template admin tidak ikut, data milik alamat IP-nya {own}")
    ctx.close()
    ctx = b.new_context()
    pg = ctx.new_page()
    pg.goto(BASE + "/?key=admin-test#dashboard")
    pg.wait_for_timeout(1000)
    st = pg.evaluate("""async()=>{const g=async h=>(await fetch('/api/chart/import?dry=1',{method:'POST',headers:h,body:'{}'})).status;
      return [await g({}),await g({'X-Terminal-Chart':'1'})]}""")
    check(st == [403, 422], f"admin: impor tanpa header CSRF ditolak, dengan header diperiksa isinya {st}")
    ctx.close()


def main():
    t0 = time.time()
    with sync_playwright() as p:
        root = hasattr(os, "geteuid") and os.geteuid() == 0
        b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None, args=["--no-sandbox"] if root else [])
        errs = []
        desktop(b, errs)
        other_tools(b, errs)
        mobile(p, b, errs)
        user(b, errs)
        check(not errs, f"tanpa error JavaScript ({errs[:3]})")
        b.close()
    print(f"\n{'SEMUA LULUS' if not fails else str(len(fails)) + ' GAGAL'} ({time.time() - t0:.0f} dtk)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
