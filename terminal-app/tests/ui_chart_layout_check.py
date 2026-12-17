"""Uji tata letak MARKET > Chart di banyak ukuran layar: laptop kecil s.d. 4K, zoom browser 67-175 %, tablet, HP.

Untuk setiap ukuran: tab Chart mengisi sisa layar di bawah tab MARKET (tanpa scroll halaman, tanpa ruang kosong, tidak
terpotong), toolbar atas dan panel alat gambar tidak terpotong, kanvas setiap chart memenuhi panelnya (1 chart, 4 chart, mode
replay), tombol layar penuh menutupi seluruh layar, serta semua menu pop-up & dialog (timeframe, jenis chart, skala, tata letak,
alat gambar, Data, pemilih pair, pengaturan chart, pengaturan gambar, template, unduh/impor cadangan, data chart per IP) berada
di dalam layar tanpa isi yang terpotong. Chart USER (tanpa login, data per alamat IP) juga diperiksa di laptop & HP.

Jalankan server dengan dua kunci tiruan (admin 'admin-test', user 'user-test'):
    MOCK_KEYS=1 python tests/run_mock_server.py 8765 &
    python tests/ui_chart_layout_check.py ./shots
"""
import json
import os
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

from ui_chart_check import BASE, check, fails, open_chart, reset_workspace, shot, wait_chart, watch

# CSS px. Zoom browser di layar 1920x1080: 175 % -> 1097x617, 150 % -> 1280x720, 125 % -> 1536x864, 67 % -> 2866x1612
DESKTOP = [(1100, 600), (1097, 617), (1280, 720), (1366, 768), (1440, 900), (1536, 864), (1600, 900), (1920, 1080),
           (2560, 1440), (2866, 1612), (3840, 2160)]
TABLET = [(1024, 768), (1024, 600), (900, 1200), (768, 1024)]
PHONES = ["iPhone 13", "iPhone SE (3rd gen)", "iPhone SE", "Pixel 7", "Galaxy S9+", "iPhone 13 landscape",
          "iPad Mini", "Galaxy Tab S4", "iPad Pro 11 landscape"]
TAG = lambda name: name.replace(" ", "_").replace("+", "p").replace("(", "").replace(")", "")
FULL = {(1100, 600), (1366, 768), (1920, 1080), (3840, 2160), (1024, 768), (768, 1024)}   # ukuran dengan uji menu & dialog lengkap

TMP = tempfile.mkdtemp(prefix="chart-layout-")

GEO = """()=>{
  const R=e=>{if(!e)return null;const b=e.getBoundingClientRect();return {l:b.left,t:b.top,r:b.right,b:b.bottom,w:b.width,h:b.height}};
  const vis=e=>!!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden';
  const v=document.getElementById('view'),ca=document.querySelector('.ca'),cs=getComputedStyle(v);
  const top=ca.querySelector('.ca-top'),tools=ca.querySelector('.ca-tools'),tb=R(top);
  const kids=[...top.children].filter(vis);
  const out=kids.filter(x=>{const b=R(x);return b.r>tb.r+.5||b.l<tb.l-.5||b.b>tb.b+.5||b.t<tb.t-.5}).map(x=>x.className||x.tagName);
  const cy=kids.map(x=>{const b=R(x);return (b.t+b.b)/2}).sort((a,b)=>a-b),rows=cy.filter((y,i)=>!i||y-cy[i-1]>12).length;   // baris = kelompok titik tengah
  // isi tombol yang terpotong (teks/ikon lebih lebar dari tombolnya)
  const clipped=[...ca.querySelectorAll('.ca-top button,.ca-top label')].filter(vis).filter(b=>b.scrollWidth>b.clientWidth+1).map(b=>b.className);
  const orphan=[...ca.querySelectorAll('.ca-grid>.ca-pane')].filter(p=>!p.querySelector('canvas')).length;
  const panes=[...ca.querySelectorAll('.ca-pane')].filter(vis).map(p=>{const c=p.querySelector('canvas');return {p:R(p),c:R(c),cw:c?c.width:0,ch:c?c.height:0}});
  const rb=ca.querySelector('.ca-rbar');
  return {iw:innerWidth,ih:innerHeight,dpr:devicePixelRatio,sw:document.scrollingElement.scrollWidth,sh:document.scrollingElement.scrollHeight,
    vsh:v.scrollHeight,vch:v.clientHeight,vsw:v.scrollWidth,vcw:v.clientWidth,vb:R(v),
    pad:{t:parseFloat(cs.paddingTop),b:parseFloat(cs.paddingBottom),l:parseFloat(cs.paddingLeft),r:parseFloat(cs.paddingRight)},
    ca:R(ca),fs:ca.classList.contains('fs'),top:tb,rows,out,clipped,host:R(document.querySelector('.ca-host')),
    tabs:R(document.querySelector('#view>.tabs')),
    tools:vis(tools)?Object.assign(R(tools),{sh:tools.scrollHeight,ch:tools.clientHeight,oy:getComputedStyle(tools).overflowY,
      more:!!ca.querySelector('.ca-tsc.dn.on')}):null,
    main:R(ca.querySelector('.ca-main')),grid:R(ca.querySelector('.ca-grid')),panes,orphan,
    rbar:vis(rb)?Object.assign(R(rb),{sw:rb.scrollWidth,cw:rb.clientWidth}):null,
    font:parseFloat(getComputedStyle(ca.querySelector('.ca-sym b')).fontSize),btn:R(ca.querySelector('.ca-top .ca-b'))};
}"""

# kotak pop-up / dialog yang sedang terbuka: di dalam layar? isi terpotong (bergulir tidak mungkin)?
BOX = """sel=>{
  const els=[...document.querySelectorAll(sel)].filter(e=>e.getClientRects().length);if(!els.length)return null;
  const e=els[els.length-1],b=e.getBoundingClientRect();
  const sc=[e,...e.querySelectorAll('*')].filter(x=>{const s=getComputedStyle(x);return /(auto|scroll)/.test(s.overflowY)});
  // elemen yang lebih lebar dari kotaknya (terpotong horizontal) - abaikan teks yang memang dipotong "…"
  const wide=[...e.querySelectorAll('*')].filter(x=>{if(!x.getClientRects().length)return false;const r=x.getBoundingClientRect();
    return r.width>0&&(r.right>b.right+1||r.left<b.left-1)&&getComputedStyle(x).position!=='fixed'}).slice(0,4).map(x=>x.className||x.tagName);
  const vert=e.scrollHeight>e.clientHeight+1&&!sc.length;
  return {l:b.left,t:b.top,r:b.right,b:b.bottom,w:b.width,h:b.height,iw:innerWidth,ih:innerHeight,wide,vert,
          scroll:sc.some(x=>x.scrollHeight>x.clientHeight+1)};
}"""

ADD_FIB = """()=>{const p=T.CA.cur.panes[0],c=p.chart,b=c.bars,n=b.length,L=p.layer;
  const D=T.CT.newStyle({id:T.CS.newId(),tool:'fibret',pts:[{t:b[n-60][0],p:b[n-60][3]},{t:b[n-12][0],p:b[n-12][2]}],c:Date.now()},c.tf);
  L.store.add(D);L.select(D.id);return D.id}"""


def near(a, b, tol=1.5):
    return abs(a - b) <= tol


def layout_ok(g, tag, need_fill=True, min_pane=True):
    """Invarian tata letak satu keadaan (dikembalikan sebagai daftar masalah)."""
    bad = []
    if g["sw"] > g["iw"] + 1 or g["sh"] > g["ih"] + 1:
        bad.append(f"halaman bergulir {g['sw']}x{g['sh']} > {g['iw']}x{g['ih']}")
    if not g["fs"] and (g["vsh"] > g["vch"] + 1 or g["vsw"] > g["vcw"] + 1):
        bad.append(f"isi #view terpotong {g['vsw']}x{g['vsh']} > {g['vcw']}x{g['vch']}")
    ca = g["ca"]
    if g["fs"]:
        if not (near(ca["l"], 0) and near(ca["t"], 0) and near(ca["r"], g["iw"]) and near(ca["b"], g["ih"])):
            bad.append(f"layar penuh tidak menutupi layar {ca}")
    elif need_fill:
        vb, p, hs, tb = g["vb"], g["pad"], g["host"], g["tabs"]
        exp = dict(l=vb["l"] + p["l"], t=hs["t"], r=vb["r"] - p["r"], b=vb["b"] - p["b"])
        if not all(near(ca[k], exp[k], 2) for k in exp):
            bad.append(f"CHART tidak mengisi area menu: {[(k, round(ca[k]), round(exp[k])) for k in exp]}")
        if not tb or hs["t"] < tb["b"] - 0.5 or hs["t"] - tb["b"] > 30:
            bad.append(f"chart tidak tepat di bawah tab MARKET (tab {tb and round(tb['b'])}, chart {round(hs['t'])})")
        if vb["b"] > g["ih"] + 1:
            bad.append(f"area menu melewati bawah layar ({vb['b']:.0f} > {g['ih']})")
    if ca["b"] > g["ih"] + 1 or ca["r"] > g["iw"] + 1:
        bad.append("CHART keluar dari layar")
    if g["out"]:
        bad.append(f"toolbar: elemen keluar kotak {g['out']}")
    if g["clipped"]:
        bad.append(f"toolbar: isi tombol terpotong {g['clipped'][:4]}")
    t = g["tools"]
    if t and t["sh"] > t["ch"] + 1 and (t["oy"] not in ("auto", "scroll") or not t["more"]):
        bad.append(f"panel alat gambar terpotong ({t['sh']} > {t['ch']}) tanpa gulir / penanda ▼")
    if g["iw"] >= 1100 and g["rows"] > 1 and not g["fs"]:
        bad.append(f"toolbar {g['rows']} baris di layar desktop {g['iw']} px")
    if not g["panes"]:
        bad.append("tidak ada chart")
    if g["orphan"]:
        bad.append(f"{g['orphan']} panel chart kosong tertinggal di grid")
    for i, pn in enumerate(g["panes"]):
        p, c = pn["p"], pn["c"]
        if not c or c["w"] < p["w"] - 4 or c["h"] < p["h"] - 4:
            bad.append(f"chart {i + 1}: kanvas {c and (round(c['w']), round(c['h']))} tidak memenuhi panel {(round(p['w']), round(p['h']))}")
        if min_pane and (p["w"] < 150 or p["h"] < 110):
            bad.append(f"chart {i + 1} terlalu kecil {(round(p['w']), round(p['h']))}")
        if p["b"] > g["main"]["b"] + 1 or p["r"] > g["main"]["r"] + 1:
            bad.append(f"chart {i + 1} keluar dari area chart")
    rb = g["rbar"]
    if rb and (rb["b"] > g["ih"] + 1 or rb["sw"] > rb["cw"] + 1):
        bad.append(f"bar replay terpotong {rb}")
    if bad:
        print(f"   [{tag}] " + " | ".join(bad))
    return bad


def box_ok(pg, sel, what):
    b = pg.evaluate(BOX, sel)
    if not b:
        return [f"{what}: tidak terbuka"]
    bad = []
    if b["l"] < -1 or b["t"] < -1 or b["r"] > b["iw"] + 1 or b["b"] > b["ih"] + 1:
        bad.append(f"{what}: keluar layar ({b['l']:.0f},{b['t']:.0f},{b['r']:.0f},{b['b']:.0f}) di {b['iw']}x{b['ih']}")
    if b["wide"]:
        bad.append(f"{what}: isi terpotong ke samping {b['wide']}")
    if b["vert"]:
        bad.append(f"{what}: isi terpotong ke bawah tanpa gulir")
    return bad


def popups(pg, size):
    """Semua menu pop-up toolbar + dialog di satu ukuran layar. Mengembalikan daftar masalah."""
    bad = []
    mobile = pg.evaluate("()=>innerWidth<=760")

    def menu(click, what):
        pg.click(click)
        pg.wait_for_timeout(120)
        bad.extend(box_ok(pg, ".ca-pop", what))
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(80)

    if not mobile:
        menu(".ca-top .ca-tfm", "menu timeframe")
        menu(".ca-top .ca-tym", "menu jenis chart")
        menu(".ca-top button[title^='Skala harga']", "menu skala")
        menu(".ca-top button[title^='Tata letak']", "menu tata letak")
    menu(".ca-top .ca-data", "menu Data")
    if not mobile:
        # menu alat gambar (fibonacci) dari panel kiri: klik kanan / tekan lama tombol grup
        g = pg.locator(".ca-tools .ca-tb .ca-tbm").nth(1)
        if g.count():
            g.click()
            pg.wait_for_timeout(120)
            bad.extend(box_ok(pg, ".ca-pop", "menu alat gambar"))
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(80)

    def dialog(open_js, sel, what, close=True):
        pg.evaluate(open_js)
        pg.wait_for_selector(sel, timeout=8000)
        pg.wait_for_timeout(200)
        bad.extend(box_ok(pg, sel + " .tm-box", what))
        if close:
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(150)

    dialog("()=>T.CA.cur.openPicker(T.CA.cur.activePane())", ".tm-modal.ca-pick", "pemilih pair")
    dialog("()=>T.CA.cur.settings()", ".tm-modal.ca-setm", "pengaturan chart")
    pg.evaluate(ADD_FIB)
    dialog("()=>{const L=T.CA.cur.panes[0].layer;T.CT.openProps(L.selected(),L)}", ".tm-modal.ct-props", "pengaturan gambar (Fibonacci)", close=False)
    tb = pg.locator(".ct-props .ct-tplb")
    if tb.count():
        tb.click()
        pg.wait_for_timeout(150)
        bad.extend(box_ok(pg, ".ca-pop", "menu template di dialog"))
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(80)
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    dialog("()=>T.CD.manager({})", ".tm-modal.cd-tpm", "kelola template")
    dialog("()=>T.CD.exportDlg(T.CA.cur)", ".tm-modal.cd-exp", "unduh cadangan")
    pg.evaluate("()=>T.CD.importDlg(T.CA.cur)")
    pg.wait_for_selector(".tm-modal.cd-imp")
    pg.locator(".cd-imp input[type=file]").set_input_files(BACKUP)
    pg.wait_for_function("()=>!document.querySelector('.cd-imp .cd-wait')&&document.querySelector('.cd-imp .cd-modes, .cd-imp .cd-note.err')", timeout=10000)
    pg.wait_for_timeout(150)
    bad.extend(box_ok(pg, ".tm-modal.cd-imp .tm-box", "impor (pratinjau)"))
    shot(pg, f"chart_layout_import_{size}.png")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(150)
    dialog("()=>T.CA.cur.objects()", ".tm-modal.ca-objm", "daftar objek")
    dialog("()=>T.CD.ownersDlg()", ".tm-modal.cd-prm", "data chart per IP (admin)")
    pg.evaluate("()=>{const L=T.CA.cur.panes[0].layer;for(const D of L.store.list())L.store.del(D.id)}")
    if bad:
        print("   [menu/dialog] " + " | ".join(bad))
    return bad


def sweep(pg, size, full):
    """Satu ukuran: 1 chart, 4 chart, replay, layar penuh (+ menu & dialog). Mengembalikan jumlah masalah."""
    problems = []
    open_chart(pg)
    pg.wait_for_timeout(300)
    g = pg.evaluate(GEO)
    problems += layout_ok(g, "1 chart")
    info = f"toolbar {g['rows']} baris, tombol {g['btn']['h']:.0f}px, huruf pair {g['font']:.1f}px, alat " \
           f"{'gulir' if g['tools'] and g['tools']['sh'] > g['tools']['ch'] + 1 else 'muat'}"
    shot(pg, f"chart_layout_{size}.png")
    if full:
        problems += popups(pg, size)
    pg.evaluate("()=>T.CA.cur.setLayout('4')")
    pg.wait_for_timeout(700)
    problems += layout_ok(pg.evaluate(GEO), "4 chart")
    if full:
        shot(pg, f"chart_layout_{size}_4.png")
    pg.evaluate("()=>T.CA.cur.rpToggle()")
    pg.wait_for_timeout(300)
    problems += layout_ok(pg.evaluate(GEO), "replay")
    pg.evaluate("()=>T.CA.cur.rpToggle()")
    pg.evaluate("()=>T.CA.cur.setLayout('1')")
    pg.wait_for_timeout(400)
    auto = g["fs"]                                   # HP mendatar: chart otomatis layar penuh
    if (g["ih"] < 520 and g["iw"] > g["ih"]) and not auto:
        problems.append("HP mendatar: chart tidak otomatis layar penuh")
    pg.evaluate("()=>T.CA.cur.fullscreen()")
    pg.wait_for_timeout(400)
    # keluar dari layar penuh otomatis = pilihan pengguna: chart kecil di bawah header, tetapi tidak boleh terpotong
    problems += layout_ok(pg.evaluate(GEO), "keluar layar penuh otomatis" if auto else "layar penuh", min_pane=not auto)
    pg.evaluate("()=>T.CA.cur.fullscreen()")
    pg.wait_for_timeout(300)
    problems += layout_ok(pg.evaluate(GEO), "layar penuh lagi" if auto else "keluar layar penuh")
    check(not problems, f"{size}: Market › Chart memenuhi layar tanpa terpotong ({info})" + (f" -> {problems[:3]}" if problems else ""))
    return len(problems)


def user_layout(p, b, errs):
    """Chart USER (tanpa login: data per alamat IP) di laptop & HP: langsung tampil penuh, tanpa gerbang profil."""
    sizes = [("1100x600", {"viewport": {"width": 1100, "height": 600}}), ("1920x1080", {"viewport": {"width": 1920, "height": 1080}})]
    sizes += [(TAG(n), p.devices[n]) for n in ("iPhone 13", "iPhone SE", "Galaxy S9+", "iPhone 13 landscape")]
    for i, (tag, opt) in enumerate(sizes):
        ctx = b.new_context(**opt, extra_http_headers={"CF-Connecting-IP": f"198.51.100.{200 + i}"})
        pg = ctx.new_page()
        watch(pg, errs)
        pg.goto(BASE + "/?key=user-test#market/chart")
        wait_chart(pg)
        g = pg.evaluate(GEO)
        bad = layout_ok(g, "user")
        if pg.locator(".ca-gate, .ca-gin").count():
            bad.append("gerbang login profil masih tampil")
        owner = pg.evaluate("()=>T.CS.owner")
        if owner != f"ip:198.51.100.{200 + i}":
            bad.append(f"pemilik data {owner}")
        shot(pg, f"chart_user_{tag}.png")
        check(not bad, f"{tag}: chart user langsung tampil penuh tanpa login (data per IP)" + (f" -> {bad[:3]}" if bad else ""))
        ctx.close()


def main():
    global BACKUP
    out = sys.argv[1] if len(sys.argv) > 1 else "./shots"
    os.environ.setdefault("SHOTS", out)
    t0 = time.time()
    # file cadangan contoh (3 pair) untuk pratinjau impor
    D = lambda i: dict(id=f"lay{i:04d}", tool="trend", pts=[dict(t=1700000000000 + i * 3600000, p=100 + i), dict(t=1700003600000 + i * 3600000, p=101 + i)], s={}, u=1, c=1)
    BACKUP = os.path.join(TMP, "cadangan.json")
    with open(BACKUP, "w") as f:
        json.dump(dict(format="terminal-chart", version=1, kind="backup", scope="all", exported_at="2026-12-03T00:00:00Z",
                       drawings={"BINANCE:BTCUSDT.P": [D(1), D(2)], "BINANCE:ETHUSDT.P": [D(3)], "YAHOO:6E=F": [D(4)]}, templates=[]), f)
    with sync_playwright() as p:
        root = hasattr(os, "geteuid") and os.geteuid() == 0
        b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None, args=["--no-sandbox"] if root else [])
        errs = []
        ctx = b.new_context(viewport={"width": 1366, "height": 768})
        pg = ctx.new_page()
        pg.goto(BASE + "/?key=admin-test#dashboard")
        pg.wait_for_timeout(800)
        reset_workspace(pg)
        ctx.close()
        only = set(filter(None, os.environ.get("CHART_LAYOUT_ONLY", "").split(",")))      # mis. 1100x600,iPhone_13
        for w, hh in DESKTOP + TABLET:
            if only and f"{w}x{hh}" not in only:
                continue
            ctx = b.new_context(viewport={"width": w, "height": hh})
            pg = ctx.new_page()
            watch(pg, errs)
            sweep(pg, f"{w}x{hh}", (w, hh) in FULL)
            reset_workspace(pg)
            ctx.close()
        for name in PHONES:
            if only and TAG(name) not in only:
                continue
            ctx = b.new_context(**p.devices[name])
            pg = ctx.new_page()
            watch(pg, errs)
            sweep(pg, TAG(name), name in ("iPhone 13", "iPad Mini"))
            reset_workspace(pg)
            ctx.close()
        if not only or "user" in only:
            user_layout(p, b, errs)
        check(not errs, f"tanpa error JavaScript ({errs[:3]})")
        b.close()
    print(f"\n{'SEMUA LULUS' if not fails else str(len(fails)) + ' GAGAL'} ({time.time() - t0:.0f} dtk)")
    sys.exit(1 if fails else 0)


BACKUP = None

if __name__ == "__main__":
    main()
