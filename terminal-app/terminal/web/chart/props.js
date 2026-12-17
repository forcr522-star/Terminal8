// =====================================================================================================================
// MENU CHART · DIALOG PENGATURAN GAMBAR (gaya TradingView)
//   Tab Gaya · Teks · Koordinat · Visibilitas, dengan kontrol seperti TradingView:
//   - pemilih warna: palet 10×8, warna terakhir dipakai, kode hex, warna kustom (+), kepekatan 0–100%
//   - pemilih tebal & gaya garis bergambar, tombol segmen (kiri/tengah/kanan · atas/tengah/bawah), huruf tebal/miring
//   - Fibonacci & alat ber-level: garis tren (warna/tebal/gaya), garis level, perpanjang, balik arah, harga, nilai level
//     (angka/persen), posisi & ukuran label, latar + kepekatan, satu warna, grid level dua kolom (+ tambah, urutkan)
//   - garis tren/ray/info: ujung panah kiri/kanan, titik tengah, label harga, statistik (isi, posisi, selalu tampil)
//   - teks: isi, warna/ukuran/tebal/miring, perataan, latar (warna+kepekatan), bingkai
//   - visibilitas per kelompok timeframe (Menit · Jam · Hari · Minggu · Bulan) + pintasan "hanya TF ini", "ke atas", ...
//   Semua perubahan = pratinjau langsung; OK menyimpan satu langkah undo dan sekaligus menjadi "setelan terakhir" alat itu
//   (tools.js · CT.last: gambar BARU alat yang sama memakai setelan ini, kecuali isi teks). Batal / Esc / × mengembalikan.
//   CT.ui (tombol warna & garis) juga dipakai toolbar melayang (app.js).
// =====================================================================================================================
(function(){
'use strict';
const h=T.h,CE=T.CE,CS=T.CS,CT=T.CT,PROPS=CT.PROPS;
const UI=CT.ui={};
const MN=()=>T.CA.menu;                                     // menu melayang tunggal (app.js) — diambil saat dipakai
const clamp=(v,a,b)=>v<a?a:v>b?b:v;

// ------------------------------------------------------------------ warna
const hx=n=>clamp(Math.round(n),0,255).toString(16).padStart(2,'0');
const mix=(c,to,k)=>{const n=parseInt(c.slice(1),16);return '#'+[n>>16&255,n>>8&255,n&255].map(v=>hx(v+(to-v)*k)).join('')};
const GRAYS=['#ffffff','#d1d4dc','#b2b5be','#9598a1','#787b86','#5d606b','#434651','#2a2e39','#131722','#000000'];
const BASE=['#f23645','#ff9800','#ffeb3b','#4caf50','#089981','#00bcd4','#2962ff','#673ab7','#9c27b0','#e91e63'];
const PAL=[GRAYS,...[.8,.6,.4,.2].map(k=>BASE.map(c=>mix(c,255,k))),BASE,...[.25,.5].map(k=>BASE.map(c=>mix(c,0,k)))];
const normHex=s=>{const m=String(s||'').trim().match(/^#?([0-9a-f]{3}|[0-9a-f]{6})$/i);if(!m)return null;let x=m[1].toLowerCase();if(x.length===3)x=x.replace(/./g,q=>q+q);return '#'+x};
// hex + kepekatan -> nilai tersimpan: #rrggbb bila penuh, rgba(...) bila transparan (renderer menerima keduanya)
const withA=(c,a)=>a==null||a>=0.995?c:CE.rgba(c,Math.round(clamp(a,0,1)*100)/100);
UI.PAL=PAL;UI.withA=withA;UI.normHex=normHex;
// warna terakhir dipakai (per pemilik, maks. 10) — ditambahkan saat pemilih ditutup dengan warna baru
const RK='tm.chart.colors.v1';
const recent={
  get(){const v=T.ls.get(CS.key(RK),[]);return Array.isArray(v)?v.map(normHex).filter(Boolean).slice(0,10):[]},
  add(c){c=normHex(c);if(c)T.ls.set(CS.key(RK),[c,...this.get().filter(x=>x!==c)].slice(0,10))},
};
UI.recent=recent;

// pemilih warna melayang. o: {c: warna awal, a: kepekatan awal 0..1 (null = tanpa slider), hi: di atas dialog,
//   onInput(hex, a) tiap perubahan (pratinjau), onDone(berubah) saat ditutup}. Klik tombol yang sama lagi = tutup.
UI.colorPop=(anchor,o)=>{
  const menu=MN();if(anchor&&menu.toggle(anchor))return null;
  let hex=normHex(CE.hexOf(o.c||'#2962ff'))||'#2962ff',a=o.a==null?null:clamp(+o.a||0,0,1),changed=false;
  const box=h('div',{class:'ca-menu cp-pop'+(o.hi?' cd-hi':'')});
  const prev=h('i',{class:'cp-prev'});
  const hexIn=h('input',{class:'in cp-hex',maxlength:'7',spellcheck:'false',autocomplete:'off',title:'Kode warna hex (Enter)'});
  const nat=h('input',{type:'color',tabindex:'-1'});
  const rng=a==null?null:h('input',{type:'range',min:'0',max:'100',step:'1',class:'cp-orng',title:'Kepekatan'});
  const rv=a==null?null:h('span',{class:'cp-rv'});
  const paint=()=>{
    for(const b of box.querySelectorAll('.cp-sw[data-c]'))b.classList.toggle('on',b.dataset.c===hex);
    prev.style.setProperty('--c',withA(hex,a));
    if(document.activeElement!==hexIn){hexIn.value=hex.slice(1).toUpperCase();hexIn.classList.remove('bad')}
    nat.value=hex;
    if(rng){const p=Math.round(a*100);rng.value=String(p);rv.textContent=p+'%';rng.style.setProperty('--c',hex)}
  };
  const emit=()=>{changed=true;paint();try{o.onInput(hex,a)}catch(e){console.error(e)}};
  const pick=c=>{c=normHex(c);if(!c)return false;if(c!==hex){hex=c;emit()}else paint();return true};
  const sw=c=>h('button',{type:'button',class:'cp-sw','data-c':c,title:c.toUpperCase(),style:{'--c':c},onclick:e=>{e.preventDefault();pick(c)}});
  const grid=h('div',{class:'cp-pal'});for(const row of PAL)for(const c of row)grid.append(sw(c));
  const add=h('label',{class:'cp-sw cp-add',title:'Warna kustom…'},'+',nat);
  nat.addEventListener('input',()=>pick(nat.value));
  hexIn.addEventListener('input',()=>{const v=hexIn.value.replace('#',''),c=normHex(v);hexIn.classList.toggle('bad',!!v&&!c);if(c&&v.length===6)pick(c)});
  hexIn.addEventListener('change',()=>{if(!pick(hexIn.value))hexIn.classList.add('bad')});
  if(rng)rng.addEventListener('input',()=>{a=clamp(+rng.value/100,0,1);emit()});
  box.append(grid,h('div',{class:'cp-rec'},h('span',{class:'cp-rl'},'Terakhir'),...recent.get().map(sw),add),
    h('div',{class:'cp-hexr'},prev,h('span',{class:'cp-hash'},'#'),hexIn));
  if(rng)box.append(h('div',{class:'cp-op'},h('span',null,'Kepekatan'),rng,rv));
  // tombol lain tidak diteruskan (shortcut chart/terminal tidak terpicu saat mengetik hex); Esc menutup pemilih saja
  box.addEventListener('keydown',e=>{
    if(e.key==='Escape'){if(!document.querySelector('.tm-modal')){e.stopPropagation();menu.close()}return}   // ada dialog: data.js menutup menunya
    if(e.key==='Enter'&&e.target===hexIn){e.preventDefault();if(!pick(hexIn.value))hexIn.classList.add('bad')}
    e.stopPropagation();
  });
  paint();
  menu.show(box,anchor||null,'down',anchor?null:(o.xy||[innerWidth/2-130,innerHeight/4]));
  const mo=new MutationObserver(()=>{if(box.isConnected)return;mo.disconnect();if(changed)recent.add(hex);try{if(o.onDone)o.onDone(changed)}catch(e){console.error(e)}});
  mo.observe(document.body,{childList:true});
  return box;
};

// tombol warna (kotak warna di atas pola papan catur = kelihatan transparansinya). get() -> warna tersimpan ('' = kosong),
// set(warna). o.alpha: true = kepekatan disimpan di warna (rgba) · {get,set} = kepekatan di kunci sendiri (fo / bgo) ·
// kosong = tanpa kepekatan. o.done(berubah) dipanggil saat pemilih ditutup. o.key -> atribut data-k.
UI.colorBtn=(get,set,o={})=>{
  const sep=!!o.alpha&&typeof o.alpha==='object';
  const b=h('button',{type:'button',class:'cp-cb'+(o.cls?' '+o.cls:''),title:o.title||'Warna','data-k':o.key||null},h('i'));
  const paint=()=>{const v=get();b.style.setProperty('--c',v?(sep?withA(CE.hexOf(v),o.alpha.get()):v):'transparent');b.classList.toggle('none',!v)};
  b.addEventListener('click',e=>{
    e.preventDefault();if(b.disabled)return;
    const v=get()||o.empty||'#2962ff';
    let lh=CE.hexOf(v),la=sep?o.alpha.get():o.alpha?CE.alphaOf(v):null;
    UI.colorPop(b,{c:v,a:la,hi:o.hi!=null?o.hi:!!b.closest('.tm-modal'),
      onInput:(hex,a)=>{
        if(sep){if(hex!==lh||!get())set(hex);if(a!==la)o.alpha.set(a)}
        else set(o.alpha?withA(hex,a):hex);
        lh=hex;la=a;paint();
      },
      onDone:ch=>{if(o.done)o.done(ch)}});
  });
  paint();b.paint=paint;return b;
};

// tombol tebal (kind 'w') / gaya garis (kind 'd') dengan gambar pratinjau + menu pilihan. o.opts = pilihan tebal (px)
const DASH=['','6 4','1.5 3.5','8 3 1.5 3'];
const lnSvg=(w,d)=>'<svg viewBox="0 0 40 12" preserveAspectRatio="none" fill="none"><path d="M2 6H38" stroke="currentColor" stroke-width="'+clamp(+w||1,1,8)+'"'+
  (DASH[d|0]?' stroke-dasharray="'+DASH[d|0]+'"':'')+'/></svg>';
UI.W_OPTS=[1,2,3,4,5,6,8];
UI.HL_OPTS=[4,6,8,10,14,20,28,40];
UI.D_OPTS=[[0,'Utuh'],[1,'Putus-putus'],[2,'Titik-titik'],[3,'Titik-garis']];
UI.lineBtn=(kind,get,set,o={})=>{
  const isW=kind==='w',pv=v=>isW?lnSvg(v,0):lnSvg(2,v);
  const b=h('button',{type:'button',class:'cp-lb','data-k':o.key||kind,title:o.title||(isW?'Tebal garis':'Gaya garis')});
  const paint=()=>{const v=get();b.innerHTML=pv(v)+(isW?'<b>'+(+v||1)+'</b>':'')+'<span class="cv">▾</span>'};
  b.addEventListener('click',e=>{
    e.preventDefault();if(b.disabled)return;const menu=MN();if(menu.toggle(b))return;
    const cur=String(get()),opts=isW?(o.opts||UI.W_OPTS).map(v=>[v,v+' px']):UI.D_OPTS;
    if(isW&&!opts.some(x=>String(x[0])===cur)&&+cur>0)opts.push([+cur,cur+' px']);   // nilai lama di luar daftar tetap terlihat
    const box=h('div',{class:'ca-menu cp-lm'+((o.hi!=null?o.hi:!!b.closest('.tm-modal'))?' cd-hi':'')});
    for(const [v,l] of opts)box.append(h('button',{type:'button',class:'ca-mi'+(String(v)===cur?' on':''),'data-v':String(v),
      onclick:()=>{menu.close();if(String(v)!==String(get()))set(v);paint()}},h('span',{class:'ck'},String(v)===cur?'✓':''),h('span',{class:'ic cp-lp',html:pv(v)}),h('span',{class:'l'},l)));
    menu.show(box,b,'down');
  });
  paint();b.paint=paint;return b;
};

// tombol segmen: opts [[nilai, label/SVG, judul]]
UI.seg=(opts,get,set,o={})=>{
  const box=h('div',{class:'cp-seg','data-k':o.key||null,role:'group'});
  const paint=()=>{const v=String(get());for(const b of box.children)b.classList.toggle('on',b.dataset.v===v)};
  for(const [v,l,t] of opts){const svg=typeof l==='string'&&l[0]==='<';
    box.append(h('button',{type:'button','data-v':String(v),title:t||null,html:svg?l:null,onclick:e=>{e.preventDefault();if(String(get())!==String(v))set(v);paint()}},svg?null:l))}
  paint();box.paint=paint;return box;
};

// ------------------------------------------------------------------ kontrol kecil dialog
const ck=(label,get,set,o={})=>{
  const i=h('input',{type:'checkbox'});i.checked=!!get();i.addEventListener('change',()=>set(i.checked));
  const l=h('label',{class:'cp-ck','data-k':o.key||null,title:o.title||null},i,label!=null&&label!==''?h('span',null,label):null);
  l.paint=()=>{i.checked=!!get()};return l;
};
const selIn=(opts,get,set,o={})=>{
  const s=h('select',{class:'cp-sel','data-k':o.key||null,title:o.title||null});
  for(const [v,l] of opts)s.append(h('option',{value:String(v)},l));
  const paint=()=>{
    const v=get(),cur=String(v);
    for(const x of s.querySelectorAll('option[data-x]'))x.remove();
    if(v!=null&&cur!==''&&!opts.some(q=>String(q[0])===cur))s.append(h('option',{value:cur,'data-x':''},cur+(o.unit||'')));   // nilai lama di luar daftar tetap tampil
    s.value=cur;
  };
  s.addEventListener('change',()=>{const raw=s.value,x=opts.find(q=>String(q[0])===raw);set(x?x[0]:(raw!==''&&isFinite(+raw)?+raw:raw))});
  paint();s.paint=paint;return s;
};
const numIn=(sp,get,set,o={})=>{
  const i=h('input',{type:'number',class:'in cp-num',min:sp.min,max:sp.max,step:sp.step||'any','data-k':o.key||null});
  const paint=()=>{if(document.activeElement!==i){const v=get();i.value=v!=null?String(v):'';i.classList.remove('bad')}};
  i.addEventListener('input',()=>{const v=+i.value,okv=i.value!==''&&isFinite(v)&&(sp.min==null||v>=sp.min)&&(sp.max==null||v<=sp.max);
    i.classList.toggle('bad',!okv);if(okv)set(v)});
  paint();i.paint=paint;return i;
};
const rangeIn=(get,set,o={})=>{                              // kepekatan 0..1 sebagai 0..100%
  const r=h('input',{type:'range',min:'0',max:'100',step:'1',class:'cp-orng','data-k':o.key||null}),v=h('span',{class:'cp-rv'});
  const paint=()=>{const p=Math.round(clamp(+get()||0,0,1)*100);r.value=String(p);v.textContent=p+'%'};
  r.addEventListener('input',()=>{set(clamp(+r.value/100,0,1));v.textContent=r.value+'%'});
  const w=h('span',{class:'cp-rg'},r,v);paint();w.paint=paint;return w;
};
const I=p=>'<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="square">'+p+'</svg>';
const AH=[['l',I('<path d="M2 3.5h12M2 7h7M2 10.5h12M2 14h7"/>'),'Rata kiri'],['c',I('<path d="M2 3.5h12M4.5 7h7M2 10.5h12M4.5 14h7"/>'),'Rata tengah'],
  ['r',I('<path d="M2 3.5h12M7 7h7M2 10.5h12M7 14h7"/>'),'Rata kanan']];
const AV=[['t',I('<path d="M2 2h12M5 5.5h6M5 8.5h6"/>'),'Atas'],['m',I('<path d="M5 5h6M2 8h12M5 11h6"/>'),'Tengah'],['b',I('<path d="M5 7.5h6M5 10.5h6M2 14h12"/>'),'Bawah']];
const END=[[false,'Normal','Ujung biasa'],[true,I('<path d="M2 8h12M9.5 4l4.5 4-4.5 4"/>'),'Panah']];
const ENDL=[[false,'Normal','Ujung biasa'],[true,I('<path d="M2 8h12M6.5 4L2 8l4.5 4"/>'),'Panah']];
// kelompok timeframe untuk tab Visibilitas (urutan CE.TF_ORDER)
const tfGroups=()=>{
  const name=tf=>tf==='MN'?'Bulan':tf[0]==='M'?'Menit':tf[0]==='H'?'Jam':tf[0]==='D'?'Hari':tf[0]==='W'?'Minggu':'Lainnya';
  const g=[];for(const tf of CE.TF_ORDER){const n=name(tf);let x=g.find(y=>y[0]===n);if(!x)g.push(x=[n,[]]);x[1].push(tf)}return g;
};
const TXT_KEYS=['txt','tc','fs','b','it','tah','tav','bgon','bg','bgo','bdon','bdc','show'];
const TABS=[['style','Gaya'],['text','Teks'],['coord','Koordinat'],['vis','Visibilitas']];
const OLD_TAB=['style','coord','vis'];                       // indeks tab versi lama (0 Gaya · 1 Koordinat · 2 Visibilitas)
const BOOL_L={mp:'Titik tengah',pl:'Label harga',pr:'Label harga di sumbu',bd:'Pita ±1σ / ±2σ',cl:'Bentuk tertutup',show:'Selalu tampilkan teks',
  ang:'Tampilkan sudut',ah:'Panah di ujung'};

// ------------------------------------------------------------------ dialog pengaturan gambar
CT.openProps=(D,layer,tab)=>{
  document.querySelectorAll('.tm-modal.ct-props').forEach(x=>x.remove());
  const tl=CT.TOOLS[D.tool];if(!tl)return null;
  MN().close();
  const c=layer.c,store=layer.store,before=CS.clone(CS.pack(D));
  const props=(tl.props||['c','w','d']).filter(k=>PROPS[k]),has=k=>props.includes(k);
  const txtTab=has('txt'),lvTool=has('lv')||has('lbl');
  let S=Object.assign({},tl.def,D.s);
  let reg=[],shown=false;                                    // kontrol terdaftar: [elemen, segarkan(), aktif?()]
  const val=(k,fb)=>{const v=S[k];if(v!=null)return v;const d=PROPS[k]&&PROPS[k].d;return d!==undefined?d:fb};
  const live=()=>{D.s=Object.assign({},D.s);store.touch(D)};
  const refresh=()=>{
    if(shown)reg=reg.filter(r=>r[0].isConnected);
    for(const [el,p,on] of reg){
      if(p)try{p()}catch(e){console.error(e)}
      if(on){const off=!on();el.classList.toggle('cp-off',off);for(const x of [el,...el.querySelectorAll('input,button,select')])if('disabled' in x)x.disabled=off}
    }
  };
  const set=(k,v)=>{D.s=Object.assign({},D.s,{[k]:v});S[k]=v;live();refresh()};
  const P=x=>{if(x&&x.paint)reg.push([x,x.paint,null]);return x};          // disegarkan setelah setiap perubahan
  const dep=(el,on)=>{reg.push([el,null,on]);return el};                  // aktif hanya bila on() (mis. sub-opsi statistik)
  const lab=k=>(PROPS[k]&&PROPS[k].l)||k;
  // warna turunan (belum pernah diatur -> ikut warna lain, sama seperti renderer di tooldefs.js)
  const CG={tc:()=>S.tc||S.c||'#e6ecf5',mc:()=>S.mc||S.c,oc:()=>S.oc||S.c||'#8a94a6',bdc:()=>S.bdc||S.tc||'#e6ecf5',tlc:()=>S.tlc||'#8a94a6',f:()=>S.f||S.c};
  const opa=(k,fb)=>({get:()=>clamp(S[k]!=null&&isFinite(+S[k])?+S[k]:fb,0,1),set:v=>set(k,v)});
  const colB=(k,o={})=>P(UI.colorBtn(o.get||CG[k]||(()=>S[k]),o.set||(v=>set(k,v)),{title:o.title||lab(k),alpha:o.alpha===undefined?true:o.alpha,key:k,hi:true}));
  const wB=(k,o={})=>P(UI.lineBtn('w',()=>val(k,1),v=>set(k,v),{key:k,title:o.title||lab(k),opts:o.opts,hi:true}));
  const dB=(k,o={})=>P(UI.lineBtn('d',()=>val(k,0),v=>set(k,v),{key:k,title:o.title||lab(k),hi:true}));
  const segB=(k,opts,fb)=>P(UI.seg(opts||PROPS[k].o,()=>val(k,fb),v=>set(k,v),{key:k}));
  const ckB=(k,label)=>P(ck(label==null?lab(k):label,()=>!!val(k,false),v=>set(k,v),{key:k}));
  const selB=(k,fb,opts)=>P(selIn(opts||PROPS[k].o,()=>val(k,fb),v=>set(k,v),{key:k,title:lab(k),unit:k==='fs'||k==='lfs'?' px':''}));
  const numB=k=>P(numIn(PROPS[k],()=>val(k),v=>set(k,v),{key:k}));
  const rngB=(k,fb)=>P(rangeIn(()=>val(k,fb),v=>set(k,v),{key:k}));
  const tog=(k,txt,title)=>{const b=h('button',{type:'button',class:'cp-tg cp-'+k,'data-k':k,title},txt);
    b.paint=()=>b.classList.toggle('on',!!val(k,false));b.addEventListener('click',e=>{e.preventDefault();set(k,!val(k,false))});b.paint();return P(b)};
  const row=(label,...ctl)=>h('div',{class:'ct-row cp-r'},typeof label==='string'?h('span',{class:'cp-l'},label):label,h('div',{class:'cp-c'},...ctl));
  const row1=el=>h('div',{class:'ct-row cp-r cp-r1'},el);
  const sec=t=>h('div',{class:'cp-sec'},t);
  const used=new Set();
  const take=(...ks)=>{const r=[];for(const k of ks)if(has(k)&&!used.has(k)){used.add(k);r.push(k)}return r};

  // --- grid level dua kolom: [✓ tampil] [nilai] [warna] [×]
  const lvGrid=()=>{
    const box=h('div',{class:'ct-row ct-rowc cp-lvg'});
    const upd=(i,o)=>{const a=(S.lv||[]).map(x=>Object.assign({},x));if(!a[i])return;Object.assign(a[i],o);set('lv',a);
      const cell=box.querySelectorAll('.cp-lv')[i];if(cell&&'on' in o)cell.classList.toggle('off',o.on===false)};
    const draw=()=>{
      box.replaceChildren();const g=h('div',{class:'cp-lvs'});
      (S.lv||[]).forEach((L,i)=>{
        const on=h('input',{type:'checkbox',title:'Tampilkan level'});on.checked=L.on!==false;on.addEventListener('change',()=>upd(i,{on:on.checked}));
        const v=h('input',{class:'in cp-lvv',type:'number',step:'any',value:String(L.v),title:'Nilai level'});
        v.addEventListener('change',()=>{const x=+v.value;if(v.value!==''&&isFinite(x)){v.classList.remove('bad');upd(i,{v:x})}else v.classList.add('bad')});
        const cb=dep(P(UI.colorBtn(()=>((S.lv||[])[i]||{}).c||'#8a94a6',cc=>upd(i,{c:cc}),{title:'Warna level',alpha:true,hi:true,key:'lv'})),()=>!S.one);
        const x=h('button',{type:'button',class:'cp-x',title:'Hapus level',onclick:e=>{e.preventDefault();const a=(S.lv||[]).slice();a.splice(i,1);set('lv',a);draw()}},'×');
        g.append(h('div',{class:'cp-lv'+(L.on===false?' off':'')},on,v,cb,x));
      });
      box.append(h('span',{class:'cp-l'},'Level'),g,h('div',{class:'cp-lva'},
        h('button',{type:'button',class:'btn sm',onclick:e=>{e.preventDefault();const a=(S.lv||[]).slice(),l=a[a.length-1];
          a.push({v:l?Math.round((+l.v+0.5)*1000)/1000:1,c:'#9c27b0',on:true});set('lv',a);draw()}},'+ Tambah level'),
        h('button',{type:'button',class:'btn sm',title:'Urutkan level dari nilai terkecil',onclick:e=>{e.preventDefault();set('lv',(S.lv||[]).slice().sort((p,q)=>p.v-q.v));draw()}},'Urutkan')));
      if(shown)refresh();
    };
    draw();return box;
  };
  const emoGrid=()=>{
    const g=h('div',{class:'ct-emo cp-emo'});
    const paint=()=>{for(const b of g.children)b.classList.toggle('on',b.textContent===S.em)};
    for(const em of CT.EMOJI)g.append(h('button',{type:'button',onclick:e=>{e.preventDefault();set('em',em)}},em));
    g.paint=paint;paint();return P(g);
  };
  const generic=k=>{
    const sp=PROPS[k];
    if(sp.t==='color')return row(sp.l,colB(k));
    if(sp.t==='bool')return row1(ckB(k));
    if(sp.t==='sel')return row(sp.l,selB(k));
    if(sp.t==='range')return row(sp.l,rngB(k,0.2));
    if(sp.t==='num')return row(sp.l,numB(k));
    if(sp.t==='w')return row(sp.l,wB(k));
    if(sp.t==='d')return row(sp.l,dB(k));
    return row(sp.l,h('span',{class:'mut'},'—'));
  };

  // --- tab Gaya (urutan seperti TradingView)
  const buildStyle=()=>{
    used.clear();if(txtTab)for(const k of TXT_KEYS)if(has(k))used.add(k);
    const out=[];
    if(take('tl').length){                                                           // garis tren Fibonacci
      const r=row(ckB('tl','Garis tren'),...take('tlc').map(k=>colB(k)),...take('tlw').map(k=>wB(k)),...take('tld').map(k=>dB(k)));
      dep(r.lastChild,()=>!!S.tl);out.push(r);
    }
    {const ks=take('c','w','d');                                                     // garis utama
      if(ks.length){
        const hl=D.tool==='hl',ctl=[];
        if(ks.includes('c'))ctl.push(colB('c',{alpha:hl?(used.add('fo'),opa('fo',0.35)):true}));
        if(ks.includes('w'))ctl.push(wB('w',{opts:hl?UI.HL_OPTS:null}));
        if(ks.includes('d'))ctl.push(dB('d'));
        out.push(row(ks.includes('c')?(ks.length>1?'Garis':'Warna'):(has('lv')?'Garis level':'Garis'),...ctl));
      }}
    if(take('mid').length){                                                          // garis tengah channel
      const r=row(ckB('mid','Garis tengah'),...take('mc').map(k=>colB(k)),...take('mw').map(k=>wB(k)),...take('md').map(k=>dB(k)));
      dep(r.lastChild,()=>!!S.mid);out.push(r);
    }
    for(const k of take('al','ar'))out.push(row(k==='al'?'Ujung kiri':'Ujung kanan',P(UI.seg(k==='al'?ENDL:END,()=>!!S[k],v=>set(k,v),{key:k}))));
    {const ks=take('el','er');if(ks.length)out.push(row('Perpanjang',...ks.map(k=>ckB(k,k==='el'?'Kiri':'Kanan'))))}
    for(const k of take('rev'))out.push(row1(ckB(k,'Balik arah level')));
    if(lvTool){                                                                      // label level
      const pr=take('pr'),lb=take('lbl'),pc=take('pct'),ctl=[];
      if(pr.length)ctl.push(ckB('pr','Harga'));
      if(lb.length)ctl.push(ckB('lbl','Level'));
      if(pc.length){const s=segB('pct',[[false,'0.618','Nilai level berupa angka'],[true,'61.8%','Nilai level berupa persen']],false);if(lb.length)dep(s,()=>!!S.lbl);ctl.push(s)}
      if(ctl.length)out.push(row('Label',...ctl));
      const lp=take('lp','lpv');
      if(lp.length){const r=row('Posisi label',...lp.map(k=>segB(k,k==='lp'?AH:AV)));dep(r.lastChild,()=>!!(S.lbl||S.pr));out.push(r)}
      for(const k of take('lfs'))out.push(row('Ukuran label',selB(k,11)));
    }
    if(take('fill').length){                                                         // latar antar level
      const r=row(ckB('fill','Latar'),...take('fo').map(k=>rngB(k,0.07)));dep(r.lastChild,()=>!!S.fill);out.push(r);
    }else if(has('f')&&!used.has('f')){                                              // latar bentuk
      take('f');take('fo');const on=take('fon').length>0;
      const cb=colB('f',{alpha:opa('fo',0.15)});
      const r=row(on?ckB('fon','Latar'):'Latar',cb);if(on)dep(r.lastChild,()=>S.fon!==false);out.push(r);
    }
    if(take('lv').length)out.push(lvGrid());
    if(take('one').length){const r=row(ckB('one','Satu warna'),...take('oc').map(k=>colB(k)));dep(r.lastChild,()=>!!S.one);out.push(r)}
    {const ks=take('cu','cd');if(ks.length)out.push(row(has('acc')?'Profit / rugi':'Naik / turun',...ks.map(k=>colB(k,{alpha:false,title:has('acc')?(k==='cu'?'Warna profit':'Warna rugi'):(k==='cu'?'Warna naik':'Warna turun')}))))}
    for(const k of take('fo'))out.push(row(has('cu')?'Kepekatan latar':lab(k),rngB(k,0.2)));
    for(const k of take('mp','pl','pr','bd','cl','show','ang','ah'))out.push(row1(ckB(k,BOOL_L[k])));
    for(const k of take('dev','rows','va','acc','risk'))out.push(row(lab(k),numB(k)));
    for(const k of take('src','mode'))out.push(row(lab(k),selB(k)));
    if(take('em').length)out.push(h('div',{class:'ct-row ct-rowc cp-rc'},h('span',{class:'cp-l'},'Emoji'),emoGrid()));
    {const ks=take('tc','fs','lfs','b','it');                                         // gaya teks label (alat tanpa tab Teks)
      if(ks.length){const ctl=[];
        if(ks.includes('tc'))ctl.push(colB('tc'));
        if(ks.includes('fs'))ctl.push(selB('fs',12));
        if(ks.includes('lfs'))ctl.push(selB('lfs',11));
        if(ks.includes('b'))ctl.push(tog('b','B','Huruf tebal'));
        if(ks.includes('it'))ctl.push(tog('it','I','Miring'));
        out.push(row(D.tool==='emoji'?'Ukuran':ks.includes('lfs')&&!ks.includes('fs')?'Label':'Teks',...ctl));
      }}
    if(take('st').length){                                                           // statistik garis
      out.push(sec('Statistik'),row1(ckB('st','Tampilkan statistik')));
      const ks=take('stP','stC','stB','stT','stA');
      if(ks.length){const r=row('Isi',h('div',{class:'cp-cks'},...ks.map(k=>ckB(k))));dep(r.lastChild,()=>!!S.st);out.push(r)}
      for(const k of take('stp')){const r=row('Posisi',segB(k,AH));dep(r.lastChild,()=>!!S.st);out.push(r)}
      for(const k of take('sta')){const r=row1(ckB(k,'Selalu tampilkan (tanpa dipilih / disorot)'));dep(r,()=>!!S.st);out.push(r)}
    }
    for(const k of props)if(!used.has(k)){used.add(k);out.push(generic(k))}           // opsi lain (alat baru) tetap bisa diatur
    return out;
  };

  // --- tab Teks: isi + gaya + perataan + latar + bingkai (isi teks tidak ikut "setelan terakhir")
  const ta=txtTab?h('textarea',{class:'ct-ta cp-ta',rows:'4',maxlength:'4000',placeholder:'Tulis teks…'}):null;
  if(ta){
    ta.value=D.txt||'';
    ta.addEventListener('input',()=>{D.txt=ta.value;live()});
    ta.addEventListener('keydown',e=>{if(e.key==='Escape')return;if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();ok();return}e.stopPropagation()});
  }
  const buildText=()=>{
    const out=[],g=[];
    if(has('tc'))g.push(colB('tc'));
    if(has('fs'))g.push(selB('fs',12));
    if(has('b'))g.push(tog('b','B','Huruf tebal'));
    if(has('it'))g.push(tog('it','I','Miring'));
    if(g.length)out.push(row('Gaya teks',...g));
    out.push(h('div',{class:'cp-taw'},ta));
    if(has('tah')||has('tav')){const g2=[];if(has('tah'))g2.push(segB('tah',AH));if(has('tav'))g2.push(segB('tav',AV));out.push(row('Perataan',...g2))}
    if(has('bg')){
      const on=()=>S.bgon!==false&&!!S.bg;
      const k=P(ck('Latar',on,v=>{if(v){if(!S.bg)set('bg','#1e2738');set('bgon',true)}else set('bgon',false)},{key:'bgon'}));
      const r=row(k,colB('bg',{alpha:opa('bgo',0.85),get:()=>S.bg||''}));dep(r.lastChild,on);out.push(r);
    }
    if(has('bdon')){const r=row(ckB('bdon','Bingkai'),...(has('bdc')?[colB('bdc')]:[]));dep(r.lastChild,()=>!!S.bdon);out.push(r)}
    if(has('show'))out.push(row1(ckB('show','Selalu tampilkan teks')));
    return out;
  };

  // --- tab Koordinat (harga & waktu tiap titik, presisi data)
  const buildCoord=()=>{
    if(tl.scr)return [h('div',{class:'mut cp-note'},'Teks ini menempel pada posisi layar chart (bukan harga/waktu).')];
    return D.pts.map((q,i)=>{
      const pIn=h('input',{class:'in',type:'number',step:'any',value:CE.fmtPrice(q.p,c.prec),'data-i':String(i),'data-k':'p'});
      const tIn=h('input',{class:'in',value:CE.fmtDate(q.t,c.th.tz),title:'Format: DD Mon YYYY HH:MM (zona waktu chart)','data-i':String(i),'data-k':'t'});
      pIn.addEventListener('input',()=>{const v=+pIn.value,okv=pIn.value!==''&&isFinite(v);pIn.classList.toggle('bad',!okv);if(okv){D.pts[i]={t:D.pts[i].t,p:v};live()}});
      tIn.addEventListener('change',()=>{const t=CT.parseDate(tIn.value,c.th.tz);tIn.classList.toggle('bad',t==null);if(t!=null){D.pts[i]={t,p:D.pts[i].p};live()}});
      return h('div',{class:'ct-row cp-r'},h('span',{class:'cp-l'},'Titik '+(i+1)),
        h('div',{class:'cp-c ct-xy'},h('label',{class:'cp-in'},h('small',null,'Harga'),pIn),h('label',{class:'cp-in'},h('small',null,'Waktu'),tIn)));
    });
  };

  // --- tab Visibilitas: centang = gambar DITAMPILKAN di timeframe itu
  const buildVis=()=>{
    const hidden=new Set(D.tfh||[]),cur=c.tf,ord=CE.TF_ORDER,ci=ord.indexOf(cur),L=tf=>CE.TF_LABEL[tf]||tf,rows=[];
    const warn=h('div',{class:'cp-note cp-warn'});
    const paint=()=>{
      for(const r of rows){const n=r.tfs.filter(tf=>!hidden.has(tf)).length;r.all.checked=n===r.tfs.length;r.all.indeterminate=n>0&&n<r.tfs.length;
        r.tfs.forEach((tf,i)=>{r.box[i].checked=!hidden.has(tf)})}
      const off=hidden.has(cur);warn.textContent=off?'Gambar ini tidak tampil di timeframe chart saat ini ('+L(cur)+').':'';warn.style.display=off?'':'none';
    };
    const save=()=>{const a=ord.filter(tf=>hidden.has(tf));if(a.length)D.tfh=a;else delete D.tfh;live();paint()};
    const out=[h('div',{class:'mut cp-note'},'Centang timeframe tempat gambar ini DITAMPILKAN.')];
    for(const [name,tfs] of tfGroups()){
      const all=h('input',{type:'checkbox'});
      all.addEventListener('change',()=>{for(const tf of tfs)if(all.checked)hidden.delete(tf);else hidden.add(tf);save()});
      const box=[],chips=tfs.map(tf=>{const i=h('input',{type:'checkbox','data-tf':tf});box.push(i);
        i.addEventListener('change',()=>{if(i.checked)hidden.delete(tf);else hidden.add(tf);save()});
        return h('label',{class:'cp-tf'+(tf===cur?' cur':''),title:tf===cur?'Timeframe chart saat ini':null},i,h('span',null,L(tf)))});
      rows.push({all,tfs,box});
      out.push(h('div',{class:'ct-row cp-r cp-vg'},h('label',{class:'cp-ck'},all,h('span',null,name)),h('div',{class:'cp-c cp-tfs'},...chips)));
    }
    const qb=(label,title,fn)=>h('button',{type:'button',class:'btn sm',title,onclick:e=>{e.preventDefault();hidden.clear();fn();save()}},label);
    out.push(h('div',{class:'cp-vq'},qb('Semua','Tampilkan di semua timeframe',()=>{}),
      ...(ci<0?[]:[qb('Hanya '+L(cur),'Hanya di timeframe chart saat ini',()=>ord.forEach(tf=>{if(tf!==cur)hidden.add(tf)})),
        qb(L(cur)+' ke atas','Timeframe ini dan yang lebih besar',()=>ord.forEach((tf,i)=>{if(i<ci)hidden.add(tf)})),
        qb(L(cur)+' ke bawah','Timeframe ini dan yang lebih kecil',()=>ord.forEach((tf,i)=>{if(i>ci)hidden.add(tf)}))])),warn);
    paint();return out;
  };

  // --- susun tab
  const pane={},ids=[];
  const styleRows=buildStyle();
  if(styleRows.length){pane.style=h('div',{class:'ct-tab cp-tab','data-tab':'style'},...styleRows);ids.push('style')}
  if(txtTab){pane.text=h('div',{class:'ct-tab cp-tab','data-tab':'text'},...buildText());ids.push('text')}
  if(!tl.free){pane.coord=h('div',{class:'ct-tab cp-tab','data-tab':'coord'},...buildCoord());ids.push('coord')}   // kuas/stabilo: ratusan titik bebas
  pane.vis=h('div',{class:'ct-tab cp-tab','data-tab':'vis'},...buildVis());ids.push('vis');
  let cur=tab!=null&&/^\d+$/.test(String(tab))?OLD_TAB[+tab]:tab;if(!ids.includes(cur))cur=ids[0];
  const show=id=>{cur=id;for(const k of ids)pane[k].style.display=k===id?'':'none';if(id==='text'&&ta)setTimeout(()=>{if(ta.isConnected)ta.focus()},20)};
  const bar=T.tabs(TABS.filter(t=>ids.includes(t[0])).map(([id,label])=>({id,label})),cur,show,'sm cp-tabs');

  // template dipakai di dialog ini: pratinjau langsung (OK menyimpan, Batal/Esc mengembalikan gaya semula)
  const applyStyle=(st,tfh)=>{
    D.s=CS.clone(st||{});if(tfh&&tfh.length)D.tfh=tfh.slice();else delete D.tfh;S=Object.assign({},tl.def,D.s);
    reg=[];
    if(pane.style)pane.style.replaceChildren(...buildStyle());
    if(pane.text)pane.text.replaceChildren(...buildText());
    pane.vis.replaceChildren(...buildVis());
    live();refresh();
  };
  let done=false;
  const ok=()=>{
    if(done)return;
    const a=document.activeElement;if(a&&m.wrap.contains(a)&&a.blur)a.blur();   // isian yang belum "change" (Enter) ikut tersimpan
    done=true;store.commit(D,before);m.close();
  };
  const cancel=()=>{
    if(done)return;done=true;
    Object.assign(D,CS.clone(before));for(const k of ['s','tfh','txt'])if(before[k]===undefined)delete D[k];
    store.touch(D);
  };
  const tplBtn=h('button',{type:'button',class:'btn ct-tplb',title:'Template '+(tl.label||D.tool)+': simpan setelan ini, pakai template tersimpan, jadikan bawaan, kelola',
    onclick:()=>{if(CT.tplMenu)CT.tplMenu(tplBtn,D,{apply:applyStyle,inDialog:true,tf:c.tf})}},h('span',{class:'ic',html:CT.ICON.tpl||''}),'Template',h('span',{class:'cv'},'▾'));
  const body=h('div',{class:'ct-dlg ct-pdlg cp-dlg'},bar,...ids.map(k=>pane[k]),
    h('div',{class:'ct-dact'},tplBtn,h('span',{style:{flex:1}}),h('button',{type:'button',class:'btn',onclick:()=>m.close()},'Batal'),
      h('button',{type:'button',class:'btn on',onclick:()=>ok()},'OK')));
  show(cur);
  const m=T.modal((tl.label||D.tool).toUpperCase(),body,'ct-props');
  shown=true;refresh();
  // ditutup tanpa OK (tombol ×, Esc, klik latar, Batal) -> pratinjau dikembalikan; pemilih warna/garis yang terbuka ikut ditutup
  const mo=new MutationObserver(()=>{if(m.wrap.isConnected)return;mo.disconnect();cancel();
    if(document.querySelector('.ca-pop.cp-pop.cd-hi,.ca-pop.cp-lm.cd-hi'))MN().close()});
  mo.observe(document.body,{childList:true});
  // Enter = OK (kecuali di kotak teks / tombol / pilihan); Esc = batal; tombol lain tidak memicu shortcut chart/terminal
  m.wrap.addEventListener('keydown',e=>{
    if(e.key==='Escape')return;
    const tg=e.target&&e.target.tagName;
    if(e.key==='Enter'&&!e.isComposing&&tg!=='TEXTAREA'&&tg!=='BUTTON'&&tg!=='SELECT'){e.preventDefault();ok()}
    e.stopPropagation();
  });
  return m;
};
})();
