// =====================================================================================================================
// GOD EYES (menu GEOPOLITICAL RISK) · inti: globe 3D CesiumJS (lokal, Apache-2.0) + HUD
//   - jauh  : peta dunia gelap TANPA warna risiko (Esri Dark Gray) + label negara/kota
//   - dekat : citra satelit nyata (Esri World Imagery) memudar masuk otomatis saat diperbesar (mode peta AUTO)
//   - lebih dekat: gedung 3D. Dengan token GRATIS Cesium ion (CESIUM_ION_TOKEN) = Google Photorealistic 3D Tiles
//     (seperti Street View, tanpa UI Street View); tanpa token = gedung OpenStreetMap diekstrusi (godeye/osm.js)
//   - relief: Terrain Tiles AWS (terrarium, gratis tanpa key) atau Cesium World Terrain (bila ada token)
//   - data realtime (godeye/feeds.js): pesawat, kapal, CCTV live di peta, gempa, bencana, radar hujan
//   - MODE JALAN: kamera setinggi mata di jalan; seret = lihat sekeliling, W/A/S/D = berjalan, Esc = keluar
//   T.GE.mount(box,{mem, at:{lon,lat,h,pitch}, onRisk(view), fsEl}) -> {destroy, flyTo(lon,lat,heightM), view(), select, street}
// =====================================================================================================================
(function(){
const h=T.h;
const GE=T.GE=T.GE||{};
GE.feeds=GE.feeds||[];                       // modul data mendaftar di sini (feeds.js, osm.js)
const ESRI='https://services.arcgisonline.com/ArcGIS/rest/services/';
const MAPS={
  img:{url:ESRI+'World_Imagery/MapServer/tile/{z}/{y}/{x}',max:19,credit:'Citra satelit © Esri, Maxar, Earthstar Geographics, GIS User Community'},
  dark:{url:ESRI+'Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',max:16,credit:'Peta dasar © Esri, HERE, Garmin, © OpenStreetMap contributors'},
  darkRef:{url:ESRI+'Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}',max:16},
  places:{url:ESRI+'Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}',max:19},
  roads:{url:ESRI+'Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}',max:19},
};
const TERRARIUM='https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png';
const PHOTOREAL_ION=2275207;                 // aset ion: Google Photorealistic 3D Tiles
const FADE_HI=7.0e6,FADE_LO=1.8e6;           // ketinggian kamera (m): peta gelap -> citra satelit (mode AUTO)
const PHOTO_H=45e3;                          // di bawah ini gedung fotorealistik (globe disembunyikan)
const EYE=2.4;                               // tinggi mata MODE JALAN (m di atas tanah; mobil Street View ±2,5 m)
const D2R=Math.PI/180;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
// ikon/label/titik di dekat kamera (<= 1.500 km) selalu tampil di atas relief & gedung; yang lebih jauh tetap diuji kedalaman
// sehingga objek di BALIK BUMI tersembunyi (Number.POSITIVE_INFINITY membuat pesawat di sisi lain bumi ikut tergambar & bisa diklik)
GE.NODEPTH=1.5e6;
GE.NODEPTH_WALK=300;            // MODE JALAN: hanya objek < 300 m yang menembus; pesawat/kapal jauh tertutup gedung & relief
GE.fmtAlt=m=>m==null?'—':m>=100000?T.fmt(m/1000,0)+' km':m>=10000?T.fmt(m/1000,1)+' km':T.fmt(m,0)+' m';

// ---------------------------------------------------------------- ikon (kanvas) dipakai bersama semua layer
const ICONS=new Map();
GE.icon=(kind,color,size)=>{
  const key=kind+'|'+color+'|'+(size||0);let c=ICONS.get(key);if(c)return c;
  const S=size||32;c=document.createElement('canvas');c.width=c.height=S;const g=c.getContext('2d');
  g.translate(S/2,S/2);g.fillStyle=color;g.strokeStyle='rgba(0,0,0,.75)';g.lineWidth=S/16;g.lineJoin='round';
  const sc=S/32;g.scale(sc,sc);
  if(kind==='plane'){g.beginPath();[[0,-14],[2.2,-7],[2.2,-2],[13,4.4],[13,6.8],[2.2,3.2],[2,9.2],[5.2,11.6],[5.2,13.2],[0,11.8],[-5.2,13.2],[-5.2,11.6],[-2,9.2],[-2.2,3.2],[-13,6.8],[-13,4.4],[-2.2,-2],[-2.2,-7]].forEach((p,i)=>i?g.lineTo(p[0],p[1]):g.moveTo(p[0],p[1]));g.closePath();g.stroke();g.fill()}
  else if(kind==='heli'){g.beginPath();g.arc(0,0,6,0,7);g.stroke();g.fill();g.fillRect(-1.2,4,2.4,10);g.strokeRect(-13,-1,26,2);g.fillRect(-13,-1,26,2)}
  else if(kind==='ship'){g.beginPath();g.moveTo(0,-13);g.lineTo(6,-4);g.lineTo(6,11);g.lineTo(-6,11);g.lineTo(-6,-4);g.closePath();g.stroke();g.fill()}
  else if(kind==='cam'){g.beginPath();g.rect(-10,-7,15,14);g.moveTo(5,-3);g.lineTo(12,-7);g.lineTo(12,7);g.lineTo(5,3);g.closePath();g.stroke();g.fill();g.fillStyle='rgba(0,0,0,.55)';g.beginPath();g.arc(-3,0,3.2,0,7);g.fill()}
  else if(kind==='ring'){g.lineWidth=3.2;g.strokeStyle=color;g.beginPath();g.arc(0,0,11,0,7);g.stroke();g.beginPath();g.arc(0,0,4,0,7);g.fill()}
  else if(kind==='tri'){g.beginPath();g.moveTo(0,-13);g.lineTo(12,9);g.lineTo(-12,9);g.closePath();g.stroke();g.fill()}
  else if(kind==='star'){g.beginPath();for(let i=0;i<10;i++){const r=i%2?5:12,a=i*Math.PI/5-Math.PI/2;g.lineTo(Math.cos(a)*r,Math.sin(a)*r)}g.closePath();g.stroke();g.fill()}
  else if(kind==='diamond'){g.beginPath();g.moveTo(0,-11);g.lineTo(9,0);g.lineTo(0,11);g.lineTo(-9,0);g.closePath();g.stroke();g.fill()}
  else{g.beginPath();g.arc(0,0,8,0,7);g.stroke();g.fill()}
  const url=c.toDataURL('image/png');               // data-URL = id gambar stabil -> satu entri atlas tekstur untuk ribuan ikon
  ICONS.set(key,url);return url;
};

// ---------------------------------------------------------------- relief tanpa key: Terrain Tiles AWS (format terrarium)
// tinggi = R*256 + G + B/256 - 32768 (meter di atas muka laut); laut dipotong ke 0 (kapal & citra laut di permukaan)
const TERR=new Map();
function terrTile(z,x,y){
  const k=z+'/'+x+'/'+y;let p=TERR.get(k);if(p)return p;
  p=new Promise((ok,no)=>{const im=new Image();im.crossOrigin='anonymous';
    im.onload=()=>{try{const c=document.createElement('canvas');c.width=c.height=256;const g=c.getContext('2d',{willReadFrequently:true});g.drawImage(im,0,0);
      const d=g.getImageData(0,0,256,256).data,hgt=new Float32Array(65536);
      for(let i=0,j=0;j<65536;i+=4,j++)hgt[j]=Math.max(0,d[i]*256+d[i+1]+d[i+2]/256-32768);ok(hgt)}catch(e){no(e)}};
    im.onerror=()=>no(new Error('terrain '+k));im.src=TERRARIUM.replace('{z}',z).replace('{x}',x).replace('{y}',y)});
  TERR.set(k,p);p.catch(()=>TERR.delete(k));
  if(TERR.size>400)TERR.delete(TERR.keys().next().value);
  return p;
}
GE.terrTile=terrTile;
// tinggi tanah (m) dari ubin terrarium z (WebMercator) — dipakai alas gedung OSM agar sama dengan permukaan relief
GE.groundAt=async(lon,lat,z)=>{
  const n=2**z,xf=(lon+180)/360*n,s=Math.sin(lat*D2R),yf=(0.5-Math.log((1+s)/(1-s))/(4*Math.PI))*n;
  const x=Math.floor(xf),y=Math.floor(yf);const t=await terrTile(z,x,y);
  const px=clamp(Math.floor((xf-x)*256),0,255),py=clamp(Math.floor((yf-y)*256),0,255);return t[py*256+px];
};
function terrariumProvider(Cesium){
  const N=65;
  return new Cesium.CustomHeightmapTerrainProvider({width:N,height:N,tilingScheme:new Cesium.WebMercatorTilingScheme(),
    credit:new Cesium.Credit('Relief: Terrain Tiles (Mapzen/Tilezen, AWS Open Data)',true),
    callback:(x,y,level)=>{
      if(level>14)return undefined;                       // lebih detail: globe memakai ubin induk (data terrarium s/d z15)
      return terrTile(level,x,y).then(t=>{const out=new Float32Array(N*N),f=255/(N-1);
        for(let r=0;r<N;r++){const fy=r*f,y0=Math.floor(fy),y1=Math.min(255,y0+1),wy=fy-y0;
          for(let c=0;c<N;c++){const fx=c*f,x0=Math.floor(fx),x1=Math.min(255,x0+1),wx=fx-x0;
            out[r*N+c]=(t[y0*256+x0]*(1-wx)+t[y0*256+x1]*wx)*(1-wy)+(t[y1*256+x0]*(1-wx)+t[y1*256+x1]*wx)*wy}}
        return out}).catch(()=>new Float32Array(N*N));        // ubin gagal -> datar (dicoba lagi saat ubin dimuat ulang)
    }});
}

// ---------------------------------------------------------------- daftar tempat untuk pencarian tanpa geocoder
const CITIES='Jakarta,-6.2,106.82|Surabaya,-7.25,112.75|Bandung,-6.91,107.61|Medan,3.59,98.67|Makassar,-5.15,119.43|Denpasar,-8.65,115.22|Yogyakarta,-7.8,110.37|Singapura,1.29,103.85|Kuala Lumpur,3.14,101.69|Bangkok,13.75,100.5|Manila,14.6,120.98|Hanoi,21.03,105.85|Ho Chi Minh,10.82,106.63|Hong Kong,22.3,114.17|Taipei,25.03,121.56|Shanghai,31.23,121.47|Beijing,39.9,116.4|Shenzhen,22.54,114.06|Tokyo,35.68,139.76|Osaka,34.69,135.5|Seoul,37.57,126.98|Pyongyang,39.02,125.75|Sydney,-33.87,151.21|Melbourne,-37.81,144.96|Auckland,-36.85,174.76|Mumbai,19.08,72.88|New Delhi,28.61,77.21|Karachi,24.86,67.0|Dubai,25.2,55.27|Abu Dhabi,24.45,54.38|Doha,25.29,51.53|Riyadh,24.71,46.68|Tehran,35.69,51.39|Baghdad,33.31,44.36|Tel Aviv,32.08,34.78|Yerusalem,31.77,35.21|Gaza,31.5,34.47|Beirut,33.89,35.5|Damaskus,33.51,36.28|Ankara,39.93,32.86|Istanbul,41.01,28.98|Kairo,30.04,31.24|Terusan Suez,30.6,32.33|Selat Hormuz,26.57,56.25|Bab el-Mandeb,12.58,43.33|Selat Malaka,2.5,101.3|Selat Taiwan,24.0,119.5|Moskow,55.75,37.62|Kyiv,50.45,30.52|Odesa,46.48,30.72|Warsawa,52.23,21.01|Berlin,52.52,13.4|Frankfurt,50.11,8.68|Paris,48.86,2.35|London,51.507,-0.128|Brussel,50.85,4.35|Amsterdam,52.37,4.9|Zurich,47.37,8.54|Roma,41.9,12.5|Madrid,40.42,-3.7|Lagos,6.52,3.38|Nairobi,-1.29,36.82|Johannesburg,-26.2,28.05|New York,40.71,-74.0|Washington DC,38.9,-77.04|Pentagon,38.871,-77.056|Chicago,41.88,-87.63|Los Angeles,34.05,-118.24|San Francisco,37.77,-122.42|Toronto,43.65,-79.38|Vancouver,49.28,-123.12|Mexico City,19.43,-99.13|Sao Paulo,-23.55,-46.63|Buenos Aires,-34.6,-58.38|Panama Canal,9.08,-79.68'
  .split('|').map(s=>{const [n,a,b]=s.split(',');return {name:n,lat:+a,lon:+b}});
async function places(){
  const out=CITIES.slice();
  try{const z=T.hot&&T.hot.get&&T.hot.get();(z&&z.rank||[]).forEach(r=>{if(r.lat!=null)out.push({name:r.name,lat:r.lat,lon:r.lon,zone:1})})}catch(e){}
  try{const w=await (T.loadWorld?T.loadWorld():null);(w&&w.features||[]).forEach(f=>{const g=f.geometry;if(!g||!f.properties)return;
    let mnx=180,mny=90,mxx=-180,mxy=-90;const walk=c=>{if(typeof c[0]==='number'){mnx=Math.min(mnx,c[0]);mxx=Math.max(mxx,c[0]);mny=Math.min(mny,c[1]);mxy=Math.max(mxy,c[1])}else c.forEach(walk)};
    walk(g.coordinates);if(mxx-mnx<180)out.push({name:f.properties.n,lat:(mny+mxy)/2,lon:(mnx+mxx)/2,country:1,span:Math.max(mxx-mnx,mxy-mny)})})}catch(e){}
  return out;
}

// ====================================================================================================================
GE.mount=function(box,opts={}){
  const Cesium=window.Cesium;
  const gen=T.gen;let dead=false;
  const alive=()=>!dead&&gen===T.gen&&box.isConnected;
  const M=T.mem(opts.mem||'geo.eye',{map:'auto',terrain:true,b3d:true,night:false,roads:false,hud:true,lay:{}});
  const intervals=[],cleanups=[];
  const every=(ms,fn)=>{const id=setInterval(()=>{if(!alive())return;if(document.hidden)return;try{fn()}catch(e){console.error(e)}},ms);intervals.push(id);return id};

  // ---- kerangka DOM
  const stage=h('div',{class:'ge-stage'});
  const credit=h('div',{class:'ge-credit'});
  const tip=h('div',{class:'ge-tip'});
  const tiles=h('div',{class:'ge-tiles'});                // CCTV live di peta (DOM ditempel ke titik kamera)
  // panel HUD: diingat terpisah untuk layar sempit (< 700 px, mis. ponsel: bawaan tertutup agar globe tidak tertutup panel)
  const hudK=()=>box.clientWidth>0&&box.clientWidth<700?'hudN':'hud';if(M.hudN==null)M.hudN=false;
  const hud=h('div',{class:'ge-hud'+(M[hudK()]?'':' min')});
  box.replaceChildren(stage,tiles,tip,hud,credit);
  box.classList.add('ge-box');

  let W;
  try{
    W=new Cesium.CesiumWidget(stage,{baseLayer:false,terrainProvider:new Cesium.EllipsoidTerrainProvider(),shouldAnimate:true,scene3DOnly:true,
      orderIndependentTranslucency:false,msaaSamples:1,creditContainer:credit,requestRenderMode:true,maximumRenderTimeChange:Infinity,
      showRenderLoopErrors:false,blurActiveElementOnCanvasFocus:false,contextOptions:{webgl:{powerPreference:'high-performance',alpha:false,antialias:false}}});
  }catch(e){
    box.replaceChildren(h('div',{class:'ge-fail'},h('b',null,'GOD EYES TIDAK BISA DIMULAI'),h('span',null,'Browser/perangkat ini tidak menyediakan WebGL ('+(e&&e.message||e)+'). Gunakan GLOBAL RISK atau aktifkan akselerasi grafis.')));
    return {destroy(){},flyTo(){},view(){return null},failed:true};
  }
  const scene=W.scene,camera=scene.camera,globe=scene.globe,ctrl=scene.screenSpaceCameraController;
  const rr=()=>{if(!dead)scene.requestRender()};
  // warna dasar globe (tampak sebelum citra dimuat): gelap dari jauh, abu aspal di level jalan (bukan lubang hitam)
  const BASE_FAR=Cesium.Color.fromCssColorString('#05080d'),BASE_NEAR=Cesium.Color.fromCssColorString('#3b3f44');
  globe.baseColor=BASE_FAR;
  globe.showGroundAtmosphere=false;globe.depthTestAgainstTerrain=false;globe.maximumScreenSpaceError=1.6;   // tanpa kabut biru: peta gelap tetap gelap
  globe.tileCacheSize=300;globe.preloadSiblings=false;
  scene.backgroundColor=Cesium.Color.fromCssColorString('#020306');
  scene.fog.enabled=true;scene.fog.density=1.6e-4;
  if(scene.sun)scene.sun.show=true;if(scene.moon)scene.moon.show=false;
  scene.highDynamicRange=false;
  ctrl.minimumZoomDistance=1.5;ctrl.maximumZoomDistance=4.2e7;
  ctrl.enableCollisionDetection=true;
  W.clock.currentTime=Cesium.JulianDate.now();W.clock.shouldAnimate=true;
  W.clock.clockStep=Cesium.ClockStep.SYSTEM_CLOCK;

  // ---- lapisan peta (urutan: gelap -> citra -> jalan -> label)
  const L=W.imageryLayers;
  // atribusi sumber peta tampil di layar (syarat pemakaian Esri & OpenStreetMap); hanya untuk lapisan yang sedang terlihat
  const mk=(src,o)=>{const p=new Cesium.UrlTemplateImageryProvider({url:src.url,maximumLevel:src.max,credit:src.credit?new Cesium.Credit(src.credit,true):undefined,enablePickFeatures:false});
    return L.addImageryProvider(p);};
  const lyDark=mk(MAPS.dark),lyImg=mk(MAPS.img),lyRoads=mk(MAPS.roads),lyDarkRef=mk(MAPS.darkRef),lyPlaces=mk(MAPS.places);
  lyImg.brightness=1.06;lyImg.contrast=1.08;lyDark.brightness=0.95;
  let radar=null;                                       // diisi feeds.js (RainViewer)
  function mapBlend(){
    const hgt=camera.positionCartographic.height;
    let a=M.map==='img'?1:M.map==='dark'?0:clamp((FADE_HI-hgt)/(FADE_HI-FADE_LO),0,1);
    if(photoOn)a=1;
    lyImg.alpha=a;lyImg.show=a>0.01;
    lyDark.show=a<0.99;
    lyDarkRef.alpha=1-a;lyDarkRef.show=a<0.95;
    lyPlaces.alpha=a;lyPlaces.show=a>0.05;
    lyRoads.show=!!M.roads&&a>0.3&&hgt<2.5e5;lyRoads.alpha=0.85;
    globe.enableLighting=!!M.night;globe.dynamicAtmosphereLighting=!!M.night;globe.showGroundAtmosphere=!!M.night;
    globe.baseColor=a>0.5&&hgt<6000?BASE_NEAR:BASE_FAR;
  }

  // ---- relief
  let ionOK=false,photo=null,photoOn=false,photoTried=false;
  const cfg={ion:null,photoreal:false,terrain:'terrarium'};
  function setTerrain(){
    try{
      if(!M.terrain){W.terrainProvider=new Cesium.EllipsoidTerrainProvider();return}
      if(ionOK){Cesium.CesiumTerrainProvider.fromIonAssetId(1,{requestVertexNormals:true}).then(tp=>{if(alive()&&M.terrain&&ionOK)W.terrainProvider=tp}).catch(()=>{if(alive()&&M.terrain)W.terrainProvider=terrariumProvider(Cesium)});return}
      W.terrainProvider=terrariumProvider(Cesium);
    }catch(e){console.warn('terrain',e)}
  }
  // ---- gedung 3D fotorealistik (Google via Cesium ion) — hanya bila token gratis tersedia
  async function ensurePhoto(){
    if(photo||photoTried||!ionOK)return photo;photoTried=true;
    try{
      photo=await Cesium.Cesium3DTileset.fromIonAssetId(PHOTOREAL_ION,{maximumScreenSpaceError:16,skipLevelOfDetail:true,dynamicScreenSpaceError:true,
        foveatedScreenSpaceError:true,cacheBytes:512*1024*1024,maximumCacheOverflowBytes:256*1024*1024,showCreditsOnScreen:true,enableCollision:true});
      if(!alive()){try{photo.destroy()}catch(e){}photo=null;return null}
      photo.show=false;scene.primitives.add(photo);
      photo.tileFailed.addEventListener(()=>{});
    }catch(e){console.warn('photoreal',e);photo=null;setStat('3d','GEDUNG FOTOREALISTIK GAGAL DIMUAT · token ion?')}
    return photo;
  }
  function photoUpdate(agl){
    const want=ionOK&&M.b3d&&agl<PHOTO_H;
    if(want&&!photo){ensurePhoto().then(()=>{if(alive())photoUpdate(viewAGL())});return}
    if(!photo)return;
    if(want!==photoOn){photoOn=want;photo.show=want;globe.show=!want;mapBlend();emit('photo',want);rr()}
  }

  // ---- HUD
  const SVG=p=>`<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;
  const IC={home:SVG('<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/>'),north:SVG('<path d="M12 3l5 17-5-4-5 4z"/>'),street:SVG('<circle cx="12" cy="5" r="2.2"/><path d="M12 8v6M8 22l4-8 4 8M7 11l5-2 5 2"/>'),
    plus:SVG('<path d="M12 5v14M5 12h14"/>'),minus:SVG('<path d="M5 12h14"/>'),tilt:SVG('<path d="M3 18h18M6 18l6-12 6 12"/>'),full:SVG('<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>'),
    hud:SVG('<rect x="3" y="4" width="18" height="16"/><path d="M9 4v16"/>'),risk:SVG('<circle cx="12" cy="12" r="8"/><path d="M12 4v16M4 12h16"/>')};
  const statBox=h('div',{class:'ge-stat'});
  const stats={};
  function setStat(k,txt){if(txt==null){delete stats[k]}else stats[k]=txt;statBox.replaceChildren(...Object.values(stats).map(t=>h('div',null,t)))}
  const clock=h('b',{class:'ge-clock'});
  const coord=h('div',{class:'ge-coord'});
  const srch=h('input',{class:'ge-q',type:'search',placeholder:'cari kota / negara / zona · atau lat, lon',autocomplete:'off',spellcheck:'false','aria-label':'Cari tempat'});
  const sres=h('div',{class:'ge-qr'});
  const layerList=h('div',{class:'ge-ll'});
  const insp=h('div',{class:'ge-insp',hidden:true});
  const mapSeg=h('div',{class:'ge-seg',role:'radiogroup','aria-label':'Gaya peta'},...[['auto','AUTO'],['img','CITRA'],['dark','PETA']].map(([v,t])=>h('button',{type:'button','data-v':v,title:v==='auto'?'Peta gelap saat jauh, citra satelit saat diperbesar':v==='img'?'Selalu citra satelit':'Selalu peta gelap',onclick:()=>{M.map=v;segPaint();mapBlend();rr()}},t)));
  const segPaint=()=>mapSeg.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.v===M.map));segPaint();
  const opt=(key,label,title,fn)=>{const b=h('button',{type:'button',class:'ge-opt','data-k':key,title,onclick:()=>{M[key]=!M[key];paint();fn&&fn(M[key]);rr()}},label);const paint=()=>b.classList.toggle('on',!!M[key]);paint();return b};
  const optBox=h('div',{class:'ge-opts'},
    opt('terrain','RELIEF 3D','Relief permukaan bumi (gunung, lembah) — Terrain Tiles AWS gratis / Cesium World Terrain',()=>setTerrain()),
    opt('b3d','GEDUNG 3D','Gedung 3D saat diperbesar ('+(T.role==='admin'?'fotorealistik dengan token Cesium ion gratis; tanpa token: gedung OpenStreetMap':'fotorealistik bila tersedia; selain itu gedung OpenStreetMap')+')',()=>{photoUpdate(viewAGL());emit('b3d',M.b3d)}),
    opt('roads','JALAN','Garis & nama jalan di atas citra',()=>mapBlend()),
    opt('night','SIANG/MALAM','Sisi malam bumi digelapkan menurut posisi matahari sekarang',()=>mapBlend()));
  const btn=(ic,title,fn,cls)=>h('button',{type:'button',class:'ge-b'+(cls?' '+cls:''),title,'aria-label':title,html:ic,onclick:e=>{e.stopPropagation();fn()}});
  const streetB=btn(IC.street,'MODE JALAN — kamera setinggi mata di jalan (seret = lihat sekeliling, W/A/S/D = jalan, Esc = keluar)',()=>street.on?street.exit():street.enter(),'ge-street');
  // layar penuh sungguhan (Fullscreen API) untuk wadah GOD EYES (opts.fsEl: wadah yang ikut layar penuh, mis. bar mode)
  const fsEl=opts.fsEl||box;
  const fsB=btn(IC.full,'Layar penuh (Esc = keluar)',()=>{try{if(document.fullscreenElement)document.exitFullscreen();else if(fsEl.requestFullscreen)fsEl.requestFullscreen().catch(()=>{})}catch(e){}});
  const onFS=()=>{fsB.classList.toggle('on',document.fullscreenElement===fsEl);setTimeout(()=>{if(alive()){W.resize();rr()}},60)};
  document.addEventListener('fullscreenchange',onFS);
  cleanups.push(()=>{document.removeEventListener('fullscreenchange',onFS);try{if(document.fullscreenElement===fsEl)document.exitFullscreen()}catch(e){}});
  const tools=h('div',{class:'ge-tools'},
    btn(IC.plus,'Perbesar',()=>zoom(0.5)),btn(IC.minus,'Perkecil',()=>zoom(2)),btn(IC.tilt,'Miringkan / tegakkan kamera',()=>tilt()),
    btn(IC.north,'Hadap utara',()=>north()),btn(IC.home,'Seluruh bumi',()=>home()),streetB,
    opts.onRisk?btn(IC.risk,'Lihat area ini di GLOBAL RISK (globe risiko gabungan)',()=>opts.onRisk(view())):null,
    fsB,btn(IC.hud,'Sembunyikan / tampilkan panel',()=>{const k=hudK();M[k]=!M[k];hud.classList.toggle('min',!M[k])}));
  const walkHint=h('div',{class:'ge-wh',hidden:true},h('b',null,'MODE JALAN'),h('span',null,'seret = lihat sekeliling'),h('span',null,'W A S D / panah = jalan'),h('span',null,'Shift = lari · Q/E = turun/naik'),h('span',null,'klik 2× = pindah ke titik'),h('span',null,'Esc = keluar'));
  const head=h('div',{class:'ge-head'},h('span',{class:'ge-logo'},h('i'),'GOD EYES'),h('span',{class:'ge-sub'},'GLOBE 3D · CITRA NYATA · DATA REALTIME'),clock);
  const left=h('div',{class:'ge-left ge-pane'},
    h('div',{class:'ge-ph'},'LAYER'),layerList,
    h('div',{class:'ge-ph'},'PETA'),mapSeg,optBox,
    h('div',{class:'ge-ph'},'STATUS'),statBox);
  hud.append(head,h('div',{class:'ge-search'},srch,sres),left,insp,h('div',{class:'ge-bl'},coord),tools,h('div',{class:'ge-cross'}),walkHint);

  // ---- kamera
  const view=()=>{                                       // pusat layar di permukaan bumi + jari-jari area terlihat (km)
    const cv=scene.canvas,w=cv.clientWidth,hh=cv.clientHeight;if(!w||!hh)return null;
    const pick=(x,y)=>{const ray=camera.getPickRay(new Cesium.Cartesian2(x,y));return ray?globe.pick(ray,scene)||camera.pickEllipsoid(new Cesium.Cartesian2(x,y)):null};
    const c=pick(w/2,hh/2)||camera.pickEllipsoid(new Cesium.Cartesian2(w/2,hh/2));
    const cc=camera.positionCartographic;
    if(!c){return {lon:cc.longitude/D2R,lat:cc.latitude/D2R,rad:6000,h:cc.height,agl:viewAGL(),center:false}}
    const g=Cesium.Cartographic.fromCartesian(c);
    let rad=0;[[0,0],[w,0],[0,hh],[w,hh],[w/2,0],[w/2,hh]].forEach(([x,y])=>{const p=pick(x,y);rad=Math.max(rad,p?Cesium.Cartesian3.distance(p,c)/1000:Math.min(6000,cc.height/1000*1.8))});
    return {lon:g.longitude/D2R,lat:g.latitude/D2R,rad:Math.min(rad,6000),h:cc.height,agl:viewAGL(),center:true,heading:camera.heading/D2R,pitch:camera.pitch/D2R};
  };
  function viewAGL(){const cc=camera.positionCartographic;const g=globe.getHeight(cc);return cc.height-(g!=null&&isFinite(g)?g:0)}
  // tinggi permukaan untuk menempatkan kamera: ubin globe yang masih kasar (baru dibuka / dilihat dari jauh) melengkung di
  // BAWAH elipsoid (tali busur, bisa -2.000 m) -> nilai < -450 m (lebih rendah dari Laut Mati) dianggap belum tersedia = 0
  function surfH(lon,lat){const g=globe.getHeight(Cesium.Cartographic.fromDegrees(lon,lat));return g!=null&&isFinite(g)&&g>-450?g:0}
  // flyTo(lon,lat,ketinggian,{pitch,heading,duration}): titik (lon,lat) berada di TENGAH layar; ketinggian = jarak tegak kamera
  // di atas titik itu (kamera miring ditempatkan di selatan titik, bukan tepat di atasnya)
  function flyTo(lon,lat,height,o={}){
    if(street.on)street.exit(true);
    emit('fly',lon,lat);
    const pitch=(o.pitch==null?-90:o.pitch)*D2R,heading=(o.heading||0)*D2R,dur=o.duration==null?2.2:o.duration;
    if(pitch<-89.5*D2R){camera.flyTo({destination:Cesium.Cartesian3.fromDegrees(lon,lat,height),orientation:{heading,pitch,roll:0},duration:dur});return}
    const target=Cesium.Cartesian3.fromDegrees(lon,lat,surfH(lon,lat));
    camera.flyToBoundingSphere(new Cesium.BoundingSphere(target,0),{offset:new Cesium.HeadingPitchRange(heading,pitch,height/Math.max(0.17,Math.sin(-pitch))),duration:dur});
  }
  function zoom(f){if(street.on){street.move(f<1?40:-40,0);return}
    const c=camera.positionCartographic;const d=Math.max(30,viewAGL());camera.zoomIn(f<1?d*0.5:0);if(f>1)camera.zoomOut(d);rr()}
  function tilt(){const p=camera.pitch/D2R;const v=view();if(!v||!v.center){north();return}
    const target=Cesium.Cartesian3.fromDegrees(v.lon,v.lat,0),range=Cesium.Cartesian3.distance(camera.positionWC,target);
    camera.lookAt(target,new Cesium.HeadingPitchRange(camera.heading,p<-70?-35*D2R:-89.9*D2R,range));camera.lookAtTransform(Cesium.Matrix4.IDENTITY);rr()}
  function north(){const v=view();if(!v||!v.center){camera.setView({orientation:{heading:0,pitch:camera.pitch,roll:0}});rr();return}
    const target=Cesium.Cartesian3.fromDegrees(v.lon,v.lat,0),range=Cesium.Cartesian3.distance(camera.positionWC,target);
    camera.flyToBoundingSphere(new Cesium.BoundingSphere(target,1),{offset:new Cesium.HeadingPitchRange(0,camera.pitch,range),duration:0.8})}
  function home(){flyTo(110,5,2.2e7,{duration:2})}

  // ---- MODE JALAN (first-person): kamera setinggi mata, seret = lihat sekeliling, W/A/S/D/panah = berjalan
  // MODE JALAN: objek data jauh tertutup gedung/relief (realistis); ikon & label yang dibuat sesudahnya ikut nilai GE.NODEPTH
  function depthMode(walk){GE.NODEPTH=walk?GE.NODEPTH_WALK:1.5e6;const P=scene.primitives;
    for(let i=0;i<P.length;i++){const c=P.get(i);if(!(c instanceof Cesium.BillboardCollection||c instanceof Cesium.LabelCollection))continue;
      for(let j=0;j<c.length;j++)c.get(j).disableDepthTestDistance=GE.NODEPTH}rr()}
  // titik awal = jalan terdekat (data jalan OSM, osm.js) menghadap searah jalan; tanpa data jalan -> pusat layar
  const street={on:false,busy:false,keys:new Set(),last:0,gh:null,ghAt:0,
    enter(){
      if(this.busy)return;
      const v=view();if(!v||!v.center){T.toast&&T.toast('Arahkan pusat layar ke daratan dulu');return}
      const land=p=>{this.busy=false;if(!alive()||this.on)return;
        this.on=true;box.classList.add('ge-walk');streetB.classList.add('on');ctrl.enableInputs=false;walkHint.hidden=false;depthMode(true);
        const lon=p?p.lon:v.lon,lat=p?p.lat:v.lat,g=surfH(lon,lat);
        camera.flyTo({destination:Cesium.Cartesian3.fromDegrees(lon,lat,g+EYE+(photoOn?1.5:0)),orientation:{heading:p?p.heading*D2R:camera.heading,pitch:-4*D2R,roll:0},duration:2.2,
          complete:()=>{this.gh=null;this.ghAt=0}});
        setStat('walk','MODE JALAN'+(p?' · di jalan terdekat ('+T.fmt(p.dist,0)+' m dari pusat layar)':'')+' · seret = lihat · W/A/S/D = jalan · Shift = lari · Q/E = naik/turun · Esc = keluar');emit('street',true);rr()};
      const go=()=>{
        const snap=ctx.snapRoad?ctx.snapRoad(v.lon,v.lat,camera.heading/D2R):null;
        Promise.race([Promise.resolve(snap),new Promise(r=>setTimeout(()=>r(null),2500))]).catch(()=>null).then(land)};
      this.busy=true;
      if(viewAGL()>4000){camera.flyTo({destination:Cesium.Cartesian3.fromDegrees(v.lon,v.lat,1500),orientation:{heading:camera.heading,pitch:-60*D2R,roll:0},duration:2,complete:go,cancel:()=>{this.busy=false}})}
      else go();
    },
    exit(quiet){if(!this.on)return;this.on=false;box.classList.remove('ge-walk');streetB.classList.remove('on');ctrl.enableInputs=true;walkHint.hidden=true;this.keys.clear();setStat('walk',null);depthMode(false);emit('street',false);
      if(!quiet){const c=camera.positionCartographic;camera.flyTo({destination:Cesium.Cartesian3.fromRadians(c.longitude,c.latitude,c.height+450),orientation:{heading:camera.heading,pitch:-35*D2R,roll:0},duration:1.6})}
      rr()},
    ground(){                                         // tinggi permukaan di bawah kamera (gedung fotorealistik / relief)
      const now=performance.now();if(this.gh!=null&&now-this.ghAt<180)return this.gh;
      const c=camera.positionCartographic;let g=null;
      try{if(photoOn&&scene.sampleHeightSupported)g=scene.sampleHeight(new Cesium.Cartographic(c.longitude,c.latitude),[])}catch(e){}
      if(g==null)g=globe.getHeight(c);
      if(g!=null&&isFinite(g)){this.gh=g;this.ghAt=now}
      return this.gh;
    },
    // langkah besar (roda/tombol +/-) dipecah per <= 2 m agar tidak "melompati" dinding gedung
    move(fwd,side,up){const n=Math.max(1,Math.ceil(Math.hypot(fwd,side)/2));for(let i=0;i<n;i++)this.step(fwd/n,side/n,(up||0)/n);rr()},
    step(fwd,side,up){const c=camera.positionCartographic,hd=camera.heading;
      const dn=fwd*Math.cos(hd)-side*Math.sin(hd),de=fwd*Math.sin(hd)+side*Math.cos(hd);
      const R=6378137,k=1/(R*Math.max(0.05,Math.cos(c.latitude))),la0=c.latitude,lo0=c.longitude;
      let dLa=dn/R,dLo=de*k;
      // tidak menembus gedung OSM: titik tujuan + 0,7 m di depannya; menabrak -> meluncur sejajar sumbu (menyusur dinding)
      const B=ctx.blocked;
      if(B&&!up&&(dn||de)&&!B(lo0/D2R,la0/D2R)){
        const L=0.7,m=Math.hypot(dn,de)||1,hit=(la,lo,an,ae)=>B(lo/D2R,la/D2R)||B((lo+ae*k)/D2R,(la+an/R)/D2R);
        if(hit(la0+dLa,lo0+dLo,dn/m*L,de/m*L)){
          if(dn&&!hit(la0+dLa,lo0,Math.sign(dn)*L,0))dLo=0;
          else if(de&&!hit(la0,lo0+dLo,0,Math.sign(de)*L))dLa=0;
          else{dLa=0;dLo=0}}}
      const g=this.ground();let hgt=c.height+(up||0);if(g!=null&&!up)hgt=g+EYE+(photoOn?1.5:0);
      camera.setView({destination:Cesium.Cartesian3.fromRadians(lo0+dLo,la0+dLa,hgt),orientation:{heading:hd,pitch:camera.pitch,roll:0}})},
    tick(dt){if(!this.on||!this.keys.size)return;
      const run=this.keys.has('shift')?22:5.5,k=this.keys,f=((k.has('w')||k.has('arrowup'))?1:0)-((k.has('s')||k.has('arrowdown'))?1:0),
        s=((k.has('d')||k.has('arrowright'))?1:0)-((k.has('a')||k.has('arrowleft'))?1:0),u=(k.has('e')?1:0)-(k.has('q')?1:0);
      if(f||s)this.move(f*run*dt,s*run*dt);if(u)this.move(0,0,u*run*dt)},
  };
  // seret di MODE JALAN = memutar arah pandang (yaw/pitch), roda = maju/mundur
  let drag=null;
  const cvs=scene.canvas;
  const onDown=e=>{if(!street.on||e.button!==0)return;drag={x:e.clientX,y:e.clientY};cvs.setPointerCapture&&cvs.setPointerCapture(e.pointerId)};
  const onMove=e=>{if(!street.on||!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;drag={x:e.clientX,y:e.clientY};
    camera.setView({orientation:{heading:camera.heading-dx*0.0032,pitch:clamp(camera.pitch+dy*0.0032,-85*D2R,60*D2R),roll:0}});rr()};
  const onUp=()=>{drag=null};
  const onWheel=e=>{if(!street.on)return;e.preventDefault();street.move(-Math.sign(e.deltaY)*(e.shiftKey?25:8),0)};
  cvs.addEventListener('pointerdown',onDown);cvs.addEventListener('pointermove',onMove);cvs.addEventListener('pointerup',onUp);cvs.addEventListener('pointercancel',onUp);
  cvs.addEventListener('wheel',onWheel,{passive:false});
  const typing=t=>t&&(t.tagName==='INPUT'||t.tagName==='TEXTAREA'||t.isContentEditable);
  const onKey=e=>{if(!alive())return;if(typing(e.target))return;if(document.querySelector('.tm-modal'))return;
    const k=e.key.toLowerCase();
    if(e.type==='keydown'&&k==='escape'){if(street.on){street.exit();e.preventDefault();return}if(sel){select(null);e.preventDefault()}return}
    if(!street.on)return;
    if(['w','a','s','d','q','e','arrowup','arrowdown','arrowleft','arrowright','shift'].includes(k)){e.preventDefault();if(e.type==='keydown'){street.keys.add(k);lastT=performance.now();rr()}else street.keys.delete(k)}};
  document.addEventListener('keydown',onKey);document.addEventListener('keyup',onKey);
  const onBlur=()=>street.keys.clear();window.addEventListener('blur',onBlur);
  cleanups.push(()=>{document.removeEventListener('keydown',onKey);document.removeEventListener('keyup',onKey);window.removeEventListener('blur',onBlur)});

  // ---- peristiwa antarmodul (feeds.js / osm.js)
  const bus=new Map();
  const on=(ev,fn)=>{(bus.get(ev)||bus.set(ev,[]).get(ev)).push(fn)};
  const emit=(ev,...a)=>(bus.get(ev)||[]).forEach(fn=>{try{fn(...a)}catch(e){console.error(e)}});

  // ---- pilih objek (inspektur kanan) + tooltip
  let sel=null;
  function select(item){
    if(sel&&sel.feed&&sel.feed.unselect)try{sel.feed.unselect(sel)}catch(e){}
    sel=item;
    if(!item){insp.hidden=true;insp.replaceChildren();emit('select',null);rr();return}
    const body=item.feed&&item.feed.inspect?item.feed.inspect(item.o,ctx):null;
    insp.replaceChildren(h('div',{class:'ge-ph'},h('span',null,item.title||'OBJEK'),h('button',{type:'button',class:'ge-x',title:'Tutup (Esc)','aria-label':'Tutup',onclick:()=>select(null)},'×')),body||h('div',{class:'mut'},'—'));
    insp.hidden=false;emit('select',item);rr();
  }
  const handler=new Cesium.ScreenSpaceEventHandler(cvs);
  const pickAt=p=>{let r=null;try{const a=scene.drillPick(p,3);r=a.find(x=>x&&x.id&&x.id.feed)||null}catch(e){}return r&&r.id};
  handler.setInputAction(ev=>{if(street.on)return;const it=pickAt(ev.position);if(it){select(it);if(it.feed.onPick)it.feed.onPick(it,ctx)}else if(sel)select(null)},Cesium.ScreenSpaceEventType.LEFT_CLICK);
  handler.setInputAction(ev=>{                           // klik 2x: dekati titik itu (di MODE JALAN: pindah ke titik itu)
    const c=scene.pickPositionSupported?scene.pickPosition(ev.position):null,p=c||camera.pickEllipsoid(ev.position);if(!p)return;
    const g=Cesium.Cartographic.fromCartesian(p);
    if(street.on){                                       // titik di gedung (dinding/atap) -> jalan terdekat dari titik itu
      const lon=g.longitude/D2R,lat=g.latitude/D2R,gh=globe.getHeight(g),onB=ctx.blocked&&(ctx.blocked(lon,lat)||(gh!=null&&isFinite(gh)&&(g.height||0)-gh>2.5));
      const fly=q=>{if(!alive()||!street.on)return;
        camera.flyTo({destination:q?Cesium.Cartesian3.fromDegrees(q.lon,q.lat,surfH(q.lon,q.lat)+EYE+(photoOn?1.5:0)):Cesium.Cartesian3.fromRadians(g.longitude,g.latitude,(g.height||0)+EYE+(photoOn?1.5:0)),
          orientation:{heading:camera.heading,pitch:camera.pitch,roll:0},duration:1,complete:()=>{street.gh=null;street.ghAt=0}})};
      if(onB&&ctx.snapRoad)ctx.snapRoad(lon,lat,null,120).catch(()=>null).then(q=>{if(q)fly(q)});else fly(null);
      return}
    const d=Cesium.Cartesian3.distance(camera.positionWC,p);
    camera.flyToBoundingSphere(new Cesium.BoundingSphere(p,1),{offset:new Cesium.HeadingPitchRange(camera.heading,camera.pitch,Math.max(120,d*0.35)),duration:1.2});
  },Cesium.ScreenSpaceEventType.LEFT_DOUBLE_CLICK);
  let tipAt=0;
  handler.setInputAction(ev=>{const now=performance.now();if(now-tipAt<70)return;tipAt=now;
    if(street.on){tip.hidden=true;return}
    const it=pickAt(ev.endPosition);
    if(!it||!it.feed.tip){tip.hidden=true;cvs.style.cursor='';return}
    const html=it.feed.tip(it.o,ctx);if(!html){tip.hidden=true;return}
    tip.innerHTML=html;tip.hidden=false;cvs.style.cursor='pointer';
    const bw=box.clientWidth,x=ev.endPosition.x,y=ev.endPosition.y;
    tip.style.left=Math.min(bw-tip.offsetWidth-8,x+14)+'px';tip.style.top=Math.max(4,y-tip.offsetHeight-10)+'px'},Cesium.ScreenSpaceEventType.MOUSE_MOVE);
  cleanups.push(()=>handler.destroy());

  // ---- pencarian tempat (tanpa geocoder online)
  let PL=null;
  const goPlace=p=>{sres.replaceChildren();srch.value=p.name||'';srch.blur();
    flyTo(p.lon,p.lat,p.country?clamp((p.span||10)*130000,6e5,9e6):p.zone?2.2e5:p.height||2.6e4,{pitch:p.country?-90:-55,duration:2.6})};
  srch.addEventListener('input',async()=>{
    const q=srch.value.trim();sres.replaceChildren();if(!q)return;
    const m=q.match(/^\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*$/);
    if(m){const la=+m[1],lo=+m[2];if(Math.abs(la)<=90&&Math.abs(lo)<=180)sres.append(h('button',{type:'button',onclick:()=>goPlace({name:la+', '+lo,lat:la,lon:lo,height:3000})},'◎ '+la+', '+lo));return}
    PL=PL||await places();if(srch.value.trim()!==q)return;
    const ql=q.toLowerCase();
    PL.filter(p=>p.name&&p.name.toLowerCase().includes(ql)).sort((a,b)=>(a.name.toLowerCase().startsWith(ql)?0:1)-(b.name.toLowerCase().startsWith(ql)?0:1)||a.name.length-b.name.length).slice(0,8)
      .forEach(p=>sres.append(h('button',{type:'button',onclick:()=>goPlace(p)},(p.country?'▭ ':p.zone?'◈ ':'◎ ')+p.name)));
  });
  srch.addEventListener('keydown',e=>{if(e.key==='Enter'){const b=sres.querySelector('button');if(b)b.click()}else if(e.key==='Escape'){srch.value='';sres.replaceChildren();srch.blur()}e.stopPropagation()});

  // ---- konteks untuk modul data
  const ctx={Cesium,W,scene,camera,globe,box,hud,tiles,layerList,alive,every,rr,view,viewAGL,flyTo,select,get sel(){return sel},on,emit,setStat,M,cfg,
    get photoOn(){return photoOn},get street(){return street.on},icon:GE.icon,addLayer:p=>{const ly=L.addImageryProvider(p);L.raiseToTop(lyDarkRef);L.raiseToTop(lyPlaces);return ly},
    removeLayer:ly=>{try{L.remove(ly,true)}catch(e){}},cleanup:fn=>cleanups.push(fn)};

  // ---- loop: jam, koordinat, mode peta, gedung fotorealistik, MODE JALAN
  let lastT=performance.now(),camKey='';
  const preRender=()=>{const now=performance.now(),dt=Math.min(0.25,(now-lastT)/1000);lastT=now;street.tick(dt);emit('frame',dt,now)};
  scene.preRender.addEventListener(preRender);
  cleanups.push(()=>{try{scene.preRender.removeEventListener(preRender)}catch(e){}});
  const postRender=()=>emit('post');
  scene.postRender.addEventListener(postRender);
  cleanups.push(()=>{try{scene.postRender.removeEventListener(postRender)}catch(e){}});
  camera.percentageChanged=0.02;
  let vT=0;
  const camChanged=()=>{mapBlend();photoUpdate(viewAGL());paintCoord();clearTimeout(vT);vT=setTimeout(()=>{if(alive())emit('view',view())},350)};
  camera.changed.addEventListener(camChanged);
  cleanups.push(()=>{try{camera.changed.removeEventListener(camChanged)}catch(e){}});
  const moveEnd=()=>{camChanged()};camera.moveEnd.addEventListener(moveEnd);
  cleanups.push(()=>{try{camera.moveEnd.removeEventListener(moveEnd)}catch(e){}});
  function paintCoord(){const c=camera.positionCartographic,agl=viewAGL();
    coord.innerHTML=`<span>LAT <b>${T.fmt(c.latitude/D2R,4)}</b></span><span>LON <b>${T.fmt(c.longitude/D2R,4)}</b></span><span>ALT <b>${GE.fmtAlt(agl)}</b></span><span>HDG <b>${T.fmt(((camera.heading/D2R)%360+360)%360,0)}°</b></span><span>PITCH <b>${T.fmt(camera.pitch/D2R,0)}°</b></span>`}
  const tickClock=()=>{const d=new Date();clock.textContent=d.toISOString().slice(11,19)+' UTC'};tickClock();
  intervals.push(setInterval(()=>{if(alive())tickClock()},1000));
  // malam/siang perlu waktu berjalan: render ulang tiap 30 dtk bila aktif
  every(30000,()=>{if(M.night)rr()});

  // ---- ukuran: render ulang bila wadah berubah ukuran (layar penuh, panel)
  let ro=null;try{ro=new ResizeObserver(()=>{if(alive()){W.resize();rr();emit('resize')}});ro.observe(box)}catch(e){}
  cleanups.push(()=>{try{ro&&ro.disconnect()}catch(e){}});

  // ---- konfigurasi server (token ion opsional) lalu modul data
  T.api('geo/godeye',null,{force:true,bg:true}).catch(()=>null).then(c=>{
    if(!alive())return;
    if(c){Object.assign(cfg,c)}
    if(cfg.ion){try{Cesium.Ion.defaultAccessToken=cfg.ion;ionOK=true}catch(e){ionOK=false}}
    setStat('3d',ionOK?'GEDUNG 3D: FOTOREALISTIK (Cesium ion)':'GEDUNG 3D: OpenStreetMap'+(T.role==='admin'?' · fotorealistik butuh token Cesium ion gratis':''));
    setTerrain();mapBlend();photoUpdate(viewAGL());
    emit('config',cfg);
  });
  GE.feeds.forEach(f=>{try{f.init&&f.init(ctx)}catch(e){console.error('godeye feed',f.id,e)}});

  // ---- awal: dari memori (posisi terakhir) atau tampilan bumi
  // opts.at {lon,lat,h,pitch}: dibuka dari menu lain (GLOBAL RISK / zona hotspot) -> terbang ke titik itu dari posisi terakhir
  const P=T.mem('geo.eye.pos',{});
  if(P.lon!=null&&isFinite(P.lon)&&isFinite(P.lat)&&isFinite(P.h))camera.setView({destination:Cesium.Cartesian3.fromDegrees(P.lon,P.lat,P.h),orientation:{heading:P.hd||0,pitch:P.pt==null?-Math.PI/2:P.pt,roll:0}});
  else camera.setView({destination:Cesium.Cartesian3.fromDegrees(108,2,2.1e7)});
  if(opts.at&&isFinite(opts.at.lon)&&isFinite(opts.at.lat))setTimeout(()=>{if(alive())flyTo(opts.at.lon,opts.at.lat,opts.at.h||2.5e5,{pitch:opts.at.pitch==null?-62:opts.at.pitch,duration:2.6})},350);
  mapBlend();paintCoord();setTimeout(()=>{if(alive())emit('view',view())},600);
  const savePos=()=>{const c=camera.positionCartographic;Object.assign(P,{lon:c.longitude/D2R,lat:c.latitude/D2R,h:c.height,hd:camera.heading,pt:camera.pitch})};
  every(4000,savePos);

  // ---- bersih-bersih saat menu ditinggalkan (melepas konteks WebGL)
  function destroy(){
    if(dead)return;try{savePos()}catch(e){}dead=true;
    intervals.forEach(clearInterval);clearTimeout(vT);
    if(street.on)try{street.exit(true)}catch(e){}
    GE.NODEPTH=1.5e6;
    GE.feeds.forEach(f=>{try{f.destroy&&f.destroy(ctx)}catch(e){}});
    cleanups.forEach(fn=>{try{fn()}catch(e){}});
    try{W.destroy()}catch(e){}
    box.classList.remove('ge-box','ge-walk');
  }
  T.timers.push(destroy);
  const api={destroy,flyTo,view,ctx,select,street};
  GE.cur=api;
  return api;
};
})();
