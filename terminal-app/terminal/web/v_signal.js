(function(){
const h=T.h;
// ⚡ = pair dipengaruhi kejadian mendadak (berita cepat); merah = entry baru sedang ditahan menunggu reaksi pasar
T.shockTag=o=>o&&o.shock?h('span',{class:'sg-zap'+(o.shock.guard?' on':''),title:`${o.shock.n} kejadian mendadak · skor ${T.sgn(o.shock.score,2)}${o.shock.guard?' · penahan entry aktif':''}\n${o.shock.top}`},'⚡'):null;
const closeModals=()=>document.querySelectorAll('.sg-modal').forEach(e=>e.remove());

// ---------------------------------------------------------------- data board tersimpan (menu SIGNAL terbuka instan)
// Board terakhir per pair disimpan di memori browser; prefetch saat kursor menyentuh menu SIGNAL juga mengisinya.
// Membuka menu / memilih pair langsung menggambar data ini, lalu diperbarui di latar (server juga melayani chart tersimpan).
T.TTL['signal/board']=10e3;T.TTL['signal/control']=10e3;
T.PREFETCH.signal=[['signal/board']].concat(window.__ROLE==='admin'?[['signal/control']]:[]);
T.sigBoards=T.sigBoards||{};
const qs=o=>new URLSearchParams(o).toString();
T.sigBoard=sym=>T.api('signal/board',sym?{symbol:sym}:null,{force:true,bg:true}).then(d=>{T.sigBoards[sym||'']=d;if(d.symbol)T.sigBoards[d.symbol]=d;return d});
T.sigCtl=()=>T.api('signal/control',null,{force:true,bg:true});
T.sigCached=(sym,strategy)=>{
  let d=T.sigBoards[sym||'']||null;
  if(!d){const hit=T.cache.get(sym?'signal/board?'+qs({symbol:sym}):'signal/board');d=hit?hit.data:null}
  if(!d||d.error||(d.strategy||'multi')!==strategy)return null;
  const c=T.cache.get('signal/control');
  return {d,c:c?c.data:null};
};
// Order strategi lain (bukan yang aktif) tetap tampil di tab yang sama: lencana strategi + keterangan sementara (bar berjalan).
T.sgStratTag=(o,cur)=>o.strategy&&o.strategy!==cur?h('span',{class:'sg-tag STRAT',title:'Order lama (dari versi strategi sebelumnya) — tetap dipantau bot sampai selesai'},o.strategy_label||o.strategy):null;
T.sgProv=o=>o.prov?h('span',{class:'sg-prov',title:'Keadaan sementara pada bar yang masih berjalan. Jurnal, notifikasi & statistik final saat bar tutup (tanpa repaint).'},o.prov):null;

// Ubah kontrol bot (hanya admin; server menolak selain admin dengan 403).
async function postControl(body){
  const r=await fetch('/api/signal/control',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(r.status===401){location.reload();throw new Error('Sesi berakhir')}
  let j={};try{j=await r.json()}catch(e){}
  if(!r.ok||j.error)throw new Error(j.error||('HTTP '+r.status));
  return j.state;
}

// Menu SIGNAL (tampilan di v_signal_one.js). Board sama untuk admin & user; INSIDE/ANALISIS + kontrol pair/mode khusus admin.
T.Views.signal=function(root){
  closeModals();
  T.fit(true,'v-signal');
  const sub=(location.hash.split('/')[1]||'');
  const admin=T.role==='admin';
  if(sub==='inside'){
    if(admin)return T.SignalOne.inside(root);
    location.replace('#signal');return;
  }
  return T.SignalOne.board(root,admin);
};

// Popup PILIH PAIR & MODE TRADING (admin).
// ---------------------------------------------------------------- popup tengah: PILIH PAIR
async function openPicker(ctl,done){
  let cat;
  try{cat=await T.rawFetch('signal/catalog')}catch(e){alert('Daftar pair gagal dimuat: '+e.message);return}
  const sel=new Set(ctl.pairs);
  let cls='SEMUA',q='';
  const modal=h('div',{class:'sg-modal',onclick:e=>{if(e.target===modal)modal.remove()}});
  const count=h('span',{class:'mut'});
  const chips=h('div',{class:'chips'});
  const err=h('span',{class:'dn'});
  const all=()=>cat.order.flatMap(c=>cat.classes[c]);
  const inTab=()=>cls==='SEMUA'?all():cat.classes[cls];
  const tabsEl=h('div',{class:'tabs sm'});
  function drawChips(){
    const qq=q.trim().toLowerCase();
    const items=inTab().filter(a=>!qq||a.sym.toLowerCase().includes(qq)||a.name.toLowerCase().includes(qq));
    chips.replaceChildren(...items.map(a=>h('span',{class:'chip'+(sel.has(a.sym)?' on':''),title:a.name,'data-sym':a.sym,onclick:e=>{sel.has(a.sym)?sel.delete(a.sym):sel.add(a.sym);e.target.classList.toggle('on',sel.has(a.sym));upd()}},a.sym)));
    if(!items.length)chips.append(h('span',{class:'mut'},'Tidak ada hasil'));
    upd();
  }
  function upd(){count.textContent=sel.size+' pair dipilih dari '+cat.total}
  function drawTabs(){
    tabsEl.replaceChildren(...['SEMUA'].concat(cat.order).map(c=>h('button',{class:c===cls?'on':'',onclick:()=>{cls=c;drawTabs();drawChips()}},c+' ('+(c==='SEMUA'?cat.total:cat.classes[c].length)+')')));
  }
  const input=h('input',{class:'in',placeholder:'Cari pair…',style:{width:'170px'},oninput:e=>{q=e.target.value;drawChips()}});
  const save=h('button',{class:'sg-btn on',onclick:async()=>{
    try{err.textContent='';await postControl({pairs:[...sel]});modal.remove();await done()}catch(e){err.textContent=e.message}
  }},'SIMPAN');
  modal.append(h('div',{class:'box'},
    h('div',{class:'row',style:{marginBottom:'6px'}},h('b',null,'PILIH PAIR YANG DIANALISA BOT'),h('span',{style:{flex:1}}),count),
    h('div',{class:'row'},tabsEl,input),
    chips,
    h('div',{class:'ft'},
      h('button',{class:'btn',onclick:()=>{inTab().forEach(a=>sel.add(a.sym));drawChips()}},'Pilih semua tab ini'),
      h('button',{class:'btn',onclick:()=>{inTab().forEach(a=>sel.delete(a.sym));drawChips()}},'Hapus tab ini'),
      h('button',{class:'btn',onclick:()=>{sel.clear();drawChips()}},'Kosongkan'),
      h('button',{class:'btn',onclick:()=>{sel.clear();cat.default.forEach(s=>sel.add(s));drawChips()}},'Default'),
      h('span',{style:{flex:1}}),err,h('button',{class:'btn',onclick:()=>modal.remove()},'Batal'),save)));
  document.body.append(modal);
  drawTabs();drawChips();
}
// ---------------------------------------------------------------- popup tengah: MODE TRADING
function openMode(ctl,done){
  const modal=h('div',{class:'sg-modal',onclick:e=>{if(e.target===modal)modal.remove()}});
  const err=h('div',{class:'dn',style:{minHeight:'14px'}});
  modal.append(h('div',{class:'box',style:{width:'min(520px,100%)'}},
    h('div',{class:'row',style:{marginBottom:'8px'}},h('b',null,'MODE TRADING'),h('span',{style:{flex:1}}),h('button',{class:'btn',onclick:()=>modal.remove()},'Tutup')),
    ...ctl.modes.map(m=>h('button',{class:'sg-mode'+(m.id===ctl.mode?' sel':''),'data-mode':m.id,onclick:async()=>{
      try{err.textContent='';await postControl({mode:m.id});modal.remove();await done()}catch(e){err.textContent=e.message}
    }},h('b',null,m.label+(m.id===ctl.mode?'  ✓':'')),h('span',null,'Chart & analisa '+m.tf+' · bias '+m.htf),h('span',null,m.info))),
    err));
  document.body.append(modal);
}

T.signalPicker=openPicker;T.signalMode=openMode;
})();
