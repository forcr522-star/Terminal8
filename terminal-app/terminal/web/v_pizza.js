// =====================================================================================================================
// PENTAGON PIZZA INDEX — tampilan bersama (data: /api/geo/pizza = PizzINT, gratis, tanpa key)
//   - T.pizzaIcon   : logo irisan pizza (SVG garis, warna diatur CSS .pz-ic)
//   - T.pizzaBody() : isi detail (level, rasio vs biasa, gerai melonjak, hipotesis lembur, jam ET, per gerai, riwayat 72 jam).
//                     Dipakai kartu feed GEO RISK dan panel tombol pizza -> isinya selalu sama.
//   - T.pizzaPill() : tombol berlogo pizza di bar atas, dipasang menu DASHBOARD dan dilepas otomatis saat pindah menu.
//                     Klik = panel penjelasan singkat + detail. Disegarkan tiap 10 menit (TTL sumber 10 menit).
// Konteks OSINT / HIPOTESIS saja: tidak dipakai keputusan SIGNAL atau bot (belum ada bukti uji replay).
// =====================================================================================================================
(function(){
const h=T.h;
const PZC={'TIDAK ADA DATA':'#6b7685',NORMAL:'#2fe0a5',RAMAI:'#f5b544',LONJAKAN:'#f97316',EKSTREM:'#ff5c78'};
const HYC={KUAT:'#ff5c78',SEDANG:'#f5b544'};                                  // hipotesis lain (LEMAH / TIDAK ADA) = abu
// DOUGHCON = level resmi PizzINT (5 = normal ... 1 = maksimum); dipakai bila angka keramaian LIVE belum ada di sumber
const DCC={5:'#2fe0a5',4:'#7cc4ff',3:'#f5b544',2:'#f97316',1:'#ff5c78'};
T.PZC=PZC;
T.pizzaIcon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
  +'<path class="crust" d="M3 6.5Q12 1.6 21 6.5L12 21.5z"/><path d="M4.7 9.3Q12 5.4 19.3 9.3"/>'
  +'<circle class="pep" cx="10" cy="11.8" r="1.35"/><circle class="pep" cx="14.4" cy="12.4" r="1.15"/><circle class="pep" cx="12" cy="16.4" r="1.1"/></svg>';
const lvC=pz=>PZC[(pz&&pz.level)||'TIDAK ADA DATA']||PZC['TIDAK ADA DATA'];
const dcOn=pz=>!!(pz&&pz.ok&&pz.index==null&&pz.doughcon!=null);           // tanpa indeks live -> tampilkan DOUGHCON sumber
const dcC=pz=>DCC[pz.doughcon]||PZC['TIDAK ADA DATA'];
// label + warna ringkas untuk penanda globe GEO RISK: indeks live bila ada, selain itu DOUGHCON sumber
T.pizzaTag=pz=>dcOn(pz)?{text:'DOUGHCON '+pz.doughcon,color:dcC(pz)}:{text:(pz&&pz.level)||'TIDAK ADA DATA',color:lvC(pz)};
const hyC=pz=>HYC[pz&&pz.hypothesis]||'#c8ccd6';
// gerai yang tidak dihitung: alasannya (server: state) — 'nolive' = buka & segar tetapi sumber belum punya angka keramaian live
const VST={closed:'sedang tutup',stale:'data lebih lama dari 3 jam',nolive:'belum ada angka keramaian live dari sumber'};
const DCW=' Level di atas = DOUGHCON resmi PizzINT; tiap gerai menampilkan keramaian NORMAL jam ini (Google popular times).';
// indeks belum bisa dihitung (< 2 gerai sah): kalimat penjelasan menurut alasan dari server (why)
T.pizzaWhy=pz=>{const n=(pz&&pz.n)||0,v=(pz&&pz.n_valid)||0;
  const dc=dcOn(pz)?DCW:'';
  return ({nolive:'Sumber belum mengirim angka keramaian LIVE ('+v+' dari '+n+' gerai), jadi indeks lonjakan belum bisa dihitung — otomatis begitu angkanya tersedia (dicek tiap 10 menit).',
    closed:'Semua gerai sedang tutup — indeks lonjakan dihitung lagi saat gerai buka.',
    stale:'Data gerai lebih lama dari 3 jam — menunggu pembaruan dari sumber.',
    few:'Baru '+v+' gerai dengan angka keramaian live (perlu minimal 2) — indeks lonjakan belum bisa dihitung.'}[pz&&pz.why]
    ||'Belum cukup gerai buka dengan data segar (minimal 2) — indeks lonjakan belum bisa dihitung.')+dc};

T.pizzaBody=(pz,o={})=>{
  const dc=dcOn(pz),c=dc?dcC(pz):lvC(pz),sp=(pz.spark||[]).filter(x=>x!=null);
  return [
    dc?h('div',{class:'pz-top'},h('b',{class:'pz-lv',style:{color:c,borderColor:c},title:'Level resmi PizzINT: 5 = normal … 1 = maksimum'
        +(pz.src&&pz.src.reason?' · sumber: '+pz.src.reason:'')},'DOUGHCON '+pz.doughcon),
      h('div',{class:'pz-k'},h('b',null,(pz.open_now||0)+'/'+(pz.n||0)),h('span',null,'gerai buka')),
      h('div',{class:'pz-k',title:'Median keramaian NORMAL jam ini ('+(pz.usual_scope==='buka'?'gerai yang buka':'semua gerai')+'), Google popular times 0–100%'},
        h('b',null,pz.usual_now!=null?pz.usual_now+'%':'—'),h('span',null,'keramaian normal jam ini')),
      h('div',{class:'pz-k'},h('b',{style:{color:hyC(pz)}},pz.hypothesis||'—'),h('span',null,'hipotesis lembur')))
    :h('div',{class:'pz-top'},h('b',{class:'pz-lv',style:{color:c,borderColor:c}},pz.level),
      h('div',{class:'pz-k'},h('b',null,pz.index!=null?T.fmt(pz.index,2)+'×':'—'),h('span',null,'keramaian vs biasa')),
      h('div',{class:'pz-k'},h('b',null,(pz.n_spike||0)+'/'+(pz.n_valid||0)),h('span',null,'gerai melonjak')),
      h('div',{class:'pz-k'},h('b',{style:{color:hyC(pz)}},pz.hypothesis||'—'),h('span',null,'hipotesis lembur'))),
    h('div',{class:'pz-sub'},(pz.et||'')+(pz.overtime?' · jam lembur (malam / akhir pekan)':' · jam kerja')
      +(pz.z!=null?' · z '+T.sgn(pz.z,1)+' vs jam yang sama minggu-minggu lalu':' · pembanding riwayat: '+(pz.base_n||0)+'/3 minggu')),
    pz.index==null?h('div',{class:'pz-why'},T.pizzaWhy(pz)):null,
    (pz.venues||[]).slice(0,o.venues||4).map(v=>{const r=v.ratio||0,live=v.ratio!=null,u=v.usual;
      // tanpa angka live: batang abu = keramaian NORMAL jam ini (0-100%), teks 'normal 57%' / 'tutup'
      return h('div',{class:'pz-v'+(v.counted?'':v.state==='nolive'?' nl':' off'),
          title:((v.address?v.address+' · ':'')+(v.counted?'dihitung':'tidak dihitung: '+(VST[v.state]||'tutup / data lama'))
            +(u!=null?' · keramaian normal jam ini: '+u+'% (Google popular times)':''))},
        h('span',null,v.name),h('span',{class:'pz-bar'},h('i',{style:live?{width:Math.min(100,r/3*100)+'%',background:r>=1.5?'#f97316':r>=1.2?'#f5b544':'#2fe0a5'}
          :{width:Math.min(100,u||0)+'%',background:'#5b6575'}})),
        h('b',null,live?T.fmt(v.ratio,2)+'×':v.closed?'tutup':u!=null?'normal '+u+'%':'—'))}),
    sp.length>=2?h('div',{class:'pz-sp',title:'Indeks 72 jam terakhir (riwayat milik terminal)',html:T.spark(sp,240,22,c)}):null,
    h('div',{class:'pz-note'},'PizzINT (pizzint.watch) · keramaian gerai, bukan jumlah pesanan · konteks OSINT, tidak dipakai sinyal')];
};

// ---------------------------------------------------------------- tombol di bar atas + panel
T.pizzaPill=()=>{
  const top=document.getElementById('top');
  if(!top||document.getElementById('tb-pizza'))return;
  let pz=null,pop=null;
  const btn=h('button',{id:'tb-pizza',class:'pzp',type:'button','aria-haspopup':'dialog','aria-expanded':'false',
    onclick:e=>{e.stopPropagation();pop?close():open()}});
  const draw=()=>{
    const ok=!!(pz&&pz.ok&&pz.index!=null),dc=dcOn(pz),c=ok?lvC(pz):dc?dcC(pz):PZC['TIDAK ADA DATA'],hyp=ok&&!!HYC[pz.hypothesis];
    btn.className='pzp'+(ok||dc?'':' nodata')+(hyp?' hyp':'')+(pop?' on':'');
    btn.style.setProperty('--pzc',c);btn.style.setProperty('--hyc',hyp?HYC[pz.hypothesis]:c);
    btn.title=!pz?'Pentagon Pizza Index · memuat…':!pz.ok?'Pentagon Pizza Index · data keramaian gerai sedang tidak tersedia (dicoba lagi otomatis)':
      dc?'Pentagon Pizza Index · DOUGHCON '+pz.doughcon+' (level resmi PizzINT, 5 = normal) · '+(pz.open_now||0)+'/'+(pz.n||0)+' gerai buka'
        +(pz.usual_now!=null?' · keramaian normal jam ini '+pz.usual_now+'%':'')+'\n'+T.pizzaWhy(pz)+'\nKlik untuk penjelasan & detail.':
      !ok?'Pentagon Pizza Index · '+T.pizzaWhy(pz):
      'Pentagon Pizza Index: '+pz.level+' · '+T.fmt(pz.index,2)+'× keramaian biasa · '+(pz.n_spike||0)+'/'+(pz.n_valid||0)+' gerai melonjak\n'
      +'Hipotesis lembur: '+(pz.hypothesis||'—')+' · '+(pz.et||'')+(pz.overtime?' (jam lembur)':' (jam kerja)')+'\nKlik untuk penjelasan & detail.';
    // replaceChildren() bawaan browser menulis null sebagai teks "null" -> anak kosong dibuang lebih dulu
    btn.replaceChildren(...[h('span',{class:'pz-ic',html:T.pizzaIcon}),h('i',{class:'pzp-dot'}),
      h('span',{class:'pzp-l'},'PIZZA',h('span',{class:'pzp-l2'},' INDEX')),
      ok?h('b',{class:'pzp-v'},T.fmt(pz.index,2)+'×'):null,
      h('span',{class:'pzp-b',style:{color:c}},ok?pz.level:dc?'DOUGHCON '+pz.doughcon:pz?'—':'…'),
      hyp?h('span',{class:'pzp-h'},'LEMBUR '+pz.hypothesis):null].filter(Boolean));
  };
  const scale=()=>dcOn(pz)?h('div',{class:'pzp-scale'},[5,4,3,2,1].map(k=>h('span',{class:pz.doughcon===k?'on':null,
      style:{color:DCC[k],borderColor:DCC[k]+(pz.doughcon===k?'':'55')}},'DOUGHCON '+k+(k===5?' normal':k===1?' maksimum':'')))):h('div',{class:'pzp-scale'},
    [['NORMAL','< 1,2×'],['RAMAI','≥ 1,2×'],['LONJAKAN','≥ 1,5× & ≥ 2 gerai'],['EKSTREM','≥ 2,0× & ≥ 2 gerai']].map(([k,t])=>
      h('span',{class:pz&&pz.level===k?'on':null,style:{color:PZC[k],borderColor:PZC[k]+(pz&&pz.level===k?'':'55')}},k+' '+t)));
  const kids=()=>[
    h('div',{class:'pzp-hd'},h('span',{class:'pz-ic',html:T.pizzaIcon}),
      h('div',null,h('b',null,'PENTAGON PIZZA INDEX'),h('small',null,'Apakah Pentagon sedang lembur?')),
      h('button',{class:'pzp-x',type:'button',title:'Tutup (Esc)','aria-label':'Tutup',onclick:()=>close()},'×')),
    h('p',{class:'pzp-what'},'Mengukur keramaian gerai pizza di sekitar Pentagon (Arlington, Virginia) dibanding biasanya pada jam yang sama. '
      +'Gerai yang ramai di luar jam kerja — malam hari atau akhir pekan — sering dikaitkan dengan staf yang lembur saat ada krisis atau operasi militer.'),
    !pz?h('div',{class:'msg loading'},'Memuat…'):!pz.ok?h('div',{class:'pzp-na'},'Data keramaian gerai sedang tidak tersedia; dicoba lagi otomatis.'):
      h('div',{class:'pzp-body'},T.pizzaBody(pz,{venues:6})),
    scale(),
    h('div',{class:'pzp-hyp'},'Hipotesis lembur: KUAT = melonjak di jam lembur Washington (19:00–06:00 ET atau akhir pekan) · '
      +'SEDANG = melonjak di jam kerja, atau ramai di jam lembur · LEMAH = ramai di jam kerja. Hipotesis, bukan bukti.'),
    h('div',{class:'pzp-ft'},h('button',{class:'pzp-go',type:'button',onclick:()=>{close();location.hash='#geo'}},'LIHAT DI GLOBE GEO RISK ›'))];
  const place=()=>{
    if(!pop)return;
    const r=btn.getBoundingClientRect(),W=Math.min(420,innerWidth-16);
    pop.style.width=W+'px';pop.style.top=Math.round(r.bottom+8)+'px';
    pop.style.left=Math.round(Math.max(8,Math.min(r.right-W,innerWidth-W-8)))+'px';
    pop.style.maxHeight=Math.max(180,innerHeight-r.bottom-18)+'px';
  };
  const fill=()=>{if(pop){pop.replaceChildren(...kids());place()}};
  function open(){pop=h('div',{class:'pzp-pop',role:'dialog','aria-label':'Pentagon Pizza Index'});document.body.append(pop);fill();
    btn.setAttribute('aria-expanded','true');draw()}
  function close(){if(pop){pop.remove();pop=null}btn.setAttribute('aria-expanded','false');draw()}
  const onDoc=e=>{if(pop&&!pop.contains(e.target)&&!btn.contains(e.target))close()};
  const onKey=e=>{if(e.key==='Escape'&&pop){close();btn.focus({preventScroll:true})}};
  document.addEventListener('pointerdown',onDoc,true);document.addEventListener('keydown',onKey);addEventListener('resize',place);
  const ck=document.getElementById('clocks');
  ck?top.insertBefore(btn,ck):top.append(btn);
  T.timers.push(()=>{close();btn.remove();document.removeEventListener('pointerdown',onDoc,true);document.removeEventListener('keydown',onKey);
    removeEventListener('resize',place)});
  const load=f=>T.api('geo/pizza',null,{bg:true,force:!!f}).then(d=>{pz=d;draw();fill()})
    .catch(()=>{if(!pz){pz={ok:false};draw();fill()}});          // gagal pertama kali -> '—' (bukan 'memuat' selamanya)
  draw();load();T.every(600e3,()=>load(true));
};
})();
