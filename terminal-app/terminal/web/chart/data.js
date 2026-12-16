// =====================================================================================================================
// MENU CHART · DATA — cadangan gambar (unduh / impor) & template gambar
//   CADANGAN : gambar semua pair + template gambar + workspace -> satu file .json (format "terminal-chart" versi 1).
//              Bisa dimuat lagi di terminal ini, di akun / komputer lain, atau sesudah database chart terhapus.
//              Unduh : perubahan yang belum terkirim disimpan dulu, lalu file diambil dari database server.
//              Impor : file diunggah -> server memeriksa & menghitung hasilnya (pratinjau, BELUM menulis apa pun) ->
//                      GABUNGKAN (aman: tidak ada yang dihapus, versi terbaru menang) atau
//                      GANTI     (cakupan file dibuat sama persis dengan file; ada opsi unduh cadangan dulu).
//   TEMPLATE : setelan gambar tersimpan per alat dengan nama, seperti "template" di TradingView — mis. Fibonacci
//              "Setelan 1" & "Setelan 2". Simpan dari gambar, pakai ke gambar lain (bisa di-undo), jadikan bawaan gambar
//              baru (★), ganti nama, hapus, unduh & impor. Tersimpan di database server (ikut cadangan, semua perangkat).
//   PEMILIK  : semua di atas milik pemilik yang sedang membuka chart, tanpa login: admin, atau ALAMAT IP user.
//              Admin: daftar data chart per alamat IP (+ profil nama/PIN versi lama) -> unduh cadangannya / hapus.
// =====================================================================================================================
(function(){
'use strict';
const h=T.h,CS=T.CS,CT=T.CT,CA=T.CA,M=CA.menu;
const CD=T.CD={};
const MB=1048576,FMT='terminal-chart',FMT_V=1,PARTS=['drawings','templates','workspace'];
const LSA='tm.chart.autoimp.v1';                                              // impor otomatis yang sudah diberitahukan
const PART_L={drawings:'Gambar',templates:'Template gambar',workspace:'Workspace'};
const I=p=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>';
const RESET=I('<path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3"/><path d="M4.5 4.5v4h4"/>');
const USERS=I('<circle cx="9" cy="8" r="3.2"/><path d="M3 19.5c.7-3.3 3.2-5.2 6-5.2s5.3 1.9 6 5.2"/><path d="M15.5 4.8a3.2 3.2 0 0 1 0 6.3M17.4 14.6c1.8.6 3.1 2.3 3.6 4.9"/>');
const nf=n=>Number(n||0).toLocaleString('id-ID');
const p2=n=>(n<10?'0':'')+n;
const stamp=(d=new Date())=>d.getFullYear()+p2(d.getMonth()+1)+p2(d.getDate())+'-'+p2(d.getHours())+p2(d.getMinutes());
const when=ms=>ms?new Date(ms).toLocaleString('id-ID',{day:'2-digit',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'}):'—';
const size=b=>b>=MB?(b/MB).toFixed(1)+' MB':b>=1024?Math.round(b/1024)+' KB':b+' B';
const slug=s=>String(s||'').replace(/^[A-Z]+:/,'').replace(/[^A-Za-z0-9._-]+/g,'-').replace(/^-+|-+$/g,'').slice(0,48)||'chart';
const labelOf=tool=>CT.labelOf(tool);
const tfOf=o=>o.tf||(o.layer&&o.layer.c&&o.layer.c.tf)||'';
const ic=svg=>h('span',{class:'ic',html:svg});
const kv=(k,v)=>h('div',{class:'cd-kv'},h('span',null,k),h('b',null,v));
const dbLine=d=>nf(d.pairs)+' pair · '+nf(d.drawings)+' gambar · '+nf(d.templates)+' template'+(d.workspace?' · workspace':'');

// ------------------------------------------------------------------ dialog bertumpuk: Esc hanya menutup yang paling atas
const STACK=[];
const gone=(m,fn)=>{const mo=new MutationObserver(()=>{if(!m.wrap.isConnected){mo.disconnect();fn()}});mo.observe(document.body,{childList:true})};
function dlg(title,body,cls,onClose){
  const m=T.modal(title,body,'cd-m '+(cls||''));
  const it={m};STACK.push(it);
  m.wrap.addEventListener('keydown',e=>{if(e.key!=='Escape')e.stopPropagation()});        // mengetik tidak memicu shortcut chart/terminal
  m.wrap.addEventListener('dragover',e=>e.preventDefault());                              // file yang jatuh di luar kotak unggah
  m.wrap.addEventListener('drop',e=>e.preventDefault());                                  //   tidak dibuka browser
  gone(m,()=>{const i=STACK.indexOf(it);if(i>=0)STACK.splice(i,1);if(onClose)onClose()});
  return m;
}
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape')return;
  const mods=document.querySelectorAll('.tm-modal');if(!mods.length)return;
  if(M.isOpen()){e.stopPropagation();M.close();return}                       // menu di atas dialog: tutup menunya saja
  const top=STACK[STACK.length-1];
  if(top&&mods[mods.length-1]===top.m.wrap){e.stopPropagation();top.m.close()}
},true);
const clean=s=>String(s||'').replace(/\s+/g,' ').trim().slice(0,64);
// isi nama (pemeriksaan langsung saat mengetik: nama ganda -> peringatan "ditimpa" atau ditolak)
function ask({title,label,value,okText,hint,check}){
  return new Promise(res=>{
    let done=false;
    const inp=h('input',{class:'in cd-in',maxlength:'64',spellcheck:'false',autocomplete:'off'});inp.value=value||'';
    const msg=h('div',{class:'cd-note'});
    const okB=h('button',{class:'btn on',onclick:()=>fin()},okText||'Simpan');
    const upd=()=>{const v=clean(inp.value),r=v&&check?check(v):null;msg.textContent=r?r.msg:'';msg.className='cd-note'+(r?(r.block?' err':' warn'):'');
      okB.textContent=(r&&r.ok)||okText||'Simpan';okB.disabled=!v||!!(r&&r.block)};
    const fin=()=>{const v=clean(inp.value);if(!v||okB.disabled)return;done=true;m.close();res(v)};
    inp.addEventListener('input',upd);
    inp.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();fin()}});
    const body=h('div',{class:'ct-dlg cd-ask'},hint?h('p',{class:'mut'},hint):null,h('label',{class:'cd-lab'},h('span',null,label||'Nama'),inp),msg,
      h('div',{class:'ct-dact'},h('span',{style:{flex:1}}),h('button',{class:'btn',onclick:()=>m.close()},'Batal'),okB));
    const m=dlg(title,body,'cd-askm',()=>{if(!done)res(null)});
    upd();inp.focus();inp.select();                                         // langsung siap diketik / Enter
  });
}
function confirmDlg({title,body,okText,danger,extra}){
  return new Promise(res=>{
    let val=false;
    const okB=h('button',{class:'btn on'+(danger?' cd-dng':''),onclick:()=>{val=true;m.close()}},okText||'OK');
    const m=dlg(title,h('div',{class:'ct-dlg cd-cfm'},body,extra||null,
      h('div',{class:'ct-dact'},h('span',{style:{flex:1}}),h('button',{class:'btn',onclick:()=>m.close()},'Batal'),okB)),'cd-cfmm',()=>res(val));
    setTimeout(()=>okB.focus(),30);
  });
}
function saveBlob(blob,name){
  const u=URL.createObjectURL(blob),a=h('a',{href:u,download:name,style:{display:'none'}});
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),60000);
}

// ------------------------------------------------------------------ pratinjau gaya (warna dicek: template bisa dari file impor)
const COL_RE=/^(#[0-9a-f]{3,8}|rgba?\(\s*[\d.]+%?\s*,\s*[\d.]+%?\s*,\s*[\d.]+%?\s*(,\s*[\d.]+\s*)?\))$/i;
const col=v=>typeof v==='string'&&COL_RE.test(v.trim())?v.trim():null;
const DASH=['','4 3','1.2 2.6','6 2.5 1.2 2.5'];
function swatch(tool,s){
  const tl=CT.TOOLS[tool]||{},S=Object.assign({},tl.def,s),c=col(S.c)||col(S.tc)||'#8d919c';
  const w=Math.max(1,Math.min(4,+S.w||1)),da=DASH[(+S.d)|0]||'';
  const ln=(y,cc,ww,dd)=>'<path d="M2 '+y+'H22" stroke="'+cc+'" stroke-width="'+ww+'"'+(dd?' stroke-dasharray="'+dd+'"':'')+'/>';
  const lv=Array.isArray(S.lv)?S.lv.filter(x=>x&&x.on!==false).slice(0,5):[];
  let g='';
  if(lv.length>1)lv.forEach((x,i)=>{g+=ln((4+i*16/(lv.length-1)).toFixed(1),col(x.c)||c,1.6,'')});
  else{
    const f=col(S.f),fo=S.fo!=null&&isFinite(+S.fo)?+S.fo:.3;
    if(f)g+='<rect x="3" y="6" width="18" height="12" rx="2" fill="'+f+'" fill-opacity="'+Math.max(.15,Math.min(1,fo)).toFixed(2)+'"/>';
    g+=ln(12,c,w,da);
  }
  return '<svg viewBox="0 0 24 24" fill="none" stroke-linecap="round">'+g+'</svg>';
}

// ------------------------------------------------------------------ template: simpan / pakai / bawaan
const fullStyle=D=>Object.assign({},CS.clone((CT.TOOLS[D.tool]||{}).def||{}),CS.clone(D.s||{}));
const tfhOf=D=>D.tfh&&D.tfh.length?D.tfh.slice():undefined;
// timeframe chart yang sedang dipakai tidak ikut disembunyikan (gambar tidak "hilang" begitu template dipakai)
const hideFor=(tfh,tf)=>{if(!Array.isArray(tfh)||!tfh.length)return null;const x=tfh.filter(v=>v!==tf);return x.length?x:null};
const isDef=t=>{const d=CS.tpl.defaultFor(t.tool);return !!d&&d.id===t.id};
// ★ dilepas: setelan terakhir alat itu ikut dilepas bila memang berasal dari template tersebut (gambar baru kembali ke gaya pabrik)
const unsetDefault=tool=>{for(const x of CS.tpl.list(tool))if(x.def){const c=Object.assign({},x);delete c.def;CS.tpl.put(c);if(CT.last)CT.last.dropIf(tool,x.s)}};
// ★ dipasang: template itu langsung menjadi setelan terakhir alat (gambar baru memakainya, seperti "bawaan" TradingView)
const starDefault=t=>{CS.tpl.setDefault(t.id,true);if(CT.last)CT.last.put(t.tool,t.s||{},t.tfh)};
// pakai template t (null = gaya pabrik) pada gambar D. Dari dialog pengaturan: pratinjau (OK menyimpan). Selain itu: 1 langkah undo.
function use(D,o,t){
  const st=t?CS.clone(t.s||{}):{},hide=t?hideFor(t.tfh,tfOf(o)):(tfhOf(D)||null);
  if(o.apply){o.apply(st,hide||undefined);T.toast(t?'Template "'+t.name+'"':'Gaya pabrik','Pratinjau pada gambar — tekan OK untuk menyimpan.','info',2200);return true}
  const L=o.layer;
  if(!L||!L.store||L.store.get(D.id)!==D){T.toast('Gambar tidak ditemukan','Pilih gambarnya lagi, lalu pakai template.','warn',2500);return false}
  const before=CS.clone(CS.pack(D));D.s=st;if(hide)D.tfh=hide;else delete D.tfh;L.store.commit(D,before);
  T.toast(t?'Template dipakai':'Gaya pabrik dipakai',(t?'"'+t.name+'" → ':'')+labelOf(D.tool)+' · Ctrl+Z untuk membatalkan','ok',2200);
  return true;
}
async function saveAs(D){
  const tool=D.tool,name=labelOf(tool);
  const nm=await ask({title:'SIMPAN TEMPLATE · '+name.toUpperCase(),label:'Nama template',value:CS.tpl.nextName(tool,'Setelan'),okText:'Simpan',
    hint:'Setelan gambar ini (warna, tebal & gaya garis, level, gaya teks, visibilitas timeframe) disimpan dengan nama. Pakai lagi lewat tombol Template pada gambar '+name+' mana pun.',
    check:v=>{const ex=CS.tpl.byName(tool,v);return ex?{msg:'Nama sudah dipakai: template "'+ex.name+'" akan ditimpa dengan setelan ini.',ok:'Timpa'}:null}});
  if(!nm)return null;
  const ex=CS.tpl.byName(tool,nm);
  const t=CS.tpl.put({id:ex?ex.id:CS.tplId(),tool,name:nm,s:fullStyle(D),tfh:tfhOf(D),def:ex&&ex.def?true:undefined,c:ex?ex.c:Date.now()});
  T.toast(ex?'Template diperbarui':'Template disimpan','"'+t.name+'" · '+name+' — tersimpan di database (ikut cadangan).','ok',2800);
  return t;
}
function makeDefault(D){
  const tool=D.tool,ex=CS.tpl.byName(tool,'Bawaan');
  const t=CS.tpl.put({id:ex?ex.id:CS.tplId(),tool,name:'Bawaan',s:fullStyle(D),tfh:tfhOf(D),c:ex?ex.c:Date.now()});
  starDefault(t);
  T.toast('Bawaan disimpan',labelOf(tool)+' baru akan memakai setelan ini (template "Bawaan" ★).','ok',3000);
}
CD.saveAs=saveAs;CD.use=use;CD.swatch=swatch;

// menu Template sebuah gambar: dari dialog pengaturan (o.apply), toolbar melayang & klik kanan (o.layer)
CT.tplMenu=(anchor,D,o={})=>{
  if(anchor&&M.toggle(anchor))return;
  const tool=D.tool,tl=CT.TOOLS[tool];if(!tl)return;
  const list=CS.tpl.list(tool),df=CS.tpl.defaultFor(tool),all=CS.tpl.count();
  const items=[{head:'Template · '+(tl.label||tool)},
    {label:'Simpan setelan sebagai template…',icon:CT.ICON.tpl,act:()=>saveAs(D)},
    {label:'Jadikan bawaan gambar baru',icon:CT.ICON.star,act:()=>makeDefault(D)},
    {label:'Kembalikan gaya pabrik',icon:RESET,act:()=>use(D,o,null)},
    {sep:1},{head:'Tersimpan'+(list.length?' · '+list.length:'')}];
  if(!list.length)items.push({label:'Belum ada template '+(tl.label||tool),dis:1});
  for(const t of list)items.push({label:t.name,icon:swatch(tool,t.s),hint:df&&df.id===t.id?'★ bawaan':'',act:()=>use(D,o,t)});
  items.push({sep:1},{label:'Kelola template…',icon:CT.ICON.gear,hint:all?String(all):'',act:()=>CD.manager({tool,D,o})});
  const box=M.list(items);box.classList.add('cd-menu');
  if(o.inDialog){
    box.classList.add('cd-hi');                                              // di atas dialog pengaturan gambar
    const w=anchor&&anchor.closest('.tm-modal');if(w)gone({wrap:w},()=>{if(box.isConnected)M.close()});
  }
  M.show(box,anchor||null,null,o.xy||(anchor?null:[innerWidth/2-130,innerHeight/4]));
};

// ------------------------------------------------------------------ file template (unduh di browser, format sama dengan cadangan)
function tplFile(list,scope){
  const now=new Date();
  return {format:FMT,version:FMT_V,kind:'templates',app:'Terminal · menu CHART',exported_at:now.toISOString().replace(/\.\d+Z$/,'Z'),
    exported_ms:now.getTime(),tpl_scope:scope,counts:{pairs:0,drawings:0,templates:list.length,workspace:false},templates:list.map(t=>CS.tpack(t))};
}
function dlTemplates(list,scope,what){
  saveBlob(new Blob([JSON.stringify(tplFile(list,scope),null,1)],{type:'application/json'}),'chart-template-'+slug(what)+'-'+stamp()+'.json');
  T.toast('Template diunduh',nf(list.length)+' template · muat lagi lewat Data → Impor.','ok',2600);
}
CD.tplFile=tplFile;

// ------------------------------------------------------------------ kelola template
CD.manager=(x={})=>{
  if(document.querySelector('.tm-modal.cd-tpm'))return;
  const D=x.D||null,o=x.o||{};
  let tool=x.tool||'',q='',armed=null;                         // armed: template yang menunggu klik kedua untuk dihapus
  const sel=h('select',{class:'cd-tsel',title:'Saring per alat gambar'});
  const inp=h('input',{class:'in cd-q',placeholder:'Cari nama template / alat…',spellcheck:'false',autocomplete:'off'});
  const list=h('div',{class:'cd-tl'}),cnt=h('span',{class:'cd-cnt mut'});
  const shown=()=>CS.tpl.list(tool||null).filter(t=>!q||t.name.toLowerCase().includes(q)||labelOf(t.tool).toLowerCase().includes(q));
  const bDl=h('button',{class:'btn',title:'Unduh template yang tampil di daftar (.json)',onclick:()=>{
    const L=shown();if(!L.length){T.toast('Tidak ada template','Belum ada template untuk diunduh.','info',2000);return}
    dlTemplates(L,!tool&&!q?'all':[...new Set(L.map(t=>t.tool))].sort(),tool?labelOf(tool):q?'pilihan':'semua')}},ic(CT.ICON.download),'Unduh');
  const bImp=h('button',{class:'btn',title:'Impor template dari file (.json): unduhan template atau file cadangan',
    onclick:()=>CD.importDlg(CA.cur,{parts:['templates']})},ic(CT.ICON.upload),'Impor…');
  const bNew=D?h('button',{class:'btn on',title:'Simpan setelan gambar yang dipilih sebagai template baru',onclick:()=>saveAs(D)},'+ Simpan setelan gambar ini'):null;
  const fillSel=()=>{
    const by={};for(const t of CS.tpl.list())by[t.tool]=(by[t.tool]||0)+1;
    const tools=Object.keys(by);if(tool&&!by[tool])tools.push(tool);
    sel.replaceChildren(h('option',{value:''},'Semua alat ('+nf(CS.tpl.count())+')'));
    tools.sort((a,b)=>labelOf(a).localeCompare(labelOf(b))).forEach(k=>sel.append(h('option',{value:k},labelOf(k)+' ('+nf(by[k]||0)+')')));
    sel.value=tool;
  };
  const rename=async t=>{
    const nm=await ask({title:'GANTI NAMA TEMPLATE',label:'Nama baru',value:t.name,okText:'Simpan',
      check:v=>{const ex=CS.tpl.byName(t.tool,v);return ex&&ex.id!==t.id?{msg:'Nama itu sudah dipakai template '+labelOf(t.tool)+' lain.',block:true}:null}});
    const cur=nm&&CS.tpl.get(t.id);
    if(cur&&nm!==cur.name)CS.tpl.put(Object.assign({},cur,{name:nm}));
  };
  const row=t=>{
    const d=isDef(t),can=!!D&&D.tool===t.tool;
    const meta=[t.tfh&&t.tfh.length?'tersembunyi di '+t.tfh.length+' TF':null,'diubah '+when(t.u),CS.tpl.dirty.has(t.id)?'belum terkirim':null].filter(Boolean).join(' · ');
    // hapus = klik dua kali (status bertahan walau daftar digambar ulang karena sinkron/simpan)
    const del=CA.btn(CT.ICON.trash,armed===t.id?'Klik sekali lagi untuk menghapus':'Hapus template',()=>{
      if(armed!==t.id){armed=t.id;setTimeout(()=>{if(armed===t.id){armed=null;if(m.wrap.isConnected)render()}},3000);render();return}
      armed=null;CS.tpl.del(t.id);T.toast('Template dihapus','"'+t.name+'" · '+labelOf(t.tool),'ok',2000);
    },'dng cd-del'+(armed===t.id?' arm':''));
    return h('div',{class:'cd-tr'+(d?' def':'')},
      h('span',{class:'cd-sw',html:swatch(t.tool,t.s)}),
      h('div',{class:'cd-tn'},h('b',null,t.name),h('small',null,meta)),
      CA.btn(d?CA.IC.starF:CA.IC.star,d?'Bawaan gambar '+labelOf(t.tool)+' baru — klik untuk melepas':'Jadikan bawaan gambar '+labelOf(t.tool)+' baru',
        ()=>{if(d)unsetDefault(t.tool);else starDefault(t)},'cd-star'+(d?' on':'')),
      can?h('button',{class:'btn cd-use',title:'Pakai template ini pada gambar yang dipilih',onclick:()=>{if(use(D,o,t))m.close()}},'Pakai'):null,
      CA.btn(CT.ICON.pen,'Ganti nama',()=>rename(t)),
      CA.btn(CT.ICON.download,'Unduh template ini (.json)',()=>dlTemplates([t],[t.tool],labelOf(t.tool)+'-'+t.name)),
      del);
  };
  const render=()=>{
    fillSel();
    const L=shown(),pend=CS.tpl.pending();
    cnt.textContent=nf(L.length)+' template'+(pend?' · '+pend+' belum terkirim':'');
    list.replaceChildren();
    if(!L.length){
      list.append(h('div',{class:'mut ca-empty'},CS.tpl.count()?'Tidak ada template yang cocok.':
        'Belum ada template. Pilih sebuah gambar → tombol Template (ikon pita) → "Simpan setelan sebagai template", atau Impor file template.'));
      return;
    }
    const per={};for(const t of L)per[t.tool]=(per[t.tool]||0)+1;
    let cur=null;
    for(const t of L){
      if(t.tool!==cur){cur=t.tool;list.append(h('div',{class:'cd-tg'},h('span',{class:'ic',html:CT.ICON[cur]||''}),h('b',null,labelOf(cur)),h('small',null,nf(per[cur]))))}
      list.append(row(t));
    }
  };
  inp.addEventListener('input',()=>{q=inp.value.trim().toLowerCase();render()});
  sel.onchange=()=>{tool=sel.value;render()};
  const body=h('div',{class:'ct-dlg cd-tpd'},
    h('p',{class:'mut cd-intro'},'Setelan gambar tersimpan per alat — seperti template di TradingView, mis. Fibonacci "Setelan 1" & "Setelan 2". ',
      '★ = bawaan untuk gambar baru alat itu. Tersimpan di database server dan ikut file cadangan.'),
    h('div',{class:'cd-bar'},sel,inp),list,
    h('div',{class:'ct-dact'},cnt,h('span',{style:{flex:1}}),bImp,bDl,bNew));
  const un=CS.tpl.on(()=>render());
  const m=dlg('TEMPLATE GAMBAR',body,'cd-tpm',un);
  render();
  if(!CS.tpl.loaded&&!CS.tpl.loading)CS.tpl.load().catch(e=>T.toast('Template gagal dimuat',e.message,'err',4000));
};

// ------------------------------------------------------------------ cadangan: unduh
// owner (khusus admin, dialog Data chart per IP): cadangan data alamat IP / profil lama tertentu
async function exportFile(parts,syms,tag,owner){
  const q=new URLSearchParams({parts:parts.join(',')});if(syms&&syms.length)q.set('syms',syms.join(','));if(owner)q.set('owner',owner);
  const tok=CS.tok;
  const r=await fetch('/api/chart/export?'+q,{credentials:'same-origin',cache:'no-store',headers:tok?{'X-Chart-Owner':tok}:{}});
  if(r.status===401){location.reload();throw new Error('Sesi berakhir')}
  if(!r.ok){let j=null;try{j=await r.json()}catch(e){}if(j&&j.owner_changed)CS.lost(tok);throw new Error((j&&j.error)||'HTTP '+r.status)}
  const blob=await r.blob();
  let counts={};try{counts=JSON.parse(r.headers.get('X-Chart-Counts')||'{}')||{}}catch(e){}
  const kind=parts.length===1&&parts[0]==='templates'?'template':'backup';
  saveBlob(blob,'chart-'+kind+(tag?'-'+slug(tag):'')+'-'+stamp()+'.json');
  return {counts,size:blob.size};
}
const countLine=(c,parts)=>[parts.includes('drawings')?nf(c.drawings)+' gambar · '+nf(c.pairs)+' pair':null,parts.includes('templates')?nf(c.templates)+' template':null,
  parts.includes('workspace')&&c.workspace?'workspace':null].filter(Boolean).join(' · ');
CD.exportDlg=app=>{
  app=app||CA.cur;if(!app||document.querySelector('.tm-modal.cd-exp'))return;
  const ap=app.activePane(),sym=ap&&ap.cfg.sym,screen=[...new Set(app.panes.map(p=>p.cfg.sym))],pend=CS.mgr.status().pending;
  const name=s=>CA.Cat.info(s).sym;
  let info=null,scope='all',busy=false;
  const parts={drawings:true,templates:true,workspace:true};
  const sumEl=h('div',{class:'cd-sum'},h('span',{class:'mut'},'Memuat isi database…'));
  const scopeBox=h('div',{class:'cd-opts'}),partBox=h('div',{class:'cd-opts'});
  const cbSave=h('input',{type:'checkbox'});cbSave.checked=true;
  const saveRow=pend?h('label',{class:'cd-chk warn'},cbSave,h('span',null,h('b',null,nf(pend)+' perubahan belum tersimpan. '),'Simpan dulu ke database sebelum mengunduh (disarankan).')):null;
  const goB=h('button',{class:'btn on cd-go',onclick:()=>go()},ic(CT.ICON.download),'Unduh .json');
  const opt=(type,nm,val,on,label,sub,dis,fn)=>{
    const r=h('input',{type,name:nm,value:val});r.checked=on;r.disabled=!!dis;r.onchange=()=>fn(r.checked);
    return h('label',{class:'cd-opt'+(dis?' dis':'')},r,h('span',null,h('b',null,label),sub?h('small',null,sub):null));
  };
  const upd=()=>{goB.disabled=busy||!PARTS.some(k=>parts[k]&&!(k==='workspace'&&info&&!info.workspace));goB.classList.toggle('busy',busy)};
  const draw=()=>{
    const per=info?info.per||{}:{},cnt=s=>per[s]||0,setScope=v=>()=>{scope=v;upd()};
    scopeBox.replaceChildren(...[
      opt('radio','cd-sc','all',scope==='all','Semua pair',info?nf(info.pairs)+' pair · '+nf(info.drawings)+' gambar':'',false,setScope('all')),
      screen.length>1?opt('radio','cd-sc','screen',scope==='screen','Pair di layar ('+screen.length+')',screen.map(name).join(', ')+' · '+nf(screen.reduce((a,s)=>a+cnt(s),0))+' gambar',false,setScope('screen')):null,
      sym?opt('radio','cd-sc','one',scope==='one','Pair aktif saja: '+name(sym),nf(cnt(sym))+' gambar',false,setScope('one')):null].filter(Boolean));
    const noWs=!!info&&!info.workspace;
    partBox.replaceChildren(
      opt('checkbox','','drawings',parts.drawings,'Gambar','semua timeframe, sesuai cakupan di atas',false,v=>{parts.drawings=v;upd()}),
      opt('checkbox','','templates',parts.templates,'Template gambar',info?nf(info.templates)+' template':'',false,v=>{parts.templates=v;upd()}),
      opt('checkbox','','workspace',parts.workspace&&!noWs,'Workspace',noWs?'belum tersimpan di server':'tata letak, pair & timeframe tiap chart, tema',noWs,v=>{parts.workspace=v;upd()}));
    upd();
  };
  const body=h('div',{class:'ct-dlg cd-dlg'},
    h('p',{class:'mut'},'Satu file .json berisi gambar, template gambar & workspace. Muat lagi lewat Data → Impor: di terminal ini, akun / komputer lain, atau sesudah database chart terhapus.'),
    sumEl,h('div',{class:'cd-sec'},'Cakupan gambar'),scopeBox,h('div',{class:'cd-sec'},'Isi file'),partBox,saveRow,
    h('div',{class:'ct-dact'},h('span',{style:{flex:1}}),h('button',{class:'btn',onclick:()=>m.close()},'Batal'),goB));
  const m=dlg('UNDUH CADANGAN CHART',body,'cd-exp');
  draw();
  CS.get('chart/datainfo').then(d=>{if(!m.wrap.isConnected)return;info=d;sumEl.replaceChildren(kv('Database sekarang',dbLine(d)));draw()})
    .catch(e=>sumEl.replaceChildren(h('span',{class:'cd-note err'},'Isi database tidak bisa dibaca: '+e.message)));
  async function go(){
    if(busy)return;
    busy=true;upd();
    try{
      if(saveRow&&cbSave.checked){
        const r=await app.flushAll();
        if(r.failed)throw new Error('perubahan belum bisa disimpan ('+(r.error||'server tidak merespons')+'). Hilangkan centang "Simpan dulu" untuk mengunduh isi database apa adanya.');
      }else await app.flushWs();
      const P=PARTS.filter(k=>parts[k]&&!(k==='workspace'&&info&&!info.workspace));
      const syms=parts.drawings&&scope!=='all'?(scope==='one'?[sym]:screen):null;
      const r=await exportFile(P,syms,scope==='one'?name(sym):scope==='screen'?'layar':'');
      m.close();
      T.toast('Cadangan diunduh',(countLine(r.counts,P)||'file')+' · '+size(r.size),'ok',4500);
    }catch(e){T.toast('Unduh gagal',e.message,'err',7000)}
    finally{busy=false;if(m.wrap.isConnected)upd()}
  }
};

// ------------------------------------------------------------------ cadangan / template: impor
async function postImport(f,q){
  const tok=CS.tok;
  const r=await fetch('/api/chart/import?'+new URLSearchParams(q),{method:'POST',credentials:'same-origin',
    headers:Object.assign(CS.hdr(false),{'Content-Type':'application/octet-stream'}),body:f});
  if(r.status===401){location.reload();throw new Error('Sesi berakhir')}
  let j=null;try{j=await r.json()}catch(e){}
  if(j&&j.owner_changed)CS.lost(tok);
  if(!r.ok||!j||j.error)throw new Error((j&&j.error)||(r.status===413?'file terlalu besar':'HTTP '+r.status));
  return j;
}
const stLine=(s,mode)=>{
  const x=[];
  if(s.added)x.push('+'+nf(s.added)+' baru');
  if(s.updated)x.push(nf(s.updated)+(mode==='replace'?' ditimpa':' diperbarui'));
  if(s.restored)x.push(nf(s.restored)+' dipulihkan');
  if(s.same)x.push(nf(s.same)+' sudah sama');
  if(s.removed)x.push(nf(s.removed)+' dihapus');
  return x.join(' · ')||'tidak berubah';
};
const nChg=s=>s?s.added+s.updated+s.restored+(s.removed||0):0;
CD.importDlg=(app,x={})=>{
  if(document.querySelector('.tm-modal.cd-imp'))return;
  const want=x.parts?new Set(x.parts):null;                    // dari Kelola template: hanya template yang dicentang
  let file=null,pre=null,mode='merge',busy=false,maxMb=32;
  const sel={};
  const fin=h('input',{type:'file',accept:'.json,.gz,application/json,application/gzip',style:{display:'none'}});
  const dT=h('b',null,'Pilih file atau seret ke sini'),dS=h('small',null,'.json / .json.gz — hasil "Unduh cadangan" atau unduhan template');
  const drop=h('div',{class:'cd-drop',tabindex:'0',role:'button',title:'Pilih file cadangan / template',onclick:()=>{if(!busy)fin.click()},
    onkeydown:e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();if(!busy)fin.click()}}},ic(CT.ICON.upload),h('div',null,dT,dS));
  ['dragenter','dragover'].forEach(k=>drop.addEventListener(k,e=>{e.preventDefault();drop.classList.add('over')}));
  ['dragleave','drop'].forEach(k=>drop.addEventListener(k,()=>drop.classList.remove('over')));
  drop.addEventListener('drop',e=>{e.preventDefault();const f=e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files[0];if(f&&!busy)check(f)});
  fin.onchange=()=>{const f=fin.files&&fin.files[0];fin.value='';if(f)check(f)};
  const view=h('div',{class:'cd-pre'}),note=h('div',{class:'cd-note'});
  const goB=h('button',{class:'btn on cd-go',onclick:()=>run()},'Impor');
  const body=h('div',{class:'ct-dlg cd-dlg'},
    h('p',{class:'mut'},'Muat gambar, template gambar & workspace dari file. Isi file diperiksa dulu — tidak ada yang berubah sebelum Anda menekan Impor.'),
    drop,fin,view,note,h('div',{class:'ct-dact'},h('span',{style:{flex:1}}),h('button',{class:'btn',onclick:()=>m.close()},'Batal'),goB));
  const m=dlg(want&&want.size===1&&want.has('templates')?'IMPOR TEMPLATE GAMBAR':'IMPOR CADANGAN CHART',body,'cd-imp');
  CS.get('chart/datainfo').then(d=>{if(d&&d.import_max_mb)maxMb=d.import_max_mb}).catch(()=>{});
  const has=k=>!!pre&&(k==='workspace'?!!pre.file.workspace:pre.file[k]>0||nChg((pre.replace||{})[k])>0);
  const changes=md=>{if(!pre)return 0;const s=pre[md]||{};let n=0;for(const k of ['drawings','templates'])if(sel[k])n+=nChg(s[k]);if(sel.workspace&&pre.file.workspace)n++;return n};
  const upd=()=>{
    const n=changes(mode);
    goB.disabled=busy||!pre||!n;
    goB.textContent=busy?'Mengimpor…':mode==='replace'?'Ganti dengan isi file':'Impor (gabungkan)';
    goB.classList.toggle('cd-dng',mode==='replace');
    note.textContent=pre&&!n?(PARTS.some(k=>sel[k])?'Tidak ada yang berubah: semua isi file yang dipilih sudah ada di database.':'Centang minimal satu bagian untuk diimpor.'):'';
    note.className='cd-note'+(pre&&!n?' warn':'');
  };
  const showErr=msg=>{pre=null;view.replaceChildren(h('div',{class:'cd-note err'},msg));upd()};
  async function check(f){
    if(f.size>maxMb*MB){file=null;showErr('File terlalu besar ('+size(f.size)+'). Batas impor '+maxMb+' MB'+(T.role==='admin'?' — atur CHART_IMPORT_MAX_MB di .env bila perlu.':'.'));return}
    file=f;pre=null;mode='merge';drop.classList.add('has');dT.textContent=f.name;dS.textContent=size(f.size)+' · klik untuk memilih file lain';
    view.replaceChildren(h('div',{class:'mut cd-wait'},h('span',{class:'spin'}),' Memeriksa file…'));upd();
    try{
      const d=await postImport(f,{dry:'1'});
      if(file!==f||!m.wrap.isConnected)return;
      pre=d;
      for(const k of PARTS)sel[k]=has(k)&&(want?want.has(k):k!=='workspace'||!d.current.workspace);
      render();
    }catch(e){if(file===f)showErr('File tidak bisa diimpor: '+e.message)}
  }
  function render(){
    const f=pre.file,c=pre.current,mBox=h('div',{class:'cd-modes'}),pBox=h('div',{class:'cd-opts'});
    const content=[nf(f.drawings)+' gambar · '+nf(f.pairs)+' pair',nf(f.templates)+' template',f.workspace?'workspace':null].filter(Boolean).join(' · ');
    const per=Object.entries(f.per||{}),pairs=per.slice(0,12).map(([k,n])=>CA.Cat.info(k).sym+' ('+nf(n)+')').join(', ')+(per.length>12?' … +'+nf(per.length-12)+' pair':'');
    const bad=f.bad_drawings||f.bad_templates?h('div',{class:'cd-note warn'},'Dilewati karena rusak / tidak valid: '+
      [f.bad_drawings?nf(f.bad_drawings)+' gambar':null,f.bad_templates?nf(f.bad_templates)+' template':null].filter(Boolean).join(' & ')+'.'):null;
    for(const k of PARTS){
      const ok=has(k),cb=h('input',{type:'checkbox'});cb.checked=!!sel[k];cb.disabled=!ok;cb.onchange=()=>{sel[k]=cb.checked;modes()};
      const sub=!ok?'tidak ada di file':k==='drawings'?nf(f.drawings)+' gambar di '+nf(f.pairs)+' pair':k==='templates'?nf(f.templates)+' template':
        c.workspace?'menggantikan tata letak, pair & tema saat ini':'tata letak, pair & tema dari file';
      pBox.append(h('label',{class:'cd-opt'+(ok?'':' dis')},cb,h('span',null,h('b',null,PART_L[k]),h('small',null,sub))));
    }
    const card=(md,title,desc)=>{
      const r=h('input',{type:'radio',name:'cd-mode',value:md});r.checked=mode===md;r.onchange=()=>{mode=md;modes()};
      const s=pre[md]||{},rows=[];
      if(sel.drawings&&s.drawings)rows.push(['Gambar',s.drawings]);
      if(sel.templates&&s.templates)rows.push(['Template',s.templates]);
      const out=rows.map(([k,z])=>h('div',{class:'cd-st'},h('span',null,k),h('b',{class:z.removed?'dn':''},stLine(z,md))));
      if(sel.workspace&&f.workspace)out.push(h('div',{class:'cd-st'},h('span',null,'Workspace'),h('b',null,'diganti dengan isi file')));
      return h('label',{class:'cd-mode'+(mode===md?' on':'')+(md==='replace'?' rep':'')},r,h('div',null,h('b',null,title),h('small',null,desc),...out));
    };
    const modes=()=>{
      mBox.replaceChildren(
        card('merge','GABUNGKAN (aman)','Tidak ada yang dihapus. Isi file ditambahkan; bila sama-sama ada, versi yang terakhir diubah yang dipakai. Gambar yang pernah dihapus di sini dipulihkan dari file.'),
        card('replace','GANTI dengan isi file',(f.scope==='all'?'SEMUA pair':'Pair yang ada di file ('+nf(f.pairs)+')')+
          ' dibuat sama persis dengan file: gambar lain di cakupan itu dihapus. Template: alat yang ada di file dibuat sama persis.'));
      upd();
    };
    view.replaceChildren(...[h('div',{class:'cd-sum'},kv('File',(f.kind==='templates'?'template':'cadangan')+(f.exported_at?' · dibuat '+when(Date.parse(f.exported_at)):'')),
      kv('Isi file',content),per.length?kv('Pair',pairs):null,kv('Database sekarang',dbLine(c))),bad,
      h('div',{class:'cd-sec'},'Yang diimpor'),pBox,h('div',{class:'cd-sec'},'Cara impor'),mBox].filter(Boolean));   // replaceChildren(null) menulis "null"
    modes();
  }
  async function run(){
    if(busy||!pre||!file||!changes(mode))return;
    const P=PARTS.filter(k=>sel[k]),st=pre[mode]||{};
    let backup=false;
    if(mode==='replace'){
      const rm=(sel.drawings&&st.drawings?st.drawings.removed:0),rt=(sel.templates&&st.templates?st.templates.removed:0);
      const cb=h('input',{type:'checkbox'});cb.checked=true;
      const li=(txt,cls)=>h('li',cls?{class:cls}:null,txt);
      const ok=await confirmDlg({title:'GANTI ISI CHART?',okText:'Ganti sekarang',danger:true,
        body:h('div',null,h('p',null,'Isi database dibuat sama persis dengan file:'),h('ul',{class:'cd-ul'},
          rm?li(nf(rm)+' gambar yang tidak ada di file DIHAPUS','dn'):null,
          rt?li(nf(rt)+' template yang tidak ada di file DIHAPUS','dn'):null,
          sel.drawings&&st.drawings?li(nf(nChg(st.drawings)-(st.drawings.removed||0))+' gambar dari file ditulis sebagai versi terbaru'):null,
          sel.templates&&st.templates?li(nf(nChg(st.templates)-(st.templates.removed||0))+' template dari file ditulis'):null,
          sel.workspace&&pre.file.workspace?li('workspace diganti dengan isi file'):null)),
        extra:h('label',{class:'cd-chk'},cb,h('span',null,'Unduh cadangan database saat ini dulu (disarankan)'))});
      if(!ok)return;
      backup=cb.checked;
    }
    busy=true;upd();
    const A=app&&!app.dead?app:CA.cur;
    try{
      const r=A?await A.flushAll():await CS.mgr.saveAll();
      if(r.failed)throw new Error('perubahan di browser belum terkirim ke server ('+(r.error||'server tidak merespons')+'). Impor dibatalkan agar tidak bentrok — coba lagi setelah tersimpan.');
      if(backup)await exportFile(PARTS,null,'sebelum-impor');
      const res=await postImport(file,{mode,parts:P.join(',')});
      const s=res[mode]||{},jobs=[];
      if(P.includes('drawings'))jobs.push(CS.mgr.reloadAll());
      if(P.includes('templates'))jobs.push(CS.tpl.reload());
      await Promise.allSettled(jobs);
      if(s.workspace&&A&&!A.dead)A._wsRemote();
      if(A&&!A.dead)A._storeUI();
      m.close();
      T.toast('Impor selesai ('+(mode==='replace'?'ganti':'gabung')+')',[s.drawings?'Gambar: '+stLine(s.drawings,mode):null,
        s.templates?'Template: '+stLine(s.templates,mode):null,s.workspace?'Workspace dipulihkan':null].filter(Boolean).join(' · '),'ok',8000);
    }catch(e){T.toast('Impor gagal',e.message,'err',8000)}
    finally{busy=false;if(m.wrap.isConnected)upd()}
  }
  upd();
  if(x.file)check(x.file);                                                   // file dijatuhkan langsung ke chart
};

// ------------------------------------------------------------------ menu Data (toolbar atas)
CD.menu=(app,anchor)=>{
  if(M.toggle(anchor))return;
  const n=CS.tpl.count(),me=CA.me||{};
  const items=[{head:'Data chart'+(me.ip?' · IP '+me.ip:'')},
    {label:'Unduh cadangan (.json)…',icon:CT.ICON.download,act:()=>CD.exportDlg(app)},
    {label:'Impor cadangan / template…',icon:CT.ICON.upload,act:()=>CD.importDlg(app)},
    {sep:1},
    {label:'Template gambar…',icon:CT.ICON.tpl,hint:n?String(n):'',act:()=>CD.manager({})}];
  if(me.role==='admin')items.push({sep:1},{label:'Data chart per IP…',icon:USERS,act:()=>CD.ownersDlg()});
  M.show(M.list(items),anchor);
};

// ------------------------------------------------------------------ admin: data chart per alamat IP
// Tanpa login, setiap alamat IP user punya gambar, template & tata letak sendiri. Admin melihat semuanya di sini, bisa
// mengunduh cadangan satu alamat IP / profil lama (untuk diimpor user di alamat IP barunya) atau menghapusnya.
CD.ownersDlg=()=>{
  if(document.querySelector('.tm-modal.cd-prm'))return;
  let items=[],q='',me='',busy=false,adm=null,perIp=false;
  const list=h('div',{class:'cd-prl'}),cnt=h('span',{class:'mut'}),admEl=h('div',{class:'cd-sum'});
  const inp=h('input',{class:'in cd-q',placeholder:'Cari alamat IP / nama profil lama…',spellcheck:'false',autocomplete:'off'});
  const title=x=>x.kind==='ip'?x.label:'Profil lama · '+(x.name||x.owner.slice(2));
  const row=x=>{
    const mine=x.owner===me;
    return h('div',{class:'cd-pr'+(mine?' me':'')},
      h('div',{class:'cd-prn'},h('b',null,title(x)+(mine?' (data yang sedang Anda pakai)':'')),
        h('small',null,[nf(x.drawings)+' gambar · '+nf(x.pairs)+' pair · '+nf(x.templates)+' template'+(x.workspace?' · tata letak':''),
          'terakhir disimpan '+(x.saved?when(x.saved*1000):'—')].join(' · ')),
        x.kind==='legacy'?h('small',{class:'warn'},'Profil nama + PIN versi lama: tidak bisa dibuka lagi oleh user. Unduh cadangannya lalu berikan ke user untuk diimpor (Data → Impor).'):null),
      h('button',{type:'button',class:'btn cd-sm',title:'Unduh cadangan semua gambar, template & tata letak pemilik ini (.json)',onclick:()=>dl(x)},ic(CT.ICON.download),'Unduh'),
      h('button',{type:'button',class:'btn cd-sm cd-dng',disabled:mine,title:mine?'Data yang sedang Anda pakai: hapus gambarnya langsung di chart':'Hapus SEMUA gambar, template & tata letak pemilik ini',
        onclick:()=>del(x)},ic(CT.ICON.trash||RESET),'Hapus'));
  };
  const render=()=>{
    const L=items.filter(x=>!q||(x.owner+' '+(x.name||'')).toLowerCase().includes(q));
    const nIp=items.filter(x=>x.kind==='ip').length,nOld=items.length-nIp;
    cnt.textContent=nf(nIp)+' alamat IP'+(nOld?' · '+nf(nOld)+' profil lama':'');
    admEl.replaceChildren(kv('Data admin',perIp?'per alamat IP (CHART_ADMIN_PER_IP=1)':adm?nf(adm.drawings)+' gambar · '+nf(adm.pairs)+' pair · '+nf(adm.templates)+' template':'belum ada'));
    list.replaceChildren(...(L.length?L.map(row):[h('div',{class:'mut ca-empty'},items.length?'Tidak ada yang cocok.':
      'Belum ada data user. Data muncul di sini setelah user (alamat IP) menyimpan gambar, template, atau tata letak chart.')]));
  };
  const load=()=>T.chartApi.get('chart/owners').then(d=>{items=d.items||[];me=d.me||'';adm=d.admin||null;perIp=!!d.admin_per_ip;if(m.wrap.isConnected)render()})
    .catch(e=>{if(m.wrap.isConnected)list.replaceChildren(h('div',{class:'cd-note err'},'Daftar data chart tidak bisa dimuat: '+e.message))});
  async function dl(x){
    if(busy)return;busy=true;
    try{const r=await exportFile(PARTS,null,x.kind==='ip'?x.owner.slice(3):(x.name||'profil-lama'),x.owner);
      T.toast('Cadangan diunduh',title(x)+' · '+(countLine(r.counts,PARTS)||'file')+' · '+size(r.size),'ok',4500)}
    catch(e){T.toast('Unduh gagal',e.message,'err',6000)}
    finally{busy=false}
  }
  async function del(x){
    if(busy)return;
    const ok=await confirmDlg({title:'HAPUS DATA '+title(x).toUpperCase()+'?',okText:'Hapus permanen',danger:true,
      body:h('div',null,h('p',null,'Semua data chart ',h('b',null,title(x)),' dihapus:'),h('ul',{class:'cd-ul'},
        h('li',{class:'dn'},nf(x.drawings)+' gambar di '+nf(x.pairs)+' pair'),h('li',{class:'dn'},nf(x.templates)+' template gambar'),h('li',{class:'dn'},'tata letak chart')),
        h('p',{class:'mut'},'Tidak bisa dibatalkan. Unduh cadangannya dulu bila masih diperlukan.'))});
    if(!ok)return;
    busy=true;
    try{await T.chartApi.post('chart/owners',{action:'delete',owner:x.owner});T.toast('Data dihapus',title(x)+' sudah dihapus.','ok',4000);await load()}
    catch(e){T.toast('Gagal menghapus',e.message,'err',6000)}
    finally{busy=false}
  }
  inp.addEventListener('input',()=>{q=inp.value.trim().toLowerCase();render()});
  const body=h('div',{class:'ct-dlg cd-prd'},
    h('p',{class:'mut cd-intro'},'Tanpa login: gambar, template & tata letak chart user tersimpan per alamat IP — perangkat di alamat IP yang sama memakai data yang sama, ',
      'alamat IP lain tidak bisa melihat atau mengubahnya. Bila alamat IP user berganti, user mulai dari data kosong; unduh cadangan IP lamanya di sini lalu impor di chart user.'),
    admEl,h('div',{class:'cd-bar'},inp),list,h('div',{class:'ct-dact'},cnt,h('span',{style:{flex:1}}),h('button',{type:'button',class:'btn',onclick:()=>m.close()},'Tutup')));
  const m=dlg('DATA CHART PER IP',body,'cd-prm');
  list.replaceChildren(h('div',{class:'mut cd-wait'},h('span',{class:'spin'}),' Memuat data…'));
  load();
};

// ------------------------------------------------------------------ saat menu CHART dibuka
// gaya bawaan versi lama (localStorage per browser) -> template "Bawaan" ★ di database (ikut cadangan & semua perangkat)
function migrate(){
  if(CS.owner!=='admin')return;                                              // gaya lama per browser = milik admin
  const old=T.ls.get(CT.UDK,null);if(!old||typeof old!=='object'||!CS.tpl.loaded)return;
  let n=0;
  for(const tool in old){
    const s=old[tool];
    if(!CT.TOOLS[tool]||!s||typeof s!=='object'||!Object.keys(s).length||CS.tpl.defaultFor(tool))continue;
    const ex=CS.tpl.byName(tool,'Bawaan');
    CS.tpl.put({id:ex?ex.id:CS.tplId(),tool,name:'Bawaan',s:Object.assign({},CS.clone(CT.TOOLS[tool].def||{}),s),def:true,c:ex?ex.c:Date.now()});n++;
  }
  try{localStorage.removeItem(CT.UDK)}catch(e){}
  if(n)T.toast('Gaya bawaan dipindahkan',n+' gaya bawaan alat gambar kini tersimpan sebagai template "Bawaan" ★ (ikut cadangan & semua perangkat).','info',6000);
}
CD.onMount=app=>{
  (CS.tpl.loaded?CS.tpl.sync():CS.tpl.load().then(migrate)).catch(()=>{});
  // file cadangan / template dijatuhkan ke area chart -> dialog Impor (bukan dibuka browser & meninggalkan chart)
  const isFile=e=>!!e.dataTransfer&&[...(e.dataTransfer.types||[])].includes('Files');
  app.root.addEventListener('dragover',e=>{if(isFile(e)){e.preventDefault();e.dataTransfer.dropEffect='copy'}});
  app.root.addEventListener('drop',e=>{if(!isFile(e))return;e.preventDefault();const f=e.dataTransfer.files[0];if(f)CD.importDlg(app,{file:f})});
  // database CHART kosong lalu terisi otomatis dari instalasi terminal sebelumnya (server.py) -> beri tahu sekali
  if(CA.me&&CA.me.role==='admin')CS.get('chart/datainfo').then(d=>{
    const a=d&&d.auto;if(!a||!a.at||app.dead)return;
    const k=String(a.at);if(T.ls.get(LSA,'')===k)return;T.ls.set(LSA,k);
    T.toast('Data chart dipulihkan otomatis',nf(a.drawings)+' gambar & '+nf(a.templates)+' template'+(a.workspace?' + workspace':'')+
      ' diambil dari instalasi terminal sebelumnya. Cadangan manual: menu Data → Unduh cadangan.','ok',10000);
  }).catch(()=>{});
};
})();
