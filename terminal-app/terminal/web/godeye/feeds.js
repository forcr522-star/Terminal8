// =====================================================================================================================
// GOD EYES · data realtime di globe 3D (semua sumber gratis tanpa key; lihat juga godeye/core.js)
//   PESAWAT  : semua pesawat (sipil + militer) di area yang dilihat — /api/geo/flights (adsb.fi), tiap 5 dtk saat
//              diperbesar; pesawat militer sedunia — /api/geo/air (adsb.lol). Posisi = posisi TERAKHIR yang dilaporkan
//              (tanpa ekstrapolasi); perpindahan antar-laporan dianimasikan singkat.
//   KAPAL    : AIS (/api/geo/sea) · CCTV: kamera resmi + webcam di area terlihat (/api/live/area) dengan GAMBAR LIVE
//              menempel di titik kamera saat sudah dekat (kota/jalan) · BENCANA: gempa USGS, GDACS, NASA EONET
//   INFRASTRUKTUR: bandara & pelabuhan dunia, choke point · RADAR HUJAN: RainViewer (opsional)
// =====================================================================================================================
(function(){
const h=T.h,GE=T.GE;
const D2R=Math.PI/180,FT=0.3048,KT=1.852;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const ago=ts=>ts?T.ago(ts):'—';
const ROLEC={BOMBER:'#ff5c78',ISR:'#b197fc',TANKER:'#46d9ff',FIGHTER:'#ff9f6b',TRANSPORT:'#e8d5a3',HELICOPTER:'#2fe0a5',TRAINER:'#8a93a6',OTHER:'#ffb347'};
const SHIPC={tanker:'#f5b544',cargo:'#46d9ff',passenger:'#2fe0a5',fishing:'#b197fc',tug:'#9aa3b8',service:'#9aa3b8',other:'#6b7685'};
const CAMC={cctv:'#46d9ff',yt:'#ff4d6d',windy:'#2fe0a5',link:'#e8d5a3'};
const EMERG={'7500':'PEMBAJAKAN','7600':'RADIO MATI','7700':'DARURAT UMUM'};
const HELI=new Set('H60 H47 H64 H53 EC45 EC35 EC25 EC30 EC55 MI8 MI17 MI24 NH90 A139 A169 A109 LYNX PUMA AS32 AS50 AS55 AS65 H1 UH1 B412 B407 B429 B505 B06 R44 R22 S76 S92 TIGR'.split(' '));
const NF=(Cesium,a,b,c,d)=>new Cesium.NearFarScalar(a,b,c,d);
const kv=(k,v)=>v==null||v===''?null:h('div',{class:'ge-kv'},h('span',null,k),h('b',null,v));
const sect=t=>h('div',{class:'ge-ph ge-sub2'},t);

// baris layer di panel kiri: [x] NAMA  jumlah
function layerRow(ctx,id,label,color,def,title,onToggle){
  const M=ctx.M;if(M.lay[id]==null)M.lay[id]=def;
  const cnt=h('em');
  const el=h('button',{type:'button',class:'ge-lr','data-id':id,title,style:{'--c':color},onclick:()=>{M.lay[id]=!M.lay[id];paint();onToggle(M.lay[id]);ctx.rr()}},h('i'),h('span',null,label),cnt);
  const paint=()=>el.classList.toggle('on',!!M.lay[id]);paint();
  ctx.layerList.append(el);
  return {on:()=>!!M.lay[id],count:n=>{cnt.textContent=n==null?'':T.fmt(n,0)},el};
}

// ====================================================================================================== PESAWAT
GE.feeds.push({id:'air',
  init(ctx){
    const {Cesium,scene}=ctx;
    const S=ctx.air={map:new Map(),busy:false,lastAsk:0,mil:[],milTs:0,area:null,follow:null,trail:null,anim:0,err:null};
    S.bb=scene.primitives.add(new Cesium.BillboardCollection({scene}));
    S.lb=scene.primitives.add(new Cesium.LabelCollection({scene}));
    S.pl=scene.primitives.add(new Cesium.PolylineCollection());
    const row=S.row=layerRow(ctx,'air','PESAWAT','#46d9ff',true,'Semua pesawat ber-ADS-B di area yang dilihat (adsb.fi) + pesawat militer sedunia (adsb.lol)',on=>{S.bb.show=S.lb.show=S.pl.show=on;if(on){S.lastAsk=0;poll(true)}});
    S.bb.show=S.lb.show=S.pl.show=row.on();
    const feed=this;
    const colorOf=p=>p.emg?'#ff3b4e':p.mil?(ROLEC[p.role]||ROLEC.OTHER):p.alt===0?'#8a94a6':p.alt!=null&&p.alt<10000?'#7ee8ff':'#46d9ff';
    const iconOf=p=>(p.cat==='A7'||HELI.has(p.type||''))?'heli':'plane';
    const posOf=(p,o)=>Cesium.Cartesian3.fromDegrees(o.lon,o.lat,p.alt?o.alt*FT:0);
    function upsert(p){
      const col=colorOf(p),ic=iconOf(p),key=ic+col;
      if(!p.b){
        p.b=S.bb.add({position:posOf(p,p),image:GE.icon(ic,col,40),width:22,height:22,rotation:-(p.trk||0)*D2R,alignedAxis:Cesium.Cartesian3.UNIT_Z,
          disableDepthTestDistance:GE.NODEPTH,scaleByDistance:NF(Cesium,2e3,1.45,8e6,0.5),
          heightReference:p.alt===0?Cesium.HeightReference.CLAMP_TO_GROUND:Cesium.HeightReference.NONE,id:{feed,o:p,title:'✈ PESAWAT'}});
        p.l=S.lb.add({position:posOf(p,p),text:p.cs||p.reg||p.hex.toUpperCase(),font:'600 11px "IBM Plex Mono",monospace',fillColor:Cesium.Color.fromCssColorString(col),
          outlineColor:Cesium.Color.BLACK,outlineWidth:3,style:Cesium.LabelStyle.FILL_AND_OUTLINE,pixelOffset:new Cesium.Cartesian2(14,-12),
          horizontalOrigin:Cesium.HorizontalOrigin.LEFT,distanceDisplayCondition:new Cesium.DistanceDisplayCondition(0,2.2e5),
          disableDepthTestDistance:GE.NODEPTH,heightReference:p.alt===0?Cesium.HeightReference.CLAMP_TO_GROUND:Cesium.HeightReference.NONE,id:{feed,o:p,title:'✈ PESAWAT'}});
        p.key=key;p.shown={lat:p.lat,lon:p.lon,alt:p.alt||0};return}
      if(p.key!==key){p.b.image=GE.icon(ic,col,40);p.l.fillColor=Cesium.Color.fromCssColorString(col);p.key=key}
      p.b.rotation=-(p.trk||0)*D2R;p.l.text=p.cs||p.reg||p.hex.toUpperCase();
      const hr=p.alt===0?Cesium.HeightReference.CLAMP_TO_GROUND:Cesium.HeightReference.NONE;if(p.b.heightReference!==hr){p.b.heightReference=hr;p.l.heightReference=hr}
      // animasi singkat dari posisi yang tampil ke posisi laporan terbaru (tidak melewati posisi yang dilaporkan)
      p.from={lat:p.shown.lat,lon:p.shown.lon,alt:p.shown.alt};p.t0=performance.now();S.anim=p.t0+1300;
    }
    function drop(p){if(p.b)S.bb.remove(p.b);if(p.l)S.lb.remove(p.l);p.b=p.l=null}
    function apply(rows,src,ts,c,r){
      const now=Date.now()/1000,seen=new Set();
      rows.forEach(a=>{const hex=a.hex;seen.add(hex);let p=S.map.get(hex);if(!p){p={hex};S.map.set(hex,p)}
        Object.assign(p,a,{src,ts,got:now});
        if(!p.hist)p.hist=[];const L=p.hist[p.hist.length-1];if(!L||L[0]!==p.lat||L[1]!==p.lon)p.hist.push([p.lat,p.lon,p.alt||0]);if(p.hist.length>240)p.hist.shift();
        upsert(p)});
      return seen;
    }
    const AREA=(r,i)=>({hex:r[0],lat:r[1],lon:r[2],alt:r[3],gs:r[4],trk:r[5],cs:r[6],type:r[7],reg:r[8],mil:!!r[9],sqk:r[10],seen:r[11],desc:r[12],op:r[13],cat:r[14],role:r[15],emg:!!EMERG[r[10]]});
    const MIL=a=>({hex:String(a.hex||'').toLowerCase(),lat:a.lat,lon:a.lon,alt:a.alt,gs:a.gs,trk:a.trk,cs:a.cs,type:a.type,reg:a.reg,mil:true,sqk:a.sqk,seen:a.seen,desc:null,op:null,cat:null,role:a.role,emg:!!a.emergency});
    function rebuild(){
      const keep=new Set(),now=Date.now()/1000;
      if(S.area)S.area.forEach(h=>keep.add(h));
      S.mil.forEach(a=>keep.add(a.hex));
      const sel=ctx.sel&&ctx.sel.feed===feed?ctx.sel.o.hex:null;
      for(const [hex,p] of S.map){if(keep.has(hex))continue;if(hex===sel&&now-p.got<90){p.lost=true;continue}drop(p);S.map.delete(hex)}
      row.count(S.map.size);
      ctx.rr();
    }
    function poll(force){
      if(!row.on()||!ctx.alive())return;
      const v=S.v;
      const now=Date.now();
      // pesawat militer sedunia: tiap 60 dtk (server menyimpan hasil adsb.lol sesuai kuota gratisnya)
      if(force||now-S.milTs>60e3){S.milTs=now;T.api('geo/air',null,{bg:true,force:true}).then(d=>{if(!ctx.alive())return;
        S.mil=(d.aircraft||[]).concat((d.emergencies||[]).filter(e=>!(d.aircraft||[]).some(a=>a.hex===e.hex))).map(MIL).filter(a=>a.hex&&a.lat!=null);
        const ts=d.ts;apply(S.mil.filter(a=>!(S.area&&S.area.has(a.hex))),'adsb.lol · militer',ts);rebuild()}).catch(()=>{})}
      if(!v||!v.center||v.agl>3.8e6){if(S.area){S.area=null;rebuild()}ctx.setStat('air',v&&v.agl>3.8e6?'PESAWAT: perbesar peta untuk melihat SEMUA pesawat (sekarang: militer sedunia)':null);return}
      if(S.busy||(!force&&now-S.lastAsk<4500))return;
      S.busy=true;S.lastAsk=now;
      const r=clamp(v.rad/KT*1.1,10,250);
      T.rawFetch('geo/flights',{lat:v.lat.toFixed(3),lon:v.lon.toFixed(3),r:Math.round(r)},{bg:true}).then(d=>{
        S.busy=false;if(!ctx.alive())return;
        S.area=apply((d.ac||[]).map(AREA),d.src||'adsb.fi',d.ts,d.c,d.r);
        // pesawat militer global yang juga ada di area memakai data area (lebih segar); sisanya tetap tampil
        rebuild();
        ctx.setStat('air',`PESAWAT: ${T.fmt((d.ac||[]).length,0)} di radius ${d.r} NM · ${d.src||'—'}${d.stale?' · data '+T.fmt(d.age||0,0)+' dtk (sumber sibuk)':''}${d.error&&!(d.ac||[]).length?' · '+d.error:''}`);
        if(ctx.sel&&ctx.sel.feed===feed)refreshInsp();
      }).catch(e=>{S.busy=false;ctx.setStat('air','PESAWAT: '+(e.message||'gagal'))});
    }
    S.poll=poll;
    ctx.on('view',v=>{S.v=v;poll(false)});
    ctx.every(5000,()=>poll(false));
    // animasi perpindahan + kamera IKUTI
    ctx.on('frame',()=>{
      const now=performance.now();
      if(S.anim&&now<=S.anim+50){
        for(const p of S.map.values()){if(!p.from||!p.b)continue;
          const k=clamp((now-p.t0)/1200,0,1),e=k<.5?2*k*k:1-Math.pow(-2*k+2,2)/2;
          const o={lat:p.from.lat+(p.lat-p.from.lat)*e,lon:p.from.lon+(lon180(p.lon-p.from.lon))*e,alt:(p.from.alt||0)+((p.alt||0)-(p.from.alt||0))*e};
          p.shown=o;const pos=posOf(p,o);p.b.position=pos;p.l.position=pos;if(k>=1)p.from=null}
        ctx.rr();
      }
      if(S.follow){const p=S.map.get(S.follow);if(!p||!p.b){unfollow();return}
        const pos=p.b.position;if(S.fpos){const d=Cesium.Cartesian3.subtract(pos,S.fpos,new Cesium.Cartesian3()),m=Cesium.Cartesian3.magnitude(d);
          if(m>2e4){unfollow();return}                                   // lompatan data (> 20 km per bingkai): berhenti, kamera tidak ikut terlempar
          if(m>0.01)ctx.camera.position=Cesium.Cartesian3.add(ctx.camera.position,d,new Cesium.Cartesian3())}
        S.fpos=Cesium.Cartesian3.clone(pos)}
    });
    // IKUTI berakhir saat inspektur ditutup / objek lain dipilih / pindah lokasi (cari, terbang, MODE JALAN)
    function unfollow(){S.follow=null;S.fpos=null;const b=document.querySelector('.ge-insp .ge-air .ge-btn.on');if(b){b.classList.remove('on');b.textContent='◎ IKUTI'}}
    ctx.on('fly',unfollow);ctx.on('street',on=>{if(on)unfollow()});
    const lon180=d=>d>180?d-360:d<-180?d+360:d;
    // jejak pesawat terpilih (posisi yang dilaporkan sejak dipantau)
    function trail(p){if(S.trail){S.pl.remove(S.trail);S.trail=null}
      if(!p||!p.hist||p.hist.length<2)return;
      S.trail=S.pl.add({positions:p.hist.map(q=>Cesium.Cartesian3.fromDegrees(q[1],q[0],q[2]*FT)),width:2,material:Cesium.Material.fromType('Color',{color:Cesium.Color.fromCssColorString(colorOf(p)).withAlpha(.85)})})}
    S.trailOf=trail;
    function refreshInsp(){const it=ctx.sel;if(!it||it.feed!==feed)return;const p=S.map.get(it.o.hex);if(!p)return;
      const box=document.querySelector('.ge-insp .ge-air');if(box)box.replaceWith(feed.inspect(p,ctx));trail(p)}
    ctx.on('select',it=>{if(!it||it.feed!==feed){trail(null);unfollow();return}if(S.follow&&it.o.hex!==S.follow)unfollow();trail(it.o)});
  },
  inspect(p,ctx){
    const S=ctx.air,alt=p.alt===0?'di darat':p.alt==null?'—':T.fmt(p.alt,0)+' ft · '+T.fmt(p.alt*FT,0)+' m';
    const fol=S.follow===p.hex;
    const box=h('div',{class:'ge-air'},
      h('div',{class:'ge-big'},h('b',{style:{color:p.emg?'#ff3b4e':p.mil?(ROLEC[p.role]||ROLEC.OTHER):'#46d9ff'}},p.cs||p.reg||p.hex.toUpperCase()),
        p.mil?h('span',{class:'ge-tag',style:{'--c':ROLEC[p.role]||ROLEC.OTHER}},'MILITER'+(p.role&&p.role!=='OTHER'?' · '+p.role:'')):h('span',{class:'ge-tag'},'SIPIL'),
        p.emg?h('span',{class:'ge-tag dn'},'SQUAWK '+p.sqk+' · '+EMERG[p.sqk]):null,p.lost?h('span',{class:'ge-tag warn'},'SINYAL HILANG'):null),
      kv('TIPE',[p.type,p.desc].filter(Boolean).join(' · ')||null),kv('REGISTRASI',p.reg),kv('OPERATOR',p.op),
      kv('KETINGGIAN',alt),kv('KECEPATAN',p.gs==null?null:T.fmt(p.gs,0)+' kt · '+T.fmt(p.gs*KT,0)+' km/j'),kv('ARAH',p.trk==null?null:T.fmt(p.trk,0)+'°'),
      kv('SQUAWK',p.sqk),kv('POSISI',T.fmt(p.lat,4)+', '+T.fmt(p.lon,4)),kv('HEX ICAO',p.hex.toUpperCase()),
      kv('SUMBER',(p.src||'—')+' · posisi '+(p.seen!=null?T.fmt(p.seen,0)+' dtk':'—')+' sebelum diambil'),
      h('div',{class:'ge-acts'},
        h('button',{type:'button',class:'ge-btn'+(fol?' on':''),title:'Kamera mengikuti pesawat ini (geser peta tetap bisa)',onclick:e=>{S.follow=fol?null:p.hex;S.fpos=null;
          if(!fol&&p.b){const pos=p.b.position;ctx.camera.flyToBoundingSphere(new ctx.Cesium.BoundingSphere(pos,1),{offset:new ctx.Cesium.HeadingPitchRange(ctx.camera.heading,-30*D2R,Math.max(3000,(p.alt||0)*FT*1.2+2500)),duration:1.6,complete:()=>{S.fpos=null}})}
          e.currentTarget.classList.toggle('on',!fol);e.currentTarget.textContent=!fol?'■ BERHENTI MENGIKUTI':'◎ IKUTI'}},fol?'■ BERHENTI MENGIKUTI':'◎ IKUTI'),
        h('a',{class:'ge-btn',href:'https://globe.adsb.fi/?icao='+encodeURIComponent(p.hex),target:'_blank',rel:'noopener noreferrer',title:'Buka di peta adsb.fi'},'adsb.fi ↗')),
      h('div',{class:'ge-note'},'Posisi = laporan ADS-B terakhir (tanpa perkiraan). Garis = jejak sejak dipantau.'));
    return box;
  },
  unselect(it){},
  tip(p){return `<b>${T.esc(p.cs||p.reg||p.hex.toUpperCase())}</b> · ${T.esc(p.type||'?')}${p.mil?' · <span style="color:'+(ROLEC[p.role]||ROLEC.OTHER)+'">MILITER</span>':''}${p.emg?' · <b class="dn">'+T.esc(p.sqk)+'</b>':''}<br>${p.alt===0?'di darat':p.alt==null?'—':T.fmt(p.alt,0)+' ft'} · ${p.gs==null?'—':T.fmt(p.gs,0)+' kt'}`},
  destroy(ctx){const S=ctx.air;if(S){S.map.clear()}},
});

// ====================================================================================================== KAPAL (AIS)
GE.feeds.push({id:'sea',
  init(ctx){
    const {Cesium,scene}=ctx;const feed=this;
    const S=ctx.sea={map:new Map(),ts:0};
    S.bb=scene.primitives.add(new Cesium.BillboardCollection({scene}));
    S.lb=scene.primitives.add(new Cesium.LabelCollection({scene}));
    const row=layerRow(ctx,'sea','KAPAL','#f5b544',true,'Kapal AIS (posisi terakhir yang dilaporkan)'+(T.role==='admin'?'; global bila AISSTREAM_API_KEY gratis diisi':''),on=>{S.bb.show=S.lb.show=on;if(on)load()});
    S.bb.show=S.lb.show=row.on();
    function load(){if(!row.on()||!ctx.alive())return;
      T.api('geo/sea',{limit:4000},{bg:true,force:true}).then(d=>{if(!ctx.alive())return;
        const seen=new Set();
        (d.vessels||[]).forEach(v=>{const id=String(v[6]);seen.add(id);let s=S.map.get(id);
          const o={id,lat:v[0],lon:v[1],cog:v[2],sog:v[3],kind:v[4]||'other',name:v[5]||'',mmsi:v[6]};
          const pos=Cesium.Cartesian3.fromDegrees(o.lon,o.lat,0),col=SHIPC[o.kind]||SHIPC.other;
          if(!s){s=o;s.b=S.bb.add({position:pos,image:GE.icon('ship',col,32),width:15,height:15,rotation:-(o.cog||0)*D2R,alignedAxis:Cesium.Cartesian3.UNIT_Z,
              disableDepthTestDistance:GE.NODEPTH,scaleByDistance:NF(Cesium,2e3,1.5,8e6,0.45),id:{feed,o:s,title:'⛴ KAPAL'}});S.map.set(id,s)}
          else{Object.assign(s,o);s.b.position=pos;s.b.rotation=-(o.cog||0)*D2R;if(s.kind!==o.kind)s.b.image=GE.icon('ship',col,32);if(s.l)s.l.position=pos}});
        for(const [id,s] of S.map)if(!seen.has(id)){S.bb.remove(s.b);if(s.l)S.lb.remove(s.l);S.map.delete(id)}
        S.status=d.status||{};row.count(S.map.size);labels();
        ctx.setStat('sea','KAPAL: '+T.fmt(S.map.size,0)+' AIS · '+(S.status.coverage||'—')+(S.status.sources&&!S.status.sources.aisstream_configured?' · global: isi AISSTREAM_API_KEY (gratis)':''));
        ctx.rr()}).catch(()=>{})}
    // nama kapal hanya untuk yang terlihat dari dekat (hemat label)
    function labels(){const v=S.v;
      const want=new Set();
      if(v&&v.center&&v.agl<1.5e5&&row.on()){const lim=v.rad*1.2;
        const cands=[];for(const s of S.map.values()){if(!s.name)continue;const d=distKm(v.lat,v.lon,s.lat,s.lon);if(d<lim)cands.push([d,s])}
        cands.sort((a,b)=>a[0]-b[0]).slice(0,250).forEach(([,s])=>want.add(s.id))}
      for(const s of S.map.values()){
        if(want.has(s.id)&&!s.l)s.l=S.lb.add({position:s.b.position,text:s.name,font:'500 10.5px "IBM Plex Mono",monospace',fillColor:Cesium.Color.fromCssColorString(SHIPC[s.kind]||SHIPC.other),
          outlineColor:Cesium.Color.BLACK,outlineWidth:3,style:Cesium.LabelStyle.FILL_AND_OUTLINE,pixelOffset:new Cesium.Cartesian2(10,-8),horizontalOrigin:Cesium.HorizontalOrigin.LEFT,
          disableDepthTestDistance:GE.NODEPTH,id:{feed,o:s,title:'⛴ KAPAL'}});
        else if(!want.has(s.id)&&s.l){S.lb.remove(s.l);s.l=null}}
      ctx.rr()}
    ctx.on('view',v=>{S.v=v;labels()});
    load();ctx.every(30000,load);
  },
  inspect(s){
    return h('div',{class:'ge-sea'},h('div',{class:'ge-big'},h('b',{style:{color:SHIPC[s.kind]||SHIPC.other}},s.name||'(tanpa nama)'),h('span',{class:'ge-tag'},String(s.kind).toUpperCase())),
      kv('KECEPATAN',s.sog==null?null:T.fmt(s.sog,1)+' kn · '+T.fmt(s.sog*KT,1)+' km/j'),kv('HALUAN',s.cog==null?null:T.fmt(s.cog,0)+'°'),
      kv('MMSI',String(s.mmsi)),kv('POSISI',T.fmt(s.lat,4)+', '+T.fmt(s.lon,4)),
      h('div',{class:'ge-acts'},h('a',{class:'ge-btn',href:'https://www.marinetraffic.com/en/ais/details/ships/mmsi:'+encodeURIComponent(s.mmsi),target:'_blank',rel:'noopener noreferrer'},'MarineTraffic ↗')),
      h('div',{class:'ge-note'},'Posisi AIS terakhir yang diterima server.'));
  },
  tip(s){return `<b>${T.esc(s.name||'(tanpa nama)')}</b> · ${T.esc(s.kind)}<br>${T.fmt(s.sog,1)} kn · haluan ${T.fmt(s.cog,0)}°`},
});
function distKm(la1,lo1,la2,lo2){const a=Math.sin((la2-la1)*D2R/2)**2+Math.cos(la1*D2R)*Math.cos(la2*D2R)*Math.sin((lo2-lo1)*D2R/2)**2;return 12742*Math.asin(Math.min(1,Math.sqrt(a)))}
GE.distKm=distKm;

// ====================================================================================================== CCTV & WEBCAM (live di peta)
const TILE_MAX=8;                     // gambar CCTV live sekaligus di peta (beban server proxy & sumber resmi tetap kecil)
const TILE_AGL=30e3;                  // gambar live menempel di peta saat kamera <= 30 km dari tanah (skala kota/jalan)
GE.feeds.push({id:'cam',
  init(ctx){
    const {Cesium,scene}=ctx;const feed=this;
    const S=ctx.cam={map:new Map(),key:'',seq:0,tiles:new Map(),lines:null,d:null};
    S.bb=scene.primitives.add(new Cesium.BillboardCollection({scene}));
    S.lb=scene.primitives.add(new Cesium.LabelCollection({scene}));
    const row=layerRow(ctx,'cam','CCTV LIVE','#46d9ff',true,'CCTV resmi & webcam publik di area yang terlihat; perbesar ke skala kota = gambar live menempel di peta',on=>{S.bb.show=S.lb.show=on;S.key='';if(on)area(S.v);else clearTiles();ctx.tiles.hidden=!on});
    S.bb.show=S.lb.show=row.on();ctx.tiles.hidden=!row.on();
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('class','ge-lines');ctx.tiles.append(svg);S.svg=svg;
    function bbox(v){const r=Math.min(v.rad,1500)/111,c=Math.max(0.05,Math.cos(v.lat*D2R));
      return [clamp(v.lat-r,-90,90),v.lon-Math.min(180,r/c),clamp(v.lat+r,-90,90),v.lon+Math.min(180,r/c)]}
    function area(v){
      if(!row.on()||!v||!v.center||v.agl>1.6e6){if(S.map.size){clearAll();row.count(null)}ctx.setStat('cam',v&&v.agl>1.6e6&&row.on()?'CCTV: perbesar peta ke skala negara/kota untuk melihat kamera':null);return}
      const b=bbox(v),key=b.map(x=>Math.round(x*20)/20).join(',');
      if(key===S.key)return;S.key=key;const seq=++S.seq;
      T.rawFetch('live/area',{s:b[0].toFixed(3),w:b[1].toFixed(3),n:b[2].toFixed(3),e:b[3].toFixed(3),limit:400,osm:0},{bg:true}).then(d=>{
        if(seq!==S.seq||!ctx.alive())return;S.d=d;draw(d);
        if(d.loading)setTimeout(()=>{if(seq===S.seq&&ctx.alive()){S.key='';area(S.v)}},5000);
      }).catch(()=>{if(seq===S.seq)S.key=''});
    }
    function clearAll(){S.bb.removeAll();S.lb.removeAll();S.map.clear();clearTiles();ctx.rr()}
    function draw(d){
      S.bb.removeAll();S.lb.removeAll();S.map.clear();
      const add=(o,kind,col,size)=>{const pos=Cesium.Cartesian3.fromDegrees(o.lon,o.lat,0);
        o._pos=pos;const b=S.bb.add({position:pos,image:GE.icon(kind,col,32),width:size,height:size,disableDepthTestDistance:GE.NODEPTH,
          heightReference:Cesium.HeightReference.CLAMP_TO_GROUND,scaleByDistance:NF(Cesium,1e3,1.3,3e6,0.6),id:{feed,o,title:o.kind==='cluster'?'◉ KAMERA':o.kind==='yt'?'▶ WEBCAM LIVE':'◉ CCTV'}});o._b=b;return b};
      (d.clusters||[]).forEach(c=>{const o=Object.assign({kind:'cluster'},c);add(o,'ring',(c.srcs||[]).length===1&&c.srcs[0]==='yt'?CAMC.yt:CAMC.cctv,26);
        S.lb.add({position:o._pos,text:c.n>=1000?(Math.round(c.n/100)/10)+'k':String(c.n),font:'700 11px "IBM Plex Mono",monospace',fillColor:Cesium.Color.WHITE,outlineColor:Cesium.Color.BLACK,
          outlineWidth:3,style:Cesium.LabelStyle.FILL_AND_OUTLINE,horizontalOrigin:Cesium.HorizontalOrigin.CENTER,verticalOrigin:Cesium.VerticalOrigin.CENTER,
          pixelOffset:new Cesium.Cartesian2(0,-20),disableDepthTestDistance:GE.NODEPTH,heightReference:Cesium.HeightReference.CLAMP_TO_GROUND})});
      (d.cams||[]).forEach(c=>{add(c,'cam',CAMC[c.kind]||CAMC.cctv,c.kind==='yt'?20:17);S.map.set(c.id,c)});
      (d.windy||[]).forEach(w=>{if(w.lat==null||!w.player)return;const o={id:'wy:'+w.id,kind:'windy',name:w.title||w.city||'Windy webcam',srcname:'Windy Webcams',lat:w.lat,lon:w.lon,player:w.player,page:'https://www.windy.com/webcams/'+w.id};
        add(o,'cam',CAMC.windy,17);S.map.set(o.id,o)});
      const n=(d.cams||[]).length+(d.clusters||[]).reduce((a,c)=>a+c.n,0)+(d.windy||[]).length;
      row.count(n);
      ctx.setStat('cam',n?`CCTV: ${T.fmt(n,0)} kamera di area ini${S.v&&S.v.agl>TILE_AGL?' · perbesar ke skala kota = gambar live di peta':''}`:(d.loading?'CCTV: indeks sumber sedang dimuat…':'CCTV: belum ada kamera publik di area ini'));
      pickTiles();ctx.rr();
    }
    // ---- gambar live menempel di peta: kamera CCTV terdekat ke pusat layar
    function clearTiles(){for(const t of S.tiles.values()){clearInterval(t.iv);t.el.remove()}S.tiles.clear();S.svg.replaceChildren()}
    function pickTiles(){
      const v=S.v;if(!row.on()||!v||!v.center||v.agl>TILE_AGL){clearTiles();return}
      const cv=scene.canvas,W=cv.clientWidth,H=cv.clientHeight,cx=W/2,cy=H/2;
      const cand=[];for(const c of S.map.values()){if(c.kind!=='cctv'||!c.snap||!c._pos)continue;
        const p=scene.cartesianToCanvasCoordinates(c._pos);if(!p||p.x<0||p.y<0||p.x>W||p.y>H)continue;cand.push([Math.hypot(p.x-cx,p.y-cy),c])}
      cand.sort((a,b)=>a[0]-b[0]);const lim=W<700?3:TILE_MAX,want=new Set(cand.slice(0,lim).map(x=>x[1].id));
      for(const [id,t] of S.tiles)if(!want.has(id)){clearInterval(t.iv);t.el.remove();S.tiles.delete(id)}
      let i=0;for(const id of want){if(S.tiles.has(id)){i++;continue}const c=S.map.get(id);if(!c)continue;
        const img=h('img',{alt:'',decoding:'async',draggable:'false'}),age=h('span',{class:'ge-tage'},'…');
        const el=h('div',{class:'ge-tile',title:c.name+' · '+(c.srcname||'')+'\nklik = tampilkan besar',onclick:e=>{e.stopPropagation();ctx.select({feed,o:c,title:'◉ CCTV'})}},
          h('div',{class:'ge-th'},h('i'),h('span',null,c.name),age),img);
        ctx.tiles.append(el);
        const every=Math.max(10,c.every||20)*1000;
        const t={el,img,age,c,iv:0,ok:0};
        const load=()=>{if(!ctx.alive()||document.hidden)return;const u='/api/camsnap?id='+encodeURIComponent(c.id)+'&t='+Math.floor(Date.now()/5000);
          const im=new Image();im.onload=()=>{img.src=u;t.ok=Date.now();el.classList.remove('err')};im.onerror=()=>{el.classList.add('err')};im.src=u};
        setTimeout(load,i*350);t.iv=setInterval(load,every+i*500);S.tiles.set(id,t);i++}
      place();
    }
    // posisi gambar mengikuti titik kamera tiap kali globe digambar ulang
    const occ=new Cesium.EllipsoidalOccluder(Cesium.Ellipsoid.WGS84,Cesium.Cartesian3.ZERO);
    function place(){
      if(!S.tiles.size){if(S.svg.firstChild)S.svg.replaceChildren();return}
      const cv=scene.canvas,W=cv.clientWidth,H=cv.clientHeight;occ.cameraPosition=ctx.camera.positionWC;
      const boxes=[],lines=[];const now=Date.now();
      for(const t of S.tiles.values()){const c=t.c,p=occ.isPointVisible(c._pos)?scene.cartesianToCanvasCoordinates(c._pos):null;
        if(!p||p.x<-40||p.y<-40||p.x>W+40||p.y>H+40){t.el.style.display='none';continue}
        const w=t.el.offsetWidth||168,hh=t.el.offsetHeight||112;
        const tries=[[18,-hh-26],[-w-18,-hh-26],[18,26],[-w-18,26],[-w/2,-hh-48]];let at=null;
        for(const [dx,dy] of tries){const r={x:clamp(p.x+dx,4,W-w-4),y:clamp(p.y+dy,4,H-hh-4),w,h:hh};
          if(!boxes.some(b=>r.x<b.x+b.w+6&&b.x<r.x+r.w+6&&r.y<b.y+b.h+6&&b.y<r.y+r.h+6)){at=r;break}}
        if(!at){t.el.style.display='none';continue}
        boxes.push(at);t.el.style.display='';t.el.style.transform=`translate(${Math.round(at.x)}px,${Math.round(at.y)}px)`;
        const ax=at.x+(p.x<at.x?0:p.x>at.x+w?w:w/2),ay=p.y<at.y?at.y:at.y+hh;lines.push(`<line x1="${p.x.toFixed(1)}" y1="${p.y.toFixed(1)}" x2="${ax.toFixed(1)}" y2="${ay.toFixed(1)}"/><circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="3"/>`);
        t.age.textContent=t.ok?Math.round((now-t.ok)/1000)+'s':'…'}
      S.svg.innerHTML=lines.join('')}
    ctx.on('post',place);
    ctx.on('view',v=>{S.v=v;area(v);pickTiles()});
    ctx.every(1000,()=>{if(S.tiles.size)place()});
    ctx.cleanup(clearTiles);
  },
  inspect(c,ctx){
    if(c.kind==='cluster')return h('div',null,h('div',{class:'ge-big'},h('b',null,T.fmt(c.n,0)+' kamera')),h('div',{class:'ge-note'},'Klik dua kali / perbesar peta untuk melihat tiap kamera.'));
    const box=h('div',{class:'ge-camv'});
    const head=h('div',{class:'ge-big'},h('b',{style:{color:CAMC[c.kind]||CAMC.cctv}},c.name||'Kamera'),h('span',{class:'ge-tag'},c.kind==='yt'?'WEBCAM LIVE · YOUTUBE':c.kind==='windy'?'WEBCAM WINDY':'CCTV RESMI'));
    const meta=[kv('SUMBER',c.srcname),kv('LOKASI',[c.region,c.country].filter(Boolean).join(' · ')||null),kv('KOORDINAT',T.fmt(c.lat,4)+', '+T.fmt(c.lon,4)),c.attrib?kv('ATRIBUSI',c.attrib):null];
    const page=c.page&&/^https?:\/\//.test(c.page)?h('a',{class:'ge-btn',href:c.page,target:'_blank',rel:'noopener noreferrer'},'Halaman sumber ↗'):null;
    if(c.kind==='cctv'){
      const img=h('img',{class:'ge-live',alt:'Gambar CCTV '+c.name}),st=h('div',{class:'ge-note'},'memuat gambar…');
      const every=Math.max(5,c.every||15)*1000;let t=0,iv=0,on=false;
      // muat pertama sesudah inspektur terpasang di halaman; berhenti sendiri saat inspektur ditutup / berganti objek
      const load=()=>{if(!img.isConnected){if(on)clearInterval(iv);return}on=true;if(document.hidden)return;const u='/api/camsnap?id='+encodeURIComponent(c.id)+'&t='+Math.floor(Date.now()/5000);
        const im=new Image();im.onload=()=>{img.src=u;t=Date.now();st.textContent='LIVE · diperbarui '+new Date(t).toLocaleTimeString('id-ID')+' · tiap ±'+Math.round(every/1000)+' dtk'};
        im.onerror=()=>{st.textContent='Gambar belum tersedia dari sumber — dicoba lagi otomatis.'};im.src=u};
      setTimeout(load,0);iv=setInterval(load,every);
      box.append(head,h('div',{class:'ge-livebox'},img,h('i',{class:'ge-rec'},'● REC')),st,...meta,h('div',{class:'ge-acts'},page));
      return box;
    }
    if(c.kind==='windy'&&/^https:\/\/webcams\.windy\.com\/webcams\/(?:public\/)?embed\/player\/\d{6,14}\/(?:live|day|month|year|lifetime)\/?$/.test(c.player||'')){
      box.append(head,h('div',{class:'ge-livebox'},h('iframe',{src:c.player,allow:'autoplay; fullscreen',loading:'lazy',referrerpolicy:'strict-origin-when-cross-origin',title:c.name})),...meta,h('div',{class:'ge-acts'},page));return box}
    if(c.kind==='yt'){
      const vb=h('div',{class:'ge-livebox'},h('div',{class:'ge-note'},'mencari siaran live…'));
      box.append(head,vb,...meta);
      T.api('live/cam',{id:c.id}).then(d=>{if(!vb.isConnected)return;const v=(d.cands||[])[0];
        if(!v||!v.vid){vb.replaceChildren(h('div',{class:'ge-note'},'Siaran live belum ditemukan untuk titik ini.'),d.search_url?h('a',{class:'ge-btn',href:d.search_url,target:'_blank',rel:'noopener'},'Cari di YouTube ↗'):null);return}
        const q=new URLSearchParams({autoplay:'1',mute:'1',playsinline:'1',rel:'0',modestbranding:'1'});
        vb.replaceChildren(h('iframe',{src:'https://www.youtube.com/embed/'+encodeURIComponent(v.vid)+'?'+q.toString(),allow:'autoplay; encrypted-media; picture-in-picture; fullscreen',
          loading:'lazy',referrerpolicy:'strict-origin-when-cross-origin',title:v.title||c.name}))}).catch(()=>{vb.replaceChildren(h('div',{class:'ge-note'},'Siaran belum bisa dimuat.'))});
      return box}
    box.append(head,...meta,h('div',{class:'ge-acts'},page));return box;
  },
  onPick(it,ctx){if(it.o.kind==='cluster'){const c=it.o;ctx.flyTo(c.lon,c.lat,Math.max(1500,ctx.viewAGL()*0.3),{pitch:-70,duration:1.4})}},
  tip(c){if(c.kind==='cluster')return `<b>${T.fmt(c.n,0)} kamera</b> di sekitar sini<br><span class="mut">klik = perbesar</span>`;
    return `<b style="color:${CAMC[c.kind]||CAMC.cctv}">${c.kind==='yt'?'WEBCAM LIVE':c.kind==='windy'?'WEBCAM WINDY':'CCTV RESMI'}</b><br>${T.esc(c.name||'')}<br><span class="mut">${T.esc(c.srcname||'')} · klik = tampilkan</span>`},
});

// ====================================================================================================== BENCANA (gempa, GDACS, EONET)
const QKC=q=>q.sev==='CRIT'?'#ff5c78':q.sev==='HIGH'?'#f97316':'#b197fc';
const GDC={RED:'#ff5c78',ORANGE:'#f97316',GREEN:'#2fe0a5'};
const EOC={wildfires:'#ff8a4c',severeStorms:'#46d9ff',volcanoes:'#ff5c78',floods:'#4d8dff',seaLakeIce:'#c9e8ff',snow:'#e6f0ff',dustHaze:'#d9b26a',landslides:'#b08968',drought:'#e8c06a',tempExtremes:'#ffb86b',waterColor:'#4fd1c5',manmade:'#c8ccd6'};
GE.feeds.push({id:'hz',
  init(ctx){
    const {Cesium,scene}=ctx;const feed=this;
    const S=ctx.hz={q:[],g:[],e:[]};
    S.bb=scene.primitives.add(new Cesium.BillboardCollection({scene}));
    const row=layerRow(ctx,'hz','BENCANA','#ff5c78',true,'Gempa signifikan USGS (24 jam), peringatan GDACS (PBB & Komisi Eropa), peristiwa alam NASA EONET',on=>{S.bb.show=on;if(on)load(true)});
    S.bb.show=row.on();
    function draw(){S.bb.removeAll();
      const add=(o,ic,col,sz,title)=>S.bb.add({position:Cesium.Cartesian3.fromDegrees(o.lon,o.lat,0),image:GE.icon(ic,col,32),width:sz,height:sz,heightReference:Cesium.HeightReference.CLAMP_TO_GROUND,
        disableDepthTestDistance:GE.NODEPTH,scaleByDistance:NF(Cesium,1e4,1.3,1.2e7,0.7),id:{feed,o,title}});
      S.e.forEach(e=>{if(e.lat!=null)add(Object.assign({k:'eonet'},e),'star',EOC[e.cat]||'#c8ccd6',16,'✶ PERISTIWA ALAM')});
      S.g.forEach(a=>{if(a.lat!=null)add(Object.assign({k:'gdacs'},a),'tri',GDC[a.level]||GDC.GREEN,a.level==='RED'?22:a.level==='ORANGE'?19:15,'▲ GDACS')});
      S.q.forEach(q=>add(Object.assign({k:'eq'},q),'ring',QKC(q),Math.round(16+Math.max(0,q.mag-5.5)*7),'◎ GEMPA'));
      row.count(S.q.length+S.g.length+S.e.length);ctx.rr()}
    function load(force){if(!row.on()||!ctx.alive())return;
      T.api('geo/overview',null,{bg:true,force:!!force}).then(d=>{if(!ctx.alive())return;S.q=d.quakes||[];draw()}).catch(()=>{});
      T.api('geo/hazard',null,{bg:true,force:!!force}).then(d=>{if(!ctx.alive())return;S.g=d.gdacs||[];S.e=d.eonet||[];draw()}).catch(()=>{})}
    load(false);ctx.every(120000,()=>load(true));
  },
  inspect(o){
    if(o.k==='eq')return h('div',null,h('div',{class:'ge-big'},h('b',{style:{color:QKC(o)}},'M'+T.fmt(o.mag,1)),h('span',{class:'ge-tag'},o.sev==='CRIT'?'CRITICAL':o.sev==='HIGH'?'HIGH':'GEMPA')),
      kv('LOKASI',o.place),kv('KEDALAMAN',o.depth!=null?T.fmt(o.depth,0)+' km':null),kv('PAGER USGS',o.alert_id),kv('TSUNAMI',o.tsunami?'flag tsunami USGS — cek peringatan resmi':null),kv('WAKTU',ago(o.ts)+' lalu'),
      o.link?h('div',{class:'ge-acts'},h('a',{class:'ge-btn',href:o.link,target:'_blank',rel:'noopener'},'USGS ↗')):null);
    if(o.k==='gdacs')return h('div',null,h('div',{class:'ge-big'},h('b',{style:{color:GDC[o.level]||'#fff'}},'GDACS '+o.level),h('span',{class:'ge-tag'},o.kind||'')),
      kv('PERISTIWA',o.title),kv('NEGARA',o.country),kv('KEPARAHAN',o.sevtext),kv('DIPERBARUI',ago(o.last_ts||o.ts)+' lalu'),
      o.link?h('div',{class:'ge-acts'},h('a',{class:'ge-btn',href:o.link,target:'_blank',rel:'noopener'},'GDACS ↗')):null);
    return h('div',null,h('div',{class:'ge-big'},h('b',{style:{color:EOC[o.cat]||'#fff'}},o.kind||'Peristiwa alam')),kv('PERISTIWA',o.title),kv('BESARAN',o.mag!=null?T.fmt(o.mag,0)+' '+(o.unit||''):null),kv('SUMBER',o.by),kv('WAKTU',ago(o.ts)+' lalu'),
      o.link?h('div',{class:'ge-acts'},h('a',{class:'ge-btn',href:o.link,target:'_blank',rel:'noopener'},'NASA EONET ↗')):null);
  },
  tip(o){if(o.k==='eq')return `<b style="color:${QKC(o)}">GEMPA M${T.fmt(o.mag,1)}</b><br>${T.esc(o.place||'')}<br><span class="mut">USGS · ${ago(o.ts)}</span>`;
    if(o.k==='gdacs')return `<b style="color:${GDC[o.level]||'#fff'}">GDACS ${T.esc(o.level)}</b> · ${T.esc(o.kind||'')}<br>${T.esc(o.title||'')}`;
    return `<b style="color:${EOC[o.cat]||'#fff'}">${T.esc(o.kind||'')}</b><br>${T.esc(o.title||'')}<br><span class="mut">NASA EONET · ${ago(o.ts)}</span>`},
});

// ====================================================================================================== INFRASTRUKTUR (bandara, pelabuhan, choke point)
GE.feeds.push({id:'infra',
  init(ctx){
    const {Cesium,scene}=ctx;const feed=this;
    const S=ctx.infra={};
    S.pp=scene.primitives.add(new Cesium.PointPrimitiveCollection());
    S.bb=scene.primitives.add(new Cesium.BillboardCollection({scene}));
    S.lb=scene.primitives.add(new Cesium.LabelCollection({scene}));
    const row=layerRow(ctx,'infra','INFRASTRUKTUR','#e8d5a3',false,'Bandara & pelabuhan dunia (IMF PortWatch) + choke point pelayaran',on=>{S.pp.show=S.bb.show=S.lb.show=on;if(on)load()});
    S.pp.show=S.bb.show=S.lb.show=row.on();
    let done=false;
    function load(){if(done||!row.on())return;done=true;
      Promise.all([T.api('geo/air_static').catch(()=>({})),T.api('geo/sea_static').catch(()=>({})),T.api('geo/sea',{limit:1},{bg:true}).catch(()=>({}))]).then(([a,s,sea])=>{
        if(!ctx.alive())return;let n=0;
        (a.airports||[]).forEach(x=>{S.pp.add({position:Cesium.Cartesian3.fromDegrees(x[1],x[0],0),pixelSize:4,color:Cesium.Color.fromCssColorString('#e8d5a3'),outlineColor:Cesium.Color.BLACK,outlineWidth:1,
          disableDepthTestDistance:GE.NODEPTH,scaleByDistance:NF(Cesium,1e4,1.6,8e6,0.6),id:{feed,o:{k:'apt',code:x[2],name:x[3],city:x[4],lat:x[0],lon:x[1]},title:'✈ BANDARA'}});
          S.lb.add({position:Cesium.Cartesian3.fromDegrees(x[1],x[0],0),text:x[2],font:'600 10px "IBM Plex Mono",monospace',fillColor:Cesium.Color.fromCssColorString('#e8d5a3'),outlineColor:Cesium.Color.BLACK,
            outlineWidth:3,style:Cesium.LabelStyle.FILL_AND_OUTLINE,pixelOffset:new Cesium.Cartesian2(7,-6),horizontalOrigin:Cesium.HorizontalOrigin.LEFT,
            distanceDisplayCondition:new Cesium.DistanceDisplayCondition(0,4e5),disableDepthTestDistance:GE.NODEPTH});n++});
        (s.ports||[]).forEach(p=>{S.pp.add({position:Cesium.Cartesian3.fromDegrees(p[1],p[0],0),pixelSize:3.5,color:Cesium.Color.fromCssColorString('#4cc9f0'),outlineColor:Cesium.Color.BLACK,outlineWidth:1,
          disableDepthTestDistance:GE.NODEPTH,scaleByDistance:NF(Cesium,1e4,1.6,8e6,0.6),id:{feed,o:{k:'port',name:p[2],country:p[3],d7:p[4],chg:p[5],lat:p[0],lon:p[1]},title:'⚓ PELABUHAN'}});n++});
        ((sea&&sea.chokepoints)||[]).forEach(c=>{S.bb.add({position:Cesium.Cartesian3.fromDegrees(c.lon,c.lat,0),image:GE.icon('diamond','#f5b544',32),width:16,height:16,
          disableDepthTestDistance:GE.NODEPTH,id:{feed,o:Object.assign({k:'choke'},c),title:'◆ CHOKE POINT'}});n++});
        row.count(n);ctx.rr()})}
    load();
  },
  inspect(o){
    if(o.k==='apt')return h('div',null,h('div',{class:'ge-big'},h('b',null,o.code),h('span',{class:'ge-tag'},'BANDARA')),kv('NAMA',o.name),kv('KOTA',o.city),kv('KOORDINAT',T.fmt(o.lat,3)+', '+T.fmt(o.lon,3)));
    if(o.k==='port')return h('div',null,h('div',{class:'ge-big'},h('b',null,o.name),h('span',{class:'ge-tag'},'PELABUHAN')),kv('NEGARA',o.country),kv('KUNJUNGAN KAPAL',o.d7==null?null:T.fmt(o.d7,1)+' /hari (7 hari)'),
      kv('PERUBAHAN',o.chg==null?null:T.sgn(o.chg,0)+'% vs 28 hari'),h('div',{class:'ge-note'},'IMF PortWatch'));
    return h('div',null,h('div',{class:'ge-big'},h('b',null,o.name),h('span',{class:'ge-tag'},o.level||'')),kv('PENYEBUTAN',o.mentions!=null?T.fmt(o.mentions,0):null),
      kv('TRANSIT/HARI',o.pw?T.fmt(o.pw.transits,0):null),kv('7H vs 30H',o.pw&&o.pw.chg_pct!=null?T.sgn(o.pw.chg_pct,0)+'%':null));
  },
  tip(o){return o.k==='apt'?`<b>${T.esc(o.code)}</b> · ${T.esc(o.name||'')}`:o.k==='port'?`<b>${T.esc(o.name||'')}</b> · pelabuhan`:`<b>${T.esc(o.name||'')}</b> · choke point ${T.esc(o.level||'')}`},
});

// ====================================================================================================== RADAR HUJAN (RainViewer, gratis tanpa key)
GE.feeds.push({id:'radar',
  init(ctx){
    const {Cesium}=ctx;
    const S=ctx.radar={ly:null,path:''};
    const row=layerRow(ctx,'radar','RADAR HUJAN','#4d8dff',false,'Radar presipitasi terbaru (RainViewer, gratis) — diperbarui tiap 10 menit',on=>{if(on)load();else off()});
    function off(){if(S.ly){ctx.removeLayer(S.ly);S.ly=null;S.path=''}ctx.rr()}
    function load(){if(!row.on()||!ctx.alive())return;
      fetch('https://api.rainviewer.com/public/weather-maps.json').then(r=>r.json()).then(j=>{if(!ctx.alive()||!row.on())return;
        const fr=((j.radar||{}).past||[]).slice(-1)[0];if(!fr||!j.host)return;if(fr.path===S.path)return;
        const p=new Cesium.UrlTemplateImageryProvider({url:j.host+fr.path+'/256/{z}/{x}/{y}/2/1_1.png',maximumLevel:7,credit:new Cesium.Credit('Radar © RainViewer',true),enablePickFeatures:false});
        const old=S.ly;S.ly=ctx.addLayer(p);S.ly.alpha=0.62;S.path=fr.path;if(old)ctx.removeLayer(old);
        ctx.setStat('radar','RADAR HUJAN: '+new Date(fr.time*1000).toISOString().slice(11,16)+' UTC');ctx.rr()}).catch(()=>ctx.setStat('radar','RADAR HUJAN: sumber tidak menjawab'))}
    if(row.on())load();ctx.every(600000,load);
  },
});
})();
