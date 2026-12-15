// =====================================================================================================================
// MENU CHART · DAFTAR ALAT GAMBAR
//   Setiap alat: n = jumlah titik (1, 2, 3, ...; 0 = goresan bebas; -1 = banyak titik, selesai dengan klik ganda / klik
//   titik terakhir lagi / Esc), def = gaya bawaan, props = isian di dialog properti, geo(P, D, S, E) = primitif gambar.
//   Alat berbasis data (regresi, VWAP, volume profile, hasil posisi long/short, bars pattern) hanya memakai bar sampai
//   batas tampilan (E.lim) -> di mode replay tidak memakai data masa depan.
// =====================================================================================================================
(function(){
'use strict';
const CE=T.CE,CT=T.CT,G=CT.G,def=CT.def,F=CT.fmt;
const BLUE='#4c8dff',GRAY='#8a94a6',GREEN='#26a69a',RED='#ef5350',ORANGE='#ff9800';
const L=(a,b,o)=>Object.assign({k:'l',a,b},o);
const PL=(pts,o)=>Object.assign({k:'pl',pts},o);
const TX=(x,y,s,o)=>Object.assign({k:'t',x,y,s},o);
const EL=(x,y,rx,ry,o)=>Object.assign({k:'e',x,y,rx,ry},o);
const box=(x0,y0,x1,y1)=>[{x:x0,y:y0},{x:x1,y:y0},{x:x1,y:y1},{x:x0,y:y1}];
const fill=S=>S.f&&S.fon!==false?CE.rgba(S.f,S.fo!=null?S.fo:0.15):null;   // fon:false = latar dimatikan (warna tetap diingat)
const tag=(E,col)=>({bg:CE.rgba(E.th.bg,0.88),bd:CE.rgba(col||GRAY,0.55),c:E.th.text,fs:11,mono:true});
const FIBC={0:'#8a94a6',0.236:'#f23645',0.382:'#ff9800',0.5:'#4caf50',0.618:'#26a69a',0.786:'#00bcd4',1:'#8a94a6',1.272:'#9c27b0',1.414:'#e91e63',
  1.618:'#4c8dff',2:'#f23645',2.618:'#f23645',3:'#9c27b0',3.618:'#9c27b0',4.236:'#e91e63',0.25:'#ff9800',0.75:'#00bcd4',1.5:'#9c27b0',1.75:'#e91e63'};
const PAL=['#8a94a6','#f23645','#ff9800','#4caf50','#26a69a','#00bcd4','#4c8dff','#9c27b0','#e91e63'];
const lv=(vals,off=[])=>vals.map((v,i)=>({v,c:FIBC[v]||PAL[i%PAL.length],on:!off.includes(v)}));
const on=S=>(S.lv||[]).filter(l=>l.on!==false);
const fl=v=>String(+(+v).toFixed(3));
const lvTxt=(v,S)=>S.pct?fl(v*100)+'%':fl(v);                                  // nilai level: angka (0.618) / persen (61.8%)
const lvc=(S,l)=>S.one?(S.oc||S.c||GRAY):l.c;                                   // "satu warna" untuk semua level
const tlo=S=>({d:S.tld!=null?S.tld:1,w:S.tlw||1,c:S.tlc||GRAY});               // garis tren pada alat Fibonacci (warna/tebal/gaya)
// teks pengguna pada garis 2 titik: perataan horizontal (l = ujung kiri, c = tengah, r = ujung kanan) & vertikal (t = di atas
// garis, m = tepat di garis, b = di bawah). Bawaan: tengah, di atas garis (sama dengan versi sebelumnya).
const lineText=(a,b,D,S)=>{
  const ah=S.tah||'c',av=S.tav||'t',lo=a.x<=b.x?a:b,hi=a.x<=b.x?b:a,p=ah==='l'?lo:ah==='r'?hi:G.mid(a,b);
  return TX(p.x,p.y+(av==='t'?-6:av==='b'?6:0),D.txt,{al:ah==='l'?'left':ah==='r'?'right':'center',bl:av==='t'?'bottom':av==='b'?'top':'middle',
    c:S.tc||S.c,fs:S.fs||12,b:S.b,it:S.it});
};
const isHigh=(P,i)=>{const a=P[i-1],b=P[i+1],y=P[i].y;if(a&&b)return y<(a.y+b.y)/2;if(a)return y<a.y;if(b)return y<b.y;return true};
const ptLabel=(P,i,s,col,E,o)=>{const up=isHigh(P,i);return TX(P[i].x,P[i].y+(up?-8:8),s,Object.assign({al:'center',bl:up?'bottom':'top',c:col,fs:12,b:true},o))};
const idx=(E,t)=>Math.round(E.it(t));
const rng=(E,a,b)=>{let i0=idx(E,a),i1=idx(E,b);if(i0>i1)[i0,i1]=[i1,i0];return [Math.max(0,i0),Math.min(E.lim,i1)]};
const offY=(a,b,c)=>Math.abs(b.x-a.x)<1e-6?c.y-a.y:c.y-(a.y+(b.y-a.y)*(c.x-a.x)/(b.x-a.x));
// statistik garis: tiap bagian bisa dimatikan (stP rentang harga, stC perubahan %, stB jumlah bar, stT rentang waktu, stA sudut)
const stats=(D,E,a,b,S)=>{S=S||{};const [A,B]=D.pts,dp=B.p-A.p,n=Math.round(E.it(B.t)-E.it(A.t));
  const l1=[S.stP!==false?F.sgn(dp,E.fp):null,S.stC!==false?'('+F.pct(A.p,B.p)+')':null].filter(Boolean).join(' ');
  const l2=[S.stB!==false?n+' bar':null,S.stT!==false?CE.fmtSpan(B.t-A.t):null,a&&b&&S.stA!==false?F.ang(a,b)+'°':null].filter(Boolean).join(' · ');
  return [l1,l2].filter(Boolean).join('\n')};
const srcV=(b,s)=>s==='hl2'?(b[2]+b[3])/2:s==='hlc3'?(b[2]+b[3]+b[4])/3:s==='ohlc4'?(b[1]+b[2]+b[3]+b[4])/4:b[4];

// ===================================================================================================================== GARIS
// LP = gaya garis 2 titik (seperti TradingView): warna/tebal/gaya, perpanjang kiri/kanan, panah di ujung kiri (al) / kanan (ar),
// titik tengah (mp), label harga di sumbu (pl), statistik (st) + rinciannya, posisi (stp) & selalu tampil (sta).
// LT = teks pada garis: isi, warna, ukuran, tebal, miring, perataan horizontal (tah) & vertikal (tav).
const LP=['c','w','d','el','er','al','ar','mp','pl','st','stP','stC','stB','stT','stA','stp','sta'];
const LT=['txt','tc','fs','b','it','tah','tav'];
const trendGeo=(P,D,S,E)=>{const [a,b]=P,o=[L(a,b,{eL:S.el,eR:S.er,at:S.al,ah:S.ar})];
  if(S.mp&&b)o.push(EL((a.x+b.x)/2,(a.y+b.y)/2,3.5,3.5,{f:S.c,c:false,nohit:true}));
  if(S.pl&&b)o.push({k:'ay',p:D.pts[0].p},{k:'ay',p:D.pts[1].p});
  if(S.st&&b&&(S.sta!==false||E.sel===D.id||E.hov===D.id)){const s=stats(D,E,a,b,S);
    if(s){const pos=S.stp||'r';
      if(pos==='c'){const m=G.mid(a,b);o.push(TX(m.x,m.y+10,s,Object.assign(tag(E,S.c),{al:'center',bl:'top'})))}
      else{const q=pos==='l'?a:b,z=pos==='l'?b:a,r=q.x>=z.x;o.push(TX(q.x+(r?10:-10),q.y,s,Object.assign(tag(E,S.c),{al:r?'left':'right',bl:'middle'})))}}}
  if(D.txt)o.push(lineText(a,b,D,S));return o};
def('trend',{label:'Garis tren',n:2,def:{c:BLUE,w:2,d:0,el:false,er:false,st:false},props:[...LP,...LT],geo:trendGeo,key:'t'});
def('ray',{label:'Ray',n:2,def:{c:BLUE,w:2,d:0,el:false,er:true,st:false},props:[...LP,...LT],geo:trendGeo});
def('info',{label:'Garis info',n:2,def:{c:BLUE,w:2,d:0,el:false,er:false,st:true},props:[...LP,...LT],geo:trendGeo});
def('ext',{label:'Garis diperpanjang',n:2,def:{c:BLUE,w:2,d:0,el:true,er:true,st:false},props:[...LP,...LT],geo:trendGeo});
def('angle',{label:'Sudut tren',n:2,def:{c:BLUE,w:2,d:0,er:false},props:['c','w','d','er'],geo:(P,D,S,E)=>{
  const [a,b]=P,an=Math.atan2(a.y-b.y,b.x-a.x),len=Math.max(50,Math.abs(b.x-a.x)),r=Math.min(64,Math.max(22,G.dist(a,b)*0.35));
  return [L(a,b,{eR:S.er}),L(a,{x:a.x+len,y:a.y},{d:2,w:1}),EL(a.x,a.y,r,r,{a0:Math.min(0,-an),a1:Math.max(0,-an),w:1,nohit:true}),
    TX(a.x+r+6,a.y+(an>0?-4:4),Math.round(an*180/Math.PI)+'°',{bl:an>0?'bottom':'top',c:S.c,fs:12,b:true})]}});
// teks garis horizontal/vertikal: tah = kiri / tengah / kanan, tav = di atas garis / tepat di garis / di bawah garis
const HT=['txt','tc','fs','b','it','tah','tav'];
const vAl=av=>av==='t'?'bottom':av==='b'?'top':'middle',vDy=(av,k)=>av==='t'?-k:av==='b'?k:0;
def('hline',{label:'Garis horizontal',n:1,axis:false,def:{c:BLUE,w:2,d:0,pr:true,tah:'r',tav:'t'},props:['c','w','d','pr',...HT],key:'h',geo:(P,D,S,E)=>{
  const y=P[0].y,o=[L({x:0,y},{x:E.pw,y})];if(S.pr!==false)o.push({k:'ay',p:D.pts[0].p});
  if(D.txt){const ah=S.tah||'r',av=S.tav||'t';
    o.push(TX(ah==='l'?10:ah==='c'?E.pw/2:E.pw-10,y+vDy(av,4),D.txt,{al:ah==='l'?'left':ah==='c'?'center':'right',bl:vAl(av),c:S.tc||S.c,fs:S.fs||12,b:S.b,it:S.it}))}
  return o},
  hdl:(P,D,S,E)=>[{x:CE.clamp(P[0].x,24,E.pw-24),y:P[0].y,k:0}]});
def('hray',{label:'Ray horizontal',n:1,axis:false,def:{c:BLUE,w:2,d:0,pr:true,tah:'l',tav:'t'},props:['c','w','d','pr',...HT],key:'j',geo:(P,D,S,E)=>{
  const a=P[0],o=[L(a,{x:a.x+1,y:a.y},{eR:true})];if(S.pr!==false)o.push({k:'ay',p:D.pts[0].p});
  if(D.txt){const ah=S.tah||'l',av=S.tav||'t',x=ah==='l'?a.x+8:ah==='c'?(Math.max(a.x,0)+E.pw)/2:E.pw-10;
    o.push(TX(x,a.y+vDy(av,4),D.txt,Object.assign(ah==='l'?{}:{al:ah==='c'?'center':'right'},{bl:vAl(av),c:S.tc||S.c,fs:S.fs||12,b:S.b,it:S.it})))}
  return o}});
def('vline',{label:'Garis vertikal',n:1,axis:false,def:{c:BLUE,w:2,d:0,pr:true,tah:'r',tav:'t'},props:['c','w','d','pr',...HT],key:'v',geo:(P,D,S,E)=>{
  const x=P[0].x,o=[L({x,y:0},{x,y:E.ph})];if(S.pr!==false)o.push({k:'ax',t:D.pts[0].t});
  if(D.txt){const ah=S.tah||'r',av=S.tav||'t';      // vertikal: t = atas area chart, m = tengah, b = bawah
    o.push(TX(ah==='l'?x-5:ah==='c'?x:x+5,av==='t'?12:av==='b'?E.ph-12:E.ph/2,D.txt,
      Object.assign(ah==='r'?{}:{al:ah==='l'?'right':'center'},{bl:av==='t'?'top':av==='b'?'bottom':'middle',c:S.tc||S.c,fs:S.fs||12,b:S.b,it:S.it})))}
  return o},
  hdl:(P,D,S,E)=>[{x:P[0].x,y:CE.clamp(P[0].y,24,E.ph-24),k:0}]});
def('cross',{label:'Garis silang',n:1,axis:false,def:{c:BLUE,w:1,d:0,pr:true},props:['c','w','d','pr'],key:'c',geo:(P,D,S,E)=>{
  const a=P[0],o=[L({x:0,y:a.y},{x:E.pw,y:a.y}),L({x:a.x,y:0},{x:a.x,y:E.ph})];if(S.pr!==false)o.push({k:'ay',p:D.pts[0].p},{k:'ax',t:D.pts[0].t});return o}});

// ===================================================================================================================== CHANNEL
def('chan',{label:'Channel paralel',n:3,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.12,mid:true,el:false,er:false},props:['c','w','d','f','fo','fon','mid','mc','mw','md','el','er'],geo:(P,D,S,E)=>{
  const [a,b,c]=P;if(!c)return [L(a,b)];const dy=offY(a,b,c),a2={x:a.x,y:a.y+dy},b2={x:b.x,y:b.y+dy};
  const o=[PL([a,b,b2,a2],{close:true,f:fill(S),c:false,nohit:true}),L(a,b,{eL:S.el,eR:S.er}),L(a2,b2,{eL:S.el,eR:S.er})];
  if(S.mid)o.push(L(G.mid(a,a2),G.mid(b,b2),{d:S.md!=null?S.md:1,w:S.mw||1,eL:S.el,eR:S.er,c:S.mc||undefined}));return o},   // garis tengah: warna/tebal/gaya sendiri
  hdl:P=>{const [a,b,c]=P;if(!c)return [{...a,k:0},{...b,k:1}];const dy=offY(a,b,c);return [{x:a.x,y:a.y,k:0},{x:b.x,y:b.y,k:1},{x:(a.x+b.x)/2,y:(a.y+b.y)/2+dy,k:2}]}});
const regr=(D,S,E)=>{
  const [i0,i1]=rng(E,D.pts[0].t,D.pts[1].t);if(i1-i0<2)return null;
  const b=E.bars;let n=0,sx=0,sy=0,sxx=0,sxy=0,syy=0;
  for(let i=i0;i<=i1;i++){const v=srcV(b[i],S.src);n++;sx+=i;sy+=v;sxx+=i*i;sxy+=i*v;syy+=v*v}
  const den=n*sxx-sx*sx;if(!den)return null;
  const m=(n*sxy-sx*sy)/den,c0=(sy-m*sx)/n;let se=0;
  for(let i=i0;i<=i1;i++){const r=srcV(b[i],S.src)-(m*i+c0);se+=r*r}
  const vy=n*syy-sy*sy;
  return {i0,i1,p0:m*i0+c0,p1:m*i1+c0,sd:Math.sqrt(se/n),r:vy>0?(n*sxy-sx*sy)/Math.sqrt(den*vy):0};
};
def('regr',{label:'Tren regresi',n:2,axis:false,def:{c:BLUE,w:2,d:0,dev:2,f:BLUE,fo:0.08,er:false,src:'c'},props:['c','w','d','dev','src','f','fo','fon','er'],geo:(P,D,S,E)=>{
  const R=regr(D,S,E);if(!R)return [L(P[0],P[1],{d:1})];
  const x0=E.x(R.i0),x1=E.x(R.i1),k=S.dev||2,u0=E.y(R.p0+k*R.sd),u1=E.y(R.p1+k*R.sd),d0=E.y(R.p0-k*R.sd),d1=E.y(R.p1-k*R.sd);
  return [PL([{x:x0,y:u0},{x:x1,y:u1},{x:x1,y:d1},{x:x0,y:d0}],{close:true,f:fill(S),c:false,nohit:true}),
    L({x:x0,y:E.y(R.p0)},{x:x1,y:E.y(R.p1)},{d:1,eR:S.er}),L({x:x0,y:u0},{x:x1,y:u1},{eR:S.er}),L({x:x0,y:d0},{x:x1,y:d1},{eR:S.er}),
    TX(x1+6,E.y(R.p1),'r '+R.r.toFixed(2)+' · σ '+E.fp(R.sd),{bl:'middle',c:S.c,fs:10,mono:true,nohit:true})]},
  hdl:(P,D,S,E)=>{const R=regr(D,S,E);return R?[{x:E.x(R.i0),y:E.y(R.p0),k:0},{x:E.x(R.i1),y:E.y(R.p1),k:1}]:P.map((p,k)=>({x:p.x,y:p.y,k}))}});
def('flat',{label:'Flat top/bottom',n:3,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.12,er:false},props:['c','w','d','f','fo','fon','er'],geo:(P,D,S,E)=>{
  const [a,b,c]=P,y=c?c.y:b.y,a2={x:a.x,y},b2={x:b.x,y};
  return [PL([a,b,b2,a2],{close:true,f:fill(S),c:false,nohit:true}),L(a,b,{eR:S.er}),L(a2,b2,{eR:S.er})]},
  hdl:P=>[{...P[0],k:0},{...P[1],k:1},{x:P[1].x,y:P[2]?P[2].y:P[1].y,k:2}]});
def('disjoint',{label:'Channel terpisah',n:3,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.12,er:false},props:['c','w','d','f','fo','fon','er'],geo:(P,D,S,E)=>{
  const [a,b,c]=P,cy=c?c.y:b.y,a2={x:a.x,y:cy},b2={x:b.x,y:cy-(b.y-a.y)};
  return [PL([a,b,b2,a2],{close:true,f:fill(S),c:false,nohit:true}),L(a,b,{eR:S.er}),L(a2,b2,{eR:S.er})]},
  hdl:P=>[{...P[0],k:0},{...P[1],k:1},{x:P[0].x,y:P[2]?P[2].y:P[1].y,k:2}]});

// ===================================================================================================================== PITCHFORK
const forkLv=[{v:0.25,c:'#ff9800',on:false},{v:0.382,c:'#4caf50',on:false},{v:0.5,c:'#26a69a',on:false},{v:0.618,c:'#00bcd4',on:false},
  {v:0.75,c:'#4c8dff',on:false},{v:1,c:BLUE,on:true},{v:1.5,c:'#9c27b0',on:false},{v:1.75,c:'#e91e63',on:false},{v:2,c:'#f23645',on:false}];
const fork=kind=>(P,D,S,E)=>{
  const [a,b,c]=P;if(!c||G.dist(b,c)<1)return [L(a,b)];
  const m=G.mid(b,c),o0=kind==='schiff'?{x:a.x,y:(a.y+b.y)/2}:kind==='mschiff'?G.mid(a,b):a,v=G.sub(m,o0);
  const out=[L(b,c,{w:1,d:1})];
  if(Math.hypot(v.x,v.y)<1)return out;
  if(kind!=='pitch')out.push(L(a,o0,{w:1,d:1}));
  const L1=on(S).find(l=>l.v===1);
  if(fill(S)&&L1){const far=p=>G.add(p,v,40);out.push(PL([b,far(b),far(c),c],{close:true,f:fill(S),c:false,nohit:true}))}
  out.push(L(o0,m,{eR:true}));
  for(const l of on(S))for(const q of [b,c]){const p=G.add(m,G.sub(q,m),l.v);out.push(L(p,G.add(p,v),{eR:true,c:lvc(S,l),w:1}))}
  return out;
};
const forkDef={c:BLUE,w:2,d:0,f:BLUE,fo:0.06,lv:forkLv};
const FKP=['c','w','d','f','fo','fon','lv','one','oc'];
def('pitch',{label:'Pitchfork (Andrews)',n:3,def:forkDef,props:FKP,geo:fork('pitch')});
def('schiff',{label:'Schiff pitchfork',n:3,def:forkDef,props:FKP,geo:fork('schiff')});
def('mschiff',{label:'Modified Schiff pitchfork',n:3,def:forkDef,props:FKP,geo:fork('mschiff')});

// ===================================================================================================================== FIBONACCI
const FIB_RET=lv([0,0.236,0.382,0.5,0.618,0.786,1,1.618,2.618,3.618,4.236],[3.618,4.236]);
const fibLevels=(P,D,S,E,priceAt,x0,x1)=>{
  const o=[],ls=on(S).slice().sort((p,q)=>p.v-q.v),xl=S.el?0:x0,xr=S.er?E.pw:x1;
  if(S.fill)for(let i=0;i+1<ls.length;i++){const y0=E.y(priceAt(ls[i].v)),y1=E.y(priceAt(ls[i+1].v));o.push(PL(box(xl,y0,xr,y1),{close:true,f:CE.rgba(lvc(S,ls[i+1]),S.fo!=null?S.fo:0.07),c:false,nohit:true}))}
  for(const l of ls){const p=priceAt(l.v),y=E.y(p),lc=lvc(S,l);o.push(L({x:x0,y},{x:x1,y},{c:lc,eL:S.el,eR:S.er}));
    if(S.lbl||S.pr){const s=(S.lbl?lvTxt(l.v,S):'')+(S.pr?(S.lbl?' (':'')+E.fp(p)+(S.lbl?')':''):'');
      // posisi label: lp = kiri / tengah / kanan, lpv = di atas / tepat di / di bawah garis level; lfs = ukuran huruf
      const hp=S.lp||'l',vp=S.lpv||'m',xa=Math.max(x0,0),xb=Math.min(x1,E.pw);
      o.push(TX(hp==='r'?xb+4:hp==='c'?(xa+xb)/2:xa-4,y+(vp==='t'?-2:vp==='b'?2:0),s,{al:hp==='r'?'left':hp==='c'?'center':'right',bl:vp==='t'?'bottom':vp==='b'?'top':'middle',c:lc,fs:S.lfs||11,mono:true,nohit:true}))}}
  return o;
};
// FP = Fibonacci seperti TradingView: level (grid), satu warna, garis level, perpanjang, label (level/harga, angka/persen, posisi,
// ukuran), latar, garis tren (warna/tebal/gaya), balik arah
const FP=['lv','one','oc','w','d','el','er','rev','lbl','pr','pct','lp','lpv','lfs','fill','fo','tl','tlc','tlw','tld'];
def('fibret',{label:'Fib retracement',n:2,key:'f',def:{c:GRAY,w:1,d:0,lv:FIB_RET,el:false,er:false,lbl:true,pr:true,lp:'l',fill:true,fo:0.07,tl:true,rev:false,lfs:11},props:FP,geo:(P,D,S,E)=>{
  const [a,b]=P,[A,B]=D.pts,pa=v=>S.rev?A.p+(B.p-A.p)*v:B.p+(A.p-B.p)*v;
  const o=fibLevels(P,D,S,E,pa,Math.min(a.x,b.x),Math.max(a.x,b.x));if(S.tl)o.push(L(a,b,tlo(S)));return o}});
def('fibext',{label:'Fib extension (tren)',n:3,def:{c:GRAY,w:1,d:0,lv:lv([0,0.236,0.382,0.5,0.618,0.786,1,1.272,1.618,2.618,3.618,4.236],[1.272,3.618,4.236]),el:false,er:false,lbl:true,pr:true,lp:'l',fill:true,fo:0.07,tl:true,rev:false,lfs:11},props:FP,geo:(P,D,S,E)=>{
  const [a,b,c]=P;if(!c)return [L(a,b,{d:1,w:1,c:GRAY})];const [A,B,C]=D.pts,pa=v=>C.p+(B.p-A.p)*v*(S.rev?-1:1);
  const x0=c.x,x1=c.x+Math.max(60,Math.abs(b.x-a.x));const o=fibLevels(P,D,S,E,pa,x0,x1);
  if(S.tl)o.push(PL([a,b,c],tlo(S)));return o}});
def('fibchan',{label:'Fib channel',n:3,def:{c:GRAY,w:1,d:0,lv:lv([0,0.236,0.382,0.5,0.618,0.786,1,1.618,2.618],[]),el:false,er:true,lbl:true,fill:true,fo:0.06,lfs:10},props:['lv','one','oc','w','d','el','er','lbl','pct','lfs','fill','fo'],geo:(P,D,S,E)=>{
  const [a,b,c]=P;if(!c)return [L(a,b)];const dy=offY(a,b,c),ls=on(S).slice().sort((p,q)=>p.v-q.v),o=[];
  if(S.fill)for(let i=0;i+1<ls.length;i++){const k0=ls[i].v*dy,k1=ls[i+1].v*dy;o.push(PL([{x:a.x,y:a.y+k0},{x:b.x,y:b.y+k0},{x:b.x,y:b.y+k1},{x:a.x,y:a.y+k1}],{close:true,f:CE.rgba(lvc(S,ls[i+1]),S.fo),c:false,nohit:true}))}
  for(const l of ls){const p0={x:a.x,y:a.y+dy*l.v},p1={x:b.x,y:b.y+dy*l.v},lc=lvc(S,l);o.push(L(p0,p1,{c:lc,eL:S.el,eR:S.er}));if(S.lbl)o.push(TX(p0.x-4,p0.y,lvTxt(l.v,S),{al:'right',bl:'middle',c:lc,fs:S.lfs||10,mono:true,nohit:true}))}
  return o},hdl:P=>{const [a,b,c]=P;if(!c)return [{...a,k:0},{...b,k:1}];const dy=offY(a,b,c);return [{...a,k:0},{...b,k:1},{x:(a.x+b.x)/2,y:(a.y+b.y)/2+dy,k:2}]}});
def('fibtz',{label:'Fib time zone',n:2,def:{c:GRAY,w:1,d:0,lv:lv([0,1,2,3,5,8,13,21,34,55,89,144,233]),lbl:true,lfs:10},props:['lv','one','oc','w','d','lbl','lfs'],geo:(P,D,S,E)=>{
  const i0=E.it(D.pts[0].t),u=E.it(D.pts[1].t)-i0,o=[L(P[0],P[1],{d:1,w:1,c:GRAY})];
  if(Math.abs(u)<0.5)return o;
  for(const l of on(S)){const x=E.x(i0+u*l.v);if(x<-4||x>E.pw+4)continue;const lc=lvc(S,l);o.push(L({x,y:0},{x,y:E.ph},{c:lc}));if(S.lbl)o.push(TX(x+3,E.ph-4,fl(l.v),{bl:'bottom',c:lc,fs:S.lfs||10,mono:true,nohit:true}))}
  return o}});
def('fibfan',{label:'Fib speed resistance fan',n:2,def:{c:GRAY,w:1,d:0,lv:lv([0,0.25,0.382,0.5,0.618,0.75,1]),lbl:true,grid:true,lfs:10},props:['lv','one','oc','w','d','lbl','pct','lfs'],geo:(P,D,S,E)=>{
  const [a,b]=P,dx=b.x-a.x,dy=b.y-a.y,o=[PL(box(a.x,a.y,b.x,b.y),{close:true,c:CE.rgba(GRAY,0.5),w:1,nohit:true})];
  for(const l of on(S)){
    const t1={x:b.x,y:a.y+dy*l.v},lc=lvc(S,l);if(G.dist(a,t1)>1)o.push(L(a,t1,{eR:true,c:lc}));if(S.lbl)o.push(TX(b.x+4,t1.y,lvTxt(l.v,S),{bl:'middle',c:lc,fs:S.lfs||10,mono:true,nohit:true}));
    if(l.v>0&&l.v<1){const t2={x:a.x+dx*l.v,y:b.y};o.push(L(a,t2,{eR:true,c:lc,d:1}))}
  }return o}});
def('fibtime',{label:'Fib time (tren)',n:3,def:{c:GRAY,w:1,d:0,lv:lv([0,0.382,0.5,0.618,1,1.382,1.618,2,2.382,2.618,3,3.618,4.236],[1.382,2.382,3]),lbl:true,lfs:10},props:['lv','one','oc','w','d','lbl','pct','lfs'],geo:(P,D,S,E)=>{
  const [a,b,c]=P,o=[PL(P,{d:1,w:1,c:GRAY})];if(!c)return o;
  const u=E.it(D.pts[1].t)-E.it(D.pts[0].t),ic=E.it(D.pts[2].t);if(Math.abs(u)<0.5)return o;
  for(const l of on(S)){const x=E.x(ic+u*l.v);if(x<-4||x>E.pw+4)continue;const lc=lvc(S,l);o.push(L({x,y:0},{x,y:E.ph},{c:lc}));if(S.lbl)o.push(TX(x+3,E.ph-4,lvTxt(l.v,S),{bl:'bottom',c:lc,fs:S.lfs||10,mono:true,nohit:true}))}
  return o}});
def('fibcirc',{label:'Fib circles',n:2,def:{c:GRAY,w:1,d:0,lv:lv([0.236,0.382,0.5,0.618,0.786,1,1.618,2.618],[]),lbl:true,lfs:10},props:['lv','one','oc','w','d','lbl','pct','lfs'],geo:(P,D,S,E)=>{
  const [a,b]=P,r=G.dist(a,b),o=[L(a,b,{d:1,w:1,c:GRAY})];
  for(const l of on(S)){const rr=r*l.v,lc=lvc(S,l);o.push(EL(a.x,a.y,rr,rr,{c:lc}));if(S.lbl)o.push(TX(a.x+rr+3,a.y,lvTxt(l.v,S),{bl:'middle',c:lc,fs:S.lfs||10,mono:true,nohit:true}))}
  return o}});
def('fibspiral',{label:'Fib spiral',n:2,def:{c:BLUE,w:1,d:0},props:['c','w','d'],geo:(P,D,S,E)=>{
  const [a,b]=P,r0=G.dist(a,b);if(r0<2)return [L(a,b)];
  const th0=Math.atan2(b.y-a.y,b.x-a.x),phi=1.6180339887,N=24,pts=[],lim=3*Math.hypot(E.pw,E.ph);
  for(let k=-10*N;k<=10*N;k++){const th=k*(Math.PI/2)/N,r=r0*Math.pow(phi,th/(Math.PI/2));if(r<0.3)continue;if(r>lim)break;pts.push({x:a.x+r*Math.cos(th0-th),y:a.y+r*Math.sin(th0-th)})}
  return [L(a,b,{d:1,w:1}),PL(pts,{})]}});
def('fibarc',{label:'Fib speed resistance arcs',n:2,def:{c:GRAY,w:1,d:0,lv:lv([0.236,0.382,0.5,0.618,0.786,1]),lbl:true,lfs:10},props:['lv','one','oc','w','d','lbl','pct','lfs'],geo:(P,D,S,E)=>{
  const [a,b]=P,r=G.dist(a,b),up=a.y<b.y,o=[L(a,b,{d:1,w:1,c:GRAY})];
  for(const l of on(S)){const rr=r*l.v,lc=lvc(S,l);o.push(EL(b.x,b.y,rr,rr,{a0:up?Math.PI:0,a1:up?Math.PI*2:Math.PI,c:lc}));
    if(S.lbl)o.push(TX(b.x,b.y+(up?-rr-2:rr+2),lvTxt(l.v,S),{al:'center',bl:up?'bottom':'top',c:lc,fs:S.lfs||10,mono:true,nohit:true}))}
  return o}});
def('fibwedge',{label:'Fib wedge',n:3,def:{c:GRAY,w:1,d:0,lv:lv([0.236,0.382,0.5,0.618,0.786,1])},props:['lv','one','oc','w','d'],geo:(P,D,S,E)=>{
  const [a,b,c]=P;if(!c)return [L(a,b)];const r=G.dist(a,b);let a0=Math.atan2(b.y-a.y,b.x-a.x),a1=Math.atan2(c.y-a.y,c.x-a.x);
  let d=a1-a0;while(d>Math.PI)d-=2*Math.PI;while(d<-Math.PI)d+=2*Math.PI;
  const o=[L(a,b,{eR:false}),L(a,c)];
  for(const l of on(S)){const rr=r*l.v;o.push(EL(a.x,a.y,rr,rr,{a0:d>=0?a0:a0+d,a1:d>=0?a0+d:a0,c:lvc(S,l)}))}
  return o}});
def('pitchfan',{label:'Pitchfan',n:3,def:{c:GRAY,w:1,d:0,lv:lv([0,0.25,0.382,0.5,0.618,0.75,1])},props:['lv','one','oc','w','d'],geo:(P,D,S,E)=>{
  const [a,b,c]=P;if(!c)return [L(a,b)];const o=[L(b,c,{d:1,w:1,c:GRAY})];
  for(const l of on(S)){const q=G.lerp(b,c,l.v);if(G.dist(a,q)>1)o.push(L(a,q,{eR:true,c:lvc(S,l)}))}return o}});
// GANN
const GL=lv([0,0.25,0.382,0.5,0.618,0.75,1]);
def('gannbox',{label:'Gann box',n:2,box:true,def:{c:GRAY,w:1,d:0,lv:GL,lbl:true,fill:true,fo:0.06,dg:true,lfs:10},props:['lv','one','oc','w','d','lbl','pct','lfs','fill','fo'],geo:(P,D,S,E)=>{
  const [a,b]=P,ls=on(S).slice().sort((p,q)=>p.v-q.v),o=[];
  if(S.fill)for(let i=0;i+1<ls.length;i++){const y0=a.y+(b.y-a.y)*ls[i].v,y1=a.y+(b.y-a.y)*ls[i+1].v;o.push(PL(box(a.x,y0,b.x,y1),{close:true,f:CE.rgba(lvc(S,ls[i+1]),S.fo),c:false,nohit:true}))}
  for(const l of ls){const x=a.x+(b.x-a.x)*l.v,y=a.y+(b.y-a.y)*l.v,lc=lvc(S,l),fz=S.lfs||10;o.push(L({x,y:a.y},{x,y:b.y},{c:lc}),L({x:a.x,y},{x:b.x,y},{c:lc}));
    if(S.lbl){o.push(TX(x,Math.min(a.y,b.y)-3,lvTxt(l.v,S),{al:'center',bl:'bottom',c:lc,fs:fz,mono:true,nohit:true}),TX(Math.min(a.x,b.x)-3,y,lvTxt(l.v,S),{al:'right',bl:'middle',c:lc,fs:fz,mono:true,nohit:true}))}}
  o.push(L(a,b,{d:1,w:1,c:GRAY}),L({x:a.x,y:b.y},{x:b.x,y:a.y},{d:1,w:1,c:GRAY}));return o}});
def('gannsq',{label:'Gann square',n:2,box:true,def:{c:GRAY,w:1,d:0,lv:lv([0,0.25,0.5,0.75,1]),arcs:true},props:['lv','one','oc','w','d'],geo:(P,D,S,E)=>{
  const [a,b]=P,dx=b.x-a.x,dy=b.y-a.y,o=[PL(box(a.x,a.y,b.x,b.y),{close:true,w:1})];
  for(const l of on(S)){const lc=lvc(S,l);o.push(L({x:a.x+dx*l.v,y:a.y},{x:a.x+dx*l.v,y:b.y},{c:lc,w:1}),L({x:a.x,y:a.y+dy*l.v},{x:b.x,y:a.y+dy*l.v},{c:lc,w:1}));
    if(l.v>0){o.push(L(a,{x:b.x,y:a.y+dy*l.v},{c:lc,d:1,w:1}),L(a,{x:a.x+dx*l.v,y:b.y},{c:lc,d:1,w:1}));
      const sx=Math.sign(dx)||1,sy=Math.sign(dy)||1;const ang0=sy>0?(sx>0?0:Math.PI/2):(sx>0?-Math.PI/2:Math.PI);
      o.push(EL(a.x,a.y,Math.abs(dx)*l.v,Math.abs(dy)*l.v,{a0:ang0,a1:ang0+Math.PI/2,c:CE.rgba(lc,0.8),w:1,nohit:true}))}}
  o.push(L(a,b,{w:1}),L({x:a.x,y:b.y},{x:b.x,y:a.y},{w:1}));return o}});
def('gannfan',{label:'Gann fan',n:2,def:{c:GRAY,w:1,d:0,lbl:true,lfs:10},props:['c','w','d','one','oc','lbl','lfs'],geo:(P,D,S,E)=>{
  const [a,b]=P,dx=b.x-a.x,dy=b.y-a.y;if(Math.abs(dx)<1&&Math.abs(dy)<1)return [];
  const R=[[1,8],[1,4],[1,3],[1,2],[1,1],[2,1],[3,1],[4,1],[8,1]],o=[];
  R.forEach(([p,t],i)=>{const e={x:a.x+dx*t,y:a.y+dy*p},col=S.one?(S.oc||S.c||GRAY):PAL[(i+1)%PAL.length];o.push(L(a,e,{eR:true,c:col}));
    if(S.lbl){const k=Math.min(1,180/Math.max(1,G.dist(a,e)));o.push(TX(a.x+(e.x-a.x)*k+4,a.y+(e.y-a.y)*k,p+'×'+t,{bl:'middle',c:col,fs:S.lfs||10,mono:true,nohit:true}))}});
  return o}});

// ===================================================================================================================== POLA
const patDef={c:BLUE,w:2,d:0,f:BLUE,fo:0.12,tc:'#ffffff',lfs:11};
const ratio=(D,i,j,k)=>{const a=D.pts[i],b=D.pts[j],c=D.pts[k];if(!a||!b||!c)return null;const d0=Math.abs(b.p-a.p);return d0?Math.abs(c.p-b.p)/d0:null};
const pattern=(labels,tris,ratios)=>(P,D,S,E)=>{
  const o=[];
  for(const [i,j,k] of tris||[])if(P[k])o.push(PL([P[i],P[j],P[k]],{close:true,f:fill(S),c:false,nohit:true}));
  o.push(PL(P,{}));
  for(const [i,k,num] of ratios||[]){if(!P[k])continue;const r=num(D);if(r==null)continue;const m=G.mid(P[i],P[k]);
    o.push(L(P[i],P[k],{d:1,w:1}),TX(m.x,m.y,r.toFixed(3),Object.assign(tag(E,S.c),{al:'center',bl:'middle',nohit:true})))}
  labels.forEach((s,i)=>{if(s&&P[i])o.push(ptLabel(P,i,s,S.tc,E,{bg:CE.rgba(S.c,0.9),pad:4,fs:S.lfs||11}))});
  return o;
};
def('xabcd',{label:'Pola XABCD',n:5,def:patDef,props:['c','w','d','f','fo','fon','tc','lfs'],geo:pattern(['X','A','B','C','D'],[[0,1,2],[2,3,4]],
  [[0,2,D=>ratio(D,0,1,2)],[1,3,D=>ratio(D,1,2,3)],[2,4,D=>ratio(D,2,3,4)],[0,4,D=>{const a=D.pts[0],b=D.pts[1],d=D.pts[4];return d&&Math.abs(b.p-a.p)?Math.abs(d.p-b.p)/Math.abs(b.p-a.p):null}]])});
def('cypher',{label:'Pola Cypher',n:5,def:patDef,props:['c','w','d','f','fo','fon','tc','lfs'],geo:pattern(['X','A','B','C','D'],[[0,1,2],[2,3,4]],
  [[0,2,D=>ratio(D,0,1,2)],[0,3,D=>{const x=D.pts[0],a=D.pts[1],c=D.pts[3];return c&&Math.abs(a.p-x.p)?Math.abs(c.p-x.p)/Math.abs(a.p-x.p):null}],
   [0,4,D=>{const x=D.pts[0],c=D.pts[3],d=D.pts[4];return d&&Math.abs(c.p-x.p)?Math.abs(c.p-d.p)/Math.abs(c.p-x.p):null}]])});
def('abcd',{label:'Pola ABCD',n:4,def:patDef,props:['c','w','d','tc','lfs'],geo:pattern(['A','B','C','D'],[],[[0,2,D=>ratio(D,0,1,2)],[1,3,D=>ratio(D,1,2,3)]])});
def('hs',{label:'Head & shoulders',n:7,def:patDef,props:['c','w','d','f','fo','fon','tc','lfs'],geo:(P,D,S,E)=>{
  const o=pattern(['','Bahu kiri','','Kepala','','Bahu kanan',''],[[0,1,2],[2,3,4],[4,5,6]],[])(P,D,S,E);
  if(P[4])o.push(L(P[2],P[4],{eL:true,eR:true,d:1,c:S.c}));return o}});
def('tripat',{label:'Pola segitiga',n:4,def:patDef,props:['c','w','d','f','fo','fon','tc','lfs'],geo:(P,D,S,E)=>{
  const o=[];if(P[3]){o.push(PL([P[0],P[1],P[3],P[2]],{close:true,f:fill(S),c:false,nohit:true}),L(P[0],P[2],{eR:true,d:1}),L(P[1],P[3],{eR:true,d:1}))}
  return o.concat(pattern(['A','B','C','D'],[],[])(P,D,S,E))}});
def('three',{label:'Three drives',n:7,def:patDef,props:['c','w','d','tc','lfs'],geo:pattern(['','1','','2','','3',''],[],[[1,3,D=>ratio(D,1,2,3)],[3,5,D=>ratio(D,3,4,5)]])});
// ELLIOTT
const ew=labels=>(P,D,S,E)=>{const o=[PL(P,{})];labels.forEach((s,i)=>{if(s&&P[i])o.push(ptLabel(P,i,s,S.c,E,{fs:S.lfs||13}))});return o};
const ewDef={c:'#26a69a',w:2,d:0,lfs:13};
def('ew_imp',{label:'Elliott impuls (12345)',n:6,def:ewDef,props:['c','w','d','lfs'],geo:ew(['0','1','2','3','4','5'])});
def('ew_cor',{label:'Elliott koreksi (ABC)',n:4,def:Object.assign({},ewDef,{c:'#ff9800'}),props:['c','w','d','lfs'],geo:ew(['0','A','B','C'])});
def('ew_tri',{label:'Elliott segitiga (ABCDE)',n:6,def:Object.assign({},ewDef,{c:'#ff9800'}),props:['c','w','d','lfs'],geo:ew(['0','A','B','C','D','E'])});
def('ew_dbl',{label:'Elliott double combo (WXY)',n:4,def:Object.assign({},ewDef,{c:'#4c8dff'}),props:['c','w','d','lfs'],geo:ew(['0','W','X','Y'])});
def('ew_tpl',{label:'Elliott triple combo (WXYXZ)',n:6,def:Object.assign({},ewDef,{c:'#4c8dff'}),props:['c','w','d','lfs'],geo:ew(['0','W','X','Y','X','Z'])});
// SIKLUS
def('cyc',{label:'Garis siklus',n:2,def:{c:BLUE,w:1,d:0},props:['c','w','d'],geo:(P,D,S,E)=>{
  const i0=E.it(D.pts[0].t),u=Math.abs(E.it(D.pts[1].t)-i0),o=[L(P[0],P[1],{d:1,w:1})];if(u<1)return o;
  for(let k=0;k<500;k++){const x=E.x(i0+u*k);if(x>E.pw+5)break;if(x>=-5)o.push(L({x,y:0},{x,y:E.ph},{}))}return o}});
def('tcyc',{label:'Siklus waktu',n:2,def:{c:BLUE,w:1,d:0,f:BLUE,fo:0.06},props:['c','w','d','f','fo','fon'],geo:(P,D,S,E)=>{
  const [a,b]=P,i0=E.it(D.pts[0].t),u=Math.abs(E.it(D.pts[1].t)-i0),o=[];if(u<1)return [L(a,b)];
  const rx=u*E.bs/2,ry=Math.max(6,Math.abs(b.y-a.y)),up=b.y<=a.y;
  for(let k=0;k<300;k++){const cx=E.x(i0+u*(k+0.5));if(cx-rx>E.pw)break;if(cx+rx<0)continue;o.push(EL(cx,a.y,rx,ry,{a0:up?Math.PI:0,a1:up?Math.PI*2:Math.PI,f:fill(S)}))}
  return o}});
def('sine',{label:'Garis sinus',n:2,def:{c:BLUE,w:2,d:0},props:['c','w','d'],geo:(P,D,S,E)=>{
  const [a,b]=P,hp=b.x-a.x;if(Math.abs(hp)<2)return [L(a,b)];const y0=(a.y+b.y)/2,amp=(b.y-a.y)/2,pts=[];
  for(let x=0;x<=E.pw;x+=3)pts.push({x,y:y0-amp*Math.cos(Math.PI*(x-a.x)/hp)});return [PL(pts,{})]},
  hdl:P=>P.map((p,k)=>({x:p.x,y:p.y,k}))});

// ===================================================================================================================== PROYEKSI & UKUR
// Posisi long/short. Hasil dihitung dari bar SETELAH bar entry sampai waktu akhir (maks. bar terlihat/replay):
// TP & SL tersentuh di bar yang sama -> dianggap SL (konservatif).
const posRes=(dir,D,E)=>{
  const [A,TP,SL]=D.pts,b=E.bars;
  const iS=Math.floor(E.it(A.t))+1,iE=Math.min(E.lim,Math.floor(E.it(TP.t)));
  if(iS>E.lim||iS>iE)return {st:'wait'};
  for(let i=Math.max(0,iS);i<=iE;i++){const r=b[i],hT=dir>0?r[2]>=TP.p:r[3]<=TP.p,hS=dir>0?r[3]<=SL.p:r[2]>=SL.p;
    if(hS)return {st:'sl',i,p:SL.p,amb:hT};if(hT)return {st:'tp',i,p:TP.p}}
  return {st:'open',i:iE,p:b[iE][4]};
};
const pos=dir=>(P,D,S,E)=>{
  const [e,t,s]=P;if(!s)return [];
  const [A,TP,SL]=D.pts,x0=e.x,x1=Math.max(t.x,e.x+6);
  const o=[PL(box(x0,e.y,x1,t.y),{close:true,f:CE.rgba(S.cu,S.fo),c:false}),PL(box(x0,e.y,x1,s.y),{close:true,f:CE.rgba(S.cd,S.fo),c:false}),L({x:x0,y:e.y},{x:x1,y:e.y},{c:GRAY,w:1})];
  const risk=Math.abs(A.p-SL.p),rew=Math.abs(TP.p-A.p),rr=risk?rew/risk:0,qty=risk?(S.acc||0)*(S.risk||0)/100/risk:0,tick=Math.pow(10,-E.prec);
  const lbl=(y,txt,col,below)=>TX((x0+x1)/2,y+(below?4:-4),txt,{al:'center',bl:below?'top':'bottom',bg:CE.rgba(col,0.92),c:'#fff',fs:11,mono:true,nohit:true});
  const up=t.y<s.y;
  o.push(lbl(t.y,'Target '+E.fp(TP.p)+' ('+F.pct(A.p,TP.p)+') · '+Math.round(Math.abs(TP.p-A.p)/tick)+' tick',S.cu,!up));
  o.push(lbl(s.y,'Stop '+E.fp(SL.p)+' ('+F.pct(A.p,SL.p)+') · '+Math.round(Math.abs(SL.p-A.p)/tick)+' tick',S.cd,up));
  const R=posRes(dir,D,E);let st='';
  if(R.st!=='wait'){const xr=E.x(R.i),yr=E.y(R.p);o.push(L({x:x0,y:e.y},{x:xr,y:yr},{d:1,w:1,c:'#c8d0dc',nohit:true}));
    if(R.st==='tp')st='\n✓ TP kena';else if(R.st==='sl')st=R.amb?'\n✗ SL (TP & SL di bar yang sama)':'\n✗ SL kena';
    else{const v=dir*(R.p-A.p)/A.p*100;st='\n⧗ berjalan '+(v>=0?'+':'')+v.toFixed(2)+'%'}}
  o.push(TX(x1+6,e.y,(dir>0?'LONG':'SHORT')+' '+E.fp(A.p)+'\nR/R '+rr.toFixed(2)+(qty?' · Qty '+(qty>=100?qty.toFixed(0):qty>=1?qty.toFixed(2):qty.toPrecision(3)):'')+st,
    Object.assign(tag(E,dir>0?S.cu:S.cd),{bl:'middle'})));
  return o;
};
const posHdl=(P,D,S,E)=>{const [e,t,s]=P;if(!s)return [];const x1=Math.max(t.x,e.x+6);return [{x:e.x,y:e.y,k:0},{x:x1,y:t.y,k:1},{x:x1,y:s.y,k:2}]};
const posDrag=(D,k,q)=>{if(k===0)D.pts[0]=q;else{D.pts[k]={t:q.t,p:q.p};D.pts[k===1?2:1]={t:q.t,p:D.pts[k===1?2:1].p}}if(D.pts[1].t<=D.pts[0].t){D.pts[1].t=D.pts[2].t=D.pts[0].t+1}};
const posCreate=dir=>(D,q,E)=>{const span=Math.abs(E.p(0)-E.p(E.ph))||Math.abs(q.p)*0.02||1,t1=E.ti(E.it(q.t)+30);
  D.pts=[q,{t:t1,p:q.p+dir*span*0.1},{t:t1,p:q.p-dir*span*0.05}]};
const posDef={cu:GREEN,cd:RED,fo:0.2,acc:1000,risk:1,w:1};
def('long',{label:'Posisi long',n:3,def:posDef,props:['cu','cd','fo','acc','risk'],geo:pos(1),hdl:posHdl,drag:posDrag,create:posCreate(1)});
def('short',{label:'Posisi short',n:3,def:posDef,props:['cu','cd','fo','acc','risk'],geo:pos(-1),hdl:posHdl,drag:posDrag,create:posCreate(-1)});
def('barpat',{label:'Bars pattern (salin bar)',n:2,def:{c:BLUE,cu:GREEN,cd:RED,mode:'pct',w:1},props:['c','cu','cd','mode'],geo:(P,D,S,E)=>{
  const [i0,i1]=rng(E,D.pts[0].t,D.pts[1].t);if(i1<i0)return [L(P[0],P[1],{d:1})];
  let lo=Infinity,hi=-Infinity;for(let i=i0;i<=i1;i++){lo=Math.min(lo,E.bars[i][3]);hi=Math.max(hi,E.bars[i][2])}
  const o=[PL(box(E.x(i0)-E.bs/2,E.y(hi),E.x(i1)+E.bs/2,E.y(lo)),{close:true,f:CE.rgba(S.c,0.05),c:CE.rgba(S.c,0.5),w:1,d:1})];
  const C=D.pts[2];if(!C)return o;
  const ic=E.it(C.t),base=E.bars[i0][1],tr=S.mode==='abs'?v=>v-base+C.p:v=>v/base*C.p,list=[];
  for(let k=0;k<=i1-i0;k++){const b=E.bars[i0+k],x=E.x(ic+k);if(x<-E.bs||x>E.pw+E.bs)continue;list.push({x,yo:E.y(tr(b[1])),yh:E.y(tr(b[2])),yl:E.y(tr(b[3])),yc:E.y(tr(b[4])),up:b[4]>=b[1]})}
  if(list.length){const xs=list.map(q=>q.x),ys=list.flatMap(q=>[q.yh,q.yl]);
    o.push({k:'bars',list,bw:E.bs,cu:CE.rgba(S.cu,0.6),cd:CE.rgba(S.cd,0.6),box:{x:Math.min(...xs)-E.bs/2,y:Math.min(...ys),w:Math.max(...xs)-Math.min(...xs)+E.bs,h:Math.max(...ys)-Math.min(...ys)}})}
  return o},
  fin:(D,E)=>{const [i0,i1]=rng(E,D.pts[0].t,D.pts[1].t),b=E.bars[Math.max(0,i1)];D.pts[2]={t:E.ti(i1+2),p:b?b[4]:D.pts[1].p};if(i1<i0)D.pts.length=2},
  hdl:P=>P.map((p,k)=>({x:p.x,y:p.y,k}))});
// VWAP terjangkar: (H+L+C)/3 x volume sejak bar jangkar. Tanpa volume (forex/logam) -> TWAP (bobot sama), diberi label.
def('avwap',{label:'Anchored VWAP',n:1,axis:false,def:{c:ORANGE,w:2,d:0,bd:false},props:['c','w','d','bd'],geo:(P,D,S,E)=>{
  const i0=Math.max(0,idx(E,D.pts[0].t));if(i0>E.lim)return [];
  let sv=0,spv=0,sp2=0;const line=[],u1=[],d1=[],u2=[],d2=[];
  for(let i=i0;i<=E.lim;i++){const b=E.bars[i],tp=(b[2]+b[3]+b[4])/3,v=E.hasVol?b[5]:1;if(!(v>0))continue;sv+=v;spv+=tp*v;sp2+=tp*tp*v;
    const x=E.x(i);if(x<-20)continue;if(x>E.pw+20)break;const vw=spv/sv,sd=Math.sqrt(Math.max(0,sp2/sv-vw*vw));
    line.push({x,y:E.y(vw)});if(S.bd){u1.push({x,y:E.y(vw+sd)});d1.push({x,y:E.y(vw-sd)});u2.push({x,y:E.y(vw+2*sd)});d2.push({x,y:E.y(vw-2*sd)})}}
  const o=[PL(line,{})];
  if(S.bd)o.push(PL(u1,{w:1,c:CE.rgba(S.c,0.7)}),PL(d1,{w:1,c:CE.rgba(S.c,0.7)}),PL(u2,{w:1,d:1,c:CE.rgba(S.c,0.5)}),PL(d2,{w:1,d:1,c:CE.rgba(S.c,0.5)}));
  const lp=line[line.length-1];if(lp&&sv>0)o.push(TX(lp.x+5,lp.y,(E.hasVol?'VWAP ':'TWAP ')+E.fp(spv/sv),{bl:'middle',c:S.c,fs:10,mono:true,nohit:true}));
  return o},
  hdl:(P,D,S,E)=>{const i=idx(E,D.pts[0].t),b=E.bars[CE.clamp(i,0,Math.max(0,E.lim))];return b?[{x:E.x(i),y:E.y((b[2]+b[3]+b[4])/3),k:0}]:[]}});
// Volume profile dari bar (estimasi): volume tiap bar dibagi rata pada rentang high-low-nya. Tanpa volume -> jumlah bar (TPO).
const profile=(i0,i1,S,E)=>{
  let lo=Infinity,hi=-Infinity;for(let i=i0;i<=i1;i++){lo=Math.min(lo,E.bars[i][3]);hi=Math.max(hi,E.bars[i][2])}
  const n=CE.clamp(Math.round(S.rows||24),4,240);if(!(hi>lo))return null;
  const st=(hi-lo)/n,up=new Float64Array(n),dn=new Float64Array(n);
  for(let i=i0;i<=i1;i++){const b=E.bars[i],v=E.hasVol?b[5]:1;if(!(v>0))continue;const isUp=b[4]>=b[1],span=b[2]-b[3];
    const a=CE.clamp(Math.floor((b[3]-lo)/st),0,n-1),z=CE.clamp(Math.floor((b[2]-lo)/st),0,n-1);
    for(let k=a;k<=z;k++){const ov=span>0?(Math.min(b[2],lo+(k+1)*st)-Math.max(b[3],lo+k*st))/span:1/(z-a+1);if(ov>0)(isUp?up:dn)[k]+=v*ov}}
  const tot=Array.from(up,(u,k)=>u+dn[k]);let poc=0;for(let k=1;k<n;k++)if(tot[k]>tot[poc])poc=k;
  const all=tot.reduce((p,q)=>p+q,0),want=all*(S.va||70)/100;let vl=poc,vh=poc,acc=tot[poc];
  while(acc<want&&(vl>0||vh<n-1)){const nl=vl>0?tot[vl-1]:-1,nh=vh<n-1?tot[vh+1]:-1;if(nh>=nl){vh++;acc+=tot[vh]}else{vl--;acc+=tot[vl]}}
  return {lo,hi,st,n,up,dn,tot,poc,vl,vh,max:Math.max(...tot)||1};
};
const vpGeo=anch=>(P,D,S,E)=>{
  let i0,i1;if(anch){i0=Math.max(0,idx(E,D.pts[0].t));i1=E.lim}else[i0,i1]=rng(E,D.pts[0].t,D.pts[1].t);
  if(i1<i0||i0>E.lim)return [];
  const pf=profile(i0,i1,S,E);if(!pf)return [];
  const x0=E.x(i0)-E.bs/2,x1=E.x(i1)+E.bs/2,W=Math.max(40,(x1-x0)*(anch?0.35:0.6)),o=[];
  o.push(PL(box(x0,E.y(pf.hi),x1,E.y(pf.lo)),{close:true,c:CE.rgba(S.c,0.35),w:1,d:1,f:CE.rgba(S.c,0.03)}));
  for(let k=0;k<pf.n;k++){const yT=E.y(pf.lo+(k+1)*pf.st),yB=E.y(pf.lo+k*pf.st),hh=Math.max(1,Math.abs(yB-yT)-1),y=Math.min(yT,yB)+0.5;
    const wu=pf.up[k]/pf.max*W,wd=pf.dn[k]/pf.max*W,inVA=k>=pf.vl&&k<=pf.vh,a=inVA?0.55:0.25;
    if(wu>0)o.push(PL(box(x0,y,x0+wu,y+hh),{close:true,f:CE.rgba(S.cu,a),c:false,nohit:true}));
    if(wd>0)o.push(PL(box(x0+wu,y,x0+wu+wd,y+hh),{close:true,f:CE.rgba(S.cd,a),c:false,nohit:true}))}
  const yp=E.y(pf.lo+(pf.poc+0.5)*pf.st),yh=E.y(pf.lo+(pf.vh+1)*pf.st),yl=E.y(pf.lo+pf.vl*pf.st);
  o.push(L({x:x0,y:yp},{x:x1,y:yp},{c:S.c,w:2}),L({x:x0,y:yh},{x:x1,y:yh},{c:S.c,w:1,d:1,nohit:true}),L({x:x0,y:yl},{x:x1,y:yl},{c:S.c,w:1,d:1,nohit:true}),
    TX(x1+4,yp,'POC '+E.fp(pf.lo+(pf.poc+0.5)*pf.st),{bl:'middle',c:S.c,fs:10,mono:true,nohit:true}),
    TX(x1+4,yh,'VAH',{bl:'middle',c:CE.rgba(S.c,0.8),fs:9,mono:true,nohit:true}),TX(x1+4,yl,'VAL',{bl:'middle',c:CE.rgba(S.c,0.8),fs:9,mono:true,nohit:true}));
  if(!E.hasVol)o.push(TX(x0+2,E.y(pf.hi)-3,'tanpa volume: jumlah bar',{bl:'bottom',c:E.th.text,fs:9,nohit:true}));
  return o;
};
const vpDef={c:'#ff5c78',cu:'#26a69a',cd:'#f23645',rows:24,va:70,w:1};
def('frvp',{label:'Fixed range volume profile',n:2,axis:false,def:vpDef,props:['c','cu','cd','rows','va'],geo:vpGeo(false)});
def('avp',{label:'Anchored volume profile',n:1,axis:false,def:vpDef,props:['c','cu','cd','rows','va'],geo:vpGeo(true)});
// PENGUKUR
const span=(D,E)=>{const [i0,i1]=rng(E,D.pts[0].t,D.pts[1].t);let v=0;if(E.hasVol)for(let i=i0;i<=i1;i++)v+=E.bars[i][5];
  return Math.round(E.it(D.pts[1].t)-E.it(D.pts[0].t))+' bar · '+CE.fmtSpan(D.pts[1].t-D.pts[0].t)+(E.hasVol?' · Vol '+CE.fmtVol(v):'')};
const pdiff=(D,E)=>{const dp=D.pts[1].p-D.pts[0].p;return F.sgn(dp,E.fp)+' ('+F.pct(D.pts[0].p,D.pts[1].p)+') · '+Math.round(dp/Math.pow(10,-E.prec))+' tick'};
const mLbl=(x,y,s,col,below)=>TX(x,y+(below?6:-6),s,{al:'center',bl:below?'top':'bottom',bg:CE.rgba(col,0.92),c:'#fff',fs:11,mono:true});
def('prange',{label:'Rentang harga',n:2,box:true,def:{c:BLUE,f:BLUE,fo:0.12,w:1},props:['c','f','fo','fon'],geo:(P,D,S,E)=>{
  const [a,b]=P,xm=(a.x+b.x)/2;return [PL(box(a.x,a.y,b.x,b.y),{close:true,f:fill(S),c:false}),L({x:a.x,y:a.y},{x:b.x,y:a.y}),L({x:a.x,y:b.y},{x:b.x,y:b.y}),
    L({x:xm,y:a.y},{x:xm,y:b.y},{ah:true}),mLbl(xm,b.y,pdiff(D,E),S.c,b.y>a.y)]}});
def('drange',{label:'Rentang tanggal',n:2,box:true,def:{c:BLUE,f:BLUE,fo:0.12,w:1},props:['c','f','fo','fon'],geo:(P,D,S,E)=>{
  const [a,b]=P,ym=(a.y+b.y)/2;return [PL(box(a.x,a.y,b.x,b.y),{close:true,f:fill(S),c:false}),L({x:a.x,y:a.y},{x:a.x,y:b.y}),L({x:b.x,y:a.y},{x:b.x,y:b.y}),
    L({x:a.x,y:ym},{x:b.x,y:ym},{ah:true}),mLbl((a.x+b.x)/2,Math.max(a.y,b.y),span(D,E),S.c,true)]}});
const dpGeo=(P,D,S,E,col)=>{const [a,b]=P,xm=(a.x+b.x)/2,ym=(a.y+b.y)/2,c=col||S.c;
  return [PL(box(a.x,a.y,b.x,b.y),{close:true,f:CE.rgba(c,S.fo!=null?S.fo:0.12),c:false}),L({x:xm,y:a.y},{x:xm,y:b.y},{ah:true,c}),L({x:a.x,y:ym},{x:b.x,y:ym},{ah:true,c}),
    mLbl(xm,Math.max(a.y,b.y),pdiff(D,E)+'\n'+span(D,E),c,true)]};
def('dprange',{label:'Rentang tanggal & harga',n:2,box:true,def:{c:BLUE,f:BLUE,fo:0.12,w:1},props:['c','fo'],geo:(P,D,S,E)=>dpGeo(P,D,S,E)});
def('measure',{label:'Ukur',n:2,hidden:true,def:{fo:0.15,w:1},geo:(P,D,S,E)=>dpGeo(P,D,S,E,D.pts[1].p>=D.pts[0].p?'#4c8dff':'#f23645')});

// ===================================================================================================================== BENTUK
def('brush',{label:'Kuas',n:0,free:true,noh:true,def:{c:ORANGE,w:2,d:0},props:['c','w','d','al','ar'],geo:(P,D,S)=>[PL(P,{ah:S.ar,at:S.al})]});
def('hl',{label:'Stabilo',n:0,free:true,noh:true,def:{c:'#ffeb3b',w:14,fo:0.35},props:['c','w','fo'],geo:(P,D,S)=>[PL(P,{c:CE.rgba(S.c,S.fo!=null?S.fo:0.35)})]});
def('arrowmk',{label:'Penanda panah',n:2,def:{c:BLUE,w:1,txt:''},props:['c','txt','tc','fs','b','it'],geo:(P,D,S)=>{
  const [a,b]=P,len=G.dist(a,b);if(len<3)return [];const ux=(b.x-a.x)/len,uy=(b.y-a.y)/len,nx=-uy,ny=ux,hw=Math.min(len*0.45,13),sw=hw*0.42,hl=Math.min(len*0.55,hw*1.6),hb={x:b.x-ux*hl,y:b.y-uy*hl};
  const o=[PL([{x:a.x+nx*sw,y:a.y+ny*sw},{x:hb.x+nx*sw,y:hb.y+ny*sw},{x:hb.x+nx*hw,y:hb.y+ny*hw},b,{x:hb.x-nx*hw,y:hb.y-ny*hw},{x:hb.x-nx*sw,y:hb.y-ny*sw},{x:a.x-nx*sw,y:a.y-ny*sw}],{close:true,f:S.c,c:false})];
  if(D.txt)o.push(TX(a.x-ux*8,a.y-uy*8,D.txt,{al:ux>0?'right':'left',bl:'middle',c:S.tc||S.c,fs:S.fs||12,b:S.b,it:S.it}));return o}});
def('arrow',{label:'Panah',n:2,def:{c:BLUE,w:2,d:0,ar:true},props:['c','w','d','al','ar'],geo:(P,D,S)=>[L(P[0],P[1],{ah:S.ar!==false,at:S.al})]});
const mk=dir=>(P,D,S)=>{const a=P[0],s=8,y=a.y+(dir>0?s*0.2:-s*0.2),o=[];
  const pts=dir>0?[{x:a.x,y},{x:a.x+s,y:y+s},{x:a.x+s*0.42,y:y+s},{x:a.x+s*0.42,y:y+s*2.1},{x:a.x-s*0.42,y:y+s*2.1},{x:a.x-s*0.42,y:y+s},{x:a.x-s,y:y+s}]
    :[{x:a.x,y},{x:a.x+s,y:y-s},{x:a.x+s*0.42,y:y-s},{x:a.x+s*0.42,y:y-s*2.1},{x:a.x-s*0.42,y:y-s*2.1},{x:a.x-s*0.42,y:y-s},{x:a.x-s,y:y-s}];
  o.push(PL(pts,{close:true,f:S.c,c:false}));if(D.txt)o.push(TX(a.x,y+(dir>0?s*2.1+4:-s*2.1-4),D.txt,{al:'center',bl:dir>0?'top':'bottom',c:S.tc||S.c,fs:S.fs||12,b:S.b,it:S.it}));return o};
def('arrowup',{label:'Panah naik',n:1,def:{c:'#26a69a',txt:''},props:['c','txt','tc','fs','b','it'],geo:mk(1)});
def('arrowdn',{label:'Panah turun',n:1,def:{c:'#f23645',txt:''},props:['c','txt','tc','fs','b','it'],geo:mk(-1)});
const SP=['c','w','d','f','fo','fon'];
def('rect',{label:'Persegi',n:2,box:true,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.15,tah:'c',tav:'m'},props:[...SP,'el','er','txt','tc','fs','b','it','tah','tav'],geo:(P,D,S,E)=>{
  const [a,b]=P,x0=S.el?0:Math.min(a.x,b.x),x1=S.er?E.pw:Math.max(a.x,b.x),o=[PL(box(x0,a.y,x1,b.y),{close:true,f:fill(S)})];
  if(D.txt){const ah=S.tah||'c',av=S.tav||'m',lo=Math.min(a.x,b.x),hi=Math.max(a.x,b.x),tp=Math.min(a.y,b.y),bt=Math.max(a.y,b.y);   // teks di dalam kotak
    o.push(TX(ah==='l'?lo+6:ah==='r'?hi-6:(a.x+b.x)/2,av==='t'?tp+6:av==='b'?bt-6:(a.y+b.y)/2,D.txt,{al:ah==='l'?'left':ah==='r'?'right':'center',bl:av==='t'?'top':av==='b'?'bottom':'middle',c:S.tc||S.c,fs:S.fs||12,nohit:true,b:S.b,it:S.it}))}
  return o}});
def('rrect',{label:'Persegi diputar',n:3,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.15},props:SP,geo:(P,D,S)=>{
  const [a,b,c]=P;if(!c)return [L(a,b)];const l=G.dist(a,b)||1,nx=-(b.y-a.y)/l,ny=(b.x-a.x)/l,w=(c.x-a.x)*nx+(c.y-a.y)*ny;
  return [PL([a,b,{x:b.x+nx*w,y:b.y+ny*w},{x:a.x+nx*w,y:a.y+ny*w}],{close:true,f:fill(S)})]},
  hdl:P=>{const [a,b,c]=P;if(!c)return [{...a,k:0},{...b,k:1}];const l=G.dist(a,b)||1,nx=-(b.y-a.y)/l,ny=(b.x-a.x)/l,w=(c.x-a.x)*nx+(c.y-a.y)*ny,m=G.mid(a,b);
    return [{...a,k:0},{...b,k:1},{x:m.x+nx*w,y:m.y+ny*w,k:2}]}});
def('path',{label:'Jalur',n:-1,def:{c:BLUE,w:2,d:0,ar:true},props:['c','w','d','al','ar'],geo:(P,D,S)=>[PL(P,{ah:S.ar!==false,at:S.al})]});
def('circle',{label:'Lingkaran',n:2,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.15},props:SP,geo:(P,D,S)=>{const [a,b]=P,r=G.dist(a,b);return [EL(a.x,a.y,r,r,{f:fill(S)})]}});
def('ellipse',{label:'Elips',n:2,box:true,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.15},props:SP,geo:(P,D,S)=>{const [a,b]=P;return [EL((a.x+b.x)/2,(a.y+b.y)/2,Math.abs(b.x-a.x)/2,Math.abs(b.y-a.y)/2,{f:fill(S)})]}});
def('poly',{label:'Polyline',n:-1,closable:true,nostick:['cl'],def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.15,cl:false},props:[...SP,'cl'],geo:(P,D,S)=>[PL(P,{close:!!S.cl,f:S.cl?fill(S):null})]});
def('triangle',{label:'Segitiga',n:3,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.15},props:SP,geo:(P,D,S)=>[PL(P,{close:P.length>2,f:P.length>2?fill(S):null})]});
def('arc',{label:'Busur',n:3,def:{c:BLUE,w:2,d:0,f:BLUE,fo:0.15},props:SP,geo:(P,D,S)=>{const [a,b,c]=P;if(!c)return [L(a,b)];
  return [{k:'q',a,b,cp:{x:2*c.x-(a.x+b.x)/2,y:2*c.y-(a.y+b.y)/2},f:fill(S)}]}});
def('curve',{label:'Kurva',n:3,def:{c:BLUE,w:2,d:0},props:['c','w','d'],geo:P=>{const [a,b,c]=P;return c?[{k:'q',a,b,cp:c},L(a,c,{d:2,w:1,a:0.4,nohit:true}),L(b,c,{d:2,w:1,a:0.4,nohit:true})]:[L(a,b)]}});
def('dcurve',{label:'Kurva ganda',n:3,def:{c:BLUE,w:2,d:0},props:['c','w','d'],geo:P=>{const [a,b,c]=P;if(!c)return [L(a,b)];const m=G.mid(a,b);return [{k:'cb',a,b,c1:c,c2:{x:2*m.x-c.x,y:2*m.y-c.y}}]}});

// ===================================================================================================================== TEKS & CATATAN
// TP = teks seperti TradingView: isi, warna, ukuran, tebal, miring, latar (nyala + warna + kepekatan), bingkai, perataan
const TP=['txt','tc','fs','b','it','bgon','bg','bgo','bdon','bdc','tah'];
const tAl=S=>S.tah==='c'?'center':S.tah==='r'?'right':undefined;
const tBd=S=>S.bdon?(S.bdc||S.tc||'#e6ecf5'):undefined;
const tbox=(S,E)=>S.bg&&S.bgon!==false?CE.rgba(S.bg,S.bgo!=null?S.bgo:0.85):null;   // bgon:false = latar teks dimatikan
const shown=(D,S,E)=>S.show||E.sel===D.id||E.hov===D.id;
def('text',{label:'Teks',n:1,edit:true,txt:'Teks',def:{tc:'#e6ecf5',fs:14,b:false,bg:'',bgo:0.85,tah:'l'},props:TP,geo:(P,D,S,E)=>[TX(P[0].x,P[0].y,D.txt||' ',{c:S.tc,fs:S.fs,b:S.b,bg:tbox(S,E),bl:'middle',it:S.it,bd:tBd(S),al:tAl(S)})]});
def('atext',{label:'Teks terjangkar (layar)',n:1,scr:true,edit:true,txt:'Catatan',def:{tc:'#e6ecf5',fs:14,b:false,bg:'#1e2738',bgo:0.85,tah:'l'},props:TP,geo:(P,D,S,E)=>[TX(P[0].x,P[0].y,D.txt||' ',{c:S.tc,fs:S.fs,b:S.b,bg:tbox(S,E),bl:'middle',it:S.it,bd:tBd(S),al:tAl(S)})]});
def('note',{label:'Catatan',n:1,edit:true,txt:'Catatan',def:{c:'#ffb74d',tc:'#e6ecf5',fs:12,bg:'#1e2738',bgo:0.95,show:false},props:['c','txt','tc','fs','b','it','bgon','bg','bgo','show'],geo:(P,D,S,E)=>{
  const a=P[0],o=[PL(box(a.x-8,a.y-8,a.x+8,a.y+8),{close:true,f:S.c,c:false}),TX(a.x,a.y,'✎',{al:'center',bl:'middle',c:'#1a1206',fs:11,b:true,nohit:true})];
  if(shown(D,S,E)&&D.txt)o.push(TX(a.x+12,a.y-8,D.txt,{c:S.tc,fs:S.fs,bg:S.bgon===false?null:tbox(S,E)||'rgba(30,39,56,.95)',bd:S.c,b:S.b,it:S.it}));return o}});
def('pnote',{label:'Catatan harga',n:2,edit:true,txt:'',askText:false,def:{c:BLUE,tc:'#ffffff',fs:12,w:1},props:['c','txt','tc','fs','b','it'],geo:(P,D,S,E)=>{
  const [a,b]=P;return [L(a,b),EL(a.x,a.y,3,3,{f:S.c}),TX(b.x,b.y,(D.txt?D.txt+'\n':'')+E.fp(D.pts[0].p),{al:b.x>=a.x?'left':'right',bl:'middle',bg:CE.rgba(S.c,0.92),c:S.tc,fs:S.fs,mono:!D.txt,b:S.b,it:S.it})]}});
def('pin',{label:'Pin',n:1,edit:true,txt:'',def:{c:'#f23645',tc:'#e6ecf5',fs:12,show:false},props:['c','txt','tc','fs','b','it','show'],geo:(P,D,S,E)=>{
  const a=P[0],o=[L(a,{x:a.x,y:a.y-12},{w:2}),EL(a.x,a.y-17,6,6,{f:S.c})];if(shown(D,S,E)&&D.txt)o.push(TX(a.x+10,a.y-26,D.txt,{c:S.tc,fs:S.fs,bg:'rgba(30,39,56,.95)',bd:S.c,b:S.b,it:S.it}));return o}});
def('callout',{label:'Callout',n:2,edit:true,txt:'Callout',def:{c:BLUE,tc:'#ffffff',fs:13,bg:BLUE,bgo:0.92},props:['c','txt','tc','fs','b','it','bgon','bg','bgo'],geo:(P,D,S,E)=>{
  const [a,b]=P;return [L(a,b,{w:2,nohit:true}),EL(a.x,a.y,3,3,{f:S.c}),TX(b.x,b.y,D.txt||' ',{al:'center',bl:'middle',bg:S.bgon===false?null:tbox(S,E)||CE.rgba(S.c,0.92),c:S.tc,fs:S.fs,pad:8,b:S.b,it:S.it})]}});
def('comment',{label:'Komentar',n:1,edit:true,txt:'Komentar',def:{c:BLUE,tc:'#ffffff',fs:13},props:['c','txt','tc','fs','b','it'],geo:(P,D,S,E)=>{
  const a=P[0],t=TX(a.x+6,a.y-14,D.txt||' ',{bl:'bottom',bg:CE.rgba(S.c,0.92),c:S.tc,fs:S.fs,pad:7,r:8,b:S.b,it:S.it});
  return [PL([{x:a.x,y:a.y},{x:a.x+6,y:a.y-15},{x:a.x+16,y:a.y-15}],{close:true,f:CE.rgba(S.c,0.92),c:false}),t]}});
def('plabel',{label:'Label harga',n:1,def:{c:BLUE,tc:'#ffffff',fs:12},props:['c','tc','fs','b'],geo:(P,D,S,E)=>{
  const a=P[0];return [PL([{x:a.x,y:a.y},{x:a.x+8,y:a.y-8},{x:a.x+8,y:a.y+8}],{close:true,f:CE.rgba(S.c,0.95),c:false}),TX(a.x+8,a.y,E.fp(D.pts[0].p),{bl:'middle',bg:CE.rgba(S.c,0.95),c:S.tc,fs:S.fs,mono:true,r:3,b:S.b})]}});
def('signpost',{label:'Signpost',n:1,edit:true,txt:'Sinyal',def:{c:'#ff9800',tc:'#1a1206',fs:12,b:true},props:['c','txt','tc','fs','b','it'],geo:(P,D,S,E)=>{
  const a=P[0],top=a.y-34;return [L(a,{x:a.x,y:top},{w:2}),EL(a.x,a.y,2.5,2.5,{f:S.c}),TX(a.x,top,D.txt||' ',{al:'center',bl:'bottom',bg:CE.rgba(S.c,0.95),c:S.tc,fs:S.fs,b:S.b!=null?S.b:true,pad:6,r:10,it:S.it})]}});
def('flag',{label:'Bendera',n:1,def:{c:'#f23645',w:2},props:['c'],geo:(P,D,S)=>{const a=P[0];
  return [L(a,{x:a.x,y:a.y-24},{w:2}),PL([{x:a.x,y:a.y-24},{x:a.x+15,y:a.y-24},{x:a.x+11,y:a.y-19.5},{x:a.x+15,y:a.y-15},{x:a.x,y:a.y-15}],{close:true,f:S.c,c:false})]}});
def('emoji',{label:'Emoji / ikon',n:1,def:{em:'🚀',fs:26},props:['em','fs'],geo:(P,D,S)=>[TX(P[0].x,P[0].y,S.em||'🚀',{al:'center',bl:'middle',fs:S.fs||26})]});

// ===================================================================================================================== IKON & GRUP TOOLBAR
const I=p=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'+p+'</svg>';
const dot=(x,y)=>`<circle cx="${x}" cy="${y}" r="1.7" fill="currentColor" stroke="none"/>`;
CT.ICON={
  'cur:cross':I('<path d="M12 3v18M3 12h18"/>'),'cur:dot':I('<circle cx="12" cy="12" r="3" fill="currentColor"/>'),
  'cur:arrow':I('<path d="M6 3l12 9-5.4 1.3 3.4 6.5-2.3 1.1-3.3-6.5L6 18z"/>'),eraser:I('<path d="M4 15l8.5-8.5 6 6L12 19H8z"/><path d="M9 21h11"/>'),
  trend:I('<path d="M5 19L19 5"/>'+dot(5,19)+dot(19,5)),ray:I('<path d="M5 19L21 3"/>'+dot(5,19)+dot(12,12)),info:I('<path d="M4 20L14 10"/>'+dot(4,20)+dot(14,10)+'<rect x="14" y="3" width="7" height="5" rx="1"/>'),
  ext:I('<path d="M2 22L22 2"/>'+dot(8,16)+dot(16,8)),angle:I('<path d="M4 19L18 6M4 19h16"/><path d="M11 19a7 7 0 0 0-1.8-4.7"/>'),
  hline:I('<path d="M2 12h20"/>'+dot(12,12)),hray:I('<path d="M8 12h14"/>'+dot(8,12)),vline:I('<path d="M12 2v20"/>'+dot(12,12)),cross:I('<path d="M12 2v20M2 12h20"/>'+dot(12,12)),
  chan:I('<path d="M3 15L16 4M8 20L21 9"/><path d="M5.5 17.5l13-11" stroke-dasharray="2 2.5"/>'),regr:I('<path d="M3 13L21 5M3 18l18-8" stroke-dasharray="2 2"/><path d="M3 15.5l18-8"/>'),
  flat:I('<path d="M3 19L21 10M3 5h18"/>'),disjoint:I('<path d="M3 8l18 5M3 19l18-6"/>'),
  pitch:I('<path d="M2 12h7M9 5v14M9 5h13M9 12h13M9 19h13"/>'+dot(2,12)),schiff:I('<path d="M3 15l6-3M9 5v14M9 5h13M9 12h13M9 19h13"/>'+dot(3,15)),mschiff:I('<path d="M4 9l5 3M9 5v14M9 5h13M9 12h13M9 19h13"/>'+dot(4,9)),
  fibret:I('<path d="M3 4h18M3 9h18M3 13h18M3 20h18"/><path d="M5 20L19 4" stroke-dasharray="2 2.5"/>'),fibext:I('<path d="M3 17l4-9 4 5"/><path d="M12 5h9M12 9.5h9M12 14h9M12 19h9"/>'),
  fibchan:I('<path d="M3 13L14 3M5 18L17 7M8 22L21 11"/>'),fibtz:I('<path d="M3 3v18M6 3v18M9 3v18M13 3v18M20 3v18"/>'),
  fibfan:I('<path d="M3 21L21 3M3 21L21 9M3 21L21 15M3 21L9 3"/>'),fibtime:I('<path d="M4 3v18M9 3v18M17 3v18"/><path d="M4 16l5-6 4 3" stroke-dasharray="2 2"/>'),
  fibcirc:I('<circle cx="12" cy="12" r="2.5"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="9.5"/>'),
  fibspiral:I('<path d="M13 12a1.5 1.5 0 0 0-3 0 3 3 0 0 0 6 0 5 5 0 0 0-10 0 8 8 0 0 0 16 0"/>'),
  fibarc:I('<path d="M3 20a9 9 0 0 1 18 0M6.5 20a5.5 5.5 0 0 1 11 0M10 20a2 2 0 0 1 4 0"/>'),
  fibwedge:I('<path d="M3 20L21 5M3 20h18"/><path d="M12 20a9 9 0 0 0-1.6-5.2M18 20a15 15 0 0 0-2.7-8.6"/>'),
  pitchfan:I('<path d="M3 21L19 3M3 21L21 9M3 21L21 15"/><path d="M19 3l2 12" stroke-dasharray="2 2"/>'),
  gannbox:I('<rect x="3" y="3" width="18" height="18" rx="1"/><path d="M3 9h18M3 15h18M9 3v18M15 3v18"/>'),gannsq:I('<rect x="3" y="3" width="18" height="18" rx="1"/><path d="M3 21L21 3M3 3l18 18"/>'),
  gannfan:I('<path d="M3 21L21 3M3 21L21 9M3 21L21 15M3 21L9 3M3 21L15 3"/>'),
  xabcd:I('<path d="M2 17L7 5l4 9 5-7 6 12"/>'),cypher:I('<path d="M2 15L7 5l3 7 7-9 5 16"/>'),abcd:I('<path d="M3 18L9 6l5 8 7-10"/>'),
  hs:I('<path d="M2 18l4-7 3 4 3-11 3 11 3-4 4 7"/><path d="M2 15h20" stroke-dasharray="2 2"/>'),tripat:I('<path d="M3 5l18 7-18 7"/><path d="M3 5l7 12 4-9"/>'),three:I('<path d="M2 20l3-6 3 3 4-8 3 3 4-8 3 3"/>'),
  ew_imp:I('<path d="M2 20l4-8 3 4 5-11 2 5 5-7"/>'),ew_cor:I('<path d="M3 5l6 11 4-6 8 10"/>'),ew_tri:I('<path d="M2 6l4 12 4-9 4 6 4-4 4 3"/>'),
  ew_dbl:I('<path d="M3 4l6 10 4-5 8 11"/>'),ew_tpl:I('<path d="M2 4l4 8 3-4 4 7 3-4 6 9"/>'),
  cyc:I('<path d="M5 4v16M11 4v16M17 4v16"/><path d="M5 12h12" stroke-dasharray="2 2"/>'),tcyc:I('<path d="M2 18a5 5 0 0 1 10 0a5 5 0 0 1 10 0"/>'),sine:I('<path d="M2 12c2.5-8 5.5-8 8 0s5.5 8 8 0"/>'),
  long:I('<rect x="4" y="3" width="16" height="9" rx="1.5"/><rect x="4" y="12" width="16" height="6" rx="1.5" stroke-dasharray="2 2"/><path d="M12 10V5.5M10 7.5l2-2 2 2"/>'),
  short:I('<rect x="4" y="12" width="16" height="9" rx="1.5"/><rect x="4" y="6" width="16" height="6" rx="1.5" stroke-dasharray="2 2"/><path d="M12 14v4.5M10 16.5l2 2 2-2"/>'),
  barpat:I('<path d="M5 5v10M8 8v9M11 6v8"/><path d="M14 9v10M17 12v9M20 10v8" stroke-dasharray="2 2"/>'),
  avwap:I('<path d="M3 18c4-1 5-9 9-9s5 5 9 3"/>'+dot(3,18)),frvp:I('<path d="M4 3v18"/><path d="M4 6h6M4 9h10M4 12h15M4 15h9M4 18h5"/>'),
  avp:I('<path d="M5 3v18"/><path d="M5 7h5M5 10h10M5 13h14M5 16h8"/>'+dot(5,20)),
  prange:I('<path d="M5 4h14M5 20h14M12 6v12M9 9l3-3 3 3M9 15l3 3 3-3"/>'),drange:I('<path d="M4 5v14M20 5v14M6 12h12M9 9l-3 3 3 3M15 9l3 3-3 3"/>'),
  dprange:I('<rect x="4" y="4" width="16" height="16" rx="1"/><path d="M12 7v10M7 12h10"/>'),
  brush:I('<path d="M4 20c3 0 4-2 4-4s2-3 4-3M12 13l8-9"/>'),hl:I('<path d="M6 18l3.5-1 10-10-2.5-2.5-10 10z"/><path d="M3 21h8"/>'),
  arrowmk:I('<path d="M4 20l9-9-2-2h8v8l-2-2-9 9z"/>'),arrow:I('<path d="M4 20L19 5M11 5h8v8"/>'),arrowup:I('<path d="M12 4l6 7h-4v9h-4v-9H6z"/>'),arrowdn:I('<path d="M12 20l6-7h-4V4h-4v9H6z"/>'),
  rect:I('<rect x="4" y="6" width="16" height="12" rx="1"/>'),rrect:I('<path d="M4 14l8-10 8 6-8 10z"/>'),path:I('<path d="M3 18l6-8 5 5 6-8"/><path d="M16 6h4v4"/>'),
  circle:I('<circle cx="12" cy="12" r="8"/>'),ellipse:I('<ellipse cx="12" cy="12" rx="9" ry="6"/>'),poly:I('<path d="M4 18l4-12 8 3 4 9z"/>'),triangle:I('<path d="M12 4l9 16H3z"/>'),
  arc:I('<path d="M3 18a10 10 0 0 1 18 0"/>'),curve:I('<path d="M3 18C6 4 18 4 21 18"/>'),dcurve:I('<path d="M3 18C8 0 16 24 21 6"/>'),
  text:I('<path d="M5 6h14M12 6v13M9 19h6"/>'),atext:I('<rect x="3" y="3" width="18" height="18" rx="2" stroke-dasharray="2 2"/><path d="M8 8h8M12 8v9"/>'),
  note:I('<path d="M5 4h14v11l-5 5H5z"/><path d="M14 20v-5h5"/>'),pnote:I('<path d="M4 20l6-6"/><rect x="10" y="4" width="11" height="9" rx="1.5"/>'+dot(4,20)),
  pin:I('<path d="M12 21v-7"/><circle cx="12" cy="9" r="5"/>'),callout:I('<path d="M4 4h16v10H11l-5 5v-5H4z"/>'),comment:I('<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/>'),
  plabel:I('<path d="M3 12l5-6h13v12H8z"/>'),signpost:I('<path d="M12 21V9"/><rect x="5" y="3" width="14" height="6" rx="3"/>'),flag:I('<path d="M5 21V4"/><path d="M5 4h12l-3 4 3 4H5"/>'),
  emoji:I('<circle cx="12" cy="12" r="9"/><path d="M8.5 14.5a4.5 4.5 0 0 0 7 0"/><path d="M9 9.5h.01M15 9.5h.01"/>'),
  measure:I('<path d="M3 17L17 3l4 4L7 21z"/><path d="M7 13l2 2M10 10l2 2M13 7l2 2"/>'),zoomin:I('<circle cx="10.5" cy="10.5" r="6.5"/><path d="M20 20l-4.8-4.8M10.5 7.5v6M7.5 10.5h6"/>'),
  magnet:I('<path d="M6 4v8a6 6 0 0 0 12 0V4h-4v8a2 2 0 0 1-4 0V4z"/><path d="M6 8h4M14 8h4"/>'),stay:I('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M14 6l4 4"/><circle cx="19" cy="19" r="2.5"/>'),
  lockAll:I('<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>'),unlock:I('<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/>'),
  hideAll:I('<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'),eyeOff:I('<path d="M3 3l18 18M10.6 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a16 16 0 0 1-3 3.8M6.2 6.3C3.6 8 2 12 2 12s3.5 7 10 7c1.6 0 3-.4 4.2-1"/>'),
  trash:I('<path d="M4 7h16M10 11v6M14 11v6M5 7l1 13h12l1-13M9 7V4h6v3"/>'),tree:I('<path d="M4 6h2M4 12h2M4 18h2M9 6h11M9 12h11M9 18h11"/>'),
  gear:I('<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>'),
  clone:I('<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/>'),front:I('<rect x="8" y="8" width="12" height="12" rx="1.5" fill="currentColor" fill-opacity=".25"/><path d="M4 16V4h12"/>'),
  back:I('<rect x="4" y="4" width="12" height="12" rx="1.5"/><path d="M20 8v12H8" stroke-dasharray="2 2"/>'),
  tpl:I('<path d="M6 3h12v18l-6-4-6 4z"/><path d="M9 8h6M9 11h4"/>'),
  star:I('<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.8l-5.2 2.8 1-5.8-4.3-4.1 5.9-.8z"/>'),
  data:I('<ellipse cx="12" cy="5.5" rx="7.5" ry="2.5"/><path d="M4.5 5.5v13c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5v-13"/><path d="M4.5 12c0 1.4 3.4 2.5 7.5 2.5s7.5-1.1 7.5-2.5"/>'),
  download:I('<path d="M12 3v12M7 10l5 5 5-5M4 20h16"/>'),upload:I('<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>'),
  pen:I('<path d="M4 20l1-4L16 5l3 3L8 19z"/><path d="M14 7l3 3"/>'),
};
CT.GROUPS=[
  {id:'cursor',label:'Kursor',items:[['Kursor',['cur:cross','cur:dot','cur:arrow','eraser']]]},
  {id:'lines',label:'Garis tren',items:[['Garis',['trend','ray','info','ext','angle','hline','hray','vline','cross']],['Channel',['chan','regr','flat','disjoint']],['Pitchfork',['pitch','schiff','mschiff']]]},
  {id:'fib',label:'Fibonacci & Gann',items:[['Fibonacci',['fibret','fibext','fibchan','fibtz','fibfan','fibtime','fibcirc','fibspiral','fibarc','fibwedge','pitchfan']],['Gann',['gannbox','gannsq','gannfan']]]},
  {id:'pat',label:'Pola',items:[['Pola chart',['xabcd','cypher','hs','abcd','tripat','three']],['Gelombang Elliott',['ew_imp','ew_cor','ew_tri','ew_dbl','ew_tpl']],['Siklus',['cyc','tcyc','sine']]]},
  {id:'proj',label:'Proyeksi & pengukur',items:[['Proyeksi',['long','short','barpat']],['Berbasis volume',['avwap','frvp','avp']],['Pengukur',['prange','drange','dprange']]]},
  {id:'shape',label:'Bentuk & kuas',items:[['Kuas',['brush','hl']],['Panah',['arrowmk','arrow','arrowup','arrowdn']],['Bentuk',['rect','rrect','path','circle','ellipse','poly','triangle','arc','curve','dcurve']]]},
  {id:'text',label:'Teks & catatan',items:[['Teks & catatan',['text','atext','note','pnote','pin','callout','comment','plabel','signpost','flag']],['Ikon',['emoji']]]},
];
CT.CURSORS={'cur:cross':'Crosshair','cur:dot':'Titik','cur:arrow':'Panah',eraser:'Penghapus'};
CT.labelOf=id=>CT.CURSORS[id]||(CT.TOOLS[id]&&CT.TOOLS[id].label)||id;
CT.HOTKEYS={};for(const k in CT.TOOLS)if(CT.TOOLS[k].key)CT.HOTKEYS[CT.TOOLS[k].key]=k;
})();
