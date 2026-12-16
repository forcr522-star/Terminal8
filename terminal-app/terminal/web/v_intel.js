(function(){
const h=T.h;
const SEC_COL={'FAST NEWS':'#3b82f6','MARKETS':'#2fe0a5','GEOPOLITICS':'#ff5c78','CRYPTO':'#f59e0b','COMMODITIES':'#f5b544','FOREX':'#22d3ee','TECH':'#a78bfa','UNITED STATES':'#60a5fa','EUROPE':'#34d399','ASIA':'#fb923c','MIDDLE EAST':'#f87171','INDONESIA':'#f43f5e'};
function item(f){
  return h('a',{class:'feed'+(f.prio==='CRIT'||f.flash?' crit':''),href:f.link,target:'_blank'},
    h('div',{class:'m'},h('span',{class:'acc'},T.ago(f.ts)),f.fast?h('span',{class:'fastb',title:'Sumber cepat (squawk)'},'⚡'):null,f.t1?T.badge('T1'):null,f.flash?T.badge('FLASH'):null,f.prio?T.badge(f.prio):null,f.sent?T.badge(f.sent):null,...(f.tags||[]).map(t=>T.badge(t,'TAG')),h('span',null,f.source),T.hot?T.hot.slot(f.title):null),
    h('div',{class:'tt'},f.title));
}
T.Views.intel=function(root){
  const S=T.mem('intel',{tab:'squawk'});let tab=S.tab;
  // tab Sumber = status per sumber jaringan berita: hanya admin (endpoint news/net* juga admin-only di server)
  const admin=T.role==='admin';if(tab==='sources'&&!admin)tab='squawk';
  const tabs=T.tabs([{id:'squawk',label:'⚡ Squawk'},{id:'feeds',label:'Feeds'},admin?{id:'sources',label:'Sumber'}:null,{id:'catalyst',label:'Catalyst'},{id:'map',label:'Catalyst Map'},{id:'research',label:'Research'}].filter(Boolean),tab,t=>{tab=S.tab=t;go()});
  const body=h('div',{class:'vfill'});root.append(tabs,body);T.fit(true,'v-intel');
  const squawk=()=>T.squawkView(body);
  function go(){T.dispose();({squawk,feeds,sources,catalyst,map,research}[tab]||squawk)()}
  function feeds(){
    const bar=h('div',{class:'row vnone',style:{marginBottom:'8px',color:'#8a8f9c'}});
    const board=h('div',{class:'board vgrow'});
    const q=h('input',{class:'in',placeholder:'Cari headline…',style:{marginLeft:'auto'},onchange:e=>run(e.target.value.trim())});
    body.replaceChildren(bar,board);bar.append(h('span',{id:'stats'}),q);
    async function run(query,force){
      try{
        const d=await T.api('intel/feed',query?{q:query}:null,{force:force===true});
        board.replaceChildren();
        if(d.search){board.style.display='block';board.append(h('div',{class:'panel',style:{padding:'4px 12px'}},...d.search.map(item)));return}
        board.style.display='';
        const s=d.board.stats;
        bar.firstChild.innerHTML=`<b class="acc">${s.session}</b> · ${s.articles} ARTICLES · FLOW ${s.flow}/M · ${s.spikes} SPIKES · ${s.priority} PRIORITY · ${s.delta} DELTA · feeds ${s.feeds_ok}/${s.feeds_total}`;
        Object.entries(d.board.sections).forEach(([name,sec])=>{
          const col=h('div',{class:'col'},h('div',{class:'ph'},h('span',{style:{color:SEC_COL[name]}},'● '+name),h('span',{class:'sp'}),sec.spike?h('span',{class:'warn'},'SPIKE '+sec.spike):null,h('span',null,sec.recent+' / '+sec.total)),h('div',{class:'pb'},...(sec.items.length?sec.items.map(item):[h('div',{class:'msg'},'Belum ada item')])));
          board.append(col);
        });
        if(!d.board.stats.articles)board.prepend(h('div',{class:'msg',style:{gridColumn:'1/-1'}},'Mengambil feed pertama… coba lagi beberapa detik.'));
      }catch(e){board.replaceChildren(h('div',{class:'msg err'},e.message))}
    }
    run();T.every(60000,()=>{if(!q.value)run(null,true)});
  }
  // ---- JARINGAN SUMBER BERITA (providers/newsnet.py): 2000+ sumber gratis - RSS/Atom, Google & Bing News, Telegram, Bluesky push.
  // KPI jaringan, arus berita yang baru ditemukan (+ latensi rilis -> terminal), kelompok, sumber tercepat/tersibuk, tabel semua sumber.
  function sources(){
    const KIND={rss:'RSS',gnews:'GOOGLE',bing:'BING',tg:'TELEGRAM',bsky:'BLUESKY'};
    const ST={ok:'SEHAT',err:'ERROR',dead:'ISTIRAHAT',wait:'MENUNGGU',push:'PUSH'};
    const F={kind:'',group:'',status:'',q:''};
    const kp=h('div',{class:'grid vnone net-kpi'});
    const g=h('div',{class:'grid resp vgrow net-grid'});
    const L=T.panel('Arus temuan jaringan · realtime',{np:1,grow:true}),M=T.panel('Kelompok · tercepat · tersibuk',{grow:true}),R=T.panel('Semua sumber',{np:1,grow:true});
    g.append(L.el,M.el,R.el);body.replaceChildren(kp,g);
    const dur=v=>v==null?'—':v<90?Math.round(v)+' dtk':v<5400?Math.round(v/60)+' mnt':(v/3600).toFixed(1)+' jam';
    const k=(l,v,s,c)=>h('div',{class:'kpi'},h('div',{class:'l'},l),h('div',{class:'v '+(c||'')},v),h('div',{class:'s'},s||''));
    const seen=new Set();let first=true,labels={};
    async function tick(){
      let d;try{d=await T.api('news/net',{recent:80},{force:true})}catch(e){kp.replaceChildren(h('div',{class:'msg err'},e.message));return}
      const bk=d.by_kind||{},hl=d.health||{},lat=d.lat||{},js=d.jetstream||{},chk=(hl.ok||0)+(hl.err||0)+(hl.dead||0);labels=d.group_label||{};
      kp.replaceChildren(
        k('Total sumber',T.fmt(d.total,0),`${T.fmt(d.polled,0)} dipolling · ${T.fmt(d.push,0)} push`,'acc'),
        k('RSS / Atom',T.fmt(bk.rss||0,0),'feed resmi penerbit & lembaga'),
        k('Google · Bing',T.fmt((bk.gnews||0)+(bk.bing||0),0),`${bk.gnews||0} Google · ${bk.bing||0} Bing (kueri topik)`),
        k('Telegram',T.fmt(bk.tg||0,0),'channel publik · hanya posting baru'),
        k('Bluesky push',T.fmt(bk.bsky||0,0),js.connected?`Jetstream ● ${js.accounts||0} akun`:'Jetstream belum tersambung',js.connected?'up':'warn'),
        // kesehatan = sumber sehat / sumber yang sudah dicek (yang belum sempat dicek tidak dihitung gagal)
        k('Kesehatan',chk?Math.round((hl.ok||0)/chk*100)+'%':'—',`${T.fmt(hl.ok||0,0)} sehat · ${hl.err||0} error · ${hl.dead||0} istirahat · ${T.fmt(hl.wait||0,0)} menunggu`,(hl.err||0)>(hl.ok||0)?'warn':''),
        k('Cek / menit',T.fmt(d.polls_min,0),`${T.fmt(d.req_s,2)} req/dtk · ${d.inflight}/${d.workers} berjalan`),
        k('Berita baru / menit',T.fmt(d.new_min,1),`${T.fmt(d.new,0)} realtime · ${T.fmt(d.backlog||0,0)} backlog awal`),
        k('Latensi deteksi',lat.p50==null?'—':lat.p50+' dtk',lat.p90==null?'rilis → terminal (median)':`p90 ${lat.p90} dtk · tier-1 ${lat.t1_p50==null?'—':lat.t1_p50+' dtk'}`));
      if(!d.enabled)kp.prepend(h('div',{class:'msg',style:{gridColumn:'1/-1'}},admin?'Jaringan sumber dimatikan (NEWS_NET=0) — katalog tetap ditampilkan.':'Jaringan sumber sedang tidak aktif — katalog tetap ditampilkan.'));
      // arus temuan: terbaru di atas; yang baru masuk sejak pembaruan terakhir disorot
      const rows=(d.recent||[]).slice().reverse();
      L.body.replaceChildren(...(rows.length?rows.map(e=>{
        const fresh=!first&&!seen.has(e.id);seen.add(e.id);
        return h('a',{class:'feed net-ev'+(fresh?' feed-new':''),href:'#intel',title:e.src},
          h('div',{class:'m'},h('span',{class:'acc'},T.ago(e.t)),T.badge(KIND[e.kind]||e.kind,'TAG'),e.lat==null?null:h('span',{class:'lat',title:'rilis sumber → terminal'},'⏱ '+(e.lat<100?e.lat.toFixed(1):Math.round(e.lat))+' dtk'),
            e.prio?T.badge(e.prio):null,e.tier===1?T.badge('T1'):null,h('span',null,e.source||e.src)),
          h('div',{class:'tt'},e.title));
      }):[h('div',{class:'msg'},d.running?'Menunggu berita baru dari jaringan…':'Jaringan belum berjalan.')]));
      first=false;
      // kelompok (batang) + tercepat + tersibuk
      const groups=Object.entries(d.by_group||{}).sort((a,b)=>b[1]-a[1]),mx=Math.max(1,...groups.map(x=>x[1]));
      M.body.replaceChildren(
        h('div',{class:'net-sec'},'KELOMPOK SUMBER'),
        ...groups.map(([gk,n])=>h('div',{class:'net-bar',title:labels[gk]||gk},h('span',{class:'nb-l'},gk),h('span',{class:'nb-b'},h('i',{style:{width:(n/mx*100).toFixed(1)+'%'}})),h('span',{class:'nb-n'},T.fmt(n,0)))),
        h('div',{class:'net-sec'},'TERCEPAT · median rilis → terminal'),
        ...((d.fastest||[]).length?d.fastest.map(x=>h('div',{class:'net-li'},h('span',null,x.name),h('b',null,x.lat+' dtk'))):[h('div',{class:'mut net-li'},'menunggu data latensi')]),
        h('div',{class:'net-sec'},'TERSIBUK · berita baru'),
        ...((d.busiest||[]).length?d.busiest.map(x=>h('div',{class:'net-li'},h('span',null,x.name),h('b',null,x.new+' · tiap '+dur(x.every)))):[h('div',{class:'mut net-li'},'belum ada berita baru')]));
    }
    // tabel semua sumber (filter jenis / kelompok / status / cari)
    const sel=(opts,key)=>{const s=T.select(opts,F[key],v=>{F[key]=v;list()});s.classList.add('in');return s};
    const filt=h('div',{class:'row net-filt'},
      sel([{v:'',l:'Semua jenis'},...Object.entries(KIND).map(([v,l])=>({v,l}))],'kind'),
      sel([{v:'',l:'Semua kelompok'},...['OFF','WIRE','MKT','FX','CMD','CRY','GEO','TEC','SUP','CYB','RES','PR','ID','AGG'].map(v=>({v,l:v}))],'group'),
      sel([{v:'',l:'Semua status'},...Object.entries(ST).map(([v,l])=>({v,l}))],'status'),
      h('input',{class:'in',placeholder:'Cari sumber…',onchange:e=>{F.q=e.target.value.trim();list()}}));
    const tb=h('div',{class:'net-tbl'});R.body.append(filt,tb);
    async function list(){
      let d;try{d=await T.api('news/net/sources',Object.assign({limit:300},F),{force:true})}catch(e){tb.replaceChildren(h('div',{class:'msg err'},e.message));return}
      tb.replaceChildren(h('div',{class:'mut net-cnt'},`${T.fmt(d.total,0)} sumber${d.total>d.rows.length?' · ditampilkan '+d.rows.length:''}`),
        T.table([{label:'Sumber',left:true,wrap:true,node:(_,r)=>h('div',{class:'net-nm',title:r.name+'\n'+(labels[r.group]||r.group)+(r.url?'\n'+r.url:'')},h('b',null,r.name),
            h('span',null,(KIND[r.kind]||r.kind)+' · '+r.group+(r.tier===1?' · T1':'')))},
          {label:'Status',node:(_,r)=>h('span',{class:'net-st st-'+r.status,title:r.err||''},ST[r.status]||r.status)},
          {label:'Interval',get:r=>r.kind==='bsky'?'push':dur(r.every)},{label:'Cek',get:r=>r.polls==null?'—':r.polls},
          {label:'Baru',get:r=>r.new==null?'—':r.new},{label:'Latensi',get:r=>r.lat==null?'—':r.lat+' dtk'},
          {label:'Terakhir',get:r=>r.last==null?'—':dur(r.last)+' lalu'}],d.rows));
    }
    tick();list();T.every(5000,tick);T.every(20000,list);
  }
  function catalyst(){
    const g=h('div',{class:'grid resp vgrow',style:{gridTemplateColumns:'1fr 1.6fr',height:'calc(100vh - 192px)',minHeight:'400px'}});
    body.replaceChildren(g);
    const L=T.panel('Catalyst Feed',{np:1}),R=T.panel('Detail');g.append(L.el,R.el);
    T.load(L.body,T.api('intel/catalysts'),d=>{
      const show=c=>{
        R.body.replaceChildren(h('div',{class:'row'},T.badge(c.impact+' IMPACT',c.impact),T.badge(c.bias),h('span',{class:'mut'},c.region+' · '+c.asset)),
          h('h3',{style:{margin:'8px 0'}},c.title),
          h('div',{class:'txt'},c.analysis||c.text),
          h('div',{class:'mut',style:{margin:'12px 0 4px',fontSize:'9px',letterSpacing:'.06em'}},'MARKET IMPACT'),
          T.table([{label:'Instrument',left:true,k:'sym'},{label:'Bias',node:(_,r)=>T.badge(r.dir)},{label:'Strength',k:'weight'}],c.instruments),
          h('div',{class:'mut',style:{margin:'12px 0 4px',fontSize:'9px',letterSpacing:'.06em'}},`HEADLINES (${c.count} / 36h)`),
          ...c.headlines.map(x=>h('a',{class:'feed',href:x.link,target:'_blank'},h('div',{class:'m'},h('span',{class:'acc'},T.ago(x.ts)),h('span',null,x.source)),h('div',{class:'tt'},x.title))));
      };
      if(!d.catalysts.length){L.body.append(h('div',{class:'msg'},'Belum ada katalis; tunggu feed berita terkumpul.'));return}
      L.body.append(T.table([{label:'Title',left:true,get:r=>r.title,cls:()=>'wrap'},{label:'Region',k:'region'},{label:'Bias',node:(_,r)=>T.badge(r.bias)},{label:'Impact',node:(_,r)=>T.badge(r.impact)}],d.catalysts,{onRow:show}));
      show(d.catalysts[0]);
    });
  }
  function map(){T.catalystMap(body)}
  function research(){
    const wrap=h('div',{class:'vgrow vcol'});body.replaceChildren(wrap);
    T.load(wrap,T.api('intel/research'),d=>{
      wrap.append(h('div',{class:'panel vnone',style:{padding:'14px 16px',marginBottom:'8px'}},h('div',{style:{fontSize:'17px',fontWeight:700}},'Cross-asset research to evaluate shifts in market expectations.'),h('div',{class:'mut',style:{marginTop:'6px'}},d.llm?'Ringkasan ditulis AI lokal'+(T.role==='admin'?' (Ollama, '+((d.llm_status&&d.llm_status.model)||'')+')':'')+' dari headline terkini; yang belum selesai ditulis memakai ringkasan otomatis.':'Ringkasan dibuat otomatis (rule-based).'+(T.role==='admin'?' Jalankan install.bat untuk memasang AI lokal (Ollama) agar narasi ditulis model.':''))));
      if(!d.publications.length)wrap.append(h('div',{class:'msg'},'Belum ada publikasi'));
      const pubs=[];
      d.publications.forEach((p,i)=>pubs.push(h('div',{class:'panel rs-card',style:{padding:'12px 14px',marginBottom:'6px'}},h('div',{class:'row'},h('b',{class:'acc'},String(i+1).padStart(2,'0')),T.badge(p.asset.toUpperCase(),'TAG'),T.badge(p.impact),h('span',{class:'mut',style:{marginLeft:'auto'}},new Date(p.ts*1000).toLocaleString('en-GB'))),h('div',{style:{fontWeight:700,fontSize:'14px',margin:'6px 0'}},p.title,p.ai?h('span',{class:'badge b-TAG',style:{marginLeft:'8px'}},'AI'):null),h('div',{class:'txt'},p.body),h('div',{class:'row',style:{marginTop:'6px'}},...p.instruments.map(x=>h('span',{class:'chip'},x))))));
      if(pubs.length)wrap.append(pubs.length<=9?T.fgrid(pubs,{max:3,cls:'vgrow rs-grid',mcol:'380px'}):h('div',{class:'vgrow vscroll rs-list'},...pubs));
    });
  }
  go();
};
})();
