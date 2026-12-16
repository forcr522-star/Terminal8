// =====================================================================================================================
// GOD EYES · GEDUNG 3D OpenStreetMap (tanpa key) — dipakai bila token Cesium ion (fotorealistik) tidak diisi
//   Ubin vektor OpenFreeMap (skema OpenMapTiles, data © OpenStreetMap contributors, ODbL) layer "building":
//   render_height / render_min_height / colour. Tiap ubin z14 -> satu Primitive Cesium (geometri dibuat di web worker).
//   Poligon dipotong tepat di batas ubin (tanpa duplikat di zona buffer) · alas gedung = tinggi relief (terrarium) yang
//   sama dengan permukaan globe, jadi gedung tidak melayang / tenggelam.
//   GE.mvt.decode(buf) : pembaca Mapbox Vector Tile minimal (protobuf) — hanya yang dibutuhkan, tanpa pustaka luar.
// =====================================================================================================================
(function(){
const h=T.h,GE=T.GE;
const D2R=Math.PI/180;
const TILEJSON='https://tiles.openfreemap.org/planet';
const Z=14;                    // zoom maksimum ubin OpenFreeMap (gedung lengkap)
const SHOW_AGL=3200;           // gedung dimuat saat kamera <= 3,2 km dari tanah
const MAX_TILES=9,KEEP=24;     // ubin aktif sekaligus (3x3 terdekat; ubin kota padat ±300-600 KB) / disimpan (LRU)
const MAX_BLD=14000;           // batas gedung per ubin (kota terpadat)
const GEO_KEEP=12;             // ubin data jalan/tapak gedung yang disimpan untuk MODE JALAN

// ---------------------------------------------------------------- protobuf + MVT minimal
function Pbf(buf){this.b=new Uint8Array(buf);this.p=0;this.e=this.b.length;}
Pbf.prototype={
  varint(){let r=0,s=0,b;do{b=this.b[this.p++];if(s<28)r|=(b&0x7f)<<s;else r+=(b&0x7f)*2**s;s+=7}while(b>=0x80&&this.p<this.e);return r>>>0===r||s>28?r:r>>>0},
  svarint(){const n=this.varint();return n%2===1?(n+1)/-2:n/2},
  skip(t){if(t===0)this.varint();else if(t===1)this.p+=8;else if(t===2){const l=this.varint();this.p+=l}else if(t===5)this.p+=4;else throw new Error('pbf: tipe '+t)},
  str(){const l=this.varint(),s=new TextDecoder().decode(this.b.subarray(this.p,this.p+l));this.p+=l;return s},
  f32(){const v=new DataView(this.b.buffer,this.b.byteOffset+this.p,4).getFloat32(0,true);this.p+=4;return v},
  f64(){const v=new DataView(this.b.buffer,this.b.byteOffset+this.p,8).getFloat64(0,true);this.p+=8;return v},
};
function readValue(pb,end){let v=null;while(pb.p<end){const t=pb.varint(),f=t>>3;
  if(f===1)v=pb.str();else if(f===2)v=pb.f32();else if(f===3)v=pb.f64();else if(f===4||f===5)v=pb.varint();else if(f===6)v=pb.svarint();else if(f===7)v=!!pb.varint();else pb.skip(t&7)}return v}
// hanya layer yang diminta (want) yang fiturnya diurai
function decode(buf,want){
  const pb=new Pbf(buf),out={};
  while(pb.p<pb.e){const tag=pb.varint();
    if(tag>>3!==3){pb.skip(tag&7);continue}
    const len=pb.varint(),end=pb.p+len;
    const ly={name:'',extent:4096,keys:[],vals:[],feats:[]};
    while(pb.p<end){const t=pb.varint(),f=t>>3;
      if(f===1)ly.name=pb.str();
      else if(f===2){const l=pb.varint();ly.feats.push([pb.p,pb.p+l]);pb.p+=l}
      else if(f===3)ly.keys.push(pb.str());
      else if(f===4){const l=pb.varint();ly.vals.push(readValue(pb,pb.p+l))}
      else if(f===5)ly.extent=pb.varint();
      else pb.skip(t&7)}
    if(!want||want.includes(ly.name))out[ly.name]={extent:ly.extent,features:ly.feats.map(([s,e])=>feature(pb,s,e,ly))};
    pb.p=end;                                        // feature() memindah posisi baca: kembali ke akhir layer
  }
  return out;
}
function feature(pb,s,e,ly){
  pb.p=s;const f={type:0,props:{},geom:null};let g0=0,g1=0;
  while(pb.p<e){const t=pb.varint(),k=t>>3;
    if(k===2){const l=pb.varint(),en=pb.p+l;while(pb.p<en){const ki=pb.varint(),vi=pb.varint();f.props[ly.keys[ki]]=ly.vals[vi]}}
    else if(k===3)f.type=pb.varint();
    else if(k===4){const l=pb.varint();g0=pb.p;g1=pb.p+l;pb.p=g1}
    else pb.skip(t&7)}
  // geometri: perintah MoveTo(1) / LineTo(2) / ClosePath(7), parameter zigzag
  const rings=[];let ring=null,x=0,y=0;pb.p=g0;
  while(pb.p<g1){const ci=pb.varint(),cmd=ci&7,n=ci>>3;
    if(cmd===1||cmd===2){for(let i=0;i<n;i++){x+=pb.svarint();y+=pb.svarint();if(cmd===1){ring=[];rings.push(ring)}if(ring)ring.push([x,y])}}
    else if(cmd===7){if(ring&&ring.length)ring.push(ring[0].slice())}}
  f.geom=rings;pb.p=e;return f;
}
GE.mvt={decode};

// luas bertanda (rumus surveyor, koordinat ubin y ke bawah): > 0 = cincin luar (searah jarum jam di layar)
const area=r=>{let a=0;for(let i=0,n=r.length-1;i<n;i++)a+=r[i][0]*r[i+1][1]-r[i+1][0]*r[i][1];return a/2};
// Sutherland–Hodgman: potong cincin ke kotak [0,E]x[0,E]
function clipRing(r,E){
  const edges=[[p=>p[0]>=0,(a,b)=>{const t=(0-a[0])/(b[0]-a[0]);return [0,a[1]+t*(b[1]-a[1])]}],[p=>p[0]<=E,(a,b)=>{const t=(E-a[0])/(b[0]-a[0]);return [E,a[1]+t*(b[1]-a[1])]}],
    [p=>p[1]>=0,(a,b)=>{const t=(0-a[1])/(b[1]-a[1]);return [a[0]+t*(b[0]-a[0]),0]}],[p=>p[1]<=E,(a,b)=>{const t=(E-a[1])/(b[1]-a[1]);return [a[0]+t*(b[0]-a[0]),E]}]];
  let pts=r.slice(0,r.length-1);
  for(const [inside,cut] of edges){if(!pts.length)break;const res=[];
    for(let i=0;i<pts.length;i++){const a=pts[i],b=pts[(i+1)%pts.length],ia=inside(a),ib=inside(b);
      if(ia&&ib)res.push(b);else if(ia&&!ib)res.push(cut(a,b));else if(!ia&&ib){res.push(cut(a,b));res.push(b)}}
    pts=res}
  const out=[];for(const p of pts){const q=out[out.length-1];if(!q||Math.abs(q[0]-p[0])>0.01||Math.abs(q[1]-p[1])>0.01)out.push(p)}
  if(out.length>1){const a=out[0],b=out[out.length-1];if(Math.abs(a[0]-b[0])<=0.01&&Math.abs(a[1]-b[1])<=0.01)out.pop()}
  return out.length>=3?out:null;
}
GE.mvt.clipRing=clipRing;GE.mvt.area=area;
// cincin -> poligon (cincin luar + lubang) menurut tanda luasnya
function polygons(rings){const out=[];let cur=null;
  for(const r of rings){if(r.length<4)continue;const a=area(r);if(a===0)continue;
    if(a>0){cur={outer:r,holes:[]};out.push(cur)}else if(cur)cur.holes.push(r)}
  return out}
GE.mvt.polygons=polygons;

// ---------------------------------------------------------------- data jalan & tapak gedung per ubin (MODE JALAN)
// Koordinat disimpan dalam satuan ubin (0..E) agar ringkas: jalan = ruas garis, gedung = cincin (aturan genap-ganjil
// otomatis menangani lubang/halaman dalam). Dipakai untuk: titik awal di jalan terdekat + pejalan tidak menembus gedung.
const NOWALK=new Set(['rail','transit','ferry','cable_car','bus_guideway','raceway','aerialway']);
const RPEN={path:12,track:12};                                 // jalan setapak/taman sedikit dihindari (meter penalti)
function geoOf(D){
  const B=D.building,R=D.transportation,E=(B&&B.extent)||(R&&R.extent)||4096;   // D = hasil decode() ({} = ubin kosong)
  const rc=[],rp=[];
  if(R)for(const f of R.features){if(f.type!==2)continue;const cl=String(f.props.class||'').replace(/_construction$/,'');
    if(NOWALK.has(cl)||f.props.brunnel==='tunnel')continue;
    const pen=(RPEN[cl]||0)+(f.props.brunnel==='bridge'?40:0)+(f.props.ramp?20:0);
    for(const ln of f.geom)for(let i=1;i<ln.length;i++){rc.push(ln[i-1][0],ln[i-1][1],ln[i][0],ln[i][1]);rp.push(pen)}}
  const fc=[],fr=[],fb=[],fi=[];
  if(B)for(const f of B.features){if(f.type!==3||f.props.hide_3d)continue;
    if((+f.props.render_min_height||+f.props.min_height||0)>2.6)continue;   // bagian gedung melayang (jembatan/kanopi): bisa dilewati di bawahnya
    for(const pg of polygons(f.geom)){const rings=[pg.outer,...pg.holes].map(r=>clipRing(r,E)).filter(Boolean);if(!rings.length)continue;
      let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;fi.push(fr.length/2,rings.length);
      for(const r of rings){fr.push(fc.length/2,r.length);for(const p of r){fc.push(p[0],p[1]);if(p[0]<x0)x0=p[0];if(p[0]>x1)x1=p[0];if(p[1]<y0)y0=p[1];if(p[1]>y1)y1=p[1]}}
      fb.push(x0,y0,x1,y1)}}
  return {E,rc:Float32Array.from(rc),rp:Uint8Array.from(rp),fc:Float32Array.from(fc),fr:Int32Array.from(fr),fb:Float32Array.from(fb),fi:Int32Array.from(fi)};
}
// titik (u,v) satuan ubin di dalam gedung? (kotak pembatas dulu, lalu ray casting genap-ganjil atas semua cincinnya)
function inBuilding(G,u,v){
  const {fc,fr,fb,fi}=G;
  for(let b=0,nb=fb.length/4;b<nb;b++){if(u<fb[b*4]||u>fb[b*4+2]||v<fb[b*4+1]||v>fb[b*4+3])continue;
    let inside=false;const r0=fi[b*2],nr=fi[b*2+1];
    for(let r=r0;r<r0+nr;r++){const s=fr[r*2],n=fr[r*2+1];
      for(let i=0,j=n-1;i<n;j=i++){const xi=fc[(s+i)*2],yi=fc[(s+i)*2+1],xj=fc[(s+j)*2],yj=fc[(s+j)*2+1];
        if((yi>v)!==(yj>v)&&u<(xj-xi)*(v-yi)/(yj-yi)+xi)inside=!inside}}
    if(inside)return true}
  return false;
}
GE.mvt.geoOf=geoOf;GE.mvt.inBuilding=inBuilding;

const HCOL=[[10,'#d9d4ca'],[25,'#cdc9c1'],[60,'#bfc6cf'],[150,'#aebfd2'],[1e9,'#9db6d6']];
function colOf(Cesium,props,hgt){
  const c=props.colour;if(typeof c==='string'&&/^#[0-9a-f]{6}$/i.test(c)){const k=Cesium.Color.fromCssColorString(c);return Cesium.Color.lerp(k,Cesium.Color.fromCssColorString('#d8d6d0'),0.45,new Cesium.Color())}
  return Cesium.Color.fromCssColorString(HCOL.find(x=>hgt<x[0])[1]);
}

GE.feeds.push({id:'osm',
  init(ctx){
    const {Cesium,scene}=ctx;
    const S=ctx.osm={tiles:new Map(),url:null,urlP:null,want:'',busy:0,err:0,geo:new Map(),geoP:new Map()};
    const app=new Cesium.PerInstanceColorAppearance({translucent:false,closed:true,flat:false});
    const tileUrl=()=>S.urlP||(S.urlP=fetch(TILEJSON).then(r=>r.json()).then(j=>{const u=(j.tiles||[])[0];if(!u)throw new Error('TileJSON tanpa tiles');S.url=u;return u}).catch(e=>{S.urlP=null;throw e}));
    // cahaya: "lampu kepala" mengikuti kamera (gedung tetap terbaca siang/malam) kecuali mode SIANG/MALAM aktif
    const sun=scene.light,head=new Cesium.DirectionalLight({direction:new Cesium.Cartesian3(1,0,0),intensity:2.1});
    ctx.on('frame',()=>{if(ctx.M.night){if(scene.light!==sun)scene.light=sun;return}
      if(scene.light!==head)scene.light=head;
      const d=ctx.camera.directionWC,u=ctx.camera.upWC;head.direction=Cesium.Cartesian3.normalize(new Cesium.Cartesian3(d.x-u.x*0.45,d.y-u.y*0.45,d.z-u.z*0.45),head.direction)});
    ctx.cleanup(()=>{try{scene.light=sun}catch(e){}});
    const active=()=>ctx.M.b3d&&!ctx.photoOn;
    // atribusi data gedung (ODbL) tampil di layar selama ada gedung OSM yang terlihat. Ditambahkan di postRender: Cesium
    // mengosongkan daftar kredit tepat SESUDAH preRender (beginFrame) dan menampilkannya sesudah postRender (endFrame)
    const CREDIT=new Cesium.Credit('Gedung 3D: © OpenStreetMap contributors · OpenFreeMap · OpenMapTiles',true);
    ctx.on('post',()=>{if(!active())return;for(const t of S.tiles.values())if(t.on&&t.prim&&t.prim.show){try{ctx.W.creditDisplay.addCreditToNextFrame(CREDIT)}catch(e){}break}});
    function key(x,y){return Z+'/'+x+'/'+y}
    function lonOf(x,n){return x/n*360-180}
    function latOf(y,n){const k=Math.PI*(1-2*y/n);return Math.atan(Math.sinh(k))/D2R}
    function tileXY(lon,lat){const n=2**Z,s=Math.sin(clampLat(lat)*D2R);return [(lon+180)/360*n,(0.5-Math.log((1+s)/(1-s))/(4*Math.PI))*n]}
    const clampLat=l=>Math.max(-85,Math.min(85,l));
    async function fetchTile(x,y){                     // ArrayBuffer ubin z14 (null = ubin kosong/laut)
      const url=(S.url||await tileUrl()).replace('{z}',Z).replace('{x}',x).replace('{y}',y);
      const r=await fetch(url);if(!r.ok){if(r.status===404||r.status===204)return null;throw new Error('HTTP '+r.status)}
      return r.arrayBuffer();
    }
    // data jalan/tapak per ubin: LRU kecil, diisi oleh build() atau diambil sendiri (MODE JALAN di luar ubin aktif)
    function geoPut(k,g){S.geo.delete(k);S.geo.set(k,g);while(S.geo.size>GEO_KEEP)S.geo.delete(S.geo.keys().next().value)}
    function geoGet(x,y){const k=key(x,y);const g=S.geo.get(k);if(g){S.geo.delete(k);S.geo.set(k,g);return Promise.resolve(g)}
      if(S.geoP.has(k))return S.geoP.get(k);
      const p=fetchTile(x,y).then(buf=>{const g=geoOf(buf?decode(buf,['building','transportation']):{});geoPut(k,g);return g})
        .finally(()=>S.geoP.delete(k));
      S.geoP.set(k,p);return p}
    async function build(x,y,t){
      const buf=await fetchTile(x,y);if(!buf||!t.alive)return null;
      const D=decode(buf,['building','transportation']);
      try{geoPut(key(x,y),geoOf(D))}catch(e){console.warn('godeye osm geo',e)}
      const L=D.building;if(!L||!L.features.length)return null;
      const E=L.extent,n=2**Z;
      let terr=null;if(ctx.M.terrain&&!ctx.cfg.ion){try{terr=await GE.terrTile(Z,x,y)}catch(e){terr=null}}
      if(!t.alive)return null;
      const inst=[];let cnt=0;
      for(const f of L.features){if(f.type!==3||f.props.hide_3d)continue;
        const H=+f.props.render_height||+f.props.height||6,H0=+f.props.render_min_height||+f.props.min_height||0;if(!(H>H0))continue;
        for(const pg of polygons(f.geom)){
          const outer=clipRing(pg.outer,E);if(!outer)continue;
          const holes=pg.holes.map(r=>clipRing(r,E)).filter(Boolean);
          let base=0;
          if(terr){let mn=1e9;const st=Math.max(1,Math.floor(outer.length/6));for(let i=0;i<outer.length;i+=st){const px=Math.min(255,Math.max(0,Math.floor(outer[i][0]/E*256))),py=Math.min(255,Math.max(0,Math.floor(outer[i][1]/E*256)));mn=Math.min(mn,terr[py*256+px])}base=mn<1e9?mn-1.5:0}
          const toC=r=>{const a=[];for(const p of r)a.push(lonOf(x+p[0]/E,n),latOf(y+p[1]/E,n));return Cesium.Cartesian3.fromDegreesArray(a)};
          try{
            const geo=new Cesium.PolygonGeometry({polygonHierarchy:new Cesium.PolygonHierarchy(toC(outer),holes.map(r=>new Cesium.PolygonHierarchy(toC(r)))),
              height:base+H0,extrudedHeight:base+H,vertexFormat:Cesium.PerInstanceColorAppearance.VERTEX_FORMAT,closeTop:true,closeBottom:false});
            // variasi kecerahan halus per gedung (stabil: dari koordinat sudut pertama) agar gedung bersebelahan terbedakan
            const jit=((Math.abs(Math.round(outer[0][0]*7+outer[0][1]*13))%23)/22-0.5)*0.14,col=colOf(Cesium,f.props,H);
            const cj=jit>=0?Cesium.Color.lerp(col,Cesium.Color.WHITE,jit,new Cesium.Color()):Cesium.Color.lerp(col,Cesium.Color.BLACK,-jit,new Cesium.Color());
            inst.push(new Cesium.GeometryInstance({geometry:geo,attributes:{color:Cesium.ColorGeometryInstanceAttribute.fromColor(cj)}}));
          }catch(e){continue}
          if(++cnt>=MAX_BLD)break}
        if(cnt>=MAX_BLD)break}
      if(!inst.length)return null;
      const prim=new Cesium.Primitive({geometryInstances:inst,appearance:app,asynchronous:true,releaseGeometryInstances:true,compressVertices:true,allowPicking:false,
        shadows:Cesium.ShadowMode.DISABLED});
      prim.show=active();
      return {prim,n:cnt};
    }
    function want(v){                                   // tanpa pusat (menatap langit di MODE JALAN) -> sekitar posisi kamera
      if(!v||!active()||v.agl>SHOW_AGL)return [];
      const [cx,cy]=tileXY(v.lon,v.lat),n=2**Z;
      const kmPerTile=40075*Math.cos(clampLat(v.lat)*D2R)/n,rad=Math.min(Math.max(v.rad,0.6),3.2+v.agl/1000*0.8);
      const R=Math.max(1,Math.min(2,Math.ceil(rad/kmPerTile)));
      const out=[];for(let dy=-R;dy<=R;dy++)for(let dx=-R;dx<=R;dx++){const x=((Math.floor(cx)+dx)%n+n)%n,y=Math.floor(cy)+dy;if(y<0||y>=n)continue;
        out.push([Math.hypot(Math.floor(cx)+dx+0.5-cx,Math.floor(cy)+dy+0.5-cy),x,y])}
      return out.sort((a,b)=>a[0]-b[0]).slice(0,MAX_TILES).map(([,x,y])=>[x,y]);
    }
    function sync(){
      const v=S.v,list=want(v),keys=new Set(list.map(([x,y])=>key(x,y)));
      for(const [k,t] of S.tiles){t.on=keys.has(k);if(t.prim)t.prim.show=t.on&&active()}
      list.forEach(([x,y])=>{const k=key(x,y);if(S.tiles.has(k))return;
        const t={k,on:true,alive:true,prim:null,used:Date.now()};S.tiles.set(k,t);S.busy++;status();
        build(x,y,t).then(r=>{S.busy--;if(!t.alive||!ctx.alive())return;if(r){t.prim=scene.primitives.add(r.prim);t.n=r.n;t.prim.show=t.on&&active()}status();ctx.rr()})
          .catch(e=>{S.busy--;S.err++;S.tiles.delete(k);status()});
      });
      // LRU: ubin yang tidak dipakai lagi dibuang (melepas memori GPU)
      const off=[...S.tiles.values()].filter(t=>!t.on).sort((a,b)=>a.used-b.used);
      while(S.tiles.size>KEEP&&off.length){const t=off.shift();drop(t)}
      for(const t of S.tiles.values())if(t.on)t.used=Date.now();
      status();ctx.rr();
    }
    function drop(t){t.alive=false;if(t.prim){try{scene.primitives.remove(t.prim)}catch(e){}t.prim=null}S.tiles.delete(t.k)}
    function status(){if(!active()||!S.v||S.v.agl>SHOW_AGL){ctx.setStat('osm',active()&&!ctx.cfg.ion?'GEDUNG OSM: perbesar ke < 3 km untuk gedung 3D':null);return}
      let n=0;for(const t of S.tiles.values())if(t.on&&t.n)n+=t.n;
      ctx.setStat('osm','GEDUNG OSM: '+T.fmt(n,0)+' gedung 3D'+(S.busy?' · memuat '+S.busy+' ubin…':'')+(S.err?' · '+S.err+' ubin gagal':''))}
    // Primitive dengan geometri rusak membuat render gagal: buang ubin terakhir & lanjutkan render
    const onErr=(sc,e)=>{console.warn('godeye render',e);for(const t of S.tiles.values()){if(t.prim&&!t.prim.ready){drop(t)}}
      setTimeout(()=>{if(ctx.alive()){ctx.W.useDefaultRenderLoop=true;ctx.rr()}},300)};
    scene.renderError.addEventListener(onErr);
    ctx.cleanup(()=>{try{scene.renderError.removeEventListener(onErr)}catch(e){}for(const t of [...S.tiles.values()])drop(t)});
    // ---- MODE JALAN (dipakai core.js): jalan terdekat untuk titik awal + cek tabrakan gedung
    // koordinat global ubin z14 (pecahan); skala Mercator sama di sumbu x & y -> jarak meter = selisih ubin x meter/ubin
    const mPerTile=lat=>40075016.686*Math.cos(clampLat(lat)*D2R)/2**Z;
    ctx.snapRoad=async(lon,lat,hdg,maxM=180)=>{
      const [gx,gy]=tileXY(lon,lat),n=2**Z,mt=mPerTile(lat),reach=maxM/mt;
      const xs=[...new Set([Math.floor(gx-reach),Math.floor(gx),Math.floor(gx+reach)])],ys=[...new Set([Math.floor(gy-reach),Math.floor(gy),Math.floor(gy+reach)])];
      const jobs=[];for(const x of xs)for(const y of ys){if(y<0||y>=n)continue;jobs.push(geoGet(((x%n)+n)%n,y).then(g=>({g,x,y}),()=>null))}
      const list=(await Promise.all(jobs)).filter(Boolean);
      let best=null;
      for(const {g,x,y} of list){const E=g.E,rc=g.rc,rp=g.rp;
        for(let i=0,ns=rp.length;i<ns;i++){
          const ax=x+rc[i*4]/E-gx,ay=y+rc[i*4+1]/E-gy,dx=(rc[i*4+2]-rc[i*4])/E,dy=(rc[i*4+3]-rc[i*4+1])/E,L2=dx*dx+dy*dy;   // relatif titik, satuan ubin
          let t=L2>0?-(ax*dx+ay*dy)/L2:0;t=t<0?0:t>1?1:t;
          const px=ax+t*dx,py=ay+t*dy,d=Math.hypot(px,py)*mt,sc=d+rp[i];
          if(d<=maxM&&(!best||sc<best.sc))best={sc,d,px:gx+px,py:gy+py,dx,dy}}}
      if(!best)return null;
      let hd=Math.atan2(best.dx,-best.dy)/D2R;                         // arah ruas (timur = +x, utara = -y)
      if(hdg!=null&&isFinite(hdg)){const df=((hd-hdg)%360+540)%360-180;if(Math.abs(df)>90)hd+=180}
      return {lon:((lonOf(best.px,n)+540)%360)-180,lat:latOf(best.py,n),heading:(hd%360+360)%360,dist:best.d};
    };
    ctx.blocked=(lon,lat)=>{                                           // derajat -> di dalam gedung OSM yang tampil?
      if(!active())return false;
      const [gx,gy]=tileXY(lon,lat),n=2**Z,x=Math.floor(gx),y=Math.floor(gy);
      const g=S.geo.get(key(((x%n)+n)%n,y));if(!g||!g.fb.length)return false;
      return inBuilding(g,(gx-x)*g.E,(gy-y)*g.E);
    };
    ctx.cleanup(()=>{ctx.snapRoad=null;ctx.blocked=null;S.geo.clear()});
    ctx.on('view',v=>{S.v=v;sync()});
    ctx.on('photo',()=>sync());ctx.on('b3d',()=>sync());
    ctx.on('config',()=>sync());
  },
});
})();
