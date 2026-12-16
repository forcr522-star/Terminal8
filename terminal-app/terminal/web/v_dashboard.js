(function(){
const h=T.h;
function quoteRows(rows){
  return T.table([
    {label:'',left:true,get:r=>r.sym,cls:()=>''},
    {label:'',k:'price',fmt:v=>T.fmt(v,v!=null&&v<10?4:2)},
    {label:'',k:'pct',fmt:v=>T.pct(v),cls:v=>T.cls(v)}
  ],rows.filter(r=>r.price!=null),{onRow:r=>T.openAsset(r.sym)});
}
// GPR: nilai RESMI (AI-GPR, rilis harian dengan jeda) + tanggal & umurnya, dan GPR LIVE (estimasi dari berita geopolitik 24 jam
// terminal, dikalibrasi ke skala GPR resmi). Dipakai dashboard; umur dihitung di browser dari tanggal data.
T.gprAge=asof=>{if(!asof)return null;const t=Date.parse(asof+'T00:00:00Z');return isNaN(t)?null:Math.max(0,Math.floor((Date.now()-t)/86400000))};
T.gprView=g=>{
  // Panel GPR mengisi seluruh panelnya: baris ringkas (nilai resmi + level + perubahan + GPR LIVE + umur data) lalu grafik
  // riwayat (area) yang meregang sampai bawah panel, dengan garis rata-rata 30/90 hari dan pita level 90/120/150.
  const age=T.gprAge(g.asof),late=age==null||age>(g.stale_after||7);
  const lv=g.live&&g.live.value!=null?g.live:null;
  const lc=v=>v>=150?'dn':v>=120?'warn':v>=90?'acc':'up';
  const diff=lv&&g.latest!=null?lv.value-g.latest:null;
  const liveBox=lv?h('div',{class:'gpr-live',title:'GPR LIVE · estimasi realtime dari porsi berita geopolitik (perang, militer, rudal, nuklir, teror, invasi …) 24 jam terakhir di 110 feed terminal, '+
      (lv.method==='regresi'?'dikalibrasi dengan regresi harian terhadap GPR resmi (r '+lv.r+', '+lv.fit_days+' hari).':'diskalakan dengan rasio terhadap rata-rata 30 hari (riwayat kalibrasi belum cukup).')+' Bukan angka resmi. '+
      lv.level+(diff!=null?' · '+(diff>=0?'▲ ':'▼ ')+T.fmt(Math.abs(diff),0)+' vs resmi':'')},
      h('small',null,h('i',{class:'gpr-dot'}),'LIVE 24J'),
      h('b',{class:lc(lv.value)},'≈ '+T.fmt(lv.value,0)),
      diff!=null?h('span',{class:'mut gpr-diff'},(diff>=0?'▲':'▼')+T.fmt(Math.abs(diff),0)):null):
    ('live' in g?h('div',{class:'gpr-live wait',title:'GPR LIVE butuh minimal 40 berita dalam 24 jam terakhir (biasanya terpenuhi beberapa menit setelah terminal berjalan).'},h('small',null,h('i',{class:'gpr-dot'}),'LIVE 24J'),h('span',{class:'mut'},'mengumpulkan…')):null);
  const when=g.asof?('Resmi AI-GPR · per '+g.asof+(age!=null?' ('+(age===0?'hari ini':age+' hari lalu')+')':'')):'Data resmi AI-GPR tidak tersedia';
  const basis=lv?'LIVE: '+lv.geo24+' dari '+lv.n24+' berita 24 jam bertema geopolitik ('+(lv.share24*100).toFixed(1)+'%) · '+(lv.method==='regresi'?'regresi r '+lv.r:'rasio 30 hari'):'';
  const hist=(g.hist&&g.hist.length?g.hist:(g.spark||[]).map((v,i)=>[i,v])).filter(p=>p[1]!=null);
  const chart=h('div',{class:'gpr-chart'});
  const el=h('div',{class:'gpr-v'},
    h('div',{class:'gpr-top'},
      h('div',{class:'gpr-main',title:when},h('div',{class:'big'+(late?' gpr-late':'')},T.fmt(g.latest,0)),
        h('div',{class:'gpr-lvl'},h('b',{class:lc(g.latest||0)},g.level||'—',late&&g.asof?h('span',{class:'gpr-tag gpr-tag2',title:when},'TERLAMBAT'):null),
          h('span',{class:T.cls(g.change)},g.change!=null?T.sgn(g.change,1)+' ('+T.pct(g.change_pct,1)+')':'—'))),
      liveBox,
      h('div',{class:'gpr-st'},h('div',null,h('small',null,'30D'),h('b',null,T.fmt(g.avg30,0))),h('div',null,h('small',null,'90D'),h('b',null,T.fmt(g.avg90,0))),
        h('div',null,h('small',null,'180D HI'),h('b',null,T.fmt(g.hi180,0))),h('div',null,h('small',null,'LO'),h('b',null,T.fmt(g.lo180,0))))),
    h('div',{class:'gpr-when'},h('span',{class:late?'warn':'mut'},when),late&&g.asof?h('span',{class:'gpr-tag',title:'Sumber resmi belum merilis data baru / gagal diambil. Bot memakai GPR LIVE selama data resmi terlambat.'},'TERLAMBAT'):null,
      basis?h('span',{class:'mut gpr-basis'},basis):null),
    hist.length>1?chart:null);
  if(hist.length>1)requestAnimationFrame(()=>{if(!chart.isConnected)return;
    const dated=typeof hist[0][0]==='string';
    // panel sangat pendek (laptop 1366x768): grafik jadi sparkline tanpa label sumbu - nilai tetap ada di tooltip
    const tiny=chart.clientHeight>0&&chart.clientHeight<80;
    const bands=[[0,90,'rgba(33,201,147,.05)'],[90,120,'rgba(240,169,46,.05)'],[120,150,'rgba(255,159,67,.07)'],[150,1e4,'rgba(255,91,107,.08)']];
    T.chart(chart,{grid:tiny?{left:2,right:2,top:4,bottom:2}:{left:T.fs(34),right:T.fs(10),top:T.fs(10),bottom:T.fs(dated?20:6)},tooltip:T.tip({valueFormatter:v=>T.fmt(v,0)}),
      xAxis:T.axis({type:'category',data:hist.map(p=>p[0]),boundaryGap:false,axisLabel:{show:dated&&!tiny,fontSize:9.5,color:'#6f7685',hideOverlap:true,formatter:v=>String(v).slice(5)}}),
      yAxis:T.axis({type:'value',scale:true,splitNumber:3,axisLabel:{show:!tiny,fontSize:9.5,color:'#6f7685'}}),
      series:[{type:'line',name:'GPR',data:hist.map(p=>p[1]),showSymbol:false,smooth:.25,lineStyle:{width:1.6,color:'#46d9ff'},
        areaStyle:{color:{type:'linear',x:0,y:0,x2:0,y2:1,colorStops:[{offset:0,color:'rgba(76,201,240,.32)'},{offset:1,color:'rgba(76,201,240,0)'}]}},
        markLine:{silent:true,symbol:'none',label:{show:!tiny,color:'#6f7685',fontSize:T.fs(9),position:'insideEndTop'},data:[
          ...(g.avg30!=null?[{yAxis:g.avg30,name:'30D',lineStyle:{color:'rgba(240,169,46,.55)',type:'dashed'},label:{formatter:'30D'}}]:[]),
          ...(g.avg90!=null?[{yAxis:g.avg90,name:'90D',lineStyle:{color:'rgba(177,151,252,.45)',type:'dotted'},label:{formatter:'90D'}}]:[])]},
        markArea:{silent:true,data:bands.map(([a,b,c])=>[{yAxis:a,itemStyle:{color:c}},{yAxis:b}])}}]});
  });
  return el;
};
T.Views.dashboard=function(root){
  // LAYAR PENUH (desktop): baris atas = LIVE NEWS TV (lebarnya dihitung dari tinggi baris supaya tiap layar video tepat 16:9 —
  // video selalu penuh di panelnya pada skala/zoom browser berapa pun) + globe + live feed; baris bawah = 8 panel data 4x2.
  // Tablet/ponsel: bertumpuk. Susunan di ui.css (.dashfs / .dash-top / .dash-bot).
  const DS=Object.assign({evHigh:false,regCC:'US'},T.ls?T.ls.get('tm.dash.v1',{}):{});    // pilihan tampilan dashboard per browser
  const dsave=()=>T.ls&&T.ls.set('tm.dash.v1',DS);
  const P={mo:T.panel('Market Overview',{np:1}),cot:T.panel('COT Positions',{np:1}),mar:T.panel('Global Monitor',{np:1}),live:T.panel('Live Feed',{np:1}),
    cm:T.panel('Commodities',{np:1}),bond:T.panel('Bond Yields & Spread',{np:1}),gpr:T.panel('GPR Index'),ev:T.panel('Upcoming Macro Events',{np:1}),reg:T.panel('Macro Regime'),cat:T.panel('Latest Catalysts',{np:1})};
  const AREA={mo:'mo',cot:'cot',mar:'glob',live:'feed',cm:'cm',bond:'bond',gpr:'gpr',ev:'ev',reg:'reg',cat:'cat'};
  Object.entries(AREA).forEach(([k,a])=>P[k].el.classList.add('da-'+a));
  // Crypto Fear & Greed (alternative.me, gratis) di header Market Overview — konteks sentimen saja, tidak dipakai SIGNAL.
  const fngEl=h('span',{class:'ph-fng',style:{display:'none'}});P.mo.head.append(fngEl);
  const FNGC=v=>v<25?'#ff5c78':v<45?'#ff9f5a':v<=55?'#e8d5a3':v<=75?'#7fd99a':'#2fe0a5';
  const drawFng=d=>{
    if(!d||d.value==null){fngEl.style.display='none';return}
    const c=FNGC(d.value),sg=v=>v==null?'–':(v>0?'+':'')+Math.round(v);
    fngEl.style.display='';fngEl.style.borderColor=c+'66';
    fngEl.title='Crypto Fear & Greed Index ('+(d.source||'alternative.me')+'): '+d.value+' · '+(d.label||'')+'\n'+
      'Δ 1 hari '+sg(d.chg1)+' · Δ 7 hari '+sg(d.chg7)+'\n0-24 takut ekstrem · 25-44 takut · 45-55 netral · 56-75 serakah · 76-100 serakah ekstrem\n'+
      'Konteks sentimen kripto saja — tidak memengaruhi SIGNAL.';
    fngEl.replaceChildren(h('span',{class:'fng-l'},'CRYPTO F&G'),h('span',{class:'fng-s'},'F&G'),h('b',{style:{color:c}},String(d.value)),h('span',{class:'fng-t',style:{color:c}},d.label||''));
  };
  const loadFng=f=>T.api('market/fng',null,{bg:true,force:!!f}).then(drawFng).catch(()=>{});
  loadFng();T.every(1800e3,()=>loadFng(true));
  // PENTAGON PIZZA INDEX di bar atas (logo pizza + level + rasio; klik = penjelasan & detail) — v_pizza.js, dilepas saat pindah menu
  if(T.pizzaPill)T.pizzaPill();
  // layar penuh browser (tanpa bilah alamat/tab): tombol di kanan bar notifikasi
  const fsLabel=()=>document.fullscreenElement?'KELUAR LAYAR PENUH':'LAYAR PENUH';
  const fsBtn=h('button',{class:'dash-fsbtn',title:'Tampilkan terminal memenuhi layar (sembunyikan bilah browser). Esc untuk keluar.',
    onclick:()=>{try{document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()}catch(e){}}});
  const fsDraw=()=>{fsBtn.replaceChildren(h('span',{class:'ic',html:document.fullscreenElement?
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/></svg>':
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>'}),fsLabel())};
  fsDraw();document.addEventListener('fullscreenchange',fsDraw);T.timers.push(()=>document.removeEventListener('fullscreenchange',fsDraw));
  if(!document.documentElement.requestFullscreen)fsBtn.style.display='none';
  // ---- LIVE di baris atas: LIVE NEWS TV · LIVE CAM (webcam publik zona HOTSPOT; AUTO pindah ke zona yang sedang
  // mengguncang pasar) · keduanya. Mode TV+CAM: LIVE NEWS TV TETAP 4 layar (2x2), LIVE CAM maks. 2 layar bertumpuk di
  // sampingnya (tinggi layar sama dengan TV). Disimpan per browser.
  const hasCam=!!T.liveCam;
  if(!['tv','cam','both'].includes(DS.live)||(!hasCam&&DS.live!=='tv'))DS.live=hasCam?'both':'tv';
  const capOf=m=>m==='both'?2:4;                  // batas layar LIVE CAM (TV selalu 4)
  let GA=null;                                     // globe dashboard: label zona di layar webcam diklik -> globe ke zona itu
  const tv=T.liveTV?T.liveTV({paused:DS.live==='cam',cap:4}):null;
  if(tv)tv.classList.add('da-tv');
  const cam=hasCam?T.liveCam({mem:'dash',cap:capOf(DS.live),paused:DS.live==='tv',title:'Live Cam',
    onZone:z=>{if(GA&&GA.gl&&z&&z.lon!=null)GA.gl.focus(z.lon,z.lat,Math.max(GA.gl.k||0,3))}}):null;
  if(cam)cam.classList.add('da-cam');
  const showLive=()=>{if(tv)tv.style.display=DS.live==='cam'?'none':'';if(cam)cam.style.display=DS.live==='tv'?'none':''};
  showLive();
  const LMODES=[['tv','TV','Hanya LIVE NEWS TV (1 / 2 / 4 layar)'],['cam','CAM','Hanya LIVE CAM: webcam publik zona hotspot (1 / 2 / 4 layar)'],
    ['both','TV+CAM','LIVE NEWS TV (4 layar) dan LIVE CAM (maks. 2 layar) berdampingan']];
  const liveSeg=hasCam?h('div',{class:'dash-live',title:'Tampilan LIVE di baris atas dashboard'},h('span',{class:'dl-l'},h('i'),'LIVE'),
    ...LMODES.map(([k,l,t])=>h('button',{'data-k':k,title:t,onclick:()=>setLive(k)},l))):null;
  const drawLiveSeg=()=>{if(liveSeg)[...liveSeg.querySelectorAll('button')].forEach(b=>b.classList.toggle('on',b.dataset.k===DS.live))};
  drawLiveSeg();
  function setLive(m){
    if(m===DS.live)return;
    DS.live=m;dsave();drawLiveSeg();
    // urutan: jeda dulu (tidak ada pemutar yang dibuat lalu langsung dibuang), ubah batas layar, baru putar lagi
    if(tv&&tv._ltvPause){if(m==='cam')tv._ltvPause(true);tv._ltvCap(4);if(m!=='cam')tv._ltvPause(false)}
    if(cam){if(m==='tv')cam._camPause(true);cam._camCap(capOf(m));if(m!=='tv')cam._camPause(false)}
    showLive();requestAnimationFrame(fitLive);
  }
  const tools=h('div',{class:'dash-tools da-nb'},...(T.notifyBar?[T.notifyBar()]:[]),liveSeg,fsBtn);
  const top=h('div',{class:'dash-top'},tv,cam,P.mar.el,P.live.el);
  const bot=h('div',{class:'dash-bot'},P.mo.el,P.cot.el,P.ev.el,P.cat.el,P.cm.el,P.bond.el,P.gpr.el,P.reg.el);
  const fs=h('div',{class:'dashfs vfill'},tools,top,bot);
  root.append(fs);
  T.fit(true,'v-dash');
  // Lebar dinding LIVE = tinggi baris atas x 16/9 x (kolom/baris layar) -> tiap layar 16:9 tanpa pita hitam / terpotong.
  // Satu dinding (TV atau CAM): maks. 60% lebar (sisanya globe & live feed). Dua dinding (TV 2x2 + CAM 1x2): dipasang
  // BERSAMA (T.wallFit) maks. 64% lebar dan globe + live feed tetap >= 520 px. Bila dibatasi, video mengisi layar dengan
  // pemotongan minimal (cover).
  const fitWall=(p,H,wMin,wMax,wOff)=>{
    if(p.classList.contains('min')){p.style.width=Math.round(wOff)+'px';return}
    const n=p._ltvN?p._ltvN():p._camN?p._camN():4;
    const head=(p.querySelector('.ph')||{}).offsetHeight||36,pad=12,gap=6;
    // Tinggi baris TETAP (mengikuti layar), hanya lebar panel yang bisa diatur. Untuk tiap susunan (kolom x baris):
    // lebar ideal = kolom x tinggi layar x 16/9. Bila melewati batas, layar menyempit -> video "cover" terpotong.
    // Skor = luas layar x (1 - porsi terpotong)^2 -> susunan tanpa potongan selalu menang.
    const cands=n>=4?[[2,2],[4,1],[1,4]]:n===2?[[2,1],[1,2]]:[[1,1]];
    let best=null;
    for(const [c,r] of cands){
      const th=(H-head-pad-(r-1)*gap)/r;
      if(th<=20)continue;
      const width=Math.max(wMin,Math.min(wMax,c*th*16/9+(c-1)*gap+pad));
      const tw=(width-pad-(c-1)*gap)/c;
      const crop=tw/th>16/9?1-th/(tw*9/16):1-tw/(th*16/9);
      const score=tw*th*Math.pow(1-crop,2);
      if(!best||score>best.score)best={c,r,width,score,crop};
    }
    if(!best)return;
    p.style.width=Math.round(best.width)+'px';
    const ap=p._ltvApply||p._camApply;ap&&ap(best.c,best.r);
  };
  // Layar POTRET (monitor tegak / tablet): dinding LIVE satu baris penuh di atas (TV 2x2 : CAM 1x2 = 4 : 2 kolom grid),
  // globe + live feed berdampingan di bawahnya (ui: hud.css). Lebar dinding dari grid; susunan layar dari T.wallBox.
  const PORT=matchMedia(T.PORTRAIT_MQ||'(orientation:portrait) and (min-width:700px) and (min-height:900px)');
  const fitLive=()=>{
    if(!top.isConnected)return;
    const all=[tv,cam].filter(Boolean);
    if(!T.fitOn()){all.forEach(p=>{p.style.removeProperty('width');p.style.removeProperty('grid-column');const ap=p._ltvApply||p._camApply;ap&&ap(null)});return}
    const H=top.clientHeight,W=top.clientWidth;if(!H||!W)return;
    const ws=all.filter(p=>p.style.display!=='none');
    if(PORT.matches&&T.wallBox){
      ws.forEach(p=>{p.style.removeProperty('width');p.style.gridColumn=ws.length>1?(p===tv?'span 4':'span 2'):'1 / -1'});
      requestAnimationFrame(()=>ws.forEach(T.wallBox));return;
    }
    all.forEach(p=>p.style.removeProperty('grid-column'));
    if(ws.length===1)fitWall(ws[0],H,W*.26,W*.6,W*.3);
    else if(T.wallFit){
      const gap=parseFloat(getComputedStyle(top).columnGap)||8;
      T.wallFit(ws,H,Math.max(W*.4,Math.min(W*.64,W-520-3*gap)),{gap0:gap,minW:W*.15});
    }
    else ws.forEach(p=>fitWall(p,H,W*.15,W*.31,W*.15));
  };
  try{const ro=new ResizeObserver(fitLive);ro.observe(top);T.timers.push(()=>ro.disconnect())}catch(e){}
  if(tv)tv._fitTV=fitLive;
  if(cam)cam._fit=fitLive;
  requestAnimationFrame(fitLive);
  // ---- GLOBE 4 LAYER (sama dengan menu GEOPOLITICAL RISK): Risk · Maritime · Airplane · Cyber; pilihan layer sendiri
  const gbox=h('div',{class:'mapbox dash-globe'});
  P.mar.body.append(gbox);P.mar.body.style.overflow='hidden';
  const LAB={risk:'Risk & berita geopolitik',sea:'Maritime',air:'Airplane (militer)',cyber:'Cyber'};
  const gtitle=P.mar.head.firstChild;
  P.mar.head.append(h('a',{class:'ph-link',href:'#geo/risk',title:'Buka layar penuh di GEOPOLITICAL RISK · GLOBAL RISK (semua layer dalam satu globe)'},'Menu Geo ↗'));
  GA=T.geoGlobe(gbox,{mem:'dash.layer',compact:true,onLayer:id=>{gtitle.textContent='Global Monitor · '+(LAB[id]||id)},
    onZone:z=>{if(cam&&DS.live!=='tv')cam._camZone(z.id);else location.hash='#live/'+z.id}});      // klik zona hotspot di globe
  // ---- UPCOMING MACRO EVENTS: tombol "HIGH saja" (kiri atas)
  const hiBtn=h('button',{class:'ph-tog'+(DS.evHigh?' on':''),title:'Tampilkan hanya rilis berdampak TINGGI',onclick:()=>{DS.evHigh=!DS.evHigh;dsave();hiBtn.classList.toggle('on',DS.evHigh);drawEvents()}},'HIGH saja');
  P.ev.head.insertBefore(hiBtn,P.ev.head.children[1]);
  let last=null;
  function drawEvents(){
    if(!last)return;
    const rows=DS.evHigh?(last.events_high||(last.events||[]).filter(r=>r.impact==='HIGH')):(last.events||[]);
    if(!rows.length){P.ev.body.replaceChildren(h('div',{class:'msg'},DS.evHigh?'Tidak ada rilis berdampak TINGGI dalam waktu dekat.':'Tidak ada rilis terjadwal.'));return}
    P.ev.body.replaceChildren(T.table([{label:'Indicator',left:true,get:r=>r.event,cls:()=>'wrap'},{label:'Country',k:'country'},{label:'Date & Time',k:'date'},{label:'Fcst',k:'forecast'},{label:'Impact',node:(_,r)=>T.badge(r.impact)}],rows));
  }
  // ---- MACRO REGIME: pilih negara (tombol berwarna = regime negara itu)
  const REGC=['US','CN','EU','JP','GB','CA','AU','ID','CH','NZ'];
  let regAll={},regData={};
  function drawRegime(){
    const r=regData[DS.regCC];
    const pick=h('div',{class:'reg-pick'},...REGC.map(cc=>{const a=regAll[cc];
      return h('button',{class:cc===DS.regCC?'on':'',style:a?{'--rc':a.color}:null,title:(T.cname?T.cname(cc):cc)+(a?' · '+a.regime:''),'data-cc':cc,
        onclick:()=>{if(DS.regCC===cc)return;DS.regCC=cc;dsave();loadRegime()}},cc)}));
    if(!r){P.reg.body.replaceChildren(pick,h('div',{class:'msg'},r===null?'Regime '+DS.regCC+' tidak tersedia':'Memuat regime '+DS.regCC+'…'));return}
    P.reg.body.replaceChildren(pick,h('div',{class:'row'},h('div',{class:'big',style:{color:r.color}},r.regime),h('div',{class:'mut'},(T.cname?T.cname(DS.regCC):DS.regCC)+' · Growth '+T.sgn(r.growth)+' · Infl '+T.sgn(r.inflation))),
      h('div',{class:'mut',style:{margin:'6px 0 4px',fontSize:'9px',letterSpacing:'.06em'}},'KEY DRIVERS'+(r.asof?' · '+r.asof:'')+(r.source?' · '+r.source:'')),
      T.table([{label:'',left:true,get:r=>r.label,cls:()=>'wrap'},{label:'',k:'actual',fmt:v=>T.fmt(v,2)},{label:'',k:'z',fmt:v=>T.sgn(v)+'σ',cls:v=>T.cls(v)}],(r.drivers||[]).slice(0,6)));
  }
  function loadRegime(){
    drawRegime();
    const cc=DS.regCC;
    T.api('macro/regime',{cc}).then(d=>{regData[cc]=d;if(d.all)regAll=d.all;if(DS.regCC===cc)drawRegime()}).catch(()=>{if(!regData[cc]){regData[cc]=null;if(DS.regCC===cc)drawRegime()}});
  }
  // ---- LIVE FEED: baris berita; berita baru dari stream REALTIME langsung disisipkan di atas (tanpa menunggu 60 dtk)
  let feedIds=new Set();
  // penanda zona di Live Feed diklik -> dinding Live Cam dashboard pindah ke zona itu (AUTO off); mode TV saja -> menu LIVE
  const camZone=id=>{if(cam&&cam._camZone&&DS.live!=='tv')cam._camZone(id);else location.hash='#live/'+id};
  const feedRow=(f,fresh)=>h('a',{class:'feed'+(fresh?' feed-new':''),href:f.link,target:'_blank','data-id':f.id,style:{padding:'6px 10px'}},
    h('div',{class:'m'},h('span',{class:'acc'},T.ago(f.ts)),f.fast?h('span',{class:'fastb',title:'Sumber cepat (squawk)'},'⚡'):null,h('span',null,f.source),
      f.flash?T.badge('FLASH'):null,f.prio==='CRIT'?T.badge('CRIT'):null,T.hot?T.hot.slot(f.title,camZone):null),h('div',{class:'tt'},f.title));   // + penanda zona HOTSPOT
  if(T.stream)T.timers.push(T.stream.on('news',f=>{
    if(!f||!f.id||feedIds.has(f.id)||!P.live.body.isConnected)return;
    feedIds.add(f.id);
    if(!P.live.body.querySelector('.feed'))P.live.body.replaceChildren();
    P.live.body.prepend(feedRow(f,true));
    [...P.live.body.querySelectorAll('.feed')].slice(40).forEach(x=>x.remove());
  }));
  const fill=d=>{
    if(d.indices)P.mo.body.replaceChildren(quoteRows(d.indices));
    if(d.commodities)P.cm.body.replaceChildren(quoteRows(d.commodities));
    if(d.cot)P.cot.body.replaceChildren(T.table([{label:'Asset',left:true,k:'asset'},{label:'Long / Short',node:(_,r)=>{const b=h('div',{class:'bar2'},h('i',{style:{width:(r.long_pct||0)+'%',background:'#1aa57a'}}),h('i',{style:{width:(100-(r.long_pct||0))+'%',background:'#e0475a'}}));return b}},{label:'Net',k:'net',fmt:v=>T.big(v)},{label:'Δ Wk',k:'chg',fmt:v=>T.big(v),cls:v=>T.cls(v)}],d.cot));
    // Kosong = memang tidak tersedia dari sumber terbuka (bukan bug): tampil "n/a" + alasan di tooltip. Ujung pendek memakai
    // 2Y bila ada, selain itu tenor terpendek yang tersedia (label tenornya ditampilkan).
    const na=(r)=>h('span',{class:'na-cell',title:r.note||'tidak tersedia dari sumber terbuka'},'n/a');
    if(d.bonds)P.bond.body.replaceChildren(T.table([{label:'Curve',left:true,k:'name'},
      {label:'Short',get:r=>r,node:(_,r)=>r.y_short==null?na(r):h('span',null,r.short_tenor&&r.short_tenor!=='2Y'?h('small',{class:'tn'},r.short_tenor+' '):null,T.fmt(r.y_short,3))},
      {label:'10Y',get:r=>r,node:(_,r)=>r.y10==null?na(r):T.fmt(r.y10,3)},
      {label:'Sprd',get:r=>r,node:(_,r)=>r.spread==null?na(r):h('span',{class:r.spread<0?'dn':'up',title:r.spread_label||'2s10s'},T.sgn(r.spread,0)+'bp',r.spread_label&&r.spread_label!=='2s10s'?h('small',{class:'tn'},' '+r.spread_label):null)}],d.bonds));
    if(d.gpr)P.gpr.body.replaceChildren(T.gprView(d.gpr));
    else P.gpr.body.replaceChildren(h('div',{class:'msg'},'GPR tidak tersedia'));
    if(d.feed){feedIds=new Set(d.feed.map(f=>f.id));P.live.body.replaceChildren(...d.feed.map(f=>feedRow(f)))}
    if(d.events){last=d;drawEvents()}
    if(d.regime&&!regData.US){regData.US=Object.assign({},d.regime);if(!regAll.US)regAll.US={regime:d.regime.regime,color:d.regime.color}}
    drawRegime();
    if(d.catalysts)P.cat.body.replaceChildren(T.table([{label:'Title',left:true,get:r=>r.title,cls:()=>'wrap'},{label:'Region',k:'region'},{label:'Bias',node:(_,r)=>T.badge(r.bias)},{label:'Impact',node:(_,r)=>T.badge(r.impact)}],d.catalysts));
  };
  const onErr=e=>{[P.mo,P.cm,P.cot,P.bond,P.ev,P.reg,P.cat,P.live].forEach(p=>{if(!p.body.querySelector('table,.feed,.row'))p.body.replaceChildren(h('div',{class:'msg err'},e.message))})};
  const cached=!!T.cache.get('dashboard');
  if(!cached)[P.mo,P.cm,P.cot,P.bond,P.ev,P.reg,P.cat,P.live].forEach(p=>p.body.append(h('div',{class:'msg'},'Memuat…')));
  // Kunjungan ulang: data tersimpan langsung tampil, lalu diperbarui di latar belakang. Polling berikutnya hanya memperbarui isi.
  T.cachedThen('dashboard',null,d=>fill(d)).catch(onErr);
  loadRegime();                              // regime negara pilihan + warna regime semua negara (untuk tombol)
  T.every(60000,()=>T.api('dashboard',null,{force:true}).then(fill).catch(()=>{}));
};
})();
