"""Uji UI LIVE NEWS TV di DASHBOARD (Chromium, YouTube TIRUAN - tanpa jaringan):
  mode LIVE baris atas (TV+CAM bawaan: 4 layar TV + 2 webcam; CAM; TV) + diingat,
  4 layar live, satu layar bersuara, tombol bisukan/nyalakan, volume, ducking saat notifikasi dibacakan,
  fallback saat embed ditolak, ganti channel, tambah channel, tata letak 1/2/4, sembunyikan, ponsel, bersih saat pindah menu.

    python tests/run_mock_server.py 8765 &   lalu:   python tests/ui_livetv_check.py ./shots
"""
import os
import sys

from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
BASE = os.environ.get("BASE", "http://127.0.0.1:8765")
ok = []


def check(name, cond, info=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, info if not cond else "")


# IFrame Player API tiruan: mencatat setiap perintah (mute/unMute/setVolume) per pemutar
FAKE_API = r"""
window.__yt={calls:[],players:[]};
window.YT={PlayerState:{ENDED:0,PLAYING:1},Player:function(el,opts){
  const self=this,id=window.__yt.players.length,src=el.src||'';
  this.src=src;this.vol=100;this.muted=true;this.dead=false;window.__yt.players.push(this);
  const log=(f,a)=>window.__yt.calls.push([id,f,a===undefined?null:a]);
  this.mute=()=>{this.muted=true;log('mute')};this.unMute=()=>{this.muted=false;log('unMute')};
  this.setVolume=v=>{this.vol=v;log('setVolume',v)};this.getVolume=()=>this.vol;this.isMuted=()=>this.muted;
  this.playVideo=()=>log('play');this.destroy=()=>{this.dead=true;log('destroy')};
  setTimeout(()=>{if(/ERR/.test(src)){opts.events.onError&&opts.events.onError({data:150,target:self});return}
    opts.events.onReady&&opts.events.onReady({target:self})},60);
}};
setTimeout(()=>window.onYouTubeIframeAPIReady&&window.onYouTubeIframeAPIReady(),20);
"""
EMBED = "<!doctype html><html><body style='margin:0;background:#0b1422;color:#8ab;font:12px sans-serif;display:flex;align-items:center;justify-content:center;height:100vh'>VIDEO TIRUAN</body></html>"


def fake_youtube(ctx):
    ctx.route("https://www.youtube.com/iframe_api", lambda r: r.fulfill(status=200, content_type="text/javascript", body=FAKE_API))
    ctx.route("https://www.youtube.com/embed/**", lambda r: r.fulfill(status=200, content_type="text/html", body=EMBED))


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
    ctx = b.new_context(viewport={"width": 1600, "height": 950})
    ctx.grant_permissions(["notifications"], origin=BASE)
    fake_youtube(ctx)
    pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "/#dashboard"); pg.wait_for_timeout(4500)
    J = pg.evaluate
    # ---- mode LIVE baris atas: TV+CAM (bawaan: TV tetap 4 layar, CAM maks. 2 layar) / CAM / TV, diingat per browser
    TVP, CAMP = ".dash-top>.ltv:not(.lcam)", ".dash-top>.lcam"
    TV = ".dash-top>.ltv:not(.lcam) "                                   # panel LIVE NEWS TV (bukan panel Live Cam)
    walls = lambda: J("""([a,b])=>{const t=document.querySelector(a),c=document.querySelector(b),v=document.getElementById('view');
      const vis=e=>!!e&&getComputedStyle(e).display!=='none',on=document.querySelector('.dash-live button.on');
      return {tv:t?t.querySelectorAll('.ltv-tile').length:-1,cam:c?c.querySelectorAll('.ltv-tile').length:-1,tvVis:vis(t),camVis:vis(c),
        frames:document.querySelectorAll('.dash-top iframe').length,scroll:v.scrollHeight-v.clientHeight,mode:on?on.dataset.k:null}}""", [TVP, CAMP])
    w = walls()
    check("bawaan TV+CAM: LIVE NEWS TV tetap 4 layar + 2 layar webcam, tanpa scroll", w["mode"] == "both" and w["tv"] == 4 and w["cam"] == 2 and w["frames"] == 6 and w["scroll"] <= 1, w)
    # tiap layar mendekati 16:9 (dinding dipasang bersama: TV 2x2 + CAM 1x2) dan globe + live feed tetap punya ruang
    geo = J("""()=>{const r=e=>e.getBoundingClientRect();const tiles=[...document.querySelectorAll('.dash-top .ltv-tile')].map(e=>{const b=r(e);return b.width/b.height});
      const g=document.querySelector('.dash-top>.da-glob'),f=document.querySelector('.dash-top>.da-feed'),top=document.querySelector('.dash-top');
      return {ar:tiles.map(x=>Math.round(x*100)/100),glob:Math.round(r(g).width),feed:Math.round(r(f).width),over:Math.round(r(f).right-r(top).right)}}""")
    check("TV+CAM: semua layar ±12% dari 16:9, globe & live feed tidak terdesak (>=200 px), tidak melewati tepi", all(abs(a / (16 / 9) - 1) <= .12 for a in geo["ar"]) and geo["glob"] >= 200 and geo["feed"] >= 200 and geo["over"] <= 1, geo)
    pg.screenshot(path=os.path.join(OUT, "livetv_dashboard_both.png"))
    pg.click(".dash-live button[data-k='cam']"); pg.wait_for_timeout(1800)
    w = walls()
    check("mode CAM: pemutar TV dihentikan, 4 layar webcam, tanpa scroll", not w["tvVis"] and w["tv"] == 0 and w["cam"] == 4 and w["frames"] == 4 and w["scroll"] <= 1, w)
    pg.click(".dash-live button[data-k='tv']"); pg.wait_for_timeout(1800)
    w = walls()
    check("mode TV: webcam dihentikan, 4 layar TV, tanpa scroll", not w["camVis"] and w["cam"] == 0 and w["tv"] == 4 and w["frames"] == 4 and w["scroll"] <= 1, w)
    pg.reload(); pg.wait_for_timeout(4500)
    w = walls()
    check("mode LIVE diingat setelah muat ulang (TV, 4 layar)", w["mode"] == "tv" and w["tv"] == 4 and w["cam"] == 0, w)
    check("panel LIVE NEWS TV tampil di dashboard (baris atas, tepat di bawah bar notifikasi + pilihan LIVE)", J("""()=>{const n=document.querySelector('#view .dash-tools');const top=n&&n.nextElementSibling;
      const p=document.querySelector('#view .panel.ltv');return !!p&&!!top&&top.classList.contains('dash-top')&&top.firstElementChild===p&&!!n.querySelector('.notify-bar')&&!!n.querySelector('.dash-live')}"""))
    fs = J("""()=>{const v=document.getElementById('view');const out=[];
      const areas=[document.querySelector('#view .dash-tools'),...document.querySelectorAll('#view .dash-top>*,#view .dash-bot>*')].filter(e=>e&&getComputedStyle(e).display!=='none');
      areas.forEach(e=>{const r=e.getBoundingClientRect();if(r.bottom>innerHeight+1||r.right>innerWidth+1||(e.classList.contains('panel')&&r.height<100))out.push([e.className,Math.round(r.bottom),Math.round(r.height)])});
      return {scroll:v.scrollHeight-v.clientHeight,n:areas.length,out}}""")
    check("dashboard FULLSCREEN: 12 area (bar + Live TV + globe + live feed + 8 panel) muat satu layar, tanpa scroll", fs["scroll"] <= 1 and fs["n"] == 12 and not fs["out"], fs)
    # layar penuh: SATU tombol saja = ⛶ di bar atas, tepat di sebelah LOGOUT (fokus menu + layar penuh browser);
    # tombol "LAYAR PENUH" kedua di bar notifikasi dashboard dihapus
    fsb = J("""()=>{const b=document.getElementById('tb-fs'),lo=document.getElementById('logout'),r=b&&b.getBoundingClientRect();
      return {dash:document.querySelectorAll('#view .dash-fsbtn').length+[...document.querySelectorAll('#view .dash-tools button')].filter(x=>/layar penuh/i.test(x.textContent+' '+x.title)).length,
        top:!!b&&b.parentElement.id==='top',nextLo:!!b&&b.nextElementSibling===lo,vis:!!r&&r.width>0&&r.height>0&&r.right<=innerWidth&&r.top>=0}}""")
    check("tombol layar penuh hanya di kanan atas dekat LOGOUT (tombol di dalam dashboard dihapus)", fsb["dash"] == 0 and fsb["top"] and fsb["nextLo"] and fsb["vis"], fsb)
    pg.click("#tb-fs"); pg.wait_for_timeout(500)
    fsm = J("()=>({on:document.body.classList.contains('fsm'),dash:!!document.querySelector('#view .dashfs'),bar:getComputedStyle(document.getElementById('fsbar')).display})")
    pg.click("#fsbar .fsm-x"); pg.wait_for_timeout(500)
    check("tombol ⛶ kanan atas: dashboard memenuhi layar, ✕ KELUAR kembali", fsm["on"] and fsm["dash"] and fsm["bar"] == "flex"
          and not J("document.body.classList.contains('fsm')"), fsm)
    tiles = J("()=>[...document.querySelectorAll('.dash-top>.ltv:not(.lcam) .ltv-tile')].map(t=>({ch:t.dataset.ch,src:(t.querySelector('iframe')||{}).src||'',badge:(t.querySelector('.ltv-badge')||{}).textContent}))")
    check("desktop: 4 layar sekaligus (Bloomberg, Yahoo Finance, CNBC, CNBC Indonesia)", [t["ch"] for t in tiles] == ["bloomberg", "yahoo", "cnbc", "cnbcid"], tiles)
    check("layar live memakai ID siaran dari server", "BBGlive0001" in tiles[0]["src"] and "YAHlive0001" in tiles[1]["src"] and "CNIlive0001" in tiles[3]["src"], [t["src"][:60] for t in tiles])
    check("channel tidak live -> video terbaru (lencana VIDEO)", "vod0" in tiles[2]["src"] and tiles[2]["badge"] == "VIDEO" and tiles[0]["badge"].endswith("LIVE"), tiles[2])
    check("autoplay dibisukan (aturan browser) + enablejsapi + origin", all("autoplay=1" in t["src"] and "mute=1" in t["src"] and "enablejsapi=1" in t["src"] and "origin=" in t["src"] for t in tiles))
    n_list = pg.locator(".ltv-ch").count(); n_live = pg.locator(".ltv-ch .ltv-dot.live").count()
    check("daftar channel berita ekonomi (12) dengan status LIVE", n_list == 12 and n_live >= 5, (n_list, n_live))
    calls = lambda: J("()=>window.__yt?window.__yt.calls:[]")
    check("awal: semua layar bisu (tidak ada unMute)", not [c for c in calls() if c[1] == "unMute"] and len([c for c in calls() if c[1] == "mute"]) >= 4, calls()[:6])
    pg.screenshot(path=os.path.join(OUT, "livetv_dashboard.png"))

    # ---- tombol AUDIO: hanya layar terpilih (1) yang bersuara
    pg.click(TV + ".ltv-audio"); pg.wait_for_timeout(500)
    cs = calls()
    check("AUDIO NYALA: layar 1 unMute + volume 80", any(c[0] == 0 and c[1] == "unMute" for c in cs) and [c for c in cs if c[0] == 0 and c[1] == "setVolume"][-1][2] == 80, cs[-6:])
    check("layar lain tetap bisu", not any(c[0] in (1, 2, 3) and c[1] == "unMute" for c in cs))
    check("tombol berubah: AUDIO NYALA", "AUDIO NYALA" in pg.locator(TV + ".ltv-audio").text_content() and "on" in pg.locator(TV + ".ltv-audio").get_attribute("class").split())
    # ---- speaker layar 2: suara pindah (tidak bertabrakan)
    pg.click(TV + ".ltv-tile[data-i='1'] .ltv-spk"); pg.wait_for_timeout(400)
    st = J("()=>T.liveTVState()")
    mutes0 = [c for c in calls() if c[0] == 0][-1]
    check("speaker layar 2: layar 2 bersuara, layar 1 dibisukan", st["focus"] == 1 and st["audio"] and mutes0[1] == "mute" and any(c[0] == 1 and c[1] == "unMute" for c in calls()), (st, mutes0))
    pg.click(TV + ".ltv-tile[data-i='0'] .ltv-spk"); pg.wait_for_timeout(300)
    # ---- volume
    pg.evaluate("()=>{const v=document.querySelector('.dash-top>.ltv:not(.lcam) .ltv-vol');v.value='60';v.dispatchEvent(new Event('input'))}"); pg.wait_for_timeout(200)
    check("slider volume -> setVolume(60)", [c for c in calls() if c[0] == 0 and c[1] == "setVolume"][-1][2] == 60)

    # ---- DUCKING: notifikasi dibacakan -> live news mengecil (60 x 20% = 12) lalu kembali 60
    J("""()=>{const k='tm.notify.v2.'+(window.__ROLE==='admin'?'admin':'user');const s=JSON.parse(localStorage.getItem(k)||'{}');
      Object.assign(s,{on:true,kinds:['news','squawk','calendar','rates','curve','signal','liq','alert'],sound:true,speak:true,min:'low',bg:true});localStorage.setItem(k,JSON.stringify(s))}""")
    pg.reload(); pg.wait_for_timeout(4000)
    pg.click(TV + ".ltv-bar >> nth=0"); pg.wait_for_timeout(300)           # klik = interaksi pengguna (suara diizinkan) + pilih layar 1
    if "AUDIO MATI" in pg.locator(TV + ".ltv-audio").text_content():
        pg.click(TV + ".ltv-audio")
    pg.wait_for_timeout(500)
    v0 = J("()=>T.liveTVState()")
    check("pengaturan audio diingat setelah muat ulang (volume 60, audio nyala)", v0["vol"] == 60 and v0["audio"], v0)
    handled = J("()=>T.notifyLocal({kind:'alert',title:'Uji ducking: EURUSD menyentuh 1.1000',level:'high',say:'Uji notifikasi. Suara live news harus mengecil saat kalimat ini dibacakan.'})")
    check("notifikasi lokal diterima pusat notifikasi", handled)
    pg.wait_for_timeout(900)
    dv = [c for c in calls() if c[0] == 0 and c[1] == "setVolume"]
    st = J("()=>T.liveTVState()")
    check("saat notifikasi dibacakan: volume live news turun ke 12 (20%)", st["ducked"] and dv and dv[-1][2] == 12, (st, dv[-3:]))
    check("lencana '↓ NOTIFIKASI' tampil", pg.locator(TV + ".ltv-ducktag.on").count() == 1)
    pg.screenshot(path=os.path.join(OUT, "livetv_ducking.png"))
    for _ in range(40):
        if not J("()=>T.duck.active()"):
            break
        pg.wait_for_timeout(500)
    pg.wait_for_timeout(700)
    dv = [c for c in calls() if c[0] == 0 and c[1] == "setVolume"]
    st = J("()=>T.liveTVState()")
    check("sesudah notifikasi selesai: volume kembali 60", not st["ducked"] and dv[-1][2] == 60 and pg.locator(TV + ".ltv-ducktag.on").count() == 0, (st, dv[-3:]))
    # ducking saat audio dibisukan tidak membuat suara apa pun
    pg.click(TV + ".ltv-audio"); pg.wait_for_timeout(300)
    check("AUDIO MATI: layar 1 dibisukan", [c for c in calls() if c[0] == 0 and c[1] in ("mute", "unMute")][-1][1] == "mute" and "AUDIO MATI" in pg.locator(TV + ".ltv-audio").text_content())
    pg.click(TV + ".ltv-audio"); pg.wait_for_timeout(300)

    # ---- ganti channel, embed ditolak -> video terbaru / tombol YouTube
    pg.click(TV + ".ltv-tile[data-i='2'] .ltv-bar"); pg.wait_for_timeout(200)
    check("daftar channel melayang tertutup dulu (video lebih besar)", not pg.locator(TV + ".ltv-list").is_visible())
    pg.click(TV + ".ltv-chbtn"); pg.wait_for_timeout(200)
    check("tombol CHANNEL membuka daftar channel", pg.locator(TV + ".ltv-list").is_visible() and pg.locator(TV + ".ltv-chbtn.on").count() == 1)
    pg.click(TV + ".ltv-ch[data-id='sky']"); pg.wait_for_timeout(1200)
    check("pilih channel -> daftar menutup otomatis", not pg.locator(TV + ".ltv-list").is_visible())
    t2 = J("()=>{const t=document.querySelector('.dash-top>.ltv:not(.lcam) .ltv-tile[data-i=\"2\"]');return {ch:t.dataset.ch,src:(t.querySelector('iframe')||{}).src||'',badge:t.querySelector('.ltv-badge').textContent}}")
    check("klik channel -> tampil di layar terpilih (3)", t2["ch"] == "sky", t2)
    check("pemutar menolak siaran live (kode 150) -> otomatis video terbaru", "vod0" in t2["src"] and t2["badge"] == "VIDEO", t2)
    pg.click(TV + ".ltv-chbtn"); pg.click(TV + ".ltv-ch[data-id='cnbctv18']"); pg.wait_for_timeout(1000)
    t2 = J("()=>{const t=document.querySelector('.dash-top>.ltv:not(.lcam) .ltv-tile[data-i=\"2\"]');return {src:(t.querySelector('iframe')||{}).src||'',fb:!!t.querySelector('.ltv-fb')}}")
    check("siaran embed=false dari server -> langsung video terbaru (bukan layar error)", "vod0" in t2["src"] and not t2["fb"], t2)
    # ---- tambah channel/video sendiri
    pg.click(TV + ".ltv-chbtn"); pg.fill(TV + ".ltv-add .in", "https://youtu.be/ERRvideo001"); pg.click(TV + ".ltv-add .btn"); pg.wait_for_timeout(1500)
    fb = J("()=>{const t=document.querySelector('.dash-top>.ltv:not(.lcam) .ltv-tile[data-i=\"2\"]');const f=t.querySelector('.ltv-fb');return f?f.innerText:''}")
    check("video yang menolak embed tanpa cadangan -> kartu 'Tonton di YouTube'", "tonton di youtube" in fb.lower() and "tidak mengizinkan" in fb, fb)
    pg.click(TV + ".ltv-chbtn"); pg.fill(TV + ".ltv-add .in", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"); pg.click(TV + ".ltv-add .btn"); pg.wait_for_timeout(1200)
    src = J("()=>(document.querySelector('.dash-top>.ltv:not(.lcam) .ltv-tile[data-i=\"2\"] iframe')||{}).src||''")
    check("tambah URL video -> diputar di layar terpilih + masuk daftar", "dQw4w9WgXcQ" in src and pg.locator(TV + ".ltv-ch .ltv-rm").count() == 2, src)
    pg.click(TV + ".ltv-chbtn"); pg.fill(TV + ".ltv-add .in", "https://evil.example.com/x"); pg.click(TV + ".ltv-add .btn"); pg.wait_for_timeout(800)
    check("input bukan YouTube ditolak dengan pesan jelas", "Masukkan URL YouTube" in pg.locator(TV + ".ltv-note").inner_text())
    pg.locator(TV + ".ltv-ch .ltv-rm").first.click(); pg.wait_for_timeout(500)
    check("hapus channel tambahan", pg.locator(TV + ".ltv-ch .ltv-rm").count() == 1)

    # ---- tata letak 1 / 2 / 4 + diingat
    pg.click(TV + ".ltv-seg button[data-n='2']"); pg.wait_for_timeout(700)
    check("tata letak 2 layar", pg.locator(TV + ".ltv-tile").count() == 2)
    pg.click(TV + ".ltv-seg button[data-n='1']"); pg.wait_for_timeout(700)
    # lebar panel TV mengikuti tinggi baris atas (tile 16:9), jadi ukurannya relatif terhadap area videonya sendiri
    w1 = J("()=>{const p=document.querySelector('.dash-top>.ltv:not(.lcam)');return [p.querySelector('.ltv-tile').getBoundingClientRect().width,p.querySelector('.ltv-main').getBoundingClientRect().width]}")
    check("tata letak 1 layar (mengisi area Live TV)", pg.locator(TV + ".ltv-tile").count() == 1 and w1[0] >= w1[1] * 0.95 and w1[0] > 400, w1)
    pg.reload(); pg.wait_for_timeout(3500)
    check("pilihan tata letak diingat setelah muat ulang", pg.locator(TV + ".ltv-tile").count() == 1)
    pg.click(TV + ".ltv-seg button[data-n='4']"); pg.wait_for_timeout(700)
    pg.click(TV + ".ltv-hide"); pg.wait_for_timeout(400)
    check("Sembunyikan: pemutar dihentikan + keterangan hemat kuota", pg.locator(TV + ".ltv-tile").count() == 0 and not pg.locator(TVP + ">.pb").is_visible() and pg.locator(TV + ".ltv-off").is_visible())
    pg.click(TV + ".ltv-hide"); pg.wait_for_timeout(800)
    check("Tampilkan lagi: 4 layar", pg.locator(TV + ".ltv-tile").count() == 4)
    # ---- pindah menu: pemutar dibersihkan (tidak ada suara tertinggal)
    before = len([c for c in calls() if c[1] == "destroy"])
    pg.evaluate("location.hash='#macro'"); pg.wait_for_timeout(2500)
    check("pindah menu: semua pemutar dihentikan", pg.locator("iframe[src*='youtube.com/embed']").count() == 0 and len([c for c in calls() if c[1] == "destroy"]) >= before + 4)
    pg.evaluate("location.hash='#dashboard'"); pg.wait_for_timeout(2500)
    check("kembali ke dashboard: live news langsung tampil lagi", pg.locator(TV + ".ltv-tile iframe").count() == 4)
    check("tanpa error JavaScript", not errs, errs[:3])

    # ---- ponsel
    m = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    fake_youtube(m)
    mp = m.new_page(); merrs = []
    mp.on("pageerror", lambda e: merrs.append(str(e)))
    mp.goto(BASE + "/#dashboard"); mp.wait_for_timeout(4500)
    mw = mp.evaluate("""()=>{const t=document.querySelector('.dash-top>.ltv:not(.lcam)'),c=document.querySelector('.dash-top>.lcam');
      const w=e=>{const x=e&&e.querySelector('.ltv-tile');return x?Math.round(x.getBoundingClientRect().width):0};
      return {tv:t?t.querySelectorAll('.ltv-tile').length:0,cam:c?c.querySelectorAll('.ltv-tile').length:0,tw:w(t),cw:w(c),ow:document.documentElement.scrollWidth-innerWidth}}""")
    check("ponsel (TV+CAM): 1 layar TV + 1 layar webcam selebar layar, tanpa geser horizontal", mw["tv"] == 1 and mw["cam"] == 1 and mw["tw"] > 300 and mw["cw"] > 300 and mw["ow"] <= 1, mw)
    mp.screenshot(path=os.path.join(OUT, "livetv_mobile.png"))
    check("ponsel: tanpa error JavaScript", not merrs, merrs[:3])
    b.close()

print(f"\n{sum(ok)}/{len(ok)} lulus")
sys.exit(0 if all(ok) else 1)
