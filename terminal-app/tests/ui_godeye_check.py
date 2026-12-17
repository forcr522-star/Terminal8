"""Uji UI Chromium: GEOPOLITICAL RISK -> GOD EYES (#geo/eye, globe 3D CesiumJS lokal).

    MOCK_KEYS=1 python tests/run_mock_server.py 8765 &   lalu:   python tests/ui_godeye_check.py ./shots
    (BASE=http://127.0.0.1:8766 untuk server lain; PW_CHROMIUM=<path chrome> bila Chromium Playwright tidak dipakai)

Deterministik & tanpa internet: semua permintaan ke luar 127.0.0.1 dicegat —
  citra Esri          -> PNG polos buatan (lapisan referensi/jalan = PNG transparan)
  relief terrarium    -> PNG tinggi 0 m (R=128,G=0,B=0)
  host lain           -> diblokir & dicatat (uji: tidak ada layanan berbayar / Google / Cesium ion / ubin gedung yang dihubungi)
Zoom dalam = peta datar seperti Google Maps + CCTV, TANPA objek 3D (gedung fotorealistik / OpenStreetMap & MODE JALAN dihapus:
memuat ribuan ubin gedung membuat halaman macet). Zoom terdekat dibatasi 250 m — juga saat token Cesium ion diisi
(skenario pengguna: aset gedung fotorealistik 2275207 tidak pernah diminta).
Butuh WebGL (Chromium headless memakai SwiftShader).
"""
import os
import struct
import sys
import zlib
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
BASE = os.environ.get("BASE", "http://127.0.0.1:8765")
KEY = os.environ.get("ADMIN_KEY_TEST", "admin-test")
ok = []


def check(name, cond, info=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, info)


# ------------------------------------------------------------------ PNG buatan (tanpa pustaka luar)
def png(w, h, rgba):
    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


PNG_IMG = png(256, 256, (58, 66, 74, 255))       # "citra satelit" abu kebiruan
PNG_CLEAR = png(256, 256, (0, 0, 0, 0))          # label / jalan Esri: transparan
PNG_TERR = png(256, 256, (128, 0, 0, 255))       # terrarium: 128*256 + 0 + 0 - 32768 = 0 m


CORS = {"Access-Control-Allow-Origin": "*"}
ext = {"hosts": set(), "blocked": []}


def router(route):
    u = urlparse(route.request.url)
    host = u.hostname or ""
    if host in ("127.0.0.1", "localhost"):
        return route.continue_()
    ext["hosts"].add(host)
    if host.endswith("arcgisonline.com"):
        clear = "Reference" in u.path or "Transportation" in u.path
        return route.fulfill(status=200, content_type="image/png", headers=CORS, body=PNG_CLEAR if clear else PNG_IMG)
    if host == "s3.amazonaws.com" and "/terrarium/" in u.path:
        return route.fulfill(status=200, content_type="image/png", headers=CORS, body=PNG_TERR)
    ext["blocked"].append(route.request.url[:120])
    return route.abort()


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
    ctx = b.new_context(viewport={"width": 1600, "height": 940})
    ctx.route("**/*", router)
    pg = ctx.new_page()
    errs, cons = [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: cons.append(m.text[:200]) if m.type == "error" else None)
    R = pg.evaluate

    # ---------------- muat GOD EYES
    pg.goto(BASE + f"/?key={KEY}#geo/eye")
    pg.mouse.move(900, 600)                       # jauhkan kursor dari rel menu kiri (melebar saat diarahkan)
    pg.wait_for_function("window.T&&T.GE&&T.GE.cur&&T.GE.cur.ctx&&document.querySelector('.ge-box canvas')", timeout=90000)
    pg.wait_for_timeout(2500)
    st = R("""(()=>{const cv=document.querySelector('.ge-box canvas').getBoundingClientRect();return {
      tab:!!document.querySelector('.geo-mb[data-m=eye].on'),cesium:[...document.scripts].some(s=>s.src.includes('vendor/cesium-1.148.1/Cesium.js')),
      w:cv.width,h:cv.height,rows:[...document.querySelectorAll('.ge-lr')].map(e=>e.dataset.id+(e.classList.contains('on')?':on':':off')),
      tools:document.querySelectorAll('.ge-tools button').length,search:!!document.querySelector('.ge-search .ge-q'),coord:!!document.querySelector('.ge-coord'),
      head:(document.querySelector('.ge-head')||{}).innerText||'',live:!document.querySelector('.panel.lcam')}})()""")
    check("GOD EYES: tab aktif, CesiumJS dari vendor lokal, kanvas WebGL besar", st["tab"] and st["cesium"] and st["w"] > 1000 and st["h"] > 600,
          {k: st[k] for k in ("tab", "cesium", "w", "h")})
    check("HUD: kepala, pencarian, koordinat, 8 tombol alat (tanpa MODE JALAN); panel LIVE CAM lama tidak ada", "GOD EYES" in st["head"] and st["search"]
          and st["coord"] and st["tools"] == 8 and st["live"], st["tools"])
    check("layer: pesawat, kapal, CCTV, bencana menyala; infrastruktur & radar mati (bawaan)",
          st["rows"] == ["air:on", "sea:on", "cam:on", "hz:on", "infra:off", "radar:off"], st["rows"])

    # ---------------- London: pesawat realtime + CCTV live di peta
    R("T.GE.cur.flyTo(-0.128,51.507,14000,{duration:0,pitch:-90})")
    pg.wait_for_function("T.GE.cur.ctx.air.map.size>0", timeout=30000)
    pg.wait_for_timeout(2500)
    pos = R("""()=>{const c=T.GE.cur.ctx,C=c.Cesium,cv=c.scene.canvas,r=cv.getBoundingClientRect(),oc=new C.EllipsoidalOccluder(C.Ellipsoid.WGS84,c.camera.positionWC);
       for(const p of c.air.map.values()){if(!p.b||!oc.isPointVisible(p.b.position))continue;
       const q=c.scene.cartesianToCanvasCoordinates(p.b.position);if(q&&q.x>420&&q.y>120&&q.x<r.width-420&&q.y<r.height-80)return {x:r.left+q.x,y:r.top+q.y,hex:p.hex}}return null}""")
    check("pesawat di area terlihat (adsb.fi tiruan) tampil di globe", bool(pos), pos)
    if pos:
        pg.mouse.click(pos["x"], pos["y"]); pg.wait_for_timeout(1200)
        ins = R("(()=>{const e=document.querySelector('.ge-insp');return {hidden:e.hidden,air:!!e.querySelector('.ge-air'),txt:e.innerText}})()")
        check("klik pesawat: inspektur (callsign, tipe, ketinggian, kecepatan, sumber)", not ins["hidden"] and ins["air"]
              and all(k in ins["txt"] for k in ("TIPE", "KETINGGIAN", "KECEPATAN", "SUMBER")), ins["txt"][:90].replace("\n", " | "))
        pg.screenshot(path=os.path.join(OUT, "godeye_plane.png"))
        pg.click(".ge-insp .ge-btn >> text=IKUTI"); pg.wait_for_timeout(1500)
        check("IKUTI: kamera mengikuti pesawat terpilih", R("T.GE.cur.ctx.air.follow") == pos["hex"])
        pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
        check("Esc menutup inspektur", R("document.querySelector('.ge-insp').hidden"))
    pg.click(".ge-lr[data-id=air]"); pg.wait_for_timeout(300)
    off = R("({on:document.querySelector('.ge-lr[data-id=air]').classList.contains('on'),show:T.GE.cur.ctx.air.bb.show})")
    pg.click(".ge-lr[data-id=air]"); pg.wait_for_timeout(300)
    check("saklar layer PESAWAT mati/nyala", not off["on"] and not off["show"] and R("T.GE.cur.ctx.air.bb.show"), off)
    R("T.GE.cur.flyTo(-0.128,51.507,9000,{duration:0,pitch:-90})")
    try:
        pg.wait_for_function("document.querySelectorAll('.ge-tile').length>0", timeout=30000)
    except Exception:
        pass
    nt = R("document.querySelectorAll('.ge-tile').length")
    check("CCTV live menempel di peta (skala kota, maks 8 terdekat)", 1 <= nt <= 8, nt)
    if nt:
        pg.click(".ge-tile >> nth=0")
        pg.wait_for_function("(()=>{const i=document.querySelector('.ge-insp img.ge-live');return i&&i.naturalWidth>0})()", timeout=20000)
        check("klik CCTV: gambar live besar di inspektur (langsung, tanpa jeda interval)",
              R("(()=>{const e=document.querySelector('.ge-insp');return !e.hidden&&e.querySelector('img.ge-live').naturalWidth>0})()"))
        pg.screenshot(path=os.path.join(OUT, "godeye_cctv.png"))
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)

    # ---------------- pencarian tempat (tanpa geocoder online): kota di TENGAH layar
    pg.fill(".ge-q", "toky"); pg.wait_for_timeout(700)
    res = R("[...document.querySelectorAll('.ge-qr button')].map(b=>b.textContent)")
    check("pencarian 'toky' -> Tokyo", any("Tokyo" in x for x in res), res[:4])
    if res:
        pg.click(".ge-qr button >> nth=0"); pg.wait_for_timeout(3600)
        v = R("(()=>{const v=T.GE.cur.view();return {lon:v.lon,lat:v.lat,agl:v.agl}})()")
        check("pilih hasil: Tokyo tepat di tengah layar", abs(v["lon"] - 139.76) < 0.08 and abs(v["lat"] - 35.68) < 0.08, v)

    # ---------------- zoom dalam: peta datar seperti Google Maps + CCTV, TANPA objek 3D (gedung 3D dulu membuat halaman macet)
    R("T.GE.cur.flyTo(-0.128,51.507,9000,{duration:0,pitch:-90})")
    try:
        pg.wait_for_function("[...T.GE.cur.ctx.cam.map.values()].some(c=>c.kind==='cctv'&&c.snap)", timeout=30000)
    except Exception:
        pass
    cam = R("(()=>{for(const c of T.GE.cur.ctx.cam.map.values())if(c.kind==='cctv'&&c.snap)return {lat:c.lat,lon:c.lon,id:c.id};return null})()")
    ui = R("""(()=>({b3d:!!document.querySelector('.ge-opt[data-k=b3d]'),street:!!document.querySelector('.ge-street'),
      opts:[...document.querySelectorAll('.ge-opt')].map(b=>b.textContent),minz:T.GE.cur.ctx.scene.screenSpaceCameraController.minimumZoomDistance,
      mvt:!!T.GE.mvt,feeds:T.GE.feeds.map(f=>f.id),osmjs:[...document.scripts].some(s=>s.src.includes('godeye/osm.js'))}))()""")
    check("tanpa GEDUNG 3D & MODE JALAN, modul gedung OSM tidak dimuat; opsi peta: RELIEF 3D, JALAN, SIANG/MALAM", not ui["b3d"] and not ui["street"]
          and ui["opts"] == ["RELIEF 3D", "JALAN", "SIANG/MALAM"] and not ui["mvt"] and not ui["osmjs"] and "osm" not in ui["feeds"], ui)
    check("zoom terdekat pengendali kamera = 250 m (dulu 1,5 m)", ui["minz"] == 250, ui["minz"])
    check("ada kamera CCTV London (tiruan) untuk uji zoom dalam", bool(cam), cam)
    if cam:
        R(f"T.GE.cur.flyTo({cam['lon']},{cam['lat']},1500,{{duration:0,pitch:-90}})")
    pg.wait_for_timeout(1500)
    R("window.__lt=[];try{new PerformanceObserver(l=>l.getEntries().forEach(e=>__lt.push(Math.round(e.duration)))).observe({type:'longtask'})}catch(e){}")
    cb = pg.locator(".ge-box canvas").bounding_box()
    cx, cy = cb["x"] + cb["width"] / 2, cb["y"] + cb["height"] / 2
    pg.mouse.move(cx, cy); pg.wait_for_timeout(150)
    for _ in range(14):
        pg.mouse.wheel(0, -700); pg.wait_for_timeout(120)
    pg.wait_for_timeout(2500)
    a1 = R("T.GE.cur.ctx.viewAGL()")
    for _ in range(4):
        pg.click(".ge-tools button[title='Perbesar']"); pg.wait_for_timeout(450)
    a2 = R("T.GE.cur.ctx.viewAGL()")
    pg.mouse.dblclick(cx, cy); pg.wait_for_timeout(2200)
    a3 = R("T.GE.cur.ctx.viewAGL()")
    check("zoom sampai mentok (roda, tombol +, klik 2x) berhenti di ±250 m = level jalan Google Maps", all(240 <= x <= 420 for x in (a1, a2, a3)),
          [round(x) for x in (a1, a2, a3)])
    try:
        pg.wait_for_function("document.querySelectorAll('.ge-tile').length>0", timeout=20000)
    except Exception:
        pass
    deep = R("""(()=>{const c=T.GE.cur.ctx,P=c.scene.primitives;let ts=0;for(let i=0;i<P.length;i++)if(P.get(i) instanceof c.Cesium.Cesium3DTileset)ts++;
      const L=c.W.imageryLayers;let img=0;for(let i=0;i<L.length;i++){const l=L.get(i);if(l.show&&l.alpha>0.5)img++}
      return {globe:c.globe.show,imagery:img,tilesets:ts,tiles:document.querySelectorAll('.ge-tile').length,cams:c.cam.map.size,
        stat:[...document.querySelectorAll('.ge-stat div')].map(e=>e.innerText).filter(t=>/GEDUNG|3D|JALAN/.test(t)),
        lt:Math.max(0,...(window.__lt||[])),nlt:(window.__lt||[]).length}})()""")
    check("zoom terdekat = peta datar: globe & citra tampil, tanpa 3D Tiles, tanpa status gedung 3D", deep["globe"] and deep["imagery"] >= 1
          and deep["tilesets"] == 0 and not deep["stat"], deep)
    check("zoom terdekat: CCTV tetap tampil (titik kamera + gambar live di peta)", deep["cams"] >= 1 and deep["tiles"] >= 1, (deep["cams"], deep["tiles"]))
    check("halaman tetap responsif selama zoom dalam (tugas terpanjang < 3 dtk)", deep["lt"] < 3000, (deep["lt"], deep["nlt"]))
    pg.wait_for_timeout(800)
    cr = R("document.querySelector('.ge-credit').innerText")
    check("atribusi di layar: Esri & Terrain Tiles", "Esri" in cr and "Terrain Tiles" in cr, cr[:160])
    pg.screenshot(path=os.path.join(OUT, "godeye_deepzoom.png"))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(300)

    # ---------------- GOD EYES <-> GLOBAL RISK
    pg.click(".ge-tools button[title^='Lihat area ini di GLOBAL RISK']"); pg.wait_for_timeout(3500)
    gr = R("({hash:location.hash,cv:!!document.querySelector('#view .gl-cv'),k:window.T._globe?T._globe.k:0,ge:document.querySelectorAll('.ge-box').length})")
    check("tombol GLOBAL RISK: pindah mode, globe risiko diperbesar ke area yang sama, GOD EYES dilepas", gr["hash"] == "#geo/risk" and gr["cv"] and gr["k"] > 1.5
          and gr["ge"] == 0, gr)
    pg.click(".geo-mb[data-m=eye]")
    pg.wait_for_function("T.GE.cur&&T.GE.cur.ctx.alive()&&document.querySelector('.ge-box canvas')", timeout=30000)
    pg.wait_for_timeout(1500)
    back = R("(()=>{const c=T.GE.cur.ctx.camera.positionCartographic;return {lon:c.longitude*180/Math.PI,lat:c.latitude*180/Math.PI}})()")
    check("kembali ke GOD EYES: posisi kamera terakhir diingat", abs(back["lon"] - (-0.1276)) < 0.2 and abs(back["lat"] - 51.5) < 0.2, back)
    # kebijakan jaringan & konsol dinilai selama di GOD EYES (menu lain, mis. TV live dashboard, punya sematan sendiri)
    hosts, blocked, cons_ge = sorted(ext["hosts"]), list(ext["blocked"]), list(cons)
    pg.evaluate("location.hash='#dashboard'"); pg.wait_for_timeout(1500)
    check("tinggalkan menu: GOD EYES dihentikan & konteks WebGL dilepas", not R("T.GE.cur.ctx.alive()") and R("document.querySelectorAll('.ge-box').length") == 0)
    check("tanpa error JS", not errs, errs[:3])
    check("tanpa error konsol selama GOD EYES", not cons_ge, cons_ge[:3])
    paid = [h for h in hosts if any(k in h for k in ("google", "cesium.com", "mapbox", "maptiler", "here.com", "bing"))]
    check("hanya sumber gratis tanpa key: Esri & Terrain Tiles AWS (tanpa Google / Cesium ion / Mapbox / ubin gedung OpenFreeMap)", not paid and not blocked
          and set(hosts) <= {"services.arcgisonline.com", "server.arcgisonline.com", "s3.amazonaws.com"}, {"hosts": hosts, "blocked": blocked[:3]})
    ctx.close()

    # ---------------- skenario pengguna: token Cesium ion DIISI (dulu: < 45 km = gedung fotorealistik -> halaman macet)
    ion = {"req": []}

    def router_ion(route):
        u = urlparse(route.request.url)
        if u.path == "/api/geo/godeye":
            return route.fulfill(status=200, content_type="application/json", body='{"ion":"eyJ-uji-token","terrain":"ion","ts":0}')
        if (u.hostname or "").endswith("cesium.com"):
            ion["req"].append(u.path)
            return route.abort()
        return router(route)
    ic = b.new_context(viewport={"width": 1600, "height": 940})
    ic.route("**/*", router_ion)
    ip = ic.new_page()
    ierr = []
    ip.on("pageerror", lambda e: ierr.append(str(e)))
    ip.goto(BASE + f"/?key={KEY}#geo/eye")
    ip.wait_for_function("window.T&&T.GE&&T.GE.cur&&T.GE.cur.ctx&&document.querySelector('.ge-box canvas')", timeout=90000)
    ip.wait_for_timeout(2000)
    ip.evaluate("T.GE.cur.flyTo(110.6,-7.6,44300,{duration:0,pitch:-90})")      # ketinggian & area screenshot pengguna (Madiun)
    ip.wait_for_timeout(2500)
    ib = ip.locator(".ge-box canvas").bounding_box()
    ip.mouse.move(ib["x"] + ib["width"] / 2, ib["y"] + ib["height"] / 2); ip.wait_for_timeout(150)
    for _ in range(18):
        ip.mouse.wheel(0, -700); ip.wait_for_timeout(120)
    ip.wait_for_timeout(3000)
    io = ip.evaluate("""(()=>{const c=T.GE.cur.ctx,P=c.scene.primitives;let ts=0;for(let i=0;i<P.length;i++)if(P.get(i) instanceof c.Cesium.Cesium3DTileset)ts++;
      return {tok:c.Cesium.Ion.defaultAccessToken,agl:Math.round(c.viewAGL()),tilesets:ts,globe:c.globe.show,
        stat:[...document.querySelectorAll('.ge-stat div')].map(e=>e.innerText).filter(t=>/GEDUNG|FOTOREAL/.test(t))}})()""")
    photo_req = [x for x in ion["req"] if "2275207" in x]
    check("token ion diisi + zoom mentok: aset gedung fotorealistik tidak pernah diminta, tanpa 3D Tiles, globe tetap, berhenti di ±250 m",
          io["tok"] == "eyJ-uji-token" and not photo_req and io["tilesets"] == 0 and io["globe"] and 240 <= io["agl"] <= 420 and not io["stat"], io)
    check("token ion hanya dipakai untuk relief (aset 1 = Cesium World Terrain)", all("/assets/1/" in x for x in ion["req"]), sorted(set(ion["req"]))[:3])
    check("token ion: tanpa error JS", not ierr, ierr[:3])
    ic.close()

    # ---------------- layar sempit & ponsel: tanpa scroll horizontal, HUD tetap di dalam layar
    for name, vp, mob in (("1100x600", {"width": 1100, "height": 600}, False), ("ponsel", {"width": 390, "height": 844}, True)):
        c = b.new_context(viewport=vp, is_mobile=mob, has_touch=mob)
        c.route("**/*", router)
        mp = c.new_page()
        merr = []
        mp.on("pageerror", lambda e: merr.append(str(e)))
        mp.goto(BASE + f"/?key={KEY}#geo/eye")
        try:
            mp.wait_for_function("window.T&&T.GE&&T.GE.cur&&document.querySelector('.ge-box canvas')", timeout=90000)
        except Exception:
            pass
        mp.wait_for_timeout(2500)
        lay = mp.evaluate("""(()=>{const b=document.querySelector('.ge-box');if(!b)return null;const r=b.getBoundingClientRect();
          const out=[...b.querySelectorAll('.ge-tools,.ge-head,.ge-coord')].filter(e=>e.offsetParent).map(e=>e.getBoundingClientRect()).some(q=>q.right>r.right+1||q.left<r.left-1);
          return {w:r.width,h:r.height,hs:document.documentElement.scrollWidth>innerWidth+1,out}})()""")
        check(f"GOD EYES {name}: tampil, tanpa scroll horizontal, HUD di dalam bingkai", bool(lay) and lay["w"] > 300 and lay["h"] > 300 and not lay["hs"]
              and not lay["out"], lay)
        mp.screenshot(path=os.path.join(OUT, f"godeye_{name}.png"))
        check(f"GOD EYES {name}: tanpa error JS", not merr, merr[:3])
        c.close()
    b.close()
print(f"{sum(ok)}/{len(ok)} lulus")
sys.exit(0 if all(ok) else 1)
