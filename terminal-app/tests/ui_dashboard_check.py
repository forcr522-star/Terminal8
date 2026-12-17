"""Uji UI DASHBOARD (Chromium): globe 4 layer (sama dengan GEOPOLITICAL RISK; data bencana di layer RISK), pemilih negara Macro Regime,
tombol "HIGH saja" di Upcoming Macro Events, tombol PENTAGON PIZZA INDEX berlogo pizza di bar atas (+ panel detail), termasuk saat
sumber belum punya angka keramaian live (tombol '—' + alasan, tanpa teks 'null').

    python tests/run_mock_server.py 8765 &   lalu:   python tests/ui_dashboard_check.py ./shots
"""
import os
import sys

from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "."


def pizza_nolive_payload():
    """Respons /api/geo/pizza dari kode backend ASLI (pizza.index) untuk data berbentuk NYATA PizzINT saat sumber belum punya
    angka keramaian live (semua gerai buka & segar, angka null). Diimpor dengan DB sementara: data/terminal.db tidak disentuh."""
    import asyncio
    import json
    import tempfile
    os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "ui.db")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path[:0] = [root, os.path.join(root, "tests")]
    from terminal.providers import pizza as PZ
    import fixtures_sources as F
    mem = {}

    async def fake_get(*a, **k):
        return F.pizza_nolive()
    PZ.get_json = fake_get
    PZ.store.kv_get = lambda k, d=None: mem.get(k, d)
    PZ.store.kv_set = mem.__setitem__
    return json.dumps(asyncio.run(PZ.index()))


BASE = os.environ.get("BASE", "http://127.0.0.1:8765")
ok = []


def check(name, cond, info=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, info)


PIZZA_NOLIVE = pizza_nolive_payload()      # sebelum Playwright (API sync-nya memegang event loop)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
    pg = b.new_page(viewport={"width": 1600, "height": 950}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    reqs = []
    pg.on("request", lambda r: reqs.append(r.url) if "/api/" in r.url else None)
    # dunia tiruan tidak punya kalender: respons dashboard diisi event campuran (HIGH / MODERATE / LOW) untuk menguji tombol
    # (judul panjang nyata + angka Fcst lebar: uji tabel muat selebar panel tanpa geser ke samping)
    EVS = [dict(date=f"2026-12-0{i % 5 + 1} 13:30", country=c, event=ev, impact=imp, forecast=fc)
           for i, (c, imp, ev, fc) in enumerate([("US", "LOW", "Michigan Consumer Sentiment Prelim", 52.1),
                                                ("US", "HIGH", "Core Personal Consumption Expenditures Price Index MoM", 0.3),
                                                ("EUR", "MODERATE", "German Ifo Business Climate", 88.4), ("GB", "HIGH", "UK Consumer Price Index YoY", 3.6),
                                                ("JP", "LOW", "Tertiary Industry Activity MoM", None), ("USD", "HIGH", "Non-Farm Payrolls", 175000),
                                                ("CA", "MODERATE", "Canada Employment Change", -15.2)])]

    def fake_dash(route):
        import json as _j
        r = route.fetch(); d = r.json()
        d["events"] = EVS; d["events_high"] = [e for e in EVS if e["impact"] == "HIGH"]
        route.fulfill(response=r, body=_j.dumps(d), headers=dict(r.headers, **{"content-type": "application/json"}))
    pg.route("**/api/dashboard*", fake_dash)
    pg.goto(BASE + "/#dashboard"); pg.wait_for_timeout(6000)
    sz = pg.evaluate("()=>{const m=document.querySelector('.dash-globe .gl-cv');if(!m)return [0,0];const r=m.getBoundingClientRect();return [r.width,r.height]}")
    check("globe 3D tampil di dashboard (menggantikan peta datar)", sz[0] > 300 and sz[1] > 200 and pg.locator("#view .leaflet-container").count() == 0, sz)
    labs = pg.locator(".dash-globe .gl-lb span").all_inner_texts()
    check("pemilih 4 layer: Risk, Maritime, Airplane, Cyber (HAZARD digabung ke RISK)", [x.upper() for x in labs] == ["RISK", "MARITIME", "AIRPLANE", "CYBER"], labs)
    check("RISK dashboard memuat data bencana (geo/hazard) + legenda BENCANA ALAM", any("/api/geo/hazard" in u for u in reqs)
          and "BENCANA ALAM" in (pg.locator(".dash-globe .lgd.compact").first.text_content() or ""))
    title = lambda: pg.locator(".panel:has(.dash-globe) .ph span").first.text_content()
    check("judul mengikuti layer (Risk)", "Risk" in title(), title())
    for lid, word in (("sea", "Maritime"), ("air", "Airplane"), ("cyber", "Cyber")):
        pg.click(f".dash-globe .gl-lb[data-id={lid}]"); pg.wait_for_timeout(2500)
        check(f"pindah layer {word}: tombol aktif + judul + data dimuat", pg.locator(f".dash-globe .gl-lb[data-id={lid}].on").count() == 1 and word in title()
              and any(f"/api/geo/{'sea' if lid == 'sea' else lid}" in u for u in reqs), title())
    check("legenda ringkas (terlipat) di dashboard", pg.locator(".dash-globe .lgd.compact").count() >= 1 and pg.locator(".dash-globe .lgd.lcp").count() == 0)
    pg.screenshot(path=os.path.join(OUT, "dashboard_globe.png"))
    # pilihan layer dashboard terpisah dari menu GEOPOLITICAL RISK
    pg.evaluate("location.hash='#geo/risk'"); pg.wait_for_timeout(3500)
    check("menu Geo Risk (GLOBAL RISK) tetap globe + feed, pilihan layer sendiri (semua layer digabung)",
          pg.locator("#view .gl-lb[data-id=risk].on").count() == 1 and pg.locator("#view .gl-lb.on").count() == 4 and pg.locator("#view .feed").count() >= 1)
    pg.evaluate("location.hash='#dashboard'"); pg.wait_for_timeout(3000)
    check("kembali ke dashboard: layer terakhir (Cyber) diingat", pg.locator(".dash-globe .gl-lb[data-id=cyber].on").count() == 1)

    # HIGH saja
    badges = lambda: pg.locator(".panel:has(.ph-tog) table.t tbody tr td:last-child").all_inner_texts()
    before = badges()
    pg.click(".ph-tog"); pg.wait_for_timeout(400)
    after = badges()
    msg = pg.locator(".panel:has(.ph-tog) .msg").count()
    check("HIGH saja: hanya rilis berdampak TINGGI", len(before) == 7 and after == ["HIGH", "HIGH", "HIGH"], (before, after))
    check("HIGH saja: tombol aktif & tersimpan per browser", pg.locator(".ph-tog.on").count() == 1 and pg.evaluate("JSON.parse(localStorage.getItem('tm.dash.v1')).evHigh===true"))
    pg.click(".ph-tog"); pg.wait_for_timeout(300)
    check("HIGH saja dimatikan: semua dampak kembali", badges() == before)
    # UPCOMING MACRO EVENTS selalu selebar panelnya (dulu tabel lebih lebar dari panel -> bisa digeser ke samping, Fcst/Impact
    # terpotong). Panel >= 560 px = tabel 5 kolom; lebih sempit = 2 baris per rilis. Semua sel utuh di dalam panel, tidak bertumpuk.
    EVFIT = """()=>{const pb=document.querySelector('.da-ev>.pb'),t=pb&&pb.querySelector('table.t');if(!t)return null;
      const R=e=>e.getBoundingClientRect(),pr=R(pb),out=[],ovl=[];
      t.querySelectorAll('tbody tr').forEach((tr,ri)=>{const cs=[...tr.children],rs=cs.map(R);if(cs.length!==5)out.push(ri+':n'+cs.length);
        cs.forEach((c,i)=>{const r=rs[i];if(!r.width||r.left<pr.left-1||r.right>pr.right+1||c.scrollWidth>c.clientWidth+1)out.push(ri+':'+i+':'+c.textContent.slice(0,14))});
        for(let i=0;i<rs.length;i++)for(let j=i+1;j<rs.length;j++){const a=rs[i],b=rs[j];
          if(a.left<b.right-.5&&b.left<a.right-.5&&a.top<b.bottom-.5&&b.top<a.bottom-.5)ovl.push(ri+':'+i+'x'+j)}});
      const th=[...t.querySelectorAll('thead th')].filter(x=>x.getBoundingClientRect().width).map(x=>[x.textContent,x.scrollWidth<=x.clientWidth+1]);
      return {w:pb.clientWidth,sw:pb.scrollWidth,rows:t.querySelectorAll('tbody tr').length,mode:getComputedStyle(t.querySelector('tbody tr')).display,
        th,out,ovl,txt:t.querySelector('tbody tr:nth-child(2)').innerText.replace(/\\n/g,' | ')}}"""
    for (vw, vh) in [(1600, 950), (1920, 1080), (2560, 1440), (1536, 864), (1366, 768), (1280, 720), (1024, 768), (768, 1024), (390, 844)]:
        pg.set_viewport_size({"width": vw, "height": vh}); pg.wait_for_timeout(700)
        f = pg.evaluate(EVFIT)
        wide = bool(f) and f["w"] >= 560
        check(f"UPCOMING MACRO EVENTS {vw}x{vh}: muat selebar panel tanpa geser, 5 kolom utuh & tidak bertumpuk ({'tabel' if wide else '2 baris'})",
              bool(f) and f["sw"] <= f["w"] and f["rows"] == 7 and not f["out"] and not f["ovl"]
              and (f["mode"] == "table-row" and len(f["th"]) == 5 and all(ok_ for _, ok_ in f["th"]) if wide else f["mode"] == "grid")
              and all(k in f["txt"] for k in ("Core Personal Consumption Expenditures Price Index MoM", "US", "2026-12-02 13:30", "0.3", "HIGH")), f)
        if (vw, vh) in ((1920, 1080), (1366, 768)):
            pg.locator(".da-ev").screenshot(path=os.path.join(OUT, f"dashboard_events_{vw}x{vh}.png"))
    pg.set_viewport_size({"width": 1600, "height": 950}); pg.wait_for_timeout(800)

    # Macro Regime per negara
    check("regime: 10 tombol negara", pg.locator(".reg-pick button").count() == 10)
    rc = pg.evaluate("[...document.querySelectorAll('.reg-pick button')].map(b=>b.style.getPropertyValue('--rc')).filter(Boolean).length")
    check("regime: tombol negara berwarna sesuai regime-nya", rc >= 8, rc)
    pg.click(".reg-pick button[data-cc=JP]"); pg.wait_for_timeout(2500)
    txt = pg.locator(".panel:has(.reg-pick)").inner_text()
    check("regime Jepang tampil (permintaan macro/regime?cc=JP)", any("macro/regime" in u and "cc=JP" in u for u in reqs) and "JAPAN" in txt.upper()
          and pg.locator(".reg-pick button[data-cc=JP].on").count() == 1, txt[:160].replace("\n", " | "))
    check("regime: pilihan negara tersimpan", pg.evaluate("JSON.parse(localStorage.getItem('tm.dash.v1')).regCC==='JP'"))
    pg.screenshot(path=os.path.join(OUT, "dashboard_regime_high.png"))
    pg.reload(); pg.wait_for_timeout(5000)
    check("muat ulang: regime JP & tombol HIGH tetap", pg.locator(".reg-pick button[data-cc=JP].on").count() == 1 and pg.locator(".ph-tog.on").count() == 0)
    # ---- PENTAGON PIZZA INDEX di bar atas: logo pizza + rasio + level (+ hipotesis lembur); klik = panel penjelasan & detail
    # data tiruan: median gerai 2,45/1,90/1,60/1,20 = 1,75x -> LONJAKAN; hipotesis KUAT (jam lembur ET) atau SEDANG (jam kerja ET)
    pz = pg.evaluate("""()=>{const b=document.getElementById('tb-pizza'),t=document.getElementById('top');
      return b?{inTop:t.contains(b),logo:!!b.querySelector('.pz-ic svg .pep'),txt:b.innerText.replace(/\\n/g,' '),overflow:t.scrollWidth-t.clientWidth}:null}""")
    check("pizza index di bar atas: logo pizza + 1.75x + LONJAKAN + hipotesis lembur", bool(pz) and pz["inTop"] and pz["logo"] and "1.75×" in pz["txt"]
          and "LONJAKAN" in pz["txt"] and ("LEMBUR KUAT" in pz["txt"] or "LEMBUR SEDANG" in pz["txt"]) and pz["overflow"] <= 0, pz)
    pg.click("#tb-pizza"); pg.wait_for_timeout(500)
    pop = pg.evaluate("""()=>{const e=document.querySelector('.pzp-pop');if(!e)return null;const r=e.getBoundingClientRect();
      return {txt:e.innerText,inView:r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight,venues:e.querySelectorAll('.pz-v').length,
        scale:e.querySelectorAll('.pzp-scale span').length,on:(e.querySelector('.pzp-scale span.on')||{}).textContent||''}}""")
    check("klik pizza: panel penjelasan + level + hipotesis + skala level + per gerai", bool(pop) and pop["inView"] and pop["scale"] == 4
          and pop["on"].startswith("LONJAKAN") and pop["venues"] >= 4
          and all(k in pop["txt"] for k in ("PENTAGON PIZZA INDEX", "Apakah Pentagon sedang lembur?", "keramaian vs biasa", "hipotesis lembur")),
          pop and {k: pop[k] for k in ("inView", "venues", "scale", "on")})
    pg.screenshot(path=os.path.join(OUT, "dashboard_pizza_panel.png"))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(250)
    check("Esc menutup panel pizza", pg.locator(".pzp-pop").count() == 0)
    pg.evaluate("location.hash='#geo/risk'"); pg.wait_for_timeout(2500)
    check("pindah menu: tombol pizza lepas dari bar atas; kartu pizza GEO berlogo", pg.locator("#tb-pizza").count() == 0
          and pg.locator("#view .gf-pz .gf-h .pz-ic svg").count() >= 1)
    pg.evaluate("location.hash='#dashboard'"); pg.wait_for_timeout(3000)
    check("kembali ke dashboard: tombol pizza tampil lagi (tidak dobel)", pg.locator("#tb-pizza").count() == 1)
    # ---- sumber belum punya angka keramaian live (bentuk nyata PizzINT, dicek 9-10 Des 2026): tombol & panel menampilkan
    #      DOUGHCON resmi PizzINT + gerai buka + keramaian normal jam ini (bukan '—' / 'null'), panel menjelaskan alasannya;
    #      gerai yang buka tetapi belum ada angka live tidak dicoret seperti gerai tutup / data lama
    pg.route("**/api/geo/pizza*", lambda r: r.fulfill(status=200, content_type="application/json", body=PIZZA_NOLIVE))
    pg.reload(); pg.wait_for_timeout(5000)
    pn = pg.evaluate("""()=>{const b=document.getElementById('tb-pizza');return b?{txt:b.innerText.replace(/\\n/g,' '),title:b.title,cls:b.className}:null}""")
    pg.click("#tb-pizza"); pg.wait_for_timeout(500)
    pw = pg.evaluate("""()=>{const e=document.querySelector('.pzp-pop');if(!e)return null;
      return {txt:e.innerText,why:(e.querySelector('.pz-why')||{}).textContent||'',nl:e.querySelectorAll('.pz-v.nl').length,off:e.querySelectorAll('.pz-v.off').length,
        lv:(e.querySelector('.pz-lv')||{}).textContent||'',scale:e.querySelectorAll('.pzp-scale span').length,
        vals:[...e.querySelectorAll('.pz-v b')].map(b=>b.textContent)}}""")
    bad = lambda t: "null" in t.lower() or "undefined" in t.lower()   # noqa: E731
    check("pizza tanpa angka live: tombol & panel menampilkan DOUGHCON + gerai buka + keramaian normal, alasan dijelaskan, gerai tidak dicoret",
          bool(pn) and bool(pw) and "DOUGHCON 5" in pn["txt"] and not bad(pn["txt"]) and "nodata" not in pn["cls"]
          and "DOUGHCON 5" in pn["title"] and "LIVE (0 dari 6 gerai)" in pn["title"] and "0 dari 6 gerai" in pw["why"]
          and pw["lv"] == "DOUGHCON 5" and pw["scale"] == 5 and "gerai buka" in pw["txt"] and "keramaian normal jam ini" in pw["txt"]
          and all(v == "—" or v.startswith("normal ") for v in pw["vals"])
          and pw["nl"] == 6 and pw["off"] == 0 and not bad(pw["txt"]), (pn and pn["txt"], pw and {k: pw[k] for k in ("why", "nl", "off", "lv", "vals")}))
    pg.screenshot(path=os.path.join(OUT, "dashboard_pizza_nolive.png"))
    pg.keyboard.press("Escape"); pg.wait_for_timeout(200)
    pg.unroute("**/api/geo/pizza*")
    check("tanpa error JS", not errs, errs[:3])
    m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    m.goto(BASE + "/#dashboard"); m.wait_for_timeout(5000)
    check("ponsel: tanpa scroll horizontal, globe tampil", m.evaluate("document.documentElement.scrollWidth<=innerWidth+1") and m.locator(".dash-globe .gl-cv").count() == 1)
    pm = m.evaluate("""()=>{const b=document.getElementById('tb-pizza');if(!b)return null;const r=b.getBoundingClientRect();return [r.right<=innerWidth,Math.round(r.width)]}""")
    m.tap("#tb-pizza"); m.wait_for_timeout(500)
    pp = m.evaluate("""()=>{const e=document.querySelector('.pzp-pop');if(!e)return null;const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+.5}""")
    check("ponsel: tombol pizza (logo) muat di bar atas, panel pas layar", bool(pm) and pm[0] and pm[1] <= 40 and pp is True, (pm, pp))
    b.close()
print(f"{sum(ok)}/{len(ok)} lulus")
sys.exit(0 if all(ok) else 1)
