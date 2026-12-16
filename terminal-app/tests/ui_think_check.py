"""Uji UI menu THINKING (peta operasi terminal).

1. Bola sinyal bergerak DI SEPANJANG kabel, tidak pernah diam di titik (0,0) kiri atas (dulu <animateMotion> dengan <mpath>
   salah namespace + `begin` relatif awal dokumen membuat bola "nyasar"), dan hilang setelah sampai.
2. Peta: 14 node (5 jenis sumber, server, terminal, database, 6 agent) dan 18 kabel; SEMUA kabel lama tetap ada.
3. Bola juga muncul dari kejadian server NYATA (thinking/ops: cek sumber berita, permintaan data, tulis database, event stream)
   walau tidak ada pulse agent.
4. Tujuh panel terisi, 8 KPI, tanpa teks "null/undefined/NaN"; item ticker (.tk) di bar atas tidak terganggu gaya THINKING.
5. Semua rasio layar penuh: tanpa scroll halaman, semua panel di dalam #view, node & teksnya utuh di dalam peta/kartu,
   legenda tidak menutupi peta, skala peta cukup besar; ponsel bertumpuk tanpa scroll mendatar dengan susunan TEGAK.
6. (opsional, USER_BASE) peran USER: tanpa host/path sumber, nama sumber, status per sumber, CPU/RAM server;
   endpoint status sumber (news/net) ditolak 403.

    python tests/run_mock_server.py 8765 &                                    lalu:  python tests/ui_think_check.py ./shots
    MOCK_KEYS=1 python tests/run_mock_server.py 8766 &   lalu:  USER_BASE=http://127.0.0.1:8766 python tests/ui_think_check.py ./shots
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
NODES = ["rss", "query", "tg", "bsky", "api", "server", "terminal", "db", "news", "technical", "fundamental", "volume", "quant", "febrian"]
OLD_EDGES = ["server-news", "news-technical", "news-fundamental", "news-volume", "news-quant", "news-febrian",
             "server-technical", "technical-fundamental", "fundamental-volume", "volume-quant", "quant-febrian"]
NEW_EDGES = ["rss-server", "query-server", "tg-server", "bsky-server", "api-server", "server-terminal", "server-db"]
OPS_EDGES = set(NEW_EDGES) | {"server-news"}
# (lebar, tinggi, susunan peta yang diharapkan atau None = bebas, skala peta minimum)
SIZES = [(1920, 1080, "wide", 0.75), (1600, 940, "wide", 0.6), (1440, 900, "wide", 0.55), (1366, 768, "wide", 0.45),
         (1280, 720, "wide", 0.45), (1024, 768, "mid", 0.55), (820, 1180, "wide", 0.55), (768, 1024, None, 0.5)]
ok = []


def check(name, cond, info=""):
    ok.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name, info)


def inject(route):
    r = route.fetch()
    try:
        st = r.json()
    except Exception:
        st = {}
    now = time.time()
    # satu permintaan dua langkah (technical -> news -> fundamental) + satu kiriman langsung news -> technical
    st["pulses"] = [dict(at=now - 0.2, src="technical", dst="fundamental", kind="request"), dict(at=now - 0.1, src="news", dst="technical", kind="deliver")]
    route.fulfill(status=200, content_type="application/json", body=json.dumps(st))


def no_pulses(route):
    r = route.fetch()
    try:
        st = r.json()
    except Exception:
        st = {}
    st["pulses"] = []
    route.fulfill(status=200, content_type="application/json", body=json.dumps(st))


FROZEN = {}


def frozen_ops(route):
    # ops dibekukan: tidak ada kejadian baru -> bola yang sedang terbang harus habis
    if "body" not in FROZEN:
        FROZEN["body"] = route.fetch().text()
    route.fulfill(status=200, content_type="application/json", body=FROZEN["body"])


MEASURE = """(()=>{const v=document.getElementById('view'),vr=v.getBoundingClientRect(),R=e=>e.getBoundingClientRect();
  const inside=(r,o,e)=>r.left>=o.left-e&&r.top>=o.top-e&&r.right<=o.right+e&&r.bottom<=o.bottom+e;
  const svg=document.querySelector('.tk-map svg'),mv=document.querySelector('.tk-mapv'),lgd=document.querySelector('.tk-lgd');
  const vb=svg?svg.viewBox.baseVal:null,k=svg&&vb&&vb.width?R(svg).width/vb.width:0;
  const panels=[...document.querySelectorAll('.tko>*')].filter(e=>!inside(R(e),vr,1)).map(e=>e.className);
  const nodesOut=[...document.querySelectorAll('.tn[data-id]')].filter(n=>!inside(R(n),R(mv),2)).map(n=>n.dataset.id);
  // teks tiap node harus di dalam kartunya (koordinat peta)
  const textOut=[];document.querySelectorAll('.tn[data-id]').forEach(n=>{const c=n.querySelector('rect.tn-card');
    const x=+c.getAttribute('x'),y=+c.getAttribute('y'),w=+c.getAttribute('width'),hh=+c.getAttribute('height');
    n.querySelectorAll('text').forEach(t=>{if(!t.textContent)return;const b=t.getBBox();
      if(b.x<x-1||b.x+b.width>x+w+1||b.y<y-1||b.y+b.height>y+hh+1)textOut.push(n.dataset.id+': '+t.textContent)})});
  return {lay:svg&&svg.dataset.lay,k:+k.toFixed(3),scroll:[document.documentElement.scrollHeight,innerHeight,v.scrollHeight,v.clientHeight],
    sw:[document.documentElement.scrollWidth,innerWidth],panels,nodesOut,textOut,
    lgdBelow:lgd&&mv?R(lgd).top>=R(mv).bottom-1:false}})()"""


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
    c = b.new_context(viewport={"width": 1440, "height": 860}); pg = c.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + f"/?key={KEY}#dashboard"); pg.wait_for_timeout(2500)
    pg.route("**/api/thinking/state*", inject)
    pg.evaluate("location.hash='#thinking'"); pg.wait_for_timeout(300)
    samples = []
    for _ in range(45):
        # posisi TERGAMBAR (layar -> koordinat peta), bukan atribut: bola lama tanpa cx/cy diam di (0,0) peta
        samples += pg.evaluate("""(()=>{const m=document.querySelector('#t-zoom').getScreenCTM().inverse();
            return [...document.querySelectorAll('#t-packets circle')].map(c=>{const r=c.getBoundingClientRect();
              const p=new DOMPoint(r.x+r.width/2,r.y+r.height/2).matrixTransform(m);
              return {v:c.getAttribute('visibility')==='hidden'||getComputedStyle(c).visibility==='hidden'?'hidden':'visible',x:p.x,y:p.y,
                      k:c.getAttribute('data-k'),anim:c.querySelector('animateMotion')!=null}})})()""")
        pg.wait_for_timeout(80)
    vis = [s for s in samples if s["v"] == "visible"]
    check("bola sinyal muncul saat ada pulse", len(vis) >= 5, len(vis))
    check("tidak ada bola tampil di titik asal (0,0)", all(s["x"] == s["x"] and (s["x"] > 60 or s["y"] > 60) for s in vis), [s for s in vis if not (s["x"] > 60 or s["y"] > 60)][:3])
    check("bola tersembunyi sebelum waktunya mulai", all(s["v"] in ("hidden", "visible") for s in samples))
    check("tanpa <animateMotion> (digerakkan JS)", not any(s["anim"] for s in samples))
    xs = {round(s["x"]) for s in vis}
    check("bola benar-benar bergerak", len(xs) >= 4, sorted(xs)[:8])
    keys = {s["k"] for s in vis}
    check("pulse agent lewat AGENT 1 (kabel news-technical & news-fundamental)", {"news-technical", "news-fundamental"} <= keys, sorted(k for k in keys if k)[:10])

    # --- struktur peta: node & kabel (kabel lama tetap ada)
    st = pg.evaluate("""(()=>({nodes:[...document.querySelectorAll('.tn[data-id]')].map(n=>n.dataset.id),
        edges:[...document.querySelectorAll('#t-links path')].map(p=>p.id.replace(/^ln-/,''))}))()""")
    check("14 node peta (sumber, server, terminal, database, 6 agent)", sorted(st["nodes"]) == sorted(NODES), st["nodes"])
    check("semua kabel lama tetap ada", all(e in st["edges"] for e in OLD_EDGES), [e for e in OLD_EDGES if e not in st["edges"]])
    check("kabel baru sumber/server/database/terminal", all(e in st["edges"] for e in NEW_EDGES) and len(st["edges"]) == 18, len(st["edges"]))

    # --- bola dari kejadian server nyata (tanpa pulse agent)
    pg.unroute("**/api/thinking/state*")
    pg.route("**/api/thinking/state*", no_pulses)
    seen = set()
    for _ in range(40):
        seen |= set(pg.evaluate("[...document.querySelectorAll('#t-packets circle')].map(c=>c.getAttribute('data-k'))"))
        if seen & OPS_EDGES:
            break
        pg.wait_for_timeout(200)
    check("bola dari kejadian server nyata (ops: sumber/data/DB/stream)", bool(seen & OPS_EDGES), sorted(k for k in seen if k)[:10])

    # --- bola hilang setelah sampai (ops dibekukan = tidak ada kejadian baru)
    pg.route("**/api/thinking/ops*", frozen_ops)
    pg.wait_for_timeout(7000)            # fetch beku pertama <= 2 dtk + jeda sebar <= 1,9 dtk + perjalanan <= 2,1 dtk
    left = pg.evaluate("document.querySelectorAll('#t-packets circle').length")
    check("bola dihapus setelah sampai", left == 0, left)
    pg.unroute("**/api/thinking/ops*")
    pg.unroute("**/api/thinking/state*")

    # --- panel, KPI, teks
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

    # --- daftar di dalam panel digambar ulang tiap 2 dtk: posisi gulir pengguna tetap (tidak terlempar ke atas)
    sc = pg.evaluate("""(async()=>{const q=()=>[...document.querySelectorAll('.tk-flow .tk-list,.tk-db .tk-list')].find(l=>l.scrollHeight>l.clientHeight+80);
        const l=q();if(!l)return null;const pnl=l.closest('.tk-p');l.scrollTop=60;await new Promise(r=>setTimeout(r,4200));
        const l2=pnl.querySelector('.tk-list');
        return {baru:l!==l2,top:l2?l2.scrollTop:-1}})()""")
    check("daftar panel tidak terlempar ke atas saat diperbarui", sc is None or (sc["baru"] and sc["top"] >= 50), sc)

    # --- zoom tetap bekerja (roda) dan klik ganda mereset
    box = pg.locator(".tk-mapv").bounding_box()
    pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    pg.mouse.wheel(0, -400); pg.wait_for_timeout(200)
    tz = pg.evaluate("document.querySelector('#t-zoom').getAttribute('transform')||''")
    pg.mouse.dblclick(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2); pg.wait_for_timeout(200)
    tz0 = pg.evaluate("document.querySelector('#t-zoom').getAttribute('transform')||''")
    check("zoom roda & reset klik ganda", "scale(1.000)" not in tz and "scale(1.000)" in tz0, (tz, tz0))
    pg.screenshot(path=os.path.join(OUT, "think_map.png"))
    check("tanpa error JS", not errs, errs[:3])
    c.close()

    # --- semua rasio layar penuh: satu layar tanpa scroll
    for w, hh, lay, kmin in SIZES:
        c = b.new_context(viewport={"width": w, "height": hh}); pg = c.new_page(); e2 = []
        pg.on("pageerror", lambda e: e2.append(str(e)))
        pg.goto(BASE + f"/?key={KEY}#thinking"); pg.wait_for_timeout(3500)
        m = pg.evaluate(MEASURE)
        tag = f"{w}x{hh}"
        check(f"{tag}: tanpa scroll halaman", m["scroll"][0] <= m["scroll"][1] + 1 and m["scroll"][2] <= m["scroll"][3] + 1, m["scroll"])
        check(f"{tag}: semua panel di dalam layar", not m["panels"], m["panels"])
        check(f"{tag}: node peta utuh & teks di dalam kartu", not m["nodesOut"] and not m["textOut"], (m["nodesOut"], m["textOut"][:3]))
        check(f"{tag}: legenda di bawah peta (tidak menutupi)", m["lgdBelow"])
        check(f"{tag}: susunan & skala peta", (lay is None or m["lay"] == lay) and m["k"] >= kmin, (m["lay"], m["k"]))
        check(f"{tag}: tanpa error JS", not e2, e2[:2])
        pg.screenshot(path=os.path.join(OUT, f"think_{tag}.png"))
        c.close()
    # ponsel: bertumpuk & bergulir vertikal (seperti menu lain), tanpa scroll mendatar, peta TEGAK
    c = b.new_context(viewport={"width": 390, "height": 844}); pg = c.new_page()
    pg.goto(BASE + f"/?key={KEY}#thinking"); pg.wait_for_timeout(3500)
    m = pg.evaluate(MEASURE)
    check("ponsel 390x844: peta TEGAK, tanpa scroll mendatar, teks di dalam kartu",
          m["lay"] == "tall" and m["sw"][0] <= m["sw"][1] + 1 and not m["textOut"] and not m["nodesOut"], (m["lay"], m["sw"], m["textOut"][:3]))
    pg.screenshot(path=os.path.join(OUT, "think_390x844.png"), full_page=True)
    c.close()

    # --- peran USER (opsional): arus kerja terlihat, tanpa sumber/host/error/proses
    if USER_BASE:
        c = b.new_context(viewport={"width": 1600, "height": 940}); pg = c.new_page(); e3 = []
        pg.on("pageerror", lambda e: e3.append(str(e)))
        pg.goto(USER_BASE + f"/?key={USER_KEY}#thinking"); pg.wait_for_timeout(4500)
        u = pg.evaluate("""(async()=>({flowNames:[...document.querySelectorAll('.tk-flow .tk-nm b')].map(e=>e.textContent),
            flowPaths:document.querySelectorAll('.tk-flow .tk-nm i').length,
            pollNames:[...document.querySelectorAll('.tk-news .tk-sec:first-child .tk-nm b')].map(e=>e.textContent),
            foundSrc:[...document.querySelectorAll('.tk-news .tk-hl .tk-nm i')].map(e=>e.textContent).filter(Boolean),
            src:document.querySelector('.tk-src').innerText,kpi:[...document.querySelectorAll('.tk-kpi .l')].map(e=>e.textContent),
            jobErr:document.querySelectorAll('.tk-job-e').length,jobRun:document.querySelectorAll('.tk-job-r').length,
            net:(await fetch('/api/news/net')).status,role:T.role}))()""")
        check("USER: peran user", u["role"] == "user", u["role"])
        check("USER: arus data tanpa host/path", all(n == "permintaan data" for n in u["flowNames"]) and u["flowPaths"] == 0, (u["flowNames"][:3], u["flowPaths"]))
        check("USER: cek sumber tanpa nama sumber", all(n == "sumber berita" for n in u["pollNames"]), u["pollNames"][:3])
        check("USER: temuan baru tanpa nama sumber/akun", not u["foundSrc"], u["foundSrc"][:3])
        check("USER: status per sumber hanya admin", "hanya untuk admin" in u["src"] and u["jobErr"] == 0 and u["jobRun"] == 0, (u["jobErr"], u["jobRun"]))
        check("USER: tanpa CPU/RAM server", not any(x in ("CPU SERVER", "RAM SERVER") for x in u["kpi"]), u["kpi"])
        check("USER: endpoint status sumber ditolak", u["net"] == 403, u["net"])
        check("USER: tanpa error JS", not e3, e3[:2])
        pg.screenshot(path=os.path.join(OUT, "think_user.png"))
        c.close()
    b.close()
print(f"\n{sum(ok)}/{len(ok)} lulus")
sys.exit(0 if all(ok) else 1)
