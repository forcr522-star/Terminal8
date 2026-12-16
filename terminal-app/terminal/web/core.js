(function(){
const T={Views:{},timers:[],charts:[],maps:[],route:null,gen:0,cache:{}};
window.T=T;
T.cache=new Map();T.reqs=new Map();T.inflight=new Map();T.watchers=[];T.state={};
T.TTL={squawk:5e3,dashboard:60e3,ticker:60e3,'intel/feed':60e3,maritime:30e3,'geo/overview':120e3,'market/assets':60e3,'market/heatmap':60e3,'signal/pair':60e3};
T.ttlOf=p=>T.TTL[p]||300e3;
// Indikator jaringan (garis tipis di atas layar) DIHAPUS: polling latar yang sering membuatnya berkedip terus.
// Status memuat tetap terlihat di panel masing-masing (spinner "Memuat…").
T.bg=(fn)=>{T._bg=true;try{return fn()}finally{T._bg=false}};   // panggil fetch sebagai pembaruan latar
T.rawFetch=async(path,params,opt={})=>{
  const q=params?'?'+new URLSearchParams(Object.entries(params).filter(([,v])=>v!==undefined&&v!==null&&v!=='')).toString():'';
  const t0=performance.now();
  const r=await (opt.bg?T.bg(()=>fetch('/api/'+path+q,{credentials:'same-origin'})):fetch('/api/'+path+q,{credentials:'same-origin'}));
  T.ping=Math.round(performance.now()-t0);
  if(r.status===401){location.reload();throw new Error('Sesi berakhir. Memuat ulang…')}
  const j=await r.json();
  if(j&&j.error)throw new Error(j.error);
  return j;
};
T.emit=(key,data)=>{T.watchers.filter(w=>w.key===key&&w.g===T.gen).forEach(w=>w.fn(data))};
// Data disimpan per permintaan. Kunjungan ulang ke menu langsung memakai data tersimpan (tanpa "Memuat…");
// bila sudah lewat TTL atau server menandai ada data baru, data diperbarui di latar belakang dan tampilan
// digambar ulang hanya jika isinya benar-benar berubah.
T.api=(path,params,opt={})=>{
  const q=params?'?'+new URLSearchParams(Object.entries(params).filter(([,v])=>v!==undefined&&v!==null&&v!=='')).toString():'';
  const key=path+q;
  T.reqs.set(key,[path,params]);
  if(T.curMod&&!opt.bg&&!opt.prefetch)T.learn(T.curMod,path,params);
  const fresh=(bg)=>{
    if(T.inflight.has(key))return T.inflight.get(key);
    const p=T.rawFetch(path,params,{bg:bg||opt.bg}).then(d=>{
      const js=JSON.stringify(d),old=T.cache.get(key);
      T.cache.set(key,{data:d,ts:Date.now(),js});T.inflight.delete(key);
      if(old&&old.js!==js)T.emit(key,d);
      return d;
    }).catch(e=>{T.inflight.delete(key);throw e});
    T.inflight.set(key,p);return p;
  };
  const hit=T.cache.get(key);
  let p;
  if(hit&&!opt.force){
    p=Promise.resolve(hit.data);p.cached=true;
    if(Date.now()-hit.ts>T.ttlOf(path))fresh(true).catch(()=>{});
  }else p=fresh(false);
  p.key=key;
  return p;
};
// Untuk tampilan yang menggambar sendiri: tampilkan data tersimpan dulu (bila ada), lalu ambil data terbaru.
// ---------------------------------------------------------------- prefetch menu
// Setiap menu "mengingat" endpoint yang dipakainya (disimpan per browser). Saat kursor menyentuh / jari menekan item
// menu, endpoint itu diambil lebih dulu sehingga ketika menu terbuka datanya sudah ada (lewat tunnel menghemat 1 RTT+).
T.PREFETCH={dashboard:[['dashboard']],macro:[['macro/data',{cc:'US'}]],market:[['market/assets',{cls:'ALL'}]],centralbank:[['cb/overview']],
  fiscal:[['fiscal/overview']],intel:[['squawk',{n:150}]],etf:[['etf/sectors']],participant:[['cot/instrument',{name:'US Dollar Index'}]],
  geo:[['geo/overview']],quant:[['quant/assets']]};
T._learned=(()=>{try{return JSON.parse(localStorage.getItem('tm.prefetch.v1'))||{}}catch(e){return {}}})();
T.learn=(mod,path,params)=>{
  const L=T._learned[mod]||(T._learned[mod]=[]);const k=JSON.stringify([path,params||null]);
  if(L.some(x=>JSON.stringify(x)===k))return;
  L.unshift([path,params||null]);L.length=Math.min(L.length,4);
  clearTimeout(T._lt);T._lt=setTimeout(()=>{try{localStorage.setItem('tm.prefetch.v1',JSON.stringify(T._learned))}catch(e){}},1500);
};
T.prefetch=(mod)=>{
  const list=(T._learned[mod]&&T._learned[mod].length?T._learned[mod]:T.PREFETCH[mod])||[];
  list.slice(0,3).forEach(([path,params])=>{
    const q=params?'?'+new URLSearchParams(Object.entries(params).filter(([,v])=>v!==undefined&&v!==null&&v!=='')).toString():'';
    const hit=T.cache.get(path+q);
    if(hit&&Date.now()-hit.ts<T.ttlOf(path))return;            // masih segar: tidak perlu
    T.bg(()=>T.api(path,params||undefined,{prefetch:true,bg:true})).catch(()=>{});
  });
};
T.cachedThen=async(path,params,fill)=>{
  const g=T.gen;
  const q=params?'?'+new URLSearchParams(Object.entries(params).filter(([,v])=>v!==undefined&&v!==null&&v!=='')).toString():'';
  const hit=T.cache.get(path+q);
  if(hit)fill(hit.data,true);
  const d=await T.api(path,params,{force:true});
  if(g===T.gen)fill(d,false);
  return d;
};
T.refreshActive=()=>{T.watchers.filter(w=>w.g===T.gen).forEach(w=>{const r=T.reqs.get(w.key);if(r)T.api(r[0],r[1],{force:true,bg:true}).catch(()=>{})})};
T.mem=(ns,def)=>T.state[ns]||(T.state[ns]=Object.assign({},def));
// Bus "ducking" audio: sumber suara prioritas (notifikasi yang dibacakan) meminta suara lain (LIVE NEWS TV) mengecil sementara.
// start()/end() berpasangan & dihitung; pendengar dipanggil dengan true saat mulai, false saat semua selesai.
T.duck=(()=>{const L=new Set();let n=0;
  const emit=()=>L.forEach(fn=>{try{fn(n>0)}catch(e){}});
  return {on(fn){L.add(fn);return ()=>L.delete(fn)},start(){n++;if(n===1)emit()},end(){if(n>0){n--;if(!n)emit()}},active:()=>n>0};
})();
// Stream REALTIME dari server (Server-Sent Events /api/stream): berita & notifikasi baru didorong seketika (< 1 dtk).
// Satu koneksi untuk seluruh halaman; tersambung ulang otomatis dan menerima kejadian yang terlewat (Last-Event-ID).
// Polling lama tetap berjalan (lebih jarang) sebagai cadangan bila stream terputus.
T.stream=(()=>{
  const L={};let es=null,ok=false,fails=0,started=false,lastAt=0;
  const fire=(t,d)=>(L[t]||[]).forEach(fn=>{try{fn(d)}catch(e){console.error(e)}});
  function open(){
    if(es||!window.EventSource)return;
    es=new EventSource('/api/stream');
    es.onopen=()=>{ok=true;fails=0;fire('status',true)};
    es.onerror=()=>{ok=false;fire('status',false);
      if(es&&es.readyState===2){es=null;fails++;setTimeout(open,Math.min(30000,1500*fails))}};   // ditutup (mis. sesi habis): coba lagi
    ['news','notify'].forEach(t=>es.addEventListener(t,e=>{lastAt=Date.now();let d;try{d=JSON.parse(e.data)}catch(x){return}fire(t,d)}));
  }
  return {
    on(t,fn){(L[t]||(L[t]=new Set())).add(fn);if(!started){started=true;open()}return ()=>L[t].delete(fn)},
    connected:()=>ok,
    lastAt:()=>lastAt,
    start(){if(!started){started=true;open()}},
  };
})();
T.h=function(tag,props,...kids){
  const e=document.createElement(tag);
  if(props)for(const k in props){
    const v=props[k];
    if(v==null||v===false)continue;
    if(k==='class')e.className=v;
    else if(k==='style'&&typeof v==='object'){for(const sk in v){if(sk.startsWith('--'))e.style.setProperty(sk,v[sk]);else e.style[sk]=v[sk]}}   // '--x': variabel CSS
    else if(k==='html')e.innerHTML=v;
    else if(k.startsWith('on'))e.addEventListener(k.slice(2),v);
    else e.setAttribute(k,v===true?'':v);
  }
  const add=k=>{if(k==null||k===false)return;if(Array.isArray(k))k.forEach(add);else e.append(k.nodeType?k:document.createTextNode(String(k)))};
  kids.forEach(add);
  return e;
};
const h=T.h;
T.esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
T.fmt=(v,d=2)=>v==null||isNaN(v)?'—':Number(v).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
T.pct=(v,d=2)=>v==null||isNaN(v)?'—':(v>0?'+':'')+Number(v).toFixed(d)+'%';
T.cls=v=>v>0?'up':v<0?'dn':'';
T.sgn=(v,d=2)=>v==null||isNaN(v)?'—':(v>0?'+':'')+Number(v).toFixed(d);
T.big=(v,cur='')=>{if(v==null||isNaN(v))return '—';const a=Math.abs(v);const s=a>=1e12?(a/1e12).toFixed(2)+'T':a>=1e9?(a/1e9).toFixed(2)+'B':a>=1e6?(a/1e6).toFixed(2)+'M':a>=1e3?(a/1e3).toFixed(1)+'K':a.toFixed(0);return (v<0?'-':'')+cur+s};
T.ago=ts=>{const s=Math.max(0,Date.now()/1000-ts);if(s<60)return Math.floor(s)+'s';if(s<3600)return Math.floor(s/60)+'m';if(s<86400)return Math.floor(s/3600)+'h';return Math.floor(s/86400)+'d'};
T.badge=(txt,cls)=>h('span',{class:'badge b-'+String(cls||txt).replace(/\s+/g,'-')},txt);
T.every=(ms,fn)=>{const g=T.gen;const id=setInterval(()=>{if(g===T.gen)fn()},ms);T.timers.push(id)};
T.spark=(vals,w=70,hh=18,color)=>{
  const v=(vals||[]).filter(x=>x!=null);if(v.length<2)return '';
  const mn=Math.min(...v),mx=Math.max(...v),rg=mx-mn||1;
  const pts=v.map((x,i)=>(i/(v.length-1)*w).toFixed(1)+','+(hh-2-((x-mn)/rg)*(hh-4)).toFixed(1)).join(' ');
  const c=color||(v[v.length-1]>=v[0]?'#2fe0a5':'#ff5c78');
  return `<svg width="${w}" height="${hh}" viewBox="0 0 ${w} ${hh}"><polyline fill="none" stroke="${c}" stroke-width="1.2" points="${pts}"/></svg>`;
};
T.miniBars=(vals,w=70,hh=18)=>{
  const v=(vals||[]).filter(x=>x!=null);if(!v.length)return '';
  const mx=Math.max(...v.map(Math.abs))||1,bw=w/v.length;
  return `<svg width="${w}" height="${hh}">`+v.map((x,i)=>{const bh=Math.max(1,Math.abs(x)/mx*(hh-2));return `<rect x="${(i*bw+1).toFixed(1)}" y="${(hh-bh).toFixed(1)}" width="${Math.max(1,bw-2).toFixed(1)}" height="${bh.toFixed(1)}" fill="${i===v.length-1?'#f5b544':'#34404f'}"/>`}).join('')+'</svg>';
};
// opts.fh: tinggi body di ponsel/tablet (mis. '260px'); di desktop layar penuh body meregang mengikuti panel (min opts.mh).
// opts.grow: panel mengambil sisa tinggi wadahnya (layar penuh).  opts.cls: kelas tambahan panel.
T.panel=(title,opts={})=>{
  const head=h('div',{class:'ph'},h('span',null,title),h('span',{class:'sp'}),opts.actions||null);
  const bs=Object.assign({},opts.bodyStyle||{});
  if(opts.fh)bs['--h']=opts.fh;
  if(opts.mh)bs['--mh']=opts.mh;
  const body=h('div',{class:'pb'+(opts.np?' np':'')+(opts.fh?' fx':''),style:Object.keys(bs).length?bs:null});
  const el=h('div',{class:'panel'+(opts.grow?' vgrow':'')+(opts.cls?' '+opts.cls:''),style:opts.style||null},head,body);
  return {el,body,head};
};
// LAYAR PENUH: menu memanggil T.fit() saat digambar -> #view tidak bergulir di desktop/laptop/4:3 (>= 900 x 600) dan layar potret
// (>= 700 x 900), isi dibagi flex/grid (ui.css .vfit, susunan potret di hud.css). Ponsel / jendela pendek: bertumpuk.
T.fit=(on=true,cls)=>{const v=document.getElementById('view');if(!v)return;v.classList.toggle('vfit',!!on);if(cls)v.classList.add(cls)};
T.FIT_MQ='(min-width:900px) and (min-height:600px),(orientation:portrait) and (min-width:700px) and (min-height:900px)';
T.fitOn=()=>matchMedia(T.FIT_MQ).matches&&!!document.querySelector('#view.vfit');
// Skala UI (satu "piksel desain" --u, lihat ui.css) untuk ukuran huruf grafik ECharts.
T.us=1;
T.measureScale=()=>{try{const d=document.createElement('div');d.style.cssText='position:absolute;visibility:hidden;width:calc(100*var(--u));height:1px';document.body.append(d);const w=d.getBoundingClientRect().width;d.remove();if(w>0)T.us=Math.max(.85,Math.min(1.25,w/100))}catch(e){}};
T.fs=n=>Math.round(n*T.us*10)/10;
// Grid PENGISI: N elemen dibagi ke baris & kolom tanpa sel kosong (baris terakhir merentang). Di desktop layar penuh grid
// memenuhi tinggi wadah (fr), di ponsel/tablet bertumpuk otomatis. opt.max = kolom maksimum, opt.cols = paksa jumlah kolom.
T.fgrid=(items,opt={})=>{
  items=items.filter(Boolean);
  const n=items.length,max=opt.max||3;
  const cols=opt.cols||(n<=1?1:n===2?2:n===4?2:Math.min(max,n<=6?3:4));
  const rows=Math.max(1,Math.ceil(n/cols));
  const per=[];for(let r=0;r<rows;r++)per.push(Math.ceil((n-r*Math.ceil(n/rows))>0?Math.min(Math.ceil(n/rows),n-per.reduce((a,b)=>a+b,0)):0));
  const gcd=(a,b)=>b?gcd(b,a%b):a,lcm=per.filter(Boolean).reduce((a,b)=>a*b/gcd(a,b),1);
  const g=T.h('div',{class:'vgrid fg'+(opt.cls?' '+opt.cls:''),style:{'--cols':lcm,'--rows':rows,'--mcol':opt.mcol||'420px'}});
  let k=0;per.forEach(c=>{for(let i=0;i<c;i++){const el=items[k++];el.style.setProperty('--span',lcm/c);g.append(el)}});
  return g;
};
T.tabs=(items,active,onSel,cls='')=>{
  const box=h('div',{class:'tabs '+cls});
  const set=id=>{[...box.children].forEach(b=>b.classList.toggle('on',b.dataset.id===String(id)))};
  items.forEach(it=>{const id=typeof it==='object'?it.id:it,label=typeof it==='object'?it.label:it;
    box.append(h('button',{'data-id':id,onclick:()=>{set(id);onSel(id)}},label))});
  set(active);box.set=set;
  return box;
};
T.select=(opts,val,onChange)=>{
  const s=h('select',{onchange:e=>onChange(e.target.value)});
  opts.forEach(o=>{const v=typeof o==='object'?o.v:o,l=typeof o==='object'?o.l:o;s.append(h('option',{value:v,selected:String(v)===String(val)},l))});
  return s;
};
T.NUMRE=/^(?:[-+−]?[$€£¥]?\d[\d.,]*(?:\s?(?:%|bps?|pip|[KMBTkx]|R))?(?:\s?\/\s?[-+−]?[$€£¥]?\d[\d.,]*(?:\s?(?:%|bps?|[KMBT]))?)?|\d{4}-\d{2}(?:-\d{2})?(?:[ T]\d{2}:\d{2}(?::\d{2})?)?|\d{1,2}:\d{2}(?::\d{2})?|—)$/;
T.table=(cols,rows,opt={})=>{
  const t=h('table',{class:'t'});
  t.append(h('thead',null,h('tr',null,cols.map(c=>h('th',{style:c.left?{textAlign:'left'}:null},c.label)))));
  const tb=h('tbody');
  rows.forEach((r,i)=>{
    const tr=h('tr',{class:opt.onRow?'cl':''});
    if(opt.onRow)tr.onclick=()=>{[...tb.children].forEach(x=>x.classList.remove('sel'));tr.classList.add('sel');opt.onRow(r,i)};
    if(opt.selected&&opt.selected(r))tr.classList.add('sel');
    cols.forEach(c=>{
      const raw=c.get?c.get(r):r[c.k];
      const td=h('td',{class:(c.cls?c.cls(raw,r):'')+(c.wrap?' wrap':'')});
      if(c.html)td.innerHTML=c.html(raw,r);
      else if(c.node){const n=c.node(raw,r);if(n!=null)td.append(n.nodeType?n:document.createTextNode(String(n)))}
      else td.textContent=c.fmt?c.fmt(raw,r):(raw==null?'—':raw);
      const tx=td.textContent.trim();
      if(tx==='—'||tx==='-'){td.classList.add('nil');td.title='Data tidak tersedia dari sumber (bukan nilai negatif)'}   // kosong != minus
      else if(!c.wrap&&T.NUMRE.test(tx))td.classList.add('num');   // angka -> huruf mono (rata kolom)
      tr.append(td);
    });
    tb.append(tr);
  });
  t.append(tb);
  return t;
};
T.chart=(el,option,opts={})=>{
  const c=echarts.init(el,null,Object.assign({renderer:'canvas'},opts));
  c.setOption(Object.assign({backgroundColor:'transparent',animation:false,color:T.PALETTE,textStyle:{fontFamily:T.FONT,color:'#93a0b4'}},option),true);
  T.charts.push(c);if(T._own)T._own.charts.push(c);
  const ro=new ResizeObserver(()=>{try{c.resize()}catch(e){}});
  ro.observe(el);c._ro=ro;
  return c;
};
// Tema grafik OBSIDIAN AURORA (ui.css). Palet kategori: urutan tetap emas, sian, magenta, biru, aqua, jingga, violet, hijau -
// lolos cek buta warna (CVD ΔE tetangga >= 11.3, penglihatan normal >= 19.4, kontras >= 3:1 di panel #0b1019). Seri ke-9 dst.
// sebaiknya digabung ('Lainnya'), bukan diberi warna baru.
T.PALETTE=['#d28e05','#1ea7d4','#e24d8b','#338ced','#00a888','#e76624','#9887ef','#0aac23'];
T.FONT='"IBM Plex Sans Condensed","Roboto Condensed","Arial Narrow",sans-serif';
T.MONO='"IBM Plex Mono",ui-monospace,Menlo,Consolas,monospace';
T.axis=(o={})=>{const a=Object.assign({axisLine:{lineStyle:{color:'rgba(120,146,186,.3)'}},axisTick:{show:false},axisLabel:{color:'#8b97ab',fontSize:T.fs(10.5),fontFamily:T.MONO},splitLine:{lineStyle:{color:'rgba(120,146,186,.085)'}}},o);
  if(a.axisLabel&&o.axisLabel&&o.axisLabel.fontSize)a.axisLabel=Object.assign({},a.axisLabel,{fontSize:T.fs(o.axisLabel.fontSize)});return a};
T.grid=(o={})=>Object.assign({left:46,right:14,top:22,bottom:26,containLabel:false},o);
T.tip=(o={})=>Object.assign({trigger:'axis',backgroundColor:'rgba(9,13,21,.96)',borderColor:'rgba(245,181,68,.32)',borderWidth:1,padding:[10,13],extraCssText:'border-radius:12px;box-shadow:0 22px 50px -14px #000,0 0 0 1px rgba(70,217,255,.06),inset 0 1px 0 rgba(255,255,255,.05);',textStyle:{color:'#eaf0f8',fontSize:T.fs(12),fontFamily:T.FONT},axisPointer:{lineStyle:{color:'rgba(70,217,255,.55)',type:'dashed'},crossStyle:{color:'rgba(70,217,255,.55)'}}},o);
T.chartBox=(height)=>h('div',{class:'chart',style:{height:height||'100%'}});
T.world=null;
// Poligon yang melintasi garis tanggal internasional (Rusia, Fiji) dibuat kontinu agar tidak menggambar pita horizontal.
T._fixWorld=d=>{
  const shift=(ring,dx)=>ring.map(c=>[c[0]+dx,c[1]]);
  d.features=d.features.filter(f=>f.properties.n!=='Antarctica').map(f=>{
    const g=f.geometry;if(!g)return f;
    const polys=g.type==='Polygon'?[g.coordinates]:g.coordinates;const out=[];
    polys.forEach(p=>{
      const xs=p[0].map(c=>c[0]);
      if(Math.max(...xs)-Math.min(...xs)>180){
        const fx=p.map(r=>r.map(c=>[c[0]<0?c[0]+360:c[0],c[1]]));
        out.push(fx,fx.map(r=>shift(r,-360)));
      }else out.push(p);
    });
    return {type:'Feature',properties:f.properties,geometry:{type:'MultiPolygon',coordinates:out}};
  });
  return d;
};
T.loadWorld=()=>T.world||(T.world=fetch('vendor/world.geojson'+(window.__V?'?v='+window.__V:'')).then(r=>r.json()).then(T._fixWorld).catch(()=>({type:'FeatureCollection',features:[]})));
T.map=(el,center,zoom)=>{
  const m=L.map(el,{zoomControl:false,attributionControl:false,worldCopyJump:true,preferCanvas:true,minZoom:2,maxZoom:8,zoomSnap:0.5}).setView(center||[20,10],zoom||2);
  T.loadWorld().then(d=>{
    try{m._base=L.geoJSON(d,{interactive:false,style:{fillColor:'#141a22',fillOpacity:1,color:'#2c3448',weight:.6}}).addTo(m);m._base.bringToBack()}catch(e){}
  });
  L.control.zoom({position:'topright'}).addTo(m);
  T.maps.push(m);if(T._own)T._own.maps.push(m);
  // Ukuran peta mengikuti wadahnya, apa pun yang terjadi pada elemen di sekitarnya.
  try{const ro=new ResizeObserver(()=>{try{m.invalidateSize()}catch(e){}});ro.observe(el);m._ro=ro}catch(e){}
  setTimeout(()=>m.invalidateSize(),150);
  return m;
};
T.clearOwned=box=>{
  const o=box&&box._own;if(!o)return;
  o.charts.forEach(c=>{try{c._ro&&c._ro.disconnect();c.dispose()}catch(e){}});
  o.maps.forEach(m=>{try{m._ro&&m._ro.disconnect();m.remove()}catch(e){}});
  T.charts=T.charts.filter(c=>!o.charts.includes(c));T.maps=T.maps.filter(m=>!o.maps.includes(m));
  box._own=null;
};
T.load=async(box,promise,render)=>{
  const g=T.gen,key=promise&&promise.key,vw=document.getElementById('view');
  const draw=async d=>{
    T.clearOwned(box);box.innerHTML='';
    const own={charts:[],maps:[]};box._own=own;T._own=own;
    try{await render(d)}finally{T._own=null}
  };
  if(!(promise&&promise.cached)){T.clearOwned(box);box.innerHTML='';box.append(h('div',{class:'msg loading'},h('i',{class:'spin'}),'Memuat data…'))}
  try{
    const d=await promise;if(g!==T.gen)return;
    await draw(d);
    if(key)T.watchers.push({key,g,fn:async nd=>{
      if(g!==T.gen||!box.isConnected)return;
      const sc=vw?vw.scrollTop:0;
      try{await draw(nd)}catch(e){console.error(e)}
      if(vw)vw.scrollTop=sc;
    }});
  }catch(e){
    if(g!==T.gen)return;
    T.clearOwned(box);box.innerHTML='';box.append(h('div',{class:'msg err'},'Data tidak tersedia: '+e.message));
  }
};
T.dispose=()=>{
  T.gen++;
  T.watchers=[];
  T.timers.forEach(t=>{try{typeof t==='function'?t():clearInterval(t)}catch(e){}});T.timers=[];   // id interval atau fungsi pembersih
  T.charts.forEach(c=>{try{c._ro&&c._ro.disconnect();c.dispose()}catch(e){}});T.charts=[];
  T.maps.forEach(m=>{try{m._ro&&m._ro.disconnect();m.remove()}catch(e){}});T.maps=[];
};
T.countries=[['US','UNITED STATES'],['CN','CHINA'],['EU','EURO ZONE'],['JP','JAPAN'],['GB','UNITED KINGDOM'],['CA','CANADA'],['AU','AUSTRALIA'],['ID','INDONESIA'],['CH','SWITZERLAND'],['NZ','NEW ZEALAND']];
T.cname=cc=>(T.countries.find(c=>c[0]===cc)||[0,cc])[1];
T.heat=(v,max)=>{if(v==null)return 'transparent';const a=Math.min(1,Math.abs(v)/(max||1));return v>=0?`rgba(33,201,147,${(0.12+a*0.5).toFixed(2)})`:`rgba(255,91,107,${(0.12+a*0.5).toFixed(2)})`};
T.modules=[
  ['dashboard','▦','DASHBOARD'],['live','▶','LIVE TV & WEBCAM'],['signal','◈','SIGNAL'],['heatmap','▩','HEATMAP & FOOTPRINT'],['macro','◔','MACRO'],['market','▤','MARKET'],['centralbank','⌂','CENTRAL BANK'],['fiscal','▥','FISCAL POLICY'],['intel','◉','MARKET INTELLIGENCE'],
  ['etf','◫','ETF'],['financials','$','FINANCIALS'],['participant','◐','MARKET PARTICIPANT'],['geo','◍','GEOPOLITICAL RISK'],['supply','⇄','SUPPLY CHAIN'],['quant','∿','QUANTITATIVE'],['futures','≋','FUTURES'],
  ['thinking','◌','THINKING']
];
})();
