(function(){
// Menu THINKING — PETA SISTEM TERMINAL + panel operasi.
// Peta (think_map.js): diagram dinamika sistem dari topologi NYATA server (/api/thinking/graph): ±2.400 sumber berita sebagai titik,
// host data, modul, tahap fungsi, endpoint, menu, job, tabel, dan 6 agent dengan SEMUA kabel lama (server->news->analis->febrian).
// Arus nyata (/api/thinking/flow): sumber yang diperiksa / menerbitkan memancarkan partikel dari titiknya sendiri melewati fungsi
// yang dilalui. Sinyal antar-agent tetap DIROUTESKAN LEWAT AGENT 1 (NEWS). Bar atas peta: LAYAR PENUH, zoom −/+, reset.
// Panel: AGENT · PEKERJAAN BERJALAN · ARUS DATA · JARINGAN BERITA · SUMBER & KESEHATAN · PENCATATAN DATABASE · LOG + KONTEKS DUNIA.
const h=T.h;
const NAME={news:'NEWS & DATA',technical:'TEKNIKAL',fundamental:'FUNDAMENTAL',volume:'VOLUME / LIQUIDITY',quant:'QUANTITATIVE',febrian:'FEBRIAN DEVELOPER'};
const CARD={server:'SERVER',terminal:'TERMINAL',db:'DATABASE',news:'NEWS',technical:'TEKNIKAL',fundamental:'FUNDAMENTAL',volume:'VOLUME',
  quant:'QUANT',febrian:'FEBRIAN DEV'};
const AGENTNO={news:1,technical:2,fundamental:3,volume:4,quant:5,febrian:6};
const ORDER=['news','technical','fundamental','volume','quant','febrian'];
const ST={work:['BEKERJA','#3b82f6'],ok:['SIAP','#2fe0a5'],idle:['MENUNGGU','#94a3b8'],error:['ERROR','#ff5c78'],off:['OFF','#5b6170']};
// warna bar jenis sumber (panel jaringan berita) & operasi database (panel pencatatan)
const PK={rss:'#f59e0b',query:'#c084fc',tg:'#38bdf8',bsky:'#818cf8',api:'#2fe0a5',fail:'#ff5c78',INSERT:'#f5b544',REPLACE:'#fbbf24',UPDATE:'#22d3ee',
  DELETE:'#ff5c78',other:'#94a3b8'};
const KIND_NODE={rss:'rss',gnews:'query',bing:'query',tg:'tg',bsky:'bsky'};
const KIND_LBL={rss:'RSS',gnews:'GOOGLE',bing:'BING',tg:'TELEGRAM',bsky:'BLUESKY'};
// legenda peta = kategori klaster (warna sama dengan think_map.js)
const LEGEND=[['SUMBER BERITA','#f5a524'],['HOST DATA','#8da2b8'],['INGESTI & JARINGAN','#38d0f0'],['JOB LATAR','#ff8a3d'],['PENYEDIA DATA','#34d399'],
  ['ANALITIK & SINYAL','#a78bfa'],['LIKUIDITAS & CHART','#2dd4bf'],['AGEN','#f472b6'],['API & SNAPSHOT','#60a5fa'],['REALTIME','#ff5c78'],
  ['MENU & PENGGUNA','#e2e8f0'],['PENYIMPANAN','#f5c542'],['SISTEM','#94a3b8']];
const FLOWS=[['berita baru','#2fe0a5'],['cek tanpa baru','#6f8fb0'],['diparse','#f5b544'],['push Bluesky','#a5b4fc'],['HTTP','#34d399'],['endpoint','#60a5fa'],
  ['tulis DB','#f5c542'],['stream','#46d9ff'],['gagal','#ff5c78']];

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
  const map=h('div',{class:'tk-map'});
  const btn=(txt,title,fn,cls)=>{const b=h('button',{class:'tk-mb'+(cls?' '+cls:''),type:'button',title,'aria-label':title},txt);b.onclick=e=>{e.stopPropagation();fn()};return b};
  const mstat=h('span',{class:'tk-mst'},'memuat topologi…');
  const fsBtn=btn('⛶ LAYAR PENUH','Peta layar penuh (Esc untuk keluar)',()=>toggleFs(),'tk-mfs');
  const bar=h('div',{class:'tk-mbar'},h('b',null,'PETA SISTEM'),mstat,h('span',{class:'tk-mgap'}),
    btn('−','Perkecil',()=>SM.zoom(1/1.35)),btn('+','Perbesar',()=>SM.zoom(1.35)),btn('⟲','Pas ke layar (klik 2x di peta)',()=>SM.reset()),fsBtn);
  const UW=admin?{}:{'API & SNAPSHOT':'LAYANAN & SNAPSHOT','endpoint':'layanan'};   // nama teknis disamarkan untuk USER
  const lgd=h('div',{class:'tk-lgd'},...LEGEND.map(([l,c])=>h('span',null,h('i',{style:{background:c}}),UW[l]||l)),
    h('span',{class:'tk-lgf'},'ARUS:'),...FLOWS.map(([l,c])=>h('span',{class:'tk-lgp'},h('i',{style:{background:c}}),UW[l]||l)),
    h('span',{class:'tk-lgd-d'},'⫽ = jeda (interval / umpan balik)'));
  const live=h('div',{class:'tk-live'});
  const mv=h('div',{class:'tk-mapv',title:''});   // kanvas peta; bar di atas, legenda di bawah (tidak menutupi peta)
  lgd.append(live);
  map.append(bar,mv,lgd);
  const P={};
  const mk=(id,title)=>{const x=h('span',{class:'tk-phx'});const p=T.panel(title,{np:1,cls:'tk-p tk-'+id,actions:x});p.x=x;P[id]=p;return p.el};
  shell.append(head,map,mk('agent','Agent · kerja & data'),mk('jobs','Pekerjaan berjalan'),mk('flow','Arus data · server ⇄ sumber'),
    mk('news','Jaringan berita · cek & temuan'),mk('src','Sumber & kesehatan'),mk('db','Pencatatan · database'),mk('log','Log agent · konteks dunia'));
  root.append(shell);
  let lastState=null,lastOps=null;
  const SM=T.SystemMap(mv,{admin});
  T.timers.push(()=>SM.destroy());
  // ---------------------------------------------------------------------------------------------- peta: layar penuh
  const fsOn=()=>document.fullscreenElement===map||map.classList.contains('tk-fs');
  function toggleFs(){
    if(fsOn()){
      if(document.fullscreenElement===map&&document.exitFullscreen)document.exitFullscreen().catch(()=>{});
      map.classList.remove('tk-fs');fsSync();return;
    }
    const go=map.requestFullscreen||map.webkitRequestFullscreen;
    if(go&&document.fullscreenEnabled!==false){
      try{const r=go.call(map);if(r&&r.catch)r.catch(()=>{map.classList.add('tk-fs');fsSync()})}catch(e){map.classList.add('tk-fs');fsSync()}
    }else{map.classList.add('tk-fs');fsSync()}
  }
  function fsSync(){
    const on=fsOn();
    map.classList.toggle('tk-fs-on',on);
    fsBtn.textContent=on?'✕ KELUAR':'⛶ LAYAR PENUH';
    requestAnimationFrame(()=>{SM.resize();SM.reset()});
  }
  const onFs=()=>{if(document.fullscreenElement!==map)map.classList.remove('tk-fs');fsSync()};
  const onKey=e=>{if(e.key==='Escape'&&map.classList.contains('tk-fs')){map.classList.remove('tk-fs');fsSync()}};
  document.addEventListener('fullscreenchange',onFs);document.addEventListener('keydown',onKey);
  T.timers.push(()=>{document.removeEventListener('fullscreenchange',onFs);document.removeEventListener('keydown',onKey);
    if(document.fullscreenElement===map&&document.exitFullscreen)document.exitFullscreen().catch(()=>{})});
  if(window.ResizeObserver){const ro=new ResizeObserver(()=>SM.resize());ro.observe(mv);T.timers.push(()=>ro.disconnect())}
  else{const f=()=>SM.resize();window.addEventListener('resize',f);T.timers.push(()=>window.removeEventListener('resize',f))}
  // ---------------------------------------------------------------------------------------------- peta: topologi & arus nyata
  let gStats=null,since=0,gLoading=null;
  async function loadGraph(){
    if(gLoading)return gLoading;
    gLoading=(async()=>{
      try{
        const gr=await T.rawFetch('thinking/graph');
        if(g!==T.gen||!gr)return;
        SM.setGraph(gr);gStats=gr.stats||null;
        const S=gStats||{};
        fill(mstat,`${nf(S.sources)} sumber · ${nf(S.hosts)} host · ${nf((S.modules||0)+(S.stages||0))} fungsi · ${nf(S.endpoints)} ${admin?'endpoint':'layanan'} · ${nf(S.views)} menu · ${nf(S.edges)} hubungan`);
      }catch(e){fill(mstat,'topologi belum tersedia'+(admin?': '+e.message:''))}
      finally{gLoading=null}
    })();
    return gLoading;
  }
  async function tickFlow(){
    if(g!==T.gen)return;
    if(!SM.version()){await loadGraph();return}
    let d;
    try{d=await T.rawFetch('thinking/flow',{since:since||undefined})}catch(e){return}
    if(g!==T.gen||!d)return;
    if(d.v&&d.v!==SM.version()){await loadGraph()}
    since=d.now||since;
    SM.flow(d);
    const st=SM.stats();
    fill(live,h('b',null,'● LIVE'),` ${nf(st.parts)} arus · ${nf(st.perMin)}/mnt`);
  }
  // Isi panel selalu lewat sini: null/false dibuang (replaceChildren(null) menulis teks "null"), dan posisi gulir daftar di dalam
  // panel (.tk-list / .tk-sec, elemen baru tiap pembaruan) dipertahankan supaya pengguna bisa menggulir tanpa terlempar ke atas.
  const SCR='.tk-list,.tk-sec';
  const fill=(el,...k)=>{
    const keep=[...el.querySelectorAll(SCR)].map(x=>x.scrollTop);
    el.replaceChildren(...k.flat().filter(x=>x!=null&&x!==false));
    if(keep.some(Boolean))el.querySelectorAll(SCR).forEach((x,i)=>{if(keep[i])x.scrollTop=keep[i]});
  };
  // news.kinds = daftar [{kind,n,ok,err,dead,wait,polls_min}] (daftar, bukan dict: filter privasi membuang kunci "rss") -> peta per jenis
  const kindMap=N=>{const m={},k=N.kinds;(Array.isArray(k)?k:Object.entries(k||{}).map(([kind,x])=>({...x,kind}))).forEach(x=>{if(x&&x.kind)m[x.kind]=x});return m};
  function mapBadges(o){
    const N=o.news||{},H=o.http||{},W=o.writes||{},S=o.stream||{},Sn=o.snapshots||{},J=N.jetstream||{};
    // kunci = graph.alias (server) -> id simpul; id disamarkan untuk USER, kunci tetap sama
    SM.badges({run:`${nf(N.polls_min||0)} cek/mnt`,job:`${nf(N.inflight||0)}/${nf(N.workers||0)} aktif`,ingest:`${N.new_min!=null?N.new_min:'—'} baru/mnt`,
      push:J.connected?`${nf(J.posts||0)} posting`:'terputus',fetch:`${nf(H.req_min||0)} req/mnt`,cache:`${nf(H.cache||0)} entri`,
      stream:`${nf(S.clients||0)} klien`,serve:`${nf(Sn.ready||0)}/${nf(Sn.planned||0)} siap`,store:`${nf(W.per_min||0)} tulis/mnt`,
      user:`${nf(S.clients||0)} browser`});
  }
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
            admin&&!ok&&r.st?h('span',{class:'st'},r.st):null)}):[h('div',{class:'tk-empty'},N.net_total?'Menunggu pemeriksaan pertama…':admin?'Jaringan sumber berita mati (NEWS_NET=0).':'Jaringan sumber berita sedang tidak aktif.')])),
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
    SM.pulses(st);drawAgents(st);drawLog(st);drawHead();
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
    mapBadges(o);drawHead();drawJobs(o);drawFlow(o);drawNews(o);drawSrc(o);drawDb(o);
  }
  loadGraph();
  tickState();tickOps();
  T.every(1600,()=>{if(!document.hidden)tickState()});
  T.every(2000,()=>{if(!document.hidden)tickOps()});
  T.every(1200,()=>{if(!document.hidden)tickFlow()});
};
})();
