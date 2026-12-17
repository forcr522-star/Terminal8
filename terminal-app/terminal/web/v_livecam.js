// =====================================================================================================================
// LIVE CAM: webcam publik seluruh dunia (semua negara) - GRATIS, tanpa API key.
//   T.liveCam(opts)  : dinding webcam 1 / 2 / 4 layar (dipakai DASHBOARD, GEOPOLITICAL RISK dan menu LIVE)
//     - AUTO (default ON): layar diisi webcam zona HOTSPOT terpanas (berita yang berpotensi mengguncang pasar, mis. Selat
//       Hormuz) dan otomatis berpindah saat zona lain memanas. AUTO OFF = Anda memilih sendiri.
//     - pilih manual (daftar KAMERA): layar itu DIPIN (tidak diganti AUTO) sampai pin dilepas.
//     - siaran yang tidak bisa diputar -> kandidat berikutnya (siaran live lain di tempat yang sama) -> Windy (bila ada
//       kunci) -> tombol "Cari di YouTube". Tab disembunyikan = pemutar dijeda (hemat kuota).
//   T.camBrowser(opts): daftar webcam (HOTSPOT / per region & negara + cari)
//   T.hot            : data hotspot bersama (penanda zona untuk live feed, menu LIVE, SIGNAL)
// Pemutar = embed resmi YouTube. Pengaturan disimpan per browser per lokasi (dashboard / geo / live).
// =====================================================================================================================
(function(){
const h=T.h;
const SV=p=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>';
const IC={
  cam:SV('<path d="M3 7.5h11a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H3z"/><path d="M16 11l5-3v9l-5-3"/><circle cx="7" cy="12.5" r="1.6"/>'),
  pin:SV('<path d="M9 4h6l-1 5 3 3v1H7v-1l3-3z"/><path d="M12 13v7"/>'),
  ext:SV('<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>'),
  auto:SV('<path d="M4 12a8 8 0 0 1 13.7-5.6L20 9"/><path d="M20 4v5h-5"/><path d="M20 12a8 8 0 0 1-13.7 5.6L4 15"/><path d="M4 20v-5h5"/>'),
  eye:SV('<path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>'),
  eyeoff:SV('<path d="M3 3l18 18"/><path d="M10.6 5.6A9.8 9.8 0 0 1 12 5.5c6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-3.1 3.9M6.5 7.3C4 9 2.5 12 2.5 12s3.5 6.5 9.5 6.5c1.4 0 2.7-.3 3.8-.8"/><path d="M9.9 9.9a2.8 2.8 0 0 0 4.2 4.2"/>'),
  search:SV('<circle cx="11" cy="11" r="6.5"/><path d="M20.5 20.5l-4.8-4.8"/>')};
const LVC={CRITICAL:'#ff5c78',HIGH:'#f97316',ELEVATED:'#f5b544',NORMAL:'#2fe0a5'};
const LVS={CRITICAL:'CRIT',HIGH:'HIGH',ELEVATED:'ELEV',NORMAL:'NORM'};
const wide=()=>matchMedia('(min-width:900px)').matches;
const esc=s=>String(s==null?'':s);
const flag=cc=>cc&&cc.length===2?cc.toUpperCase():'';
if(T.PREFETCH){(T.PREFETCH.live=T.PREFETCH.live||[]).push(['live/hotspots'],['live/cams'],['livetv'])}

// ---------------------------------------------------------------- data hotspot & katalog bersama (satu salinan per halaman)
const HOT={rank:null,tags:null,spots:{},ts:0,rx:null,subs:new Set()};
T.hot={
  get:()=>HOT,
  load:(force)=>T.api('live/hotspots',null,force?{force:true,bg:true}:{}).then(d=>{
    HOT.rank=d.zones||[];HOT.tags=d.tags||{};Object.assign(HOT.spots,d.spots||{});HOT.tvn=d.tv||HOT.tvn||{};HOT.ts=Date.now();HOT.rx=null;
    HOT.subs.forEach(fn=>{try{fn(HOT)}catch(e){}});return HOT}),
  on:fn=>{HOT.subs.add(fn);return ()=>HOT.subs.delete(fn)},
  zone:id=>(HOT.rank||[]).find(z=>z.id===id),
  // zona yang disebut sebuah judul berita (kata kunci zona dari server; dipakai menandai live feed & SIGNAL)
  zonesOf:title=>{
    if(!HOT.tags)return [];
    if(!HOT.rx)HOT.rx=Object.entries(HOT.tags).map(([id,z])=>[id,new RegExp('(^|[^a-z])('+z.kw.map(k=>k.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).sort((a,b)=>b.length-a.length).join('|')+')(?![a-z])')]);
    const t=String(title||'').toLowerCase();
    return HOT.rx.filter(([,rx])=>rx.test(t)).map(([id])=>id);
  },
  // penanda zona: <span role=link> (boleh berada di dalam <a> baris berita tanpa membuka tautan berita)
  chip:(id,opts={})=>{const z=T.hot.zone(id),tg=(HOT.tags||{})[id];if(!tg)return null;
    const lv=z?z.level:'NORMAL';
    const go=e=>{e.preventDefault();e.stopPropagation();if(opts.onClick)opts.onClick(id);else location.hash='#live/'+id};
    return h('span',{class:'hz-chip lv-'+lv,role:'link',tabindex:'0','data-zone':id,title:'Hotspot '+tg.name+(z?' · '+lv+' '+T.fmt(z.score,0):'')+' — '+(opts.hint||'buka webcam & TV zona ini di menu LIVE'),
      onclick:go,onkeydown:e=>{if(e.key==='Enter')go(e)}},h('i'),opts.short?tg.name.split(/\s*[·&(]\s*/)[0]:tg.name)},
  // slot penanda untuk satu judul berita: terisi sekarang bila data hotspot ada, dan diperbarui tiap data hotspot berganti.
  // Hanya zona yang sedang panas (skor >= 15: ELEVATED / HIGH / CRITICAL) -> bukan hiasan di setiap berita.
  // onClick(zoneId) opsional: menu yang punya dinding webcam sendiri (DASHBOARD, GEO) memindahkan webcam di tempat;
  // tanpa onClick penanda membuka menu LIVE (#live/<zona>).
  // hint (opsional): teks tooltip tujuan klik (mis. GEO GLOBAL RISK: "buka GOD EYES di zona ini")
  slot:(title,onClick,hint)=>{const s=h('span',{class:'hz-slot','data-t':String(title||'').slice(0,300)});if(onClick)s._hzClick=onClick;if(hint)s._hzHint=hint;fillSlot(s);ensureHot();return s},
  // slot untuk zona yang sudah diketahui (mis. gempa USGS di dalam zona): selalu tampil, apa pun levelnya
  zslot:(id,onClick,hint)=>{const s=h('span',{class:'hz-slot','data-z':String(id||'')});if(onClick)s._hzClick=onClick;if(hint)s._hzHint=hint;fillSlot(s);ensureHot();return s},
  // konteks hotspot untuk satu pair SIGNAL: zona asal kejadian mendadak teratas (o.shock.top) bila zona itu sedang panas
  tag:(o,onClick)=>o&&o.shock&&o.shock.top?T.hot.slot(o.shock.top,onClick):null
};
function fillSlot(s){
  if(!HOT.tags)return;
  const ids=s.dataset.z?[s.dataset.z]:T.hot.zonesOf(s.dataset.t).filter(id=>{const z=T.hot.zone(id);return z&&z.score>=15}).slice(0,2);
  s.replaceChildren(...ids.map(id=>T.hot.chip(id,{short:true,onClick:s._hzClick,hint:s._hzHint})).filter(Boolean));
}
let hotP=null;
function ensureHot(){                                            // data hotspot dimuat sekali / disegarkan bila > 2 menit
  if(hotP||(HOT.tags&&Date.now()-HOT.ts<120000))return;
  hotP=T.hot.load(!!HOT.tags).catch(()=>{}).finally(()=>{hotP=null});
}
HOT.subs.add(()=>document.querySelectorAll('.hz-slot').forEach(fillSlot));
T.hotTag=o=>T.hot.tag(o);
const CAT={d:null,p:null};
T.camCatalog=()=>CAT.d?Promise.resolve(CAT.d):(CAT.p||(CAT.p=T.api('live/cams').then(d=>{CAT.d=d;CAT.byId={};(d.spots||[]).forEach(s=>CAT.byId[s.id]=s);return d}).catch(e=>{CAT.p=null;throw e})));
T.camSpot=id=>(CAT.byId&&CAT.byId[id])||HOT.spots[id]||META.get(id)||null;
// Jenis id layar webcam: titik katalog YouTube (mis. "ae-fujairah"), "cc:<sumber>:<id>" CCTV resmi (gambar diam, proxy server),
// "wy:<id>" webcam Windy, "osm:<id>" tautan webcam OpenStreetMap, "q:<tempat>" tempat bebas (pencarian siaran live).
const kindOf=id=>!id?'':/^cc:/.test(id)?'cctv':/^wy:/.test(id)?'windy':/^osm:/.test(id)?'link':/^q:/.test(id)?'q':'yt';
T.camKind=kindOf;
// metadata kamera non-katalog (nama, sumber, atribusi, URL pemutar) disimpan per browser agar layar yang dipulihkan
// sesudah muat ulang langsung punya nama & pemutar (maks. 80 entri, data publik saja)
const META=(()=>{try{return new Map(Object.entries(JSON.parse(localStorage.getItem('tm.cammeta.v1'))||{}))}catch(e){return new Map()}})();
T.camMetaPut=m=>{if(!m||!m.id)return;
  const keep=['id','kind','src','srcname','name','cc','country','region','lat','lon','snap','video','page','every','attrib','player','live'];
  const o={};keep.forEach(k=>{if(m[k]!=null)o[k]=m[k]});META.delete(m.id);META.set(m.id,Object.assign({},o));
  while(META.size>80)META.delete(META.keys().next().value);
  clearTimeout(T._cmT);T._cmT=setTimeout(()=>{try{localStorage.setItem('tm.cammeta.v1',JSON.stringify(Object.fromEntries(META)))}catch(e){}},600)};
T.camMeta=id=>META.get(id)||null;
const RE_WINDY=/^https:\/\/webcams\.windy\.com\/webcams\/(?:public\/)?embed\/player\/\d{6,14}\/(?:live|day|month|year|lifetime)\/?$/;
const RE_PAGE=/^https?:\/\/[^\s/:@]+(?::(?:80|443))?\//;
const cleanPlace=q=>String(q||'').replace(/[^\p{L}\p{N}\s,.'()\-]/gu,' ').replace(/\s+/g,' ').trim().slice(0,60);

// ---------------------------------------------------------------- YouTube: kandidat -> URL embed
function ytSrc(vid){
  const q=new URLSearchParams({autoplay:'1',mute:'1',playsinline:'1',rel:'0',modestbranding:'1',enablejsapi:'1',origin:location.origin});
  return 'https://www.youtube.com/embed/'+encodeURIComponent(vid)+'?'+q.toString();
}
const ytWatch=vid=>'https://www.youtube.com/watch?v='+encodeURIComponent(vid);

// ---------------------------------------------------------------- daftar webcam (HOTSPOT / negara)
const CC={sum:null,p:null,lists:{},busy:{}};          // CCTV resmi: ringkasan sumber & daftar kamera per sumber (bersama)
T.camBrowser=function(opts={}){
  // opts.onPick(spotId), opts.onZone(zoneId) [tampilkan zona di semua layar], opts.active() -> daftar id yang sedang tampil
  const st=Object.assign({tab:'hot',reg:'ALL',q:'',src:'',cq:''},T.ls?T.ls.get('tm.cambrowse.v1',{}):{});
  const save=()=>T.ls&&T.ls.set('tm.cambrowse.v1',{tab:st.tab,reg:st.reg,src:st.src});
  const el=h('div',{class:'cb-wrap'});
  const tabs=h('div',{class:'cb-tabs'});
  const tools=h('div',{class:'cb-tools'});
  const list=h('div',{class:'cb-list'});
  const inp=h('input',{class:'in cb-q',placeholder:'Cari kota / negara / tag (port, strait, finance)…',value:st.q,oninput:e=>{st.q=e.target.value;draw()}});
  el.append(tabs,tools,list);
  // Baris alat (wilayah/sumber + kotak cari) hanya dibangun ulang bila isinya berubah — kotak cari tidak dicabut dari DOM
  // tiap ketikan (fokus & kursor tetap); bila memang dibangun ulang saat sedang mengetik, fokus dikembalikan.
  let toolsKey='';
  function setTools(key,build){
    if(toolsKey===key&&tools.firstChild)return;
    const a=document.activeElement,typing=a===inp||a===ccInp;
    toolsKey=key;tools.replaceChildren(...build());
    if(typing&&tools.contains(a)&&document.activeElement!==a){a.focus({preventScroll:true});try{a.setSelectionRange(a.value.length,a.value.length)}catch(e){}}
  }
  function drawTabs(){
    tabs.replaceChildren(...[['hot','HOTSPOT'],['all','SEMUA NEGARA'],['cc','CCTV RESMI']].map(([k,l])=>h('button',{class:st.tab===k?'on':'',onclick:()=>{st.tab=k;save();draw()}},l)));
  }
  // ---- CCTV resmi (TfL, LTA, Digitraffic, HK TD, NYC DOT, Caltrans, DriveBC, 511, NZTA, Autobahn): per sumber + cari
  function rowCC(c){
    const on=(opts.active?opts.active():[]).includes(c.id);
    return h('div',{class:'cb-row'+(on?' on':''),title:(c.country||'')+' · '+(c.srcname||'')+'\nklik = tampilkan di layar terpilih (dipin)',onclick:()=>{T.camMetaPut(c);opts.onPick&&opts.onPick(c.id)}},
      h('span',{class:'cb-cc'},flag(c.cc)),h('b',null,c.name),h('small',null,c.srcname||''),h('span',{class:'cb-n cc',title:'Gambar resmi, diperbarui ±'+(c.every||60)+' dtk'},'CCTV'));
  }
  const ccInp=h('input',{class:'in cb-q',placeholder:'Cari jalan / kota di sumber ini…',value:st.cq,oninput:e=>{st.cq=e.target.value;drawCCList()}});
  function drawCC(){
    if(!CC.sum){
      setTools('cc-wait',()=>[]);list.replaceChildren(h('div',{class:'msg'},'Memuat daftar CCTV resmi…'));
      (CC.p||(CC.p=T.api('live/cctv').then(d=>{CC.sum=d;return d}).finally(()=>{CC.p=null})))
        .then(()=>{if(el.isConnected&&st.tab==='cc')draw()}).catch(()=>list.replaceChildren(h('div',{class:'msg'},'Daftar CCTV belum tersedia — coba lagi sebentar.')));
      return}
    const ps=CC.sum.providers||[];
    if(!st.src||!ps.some(p=>p.id===st.src))st.src=(ps.find(p=>p.n)||ps[0]||{}).id||'';
    setTools('cc|'+st.src+'|'+ps.map(p=>p.id+':'+p.n).join(','),()=>[h('div',{class:'cb-regs cb-srcs'},...ps.map(p=>h('button',{class:(st.src===p.id?'on':'')+(p.n?'':' dim'),
        title:p.name+' · '+p.country+' · '+T.fmt(p.n,0)+' kamera\n'+p.attrib,onclick:()=>{st.src=p.id;save();draw()}},p.cc+' · '+p.name+(p.n?' · '+T.fmt(p.n,0):'')))),
      h('label',{class:'cb-search'},h('span',{html:IC.search}),ccInp)]);
    drawCCList();
  }
  function drawCCList(){
    const s=st.src,L=CC.lists[s],p=((CC.sum||{}).providers||[]).find(x=>x.id===s)||{};
    if(!L){list.replaceChildren(h('div',{class:'msg'},'Memuat kamera '+(p.name||'')+'…'));
      if(s&&!CC.busy[s]){CC.busy[s]=1;T.rawFetch('live/cctv/list',{src:s,limit:400},{bg:true}).then(d=>{CC.lists[s]=d.cams||[];if(el.isConnected&&st.tab==='cc'&&st.src===s)drawCCList()})
        .catch(()=>{}).finally(()=>{CC.busy[s]=0})}
      return}
    const q=st.cq.trim().toLowerCase();
    const rows=L.filter(c=>!q||(c.name+' '+(c.country||'')).toLowerCase().includes(q));
    list.replaceChildren(h('div',{class:'cb-count'},T.fmt(rows.length,0)+' kamera · '+(p.name||'')+' · '+(p.country||'')+' · gambar resmi diperbarui otomatis'),
      ...rows.slice(0,400).map(rowCC),
      h('div',{class:'cb-note'},'Sumber: '+(p.attrib||'—')+'. Di menu GEO: perbesar globe (layer RISK) untuk melihat semua kamera publik di area yang terlihat.'));
  }
  // ---- cari CCTV resmi dari kotak cari SEMUA NEGARA (nama jalan / kota), ditunda 350 md
  let ccQ='',ccHits=[],ccT=0;
  function ccSearch(q){if(q===ccQ)return;ccQ=q;clearTimeout(ccT);ccHits=[];if(q.length<3)return;
    ccT=setTimeout(()=>T.rawFetch('live/cctv/list',{q,limit:40},{bg:true}).then(d=>{if(ccQ!==q)return;ccHits=d.cams||[];if(el.isConnected&&st.tab==='all')draw()}).catch(()=>{}),350)}
  function rowSpot(s,zid){
    const on=(opts.active?opts.active():[]).includes(s.id);
    return h('div',{class:'cb-row'+(on?' on':''),title:(s.country||'')+(s.tags&&s.tags.length?' · '+s.tags.join(', '):'')+'\nklik = tampilkan di layar terpilih (dipin)',onclick:()=>opts.onPick&&opts.onPick(s.id,zid)},
      h('span',{class:'cb-cc'},flag(s.cc)),h('b',null,s.name),h('small',null,s.country||''),
      s.n!=null?h('span',{class:'cb-n'+(s.n?' ok':''),title:s.n?s.n+' siaran ditemukan pada pengecekan terakhir':'belum ada siaran ditemukan pada pengecekan terakhir'},s.n?'● '+s.n:'—'):null);
  }
  function draw(){
    drawTabs();
    const q=st.q.trim().toLowerCase();
    if(st.tab==='hot'){
      setTools('hot',()=>[h('div',{class:'cb-note'},'Zona diurutkan dari skor HOTSPOT pasar (berita, kejadian mendadak, choke point). Klik nama zona = semua layar ke zona itu.')]);
      const rank=HOT.rank||[];
      if(!rank.length){list.replaceChildren(h('div',{class:'msg'},'Memuat hotspot…'));return}
      list.replaceChildren(...rank.filter(z=>!q||z.name.toLowerCase().includes(q)).map(z=>{
        const cams=(z.cams||[]).map(id=>T.camSpot(id)||{id,name:id,cc:id.slice(0,2)});
        return h('div',{class:'cb-zone'},
          h('div',{class:'cb-zh',title:'Tampilkan webcam zona ini di semua layar (AUTO dimatikan)',onclick:()=>opts.onZone&&opts.onZone(z.id)},
            h('i',{class:'cb-lv',style:{background:LVC[z.level]}}),h('b',null,z.name),z.trending?h('span',{class:'cb-tr',title:'sebutan berita melonjak 2 jam terakhir'},'▲ TREN'):null,
            h('span',{class:'cb-sc',style:{color:LVC[z.level]}},LVS[z.level]+' '+T.fmt(z.score,0))),
          h('div',{class:'cb-zc'},...cams.map(s=>h('button',{class:'cb-chip'+((opts.active?opts.active():[]).includes(s.id)?' on':''),title:(s.country||'')+' · klik = layar terpilih',onclick:()=>opts.onPick&&opts.onPick(s.id,z.id)},flag(s.cc)+' '+s.name))));
      }));
      return;
    }
    if(st.tab==='cc'){drawCC();return}
    const regs=[['ALL','Semua']].concat(((CAT.d||{}).regions||[]).map(r=>[r.id,r.name]));
    setTools('all|'+st.reg+'|'+regs.map(r=>r[0]).join(','),()=>[h('div',{class:'cb-regs'},...regs.map(([k,l])=>h('button',{class:st.reg===k?'on':'',onclick:()=>{st.reg=k;save();draw()}},l))),
      h('label',{class:'cb-search'},h('span',{html:IC.search}),inp)]);
    if(!CAT.d){list.replaceChildren(h('div',{class:'msg'},'Memuat katalog webcam…'));T.camCatalog().then(draw).catch(e=>list.replaceChildren(h('div',{class:'msg err'},e.message)));return}
    const spots=CAT.d.spots.filter(s=>(st.reg==='ALL'||s.region===st.reg)&&(!q||(s.name+' '+s.country+' '+s.cc+' '+(s.tags||[]).join(' ')).toLowerCase().includes(q)));
    const by={};spots.forEach(s=>(by[s.country]=by[s.country]||[]).push(s));
    const names=Object.keys(by).sort();
    const rows=[h('div',{class:'cb-count'},spots.length+' titik webcam · '+names.length+' negara'+(CAT.d.windy?' · + Windy':''))];
    // tempat bebas: kota / kawasan / landmark mana pun (di luar katalog) -> pencarian siaran webcam LIVE
    const qq=cleanPlace(st.q);
    if(qq.length>=3)rows.unshift(h('div',{class:'cb-row cb-find',title:'Cari siaran webcam LIVE di tempat ini (kota, kawasan, landmark mana pun di dunia) · klik = layar terpilih (dipin)',
      onclick:()=>opts.onPick&&opts.onPick('q:'+qq)},h('span',{class:'cb-cc',html:IC.search}),h('b',null,'Cari live cam “'+qq+'”'),h('small',null,'di mana saja · siaran live')));
    ccSearch(qq.toLowerCase());
    names.forEach(n=>{rows.push(h('div',{class:'cb-ch'},n));by[n].forEach(s=>rows.push(rowSpot(s)))});
    if(ccHits.length){rows.push(h('div',{class:'cb-ch'},'CCTV RESMI · '+ccHits.length+' cocok'));ccHits.forEach(c=>rows.push(rowCC(c)))}
    list.replaceChildren(...rows);
  }
  el._draw=draw;
  const off=T.hot.on(()=>{if(st.tab==='hot'&&el.isConnected)draw()});T.timers.push(off);
  draw();
  return el;
};

// ---------------------------------------------------------------- panel dinding webcam
T.liveCam=function(opts={}){
  const g=T.gen;
  const mem=opts.mem||'dash';
  const LS='tm.livecam.'+mem+'.v1';
  const st=Object.assign({n:opts.n||(wide()?4:1),auto:true,tiles:[],pins:[],focus:0,hidden:false},(T.ls&&T.ls.get(LS,null))||{});
  if(![1,2,4].includes(st.n))st.n=opts.n||(wide()?4:1);
  const save=()=>T.ls&&T.ls.set(LS,st);
  const P=T.panel('Live Cam',{np:1});
  P.el.classList.add('ltv','lcam');
  const head=P.head;
  // judul "Live Cam · Hotspot": akhiran (· Hotspot) disembunyikan dulu bila header sempit (CSS), judul inti tidak terpotong
  const [ttl0,...ttlx]=String(opts.title||'Live Cam').split(' · ');
  head.firstChild.textContent='';head.firstChild.append(h('span',{class:'ltv-ic lcam-ic',html:IC.cam}),
    h('span',{class:'ltv-ttl',title:opts.title||'Live Cam'},ttl0,ttlx.length?h('span',{class:'ltv-ttlx'},' · '+ttlx.join(' · ')):null));
  let tiles=[],cap=Math.max(1,Math.min(4,opts.cap||4)),since={},msg='',dead=new Set();
  let paused=!!opts.paused;                        // dijeda dari luar (mode TV di dashboard): tidak ada pemutar & AUTO
  const grid=h('div',{class:'ltv-grid lcam-grid'});
  const note=h('div',{class:'ltv-note'});
  const browser=T.camBrowser({onPick:(id,zid)=>{pick(id,zid);closeList()},onZone:zid=>{focusZone(zid);closeList()},active:()=>tiles.map(t=>t.id)});
  const list=h('div',{class:'ltv-list lcam-list'},browser);
  const body=h('div',{class:'ltv-body lcam-body'},h('div',{class:'ltv-main'},grid,note),list);
  P.body.append(body);
  // ---- header: zona teratas, AUTO, 1/2/4, daftar kamera, sembunyikan
  const topTag=h('span',{class:'lcam-top'});
  const autoBtn=h('button',{class:'lcam-auto',onclick:()=>{st.auto=!st.auto;if(st.auto){st.pins=[]}save();drawHead();if(st.auto)autoPlan(true);markPins()}});
  const layout=h('div',{class:'ltv-seg'},...[1,2,4].map(n=>h('button',{'data-n':n,title:n+' layar',onclick:()=>{if(st.n===n)return;st.n=n;save();build();if(st.auto)autoPlan(true)}},n+'')));
  const chBtn=h('button',{class:'ltv-chbtn lcam-chbtn',title:'Pilih webcam: hotspot atau semua negara',onclick:e=>{e.stopPropagation();P.el.classList.toggle('lst');chBtn.classList.toggle('on',P.el.classList.contains('lst'));if(P.el.classList.contains('lst'))browser._draw()}},'KAMERA ▾');
  const closeList=()=>{P.el.classList.remove('lst');chBtn.classList.remove('on')};
  const hideBtn=h('button',{class:'ltv-hide',onclick:()=>{st.hidden=!st.hidden;save();if(st.hidden){destroyAll();P.el.classList.add('min')}else{P.el.classList.remove('min');build();if(st.auto)autoPlan(true)}drawHead();
    if(P.el._fit)requestAnimationFrame(()=>P.el._fit&&P.el._fit())}});
  head.append(topTag,autoBtn,layout,chBtn,hideBtn);
  P.el.append(h('div',{class:'ltv-off'},h('span',{html:IC.cam}),'Live cam disembunyikan (hemat kuota) — klik TAMPILKAN di kanan atas.'));
  function nShown(){return Math.min(st.n,cap)}
  function drawHead(){
    autoBtn.replaceChildren(h('span',{html:IC.auto}),h('span',null,'AUTO'),h('span',{class:'lcam-st'},st.auto?'ON':'OFF'));
    autoBtn.className='lcam-auto'+(st.auto?' on':'');
    autoBtn.title=st.auto?'AUTO: webcam otomatis pindah ke zona HOTSPOT terpanas (berita yang berpotensi mengguncang pasar). Klik untuk mematikan & memilih sendiri.':'AUTO mati: webcam tetap pilihan Anda. Klik untuk menyalakan lagi (pin dilepas).';
    [...layout.children].forEach(b=>{b.classList.toggle('on',+b.dataset.n===nShown());b.disabled=+b.dataset.n>cap});
    hideBtn.replaceChildren(h('span',{class:'ltv-ic2',html:st.hidden?IC.eye:IC.eyeoff}),h('span',{class:'ltv-tx'},st.hidden?'Tampilkan':'Sembunyikan'));
    hideBtn.title=st.hidden?'Putar lagi webcam':'Hentikan & sembunyikan webcam (hemat kuota)';
    const z=(HOT.rank||[])[0];
    topTag.replaceChildren();
    if(z&&z.score>=15){topTag.append(h('i',{style:{background:LVC[z.level]}}),z.name.split(' · ')[0]+' '+T.fmt(z.score,0));topTag.title='Hotspot teratas: '+z.name+' · '+z.level+' · skor '+T.fmt(z.score,0)+(z.drivers&&z.drivers[0]?'\n'+z.drivers[0].title:'');topTag.style.display=''}
    else topTag.style.display='none';
    note.textContent=msg;note.style.display=msg?'':'none';
  }
  if(st.hidden)P.el.classList.add('min');

  // ---------------------------------------------------------------- layar
  function destroyAll(){tiles.forEach(kill);tiles=[];grid.replaceChildren()}
  function kill(t){try{t.player&&t.player.destroy&&t.player.destroy()}catch(e){}t.player=null;clearTimeout(t.to);clearInterval(t.iv);t.iv=0;
    if(t.img){t.img.onload=t.img.onerror=null;t.img=null}}
  function build(){
    destroyAll();
    if(st.hidden||paused)return;
    const n=nShown();
    if(st.focus>=n)st.focus=0;
    while(st.tiles.length<n)st.tiles.push(null);
    // isi layar kosong dengan default (webcam zona teratas / titik strategis) sambil menunggu AUTO
    grid.className='ltv-grid lcam-grid n'+n;
    tiles=st.tiles.slice(0,n).map((id,i)=>mkTile(id,i));
    save();drawHead();markPins();
    if(P.el._fit)requestAnimationFrame(()=>P.el._fit&&P.el._fit());
  }
  function mkTile(id,i){
    const t={i,id,c:[],ci:0,player:null,el:null,box:null};
    const pinB=h('button',{class:'ltv-spk lcam-pin',html:IC.pin,onclick:e=>{e.stopPropagation();togglePin(t)}});
    const ext=h('a',{class:'ltv-yt',target:'_blank',rel:'noopener',html:IC.ext,title:'Buka di YouTube',onclick:e=>e.stopPropagation()});
    const zt=h('span',{class:'lcam-zone'});
    const nm=h('b',null,'—');
    const bar=h('div',{class:'ltv-bar',onclick:()=>{st.focus=i;save();markFocus()}},h('span',{class:'ltv-n'},String(i+1)),nm,zt,h('span',{class:'ltv-badge'}),h('span',{class:'sp'}),pinB,ext);
    const box=h('div',{class:'ltv-tv'});
    t.el=h('div',{class:'ltv-tile lcam-tile','data-i':i,'data-spot':id||''},bar,box);
    Object.assign(t,{box,nm,zt,ext,pinB,badge:bar.querySelector('.ltv-badge')});
    grid.append(t.el);
    setSpot(t,id);
    return t;
  }
  function label(t){
    const s=t.id?T.camSpot(t.id):null,kd=kindOf(t.id);
    const nm=s?s.name:kd==='q'?t.id.slice(2):(t.id||'—');
    t.nm.textContent=(s&&flag(s.cc)?flag(s.cc)+' · ':'')+nm;
    t.nm.title=s?(s.name+(s.country?' · '+s.country:'')+(s.srcname?' · '+s.srcname:'')):kd==='q'?'Tempat: '+nm+' (pencarian siaran live)':'';
    t.el.dataset.spot=t.id||'';
    const why=t.why;
    t.zt.replaceChildren();
    if(why&&why.zone){t.zt.append(h('i',{style:{background:LVC[why.level]}}),h('span',{class:'zn'},why.name.split(' · ')[0]),h('b',null,T.fmt(why.score,0)));t.zt.title='Zona hotspot: '+why.name+' · '+why.level+' · skor '+T.fmt(why.score,0)+(opts.onZone?' · klik = fokus peta':'');
      t.zt.onclick=e=>{e.stopPropagation();opts.onZone&&opts.onZone(T.hot.zone(why.zone)||why)};t.zt.style.display=''}
    else t.zt.style.display='none';
  }
  function setSpot(t,id,why){
    const same=t.id===id;                            // zona hotspot hanya terbawa bila kameranya sama (coba ulang)
    kill(t);t.id=id;t.c=[];t.ci=0;t.why=why||(same?t.why:null)||null;t.windy=null;
    since[t.i]=Date.now();
    label(t);
    if(!id){fallback(t,'Pilih webcam dari daftar KAMERA.',null);return}
    t.box.replaceChildren(h('div',{class:'ltv-fb'},h('span',{html:IC.cam}),h('small',null,'Mencari siaran live…')));
    t.badge.textContent='';t.badge.className='ltv-badge';
    const kd=kindOf(id);
    if(kd==='cctv'){                                   // CCTV resmi: metadata dari server (atau simpanan browser) -> gambar
      const m0=T.camMeta(id);
      T.api('live/cctv/one',{id}).then(m=>{if(g!==T.gen||t.id!==id||!t.el.isConnected)return;T.camMetaPut(m);label(t);loadCC(t,m)})
        .catch(()=>{if(g!==T.gen||t.id!==id)return;if(m0)loadCC(t,m0);else fallback(t,'Daftar kamera sumber ini sedang dimuat — dicoba lagi otomatis.',null);
          if(!m0)t.to=setTimeout(()=>{if(g===T.gen&&t.id===id)setSpot(t,id)},20000)});
      return}
    if(kd==='windy'){const m=T.camMeta(id);if(m&&RE_WINDY.test(m.player||''))loadWindy(t,m);else fallback(t,'Webcam Windy ini tidak lagi tersedia — pilih lagi dari globe.',null);return}
    if(kd==='link'){const m=T.camMeta(id);fallback(t,'Webcam ini hanya bisa dibuka di halaman pemiliknya.',null,m&&m.page);return}
    (kd==='q'?T.api('live/cam/find',{q:id.slice(2)}):T.api('live/cam',{id})).then(d=>{
      if(g!==T.gen||t.id!==id||!t.el.isConnected)return;
      t.c=d.cands||[];t.windy=(d.windy||[])[0]||null;t.search=d.search_url;
      if(d.id&&!CAT.byId)HOT.spots[d.id]=HOT.spots[d.id]||d;
      label(t);load(t);
    }).catch(()=>{if(g!==T.gen||t.id!==id)return;fallback(t,'Siaran webcam belum bisa dimuat — dicoba lagi otomatis.',null)});
  }
  function fallback(t,why,search,page){
    kill(t);
    const s=t.id?T.camSpot(t.id):null;
    page=page&&RE_PAGE.test(page)?page:null;
    t.box.replaceChildren(h('div',{class:'ltv-fb'},h('span',{html:IC.cam}),h('b',null,s?s.name:kindOf(t.id)==='q'?t.id.slice(2):'Webcam'),h('small',null,why),
      search?h('a',{class:'btn on',href:search,target:'_blank',rel:'noopener'},'Cari siaran di YouTube ↗'):null,
      page?h('a',{class:'btn on',href:page,target:'_blank',rel:'noopener noreferrer'},'Buka halaman resmi ↗'):null));
    t.badge.textContent='';t.ext.removeAttribute('href');
  }
  // CCTV resmi: gambar diam terbaru lewat proxy server (/api/camsnap: hanya host resmi sumber), diperbarui otomatis
  function loadCC(t,m){
    kill(t);
    const img=h('img',{class:'cc-img',alt:m.name||'CCTV',decoding:'async',draggable:'false'});
    const ts=h('span',{class:'cc-ts'},'memuat gambar…');
    const wrap=h('div',{class:'cc-wrap'},img,h('div',{class:'cc-cap'},h('span',{class:'cc-src',title:m.attrib||''},(m.srcname||'CCTV')+(m.attrib?' · '+m.attrib:'')),ts));
    t.box.replaceChildren(wrap);t.img=img;
    const every=Math.max(10,Math.min(300,m.every||60));
    t.badge.textContent='● CCTV';t.badge.className='ltv-badge cc';t.badge.title='Gambar diam kamera resmi, diperbarui otomatis ±'+every+' dtk';
    if(m.page&&RE_PAGE.test(m.page)){t.ext.href=m.page;t.ext.title='Buka halaman resmi sumber kamera'}else t.ext.removeAttribute('href');
    let fails=0,ok=false;
    const next=()=>{if(t.img!==img||!img.isConnected)return;img.src='/api/camsnap?id='+encodeURIComponent(m.id)+'&t='+Math.floor(Date.now()/5000)};
    img.onload=()=>{fails=0;ok=true;wrap.classList.add('ok');ts.textContent='diperbarui '+new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})};
    img.onerror=()=>{if(t.img!==img)return;fails++;
      if(!ok&&fails>=3){fallback(t,'Gambar kamera ini belum tersedia — coba kamera lain atau buka halaman resminya.',null,m.page);return}
      ts.textContent='gambar gagal dimuat — dicoba lagi';if(!ok)t.to=setTimeout(next,4000)};
    next();
    t.iv=setInterval(()=>{if(!document.hidden)next()},every*1000);
  }
  function loadWindy(t,m){
    kill(t);
    t.box.replaceChildren(h('iframe',{src:m.player,title:'Windy webcam',allow:'autoplay; fullscreen',referrerpolicy:'strict-origin-when-cross-origin',frameborder:'0'}));
    t.badge.textContent=m.live?'● LIVE':'WINDY';t.badge.className='ltv-badge '+(m.live?'live':'vod');t.ext.href='https://www.windy.com/webcams/'+String(m.id).replace(/^wy:/,'');
  }
  function load(t){
    kill(t);
    const c=t.c[t.ci];
    if(!c){
      if(t.windy&&t.windy.player){                         // tidak ada siaran YouTube yang bisa diputar: webcam Windy
        t.box.replaceChildren(h('iframe',{src:t.windy.player,title:'Windy webcam',allow:'autoplay; fullscreen',referrerpolicy:'strict-origin-when-cross-origin',frameborder:'0'}));
        t.badge.textContent=t.windy.live?'● LIVE':'WINDY';t.badge.className='ltv-badge '+(t.windy.live?'live':'vod');t.ext.href='https://www.windy.com/webcams/'+t.windy.id;return}
      dead.add(t.id);
      fallback(t,t.c.length?'Siaran di tempat ini tidak mengizinkan diputar di luar YouTube.':'Belum ada siaran webcam live yang ditemukan di tempat ini saat ini.',t.search);
      if(st.auto&&!isPinned(t.id))setTimeout(()=>{if(g===T.gen)autoPlan(true)},1500);    // AUTO: ganti dengan webcam lain
      return;
    }
    t.badge.textContent='● LIVE';t.badge.className='ltv-badge live';t.badge.title=c.title||'';
    t.ext.href=ytWatch(c.vid);
    const ifr=h('iframe',{src:ytSrc(c.vid),title:(c.title||'Live webcam'),allow:'autoplay; encrypted-media; picture-in-picture; fullscreen',allowfullscreen:true,
      referrerpolicy:'strict-origin-when-cross-origin',frameborder:'0'});
    t.box.replaceChildren(ifr);t.ifr=ifr;
    if(!T.ytApi)return;
    T.ytApi().then(YT=>{
      if(g!==T.gen||!ifr.isConnected)return;
      t.player=new YT.Player(ifr,{events:{
        onReady:()=>{try{t.player.mute();if(document.hidden)t.player.pauseVideo()}catch(e){}},
        onError:()=>{if(t.ifr!==ifr)return;t.ci++;load(t)},                // 101/150 embed ditolak, 100 hilang -> kandidat berikutnya
        onStateChange:e=>{if(e&&e.data===0&&t.ifr===ifr){t.ci++;load(t)}}    // siaran berakhir -> kandidat berikutnya
      }});
    }).catch(()=>{});
  }
  const isPinned=id=>!!id&&st.pins.includes(id);
  function markPins(){tiles.forEach(t=>{const p=isPinned(t.id);t.pinB.classList.toggle('on',p);
    t.pinB.title=p?'Dipin (tidak diganti AUTO) · klik untuk melepas':'Pin webcam ini (tidak diganti AUTO)'})}
  function markFocus(){tiles.forEach(t=>t.el.classList.toggle('focus',t.i===st.focus))}
  function togglePin(t){
    if(!t.id)return;
    if(isPinned(t.id))st.pins=st.pins.filter(x=>x!==t.id);else st.pins=st.pins.concat(t.id).slice(-4);
    save();markPins();
  }
  function pick(id,zid){
    const n=nShown(),i=Math.min(st.focus,n-1);
    const j=st.tiles.indexOf(id);
    if(j>=0&&j<n&&j!==i){st.tiles[j]=st.tiles[i];if(tiles[j])setSpot(tiles[j],st.tiles[j],tiles[i]&&tiles[i].why)}
    st.tiles[i]=id;
    if(!st.pins.includes(id))st.pins=st.pins.concat(id).slice(-4);
    save();
    const z=zid?T.hot.zone(zid):(HOT.rank||[]).find(x=>(x.cams||[]).includes(id))||null;   // dipilih dari daftar negara: zona kamera itu sendiri (bila ada)
    if(tiles[i])setSpot(tiles[i],id,z?{zone:z.id,name:z.name,level:z.level,score:z.score}:null);
    st.focus=(i+1)%n;markFocus();markPins();
  }
  function focusZone(zid){
    const z=T.hot.zone(zid);if(!z)return;
    const n=nShown();
    const cams=(z.cams||[]).filter(c=>!dead.has(c)).concat((z.cams||[]).filter(c=>dead.has(c)));
    st.auto=false;st.pins=[];
    for(let i=0;i<n&&i<cams.length;i++){st.tiles[i]=cams[i]}
    save();drawHead();
    const why={zone:z.id,name:z.name,level:z.level,score:z.score};
    tiles.forEach((t,i)=>{if(st.tiles[i]!==t.id)setSpot(t,st.tiles[i],why);else{t.why=why;label(t)}});
    markPins();
    if(opts.onZone)opts.onZone(z);
  }
  // ---------------------------------------------------------------- AUTO: rencana dari server (histeresis di server)
  let planBusy=false,lastPlan=0;
  function autoPlan(force){
    if(!st.auto||st.hidden||paused||planBusy||g!==T.gen)return;
    if(!force&&Date.now()-lastPlan<20000)return;
    planBusy=true;lastPlan=Date.now();
    const n=nShown();
    const cur=st.tiles.slice(0,n).map(x=>x||'');
    T.rawFetch('live/auto',{cur:cur.join(','),pin:st.pins.join(','),n}).then(p=>{
      planBusy=false;
      if(g!==T.gen||!st.auto)return;
      (p.tiles||[]).forEach((id,i)=>{
        if(i>=tiles.length)return;
        const why=(p.why||{})[id]||null;
        if(!id)return;
        if(dead.has(id)&&!isPinned(id)&&tiles[i].id===id)return;
        st.tiles[i]=id;
        if(tiles[i].id!==id)setSpot(tiles[i],id,why);
        else{tiles[i].why=why;label(tiles[i])}
      });
      save();msg='';drawHead();
    }).catch(e=>{planBusy=false;if(g!==T.gen)return;msg='AUTO belum bisa memuat hotspot: '+String(e.message||e).replace(/^[A-Za-z_.]*(?:Error|Exception):\s*/,'');drawHead()});
  }
  // berita CRIT baru (stream realtime) -> rencana AUTO diperiksa segera
  if(T.stream)T.timers.push(T.stream.on('news',f=>{if(f&&(f.prio==='CRIT'||f.flash)&&st.auto)setTimeout(()=>{T.hot.load(true).catch(()=>{});autoPlan(true)},4000)}));
  const offHot=T.hot.on(()=>{drawHead();tiles.forEach(t=>{if(t.why&&t.why.zone){const z=T.hot.zone(t.why.zone);if(z){t.why=Object.assign({},t.why,{level:z.level,score:z.score});label(t)}}})});
  // tab disembunyikan -> jeda pemutar (hemat kuota); kembali -> lanjut
  const onVis=()=>tiles.forEach(t=>{try{t.player&&(document.hidden?t.player.pauseVideo():t.player.playVideo())}catch(e){}});
  document.addEventListener('visibilitychange',onVis);
  T.timers.push(()=>{offHot();document.removeEventListener('visibilitychange',onVis);destroyAll()});
  // ---------------------------------------------------------------- mulai
  drawHead();
  const first=()=>{
    if(!st.tiles.some(Boolean)){                      // pertama kali: zona teratas / titik strategis dari server
      const rank=HOT.rank||[];
      const top=rank.filter(z=>z.score>=15).flatMap(z=>z.cams||[]).filter((c,i,a)=>a.indexOf(c)===i);
      st.tiles=top.slice(0,4).concat(['ae-fujairah','il-jerusalem','tw-taipei','ua-kyiv'].filter(c=>!top.includes(c))).slice(0,4);
    }
    build();
    if(st.auto)autoPlan(true);
  };
  (HOT.rank?Promise.resolve():T.hot.load().catch(()=>{})).then(()=>{if(g!==T.gen)return;T.camCatalog().catch(()=>{});first()});
  T.every(60000,()=>{if(document.hidden)return;T.hot.load(true).catch(()=>{}).then(()=>autoPlan(false))});
  // ---- kendali dari luar (dashboard / geo / LIVE)
  P.el._camN=()=>st.hidden||paused?0:nShown();
  // susunan kolom x baris dari luar; tw/th (px, opsional) = ukuran tetap tiap layar (strip GEO: 16:9, rata tengah)
  P.el._camApply=(c,r,tw,th)=>{
    if(c==null){['grid-template-columns','grid-template-rows','justify-content'].forEach(k=>grid.style.removeProperty(k));return}
    grid.style.gridTemplateColumns=tw?'repeat('+c+','+Math.floor(tw)+'px)':'repeat('+c+',minmax(0,1fr))';
    grid.style.gridTemplateRows=th?'repeat('+r+','+Math.floor(th)+'px)':'repeat('+r+',minmax(0,1fr))';
    if(tw)grid.style.justifyContent='center';else grid.style.removeProperty('justify-content');
  };
  P.el._camPause=on=>{on=!!on;if(on===paused)return;paused=on;if(on){destroyAll();closeList()}else{build();if(st.auto)autoPlan(true)}};
  P.el._camCap=m=>{m=Math.max(1,Math.min(4,m||4));if(m===cap)return;cap=m;build();if(st.auto)autoPlan(true)};
  P.el._camZone=zid=>focusZone(zid);
  P.el._camPick=(id,zid)=>{if(st.hidden)hideBtn.click();pick(id,zid)};     // dari luar (globe GEO, katalog): webcam disembunyikan -> tampilkan
  P.el._camState=()=>({n:st.n,shown:nShown(),auto:st.auto,tiles:tiles.map(t=>t.id),pins:st.pins.slice(),hidden:st.hidden});
  return P.el;
};

// ---------------------------------------------------------------- MENU LIVE: dinding webcam + dinding TV + indeks hotspot + katalog
T.Views.live=function(root){
  const g=T.gen;
  const sel=(location.hash.split('/')[1]||'').trim();
  const LS='tm.liveview.v1';
  const S=Object.assign({zone:null,cat:'cam'},T.ls?T.ls.get(LS,{}):{});
  const save=()=>T.ls&&T.ls.set(LS,S);
  if(sel)S.zone=sel;
  const cam=T.liveCam({mem:'live',title:'Live Cam · Hotspot',onZone:z=>{if(z&&z.id){S.zone=z.id;save();drawDetail()}}});
  cam.classList.add('lv-cam');
  const tv=T.liveTV?T.liveTV():null;
  if(tv)tv.classList.add('lv-tv');
  const Pi=T.panel('Market Hotspot Index',{np:1}),Pd=T.panel('Zona',{np:1}),Pc=T.panel('Katalog Live',{np:1});
  Pi.el.classList.add('lv-idx');Pd.el.classList.add('lv-det');Pc.el.classList.add('lv-cat');
  const top=h('div',{class:'live-top'},cam,tv);
  const bot=h('div',{class:'live-bot'},Pi.el,Pd.el,Pc.el);
  const fs=h('div',{class:'livefs vfill'},top,bot);
  root.append(fs);
  T.fit(true,'v-live');
  // ---- dua dinding memenuhi LEBAR layar (tanpa margin kosong di kiri-kanan): tinggi baris atas dipilih (50-68% tinggi
  // menu, panel bawah min. ~190 px) sehingga susunan terbaik tiap dinding (kolom x baris) pas 16:9; sisa lebar kecil
  // dibagi ke dinding (video terpotong <= 8%). Semua kombinasi susunan dicoba (T.wallFit, skor = luas x (1-potongan)^2).
  let lastKey='';
  const fitWalls=()=>{
    if(!top.isConnected)return;
    const all=[cam,tv].filter(Boolean);
    if(!T.fitOn()){top.style.removeProperty('flex');all.forEach(p=>{p.style.removeProperty('width');const ap=p._camApply||p._ltvApply;ap&&ap(null)});return}
    // Layar POTRET: dua dinding bertumpuk selebar layar (CAM di atas, TV di bawah), panel indeks/zona/katalog di bawahnya.
    if(matchMedia(T.PORTRAIT_MQ||'(orientation:portrait) and (min-width:700px) and (min-height:900px)').matches&&T.wallBox){
      lastKey='';top.style.flex='1.55 1 0';all.forEach(p=>p.style.removeProperty('width'));
      requestAnimationFrame(()=>all.forEach(T.wallBox));return;
    }
    const tot=fs.clientHeight,W=top.clientWidth;if(!tot||!W)return;
    const gap=parseFloat(getComputedStyle(fs).rowGap)||8,gx=parseFloat(getComputedStyle(top).columnGap)||8;
    const ws=all.filter(p=>p.style.display!=='none');
    const hMin=tot*.5,hMax=Math.max(hMin,Math.min(tot*.68,tot-gap-190));
    let H=hMax,bs=-1;
    for(let i=0;i<=16;i++){const hc=hMin+(hMax-hMin)*i/16;const b=T.wallFit(ws,hc,W,{fill:true,dry:true,gap0:gx});
      if(b&&b.score>bs*1.002){bs=b.score;H=hc}}
    H=Math.floor(H);
    const key=H+'|'+W;
    if(key!==lastKey){lastKey=key;top.style.flex='0 0 '+H+'px'}
    T.wallFit(ws,H,W,{fill:true,gap0:gx});
  };
  [cam,tv].forEach(p=>{if(p)p._fit=fitWalls});
  if(tv)tv._fitTV=fitWalls;
  try{const ro=new ResizeObserver(fitWalls);ro.observe(fs);T.timers.push(()=>ro.disconnect())}catch(e){}
  requestAnimationFrame(fitWalls);
  // ---- indeks hotspot
  const PART=[['shock','KEJADIAN',45],['news','BERITA',30],['trend','TREN',10],['choke','CHOKE',10],['country','NEGARA',5]];
  function drawIndex(){
    const rank=HOT.rank||[];
    if(!rank.length){Pi.body.replaceChildren(h('div',{class:'msg'},'Memuat hotspot…'));return}
    if(!S.zone||!rank.some(z=>z.id===S.zone))S.zone=rank[0].id;
    Pi.head.firstChild.textContent='Market Hotspot Index · '+(rank.filter(z=>z.score>=15).length)+' zona panas';
    Pi.body.replaceChildren(h('div',{class:'hx-list'},...rank.map((z,i)=>h('div',{class:'hx-row'+(z.id===S.zone?' on':''),onclick:()=>{S.zone=z.id;save();drawIndex();drawDetail()},
      title:z.name+' · skor '+T.fmt(z.score,1)+' · '+PART.map(([k,l])=>l+' '+T.fmt(z.parts[k],1)).join(' · ')},
      h('span',{class:'hx-rk'},String(i+1)),h('b',null,z.name),h('span',{class:z.trending?'cb-tr':'hx-nt',title:z.trending?'sebutan berita melonjak 2 jam terakhir':''},z.trending?'▲':''),
      h('span',{class:'hx-bar'},h('i',{style:{width:Math.min(100,z.score)+'%',background:LVC[z.level]}})),
      h('span',{class:'hx-sc',style:{color:LVC[z.level]}},T.fmt(z.score,0)),h('span',{class:'hx-lv lv-'+z.level},LVS[z.level])))));
  }
  function drawDetail(){
    const z=T.hot.zone(S.zone)||(HOT.rank||[])[0];
    if(!z){Pd.body.replaceChildren(h('div',{class:'msg'},'Memuat…'));return}
    Pd.head.firstChild.textContent='Zona · '+z.name;
    const asset=a=>h('button',{class:'hd-asset',title:'Buka '+a,onclick:()=>T.openAsset&&T.openAsset(a)},a);
    const imp=(z.impact||[]).map(([a,v])=>h('button',{class:'hd-imp '+(v>0?'up':'dn'),title:'Arah dampak dari kejadian mendadak di zona ini (bobot × arah)',onclick:()=>T.openAsset&&T.openAsset(a)},(v>0?'▲ ':'▼ ')+a));
    Pd.body.replaceChildren(h('div',{class:'hd'},
      h('div',{class:'hd-top'},h('div',{class:'hd-score',style:{color:LVC[z.level]}},T.fmt(z.score,0)),
        h('div',{class:'hd-lv'},h('b',{style:{color:LVC[z.level]}},z.level),h('small',null,z.n2h+' berita 2 jam · '+z.n24+' berita 24 jam'+(z.trending?' · ▲ TREN':''))),
        h('div',{class:'hd-act'},
          h('button',{class:'btn on',title:'Tampilkan webcam zona ini di dinding Live Cam (AUTO dimatikan)',onclick:()=>cam._camZone&&cam._camZone(z.id)},'▶ WEBCAM ZONA'),
          h('button',{class:'btn',title:'AUTO kembali mengikuti zona terpanas',onclick:()=>{const b=cam.querySelector('.lcam-auto');if(b&&!b.classList.contains('on'))b.click()}},'AUTO'))),
      h('div',{class:'hd-parts'},...PART.map(([k,l,mx])=>h('div',{class:'hd-p',title:l+' '+T.fmt(z.parts[k],1)+' dari maks. '+mx},h('small',null,l),h('span',{class:'hx-bar'},h('i',{style:{width:Math.min(100,z.parts[k]/mx*100)+'%'}})),h('b',null,T.fmt(z.parts[k],0))))),
      imp.length?h('div',{class:'hd-sec'},h('small',null,'DAMPAK KEJADIAN'),...imp):null,
      h('div',{class:'hd-sec'},h('small',null,'ASET DIPANTAU'),...(z.assets||[]).map(asset)),
      h('div',{class:'hd-sec'},h('small',null,'TV ZONA · klik = putar di Live News TV'),...(z.tv||[]).map(id=>{const c=(HOT.tvn||{})[id]||{};
        return h('button',{class:'hd-tv',title:'Putar '+(c.name||id)+' di layar Live News TV yang terpilih',onclick:()=>tv&&tv._ltvPlay&&tv._ltvPlay(id,c.name)},(c.cc?c.cc+' · ':'')+(c.name||id))})),
      h('div',{class:'hd-news'},...(z.shocks||[]).map(s=>h('div',{class:'feed hd-n'},h('div',{class:'m'},T.badge(s.sev==='CRIT'?'CRITICAL':'HIGH'),h('span',null,s.type),h('span',{class:'acc'},T.ago(s.ts))),h('div',{class:'tt'},s.title))),
        ...(z.drivers||[]).map(d=>h('a',{class:'feed hd-n',href:d.link||null,target:'_blank',rel:'noopener'},h('div',{class:'m'},d.prio?T.badge(d.prio):null,h('span',null,d.source||''),h('span',{class:'acc'},T.ago(d.ts))),h('div',{class:'tt'},d.title))),
        !(z.shocks||[]).length&&!(z.drivers||[]).length?h('div',{class:'msg'},'Tidak ada berita zona ini dalam 24 jam terakhir.'):null)));
  }
  // ---- katalog: webcam / TV dunia
  // klik = layar Live Cam yang terpilih (dipin), sama seperti daftar KAMERA di panelnya
  const camB=T.camBrowser({onPick:(id,zid)=>cam._camPick&&cam._camPick(id,zid),onZone:zid=>{cam._camZone&&cam._camZone(zid);S.zone=zid;save();drawIndex();drawDetail()},
    active:()=>cam._camState?cam._camState().tiles:[]});
  const tvBox=h('div',{class:'lv-tvcat'},h('div',{class:'msg'},'Katalog TV dunia ada di daftar CHANNEL panel Live News TV (tab DUNIA).'));
  // pilihan WEBCAM / TV DUNIA di header panel (sama seperti tombol header panel lain)
  const ctabs=h('div',{class:'ltv-seg lv-ctabs'},...[['cam','WEBCAM'],['tv','TV DUNIA']].map(([k,l])=>h('button',{'data-k':k,onclick:()=>{if(S.cat===k)return;S.cat=k;save();drawCat()}},l)));
  Pc.head.append(ctabs);
  function drawCat(){
    Pc.head.firstChild.textContent=S.cat==='cam'?'Katalog Webcam · '+((CAT.d||{}).total||'±490')+' titik':'Katalog TV Dunia · 24 jam';
    [...ctabs.children].forEach(b=>b.classList.toggle('on',b.dataset.k===S.cat));
    Pc.body.replaceChildren(S.cat==='cam'?camB:tvBox);
    if(S.cat==='tv')drawTvCat();
  }
  function drawTvCat(){
    if(tv&&tv._ltvWorld)tvBox.replaceChildren(tv._ltvWorld());
  }
  const off=T.hot.on(()=>{drawIndex();drawDetail()});T.timers.push(off);
  drawIndex();drawDetail();drawCat();
  T.camCatalog().then(()=>{if(g===T.gen&&S.cat==='cam')drawCat()}).catch(()=>{});
  (HOT.rank?Promise.resolve():T.hot.load()).then(()=>{drawIndex();drawDetail();
    // dibuka dari penanda zona (#live/<zona>, mis. dari Live Feed / SIGNAL / globe): dinding webcam langsung ke zona itu
    if(sel&&T.hot.zone(sel))setTimeout(()=>{if(g===T.gen&&cam._camZone)cam._camZone(sel)},60)}).catch(e=>Pi.body.replaceChildren(h('div',{class:'msg err'},e.message)));
  T.every(60000,()=>T.hot.load(true).catch(()=>{}));
};
})();
