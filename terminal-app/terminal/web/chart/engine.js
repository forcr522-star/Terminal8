// =====================================================================================================================
// MENU CHART · MESIN GRAFIK (canvas murni, tanpa pustaka luar)
//   T.CE.Chart  satu chart: candle/bar/garis/area/Heikin Ashi, volume, grid, sumbu harga & waktu, crosshair, legenda,
//               garis harga terakhir + hitung mundur penutupan bar, zoom/geser (mouse, trackpad, sentuh), muat riwayat
//               lama saat digeser ke kiri, tick realtime, replay bar.
// Prinsip data:
//   - Bar tertutup = data sumber. Tick realtime hanya membentuk bar yang sedang berjalan; setelah bar tutup app mengambil
//     ulang bar terakhir dari server (merge) -> riwayat tidak pernah "dicat ulang" dengan data buatan browser.
//   - Bar baru dibentuk dengan fase yang sama dengan bar sumber (waktu bar terakhir + kelipatan timeframe), MN per bulan
//     kalender UTC. Tick yang lebih tua dari bar berjalan diabaikan.
//   - Replay: hanya bar yang SUDAH TUTUP pada waktu replay yang digambar & dipakai skala (tanpa bocoran data masa depan).
//   - Heikin Ashi dihitung kausal (hanya dari bar sebelumnya).
//   - Pembanding (menu Bandingkan): pair lain digambar sebagai garis % di chart yang sama. Nilainya di bar i = close bar
//     pembanding terakhir yang dibuka <= waktu buka bar i (TF sama -> sudah tutup saat bar i tutup; tanpa bocoran masa depan).
// =====================================================================================================================
(function(){
'use strict';
const h=T.h;
const CE=T.CE={};

// ------------------------------------------------------------------ timeframe & waktu
const TFS=[['M1',60,'1m'],['M3',180,'3m'],['M5',300,'5m'],['M15',900,'15m'],['M30',1800,'30m'],['H1',3600,'1H'],['H2',7200,'2H'],
  ['H4',14400,'4H'],['H6',21600,'6H'],['H12',43200,'12H'],['D1',86400,'1D'],['W1',604800,'1W'],['MN',2592000,'1M']];
CE.TF_SEC={};CE.TF_LABEL={};CE.TF_ORDER=[];
TFS.forEach(([k,s,l])=>{CE.TF_SEC[k]=s;CE.TF_LABEL[k]=l;CE.TF_ORDER.push(k)});
const monthStart=(y,m)=>Date.UTC(y,m,1)/1000;
// Waktu tutup bar yang dibuka pada t (detik UTC). MN: awal bulan kalender berikutnya (bar Yahoo bisa bertanda 23:00 hari
// sebelumnya, karena itu dihitung dari t + 3 hari).
CE.closeOf=(t,tf)=>{
  if(tf==='MN'){const d=new Date((t+3*86400)*1000);return monthStart(d.getUTCFullYear(),d.getUTCMonth()+1)}
  return t+CE.TF_SEC[tf];
};
// Waktu buka bar baru untuk tick t (t >= tutup bar terakhir): fase bar sumber dipertahankan.
CE.nextBarTime=(lastT,t,tf)=>{
  if(tf==='MN'){const d=new Date(t*1000);return monthStart(d.getUTCFullYear(),d.getUTCMonth())}
  const s=CE.TF_SEC[tf];return lastT+Math.floor((t-lastT)/s)*s;
};
// Tick (t detik) ke deret bar: chart utama & pembanding. 0 = diabaikan (lebih tua dari bar berjalan), 1 = bar berjalan
// diperbarui, 2 = bar baru dibuka (fase bar sumber dipertahankan).
CE.tickInto=(b,tf,t,o,hh,l,c,v)=>{
  const last=b[b.length-1];
  if(!last||t<last[0])return 0;
  if(t<CE.closeOf(last[0],tf)){if(hh>last[2])last[2]=hh;if(l<last[3])last[3]=l;last[4]=c;last[5]+=v||0;return 1}
  b.push([CE.nextBarTime(last[0],t,tf),o,Math.max(o,hh,c),Math.min(o,l,c),c,v||0]);
  return 2;
};
// indeks bar terakhir yang dibuka <= t (as-of), -1 bila tidak ada
CE.asOf=(b,t)=>{let lo=0,hi=b.length-1,j=-1;while(lo<=hi){const m=(lo+hi)>>1;if(b[m][0]<=t){j=m;lo=m+1}else hi=m-1}return j};
// Selisih zona waktu (detik) pada waktu t. 'UTC', 'local' (perangkat) atau nama IANA (Asia/Jakarta, America/New_York, ...).
const tzFmt=new Map(),tzMemo=new Map();
CE.tzOff=(tz,t)=>{
  if(!tz||tz==='UTC')return 0;
  if(tz==='local')return -new Date(t*1000).getTimezoneOffset()*60;
  const q=Math.floor(t/900)*900,k=tz+'|'+q;              // pergantian DST selalu di batas 15 menit
  let v=tzMemo.get(k);if(v!==undefined)return v;
  let f=tzFmt.get(tz);
  if(f===undefined){try{f=new Intl.DateTimeFormat('en-US',{timeZone:tz,hourCycle:'h23',year:'numeric',month:'numeric',day:'numeric',hour:'numeric',minute:'numeric',second:'numeric'})}catch(e){f=null}tzFmt.set(tz,f)}
  if(!f)return 0;
  const p={};for(const x of f.formatToParts(new Date(q*1000)))p[x.type]=x.value;
  v=Math.round((Date.UTC(+p.year,+p.month-1,+p.day,+p.hour%24,+p.minute,+p.second)/1000-q)/60)*60;
  if(tzMemo.size>50000)tzMemo.clear();
  tzMemo.set(k,v);return v;
};
const MON=['Jan','Feb','Mar','Apr','Mei','Jun','Jul','Agu','Sep','Okt','Nov','Des'];
const DAY=['Min','Sen','Sel','Rab','Kam','Jum','Sab'];
const p2=n=>(n<10?'0':'')+n;
CE.MON=MON;
CE.parts=(t,tz)=>{const d=new Date((t+CE.tzOff(tz,t))*1000);return {Y:d.getUTCFullYear(),M:d.getUTCMonth(),D:d.getUTCDate(),h:d.getUTCHours(),m:d.getUTCMinutes(),s:d.getUTCSeconds(),wd:d.getUTCDay()}};
// Label waktu lengkap (crosshair, legenda). TF harian ke atas tanpa jam.
CE.fmtTime=(t,tz,tf)=>{
  const x=CE.parts(t,tz);
  if(tf==='MN')return MON[x.M]+" '"+String(x.Y).slice(2);
  const day=DAY[x.wd]+' '+p2(x.D)+' '+MON[x.M]+" '"+String(x.Y).slice(2);
  return CE.TF_SEC[tf]>=86400?day:day+'  '+p2(x.h)+':'+p2(x.m);
};
CE.fmtDate=(t,tz)=>{const x=CE.parts(t,tz);return p2(x.D)+' '+MON[x.M]+' '+x.Y+' '+p2(x.h)+':'+p2(x.m)};
CE.fmtPrice=(p,prec)=>p==null||!isFinite(p)?'—':Number(p).toFixed(Math.max(0,Math.min(10,prec|0)));
CE.fmtVol=v=>{if(v==null||!isFinite(v))return '—';const a=Math.abs(v);return a>=1e9?(v/1e9).toFixed(2)+'B':a>=1e6?(v/1e6).toFixed(2)+'M':a>=1e3?(v/1e3).toFixed(2)+'K':a>=10?v.toFixed(0):v.toFixed(a>=1?2:4)};
CE.fmtDur=s=>{s=Math.max(0,Math.round(s));const d=Math.floor(s/86400),hh=Math.floor(s%86400/3600),mm=Math.floor(s%3600/60),ss=s%60;
  return d?d+'h '+p2(hh)+':'+p2(mm):hh?p2(hh)+':'+p2(mm)+':'+p2(ss):p2(mm)+':'+p2(ss)};
CE.fmtSpan=(sec)=>{sec=Math.abs(sec);const d=Math.floor(sec/86400),hh=Math.floor(sec%86400/3600),mm=Math.round(sec%3600/60);
  return (d?d+'h ':'')+(hh?hh+'j ':'')+(!d&&mm?mm+'m':'')||'0m'};   // h = hari, j = jam, m = menit
// Warna + transparansi: '#rrggbb' | '#rgb' | 'rgb(a)(...)' -> rgba(..., a)
CE.rgba=(c,a)=>{
  if(!c)return 'rgba(0,0,0,'+a+')';
  if(c[0]==='#'){let x=c.slice(1);if(x.length===3)x=x.split('').map(q=>q+q).join('');if(x.length===8)x=x.slice(0,6);
    const n=parseInt(x,16);return `rgba(${n>>16&255},${n>>8&255},${n&255},${a})`}
  const m=c.match(/rgba?\(([^)]+)\)/);if(m){const p=m[1].split(',').map(s=>s.trim());return `rgba(${p[0]},${p[1]},${p[2]},${a})`}
  return c;
};
CE.alphaOf=c=>{const m=String(c||'').match(/rgba\([^,]+,[^,]+,[^,]+,\s*([\d.]+)\)/);return m?+m[1]:1};
CE.hexOf=c=>{if(!c)return '#000000';if(c[0]==='#'){let x=c.slice(1);if(x.length===3)x=x.split('').map(q=>q+q).join('');return '#'+x.slice(0,6)}
  const m=c.match(/rgba?\(([^)]+)\)/);if(!m)return '#000000';const p=m[1].split(',').map(s=>Math.max(0,Math.min(255,parseInt(s))));return '#'+p.slice(0,3).map(v=>v.toString(16).padStart(2,'0')).join('')};
const nice=x=>{if(!(x>0))return 1;const e=Math.pow(10,Math.floor(Math.log10(x))),f=x/e;return (f<=1?1:f<=2?2:f<=2.5?2.5:f<=5?5:10)*e};
const clamp=(v,a,b)=>v<a?a:v>b?b:v;
CE.clamp=clamp;
// warna garis pembanding: urutan tetap; warna yang terlalu mirip warna naik / turun / garis tema, atau terlalu dekat
// terang-gelapnya dengan latar (mis. kuning di tema Terang), dilewati
const CMP_COL=['#ff9f43','#b388ff','#ff6ec7','#4dd0e1','#ffd54f','#9ccc65'];
CE.cmpCols=th=>{
  const rgb=c=>{const n=parseInt(CE.hexOf(c).slice(1),16);return [n>>16&255,n>>8&255,n&255]};
  const far=(a,b)=>{const x=rgb(a),y=rgb(b);return Math.abs(x[0]-y[0])+Math.abs(x[1]-y[1])+Math.abs(x[2]-y[2])>110};
  const lum=c=>{const x=rgb(c);return 0.299*x[0]+0.587*x[1]+0.114*x[2]};
  const out=CMP_COL.filter(c=>[th.up,th.dn,th.line].every(x=>far(c,x))&&Math.abs(lum(c)-lum(th.bg))>60);
  return out.length>=3?out:CMP_COL;
};

// ------------------------------------------------------------------ tema (bisa diubah di PENGATURAN)
CE.THEME_KEYS=['bg','bg2','grad','gridV','gridH','grid','text','fs','axis','cross','crossStyle','up','dn','upB','dnB','upW','dnW',
  'body','border','wick','line','lineW','vol','volA','lastLine','countdown','wm','wmC','tz','legend','sel'];
CE.THEMES={
  obsidian:{name:'Obsidian (bawaan)',bg:'#070b12',bg2:'#0c1320',grad:true,gridV:true,gridH:true,grid:'rgba(120,146,186,0.08)',text:'#8b97ab',fs:11,
    axis:'rgba(120,146,186,0.25)',cross:'#7f8da3',crossStyle:'dash',up:'#2fe0a5',dn:'#ff5c78',upB:'#2fe0a5',dnB:'#ff5c78',upW:'#2fe0a5',dnW:'#ff5c78',
    body:true,border:true,wick:true,line:'#46d9ff',lineW:2,vol:true,volA:0.32,lastLine:true,countdown:true,wm:true,wmC:'rgba(120,146,186,0.07)',
    tz:'local',legend:true,sel:'#f5b544'},
  midnight:{name:'Midnight',bg:'#131722',bg2:'#131722',grad:false,gridV:true,gridH:true,grid:'rgba(54,60,78,0.55)',text:'#b2b5be',fs:11,
    axis:'rgba(54,60,78,0.9)',cross:'#9598a1',crossStyle:'dash',up:'#089981',dn:'#f23645',upB:'#089981',dnB:'#f23645',upW:'#089981',dnW:'#f23645',
    body:true,border:true,wick:true,line:'#2962ff',lineW:2,vol:true,volA:0.4,lastLine:true,countdown:true,wm:true,wmC:'rgba(178,181,190,0.06)',
    tz:'local',legend:true,sel:'#2962ff'},
  light:{name:'Terang',bg:'#ffffff',bg2:'#ffffff',grad:false,gridV:true,gridH:true,grid:'rgba(42,46,57,0.07)',text:'#131722',fs:11,
    axis:'rgba(42,46,57,0.25)',cross:'#9598a1',crossStyle:'dash',up:'#089981',dn:'#f23645',upB:'#089981',dnB:'#f23645',upW:'#089981',dnW:'#f23645',
    body:true,border:true,wick:true,line:'#2962ff',lineW:2,vol:true,volA:0.35,lastLine:true,countdown:true,wm:true,wmC:'rgba(42,46,57,0.06)',
    tz:'local',legend:true,sel:'#2962ff'},
  classic:{name:'Klasik hijau/merah',bg:'#000000',bg2:'#000000',grad:false,gridV:false,gridH:true,grid:'rgba(255,255,255,0.07)',text:'#c8c8c8',fs:11,
    axis:'rgba(255,255,255,0.25)',cross:'#c8c8c8',crossStyle:'dot',up:'#00c805',dn:'#ff2b2b',upB:'#00c805',dnB:'#ff2b2b',upW:'#00c805',dnW:'#ff2b2b',
    body:true,border:true,wick:true,line:'#ffd600',lineW:2,vol:true,volA:0.35,lastLine:true,countdown:true,wm:false,wmC:'rgba(255,255,255,0.06)',
    tz:'local',legend:true,sel:'#ffd600'},
  mono:{name:'Monokrom',bg:'#0d0d0f',bg2:'#16161a',grad:true,gridV:true,gridH:true,grid:'rgba(255,255,255,0.05)',text:'#a0a0a8',fs:11,
    axis:'rgba(255,255,255,0.2)',cross:'#a0a0a8',crossStyle:'dash',up:'#e8e8ea',dn:'#5a5a63',upB:'#e8e8ea',dnB:'#8a8a94',upW:'#c8c8cc',dnW:'#8a8a94',
    body:true,border:true,wick:true,line:'#e8e8ea',lineW:2,vol:true,volA:0.3,lastLine:true,countdown:true,wm:true,wmC:'rgba(255,255,255,0.05)',
    tz:'local',legend:true,sel:'#f5b544'},
  ocean:{name:'Samudra',bg:'#04121c',bg2:'#062235',grad:true,gridV:true,gridH:true,grid:'rgba(80,170,220,0.08)',text:'#8fb4cc',fs:11,
    axis:'rgba(80,170,220,0.25)',cross:'#6fa6c8',crossStyle:'dash',up:'#39d5ff',dn:'#ff8a3d',upB:'#39d5ff',dnB:'#ff8a3d',upW:'#39d5ff',dnW:'#ff8a3d',
    body:true,border:true,wick:true,line:'#39d5ff',lineW:2,vol:true,volA:0.3,lastLine:true,countdown:true,wm:true,wmC:'rgba(80,170,220,0.07)',
    tz:'local',legend:true,sel:'#ffd166'},
};
CE.defaultTheme=()=>Object.assign({},CE.THEMES.obsidian);
CE.TYPES=[['candles','Candle'],['hollow','Candle kosong'],['heikin','Heikin Ashi'],['bars','Bar OHLC'],['line','Garis'],['step','Garis tangga'],
  ['area','Area'],['baseline','Baseline'],['columns','Kolom'],['hilo','High-Low']];
const LINE_TYPES=new Set(['line','step','area','baseline','columns']);
CE.TZS=[['local','Waktu perangkat'],['UTC','UTC'],['Asia/Jakarta','Jakarta (WIB)'],['Asia/Makassar','Makassar (WITA)'],['Asia/Jayapura','Jayapura (WIT)'],
  ['Asia/Singapore','Singapura'],['Asia/Tokyo','Tokyo'],['Asia/Hong_Kong','Hong Kong'],['Asia/Dubai','Dubai'],['Europe/London','London'],
  ['Europe/Berlin','Frankfurt'],['America/New_York','New York'],['America/Chicago','Chicago'],['Australia/Sydney','Sydney']];

// ------------------------------------------------------------------ CHART
let uid=0;
class Chart{
  constructor(host,opt={}){
    this.id=++uid;this.opt=opt;this.th=opt.theme||CE.defaultTheme();
    this.el=h('div',{class:'cx',tabindex:'0'});
    this.cv=h('canvas',{class:'cx-cv'});this.ov=h('canvas',{class:'cx-ov'});
    this.legT=h('div',{class:'cx-lt'});this.legV=h('div',{class:'cx-lv'});this.legX=h('div',{class:'cx-lx'});
    this.leg=h('div',{class:'cx-leg'},this.legT,this.legV,this.legX);
    this.msgEl=h('div',{class:'cx-msg',style:{display:'none'}});
    this.el.append(this.cv,this.ov,this.leg,this.msgEl);
    host.append(this.el);
    this.ctx=this.cv.getContext('2d');this.octx=this.ov.getContext('2d');
    this.bars=[];this.tf='H1';this.sec=3600;this.prec=2;this.hasVol=false;this.meta={};
    this.more=false;this.tail=true;this.loading=false;this.lastTick=0;
    this.ver=0;this.verBase=0;this.ha=null;this.haBase=-1;
    this.bs=8;this.rOff=6;
    this.ps={auto:true,log:false,inv:false,lo:0,hi:1};
    this.free=false;this._fit=false;          // pergerakan bebas: skala harga manual tetap (dipas-kan sekali saat pair/TF/tampilan direset)
    this.sc={lo:0,hi:1,top:0,h:1};
    this.type='candles';
    this.rpl=null;this.lim=-1;this.picking=false;
    this.cross=null;this.xt=null;
    this.layer=null;
    this.cmp=[];this._cmpV=[];this._cmpSig='';this._cmpEls=[];
    this.W=0;this.H=0;this.dpr=1;this.axW=60;this.axH=26;
    this.dirty=true;this.odirty=true;this.raf=0;this.dead=false;
    this.ptr=new Map();this.drag=null;this._legKey='';
    this._bind();this._css();
    this._rs=new ResizeObserver(()=>this.resize());this._rs.observe(this.el);
    this.resize();
  }
  // ---------------------------------------------------------------- ukuran & penjadwalan gambar
  resize(){
    if(this.dead)return;
    const r=this.el.getBoundingClientRect();
    const W=Math.max(80,Math.floor(r.width)),H=Math.max(80,Math.floor(r.height)),dpr=Math.min(3,window.devicePixelRatio||1);
    if(W===this.W&&H===this.H&&dpr===this.dpr)return;
    const firstSize=!this.W;
    this.W=W;this.H=H;this.dpr=dpr;
    for(const c of [this.cv,this.ov]){c.width=Math.round(W*dpr);c.height=Math.round(H*dpr);c.style.width=W+'px';c.style.height=H+'px'}
    if(firstSize&&this.bars.length)this.rOff=this.defOff();
    this.invalidate();
  }
  get pw(){return this.W-this.axW}
  get ph(){return this.H-this.axH}
  defOff(){return Math.max(3,Math.round(Math.max(200,this.pw)/this.bs*0.07))}
  invalidate(){this.dirty=true;this.odirty=true;this._req()}
  redrawOv(){this.odirty=true;this._req()}
  _req(){if(this.raf||this.dead)return;this.raf=requestAnimationFrame(()=>{this.raf=0;if(this.dead)return;
    try{if(this.dirty){this.dirty=false;this._render()}if(this.odirty){this.odirty=false;this._renderOv()}}catch(e){console.error(e)}})}
  font(sz,w){return (w||'')+' '+(sz||this.th.fs)+'px '+T.MONO}
  setTheme(th){this.th=th;this._css();this.invalidate();this._legend(true)}
  _css(){const s=this.el.style;s.setProperty('--cx-t',this.th.text);s.setProperty('--cx-bg',this.th.bg);s.setProperty('--cx-up',this.th.up);s.setProperty('--cx-dn',this.th.dn);s.background=this.th.bg}   // legenda DOM ikut warna tema
  message(txt,kind){if(!txt){this.msgEl.style.display='none';return}this.msgEl.className='cx-msg'+(kind?' '+kind:'');this.msgEl.textContent=txt;this.msgEl.style.display=''}
  destroy(){this.dead=true;cancelAnimationFrame(this.raf);try{this._rs.disconnect()}catch(e){}this.layer&&this.layer.destroy&&this.layer.destroy();this.el.remove()}

  // ---------------------------------------------------------------- data
  setData(d,keepView){
    this.meta=d;this.tf=d.tf;this.sec=d.sec||CE.TF_SEC[d.tf]||60;this.prec=d.prec==null?2:d.prec;this.hasVol=!!d.vol;
    this.more=!!d.more;this.tail=d.tail!==false;
    this.bars=(d.bars||[]).map(r=>[r[0],+r[1],+r[2],+r[3],+r[4],+(r[5]||0)]);
    this.verBase++;this.ver++;
    if(!keepView){this.rOff=this.defOff();this._autoOn()}
    this._updLim();this.invalidate();this._legend(true);
    if(this.layer&&this.layer.dataChanged)this.layer.dataChanged();
  }
  prepend(rows,more){
    const first=this.bars.length?this.bars[0][0]:Infinity;
    const add=(rows||[]).filter(r=>r[0]<first).map(r=>[r[0],+r[1],+r[2],+r[3],+r[4],+(r[5]||0)]);
    if(add.length){this.bars=add.concat(this.bars);this.verBase++;this.ver++}
    this.more=!!more&&add.length>0;
    this._updLim();this.invalidate();
    return add.length;
  }
  append(rows,tail){           // replay: jendela data maju (bar sesudah bar terakhir yang dimuat)
    const last=this.bars.length?this.bars[this.bars.length-1][0]:-Infinity;
    const add=(rows||[]).filter(r=>r[0]>last).map(r=>[r[0],+r[1],+r[2],+r[3],+r[4],+(r[5]||0)]);
    if(add.length){this.bars=this.bars.concat(add);this.verBase++;this.ver++}
    if(tail!=null)this.tail=!!tail;
    this._updLim();this.invalidate();
    return add.length;
  }
  // Sinkron ulang bar terakhir dengan data sumber (dipanggil app setelah bar tutup). Bar tertutup diganti data sumber;
  // bar berjalan dari tick dipertahankan bila lebih baru dari data server.
  merge(rows){
    if(!rows||!rows.length)return;
    const b=this.bars;
    if(!b.length){this.bars=rows.map(r=>[r[0],+r[1],+r[2],+r[3],+r[4],+(r[5]||0)]);this.verBase++;this.ver++;this._updLim();this.invalidate();return}
    const t0=rows[0][0],t1=rows[rows.length-1][0],liveT=b[b.length-1][0],fresh=Date.now()-this.lastTick<15000;
    const out=b.filter(x=>x[0]<t0);
    for(const r of rows)out.push([r[0],+r[1],+r[2],+r[3],+r[4],+(r[5]||0)]);
    for(const x of b){
      if(x[0]>t1)out.push(x);
      else if(x[0]===t1&&x[0]===liveT&&fresh){const y=out[out.length-1];y[2]=Math.max(y[2],x[2]);y[3]=Math.min(y[3],x[3]);y[4]=x[4];y[5]=Math.max(y[5],x[5])}
    }
    const grew=out.length-b.length;
    this.bars=out;this.verBase++;this.ver++;
    if(grew>0&&this.rpl==null&&this.rOff<-0.5)this.rOff+=grew;
    this._updLim();this.invalidate();this._legend();
  }
  // Satu kiriman tick (sudah digabung per menit oleh server). Kembali 0 = diabaikan, 1 = bar berjalan, 2 = bar baru.
  tick(tms,o,hh,l,c,v){
    const b=this.bars;if(!b.length||!this.tail||!(c>0))return 0;
    const t=Math.floor(tms/1000);
    if(t<b[b.length-1][0])return 0;
    this.lastTick=Date.now();
    if(CE.tickInto(b,this.tf,t,o,hh,l,c,v)===1){this.ver++;this.invalidate();this._legend();return 1}
    this.verBase++;this.ver++;
    if(this.rpl==null&&this.rOff<-0.5)this.rOff+=1;          // sedang melihat riwayat: tampilan tidak ikut bergeser
    this._updLim();this.invalidate();this._legend();
    return 2;
  }
  lastBar(){return this.bars[this.lim]||null}
  _ha(){
    const b=this.bars,n=b.length;
    if(this.ha&&this.haBase===this.verBase&&this.ha.length===n){        // hanya bar terakhir berubah
      if(n){const i=n-1,[t,o,hh,l,c,v]=b[i],hc=(o+hh+l+c)/4,ho=i?(this.ha[i-1][1]+this.ha[i-1][4])/2:(o+c)/2;this.ha[i]=[t,ho,Math.max(hh,ho,hc),Math.min(l,ho,hc),hc,v]}
      return this.ha;
    }
    const out=new Array(n);let po=0,pc=0;
    for(let i=0;i<n;i++){const [t,o,hh,l,c,v]=b[i],hc=(o+hh+l+c)/4,ho=i?(po+pc)/2:(o+c)/2;out[i]=[t,ho,Math.max(hh,ho,hc),Math.min(l,ho,hc),hc,v];po=ho;pc=hc}
    this.ha=out;this.haBase=this.verBase;return out;
  }
  series(){return this.type==='heikin'?this._ha():this.bars}

  // ---------------------------------------------------------------- pembanding (menu Bandingkan)
  // cmp = [{id, sym, prec, bars, err}] diisi app: riwayat TF yang sama + tick. Normalisasi di bar acuan = bar pertama yang
  // terlihat (seperti Overlay % di Overview lama): harga layar = q[i] × close_utama[acuan] / q[acuan] -> jarak naik/turun
  // garis pembanding = % perubahan, sebanding dengan harga utama, memakai skala & gambar yang sama.
  setCmp(list){this.cmp=list||[];this._cmpV=[];this.invalidate();this._cmpLeg()}
  cmpChanged(){this.invalidate()}
  cmpTick(s,tms,o,hh,l,c,v){
    if(!this.tail||!s.bars.length||!(c>0))return 0;
    const r=CE.tickInto(s.bars,this.tf,Math.floor(tms/1000),o,hh,l,c,v);
    if(r)this.invalidate();
    return r;
  }
  // nilai pembanding di bar utama i (as-of); null = belum ada bar pembanding sebelum bar itu
  cmpAt(s,i){const b=this.bars[i];if(!b||!s.bars.length)return null;const j=CE.asOf(s.bars,b[0]);return j<0?null:s.bars[j][4]}
  // per pembanding: nilai as-of bar a0..b1 (satu bar di luar layar kiri/kanan agar garis menyambung), acuan k & faktor f
  _cmpCalc(){
    const out=[];this._cmpV=out;
    if(!this.cmp.length||this.lim<0)return out;
    const [a,b]=this.vis();if(b<a)return out;
    const B=this.bars,a0=Math.max(0,a-1),b1=Math.min(this.lim,b+1);
    for(const s of this.cmp){
      const Q=s.bars,v=new Float64Array(b1-a0+1).fill(NaN);
      if(Q.length){let j=CE.asOf(Q,B[a0][0]);for(let i=a0;i<=b1;i++){const t=B[i][0];while(j+1<Q.length&&Q[j+1][0]<=t)j++;if(j>=0)v[i-a0]=Q[j][4]}}
      let k=a-a0;while(k<v.length&&!(v[k]>0&&B[a0+k][4]>0))k++;
      out.push({s,a0,v,k,f:k<v.length?B[a0+k][4]/v[k]:0});
    }
    return out;
  }

  // ---------------------------------------------------------------- replay
  _updLim(){
    const b=this.bars,n=b.length;
    if(this.rpl==null){this.lim=n-1;return}
    let lo=0,hi=n-1,k=-1;
    while(lo<=hi){const m=(lo+hi)>>1;if(CE.closeOf(b[m][0],this.tf)<=this.rpl){k=m;lo=m+1}else hi=m-1}
    this.lim=k;
  }
  setReplay(end){
    const was=this.rpl!=null;this.rpl=end==null?null:end;
    const oldLim=this.lim;this._updLim();
    if(this.rpl==null&&was)this.rOff=this.defOff();
    else if(this.rpl!=null&&oldLim>=0&&this.lim>=0&&was){/* langkah replay: tampilan mengikuti bar terbaru */}
    this.invalidate();this._legend(true);
  }
  closedEnd(i){return i>=0&&i<this.bars.length?CE.closeOf(this.bars[i][0],this.tf):null}
  // waktu replay berikutnya / sebelumnya (tutup bar berikut / sebelumnya). null = tidak ada (bar terakhir masih terbentuk).
  replayNext(){
    const k=this.lim+1;if(k>=this.bars.length)return null;
    const e=this.closedEnd(k);if(this.tail&&k===this.bars.length-1&&e>Date.now()/1000)return null;
    return e;
  }
  replayPrev(){return this.lim>0?this.closedEnd(this.lim-1):null}

  // ---------------------------------------------------------------- koordinat
  xOf(i){return this.pw-(this.lim-i+this.rOff+0.5)*this.bs}
  iOf(x){return this.lim+this.rOff+0.5-(this.pw-x)/this.bs}
  tOfI(i){
    const b=this.bars,n=b.length;if(!n)return null;
    if(i<=0)return Math.round(b[0][0]+i*this.sec);
    if(i>=n-1)return Math.round(b[n-1][0]+(i-(n-1))*this.sec);
    const k=Math.floor(i),f=i-k;
    return Math.round(b[k][0]+f*Math.min(this.sec,b[k+1][0]-b[k][0]));
  }
  iOfT(t){
    const b=this.bars,n=b.length;if(!n)return 0;
    if(t<=b[0][0])return (t-b[0][0])/this.sec;
    if(t>=b[n-1][0])return n-1+(t-b[n-1][0])/this.sec;
    let lo=0,hi=n-1;while(hi-lo>1){const m=(lo+hi)>>1;if(b[m][0]<=t)lo=m;else hi=m}
    return lo+Math.min(1,(t-b[lo][0])/Math.max(1,Math.min(this.sec,b[hi][0]-b[lo][0])));
  }
  xOfT(t){return this.xOf(this.iOfT(t))}
  _v(p){return this.ps.log?Math.log(Math.max(p,1e-12)):p}
  _p(v){return this.ps.log?Math.exp(v):v}
  toY(p){const s=this.sc,f=(this._v(p)-s.lo)/((s.hi-s.lo)||1);return this.ps.inv?s.top+f*s.h:s.top+(1-f)*s.h}
  fromY(y){const s=this.sc;let f=(y-s.top)/s.h;if(!this.ps.inv)f=1-f;return this._p(s.lo+f*(s.hi-s.lo))}
  vis(){
    if(this.lim<0)return [0,-1];
    return [Math.max(0,Math.floor(this.iOf(0))),Math.min(this.lim,Math.ceil(this.iOf(this.pw)))];
  }
  _clamp(){
    const n=this.lim+1;
    this.bs=clamp(this.bs,0.4,90);
    if(n<=0){this.rOff=clamp(this.rOff,0,this.pw/this.bs);return}
    const k=this.free?1:3,maxR=Math.max(0,this.pw/this.bs-k),minR=Math.min(0,-(n-k));   // mode bebas: boleh digeser sampai 1 bar tersisa
    this.rOff=clamp(this.rOff,minR,maxR);
  }
  showVol(){return this.hasVol&&this.th.vol&&!LINE_TYPES.has(this.type)||(this.hasVol&&this.th.vol&&this.type==='area')}
  _scale(){
    const ph=this.ph,cv=this._cmpCalc();
    if(this.ps.auto||this._fit){
      // pas-kan sekali (mode bebas), sesudahnya tetap manual. Chart belum terukur (tersembunyi / belum tata letak, ukuran
      // minimum 80 px) -> diulang pada gambar berikutnya supaya rentang harga tidak terkunci ke 1-2 bar saja.
      if(this._fit&&this.lim>=0&&this.W>80&&this.H>80)this._fit=false;
      let mn=Infinity,mx=-Infinity;
      const [a,b]=this.vis(),src=this.series(),lineOnly=LINE_TYPES.has(this.type);
      for(let i=a;i<=b;i++){const r=src[i];if(lineOnly){if(r[4]<mn)mn=r[4];if(r[4]>mx)mx=r[4]}else{if(r[3]<mn)mn=r[3];if(r[2]>mx)mx=r[2]}}
      for(const x of cv)if(x.f>0)for(let i=a;i<=b;i++){const q=x.v[i-x.a0];if(q>0){const y=q*x.f;if(y<mn)mn=y;if(y>mx)mx=y}}
      if(!isFinite(mn)){const lb=this.lastBar();mn=mx=lb?lb[4]:1}
      let lo=this._v(mn),hi=this._v(mx);
      if(hi-lo<Math.abs(hi)*1e-9+1e-12){const d=Math.abs(hi)*0.002||0.01;lo-=d;hi+=d}
      const mt=0.08,mb=this.showVol()?0.2:0.08,k=(hi-lo)/(1-mt-mb);
      if(this.ps.inv){this.ps.lo=lo-k*mt;this.ps.hi=hi+k*mb}else{this.ps.lo=lo-k*mb;this.ps.hi=hi+k*mt}
    }
    this.sc={lo:this.ps.lo,hi:this.ps.hi,top:0,h:Math.max(10,ph)};
  }
  manual(){if(this.ps.auto){this.ps.auto=false}}
  // minta skala otomatis: biasa = otomatis terus; mode bebas = dipas-kan sekali ke bar yang tampil lalu tetap bebas digeser
  _autoOn(){if(this.free)this._fit=true;else this.ps.auto=true}
  // pergerakan bebas: seret chart ke segala arah (harga & waktu) seperti peta; skala harga tidak dipas-kan otomatis
  // saat digeser / ada bar baru. Rentang harga yang sedang tampil dipertahankan saat diaktifkan.
  setFree(on){
    on=!!on;if(on===this.free)return;
    this.free=on;
    if(on){if(this.ps.auto)this._fit=true;this.ps.auto=false}
    else{this._fit=false;this.ps.auto=true}
    if(this.lim>=0)this._clamp();
    this.invalidate();
  }

  // ---------------------------------------------------------------- tick harga & waktu pada sumbu
  _priceTicks(){
    let p0=this.fromY(this.ph),p1=this.fromY(0);if(p0>p1)[p0,p1]=[p1,p0];
    const fs=this.th.fs,minTick=Math.pow(10,-this.prec),out=[];
    if(!(p1>p0))return out;
    const want=Math.max(2,Math.floor(this.ph/(fs*3.4)));
    if(this.ps.log&&p1/p0>3&&p0>0){
      for(const ms of [[1,2,5],[1,2,3,4,5,6,7,8,9]]){
        const t=[];for(let e=Math.floor(Math.log10(p0))-1;e<=Math.ceil(Math.log10(p1));e++)for(const m of ms){const v=m*Math.pow(10,e);if(v>=p0&&v<=p1&&v>=minTick)t.push(v)}
        out.length=0;out.push(...t);if(t.length>=want*0.6)break;
      }
      // jaga jarak minimum antar label
      const res=[];let lastY=null;for(const v of out){const y=this.toY(v);if(lastY==null||Math.abs(y-lastY)>=fs*2.2){res.push(v);lastY=y}}
      return res;
    }
    const step=Math.max(minTick,nice((p1-p0)/want));
    for(let v=Math.ceil(p0/step)*step;v<=p1+step*1e-9;v+=step)out.push(+v.toFixed(10));
    return out;
  }
  _timeTicks(){
    const b=this.bars,[a,z]=this.vis(),tz=this.th.tz,out=[];
    if(z<a)return out;
    const cand=[];let prev=null;
    for(let i=Math.max(0,a-1);i<=z;i++){
      const cur=CE.parts(b[i][0],tz);
      if(prev&&i>=a){
        let w,lab;
        if(cur.Y!==prev.Y){w=100;lab=String(cur.Y)}
        else if(cur.M!==prev.M){w=90;lab=MON[cur.M]}
        else if(cur.D!==prev.D){w=80;lab=String(cur.D)}
        else{const mi=cur.h*60+cur.m;w=mi%720===0?70:mi%360===0?66:mi%180===0?62:mi%60===0?58:mi%30===0?50:mi%15===0?45:mi%5===0?40:30;lab=p2(cur.h)+':'+p2(cur.m)}
        cand.push([i,w,lab]);
      }else if(i===a&&a===0){cand.push([0,20,this.sec>=86400?MON[cur.M]+' '+cur.Y:p2(cur.D)+' '+MON[cur.M]])}
      prev=cur;
    }
    const gap=this.th.fs*5.6,taken=[];
    cand.sort((x,y)=>y[1]-x[1]||x[0]-y[0]);
    for(const c of cand){const x=this.xOf(c[0]);if(x<6||x>this.pw-6)continue;let ok=true;for(const tx of taken)if(Math.abs(tx-x)<gap){ok=false;break}
      if(ok){taken.push(x);out.push([x,c[1],c[2]])}}
    return out;
  }

  // ---------------------------------------------------------------- gambar utama
  _bg(c,W,H){
    const th=this.th;
    if(th.grad&&th.bg2&&th.bg2!==th.bg){const g=c.createLinearGradient(0,0,0,H);g.addColorStop(0,th.bg);g.addColorStop(1,th.bg2);c.fillStyle=g}else c.fillStyle=th.bg;
    c.fillRect(0,0,W,H);
  }
  _render(){
    const c=this.ctx,th=this.th,d=this.dpr,W=this.W,H=this.H;
    c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,W,H);
    this._bg(c,W,H);
    this._updLim();
    c.font=this.font();
    // lebar sumbu harga mengikuti label terpanjang (dua lintasan: skala -> label -> lebar)
    let ticks=[];
    for(let pass=0;pass<2;pass++){
      this._clamp();this._scale();ticks=this._priceTicks();
      const lb=this.lastBar();
      let w=0;for(const v of ticks)w=Math.max(w,c.measureText(CE.fmtPrice(v,this.prec)).width);
      if(lb)w=Math.max(w,c.measureText(CE.fmtPrice(lb[4],this.prec)).width,c.measureText('00:00:00').width);
      const axW=Math.max(54,Math.ceil(w+20));
      if(Math.abs(axW-this.axW)<=1)break;
      this.axW=axW;
    }
    this.axH=Math.round(th.fs*2.3);
    const pw=this.pw,ph=this.ph;
    // tanda air (watermark)
    if(th.wm&&this.meta.sym){
      c.save();c.fillStyle=th.wmC;c.textAlign='center';c.textBaseline='middle';
      const fs=Math.max(18,Math.min(pw/7,ph/4.5));c.font='700 '+fs+'px '+T.FONT;
      c.fillText(this.meta.sym,pw/2,ph/2-fs*0.2);c.font='600 '+fs*0.32+'px '+T.FONT;
      c.fillText((CE.TF_LABEL[this.tf]||this.tf)+(this.meta.desc?' · '+this.meta.desc:''),pw/2,ph/2+fs*0.55);c.restore();
    }
    const tt=this.bars.length?this._timeTicks():[];
    // grid
    c.save();c.lineWidth=1/d;c.strokeStyle=th.grid;c.beginPath();
    const px=v=>(Math.round(v*d)+0.5)/d;
    if(th.gridH)for(const v of ticks){const y=px(this.toY(v));if(y>0&&y<ph){c.moveTo(0,y);c.lineTo(pw,y)}}
    if(th.gridV)for(const [x] of tt){const xx=px(x);c.moveTo(xx,0);c.lineTo(xx,ph)}
    c.stroke();c.restore();
    if(this.bars.length&&this.lim>=0){
      c.save();c.beginPath();c.rect(0,0,pw,ph);c.clip();
      const [a,b]=this.vis();
      if(b>=a){
        if(this.showVol())this._volume(c,a,b);
        this._series(c,a,b);
        if(this._cmpV.length)this._cmpDraw(c);
      }
      c.restore();
    }
    // gambar (drawing) pengguna
    if(this.layer){c.save();c.setTransform(d,0,0,d,0,0);c.beginPath();c.rect(0,0,pw,ph);c.clip();try{this.layer.draw(c)}catch(e){console.error(e)}c.restore()}
    // sumbu
    c.setTransform(d,0,0,d,0,0);
    c.fillStyle=th.bg;c.fillRect(pw,0,W-pw,H);c.fillRect(0,ph,W,H-ph);
    if(th.grad&&th.bg2&&th.bg2!==th.bg){const g=c.createLinearGradient(0,0,0,H);g.addColorStop(0,th.bg);g.addColorStop(1,th.bg2);c.fillStyle=g;c.fillRect(pw,0,W-pw,H);c.fillRect(0,ph,W,H-ph)}
    c.strokeStyle=th.axis;c.lineWidth=1/d;c.beginPath();c.moveTo(px(pw),0);c.lineTo(px(pw),ph);c.moveTo(0,px(ph));c.lineTo(W,px(ph));c.stroke();
    c.fillStyle=th.text;c.font=this.font();c.textBaseline='middle';c.textAlign='left';
    for(const v of ticks){const y=this.toY(v);if(y>th.fs*0.6&&y<ph-th.fs*0.6)c.fillText(CE.fmtPrice(v,this.prec),pw+8,y)}
    c.textAlign='center';
    for(const [x,w,lab] of tt){c.font=this.font(th.fs,w>=80?'600':'');c.fillText(lab,x,ph+this.axH/2)}
    if(this.layer&&this.layer.drawAxis){try{this.layer.drawAxis(c)}catch(e){console.error(e)}}
    this._cmpLeg();                                   // acuan % ikut bergeser saat chart digeser / di-zoom
  }
  _cmpDraw(c){
    const cols=CE.cmpCols(this.th);
    c.save();c.lineWidth=Math.max(1.25,(this.th.lineW||2)*0.75);c.lineJoin='round';c.lineCap='round';
    this._cmpV.forEach((x,n)=>{
      if(!(x.f>0))return;
      const p=new Path2D();let on=false;
      for(let k=0;k<x.v.length;k++){const q=x.v[k];if(!(q>0)){on=false;continue}const X=this.xOf(x.a0+k),Y=this.toY(q*x.f);if(on)p.lineTo(X,Y);else{p.moveTo(X,Y);on=true}}
      c.strokeStyle=cols[n%cols.length];c.stroke(p);
    });
    c.restore();
  }
  _bodyW(){const d=this.dpr;let bw=Math.max(1,Math.round(this.bs*d*0.74));if(bw>3&&bw%2===0)bw-=1;return bw}
  _volume(c,a,b){
    const d=this.dpr,th=this.th,bars=this.bars;let mx=0;
    for(let i=a;i<=b;i++)if(bars[i][5]>mx)mx=bars[i][5];
    if(!(mx>0))return;
    c.save();c.setTransform(1,0,0,1,0,0);
    const bw=this._bodyW(),half=(bw-1)/2,base=Math.round(this.ph*d),hv=this.ph*0.16*d;
    const up=new Path2D(),dn=new Path2D();
    for(let i=a;i<=b;i++){const r=bars[i],x=Math.round(this.xOf(i)*d),vh=Math.max(1,Math.round(r[5]/mx*hv));(r[4]>=r[1]?up:dn).rect(x-half,base-vh,bw,vh)}
    c.fillStyle=CE.rgba(th.up,th.volA);c.fill(up);c.fillStyle=CE.rgba(th.dn,th.volA);c.fill(dn);c.restore();
  }
  _series(c,a,b){
    const t=this.type;
    if(t==='candles'||t==='heikin')return this._candles(c,a,b,false);
    if(t==='hollow')return this._candles(c,a,b,true);
    if(t==='bars')return this._ohlc(c,a,b);
    if(t==='hilo')return this._hilo(c,a,b);
    if(t==='columns')return this._columns(c,a,b);
    return this._line(c,a,b,t);
  }
  _candles(c,a,b,hollow){
    const d=this.dpr,th=this.th,src=this.series();
    c.save();c.setTransform(1,0,0,1,0,0);
    const bw=this._bodyW(),half=(bw-1)/2,wk=Math.max(1,Math.round(d*(this.bs>20?1.25:1)));
    const P={ub:new Path2D(),db:new Path2D(),uw:new Path2D(),dw:new Path2D(),uo:new Path2D(),do:new Path2D()};
    const y=v=>Math.round(this.toY(v)*d);
    for(let i=a;i<=b;i++){
      const r=src[i],up=r[4]>=r[1],xc=Math.round(this.xOf(i)*d);
      const yo=y(r[1]),yc=y(r[4]),yh=y(r[2]),yl=y(r[3]);
      const top=Math.min(yo,yc),bh=Math.max(1,Math.abs(yc-yo));
      if(th.wick||bw<3){const y0=Math.min(yh,yl),y1=Math.max(yh,yl);if(bw<3)(up?P.ub:P.db).rect(xc-Math.floor(wk/2),y0,wk,Math.max(1,y1-y0));else(up?P.uw:P.dw).rect(xc-Math.floor(wk/2),y0,wk,Math.max(1,y1-y0))}
      if(bw<3)continue;
      if(hollow&&up){P.uo.rect(xc-half+0.5,top+0.5,bw-1,Math.max(0,bh-1));continue}
      if(th.body)(up?P.ub:P.db).rect(xc-half,top,bw,bh);
      if(th.border||!th.body)(up?P.uo:P.do).rect(xc-half+0.5,top+0.5,bw-1,Math.max(0,bh-1));
    }
    c.fillStyle=th.upW;c.fill(P.uw);c.fillStyle=th.dnW;c.fill(P.dw);
    c.fillStyle=th.up;c.fill(P.ub);c.fillStyle=th.dn;c.fill(P.db);
    c.lineWidth=1;c.strokeStyle=hollow?th.up:th.upB;c.stroke(P.uo);c.strokeStyle=th.dnB;c.stroke(P.do);
    c.restore();
  }
  _ohlc(c,a,b){
    const d=this.dpr,th=this.th,src=this.bars;
    c.save();c.setTransform(1,0,0,1,0,0);
    const lw=Math.max(1,Math.round(d*(this.bs>10?1.5:1))),tk=Math.max(1,Math.round(this.bs*d*0.38));
    const up=new Path2D(),dn=new Path2D(),y=v=>Math.round(this.toY(v)*d);
    for(let i=a;i<=b;i++){const r=src[i],p=r[4]>=r[1]?up:dn,x=Math.round(this.xOf(i)*d),yh=y(r[2]),yl=y(r[3]);
      p.rect(x-Math.floor(lw/2),Math.min(yh,yl),lw,Math.max(1,Math.abs(yl-yh)));
      p.rect(x-tk,y(r[1])-Math.floor(lw/2),tk,lw);p.rect(x,y(r[4])-Math.floor(lw/2),tk+1,lw)}
    c.fillStyle=th.up;c.fill(up);c.fillStyle=th.dn;c.fill(dn);c.restore();
  }
  _hilo(c,a,b){
    const d=this.dpr,th=this.th;c.save();c.setTransform(1,0,0,1,0,0);
    const bw=this._bodyW(),half=(bw-1)/2,p=new Path2D(),y=v=>Math.round(this.toY(v)*d);
    for(let i=a;i<=b;i++){const r=this.bars[i],x=Math.round(this.xOf(i)*d),yh=y(r[2]),yl=y(r[3]);p.rect(x-half,Math.min(yh,yl),bw,Math.max(1,Math.abs(yl-yh)))}
    c.fillStyle=CE.rgba(th.line,0.75);c.fill(p);c.restore();
  }
  _columns(c,a,b){
    const d=this.dpr,th=this.th;c.save();c.setTransform(1,0,0,1,0,0);
    const bw=this._bodyW(),half=(bw-1)/2,base=Math.round(this.ph*d),up=new Path2D(),dn=new Path2D();
    for(let i=a;i<=b;i++){const r=this.bars[i],pr=i?this.bars[i-1][4]:r[1],x=Math.round(this.xOf(i)*d),yc=Math.round(this.toY(r[4])*d);(r[4]>=pr?up:dn).rect(x-half,yc,bw,Math.max(1,base-yc))}
    c.fillStyle=CE.rgba(th.up,0.6);c.fill(up);c.fillStyle=CE.rgba(th.dn,0.6);c.fill(dn);c.restore();
  }
  _line(c,a,b,t){
    const th=this.th,bars=this.bars,a0=Math.max(0,a-1),b1=Math.min(this.lim,b+1);
    const path=new Path2D();let first=true,px=0;
    for(let i=a0;i<=b1;i++){const x=this.xOf(i),y=this.toY(bars[i][4]);if(first){path.moveTo(x,y);first=false}else if(t==='step'){path.lineTo(x,this.toY(bars[i-1][4]));path.lineTo(x,y)}else path.lineTo(x,y);px=x}
    c.lineWidth=th.lineW||2;c.lineJoin='round';
    if(t==='area'){
      const g=c.createLinearGradient(0,0,0,this.ph);g.addColorStop(0,CE.rgba(th.line,0.32));g.addColorStop(1,CE.rgba(th.line,0.02));
      const f=new Path2D(path);f.lineTo(px,this.ph);f.lineTo(this.xOf(a0),this.ph);f.closePath();c.fillStyle=g;c.fill(f);
      c.strokeStyle=th.line;c.stroke(path);return;
    }
    if(t==='baseline'){
      const by=this.ph/2;
      for(const [col,y0,y1] of [[th.up,0,by],[th.dn,by,this.ph]]){
        c.save();c.beginPath();c.rect(0,y0,this.pw,y1-y0);c.clip();
        const f=new Path2D(path);f.lineTo(px,by);f.lineTo(this.xOf(a0),by);f.closePath();c.fillStyle=CE.rgba(col,0.16);c.fill(f);
        c.strokeStyle=col;c.stroke(path);c.restore();
      }
      c.save();c.setLineDash([4,4]);c.strokeStyle=CE.rgba(th.text,0.5);c.lineWidth=1;c.beginPath();c.moveTo(0,by);c.lineTo(this.pw,by);c.stroke();c.restore();
      return;
    }
    c.strokeStyle=th.line;c.stroke(path);
  }

  // ---------------------------------------------------------------- lapisan atas: crosshair, harga terakhir, replay
  _renderOv(){
    const c=this.octx,th=this.th,d=this.dpr,W=this.W,H=this.H,pw=this.pw,ph=this.ph;
    c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,W,H);
    const lb=this.lastBar();
    const label=(y,txt,bg,fg,sub)=>{
      c.font=this.font();const hh=th.fs+8+(sub?th.fs+2:0);
      const y0=clamp(y-(th.fs+8)/2,0,ph-hh);c.fillStyle=bg;
      c.beginPath();c.roundRect?c.roundRect(pw+1,y0,W-pw-2,hh,3):c.rect(pw+1,y0,W-pw-2,hh);c.fill();
      c.fillStyle=fg;c.textBaseline='middle';c.textAlign='left';c.fillText(txt,pw+7,y0+(th.fs+8)/2);
      if(sub){c.globalAlpha=0.85;c.fillText(sub,pw+7,y0+(th.fs+8)/2+th.fs+2);c.globalAlpha=1}
    };
    const ink=bg=>{const x=CE.hexOf(bg),n=parseInt(x.slice(1),16),l=(0.299*(n>>16&255)+0.587*(n>>8&255)+0.114*(n&255));return l>150?'#0b0f17':'#ffffff'};
    if(this._cmpV.length){                                   // pembanding: % sejak bar acuan di ujung garisnya
      const cols=CE.cmpCols(th);
      this._cmpV.forEach((x,n)=>{
        if(!(x.f>0))return;let k=x.v.length-1;while(k>x.k&&!(x.v[k]>0))k--;
        const y=this.toY(x.v[k]*x.f),r=x.v[k]/x.v[x.k]-1,col=cols[n%cols.length];
        if(y>=0&&y<=ph)label(y,(r>=0?'+':'')+(r*100).toFixed(2)+'%',col,ink(col));
      });
    }
    if(lb&&this.lim>=0){
      const y=this.toY(lb[4]),col=lb[4]>=lb[1]?th.up:th.dn;
      if(th.lastLine&&y>=0&&y<=ph){c.save();c.strokeStyle=col;c.lineWidth=1;c.setLineDash([2,3]);c.beginPath();const yy=(Math.round(y*d)+0.5)/d;c.moveTo(0,yy);c.lineTo(pw,yy);c.stroke();c.restore()}
      let sub=null;
      if(th.countdown&&this.rpl==null&&this.tail){const rem=CE.closeOf(lb[0],this.tf)-Date.now()/1000;if(rem>0&&rem<CE.TF_SEC[this.tf]*1.5+86400*3)sub=CE.fmtDur(rem)}
      if(this.rpl!=null)sub='REPLAY';
      label(clamp(y,0,ph),CE.fmtPrice(lb[4],this.prec),col,ink(col),sub);
    }
    if(this.layer&&this.layer.drawOv){try{this.layer.drawOv(c)}catch(e){console.error(e)}}
    // crosshair
    const cr=this.cross;let cx=null,cy=null,sn=null;
    if(cr&&cr.x<pw&&cr.y<ph){
      cx=cr.x;cy=cr.y;
      // sedang menggambar: crosshair ikut ke titik yang akan ditempatkan (magnet Ctrl / garis lurus Shift)
      if(this.layer&&this.layer.crossSnap){try{sn=this.layer.crossSnap(cr)}catch(e){sn=null}
        if(sn&&sn.x>=0&&sn.x<=pw&&sn.y>=0&&sn.y<=ph){cx=sn.x;cy=sn.y}else sn=null}
    }
    else if(this.xt!=null&&this.bars.length)cx=this.xOfT(this.xt);
    if(this.picking&&cr){                                     // pilih titik mulai replay
      c.save();c.fillStyle='rgba(70,140,255,0.10)';c.fillRect(cr.x,0,pw-cr.x,ph);c.strokeStyle='#4a8cff';c.lineWidth=1.5;c.beginPath();c.moveTo(cr.x,0);c.lineTo(cr.x,ph);c.stroke();
      c.fillStyle='#4a8cff';c.font=this.font(th.fs,'600');c.textAlign='left';c.textBaseline='top';c.fillText('✂ mulai replay di sini',Math.min(cr.x+6,pw-150),8);c.restore();
    }
    const cm=this.curMode();
    if(cx!=null&&cx>=0&&cx<=pw&&(cm!=='arrow'||this.xt!=null&&cy==null)){
      const i=Math.round(this.iOf(cx)),xs=(Math.round(this.xOf(i)*d)+0.5)/d;
      c.save();c.strokeStyle=th.cross;c.lineWidth=1;c.setLineDash(th.crossStyle==='dot'?[1,3]:th.crossStyle==='solid'?[]:[5,4]);
      if(cm==='dot'&&cy!=null){c.fillStyle=th.cross;c.beginPath();c.arc(cx,cy,3,0,Math.PI*2);c.fill()}
      else{c.beginPath();c.moveTo(xs,0);c.lineTo(xs,ph);if(cy!=null){const ys=(Math.round(cy*d)+0.5)/d;c.moveTo(0,ys);c.lineTo(pw,ys)}c.stroke()}
      c.restore();
      const t=this.tOfI(i);
      if(t!=null){
        c.font=this.font();const txt=CE.fmtTime(t,th.tz,this.tf),tw=c.measureText(txt).width+14;
        const x0=clamp(xs-tw/2,0,pw-tw);c.fillStyle=CE.hexOf(th.cross)===CE.hexOf(th.bg)?'#555':th.cross;c.beginPath();c.roundRect?c.roundRect(x0,ph+2,tw,this.axH-4,3):c.rect(x0,ph+2,tw,this.axH-4);c.fill();
        c.fillStyle=ink(c.fillStyle);c.textAlign='center';c.textBaseline='middle';c.fillText(txt,x0+tw/2,ph+this.axH/2);
      }
      if(cy!=null){const p=this.fromY(cy);label(cy,CE.fmtPrice(p,this.prec),th.cross,ink(th.cross))}
    }
    if(sn&&sn.snap){c.save();c.setLineDash([]);c.lineWidth=1.5;c.strokeStyle=th.sel||th.cross;c.beginPath();c.arc(sn.x,sn.y,4.5,0,Math.PI*2);c.stroke();c.restore()}
  }
  curMode(){return (T.CT&&T.CT.state&&T.CT.state.cur)||'cross'}
  tickClock(){if(this.th.countdown&&this.bars.length)this.redrawOv()}

  // ---------------------------------------------------------------- legenda (DOM, kiri atas)
  // bar yang ditunjuk legenda: crosshair / waktu crosshair chart lain, atau bar terakhir (-1 = belum ada data)
  _legIdx(){
    const n=this.lim;if(n<0)return -1;
    let i=n;
    if(this.cross&&this.cross.x<this.pw)i=Math.round(this.iOf(this.cross.x));
    else if(this.xt!=null)i=Math.round(this.iOfT(this.xt));
    return clamp(i,0,n);
  }
  _legend(force){
    const th=this.th;
    this._cmpLeg();
    if(!th.legend){if(this.legV.textContent)this.legV.textContent='';return}
    const i=this._legIdx();if(i<0){this.legV.textContent='';return}
    const src=this.series(),r=src[i],pr=i>0?src[i-1]:null;if(!r)return;
    const key=this.ver+'|'+i+'|'+this.type+'|'+th.up+th.dn+(force?Math.random():'');
    if(key===this._legKey)return;this._legKey=key;
    const f=v=>CE.fmtPrice(v,this.prec),col=r[4]>=r[1]?th.up:th.dn;
    const chg=pr?r[4]-pr[4]:null,pct=pr&&pr[4]?chg/pr[4]*100:null;
    const it=(k,v)=>`<span><i>${k}</i><b style="color:${col}">${v}</b></span>`;
    this.legV.innerHTML=it('O',f(r[1]))+it('H',f(r[2]))+it('L',f(r[3]))+it('C',f(r[4]))+
      (chg!=null?`<span><b style="color:${chg>=0?th.up:th.dn}">${chg>=0?'+':''}${f(chg)} (${pct>=0?'+':''}${pct.toFixed(2)}%)</b></span>`:'')+
      (this.hasVol?`<span><i>Vol</i><b>${CE.fmtVol(r[5])}</b></span>`:'');
  }
  // legenda pembanding (baris ketiga): SIMBOL_UTAMA ±% · [warna] SIMBOL harga ±% [×] ... ; % = sejak bar acuan.
  // Elemen dibuat sekali per daftar pembanding, angka diperbarui di tempat (tombol × tidak diganti di tengah klik).
  _cmpLeg(){
    const L=this.legX,cmp=this.cmp,th=this.th;
    const sig=cmp.length?cmp.map(s=>s.id).join(',')+'|'+th.up+th.dn+th.line+'|'+(this.meta.sym||''):'';
    if(sig!==this._cmpSig){
      this._cmpSig=sig;this._cmpEls=[];L.replaceChildren();
      if(!sig)return;
      const cols=CE.cmpCols(th),tip='% perubahan sejak bar acuan (bar pertama yang terlihat di kiri chart)';
      const chip=(s,k)=>{
        const v=h('span',{class:'v'}),p=h('em');
        L.append(h('span',{class:'cx-cm'+(s?'':' m'),title:tip},s?h('i',{style:{background:cols[k%cols.length]}}):null,
          h('b',null,s?s.sym:this.meta.sym||''),v,p,s?h('button',{type:'button','data-cx':s.id,title:'Hapus pembanding '+s.sym,html:'&times;'}):null));
        this._cmpEls.push({v,p});
      };
      chip(null,0);cmp.forEach((s,k)=>chip(s,k));
    }
    if(!sig)return;
    // bar acuan = bar pertama yang terlihat; chart yang belum berukuran / tanpa bar terlihat: tanpa % (vis() a > b)
    const i=this._legIdx(),B=this.bars,[a,b]=this.lim>=0?this.vis():[0,-1],base=b>=a?B[a]:null;
    const put=(e,txt,cls)=>{if(e.textContent!==txt)e.textContent=txt;if(cls!=null&&e.className!==cls)e.className=cls};
    const pct=(e,r)=>r==null||!isFinite(r)?put(e.p,'',''):put(e.p,(r>=0?'+':'')+(r*100).toFixed(2)+'%',r>=0?'up':'dn');
    pct(this._cmpEls[0],i>=0&&base&&base[4]>0?B[i][4]/base[4]-1:null);
    cmp.forEach((s,k)=>{
      const e=this._cmpEls[k+1],x=this._cmpV.find(z=>z.s===s),q=i>=0?this.cmpAt(s,i):null;
      put(e.v,!s.bars.length?(s.err?'gagal dimuat':'memuat…'):q==null?'—':CE.fmtPrice(q,s.prec));
      pct(e,q!=null&&x&&x.f>0?q/x.v[x.k]-1:null);
    });
  }

  // ---------------------------------------------------------------- interaksi
  _pos(e){const r=this.ov.getBoundingClientRect();return {x:e.clientX-r.left,y:e.clientY-r.top}}
  _bind(){
    const o=this.ov;
    o.addEventListener('pointerdown',e=>this._down(e));
    o.addEventListener('pointermove',e=>this._move(e));
    o.addEventListener('pointerup',e=>this._up(e,false));
    o.addEventListener('pointercancel',e=>this._up(e,true));
    o.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse'&&!this.drag){this.setCross(null);this.layer&&this.layer.hover&&this.layer.hover(null)}});
    o.addEventListener('wheel',e=>this._wheel(e),{passive:false});
    o.addEventListener('dblclick',e=>this._dbl(e));
    o.addEventListener('contextmenu',e=>{e.preventDefault();const p=this._pos(e);if(this.opt.onContext)this.opt.onContext(this,e,p)});
    this.el.addEventListener('keydown',e=>this._key(e));
  }
  inPlot(p){return p.x>=0&&p.x<this.pw&&p.y>=0&&p.y<this.ph}
  _down(e){
    if(this.dead)return;
    if(e.button===2)return;
    try{this.el.focus({preventScroll:true})}catch(_){}
    this.opt.onActivate&&this.opt.onActivate(this);
    const p=this._pos(e);
    this.ptr.set(e.pointerId,p);
    try{this.ov.setPointerCapture(e.pointerId)}catch(_){}
    if(this.ptr.size===2){
      if(this.drag&&this.drag.k==='layer'&&this.layer)this.layer.cancel&&this.layer.cancel();
      const [a,b]=[...this.ptr.values()],mid=(a.x+b.x)/2;
      this.drag={k:'pinch',d0:Math.max(10,Math.abs(a.x-b.x)),bs0:this.bs,i0:this.iOf(mid),y0:(a.y+b.y)/2,lo:this.ps.lo,hi:this.ps.hi};
      return;
    }
    if(this.ptr.size>2)return;
    if(this.picking&&this.inPlot(p)){this.drag={k:'pick'};return}
    if(this.inPlot(p)&&this.layer&&this.layer.down(e,p)){this.drag={k:'layer'};this.setCross(e.pointerType==='mouse'?p:null);return}
    if(p.x>=this.pw&&p.y<this.ph){this._scale();this.drag={k:'py',y0:p.y,lo:this.sc.lo,hi:this.sc.hi};return}
    if(p.y>=this.ph){this.drag={k:'tx',x0:p.x,bs0:this.bs,iR:this.iOf(this.pw)};return}
    this._scale();
    this.drag={k:'pan',x0:p.x,y0:p.y,rOff0:this.rOff,lo:this.sc.lo,hi:this.sc.hi,moved:false,touch:e.pointerType!=='mouse'};
  }
  _move(e){
    if(this.dead)return;
    const p=this._pos(e);
    if(this.ptr.has(e.pointerId))this.ptr.set(e.pointerId,p);
    const d=this.drag;
    if(d&&d.k==='pinch'){
      if(this.ptr.size<2)return;
      const [a,b]=[...this.ptr.values()],mid=(a.x+b.x)/2,dist=Math.max(10,Math.abs(a.x-b.x));
      this.bs=clamp(d.bs0*dist/d.d0,0.4,90);this.rOff=(this.pw-mid)/this.bs-this.lim+d.i0-0.5;
      this._clamp();this.invalidate();this._view();return;
    }
    if(d&&d.k==='layer'){this.layer.move(e,p);if(e.pointerType==='mouse')this.setCross(p);return}
    if(d&&d.k==='pick'){this.setCross(p);return}
    if(d&&d.k==='pan'){
      const dx=p.x-d.x0,dy=p.y-d.y0;
      if(!d.moved&&Math.abs(dx)<4&&Math.abs(dy)<4)return;
      d.moved=true;
      // candle mengikuti jari/pointer (geser ke kanan = isi chart ke kanan, riwayat lama muncul dari kiri). Dulu tandanya
      // terbalik: xOf(i)=pw-(lim-i+rOff+0.5)*bs, jadi rOff BERTAMBAH = isi bergeser ke KIRI.
      this.rOff=d.rOff0-dx/this.bs;
      if(!this.ps.auto){const k=dy/this.sc.h*(d.hi-d.lo)*(this.ps.inv?-1:1);this.ps.lo=d.lo+k;this.ps.hi=d.hi+k}
      this._clamp();this.invalidate();this._view();
      if(!d.touch)this.setCross(p,true);
      return;
    }
    if(d&&d.k==='py'){
      const f=Math.exp((p.y-d.y0)*0.006),mid=(d.lo+d.hi)/2,half=(d.hi-d.lo)/2*f;
      this.ps.auto=false;this.ps.lo=mid-half;this.ps.hi=mid+half;this.invalidate();return;
    }
    if(d&&d.k==='tx'){
      this.bs=clamp(d.bs0*Math.exp((p.x-d.x0)*0.006),0.4,90);
      this.rOff=(this.pw-this.pw)/this.bs-this.lim+d.iR-0.5;
      this._clamp();this.invalidate();this._view();return;
    }
    if(e.pointerType==='mouse'||this.picking){
      this.setCross(p);
      const cm=this.curMode(),cur=p.x>=this.pw&&p.y<this.ph?'ns-resize':p.y>=this.ph?'ew-resize':this.picking?'col-resize':(this.layer&&this.layer.hover?this.layer.hover(p,e):null)||(cm==='arrow'?'default':cm==='dot'?'none':'crosshair');
      if(this.ov.style.cursor!==cur)this.ov.style.cursor=cur;
    }
  }
  _up(e,cancel){
    const p=this._pos(e);
    this.ptr.delete(e.pointerId);
    try{this.ov.releasePointerCapture(e.pointerId)}catch(_){}
    const d=this.drag;
    if(d&&d.k==='pinch'){if(!this.ptr.size)this.drag=null;return}
    this.drag=null;
    if(!d)return;
    if(d.k==='layer'){this.layer.up(e,p,cancel);return}
    if(d.k==='pick'){if(!cancel&&this.opt.onPick)this.opt.onPick(this,clamp(Math.round(this.iOf(p.x)),0,this.lim));return}
    if(d.k==='pan'&&!d.moved&&!cancel){
      if(this.layer&&this.layer.click)this.layer.click(e,p);
      if(d.touch)this.setCross(this.cross?null:p);
    }
  }
  _wheel(e){
    e.preventDefault();
    if(this.drag)return;
    const p=this._pos(e);
    const dy=e.deltaMode===1?e.deltaY*16:e.deltaY,dx=e.deltaMode===1?e.deltaX*16:e.deltaX;
    // geser mendatar touchpad / roda miring: deltaX>0 = gulir ke kanan (isi ke kiri), sama dengan Shift+roda di bawah
    if(Math.abs(dx)>Math.abs(dy)*1.2&&!e.ctrlKey){this.rOff=this.rOff+dx/this.bs;this._clamp();this.invalidate();this._view();return}
    if(p.x>=this.pw&&p.y<this.ph){this._scale();const f=Math.exp(dy*0.0015),mid=(this.sc.lo+this.sc.hi)/2,half=(this.sc.hi-this.sc.lo)/2*f;
      this.ps.auto=false;this.ps.lo=mid-half;this.ps.hi=mid+half;this.invalidate();return}
    if(e.shiftKey){this.rOff=this.rOff+dy/this.bs;this._clamp();this.invalidate();this._view();return}
    this.zoom(Math.exp(-dy*(e.ctrlKey?0.01:0.0016)),Math.min(p.x,this.pw));
  }
  zoom(f,x){
    if(x==null)x=this.pw;
    const i=this.iOf(x),bs=clamp(this.bs*f,0.4,90);
    if(bs===this.bs)return;
    this.bs=bs;this.rOff=(this.pw-x)/bs-this.lim+i-0.5;
    this._clamp();this.invalidate();this._view();
  }
  scroll(bars){this.rOff+=bars;this._clamp();this.invalidate();this._view()}
  _dbl(e){
    const p=this._pos(e);
    if(p.x>=this.pw&&p.y<this.ph){this._autoOn();this.invalidate();return}
    if(p.y>=this.ph){this.resetView();return}
    if(this.layer&&this.layer.dbl)this.layer.dbl(e,p);
  }
  _key(e){
    if(e.target!==this.el)return;
    const k=e.key;
    if(this.rpl!=null&&e.shiftKey&&(k==='ArrowLeft'||k==='ArrowRight'||k==='ArrowDown'))return;   // tombol replay (ditangani app)
    if(k==='ArrowLeft'){this.scroll(e.shiftKey?10:1);e.preventDefault()}
    else if(k==='ArrowRight'){this.scroll(e.shiftKey?-10:-1);e.preventDefault()}
    else if(k==='ArrowUp'){this.zoom(1.15);e.preventDefault()}
    else if(k==='ArrowDown'){this.zoom(1/1.15);e.preventDefault()}
    else if(k==='Home'){this.toRealtime();e.preventDefault()}
  }
  resetView(){this.bs=8;this._autoOn();this.rOff=this.defOff();this._clamp();this.invalidate();this._view()}
  toRealtime(){this.rOff=this.defOff();if(this.free)this._fit=true;this._clamp();this.invalidate();this._view()}
  setScale(o){
    if('log' in o||'inv' in o)this.ps.auto=true;Object.assign(this.ps,o);
    if(this.free&&this.ps.auto){this.ps.auto=false;this._fit=true}      // mode bebas tetap manual: cukup dipas-kan ulang
    this.invalidate();
  }
  setType(t){this.type=t;this.invalidate();this._legend(true)}
  setCross(p,sync=true){
    this.cross=p?{x:p.x,y:p.y}:null;if(p)this.xt=null;
    this.redrawOv();this._legend();
    if(sync&&this.opt.onCross)this.opt.onCross(this,p&&p.x<this.pw?this.tOfI(Math.round(this.iOf(p.x))):null);
  }
  setCrossTime(t){if(this.cross&&t!=null)return;this.cross=null;this.xt=t;this.redrawOv();this._legend()}
  _view(){
    this._legend();
    if(this.opt.onView)this.opt.onView(this);
    if(this.more&&!this.loading&&this.bars.length&&this.iOf(0)<40&&this.opt.onNeedMore)this.opt.onNeedMore(this);
    if(this.rpl!=null&&!this.tail&&!this.loading&&this.lim>this.bars.length-40&&this.opt.onNeedForward)this.opt.onNeedForward(this);
  }
  checkLoad(){this._view()}
  // Gambar PNG: chart + lapisan atas + judul
  snapshot(title){
    const c=document.createElement('canvas');c.width=this.cv.width;c.height=this.cv.height;
    const x=c.getContext('2d');x.drawImage(this.cv,0,0);x.drawImage(this.ov,0,0);
    x.setTransform(this.dpr,0,0,this.dpr,0,0);x.font='600 '+(this.th.fs+2)+'px '+T.FONT;x.fillStyle=this.th.text;x.textBaseline='top';
    x.fillText(title||'',10,8);
    const lb=this.lastBar();
    if(lb){x.font=this.font();x.fillText('O '+CE.fmtPrice(lb[1],this.prec)+'  H '+CE.fmtPrice(lb[2],this.prec)+'  L '+CE.fmtPrice(lb[3],this.prec)+'  C '+CE.fmtPrice(lb[4],this.prec)+'   '+CE.fmtTime(lb[0],this.th.tz,this.tf),10,8+this.th.fs+8)}
    return c;
  }
}
CE.Chart=Chart;
})();
