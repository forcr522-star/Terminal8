"""Uji UI menu THINKING: PETA SISTEM (kanvas, topologi nyata dari kode) + 7 panel operasi.

1. Peta = topologi nyata /api/thinking/graph: SEMUA sumber berita jadi titik (= katalog), jumlah simpul & kabel sama dengan graf,
   klaster tidak saling tumpang tindih, label simpul tidak bertumpuk, penanda simpul tidak bocor jadi bidang, 6 agent + semua kabel lama agent tetap ada.
2. Arus dari kejadian NYATA (/api/thinking/flow): partikel memancar dari TITIK sumbernya sendiri, posisinya selalu di dalam peta
   (tidak diam di titik asal), dan habis setelah sampai bila tidak ada kejadian baru.
3. Kontrol peta: + / − / ⟲, roda, geser, klik ganda = pas layar; tombol LAYAR PENUH (masuk & keluar, kanvas membesar);
   topologi bertambah (versi graf baru) tidak mereset zoom pengguna.
4. Tujuh panel terisi, 8 KPI, tanpa teks null/undefined/NaN; ticker bar atas tidak terganggu; posisi gulir daftar panel tetap.
5. Semua rasio layar: tanpa scroll halaman, panel di dalam layar, kanvas mengisi wadah peta, seluruh peta terlihat saat pas layar,
   legenda di bawah peta; ponsel: bertumpuk tanpa scroll mendatar, peta TEGAK (arus atas -> bawah).
6. (opsional, USER_BASE) peran USER: arus kerja tanpa host/path/nama sumber; status per sumber & CPU/RAM hanya admin; PETA tanpa nama
   teknis (jalur endpoint, modul, host, tabel, fungsi job, id simpul) - DISAMARKAN, bukan dihapus: semua simpul tetap berlabel,
   jumlah simpul/kabel/titik utuh, lencana angka & arus tetap jalan.

    MOCK_NEWSNET=1 python tests/run_mock_server.py 8765 &                       lalu:  python tests/ui_think_check.py ./shots
    MOCK_NEWSNET=1 MOCK_KEYS=1 python tests/run_mock_server.py 8766 &   lalu:  USER_BASE=http://127.0.0.1:8766 python tests/ui_think_check.py ./shots
"""
import json
import os
import sys
import time
from playwright.sync_api import sync_playwright
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
BASE = os.environ.get("BASE", "http://127.0.0.1:8765")
KEY = os.environ.get("ADMIN_KEY_TEST", "admin-test")
USER_BASE = os.environ.get("USER_BASE", "")
USER_KEY = os.environ.get("USER_KEY_TEST", "user-test")
# kabel lama peta agent (topology.AGENT_CABLES): server -> NEWS -> analis -> FEBRIAN + rantai analis
OLD_CABLES = ["m:server>ag:news", "ag:news>ag:technical", "ag:news>ag:fundamental", "ag:news>ag:volume", "ag:news>ag:quant", "ag:news>ag:febrian",
              "m:server>ag:technical", "ag:technical>ag:fundamental", "ag:fundamental>ag:volume", "ag:volume>ag:quant", "ag:quant>ag:febrian"]
AGENTS = ["ag:news", "ag:technical", "ag:fundamental", "ag:volume", "ag:quant", "ag:febrian"]
# (lebar, tinggi, orientasi arus yang diharapkan: h = kiri -> kanan, v = atas -> bawah, None = bebas)
SIZES = [(1920, 1080, "h"), (1600, 940, "h"), (1440, 900, "h"), (1366, 768, "h"), (1280, 720, "h"), (1024, 768, "h"), (820, 1180, None),
         (768, 1024, None)]
ok = []


def check(name, cond, info=""):
    ok.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name, info)


SM = "document.querySelector('.tk-mapv').__sm"


def wait_ready(pg, ms=12000):
    t0 = time.time()
    while time.time() - t0 < ms / 1000:
        if pg.evaluate("(()=>{const m=document.querySelector('.tk-mapv');return !!(m&&m.__sm&&m.__sm.debug.info().ready)})()"):
            return True
        pg.wait_for_timeout(150)
    return False


def info(pg):
    return pg.evaluate(f"{SM}.debug.info()")


def no_pulses(route):
    r = route.fetch()
    try:
        st = r.json()
    except Exception:
        st = {}
    st["pulses"] = []
    route.fulfill(status=200, content_type="application/json", body=json.dumps(st))


def empty_flow(route):
    route.fulfill(status=200, content_type="application/json", body=json.dumps(dict(now=time.time(), v=None, ev=[], more=False)))


STRUCT = f"""(async()=>{{const sm={SM},g=await T.rawFetch('thinking/graph'),i=sm.debug.info(),id=k=>g.nodes[k].id;
  const B=sm.debug.clusterBoxes();let cov=[];
  for(let a=0;a<B.length;a++)for(let b=a+1;b<B.length;b++){{const p=B[a],q=B[b];
    if(p.x<q.x+q.w-1&&q.x<p.x+p.w-1&&p.y<q.y+q.h-1&&q.y<p.y+p.h-1)cov.push(p.id+'/'+q.id)}}
  return {{i,src:g.src.n,nodes:g.nodes.length,edges:g.edges.length,ov:sm.debug.overlaps(),cov,
    agents:g.nodes.filter(n=>n.k==='agent').map(n=>n.id),cables:g.edges.filter(e=>e[2]==='cable').map(e=>id(e[0])+'>'+id(e[1])),
    eps:g.nodes.filter(n=>n.k==='ep').map(n=>n.l),tables:g.nodes.filter(n=>n.k==='table').map(n=>n.l),
    mods:g.nodes.filter(n=>n.path).map(n=>n.path),fns:g.nodes.filter(n=>n.fn).map(n=>n.fn),alias:g.alias||{{}}}}}})()"""

MEASURE = """(()=>{const v=document.getElementById('view'),vr=v.getBoundingClientRect(),R=e=>e.getBoundingClientRect();
  const inside=(r,o,e)=>r.left>=o.left-e&&r.top>=o.top-e&&r.right<=o.right+e&&r.bottom<=o.bottom+e;
  const mv=document.querySelector('.tk-mapv'),lgd=document.querySelector('.tk-lgd'),cv=mv&&mv.querySelector('canvas.sm-fx');
  const panels=[...document.querySelectorAll('.tko>*')].filter(e=>!inside(R(e),vr,1)).map(e=>e.className);
  const a=cv?R(cv):null,m=mv?R(mv):null;
  return {scroll:[document.documentElement.scrollHeight,innerHeight,v.scrollHeight,v.clientHeight],
    sw:[document.documentElement.scrollWidth,innerWidth],panels,
    fill:a&&m?[Math.round(a.width),Math.round(m.width),Math.round(a.height),Math.round(m.height)]:null,
    lgdBelow:lgd&&mv?R(lgd).top>=R(mv).bottom-1:false}})()"""


def fits(i):
    """Pas layar: skala = skala pas, seluruh dunia peta terlihat di kanvas."""
    return abs(i["scale"] - i["fit"]) < 1e-6 and i["world"][0] * i["scale"] <= i["w"] + 1 and i["world"][1] * i["scale"] <= i["h"] + 1


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
    c = b.new_context(viewport={"width": 1440, "height": 860}); pg = c.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + f"/?key={KEY}#thinking")
    check("peta siap", wait_ready(pg))
    pg.wait_for_timeout(1500)

    # --- 1. struktur: topologi nyata, semua sumber = titik, tanpa tumpang tindih, agent & kabel lama tetap
    s = pg.evaluate(STRUCT)
    i = s["i"]
    check("semua sumber berita jadi titik (= katalog, >= 2000)", i["dots"] == s["src"] and s["src"] >= 2000, (i["dots"], s["src"]))
    check("simpul & kabel peta = graf server", i["nodes"] == s["nodes"] and i["edges"] == s["edges"] and s["nodes"] >= 300, (i["nodes"], i["edges"]))
    check("klaster >= 15 dan tidak saling tumpang tindih", i["clusters"] >= 15 and not s["cov"], (i["clusters"], s["cov"][:4]))
    check("label simpul tidak bertumpuk", s["ov"] == 0, s["ov"])
    check("6 agent di peta", sorted(s["agents"]) == sorted(AGENTS), s["agents"])
    check("semua kabel lama agent tetap ada", all(x in s["cables"] for x in OLD_CABLES), [x for x in OLD_CABLES if x not in s["cables"]])
    mk = pg.evaluate(f"{SM}.debug.markLeak()")
    check("penanda simpul tidak membentuk bidang antarsimpul (bidang pink AGEN)", mk == 0, mk)
    check("lencana angka menunjuk simpul nyata (graph.alias)", {"run", "stream", "store", "user"} <= set(s["alias"]) and all(
        pg.evaluate(f"!!{SM}.debug.node({json.dumps(v)})") for v in s["alias"].values()), s["alias"])
    ADMIN_NAMES = dict(eps=[x for x in s["eps"] if "/" in x], tables=[x for x in s["tables"] if "_" in x], mods=[x for x in s["mods"] if "." in x],
                       fns=[x for x in s["fns"] if "." in x or "_" in x])

    # --- 2. arus: partikel dari titik sumbernya sendiri, selalu di dalam peta, habis setelah sampai
    pg.route("**/api/thinking/state*", no_pulses)
    t0 = time.time()
    while time.time() - t0 < 10 and info(pg)["launched"] < 5:
        pg.wait_for_timeout(250)
    check("partikel dari kejadian server nyata", info(pg)["launched"] >= 5 and info(pg)["events"] >= 5, (info(pg)["launched"], info(pg)["events"]))
    last = s["src"] - 1
    pg.evaluate(f"{SM}.debug.play([['p',Date.now()/1000,7,0,1,40],['p',Date.now()/1000,1500,2,0,9],['b',Date.now()/1000,{last}],['s',Date.now()/1000,0]])")
    pg.wait_for_timeout(120)
    pr = pg.evaluate(f"(()=>{{const d={SM}.debug;return {{parts:d.particles(),dots:[7,1500,{last}].map(i=>d.dot(i)),w:d.info().w,h:d.info().h}}}})()")
    from_dot = []
    for k, si in enumerate([7, 1500, last]):
        m = [q for q in pr["parts"] if q["src"] == si and q["start"]]
        from_dot.append(bool(m) and abs(m[0]["start"][0] - pr["dots"][k]["x"]) < 1.5 and abs(m[0]["start"][1] - pr["dots"][k]["y"]) < 1.5)
    check("partikel memancar dari TITIK sumbernya (berita baru, 304, push Bluesky)", all(from_dot), from_dot)
    check("arus stream -> browser (rute s)", any(q["kind"] == "s" for q in pr["parts"]), sorted({q["kind"] for q in pr["parts"]}))
    samples = []
    for _ in range(25):
        samples += pg.evaluate(f"{SM}.debug.particles()"); pg.wait_for_timeout(80)
    W, H = pr["w"], pr["h"]
    bad = [q for q in samples if q["x"] is not None and not (-40 <= q["x"] <= W + 40 and -40 <= q["y"] <= H + 40)]
    check("partikel bergerak di dalam peta (tidak diam di titik asal)", samples and not bad and len({round(q["x"] or 0) for q in samples}) >= 6,
          (len(samples), bad[:2]))
    pg.route("**/api/thinking/flow*", empty_flow)
    pg.wait_for_timeout(7500)
    left = info(pg)
    check("partikel habis setelah sampai (tanpa kejadian baru)", left["parts"] == 0 and left["queued"] == 0, (left["parts"], left["queued"]))
    pg.unroute("**/api/thinking/flow*"); pg.unroute("**/api/thinking/state*")

    # --- 3. kontrol: tombol, roda, geser, klik ganda, layar penuh, graf baru tidak mereset zoom
    btn = lambda t: pg.locator(".tk-mbar .tk-mb", has_text=t).first
    i0 = info(pg)
    btn("+").click(); pg.wait_for_timeout(150); i1 = info(pg)
    btn("−").click(); btn("−").click(); pg.wait_for_timeout(150); i2 = info(pg)
    btn("⟲").click(); pg.wait_for_timeout(150); i3 = info(pg)
    check("tombol + / − / ⟲", i1["scale"] > i0["scale"] * 1.3 and i2["scale"] < i1["scale"] and fits(i3), (i0["scale"], i1["scale"], i2["scale"], i3["scale"]))
    box = pg.locator(".tk-mapv").bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    pg.mouse.move(cx, cy); pg.mouse.wheel(0, -500); pg.wait_for_timeout(250)
    iw = info(pg)
    n0 = pg.evaluate(f"{SM}.debug.node('user')")
    pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx - 90, cy - 40, steps=6); pg.mouse.up(); pg.wait_for_timeout(150)
    n1 = pg.evaluate(f"{SM}.debug.node('user')")
    check("zoom roda", iw["scale"] > iw["fit"] * 1.5, (iw["scale"], iw["fit"]))
    check("geser (drag) memindahkan peta", n0 and n1 and abs((n1["x"] - n0["x"]) + 90) < 3 and abs((n1["y"] - n0["y"]) + 40) < 3, (n0, n1))
    rel = iw["scale"] / iw["fit"]
    pg.evaluate(f"(async()=>{{const g=await T.rawFetch('thinking/graph');{SM}.setGraph(Object.assign({{}},g,{{v:(g.v||'')+'-uji'}}))}})()")
    pg.wait_for_timeout(300)
    ig = info(pg)
    check("versi graf baru tidak mereset zoom", abs(ig["scale"] / ig["fit"] - rel) < 0.05 * rel, (rel, ig["scale"] / ig["fit"]))
    pg.mouse.dblclick(cx, cy); pg.wait_for_timeout(200)
    check("klik ganda = pas layar", fits(info(pg)), info(pg)["scale"])
    small = info(pg)
    pg.locator(".tk-mfs").click(); pg.wait_for_timeout(700)
    fs = pg.evaluate("(()=>{const m=document.querySelector('.tk-map');return {on:document.fullscreenElement===m||m.classList.contains('tk-fs'),"
                     "txt:document.querySelector('.tk-mfs').textContent}})()")
    big = info(pg)
    check("LAYAR PENUH: peta memenuhi layar & kanvas membesar", fs["on"] and big["w"] > small["w"] and big["h"] > small["h"] * 1.3 and fits(big),
          (fs, small["w"], small["h"], big["w"], big["h"]))
    r1 = pg.locator(".tk-mapv canvas.sm-fx").bounding_box()
    pg.mouse.move(r1["x"] + r1["width"] / 2, r1["y"] + r1["height"] / 2); pg.mouse.wheel(0, -500); pg.wait_for_timeout(200)
    check("LAYAR PENUH: zoom roda tetap jalan", info(pg)["scale"] > big["fit"] * 1.5, info(pg)["scale"])
    pg.screenshot(path=os.path.join(OUT, "think_fullscreen.png"))
    pg.locator(".tk-mfs").click(); pg.wait_for_timeout(700)
    back = info(pg)
    off = pg.evaluate("(()=>{const m=document.querySelector('.tk-map');return !(document.fullscreenElement===m||m.classList.contains('tk-fs'))})()")
    check("keluar LAYAR PENUH: ukuran semula", off and abs(back["w"] - small["w"]) <= 2 and abs(back["h"] - small["h"]) <= 2, (off, back["w"], back["h"]))

    # --- 4. panel, KPI, teks
    pn = pg.evaluate("""(async()=>{const q=s=>document.querySelectorAll(s).length,o=await (await fetch('/api/thinking/ops')).json();
        const T=document.querySelector('.tko').innerText;
        return {ag:q('.tk-agent .tk-ag'),jobs:q('.tk-job'),flow:q('.tk-flow .tk-stats'),news:q('.tk-news .tk-bar2'),src:q('.tk-src .tk-bar2'),
          db:q('.tk-db .tk-stats'),log:q('.tk-log .tk-line')+q('.tk-log .tk-empty'),kpi:q('.tk-kpi'),panels:q('.tko>.tk-p'),
          net:(o.news||{}).net_total||0,bad:(T.match(/\\b(null|undefined|NaN)\\b/g)||[]).length,
          ticker:[...document.querySelectorAll('#ticker .tk')].map(e=>getComputedStyle(e).display)}})()""")
    check("7 panel", pn["panels"] == 7, pn["panels"])
    check("panel AGENT: 6 agent", pn["ag"] == 6, pn["ag"])
    check("panel PEKERJAAN: job server + 6 agent", pn["jobs"] >= 8, pn["jobs"])
    check("panel ARUS DATA, PENCATATAN, LOG terisi", pn["flow"] == 1 and pn["db"] == 1 and pn["log"] >= 1, pn)
    check("panel JARINGAN BERITA: batang per jenis sumber", pn["news"] >= 4 if pn["net"] else True, (pn["news"], pn["net"]))
    check("panel SUMBER: batang tingkat host + kesehatan jaringan", pn["src"] >= 9, pn["src"])
    check("8 KPI", pn["kpi"] == 8, pn["kpi"])
    check("tanpa teks null/undefined/NaN", pn["bad"] == 0, pn["bad"])
    check("item ticker bar atas tidak terkena gaya THINKING", pn["ticker"] and all(d != "grid" for d in pn["ticker"]), sorted(set(pn["ticker"])))
    sc = pg.evaluate("""(async()=>{const q=()=>[...document.querySelectorAll('.tk-flow .tk-list,.tk-db .tk-list')].find(l=>l.scrollHeight>l.clientHeight+80);
        const l=q();if(!l)return null;const pnl=l.closest('.tk-p');l.scrollTop=60;await new Promise(r=>setTimeout(r,4200));
        const l2=pnl.querySelector('.tk-list');
        return {baru:l!==l2,top:l2?l2.scrollTop:-1}})()""")
    check("daftar panel tidak terlempar ke atas saat diperbarui", sc is None or (sc["baru"] and sc["top"] >= 50), sc)
    pg.screenshot(path=os.path.join(OUT, "think_map.png"))
    check("tanpa error JS", not errs, errs[:3])
    c.close()

    # --- 5. semua rasio layar: satu layar tanpa scroll, peta pas & utuh
    for w, hh, orient in SIZES:
        c = b.new_context(viewport={"width": w, "height": hh}); pg = c.new_page(); e2 = []
        pg.on("pageerror", lambda e: e2.append(str(e)))
        pg.goto(BASE + f"/?key={KEY}#thinking"); ready = wait_ready(pg); pg.wait_for_timeout(1200)
        m, i = pg.evaluate(MEASURE), info(pg)
        tag = f"{w}x{hh}"
        check(f"{tag}: tanpa scroll halaman", m["scroll"][0] <= m["scroll"][1] + 1 and m["scroll"][2] <= m["scroll"][3] + 1, m["scroll"])
        check(f"{tag}: semua panel di dalam layar", not m["panels"], m["panels"])
        check(f"{tag}: kanvas mengisi wadah peta & seluruh peta terlihat",
              ready and m["fill"] and abs(m["fill"][0] - m["fill"][1]) <= 1 and abs(m["fill"][2] - m["fill"][3]) <= 1 and fits(i), (m["fill"], i["scale"]))
        check(f"{tag}: legenda di bawah peta (tidak menutupi)", m["lgdBelow"])
        check(f"{tag}: arah arus peta", orient is None or i["orient"] == orient, i["orient"])
        check(f"{tag}: titik sumber & label tidak bertumpuk", i["dots"] >= 2000 and pg.evaluate(f"{SM}.debug.overlaps()") == 0, i["dots"])
        check(f"{tag}: tanpa error JS", not e2, e2[:2])
        pg.screenshot(path=os.path.join(OUT, f"think_{tag}.png"))
        c.close()
    # ponsel: bertumpuk & bergulir vertikal (seperti menu lain), tanpa scroll mendatar, peta TEGAK
    c = b.new_context(viewport={"width": 390, "height": 844}); pg = c.new_page(); e4 = []
    pg.on("pageerror", lambda e: e4.append(str(e)))
    pg.goto(BASE + f"/?key={KEY}#thinking"); wait_ready(pg); pg.wait_for_timeout(1200)
    m, i = pg.evaluate(MEASURE), info(pg)
    check("ponsel 390x844: peta TEGAK & utuh, tanpa scroll mendatar, tanpa error",
          i["orient"] == "v" and m["sw"][0] <= m["sw"][1] + 1 and fits(i) and not e4, (i["orient"], m["sw"], e4[:2]))
    pg.screenshot(path=os.path.join(OUT, "think_390x844.png"), full_page=True)
    c.close()

    # --- 6. peran USER (opsional): arus kerja terlihat, nama teknis disamarkan (tidak dihapus)
    if USER_BASE:
        c = b.new_context(viewport={"width": 1600, "height": 940}); pg = c.new_page(); e3 = []
        pg.on("pageerror", lambda e: e3.append(str(e)))
        pg.goto(USER_BASE + f"/?key={USER_KEY}#thinking"); check("USER: peta siap", wait_ready(pg)); pg.wait_for_timeout(3500)
        u = pg.evaluate("""(async()=>({flowNames:[...document.querySelectorAll('.tk-flow .tk-nm b')].map(e=>e.textContent),
            flowPaths:document.querySelectorAll('.tk-flow .tk-nm i').length,
            pollNames:[...document.querySelectorAll('.tk-news .tk-sec:first-child .tk-nm b')].map(e=>e.textContent),
            foundSrc:[...document.querySelectorAll('.tk-news .tk-hl .tk-nm i')].map(e=>e.textContent).filter(Boolean),
            src:document.querySelector('.tk-src').innerText,kpi:[...document.querySelectorAll('.tk-kpi .l')].map(e=>e.textContent),
            jobErr:document.querySelectorAll('.tk-job-e').length,jobRun:document.querySelectorAll('.tk-job-r').length,
            tables:[...document.querySelectorAll('.tk-db .tk-bar2 span:first-child,.tk-db .tk-nm b')].map(e=>e.textContent),
            jobs:[...document.querySelectorAll('.tk-job')].map(e=>e.innerText).join(' | '),
            legend:document.querySelector('.tk-lgd').innerText,mstat:document.querySelector('.tk-mst').innerText,
            page:document.body.innerText,net:(await fetch('/api/news/net')).status,role:T.role}))()""")
        check("USER: peran user", u["role"] == "user", u["role"])
        check("USER: arus data tanpa host/path", all(n == "permintaan data" for n in u["flowNames"]) and u["flowPaths"] == 0, (u["flowNames"][:3], u["flowPaths"]))
        check("USER: cek sumber tanpa nama sumber", all(n == "sumber berita" for n in u["pollNames"]), u["pollNames"][:3])
        check("USER: temuan baru tanpa nama sumber/akun", not u["foundSrc"], u["foundSrc"][:3])
        check("USER: status per sumber hanya admin", "hanya untuk admin" in u["src"] and u["jobErr"] == 0 and u["jobRun"] == 0, (u["jobErr"], u["jobRun"]))
        check("USER: tanpa CPU/RAM server", not any(x in ("CPU SERVER", "RAM SERVER") for x in u["kpi"]), u["kpi"])
        check("USER: endpoint status sumber ditolak", u["net"] == 403, u["net"])
        check("USER: tabel database disamarkan (Tabel data NN)", u["tables"] and all(t.rstrip(":").startswith("Tabel data") for t in u["tables"]), u["tables"][:4])
        check("USER: nama job tanpa penyedia/teknologi", not any(x in u["jobs"] for x in ("Bloomberg", "FinancialJuice", "Myfxbook", "Jetstream", "endpoint")),
              u["jobs"][:200])
        check("USER: legenda & ringkasan peta memakai 'layanan'", "LAYANAN & SNAPSHOT" in u["legend"] and "API & SNAPSHOT" not in u["legend"]
              and "layanan" in u["mstat"] and "endpoint" not in u["mstat"] + u["legend"], (u["mstat"], u["legend"][:120]))
        gu = pg.evaluate("""(async()=>{const g=await T.rawFetch('thinking/graph'),sm=document.querySelector('.tk-mapv').__sm,i=sm.debug.info();
            const keep=id=>id==='user'||id.startsWith('hub:')||id.startsWith('ag:');
            return {nodes:g.nodes.length,edges:g.edges.length,src:g.src.n,i,unlabeled:g.nodes.filter(n=>!n.l).length,
              keys:[...new Set(g.nodes.flatMap(n=>Object.keys(n)))],plain:g.nodes.filter(n=>!keep(n.id)&&!/^n[0-9a-f]{10}$/.test(n.id)).map(n=>n.id),
              alias:Object.entries(g.alias||{}).map(([k,v])=>[k,!!sm.debug.node(v)]),routeOk:Object.values(g.routes||{}).every(r=>r.every(id=>sm.debug.node(id))),
              ep:g.nodes.find(n=>n.k==='ep'),text:JSON.stringify(g)}})()""")
        check("USER: peta utuh (titik, simpul, kabel sama dengan graf)", gu["i"]["dots"] == gu["src"] >= 2000 and gu["i"]["nodes"] == gu["nodes"]
              and gu["i"]["edges"] == gu["edges"], (gu["i"]["dots"], gu["i"]["nodes"], gu["i"]["edges"]))
        check("USER: semua simpul tetap berlabel (samaran)", gu["unlabeled"] == 0, gu["unlabeled"])
        mku = pg.evaluate(f"{SM}.debug.markLeak()")
        check("USER: penanda simpul tidak membentuk bidang antarsimpul", mku == 0, mku)
        check("USER: tanpa jalur modul / fungsi / keterangan kode", not set(gu["keys"]) & {"path", "fn", "m", "d", "note", "ttl"}, gu["keys"])
        check("USER: id simpul disamarkan", not gu["plain"], gu["plain"][:5])
        leak = [x for k in ("eps", "tables", "mods", "fns") for x in ADMIN_NAMES[k] if f'"{x}"' in gu["text"] or x in u["page"]]
        check("USER: nama endpoint/tabel/modul/fungsi admin tidak muncul di graf & layar", not leak, leak[:6])
        check("USER: lencana & rute partikel menunjuk simpul samaran", all(v for _, v in gu["alias"]) and gu["routeOk"], gu["alias"])
        pos = pg.evaluate(f"{SM}.debug.node({json.dumps(gu['ep']['id'])})")
        r0 = pg.locator(".tk-mapv canvas.sm-fx").bounding_box()
        pg.mouse.move(r0["x"] + pos["x"] + 4, r0["y"] + pos["y"]); pg.wait_for_timeout(250)
        tip = pg.evaluate("(()=>{const t=document.querySelector('.sm-tip');return t&&!t.hidden?t.innerText:''})()")
        check("USER: tooltip layanan memakai nama samaran", "· layanan" in tip and "LAYANAN DATA" in tip and "/" not in tip.split("\n")[0], tip.replace("\n", " | "))
        pg.evaluate(f"{SM}.debug.play([['s',Date.now()/1000,0],['p',Date.now()/1000,3,0,1,20]])"); pg.wait_for_timeout(100)
        kinds = {q["kind"] for q in pg.evaluate(f"{SM}.debug.particles()")}
        check("USER: arus berjalan di peta samaran (stream & berita baru)", {"s", "p0"} <= kinds, sorted(kinds))
        check("USER: tanpa error JS", not e3, e3[:2])
        pg.screenshot(path=os.path.join(OUT, "think_user.png"))
        c.close()
    b.close()
print(f"\n{sum(ok)}/{len(ok)} lulus")
sys.exit(0 if all(ok) else 1)
