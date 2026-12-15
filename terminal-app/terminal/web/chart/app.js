// =====================================================================================================================
// MARKET › CHART · APLIKASI (admin & user — gambar terpisah per pemilik)
//   Menyatukan mesin chart (engine.js), alat gambar (tools.js + tooldefs.js) dan penyimpanan gambar (store.js):
//   - 1-4 chart dalam satu layar (kolom / baris / grid; ponsel: tab), tiap chart punya pair & timeframe sendiri
//   - pemilih pair: ratusan pair FUTURES (kripto = perpetual Binance USDⓈ-M; forex, logam, energi, pertanian, indeks &
//     obligasi = kontrak berjangka CME/COMEX/NYMEX/CBOT/ICE) + favorit + "digambar"; label PERP / FUT / SPOT per pair
//   - gaya harga satu klik di toolbar (Candle · Bar · Line · Area · HA) + menu lengkap 10 jenis chart
//   - TABEL data historis (OHLC + perubahan, unduh CSV bar tertutup) & BANDINGKAN (pair lain sebagai garis %, maks. 3 per
//     chart): pengganti mode Historical & Overlay tab Overview lama. Aset dari menu lain (ticker, dashboard, pencarian)
//     dibuka di chart aktif lewat peta katalog "uni" (US500 -> E-mini S&P 500 futures, Gold -> GC, Bitcoin -> BTCUSDT.P)
//   - PEMILIK (tanpa login): admin = "admin", user = alamat IP-nya (v_chart.js). Gambar, template, tata letak & setelan
//     browser (localStorage) dipisah per pemilik -> alamat IP lain tidak pernah melihat / menimpa gambarnya
//   - harga realtime per tick lewat SATU koneksi SSE untuk semua chart. Tick hanya membentuk bar yang sedang berjalan;
//     setelah bar tutup, bar terakhir diambil ulang dari sumber (merge) -> tanpa repaint
//   - bar replay: pilih bar / tanggal, maju-mundur, putar dengan kecepatan. Hanya bar yang SUDAH TUTUP pada waktu replay
//     yang terlihat & dipakai alat berbasis data (tanpa bocoran masa depan). Opsi: semua chart ikut replay
//   - layar penuh, kustomisasi warna/latar/grid/zona waktu (tema), jenis chart, skala log/terbalik, gambar PNG
//   - tombol SAVE + auto-save gambar ke database server; tata letak & tema (workspace) ikut tersimpan di server
//   - menu DATA (data.js): unduh / impor cadangan gambar + template gambar (setelan per alat, mis. Fibonacci "Setelan 1")
// =====================================================================================================================
(function(){
'use strict';
const h=T.h,CE=T.CE,CS=T.CS,CT=T.CT;
const CA=T.CA={};

// ------------------------------------------------------------------ konstanta
const MAXP=4;
const MAXC=3;                                          // pembanding per chart (server: 4 chart x (1 + 3) pair realtime)
// pair bawaan = futures. Mode spot (CHART_MARKET=spot): dipetakan ke pasangan spot lewat alias katalog (defSyms / Cat.remap)
const DEF_SYMS=['BINANCE:BTCUSDT.P','YAHOO:GC=F','YAHOO:6E=F','BINANCE:ETHUSDT.P'];
const TFQ=['M1','M5','M15','H1','H4','D1'];
const TF_NAME={M1:'1 menit',M3:'3 menit',M5:'5 menit',M15:'15 menit',M30:'30 menit',H1:'1 jam',H2:'2 jam',H4:'4 jam',H6:'6 jam',
  H12:'12 jam',D1:'1 hari',W1:'1 minggu',MN:'1 bulan'};
const LAYOUTS=[['1',1,'1 chart'],['2v',2,'2 kolom'],['2h',2,'2 baris'],['3v',3,'3 kolom'],['3h',3,'3 baris'],['3l',3,'1 besar kiri + 2'],
  ['3t',3,'1 besar atas + 2'],['4',4,'Grid 2 × 2'],['4v',4,'4 kolom'],['4h',4,'4 baris']];
const LAY={};LAYOUTS.forEach(x=>{LAY[x[0]]=x});
const DEF_LAY={1:'1',2:'2v',3:'3l',4:'4'};
// tambah/kurangi chart: susunan bertumpuk (baris) dipertahankan untuk 2–3 chart; selain itu bawaan (2 kolom, 1 besar + 2, grid 2×2)
const nextLay=(cur,n)=>n>=2&&n<=3&&String(cur||'').endsWith('h')?n+'h':DEF_LAY[n];
const CLS=[['all','Semua'],['fav','Favorit'],['drawn','Digambar'],['crypto','Kripto'],['forex','Forex'],['metal','Logam'],['commodity','Komoditas'],
  ['index','Indeks'],['bond','Obligasi']];
const CLS_L={crypto:'Kripto',forex:'Forex',metal:'Logam',commodity:'Komoditas',index:'Indeks',bond:'Obligasi'};
const SRC_L={binancef:'Binance Futures',binance:'Binance',pyth:'Pyth',yahoo:'Yahoo'};
const SRC_S={binancef:'Binance',binance:'Binance',pyth:'Pyth',yahoo:'Yahoo'};      // kolom sempit pemilih pair (jenis = label PERP/FUT)
// jenis kontrak tiap pair: PERP = perpetual kripto, FUT = futures bursa (kontrak kontinu), SPOT = pair tanpa futures gratis
const KIND_L={perp:'PERP',fut:'FUT',spot:'SPOT'};
const KIND_T={perp:'Perpetual futures (tanpa jatuh tempo) · harga realtime',
  fut:'Futures bursa (CME/COMEX/NYMEX/CBOT/ICE) · kontrak kontinu, pindah ke kontrak berikutnya otomatis · harga tertunda ±10 menit',
  spot:'Harga SPOT (bukan kontrak berjangka)'};
const kindTag=k=>KIND_L[k]?h('span',{class:'ca-k '+k,title:KIND_T[k]},KIND_L[k]):h('span');
// gaya harga satu klik di toolbar (jenis lain lewat menu ▾ di sebelahnya)
const STYLES=[['candles','Candle'],['bars','Bar'],['line','Line'],['area','Area'],['heikin','HA']];
// kata pencarian umum (Indonesia/Inggris) -> kode pair
const ALIAS={emas:'xau',gold:'xau',perak:'xag',silver:'xag',platina:'xpt',platinum:'xpt',paladium:'xpd',palladium:'xpd',bitcoin:'btc',
  ethereum:'eth',solana:'sol',minyak:'oil',crude:'oil',rupiah:'idr',yen:'jpy',euro:'eur',pound:'gbp',sterling:'gbp',dolar:'usd',
  dollar:'usd',franc:'chf',yuan:'cnh',tembaga:'copper',kopi:'coffee',gula:'sugar',gandum:'wheat',jagung:'corn',kedelai:'soy',
  kakao:'cocoa',kapas:'cotton',beras:'rice',sapi:'cattle',babi:'hogs',kayu:'lumber',susu:'milk',jeruk:'orange',bensin:'gasoline',
  aluminium:'aluminum',bond:'obligasi',bonds:'obligasi',treasury:'obligasi',berjangka:'fut',future:'fut',perpetual:'perp'};
const SID_RE=/^(BINANCE|FX|FUT|PYTH|YAHOO):[A-Za-z0-9=^._/\-]{1,40}$/;              // sama dengan server (symbols.SID_RE)
const LSW='tm.chart.ws.v1',LSC='tm.chart.cat.v1',LSG='tm.chart.grp.v1',LST='tm.chart.tstate.v1',LSPT='tm.chart.picktab.v1';
const narrow=()=>matchMedia('(max-width:760px)').matches;
const p2=n=>(n<10?'0':'')+n;
const ago=ms=>{const s=(Date.now()-ms)/1000;return s<10?'baru saja':s<60?Math.floor(s)+' dtk lalu':s<3600?Math.floor(s/60)+' mnt lalu':
  new Date(ms).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})};
const dtLocal=(t,tz)=>{const x=CE.parts(t,tz);return x.Y+'-'+p2(x.M+1)+'-'+p2(x.D)+'T'+p2(x.h)+':'+p2(x.m)};
const hist=(sym,tf,before,limit)=>T.rawFetch('chart/history',{sym,tf,before,limit},{bg:true});

// ------------------------------------------------------------------ ikon
const I=(p,f)=>'<svg viewBox="0 0 24 24" fill="'+(f?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>';
const STAR='<path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z"/>';
const IC={
  search:I('<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/>'),
  plus:I('<path d="M12 5v14M5 12h14"/>'),
  x:I('<path d="M6 6l12 12M18 6L6 18"/>'),
  max:I('<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>'),
  min:I('<path d="M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5"/>'),
  fs:I('<path d="M3 8V3h5M16 3h5v5M21 16v5h-5M8 21H3v-5"/>'),
  fsx:I('<path d="M8 3v5H3M21 8h-5V3M16 21v-5h5M3 16h5v5"/>'),
  replay:I('<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1"/><path d="M3.5 3.5v4.4h4.4"/><path d="M10 8.8v6.4l5.2-3.2z" fill="currentColor"/>'),
  play:I('<path d="M7 5v14l12-7z"/>',1),
  pause:I('<path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/>',1),
  fwd:I('<path d="M5 6v12l9-6z" fill="currentColor"/><path d="M18 6v12"/>'),
  back:I('<path d="M19 6v12l-9-6z" fill="currentColor"/><path d="M6 6v12"/>'),
  pick:I('<path d="M12 3v18"/><path d="M6 8l-3 4 3 4M18 8l3 4-3 4"/>'),
  cam:I('<path d="M3.5 8h3.2l1.8-2.5h7l1.8 2.5h3.2v11h-17z"/><circle cx="12" cy="13.2" r="3.6"/>'),
  undo:I('<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>'),
  redo:I('<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>'),
  layout:I('<rect x="3.5" y="4" width="17" height="16" rx="2"/><path d="M12 4v16M3.5 12H12"/>'),
  star:I(STAR),starF:I(STAR,1),
  caret:I('<path d="M7 10l5 5 5-5"/>'),
  pencil:I('<path d="M4 20l1-4.5L15.5 5a2.1 2.1 0 0 1 3 3L8 18.5z"/><path d="M13.5 7l3 3"/>'),
  rt:I('<path d="M5 6l6 6-6 6M12 6l6 6-6 6"/>'),
  scale:I('<path d="M7 4v16M4 7l3-3 3 3M4 17l3 3 3-3"/><path d="M14 8h6M14 12h4M14 16h6"/>'),
  move:I('<path d="M12 3.5v17M3.5 12h17"/><path d="M9.2 6.3L12 3.5l2.8 2.8M9.2 17.7l2.8 2.8 2.8-2.8M6.3 9.2L3.5 12l2.8 2.8M17.7 9.2l2.8 2.8-2.8 2.8"/>'),
  text:I('<path d="M5 6V4h14v2M12 4v16M9 20h6"/>'),
  copy:I('<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>'),
  dl:I('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
  cloud:I('<path d="M7 18a4.5 4.5 0 0 1-.4-9A6 6 0 0 1 18 10a4 4 0 0 1-.5 8z"/><path d="M12 11v5M9.8 13.2L12 11l2.2 2.2"/>'),
  table:I('<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M3.5 9.5h17M3.5 14.5h17M9.5 9.5v10"/>'),
  cmp:I('<path d="M3 17l5-6 4 3 8-8"/><path d="M3 12.5l5 2.5 4-3.5 8 5" stroke-dasharray="2.2 2.4"/><path d="M16.5 6H20v3.5"/>'),
};
const TYPE_IC={
  candles:I('<path d="M8 3v3M8 18v3M16 6v3M16 16v3"/><rect x="6" y="6" width="4" height="12" rx=".6" fill="currentColor"/><rect x="14" y="9" width="4" height="7" rx=".6"/>'),
  hollow:I('<path d="M8 3v3M8 18v3M16 6v3M16 16v3"/><rect x="6" y="6" width="4" height="12" rx=".6"/><rect x="14" y="9" width="4" height="7" rx=".6"/>'),
  heikin:I('<path d="M8 4v2M8 17v3M16 7v2M16 15v4"/><rect x="6" y="6" width="4" height="11" rx="2" fill="currentColor"/><rect x="14" y="9" width="4" height="6" rx="2"/>'),
  bars:I('<path d="M8 3v18M5 7h3M8 16h3M16 6v13M13 10h3M16 15h3"/>'),
  line:I('<path d="M3 17l5-6 4 3 5-8 4 4"/>'),
  step:I('<path d="M3 17h4v-5h5v3h4V7h5"/>'),
  area:I('<path d="M3 17l5-6 4 3 5-8 4 4v10H3z" fill="currentColor" fill-opacity=".22" stroke="none"/><path d="M3 17l5-6 4 3 5-8 4 4"/>'),
  baseline:I('<path d="M3 12h18" stroke-dasharray="2 2.5"/><path d="M3 15l4-6 4 5 4-8 3 9 3-3"/>'),
  columns:I('<path d="M5 20v-6M9.5 20V9M14 20v-8M18.5 20V5"/>'),
  hilo:I('<path d="M6 6v12M10 4v9M14 9v11M18 5v8"/>'),
};
const btn=(icon,title,fn,cls)=>h('button',{type:'button',class:'ca-b'+(cls?' '+cls:''),title,html:icon,onclick:fn});
// jalankan fn saat dialog T.modal tertutup dengan cara apa pun (tombol, Esc, klik latar)
const onGone=(m,fn)=>{const mo=new MutationObserver(()=>{if(!m.wrap.isConnected){mo.disconnect();fn()}});mo.observe(document.body,{childList:true})};
const copyText=s=>{try{navigator.clipboard.writeText(s).then(()=>T.toast('Disalin',s,'ok',1500),()=>{})}catch(e){}};

// ------------------------------------------------------------------ menu melayang (dropdown, flyout, klik kanan)
let MENU=null;
function closeMenu(){
  if(!MENU)return;const M=MENU;MENU=null;M.el.remove();
  document.removeEventListener('pointerdown',M.out,true);window.removeEventListener('resize',closeMenu);
}
function showMenu(el,anchor,side,xy){
  closeMenu();
  el.classList.add('ca-pop');document.body.append(el);
  const W=innerWidth,H=innerHeight,w=el.offsetWidth,hh=el.offsetHeight;
  let x,y;
  if(xy){x=xy[0];y=xy[1]}
  else{const r=anchor.getBoundingClientRect();if(side==='right'){x=r.right+6;y=r.top}
    else{x=r.left;y=r.bottom+5;if(y+hh>H-6&&r.top-hh-5>=6)y=r.top-hh-5}}                // tidak muat di bawah: buka ke atas
  x=Math.max(6,Math.min(x,W-w-6));y=Math.max(6,Math.min(y,H-hh-6));
  el.style.left=x+'px';el.style.top=y+'px';
  const out=e=>{if(!el.contains(e.target)&&!(anchor&&anchor.contains(e.target)))closeMenu()};
  document.addEventListener('pointerdown',out,true);window.addEventListener('resize',closeMenu);
  MENU={el,out,anchor};
}
const isOpen=anchor=>{if(MENU&&MENU.anchor===anchor){closeMenu();return true}return false};
function menuList(items){
  const box=h('div',{class:'ca-menu'});
  for(const it of items){
    if(!it)continue;
    if(it.sep){box.append(h('i',{class:'ca-msep'}));continue}
    if(it.head){box.append(h('div',{class:'ca-mt'},it.head));continue}
    if(it.note){box.append(h('div',{class:'ca-mn'},it.note));continue}
    box.append(h('button',{type:'button',class:'ca-mi'+(it.on?' on':'')+(it.danger?' dng':''),disabled:it.dis?true:null,onclick:()=>{closeMenu();it.act&&it.act()}},
      h('span',{class:'ck'},it.on?'✓':''),it.icon?h('span',{class:'ic',html:it.icon}):null,h('span',{class:'l'},it.label),it.hint?h('kbd',null,it.hint):null));
  }
  return box;
}
CA.menu={show:showMenu,list:menuList,close:closeMenu,isOpen:()=>!!MENU,toggle:isOpen};
CA.IC=IC;CA.btn=btn;

// ------------------------------------------------------------------ katalog pair (disimpan di browser per versi)
// baris server: [id, sym, desc, kelas, sumber, presisi, jenis]. alias = ID mode katalog lain (spot <-> futures) -> ID di sini.
// uni = aset menu lain (SIMBOL huruf besar: "US500", "GOLD", "BITCOIN") -> ID pair di katalog ini.
const Cat={list:[],by:new Map(),alias:{},uni:{},market:'',v:'',ok:false,p:null,
  _set(d){
    this.v=d.v||'';this.alias=d.alias&&typeof d.alias==='object'?d.alias:{};this.market=d.market||'';
    this.uni=d.uni&&typeof d.uni==='object'?d.uni:{};
    this.list=(d.items||[]).map((r,k)=>({id:r[0],sym:r[1],desc:r[2]||'',cls:r[3]||'',src:r[4]||'',prec:r[5],kind:r[6]||'',k}));
    for(const x of this.list)x.q=(x.sym+' '+x.desc+' '+x.id+' '+(KIND_L[x.kind]||'')+' '+(CLS_L[x.cls]||'')).toLowerCase();
    this.by=new Map(this.list.map(x=>[x.id,x]));this.ok=this.list.length>0;
  },
  load(){
    if(this.p)return this.p;
    if(!this.ok){const c=T.ls.get(LSC,null);if(c&&Array.isArray(c.items))this._set(c)}
    this.p=T.rawFetch('chart/symbols',{v:this.v||undefined},{bg:true}).then(d=>{
      if(d&&!d.same&&Array.isArray(d.items)){this._set(d);T.ls.set(LSC,{v:d.v,items:d.items,alias:this.alias,uni:this.uni,market:this.market})}
      return this;
    }).catch(e=>{this.p=null;if(!this.ok)throw e;return this});
    return this.p;
  },
  refresh(){this.p=null;return this.load()},
  // ID di luar katalog. Pair spot versi lama yang kini diganti futures (alias) tetap bisa dibuka dari tab Digambar: gambar
  // lamanya ada di sana (server memuat riwayat spot-nya, berlabel SPOT)
  info(id){
    const x=this.by.get(id);if(x)return x;
    const s=String(id||''),sym=s.split(':').slice(1).join(':')||s,f=this.alias[s]&&this.by.get(this.alias[s]);
    return f?{id:s,sym,desc:'Spot versi lama (gambar lama) · futures: '+f.sym,cls:f.cls,src:'',kind:'spot',k:1e9}:{id:s,sym,desc:'',cls:'',src:'',kind:'',k:1e9};
  },
  // ID tata letak / favorit lama dari mode lain -> pasangan setara di katalog ini (ID yang dikenal tidak diubah)
  remap(id){return !this.ok||this.by.has(id)?id:(this.alias[id]||id)},
};
CA.Cat=Cat;
const defSyms=()=>DEF_SYMS.map(id=>Cat.remap(id));

// ------------------------------------------------------------------ workspace (tata letak, pair & TF tiap chart, tema)
function wsDefault(){
  const D=defSyms();
  return {v:1,u:0,layout:'1',panes:[{sym:D[0],tf:'H1',type:'candles',log:false,inv:false,cmp:[],free:false}],act:0,th:null,thName:'obsidian',
    fav:D.slice(0,3),recent:[],quick:TFQ.slice(),sync:{cross:true,sym:false,tf:false},tools:!narrow(),rpSpeed:1,rpSync:true};
}
function wsClean(w){
  const d=wsDefault();if(!w||typeof w!=='object')return d;
  const types=new Set(CE.TYPES.map(t=>t[0])),o=Object.assign(d,w);
  o.panes=(Array.isArray(w.panes)?w.panes:[]).filter(p=>p&&SID_RE.test(p.sym)).slice(0,MAXP)
    .map(p=>({sym:p.sym,tf:CE.TF_SEC[p.tf]?p.tf:'H1',type:types.has(p.type)?p.type:'candles',log:!!p.log,inv:!!p.inv,
      cmp:[...new Set((Array.isArray(p.cmp)?p.cmp:[]).filter(x=>SID_RE.test(x)&&x!==p.sym))].slice(0,MAXC),free:!!p.free}));
  if(!o.panes.length)o.panes=wsDefault().panes;
  if(!LAY[o.layout]||LAY[o.layout][1]!==o.panes.length)o.layout=DEF_LAY[o.panes.length];
  o.act=Math.max(0,Math.min(o.panes.length-1,o.act|0));
  const ids=a=>(Array.isArray(a)?a:[]).filter(x=>SID_RE.test(x));
  o.fav=ids(w.fav||d.fav).slice(0,500);o.recent=ids(w.recent).slice(0,12);
  o.quick=(Array.isArray(w.quick)?w.quick:TFQ).filter(x=>CE.TF_SEC[x]);if(!o.quick.length)o.quick=TFQ.slice();
  o.sync=Object.assign({cross:true,sym:false,tf:false},w.sync&&typeof w.sync==='object'?w.sync:{});
  o.th=w.th&&typeof w.th==='object'?w.th:null;
  if(!CE.THEMES[o.thName])o.thName='obsidian';
  o.rpSpeed=[0.5,1,2,3,5,10].includes(+w.rpSpeed)?+w.rpSpeed:1;
  return o;
}
// tata letak tersimpan memakai ID mode katalog lain (mis. BINANCE:BTCUSDT dari versi spot): buka pasangan setaranya
// (BINANCE:BTCUSDT.P). Gambar TIDAK dipindah: tetap milik ID lamanya (harga spot & futures berbeda).
function wsRemap(w){
  if(!Cat.ok)return false;
  let ch=false;
  const m=id=>{const r=Cat.remap(id);if(r!==id)ch=true;return r};
  for(const p of w.panes){p.sym=m(p.sym);p.cmp=[...new Set(p.cmp.map(m))].filter(x=>x!==p.sym)}
  w.fav=[...new Set(w.fav.map(m))];w.recent=[...new Set(w.recent.map(m))];
  return ch;
}
const themeOf=ws=>Object.assign({},CE.THEMES[ws.thName]||CE.defaultTheme(),ws.th||{});

// ------------------------------------------------------------------ realtime: satu SSE untuk semua chart
class Live{
  constructor(app){this.app=app;this.es=null;this.key='';this.st={};this.ok=false;this.fails=0;this.t=0;this.rt=0}
  update(){clearTimeout(this.t);this.t=setTimeout(()=>this._open(),250)}
  _open(){
    if(this.app.dead)return;
    // pair utama dulu: batas pair per koneksi di server memotong pembanding lebih dulu, tidak pernah chart utama
    const main=[...new Set(this.app.panes.map(p=>p.cfg.sym))].sort();
    const key=[...main,...[...new Set(this.app.panes.flatMap(p=>p.cfg.cmp||[]))].filter(x=>!main.includes(x)).sort()].join(',');
    if(key===this.key&&this.es&&this.es.readyState!==2)return;
    this.close();this.key=key;
    if(!key||!window.EventSource)return;
    const es=this.es=new EventSource('/api/chart/stream?s='+encodeURIComponent(key));
    es.onopen=()=>{this.ok=true;this.fails=0;this.app.liveChanged()};
    es.onerror=()=>{
      this.ok=false;this.app.liveChanged();
      if(es.readyState===2&&this.es===es){              // ditolak / ditutup permanen: sambung ulang dengan jeda
        this.es=null;this.fails++;clearTimeout(this.rt);
        this.rt=setTimeout(()=>{this.key='';this._open()},Math.min(30000,2000*Math.pow(1.6,this.fails)));
      }
    };
    es.addEventListener('st',e=>{try{this.st=JSON.parse(e.data)||{}}catch(x){}this.app.liveChanged()});
    es.addEventListener('t',e=>{let a;try{a=JSON.parse(e.data)}catch(x){return}this.app.ticks(a)});
  }
  close(){clearTimeout(this.rt);if(this.es){try{this.es.close()}catch(e){}this.es=null}this.ok=false}
  destroy(){clearTimeout(this.t);this.close()}
  state(sym){
    const s=this.st[sym];
    if(!this.es)return {cls:'off',tip:'Realtime belum tersambung'};
    if(!this.ok)return {cls:'off',tip:'Realtime terputus — menyambung ulang… (chart tetap diperbarui berkala)'};
    if(!s)return {cls:'wait',tip:'Menunggu status feed…'};
    if(!s.live)return {cls:'off',tip:'Feed realtime dimatikan di server (CHART_LIVE=0) — chart diperbarui berkala'};
    const src=SRC_L[s.src]||s.src||'feed';
    if(!s.ok)return {cls:'wait',tip:'Feed '+src+' sedang menyambung…'};
    if(s.age!=null&&s.age<120)return {cls:'on',tip:'Realtime '+src+' · tick terakhir '+Math.max(0,Math.round(s.age))+' dtk lalu'};
    return {cls:'idle',tip:'Tersambung ke '+src+' · belum ada tick baru (pasar tutup / sepi)'};
  }
}

// ------------------------------------------------------------------ satu chart (pane)
class Pane{
  constructor(app,cfg){
    this.app=app;this.cfg=cfg;this.req=0;this.dead=false;this.meta=null;this.fails=0;this.retryT=0;this.rsT=[];this.moreErr=0;this.fwdFrom=0;
    this.el=h('div',{class:'ca-pane'});
    const c=this.chart=new CE.Chart(this.el,{theme:app.theme,
      onNeedMore:()=>this.more(),onNeedForward:()=>this.forward(),onCross:(ch,t)=>app.cross(this,t),onPick:(ch,i)=>app.rpPick(this,i),
      onActivate:()=>app.activate(this),onView:()=>this.view(),onContext:(ch,e,p)=>app.ctx(this,e,p)});
    c.type=cfg.type||'candles';c.ps.log=!!cfg.log;c.ps.inv=!!cfg.inv;c.setFree(!!cfg.free);
    this.layer=new CT.Layer(c,{onSelect:(L,D)=>app.onSelect(this,D)});
    this.rt=h('button',{type:'button',class:'ca-rt',title:'Ke bar terbaru',html:IC.rt,onclick:()=>{c.toRealtime();this.view()}});
    this.el.append(this.rt);
    c.legT.addEventListener('click',e=>{
      const a=e.target.closest('[data-a]');if(!a)return;e.stopPropagation();app.activate(this);
      const k=a.dataset.a;
      if(k==='sym')app.openPicker(this);else if(k==='tf')app.tfMenu(a,this);else if(k==='max')app.toggleMax(this);else if(k==='close')app.removePane(this);
      else if(k==='note'&&this.meta&&this.meta.note)T.toast(Cat.info(this.cfg.sym).sym+' · keterangan data',this.meta.note,'info',9000);
      else if(k==='kind'){const kd=a.dataset.k;if(KIND_T[kd])T.toast(KIND_L[kd]+' · '+Cat.info(this.cfg.sym).sym,KIND_T[kd],'info',6000)}
    });
    c.legX.addEventListener('click',e=>{const b=e.target.closest('[data-cx]');if(!b)return;e.stopPropagation();app.activate(this);app.delCmp(this,b.dataset.cx)});
  }
  // judul legenda: pair · TF · jenis kontrak · deskripsi · sumber · status realtime (+ tombol perbesar/tutup bila > 1 chart)
  title(){
    if(this.dead)return;
    const app=this.app,c=this.chart,x=Cat.info(this.cfg.sym),src=(this.meta&&this.meta.src)||x.src,st=app.live.state(this.cfg.sym);
    const note=this.meta&&this.meta.note,n=app.panes.length,mx=app.max>=0&&app.panes[app.max]===this,kd=(this.meta&&this.meta.kind)||x.kind;
    c.legT.innerHTML=`<b data-a="sym" title="Ganti pair (atau ketik langsung di chart)">${T.esc(x.sym)}</b>`+
      `<u data-a="tf" title="Ganti timeframe">${CE.TF_LABEL[this.cfg.tf]||this.cfg.tf}</u>`+
      (KIND_L[kd]?`<span class="ca-k ${kd}" data-a="kind" data-k="${kd}" title="${T.esc(KIND_T[kd])}">${KIND_L[kd]}</span>`:'')+
      (x.desc?`<span class="d">${T.esc(x.desc)}</span>`:'')+(src?`<span class="s">${T.esc(SRC_L[src]||src)}</span>`:'')+
      `<i class="ca-dot ${st.cls}" title="${T.esc(st.tip)}"></i>`+(c.rpl!=null?'<em class="ca-rpb">REPLAY</em>':'')+
      (note?`<span class="ca-note" data-a="note" title="${T.esc(note)} — klik untuk membaca">!</span>`:'')+
      (n>1?`<span class="ca-pb"><button type="button" data-a="max" title="${mx?'Kembalikan tata letak':'Perbesar chart ini'}">${mx?IC.min:IC.max}</button>`+
        `<button type="button" data-a="close" title="Tutup chart ini">${IC.x}</button></span>`:'');
  }
  // muat riwayat (terbaru, atau jendela di sekitar waktu replay)
  async load(){
    const tok=++this.req,{sym,tf}=this.cfg,c=this.chart,app=this.app,x=Cat.info(sym),sec=CE.TF_SEC[tf];
    clearTimeout(this.retryT);this._rsClear();this.fwdFrom=0;
    const st=CS.mgr.get(sym);
    if(this.layer.store!==st){
      this.layer.setStore(st);
      if(!st.loaded&&!st.loading)st.load().catch(e=>{if(!this.dead)T.toast('Gambar '+x.sym+' belum termuat',e.message+' — gambar baru tetap aman di browser & dikirim ulang otomatis.','warn',6000)});
    }
    const R=app.rpFor(this),before=R!=null?Math.floor(R+500*sec):undefined;
    if(c.meta.sid!==sym||c.tf!==tf||!c.bars.length)c.setData({sid:sym,sym:x.sym,desc:x.desc,tf,sec,prec:x.prec!=null?x.prec:2,bars:[],tail:true});
    c.loading=true;c.message('Memuat '+x.sym+' · '+(CE.TF_LABEL[tf]||tf)+' …','load');this.title();
    let d;
    try{d=await hist(sym,tf,before)}
    catch(e){if(tok!==this.req||this.dead)return;c.loading=false;this._fail(e);return}
    if(tok!==this.req||this.dead)return;
    c.loading=false;this.fails=0;this.meta=d;
    c.setData(Object.assign({},d,{tail:before==null||before>Date.now()/1000}),false);
    if(R!=null)c.setReplay(R);
    this.cmpSync(true);                                     // pembanding dimuat ulang untuk pair / TF / jendela ini
    if(!d.bars||!d.bars.length)c.message('Belum ada data '+x.sym+' untuk timeframe '+(CE.TF_LABEL[tf]||tf)+'.','err');
    else if(R!=null&&c.lim<0)c.message('Tidak ada bar '+(CE.TF_LABEL[tf]||tf)+' sebelum titik replay.','err');
    else c.message(null);
    this.title();this.view();app.live.update();app._tabs();
    if(st.loaded&&!st.loading)st.sync();
  }
  _fail(e){
    const msg=String(e&&e.message||e);
    if(/tidak dikenal|tidak valid|hanya untuk admin/i.test(msg)){this.chart.message(msg+' — klik nama pair di kiri atas untuk mengganti.','err');return}
    this.fails++;const wait=Math.min(60000,2500*Math.pow(2,Math.min(5,this.fails-1)));
    this.chart.message('Gagal memuat: '+msg+' · dicoba lagi dalam '+Math.round(wait/1000)+' dtk','err');
    this.retryT=setTimeout(()=>{if(!this.dead)this.load()},wait);
  }
  // riwayat lebih lama (digeser ke kiri)
  async more(){
    const c=this.chart;if(this.dead||c.loading||!c.more||!c.bars.length||Date.now()-this.moreErr<8000)return;
    const tok=this.req,{sym,tf}=this.cfg;c.loading=true;
    try{const d=await hist(sym,tf,c.bars[0][0],1000);if(tok!==this.req||this.dead)return;c.prepend(d.bars||[],d.more);this._cmpBack()}
    catch(e){this.moreErr=Date.now()}
    finally{if(tok===this.req){c.loading=false;if(!this.dead&&c.more)setTimeout(()=>{if(!this.dead&&tok===this.req)c.checkLoad()},60)}}
  }
  // replay: bar sesudah jendela data yang dimuat. Celah tanpa bar (akhir pekan) dilompati tanpa membuat lubang data.
  async forward(){
    const c=this.chart;if(this.dead||c.loading||c.tail||!c.bars.length||Date.now()-this.moreErr<8000)return;
    const tok=this.req,{sym,tf}=this.cfg,sec=CE.TF_SEC[tf];
    const from=Math.max(c.bars[c.bars.length-1][0],this.fwdFrom||0),before=Math.floor(from+1000*sec);
    c.loading=true;
    try{
      const d=await hist(sym,tf,before,1000);if(tok!==this.req||this.dead)return;
      const n=c.append(d.bars||[],before>Date.now()/1000);
      this.fwdFrom=n?0:before;                     // kosong: tidak ada bar sampai 'before' -> berikutnya mulai dari situ
      this._cmpFwd(before);
    }catch(e){this.moreErr=Date.now()}
    finally{if(tok===this.req)c.loading=false}
  }
  view(){
    const c=this.chart,away=c.bars.length>0&&c.rOff<c.defOff()-2;
    this.rt.classList.toggle('on',away);
    if(away){this.rt.style.right=(c.axW+10)+'px';this.rt.style.bottom=(c.axH+10)+'px'}
  }
  // bar baru dimulai -> bar sebelumnya sudah tutup: ambil ulang dari sumber (bar tertutup = data sumber, bukan tick)
  newBar(){
    this._rsClear();const j=()=>Math.random()*1500;
    this.rsT.push(setTimeout(()=>this.resync(),4500+j()));
    if(this.cfg.tf!=='M1')this.rsT.push(setTimeout(()=>this.resync(),65000+j()));   // sumber yang terlambat finalisasi
  }
  _rsClear(){this.rsT.forEach(clearTimeout);this.rsT=[]}
  async resync(){
    const c=this.chart;if(this.dead||!c.tail||!c.bars.length||c.loading)return;
    const tok=this.req,{sym,tf}=this.cfg;
    try{const d=await hist(sym,tf,undefined,300);if(tok!==this.req||this.dead||!c.tail)return;if(d.bars&&d.bars.length)c.merge(d.bars)}catch(e){}
    if(tok===this.req&&!this.dead&&c.tail)for(const s of c.cmp)if(!s.busy&&s.bars.length)this._cmpGet(s,undefined,100,'sync');
  }
  // ---------------------------------------------------------------- pembanding (Bandingkan)
  // Data pembanding mengikuti jendela chart utama: dimuat sesudah data utama (TF & ujung waktu sama), mundur saat riwayat
  // utama bertambah ke kiri, maju bersama replay, disinkron ulang saat bar tutup; tick realtime lewat koneksi SSE yang sama.
  // fresh = muat ulang semua (pair / TF / jendela utama berganti); selain itu hanya pembanding baru yang dimuat.
  cmpSync(fresh){
    const c=this.chart,old=new Map(fresh?[]:c.cmp.map(s=>[s.id,s])),add=[];
    c.setCmp((this.cfg.cmp||[]).map(id=>{
      const s=old.get(id);if(s)return s;
      const x=Cat.info(id),n={id,sym:x.sym,prec:x.prec!=null?x.prec:2,bars:[],more:false,busy:false,err:'',errAt:0,end:0};
      add.push(n);return n;
    }));
    if(!c.bars.length)return;                                  // data utama belum ada: dimuat bersama load()
    const before=c.tail?undefined:c.bars[c.bars.length-1][0]+c.sec;   // jendela replay: sampai bar utama terakhir yang dimuat
    for(const s of add)this._cmpGet(s,before,undefined,'all');
  }
  async _cmpGet(s,before,limit,how){
    const c=this.chart,tok=this.req;s.busy=true;
    try{
      const d=await hist(s.id,this.cfg.tf,before,limit);
      if(tok!==this.req||this.dead||!c.cmp.includes(s))return;
      const rows=(d.bars||[]).map(r=>[r[0],+r[1],+r[2],+r[3],+r[4],+(r[5]||0)]),Q=s.bars;
      if(how==='all'){s.bars=rows;s.more=!!d.more}
      else if(how==='old'){const f=Q.length?Q[0][0]:Infinity,add=rows.filter(r=>r[0]<f);s.bars=add.concat(Q);s.more=!!d.more&&add.length>0}
      else if(how==='new'){const l=Q.length?Q[Q.length-1][0]:-Infinity;s.bars=Q.concat(rows.filter(r=>r[0]>l))}
      else if(rows.length){const t0=rows[0][0],t1=rows[rows.length-1][0];s.bars=Q.filter(x=>x[0]<t0).concat(rows,Q.filter(x=>x[0]>t1))}
      s.err='';
    }catch(e){
      if(tok!==this.req||this.dead)return;
      s.err=String(e&&e.message||e);s.errAt=Date.now();
      if(how==='all'&&!/tidak dikenal|tidak valid/i.test(s.err))       // gangguan sementara: dicoba lagi
        setTimeout(()=>{if(tok===this.req&&!this.dead&&c.cmp.includes(s)&&!s.busy&&!s.bars.length)this._cmpGet(s,before,limit,'all')},15000);
    }
    finally{s.busy=false}
    c.cmpChanged();this._cmpBack();
  }
  _cmpBack(){        // riwayat utama lebih panjang ke kiri daripada pembanding: muat riwayat pembanding yang lebih lama
    const c=this.chart;if(this.dead||!c.bars.length)return;
    const t0=c.bars[0][0];
    for(const s of c.cmp)if(!s.busy&&s.more&&s.bars.length&&s.bars[0][0]>t0&&Date.now()-s.errAt>8000)this._cmpGet(s,s.bars[0][0],1000,'old');
  }
  _cmpFwd(before){   // replay maju melewati data yang dimuat: pembanding diambil sampai waktu yang sama
    for(const s of this.chart.cmp)if(!s.busy&&s.bars.length&&s.end!==before){s.end=before;this._cmpGet(s,before,1000,'new')}
  }
  covers(end){
    const c=this.chart,b=c.bars,sec=CE.TF_SEC[this.cfg.tf];
    return b.length>0&&b[0][0]<=end-30*sec&&(c.tail||b[b.length-1][0]>=end);
  }
  destroy(){this.dead=true;this.req++;clearTimeout(this.retryT);this._rsClear();this.chart.destroy();this.el.remove()}   // panel ikut keluar dari grid
}

// ------------------------------------------------------------------ aplikasi
class App{
  constructor(view,me,opt){
    this.view=view;this.me=me||{role:'admin',owner:'admin'};
    this.dead=false;this.panes=[];this.act=0;this.max=-1;this.rp=null;this.selPane=null;this.clip=null;this.off=[];
    this.wsT=0;this.wsDirty=false;this.fsApi=false;
    const cat=Cat.refresh();                          // salinan katalog di browser langsung terpakai; versi server menyusul
    this.ws=wsClean(T.ls.get(CS.key(LSW),null));wsRemap(this.ws);this.theme=themeOf(this.ws);
    this.grp=T.ls.get(CS.key(LSG),{})||{};
    const ts=T.ls.get(CS.key(LST),{})||{},st=CT.state;
    st.tool='cursor';st.cur=['cross','dot','arrow'].includes(ts.cur)?ts.cur:'cross';st.magnet=[0,1,2].includes(ts.magnet)?ts.magnet:0;
    st.stay=!!ts.stay;st.lockAll=!!ts.lockAll;st.hideAll=false;this.magLast=ts.magLast===2?2:1;
    this.live=new Live(this);
    this._build();
    for(const cfg of this.ws.panes)this._addPane(Object.assign({},cfg));
    this.act=Math.min(this.ws.act,this.panes.length-1);
    this._layout();this.activate(this.panes[this.act],true);
    // aset dari menu lain (ticker / dashboard / pencarian): salinan katalog di browser yang sudah memetakannya dipakai
    // langsung (sebelum riwayat dimuat); selain itu dibuka sesudah katalog server tiba
    const asset=opt&&opt.asset?String(opt.asset):'';
    let pend=!!asset&&!(Cat.ok&&this._openAsset(asset,false));
    // katalog belum pernah ada di browser ini: riwayat diminta sesudah daftar pair tiba (ID lama dipetakan dulu)
    this.waitCat=!Cat.ok;
    if(this.waitCat)for(const p of this.panes)p.chart.message('Memuat daftar pair…','load');
    else for(const p of this.panes)p.load();
    CS.mgr.restorePending();
    if(CS.mgr.auto)for(const s of CS.mgr.stores.values())if(s.dirty.size)CS.mgr._schedule(s,true);   // sisa sesi lalu
    const ready=()=>{if(!this.waitCat)return;this.waitCat=false;for(const p of this.panes)p.load()};
    cat.then(()=>{if(this.dead)return;this._remap(!this.waitCat);if(pend){pend=false;this._openAsset(asset,!this.waitCat,true)}
      ready();for(const p of this.panes)p.title();this._sync();this._tabs()})
      .catch(e=>{if(this.dead)return;ready();T.toast('Daftar pair gagal dimuat',e.message,'err',5000)});
    this._wsRemote();this._timers();this._keys();this._toolsUI();this._storeUI();
    if(T.CD)T.CD.onMount(this);                                                // template gambar + pemberitahuan impor otomatis
  }
  activePane(){return this.panes[this.act]||this.panes[0]||null}

  // ---------------------------------------------------------------- tata letak DOM
  _build(){
    const root=this.root=h('div',{class:'ca'});
    this.bTools=btn(IC.pencil,'Tampilkan / sembunyikan alat gambar',()=>{this.ws.tools=!this.ws.tools;this._toolsVis();this._wsSave(false)},'ca-tg');
    this.bSym=h('button',{type:'button',class:'ca-sym',title:'Pilih pair (atau ketik langsung di chart)',onclick:()=>this.openPicker(this.activePane())},
      h('span',{class:'ic',html:IC.search}),h('b',null,'—'));
    this.tfBox=h('div',{class:'ca-tfs'});
    this.bTfMore=btn(IC.caret,'Semua timeframe',()=>this.tfMenu(this.bTfMore),'ca-tfm');
    this.stBox=h('div',{class:'ca-sts',role:'group','aria-label':'Gaya harga'},...STYLES.map(([id,l])=>h('button',{type:'button',class:'ca-st','data-t':id,
      title:'Gaya harga: '+((CE.TYPES.find(t=>t[0]===id)||[0,l])[1]),onclick:()=>{const p=this.activePane();if(p&&p.chart.type!==id)this.setType(p,id)}},
      h('span',{class:'ic',html:TYPE_IC[id]}),h('span',{class:'l'},l))));
    this.bType=btn(IC.caret,'Semua jenis chart',()=>this.typeMenu(this.bType),'ca-tym');
    // tampilan data (pengganti mode Historical & Overlay tab Overview lama)
    this.bHist=h('button',{type:'button',class:'ca-st',title:'Tabel data historis chart aktif (OHLC, perubahan, volume) + unduh CSV',
      onclick:()=>this.history()},h('span',{class:'ic',html:IC.table}),h('span',{class:'l'},'Tabel'));
    this.bCmp=h('button',{type:'button',class:'ca-st',onclick:()=>this.cmpMenu(this.bCmp)},h('span',{class:'ic',html:IC.cmp}),h('span',{class:'l'},'Bandingkan'));
    this.xBox=h('div',{class:'ca-sts ca-xs',role:'group','aria-label':'Data & perbandingan'},this.bHist,this.bCmp);
    this.bScale=btn(IC.scale,'Skala harga (otomatis, log, terbalik)',()=>this.scaleMenu(this.bScale));
    this.bFree=h('button',{type:'button',class:'ca-b ca-wide ca-free','aria-pressed':'false',onclick:()=>this.setFree(this.activePane())},
      h('span',{class:'ic',html:IC.move}),h('span',{class:'l'},'Bebas'));
    this.bReplay=h('button',{type:'button',class:'ca-b ca-wide',title:'Bar replay — putar ulang harga bar demi bar',onclick:()=>this.rpToggle()},
      h('span',{class:'ic',html:IC.replay}),h('span',{class:'l'},'Replay'));
    this.bLay=btn(IC.layout,'Tata letak 1–4 chart & sinkron',()=>this.layoutMenu(this.bLay));
    this.bAdd=btn(IC.plus,'Tambah chart (maks. 4)',()=>this.addPane());
    this.bUndo=btn(IC.undo,'Undo (Ctrl+Z)',()=>this.undo());
    this.bRedo=btn(IC.redo,'Redo (Ctrl+Y)',()=>this.redo());
    this.bSet=btn(CT.ICON.gear,'Pengaturan chart: warna candle, latar, grid, zona waktu',()=>this.settings());
    this.bCam=btn(IC.cam,'Gambar chart (PNG)',()=>this.snapMenu(this.bCam));
    this.bFs=btn(IC.fs,'Layar penuh (Shift+F)',()=>this.fullscreen());
    this.liveDot=h('span',{class:'ca-live off',title:'Status realtime'},h('i'),h('span',null,'LIVE'));
    this.saveSt=h('span',{class:'ca-sst'});
    this.bSave=h('button',{type:'button',class:'ca-save',title:'Simpan semua gambar ke database sekarang (Ctrl+S)',onclick:()=>this.save()},
      h('span',{class:'ic',html:IC.cloud}),h('span',null,'SAVE'));
    this.bData=h('button',{type:'button',class:'ca-b ca-wide ca-data',title:'Data chart: unduh / impor cadangan gambar, template gambar',
      onclick:()=>{if(T.CD)T.CD.menu(this,this.bData)}},h('span',{class:'ic',html:CT.ICON.data}),h('span',{class:'l'},'Data'));
    this.cbAuto=h('input',{type:'checkbox'});this.cbAuto.checked=CS.mgr.auto;
    this.cbAuto.onchange=()=>{
      const on=this.cbAuto.checked;CS.mgr.setAuto(on);
      T.toast(on?'Auto-save aktif':'Auto-save mati',on?'Setiap perubahan gambar dikirim ke database ±0,7 dtk kemudian.':
        'Gambar dikirim ke database hanya saat SAVE / Ctrl+S (perubahan tetap tercatat di browser).','info',3500);
      this._storeUI();
    };
    const auto=h('label',{class:'ca-auto',title:'Auto-save: kirim setiap perubahan gambar ke database secara otomatis'},this.cbAuto,h('span',null,'AUTO'));
    const vs=()=>h('i',{class:'ca-vs'});
    const top=this.top=h('div',{class:'ca-top'},this.bTools,this.bSym,this.tfBox,this.bTfMore,vs(),this.stBox,this.bType,this.xBox,this.bScale,this.bFree,vs(),this.bReplay,vs(),
      this.bLay,this.bAdd,vs(),this.bUndo,this.bRedo,vs(),this.bSet,this.bCam,this.bFs,h('span',{class:'ca-sp'}),this.liveDot,
      h('div',{class:'ca-sv'},this.bData,this.saveSt,this.bSave,auto));
    this._buildTools();
    this.tabs=h('div',{class:'ca-tabs one'});
    this.grid=h('div',{class:'ca-grid'});
    this.rbar=h('div',{class:'ca-rbar',style:{display:'none'}});this._rpBuild();
    this.flt=h('div',{class:'ca-flt',style:{display:'none'}});
    this.main=h('div',{class:'ca-main'},this.tabs,this.grid,this.rbar);
    root.append(top,h('div',{class:'ca-body'},this.toolsW,this.main));
    this.view.append(root);
    this._toolsVis();
  }
  _toolsVis(){this.root.classList.toggle('notools',!this.ws.tools);this.bTools.classList.toggle('on',!!this.ws.tools)}

  // ---------------------------------------------------------------- toolbar alat gambar (kiri)
  _buildTools(){
    const bar=this.tools=h('div',{class:'ca-tools'});this.tb={};this.HK={};
    for(const k in CT.HOTKEYS)this.HK[CT.HOTKEYS[k]]=k;
    const grpBtn=(key,onClick,onMore,title)=>{
      const more=h('span',{class:'ca-tbm',title});
      const b=h('button',{type:'button',class:'ca-tb'},h('span',{class:'ic'}),more);
      let lp=0;
      b.addEventListener('click',e=>{if(this._lpFired){this._lpFired=false;return}if(e.target===more){onMore(b);return}onClick()});
      b.addEventListener('contextmenu',e=>{e.preventDefault();onMore(b)});
      b.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse')return;clearTimeout(lp);lp=setTimeout(()=>{this._lpFired=true;onMore(b)},450)});
      for(const ev of ['pointerup','pointerleave','pointercancel'])b.addEventListener(ev,()=>clearTimeout(lp));
      this.tb[key]=b;return b;
    };
    for(const g of CT.GROUPS)bar.append(grpBtn(g.id,()=>this.useTool(this._gcur(g),true),b=>this._fly(g,b),'Semua alat '+g.label.toLowerCase()));
    const tbtn=(key,icon,title,fn)=>{const b=h('button',{type:'button',class:'ca-tb',title,html:icon,onclick:fn});this.tb[key]=b;return b};
    const mag=grpBtn('magnet',()=>{CT.set('magnet',CT.state.magnet?0:this.magLast);this._tsSave()},b=>this._magFly(b),'Mode magnet');
    mag.querySelector('.ic').innerHTML=CT.ICON.magnet;
    bar.append(h('i',{class:'ca-hs'}),
      tbtn('measure',CT.ICON.measure,'Pengukur harga & waktu (atau Shift+klik di chart)',()=>this.useTool('measure')),
      tbtn('zoomin',CT.ICON.zoomin,'Zoom ke area (tarik kotak)',()=>this.useTool('zoomin')),
      h('i',{class:'ca-hs'}),mag,
      tbtn('stay',CT.ICON.stay,'Tetap di mode gambar (alat tidak kembali ke kursor)',()=>{CT.set('stay',!CT.state.stay);this._tsSave()}),
      tbtn('lockAll',CT.ICON.unlock,'Kunci semua gambar',()=>{CT.set('lockAll',!CT.state.lockAll);this._tsSave();this._redrawAll()}),
      tbtn('hideAll',CT.ICON.hideAll,'Sembunyikan semua gambar',()=>{CT.set('hideAll',!CT.state.hideAll);this._redrawAll()}),
      h('i',{class:'ca-hs'}),
      tbtn('tree',CT.ICON.tree,'Daftar objek gambar pair ini',()=>this.objects()),
      tbtn('trash',CT.ICON.trash,'Hapus semua gambar pair ini',()=>this.clearAll(this.activePane())));
    // layar pendek: panel alat bergulir -> tombol ▲/▼ tampil hanya bila masih ada alat di atas / di bawah
    const sc=(cls,dy,title)=>h('button',{type:'button',class:'ca-tsc '+cls,title,tabindex:'-1',html:IC.caret,
      onclick:()=>bar.scrollBy({top:dy,behavior:'smooth'})});
    this.tUp=sc('up',-160,'Alat gambar di atas');this.tDn=sc('dn',160,'Alat gambar lainnya di bawah');
    this.toolsW=h('div',{class:'ca-tw'},bar,this.tUp,this.tDn);
    bar.addEventListener('scroll',()=>this._tscUpd(),{passive:true});
  }
  _tscUpd(){
    const t=this.tools;if(!t||this.dead)return;
    this.tUp.classList.toggle('on',t.scrollTop>2);this.tDn.classList.toggle('on',t.scrollTop+t.clientHeight<t.scrollHeight-2);
  }
  // toolbar atas terlalu sempit (layar kecil / zoom besar) -> dipadatkan bertahap sampai muat satu baris:
  //   c1 label Replay/Data/gaya harga jadi ikon · c2 teks status simpan & LIVE disembunyikan · c3 jarak dirapatkan ·
  //   c4 tombol TF cepat hanya yang aktif (semua TF tetap di menu ▾). HP: dibungkus (CSS).
  _fitTop(){
    const top=this.top;if(!top||this.dead)return;
    top.classList.remove('c0','c1','c2','c3','c4');
    if(innerWidth<=760)return;
    const mid=e=>e.offsetTop+e.offsetHeight/2;
    const wraps=()=>{const k=[...top.children].filter(e=>e.offsetWidth>0);return k.length>1&&k.some(e=>Math.abs(mid(e)-mid(k[0]))>8)};
    for(const c of ['c0','c1','c2','c3','c4']){if(!wraps())break;top.classList.add(c)}      // c0: label Tabel/Bandingkan dulu
  }
  _gcur(g){const id=this.grp[g.id];return id&&g.items.some(it=>it[1].includes(id))?id:g.items[0][1][0]}
  _tsSave(){const s=CT.state;T.ls.set(CS.key(LST),{cur:s.cur,magnet:s.magnet,stay:s.stay,lockAll:s.lockAll,magLast:this.magLast})}
  _redrawAll(){for(const p of this.panes)p.chart.invalidate()}
  useTool(id,keep){
    const st=CT.state;closeMenu();
    if(id.startsWith('cur:')){CT.set('cur',id.slice(4));CT.set('tool','cursor');this._tsSave()}
    else if(CT.TOOLS[id]||id==='eraser'||id==='zoomin')CT.set('tool',st.tool===id&&!keep?'cursor':id);
    const g=CT.GROUPS.find(x=>x.items.some(it=>it[1].includes(id)));
    if(g){this.grp[g.id]=id;T.ls.set(CS.key(LSG),this.grp)}
    for(const p of this.panes)if(p.layer.draft){p.layer.draft=null;p.layer.g=null;p.chart.invalidate()}
    this._toolsUI();
  }
  _toolsUI(){
    if(this.dead)return;
    const st=CT.state;
    for(const g of CT.GROUPS){
      const b=this.tb[g.id];let on,shown;
      if(g.id==='cursor'){on=st.tool==='cursor'||st.tool==='eraser';shown=st.tool==='eraser'?'eraser':'cur:'+st.cur}
      else{on=g.items.some(it=>it[1].includes(st.tool));shown=on?st.tool:this._gcur(g)}
      b.querySelector('.ic').innerHTML=CT.ICON[shown]||'';
      const hk=this.HK[shown];
      b.title=CT.labelOf(shown)+(hk?' (Alt+'+hk.toUpperCase()+')':'')+' · klik kanan / tahan: semua alat '+g.label.toLowerCase();
      b.classList.toggle('on',on);
    }
    const tb=this.tb;
    tb.measure.classList.toggle('on',st.tool==='measure');tb.zoomin.classList.toggle('on',st.tool==='zoomin');
    tb.magnet.classList.toggle('on',!!st.magnet);tb.magnet.classList.toggle('strong',st.magnet===2);
    tb.magnet.title='Magnet '+(st.magnet===2?'kuat':st.magnet===1?'lemah':'mati')+' — titik gambar menempel ke OHLC · tahan Ctrl (Mac: Cmd) saat menggambar = '+
      (st.magnet===2?'lepas magnet sementara':'titik presisi tepat di O/H/L/C candle')+' · tahan Shift = garis lurus · klik kanan: pilih mode';
    tb.stay.classList.toggle('on',!!st.stay);
    tb.lockAll.classList.toggle('on',!!st.lockAll);tb.lockAll.innerHTML=st.lockAll?CT.ICON.lockAll:CT.ICON.unlock;
    tb.lockAll.title=st.lockAll?'Semua gambar terkunci — klik untuk membuka':'Kunci semua gambar';
    tb.hideAll.classList.toggle('on',!!st.hideAll);tb.hideAll.innerHTML=st.hideAll?CT.ICON.eyeOff:CT.ICON.hideAll;
    tb.hideAll.title=st.hideAll?'Gambar disembunyikan — klik untuk menampilkan':'Sembunyikan semua gambar';
    this.root.dataset.tool=st.tool;
  }
  _fly(g,anchor){
    if(isOpen(anchor))return;
    const st=CT.state,box=h('div',{class:'ca-menu ca-fly'},h('div',{class:'ca-mt'},g.label));
    for(const [sub,ids] of g.items){
      if(g.items.length>1)box.append(h('div',{class:'ca-mh'},sub));
      for(const id of ids){
        const on=id.startsWith('cur:')?st.tool==='cursor'&&st.cur===id.slice(4):st.tool===id,hk=this.HK[id];
        box.append(h('button',{type:'button',class:'ca-mi'+(on?' on':''),onclick:()=>this.useTool(id,true)},
          h('span',{class:'ic',html:CT.ICON[id]||''}),h('span',{class:'l'},CT.labelOf(id)),hk?h('kbd',null,'Alt+'+hk.toUpperCase()):null));
      }
    }
    showMenu(box,anchor,'right');
  }
  _magFly(anchor){
    if(isOpen(anchor))return;
    const set=v=>{CT.set('magnet',v);if(v)this.magLast=v;this._tsSave()},m=CT.state.magnet;
    showMenu(menuList([{head:'Magnet OHLC'},{label:'Mati',on:!m,act:()=>set(0)},{label:'Magnet lemah',hint:'dekat OHLC',on:m===1,act:()=>set(1)},
      {label:'Magnet kuat',hint:'selalu OHLC',on:m===2,act:()=>set(2)},{sep:1},
      {note:'Tahan Ctrl (Mac: Cmd) saat menggambar: titik menempel tepat di O/H/L/C candle. Saat magnet kuat aktif, Ctrl = lepas magnet sementara.'},
      {note:'Tahan Shift: garis lurus (mendatar / tegak), geser gambar hanya mendatar / tegak.'}]),anchor,'right');
  }

  // ---------------------------------------------------------------- chart (pane): tambah, tutup, tata letak
  _addPane(cfg){const p=new Pane(this,cfg);this.panes.push(p);this.grid.append(p.el);return p}
  addPane(){
    if(this.panes.length>=MAXP){T.toast('Maksimal 4 chart','Tutup salah satu chart untuk menambah yang baru.','warn',2500);return}
    const a=this.activePane(),used=new Set(this.panes.map(p=>p.cfg.sym));
    const D=defSyms(),p=this._addPane({sym:D.find(s=>!used.has(s))||(a?a.cfg.sym:D[0]),tf:a?a.cfg.tf:'H1',type:'candles',log:false,inv:false,cmp:[],free:false});
    if(this.rp&&this.rp.picking)p.chart.picking=this.rp.sync;
    this.max=-1;this.ws.layout=nextLay(this.ws.layout,this.panes.length);
    this._layout();this.activate(p);p.load();this._wsSave();
  }
  removePane(p){
    if(this.panes.length<=1)return;
    const i=this.panes.indexOf(p);if(i<0)return;
    if(this.selPane===p){this.selPane=null;this._float(null)}
    p.destroy();this.panes.splice(i,1);
    if(this.rp&&this.rp.pane===p)this.rp.pane=this.panes[0];
    this.max=-1;this.ws.layout=nextLay(this.ws.layout,this.panes.length);
    this.act=Math.min(i<this.act?this.act-1:this.act,this.panes.length-1);
    this._layout();this.activate(this.panes[this.act],true);this.live.update();this._wsSave();
  }
  setLayout(id){
    const L=LAY[id];if(!L)return;
    while(this.panes.length<L[1]){
      const used=new Set(this.panes.map(p=>p.cfg.sym)),a=this.activePane();
      const D=defSyms(),p=this._addPane({sym:D.find(s=>!used.has(s))||D[0],tf:a?a.cfg.tf:'H1',type:'candles',log:false,inv:false,cmp:[],free:false});p.load();
    }
    while(this.panes.length>L[1]){const p=this.panes[this.panes.length-1];if(this.selPane===p){this.selPane=null;this._float(null)}if(this.rp&&this.rp.pane===p)this.rp.pane=this.panes[0];p.destroy();this.panes.pop()}
    this.ws.layout=id;this.max=-1;this.act=Math.min(this.act,this.panes.length-1);
    this._layout();this.activate(this.activePane(),true);this.live.update();this._wsSave();
  }
  _layout(){
    const n=this.panes.length;if(!LAY[this.ws.layout]||LAY[this.ws.layout][1]!==n)this.ws.layout=DEF_LAY[n];
    this.grid.className='ca-grid L'+this.ws.layout+(this.max>=0?' maxed':'');
    this.panes.forEach((p,i)=>{p.el.style.gridArea='p'+i;p.el.classList.toggle('maxi',this.max===i);p.title()});
    this.bAdd.disabled=n>=MAXP;this._tabs();
  }
  toggleMax(p){const i=this.panes.indexOf(p);if(i<0)return;this.max=this.max===i?-1:i;this._layout();this.activate(p)}
  _tabs(){
    if(this.dead)return;
    const t=this.tabs;t.classList.toggle('one',this.panes.length<2);
    t.replaceChildren(...this.panes.map((p,i)=>h('button',{type:'button',class:i===this.act?'on':'',onclick:()=>this.activate(p)},
      h('b',null,Cat.info(p.cfg.sym).sym),' ',CE.TF_LABEL[p.cfg.tf]||p.cfg.tf)));
  }
  activate(p,force){
    if(!p||this.dead)return;
    const i=this.panes.indexOf(p);if(i<0)return;
    const ch=i!==this.act;this.act=i;
    this.panes.forEach((q,k)=>q.el.classList.toggle('act',k===i&&this.panes.length>1));
    if(ch||force){this.ws.act=i;this._sync();this._tabs();this._storeUI();if(ch)this._wsSave(false)}
  }
  // ---------------------------------------------------------------- pair, timeframe, jenis chart
  setSym(p,sym){
    if(!p||!SID_RE.test(sym))return;
    for(const q of this.ws.sync.sym?this.panes:[p])if(q.cfg.sym!==sym){q.cfg.sym=sym;q.cfg.cmp=(q.cfg.cmp||[]).filter(x=>x!==sym);q.meta=null;q.load()}
    this.ws.recent=[sym,...this.ws.recent.filter(x=>x!==sym)].slice(0,12);
    this.live.update();this._sync();this._tabs();this._wsSave();
  }
  // aset menu lain ("US500", "Gold", "Bitcoin", "EURUSD") -> pair setara (peta katalog "uni") di chart aktif; ikut semua
  // chart bila sinkron pair aktif. load=false: riwayat belum dimuat (cukup ganti konfigurasi). final: beri tahu bila aset
  // tidak ada di katalog. true = sudah dibuka.
  _openAsset(name,load,final){
    const id=Cat.uni[String(name).toUpperCase()],p=this.activePane();
    if(!id||!SID_RE.test(id)||!p){
      if(final)T.toast(name+' belum ada di Chart','Pilih pair lain lewat tombol cari di kiri atas (atau ketik langsung di chart).','warn',6000);
      return false;
    }
    if(load){this.setSym(p,id);return true}
    for(const q of this.ws.sync.sym?this.panes:[p])if(q.cfg.sym!==id){q.cfg.sym=id;q.cfg.cmp=(q.cfg.cmp||[]).filter(x=>x!==id);q.meta=null}
    this.ws.recent=[id,...this.ws.recent.filter(x=>x!==id)].slice(0,12);
    this._sync();this._tabs();this._wsSave();
    return true;
  }
  setTF(p,tf){
    if(!p||!CE.TF_SEC[tf])return;
    for(const q of this.ws.sync.tf?this.panes:[p])if(q.cfg.tf!==tf){q.cfg.tf=tf;q.load()}
    this._sync();this._tabs();this._wsSave();
  }
  setType(p,t){p.cfg.type=t;p.chart.setType(t);this._sync();this._wsSave()}
  _quick(tf){
    const q=new Set(this.ws.quick);if(q.has(tf)){if(q.size>1)q.delete(tf)}else q.add(tf);
    this.ws.quick=CE.TF_ORDER.filter(x=>q.has(x));this._tfUI();this._wsSave();
  }
  _tfUI(){
    const p=this.activePane(),cur=p?p.cfg.tf:null;
    this.tfBox.replaceChildren(...CE.TF_ORDER.filter(tf=>this.ws.quick.includes(tf)||tf===cur).map(tf=>
      h('button',{type:'button',class:'ca-tf'+(tf===cur?' on':''),title:TF_NAME[tf],onclick:()=>this.setTF(this.activePane(),tf)},CE.TF_LABEL[tf])));
    this._fitTop();
  }
  // toolbar atas mengikuti chart aktif
  _sync(){
    if(this.dead)return;
    const p=this.activePane();if(!p)return;
    const x=Cat.info(p.cfg.sym);
    this.bSym.querySelector('b').textContent=x.sym;this.bSym.title=(x.desc?x.sym+' — '+x.desc:x.sym)+' · klik untuk ganti pair';
    this._tfUI();
    const ty=p.chart.type,seg=STYLES.some(s=>s[0]===ty),tn=(CE.TYPES.find(t=>t[0]===ty)||[0,''])[1];
    for(const b of this.stBox.children){const on=b.dataset.t===ty;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on?'true':'false')}
    // jenis di luar 5 tombol (mis. Baseline): ikon jenis itu tampil menyala di tombol menu
    this.bType.innerHTML=seg?IC.caret:(TYPE_IC[ty]||TYPE_IC.candles);this.bType.classList.toggle('on',!seg);
    this.bType.title=seg?'Semua jenis chart: Candle kosong, Garis tangga, Baseline, Kolom, High-Low, …':'Jenis chart: '+tn+' · klik untuk jenis lain';
    const cm=p.cfg.cmp||[];this.bCmp.classList.toggle('on',cm.length>0);
    this.bCmp.title=cm.length?'Dibandingkan dengan '+cm.map(id=>Cat.info(id).sym).join(', ')+' · klik untuk menambah / menghapus':
      'Bandingkan dengan pair lain: garis % di chart yang sama (maks. '+MAXC+')';
    const fr=!!p.chart.free;this.bFree.classList.toggle('on',fr);this.bFree.setAttribute('aria-pressed',fr?'true':'false');
    this.bFree.title=fr?'Pergerakan bebas AKTIF di chart ini — seret ke atas, bawah, kiri, kanan; harga tidak dipas-kan otomatis · dobel-klik sumbu harga = pas-kan ulang · klik untuk kembali ke skala otomatis':
      'Pergerakan bebas: seret chart ke segala arah (harga & waktu) seperti TradingView — skala harga otomatis dimatikan untuk chart ini';
    this.bFs.innerHTML=this.root.classList.contains('fs')?IC.fsx:IC.fs;
    this.bAdd.disabled=this.panes.length>=MAXP;
  }
  tfMenu(anchor,pane){
    if(isOpen(anchor))return;
    const p=pane||this.activePane();if(!p)return;
    const box=h('div',{class:'ca-menu ca-tfmenu'},h('div',{class:'ca-mt'},'Timeframe'));
    for(const [lab,tfs] of [['Menit',['M1','M3','M5','M15','M30']],['Jam',['H1','H2','H4','H6','H12']],['Hari ke atas',['D1','W1','MN']]]){
      box.append(h('div',{class:'ca-mh'},lab));
      for(const tf of tfs){
        const fav=this.ws.quick.includes(tf);
        const star=h('span',{class:'ca-mstar'+(fav?' on':''),title:'Tampilkan di toolbar (bar cepat)',html:fav?IC.starF:IC.star,onclick:e=>{
          e.stopPropagation();this._quick(tf);const on=this.ws.quick.includes(tf);star.classList.toggle('on',on);star.innerHTML=on?IC.starF:IC.star}});
        box.append(h('button',{type:'button',class:'ca-mi'+(p.cfg.tf===tf?' on':''),onclick:()=>{closeMenu();this.setTF(p,tf)}},
          h('span',{class:'ck'},p.cfg.tf===tf?'✓':''),h('span',{class:'l'},TF_NAME[tf]),h('kbd',null,CE.TF_LABEL[tf]),star));
      }
    }
    showMenu(box,anchor,'down');
  }
  typeMenu(anchor){
    if(isOpen(anchor))return;
    const p=this.activePane();if(!p)return;
    const n=(p.cfg.cmp||[]).length;
    showMenu(menuList([{head:'Jenis chart'},...CE.TYPES.map(([id,l])=>({label:l,icon:TYPE_IC[id],on:p.chart.type===id,act:()=>this.setType(p,id)})),
      {sep:1},{head:'Data & perbandingan'},{label:'Tabel data historis…',icon:IC.table,act:()=>this.history(p)},
      {label:'Bandingkan dengan pair lain…',icon:IC.cmp,hint:n+'/'+MAXC,dis:n>=MAXC,act:()=>this.openPicker(p,'',{cmp:true})},
      n?{label:'Hapus semua pembanding',danger:1,act:()=>this.delCmp(p)}:null]),anchor,'down');
  }
  // ---------------------------------------------------------------- Bandingkan (pengganti mode Overlay Overview)
  addCmp(p,id){
    if(!p||!SID_RE.test(id))return;
    const x=Cat.info(id),L=p.cfg.cmp||[];
    if(id===p.cfg.sym){T.toast('Pair yang sama',x.sym+' adalah pair utama chart ini — pilih pair lain untuk dibandingkan.','warn',3500);return}
    if(L.includes(id)){T.toast(x.sym+' sudah dibandingkan','Garisnya sudah tampil di chart ini.','info',2500);return}
    if(L.length>=MAXC){T.toast('Maksimal '+MAXC+' pembanding','Hapus salah satu pembanding (× di legenda) untuk menambah yang baru.','warn',3500);return}
    p.cfg.cmp=[...L,id];p.cmpSync();this.live.update();this._sync();this._wsSave();
  }
  delCmp(p,id){                                       // id kosong = hapus semua pembanding chart ini
    if(!p)return;
    p.cfg.cmp=id?(p.cfg.cmp||[]).filter(x=>x!==id):[];
    p.cmpSync();this.live.update();this._sync();this._wsSave();
  }
  // tombol Bandingkan: belum ada pembanding -> langsung pilih pair; sudah ada -> hapus satu / semua, tambah
  cmpMenu(anchor){
    if(isOpen(anchor))return;
    const p=this.activePane();if(!p)return;
    const L=p.cfg.cmp||[],cols=CE.cmpCols(this.theme);
    if(!L.length){this.openPicker(p,'',{cmp:true});return}
    showMenu(menuList([{head:'Dibandingkan dengan '+Cat.info(p.cfg.sym).sym},
      ...L.map((id,k)=>({label:'Hapus '+Cat.info(id).sym,icon:'<i class="ca-cmc" style="background:'+cols[k%cols.length]+'"></i>',act:()=>this.delCmp(p,id)})),
      {sep:1},{label:'Tambah pembanding…',icon:IC.plus,hint:L.length+'/'+MAXC,dis:L.length>=MAXC,act:()=>this.openPicker(p,'',{cmp:true})},
      {label:'Hapus semua pembanding',danger:1,act:()=>this.delCmp(p)}]),anchor,'down');
  }
  // ---------------------------------------------------------------- tabel data historis (pengganti mode Historical Overview)
  // Bar yang sudah dimuat chart, terbaru di atas. Replay: hanya sampai titik replay (tanpa bocoran masa depan). Bar yang
  // masih berjalan ditandai dan TIDAK ikut CSV: CSV = bar tertutup saja (waktu buka bar, UTC), siap untuk backtest.
  history(pane){
    const p=pane||this.activePane();if(!p||document.querySelector('.tm-modal.ca-histm'))return;
    const c=p.chart,tf=p.cfg.tf,n=c.lim+1,x=Cat.info(p.cfg.sym),tz=this.theme.tz,prec=c.prec,vol=c.hasVol;
    if(n<=0){T.toast('Data belum ada','Tunggu chart '+x.sym+' selesai dimuat.','warn',2500);return}
    const B=c.bars.slice(0,n),run=c.rpl==null&&CE.closeOf(B[n-1][0],tf)>Date.now()/1000,nc=run?n-1:n;
    const day=CE.TF_SEC[tf]>=86400,when=t=>{const s=CE.fmtDate(t,tz);return day?s.slice(0,11):s},f=v=>CE.fmtPrice(v,prec);
    const iso=t=>new Date(t*1000).toISOString().slice(0,19).replace('T',' ');
    const cells=(...k)=>k.map(([cls,txt])=>h('span',{class:cls},txt));
    const head=h('div',{class:'ca-hr hd'},...cells(['t','Waktu'],['o','Open'],['o','High'],['o','Low'],['c','Close'],['g','Perubahan']),vol?h('span',{class:'v'},'Volume'):null);
    const list=h('div',{class:'ca-hlist'},head);let shown=0;                 // judul kolom ikut menggulir (sticky)
    const more=()=>{
      const end=Math.min(n,shown+150),frag=document.createDocumentFragment();
      for(let k=shown;k<end;k++){
        const i=n-1-k,r=B[i],pr=i>0?B[i-1][4]:null,ch=pr?r[4]-pr:null,pc=pr?ch/pr*100:null,live=run&&i===n-1;
        const w=when(r[0]);                                   // tanggal & jam terpisah: HP menampilkannya dua baris
        frag.append(h('div',{class:'ca-hr'+(live?' run':'')},
          h('span',{class:'t'},h('span',null,w.slice(0,11)),w.length>11?h('span',{class:'hh'},w.slice(12)):null,live?h('small',null,'berjalan'):null),
          ...cells(['o',f(r[1])],['o',f(r[2])],['o',f(r[3])],['c',f(r[4])]),
          h('span',{class:'g '+(ch==null?'':ch>=0?'up':'dn')},ch==null?'—':[h('i',null,(ch>=0?'+':'')+f(ch)),h('em',null,(pc>=0?'+':'')+pc.toFixed(2)+'%')]),
          vol?h('span',{class:'v'},CE.fmtVol(r[5])):null));
      }
      list.append(frag);shown=end;
    };
    list.addEventListener('scroll',()=>{if(shown<n&&list.scrollTop+list.clientHeight>list.scrollHeight-300)more()});
    const csv=()=>{
      const rows=['time_utc,open,high,low,close,volume'];
      for(let i=0;i<nc;i++){const r=B[i];rows.push(iso(r[0])+','+r.slice(1,5).map(v=>v.toFixed(prec)).join(',')+','+(+r[5].toFixed(8)))}
      const name=(x.sym+'_'+tf+'_'+iso(B[0][0]).slice(0,10)+'_'+iso(B[nc-1][0]).slice(0,10)).replace(/[^\w.\-]+/g,'_')+'.csv';
      const a=h('a',{href:URL.createObjectURL(new Blob([rows.join('\n')+'\n'],{type:'text/csv'})),download:name});
      document.body.append(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},1500);
      T.toast('CSV diunduh',nc+' bar tertutup '+x.sym+' '+(CE.TF_LABEL[tf]||tf)+' · '+name,'ok',3500);
    };
    const tzl=(CE.TZS.find(z=>z[0]===tz)||[0,tz])[1];
    const info=h('div',{class:'ca-hinfo'},h('b',null,nc+' bar tertutup'+(run?' + 1 berjalan':'')),
      h('span',null,when(B[0][0])+' → '+when(B[n-1][0])+' · zona waktu: '+tzl),
      c.rpl!=null?h('span',{class:'ca-hrp'},'REPLAY · data sampai '+CE.fmtDate(c.rpl,tz)):null,
      h('span',{class:'mut'},'Riwayat lebih lama: geser chart ke kiri, lalu buka tabel lagi.'));
    const m=T.modal('DATA HISTORIS · '+x.sym+' · '+(CE.TF_LABEL[tf]||tf),h('div',{class:'ca-hist-b'+(vol?' vol':'')},info,list,
      h('div',{class:'ct-dact'},h('button',{class:'btn',disabled:nc<=0?true:null,title:'Bar tertutup saja (bar berjalan tidak ikut) · waktu buka bar dalam UTC',
        onclick:csv},'Unduh CSV'),h('span',{style:{flex:1}}),h('button',{class:'btn on',onclick:()=>m.close()},'Tutup'))),'ca-histm');
    more();
  }
  // pergerakan bebas per chart (ikut tersimpan di tata letak): seret ke segala arah, skala harga manual
  setFree(p,on){
    if(!p||this.dead)return;
    const c=p.chart;on=on==null?!c.free:!!on;
    c.setFree(on);p.cfg.free=on;p.view();this._wsSave();this._sync();
    T.toast(on?'Pergerakan bebas aktif':'Skala otomatis aktif',on?'Seret chart ke atas, bawah, kiri, kanan. Dobel-klik sumbu harga = pas-kan ulang harga.':
      'Harga kembali dipas-kan otomatis; chart digeser kiri/kanan.','info',3000);
  }
  scaleMenu(anchor){
    if(isOpen(anchor))return;
    const p=this.activePane();if(!p)return;const c=p.chart;
    showMenu(menuList([{head:'Skala harga'},
      {label:'Skala otomatis',hint:'dobel-klik sumbu harga',on:c.ps.auto&&!c.free,act:()=>c.free?this.setFree(p,false):c.setScale({auto:true})},
      {label:'Pergerakan bebas',hint:'geser harga & waktu',on:c.free,act:()=>this.setFree(p)},
      {label:'Logaritmik',on:c.ps.log,act:()=>{p.cfg.log=!c.ps.log;c.setScale({log:p.cfg.log});this._wsSave()}},
      {label:'Terbalik',on:c.ps.inv,act:()=>{p.cfg.inv=!c.ps.inv;c.setScale({inv:p.cfg.inv});this._wsSave()}},
      {sep:1},{label:'Ke bar terbaru',hint:'Home',act:()=>{c.toRealtime();p.view()}},{label:'Reset tampilan',hint:'Alt+R',act:()=>{c.resetView();p.view()}}]),anchor,'down');
  }
  layoutMenu(anchor){
    if(isOpen(anchor))return;
    const n=this.panes.length,box=h('div',{class:'ca-menu ca-laym'},h('div',{class:'ca-mt'},'Tata letak (maks. 4 chart)'));
    const grid=h('div',{class:'ca-lgrid'});
    for(const [id,k,lab] of LAYOUTS)grid.append(h('button',{type:'button',class:'ca-lo'+(this.ws.layout===id&&n===k?' on':''),title:lab,onclick:()=>{closeMenu();this.setLayout(id)}},
      h('span',{class:'ca-lic L'+id},...Array.from({length:k},(_,i)=>h('i',{style:{gridArea:'p'+i}})))));
    box.append(grid,h('div',{class:'ca-mh'},'Sinkron antar chart'));
    const tg=(k,label)=>{const b=h('button',{type:'button',class:'ca-mi'+(this.ws.sync[k]?' on':''),onclick:()=>{
      this.ws.sync[k]=!this.ws.sync[k];b.classList.toggle('on',this.ws.sync[k]);b.querySelector('.ck').textContent=this.ws.sync[k]?'✓':'';this._wsSave();
      if(k==='cross'&&!this.ws.sync.cross)for(const q of this.panes)q.chart.setCrossTime(null)}},h('span',{class:'ck'},this.ws.sync[k]?'✓':''),h('span',{class:'l'},label));return b};
    box.append(tg('cross','Crosshair (waktu)'),tg('sym','Pair'),tg('tf','Timeframe'));
    if(n<MAXP)box.append(h('i',{class:'ca-msep'}),h('button',{type:'button',class:'ca-mi',onclick:()=>{closeMenu();this.addPane()}},h('span',{class:'ck'}),h('span',{class:'ic',html:IC.plus}),h('span',{class:'l'},'Tambah chart')));
    showMenu(box,anchor,'down');
  }
  snapMenu(anchor){
    if(isOpen(anchor))return;
    const can=!!(navigator.clipboard&&window.ClipboardItem);
    showMenu(menuList([{head:'Gambar chart aktif'},{label:'Unduh PNG',icon:IC.dl,act:()=>this.snap(false)},can?{label:'Salin ke clipboard',icon:IC.copy,act:()=>this.snap(true)}:null]),anchor,'down');
  }
  snap(copy){
    const p=this.activePane();if(!p||!p.chart.bars.length)return;
    const x=Cat.info(p.cfg.sym),tf=CE.TF_LABEL[p.cfg.tf]||p.cfg.tf,cv=p.chart.snapshot(x.sym+' · '+tf+(x.desc?' · '+x.desc:''));
    const d=new Date(),fn=x.sym+'_'+tf+'_'+d.getFullYear()+p2(d.getMonth()+1)+p2(d.getDate())+'_'+p2(d.getHours())+p2(d.getMinutes())+'.png';
    cv.toBlob(async b=>{
      if(!b)return;
      if(copy){try{await navigator.clipboard.write([new ClipboardItem({'image/png':b})]);T.toast('Gambar chart disalin','Tempel (Ctrl+V) di aplikasi lain.','ok',2200);return}catch(e){}}
      const a=h('a',{href:URL.createObjectURL(b),download:fn});document.body.append(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},1500);
    },'image/png');
  }
  fullscreen(){
    this.autoFs=false;this.rpFs=false;                                   // pilihan pengguna mengalahkan mode otomatis (HP mendatar / replay)
    if(this.rp)this.rp.noFs=true;
    const on=!this.root.classList.contains('fs');this.root.classList.toggle('fs',on);
    const de=document.documentElement;
    if(on){if(de.requestFullscreen&&!document.fullscreenElement)de.requestFullscreen({navigationUI:'hide'}).then(()=>{this.fsApi=true}).catch(()=>{})}
    else{this.fsApi=false;if(document.fullscreenElement&&document.exitFullscreen)document.exitFullscreen().catch(()=>{})}
    this._sync();
  }

  // ---------------------------------------------------------------- realtime
  ticks(a){
    if(!Array.isArray(a)||this.dead)return;
    for(const it of a){
      if(!Array.isArray(it))continue;
      const [sid,tms,o,hh,l,c,v]=it;
      for(const p of this.panes){
        if(p.cfg.sym===sid&&p.chart.tick(tms,o,hh,l,c,v)===2)p.newBar();
        for(const s of p.chart.cmp)if(s.id===sid&&p.chart.cmpTick(s,tms,o,hh,l,c,v)===2)p.newBar();
      }
    }
  }
  liveChanged(){
    if(this.dead)return;
    const ok=this.live.ok;this.liveDot.className='ca-live '+(ok?'on':'off');
    this.liveDot.title=ok?'Realtime tersambung — harga bergerak per tick':'Realtime terputus — menyambung ulang… (chart tetap diperbarui berkala)';
    for(const p of this.panes)p.title();
  }
  cross(p,t){if(!this.ws.sync.cross)return;for(const q of this.panes)if(q!==p)q.chart.setCrossTime(t)}

  // ---------------------------------------------------------------- seleksi gambar + toolbar melayang
  onSelect(p,D){
    if(D){
      if(this.selPane&&this.selPane!==p){const o=this.selPane;this.selPane=p;o.layer.select(null)}
      this.selPane=p;this._float(p,D);
    }else if(this.selPane===p){this.selPane=null;this._float(null)}
  }
  _float(p,D){
    const f=this.flt;
    if(!p||!D||!CT.TOOLS[D.tool]){f.style.display='none';return}
    const L=p.layer,tl=CT.TOOLS[D.tool],S=Object.assign({},tl.def,D.s),props=tl.props||['c','w','d'];
    f.replaceChildren(h('span',{class:'ca-fl'},tl.label||D.tool));
    const col=(k,title)=>{
      const inp=h('input',{type:'color',value:CE.hexOf(S[k]||'#2962ff')});let before=null;
      const grab=()=>{if(!before)before=CS.clone(CS.pack(D))};
      inp.addEventListener('pointerdown',grab);inp.addEventListener('focus',grab);
      inp.addEventListener('input',()=>{grab();D.s=Object.assign({},D.s,{[k]:inp.value});L.store.touch(D)});
      inp.addEventListener('change',()=>{grab();L.store.commit(D,before);before=null});
      return h('label',{class:'ca-fc',title,style:{'--c':S[k]||'#2962ff'}},inp);
    };
    if(props.includes('c'))f.append(col('c','Warna garis'));
    if(props.includes('f'))f.append(col('f','Warna isi'));
    if(props.includes('tc'))f.append(col('tc','Warna teks'));
    if(props.includes('w')){const s=h('select',{title:'Tebal garis'});[1,2,3,4,6].forEach(v=>s.append(h('option',{value:v,selected:+S.w===v},v+' px')));
      s.onchange=()=>L.edit(X=>{X.s=Object.assign({},X.s,{w:+s.value})});f.append(s)}
    if(props.includes('d')){const s=h('select',{title:'Gaya garis'});[[0,'━━━'],[1,'╍╍╍'],[2,'┈┈┈'],[3,'─ · ─']].forEach(([v,l])=>s.append(h('option',{value:v,selected:+(S.d||0)===v},l)));
      s.onchange=()=>L.edit(X=>{X.s=Object.assign({},X.s,{d:+s.value})});f.append(s)}
    const tb=btn(CT.ICON.tpl,'Template '+(tl.label||D.tool)+': simpan setelan ini, pakai template tersimpan, jadikan bawaan',
      ()=>{if(CT.tplMenu)CT.tplMenu(tb,D,{layer:L})});
    f.append(...[h('i',{class:'ca-vs'}),
      btn(CT.ICON.gear,'Pengaturan gambar (dobel-klik gambar)',()=>CT.openProps(D,L)),tb,
      tl.edit?btn(IC.text,'Edit teks',()=>CT.editText(D,L)):null,
      btn(D.lock?CT.ICON.lockAll:CT.ICON.unlock,D.lock?'Buka kunci':'Kunci gambar',()=>L.edit(X=>{X.lock=!X.lock}),D.lock?'on':''),
      btn(D.hide?CT.ICON.eyeOff:CT.ICON.hideAll,D.hide?'Tampilkan':'Sembunyikan',()=>L.edit(X=>{X.hide=!X.hide}),D.hide?'on':''),
      btn(CT.ICON.clone,'Duplikat (Ctrl+C lalu Ctrl+V)',()=>L.clone()),
      btn(CT.ICON.front,'Bawa ke depan',()=>L.front()),btn(CT.ICON.back,'Kirim ke belakang',()=>L.back()),
      btn(CT.ICON.trash,'Hapus (Delete)',()=>L.remove(),'dng')].filter(Boolean));          // Element.append(null) menulis teks "null"
    if(f.parentNode!==p.el)p.el.append(f);
    f.style.display='flex';
  }
  // ---------------------------------------------------------------- undo / redo / salin / hapus
  _store(){const p=this.activePane();return p&&p.layer.store}
  undo(){const s=this._store();if(s&&!s.undoOne())T.toast('Undo','Tidak ada perubahan untuk dibatalkan.','info',1500)}
  redo(){const s=this._store();if(s&&!s.redoOne())T.toast('Redo','Tidak ada perubahan untuk diulang.','info',1500)}
  paste(){
    const p=this.activePane(),s=p&&p.layer.store;if(!s||!this.clip)return;
    const n=CS.clone(this.clip.D),tl=CT.TOOLS[n.tool];if(!tl)return;
    n.id=CS.newId();n.c=Date.now();delete n.z;delete n.lock;delete n.u;
    if(this.clip.sym===p.cfg.sym&&!tl.scr){const c=p.chart;n.pts=n.pts.map(q=>({t:c.tOfI(c.iOfT(q.t)+3),p:q.p}))}
    s.add(n);p.layer.select(n.id);
  }
  clearAll(p){
    const s=p&&p.layer.store;if(!s)return;
    const n=s.count(),x=Cat.info(p.cfg.sym);
    if(!n){T.toast('Tidak ada gambar',x.sym+' belum punya gambar.','info',2000);return}
    const m=T.modal('HAPUS SEMUA GAMBAR',h('div',{class:'ct-dlg'},
      h('p',null,'Hapus semua ',h('b',null,n+' gambar'),' pada ',h('b',null,x.sym),' (semua timeframe)?'),
      h('p',{class:'mut'},'Bisa dibatalkan dengan Undo (Ctrl+Z) selama halaman belum ditutup.'),
      h('div',{class:'ct-dact'},h('span',{style:{flex:1}}),h('button',{class:'btn',onclick:()=>m.close()},'Batal'),
        h('button',{class:'btn on',onclick:()=>{m.close();const k=s.clearAll();if(this.selPane===p)p.layer.select(null);T.toast('Gambar dihapus',k+' gambar '+x.sym+' dihapus.','ok',2500)}},'Hapus semua'))),'ca-cfm');
  }
  goTo(p,D){
    const c=p.chart,tl=CT.TOOLS[D.tool];this.activate(p);p.layer.select(D.id);
    if(!tl||tl.scr||!D.pts||!D.pts.length||!c.bars.length)return;
    const is=D.pts.map(q=>c.iOfT(q.t)),i0=Math.min(...is),i1=Math.max(...is);
    if(i1<c.iOf(0)||i0>c.iOf(c.pw)){c.rOff=c.pw*0.45/c.bs-c.lim+(i0+i1)/2-0.5;c._clamp();c._view()}
    c._autoOn();c.invalidate();p.view();                    // mode bebas: dipas-kan sekali, tetap bebas
  }
  objects(){
    const p=this.activePane(),s=p&&p.layer.store;if(!s||document.querySelector('.tm-modal.ca-objm'))return;
    const L=p.layer,c=p.chart,x=Cat.info(p.cfg.sym),list=h('div',{class:'ca-objs'}),cnt=h('span',{class:'mut'});
    const draw=()=>{
      const arr=s.list().slice().reverse();cnt.textContent=arr.length+' gambar';list.replaceChildren();
      if(!arr.length){list.append(h('div',{class:'mut ca-empty'},'Belum ada gambar pada '+x.sym+'.'));return}
      for(const D of arr){
        const tl=CT.TOOLS[D.tool],name=(tl?tl.label:D.tool)+(D.txt?' · '+String(D.txt).slice(0,40):'');
        const when=tl&&!tl.scr&&D.pts&&D.pts[0]?CE.fmtTime(D.pts[0].t,c.th.tz,c.tf):'posisi layar';
        const edit=fn=>()=>{const b=CS.clone(CS.pack(D));fn(D);s.commit(D,b)};
        list.append(h('div',{class:'ca-obj'+(L.sel===D.id?' on':'')+(D.hide?' hid':'')},
          h('span',{class:'ic',html:CT.ICON[D.tool]||''}),
          h('button',{type:'button',class:'ca-on',title:'Pilih & tampilkan di chart',onclick:()=>{this.goTo(p,D);draw()}},h('b',null,name),
            h('small',null,when+(D.tfh&&D.tfh.length?' · disembunyikan di '+D.tfh.length+' TF':''))),
          btn(D.hide?CT.ICON.eyeOff:CT.ICON.hideAll,D.hide?'Tampilkan':'Sembunyikan',edit(X=>{X.hide=!X.hide})),
          btn(D.lock?CT.ICON.lockAll:CT.ICON.unlock,D.lock?'Buka kunci':'Kunci',edit(X=>{X.lock=!X.lock})),
          btn(CT.ICON.trash,'Hapus',()=>{if(D.lock){T.toast('Gambar terkunci','Buka kunci dulu untuk menghapus.','warn',2000);return}s.del(D.id)},'dng')));
      }
    };
    draw();const un=s.on(k=>{if(k!=='live')draw()});
    const m=T.modal('OBJEK GAMBAR · '+x.sym,h('div',{class:'ct-dlg'},h('div',{class:'ca-objh'},cnt),list,
      h('div',{class:'mut ca-objf'},'Gambar disimpan per pair dan tampil di semua timeframe (atur per gambar: Pengaturan → Visibilitas).')),'ca-objm');
    onGone(m,un);
  }
  // ---------------------------------------------------------------- menu klik kanan
  ctx(p,e,pt){
    this.activate(p);
    const c=p.chart,L=p.layer,x=Cat.info(p.cfg.sym),items=[];
    const id=L._hitAny(pt,e.pointerType==='touch'?14:6);
    if(id){
      L.select(id);const D=L.selected();
      if(D)items.push({head:CT.labelOf(D.tool)},{label:'Pengaturan…',act:()=>CT.openProps(D,L)},
        {label:'Template…',icon:CT.ICON.tpl,act:()=>{if(CT.tplMenu)CT.tplMenu(null,D,{layer:L,xy:[e.clientX,e.clientY]})}},
        {label:D.lock?'Buka kunci':'Kunci',act:()=>L.edit(X=>{X.lock=!X.lock})},{label:'Duplikat',act:()=>L.clone()},
        {label:'Hapus',danger:1,act:()=>L.remove()},{sep:1});
    }
    if(c.bars.length&&pt.x<c.pw&&pt.y<c.ph){
      const price=c.fromY(pt.y),i=Math.max(0,Math.min(c.lim,Math.round(c.iOf(pt.x)))),t=c.tOfI(i),fp=CE.fmtPrice(price,c.prec);
      items.push({head:fp},
        {label:'Garis horizontal di '+fp,icon:CT.ICON.hline,act:()=>{const D=CT.newStyle({id:CS.newId(),tool:'hline',pts:[{t,p:price}],c:Date.now()},c.tf);L.store.add(D);L.select(D.id)}},
        {label:'Salin harga',icon:IC.copy,act:()=>copyText(fp)},
        {label:this.rp?'Replay dari bar ini':'Mulai replay dari bar ini',icon:IC.replay,act:()=>{this.rpPickMode();this.rpPick(p,i)}},{sep:1});
    }
    items.push({label:'Tabel data historis…',icon:IC.table,act:()=>this.history(p)},
      {label:'Bandingkan dengan pair lain…',icon:IC.cmp,dis:(p.cfg.cmp||[]).length>=MAXC,act:()=>this.openPicker(p,'',{cmp:true})},{sep:1},
      {label:'Reset tampilan',hint:'Alt+R',act:()=>{c.resetView();p.view()}},{label:'Skala otomatis',act:()=>c.free?this.setFree(p,false):c.setScale({auto:true})},
      {label:'Pergerakan bebas',on:c.free,act:()=>this.setFree(p)},
      {label:'Daftar objek gambar…',act:()=>this.objects()},{label:'Hapus semua gambar '+x.sym+'…',danger:1,act:()=>this.clearAll(p)},
      {sep:1},{label:'Template gambar…',icon:CT.ICON.tpl,act:()=>{if(T.CD)T.CD.manager({})}},
      {label:'Unduh / impor cadangan…',icon:CT.ICON.data,act:()=>{if(T.CD)T.CD.menu(this,this.bData)}},
      {sep:1},{label:'Pengaturan chart…',icon:CT.ICON.gear,act:()=>this.settings()});
    showMenu(menuList(items),null,null,[e.clientX,e.clientY]);
  }

  // ---------------------------------------------------------------- pemilih pair
  // o.cmp = mode Bandingkan: pair yang dipilih ditambahkan sebagai pembanding (bukan mengganti pair chart)
  openPicker(p,initial,o){
    if(!p||document.querySelector('.tm-modal.ca-pick'))return;
    const app=this,cmp=!!(o&&o.cmp);let tab=T.ls.get(CS.key(LSPT),'all'),rows=[],shown=0,sel=0,drawn={};
    if(!CLS.some(c=>c[0]===tab))tab='all';
    const inp=h('input',{class:'in ca-pq',placeholder:cmp?'Bandingkan dengan: BTC, EURUSD, XAU, emas, minyak…':'Cari pair: BTC, EURUSD, XAU, emas, minyak…',autocomplete:'off',spellcheck:'false'});
    inp.value=initial||'';
    const tabs=h('div',{class:'ca-ptabs'}),list=h('div',{class:'ca-plist'}),info=h('div',{class:'ca-pinfo'});
    const setTab=k=>{tab=k;T.ls.set(CS.key(LSPT),k);[...tabs.children].forEach(b=>b.classList.toggle('on',b.dataset.k===k));filter()};
    for(const [k,l] of CLS)tabs.append(h('button',{type:'button','data-k':k,class:k===tab?'on':'',onclick:()=>{setTab(k);inp.focus()}},l));
    const choose=x=>{m.close();if(cmp)app.addCmp(p,x.id);else app.setSym(p,x.id)};
    const row=(x,i)=>{
      const fav=app.ws.fav.includes(x.id),n=drawn[x.id]||0;
      const star=h('button',{type:'button',class:'ca-star'+(fav?' on':''),title:fav?'Hapus dari favorit':'Tambah ke favorit',html:fav?IC.starF:IC.star,onclick:e=>{
        e.stopPropagation();app.toggleFav(x.id);const on=app.ws.fav.includes(x.id);star.classList.toggle('on',on);star.innerHTML=on?IC.starF:IC.star}});
      return h('div',{class:'ca-pr'+(i===sel?' sel':'')+(x.id===p.cfg.sym||cmp&&(p.cfg.cmp||[]).includes(x.id)?' cur':''),'data-i':i,onclick:()=>choose(x)},star,
        h('b',null,x.sym),h('span',{class:'d'},x.desc),n?h('span',{class:'ca-dn',title:n+' gambar tersimpan'},'✎ '+n):h('span'),
        kindTag(x.kind),h('span',{class:'c'},CLS_L[x.cls]||x.cls||''),h('span',{class:'s'},SRC_S[x.src]||x.src||''));
    };
    const more=()=>{const end=Math.min(rows.length,shown+120),frag=document.createDocumentFragment();for(let i=shown;i<end;i++)frag.append(row(rows[i],i));list.append(frag);shown=end};
    const mark=()=>{list.querySelectorAll('.ca-pr.sel').forEach(r=>r.classList.remove('sel'));const r=list.querySelector('.ca-pr[data-i="'+sel+'"]');if(r){r.classList.add('sel');r.scrollIntoView({block:'nearest'})}};
    function filter(){
      const s=inp.value.trim().toLowerCase(),toks=s.split(/\s+/).filter(Boolean),nq=s.replace(/[\s\/\-_:.]/g,'');
      let src;
      if(tab==='fav')src=app.ws.fav.map(id=>Cat.info(id));
      else if(tab==='drawn')src=[...Cat.list.filter(x=>drawn[x.id]),...Object.keys(drawn).filter(id=>!Cat.by.has(id)).map(id=>Cat.info(id))];
      else if(tab!=='all')src=Cat.list.filter(x=>x.cls===tab);
      else src=Cat.list;
      let out;
      if(!toks.length){
        out=src;
        if(tab==='all'&&app.ws.recent.length){const R=app.ws.recent.map(id=>Cat.info(id)),ids=new Set(app.ws.recent);out=[...R,...src.filter(x=>!ids.has(x.id))]}
      }else{
        const sc=[];
        for(const x of src){
          const q=x.q||(x.sym+' '+x.id).toLowerCase(),cs=x.sym.toLowerCase();
          const hit=toks.every(t=>q.includes(t)||(ALIAS[t]&&q.includes(ALIAS[t])))||(nq.length>1&&cs.replace(/[\/\-_.]/g,'').includes(nq));
          if(!hit)continue;
          const r=cs===nq||cs===s?0:cs.startsWith(nq)||cs.startsWith(s)?1:cs.includes(nq)?2:3;
          sc.push([r,x.k==null?1e9:x.k,x]);
        }
        sc.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);out=sc.map(z=>z[2]);
      }
      rows=out;shown=0;sel=0;list.replaceChildren();list.scrollTop=0;more();
      info.textContent=(Cat.ok?rows.length+' pair':'Memuat daftar pair…')+(tab==='drawn'&&!Object.keys(drawn).length?' · belum ada pair yang digambar':'')+
        (cmp?' · ↑↓ pilih · Enter bandingkan (garis %) · ☆ favorit':' · ↑↓ pilih · Enter buka · ☆ favorit');
      if(Cat.ok&&!rows.length)list.append(h('div',{class:'ca-empty mut'},s?'Tidak ada pair yang cocok dengan "'+s+'".':tab==='fav'?'Belum ada favorit — klik ☆ pada pair.':'Kosong.'));
    }
    list.addEventListener('scroll',()=>{if(shown<rows.length&&list.scrollTop+list.clientHeight>list.scrollHeight-240)more()});
    inp.addEventListener('input',filter);
    inp.addEventListener('keydown',e=>{
      if(e.key==='ArrowDown'){e.preventDefault();sel=Math.min(rows.length-1,sel+1);if(sel>=shown)more();mark()}
      else if(e.key==='ArrowUp'){e.preventDefault();sel=Math.max(0,sel-1);mark()}
      else if(e.key==='Enter'){e.preventDefault();if(rows[sel])choose(rows[sel])}
      else if(e.key==='Tab'){e.preventDefault();const i=CLS.findIndex(c=>c[0]===tab);setTab(CLS[(i+(e.shiftKey?CLS.length-1:1))%CLS.length][0])}
    });
    const m=T.modal((cmp?'BANDINGKAN DENGAN · ':'PILIH PAIR · ')+(Cat.info(p.cfg.sym).sym),h('div',{class:'ca-pick-b'},inp,tabs,list,info),'ca-pick');
    inp.focus();inp.setSelectionRange(inp.value.length,inp.value.length);      // langsung: ketikan berikutnya tidak hilang
    filter();
    Cat.load().then(()=>{if(m.wrap.isConnected)filter()}).catch(e=>{if(m.wrap.isConnected){list.replaceChildren(h('div',{class:'msg err'},'Daftar pair gagal dimuat: '+e.message))}});
    CS.get('chart/drawn').then(d=>{drawn=(d&&d.counts)||{};if(m.wrap.isConnected)filter()}).catch(()=>{});
  }
  toggleFav(id){const f=this.ws.fav;const i=f.indexOf(id);if(i>=0)f.splice(i,1);else f.push(id);this._wsSave()}

  // ---------------------------------------------------------------- pengaturan tampilan (tema)
  setTheme(th){this.theme=th;this.ws.th=th;for(const p of this.panes)p.chart.setTheme(th);this._rpBar();this._wsSave()}
  settings(){
    if(document.querySelector('.tm-modal.ca-setm'))return;
    const app=this,body=h('div',{class:'ct-dlg ca-set'});let tab='0';
    const render=()=>{
      const th=Object.assign({},app.theme);
      const set=(k,v)=>{th[k]=v;app.setTheme(Object.assign({},th))};
      const row=(label,...ctl)=>h('label',{class:'ct-row'},h('span',null,label),h('span',{class:'ca-ctl'},...ctl));
      const col=(k,fn)=>{const i=h('input',{type:'color',class:'ct-col',value:CE.hexOf(th[k]||'#000000')});i.addEventListener('input',()=>fn?fn(i.value):set(k,i.value));return i};
      const colA=k=>{const i=h('input',{type:'color',class:'ct-col',value:CE.hexOf(th[k]||'#ffffff')}),r=h('input',{type:'range',min:'0',max:'1',step:'0.01',value:String(CE.alphaOf(th[k]))});
        const u=()=>set(k,CE.rgba(i.value,+r.value));i.addEventListener('input',u);r.addEventListener('input',u);return [i,r]};
      const chk=k=>{const c=h('input',{type:'checkbox'});c.checked=!!th[k];c.onchange=()=>set(k,c.checked);return c};
      const sel=(k,opts,num)=>{const s=h('select');for(const [v,l] of opts)s.append(h('option',{value:v,selected:String(th[k])===String(v)},l));s.onchange=()=>set(k,num?+s.value:s.value);return s};
      // warna badan candle: border & sumbu ikut berubah bila sebelumnya sama (praktis untuk ganti warna sekali klik)
      const refs={};
      const bodyCol=(k,kb,kw)=>col(k,v=>{const o=CE.hexOf(th[k]);th[k]=v;for(const x of [kb,kw])if(CE.hexOf(th[x])===o){th[x]=v;if(refs[x])refs[x].value=v}app.setTheme(Object.assign({},th))});
      // --- tema siap pakai
      const pre=h('div',{class:'ca-thm'});
      for(const [id,t] of Object.entries(CE.THEMES)){
        pre.append(h('button',{type:'button',class:'ca-th'+(app.ws.thName===id?' on':''),onclick:()=>{app.ws.thName=id;app.setTheme(Object.assign({},CE.THEMES[id],{tz:th.tz}));render()}},
          h('span',{class:'ca-thp',style:{background:t.grad?'linear-gradient(180deg,'+t.bg+','+t.bg2+')':t.bg}},h('i',{style:{background:t.up}}),h('i',{style:{background:t.dn}}),h('i',{style:{background:t.up}})),
          h('span',null,t.name||id)));
      }
      const tThm=h('div',{class:'ct-tab'},pre,h('p',{class:'mut'},'Tema mengganti semua warna; ubah detail di tab lain. Pengaturan berlaku untuk semua chart & tersimpan di server.'));
      const upB=col('upB'),dnB=col('dnB'),upW=col('upW'),dnW=col('dnW');refs.upB=upB;refs.dnB=dnB;refs.upW=upW;refs.dnW=dnW;
      const tCan=h('div',{class:'ct-tab'},
        row('Badan candle naik / turun',chk('body'),bodyCol('up','upB','upW'),bodyCol('dn','dnB','dnW')),
        row('Garis tepi naik / turun',chk('border'),upB,dnB),
        row('Sumbu (wick) naik / turun',chk('wick'),upW,dnW),
        row('Garis / area: warna & tebal',col('line'),sel('lineW',[[1,'1 px'],[2,'2 px'],[3,'3 px'],[4,'4 px']],1)),
        row('Volume (bawah chart)',chk('vol'),sel('volA',[[0.15,'15%'],[0.25,'25%'],[0.35,'35%'],[0.5,'50%'],[0.7,'70%']],1)));
      const tBg=h('div',{class:'ct-tab'},
        row('Latar',col('bg')),
        row('Gradasi latar (atas → bawah)',chk('grad'),col('bg2')),
        row('Grid vertikal / horizontal',chk('gridV'),chk('gridH')),
        row('Warna grid',...colA('grid')),
        row('Garis sumbu',...colA('axis')),
        row('Teks & ukuran',col('text'),sel('fs',[9,10,11,12,13,14,16].map(v=>[v,v+' px']),1)),
        row('Crosshair',col('cross'),sel('crossStyle',[['dash','Putus-putus'],['dot','Titik-titik'],['solid','Utuh']])),
        row('Tanda air (nama pair)',chk('wm'),...colA('wmC')),
        row('Warna seleksi gambar',col('sel')));
      const tSc=h('div',{class:'ct-tab'},
        row('Zona waktu',sel('tz',CE.TZS)),
        row('Garis harga terakhir',chk('lastLine')),
        row('Hitung mundur penutupan bar',chk('countdown')),
        row('Legenda OHLC',chk('legend')));
      const tabsDef=[['Tema',tThm],['Candle',tCan],['Latar & grid',tBg],['Skala & waktu',tSc]];
      const bar=T.tabs(tabsDef.map((t,i)=>({id:String(i),label:t[0]})),tab,id=>{tab=id;tabsDef.forEach((t,i)=>t[1].style.display=String(i)===id?'':'none')},'sm');
      tabsDef.forEach((t,i)=>t[1].style.display=String(i)===tab?'':'none');
      body.replaceChildren(bar,...tabsDef.map(t=>t[1]),h('div',{class:'ct-dact'},
        h('button',{class:'btn',title:'Kembalikan semua warna ke tema '+((CE.THEMES[app.ws.thName]||{}).name||''),onclick:()=>{app.setTheme(Object.assign({},CE.THEMES[app.ws.thName]||CE.defaultTheme(),{tz:th.tz}));render()}},'Reset tema'),
        h('span',{style:{flex:1}}),h('button',{class:'btn on',onclick:()=>m.close()},'Selesai')));
    };
    render();
    const m=T.modal('PENGATURAN CHART',body,'ca-setm');
  }

  // ---------------------------------------------------------------- bar replay
  _rpBuild(){
    const E=this.rpEl={
      tag:h('span',{class:'ca-rtag'},h('span',{class:'ic',html:IC.replay}),'REPLAY'),
      hint:h('span',{class:'ca-rhint'},h('span',{class:'lg'},'Klik bar pada chart sebagai titik mulai — atau pilih tanggal:'),
        h('span',{class:'sm'},'Ketuk bar untuk mulai, atau tanggal:'),h('span',{class:'xs'},'Ketuk bar, atau tanggal:')),
      date:h('input',{type:'datetime-local',class:'in ca-rdate',title:'Mulai replay dari tanggal & jam ini (zona waktu chart)'}),
      pick:btn(IC.pick,'Pilih titik mulai baru',()=>this.rpPickMode()),
      back:btn(IC.back,'Mundur 1 bar (Shift+←)',()=>{this.rpPause();this.rpStep(-1)}),
      play:btn(IC.play,'Putar / jeda (Shift+↓)',()=>this.rp&&this.rp.play?this.rpPause():this.rpPlay()),
      fwd:btn(IC.fwd,'Maju 1 bar (Shift+→)',()=>{this.rpPause();this.rpStep(1)}),
      speed:h('select',{class:'ca-rsp',title:'Kecepatan putar (bar per detik)'}),
      sync:h('label',{class:'ca-rsync',title:'Semua chart di layar ikut replay pada waktu yang sama'},h('input',{type:'checkbox'}),
        h('span',{class:'lg'},'Semua chart'),h('span',{class:'sm'},'Semua')),
      time:h('span',{class:'ca-rtime'}),
      exit:h('button',{type:'button',class:'ca-b ca-wide ca-rx',title:'Keluar dari replay (kembali ke realtime)',onclick:()=>this.rpExit()},h('span',{class:'ic',html:IC.x}),h('span',{class:'l'},'Keluar')),
    };
    for(const [v,l] of [[0.5,'0,5×'],[1,'1×'],[2,'2×'],[3,'3×'],[5,'5×'],[10,'10×']])E.speed.append(h('option',{value:v},l));
    E.speed.onchange=()=>{const v=+E.speed.value;this.ws.rpSpeed=v;this._wsSave(false);if(this.rp){this.rp.speed=v;if(this.rp.play)this.rpPlay()}};
    E.date.onchange=()=>{const t=CT.parseDate(E.date.value,this.theme.tz);if(t!=null&&this.rp)this.rpTo(t)};
    const cb=E.sync.querySelector('input');cb.onchange=()=>{this.ws.rpSync=cb.checked;this._wsSave(false);this.rpSyncSet(cb.checked)};
    this.rbar.append(E.tag,E.hint,E.date,E.pick,E.back,E.play,E.fwd,E.speed,E.sync,E.time,h('span',{class:'ca-sp'}),E.exit);
  }
  _rpBar(){
    const r=this.rp,E=this.rpEl;if(!E)return;
    this.rbar.style.display=r?'flex':'none';this.bReplay.classList.toggle('on',!!r);this.root.classList.toggle('rp',!!r);
    if(!r)return;
    const picking=r.end==null||r.picking;
    this.rbar.classList.toggle('pk',picking);
    E.hint.style.display=picking?'':'none';E.pick.style.display=picking?'none':'';
    for(const k of ['back','play','fwd','speed','time'])E[k].style.display=picking?'none':'';
    E.speed.value=String(r.speed);E.sync.querySelector('input').checked=r.sync;
    E.play.innerHTML=r.play?IC.pause:IC.play;E.play.classList.toggle('on',r.play);
    if(!picking){const d=r.pane.chart,lb=d.lastBar();E.time.replaceChildren(...(lb?[h('span',{class:'lb'},'Bar '),CE.fmtTime(lb[0],this.theme.tz,d.tf)]:['—']))}
    if(!r.room){r.room=1;requestAnimationFrame(()=>{if(this.rp===r){r.room=0;this._rpRoom()}})}
    if(r.end!=null&&document.activeElement!==E.date)E.date.value=dtLocal(r.end,this.theme.tz);
  }
  rpFor(p){const r=this.rp;return r&&r.end!=null&&(r.sync||r.pane===p)?r.end:null}
  _rpPanes(){const r=this.rp;if(!r)return [];return r.sync?this.panes.slice():this.panes.filter(p=>p===r.pane)}
  rpToggle(){if(this.rp)this.rpExit();else this.rpPickMode()}
  rpPickMode(){
    const p=this.activePane();if(!p)return;
    if(!p.chart.bars.length){T.toast('Replay','Tunggu data chart selesai dimuat.','warn',2500);return}
    if(!this.rp)this.rp={end:null,play:false,speed:this.ws.rpSpeed||1,sync:this.ws.rpSync!==false,pane:p,timer:0,picking:true};
    this.rpPause();this.rp.picking=true;
    for(const q of this.panes)q.chart.picking=this.rp.sync||q===this.rp.pane;
    CT.set('tool','cursor');this._rpBar();
  }
  // HP kecil tegak (mis. 320×568, 4 chart): header terminal + toolbar + bilah replay menyisakan chart terlalu pendek untuk
  // memilih bar -> replay otomatis layar penuh, kembali normal saat keluar replay. Tombol layar penuh tetap bisa dipakai.
  _rpRoom(){
    const p=this.activePane();if(this.dead||!this.rp||this.rp.noFs||!p||this.root.classList.contains('fs'))return;
    if(p.el.clientHeight<120){this.root.classList.add('fs');this.rpFs=true;this._sync()}
  }
  rpPick(p,i){
    const r=this.rp;if(!r||!r.picking)return;
    const c=p.chart;let end=c.closedEnd(i);if(end==null)return;
    if(end>Date.now()/1000){end=c.closedEnd(i-1);if(end==null)return}       // bar berjalan belum tutup: mulai dari bar sebelumnya
    r.pane=p;this.activate(p);this.rpTo(end);
  }
  async rpTo(end){
    const r=this.rp;if(!r)return;
    r.end=Math.min(end,Date.now()/1000);r.picking=false;
    for(const q of this.panes)q.chart.picking=false;
    if(!this.panes.includes(r.pane))r.pane=this.activePane();
    this.rpPause();this._rpBar();
    await Promise.all(this._rpPanes().map(q=>{
      if(q.covers(r.end)){q.chart.setReplay(r.end);q.chart.toRealtime();q.title();q.view();q.chart.checkLoad();return null}
      return q.load();
    }));
    if(this.rp===r)this._rpBar();
  }
  rpStep(dir){
    const r=this.rp;if(!r||r.end==null||r.picking)return false;
    const d=r.pane.chart,e=dir>0?d.replayNext():d.replayPrev();
    if(e==null){
      if(dir>0&&!d.tail){r.pane.forward();return true}                     // jendela data berikutnya sedang dimuat
      if(dir>0){this.rpPause();T.toast('Replay sampai ujung','Sudah di bar terakhir yang sudah tutup. Klik "Keluar" untuk kembali ke realtime.','info',3500)}
      return false;
    }
    r.end=e;
    for(const q of this._rpPanes()){q.chart.setReplay(e);q.chart.checkLoad()}
    this._rpBar();return true;
  }
  rpPlay(){
    const r=this.rp;if(!r||r.end==null||r.picking)return;
    clearInterval(r.timer);r.play=true;
    r.timer=setInterval(()=>{if(this.dead||this.rp!==r)return clearInterval(r.timer);if(!this.rpStep(1))this.rpPause()},Math.max(60,1000/r.speed));
    this._rpBar();
  }
  rpPause(){const r=this.rp;if(!r)return;clearInterval(r.timer);r.timer=0;if(r.play){r.play=false;this._rpBar()}}
  rpSyncSet(on){
    const r=this.rp;if(!r)return;r.sync=on;
    if(r.picking||r.end==null){for(const q of this.panes)q.chart.picking=on||q===r.pane;return}
    for(const q of this.panes){
      if(q===r.pane)continue;
      if(on){if(q.covers(r.end)){q.chart.setReplay(r.end);q.chart.toRealtime()}else q.load()}
      else{q.chart.setReplay(null);if(!q.chart.tail)q.load()}
      q.title();
    }
  }
  rpExit(){
    const r=this.rp;if(!r)return;
    clearInterval(r.timer);this.rp=null;
    for(const p of this.panes){
      p.chart.picking=false;
      if(p.chart.rpl!=null||!p.chart.tail){p.chart.setReplay(null);if(!p.chart.tail)p.load();else{p.chart.toRealtime();p.view()}}
      p.title();
    }
    this._rpBar();
    if(this.rpFs){this.rpFs=false;if(this.root.classList.contains('fs')&&!this.autoFs&&!this.fsApi){this.root.classList.remove('fs');this._sync()}}
  }

  // ---------------------------------------------------------------- simpan (gambar + workspace)
  async save(){
    this._wsFlush();
    const st=CS.mgr.status();
    if(!st.pending&&!st.saving){this._storeUI();T.toast('Semua gambar sudah tersimpan','Tidak ada perubahan baru.','ok',1800);return}
    this.bSave.classList.add('busy');
    const nt=CS.tpl.pending();
    try{
      const r=await CS.mgr.saveAll();
      if(r.failed)T.toast('Gagal menyimpan',(r.error||'server tidak merespons')+' — perubahan aman di browser dan bisa dikirim ulang.','err',5000);
      else T.toast('Tersimpan',([r.n?'Gambar '+r.n+' pair':null,nt?nt+' template':null].filter(Boolean).join(' & ')||'Semua perubahan')+' tersimpan di database.','ok',1800);
    }finally{this.bSave.classList.remove('busy');this._storeUI()}
  }
  // kirim semua yang belum tersimpan (gambar, template, workspace) dan tunggu selesai — dipakai sebelum unduh/impor cadangan
  async flushWs(){clearTimeout(this.wsT);if(this.wsDirty)await this._wsPush()}
  async flushAll(){const w=this.flushWs(),r=await CS.mgr.saveAll();await w;this._storeUI();return r}
  _storeUI(){
    if(this.dead)return;
    const st=CS.mgr.status(),el=this.saveSt;let txt,cls;
    if(st.saving){txt='Menyimpan…';cls='busy'}
    else if(st.pending&&st.err){txt='Gagal · '+st.pending;cls='err'}
    else if(st.pending){txt=st.auto?'Menyimpan…':st.pending+' belum disimpan';cls=st.auto?'busy':'warn'}
    else{txt=st.savedAt?'Tersimpan '+ago(st.savedAt):'Tersimpan';cls='ok'}
    const grew=el.textContent.length!==txt.length;el.textContent=txt;el.className='ca-sst '+cls;if(grew)this._fitTop();
    el.title=st.err&&st.pending?'Gagal: '+st.err+' — perubahan aman di browser'+(st.auto?' & dicoba lagi otomatis':'; tekan SAVE untuk mengirim ulang'):
      st.pending?st.pending+' perubahan menunggu dikirim ke database':'Semua gambar tersimpan di database server';
    this.bSave.classList.toggle('hot',st.pending>0);this.cbAuto.checked=st.auto;
    const s=this._store();this.bUndo.disabled=!(s&&s.undo.length);this.bRedo.disabled=!(s&&s.redo.length);
  }
  _wsSave(remote=true){
    if(this.dead)return;
    const w=this.ws;
    w.panes=this.panes.map(p=>({sym:p.cfg.sym,tf:p.cfg.tf,type:p.cfg.type||'candles',log:!!p.cfg.log,inv:!!p.cfg.inv,cmp:(p.cfg.cmp||[]).slice(),free:!!p.cfg.free}));w.act=this.act;
    if(remote){w.u=Math.max(Date.now(),(w.u||0)+1);this.wsDirty=true;clearTimeout(this.wsT);this.wsT=setTimeout(()=>this._wsPush(),1500)}
    T.ls.set(CS.key(LSW),w);
  }
  async _wsPush(keep){
    if(!this.wsDirty)return;
    const w=this.ws,u=w.u;
    try{await CS.post('/api/chart/workspace',{k:'main',ws:w,u},keep);if(this.ws.u===u)this.wsDirty=false}catch(e){}   // dicoba lagi pada perubahan / SAVE berikutnya
  }
  _wsFlush(keep){clearTimeout(this.wsT);if(this.wsDirty)this._wsPush(keep)}
  // workspace dari server (perangkat lain) dipakai bila lebih baru dari salinan browser ini
  _wsRemote(){
    CS.get('chart/workspace',{k:'main'}).then(d=>{
      if(this.dead||!d)return;
      const ru=+d.u||0,lu=+this.ws.u||0;
      if(d.ws&&ru>lu){const w=wsClean(d.ws),moved=wsRemap(w);this._applyWs(w,ru);if(moved)this._wsSave()}
      else if(lu>ru){this.wsDirty=true;this._wsPush()}
    }).catch(()=>{});
  }
  // katalog tiba / berganti mode (spot <-> futures): ID lama di chart, favorit & riwayat -> pasangan setara
  _remap(load){
    if(!Cat.ok||this.dead)return false;
    let ch=wsRemap(this.ws);
    for(const p of this.panes){
      const id=Cat.remap(p.cfg.sym),cm=[...new Set((p.cfg.cmp||[]).map(x=>Cat.remap(x)))].filter(x=>x!==id),cmCh=cm.join()!==(p.cfg.cmp||[]).join();
      if(cmCh){p.cfg.cmp=cm;ch=true}
      if(id!==p.cfg.sym){p.cfg.sym=id;p.meta=null;ch=true;if(load)p.load()}
      else if(cmCh&&load)p.cmpSync();
    }
    if(ch){this.live.update();this._wsSave()}
    return ch;
  }
  _applyWs(w,u){
    const cur=JSON.stringify(this.panes.map(p=>p.cfg)),same=JSON.stringify(w.panes)===cur&&w.layout===this.ws.layout;
    w.u=u;
    if(same){this.ws=w;this.theme=themeOf(w);for(const p of this.panes)p.chart.setTheme(this.theme)}
    else{
      this.rpExit();this.selPane=null;this._float(null);
      for(const p of this.panes)p.destroy();this.panes=[];this.grid.replaceChildren();
      this.ws=w;this.theme=themeOf(w);this.max=-1;
      for(const cfg of w.panes)this._addPane(Object.assign({},cfg));
      this.act=Math.min(w.act,this.panes.length-1);this._layout();this.activate(this.panes[this.act],true);
      for(const p of this.panes)if(this.waitCat)p.chart.message('Memuat daftar pair…','load');else p.load();
    }
    T.ls.set(CS.key(LSW),this.ws);this._toolsVis();this._sync();this.live.update();
  }

  // ---------------------------------------------------------------- timer & keyboard
  _timers(){
    const iv=(ms,fn)=>{const id=setInterval(()=>{if(!this.dead)fn()},ms);this.off.push(()=>clearInterval(id))};
    iv(1000,()=>{for(const p of this.panes)p.chart.tickClock()});                 // hitung mundur penutupan bar
    iv(5000,()=>this._storeUI());
    iv(30000,()=>{if(!document.hidden)this._syncStores()});                     // gambar dari perangkat lain
    iv(20000,()=>{                                                               // cadangan bila tick realtime tidak datang
      if(document.hidden)return;
      for(const p of this.panes){const c=p.chart;if(c.tail&&c.bars.length&&!c.loading&&Date.now()-c.lastTick>30000)p.resync()}
    });
    const vis=()=>{if(!document.hidden&&!this.dead){for(const p of this.panes)if(p.chart.tail)p.resync();this._syncStores()}};
    document.addEventListener('visibilitychange',vis);this.off.push(()=>document.removeEventListener('visibilitychange',vis));
    const fsc=()=>{if(!document.fullscreenElement&&this.fsApi&&this.root.classList.contains('fs')){this.fsApi=false;this.root.classList.remove('fs');this._sync()}};
    document.addEventListener('fullscreenchange',fsc);this.off.push(()=>document.removeEventListener('fullscreenchange',fsc));
    // ukuran menu berubah (jendela, zoom browser, layar penuh, sidebar) -> toolbar dipadatkan ulang, tombol gulir alat diperbarui
    let lw=-1,raf=0;
    const ro=new ResizeObserver(()=>{cancelAnimationFrame(raf);raf=requestAnimationFrame(()=>{
      if(this.dead)return;const w=this.root.clientWidth;if(w!==lw){lw=w;this._fitTop()}this._tscUpd()})});
    ro.observe(this.root);ro.observe(this.tools);this.off.push(()=>{cancelAnimationFrame(raf);ro.disconnect()});
    // HP mendatar: header terminal memakan hampir seluruh tinggi layar -> chart otomatis layar penuh (menutupi header, tidak
    // mengubahnya). Diputar tegak lagi -> kembali normal. Tombol layar penuh tetap bisa dipakai untuk keluar/masuk.
    const mq=matchMedia('(max-height:520px) and (orientation:landscape) and (pointer:coarse)');
    const land=()=>{
      if(this.dead)return;const fs=this.root.classList.contains('fs');
      if(mq.matches&&!fs){this.root.classList.add('fs');this.autoFs=true;this._sync()}
      else if(!mq.matches&&this.autoFs){this.autoFs=false;if(fs&&!this.fsApi)this.root.classList.remove('fs');this._sync()}
    };
    mq.addEventListener('change',land);this.off.push(()=>mq.removeEventListener('change',land));land();
    this.off.push(CS.mgr.on((s,kind)=>{if(kind!=='live')this._storeUI()}));
    this.off.push(CS.tpl.on(()=>this._storeUI()));
    this.off.push(CT.onState(()=>this._toolsUI()));
  }
  _syncStores(){const seen=new Set();for(const p of this.panes){const s=p.layer.store;if(s&&!seen.has(s)){seen.add(s);s.sync()}}if(!document.hidden)CS.tpl.sync()}
  _keys(){
    const kd=e=>{
      if(this.dead||!this.root.isConnected)return;
      const tg=e.target,typing=tg&&(tg.tagName==='INPUT'||tg.tagName==='TEXTAREA'||tg.tagName==='SELECT'||tg.isContentEditable);
      if(typing||document.querySelector('.tm-modal'))return;
      const k=e.key,mod=e.ctrlKey||e.metaKey,p=this.activePane();
      if(mod&&!e.altKey){
        const kl=k.toLowerCase();
        if(kl==='s'){e.preventDefault();this.save();return}
        if(kl==='z'&&!e.shiftKey){e.preventDefault();this.undo();return}
        if(kl==='y'||(kl==='z'&&e.shiftKey)){e.preventDefault();this.redo();return}
        if(kl==='c'){const sp=this.selPane,D=sp&&sp.layer.selected();if(D){this.clip={D:CS.clone(CS.pack(D)),sym:sp.cfg.sym};e.preventDefault()}return}
        if(kl==='v'){if(this.clip){e.preventDefault();this.paste()}return}
        return;
      }
      if(k==='Delete'||k==='Backspace'){const sp=this.selPane;if(sp&&sp.layer.selected()){e.preventDefault();sp.layer.remove()}return}
      if(k==='Escape'){
        if(MENU){closeMenu();return}
        for(const q of this.panes)if(q.layer.draft||q.layer.temp){q.layer.cancel();return}
        if(this.rp&&this.rp.picking){if(this.rp.end==null)this.rpExit();else{this.rp.picking=false;for(const q of this.panes)q.chart.picking=false;this._rpBar()}return}
        if(CT.state.tool!=='cursor'){CT.set('tool','cursor');return}
        if(this.selPane){this.selPane.layer.select(null);return}
        if(this.root.classList.contains('fs')){this.fullscreen();return}
        if(this.max>=0){this.max=-1;this._layout();return}
        return;
      }
      if(e.altKey){
        const c=(e.code||'').replace(/^Key/,'').toLowerCase();
        if(c==='r'){e.preventDefault();if(p){p.chart.resetView();p.view()}return}
        const tool=CT.HOTKEYS[c];if(tool){e.preventDefault();this.useTool(tool,true)}
        return;
      }
      if(e.shiftKey&&this.rp&&this.rp.end!=null&&!this.rp.picking){
        if(k==='ArrowRight'){e.preventDefault();this.rpPause();this.rpStep(1);return}
        if(k==='ArrowLeft'){e.preventDefault();this.rpPause();this.rpStep(-1);return}
        if(k==='ArrowDown'){e.preventDefault();if(this.rp.play)this.rpPause();else this.rpPlay();return}
      }
      if(e.shiftKey&&(k==='F'||k==='f')){e.preventDefault();this.fullscreen();return}
      if(k.length===1&&/[a-z0-9]/i.test(k)&&p){e.preventDefault();this.openPicker(p,k)}       // ketik langsung = cari pair
    };
    document.addEventListener('keydown',kd);this.off.push(()=>document.removeEventListener('keydown',kd));
  }
  destroy(){
    if(this.dead)return;
    closeMenu();
    if(this.rp)clearInterval(this.rp.timer);
    this._wsFlush(true);
    this.dead=true;this.live.destroy();
    for(const f of this.off){try{f()}catch(e){}}
    for(const p of this.panes)p.destroy();
    if(this.root.classList.contains('fs')&&document.fullscreenElement&&document.exitFullscreen)document.exitFullscreen().catch(()=>{});
    CT.set('tool','cursor');
    if(CA.cur===this)CA.cur=null;
  }
}

// ------------------------------------------------------------------ pasang ke tab MARKET › Chart (dipanggil v_chart.js)
// me = jawaban /api/chart/me: pemilik gambar ("admin" atau "ip:<alamat>") + token halaman. Penyimpan gambar & template
// milik pemilik lain dihentikan dulu (store.js CS.setOwner), jadi tidak ada data yang terkirim / terlihat lintas pemilik.
// opt.asset = aset dari menu lain (T.openAsset) yang dibuka di chart aktif.
CA.mount=(view,me,opt)=>{
  if(CA.cur)CA.cur.destroy();
  CS.setOwner(me&&me.owner||'admin',me&&me.tok);
  CA.me=me||{role:'admin',owner:'admin'};
  const app=CA.cur=new App(view,CA.me,opt);
  T.timers.push(()=>app.destroy());
  return app;
};
// halaman ditutup: kirim sisa perubahan (auto-save) + workspace; mode manual: peringatkan bila ada yang belum disimpan
addEventListener('pagehide',()=>{if(CS.mgr.auto)CS.mgr.beaconAll();if(CA.cur)CA.cur._wsFlush(true)});
addEventListener('beforeunload',e=>{if(!CS.mgr.auto&&CS.mgr.pending()>0){e.preventDefault();e.returnValue=''}});
})();
