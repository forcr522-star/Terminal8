(function(){
'use strict';
// PETA SISTEM (menu THINKING) — diagram dinamika sistem: SEMUA sumber berita (titik), host data, modul, tahap fungsi, endpoint,
// menu, job latar, tabel, dan agent. Topologi dibaca server dari KODE NYATA (/api/thinking/graph), bukan gambar tetap.
// Arus = kejadian nyata (/api/thinking/flow): sumber yang diperiksa / menerbitkan memancarkan partikel dari TITIKNYA sendiri,
// melewati tahap yang benar-benar dilalui (penjadwal -> GET -> parser -> saringan -> klasifikasi -> feed -> stream -> browser).
// Tata letak: 7 jalur arus (kiri -> kanan di layar mendatar, atas -> bawah di layar tegak); urutan simpul dalam klaster diatur
// barycenter supaya kabel tidak kusut; kabel antar-klaster dibundel lewat "port" klaster (rapi seperti harness).
// Kanvas 2 lapis: STATIS (klaster, kabel, simpul, titik) digambar ulang hanya saat tampilan berubah; ARUS (partikel) tiap frame.
const CAT={src:'#f5a524',host:'#8da2b8',ing:'#38d0f0',job:'#ff8a3d',data:'#34d399',ana:'#a78bfa',liq:'#2dd4bf',agent:'#f472b6',
  api:'#60a5fa',rt:'#ff5c78',ui:'#e2e8f0',store:'#f5c542',sys:'#94a3b8'};
const GROUP={OFF:'#fbbf24',WIRE:'#fb923c',MKT:'#f5a524',FX:'#fde047',CMD:'#f97316',CRY:'#c084fc',GEO:'#f87171',TEC:'#22d3ee',SUP:'#2dd4bf',
  CYB:'#a3e635',RES:'#93c5fd',PR:'#e879f9',ID:'#fb7185',RGN:'#fdba74',AGG:'#a78bfa',SOC:'#818cf8'};
const KINDC={rss:'#f5a524',gnews:'#a78bfa',bing:'#c084fc',tg:'#38bdf8',bsky:'#818cf8'};
const EDGEC={pipe:CAT.ing,cable:CAT.agent,net:CAT.host,rw:CAT.store,rd:CAT.store,use:CAT.api,comp:CAT.ui,ui:CAT.ui,rt:CAT.rt,job:CAT.job,
  read:CAT.agent,eng:CAT.api,own:CAT.api};
const EDGEA={pipe:.62,cable:.7,net:.2,imp:.22,sink:.2,call:.24,rw:.32,rd:.26,use:.28,comp:.3,ui:.36,rt:.5,job:.34,read:.42,eng:.5,own:.4};
const FLOWC={p0:'#2fe0a5',p1:'#f5b544',p2:'#6f8fb0',p3:'#6f8fb0',p4:'#ff5c78',p5:'#ff9f43',b:'#a5b4fc',h:'#34d399',hx:'#ff5c78',
  e:'#60a5fa',w:'#f5c542',s:'#46d9ff',n:'#ff5c78',req:'#f59e0b',del:'#38bdf8'};
const KIND_TXT={mod:'MODUL',stage:'TAHAP FUNGSI',ep:'ENDPOINT API',view:'MENU / TAMPILAN',job:'JOB LATAR',table:'TABEL DATABASE',agent:'AGENT',
  host:'HOST DATA',user:'PENGGUNA',hub:'GERBANG SUMBER'};
const MONO='"IBM Plex Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace';
let DISP='"Chakra Petch","IBM Plex Sans Condensed","Arial Narrow",system-ui,sans-serif';   // diganti var(--disp) tema saat peta dibuat
// ukuran dunia (unit = px pada zoom 1)
// Jarak lega antar-klaster (CGAP) & antar-jalur (LGAP): koridor & celah cukup lebar supaya kabel terurai, tidak bertumpuk.
const ROW=20,LBL=11,TITLE=34,CGAP=100,LGAP=280,COLMIN=60,COLMAX=300,DSP=7.6,DOTR=2.7;
const PADF0=28,PADF1=120,PADC=100;  // tepi dunia: awal arus, akhir arus (busur jalur terakhir), sisi silang (koridor atas/bawah)
const CSP=5,BSP=4;                // jarak antar-kabel dalam koridor & antar-busur sejalur (unit dunia)
const LAG=1350;                      // ms: arus diputar ulang sesuai jarak waktu aslinya (tertinggal ±1 interval polling)
const MAXP=520;                      // partikel serentak maksimum

const mctx=document.createElement('canvas').getContext('2d');
const wcache=new Map();
function tw(s,font){const k=font+'|'+s;let v=wcache.get(k);if(v==null){mctx.font=font;v=mctx.measureText(s).width;wcache.set(k,v)}return v}
const hexA=(hex,a)=>{const n=parseInt(hex.slice(1),16);return `rgba(${n>>16&255},${n>>8&255},${n&255},${a})`};
// warna teks simpul = warna klasternya dicerahkan (gaya diagram dinamika sistem: tiap kelompok satu warna)
const tint=(hex,t)=>{const n=parseInt(hex.slice(1),16),f=v=>Math.round(v+(255-v)*t);return `rgb(${f(n>>16&255)},${f(n>>8&255)},${f(n&255)})`};
const clamp=(v,a,b)=>v<a?a:v>b?b:v;
const nf=v=>v==null||isNaN(v)?'—':Number(v).toLocaleString('id-ID');

// ---------------------------------------------------------------------------------------------------- geometri kurva
function cubicPts(x0,y0,x1,y1,x2,y2,x3,y3,n,out){
  for(let i=out.length?1:0;i<=n;i++){const t=i/n,u=1-t;
    out.push(u*u*u*x0+3*u*u*t*x1+3*u*t*t*x2+t*t*t*x3,u*u*u*y0+3*u*u*t*y1+3*u*t*t*y2+t*t*t*y3)}
  return out;
}
// Catmull-Rom melewati titik P (kabel dibundel lewat port klaster), dikonversi ke kubik
function splinePts(P,n){
  const out=[];
  for(let i=0;i<P.length-1;i++){
    const p0=P[Math.max(0,i-1)],p1=P[i],p2=P[i+1],p3=P[Math.min(P.length-1,i+2)];
    cubicPts(p1[0],p1[1],p1[0]+(p2[0]-p0[0])/6,p1[1]+(p2[1]-p0[1])/6,p2[0]-(p3[0]-p1[0])/6,p2[1]-(p3[1]-p1[1])/6,p2[0],p2[1],n,out);
  }
  return out;
}
function mkPath(pts){
  const n=pts.length/2,cum=new Float32Array(n);let L=0;
  for(let i=1;i<n;i++){L+=Math.hypot(pts[2*i]-pts[2*i-2],pts[2*i+1]-pts[2*i-1]);cum[i]=L}
  return {pts:Float32Array.from(pts),cum,len:L};
}
function at(P,d,o){
  const c=P.cum,n=c.length;
  if(d<=0){o[0]=P.pts[0];o[1]=P.pts[1];return o}
  if(d>=P.len){o[0]=P.pts[2*n-2];o[1]=P.pts[2*n-1];return o}
  let lo=0,hi=n-1;while(hi-lo>1){const m=(lo+hi)>>1;if(c[m]<d)lo=m;else hi=m}
  const f=(d-c[lo])/((c[hi]-c[lo])||1);
  o[0]=P.pts[2*lo]+(P.pts[2*hi]-P.pts[2*lo])*f;o[1]=P.pts[2*lo+1]+(P.pts[2*hi+1]-P.pts[2*lo+1])*f;return o;
}

// ---------------------------------------------------------------------------------------------------- komponen
T.SystemMap=function(host,opt){
  opt=opt||{};
  try{const v=getComputedStyle(document.documentElement).getPropertyValue('--disp').trim();if(v)DISP=v}catch(e){}
  const admin=!!opt.admin;
  const base=document.createElement('canvas'),fx=document.createElement('canvas'),tip=document.createElement('div');
  base.className='sm-base';fx.className='sm-fx';tip.className='sm-tip';tip.hidden=true;
  host.append(base,fx,tip);
  const bc=base.getContext('2d'),fc=fx.getContext('2d');
  let G=null,M=null;                       // graf dari server, dunia hasil tata letak
  let cw=0,chh=0,dpr=1;
  const V={s:1,tx:0,ty:0};let fitS=1;
  let dirty=true,raf=0,alive=true;
  let hover=null,pinned=null;              // {t:'n',i} | {t:'d',i}
  const parts=[],links=[],flashes=[],queue=[];
  const dotStat=new Map();                 // indeks sumber -> {n, nw, t}
  const rate=[];let launched=0,events=0,lastSpawn=null;
  let status={dead:new Set(),fail:new Set(),hosts:new Set(),key:''};
  const agentSt={};let badges={};const bsrc={};   // lencana: kunci (G.alias) -> teks; badges = id simpul -> teks
  const KT=admin?KIND_TXT:Object.assign({},KIND_TXT,{ep:'LAYANAN DATA',table:'TABEL DATA'});
  function mapBadges(){const A=(G&&G.alias)||{};badges={};Object.entries(bsrc).forEach(([k,v])=>{badges[A[k]||k]=v})}
  const seenPulse=new Set();

  // ------------------------------------------------------------------------------------------------ tata letak
  function layout(orient,aspect){
    const nodes=G.nodes.map((n,i)=>Object.assign({i,x:0,y:0,w:0,h:16,cx:0,cy:0,col:CAT[(G.clusters.find(c=>c.id===n.c)||{}).cat]||'#94a3b8'},n));
    const cl={};G.clusters.forEach((c,ci)=>{cl[c.id]=Object.assign({ci,nodes:[],x:0,y:0,w:0,h:0,col:CAT[c.cat]||'#94a3b8'},c)});
    const font=`${LBL}px ${MONO}`;
    nodes.forEach(n=>{
      n.raw=n.l&&n.k!=='hub'?tw(n.l,font):0;n.tc=tint(n.col,n.k==='ep'||n.k==='view'?.55:.4);n.lt='';n.tw=0;n.w=n.k==='hub'?10:9;
      if(n.k!=='hub'&&cl[n.c])cl[n.c].nodes.push(n);
    });
    // lebar kolom klaster = persentil-90 lebar label; label yang lebih panjang dipotong "…" (teks lengkap di tooltip)
    Object.values(cl).forEach(c=>{
      if(!c.nodes.length)return;
      const ws=c.nodes.map(n=>n.raw).sort((a,b)=>a-b),q=ws[Math.min(ws.length-1,Math.floor(ws.length*0.9))];
      c.cw=clamp(Math.ceil(q)+28,COLMIN,COLMAX);
      const mw=c.cw-28;
      c.nodes.forEach(n=>{
        let lt=n.k==='hub'?'':n.l||'';
        if(lt&&n.raw>mw){while(lt.length>2&&tw(lt+'…',font)>mw)lt=lt.slice(0,-1);lt=lt.replace(/[\s·,(/-]+$/,'')+'…'}
        n.lt=lt;n.tw=lt?tw(lt,font):0;n.w=lt?n.tw+14:9;
      });
    });
    // klaster sumber: cakram per grup (kueri: per mesin), titik bersusun phyllotaxis
    const S=G.src||{n:0,k:[],g:[],t:[],kinds:[],groups:[]};
    const disc={};
    for(let i=0;i<S.n;i++){
      const kd=S.kinds[S.k[i]]||{},gp=S.groups[S.g[i]]||{},cid=kd.cl||'src:rss';
      const key=cid==='src:q'?'k:'+kd.k:'g:'+gp.g;
      const id=cid+'|'+key;
      (disc[id]||(disc[id]={cid,key,label:cid==='src:q'?kd.label:gp.label,code:cid==='src:q'?kd.k:gp.g,idx:[]})).idx.push(i);
    }
    Object.values(disc).forEach(d=>{d.n=d.idx.length;d.r=DSP*0.56*Math.sqrt(d.n)+DSP;d.col=d.key.startsWith('k:')?KINDC[d.code]:GROUP[d.code]||'#f5a524';
      (cl[d.cid].discs||(cl[d.cid].discs=[])).push(d)});
    Object.values(cl).forEach(c=>{if(c.discs)c.discs.sort((a,b)=>b.n-a.n)});
    // daftar item klaster simpul (endpoint: berkelompok per menu, dengan judul kecil)
    const itemsOf=c=>{
      if(!c.nodes.some(n=>n.sg))return c.nodes.slice();
      const by={};c.nodes.forEach(n=>{(by[n.sg||'']||(by[n.sg||'']=[])).push(n)});
      const out=[];(c.sgOrder||Object.keys(by).sort()).forEach(k=>{if(by[k]){out.push({hdr:k,w:tw(k,`600 ${LBL}px ${MONO}`)+6});out.push(...by[k])}});
      return out;
    };
    const lanes=[];G.clusters.forEach(c=>{const k=cl[c.id];if(!k.nodes.length&&!k.discs)return;(lanes[c.lane]||(lanes[c.lane]=[])).push(k)});
    const L=lanes.filter(Boolean);
    // permintaan koridor tiap jalur = jumlah kabel yang menyeberanginya (ujungnya di jalur lain, bukan tetangga)
    const laneOf={};L.forEach((lane,li)=>lane.forEach(c=>{laneOf[c.id]=li}));
    const dem=L.map(()=>0);
    G.edges.forEach(e=>{const a=laneOf[nodes[e[0]].c],b=laneOf[nodes[e[1]].c];if(a==null||b==null)return;for(let m=Math.min(a,b)+1;m<Math.max(a,b);m++)dem[m]++});
    const colW=c=>c.cw||COLMIN;
    // susun item: mendatar = kolom demi kolom (R baris), tegak = baris demi baris (C kolom). Judul sub-kelompok selalu memulai
    // blok baru dan blok kecil tidak dipotong antar kolom -> tiap menu tetap satu kelompok rapi.
    function flowItems(it,R,C){
      const pos=[];let r=0,k=0;
      if(orient==='h'){
        it.forEach((x,j)=>{
          if(x.hdr){let n=1;while(j+n<it.length&&!it[j+n].hdr)n++;if(r>0&&r+Math.min(n,R)>R){r=0;k++}}
          pos.push([k,r]);if(++r>=R){r=0;k++}
        });
        return {pos,C:k+(r>0?1:0),R:Math.min(R,it.length)};
      }
      it.forEach(x=>{if(x.hdr&&k>0){k=0;r++}pos.push([k,r]);if(++k>=C){k=0;r++}});
      return {pos,C:Math.min(C,it.length),R:r+(k>0?1:0)};
    }
    function shelf(ds,maxW){
      let x=0,y=0,rh=0,w=0;const pos=[];
      ds.forEach(d=>{const dw=2*d.r+20,dh=2*d.r+LBL+18;if(x>0&&x+dw>maxW){y+=rh;x=0;rh=0}pos.push([x+dw/2,y+d.r+6]);x+=dw;rh=Math.max(rh,dh);w=Math.max(w,x)});
      return {w,h:y+rh,pos};
    }
    // ukuran klaster untuk jatah panjang "silang" (mendatar: tinggi; tegak: lebar)
    function size(c,share){
      if(c.discs){
        if(orient==='h'){
          let lo=Math.max(...c.discs.map(d=>2*d.r+20)),hi=c.discs.reduce((s,d)=>s+2*d.r+20,0)+1;
          for(let k=0;k<22;k++){const m=(lo+hi)/2;if(shelf(c.discs,m).h+TITLE<=share)hi=m;else lo=m}
          const r=shelf(c.discs,hi);return {w:Math.max(r.w,tw(c.label,`700 22px ${DISP}`)+8),h:r.h+TITLE,shelf:r};
        }
        const r=shelf(c.discs,Math.max(share,Math.max(...c.discs.map(d=>2*d.r+20))));return {w:Math.max(r.w,Math.min(share,tw(c.label,`700 22px ${DISP}`)+8)),h:r.h+TITLE,shelf:r};
      }
      const it=itemsOf(c),W=colW(c),tl=tw(c.label,`700 22px ${DISP}`)+8;
      if(orient==='h'){const R0=Math.max(2,Math.floor((share-TITLE)/ROW)),f=flowItems(it,R0,0);return {w:Math.max(f.C*W,tl),h:TITLE+f.R*ROW,R:R0,C:f.C,W}}
      const C0=Math.max(1,Math.floor(share/W)),f=flowItems(it,0,C0);return {w:Math.max(f.C*W,Math.min(share,tl)),h:TITLE+f.R*ROW,R:f.R,C:C0,W};
    }
    const area=c=>c.discs?c.discs.reduce((s,d)=>s+(2*d.r+20)*(2*d.r+LBL+18),0)*1.15+TITLE*200:itemsOf(c).length*colW(c)*ROW+TITLE*colW(c);
    function trial(X){
      let flow=0,cross=0;const out=[];
      L.forEach(lane=>{
        const A=lane.reduce((s,c)=>s+area(c),0),avail=X-CGAP*(lane.length-1);
        const sz=lane.map(c=>size(c,Math.max(orient==='h'?TITLE+3*ROW:COLMIN*2,avail*area(c)/A)));
        const lf=orient==='h'?Math.max(...sz.map(z=>z.w)):Math.max(...sz.map(z=>z.h));
        const S=sz.reduce((s,z)=>s+(orient==='h'?z.h:z.w),0),li=out.length;
        const lc=S+CGAP*(lane.length-1);
        // panjang silang yang dibutuhkan (termasuk tepi): jarak minimum, atau cukup koridor untuk semua kabel penyeberang
        const need=Math.max(lc+2*PADC,S+28*lane.length+16+dem[li]*CSP*1.25);
        out.push({lane,sz,lf,lc,S,li});flow+=lf;cross=Math.max(cross,need);
      });
      flow+=LGAP*(L.length-1)+PADF0+PADF1;
      const W=orient==='h'?flow:cross,H=orient==='h'?cross:flow;
      return {X,out,W,H,score:Math.max(W/aspect,H)};       // minimum = skala pas terbesar: min(lebar/W, tinggi/H)
    }
    let best=null;
    for(let X=600;X<=7200;X+=orient==='h'?60:90){const t=trial(X);if(!best||t.score<best.score-1e-9)best=t}
    // posisi klaster & isi
    // jalur tanpa kabel penyeberang: klaster dirapatkan di tengah; jalur yang diseberangi: klaster diberi jarak merata
    // (atas, sela, bawah sama lebar) -> koridor lega tempat kabel lewat tanpa bertumpuk
    let f=PADF0;
    best.out.forEach(({lane,sz,lf,lc,S,li})=>{
      const Ct=orient==='h'?best.H:best.W,k=lane.length;
      let c0,gap;
      if(dem[li]){gap=(Ct-S)/(k+1);c0=gap}else{gap=CGAP;c0=(Ct-lc)/2}
      lane.forEach((c,j)=>{
        const z=sz[j];c.w=z.w;c.h=z.h;c.z=z;
        if(orient==='h'){c.x=f+(lf-z.w)/2;c.y=c0;c0+=z.h+gap}else{c.y=f;c.x=c0;c0+=z.w+gap}
      });
      f+=lf+LGAP;
    });
    const place=c=>{
      const z=c.z;
      if(c.discs){
        c.discs.forEach((d,j)=>{d.x=c.x+z.shelf.pos[j][0]+(c.w-z.shelf.w)/2;d.y=c.y+TITLE+z.shelf.pos[j][1]});
        return;
      }
      z.it=itemsOf(c);
      const f=orient==='h'?flowItems(z.it,z.R,0):flowItems(z.it,0,z.C);
      const used=Math.min(orient==='h'?f.C:z.C,f.C)*z.W;
      if(used>c.w)c.w=used;                       // urutan baru (barycenter) bisa menambah satu kolom: bingkai ikut melebar
      z.FC=f.C;z.FR=f.R;
      z.it.forEach((it,j)=>{
        const [k,r]=f.pos[j];
        it.ck=k;it.rk=r;
        it.x=c.x+k*z.W+(orient==='h'?(c.w-f.C*z.W)/2:0);it.y=c.y+TITLE+r*ROW;
        if(!it.hdr){it.cx=it.x+it.w/2;it.cy=it.y+8}
      });
      if(orient!=='h')c.h=Math.max(c.h,TITLE+f.R*ROW);
    };
    Object.values(cl).forEach(c=>{if(c.z)place(c)});
    // urutan barycenter (2 putaran): simpul diurutkan menurut posisi rata-rata tetangganya di klaster lain
    const nb=nodes.map(()=>[]);G.edges.forEach(e=>{nb[e[0]].push(e[1]);nb[e[1]].push(e[0])});
    for(let pass=0;pass<2;pass++){
      Object.values(cl).forEach(c=>{
        if(c.discs||!c.nodes.length)return;
        const key=n=>{const o=nb[n.i].filter(j=>nodes[j].c!==n.c);if(!o.length)return null;
          return o.reduce((s,j)=>s+(orient==='h'?nodes[j].cy:nodes[j].cx),0)/o.length};
        c.nodes.forEach(n=>{n.bk=key(n)});
        const fallback=n=>orient==='h'?n.cy:n.cx;
        c.nodes.sort((a,b)=>((a.bk??fallback(a))-(b.bk??fallback(b)))||a.i-b.i);
        if(c.nodes.some(n=>n.sg)){
          const m={};c.nodes.forEach(n=>{const k=n.sg||'';(m[k]||(m[k]=[])).push(n.bk??fallback(n))});
          c.sgOrder=Object.keys(m).sort((a,b)=>m[a].reduce((s,v)=>s+v,0)/m[a].length-m[b].reduce((s,v)=>s+v,0)/m[b].length);
        }
        place(c);
      });
    }
    // gerbang (hub) sumber: di port keluar klasternya
    nodes.forEach(n=>{
      if(n.k!=='hub')return;const c=cl[n.c];if(!c)return;
      if(orient==='h'){n.x=c.x+c.w+8;n.y=c.y+c.h/2-5}else{n.x=c.x+c.w/2-5;n.y=c.y+c.h+8}
      n.w=10;n.h=10;n.cx=n.x+5;n.cy=n.y+5;
    });
    // titik sumber
    const dots=new Float32Array(2*S.n),dcol=new Array(S.n),dclu=new Int16Array(S.n);
    Object.values(cl).forEach(c=>(c.discs||[]).forEach(d=>{
      d.idx.forEach((si,j)=>{const rr=DSP*0.56*Math.sqrt(j+0.5),a=j*2.399963;dots[2*si]=d.x+rr*Math.cos(a);dots[2*si+1]=d.y+rr*Math.sin(a);dcol[si]=d.col;dclu[si]=c.ci});
    }));
    const hubOf={};nodes.forEach(n=>{if(n.k==='hub')hubOf[n.c]=n.i});
    const W=best.W,H=best.H,h=orient==='h';
    // geometri jalur: rentang arah arus [a0,a1] + KORIDOR (selang silang tanpa klaster) untuk kabel yang menyeberangi jalur ini
    const lg=L.map((lane,li)=>{
      let a0=1e9,a1=-1e9;const sp=[];
      lane.forEach(c=>{if(!c.z)return;c.li=li;
        const f0=h?c.x-12:c.y-8,f1=h?c.x+c.w+12:c.y+c.h+8;if(f0<a0)a0=f0;if(f1>a1)a1=f1;
        sp.push(h?[c.y-14,c.y+c.h+12]:[c.x-16,c.x+c.w+16])});
      return {a0,a1,sp,cor:null};
    });
    nodes.forEach(n=>{if(n.k!=='hub')return;const c=cl[n.c];if(c&&c.li!=null){const g=lg[c.li];g.a1=Math.max(g.a1,(h?n.x:n.y)+14)}});
    const lim=h?H:W;
    lg.forEach(g=>{g.sp.sort((p,q)=>p[0]-q[0]);const cor=[];let prev=8;
      g.sp.forEach(s=>{if(s[0]-prev>=12)cor.push([prev,s[0]]);prev=Math.max(prev,s[1])});
      if(lim-8-prev>=12)cor.push([prev,lim-8]);g.cor=cor.length?cor:[[8,lim-8]]});
    return {orient,aspect,W,H,nodes,cl,lanes:L,lg,dots,dcol,dclu,hubOf,discs:Object.values(disc),byId:Object.fromEntries(nodes.map(n=>[n.id,n]))};
  }

  // ------------------------------------------------------------------------------------------------ kabel
  // Kabel dalam satu klaster: busur di sisi kiri kolom (sekolom) atau kurva-S antar-kolom.
  function intraPts(a,b){
    const A=M.nodes[a],B=M.nodes[b];
    if(M.orient==='h'){
      if(Math.abs(B.x-A.x)>8){const fw=B.x>A.x,x0=fw?A.x+A.w:A.x,x3=fw?B.x:B.x+B.w,dx=(x3-x0)*0.5;return cubicPts(x0,A.cy,x0+dx,A.cy,x3-dx,B.cy,x3,B.cy,16,[])}
      const k=18+Math.min(60,Math.abs(B.cy-A.cy)*0.18);return cubicPts(A.x,A.cy,A.x-k,A.cy,B.x-k,B.cy,B.x,B.cy,16,[]);
    }
    if(Math.abs(B.y-A.y)>8){const fw=B.y>A.y,y0=fw?A.y+A.h:A.y,y3=fw?B.y:B.y+B.h,dy=(y3-y0)*0.5;return cubicPts(A.cx,y0,A.cx,y0+dy,B.cx,y3-dy,B.cx,y3,16,[])}
    const k=14+Math.min(50,Math.abs(B.cx-A.cx)*0.12);return cubicPts(A.cx,A.y,A.cx,A.y-k,B.cx,B.y-k,B.cx,B.y,16,[]);
  }
  // Kabel antar-klaster dirutekan seperti harness (koordinat u = arah arus, v = silang):
  //   ujung label -> KANAL di sela baris (tidak menimpa label kolom sebelah) -> kurva-S di celah antar-jalur ->
  //   KORIDOR kosong saat menyeberangi jalur di tengah (atas/bawah/sela klaster; tidak menembus teks) -> simpul tujuan.
  //   Dua klaster dalam satu jalur: busur di sisi jalur. Titik {t:'v'} = singgung arah silang (belokan di talang kolom, layar tegak).
  function portOut(n,d){
    const h=M.orient==='h';
    if(n.k==='hub')return h?[{u:n.x+10,v:n.cy}]:[{u:n.y+10,v:n.cx}];
    const z=(M.cl[n.c]||{}).z||{};
    if(h){
      const u0=d>0?n.x+n.w+1:n.x-2,outer=d>0?n.ck===(z.FC||1)-1:!n.ck;
      return outer?[{u:u0,v:n.cy}]:[{u:u0,v:n.cy},{u:u0+9*d,v:n.cy+ROW/2}];
    }
    const g=n.x+(z.W||n.w+20)-6;
    return [{u:n.cy,v:n.x+n.w+1,t:'v'},{u:n.cy,v:g-4,t:'v'},{u:n.cy+7*d,v:g}];
  }
  function portIn(n,d){
    const h=M.orient==='h';
    if(n.k==='hub')return h?[{u:n.x,v:n.cy}]:[{u:n.y,v:n.cx}];
    const z=(M.cl[n.c]||{}).z||{};
    if(h){
      const u1=d>0?n.x-2:n.x+n.w+2,inner=d>0?!n.ck:n.ck===(z.FC||1)-1;
      return inner?[{u:u1-7*d,v:n.cy},{u:u1,v:n.cy}]:[{u:u1-16*d,v:n.cy-ROW/2},{u:u1-7*d,v:n.cy},{u:u1,v:n.cy}];
    }
    const g=n.x-5;
    return [{u:n.cy-7*d,v:g},{u:n.cy,v:g+4,t:'v'},{u:n.cy,v:n.x-1,t:'v'}];
  }
  function route(a,b){
    const A=M.nodes[a],B=M.nodes[b],CA=M.cl[A.c],CB=M.cl[B.c];
    if(!CA||!CB||CA.li==null||CB.li==null||A.c===B.c)return null;
    const la=CA.li,lb=CB.li;
    if(la===lb){
      const g=M.lg[la],ue=g.a1+4,o=portOut(A,1),i=portIn(B,-1),va=o[o.length-1].v,vb=i[0].v;
      return [...o,{u:ue,v:va},{br:ue+14,lane:la,ue,span:Math.abs(va-vb),lo:Math.min(va,vb)},{u:ue,v:vb},...i];
    }
    const d=lb>la?1:-1,ga=M.lg[la],gb=M.lg[lb],o=portOut(A,d),i=portIn(B,d);
    const ue=d>0?ga.a1+4:ga.a0-4,un=d>0?gb.a0-4:gb.a1+4,ve=o[o.length-1].v,vn=i[0].v;
    const w=[...o,{u:ue,v:ve}];
    for(let m=la+d;m!==lb;m+=d){
      const g=M.lg[m],uc=(g.a0+g.a1)/2,want=ve+(vn-ve)*(uc-ue)/((un-ue)||1);
      let ci=0,bd=1e9;g.cor.forEach((iv,k)=>{const dd=corDist(iv,want);if(dd<bd){bd=dd;ci=k}});
      w.push({m,ci,iv:g.cor[ci],want,s0:ve,s1:vn,u0:d>0?g.a0-4:g.a1+4,u1:d>0?g.a1+4:g.a0-4});
    }
    w.push({u:un,v:vn},...i);
    return w;
  }
  // segmen antar-titik rute: kubik dengan singgung searah arus (atau silang untuk titik {t:'v'}); lurus bila sejajar
  function seg(out,P,Q){
    const du=Q.u-P.u,dv=Q.v-P.v;
    if(Math.abs(du)<.05&&Math.abs(dv)<.05)return;
    const tp=P.t==='v',tq=Q.t==='v';
    if((!tp&&!tq&&(Math.abs(dv)<.3||Math.abs(du)<.3))||(tp&&tq&&Math.abs(du)<.3)){out.push(Q.u,Q.v);return}
    const n=clamp(Math.round(Math.hypot(du,dv)/16)+3,4,28);
    cubicPts(P.u,P.v,tp?P.u:P.u+du/2,tp?P.v+dv/2:P.v,tq?Q.u:Q.u-du/2,tq?Q.v-dv/2:Q.v,Q.u,Q.v,n,out);
  }
  function geom(w){
    const out=[];let P=null;
    const put=Q=>{if(!P){out.push(Q.u,Q.v);P=Q;return}seg(out,P,Q);P=Q};
    for(let k=0;k<w.length;k++){
      const q=w[k];
      if(q.br!=null){const Q=w[++k];cubicPts(P.u,P.v,q.br,P.v,q.br,Q.v,Q.u,Q.v,22,out);P=Q;continue}
      if(q.m!=null){const v=q.vv!=null?q.vv:clamp(q.want,q.iv[0]+3,q.iv[1]-3);put({u:q.u0,v});put({u:q.u1,v});continue}
      put(q);
    }
    if(M.orient!=='h')for(let k=0;k<out.length;k+=2){const t=out[k];out[k]=out[k+1];out[k+1]=t}
    return out;
  }
  const corDist=(iv,v)=>v<iv[0]?iv[0]-v:v>iv[1]?v-iv[1]:0;
  // Koridor berkapasitas: tiap koridor menampung sejumlah kabel berjarak CSP; kabel yang paling "rugi" bila dipindah mendapat
  // koridor terdekatnya lebih dulu, sisanya dialihkan ke koridor terdekat berikutnya -> tidak ada batang kabel bertumpuk.
  // Lalu kabel dalam satu koridor diurutkan menurut posisi idealnya (tanpa saling silang) dan direnggangkan.
  function assignCorridors(R){
    const lanes=new Map();
    R.forEach(w=>w&&w.forEach(q=>{if(q.m!=null){let u=lanes.get(q.m);if(!u){u=[];lanes.set(q.m,u)}u.push(q)}}));
    lanes.forEach((items,m)=>{
      const cor=M.lg[m].cor,cap=cor.map(iv=>Math.max(1,Math.floor((iv[1]-iv[0]-6)/CSP)+1)),used=cor.map(()=>0);
      items.forEach(q=>{q.ord=cor.map((_,i)=>i).sort((a,b)=>corDist(cor[a],q.want)-corDist(cor[b],q.want));
        q.reg=q.ord.length>1?corDist(cor[q.ord[1]],q.want)-corDist(cor[q.ord[0]],q.want):1e9});
      items.slice().sort((p,q)=>q.reg-p.reg).forEach(q=>{let ci=q.ord.find(i=>used[i]<cap[i]);if(ci==null)ci=q.ord[0];used[ci]++;q.ci=ci;q.iv=cor[ci]});
    });
    const use=new Map();
    R.forEach(w=>w&&w.forEach(q=>{if(q.m!=null){const k=q.m+'|'+q.ci;let u=use.get(k);if(!u){u=[];use.set(k,u)}u.push(q)}}));
    use.forEach(list=>{
      const lo=list[0].iv[0]+3,hi=list[0].iv[1]-3,n=list.length;
      list.sort((p,q)=>p.want-q.want||p.s0-q.s0||p.s1-q.s1);
      const sp=n>1?Math.min(CSP,(hi-lo)/(n-1)):0;
      list.forEach(q=>{q.vv=clamp(q.want,lo,hi)});
      for(let k=1;k<n;k++)if(list[k].vv<list[k-1].vv+sp)list[k].vv=list[k-1].vv+sp;
      if(n&&list[n-1].vv>hi){list[n-1].vv=hi;for(let k=n-2;k>=0;k--)if(list[k].vv>list[k+1].vv-sp)list[k].vv=list[k+1].vv-sp}
    });
    const brs=new Map();
    R.forEach(w=>w&&w.forEach(q=>{if(q.lane!=null){let u=brs.get(q.lane);if(!u){u=[];brs.set(q.lane,u)}u.push(q)}}));
    brs.forEach(list=>{
      list.sort((p,q)=>p.span-q.span||p.lo-q.lo);
      const sp=list.length>1?Math.min(BSP,(LGAP*0.36-14)/(list.length-1)):0;
      list.forEach((q,k)=>{q.br=q.ue+14+k*sp});
    });
  }
  function buildEdges(){
    const E=[],key=new Map(),batches=new Map();
    const arrows=new Map(),delays=new Path2D();
    const R=G.edges.map(e=>route(e[0],e[1]));
    assignCorridors(R);M.R=R;
    M.nodes.forEach(n=>{n.rs=false});
    R.forEach((w,k)=>{if(!w||M.orient!=='h')return;const A=M.nodes[G.edges[k][0]],B=M.nodes[G.edges[k][1]];
      if(Math.abs(w[0].u-(A.x+A.w+1))<1)A.rs=true;const z=w[w.length-1];if(Math.abs(z.u-(B.x+B.w+2))<1)B.rs=true});
    G.edges.forEach((e,k)=>{
      const [a,b,typ,d]=e;
      const P=mkPath(R[k]?geom(R[k]):intraPts(a,b));
      const col=EDGEC[typ]||(typ==='sink'?M.nodes[b].col:M.nodes[a].col),al=EDGEA[typ]||.22;
      const bk=col+'|'+al+'|'+(typ==='pipe'||typ==='cable'?1.5:1)+'|'+(typ==='job'?1:0);
      let B=batches.get(bk);if(!B){B={col,al,w:typ==='pipe'||typ==='cable'?1.5:1,dash:typ==='job',p:new Path2D()};batches.set(bk,B)}
      const pts=P.pts,n=pts.length/2;
      B.p.moveTo(pts[0],pts[1]);for(let i=1;i<n;i++)B.p.lineTo(pts[2*i],pts[2*i+1]);
      // panah di ujung
      const ex=pts[2*n-2],ey=pts[2*n-1],px=pts[2*n-6],py=pts[2*n-5],ang=Math.atan2(ey-py,ex-px),s=5.5;
      let ap=arrows.get(col);if(!ap){ap=new Path2D();arrows.set(col,ap)}
      ap.moveTo(ex,ey);ap.lineTo(ex-s*Math.cos(ang-0.42),ey-s*Math.sin(ang-0.42));ap.lineTo(ex-s*Math.cos(ang+0.42),ey-s*Math.sin(ang+0.42));ap.closePath();
      // tanda jeda "//" (interval job, umpan balik, TTL) di tengah kabel
      if(d){const m=Math.floor(n/2),mx=pts[2*m],my=pts[2*m+1],ta=Math.atan2(pts[2*m+3]-pts[2*m-1],pts[2*m+2]-pts[2*m-2])+Math.PI/2+0.45;
        for(const o of [-2.4,2.4]){const ox=mx+o*Math.cos(ta-Math.PI/2-0.45),oy=my+o*Math.sin(ta-Math.PI/2-0.45);
          delays.moveTo(ox-6*Math.cos(ta),oy-6*Math.sin(ta));delays.lineTo(ox+6*Math.cos(ta),oy+6*Math.sin(ta))}}
      E.push({a,b,typ,d,P,col});key.set(a*65536+b,k);
    });
    M.E=E;M.ekey=key;M.batches=[...batches.values()];M.arrows=arrows;M.delays=delays;
    // simpul: penanda & batang label (zoom jauh)
    const marks=new Map(),bars=new Map();
    M.nodes.forEach(n=>{
      if(n.k==='hub')return;
      let p=marks.get(n.col);if(!p){p=new Path2D();marks.set(n.col,p)}
      // lingkaran = subpath sendiri (moveTo dulu): tanpa itu arc() menyambung garis dari penanda sebelumnya dan fill()
      // mewarnai poligon antarsimpul (bidang pink di klaster AGEN)
      if(n.k==='agent'||n.k==='user'){p.moveTo(n.x+8.2,n.cy);p.arc(n.x+4,n.cy,4.2,0,Math.PI*2)}else p.rect(n.x,n.cy-3.5,7,7);
      if(n.tw){let b=bars.get(n.col);if(!b){b=new Path2D();bars.set(n.col,b)}b.rect(n.x+12,n.cy-1.6,n.tw,3.2)}
    });
    M.marks=marks;M.bars=bars;
    const dp=new Map();
    for(let i=0;i<M.dots.length/2;i++){const c=M.dcol[i];let p=dp.get(c);if(!p){p=new Path2D();dp.set(c,p)}
      p.moveTo(M.dots[2*i]+DOTR,M.dots[2*i+1]);p.arc(M.dots[2*i],M.dots[2*i+1],DOTR,0,Math.PI*2)}
    M.dotPaths=dp;
    // indeks spasial (petak 80) untuk hover
    const cell=80,grid=new Map();
    const put=(x,y,v)=>{const k=Math.floor(x/cell)+'_'+Math.floor(y/cell);let a=grid.get(k);if(!a){a=[];grid.set(k,a)}a.push(v)};
    M.nodes.forEach(n=>{for(let x=n.x;x<=n.x+n.w+cell;x+=cell)put(Math.min(x,n.x+n.w),n.cy,n.i)});
    for(let i=0;i<M.dots.length/2;i++)put(M.dots[2*i],M.dots[2*i+1],-1-i);
    M.grid=grid;M.cell=cell;
    M.adj=M.nodes.map(()=>[]);E.forEach((e,k)=>{M.adj[e.a].push(k);M.adj[e.b].push(k)});
  }

  // ------------------------------------------------------------------------------------------------ tampilan & zoom
  function resize(){
    const r=host.getBoundingClientRect();
    const w=Math.max(1,Math.round(r.width)),h=Math.max(1,Math.round(r.height));
    dpr=Math.min(2,window.devicePixelRatio||1);
    if(w===cw&&h===chh&&base.width===Math.round(w*dpr))return false;
    cw=w;chh=h;
    for(const c of [base,fx]){c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);c.style.width=w+'px';c.style.height=h+'px'}
    return true;
  }
  function relayoutIfNeeded(force){
    if(!G||!cw||!chh)return;
    const asp=cw/chh,orient=asp>=1.02?'h':'v';
    if(!force&&M&&M.orient===orient&&Math.abs(Math.log(asp/M.aspect))<0.22)return;
    M=layout(orient,asp);buildEdges();parts.length=0;links.length=0;flashes.length=0;
    fit();
  }
  function fit(){
    if(!M)return;
    const pad=10;
    fitS=Math.min((cw-2*pad)/M.W,(chh-2*pad)/M.H);
    V.s=fitS;V.tx=(cw-M.W*V.s)/2;V.ty=(chh-M.H*V.s)/2;
    dirty=true;kick();
  }
  function clampView(){
    if(!M)return;
    const sw=M.W*V.s,sh=M.H*V.s,m=40;
    V.tx=sw<=cw?(cw-sw)/2:clamp(V.tx,cw-sw-m,m);
    V.ty=sh<=chh?(chh-sh)/2:clamp(V.ty,chh-sh-m,m);
  }
  const maxS=()=>Math.max(fitS*1.5,4);
  function zoomAt(px,py,f){
    if(!M)return;
    const ns=clamp(V.s*f,fitS*0.92,maxS());if(ns===V.s)return;
    V.tx=px-(px-V.tx)*(ns/V.s);V.ty=py-(py-V.ty)*(ns/V.s);V.s=ns;clampView();dirty=true;kick();
  }
  const toWorld=(px,py)=>[(px-V.tx)/V.s,(py-V.ty)/V.s];
  const toScreen=(x,y)=>[x*V.s+V.tx,y*V.s+V.ty];

  // ------------------------------------------------------------------------------------------------ gambar statis
  function drawBase(){
    const c=bc,s=V.s;
    c.setTransform(dpr,0,0,dpr,0,0);
    const g=c.createRadialGradient(cw*.42,chh*.36,10,cw*.5,chh*.5,Math.max(cw,chh)*.9);
    g.addColorStop(0,'#0e161f');g.addColorStop(.55,'#070b11');g.addColorStop(1,'#020407');
    c.fillStyle=g;c.fillRect(0,0,cw,chh);
    // grid halus mengikuti zoom
    const gs=48*s;if(gs>6){c.strokeStyle='rgba(70,217,255,.045)';c.lineWidth=1;c.beginPath();
      for(let x=((V.tx%gs)+gs)%gs;x<cw;x+=gs){c.moveTo(Math.round(x)+.5,0);c.lineTo(Math.round(x)+.5,chh)}
      for(let y=((V.ty%gs)+gs)%gs;y<chh;y+=gs){c.moveTo(0,Math.round(y)+.5);c.lineTo(cw,Math.round(y)+.5)}c.stroke()}
    if(!M)return;
    c.setTransform(dpr*s,0,0,dpr*s,dpr*V.tx,dpr*V.ty);
    const [vx0,vy0]=toWorld(0,0),[vx1,vy1]=toWorld(cw,chh);
    // klaster: bidang & bingkai
    Object.values(M.cl).forEach(k=>{
      if(!k.z)return;
      c.fillStyle=hexA(k.col,.035);c.fillRect(k.x-12,k.y-8,k.w+24,k.h+16);
      c.strokeStyle=hexA(k.col,.22);c.lineWidth=1/s;c.setLineDash([6/s,5/s]);c.strokeRect(k.x-12,k.y-8,k.w+24,k.h+16);c.setLineDash([]);
      c.fillStyle=hexA(k.col,.85);c.fillRect(k.x-12,k.y-8,Math.min(k.w+24,48),2.2);
    });
    // kabel
    const foc=focusSet();
    c.lineCap='round';
    M.batches.forEach(B=>{c.strokeStyle=hexA(B.col,foc?B.al*0.2:B.al);c.lineWidth=B.w/s;if(B.dash)c.setLineDash([5/s,4/s]);c.stroke(B.p);if(B.dash)c.setLineDash([])});
    M.arrows.forEach((p,col)=>{c.fillStyle=hexA(col,foc?.12:.55);c.fill(p)});
    c.strokeStyle=hexA(CAT.job,foc?.2:.85);c.lineWidth=1.3/s;c.stroke(M.delays);
    if(foc){
      foc.edges.forEach(k=>{const e=M.E[k],p=e.P.pts,n=p.length/2;c.strokeStyle=hexA(e.col,.95);c.lineWidth=2/s;c.beginPath();c.moveTo(p[0],p[1]);
        for(let i=1;i<n;i++)c.lineTo(p[2*i],p[2*i+1]);c.stroke()});
    }
    // titik sumber
    M.dotPaths.forEach((p,col)=>{c.fillStyle=hexA(col,foc&&!foc.dots?.35:.92);c.fill(p)});
    if(status.dead.size||status.fail.size){
      c.lineWidth=1.2/s;
      status.dead.forEach(i=>{if(2*i+1<M.dots.length){c.strokeStyle='rgba(148,163,184,.9)';c.beginPath();c.arc(M.dots[2*i],M.dots[2*i+1],DOTR+1.4,0,7);c.stroke()}});
      status.fail.forEach(i=>{if(2*i+1<M.dots.length){c.strokeStyle='rgba(255,92,120,.95)';c.beginPath();c.arc(M.dots[2*i],M.dots[2*i+1],DOTR+1.4,0,7);c.stroke()}});
    }
    // cakram sumber: garis tepi + label grup
    M.discs.forEach(d=>{c.strokeStyle=hexA(d.col,.18);c.lineWidth=1/s;c.beginPath();c.arc(d.x,d.y,d.r+2,0,7);c.stroke()});
    if(s>=0.32){
      c.font=`500 ${LBL}px ${MONO}`;c.textAlign='center';c.textBaseline='top';
      M.discs.forEach(d=>{if(d.x+d.r<vx0||d.x-d.r>vx1||d.y-d.r>vy1||d.y+d.r<vy0)return;
        c.fillStyle=hexA(d.col,.9);c.fillText(`${d.label.split(' (')[0]} · ${nf(d.n)}`,d.x,d.y+d.r+5,2*d.r+18)});
      c.textAlign='left';
    }
    // simpul
    const lit=foc?foc.nodes:null;
    M.marks.forEach((p,col)=>{c.fillStyle=lit?hexA(col,.3):col;c.fill(p)});
    Object.entries(agentSt).forEach(([id,st])=>{const n=M.byId[id];if(!n)return;c.fillStyle=st;c.beginPath();c.arc(n.x+4,n.cy,4.2,0,7);c.fill()});
    status.hosts.forEach(i=>{const n=M.nodes[i];if(n){c.fillStyle='#ff5c78';c.fillRect(n.x,n.cy-3.5,7,7)}});
    M.nodes.forEach(n=>{if(n.k==='hub'){c.fillStyle=CAT.src;c.save();c.translate(n.cx,n.cy);c.rotate(Math.PI/4);c.fillRect(-5,-5,10,10);c.restore()}});
    if(s<0.42){M.bars.forEach((p,col)=>{c.fillStyle=hexA(col,lit?.1:.42);c.fill(p)})}
    else{
      c.textBaseline='middle';
      const f1=`500 ${LBL}px ${MONO}`,f2=`600 ${LBL}px ${MONO}`;
      M.nodes.forEach(n=>{
        if(!n.l||n.k==='hub'||n.x>vx1||n.x+n.w<vx0||n.cy<vy0-10||n.cy>vy1+10)return;
        const on=lit&&lit.has(n.i);
        c.font=on?f2:f1;c.fillStyle=lit?(on?'#ffffff':'rgba(150,165,185,.35)'):n.tc;
        c.fillText(n.lt,n.x+12,n.cy+.5);
        if(badges[n.id]&&s>=0.9){const bx=n.x+n.w+(n.rs?16:7),bw=tw(badges[n.id],f1)+8;
          c.fillStyle='rgba(4,8,13,.9)';c.fillRect(bx-4,n.cy-7.5,bw,15);c.fillStyle='rgba(47,224,165,.95)';c.fillText(badges[n.id],bx,n.cy+.5)}
      });
      // judul sub-kelompok endpoint (menu)
      c.font=`700 ${LBL-1}px ${MONO}`;c.fillStyle=hexA(CAT.api,.9);
      Object.values(M.cl).forEach(k=>{if(k.z&&k.z.it)k.z.it.forEach(it=>{if(it.hdr&&it.x<vx1&&it.x+it.w>vx0)c.fillText('▸ '+it.hdr,it.x,it.y+8)})});
    }
    // sorotan simpul terpilih
    if(foc&&foc.node!=null){const n=M.nodes[foc.node];c.strokeStyle='#fff';c.lineWidth=1.4/s;c.strokeRect(n.x-3,n.cy-9,n.w+6,18)}
    if(foc&&foc.dot!=null){c.strokeStyle='#fff';c.lineWidth=1.6/s;c.beginPath();c.arc(M.dots[2*foc.dot],M.dots[2*foc.dot+1],DOTR+3,0,7);c.stroke()}
    // judul klaster di ruang layar (tetap terbaca saat zoom jauh)
    c.setTransform(dpr,0,0,dpr,0,0);
    c.textBaseline='bottom';
    if(!M.roomOk){                                // ruang judul (unit dunia) sampai klaster tetangga di kanannya
      M.roomOk=true;
      M.lanes.forEach(lane=>lane.forEach(k=>{
        if(M.orient==='h'){k.room=k.w+16+LGAP*0.6;return}
        const nx=Math.min(...lane.filter(q=>q!==k&&q.z&&q.x>k.x).map(q=>q.x));
        k.room=isFinite(nx)?nx-k.x-6:k.w+16+LGAP*0.6;
      }));
    }
    Object.values(M.cl).forEach(k=>{
      if(!k.z)return;
      const [x,y]=toScreen(k.x-8,k.y+TITLE-8),wpx=(k.w+16)*s;
      if(x>cw||x+wpx<0||y<-30||y>chh+30)return;
      // judul tidak boleh menimpa judul klaster tetangga: huruf diperkecil dulu (min 6,5 px), baru dipadatkan
      const room=Math.max(28,(k.room||k.w+16)*s-4);
      let fs=clamp(22*s,8.5,24);
      c.font=`700 ${fs}px ${DISP}`;
      const nat=c.measureText(k.label).width;
      if(nat>room&&fs>6.5){fs=Math.max(6.5,fs*room/nat);c.font=`700 ${fs}px ${DISP}`}
      c.fillStyle=hexA(k.col,lit?.45:.95);
      c.fillText(k.label,x,y,room);
    });
  }
  function focusSet(){
    const f=pinned||hover;if(!f||!M)return null;
    if(f.t==='n'){
      const nodes=new Set([f.i]),edges=M.adj[f.i]||[];
      edges.forEach(k=>{nodes.add(M.E[k].a);nodes.add(M.E[k].b)});
      return {node:f.i,nodes,edges};
    }
    const hub=M.hubOf[G.clusters[M.dclu[f.i]].id],nodes=new Set(hub!=null?[hub]:[]),edges=hub!=null?(M.adj[hub]||[]).slice():[];
    edges.forEach(k=>{nodes.add(M.E[k].a);nodes.add(M.E[k].b)});
    return {dot:f.i,nodes,edges,dots:true};
  }

  // ------------------------------------------------------------------------------------------------ arus (partikel)
  function pathBetween(a,b){
    const k=M.ekey.get(a*65536+b);
    if(k!=null)return M.E[k].P;
    const r=M.ekey.get(b*65536+a);
    if(r!=null){const P=M.E[r].P;if(!P.rev){const n=P.pts.length/2,q=[];for(let i=n-1;i>=0;i--)q.push(P.pts[2*i],P.pts[2*i+1]);P.rev=mkPath(q)}return P.rev}
    const ck='x'+a+'_'+b;M.cache=M.cache||new Map();
    let P=M.cache.get(ck);
    if(!P){const w=route(a,b);P=mkPath(w?geom(w):intraPts(a,b));M.cache.set(ck,P)}
    return P;
  }
  function routePath(ids){
    const key='r:'+ids.join('>');M.cache=M.cache||new Map();
    let P=M.cache.get(key);if(P)return P;
    const idx=ids.map(id=>M.byId[id]).filter(n=>n).map(n=>n.i);
    const pts=[];
    for(let j=0;j<idx.length-1;j++){const S=pathBetween(idx[j],idx[j+1]).pts;for(let i=(pts.length?2:0);i<S.length;i++)pts.push(S[i])}
    P=pts.length>=4?mkPath(pts):null;M.cache.set(key,P);
    if(P)P.last=idx[idx.length-1];
    return P;
  }
  function dotLink(si){
    const hub=M.hubOf[G.clusters[M.dclu[si]].id];if(hub==null)return null;
    const H=M.nodes[hub],x=M.dots[2*si],y=M.dots[2*si+1];
    return M.orient==='h'?mkPath(cubicPts(x,y,(x+H.cx)/2,y,H.cx-30,H.cy,H.cx,H.cy,14,[])):mkPath(cubicPts(x,y,x,(y+H.cy)/2,H.cx,H.cy-30,H.cx,H.cy,14,[]));
  }
  function spawn(P1,P2,color,size,meta,dur){
    if(!P1&&!P2)return;
    if(parts.length>=MAXP){const k=parts.findIndex(p=>p.low);if(k>=0)parts.splice(k,1);else return}
    const L=(P1?P1.len:0)+(P2?P2.len:0);
    const d=dur||clamp(L/620,0.7,3.6);
    parts.push(Object.assign({P1,P2,L,t0:performance.now(),dur:d*1000,color,size:size||1},meta||{}));
    launched++;rate.push(Date.now());lastSpawn=Object.assign({at:Date.now()},meta||{});
  }
  function flash(x,y,color,r){flashes.push({x,y,color,r:r||10,t0:performance.now()})}
  function playEvent(e){
    if(!M)return;
    events++;
    const t=e[0];
    if(t==='p'||t==='b'){
      const si=e[2];if(si==null||2*si+1>=M.dots.length)return;
      const code=t==='b'?'b':'p'+e[3];
      const st=dotStat.get(si)||{n:0,nw:0,t:0};st.n++;st.t=Date.now();if(t==='b'||e[3]===0)st.nw+=(t==='b'?1:e[4]||1);dotStat.set(si,st);
      const R=routePath(G.routes[code]||G.routes.p2||[]),DL=dotLink(si),hub=M.hubOf[G.clusters[M.dclu[si]].id];
      const hubPath=R&&hub!=null?routePath([M.nodes[hub].id].concat(G.routes[code]||[])):R;
      const low=code==='p2'||code==='p3';
      const color=FLOWC[code]||FLOWC.p2;
      const P2=hubPath||R;
      spawn(DL,P2,color,code==='p0'||code==='b'?1.25:low?0.7:1,{src:si,kind:code,low,end:P2&&P2.last});
      links.push({P:DL,color,t0:performance.now(),dur:low?1100:2600,si});
      flash(M.dots[2*si],M.dots[2*si+1],color,low?6:11);
      if(code==='p0'||code==='b'){const A=routePath(G.routes.news_agent||[]);if(A)setTimeout(()=>spawn(null,A,FLOWC.p0,1,{kind:'agent'}),Math.min(3400,((DL?DL.len:0)+(P2?P2.len:0))/620*1000*0.72))}
    }else if(t==='h'){
      const a=e[2],b=e[3];if(!M.nodes[a]||!M.nodes[b])return;
      spawn(null,pathBetween(a,b),e[4]?FLOWC.h:FLOWC.hx,0.9,{kind:'h',end:b});
    }else if(t==='e'){
      const ep=e[2];if(!M.nodes[ep])return;
      const ins=(M.adj[ep]||[]).map(k=>M.E[k]).filter(x=>x.b===ep&&x.typ==='call').slice(0,3);
      ins.forEach((x,j)=>setTimeout(()=>spawn(null,x.P,e[3]?FLOWC.e:FLOWC.n,0.85,{kind:'e',end:ep}),j*90));
      const outs=(M.adj[ep]||[]).map(k=>M.E[k]).filter(x=>x.a===ep&&x.typ==='use').slice(0,2);
      outs.forEach((x,j)=>setTimeout(()=>spawn(null,x.P,FLOWC.e,0.8,{kind:'e2',end:x.b}),700+j*90));
    }else if(t==='w'){
      const tb=e[2],m=e[3];if(!M.nodes[tb])return;
      if(M.nodes[m])spawn(null,pathBetween(m,tb),FLOWC.w,0.85,{kind:'w',end:tb});
    }else if(t==='s'){
      const P=routePath(G.routes.s||['m:stream','v:core','user']);if(P)spawn(null,P,e[2]?FLOWC.n:FLOWC.s,0.9,{kind:'s',end:P.last});
    }else if(t==='g'){
      const a=M.nodes[e[2]],b=M.nodes[e[3]];if(!a||!b)return;
      agentTrip(a.id.slice(3),b.id.slice(3),FLOWC.req);
    }
  }
  function agentTrip(src,dst,color){
    const ids=src==='news'||dst==='news'?['ag:'+src,'ag:'+dst]:['ag:'+src,'ag:news','ag:'+dst];
    const P=routePath(ids);if(P)spawn(null,P,color,1.1,{kind:'agent',end:P.last});
  }
  function tick(now){
    raf=0;if(!alive)return;
    if(dirty){drawBase();dirty=false}
    // kejadian yang jatuh tempo
    while(queue.length&&queue[0].at<=now){const q=queue.shift();if(!document.hidden)playEvent(q.e)}
    const c=fc,s=V.s;
    c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,cw,chh);
    if(M){
      c.setTransform(dpr*s,0,0,dpr*s,dpr*V.tx,dpr*V.ty);
      c.lineCap='round';
      for(let i=links.length-1;i>=0;i--){
        const L=links[i],u=(now-L.t0)/L.dur;if(u>=1||!L.P){links.splice(i,1);continue}
        const p=L.P.pts,n=p.length/2;c.strokeStyle=hexA(L.color,0.75*(1-u));c.lineWidth=1.6/s;c.beginPath();c.moveTo(p[0],p[1]);
        for(let j=1;j<n;j++)c.lineTo(p[2*j],p[2*j+1]);c.stroke();
      }
      for(let i=parts.length-1;i>=0;i--){
        const p=parts[i],u=(now-p.t0)/p.dur;
        if(u>=1){parts.splice(i,1);if(p.end!=null&&M.nodes[p.end]){const n=M.nodes[p.end];flash(n.x+4,n.cy,p.color,9)}continue}
        if(u<0)continue;
        const d=u*p.L,pt=posAt(p,d,HEAD);p.x=pt[0];p.y=pt[1];
        const tail=posAt(p,Math.max(0,d-26/s),TAIL);
        c.strokeStyle=hexA(p.color,.55);c.lineWidth=2.2*p.size/s;c.beginPath();c.moveTo(tail[0],tail[1]);c.lineTo(pt[0],pt[1]);c.stroke();
        c.fillStyle=hexA(p.color,.22);c.beginPath();c.arc(pt[0],pt[1],5.2*p.size/s,0,7);c.fill();
        c.fillStyle=p.color;c.beginPath();c.arc(pt[0],pt[1],2.1*p.size/s,0,7);c.fill();
      }
      for(let i=flashes.length-1;i>=0;i--){
        const f=flashes[i],u=(now-f.t0)/650;if(u>=1){flashes.splice(i,1);continue}
        c.strokeStyle=hexA(f.color,.9*(1-u));c.lineWidth=1.6/s;c.beginPath();c.arc(f.x,f.y,(f.r*0.4+f.r*u)/Math.max(.6,Math.min(1.6,s)),0,7);c.stroke();
      }
    }
    if(parts.length||links.length||flashes.length||queue.length||dirty)raf=requestAnimationFrame(tick);
  }
  const HEAD=[0,0],TAIL=[0,0];
  function posAt(p,d,o){
    const l1=p.P1?p.P1.len:0;
    if(p.P1&&(d<=l1||!p.P2))return at(p.P1,d,o);
    return at(p.P2,d-l1,o);
  }
  function kick(){if(!raf&&alive)raf=requestAnimationFrame(tick)}

  // ------------------------------------------------------------------------------------------------ interaksi
  function pick(px,py){
    if(!M)return null;
    const [x,y]=toWorld(px,py),cell=M.cell,r=Math.max(4,7/V.s);
    let best=null,bd=1e9;
    for(let gx=Math.floor((x-r)/cell);gx<=Math.floor((x+r)/cell);gx++)for(let gy=Math.floor((y-r)/cell);gy<=Math.floor((y+r)/cell);gy++){
      (M.grid.get(gx+'_'+gy)||[]).forEach(v=>{
        if(v>=0){const n=M.nodes[v];if(x>=n.x-2&&x<=n.x+n.w+2&&Math.abs(y-n.cy)<=9){const d=Math.abs(y-n.cy);if(d<bd){bd=d;best={t:'n',i:v}}}}
        else{const i=-1-v,d=Math.hypot(M.dots[2*i]-x,M.dots[2*i+1]-y);if(d<=r&&d<bd){bd=d;best={t:'d',i}}}
      });
    }
    return best;
  }
  function tipHtml(f){
    const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
    if(f.t==='d'){
      const S=G.src,i=f.i,kd=S.kinds[S.k[i]]||{},gp=S.groups[S.g[i]]||{},st=dotStat.get(i);
      const nm=admin&&S.name?S.name[i]:`Sumber berita #${nf(i+1)}`;
      return `<b>${esc(nm)}</b><span>${esc(kd.label||kd.k)} · ${esc(gp.label||gp.g)} · tier ${S.t[i]}</span>`+
        (admin&&S.host?`<span class="mut">${esc(S.host[i])}</span>`:'')+
        (admin&&status.dead.has(i)?'<span class="dn">istirahat (mati / menolak)</span>':admin&&status.fail.has(i)?'<span class="dn">gagal pada cek terakhir</span>':'')+
        `<span class="mut">${st?`${nf(st.n)}× diperiksa · ${nf(st.nw)} berita baru sejak peta dibuka`:'belum ada arus sejak peta dibuka'}</span>`;
    }
    const n=M.nodes[f.i],cl=M.cl[n.c]||{},ins=(M.adj[n.i]||[]).filter(k=>M.E[k].b===n.i).length,outs=(M.adj[n.i]||[]).length-ins;
    const nm=n.l||(n.k==='host'?`Host data #${nf(n.i)}`:n.id);
    const extra=[];
    if(n.k==='job'&&n.every)extra.push('tiap '+(n.every<60?n.every+' dtk':n.every<3600?Math.round(n.every/60)+' mnt':Math.round(n.every/3600)+' jam'));
    if(n.k==='ep')extra.push('menu '+(n.sg||'—')+(n.ttl?` · segar ${n.ttl} dtk`:''));
    if(n.path)extra.push(n.path);
    return `<b>${esc(nm)}</b><span>${KT[n.k]||n.k}${cl.label&&cl.label!==KT[n.k]?' · '+esc(cl.label):''}</span>`+(extra.length?`<span>${esc(extra.join(' · '))}</span>`:'')+
      (n.d?`<span class="mut">${esc(n.d)}</span>`:'')+(n.note?`<span class="mut">${esc(n.note)}</span>`:'')+
      `<span class="mut">${ins} masuk · ${outs} keluar${badges[n.id]?' · '+esc(badges[n.id]):''}</span>`;
  }
  function showTip(f,px,py){
    if(!f){tip.hidden=true;return}
    tip.innerHTML=tipHtml(f);tip.hidden=false;
    const r=tip.getBoundingClientRect();
    tip.style.left=clamp(px+14,4,Math.max(4,cw-r.width-4))+'px';tip.style.top=clamp(py+14,4,Math.max(4,chh-r.height-4))+'px';
  }
  const ptrs=new Map();let drag=null,pinch=null,moved=false;
  fx.addEventListener('wheel',e=>{e.preventDefault();const r=fx.getBoundingClientRect();zoomAt(e.clientX-r.left,e.clientY-r.top,Math.exp(-e.deltaY*0.0016))},{passive:false});
  fx.addEventListener('pointerdown',e=>{
    const r=fx.getBoundingClientRect();ptrs.set(e.pointerId,[e.clientX-r.left,e.clientY-r.top]);fx.setPointerCapture(e.pointerId);moved=false;
    if(ptrs.size===1)drag={x:e.clientX,y:e.clientY,tx:V.tx,ty:V.ty};
    if(ptrs.size===2){const [a,b]=[...ptrs.values()];pinch={d:Math.hypot(a[0]-b[0],a[1]-b[1]),s:V.s};drag=null}
  });
  fx.addEventListener('pointermove',e=>{
    const r=fx.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top;
    if(ptrs.has(e.pointerId))ptrs.set(e.pointerId,[px,py]);
    if(pinch&&ptrs.size===2){const [a,b]=[...ptrs.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]);zoomAt((a[0]+b[0])/2,(a[1]+b[1])/2,(pinch.s*d/pinch.d)/V.s);moved=true;return}
    if(drag){const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>3)moved=true;
      if(moved){V.tx=drag.tx+dx;V.ty=drag.ty+dy;clampView();dirty=true;kick();fx.style.cursor='grabbing';tip.hidden=true;return}}
    const f=pick(px,py);
    const same=(f&&hover&&f.t===hover.t&&f.i===hover.i)||(!f&&!hover);
    if(!same){hover=f;dirty=true;kick()}
    fx.style.cursor=f?'pointer':(V.s>fitS*1.01?'grab':'default');
    showTip(f||pinned,px,py);
  });
  const up=e=>{
    ptrs.delete(e.pointerId);if(ptrs.size<2)pinch=null;
    if(drag&&!moved&&e.type==='pointerup'){const r=fx.getBoundingClientRect(),f=pick(e.clientX-r.left,e.clientY-r.top);
      pinned=f&&!(pinned&&pinned.t===f.t&&pinned.i===f.i)?f:null;dirty=true;kick()}
    drag=null;fx.style.cursor='default';
  };
  fx.addEventListener('pointerup',up);fx.addEventListener('pointercancel',up);
  fx.addEventListener('pointerleave',()=>{if(!drag){hover=null;tip.hidden=!pinned;dirty=true;kick()}});
  fx.addEventListener('dblclick',e=>{e.preventDefault();pinned=null;fit()});

  // ------------------------------------------------------------------------------------------------ API
  const api={
    setGraph(g){
      if(!g||!g.nodes)return;
      if(G&&G.v===g.v)return;
      // topologi bertambah (mis. host baru teramati): zoom/geser & simpul tersemat dipertahankan, tidak melompat ke tampilan awal
      let keep=null;
      if(M&&V.s>fitS*1.02){
        const [wx,wy]=toWorld(cw/2,chh/2);let nb=null,bd=1e18;
        M.nodes.forEach(n=>{const d=(n.cx-wx)**2+(n.cy-wy)**2;if(d<bd){bd=d;nb=n}});
        if(nb)keep={rel:V.s/fitS,id:nb.id,dx:wx-nb.cx,dy:wy-nb.cy};
      }
      const pin=pinned&&M?(pinned.t==='n'?{id:M.nodes[pinned.i].id}:{d:pinned.i}):null;
      if(!G||!G.src||!g.src||G.src.n!==g.src.n)dotStat.clear();
      G=g;M=null;hover=null;pinned=null;queue.length=0;mapBadges();
      resize();relayoutIfNeeded(true);
      if(!M)return;
      const n=keep&&M.byId[keep.id];
      if(n){V.s=clamp(fitS*keep.rel,fitS*0.92,maxS());V.tx=cw/2-(n.cx+keep.dx)*V.s;V.ty=chh/2-(n.cy+keep.dy)*V.s;clampView();dirty=true;kick()}
      if(pin&&pin.id&&M.byId[pin.id])pinned={t:'n',i:M.byId[pin.id].i};
      else if(pin&&pin.d!=null&&2*pin.d+1<M.dots.length)pinned={t:'d',i:pin.d};
    },
    version:()=>G&&G.v,
    flow(d){
      if(!d||!M)return;
      if(d.st){const k=JSON.stringify(d.st);if(k!==status.key){status={dead:new Set(d.st.dead||[]),fail:new Set(d.st.fail||[]),hosts:new Set(d.st.hosts||[]),key:k};dirty=true}}
      const now=performance.now(),sn=d.now||Date.now()/1000;
      let ev=d.ev||[];
      if(ev.length>360){const keep=ev.filter(e=>!(e[0]==='p'&&(e[3]===2||e[3]===3)));ev=keep.length>360?keep.slice(-360):keep}
      ev.forEach(e=>{queue.push({at:now+clamp((e[1]-sn)*1000+LAG,0,LAG*1.6)+Math.random()*40,e})});
      queue.sort((a,b)=>a.at-b.at);
      if(queue.length>900)queue.splice(0,queue.length-900);
      kick();
    },
    pulses(st){
      if(!M||!st)return;
      const now=Date.now()/1000;
      (st.pulses||[]).forEach(p=>{const k=p.at+'|'+p.src+'|'+p.dst+'|'+p.kind;if(seenPulse.has(k))return;seenPulse.add(k);
        if(now-p.at>8||document.hidden)return;agentTrip(p.src,p.dst,p.kind==='request'?FLOWC.req:FLOWC.del)});
      if(seenPulse.size>600){seenPulse.clear();(st.pulses||[]).forEach(p=>seenPulse.add(p.at+'|'+p.src+'|'+p.dst+'|'+p.kind))}
      const C={work:'#3b82f6',ok:'#2fe0a5',idle:'#94a3b8',error:'#ff5c78',off:'#5b6170'};
      let ch=false;Object.entries(st.agents||{}).forEach(([id,a])=>{const v=C[a&&a.alive?a.status:'off']||C.off;if(agentSt['ag:'+id]!==v){agentSt['ag:'+id]=v;ch=true}});
      if(ch){dirty=true;kick()}
    },
    badges(b){let ch=false;Object.entries(b||{}).forEach(([k,v])=>{if(bsrc[k]!==v){bsrc[k]=v;ch=true}});if(ch){mapBadges();dirty=true;kick()}},
    resize(){
      if(!resize()||!M)return;
      const was=M,zoomed=V.s>fitS*1.02;
      relayoutIfNeeded(false);
      if(M===was){                                  // ukuran berubah tanpa susun ulang: belum di-zoom -> pas lagi; sudah -> tetap, dibatasi
        if(zoomed){fitS=Math.min((cw-20)/M.W,(chh-20)/M.H);clampView();dirty=true;kick()}else fit();
      }
    },
    zoom(f){zoomAt(cw/2,chh/2,f)},
    reset(){pinned=null;fit()},
    stats(){
      const now=Date.now();while(rate.length&&now-rate[0]>60000)rate.shift();
      return {parts:parts.length,perMin:rate.length,launched,events,queued:queue.length};
    },
    // uji UI: keadaan peta dalam koordinat layar (relatif kanvas)
    debug:{
      info:()=>({ready:!!M,dots:M?M.dots.length/2:0,nodes:M?M.nodes.length:0,edges:M?M.E.length:0,clusters:M?Object.values(M.cl).filter(k=>k.z).length:0,
        scale:V.s,fit:fitS,orient:M&&M.orient,world:M&&[Math.round(M.W),Math.round(M.H)],parts:parts.length,launched,events,queued:queue.length,lastSpawn,
        w:cw,h:chh}),
      dot:i=>{if(!M||i<0||i>=M.dots.length/2)return null;const [x,y]=toScreen(M.dots[2*i],M.dots[2*i+1]);return {x,y}},
      node:id=>{const n=M&&M.byId[id];if(!n)return null;const [x,y]=toScreen(n.x,n.cy);return {x,y,w:n.w*V.s}},
      particles:()=>parts.map(p=>({x:p.x!=null?toScreen(p.x,p.y)[0]:null,y:p.x!=null?toScreen(p.x,p.y)[1]:null,src:p.src,kind:p.kind,
        start:p.P1?toScreen(p.P1.pts[0],p.P1.pts[1]):p.P2?toScreen(p.P2.pts[0],p.P2.pts[1]):null})),
      overlaps:()=>{if(!M)return -1;let n=0;const a=M.nodes.filter(x=>x.k!=='hub');
        for(let i=0;i<a.length;i++)for(let j=i+1;j<a.length;j++){const p=a[i],q=a[j];if(p.x<q.x+q.w&&q.x<p.x+p.w&&Math.abs(p.cy-q.cy)<14)n++}return n},
      corridors:()=>{if(!M||!M.E)return [];const u={};M.R.forEach(w=>w&&w.forEach(q=>{if(q.m!=null){const k=q.m+'|'+q.ci;(u[k]||(u[k]={lane:q.m,ci:q.ci,span:Math.round(q.iv[1]-q.iv[0]),n:0})).n++}}));return Object.values(u)},
      clusterBoxes:()=>M?Object.values(M.cl).filter(k=>k.z).map(k=>({id:k.id,x:k.x,y:k.y,w:k.w,h:k.h})):[],
      // titik uji di kotak klaster yang ikut "terisi" penanda simpul padahal jauh dari setiap simpul = isian bocor
      // (mis. lingkaran agent tersambung garis jadi poligon). Harus 0.
      markLeak:()=>{if(!M)return -1;const c=document.createElement('canvas').getContext('2d');let n=0;
        Object.values(M.cl).forEach(k=>{if(!k.z)return;const ns=M.nodes.filter(q=>q.c===k.id&&q.k!=='hub'),p=ns.length&&M.marks.get(ns[0].col);if(!p)return;
          for(let x=k.x;x<=k.x+k.w;x+=4)for(let y=k.y;y<=k.y+k.h;y+=4)
            if(c.isPointInPath(p,x,y)&&!ns.some(q=>x>=q.x-2&&x<=q.x+10&&Math.abs(y-q.cy)<=6))n++});
        return n},
      play:ev=>{(ev||[]).forEach(e=>playEvent(e));kick()},
    },
    destroy(){alive=false;if(raf)cancelAnimationFrame(raf);raf=0;base.remove();fx.remove();tip.remove();if(host.__sm===api)delete host.__sm},
  };
  resize();
  host.__sm=api;                                // uji UI membaca keadaan peta lewat elemen induk
  return api;
};
})();
