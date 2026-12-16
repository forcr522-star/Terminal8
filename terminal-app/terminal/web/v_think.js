(function(){
// Menu THINKING — PETA OPERASI TERMINAL.
// Peta: SUMBER (RSS · kueri berita · Telegram · Bluesky · data & feed) -> SERVER -> DATABASE & TERMINAL (browser), dan 6 agent
// dengan SEMUA kabel lama: server->news, news->analis 2..5, news->febrian, rantai server->teknikal->...->quant->febrian.
// Sinyal antar-agent tetap DIROUTESKAN LEWAT AGENT 1 (NEWS): 2->6 = 2->1 lalu 1->6.
// Bola hanya muncul untuk kejadian NYATA (tanpa animasi permanen): pulse bus agent (thinking/state) dan, dari thinking/ops,
// pemeriksaan sumber berita, permintaan data server, penulisan database, event stream ke browser.
// Kabel menyala (glow + aliran) selama ada bola yang melintas; node yang menerima bola berkedip.
// Panel: AGENT · PEKERJAAN BERJALAN · ARUS DATA · JARINGAN BERITA · SUMBER & KESEHATAN · PENCATATAN DATABASE · LOG + KONTEKS DUNIA.
const h=T.h;
const NS='http://www.w3.org/2000/svg';
const NAME={news:'NEWS & DATA',technical:'TEKNIKAL',fundamental:'FUNDAMENTAL',volume:'VOLUME / LIQUIDITY',quant:'QUANTITATIVE',febrian:'FEBRIAN DEVELOPER'};
const CARD={server:'SERVER',terminal:'TERMINAL',db:'DATABASE',news:'NEWS',technical:'TEKNIKAL',fundamental:'FUNDAMENTAL',volume:'VOLUME',
  quant:'QUANT',febrian:'FEBRIAN DEV',rss:'RSS / ATOM',query:'KUERI BERITA',tg:'TELEGRAM',bsky:'BLUESKY',api:'DATA & FEED'};
const CARD_S={rss:'RSS',query:'KUERI',tg:'TELEGRAM',bsky:'BLUESKY',api:'DATA'};          // kartu sumber kecil (peta tegak)
const AGENTNO={news:1,technical:2,fundamental:3,volume:4,quant:5,febrian:6};
const ORDER=['news','technical','fundamental','volume','quant','febrian'];
const SRC=['rss','query','tg','bsky','api'];
const ST={work:['BEKERJA','#3b82f6'],ok:['SIAP','#2fe0a5'],idle:['MENUNGGU','#94a3b8'],error:['ERROR','#ff5c78'],off:['OFF','#5b6170']};
// Aksen warna tiap kotak (kartu, badge, ikon, titik status) dan warna bola per jenis kejadian.
const AC={server:'#60a5fa',terminal:'#46d9ff',db:'#f5b544',news:'#38bdf8',technical:'#22d3ee',fundamental:'#fbbf24',volume:'#34d399',
  quant:'#a78bfa',febrian:'#f472b6',rss:'#f59e0b',query:'#c084fc',tg:'#38bdf8',bsky:'#818cf8',api:'#2fe0a5'};
const PK={request:'#f59e0b',deliver:'#38bdf8',data:'#2fe0a5',rss:'#f59e0b',query:'#c084fc',tg:'#38bdf8',bsky:'#818cf8',api:'#2fe0a5',
  fail:'#ff5c78',news:'#2fe0a5',INSERT:'#f5b544',REPLACE:'#fbbf24',UPDATE:'#22d3ee',DELETE:'#ff5c78',other:'#94a3b8',sse:'#46d9ff'};
const KIND_NODE={rss:'rss',gnews:'query',bing:'query',tg:'tg',bsky:'bsky'};
const KIND_LBL={rss:'RSS',gnews:'GOOGLE',bing:'BING',tg:'TELEGRAM',bsky:'BLUESKY'};
// Ikon vektor 20x20 (titik pusat 0,0) — selalu pas di dalam badge, tidak bergantung font emoji.
const ICONS={
  server:'<rect x="-8" y="-7.6" width="16" height="6.6" rx="1.3"/><rect x="-8" y="1" width="16" height="6.6" rx="1.3"/><path d="M-4.8,-4.3h.01M-4.8,4.3h.01M-1.6,-4.3h5.6M-1.6,4.3h5.6"/>',
  db:'<ellipse cx="0" cy="-5.6" rx="7.6" ry="3"/><path d="M-7.6,-5.6v11.2c0,1.66 3.4,3 7.6,3s7.6-1.34 7.6-3v-11.2"/><path d="M-7.6,0c0,1.66 3.4,3 7.6,3s7.6-1.34 7.6-3"/>',
  terminal:'<rect x="-8.6" y="-7.4" width="17.2" height="11.6" rx="1.6"/><path d="M-3.4,8.2h6.8M0,4.2v4"/><path d="M-5.4,-3.6l2.4,2.2-2.4,2.2M-0.4,0.8h4"/>',
  news:'<rect x="-7.8" y="-6.6" width="15.6" height="13.2" rx="2.2"/><path d="M-4.4,-3.2h8.8M-4.4,0.2h8.8M-4.4,3.6h5.4"/>',
  technical:'<path d="M-7.6,-6.4v12.8h15.2"/><path d="M-5.6,3.2l4-5.4 3,2.8 4.4-6"/>',
  fundamental:'<circle cx="0" cy="0" r="7.8"/><path d="M0,-4.4v8.8"/><path d="M2.6,-2.4c-.6-.9-1.5-1.4-2.6-1.4-1.4,0-2.4.8-2.4,1.9 0,1.2 1.1,1.6 2.5,1.9 1.5.3 2.6.8 2.6,2.1 0,1.2-1.1,2-2.7,2-1.2,0-2.2-.5-2.8-1.4"/>',
  volume:'<path d="M-7.6,-4.2 0,-8 7.6,-4.2v8.4L0,8 -7.6,4.2Z"/><path d="M-7.6,-4.2 0,-0.4 7.6,-4.2"/><path d="M0,-0.4v8.4"/>',
  quant:'<path d="M6.4,-6.6H-6.4L0,0l-6.4,6.6H6.4"/>',
  febrian:'<circle cx="0" cy="-3.4" r="3.8"/><path d="M-7.2,7.8c0-3.9 3.2-6.3 7.2-6.3s7.2,2.4 7.2,6.3"/>',
  rss:'<path d="M-6.6,-6.6a13.2,13.2 0 0 1 13.2,13.2"/><path d="M-6.6,-1.8a8.4,8.4 0 0 1 8.4,8.4"/><circle cx="-5" cy="5" r="1.7"/>',
  query:'<circle cx="-1.6" cy="-1.6" r="5.6"/><path d="M2.6,2.6l5,5"/>',
  tg:'<path d="M-8,-0.6 7.8,-7.2 4.6,7.6 -0.8,3.2Z"/><path d="M-0.8,3.2 7.8,-7.2"/>',
  bsky:'<circle cx="0" cy="3.6" r="1.7"/><path d="M-4.6,-0.2a6.4,6.4 0 0 1 9.2,0"/><path d="M-7.8,-3.6a11,11 0 0 1 15.6,0"/>',
  api:'<path d="M-3,-7.4c-2.4,0-3,1-3,3v2.2c0,1.2-.8,2.2-2.2,2.2 1.4,0 2.2,1 2.2,2.2v2.2c0,2 .6,3 3,3"/><path d="M3,-7.4c2.4,0 3,1 3,3v2.2c0,1.2.8,2.2 2.2,2.2-1.4,0-2.2,1-2.2,2.2v2.2c0,2-.6,3-3,3"/>'
};
// Tiga susunan peta: LEBAR (panel mendatar), MID (sel ~4:3, mis. 1024x768) dan TEGAK (ponsel / panel sempit). Kunci kabel sama di semuanya;
// fit() memilih susunan dengan skala terbesar untuk ukuran sel peta saat ini.
const LAYOUT={
  wide:{w:1000,h:496,geo:{
      rss:{x:14,y:26,w:146,h:72},query:{x:14,y:117,w:146,h:72},tg:{x:14,y:208,w:146,h:72},bsky:{x:14,y:299,w:146,h:72},api:{x:14,y:390,w:146,h:72},
      terminal:{x:212,y:18,w:128,h:92},server:{x:212,y:194,w:128,h:108},db:{x:212,y:386,w:128,h:92},
      news:{x:468,y:18,w:140,h:92},
      technical:{x:396,y:392,w:122,h:86},fundamental:{x:536,y:392,w:122,h:86},volume:{x:676,y:392,w:122,h:86},quant:{x:816,y:392,w:122,h:86},
      febrian:{x:852,y:196,w:134,h:100}},
    edges:{
      'rss-server':['M160,62 C188,62 184,214 212,214','ln-src'],'query-server':['M160,153 C188,153 184,231 212,231','ln-src'],
      'tg-server':['M160,244 C188,244 184,248 212,248','ln-src'],'bsky-server':['M160,335 C188,335 184,265 212,265','ln-src'],
      'api-server':['M160,426 C188,426 184,282 212,282','ln-src'],
      'server-terminal':['M276,194 V110','ln-out'],'server-db':['M276,302 V386','ln-db'],
      'server-news':['M340,214 H384 V64 H468','ln-power'],
      'news-technical':['M538,110 C538,262 457,252 457,392','ln-news'],'news-fundamental':['M538,110 C538,282 597,272 597,392','ln-news'],
      'news-volume':['M538,110 C538,282 737,272 737,392','ln-news'],'news-quant':['M538,110 C538,262 877,252 877,392','ln-news'],
      'news-febrian':['M608,48 H919 V196','ln-power'],
      'server-technical':['M340,282 H368 V435 H396','ln-chain'],'technical-fundamental':['M518,435 H536','ln-chain'],
      'fundamental-volume':['M658,435 H676','ln-chain'],'volume-quant':['M798,435 H816','ln-chain'],'quant-febrian':['M938,435 H964 V296','ln-chain']}},
  mid:{w:740,h:530,geo:{
      rss:{x:10,y:12,w:136,h:68},query:{x:10,y:92,w:136,h:68},tg:{x:10,y:172,w:136,h:68},bsky:{x:10,y:252,w:136,h:68},api:{x:10,y:332,w:136,h:68},
      terminal:{x:178,y:12,w:124,h:92},server:{x:178,y:150,w:124,h:108},db:{x:178,y:308,w:124,h:92},
      news:{x:420,y:12,w:136,h:92},
      technical:{x:200,y:430,w:120,h:86},fundamental:{x:332,y:430,w:120,h:86},volume:{x:464,y:430,w:120,h:86},quant:{x:596,y:430,w:120,h:86},
      febrian:{x:600,y:170,w:134,h:96}},
    edges:{
      'rss-server':['M146,46 C164,46 160,170 178,170','ln-src'],'query-server':['M146,126 C164,126 160,187 178,187','ln-src'],
      'tg-server':['M146,206 C164,206 160,204 178,204','ln-src'],'bsky-server':['M146,286 C164,286 160,221 178,221','ln-src'],
      'api-server':['M146,366 C164,366 160,238 178,238','ln-src'],
      'server-terminal':['M240,150 V104','ln-out'],'server-db':['M240,258 V308','ln-db'],
      'server-news':['M302,170 H360 V58 H420','ln-power'],
      'news-technical':['M488,104 C488,280 260,260 260,430','ln-news'],'news-fundamental':['M488,104 C488,290 392,280 392,430','ln-news'],
      'news-volume':['M488,104 C488,290 524,280 524,430','ln-news'],'news-quant':['M488,104 C488,280 656,260 656,430','ln-news'],
      'news-febrian':['M556,40 H667 V170','ln-power'],
      'server-technical':['M302,240 H318 V414 H186 V473 H200','ln-chain'],'technical-fundamental':['M320,473 H332','ln-chain'],
      'fundamental-volume':['M452,473 H464','ln-chain'],'volume-quant':['M584,473 H596','ln-chain'],'quant-febrian':['M716,473 H725 V266','ln-chain']}},
  tall:{w:600,h:668,geo:{
      rss:{x:11,y:12,w:108,h:66},query:{x:129,y:12,w:108,h:66},tg:{x:247,y:12,w:108,h:66},bsky:{x:365,y:12,w:108,h:66},api:{x:483,y:12,w:108,h:66},
      terminal:{x:20,y:138,w:150,h:92},server:{x:225,y:130,w:150,h:108},db:{x:430,y:138,w:150,h:92},
      news:{x:230,y:296,w:140,h:92},
      technical:{x:12,y:446,w:132,h:86},fundamental:{x:158,y:446,w:132,h:86},volume:{x:304,y:446,w:132,h:86},quant:{x:450,y:446,w:132,h:86},
      febrian:{x:225,y:566,w:150,h:88}},
    edges:{
      'rss-server':['M65,78 C65,106 255,102 255,130','ln-src'],'query-server':['M183,78 C183,106 277,102 277,130','ln-src'],
      'tg-server':['M301,78 C301,104 300,104 300,130','ln-src'],'bsky-server':['M419,78 C419,106 323,102 323,130','ln-src'],
      'api-server':['M537,78 C537,106 345,102 345,130','ln-src'],
      'server-terminal':['M225,184 H170','ln-out'],'server-db':['M375,184 H430','ln-db'],
      'server-news':['M300,238 V296','ln-power'],
      'news-technical':['M300,388 C300,420 78,414 78,446','ln-news'],'news-fundamental':['M300,388 C300,424 224,410 224,446','ln-news'],
      'news-volume':['M300,388 C300,424 370,410 370,446','ln-news'],'news-quant':['M300,388 C300,420 516,414 516,446','ln-news'],
      'news-febrian':['M370,330 H594 V636 H375','ln-power'],
      'server-technical':['M232,238 V262 H40 V446','ln-chain'],'technical-fundamental':['M144,489 H158','ln-chain'],
      'fundamental-volume':['M290,489 H304','ln-chain'],'volume-quant':['M436,489 H450','ln-chain'],'quant-febrian':['M516,532 V600 H375','ln-chain']}}
};

// Rute sinyal agent: semua lewat AGENT 1. Kunci kabel = "a-b" (arah dibaca dari urutan).
function edge(lay,a,b){const E=LAYOUT[lay].edges;return E[a+'-'+b]?[a+'-'+b,false]:E[b+'-'+a]?[b+'-'+a,true]:null}
function route(lay,src,dst){
  const G=LAYOUT[lay].geo;
  if(!G[src]||!G[dst]||src===dst)return [];
  if(src==='news'||dst==='news'){const e=edge(lay,src,dst);return e?[[src,dst,e]]:[]}
  const a=edge(lay,src,'news'),b=edge(lay,'news',dst);
  return (a&&b)?[[src,'news',a],['news',dst,b]]:[];
}

function nodeSvg(id,b){
  const ac=AC[id],isSrc=SRC.includes(id),compact=isSrc&&b.w<120,agent=!!AGENTNO[id];
  let inner='';
  if(isSrc&&!compact){
    const cx=b.x+25,cy=b.y+b.h/2;
    inner=`<g class="tn-badge" transform="translate(${cx} ${cy})"><circle class="tn-ring" r="15"/><g class="tn-ico" transform="scale(.86)">${ICONS[id]}</g></g>`+
      `<text x="${b.x+47}" y="${b.y+25}" class="tn-nm tn-l">${CARD[id]}</text>`+
      `<text x="${b.x+47}" y="${b.y+42}" class="tn-st tn-l" data-c="${id}" data-w="${b.w-55}">—</text>`+
      `<text x="${b.x+47}" y="${b.y+57}" class="tn-m tn-l" data-m="${id}" data-w="${b.w-55}">—</text>`;
  }else if(compact){
    const cx=b.x+b.w/2;
    inner=`<g class="tn-badge" transform="translate(${cx} ${b.y+20})"><circle class="tn-ring" r="12.5"/><g class="tn-ico" transform="scale(.72)">${ICONS[id]}</g></g>`+
      `<text x="${cx}" y="${b.y+46}" class="tn-nm">${CARD_S[id]}</text>`+
      `<text x="${cx}" y="${b.y+59}" class="tn-m" data-m="${id}" data-w="${b.w-10}">—</text>`;
  }else{
    const cx=b.x+b.w/2,by=b.y+26;
    inner=`<g class="tn-badge" transform="translate(${cx} ${by})"><circle class="tn-ring" r="17"/><g class="tn-ico">${ICONS[id]}</g></g>`+
      `<text x="${cx}" y="${by+30}" class="tn-nm">${agent?AGENTNO[id]+' · ':''}${CARD[id]}</text>`+
      `<text x="${cx}" y="${by+44}" class="tn-st" data-st="${id}" data-w="${b.w-14}">${id==='server'?'ONLINE':'—'}</text>`+
      (b.h>=90&&!agent?`<text x="${cx}" y="${by+58}" class="tn-m" data-m="${id}" data-w="${b.w-14}">—</text>`:'')+
      (id==='server'?`<text x="${cx}" y="${by+72}" class="tn-m" data-m2="server" data-w="${b.w-14}">—</text>`:'')+
      (agent?`<rect class="tn-pbg" x="${b.x+14}" y="${b.y+b.h-10}" width="${b.w-28}" height="3"/><rect class="tn-pfg" data-p="${id}" x="${b.x+14}" y="${b.y+b.h-10}" width="0" height="3"/>`:'');
  }
  const kind=agent?'tn-agent':isSrc?'tn-src':'tn-core';
  return `<g class="tn ${kind}" data-id="${id}" style="--ac:${ac}">`+
    `<rect class="tn-card" x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="12"/>`+
    `<rect class="tn-inner" x="${b.x+.6}" y="${b.y+.6}" width="${b.w-1.2}" height="${b.h-1.2}" rx="11.4"/>`+
    `<circle class="tn-dot" cx="${b.x+b.w-11}" cy="${b.y+11}" r="2.6"/>${inner}</g>`;
}

function buildSvg(lay){
  const L=LAYOUT[lay];
  const links=Object.entries(L.edges).map(([k,[d,cls]])=>`<path id="ln-${k}" class="${cls}" d="${d}"/>`).join('');
  const nodes=Object.entries(L.geo).map(([id,b])=>nodeSvg(id,b)).join('');
  return `<svg class="think-svg" viewBox="0 0 ${L.w} ${L.h}" preserveAspectRatio="xMidYMid meet" data-lay="${lay}">
    <defs>
      <radialGradient id="tg-bg" cx="46%" cy="38%" r="96%"><stop offset="0" stop-color="#101820"/><stop offset=".48" stop-color="#080c12"/><stop offset="1" stop-color="#030507"/></radialGradient>
      <radialGradient id="tg-halo" cx="30%" cy="15%" r="52%"><stop offset="0" stop-color="#f5b544" stop-opacity=".09"/><stop offset=".46" stop-color="#f5b544" stop-opacity=".03"/><stop offset="1" stop-color="#f5b544" stop-opacity="0"/></radialGradient>
      <radialGradient id="tg-halo2" cx="86%" cy="51%" r="43%"><stop offset="0" stop-color="#2fe0a5" stop-opacity=".07"/><stop offset=".48" stop-color="#2fe0a5" stop-opacity=".025"/><stop offset="1" stop-color="#2fe0a5" stop-opacity="0"/></radialGradient>
      <radialGradient id="tg-halo3" cx="12%" cy="62%" r="44%"><stop offset="0" stop-color="#46d9ff" stop-opacity=".08"/><stop offset=".5" stop-color="#46d9ff" stop-opacity=".025"/><stop offset="1" stop-color="#46d9ff" stop-opacity="0"/></radialGradient>
      <pattern id="tg-grid" width="48" height="48" patternUnits="userSpaceOnUse">
        <path d="M48 0H0V48" fill="none" stroke="#46d9ff" stroke-opacity=".07" stroke-width="1"/>
        <path d="M24 0V48M0 24H48" fill="none" stroke="#46d9ff" stroke-opacity=".025" stroke-width="1"/>
      </pattern>
      <radialGradient id="tg-vignette" cx="50%" cy="50%" r="74%"><stop offset=".6" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".46"/></radialGradient>
      <linearGradient id="tg-card" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#121a24"/><stop offset=".62" stop-color="#0c1118"/><stop offset="1" stop-color="#080b10"/></linearGradient>
      <linearGradient id="tg-cardLive" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#231c10"/><stop offset=".62" stop-color="#15120c"/><stop offset="1" stop-color="#0c0b09"/></linearGradient>
      <linearGradient id="tg-power" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#38bdf8" stop-opacity=".35"/><stop offset="1" stop-color="#38bdf8" stop-opacity=".78"/></linearGradient>
      <linearGradient id="tg-news" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f59e0b" stop-opacity=".6"/><stop offset="1" stop-color="#f59e0b" stop-opacity=".18"/></linearGradient>
      <linearGradient id="tg-src" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#46d9ff" stop-opacity=".16"/><stop offset="1" stop-color="#46d9ff" stop-opacity=".5"/></linearGradient>
      <filter id="tglow" x="-70%" y="-70%" width="240%" height="240%"><feGaussianBlur stdDeviation="2.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    </defs>
    <rect x="-2000" y="-1400" width="5000" height="4000" fill="url(#tg-bg)"/>
    <rect x="-2000" y="-1400" width="5000" height="4000" fill="url(#tg-halo)"/>
    <rect x="-2000" y="-1400" width="5000" height="4000" fill="url(#tg-halo2)"/>
    <rect x="-2000" y="-1400" width="5000" height="4000" fill="url(#tg-halo3)"/>
    <rect x="-2000" y="-1400" width="5000" height="4000" fill="url(#tg-grid)"/>
    <rect x="-2000" y="-1400" width="5000" height="4000" fill="url(#tg-vignette)"/>
    <g id="t-zoom"><g id="t-links">${links}</g><g id="t-packets"></g><g id="t-nodes">${nodes}</g></g>
  </svg>`;
}

// ---------------------------------------------------------------------------------------------------- format
const nf=v=>v==null||isNaN(v)?'—':Number(v).toLocaleString('id-ID');
const n1=v=>v==null||isNaN(v)?'—':Number(v).toLocaleString('id-ID',{maximumFractionDigits:1});
const clock=t=>t?new Date(t*1000).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit',second:'2-digit'}):'—';
const dur=s=>s==null||isNaN(s)?'—':s<1?Math.round(s*1000)+' ms':s<90?n1(s)+' dtk':s<5400?Math.round(s/60)+' mnt':s<172800?n1(s/3600)+' jam':Math.round(s/86400)+' hari';
const every=s=>!s?'—':s<60?'tiap '+n1(s)+' dtk':s<3600?'tiap '+Math.round(s/60)+' mnt':s<86400?'tiap '+n1(s/3600)+' jam':'tiap '+Math.round(s/86400)+' hari';
const pct=(a,b)=>b?Math.round(a/b*100)+'%':'—';
const okOf=r=>r.ok!=null?!!r.ok:(r.st==='ok'||(typeof r.st==='number'&&r.st<400));
const kv=(l,v,c)=>h('span',{class:'tk-kv'+(c?' '+c:'')},h('i',null,l),h('b',null,v));

T.Views.thinking=function(root){
  const g=T.gen,admin=T.role==='admin';
  T.fit(true,'v-think');
  const shell=h('div',{class:'tko'});   // (.tk dipakai item ticker di bar atas)
  const head=h('div',{class:'tk-head'});
  const map=h('div',{class:'tk-map',title:'Gulir untuk zoom · seret untuk menggeser · klik 2x untuk reset'});
  const lgd=h('div',{class:'tk-lgd'},
    ...[['RSS',PK.rss],['KUERI',PK.query],['TELEGRAM',PK.tg],['BLUESKY',PK.bsky],['DATA',PK.api],['GAGAL',PK.fail],['DB',PK.INSERT],['STREAM',PK.sse],
      ['MINTA AGENT',PK.request],['KIRIM AGENT',PK.deliver]].map(([l,c])=>h('span',null,h('i',{style:{background:c}}),l)));
  const live=h('div',{class:'tk-live'});
  const mv=h('div',{class:'tk-mapv'});            // area SVG; legenda di bawahnya (tidak menutupi node)
  lgd.append(live);                                // LIVE di ujung kanan bar legenda (tidak pernah menutupi node)
  map.append(mv,lgd);
  const P={};
  const mk=(id,title)=>{const x=h('span',{class:'tk-phx'});const p=T.panel(title,{np:1,cls:'tk-p tk-'+id,actions:x});p.x=x;P[id]=p;return p.el};
  shell.append(head,map,mk('agent','Agent · kerja & data'),mk('jobs','Pekerjaan berjalan'),mk('flow','Arus data · server ⇄ sumber'),
    mk('news','Jaringan berita · cek & temuan'),mk('src','Sumber & kesehatan'),mk('db','Pencatatan · database'),mk('log','Log agent · konteks dunia'));
  root.append(shell);
  let svg=null,zoomG=null,pk=null,lay=null;
  const seen=new Set();
  let lastState=null,lastOps=null;

  // ---------------------------------------------------------------------------------------------- peta: susunan & zoom
  const view={x:0,y:0,w:1000,h:496};
  let z=1,tx=0,ty=0;
  function build(next){
    lay=next;
    stopPackets();
    mv.innerHTML=buildSvg(lay);
    svg=mv.querySelector('svg');zoomG=svg.querySelector('#t-zoom');pk=svg.querySelector('#t-packets');
    z=1;tx=0;ty=0;
    if(lastState)nodeStatus(lastState);
    if(lastOps)nodeMetrics(lastOps);
  }
  function fit(){
    const r=mv.getBoundingClientRect();
    if(!r.width||!r.height)return;
    const sc=id=>Math.min(r.width/LAYOUT[id].w,r.height/LAYOUT[id].h);
    let want=['wide','mid','tall'].reduce((a,b)=>sc(b)>sc(a)?b:a);
    if(lay&&want!==lay&&sc(want)<sc(lay)*1.04)want=lay;
    if(want!==lay)build(want);
    const L=LAYOUT[lay];
    // skala tetap: peta mengisi bingkai tanpa letterbox (viewBox mengikuti rasio panel); tidak membesar tanpa batas
    const k=Math.max(0.3,Math.min(1.3,Math.min(r.width/L.w,r.height/L.h)));
    view.w=r.width/k;view.h=r.height/k;
    view.x=(L.w-view.w)/2;view.y=(L.h-view.h)/2;
    svg.setAttribute('viewBox',`${view.x.toFixed(2)} ${view.y.toFixed(2)} ${view.w.toFixed(2)} ${view.h.toFixed(2)}`);
    clamp();
  }
  // Geser dibatasi: gambar lebih kecil dari jendela -> di tengah; lebih besar -> tanpa ruang kosong di tepi.
  function clamp(){
    if(!zoomG)return;
    const L=LAYOUT[lay],sw=z*L.w,sh=z*L.h;
    tx=sw<=view.w?view.x+(view.w-sw)/2:Math.max(view.x+view.w-sw,Math.min(view.x,tx));
    ty=sh<=view.h?view.y+(view.h-sh)/2:Math.max(view.y+view.h-sh,Math.min(view.y,ty));
    zoomG.setAttribute('transform',`translate(${tx.toFixed(2)} ${ty.toFixed(2)}) scale(${z.toFixed(3)})`);
    map.style.cursor=z>1.001?'grab':'default';
  }
  function toVB(clientX,clientY){
    const r=svg.getBoundingClientRect(),k=r.width/view.w;
    return {x:view.x+(clientX-r.left)/k,y:view.y+(clientY-r.top)/k,k};
  }
  function zoomAt(clientX,clientY,factor){
    const p=toVB(clientX,clientY);
    const nz=Math.max(1,Math.min(2.6,z*factor));
    if(nz===z)return;
    tx=p.x-(p.x-tx)*(nz/z);ty=p.y-(p.y-ty)*(nz/z);
    z=nz;clamp();
  }
  map.addEventListener('wheel',e=>{e.preventDefault();zoomAt(e.clientX,e.clientY,e.deltaY<0?1.16:1/1.16)},{passive:false});
  map.addEventListener('dblclick',()=>{z=1;tx=0;ty=0;clamp()});
  let drag=null;
  map.addEventListener('pointerdown',e=>{if(z<=1)return;drag={x:e.clientX,y:e.clientY,tx,ty};map.setPointerCapture(e.pointerId);map.style.cursor='grabbing'});
  map.addEventListener('pointermove',e=>{
    if(!drag)return;
    const k=toVB(e.clientX,e.clientY).k;
    tx=drag.tx+(e.clientX-drag.x)/k;ty=drag.ty+(e.clientY-drag.y)/k;clamp();
  });
  const endDrag=()=>{drag=null;map.style.cursor=z>1?'grab':'default'};
  map.addEventListener('pointerup',endDrag);map.addEventListener('pointercancel',endDrag);
  if(window.ResizeObserver){const ro=new ResizeObserver(()=>fit());ro.observe(mv);T.timers.push(()=>ro.disconnect())}
  else{window.addEventListener('resize',fit);T.timers.push(()=>window.removeEventListener('resize',fit))}

  // ---------------------------------------------------------------------------------------------- bola & kabel menyala
  // Bola digerakkan JS di sepanjang kabel (getPointAtLength), bukan SMIL <animateMotion> (dulu bola "nyasar" di titik 0,0).
  // Bola tidak terlihat sebelum waktunya mulai dan dihapus begitu sampai. Kabel menyala selama >= 1 bola melintas.
  const MAXP=64;
  const flying=[];let raf=0,launched=0;
  const rate=[];                                     // waktu bola diluncurkan (laju per menit di pojok peta)
  function stopPackets(){
    if(raf)cancelAnimationFrame(raf);raf=0;
    flying.forEach(f=>{f.c.remove();if(f.on)glowOff(f.path,true)});flying.length=0;
  }
  function packet(key,color,dur,begin,reverse,dst,r){
    if(!svg||flying.length>=MAXP)return false;
    const path=svg.querySelector('#ln-'+key);
    if(!path||!path.getTotalLength)return false;
    const c=document.createElementNS(NS,'circle');
    c.setAttribute('r',r||5.4);c.setAttribute('fill',color);c.setAttribute('filter','url(#tglow)');
    c.setAttribute('visibility','hidden');c.setAttribute('data-k',key);   // data-k = kunci kabel (dipakai uji UI)
    pk.appendChild(c);
    flying.push({c,path,color,dst,len:path.getTotalLength(),t0:performance.now()+begin*1000,dur:dur*1000,reverse,on:false});
    launched++;rate.push(Date.now());
    if(!raf)raf=requestAnimationFrame(fly);
    return true;
  }
  function fly(now){
    raf=0;
    for(let i=flying.length-1;i>=0;i--){
      const f=flying[i],u=(now-f.t0)/f.dur;
      if(u>=1||!f.c.isConnected){f.c.remove();flying.splice(i,1);if(f.on){glowOff(f.path);if(u>=1)hit(f.dst)}continue}
      if(u<0)continue;
      if(!f.on){f.on=true;glowOn(f.path,f.color)}
      const p=f.path.getPointAtLength(f.len*(f.reverse?1-u:u));
      f.c.setAttribute('cx',p.x.toFixed(1));f.c.setAttribute('cy',p.y.toFixed(1));f.c.setAttribute('visibility','visible');
    }
    if(flying.length)raf=requestAnimationFrame(fly);
  }
  T.timers.push(()=>stopPackets());
  function glowOn(path,color){path.__g=(path.__g||0)+1;path.classList.add('flow-on');path.style.setProperty('--flow',color)}
  function glowOff(path,now){
    path.__g=Math.max(0,(path.__g||1)-1);
    const off=()=>{if(!path.__g){path.classList.remove('flow-on');path.style.removeProperty('--flow')}};
    if(now)off();else setTimeout(off,220);
  }
  function hit(id){
    if(!id||!svg)return;
    const el=svg.querySelector(`.tn[data-id="${id}"]`);
    if(!el)return;
    el.classList.remove('tn-hit');void el.getBBox();el.classList.add('tn-hit');
    clearTimeout(el.__hit);el.__hit=setTimeout(()=>el.classList.remove('tn-hit'),520);
  }
  // Perjalanan beberapa langkah (mis. sumber -> server -> NEWS): tiap langkah dimulai setelah langkah sebelumnya sampai.
  function trip(hops,color,begin){
    let d=begin||0;
    for(const [a,b,durS] of hops){
      const e=edge(lay,a,b);
      if(!e)return;
      if(!packet(e[0],color,durS,d,e[1],b))return;
      d+=durS+0.08;
    }
  }

  // pulse bus agent (thinking/state): permintaan / kiriman antar-agent, selalu lewat NEWS
  const pkey=p=>p.at+'|'+p.src+'|'+p.dst+'|'+p.kind;
  function drawPulses(st){
    const now=Date.now()/1000;
    (st.pulses||[]).forEach(p=>{
      const k=pkey(p);
      if(seen.has(k))return;
      seen.add(k);
      if(now-p.at>8||document.hidden)return;
      const hops=route(lay,p.src,p.dst);
      if(!hops.length)return;
      const color=p.kind==='request'?PK.request:PK.deliver;
      let delay=0;
      hops.forEach(([a,b,[pid,rev]])=>{
        const d=hops.length>1?1.05:1.5;
        packet(pid,color,d,delay,rev,b);
        delay+=d+0.12;
      });
    });
    if(seen.size>600){seen.clear();(st.pulses||[]).forEach(p=>seen.add(pkey(p)))}   // pangkas tanpa memutar ulang pulse terbaru
  }

  // kejadian operasi baru (thinking/ops) -> bola. Maks. 5 bola per kabel per pembaruan, disebar sepanjang 1,9 dtk.
  const mark={http:null,db:null,poll:null,net:null,sse:null};
  // pembaruan pertama: hanya kejadian 2,5 dtk terakhir (waktu server) - riwayat lama tidak diputar ulang sekaligus
  function fresh(list,key,now){
    const arr=(list||[]).filter(x=>x&&x.t!=null);
    if(mark[key]==null)mark[key]=(now||arr.reduce((m,x)=>Math.max(m,x.t),0))-2.5;
    const out=arr.filter(x=>x.t>mark[key]).sort((a,b)=>a.t-b.t);
    if(out.length)mark[key]=out[out.length-1].t;
    return out;
  }
  const spread=(i,n)=>i*(1.9/Math.max(1,n))+Math.random()*0.12;
  let lastNow=null;
  function opsPackets(o){
    if(document.hidden||!svg)return;
    // jeda > 30 dtk antar-ringkasan (tab sempat tersembunyi): kejadian lama tidak diputar ulang
    if(o.now&&lastNow!=null&&o.now-lastNow>30)['http','db','poll','net'].forEach(k=>{mark[k]=o.now-2.5});
    if(o.now)lastNow=o.now;
    const hs=fresh((o.http||{}).recent,'http',o.now).slice(-5);
    hs.forEach((r,i)=>trip([['api','server',1.05]],okOf(r)?PK.api:PK.fail,spread(i,hs.length)));
    const polls=fresh((o.news||{}).polls,'poll',o.now).slice(-6);
    polls.forEach((r,i)=>{
      const node=KIND_NODE[r.kind]||'rss',ok=okOf(r);
      const hops=[[node,'server',1.1]];
      if(ok&&r.items>0)hops.push(['server','news',0.95]);
      trip(hops,ok?(r.items>0?PK.news:PK[node]):PK.fail,spread(i,polls.length));
    });
    const bs=fresh(((o.news||{}).recent||[]).filter(e=>e.kind==='bsky'),'net',o.now).slice(-4);
    bs.forEach((r,i)=>trip([['bsky','server',0.9],['server','news',0.9]],PK.bsky,spread(i,bs.length)));
    const ws=fresh((o.writes||{}).recent,'db',o.now).slice(-5);
    ws.forEach((r,i)=>trip([['server','db',0.8]],PK[r.op]||PK.other,spread(i,ws.length)));
    const sid=(o.stream||{}).last_id;
    if(sid!=null){
      if(mark.sse!=null&&sid>mark.sse){const n=Math.min(4,sid-mark.sse);for(let i=0;i<n;i++)trip([['server','terminal',0.8]],PK.sse,spread(i,n))}
      mark.sse=sid;
    }
  }

  // ---------------------------------------------------------------------------------------------- status & angka di node
  function statusText(st,id){
    const a=st.agents&&st.agents[id];
    if(!a)return '—';
    const s=ST[a.status]||ST.off;
    return a.alive?s[0]:'OFF';
  }
  // Teks node selalu di dalam kartunya: bila lebih lebar dari data-w (angka besar), dipadatkan dengan textLength.
  function squeeze(el){
    el.removeAttribute('textLength');el.removeAttribute('lengthAdjust');
    const max=+el.getAttribute('data-w')||0;
    if(!max||!el.getComputedTextLength)return;
    if(el.getComputedTextLength()>max){el.setAttribute('textLength',max);el.setAttribute('lengthAdjust','spacingAndGlyphs')}
  }
  function nodeStatus(st){
    if(!svg)return;
    svg.querySelectorAll('[data-st]').forEach(el=>{
      const id=el.getAttribute('data-st');
      if(!AGENTNO[id])return;
      const t=statusText(st,id);if(el.textContent!==t){el.textContent=t;squeeze(el)}
    });
    svg.querySelectorAll('.tn[data-id]').forEach(el=>{
      const id=el.getAttribute('data-id');
      if(!AGENTNO[id]){el.setAttribute('data-s',el.getAttribute('data-s')||'ok');return}
      const a=st.agents&&st.agents[id];
      el.setAttribute('data-s',a&&a.alive?a.status:'off');
    });
    svg.querySelectorAll('[data-p]').forEach(el=>{
      const id=el.getAttribute('data-p'),a=(st.agents||{})[id]||{},bg=el.previousElementSibling;
      const w=+(bg&&bg.getAttribute('width'))||0;
      el.setAttribute('width',(a.alive&&a.progress!=null?Math.max(0,Math.min(1,a.progress))*w:0).toFixed(1));
    });
  }
  // news.kinds = daftar [{kind,n,ok,err,dead,wait,polls_min}] (daftar, bukan dict: filter privasi membuang kunci "rss") -> peta per jenis
  const kindMap=N=>{const m={},k=N.kinds;(Array.isArray(k)?k:Object.entries(k||{}).map(([kind,x])=>({...x,kind}))).forEach(x=>{if(x&&x.kind)m[x.kind]=x});return m};
  function nodeMetrics(o){
    if(!svg)return;
    const set=(sel,txt)=>{svg.querySelectorAll(sel).forEach(el=>{if(el.textContent!==txt){el.textContent=txt;squeeze(el)}})};
    const state=(id,s)=>{const el=svg.querySelector(`.tn[data-id="${id}"]`);if(el)el.setAttribute('data-s',s)};
    const N=o.news||{},K=kindMap(N),H=o.http||{},W=o.writes||{},S=o.stream||{},J=N.jetstream||{};
    const kinds={rss:['rss'],query:['gnews','bing'],tg:['tg']};
    Object.entries(kinds).forEach(([node,ks])=>{
      const a=ks.reduce((m,k)=>{const x=K[k]||{};m.n+=x.n||0;m.ok+=x.ok||0;m.err+=(x.err||0)+(x.dead||0);m.pm+=x.polls_min||0;return m},{n:0,ok:0,err:0,pm:0});
      set(`[data-c="${node}"]`,nf(a.n)+(node==='rss'?' feed':node==='tg'?' channel':' kueri'));
      set(`[data-m="${node}"]`,`${nf(a.pm)}/mnt · ${pct(a.ok,a.ok+a.err)} ok`);
      state(node,a.err>a.ok&&a.err?'error':a.ok||a.pm?'ok':'idle');
    });
    set('[data-c="bsky"]',nf((K.bsky||{}).n||J.accounts)+' akun');
    set('[data-m="bsky"]',J.connected?`PUSH · ${nf(J.posts||0)} posting`:'push terputus');
    state('bsky',J.connected?'ok':(K.bsky||{}).n?'error':'idle');
    set('[data-c="api"]',`${nf(H.req_min||0)} req/mnt`);
    set('[data-m="api"]',`${nf(H.ok||0)} ok · ${nf(H.fail||0)} gagal`);
    state('api',H.req_min?'ok':'idle');
    set('[data-st="server"]','ONLINE · '+nf((H.inflight||0)+(N.inflight||0))+' AKTIF');
    const run=(o.jobs||[]).filter(j=>/berjalan|work|tersambung/.test(j.state)).length;
    set('[data-m="server"]',`${nf((H.req_min||0)+(N.polls_min||0))} req/mnt · ${run} job`);
    const pr=o.proc||{};
    set('[data-m2="server"]',pr.cpu!=null?`CPU ${n1(pr.cpu)}% · ${nf(Math.round(pr.mb||0))} MB`:`${nf(N.items)} berita di memori`);
    state('server',(H.inflight||0)+(N.inflight||0)>0?'work':'ok');
    set('[data-st="terminal"]',nf(S.clients||0)+' KLIEN');
    set('[data-m="terminal"]',`${nf(S.published||0)} event stream`);
    state('terminal',S.clients?'ok':'idle');
    set('[data-st="db"]',nf(W.per_min||0)+' TULIS/MNT');
    set('[data-m="db"]',`${nf(W.rows||0)} baris · ${W.n?n1(W.ms/W.n):'—'} ms`);
    state('db',W.per_min?'ok':'idle');
    // pojok kanan atas peta: bola aktif & laju kejadian
    const now=Date.now();while(rate.length&&now-rate[0]>60000)rate.shift();
    fill(live,h('b',null,'● LIVE'),` ${flying.length} bola · ${rate.length} kejadian/mnt`);
  }

  // Isi panel selalu lewat sini: null/false dibuang (replaceChildren(null) menulis teks "null"), dan posisi gulir daftar di dalam
  // panel (.tk-list / .tk-sec, elemen baru tiap pembaruan) dipertahankan supaya pengguna bisa menggulir tanpa terlempar ke atas.
  const SCR='.tk-list,.tk-sec';
  const fill=(el,...k)=>{
    const keep=[...el.querySelectorAll(SCR)].map(x=>x.scrollTop);
    el.replaceChildren(...k.flat().filter(x=>x!=null&&x!==false));
    if(keep.some(Boolean))el.querySelectorAll(SCR).forEach((x,i)=>{if(keep[i])x.scrollTop=keep[i]});
  };
  // ---------------------------------------------------------------------------------------------- KPI atas
  const hist={};
  const push=(k,v)=>{if(v==null||isNaN(v))return;(hist[k]||(hist[k]=[])).push(+v);if(hist[k].length>40)hist[k].shift()};
  function kpi(key,label,value,sub,color){
    return h('div',{class:'tk-kpi'},h('div',{class:'l'},label),h('div',{class:'v'},value),
      h('div',{class:'s'},sub||''),h('div',{class:'sp',html:T.spark(hist[key],64,14,color||'#46d9ff')}));
  }
  function drawHead(){
    const st=lastState||{},o=lastOps||{};
    const ag=st.agents||{},active=(st.active||[]).length,working=ORDER.filter(i=>(ag[i]||{}).alive&&(ag[i]||{}).status==='work').length;
    const H=o.http||{},N=o.news||{},W=o.writes||{},S=o.stream||{},pr=o.proc||{},hl=N.net_health||{},lv=o.src_levels||{};
    const req=(H.req_min||0)+(N.polls_min||0),chk=(hl.ok||0)+(hl.err||0)+(hl.dead||0);
    const tiles=[
      kpi('agent','AGENT AKTIF',`${active}/6`,`${working} sedang bekerja`,'#f5b544'),
      kpi('req','PERMINTAAN/MNT',nf(req),`${nf(H.req_min||0)} data · ${nf(N.polls_min||0)} berita`),
      kpi('ok','SUMBER SEHAT',chk?pct(hl.ok||0,chk):'—',`${nf((lv.bad||0)+(lv.retry||0))} host bermasalah · ${nf(hl.wait||0)} menunggu`,'#2fe0a5'),
      kpi('new','BERITA/MNT',N.new_min!=null?n1(N.new_min):'—',`${nf(N.items)} di feed · backlog ${nf(N.backlog||0)}`,'#2fe0a5'),
      kpi('db','TULIS DB/MNT',nf(W.per_min||0),`${nf(W.rows||0)} baris tercatat`,'#f5b544'),
      kpi('cli','KLIEN STREAM',nf(S.clients||0),`${nf(S.published||0)} event dikirim`)];
    if(o.proc)tiles.push(kpi('cpu','CPU SERVER',pr.cpu!=null?n1(pr.cpu)+'%':'—',pr.cpu_sys!=null?`PC ${n1(pr.cpu_sys)}%`:'proses server','#a78bfa'),
      kpi('ram','RAM SERVER',pr.mb!=null?nf(Math.round(pr.mb))+' MB':'—',pr.ram_pct!=null?`RAM PC ${Math.round(pr.ram_pct)}%`:'','#a78bfa'));
    else tiles.push(kpi('jobs','JOB BERJALAN',nf((o.jobs||[]).filter(j=>/berjalan|work|tersambung/.test(j.state)).length),`${nf((o.jobs||[]).length)} job terdaftar`,'#a78bfa'),
      kpi('lat','LATENSI BERITA',(N.lat||{}).p50!=null?dur(N.lat.p50):'—','median rilis → terminal','#a78bfa'));
    fill(head,
      h('div',{class:'tk-title'},h('b',null,'PETA OPERASI TERMINAL'),
        h('span',null,`${active}/6 agent · ${nf(N.net_total)} sumber berita · server ${o.now?'online':'menyambung…'}`)),
      h('div',{class:'tk-kpis'},...tiles));
  }

  // ---------------------------------------------------------------------------------------------- panel AGENT
  function drawAgents(st){
    const ag=st.agents||{},pulses=st.pulses||[],now=Date.now()/1000;
    P.agent.x.textContent=`${(st.active||[]).length}/6 aktif · ${pulses.length} sinyal`;
    fill(P.agent.body,h('div',{class:'tk-ags'},...ORDER.map(id=>{
      const a=ag[id]||{},s=a.alive?(a.status||'off'):'off',S=ST[s]||ST.off;
      const inn=pulses.filter(p=>p.dst===id),out=pulses.filter(p=>p.src===id);
      const li=inn[inn.length-1],lo=out[out.length-1];
      const io=(dir,n,p,who)=>h('div',{class:'tk-io',title:p&&p.text?p.text:''},h('i',null,dir),h('b',null,nf(n)),
        p?h('span',null,`${who} ${CARD[dir==='⇣'?p.src:p.dst]||'—'} · ${p.kind==='request'?'minta':p.kind==='deliver'?'kirim':p.kind} · ${T.ago(p.at)}${p.text?' · '+p.text:''}`):h('span',{class:'mut'},'belum ada'));
      return h('div',{class:'tk-ag','data-s':s,title:a.role||''},
        h('div',{class:'tk-ag-h'},h('i',null,AGENTNO[id]),h('b',null,NAME[id]),h('span',{class:'tk-badge',style:{background:S[1]+'22',color:S[1],borderColor:S[1]+'55'}},S[0])),
        h('div',{class:'tk-ag-a'},a.activity||'—'),
        a.task?h('div',{class:'tk-ag-t'},h('span',null,'tugas: '+a.task),a.progress!=null?h('span',{class:'tk-bar'},h('i',{style:{width:Math.round(a.progress*100)+'%'}})):null):null,
        io('⇣',inn.length,li,'dari'),io('⇡',out.length,lo,'ke'),
        h('div',{class:'tk-ag-f'},a.updated?`detak ${T.ago(a.updated)} lalu`:'belum ada detak',a.pid?` · pid ${a.pid}`:''));
    })));
  }

  // ---------------------------------------------------------------------------------------------- panel LOG + KONTEKS DUNIA
  function drawLog(st){
    const logs=(st.logs||[]).slice(-80).reverse(),w=st.world||{};
    P.log.x.textContent=`${nf((st.logs||[]).length)} baris`;
    const lg=h('div',{class:'tk-sec tk-logl'},...(logs.length?logs.map(l=>h('div',{class:'tk-line '+(l.level||''),title:new Date(l.at*1000).toLocaleString()},
      h('span',{class:'t'},clock(l.at)),h('b',null,AGENTNO[l.agent]?AGENTNO[l.agent]+' '+(CARD[l.agent]||l.agent):(l.agent||'')),h('span',null,l.text))):[h('div',{class:'tk-empty'},'Belum ada log agent.')]));
    const wl=w.lines?h('div',{class:'tk-sec tk-world'},h('div',{class:'tk-cap'},'KONTEKS DUNIA · bahan agent'),
      (w.hot||[]).length?h('div',{class:'tk-wl think-hot'},h('span',{class:'mut'},'Hotspot pasar:'),...w.hot.map(z=>h('a',{class:'hz-chip lv-'+z.level,href:'#live/'+z.id,
        title:z.name+' · '+z.level+' '+Math.round(z.score)+(z.top?' — '+z.top:'')+' · klik = webcam & TV zona ini'},h('i'),String(z.name).split(/\s*[·&(]\s*/)[0]+' '+Math.round(z.score)))):null,
      ...w.lines.map(l=>h('div',{class:'tk-wl'+(l.startsWith('SHOCK')?' shock':'')},l)),
      (w.woken||[]).length?h('div',{class:'tk-wl mut'},'Analisa ulang dipicu kejadian: '+w.woken.map(x=>x.sym+' ('+T.ago(x.at)+')').join(', ')):null,
      admin&&w.sources?h('div',{class:'tk-wl mut'},'sumber: '+Object.entries(w.sources||{}).map(([k,v])=>k+' '+(v==='ok'||v==='cache'?'✓':'·')).join('  ')):null)
      :w.error?h('div',{class:'tk-sec tk-world'},h('div',{class:'tk-cap'},'KONTEKS DUNIA'),h('div',{class:'tk-empty'},'Konteks dunia belum tersedia.')):null;
    fill(P.log.body,h('div',{class:'tk-split'},lg,wl));
  }

  // ---------------------------------------------------------------------------------------------- panel PEKERJAAN
  const JK={server:'SERVER',snapshot:'SNAPSHOT',newsnet:'BERITA',stream:'STREAM',agent:'AGENT'};
  const jstate=s=>/berjalan|work|tersambung/.test(s)?'run':/error/.test(s)?'err':/mati|off|putus/.test(s)?'off':'wait';
  function drawJobs(o){
    const jobs=o.jobs||[],now=o.now||Date.now()/1000;
    const run=jobs.filter(j=>jstate(j.state)==='run').length;
    P.jobs.x.textContent=`${run} berjalan · ${jobs.length} job`;
    const order=['run','err','wait','off'];
    const sorted=jobs.slice().sort((a,b)=>order.indexOf(jstate(a.state))-order.indexOf(jstate(b.state)));
    fill(P.jobs.body,...sorted.map(j=>{
      const s=jstate(j.state),meta=[];
      if(j.every)meta.push(every(j.every));
      if(j.runs!=null)meta.push(nf(j.runs)+'×');
      if(j.ms!=null)meta.push(dur(j.ms/1000));
      if(j.next&&s!=='run')meta.push('lagi '+dur(Math.max(0,j.next-now)));
      if(j.errors)meta.push(nf(j.errors)+' error');
      if(j.last&&j.kind==='agent')meta.push('detak '+T.ago(j.last));
      return h('div',{class:'tk-job','data-s':s},
        h('div',{class:'tk-job-h'},h('i'),h('span',{class:'tk-jk'},JK[j.kind]||j.kind),h('b',null,j.name),h('span',{class:'tk-js'},String(j.state||'').toUpperCase())),
        meta.length?h('div',{class:'tk-job-m'},meta.join(' · ')):null,
        j.detail||j.task?h('div',{class:'tk-job-d'},[j.detail,j.task?'tugas: '+j.task:null].filter(Boolean).join(' · ')):null,
        (j.running||[]).length?h('div',{class:'tk-job-r'},...j.running.slice(0,8).map(x=>h('span',null,x))):null,
        admin&&j.err?h('div',{class:'tk-job-e'},j.err):null);
    }));
  }

  // ---------------------------------------------------------------------------------------------- panel ARUS DATA
  function drawFlow(o){
    const H=o.http||{},pool=H.pool||{};
    P.flow.x.textContent=`${nf(H.req_min||0)} req/mnt`;
    const rows=(H.recent||[]).slice(-60).reverse();
    fill(P.flow.body,
      h('div',{class:'tk-stats'},kv('aktif',nf(H.inflight||0)),kv('ok',nf(H.ok||0),'up'),kv('gagal',nf(H.fail||0),H.fail?'dn':''),
        kv('data',n1((H.bytes||0)/1048576)+' MB'),kv('cache',nf(H.cache||0)),kv('host dijeda',nf(H.cooling||0),H.cooling?'warn':''),
        kv('dibatasi 429',nf(H.throttled||0),H.throttled?'warn':''),admin?kv('pulih pool',nf(pool.resets||0)):null),
      rows.length?h('div',{class:'tk-list'},...rows.map(r=>{const ok=okOf(r);
        return h('div',{class:'tk-row'+(ok?'':' bad'),title:admin&&r.host?r.host+(r.path||''):''},h('span',{class:'t'},clock(r.t)),
          h('span',{class:'tk-nm'},admin&&r.host?h('b',null,r.host):h('b',null,'permintaan data'),admin&&r.path?h('i',null,r.path):null),
          h('span',{class:'st'},r.st!=null?String(r.st):(ok?'OK':'GAGAL')),h('span',{class:'n'},nf(r.ms)+' ms'),h('span',{class:'n'},n1(r.kb)+' KB'))}))
        :h('div',{class:'tk-empty'},'Belum ada permintaan data sejak server menyala.'));
  }

  // ---------------------------------------------------------------------------------------------- panel JARINGAN BERITA
  function drawNews(o){
    const N=o.news||{},K=kindMap(N),lat=N.lat||{};
    P.news.x.textContent=`${nf(N.polls_min||0)} cek/mnt`;
    const kinds=['rss','gnews','bing','tg','bsky'].filter(k=>K[k]);
    const mx=Math.max(1,...kinds.map(k=>K[k].n||0));
    const polls=(N.polls||[]).slice().sort((a,b)=>b.t-a.t),found=(N.recent||[]).slice().sort((a,b)=>b.t-a.t).slice(0,24);
    fill(P.news.body,
      h('div',{class:'tk-stats'},kv('sumber',nf(N.net_total)),kv('baru/mnt',N.new_min!=null?n1(N.new_min):'—','up'),kv('backlog',nf(N.backlog||0)),
        kv('pekerja',`${nf(N.inflight||0)}/${nf(N.workers||0)}`),kv('latensi p50',lat.p50!=null?dur(lat.p50):'—'),kv('p90',lat.p90!=null?dur(lat.p90):'—'),
        kv('tier-1',lat.t1_p50!=null?dur(lat.t1_p50):'—')),
      h('div',{class:'tk-bars'},...kinds.map(k=>{const x=K[k],n=x.n||0;
        return h('div',{class:'tk-bar2'},h('span',null,KIND_LBL[k]||k),h('span',{class:'b'},h('i',{style:{width:(n/mx*100).toFixed(1)+'%',background:PK[KIND_NODE[k]]}})),
          h('span',{class:'n'},nf(n)+(x.polls_min?` · ${nf(x.polls_min)}/mnt`:'')))})),
      (N.running||[]).length?h('div',{class:'tk-chips'},h('span',{class:'mut'},'sedang dicek:'),...N.running.slice(0,10).map(r=>h('span',{class:'tk-chip'},`${r.name} · ${KIND_LBL[r.kind]||r.kind} · ${n1(r.sec)} dtk`))):null,
      h('div',{class:'tk-split'},
        h('div',{class:'tk-sec'},h('div',{class:'tk-cap'},'CEK SUMBER TERAKHIR'),...(polls.length?polls.map(r=>{const ok=okOf(r);
          return h('div',{class:'tk-row'+(ok?'':' bad')},h('span',{class:'t'},clock(r.t)),h('span',{class:'k'},KIND_LBL[r.kind]||r.kind),
            h('span',{class:'tk-nm'},h('b',null,r.name||'sumber berita')),h('span',{class:'n'},r.items?'+'+nf(r.items):'0'),h('span',{class:'n'},nf(r.ms)+' ms'),
            admin&&!ok&&r.st?h('span',{class:'st'},r.st):null)}):[h('div',{class:'tk-empty'},N.net_total?'Menunggu pemeriksaan pertama…':'Jaringan sumber berita mati (NEWS_NET=0).')])),
        h('div',{class:'tk-sec'},h('div',{class:'tk-cap'},'TEMUAN BARU · latensi rilis → terminal'),...(found.length?found.map(e=>
          h('div',{class:'tk-row tk-hl'},h('span',{class:'t'},clock(e.t)),h('span',{class:'k'},KIND_LBL[e.kind]||e.kind),
            h('span',{class:'tk-nm'},h('b',null,e.title),h('i',null,e.src||e.source||'')),h('span',{class:'n lat'},dur(e.lat)))):[h('div',{class:'tk-empty'},'Belum ada temuan realtime.')]))));
  }

  // ---------------------------------------------------------------------------------------------- panel SUMBER & KESEHATAN
  const LV={ok:['SEHAT','#2fe0a5'],covered:['ADA CADANGAN','#46d9ff'],optional:['OPSIONAL','#94a3b8'],retry:['MENCOBA ULANG','#f5b544'],bad:['BERMASALAH','#ff5c78']};
  const NH={ok:['SEHAT','#2fe0a5'],wait:['MENUNGGU','#94a3b8'],err:['ERROR','#ff5c78'],dead:['ISTIRAHAT','#f5b544']};
  function bars(obj,labels){
    const tot=Math.max(1,Object.keys(labels).reduce((s,k)=>s+(obj[k]||0),0));
    return h('div',{class:'tk-bars'},...Object.entries(labels).map(([k,[l,c]])=>h('div',{class:'tk-bar2'},h('span',null,l),
      h('span',{class:'b'},h('i',{style:{width:((obj[k]||0)/tot*100).toFixed(1)+'%',background:c}})),h('span',{class:'n'},nf(obj[k]||0)))));
  }
  function drawSrc(o){
    const lv=o.src_levels||{},hl=(o.news||{}).net_health||{},S=o.sources,w=(lastState||{}).world||{};
    P.src.x.textContent=`${nf(lv.total||0)} host data · ${nf((o.news||{}).net_total)} sumber berita`;
    fill(P.src.body,
      h('div',{class:'tk-sec2'},h('div',{class:'tk-cap'},'HOST DATA SERVER · pasar, makro, dunia, feed bawaan'),bars(lv,LV)),
      h('div',{class:'tk-sec2'},h('div',{class:'tk-cap'},'JARINGAN SUMBER BERITA'),bars(hl,NH)),
      admin&&w.sources?h('div',{class:'tk-sec2'},h('div',{class:'tk-cap'},'SUMBER KONTEKS AGENT'),
        h('div',{class:'tk-chips'},...Object.entries(w.sources).map(([k,v])=>h('span',{class:'tk-chip '+(v==='ok'||v==='cache'?'ok':'bad')},(v==='ok'||v==='cache'?'✓ ':'· ')+k)))):null,
      S&&(S.hosts||[]).length?h('div',{class:'tk-sec2'},h('div',{class:'tk-cap'},'HOST · urut dari yang bermasalah'),
        ...S.hosts.map(x=>{const L=LV[x.level]||[String(x.level||'?').toUpperCase(),'#94a3b8'];
          return h('div',{class:'tk-row',title:x.err||''},h('span',{class:'k',style:{color:L[1]}},L[0]),h('span',{class:'tk-nm'},h('b',null,x.host),x.err?h('i',null,x.err):null),
            h('span',{class:'n'},`${nf(x.ok||0)} ok`),h('span',{class:'n'+(x.fail?' dn':'')},`${nf(x.fail||0)} gagal`))}))
      :!admin?h('div',{class:'tk-empty'},'Rincian status per sumber hanya untuk admin.'):null);
  }

  // ---------------------------------------------------------------------------------------------- panel PENCATATAN
  function drawDb(o){
    const W=o.writes||{},Sn=o.snapshots||{};
    P.db.x.textContent=`${nf(W.per_min||0)} tulis/mnt`;
    const top=W.top||[],mx=Math.max(1,...top.map(t=>t[1]));
    const rows=(W.recent||[]).slice(-60).reverse();
    fill(P.db.body,
      h('div',{class:'tk-stats'},kv('tulis',nf(W.n||0)),kv('baris',nf(W.rows||0)),kv('rata-rata',W.n?n1(W.ms/W.n)+' ms':'—'),
        kv('snapshot menu',`${nf(Sn.ready||0)}/${nf(Sn.planned||0)}`),kv('tersimpan',`${nf(Sn.stored||0)} · ${n1(Sn.mb||0)} MB`),Sn.failing?kv('gagal',nf(Sn.failing),'dn'):null),
      top.length?h('div',{class:'tk-bars'},h('div',{class:'tk-cap'},'TABEL TERSIBUK · 10 MENIT'),...top.slice(0,8).map(([name,n])=>h('div',{class:'tk-bar2'},
        h('span',{title:name},name),h('span',{class:'b'},h('i',{style:{width:(n/mx*100).toFixed(1)+'%'}})),h('span',{class:'n'},nf(n))))):null,
      rows.length?h('div',{class:'tk-list'},...rows.map(r=>h('div',{class:'tk-row'},h('span',{class:'t'},clock(r.t)),
        h('span',{class:'k op-'+(r.op||'').toLowerCase(),style:{color:PK[r.op]||PK.other}},r.op),
        h('span',{class:'tk-nm'},h('b',null,r.table+(r.key?':':'')),r.key?h('i',null,r.key):null),h('span',{class:'n'},nf(r.rows)+' baris'),h('span',{class:'n'},n1(r.ms)+' ms'))))
        :h('div',{class:'tk-empty'},'Belum ada penulisan database.'));
  }

  // ---------------------------------------------------------------------------------------------- data
  async function tickState(){
    if(g!==T.gen)return;
    let st;
    try{st=await T.rawFetch('thinking/state')}catch(e){return}
    if(g!==T.gen||!st)return;
    lastState=st;
    nodeStatus(st);drawPulses(st);drawAgents(st);drawLog(st);drawHead();
  }
  async function tickOps(){
    if(g!==T.gen)return;
    let o;
    try{o=await T.rawFetch('thinking/ops')}catch(e){
      if(!lastOps)['jobs','flow','news','src','db'].forEach(k=>fill(P[k].body,h('div',{class:'tk-empty'},'Data operasi server belum tersedia'+(admin?': '+e.message:'.'))));
      return}
    if(g!==T.gen||!o)return;
    lastOps=o;
    const H=o.http||{},N=o.news||{},W=o.writes||{},hl=N.net_health||{},chk=(hl.ok||0)+(hl.err||0)+(hl.dead||0),st=lastState||{};
    push('agent',(st.active||[]).length);push('req',(H.req_min||0)+(N.polls_min||0));push('ok',chk?(hl.ok||0)/chk*100:null);push('new',N.new_min);
    push('db',W.per_min);push('cli',(o.stream||{}).clients);push('cpu',(o.proc||{}).cpu);push('ram',(o.proc||{}).mb);
    push('jobs',(o.jobs||[]).filter(j=>jstate(j.state)==='run').length);push('lat',(N.lat||{}).p50);
    opsPackets(o);nodeMetrics(o);drawHead();drawJobs(o);drawFlow(o);drawNews(o);drawSrc(o);drawDb(o);
  }
  fit();
  if(!svg)build('wide');
  // lebar teks diukur ulang setelah font web termuat (font cadangan lebih lebar/sempit)
  if(document.fonts&&document.fonts.ready)document.fonts.ready.then(()=>{if(g===T.gen&&svg)svg.querySelectorAll('[data-w]').forEach(squeeze)});
  tickState();tickOps();
  T.every(1600,()=>{if(!document.hidden)tickState()});
  T.every(2000,()=>{if(!document.hidden)tickOps()});
};
})();
