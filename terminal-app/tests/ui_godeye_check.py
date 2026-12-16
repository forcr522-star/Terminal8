"""Uji UI Chromium: GEOPOLITICAL RISK -> GOD EYES (#geo/eye, globe 3D CesiumJS lokal).

    MOCK_KEYS=1 python tests/run_mock_server.py 8765 &   lalu:   python tests/ui_godeye_check.py ./shots
    (BASE=http://127.0.0.1:8766 untuk server lain; PW_CHROMIUM=<path chrome> bila Chromium Playwright tidak dipakai)

Deterministik & tanpa internet: semua permintaan ke luar 127.0.0.1 dicegat —
  citra Esri          -> PNG polos buatan (lapisan referensi/jalan = PNG transparan)
  relief terrarium    -> PNG tinggi 0 m (R=128,G=0,B=0)
  OpenFreeMap         -> TileJSON + ubin vektor MVT sintetis (4 blok gedung + 2 jalan bersilang di tiap ubin z14)
  host lain           -> diblokir & dicatat (uji: tidak ada layanan berbayar / Google / Cesium ion yang dihubungi)
Butuh WebGL (Chromium headless memakai SwiftShader).
"""
import math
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


# ------------------------------------------------------------------ PNG & MVT buatan (tanpa pustaka luar)
def png(w, h, rgba):
    raw = b"".join(b"\x00" + bytes(rgba) * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


PNG_IMG = png(256, 256, (58, 66, 74, 255))       # "citra satelit" abu kebiruan
PNG_CLEAR = png(256, 256, (0, 0, 0, 0))          # label / jalan Esri: transparan
PNG_TERR = png(256, 256, (128, 0, 0, 255))       # terrarium: 128*256 + 0 + 0 - 32768 = 0 m


def _v(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _ld(field, payload):
    return _v((field << 3) | 2) + _v(len(payload)) + payload


def _zz(n):
    return (n << 1) ^ (n >> 31)


def _feature(gtype, tags, cmds):
    return _ld(2, _v((2 << 3) | 2) + _v(len(b"".join(_v(t) for t in tags))) + b"".join(_v(t) for t in tags)
               + _v(3 << 3) + _v(gtype)
               + _v((4 << 3) | 2) + _v(len(b"".join(_v(c) for c in cmds))) + b"".join(_v(c) for c in cmds))


def _poly(ring):                                  # cincin searah jarum jam (koordinat ubin, y ke bawah) = cincin luar
    (x0, y0), rest = ring[0], ring[1:]
    cmds, cx, cy = [1 | (1 << 3), _zz(x0), _zz(y0)], x0, y0
    cmds.append(2 | (len(rest) << 3))
    for x, y in rest:
        cmds += [_zz(x - cx), _zz(y - cy)]
        cx, cy = x, y
    cmds.append(7 | (1 << 3))
    return cmds


def _line(pts):
    (x0, y0), rest = pts[0], pts[1:]
    cmds, cx, cy = [1 | (1 << 3), _zz(x0), _zz(y0)], x0, y0
    cmds.append(2 | (len(rest) << 3))
    for x, y in rest:
        cmds += [_zz(x - cx), _zz(y - cy)]
        cx, cy = x, y
    return cmds


def _layer(name, keys, vals, feats):
    body = _ld(1, name.encode()) + b"".join(feats) + b"".join(_ld(3, k.encode()) for k in keys)
    for v in vals:
        body += _ld(4, _ld(1, v.encode()) if isinstance(v, str) else _v(5 << 3) + _v(v))
    return _ld(3, body + _v(5 << 3) + _v(4096) + _v(15 << 3) + _v(2))


ROAD = 2048                                       # jalan: garis x=2048 dan y=2048 (satuan ubin, 0..4096)
BLOCKS = [(1700, 1700, 2000, 2000, 40), (2096, 1700, 2396, 2000, 25), (1700, 2096, 2000, 2396, 60), (2096, 2096, 2396, 2396, 15)]


def mvt():
    bkeys, bvals = ["render_height", "render_min_height"], [40, 25, 60, 15, 0]
    feats = []
    for (x0, y0, x1, y1, hgt) in BLOCKS:
        feats.append(_feature(3, [0, bvals.index(hgt), 1, 4], _poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])))
    bl = _layer("building", bkeys, bvals, feats)
    rl = _layer("transportation", ["class"], ["minor"],
                [_feature(2, [0, 0], _line([(-64, ROAD), (4160, ROAD)])), _feature(2, [0, 0], _line([(ROAD, -64), (ROAD, 4160)]))])
    return bl + rl


MVT = mvt()
TILEJSON = b'{"tilejson":"3.0.0","tiles":["https://tiles.openfreemap.org/planet/uji/{z}/{x}/{y}.pbf"],"minzoom":0,"maxzoom":14}'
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
    if host == "tiles.openfreemap.org":
        if u.path.rstrip("/") == "/planet":
            return route.fulfill(status=200, content_type="application/json", headers=CORS, body=TILEJSON)
        if u.path.endswith(".pbf"):
            return route.fulfill(status=200, content_type="application/x-protobuf", headers=CORS, body=MVT)
    ext["blocked"].append(route.request.url[:120])
    return route.abort()


def tile_of(lon, lat, z=14):
    n = 2 ** z
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360 * n, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def lonlat(gx, gy, z=14):
    n = 2 ** z
    return gx / n * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * gy / n))))


# posisi kamera (satuan ubin 0..4096) di ubin (tx,ty) + di dalam gedung?
UV = """([tx,ty])=>{const C=T.GE.cur.ctx,c=C.camera.positionCartographic,n=2**14,lat=c.latitude,s=Math.sin(lat);
  const gx=(c.longitude*180/Math.PI+180)/360*n,gy=(0.5-Math.log((1+s)/(1-s))/(4*Math.PI))*n;
  return {u:(gx-tx)*4096,v:(gy-ty)*4096,inB:C.blocked?C.blocked(c.longitude*180/Math.PI,lat*180/Math.PI):null,agl:C.viewAGL(),hd:C.camera.heading*180/Math.PI}}"""
STAT = "[...document.querySelectorAll('.ge-stat')].map(e=>e.innerText).join(' | ')"


def in_block(u, v):
    return any(x0 <= u <= x1 and y0 <= v <= y1 for (x0, y0, x1, y1, _) in BLOCKS)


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
    check("HUD: kepala, pencarian, koordinat, >= 9 tombol alat; panel LIVE CAM lama tidak ada", "GOD EYES" in st["head"] and st["search"] and st["coord"]
          and st["tools"] >= 9 and st["live"], st["tools"])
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

    # ---------------- gedung 3D OSM (ubin sintetis) + MODE JALAN
    gx, gy = tile_of(-0.1276, 51.5076)
    tx, ty = int(gx), int(gy)
    blon, blat = lonlat(tx + 1850 / 4096, ty + 1850 / 4096)        # tengah blok gedung #1 (di DALAM gedung)
    R(f"T.GE.cur.flyTo({blon},{blat},450,{{duration:0,pitch:-50}})")
    try:
        pg.wait_for_function("[...document.querySelectorAll('.ge-stat')].some(e=>/GEDUNG OSM: [1-9]/.test(e.innerText)&&!/memuat/.test(e.innerText))", timeout=40000)
    except Exception:
        pass
    stat = R(STAT)
    check("gedung 3D OpenStreetMap dimuat di skala jalan (ubin z14 3x3)", "GEDUNG OSM: 36 gedung 3D" in stat, [x for x in stat.split(" | ") if "OSM" in x])
    pg.wait_for_timeout(1500)
    cr = R("document.querySelector('.ge-credit').innerText")
    check("atribusi di layar: Esri, Terrain Tiles, OpenStreetMap (gedung)", "Esri" in cr and "Terrain Tiles" in cr and "OpenStreetMap" in cr, cr[:160])
    pg.screenshot(path=os.path.join(OUT, "godeye_buildings.png"))
    pg.click(".ge-street")
    pg.wait_for_function("T.GE.cur.street.on", timeout=10000)
    pg.wait_for_timeout(2800)
    a = R(UV, [tx, ty])
    on_road = abs(a["u"] - ROAD) < 1.5 or abs(a["v"] - ROAD) < 1.5
    check("MODE JALAN: pusat layar di dalam gedung -> mulai di jalan terdekat, setinggi mata", on_road and not a["inB"] and 1.5 < a["agl"] < 4,
          {k: round(a[k], 2) if isinstance(a[k], float) else a[k] for k in a})
    hd_road = a["hd"] % 180
    check("MODE JALAN: menghadap searah jalan", min(abs(hd_road - 0), abs(hd_road - 90), abs(hd_road - 180)) < 2, round(a["hd"], 1))
    walk = R("(()=>{const w=document.querySelector('.ge-wh');return {hint:!w.hidden,cls:document.querySelector('.ge-box').classList.contains('ge-walk'),nd:T.GE.NODEPTH,"
             "stat:[...document.querySelectorAll('.ge-stat div')].map(e=>e.innerText).find(t=>t.startsWith('MODE JALAN'))||''}})()")
    check("MODE JALAN: petunjuk tombol tampil, objek jauh tertutup gedung, status 'di jalan terdekat'", walk["hint"] and walk["cls"] and walk["nd"] == 300
          and "di jalan terdekat" in walk["stat"], walk)
    pg.screenshot(path=os.path.join(OUT, "godeye_street.png"))
    # hadapkan ke blok #1 lalu lari 4 dtk: berhenti di depan dinding, tidak menembus
    hd = math.degrees(math.atan2(1850 - a["u"], -(1850 - a["v"])))
    R(f"(()=>{{const c=T.GE.cur.ctx.camera;c.setView({{orientation:{{heading:{math.radians(hd)},pitch:-4*Math.PI/180,roll:0}}}});T.GE.cur.ctx.rr()}})()")
    pg.mouse.move(800, 500)
    pg.keyboard.down("Shift"); pg.keyboard.down("w"); pg.wait_for_timeout(4000); pg.keyboard.up("w"); pg.keyboard.up("Shift"); pg.wait_for_timeout(400)
    c2 = R(UV, [tx, ty])
    mpu = 40075016.686 * math.cos(math.radians(51.5)) / 2 ** 14 / 4096        # meter per satuan ubin
    moved = math.hypot(c2["u"] - a["u"], c2["v"] - a["v"]) * mpu
    edge = min(abs(c2["u"] - 1700), abs(c2["u"] - 2000), abs(c2["v"] - 1700), abs(c2["v"] - 2000)) * mpu
    check("tabrakan gedung: berjalan ke dinding lalu berhenti di depannya, tidak masuk gedung", moved > 10 and not c2["inB"] and not in_block(c2["u"], c2["v"])
          and edge < 4, {"maju_m": round(moved, 1), "jarak_dinding_m": round(edge, 2)})
    # klik 2x pada dinding gedung -> pindah ke jalan terdekat dari titik itu
    R("(()=>{const c=T.GE.cur.ctx.camera;c.setView({orientation:{heading:c.heading,pitch:30*Math.PI/180,roll:0}});T.GE.cur.ctx.rr()})()")
    pg.wait_for_timeout(600)
    box = pg.locator(".ge-box canvas").bounding_box()
    pg.mouse.dblclick(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2); pg.wait_for_timeout(2600)
    c3 = R(UV, [tx, ty])
    check("MODE JALAN klik 2x pada gedung -> pindah ke jalan terdekat", (abs(c3["u"] - ROAD) < 1.5 or abs(c3["v"] - ROAD) < 1.5) and not c3["inB"],
          {k: round(c3[k], 1) if isinstance(c3[k], float) else c3[k] for k in ("u", "v", "inB")})
    pg.keyboard.press("Escape"); pg.wait_for_timeout(2200)
    out = R("({walk:T.GE.cur.street.on,hint:document.querySelector('.ge-wh').hidden,nd:T.GE.NODEPTH,agl:T.GE.cur.ctx.viewAGL()})")
    check("Esc keluar MODE JALAN (kamera naik, kedalaman objek dipulihkan)", not out["walk"] and out["hint"] and out["nd"] == 1.5e6 and out["agl"] > 100, out)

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
    check("hanya sumber gratis tanpa key: Esri, Terrain Tiles AWS, OpenFreeMap (tanpa Google / Cesium ion / Mapbox)", not paid and not blocked
          and set(hosts) <= {"services.arcgisonline.com", "server.arcgisonline.com", "s3.amazonaws.com", "tiles.openfreemap.org"}, {"hosts": hosts, "blocked": blocked[:3]})
    ctx.close()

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
