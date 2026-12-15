// =====================================================================================================================
// MENU CHART · PENYIMPANAN GAMBAR (DrawStore)
//   - Satu Store per pair: dipakai bersama semua chart yang membuka pair itu (timeframe apa pun).
//   - Setiap perubahan langsung dicatat di localStorage (tidak hilang bila browser tertutup/crash), lalu:
//       AUTO-SAVE  : dikirim ke database server ±0,7 dtk setelah perubahan terakhir (bawaan ON)
//       SAVE manual: tombol SAVE / Ctrl+S mengirim semua perubahan semua pair saat itu juga
//   - Penggabungan "versi terbaru menang" per gambar (u = waktu ubah ms, selalu naik) -> dua perangkat yang mengubah
//     gambar berbeda tidak saling menimpa; perubahan perangkat lain diambil berkala (since=rev).
//   - Undo/redo per pair (Ctrl+Z / Ctrl+Y).
//   - TplStore: template gambar (gaya tersimpan per alat, mis. Fibonacci "Setelan 1" & "Setelan 2"), disimpan ke database
//     server segera setelah dibuat/diubah (tidak menunggu SAVE), tercatat dulu di browser bila server tidak terjangkau.
//   - PEMILIK: semua data di sini milik SATU pemilik (admin atau alamat IP user). CS.setOwner() mengganti pemilik:
//     penyimpan lama dihentikan (tidak ada kiriman tertunda yang terkirim atas nama pemilik lain) dan kunci localStorage
//     dipisah per pemilik, jadi data alamat IP lain di browser yang sama tidak pernah terlihat atau terkirim.
// =====================================================================================================================
(function(){
'use strict';
const CS=T.CS={};
let NS='';                                                  // '' = admin (kunci lama) · '@ip:<alamat>' = alamat IP user
const LSP=()=>'tm.chart.pend.v1'+NS+':';                    // admin "tm.chart.pend.v1:" · IP "tm.chart.pend.v1@ip:<alamat>:"
const LTP=()=>'tm.chart.tpl.pend.v1'+NS;
CS.key=k=>k+NS;                                             // kunci localStorage per pemilik (dipakai app.js)
CS.owner='admin';
let lastU=0;
const nextU=()=>{const t=Math.max(Date.now(),lastU+1);lastU=t;return t};
const clone=o=>o==null?o:JSON.parse(JSON.stringify(o));
CS.clone=clone;
CS.newId=()=>'d'+Date.now().toString(36)+Math.random().toString(36).slice(2,9);
CS.tok=null;                                                // token halaman dari /api/chart/me (pemilik = alamat IP)
const hdr=(json)=>{const o={'X-Terminal-Chart':'1'};if(json!==false)o['Content-Type']='application/json';if(CS.tok)o['X-Chart-Owner']=CS.tok;return o};
CS.hdr=hdr;
// 409 {owner_changed} = alamat IP berganti dan token halaman tidak sah lagi -> kiriman otomatis berhenti (perubahan tetap
// di localStorage pemilik itu) dan chart dibuka ulang untuk alamat IP sekarang (CS.onLost, v_chart.js). Jawaban untuk
// token lama (permintaan yang dikirim sebelum chart dibuka ulang) diabaikan.
CS.lost=tok=>{
  if(tok!==undefined&&tok!==CS.tok)return;
  if(CS.mgr)CS.mgr.pause();if(CS.tpl)CS.tpl.pause();
  if(CS.onLost)CS.onLost();
};
CS.post=async(path,body,keepalive)=>{
  const tok=CS.tok;
  const r=await fetch(path,{method:'POST',credentials:'same-origin',headers:hdr(),body:JSON.stringify(body),keepalive:!!keepalive});
  if(r.status===401){location.reload();throw new Error('Sesi berakhir')}
  let j=null;try{j=await r.json()}catch(e){}
  if(j&&j.owner_changed)CS.lost(tok);
  if(!r.ok||!j||j.error)throw new Error((j&&j.error)||('HTTP '+r.status));
  return j;
};
// GET data milik pemilik ini (gambar, template, workspace, ringkasan): selalu langsung ke server, tanpa cache terminal
CS.get=async(path,params)=>{
  const q=params?'?'+new URLSearchParams(Object.entries(params).filter(([,v])=>v!==undefined&&v!==null&&v!=='')).toString():'';
  const tok=CS.tok;
  const r=await fetch('/api/'+path+q,{credentials:'same-origin',cache:'no-store',headers:tok?{'X-Chart-Owner':tok}:{}});
  if(r.status===401){location.reload();throw new Error('Sesi berakhir. Memuat ulang…')}
  let j=null;try{j=await r.json()}catch(e){}
  if(j&&j.owner_changed)CS.lost(tok);
  if(!r.ok||!j||j.error)throw new Error((j&&j.error)||('HTTP '+r.status));
  return j;
};
// hanya field gambar yang dikirim ke server (status sementara tidak ikut tersimpan)
const KEEP=['id','tool','pts','s','txt','lock','hide','tfh','z','c','u','name'];
const pack=d=>{const o={};for(const k of KEEP)if(d[k]!==undefined)o[k]=d[k];return o};
CS.pack=pack;

class Store{
  constructor(sym,mgr){
    this.sym=sym;this.mgr=mgr;
    this.map=new Map();this.dirty=new Map();
    this.rev=0;this.loaded=false;this.loading=null;this.err=null;this.saving=null;this.again=false;this.fails=0;this.savedAt=0;
    this.undo=[];this.redo=[];this.L=new Set();
    this._restore();
  }
  on(fn){this.L.add(fn);return ()=>this.L.delete(fn)}
  emit(kind,id){this.L.forEach(fn=>{try{fn(kind,id)}catch(e){console.error(e)}});this.mgr._changed(this,kind)}
  list(){return [...this.map.values()].sort((a,b)=>(a.z||0)-(b.z||0)||(a.c||0)-(b.c||0))}
  get(id){return this.map.get(id)}
  count(){return this.map.size}
  topZ(){let z=0;for(const d of this.map.values())z=Math.max(z,d.z||0);return z}
  botZ(){let z=0;for(const d of this.map.values())z=Math.min(z,d.z||0);return z}
  // ---------------------------------------------------------------- server
  load(){
    if(this.loading)return this.loading;
    this.loading=(async()=>{
      try{
        const d=await CS.get('chart/drawings',{sym:this.sym});
        this._merge(d.items||[],d.deleted||[]);
        this.rev=Math.max(this.rev,d.rev||0);this.loaded=true;this.err=null;
        this.emit('load');
        if(this.dirty.size&&this.mgr.auto)this.mgr._schedule(this,true);       // perubahan yang belum terkirim (sesi lalu)
      }catch(e){this.err=e.message;this.emit('error');throw e}
      finally{this.loading=null}
    })();
    return this.loading;
  }
  async sync(){
    if(!this.loaded||this.loading||document.hidden)return;
    try{
      const d=await CS.get('chart/drawings',{sym:this.sym,since:this.rev});
      const n=this._merge(d.items||[],d.deleted||[]);
      this.rev=Math.max(this.rev,d.rev||0);
      if(n)this.emit('sync');
    }catch(e){}
  }
  _merge(items,deleted){
    let n=0;
    for(const d of items){
      if(!d||!d.id)continue;
      const loc=this.dirty.get(d.id);if(loc&&(loc.u||0)>=(d.u||0))continue;   // perubahan lokal lebih baru
      const cur=this.map.get(d.id);
      if(!cur||(d.u||0)>(cur.u||0)){this.map.set(d.id,d);n++}
      lastU=Math.max(lastU,Math.min(d.u||0,Date.now()+60000));
    }
    for(const x of deleted){
      const loc=this.dirty.get(x.id);if(loc&&(loc.u||0)>=(x.u||0))continue;
      const cur=this.map.get(x.id);
      if(cur&&(cur.u||0)<=(x.u||0)){this.map.delete(x.id);n++}
    }
    return n;
  }
  // ---------------------------------------------------------------- perubahan (dicatat untuk undo, ditandai belum tersimpan)
  _mark(d){d.u=nextU();this.dirty.set(d.id,d);this._persist();this.mgr._schedule(this)}
  // satu langkah undo = daftar perubahan {b: sebelum, a: sesudah}; "hapus semua" = satu langkah berisi banyak gambar
  _hist(b,a){this._histOps([{b,a}])}
  _histOps(ops){if(!ops.length)return;this.undo.push(ops);if(this.undo.length>300)this.undo.shift();this.redo.length=0}
  add(d){
    if(!d.c)d.c=Date.now();if(d.z==null)d.z=this.topZ()+1;
    this.map.set(d.id,d);this._mark(d);this._hist(null,clone(pack(d)));this.emit('add',d.id);
  }
  // simpan hasil edit; before = salinan sebelum diedit (untuk undo)
  commit(d,before){
    if(!this.map.has(d.id))this.map.set(d.id,d);
    this._mark(d);
    if(before&&JSON.stringify(pack(before))!==JSON.stringify(pack(d)))this._hist(clone(pack(before)),clone(pack(d)));
    if(CS.onCommit)try{CS.onCommit(d,before)}catch(e){console.error(e)}       // tools.js: catat "setelan terakhir" alat bila gayanya berubah
    this.emit('put',d.id);
  }
  touch(d){this.emit('live',d&&d.id)}                         // perubahan sementara (sedang digeser): gambar ulang saja
  del(id){
    const d=this.map.get(id);if(!d)return;
    this.map.delete(id);this.dirty.set(id,{id,u:nextU(),del:true});this._persist();this.mgr._schedule(this);
    this._hist(clone(pack(d)),null);this.emit('del',id);
  }
  clearAll(){
    const all=this.list();if(!all.length)return 0;
    const ops=[];
    for(const d of all){this.map.delete(d.id);this.dirty.set(d.id,{id:d.id,u:nextU(),del:true});ops.push({b:clone(pack(d)),a:null})}
    this._histOps(ops);                                                         // satu Ctrl+Z mengembalikan semuanya
    this._persist();this.mgr._schedule(this);this.emit('clear');return all.length;
  }
  // terapkan satu langkah riwayat (undo: urutan terbalik). localStorage & jadwal kirim cukup sekali per langkah.
  _applyOps(ops,undo){
    const seq=undo?ops.slice().reverse():ops;
    for(const o of seq){
      const target=undo?o.b:o.a,other=undo?o.a:o.b,id=(target||other).id;
      if(target){const d=clone(target);d.u=nextU();this.map.set(id,d);this.dirty.set(id,d)}
      else{this.map.delete(id);this.dirty.set(id,{id,u:nextU(),del:true})}
    }
    this._persist();this.mgr._schedule(this);
    this.emit('undo',seq.length===1?(seq[0].b||seq[0].a).id:null);
  }
  // sesudah impor cadangan: isi diambil ulang dari server (riwayat undo lama tidak berlaku lagi)
  async reload(){
    if(this.loading)await this.loading.catch(()=>{});
    this.map.clear();this.undo=[];this.redo=[];this.rev=0;
    for(const [id,x] of this.dirty)if(!x.del)this.map.set(id,x);
    this.emit('clear');return this.load();
  }
  undoOne(){const x=this.undo.pop();if(!x)return false;this._applyOps(x,true);this.redo.push(x);return true}
  redoOne(){const x=this.redo.pop();if(!x)return false;this._applyOps(x,false);this.undo.push(x);return true}
  // ---------------------------------------------------------------- kirim ke server
  pending(){return this.dirty.size}
  _body(batch){return {sym:this.sym,upsert:batch.filter(x=>!x.del).map(pack),delete:batch.filter(x=>x.del).map(x=>({id:x.id,u:x.u}))}}
  save(){
    if(this.mgr.dead)return Promise.reject(new Error('pemilik data chart sudah berganti'));
    if(!this.dirty.size)return Promise.resolve({ok:true,n:0});
    if(this.saving){this.again=true;return this.saving}
    const batch=[...this.dirty.values()].map(x=>x.del?x:Object.assign({},x));
    this.saving=(async()=>{
      try{
        const r=await CS.post('/api/chart/drawings',this._body(batch));
        for(const x of batch){const cur=this.dirty.get(x.id);if(cur&&cur.u===x.u)this.dirty.delete(x.id)}
        this.err=null;this.fails=0;this.savedAt=Date.now();this._persist();
        return {ok:true,n:batch.length,skipped:r.skipped||0};
      }catch(e){this.err=e.message;this.fails++;throw e}
      finally{
        this.saving=null;this.emit('save');
        if(this.again){this.again=false;if(this.dirty.size)this.mgr._schedule(this,true)}
      }
    })();
    return this.saving;
  }
  beacon(){
    if(!this.dirty.size||this.mgr.dead)return;
    try{const body=this._body([...this.dirty.values()]);const s=JSON.stringify(body);if(s.length<60000)fetch('/api/chart/drawings',{method:'POST',keepalive:true,credentials:'same-origin',headers:hdr(),body:s}).catch(()=>{})}catch(e){}
  }
  _persist(){const k=this.mgr.lsp+this.sym;try{if(this.dirty.size)localStorage.setItem(k,JSON.stringify([...this.dirty.values()].map(x=>x.del?x:pack(x))));else localStorage.removeItem(k)}catch(e){}}
  _restore(){
    try{const arr=JSON.parse(localStorage.getItem(this.mgr.lsp+this.sym)||'[]');
      for(const x of arr){if(!x||!x.id)continue;this.dirty.set(x.id,x);if(!x.del)this.map.set(x.id,x);lastU=Math.max(lastU,x.u||0)}}catch(e){}
  }
}

class Manager{
  constructor(){
    this.stores=new Map();this.timers=new Map();this.L=new Set();this.dead=false;this.paused=false;this.lsp=LSP();this.lsa=CS.key('tm.chart.autosave.v1');
    this.auto=T.ls.get(this.lsa,true)!==false;this.delay=700;
  }
  get(sym){let s=this.stores.get(sym);if(!s){s=new Store(sym,this);this.stores.set(sym,s)}return s}
  on(fn){this.L.add(fn);return ()=>this.L.delete(fn)}
  _changed(s,kind){this.L.forEach(fn=>{try{fn(s,kind)}catch(e){console.error(e)}})}
  setAuto(v){this.auto=!!v;T.ls.set(this.lsa,this.auto);if(this.auto)for(const s of this.stores.values())if(s.dirty.size)this._schedule(s,true);this._changed(null,'auto')}
  _schedule(s,soon){
    if(!this.auto||this.dead||this.paused)return;              // mode manual: hanya tombol SAVE / Ctrl+S yang mengirim
    clearTimeout(this.timers.get(s.sym));
    this.timers.set(s.sym,setTimeout(()=>{
      s.save().catch(()=>{if(this.auto){const wait=Math.min(30000,1500*Math.pow(2,Math.min(5,s.fails)));clearTimeout(this.timers.get(s.sym));
        this.timers.set(s.sym,setTimeout(()=>{if(s.dirty.size)this._schedule(s,true)},wait))}});
    },soon?60:this.delay));
  }
  async saveAll(){
    const list=[...this.stores.values()].filter(s=>s.dirty.size||s.saving);
    for(const s of list)clearTimeout(this.timers.get(s.sym));
    const jobs=list.map(s=>s.saving?s.saving.then(()=>s.save()):s.save()),tp=CS.tpl;
    if(tp&&(tp.dirty.size||tp.saving))jobs.push(tp.saving?tp.saving.then(()=>tp.save()):tp.save());   // template ikut terkirim
    const res=await Promise.allSettled(jobs);
    const bad=res.filter(r=>r.status==='rejected');
    return {n:list.length,failed:bad.length,error:bad.length?bad[0].reason.message:null};
  }
  pending(){let n=0;for(const s of this.stores.values())n+=s.dirty.size;return n}
  status(){
    let pending=0,saving=false,err=null,savedAt=0;
    for(const s of this.stores.values()){pending+=s.dirty.size;saving=saving||!!s.saving;if(s.err&&s.dirty.size)err=s.err;savedAt=Math.max(savedAt,s.savedAt)}
    const tp=CS.tpl;if(tp){pending+=tp.dirty.size;saving=saving||!!tp.saving;if(tp.err&&tp.dirty.size)err=tp.err}
    return {pending,saving,err,savedAt,auto:this.auto};
  }
  beaconAll(){if(!this.dead&&!this.paused)for(const s of this.stores.values())s.beacon()}
  // berhenti total (pemilik berganti): jadwal kirim dibatalkan; perubahan belum terkirim tetap di localStorage pemiliknya
  retire(){this.dead=true;for(const t of this.timers.values())clearTimeout(t);this.timers.clear()}
  // alamat IP berganti (chart dibuka ulang): kiriman otomatis ditahan; perubahan tetap di localStorage pemilik ini
  pause(){this.paused=true;for(const t of this.timers.values())clearTimeout(t);this.timers.clear()}
  resume(){if(this.dead||!this.paused)return;this.paused=false;if(this.auto)for(const s of this.stores.values())if(s.dirty.size)this._schedule(s,true)}
  // semua pair yang sedang terbuka diambil ulang dari server (sesudah impor cadangan)
  reloadAll(){return Promise.allSettled([...this.stores.values()].filter(s=>s.loaded||s.loading).map(s=>s.reload()))}
  // pair dengan perubahan tersimpan lokal yang belum terkirim (mis. browser tertutup sebelum auto-save)
  restorePending(){
    try{for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(k&&k.startsWith(this.lsp))this.get(k.slice(this.lsp.length))}}catch(e){}
  }
}

// ------------------------------------------------------------------ template gambar
const TPL_KEEP=['id','tool','name','s','tfh','def','u','c'];
const tpack=x=>{const o={};for(const k of TPL_KEEP)if(x[k]!==undefined&&x[k]!==null)o[k]=x[k];return o};
const byName=(a,b)=>String(a.name).localeCompare(String(b.name),undefined,{numeric:true,sensitivity:'base'});
CS.tplId=()=>'t'+Date.now().toString(36)+Math.random().toString(36).slice(2,9);
class TplStore{
  constructor(){this.map=new Map();this.dirty=new Map();this.rev=0;this.loaded=false;this.loading=null;this.saving=null;this.again=false;
    this.err=null;this.fails=0;this.t=0;this.L=new Set();this.dead=false;this.paused=false;this.ltp=LTP();this._restore()}
  retire(){this.dead=true;clearTimeout(this.t)}
  pause(){this.paused=true;clearTimeout(this.t)}
  resume(){if(this.dead||!this.paused)return;this.paused=false;if(this.dirty.size)this._schedule(true)}
  on(fn){this.L.add(fn);return ()=>this.L.delete(fn)}
  emit(kind){this.L.forEach(fn=>{try{fn(kind)}catch(e){console.error(e)}})}
  list(tool){return [...this.map.values()].filter(x=>!tool||x.tool===tool).sort((a,b)=>a.tool===b.tool?byName(a,b):a.tool<b.tool?-1:1)}
  get(id){return this.map.get(id)||null}
  count(tool){return this.list(tool).length}
  byName(tool,name){const k=String(name||'').trim().toLowerCase();return this.list(tool).find(x=>x.name.toLowerCase()===k)||null}
  defaultFor(tool){let best=null;for(const x of this.map.values())if(x.tool===tool&&x.def&&(!best||(x.u||0)>(best.u||0)))best=x;return best}
  // nama berikutnya yang belum dipakai: "Fibonacci 1", "Fibonacci 2", ...
  nextName(tool,base){let i=this.count(tool)+1;while(this.byName(tool,base+' '+i))i++;return base+' '+i}
  load(){
    if(this.loading)return this.loading;
    this.loading=(async()=>{
      try{const d=await CS.get('chart/templates');this._merge(d.items||[],d.deleted||[]);this.rev=Math.max(this.rev,d.rev||0);
        this.loaded=true;this.err=null;this.emit('load');if(this.dirty.size)this._schedule(true)}
      catch(e){this.err=e.message;this.emit('error');throw e}
      finally{this.loading=null}
    })();
    return this.loading;
  }
  async sync(){
    if(!this.loaded||this.loading)return;
    try{const d=await CS.get('chart/templates',{since:this.rev});const n=this._merge(d.items||[],d.deleted||[]);
      this.rev=Math.max(this.rev,d.rev||0);if(n)this.emit('sync')}catch(e){}
  }
  async reload(){if(this.loading)await this.loading.catch(()=>{});this.map.clear();this.rev=0;for(const [id,x] of this.dirty)if(!x.del)this.map.set(id,x);return this.load()}
  _merge(items,deleted){
    let n=0;
    for(const x of items){
      if(!x||!x.id)continue;const loc=this.dirty.get(x.id);if(loc&&(loc.u||0)>=(x.u||0))continue;
      const cur=this.map.get(x.id);if(!cur||(x.u||0)>(cur.u||0)){this.map.set(x.id,x);n++}
      lastU=Math.max(lastU,Math.min(x.u||0,Date.now()+60000));
    }
    for(const g of deleted){const loc=this.dirty.get(g.id);if(loc&&(loc.u||0)>=(g.u||0))continue;const cur=this.map.get(g.id);if(cur&&(cur.u||0)<=(g.u||0)){this.map.delete(g.id);n++}}
    return n;
  }
  // tambah / ubah satu template (nama, gaya, bawaan). Dikirim ke server ±0,25 dtk kemudian.
  put(x){const t=tpack(Object.assign({},x));if(!t.c)t.c=Date.now();t.u=nextU();this.map.set(t.id,t);this.dirty.set(t.id,t);this._persist();this.emit('put');this._schedule();return t}
  del(id){if(!this.map.has(id))return;this.map.delete(id);this.dirty.set(id,{id,u:nextU(),del:true});this._persist();this.emit('del');this._schedule()}
  // jadikan bawaan alat itu (gambar baru memakai gaya ini); bawaan lain alat yang sama dilepas
  setDefault(id,on=true){
    const x=this.get(id);if(!x)return;
    for(const o of this.list(x.tool))if(o.id!==id&&o.def){const c=Object.assign({},o);delete c.def;this.put(c)}
    const c=Object.assign({},x);if(on)c.def=true;else delete c.def;this.put(c);
  }
  pending(){return this.dirty.size}
  _schedule(soon){if(this.dead||this.paused)return;clearTimeout(this.t);this.t=setTimeout(()=>this.save().catch(()=>{const w=Math.min(30000,1500*Math.pow(2,Math.min(5,this.fails)));
    clearTimeout(this.t);this.t=setTimeout(()=>{if(this.dirty.size)this._schedule(true)},w)}),soon?60:250)}
  save(){
    if(this.dead)return Promise.reject(new Error('pemilik data chart sudah berganti'));
    if(!this.dirty.size)return Promise.resolve({ok:true,n:0});
    if(this.saving){this.again=true;return this.saving}
    const batch=[...this.dirty.values()].map(x=>Object.assign({},x));
    this.saving=(async()=>{
      try{
        await CS.post('/api/chart/templates',{upsert:batch.filter(x=>!x.del).map(tpack),delete:batch.filter(x=>x.del).map(x=>({id:x.id,u:x.u}))});
        for(const x of batch){const cur=this.dirty.get(x.id);if(cur&&cur.u===x.u)this.dirty.delete(x.id)}
        this.err=null;this.fails=0;this._persist();return {ok:true,n:batch.length};
      }catch(e){this.err=e.message;this.fails++;throw e}
      finally{this.saving=null;this.emit('save');if(this.again){this.again=false;if(this.dirty.size)this._schedule(true)}}
    })();
    return this.saving;
  }
  _persist(){try{if(this.dirty.size)localStorage.setItem(this.ltp,JSON.stringify([...this.dirty.values()]));else localStorage.removeItem(this.ltp)}catch(e){}}
  _restore(){try{for(const x of JSON.parse(localStorage.getItem(this.ltp)||'[]')){if(!x||!x.id)continue;this.dirty.set(x.id,x);if(!x.del)this.map.set(x.id,x);lastU=Math.max(lastU,x.u||0)}}catch(e){}}
}
CS.tpack=tpack;
// ------------------------------------------------------------------ ganti pemilik (admin <-> alamat IP, atau IP lain)
// Pemilik sama & penyimpan masih hidup (chart dibuka ulang untuk pemilik yang sama): penyimpan dipakai lagi, perubahan
// yang tertahan dikirim. Pemilik lain: penyimpan lama dihentikan, penyimpan baru membaca kunci pemilik baru.
CS.setOwner=(owner,tok)=>{
  owner=owner||'admin';CS.tok=tok||null;
  if(CS.mgr&&!CS.mgr.dead&&owner===CS.owner){CS.mgr.resume();if(CS.tpl)CS.tpl.resume();return false}
  if(CS.mgr)CS.mgr.retire();
  if(CS.tpl)CS.tpl.retire();
  CS.owner=owner;NS=owner==='admin'?'':'@'+owner;
  CS.mgr=new Manager();CS.tpl=new TplStore();
  return true;
};
CS.setOwner('admin');
})();
