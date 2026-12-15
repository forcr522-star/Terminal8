// =====================================================================================================================
// MENU CHART · KERANGKA ALAT GAMBAR (drawing)
//   Gambar disimpan dalam koordinat DATA (waktu detik UTC + harga), bukan piksel -> tetap di tempatnya saat zoom/geser,
//   ganti timeframe, atau dibuka di chart lain dengan pair yang sama. Setiap alat (tooldefs.js) hanya mendefinisikan
//   geometri sebagai daftar primitif (garis, poligon, elips, kurva, teks); render, hit-test, seleksi, geser titik/objek,
//   magnet OHLC, undo, properti & visibilitas per timeframe ditangani di sini untuk semua alat.
// =====================================================================================================================
(function(){
'use strict';
const h=T.h,CE=T.CE,CS=T.CS;
const CT=T.CT={TOOLS:{},GROUPS:[]};
CT.state={tool:'cursor',cur:'cross',magnet:0,stay:false,lockAll:false,hideAll:false};
const SL=new Set();
CT.onState=fn=>{SL.add(fn);return ()=>SL.delete(fn)};
CT.set=(k,v)=>{CT.state[k]=v;SL.forEach(fn=>{try{fn(k,v)}catch(e){console.error(e)}})};
CT.layers=new Set();
CT.def=(name,spec)=>{spec.name=name;CT.TOOLS[name]=spec;return spec};
// gaya bawaan per alat: template yang ditandai "bawaan" (★, tersimpan di database & ikut cadangan). Versi lama menyimpannya
// hanya di browser (UDK) -> dipakai bila belum ada template bawaan, dan dipindahkan ke template oleh data.js.
CT.UDK='tm.chart.tooldef.v1';
CT.defTpl=tool=>(CS.tpl&&CS.tpl.defaultFor(tool))||null;
CT.userDef=tool=>{const t=CT.defTpl(tool);if(t)return CS.clone(t.s||{});const all=CS.owner==='admin'?T.ls.get(CT.UDK,{})||{}:{};return Object.assign({},all[tool]||{})};   // gaya lama per browser = milik admin
// gambar baru: gaya + visibilitas timeframe dari template bawaan (timeframe tempat menggambar selalu terlihat)
CT.newStyle=(D,tf)=>{D.s=CT.userDef(D.tool);const t=CT.defTpl(D.tool);if(t&&t.tfh&&t.tfh.length){const h=t.tfh.filter(x=>x!==tf);if(h.length)D.tfh=h}return D};

// ------------------------------------------------------------------ geometri
const G=CT.G={};
G.dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
G.mid=(a,b)=>({x:(a.x+b.x)/2,y:(a.y+b.y)/2});
G.add=(a,v,k=1)=>({x:a.x+v.x*k,y:a.y+v.y*k});
G.sub=(a,b)=>({x:a.x-b.x,y:a.y-b.y});
G.lerp=(a,b,t)=>({x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t});
G.dSeg=(p,a,b)=>{const dx=b.x-a.x,dy=b.y-a.y,l=dx*dx+dy*dy;let t=l?((p.x-a.x)*dx+(p.y-a.y)*dy)/l:0;t=t<0?0:t>1?1:t;return Math.hypot(a.x+t*dx-p.x,a.y+t*dy-p.y)};
G.inPoly=(p,pts)=>{let ins=false;for(let i=0,j=pts.length-1;i<pts.length;j=i++){const a=pts[i],b=pts[j];if(((a.y>p.y)!==(b.y>p.y))&&(p.x<(b.x-a.x)*(p.y-a.y)/((b.y-a.y)||1e-12)+a.x))ins=!ins}return ins};
// perpanjang segmen a-b ke tepi area gambar (kiri/kanan sesuai arah a->b)
G.extend=(a,b,eL,eR,W,H)=>{
  if(!eL&&!eR)return [a,b];
  const dx=b.x-a.x,dy=b.y-a.y;
  if(Math.abs(dx)<1e-9&&Math.abs(dy)<1e-9)return [a,b];
  let tin=-Infinity,tout=Infinity;const M=6;
  if(Math.abs(dx)>1e-9){const t1=(-M-a.x)/dx,t2=(W+M-a.x)/dx;tin=Math.max(tin,Math.min(t1,t2));tout=Math.min(tout,Math.max(t1,t2))}
  if(Math.abs(dy)>1e-9){const t1=(-M-a.y)/dy,t2=(H+M-a.y)/dy;tin=Math.max(tin,Math.min(t1,t2));tout=Math.min(tout,Math.max(t1,t2))}
  if(!(tout>tin))return [a,b];
  const s=eL?Math.min(0,tin):0,e=eR?Math.max(1,tout):1;
  return [{x:a.x+dx*s,y:a.y+dy*s},{x:a.x+dx*e,y:a.y+dy*e}];
};
G.rdp=(pts,eps)=>{                                  // penyederhanaan garis bebas (Ramer-Douglas-Peucker)
  if(pts.length<3)return pts;
  const keep=new Uint8Array(pts.length);keep[0]=keep[pts.length-1]=1;
  const st=[[0,pts.length-1]];
  while(st.length){const [a,b]=st.pop();let md=0,mi=-1;for(let i=a+1;i<b;i++){const d=G.dSeg(pts[i],pts[a],pts[b]);if(d>md){md=d;mi=i}}if(md>eps&&mi>0){keep[mi]=1;st.push([a,mi],[mi,b])}}
  return pts.filter((_,i)=>keep[i]);
};
G.rr=(c,x,y,w,hh,r)=>{c.beginPath();if(c.roundRect)c.roundRect(x,y,w,hh,r);else c.rect(x,y,w,hh)};
const DASH={0:[],1:[7,5],2:[2,3],3:[10,4,2,4]};
const stroke=(c,col,w,d)=>{c.strokeStyle=col;c.lineWidth=w;const ds=DASH[d|0]||[];c.setLineDash(ds.length?ds.map(v=>v*Math.max(1,w*0.6)):ds)};
const head=(c,a,b,size,col)=>{const an=Math.atan2(b.y-a.y,b.x-a.x);c.save();c.setLineDash([]);c.fillStyle=col;c.beginPath();c.moveTo(b.x,b.y);
  c.lineTo(b.x-size*Math.cos(an-0.4),b.y-size*Math.sin(an-0.4));c.lineTo(b.x-size*Math.cos(an+0.4),b.y-size*Math.sin(an+0.4));c.closePath();c.fill();c.restore()};
const curvePts=q=>{const out=[];const N=32;for(let i=0;i<=N;i++){const t=i/N,u=1-t;
  if(q.k==='q')out.push({x:u*u*q.a.x+2*u*t*q.cp.x+t*t*q.b.x,y:u*u*q.a.y+2*u*t*q.cp.y+t*t*q.b.y});
  else out.push({x:u*u*u*q.a.x+3*u*u*t*q.c1.x+3*u*t*t*q.c2.x+t*t*t*q.b.x,y:u*u*u*q.a.y+3*u*u*t*q.c1.y+3*u*t*t*q.c2.y+t*t*t*q.b.y})}return out};
function text(c,q,S){
  const fs=q.fs||S.fs||12,lines=String(q.s==null?'':q.s).split('\n'),lh=Math.round(fs*1.3);
  c.font=(q.b||(q.b==null&&S.b)?'700 ':'500 ')+fs+'px '+(q.mono?T.MONO:T.FONT);
  let w=0;for(const l of lines)w=Math.max(w,c.measureText(l).width);
  const pad=q.pad!=null?q.pad:(q.bg?Math.round(fs*0.45):0),bw=w+pad*2,bh=lines.length*lh+pad*2;
  const bx=q.al==='center'?q.x-bw/2:q.al==='right'?q.x-bw:q.x,by=q.bl==='middle'?q.y-bh/2:q.bl==='bottom'?q.y-bh:q.y;
  q._box={x:bx,y:by,w:bw,h:bh};
  if(q.bg){c.fillStyle=q.bg;G.rr(c,bx,by,bw,bh,q.r!=null?q.r:4);c.fill()}
  if(q.bd){c.setLineDash([]);c.lineWidth=1;c.strokeStyle=q.bd;G.rr(c,bx+0.5,by+0.5,bw-1,bh-1,q.r!=null?q.r:4);c.stroke()}
  c.fillStyle=q.c||S.tc||S.c;c.textBaseline='middle';c.textAlign='left';
  lines.forEach((l,i)=>c.fillText(l,bx+pad,by+pad+i*lh+lh/2));
}
CT.render=(c,prims,S,E,hl)=>{
  for(const q of prims){
    if(q.k==='ay'||q.k==='ax')continue;
    const col=q.c||S.c,w=(q.w!=null?q.w:S.w)||1,d=q.d!=null?q.d:(S.d||0),lw=w+(hl&&!q.f?1:0);
    c.globalAlpha=q.a!=null?q.a:1;
    switch(q.k){
      case 'l':{const [a,b]=G.extend(q.a,q.b,q.eL,q.eR,E.pw,E.ph);q._a=a;q._b=b;stroke(c,col,lw,d);c.lineCap='butt';c.beginPath();c.moveTo(a.x,a.y);c.lineTo(b.x,b.y);c.stroke();
        if(q.ah)head(c,q.a,q.b,Math.max(9,w*4),col);if(q.at)head(c,q.b,q.a,Math.max(9,w*4),col);break}
      case 'pl':{const P=q.pts;if(!P||P.length<2)break;c.beginPath();c.moveTo(P[0].x,P[0].y);for(let i=1;i<P.length;i++)c.lineTo(P[i].x,P[i].y);if(q.close)c.closePath();
        if(q.f){c.fillStyle=q.f;c.fill()}if(q.c!==false){stroke(c,col,lw,d);c.lineJoin='round';c.lineCap='round';c.stroke()}
        if(q.ah)head(c,P[P.length-2],P[P.length-1],Math.max(9,w*4),col);break}
      case 'e':{c.beginPath();c.ellipse(q.x,q.y,Math.max(0.5,Math.abs(q.rx)),Math.max(0.5,Math.abs(q.ry)),q.rot||0,q.a0||0,q.a1==null?Math.PI*2:q.a1,!!q.ccw);
        if(q.f){c.fillStyle=q.f;c.fill()}if(q.c!==false){stroke(c,col,lw,d);c.stroke()}break}
      case 'q':case 'cb':{c.beginPath();c.moveTo(q.a.x,q.a.y);if(q.k==='q')c.quadraticCurveTo(q.cp.x,q.cp.y,q.b.x,q.b.y);else c.bezierCurveTo(q.c1.x,q.c1.y,q.c2.x,q.c2.y,q.b.x,q.b.y);
        if(q.f){c.closePath();c.fillStyle=q.f;c.fill()}if(q.c!==false){stroke(c,col,lw,d);c.stroke()}break}
      case 't':text(c,q,S);break;
      case 'bars':{                                   // candle mini (bars pattern)
        const bw=Math.max(1,q.bw*0.7);
        for(const b of q.list){c.fillStyle=b.up?q.cu:q.cd;c.fillRect(b.x-0.5,Math.min(b.yh,b.yl),1,Math.max(1,Math.abs(b.yl-b.yh)));
          c.fillRect(b.x-bw/2,Math.min(b.yo,b.yc),bw,Math.max(1,Math.abs(b.yc-b.yo)))}
        break}
    }
  }
  c.globalAlpha=1;c.setLineDash([]);
};
CT.hit=(prims,p,tol)=>{
  for(const q of prims){
    if(q.nohit)continue;
    switch(q.k){
      case 'l':if(G.dSeg(p,q._a||q.a,q._b||q.b)<=tol)return true;break;
      case 'pl':{const P=q.pts;if(!P)break;for(let i=0;i+1<P.length;i++)if(G.dSeg(p,P[i],P[i+1])<=tol+(q.w||0)/2)return true;
        if(q.close&&P.length>2&&G.dSeg(p,P[P.length-1],P[0])<=tol)return true;if(q.f&&P.length>2&&G.inPoly(p,P))return true;break}
      case 'e':{const dx=p.x-q.x,dy=p.y-q.y,r0=-(q.rot||0),x=dx*Math.cos(r0)-dy*Math.sin(r0),y=dx*Math.sin(r0)+dy*Math.cos(r0);
        const rx=Math.max(1,Math.abs(q.rx)),ry=Math.max(1,Math.abs(q.ry)),r=Math.sqrt(x*x/(rx*rx)+y*y/(ry*ry));
        if(q.a0!=null||q.a1!=null){let an=Math.atan2(y/ry,x/rx);const a0=q.a0||0,a1=q.a1==null?Math.PI*2:q.a1;
          const nrm=v=>((v%(Math.PI*2))+Math.PI*2)%(Math.PI*2);const s=nrm(q.ccw?a1:a0),e=nrm(q.ccw?a0:a1),A=nrm(an);
          const inside=s<=e?(A>=s&&A<=e):(A>=s||A<=e);if(inside&&Math.abs(r-1)*Math.min(rx,ry)<=tol)return true;}
        else{if(Math.abs(r-1)*Math.min(rx,ry)<=tol)return true;if(q.f&&r<=1)return true}break}
      case 'q':case 'cb':{const P=curvePts(q);for(let i=0;i+1<P.length;i++)if(G.dSeg(p,P[i],P[i+1])<=tol)return true;if(q.f&&G.inPoly(p,P))return true;break}
      case 't':{const b=q._box;if(b&&p.x>=b.x-3&&p.x<=b.x+b.w+3&&p.y>=b.y-3&&p.y<=b.y+b.h+3)return true;break}
      case 'bars':{const b=q.box;if(b&&p.x>=b.x&&p.x<=b.x+b.w&&p.y>=b.y&&p.y<=b.y+b.h)return true;break}
    }
  }
  return false;
};
// pegangan kotak (8 titik) untuk alat 2-titik berbentuk kotak
const boxHandles=P=>{const [a,b]=P;const x0=a.x,x1=b.x,y0=a.y,y1=b.y,xm=(x0+x1)/2,ym=(y0+y1)/2;
  return [{x:x0,y:y0,k:0},{x:x1,y:y1,k:1},{x:x1,y:y0,k:'x1y0'},{x:x0,y:y1,k:'x0y1'},{x:xm,y:y0,k:'ym0'},{x:xm,y:y1,k:'ym1'},{x:x0,y:ym,k:'xm0'},{x:x1,y:ym,k:'xm1'}]};
const boxDrag=(D,k,q)=>{const A=D.pts[0],B=D.pts[1];
  if(k==='x1y0'){B.t=q.t;A.p=q.p}else if(k==='x0y1'){A.t=q.t;B.p=q.p}else if(k==='ym0')A.p=q.p;else if(k==='ym1')B.p=q.p;else if(k==='xm0')A.t=q.t;else if(k==='xm1')B.t=q.t};

// ------------------------------------------------------------------ format bantu untuk label
CT.fmt={
  pct:(a,b)=>{if(!a)return '—';const v=(b-a)/Math.abs(a)*100;return (v>=0?'+':'')+v.toFixed(2)+'%'},
  sgn:(v,f)=>(v>=0?'+':'')+f(v),
  ang:(a,b)=>Math.round(Math.atan2(a.y-b.y,b.x-a.x)*180/Math.PI),
};

// ------------------------------------------------------------------ LAPISAN GAMBAR PER CHART
class Layer{
  constructor(chart,app){
    this.c=chart;this.app=app||{};this.store=null;this.sel=null;this.hov=null;this.g=null;this.draft=null;this.temp=null;this.cache=new Map();this.unsub=null;
    chart.layer=this;CT.layers.add(this);
  }
  destroy(){CT.layers.delete(this);if(this.unsub)this.unsub()}
  setStore(s){
    if(this.unsub)this.unsub();
    this.store=s;this.sel=null;this.hov=null;this.draft=null;this.g=null;this.temp=null;
    this.unsub=s?s.on((kind,id)=>{if(this.sel&&!s.get(this.sel)){this.sel=null;this._selChanged()}this.c.invalidate();if(kind!=='live'&&id&&id===this.sel)this._selChanged()}):null;
    this.c.invalidate();this._selChanged();
  }
  E(){
    const c=this.c;
    return {c,pw:c.pw,ph:c.ph,th:c.th,prec:c.prec,tf:c.tf,sec:c.sec,tz:c.th.tz,bs:c.bs,lim:c.lim,bars:c.bars,hasVol:c.hasVol,sel:this.sel,hov:this.hov,
      fp:v=>CE.fmtPrice(v,c.prec),x:i=>c.xOf(i),i:x=>c.iOf(x),y:p=>c.toY(p),p:y=>c.fromY(y),xt:t=>c.xOfT(t),it:t=>c.iOfT(t),ti:i=>c.tOfI(i)};
  }
  visible(D){
    if(D.hide&&this.sel!==D.id)return false;
    if(CT.state.hideAll)return false;
    if(D.tfh&&D.tfh.length&&D.tfh.includes(this.c.tf))return false;
    return !!CT.TOOLS[D.tool];
  }
  pts(D,E){const tl=CT.TOOLS[D.tool];if(tl&&tl.scr)return D.pts.map(q=>({x:q.t*E.pw,y:q.p*E.ph}));return D.pts.map(q=>({x:E.xt(q.t),y:E.y(q.p)}))}
  style(D){const tl=CT.TOOLS[D.tool];return Object.assign({},tl&&tl.def,D.s)}
  geo(D,E){
    const tl=CT.TOOLS[D.tool];if(!tl)return {P:[],S:{},prims:[]};
    const P=this.pts(D,E),S=this.style(D);
    let prims=[];try{prims=tl.geo(P,D,S,E)||[]}catch(e){console.error(D.tool,e)}
    return {P,S,prims};
  }
  draw(ctx){
    this.cache.clear();
    const s=this.store;if(!s||!this.c.bars.length)return;
    const E=this.E();
    for(const D of s.list()){
      if(!this.visible(D))continue;
      const g=this.geo(D,E);this.cache.set(D.id,g);
      ctx.save();if(D.hide)ctx.globalAlpha=0.35;CT.render(ctx,g.prims,g.S,E,this.hov===D.id&&this.sel!==D.id);ctx.restore();
    }
    if(this.draft){const g=this.geo(this.draft,E);ctx.save();CT.render(ctx,g.prims,g.S,E,false);ctx.restore();this._handles(ctx,g.P.slice(0,-1).map((p,i)=>({x:p.x,y:p.y,k:i})),'#9aa6b8')}
    const D=this.sel&&s.get(this.sel);
    if(D&&this.cache.has(D.id)){const g=this.cache.get(D.id);this._handles(ctx,this.handles(D,g,E),D.lock||CT.state.lockAll?'#7f8da3':this.c.th.sel)}
    if(this.temp)this._temp(ctx,E);
  }
  handles(D,g,E){
    const tl=CT.TOOLS[D.tool];if(!tl||tl.noh)return [];
    if(tl.hdl)return tl.hdl(g.P,D,g.S,E);
    if(tl.box)return boxHandles(g.P);
    return g.P.map((p,i)=>({x:p.x,y:p.y,k:i}));
  }
  _handles(c,hs,col){
    const touch=matchMedia('(pointer:coarse)').matches,r=touch?6.5:4.5;
    c.save();c.setLineDash([]);
    for(const p of hs){c.beginPath();c.arc(p.x,p.y,r,0,Math.PI*2);c.fillStyle=this.c.th.bg;c.fill();c.lineWidth=2;c.strokeStyle=col;c.stroke()}
    c.restore();
  }
  // label sumbu: garis horizontal/vertikal + rentang titik gambar terpilih
  drawAxis(c){
    const s=this.store;if(!s)return;
    const th=this.c.th,pw=this.c.pw,ph=this.c.ph,W=this.c.W,axH=this.c.axH,fs=th.fs;
    const ink=bg=>{const x=CE.hexOf(bg),n=parseInt(x.slice(1),16);return (0.299*(n>>16&255)+0.587*(n>>8&255)+0.114*(n&255))>150?'#0b0f17':'#ffffff'};
    const yl=(p,col)=>{const y=this.c.toY(p);if(y<0||y>ph)return;c.font=this.c.font();const hh=fs+8,y0=CE.clamp(y-hh/2,0,ph-hh);c.fillStyle=col;G.rr(c,pw+1,y0,W-pw-2,hh,3);c.fill();
      c.fillStyle=ink(col);c.textAlign='left';c.textBaseline='middle';c.fillText(CE.fmtPrice(p,this.c.prec),pw+7,y0+hh/2)};
    const xl=(t,col)=>{const x=this.c.xOfT(t);if(x<0||x>pw)return;c.font=this.c.font();const txt=CE.fmtTime(t,th.tz,this.c.tf),tw=c.measureText(txt).width+12,x0=CE.clamp(x-tw/2,0,pw-tw);
      c.fillStyle=col;G.rr(c,x0,ph+2,tw,axH-4,3);c.fill();c.fillStyle=ink(col);c.textAlign='center';c.textBaseline='middle';c.fillText(txt,x0+tw/2,ph+axH/2)};
    for(const [id,g] of this.cache){
      for(const q of g.prims){if(q.k==='ay')yl(q.p,q.c||g.S.c);else if(q.k==='ax')xl(q.t,q.c||g.S.c)}
    }
    const D=this.sel&&s.get(this.sel),g=D&&this.cache.get(D.id),tl=D&&CT.TOOLS[D.tool];
    if(g&&tl&&!tl.scr&&!tl.noh&&D.pts.length<=12){
      const ys=D.pts.map(q=>this.c.toY(q.p)),xs=D.pts.map(q=>this.c.xOfT(q.t));
      c.save();c.fillStyle=CE.rgba(th.sel,0.16);
      const y0=Math.max(0,Math.min(...ys)),y1=Math.min(ph,Math.max(...ys)),x0=Math.max(0,Math.min(...xs)),x1=Math.min(pw,Math.max(...xs));
      if(y1>y0)c.fillRect(pw+1,y0,W-pw-2,y1-y0);if(x1>x0)c.fillRect(x0,ph+1,x1-x0,axH-2);c.restore();
      if(tl.axis!==false){for(const q of D.pts){yl(q.p,th.sel);xl(q.t,th.sel)}}
    }
  }
  _temp(c,E){
    const t=this.temp;if(!t||!t.b)return;
    if(t.k==='zoom'){c.save();c.fillStyle='rgba(70,140,255,0.12)';c.strokeStyle='#4a8cff';c.setLineDash([4,3]);const x=Math.min(t.a.x,t.b.x),y=Math.min(t.a.y,t.b.y);
      c.fillRect(x,y,Math.abs(t.b.x-t.a.x),Math.abs(t.b.y-t.a.y));c.strokeRect(x,y,Math.abs(t.b.x-t.a.x),Math.abs(t.b.y-t.a.y));c.restore();return}
    const D={tool:'measure',pts:[t.a,t.b],s:{}},g=this.geo(D,E);c.save();CT.render(c,g.prims,g.S,E,false);c.restore();
  }
  // ---------------------------------------------------------------- titik: snap ke bar + magnet OHLC
  // magnet efektif: 0 mati · 1 lemah (dekat OHLC) · 2 kuat (selalu OHLC). Tahan Ctrl (Mac: Cmd) = titik presisi:
  // magnet mati / lemah -> kuat (titik menempel tepat di O/H/L/C candle di bawah kursor); magnet kuat -> lepas sementara.
  magOf(e){const m=CT.state.magnet|0;return e&&(e.ctrlKey||e.metaKey)?(m===2?0:2):m}
  // harga O/H/L/C terdekat (jarak layar) dari bar ke-i, atau null bila tidak menempel
  _magP(p,i,M){
    const c=this.c,k=Math.round(i);if(!M||k<0||k>c.lim)return null;
    const r=c.series()[k];if(!r)return null;
    let best=null,bd=1e9;for(const v of [r[1],r[2],r[3],r[4]]){const dd=Math.abs(c.toY(v)-p.y);if(dd<bd){bd=dd;best=v}}
    return M>=2||bd<=24?best:null;
  }
  snap(p,e,free){
    const c=this.c;let i=c.iOf(p.x);if(!free)i=Math.round(i);
    let price=c.fromY(p.y);
    if(!free){const m=this._magP(p,i,this.magOf(e));if(m!=null)price=m}
    return {t:c.tOfI(i),p:price};
  }
  _xy(q,tl){const c=this.c;return tl&&tl.scr?{x:q.t*c.pw,y:q.p*c.ph}:{x:c.xOfT(q.t),y:c.toY(q.p)}}
  // tahan Shift = garis lurus: dikunci horizontal (harga sama dengan titik acuan) atau vertikal (waktu sama) mengikuti
  // arah gerak terbesar di layar. Vertikal + magnet: harga menempel ke O/H/L/C candle titik acuan.
  _straight(q,o,tl,p,e){
    const a=this._xy(q,tl),b=this._xy(o,tl);
    if(Math.abs(a.y-b.y)>Math.abs(a.x-b.x)){
      q.t=o.t;
      if(p&&!(tl&&(tl.scr||tl.free))){const m=this._magP(p,this.c.iOfT(o.t),this.magOf(e));if(m!=null)q.p=m}
    }else q.p=o.p;
    return q;
  }
  // sedang menempatkan / menggeser titik gambar (alat gambar aktif, draf, pegangan, pengukur)?
  _placing(){
    const g=this.g,ok=t=>!!(t&&!t.free&&!t.scr);
    if(this.draft)return ok(CT.TOOLS[this.draft.tool]);
    if(g&&g.k==='handle'){const D=this.store&&this.store.get(g.id);return ok(D&&CT.TOOLS[D.tool])}
    if(g&&g.k==='move')return false;
    if(this.temp&&this.temp.live)return this.temp.k==='measure';
    const st=CT.state,t=CT.TOOLS[st.tool];
    return st.tool==='measure'||ok(t)&&!t.hidden;
  }
  // crosshair ikut ke titik yang akan ditempatkan (magnet Ctrl / garis lurus Shift) -> harga di sumbu = harga titik.
  // snap=true bila titik tidak sama dengan posisi kursor (chart menandainya dengan lingkaran kecil).
  crossSnap(p){
    if(!p||!this.store||!this.c.bars.length||!this._placing())return null;
    const c=this.c,D=this.draft,g=this.g;let q=null;
    if(D)q=D.pts[D.pts.length-1];
    else if(g&&g.k==='handle'&&typeof g.key==='number'){const H=this.store.get(g.id);q=H&&H.pts[g.key]}
    else if(this.temp&&this.temp.live&&this.temp.k==='measure')q=this.temp.b;
    if(!q)q=this.snap(p,this.mods);
    const x=c.xOfT(q.t),y=c.toY(q.p);
    if(!isFinite(x)||!isFinite(y))return null;
    return {x,y,snap:Math.abs(y-p.y)>0.75||Math.abs(x-c.xOf(Math.round(c.iOf(p.x))))>0.75};
  }
  // Ctrl / Shift ditekan atau dilepas tanpa menggeser mouse: pratinjau gambar & crosshair langsung menyesuaikan
  modChange(m){
    this.mods=m;const p=this.lastP;if(!p||!this.store||this.c.dead)return;
    const g=this.g;
    if(this.draft&&(!g||g.k==='create'))this._updDraft(m,p);
    else if(g&&(g.k==='handle'||g.k==='move'||g.k==='temp'))this.move(m,p);
    this.c.redrawOv();
  }
  _hitAny(p,tol){
    const s=this.store;if(!s)return null;
    const list=s.list();
    for(let k=list.length-1;k>=0;k--){const D=list[k],g=this.cache.get(D.id);if(g&&CT.hit(g.prims,p,tol))return D.id}
    return null;
  }
  _handleAt(p,tol){
    const D=this.sel&&this.store&&this.store.get(this.sel);if(!D)return null;
    const g=this.cache.get(D.id);if(!g)return null;
    for(const hd of this.handles(D,g,this.E()))if(Math.hypot(hd.x-p.x,hd.y-p.y)<=tol+4)return {D,k:hd.k};
    return null;
  }
  locked(D){return !!(D&&(D.lock||CT.state.lockAll))}
  // ---------------------------------------------------------------- pointer (dipanggil Chart)
  down(e,p){
    this.mods=e;this.lastP=p;
    const st=CT.state,s=this.store;if(!s)return false;
    const touch=e.pointerType!=='mouse',tol=touch?14:6;
    if(this.draft){this._placeNext(e,p);return true}
    if(this.temp&&this.temp.k==='measure'&&!this.temp.live){this.temp=null;this.c.invalidate();if(st.tool==='cursor')return true}
    if(st.tool==='measure'||(e.shiftKey&&st.tool==='cursor')){const q=this.snap(p,e);this.temp={k:'measure',a:q,b:q,live:true};this.g={k:'temp'};this.c.invalidate();return true}
    if(st.tool==='zoomin'){this.temp={k:'zoom',a:p,b:p,live:true};this.g={k:'temp'};return true}
    if(st.tool==='eraser'){const id=this._hitAny(p,tol);if(id){const D=s.get(id);if(D&&!this.locked(D))s.del(id)}this.g={k:'none'};return true}
    if(CT.TOOLS[st.tool]&&!CT.TOOLS[st.tool].hidden){this._startCreate(e,p,st.tool);return true}
    const hd=this._handleAt(p,tol);
    if(hd&&!this.locked(hd.D)){this.g={k:'handle',id:hd.D.id,key:hd.k,before:CS.clone(CS.pack(hd.D)),start:p,moved:false};return true}
    const id=this._hitAny(p,tol);
    if(id){
      this.select(id);const D=s.get(id);
      if(!this.locked(D))this.g={k:'move',id,before:CS.clone(CS.pack(D)),orig:D.pts.map(q=>({t:q.t,p:q.p})),start:p,moved:false,i0:D.pts.map(q=>this.c.iOfT(q.t)),y0:D.pts.map(q=>this.c.toY(q.p))};
      else this.g={k:'none'};
      return true;
    }
    return false;
  }
  move(e,p){
    this.mods=e;this.lastP=p;
    const g=this.g;if(!g)return;
    if(g.k==='create'){this._updDraft(e,p);return}
    if(g.k==='free'){const D=this.draft;if(!D)return;const lp=g.last;if(Math.hypot(p.x-lp.x,p.y-lp.y)<2)return;g.last=p;g.scr.push(p);D.pts.push(this.snap(p,e,true));this.c.invalidate();return}
    if(g.k==='temp'){const t=this.temp;if(!t)return;t.b=t.k==='zoom'?p:this.snap(p,e);this.c.invalidate();return}
    const D=this.store&&this.store.get(g.id);if(!D)return;
    const tl=CT.TOOLS[D.tool];
    if(g.k==='handle'){
      if(!g.moved&&Math.hypot(p.x-g.start.x,p.y-g.start.y)<2)return;g.moved=true;
      const q=tl.scr?{t:CE.clamp(p.x/this.c.pw,0,1),p:CE.clamp(p.y/this.c.ph,0,1)}:this.snap(p,e,tl.free);
      if(tl.drag)tl.drag(D,g.key,q,this.E(),p);
      else if(typeof g.key==='number'){if(e.shiftKey&&D.pts.length>1)this._straight(q,D.pts[g.key?g.key-1:1],tl,p,e);D.pts[g.key]=q}
      else boxDrag(D,g.key,q);
      this.store.touch(D);return;
    }
    if(g.k==='move'){
      if(!g.moved&&Math.hypot(p.x-g.start.x,p.y-g.start.y)<3)return;g.moved=true;
      let dx=p.x-g.start.x,dy=p.y-g.start.y;
      if(e.shiftKey){if(Math.abs(dx)>=Math.abs(dy))dy=0;else dx=0}
      if(tl.scr)D.pts=g.orig.map(q=>({t:CE.clamp(q.t+dx/this.c.pw,0,1),p:CE.clamp(q.p+dy/this.c.ph,0,1)}));
      else{const di=tl.free?dx/this.c.bs:Math.round(dx/this.c.bs);D.pts=g.orig.map((q,k)=>({t:this.c.tOfI(g.i0[k]+di),p:this.c.fromY(g.y0[k]+dy)}))}
      this.store.touch(D);
    }
  }
  up(e,p,cancel){
    const g=this.g;this.g=null;if(!g)return;
    if(g.k==='create'){if(cancel){this.cancel();return}this._createUp(e,p,g);return}
    if(g.k==='free'){const D=this.draft;if(!D||cancel){this.draft=null;this.c.invalidate();return}
      const keep=G.rdp(g.scr,0.8),set=new Set(keep);D.pts=D.pts.filter((_,i)=>set.has(g.scr[i]));this._finish(D);return}
    if(g.k==='temp'){const t=this.temp;if(!t)return;t.live=false;
      if(t.k==='zoom'){this.temp=null;if(!cancel&&Math.abs(t.b.x-t.a.x)>8)this._zoomTo(t.a,t.b);CT.set('tool','cursor');this.c.invalidate()}
      else if(CT.state.tool==='measure'&&!CT.state.stay)CT.set('tool','cursor');
      return}
    if(g.k==='handle'||g.k==='move'){const D=this.store&&this.store.get(g.id);if(!D)return;
      if(cancel){Object.assign(D,CS.clone(g.before));this.store.touch(D);return}
      if(g.moved)this.store.commit(D,g.before);}
  }
  click(){if(this.temp&&!this.temp.live){this.temp=null;this.c.invalidate()}if(this.sel)this.select(null)}
  dbl(e,p){
    const id=this._hitAny(p,e.pointerType==='touch'?14:6)||this.sel;
    if(!id)return;const D=this.store.get(id);if(!D)return;
    const tl=CT.TOOLS[D.tool];
    if(tl&&tl.edit)CT.editText(D,this);else CT.openProps(D,this);
  }
  hover(p,e){
    this.lastP=p||null;if(e)this.mods=e;
    if(this.draft){if(p)this._updDraft(e||{},p);return 'crosshair'}
    const st=CT.state;
    if(!p){if(this.hov){this.hov=null;this.c.invalidate()}return null}
    if(CT.TOOLS[st.tool]||st.tool==='measure'||st.tool==='zoomin')return 'crosshair';
    const hd=this._handleAt(p,6);
    if(hd)return this.locked(hd.D)?'not-allowed':'pointer';
    const id=this._hitAny(p,6);
    if(id!==this.hov){this.hov=id;this.c.invalidate()}
    if(st.tool==='eraser')return id?'pointer':'cell';
    if(!id)return null;
    return this.locked(this.store.get(id))?'default':'move';
  }
  cancel(){
    const D=this.draft;
    if(D){const tl=CT.TOOLS[D.tool];this.draft=null;this.g=null;
      if(tl.n===-1&&D.pts.length>2){D.pts.pop();this._finish(D);return}}
    this.temp=null;this.c.invalidate();
  }
  // ---------------------------------------------------------------- membuat gambar
  _startCreate(e,p,tool){
    const tl=CT.TOOLS[tool],q=tl.scr?{t:CE.clamp(p.x/this.c.pw,0,1),p:CE.clamp(p.y/this.c.ph,0,1)}:this.snap(p,e,tl.free);
    const D=CT.newStyle({id:CS.newId(),tool,pts:[q],c:Date.now()},this.c.tf);
    if(tl.txt!=null)D.txt=tl.txt;
    if(tl.n===0){this.draft=D;this.g={k:'free',last:p,scr:[p]};this.c.invalidate();return}
    if(tl.create){tl.create(D,q,this.E());this._finish(D);return}
    if(tl.n===1){this._finish(D);return}
    D.pts.push({t:q.t,p:q.p});
    this.draft=D;this.g={k:'create',start:p,drag:false};this.c.invalidate();
  }
  _updDraft(e,p){
    const D=this.draft;if(!D)return;const tl=CT.TOOLS[D.tool];
    let q=tl.scr?{t:CE.clamp(p.x/this.c.pw,0,1),p:CE.clamp(p.y/this.c.ph,0,1)}:this.snap(p,e,tl.free);
    if(e&&e.shiftKey&&D.pts.length>=2)this._straight(q,D.pts[D.pts.length-2],tl,p,e);
    D.pts[D.pts.length-1]=q;
    if(this.g&&this.g.k==='create'&&!this.g.drag&&Math.hypot(p.x-this.g.start.x,p.y-this.g.start.y)>6)this.g.drag=true;
    this.c.invalidate();
  }
  _createUp(e,p,g){
    const D=this.draft;if(!D)return;const tl=CT.TOOLS[D.tool];
    if(this._wasDrag(p,g)){                                     // tekan-geser-lepas: titik ditempatkan saat dilepas
      if(tl.n>0&&D.pts.length>=tl.n){this._finish(D);return}
      D.pts.push(Object.assign({},D.pts[D.pts.length-1]));this.c.invalidate();
    }
  }
  // tekan-geser-lepas? diukur dari posisi KURSOR saat ditekan (bukan titik yang sudah menempel ke bar / magnet OHLC:
  // titik presisi Ctrl / magnet bisa beberapa piksel dari kursor -> klik biasa tidak boleh dianggap seret)
  _wasDrag(p,g){
    const D=this.draft;if(!D)return false;
    if(g&&g.start)return Math.hypot(p.x-g.start.x,p.y-g.start.y)>6;
    const P=this.pts(D,this.E());const a=P[P.length-2];return a&&Math.hypot(p.x-a.x,p.y-a.y)>6;
  }
  _placeNext(e,p){
    const D=this.draft,tl=CT.TOOLS[D.tool];
    this._updDraft(e,p);
    const P=this.pts(D,this.E());
    if(tl.n===-1){
      const prev=P[P.length-2],first=P[0];
      if(P.length>2&&Math.hypot(p.x-prev.x,p.y-prev.y)<8){D.pts.pop();this._finish(D);return}
      if(tl.closable&&P.length>3&&Math.hypot(p.x-first.x,p.y-first.y)<10){D.pts.pop();D.s=Object.assign({},D.s,{cl:true});this._finish(D);return}
      D.pts.push(Object.assign({},D.pts[D.pts.length-1]));this.g={k:'create',start:p,drag:false};this.c.invalidate();return;
    }
    if(D.pts.length>=tl.n){this._finish(D);return}
    D.pts.push(Object.assign({},D.pts[D.pts.length-1]));this.g={k:'create',start:p,drag:false};this.c.invalidate();
  }
  _finish(D){
    this.draft=null;this.g=null;
    const tl=CT.TOOLS[D.tool];
    if((tl.n===-1||tl.n===0)&&D.pts.length<2){this.c.invalidate();return}
    if(tl.fin)tl.fin(D,this.E());
    this.store.add(D);this.select(D.id);
    if(!CT.state.stay)CT.set('tool','cursor');
    if(tl.edit&&tl.askText!==false)setTimeout(()=>CT.editText(D,this),30);
  }
  _zoomTo(a,b){
    const c=this.c,i0=c.iOf(Math.min(a.x,b.x)),i1=c.iOf(Math.max(a.x,b.x));
    const n=Math.max(2,i1-i0);c.bs=CE.clamp(c.pw/n,0.4,90);c.rOff=c.lim-i1+0.5-0;c._clamp();
    if(Math.abs(b.y-a.y)>8){const p0=c.fromY(Math.max(a.y,b.y)),p1=c.fromY(Math.min(a.y,b.y));c.ps.auto=false;c.ps.lo=c._v(Math.min(p0,p1));c.ps.hi=c._v(Math.max(p0,p1));if(c.ps.inv){}}
    c.invalidate();c._view();
  }
  // ---------------------------------------------------------------- seleksi & aksi (toolbar melayang)
  select(id){if(this.sel===id)return;this.sel=id;this.c.invalidate();this._selChanged()}
  selected(){return this.sel&&this.store?this.store.get(this.sel)||null:null}
  _selChanged(){if(this.app.onSelect)this.app.onSelect(this,this.selected())}
  edit(fn){const D=this.selected();if(!D)return;const before=CS.clone(CS.pack(D));fn(D);this.store.commit(D,before)}
  remove(){const D=this.selected();if(!D)return;if(this.locked(D)){T.toast('Gambar terkunci','Buka kunci dulu untuk menghapus.','warn',2500);return}this.store.del(D.id);this.select(null)}
  clone(){const D=this.selected();if(!D)return;const n=CS.clone(CS.pack(D));n.id=CS.newId();n.c=Date.now();delete n.z;delete n.lock;
    const tl=CT.TOOLS[D.tool];if(!tl.scr)n.pts=n.pts.map(q=>({t:this.c.tOfI(this.c.iOfT(q.t)+3),p:q.p}));else n.pts=n.pts.map(q=>({t:Math.min(1,q.t+0.03),p:Math.min(1,q.p+0.03)}));
    this.store.add(n);this.select(n.id)}
  front(){this.edit(D=>{D.z=this.store.topZ()+1})}
  back(){this.edit(D=>{D.z=this.store.botZ()-1})}
}
CT.Layer=Layer;
const modKey=e=>{
  if(e.repeat||(e.key!=='Shift'&&e.key!=='Control'&&e.key!=='Meta'))return;
  const m={shiftKey:e.shiftKey,ctrlKey:e.ctrlKey,metaKey:e.metaKey};
  for(const L of CT.layers){try{L.modChange(m)}catch(err){console.error(err)}}
};
addEventListener('keydown',modKey,true);addEventListener('keyup',modKey,true);

// ------------------------------------------------------------------ dialog teks
CT.editText=(D,layer)=>{
  if(document.querySelector('.tm-modal.ct-txtm'))return;
  const ta=h('textarea',{class:'ct-ta',rows:'4',maxlength:'4000',placeholder:'Tulis teks…'});ta.value=D.txt||'';
  const ok=()=>{const v=ta.value;if(v!==(D.txt||'')){const before=CS.clone(CS.pack(D));D.txt=v;layer.store.commit(D,before)}m.close()};
  const body=h('div',{class:'ct-dlg'},ta,h('div',{class:'ct-dact'},h('button',{class:'btn',onclick:()=>m.close()},'Batal'),h('button',{class:'btn on',onclick:ok},'OK')));
  // tombol lain tidak diteruskan (shortcut terminal tidak ikut terpicu saat mengetik); Esc tetap diteruskan agar dialog tertutup
  ta.addEventListener('keydown',e=>{if(e.key==='Escape')return;if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();ok()}e.stopPropagation()});
  const m=T.modal('TEKS · '+(CT.TOOLS[D.tool].label||D.tool).toUpperCase(),body,'ct-txtm');setTimeout(()=>{ta.focus();ta.select()},30);
};

// ------------------------------------------------------------------ dialog properti (gaya · koordinat · visibilitas)
const PROPS={
  c:{l:'Warna garis',t:'color'},w:{l:'Tebal garis',t:'sel',o:[[1,'1 px'],[2,'2 px'],[3,'3 px'],[4,'4 px'],[6,'6 px']]},
  d:{l:'Gaya garis',t:'sel',o:[[0,'Utuh'],[1,'Putus-putus'],[2,'Titik-titik'],[3,'Titik-garis']]},
  f:{l:'Warna isi',t:'color'},fo:{l:'Kepekatan isi',t:'range'},
  el:{l:'Perpanjang ke kiri',t:'bool'},er:{l:'Perpanjang ke kanan',t:'bool'},
  txt:{l:'Teks',t:'text'},fs:{l:'Ukuran teks',t:'sel',o:[10,11,12,13,14,16,18,20,24,28,32,40].map(v=>[v,v+' px'])},
  tc:{l:'Warna teks',t:'color'},b:{l:'Huruf tebal',t:'bool'},bg:{l:'Latar teks',t:'color'},bgo:{l:'Kepekatan latar teks',t:'range'},
  st:{l:'Statistik (Δ harga, %, bar, sudut)',t:'bool'},lbl:{l:'Label level',t:'bool'},pr:{l:'Tampilkan harga',t:'bool'},
  lp:{l:'Posisi label',t:'sel',o:[['l','Kiri'],['r','Kanan']]},rev:{l:'Balik arah level',t:'bool'},tl:{l:'Garis tren',t:'bool'},
  fill:{l:'Isi latar antar level',t:'bool'},mid:{l:'Garis tengah',t:'bool'},lv:{l:'Level',t:'levels'},
  dev:{l:'Deviasi (σ)',t:'num',min:0.1,max:6,step:0.1},rows:{l:'Jumlah baris profil',t:'num',min:6,max:200,step:1},
  va:{l:'Value area (%)',t:'num',min:10,max:95,step:1},bd:{l:'Pita ±1σ / ±2σ',t:'bool'},
  acc:{l:'Saldo akun',t:'num',min:0,step:1},risk:{l:'Risiko per transaksi (%)',t:'num',min:0.01,max:100,step:0.05},
  cu:{l:'Warna profit',t:'color'},cd:{l:'Warna rugi',t:'color'},em:{l:'Emoji',t:'emoji'},
  mode:{l:'Proyeksi',t:'sel',o:[['pct','Persentase (%)'],['abs','Selisih harga']]},show:{l:'Selalu tampilkan teks',t:'bool'},
  ang:{l:'Tampilkan sudut',t:'bool'},ah:{l:'Panah di ujung',t:'bool'},cl:{l:'Bentuk tertutup',t:'bool'},
  src:{l:'Sumber harga',t:'sel',o:[['c','Close'],['hl2','(H+L)/2'],['hlc3','(H+L+C)/3'],['ohlc4','(O+H+L+C)/4']]},
};
CT.PROPS=PROPS;
const EMOJI=['🚀','📈','📉','🔥','⚠️','✅','❌','💰','🎯','⭐','💎','🐂','🐻','⏰','📌','👀','🤔','💡','🔔','🏁'];
CT.EMOJI=EMOJI;
const colorIn=(val,onCh)=>{const i=h('input',{type:'color',class:'ct-col',value:CE.hexOf(val||'#000000')});i.addEventListener('input',()=>onCh(i.value));return i};
CT.openProps=(D,layer,tab)=>{
  document.querySelectorAll('.tm-modal.ct-props').forEach(x=>x.remove());
  const tl=CT.TOOLS[D.tool];if(!tl)return;
  const c=layer.c,store=layer.store,before=CS.clone(CS.pack(D));
  let S=Object.assign({},tl.def,D.s);
  const live=()=>{D.s=Object.assign({},D.s);store.touch(D)};
  const set=(k,v)=>{D.s=Object.assign({},D.s,{[k]:v});S[k]=v;live()};
  const row=(label,ctl)=>h('label',{class:'ct-row'},h('span',null,label),ctl);
  // --- tab gaya (dibangun ulang saat template dipakai dari dialog ini)
  const style=h('div',{class:'ct-tab'});
  const fillStyle=()=>{style.replaceChildren();
  for(const k of (tl.props||['c','w','d'])){
    const sp=PROPS[k];if(!sp)continue;
    let ctl;
    if(sp.t==='color')ctl=colorIn(S[k],v=>set(k,v));
    else if(sp.t==='bool'){ctl=h('input',{type:'checkbox'});ctl.checked=!!S[k];ctl.onchange=()=>set(k,ctl.checked)}
    else if(sp.t==='sel'){ctl=h('select');sp.o.forEach(([v,l])=>ctl.append(h('option',{value:v,selected:String(v)===String(S[k])},l)));ctl.onchange=()=>set(k,isNaN(+ctl.value)?ctl.value:+ctl.value)}
    else if(sp.t==='range'){ctl=h('input',{type:'range',min:'0',max:'1',step:'0.05',value:String(S[k]!=null?S[k]:0.2)});ctl.oninput=()=>set(k,+ctl.value)}
    else if(sp.t==='num'){ctl=h('input',{type:'number',class:'in',min:sp.min,max:sp.max,step:sp.step||'any',value:String(S[k]!=null?S[k]:'')});ctl.oninput=()=>{const v=+ctl.value;if(isFinite(v)&&ctl.value!=='')set(k,v)}}
    else if(sp.t==='text'){ctl=h('textarea',{class:'ct-ta',rows:'3',maxlength:'4000'});ctl.value=D.txt||'';ctl.oninput=()=>{D.txt=ctl.value;live()};ctl.addEventListener('keydown',e=>{if(e.key!=='Escape')e.stopPropagation()})}
    else if(sp.t==='emoji'){ctl=h('div',{class:'ct-emo'});EMOJI.forEach(em=>ctl.append(h('button',{type:'button',class:em===S.em?'on':'',onclick:ev=>{ev.preventDefault();set('em',em);[...ctl.children].forEach(b=>b.classList.toggle('on',b.textContent===em))}},em)))}
    else if(sp.t==='levels'){ctl=levelsEditor(S,set)}
    style.append(sp.t==='levels'||sp.t==='text'||sp.t==='emoji'?h('div',{class:'ct-row ct-rowc'},h('span',null,sp.l),ctl):row(sp.l,ctl));
  }};
  fillStyle();
  // --- tab koordinat (waktu & harga tiap titik, presisi data)
  const coord=h('div',{class:'ct-tab'});
  if(tl.scr)coord.append(h('div',{class:'mut'},'Teks ini menempel pada posisi layar chart (bukan harga/waktu).'));
  else D.pts.forEach((q,i)=>{
    const tIn=h('input',{class:'in',value:CE.fmtDate(q.t,c.th.tz),title:'Format: DD Mon YYYY HH:MM (zona waktu chart)'});
    const pIn=h('input',{class:'in',type:'number',step:'any',value:CE.fmtPrice(q.p,c.prec)});
    tIn.onchange=()=>{const t=CT.parseDate(tIn.value,c.th.tz);tIn.classList.toggle('bad',t==null);if(t!=null){D.pts[i]={t,p:D.pts[i].p};live()}};
    pIn.oninput=()=>{const v=+pIn.value;if(isFinite(v)&&pIn.value!==''){D.pts[i]={t:D.pts[i].t,p:v};live()}};
    coord.append(h('div',{class:'ct-row'},h('span',null,'Titik '+(i+1)),h('div',{class:'ct-xy'},tIn,pIn)));
  });
  // --- tab visibilitas per timeframe
  const vis=h('div',{class:'ct-tab'});
  const fillVis=()=>{
    vis.replaceChildren();const hidden=new Set(D.tfh||[]);
    vis.append(h('div',{class:'mut',style:{marginBottom:'8px'}},'Centang timeframe tempat gambar ini DITAMPILKAN.'));
    const grid=h('div',{class:'ct-tfs'});
    CE.TF_ORDER.forEach(tf=>{const cb=h('input',{type:'checkbox'});cb.checked=!hidden.has(tf);cb.onchange=()=>{if(cb.checked)hidden.delete(tf);else hidden.add(tf);D.tfh=[...hidden];live()};grid.append(h('label',null,cb,' '+CE.TF_LABEL[tf]))});
    vis.append(grid);
  };
  fillVis();
  // template dipakai di dialog ini: pratinjau langsung, OK menyimpan, Batal/Esc mengembalikan gaya semula
  const applyStyle=(st,tfh)=>{D.s=CS.clone(st||{});if(tfh&&tfh.length)D.tfh=tfh.slice();else delete D.tfh;S=Object.assign({},tl.def,D.s);fillStyle();fillVis();live()};
  const tabs=[['Gaya',style],['Koordinat',coord],['Visibilitas',vis]];
  const body=h('div',{class:'ct-dlg ct-pdlg'});
  const bar=T.tabs(tabs.map((t,i)=>({id:String(i),label:t[0]})),String(tab||0),id=>{tabs.forEach((t,i)=>t[1].style.display=String(i)===id?'':'none')},'sm');
  tabs.forEach((t,i)=>t[1].style.display=String(i)===String(tab||0)?'':'none');
  let done=false;
  const ok=()=>{done=true;store.commit(D,before);m.close()};
  const cancel=()=>{if(!done){Object.assign(D,CS.clone(before));if(!before.tfh)delete D.tfh;if(before.txt===undefined)delete D.txt;store.touch(D)}};
  const tplBtn=h('button',{class:'btn ct-tplb',title:'Template '+(tl.label||D.tool)+': simpan gaya ini, pakai template tersimpan, jadikan bawaan, kelola',
    onclick:()=>{if(CT.tplMenu)CT.tplMenu(tplBtn,D,{apply:applyStyle,inDialog:true,tf:c.tf})}},h('span',{class:'ic',html:CT.ICON.tpl||''}),'Template',h('span',{class:'cv'},'▾'));
  body.append(bar,...tabs.map(t=>t[1]),h('div',{class:'ct-dact'},tplBtn,
    h('span',{style:{flex:1}}),h('button',{class:'btn',onclick:()=>m.close()},'Batal'),h('button',{class:'btn on',onclick:ok},'OK')));
  const m=T.modal((tl.label||D.tool).toUpperCase(),body,'ct-props');
  // ditutup tanpa OK (tombol ×, Esc, klik latar, Batal) -> perubahan pratinjau dikembalikan
  const mo=new MutationObserver(()=>{if(!m.wrap.isConnected){mo.disconnect();cancel()}});mo.observe(document.body,{childList:true});
  m.wrap.addEventListener('keydown',e=>{if(e.key==='Escape')return;if(e.key==='Enter'&&e.target.tagName!=='TEXTAREA'){e.preventDefault();ok()}e.stopPropagation()});   // Esc = batal (pratinjau dikembalikan)
  return m;
};
function levelsEditor(S,set){
  const box=h('div',{class:'ct-lvs'});
  const draw=()=>{
    box.replaceChildren();
    (S.lv||[]).forEach((L,i)=>{
      const on=h('input',{type:'checkbox'});on.checked=L.on!==false;on.onchange=()=>{upd(i,{on:on.checked})};
      const v=h('input',{class:'in',type:'number',step:'any',value:String(L.v)});v.onchange=()=>{const x=+v.value;if(isFinite(x))upd(i,{v:x})};
      const col=colorIn(L.c,cc=>upd(i,{c:cc}));
      box.append(h('div',{class:'ct-lv'},on,v,col,h('button',{class:'btn ct-x',title:'Hapus level',onclick:e=>{e.preventDefault();const a=S.lv.slice();a.splice(i,1);set('lv',a);draw()}},'×')));
    });
    box.append(h('button',{class:'btn',onclick:e=>{e.preventDefault();const a=(S.lv||[]).slice();a.push({v:1.272,c:'#9c27b0',on:true});set('lv',a);draw()}},'+ Level'));
  };
  const upd=(i,o)=>{const a=S.lv.map(x=>Object.assign({},x));Object.assign(a[i],o);set('lv',a)};
  draw();return box;
}
// "15 Jan 2025 13:30" / "2025-01-15 13:30" pada zona waktu chart -> detik UTC
CT.parseDate=(s,tz)=>{
  s=String(s||'').trim();let Y,M,D,hh=0,mm=0,m;
  if((m=s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2}))?/))){Y=+m[1];M=+m[2]-1;D=+m[3];hh=+(m[4]||0);mm=+(m[5]||0)}
  else if((m=s.match(/^(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})(?:\s+(\d{1,2}):(\d{2}))?/))){D=+m[1];M=CE.MON.findIndex(x=>x.toLowerCase()===m[2].toLowerCase());
    if(M<0)M=['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'].indexOf(m[2].toLowerCase());Y=+m[3];hh=+(m[4]||0);mm=+(m[5]||0)}
  else return null;
  if(M<0||!(Y>1900))return null;
  const local=Date.UTC(Y,M,D,hh,mm)/1000;let t=local-CE.tzOff(tz,local);t=local-CE.tzOff(tz,t);
  return t;
};
})();
