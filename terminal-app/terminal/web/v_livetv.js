// =====================================================================================================================
// LIVE NEWS TV (DASHBOARD): beberapa siaran langsung channel berita ekonomi besar di YouTube - GRATIS, tanpa API key.
//   - daftar channel & ID siaran dari server (/api/livetv: halaman /live channel + RSS publik, tanpa API berbayar)
//   - 1 / 2 / 4 layar sekaligus; tiap layar bisa diganti channel-nya (klik channel di daftar kanan)
//   - AUDIO: satu tombol bisukan / nyalakan; hanya SATU layar yang bersuara (ikon speaker di tiap layar) agar tidak bertabrakan
//   - DUCKING: saat notifikasi dibacakan (pusat notifikasi DASHBOARD), suara live news otomatis MENGECIL lalu kembali normal
//   - channel/video tambahan: tempel URL YouTube, @handle, atau ID channel
//   - siaran yang tidak boleh diputar di luar YouTube -> otomatis video terbaru channel itu, atau tombol "Tonton di YouTube"
// Pemutar = embed resmi YouTube + IFrame Player API (mute/unMute/setVolume). Pengaturan disimpan per browser.
// =====================================================================================================================
(function(){
const h=T.h;
const LS='tm.livetv.v1';
const SV=p=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>';
const IC={
  on:SV('<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4.2 4.2 0 0 1 0 6"/><path d="M18 6.5a7.8 7.8 0 0 1 0 11"/>'),
  off:SV('<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M16 9.5l5 5M21 9.5l-5 5"/>'),
  ext:SV('<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>'),
  tv:SV('<rect x="3" y="5.5" width="18" height="12.5" rx="2"/><path d="M8.5 21h7M9 2.5l3 3 3-3"/>'),
  x:SV('<path d="M6 6l12 12M18 6L6 18"/>'),
  eye:SV('<path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>'),
  eyeoff:SV('<path d="M3 3l18 18"/><path d="M10.6 5.6A9.8 9.8 0 0 1 12 5.5c6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-3.1 3.9M6.5 7.3C4 9 2.5 12 2.5 12s3.5 6.5 9.5 6.5c1.4 0 2.7-.3 3.8-.8"/><path d="M9.9 9.9a2.8 2.8 0 0 0 4.2 4.2"/>')};
const DUCK_OPTS=[[0,'diam'],[10,'10%'],[20,'20%'],[35,'35%']];
const wide=()=>matchMedia('(min-width:900px)').matches;
const st=Object.assign({n:wide()?4:1,tiles:[],focus:0,audio:false,vol:80,duck:20,custom:[],hidden:false,world:[],wopen:false},(T.ls&&T.ls.get(LS,null))||{});
if(!Array.isArray(st.world))st.world=[];
if(![1,2,4].includes(st.n))st.n=wide()?4:1;
const save=()=>T.ls&&T.ls.set(LS,st);
if(T.PREFETCH&&T.PREFETCH.dashboard)T.PREFETCH.dashboard.push(['livetv']);   // ikut diambil lebih dulu saat kursor menyentuh menu DASHBOARD

// ---------------------------------------------------------------- YouTube IFrame Player API (dimuat sekali, gratis)
let apiP=null;
T.ytApi=()=>{
  if(window.YT&&window.YT.Player)return Promise.resolve(window.YT);
  if(apiP)return apiP;
  apiP=new Promise((res,rej)=>{
    const prev=window.onYouTubeIframeAPIReady;
    const to=setTimeout(()=>{apiP=null;rej(new Error('YouTube API tidak termuat'))},15000);
    window.onYouTubeIframeAPIReady=()=>{clearTimeout(to);try{prev&&prev()}catch(e){}res(window.YT)};
    const s=document.createElement('script');s.src='https://www.youtube.com/iframe_api';s.async=true;
    s.onerror=()=>{clearTimeout(to);apiP=null;rej(new Error('YouTube API diblokir'))};
    document.head.append(s);
  });
  return apiP;
};

// ---------------------------------------------------------------- kandidat video per channel (live dulu, lalu video terbaru)
function cands(ch){
  if(!ch)return [];
  const out=[];
  if(ch.video&&(ch.state==='live'||ch.state==='video'||ch.kind==='video')&&ch.embed!==false)out.push({vid:ch.video,live:ch.state==='live',title:ch.title});
  (ch.vods||[]).forEach(v=>out.push({vid:v.video,live:false,title:v.title,ts:v.ts}));
  if(!out.length&&ch.cid&&(ch.state==='error'||ch.state==='unknown'))out.push({channel:ch.cid,live:true,title:null});   // server gagal cek: embed live_stream channel
  return out;
}
function src(c){
  const q=new URLSearchParams({autoplay:'1',mute:'1',playsinline:'1',rel:'0',modestbranding:'1',enablejsapi:'1',origin:location.origin});
  if(c.channel){q.set('channel',c.channel);return 'https://www.youtube.com/embed/live_stream?'+q.toString()}
  return 'https://www.youtube.com/embed/'+encodeURIComponent(c.vid)+'?'+q.toString();
}
const watchUrl=ch=>ch&&ch.video&&ch.state==='live'?'https://www.youtube.com/watch?v='+ch.video:ch&&ch.cid?'https://www.youtube.com/channel/'+ch.cid+'/live':ch&&ch.handle?'https://www.youtube.com/@'+ch.handle+'/live':'https://www.youtube.com/';

// ---------------------------------------------------------------- panel
T.liveTV=function(opts={}){
  // opts.cap = batas layar awal (dashboard TV+CAM: 2) · opts.paused = dibuat dalam keadaan dijeda (mode CAM di dashboard)
  const g=T.gen;
  const P=T.panel('Live News TV',{np:1});
  P.el.classList.add('ltv');
  const head=P.head;
  head.firstChild.textContent='';head.firstChild.append(h('span',{class:'ltv-ic',html:IC.tv}),h('span',{class:'ltv-ttl'},'Live News TV'));
  let chans=[],byId={},tiles=[],ducked=false,unlocked=!!(navigator.userActivation&&navigator.userActivation.hasBeenActive),apiOk=null,msg='';
  let cap=Math.max(1,Math.min(4,opts.cap||4));     // batas layar dari luar (dashboard mode TV+CAM: maks. 2)
  let paused=!!opts.paused;                        // dijeda dari luar (panel tidak tampil): tidak ada pemutar sama sekali
  const N=()=>Math.min(st.n,cap);
  const grid=h('div',{class:'ltv-grid'});
  const list=h('div',{class:'ltv-list'});
  const note=h('div',{class:'ltv-note'});
  const body=h('div',{class:'ltv-body'},h('div',{class:'ltv-main'},grid,note),list);
  P.body.append(body);
  // tinggi daftar channel mengikuti tinggi layar video (desktop)
  try{const ro=new ResizeObserver(()=>{list.style.setProperty('--ltv-h',Math.max(180,grid.offsetHeight+(note.offsetHeight||0))+'px')});ro.observe(grid);T.timers.push(()=>ro.disconnect())}catch(e){}
  // ---- kontrol di header
  const audioBtn=h('button',{class:'ltv-audio',onclick:()=>{unlocked=true;st.audio=!st.audio;save();applyAudio();drawHead()}});
  const vol=h('input',{type:'range',min:'0',max:'100',step:'1',value:String(st.vol),class:'ltv-vol',title:'Volume live news',oninput:e=>{st.vol=+e.target.value;save();ramp(true)}});
  const duckSel=T.select(DUCK_OPTS.map(([v,l])=>({v,l:'Notif: '+l})),st.duck,v=>{st.duck=+v;save();if(ducked)ramp()});
  duckSel.classList.add('ltv-duck');duckSel.title='Volume live news saat notifikasi dibacakan (otomatis kembali normal sesudahnya)';
  const duckTag=h('span',{class:'ltv-ducktag',title:'Notifikasi sedang dibacakan: suara live news dikecilkan sementara'},'↓ NOTIFIKASI');
  const layout=h('div',{class:'ltv-seg'},...[1,2,4].map(n=>h('button',{'data-n':n,title:n+' layar',onclick:()=>{if(st.n===n)return;st.n=n;save();build()}},n+'')));
  const hideBtn=h('button',{class:'ltv-hide',onclick:()=>{st.hidden=!st.hidden;save();if(st.hidden){destroyAll();P.el.classList.add('min')}else{P.el.classList.remove('min');build()}drawHead();
    if(P.el._fitTV)requestAnimationFrame(()=>P.el._fitTV&&P.el._fitTV())}});
  // dashboard fullscreen: daftar channel = panel melayang di atas layar video (tombol CHANNEL) supaya video lebih besar
  const chBtn=h('button',{class:'ltv-chbtn',title:'Pilih / tambah channel',onclick:e=>{e.stopPropagation();P.el.classList.toggle('lst');chBtn.classList.toggle('on',P.el.classList.contains('lst'))}},'CHANNEL ▾');
  const closeList=()=>{P.el.classList.remove('lst');chBtn.classList.remove('on')};
  head.append(duckTag,layout,h('span',{class:'ltv-volw'},vol),duckSel,audioBtn,chBtn,hideBtn);
  const shade=h('div',{class:'ltv-off'},h('span',{html:IC.tv}),'Live TV disembunyikan (hemat kuota) — klik TAMPILKAN di kanan atas.');
  P.el.append(shade);
  function drawHead(){
    audioBtn.innerHTML='';audioBtn.className='ltv-audio'+(st.audio?' on':'');
    audioBtn.append(h('span',{html:st.audio?IC.on:IC.off}),h('span',{class:'ltv-tx'},st.audio?'AUDIO NYALA':'AUDIO MATI'));
    audioBtn.title=st.audio?'Bisukan live news':'Nyalakan suara live news (hanya layar bertanda speaker yang bersuara)';
    [...layout.children].forEach(b=>{b.classList.toggle('on',+b.dataset.n===N());b.disabled=+b.dataset.n>cap});   // dibatasi dari luar: tombol di atas batas disembunyikan
    hideBtn.replaceChildren(h('span',{class:'ltv-ic2',html:st.hidden?IC.eye:IC.eyeoff}),h('span',{class:'ltv-tx'},st.hidden?'Tampilkan':'Sembunyikan'));
    hideBtn.title=st.hidden?'Putar lagi live news':'Hentikan & sembunyikan live news (hemat kuota)';
    duckTag.classList.toggle('on',ducked&&st.audio);
    note.textContent=msg;note.style.display=msg?'':'none';
  }
  if(st.hidden)P.el.classList.add('min');

  // ---------------------------------------------------------------- daftar channel
  function allChans(){return chans.concat(st.custom.map(c=>Object.assign({custom:true},c)),
    st.world.filter(w=>w&&w.id&&!chans.some(c=>c.id===w.id)).map(c=>Object.assign({world:true},c)))}
  function drawList(){
    const items=allChans();
    const add=h('input',{class:'in',placeholder:'URL YouTube / @handle / ID channel',onkeydown:e=>{if(e.key==='Enter')addCustom(add.value)}});
    const addBtn=h('button',{class:'btn sm',onclick:()=>addCustom(add.value)},'+ Tambah');
    list.replaceChildren(h('div',{class:'ltv-lh'},'CHANNEL',h('small',null,'klik = tampilkan di layar terpilih')),
      ...items.map(ch=>{
        const onTile=tiles.findIndex(t=>t.ch&&t.ch.id===ch.id);
        const state=ch.state==='live'?'live':ch.state==='error'?'err':(ch.vods&&ch.vods.length)||ch.kind==='video'?'vod':'off';
        const lab={live:'LIVE',vod:'VIDEO',off:'OFFLINE',err:'?'}[state];
        return h('div',{class:'ltv-ch'+(onTile>=0?' on':''),'data-id':ch.id,title:(ch.desc||ch.name)+(ch.title?'\n'+ch.title:'')+(ch.error?'\n'+ch.error:''),onclick:e=>{if(e.target.closest('.ltv-rm'))return;assign(ch.id)}},
          h('i',{class:'ltv-dot '+state}),
          h('div',{class:'ltv-cht'},h('b',null,ch.name),h('small',null,ch.state==='live'?(ch.title||'Siaran langsung'):ch.state==='error'?'status tidak terbaca · dicoba lagi':(ch.vods&&ch.vods[0]?'Terbaru: '+ch.vods[0].title:(ch.title||'tidak live')))),
          h('span',{class:'ltv-st '+state},lab),onTile>=0?h('span',{class:'ltv-slot',title:'Tampil di layar '+(onTile+1)},String(onTile+1)):null,
          ch.custom?h('button',{class:'ltv-rm',title:'Hapus channel tambahan',html:IC.x,onclick:()=>{st.custom=st.custom.filter(c=>c.id!==ch.id);st.tiles=st.tiles.map(t=>t===ch.id?null:t);save();build();drawList()}}):
          ch.world?h('button',{class:'ltv-rm',title:'Hapus dari daftar (channel katalog dunia)',html:IC.x,onclick:()=>{st.world=st.world.filter(c=>c.id!==ch.id);st.tiles=st.tiles.map(t=>t===ch.id?null:t);save();build();drawList()}}):null);
      }),
      h('div',{class:'ltv-add'},add,addBtn),
      h('button',{class:'ltv-lh ltvw-h'+(st.wopen?' on':''),title:'Channel berita 24 jam dari semua region & negara',onclick:()=>{st.wopen=!st.wopen;save();drawList()}},
        (st.wopen?'▾ ':'▸ ')+'KATALOG TV DUNIA',h('small',null,(world&&world.total?world.total:'±150')+' channel · per region / negara')),
      st.wopen?worldBrowser():null);
  }
  // ---------------------------------------------------------------- KATALOG TV DUNIA (semua region; status dari server)
  let world=null,wload=null;
  const wst={reg:'ALL',q:'',biz:false};
  function loadWorld(force){
    if(wload&&!force)return wload;
    wload=T.api('livetv/world',null,force?{force:true,bg:true}:{}).then(d=>{world=d;return d}).catch(e=>{world=world||{channels:[],regions:[],error:e.message};return world}).finally(()=>{wload=null});
    return wload;
  }
  function worldBrowser(){
    const box=h('div',{class:'ltvw'});
    const inp=h('input',{class:'in',placeholder:'Cari channel / negara / bahasa…',value:wst.q,oninput:e=>{wst.q=e.target.value;rows()}});
    const regs=h('div',{class:'cb-regs'});
    const listEl=h('div',{class:'ltvw-list'});
    box.append(regs,h('label',{class:'cb-search'},inp),listEl);
    function drawRegs(){
      regs.replaceChildren(...[['ALL','Semua']].concat(((world||{}).regions||[]).map(r=>[r.id,r.name])).map(([k,l])=>h('button',{class:wst.reg===k?'on':'',onclick:()=>{wst.reg=k;drawRegs();rows()}},l)),
        h('button',{class:'cb-biz'+(wst.biz?' on':''),title:'Hanya channel bisnis / pasar',onclick:()=>{wst.biz=!wst.biz;drawRegs();rows()}},'BISNIS'));
    }
    function rows(){
      if(!world){listEl.replaceChildren(h('div',{class:'msg'},'Memuat katalog TV dunia…'));return}
      const q=wst.q.trim().toLowerCase();
      const on=new Set(tiles.map(t=>t.ch&&t.ch.id));
      const cs=(world.channels||[]).filter(c=>(wst.reg==='ALL'||c.region===wst.reg)&&(!wst.biz||(c.flags||[]).includes('b'))&&
        (!q||(c.name+' '+(c.country||'')+' '+(c.lang||'')+' '+(c.desc||'')).toLowerCase().includes(q)));
      const lab={live:'LIVE',video:'VIDEO',upcoming:'NANTI',none:'OFFLINE',error:'?',unknown:'…'};
      listEl.replaceChildren(h('div',{class:'cb-count'},cs.length+' channel · '+(world.live||0)+' sedang live (pengecekan berjalan bertahap)'),
        ...cs.map(c=>{const s=c.state==='live'?'live':c.state==='error'?'err':c.state==='unknown'?'off':(c.vods&&c.vods.length)||c.state==='video'?'vod':'off';
          return h('div',{class:'ltv-ch'+(on.has(c.id)?' on':''),title:(c.desc||c.name)+(c.title?'\n'+c.title:''),onclick:()=>assignWorld(c)},
            h('i',{class:'ltv-dot '+s}),h('div',{class:'ltv-cht'},h('b',null,c.name),h('small',null,(c.cc?c.cc+' · ':'')+(c.country||'')+(c.lang?' · '+c.lang:'')+((c.flags||[]).includes('b')?' · bisnis':''))),
            h('span',{class:'ltv-st '+s},lab[c.state]||'…'),on.has(c.id)?h('span',{class:'ltv-slot'},'▶'):null)}));
    }
    drawRegs();rows();
    loadWorld(false).then(()=>{if(box.isConnected||!box.parentNode){drawRegs();rows()}});
    box._redraw=rows;
    return box;
  }
  async function assignWorld(c){
    if(c.core||chans.some(x=>x.id===c.id)){assign(c.id);return}
    msg='Memeriksa '+c.name+'…';drawHead();
    let r=null;
    try{r=await T.rawFetch('livetv/one',{id:c.id})}catch(e){r=Object.assign({},c)}
    if(g!==T.gen)return;
    msg='';
    st.world=st.world.filter(w=>w.id!==c.id).concat(Object.assign({},r,{id:c.id})).slice(-16);save();
    byId[c.id]=Object.assign({world:true},r,{id:c.id});
    assign(c.id);
  }
  async function addCustom(q){
    q=(q||'').trim();if(!q)return;
    msg='Mencari channel…';drawHead();
    try{
      const d=await T.rawFetch('livetv/lookup',{q});
      const id='c-'+(d.video&&d.kind==='video'?d.video:(d.cid||d.handle||q)).replace(/[^A-Za-z0-9_-]/g,'').slice(0,40);
      const ch={id,name:d.name||q,kind:d.kind,state:d.state,video:d.video,title:d.title,embed:d.embed,vods:(d.vods||[]).slice(0,5),cid:d.cid,handle:d.handle,desc:'Channel tambahan Anda'};
      st.custom=st.custom.filter(c=>c.id!==id).concat(ch).slice(-12);save();
      msg='';assign(id);drawList();
    }catch(e){msg='Tidak bisa menambah: '+String(e.message||e).replace(/^[A-Za-z_.]*(?:Error|Exception):\s*/,'');drawHead()}
  }
  function assign(id){
    const i=Math.min(st.focus,N()-1);
    const j=st.tiles.indexOf(id);
    while(st.tiles.length<N())st.tiles.push(null);
    if(j>=0&&j!==i&&j<N())st.tiles[j]=st.tiles[i];          // channel sudah di layar lain: tukar
    st.tiles[i]=id;save();
    closeList();build();drawList();
  }

  // ---------------------------------------------------------------- layar (tile) & pemutar
  function pickDefaults(def){
    const ids=allChans().map(c=>c.id);
    const out=[];
    st.tiles.slice(0,N()).forEach(t=>{if(t&&ids.includes(t)&&!out.includes(t))out.push(t)});
    const pref=(def||[]).concat(allChans().filter(c=>c.state==='live').map(c=>c.id),ids);
    for(const id of pref){if(out.length>=N())break;if(!out.includes(id))out.push(id)}
    st.tiles=out.concat(st.tiles.slice(N()).filter(t=>!out.includes(t)));       // pilihan layar di luar batas (mode TV+CAM) tetap diingat
  }
  function destroyAll(){tiles.forEach(t=>{try{t.player&&t.player.destroy&&t.player.destroy()}catch(e){}});tiles=[];grid.replaceChildren()}
  function build(){
    destroyAll();
    if(st.hidden||paused)return;
    if(!chans.length&&!st.custom.length){grid.replaceChildren(h('div',{class:'msg'},'Memuat daftar channel…'));return}
    pickDefaults(T._ltvDefault);
    if(st.focus>=N())st.focus=0;
    grid.className='ltv-grid n'+N();
    tiles=st.tiles.slice(0,N()).map((id,i)=>mkTile(byId[id]||allChans().find(c=>c.id===id),i));
    save();drawHead();
    if(P.el._fitTV)requestAnimationFrame(()=>P.el._fitTV&&P.el._fitTV());     // jumlah layar berubah -> susunan & lebar panel dihitung ulang
  }
  function mkTile(ch,i){
    const t={i,ch,c:cands(ch),ci:0,player:null,ready:false,ifr:null};
    const box=h('div',{class:'ltv-tv'});
    const spk=h('button',{class:'ltv-spk',onclick:e=>{e.stopPropagation();unlocked=true;if(st.focus===i&&st.audio){st.audio=false}else{st.focus=i;st.audio=true}save();applyAudio();drawHead();markFocus()}});
    const bar=h('div',{class:'ltv-bar',onclick:()=>{st.focus=i;save();markFocus();if(st.audio)applyAudio()}},
      h('span',{class:'ltv-n'},String(i+1)),h('b',null,ch?ch.name:'—'),h('span',{class:'ltv-badge'}),h('span',{class:'sp'}),
      spk,h('a',{class:'ltv-yt',href:watchUrl(ch),target:'_blank',rel:'noopener',title:'Tonton di YouTube',html:IC.ext,onclick:e=>e.stopPropagation()}));
    const el=h('div',{class:'ltv-tile','data-i':i,'data-ch':ch?ch.id:''},bar,box);
    t.el=el;t.box=box;t.spk=spk;t.badge=bar.querySelector('.ltv-badge');
    grid.append(el);
    load(t);
    return t;
  }
  function badge(t){
    const c=t.c[t.ci];
    t.badge.className='ltv-badge '+(c&&c.live?'live':'vod');
    t.badge.textContent=!c?'':c.live?'● LIVE':'VIDEO';
    t.badge.title=c&&c.title?c.title:'';
  }
  function fallback(t,why){
    const ch=t.ch;
    t.box.replaceChildren(h('div',{class:'ltv-fb'},h('span',{html:IC.tv}),h('b',null,ch?ch.name:'Channel'),h('small',null,why),
      h('a',{class:'btn on',href:watchUrl(ch),target:'_blank',rel:'noopener'},'Tonton di YouTube ↗')));
    t.player=null;t.ready=false;t.badge.textContent='';
  }
  function load(t){
    try{t.player&&t.player.destroy&&t.player.destroy()}catch(e){}
    t.player=null;t.ready=false;
    const c=t.c[t.ci];
    if(!t.ch){fallback(t,'Pilih channel dari daftar.');return}
    if(!c){fallback(t,t.ch.state==='live'&&t.ch.embed===false?'Siaran ini tidak mengizinkan diputar di luar YouTube.':t.ch.state==='error'?'Status channel belum terbaca dari server — dicoba lagi otomatis.':'Channel sedang tidak live & belum ada video terbaru.');return}
    badge(t);
    const ifr=h('iframe',{src:src(c),title:(t.ch.name||'YouTube')+' · live news',allow:'autoplay; encrypted-media; picture-in-picture; fullscreen',allowfullscreen:true,
      referrerpolicy:'strict-origin-when-cross-origin',frameborder:'0'});
    t.ifr=ifr;t.box.replaceChildren(ifr);
    T.ytApi().then(YT=>{
      if(g!==T.gen||!ifr.isConnected)return;
      apiOk=true;
      t.player=new YT.Player(ifr,{events:{
        onReady:()=>{t.ready=true;applyAudio(t)},
        onError:e=>{const code=e&&e.data;
          if(t.ci<t.c.length-1){t.ci++;load(t);return}                           // 101/150 embed ditolak, 100 hilang, 2 ID salah -> kandidat berikutnya
          fallback(t,code===101||code===150?'Pemilik video tidak mengizinkan diputar di luar YouTube.':code===153?'Browser tidak mengirim alamat website (Referer) yang diwajibkan YouTube.':'Video tidak bisa diputar (kode '+code+').')},
        onStateChange:e=>{if(e&&e.data===0&&c.live)setTimeout(()=>{if(g===T.gen&&t.ifr===ifr)refresh(true)},5000)}   // siaran berakhir -> cek ulang
      }});
    }).catch(err=>{if(g!==T.gen)return;apiOk=false;msg='Kontrol audio tidak tersedia ('+err.message+'). Video tetap bisa diputar; atur suara lewat tombol di pemutar.';drawHead()});
  }
  function markFocus(){tiles.forEach(t=>{t.el.classList.toggle('focus',t.i===st.focus);const on=st.audio&&t.i===st.focus;t.spk.innerHTML=on?IC.on:IC.off;
    t.spk.title=on?'Layar ini bersuara · klik untuk bisukan':'Jadikan layar ini yang bersuara';t.spk.classList.toggle('on',on)})}

  // ---------------------------------------------------------------- audio: satu layar bersuara + ducking saat notifikasi
  const call=(t,fn,...a)=>{try{t.player&&t.player[fn]&&t.player[fn](...a)}catch(e){}};
  let rampT=null,cur=null;
  const goal=()=>ducked?st.vol*st.duck/100:st.vol;
  function ramp(now){
    const t=tiles[st.focus];if(!t||!t.ready)return;
    clearInterval(rampT);rampT=null;
    const to=goal();
    if(now||cur==null){cur=to;call(t,'setVolume',Math.round(to));return}
    const from=cur,steps=9;let k=0;
    rampT=setInterval(()=>{k++;cur=from+(to-from)*k/steps;call(t,'setVolume',Math.round(cur));if(k>=steps){clearInterval(rampT);rampT=null}},34);
  }
  function applyAudio(only){
    markFocus();
    tiles.forEach(t=>{
      if(!t.ready||(only&&t!==only))return;
      const on=st.audio&&t.i===st.focus;
      if(on&&unlocked){call(t,'unMute');cur=null;ramp(true);call(t,'playVideo')}
      else{call(t,'mute');if(on&&!unlocked)gestureHint()}
    });
  }
  let hint=null;
  function gestureHint(){
    if(hint||unlocked)return;
    hint=h('div',{class:'ltv-hint'},'Klik di mana saja untuk menyalakan suara live news (browser menahan suara sebelum ada klik).');
    P.body.prepend(hint);
  }
  const onGesture=()=>{if(unlocked&&!hint)return;unlocked=true;if(hint){hint.remove();hint=null}if(st.audio)applyAudio()};
  ['pointerdown','keydown','touchstart'].forEach(ev=>document.addEventListener(ev,onGesture,{passive:true}));
  const offDuck=T.duck?T.duck.on(on=>{ducked=on;drawHead();ramp()}):()=>{};
  ducked=!!(T.duck&&T.duck.active());
  T.timers.push(()=>{offDuck();clearInterval(rampT);['pointerdown','keydown','touchstart'].forEach(ev=>document.removeEventListener(ev,onGesture));destroyAll()});

  // ---------------------------------------------------------------- data channel dari server
  function setChans(d){
    chans=d.channels||[];byId={};
    allChans().forEach(c=>byId[c.id]=c);
    T._ltvDefault=d.default||[];
  }
  async function refresh(force){
    try{
      const d=await T.api('livetv',null,force?{force:true,bg:true}:{});
      if(g!==T.gen)return;
      // channel katalog dunia yang sedang tampil: status terbaru langsung dari server (ID siaran bisa berganti)
      const ws=tiles.map(t=>t.ch).filter(c=>c&&c.world);
      if(ws.length){
        const rs=await Promise.all(ws.map(c=>T.rawFetch('livetv/one',{id:c.id}).catch(()=>null)));
        if(g!==T.gen)return;
        rs.forEach(r=>{if(!r||!r.id)return;const i=st.world.findIndex(w=>w.id===r.id);if(i>=0)st.world[i]=Object.assign({},r)});
        save();
      }
      setChans(d);
      if(!tiles.length)build();
      else tiles.forEach(t=>{                                       // hanya layar yang videonya berganti -> pemutar dibuat ulang
        const nc=t.ch&&byId[t.ch.id];if(!nc)return;
        const key=x=>x?(x.vid||x.channel):null;
        const a=cands(nc),now0=t.c[t.ci],first=a[0],at=a.findIndex(x=>key(x)===key(now0));
        t.ch=nc;t.c=a;
        const becameLive=first&&first.live&&!(now0&&now0.live);
        if(at>=0&&t.ready&&!becameLive){t.ci=at;return}                // video yang sedang diputar masih berlaku: biarkan
        if(key(first)===key(now0)){t.ci=0;return}
        t.ci=0;load(t);
      });
      drawList();
    }catch(e){if(g!==T.gen)return;if(!chans.length){grid.replaceChildren(h('div',{class:'msg err'},'Daftar channel tidak tersedia: '+e.message))}}
  }
  drawHead();
  const hit=T.cache.get('livetv');
  if(hit){setChans(hit.data);build();drawList()}
  else grid.replaceChildren(h('div',{class:'msg loading'},h('i',{class:'spin'}),'Memuat live news…'));
  refresh(!!hit);
  T.every(600000,()=>refresh(true));
  T.liveTVState=()=>({n:st.n,audio:st.audio,focus:st.focus,vol:st.vol,duck:st.duck,ducked,tiles:tiles.map(t=>t.ch&&t.ch.id),cur,apiOk});
  // Layar penuh dashboard: jumlah layar & susunan kolom x baris diatur dari luar (lebar panel dihitung agar tiap layar 16:9).
  P.el._ltvN=()=>st.hidden||paused?0:N();
  P.el._ltvPause=on=>{on=!!on;if(on===paused)return;paused=on;if(on){destroyAll();closeList()}else build()};
  P.el._ltvCap=m=>{m=Math.max(1,Math.min(4,m||4));if(m===cap)return;cap=m;drawHead();if(chans.length||st.custom.length||st.world.length)build()};
  P.el._ltvWorld=()=>worldBrowser();
  // putar satu channel (inti atau katalog dunia) di layar terpilih - dipakai menu LIVE (daftar TV zona hotspot)
  P.el._ltvPlay=(id,name)=>{if(!id)return;if(byId[id]||chans.some(c=>c.id===id))assign(id);else assignWorld({id,name:name||id})};
  P.el._ltvApply=(c,r)=>{
    if(c==null){grid.style.removeProperty('grid-template-columns');grid.style.removeProperty('grid-template-rows');return}
    grid.style.gridTemplateColumns='repeat('+c+',minmax(0,1fr))';grid.style.gridTemplateRows='repeat('+r+',minmax(0,1fr))';
  };
  return P.el;
};
// ---------------------------------------------------------------- susunan dinding video (dashboard, menu LIVE)
// walls = panel LIVE NEWS TV / LIVE CAM yang tampil; H = tinggi baris; Wmax = lebar maksimum semua dinding.
// Semua kombinasi susunan (kolom x baris) dicoba. Lebar alami = kolom x tinggi layar x 16/9. Bila total > Wmax, semua
// dinding dipersempit proporsional (video "cover" terpotong). fill=true (menu LIVE): sisa lebar dibagi ke dinding, tetapi
// paling banyak `grow` (default 9%) agar video terpotong <= 8% (sisa kecil jadi margin, bukan potongan besar).
// Skor = luas layar x (1 - porsi terpotong)^2 -> susunan tanpa potongan selalu menang. Hasil langsung diterapkan (kecuali dry).
// Layar POTRET: lebar & tinggi dinding ditentukan tata letak (grid CSS), bukan dihitung dari tinggi baris. Pilih susunan
// (kolom x baris) dengan skor terbaik untuk kotak dinding yang sebenarnya (skor sama dengan T.wallFit).
T.wallBox=p=>{
  if(!p||p.classList.contains('min')||p.style.display==='none')return null;
  const n=p._camN?p._camN():(p._ltvN?p._ltvN():4);
  const head=(p.querySelector('.ph')||{}).offsetHeight||34,pad=12,gap=6,W=p.clientWidth,H=p.clientHeight;
  const cs=n>=4?[[2,2],[4,1],[1,4]]:n===3?[[3,1],[2,2],[1,3]]:n===2?[[2,1],[1,2]]:[[1,1]];
  let best=null;
  for(const [c,r] of cs){
    const tw=(W-pad-(c-1)*gap)/c,th=(H-head-pad-(r-1)*gap)/r;if(tw<=20||th<=20)continue;
    const crop=tw/th>16/9?1-th/(tw*9/16):1-tw/(th*16/9),score=c*r*tw*th*Math.pow(1-crop,2);
    if(!best||score>best.score)best={c,r,score};
  }
  const ap=p._camApply||p._ltvApply;if(best&&ap)ap(best.c,best.r);
  return best;
};
T.PORTRAIT_MQ='(orientation:portrait) and (min-width:700px) and (min-height:900px)';
T.wallFit=(walls,H,Wmax,o={})=>{
  const GAP=o.gap0!=null?o.gap0:8,pad=12,gap=6,grow=o.grow!=null?o.grow:1.09;
  const opt=walls.map(p=>{
    if(p.classList.contains('min'))return [{p,min:true,w:o.minW||Math.min(Wmax*.22,280)}];
    const n=p._camN?p._camN():(p._ltvN?p._ltvN():4);
    const head=(p.querySelector('.ph')||{}).offsetHeight||34;
    const cs=n>=4?[[2,2],[4,1],[1,4]]:n===3?[[3,1],[2,2],[1,3]]:n===2?[[2,1],[1,2]]:[[1,1]];
    const a=cs.map(([c,r])=>{const th=(H-head-pad-(r-1)*gap)/r;return th>20?{p,c,r,th,w:c*th*16/9+(c-1)*gap+pad}:null}).filter(Boolean);
    return a.length?a:[{p,min:true,w:Wmax*.2}];
  });
  let best=null;
  const walk=(i,acc)=>{
    if(i<opt.length){opt[i].forEach(x=>{acc.push(x);walk(i+1,acc);acc.pop()});return}
    const fixed=GAP*(acc.length-1),sum=acc.reduce((a,x)=>a+x.w,0);
    let k=(Wmax-fixed)/sum;
    if(k>1)k=o.fill?Math.min(k,grow):1;
    let score=0;
    acc.forEach(x=>{if(x.min)return;const tw=(x.w*k-pad-(x.c-1)*gap)/x.c,th=x.th;
      const crop=tw/th>16/9?1-th/(tw*9/16):1-tw/(th*16/9);score+=x.c*x.r*tw*th*Math.pow(1-crop,2)});
    if(!best||score>best.score)best={score,k,acc:acc.slice()};
  };
  walk(0,[]);
  if(!best||o.dry)return best;          // dry: hanya skor (menu LIVE memilih tinggi baris atas)
  best.acc.forEach(x=>{x.p.style.width=Math.floor(x.w*best.k)+'px';if(!x.min){const ap=x.p._camApply||x.p._ltvApply;ap&&ap(x.c,x.r)}});
  return best;
};
})();
