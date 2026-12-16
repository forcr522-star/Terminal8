(function(){
const h=T.h;
const SEVC={CRITICAL:'#ff5c78',HIGH:'#f97316',ACTIVE:'#3b82f6'};
const LVC={CRITICAL:'#ff5c78',HIGH:'#f97316',ELEVATED:'#f5b544',NORMAL:'#2fe0a5'};
const RISKC={CRITICAL:['#ff5c78',.62],HIGH:['#f97316',.55],ELEVATED:['#f5b544',.45],LOW:['#2fe0a5',.28]};
const QKC=q=>q.sev==='CRIT'?'#ff5c78':q.sev==='HIGH'?'#f97316':'#b197fc';   // gempa USGS: CRIT / HIGH / di bawah ambang hotspot
const D2R=Math.PI/180;
const GDC={RED:'#ff5c78',ORANGE:'#f97316',GREEN:'#2fe0a5'},GDR={RED:2,ORANGE:1,GREEN:0};          // peringatan GDACS
const EOC={wildfires:'#ff8a4c',severeStorms:'#46d9ff',volcanoes:'#ff5c78',floods:'#4d8dff',seaLakeIce:'#c9e8ff',snow:'#e6f0ff',dustHaze:'#d9b26a',
  landslides:'#b08968',drought:'#e8c06a',tempExtremes:'#ffb86b',waterColor:'#4fd1c5',manmade:'#c8ccd6'};                 // kategori NASA EONET
const PZC={'TIDAK ADA DATA':'#6b7685',NORMAL:'#2fe0a5',RAMAI:'#f5b544',LONJAKAN:'#f97316',EKSTREM:'#ff5c78'};       // Pentagon Pizza Index
const IOC={BERAT:'#ff5c78',SEDANG:'#f97316',RINGAN:'#f5b544'};                                                       // internet padam (IODA)
const FAC={CLS:'#ff5c78',GS:'#f97316',GDP:'#f5b544',DLY:'#e8d5a3'};                                                  // status bandara FAA
const SWC={TENANG:'#2fe0a5',WASPADA:'#f5b544',TINGGI:'#f97316',PARAH:'#ff5c78'};                                     // cuaca antariksa
const CAMC={cctv:'#46d9ff',yt:'#ff4d6d',windy:'#2fe0a5',link:'#e8d5a3'};                                             // kamera di globe
const CAMN={cctv:'CCTV RESMI',yt:'LIVE CAM · YouTube',windy:'WEBCAM WINDY',link:'TAUTAN WEBCAM · OSM'};
const CAMK=1.9;                                   // zoom minimal globe GEO untuk menampilkan kamera di area terlihat
// ====================================================================================================================
// GLOBE 4 LAYER (Risk · Maritime · Airplane · Cyber) — komponen bersama: menu GEOPOLITICAL RISK dan DASHBOARD.
//   T.geoGlobe(box,{mem, compact, cams, merged, zoneHint, onData(id,d,api), onLayer(id), onLoading(id), onError(id,e), onCam(id,obj), onZone(z)})
//     -> {gl, stat, cache, extra, id, on, merged, load(id)}
//   mem: kunci memori pilihan layer (tiap tempat bisa punya pilihan sendiri); compact: legenda ringkas untuk panel kecil.
//   cams (opsional; tidak lagi dipakai menu GEO — CCTV pindah ke peta GOD EYES): layer RISK + globe diperbesar -> kamera publik di
//   area yang terlihat (CCTV resmi, webcam YouTube katalog, Windy bila ada kunci gratis, tautan webcam OSM); klik -> opts.onCam.
//   Layer RISK juga memuat data BENCANA ALAM (dulu layer HAZARD terpisah): peringatan GDACS (segitiga), peristiwa alam
//   NASA EONET (bintang), gempa USGS; feed menu GEO: kartu BENCANA ALAM (+ cuaca antariksa NOAA SWPC).
//   merged (menu GEO · GLOBAL RISK): KEEMPAT layer digambar bersamaan di satu globe (warna negara = risiko), tombol layer
//   menjadi saklar tampil/sembunyi (minimal satu tetap tampil); DASHBOARD tetap memakai satu layer per waktu.
// ====================================================================================================================
const SHIPC={tanker:'#f5b544',cargo:'#46d9ff',passenger:'#2fe0a5',fishing:'#b197fc',tug:'#9aa3b8',service:'#9aa3b8',other:'#6b7685'};
const ROLEC={BOMBER:'#ff5c78',ISR:'#b197fc',TANKER:'#46d9ff',FIGHTER:'#ff9f6b',TRANSPORT:'#e8d5a3',HELICOPTER:'#2fe0a5',TRAINER:'#8a93a6',OTHER:'#c8ccd6'};
const ROLE_ORDER=['BOMBER','ISR','TANKER','FIGHTER','TRANSPORT','HELICOPTER','TRAINER','OTHER'];
const CYC='#d65cff';
const SVG=p=>`<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;
const LAYERS=[
  {id:'risk',label:'Risk',ep:'geo/overview',every:120e3,ic:SVG('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>')},
  {id:'sea',label:'Maritime',ep:'geo/sea',params:{limit:4000},every:30e3,ic:SVG('<path d="M3 16l2 4h14l2-4z"/><path d="M6 16V9h12v7"/><path d="M12 3v6M9 6h6"/>')},
  {id:'air',label:'Airplane',ep:'geo/air',every:60e3,ic:SVG('<path d="M12 2.5l1.6 6 6.9 4v1.8l-6.9-2.1-.4 5 2.3 1.7v1.5L12 19.3l-3.5 1.1v-1.5l2.3-1.7-.4-5-6.9 2.1V12.5l6.9-4z"/>')},
  {id:'cyber',label:'Cyber',ep:'geo/cyber',every:120e3,ic:SVG('<path d="M12 3l7 3v5c0 5-3 8.3-7 10-4-1.7-7-5-7-10V6z"/><path d="M9 12l2 2 4-4"/>')},
];
const ago=ts=>ts?T.ago(ts):'—';
const ft=v=>v==null?'—':v===0?'darat':T.fmt(v,0)+' ft';
T.geoGlobe=function(box,opts={}){
    const G=T.mem(opts.mem||'geo.layer',{id:'risk'});
    if(!LAYERS.some(L=>L.id===G.id))G.id='risk';                     // layer yang sudah dihapus (mis. HAZARD) -> RISK
    const MG=!!opts.merged;                                          // GLOBAL RISK: semua layer sekaligus
    const ON=MG?T.mem((opts.mem||'geo.layer')+'.on',{risk:true,sea:true,air:true,cyber:true}):null;
    const shown=id=>MG?!!ON[id]:G.id===id;                          // layer ini sedang digambar di globe?
    const ZH=opts.zoneHint||'klik = webcam zona ini';
    const cache={},stamp={},stat={};
    const UP='#2fe0a5',DN='#ff5c78',FLAT='#46d9ff';
    const chgCol=v=>v==null?'rgba(76,201,240,.5)':v>=10?UP:v<=-10?DN:'rgba(76,201,240,.85)';
    // peringatan bencana GDACS oranye/merah yang mengenai negara ini (tooltip negara di layer RISK; dulu negara diwarnai di layer HAZARD)
    const hzCountry=n=>{const a=((extra.hz||{}).gdacs||[]).filter(x=>x.level!=='GREEN'&&String(x.country||'').split(/\s*,\s*/).includes(n));
      return a.slice(0,3).map(x=>`<br><span style="color:${GDC[x.level]}">▲ GDACS ${x.level}</span> · ${T.esc(x.kind)}`).join('')};
    // GLOBAL RISK: tooltip negara memuat semua layer yang tampil (risiko + kapal + pesawat militer + siber)
    const countryAll=o=>{
      const out=[`<b>${T.esc(o)}</b>`];
      if(ON.risk){const r=((cache.risk||{}).risk||{})[o];
        out.push((r?`Risk: <b style="color:${(RISKC[r.level]||RISKC.LOW)[0]}">${r.level}</b> · skor ${r.score} · ${r.events} event${r.critical?' ('+r.critical+' critical)':''}${r.top?'<br>'+T.esc(r.top.title).slice(0,110):''}`
          :'<span class="mut">tidak ada sinyal risiko</span>')+hzCountry(o))}
      if(ON.sea){const c=((stat.sea||{}).countries||{})[o];if(c)out.push(`<span style="color:${SHIPC.tanker}">MARITIM</span> ${T.fmt(c.d7,1)} kunjungan kapal/hari${c.chg==null?'':' · <span class="'+T.cls(c.chg)+'">'+T.sgn(c.chg,1)+'% vs 28 hari</span>'}`)}
      if(ON.air){const c=((cache.air||{}).countries||{})[o];if(c)out.push(`<span style="color:#46d9ff">UDARA</span> ${c.count} pesawat militer · <span class="mut">${Object.entries(c.roles||{}).map(([r,n])=>r.toLowerCase()+' '+n).join(' · ')}</span>`)}
      if(ON.cyber){const c=((cache.cyber||{}).countries||{})[o];if(c)out.push(`<span style="color:${CYC}">SIBER</span> ${c.victims} korban ransomware (${c.d7} dalam 7 hari)${c.press?' · <span style="color:#ffb86b">'+c.press+' diberitakan</span>':''}`)}
      return out.join('<br>');
    };
    const tipHtml=(kind,o)=>{
      const d=cache.risk||{},risk=d.risk||{};
      if(kind==='country'){
        if(MG)return countryAll(o);
        if(G.id==='cyber'){const c=((cache.cyber||{}).countries||{})[o];return c?`<b>${T.esc(o)}</b><br><span style="color:${CYC}">${c.victims} korban ransomware</span> (${c.d7} dalam 7 hari)${c.press?' · <span style="color:#ffb86b">'+c.press+' diberitakan</span>':''}<br><span class="mut">kelompok: ${T.esc(c.groups.join(', ')||'—')}</span>`:`<b>${T.esc(o)}</b><br><span class="mut">tidak ada korban di daftar ${(cache.cyber||{}).window_days||45} hari</span>`}
        if(G.id==='sea'){const c=((stat.sea||{}).countries||{})[o];return c?`<b>${T.esc(o)}</b><br>${T.fmt(c.d7,1)} kunjungan kapal/hari (7 hari)${c.chg==null?'':' · <span class="'+T.cls(c.chg)+'">'+T.sgn(c.chg,1)+'% vs 28 hari</span>'}<br><span class="mut">IMF PortWatch · data s/d ${T.esc((stat.sea||{}).activity_date||'')}</span>`:`<b>${T.esc(o)}</b><br><span class="mut">tidak ada pelabuhan PortWatch</span>`}
        if(G.id==='air'){const c=((cache.air||{}).countries||{})[o];return c?`<b>${T.esc(o)}</b><br>${c.count} pesawat militer di wilayah udaranya sekarang<br><span class="mut">${Object.entries(c.roles).map(([r,n])=>r.toLowerCase()+' '+n).join(' · ')}</span>`:`<b>${T.esc(o)}</b><br><span class="mut">tidak ada pesawat militer ber-ADS-B terlacak</span>`}
        const r=risk[o],hzc=hzCountry(o);if(!r)return `<b>${T.esc(o)}</b><br><span class="mut">tidak ada sinyal risiko</span>${hzc}`;
        return `<b>${T.esc(o)}</b><br>Risk: <b style="color:${(RISKC[r.level]||RISKC.LOW)[0]}">${r.level}</b> · skor ${r.score} · ${r.events} event${r.critical?' ('+r.critical+' critical)':''}${r.top?'<br>'+T.esc(r.top.title).slice(0,110):''}${hzc}`}
      if(kind==='event')return `<b style="color:${SEVC[o.sev]||'#fff'}">${o.sev}</b> · ${T.esc(o.place||'')}<br>${T.esc(o.title)}<br><span class="mut">${T.esc(o.source||'')} · ${ago(o.ts)}</span>`;
      if(kind==='hot')return `<b>${T.esc(o.name)}</b><br>GDELT · ${T.esc(o.kind)} · ${o.count} event · ${o.mentions} penyebutan (24 jam)`;
      if(kind==='choke')return `<b>${T.esc(o.name)}</b><br>${o.level} · ${o.mentions} mentions${o.vessels?' · '+o.vessels+' vessels':''}${o.pw?'<br>'+T.fmt(o.pw.transits,0)+' transits/day ('+(o.pw.chg_pct==null?'—':T.sgn(o.pw.chg_pct,0)+'% 7d vs 30d')+')':''}`;
      if(kind==='port')return `${T.esc(o.name)}<br>${T.fmt(o.latest,0)} transits/day (${o.chg_pct==null?'—':T.sgn(o.chg_pct,0)+'% 7d vs 30d'})`;
      if(kind==='ship')return `<b>${T.esc(o[5]||'(tanpa nama)')}</b> · <span style="color:${SHIPC[o[4]]||'#fff'}">${T.esc(o[4])}</span><br>${T.fmt(o[3],1)} kn · arah ${o[2]}° · MMSI ${o[6]}`;
      if(kind==='inc')return `<b style="color:${SEVC[o.sev]||'#fff'}">${o.sev}</b> · ${T.esc(o.place||'')}<br>${T.esc(o.title)}<br><span class="mut">${T.esc(o.source||'')} · ${ago(o.ts)}</span>`;
      if(kind==='air')return `<b>${T.esc(o.cs||o.reg||o.hex)}</b> · ${T.esc(o.type||'?')} · <span style="color:${ROLEC[o.role]}">${o.role}</span>${o.emergency?' · <b class="dn">SQUAWK '+o.sqk+'</b>':''}<br>${ft(o.alt)} · ${o.gs==null?'—':T.fmt(o.gs,0)+' kt'} · arah ${o.trk==null?'—':T.fmt(o.trk,0)+'°'}<br><span class="mut">reg ${T.esc(o.reg||'—')} · posisi ${T.fmt(o.seen,0)} dtk sebelum pengambilan</span>`;
      if(kind==='cyc'){const vs=o.items.slice(0,4).map(v=>`${T.esc(v.victim)} <span class="mut">· ${T.esc(v.group)} · ${ago(v.ts)}</span>`).join('<br>');return `<b>${T.esc(o.name)}</b> · <span style="color:${CYC}">${o.items.length} korban ransomware</span><br>${vs}`}
      if(kind==='cnews')return `<b style="color:${CYC}">BERITA SIBER</b> · ${T.esc(o.place||'')}<br>${T.esc(o.title)}<br><span class="mut">${T.esc(o.source||'')} · ${ago(o.ts)} · lokasi dari judul</span>`;
      if(kind==='wport')return `<b>${T.esc(o[2])}</b> · ${T.esc(o[3])}<br>${o[4]==null?'—':T.fmt(o[4],1)+' kunjungan kapal/hari'} (7 hari)${o[5]==null?'':' · <span class="'+T.cls(o[5])+'">'+T.sgn(o[5],0)+'% vs 28 hari</span>'}<br><span class="mut">${T.esc(o[6]||'')} · ${T.fmt(o[7],0)} kapal/tahun · IMF PortWatch</span>`;
      if(kind==='pwcp')return `<b>${T.esc(o.name)}</b><br>${T.fmt(o.latest,0)} transit/hari · rata-rata 7h ${T.fmt(o.avg7,0)} vs 30h ${T.fmt(o.avg30,0)} (<span class="${T.cls(o.chg_pct)}">${T.sgn(o.chg_pct,0)}%</span>)<br><span class="mut">tanker ${o.tanker} · kargo ${o.cargo} · ${T.esc(o.date||'')}</span>`;
      if(kind==='apt')return `<b>${T.esc(o[2])}</b> · ${T.esc(o[3])}<br><span class="mut">${T.esc(o[4])}</span>`;
      if(kind==='hz'){const top=(o.drivers&&o.drivers[0]&&o.drivers[0].title)||(o.shocks&&o.shocks[0]&&o.shocks[0].title)||'';
        return `<b style="color:${LVC[o.level]||'#fff'}">HOTSPOT PASAR · ${o.level} ${T.fmt(o.score,0)}</b><br>${T.esc(o.name)}${o.trending?' · <b class="dn">▲ TREN</b>':''}`
          +(top?`<br>${T.esc(top).slice(0,110)}`:'')+`<br><span class="mut">${o.n24} berita 24 jam · ${ZH}</span>`}
      if(kind==='eq'){const sv=o.sev?`<b style="color:${QKC(o)}">${o.sev==='CRIT'?'CRITICAL':'HIGH'}</b> · `:'';
        return `${sv}<b>GEMPA M${T.fmt(o.mag,1)}</b>${o.depth!=null?' · kedalaman '+T.fmt(o.depth,0)+' km':''}<br>${T.esc(o.place||'')}`
          +(o.alert_id?`<br>PAGER USGS: <b>${T.esc(o.alert_id)}</b> (perkiraan korban & kerugian)`:'')+(o.tsunami?'<br><span class="dn">flag tsunami USGS · cek peringatan resmi</span>':'')
          +`<br><span class="mut">USGS · ${ago(o.ts)}${o.zone?' · '+ZH:''}</span>`}
      if(kind==='anews')return `<b style="color:${SEVC[o.sev]||'#fff'}">${o.sev}</b> · ${T.esc(o.place||'')}<br>${T.esc(o.title)}<br><span class="mut">${T.esc(o.source||'')} · ${ago(o.ts)} · lokasi dari judul</span>`;
      if(kind==='vic')return `<b>${T.esc(o.victim)}</b><br><span style="color:${CYC}">${T.esc(o.group)}</span> · ${T.esc(o.country||'')}${o.sector?' · '+T.esc(o.sector):''}<br><span class="mut">diumumkan ${ago(o.ts)} · titik = negara (posisi di dalam negara acak)</span>`;
      if(kind==='press'){return `<b style="color:#ffb86b">${o.items.length} serangan diberitakan</b> · ${T.esc(o.country)}<br>`+o.items.slice(0,4).map(a=>`${T.esc(a.title).slice(0,90)} <span class="mut">· ${ago(a.ts)}</span>`).join('<br>')}
      if(kind==='gdacs')return `<b style="color:${GDC[o.level]||'#fff'}">GDACS ${T.esc(o.level)}</b> · ${T.esc(o.kind)}<br>${T.esc(o.title)}${o.country?'<br>'+T.esc(o.country):''}`
        +(o.sevtext?`<br><span class="mut">${T.esc(o.sevtext)}</span>`:'')+`<br><span class="mut">GDACS (PBB & Komisi Eropa) · ${ago(o.last_ts||o.ts)}${o.zone?' · '+ZH:''}</span>`;
      if(kind==='eonet')return `<b style="color:${EOC[o.cat]||'#fff'}">${T.esc(o.kind)}</b>${o.mag!=null?' · '+T.fmt(o.mag,0)+' '+T.esc(o.unit||''):''}<br>${T.esc(o.title)}<br><span class="mut">NASA EONET${o.by?' · '+T.esc(o.by):''} · ${ago(o.ts)}</span>`;
      if(kind==='pizza'){const tg=T.pizzaTag(o);return `<b style="color:${tg.color}">PENTAGON PIZZA INDEX · ${T.esc(tg.text)}</b>`
        +(o.index!=null?`<br>keramaian gerai ${T.fmt(o.index,2)}× biasa · ${o.n_spike||0} dari ${o.n_valid||0} gerai melonjak`
          :o.doughcon!=null?`<br>level resmi PizzINT (5 = normal) · ${o.open_now||0}/${o.n||0} gerai buka${o.usual_now!=null?' · keramaian normal jam ini '+o.usual_now+'%':''}`
          :'<br>data keramaian gerai tidak tersedia')
        +`<br>hipotesis lembur: <b>${T.esc(o.hypothesis||'—')}</b> · ${T.esc(o.et||'')}${o.overtime?' (jam lembur)':''}<br><span class="mut">PizzINT · konteks OSINT, bukan bukti & bukan sinyal</span>`}
      if(kind==='ioda')return `<b style="color:${IOC[o.level]||'#fff'}">INTERNET ${o.level==='BERAT'?'PADAM BERAT':o.level==='SEDANG'?'GANGGUAN SEDANG':'GANGGUAN RINGAN'}</b><br>${T.esc(o.name)} · ${o.events} kejadian (24 jam)<br><span class="mut">IODA (Georgia Tech) · skor ${T.fmt(o.score,0)} · titik = ibu kota</span>`;
      if(kind==='faa')return `<b style="color:${FAC[o.kind]||'#fff'}">${T.esc(o.label)}</b> · ${T.esc(o.arpt)}<br>${T.esc(o.reason||'')}`+(o.avg!=null?`<br>rata-rata ${o.avg} mnt${o.max!=null?' · maks '+o.max+' mnt':''}`:'')+(o.end?`<br><span class="mut">sampai ${T.esc(o.end)}</span>`:'')+'<br><span class="mut">FAA NAS Status</span>';
      if(kind==='cam')return `<b style="color:${CAMC[o.kind]||'#fff'}">${CAMN[o.kind]||'KAMERA'}</b><br>${T.esc(o.name)}${o.country?' · '+T.esc(o.country):''}<br><span class="mut">${T.esc(o.srcname||'')}`
        +(o.kind==='cctv'?' · gambar diperbarui ±'+(o.every||60)+' dtk':'')+`<br>${o.kind==='link'?'klik = buka halaman pemilik webcam (tab baru)':'klik = tampilkan di Live Cam (dipin)'}</span>`;
      if(kind==='ccl')return `<b>${T.fmt(o.n,0)} kamera</b> di sekitar sini<br><span class="mut">${T.esc((o.srcs||[]).map(s=>s==='yt'?'YouTube':s.toUpperCase()).join(' · '))} · klik = perbesar</span>`;
      return '';
    };
    // klik penanda zona HOTSPOT -> opts.onZone (dashboard: dinding webcam ke zona itu; GEO GLOBAL RISK: GOD EYES di zona itu;
    // tanpa onZone: menu LIVE)
    // (gempa USGS di dalam zona hotspot: sama, ke zona itu)
    const gen0=T.gen;
    const gl=T.globe(box,{tip:tipHtml,maxK:opts.cams?40:9,autoMaxK:opts.cams?CAMK:null,onView:opts.cams?v=>camView(v):null,onPick:(k,o)=>{if(!o)return;
      if(k==='cam'){camPick(o);return}
      if(k==='ccl'){gl.focus(o.lon,o.lat,Math.min(40,Math.max(gl.k*2.4,CAMK*1.6)));return}
      const z=k==='hz'?o:(k==='eq'||k==='gdacs')&&o.zone?((T.hot&&T.hot.zone(o.zone))||{id:o.zone}):null;
      if(!z)return;if(opts.onZone)opts.onZone(z);else location.hash='#live/'+z.id}});
    const extra={},exTs={};
    const api={gl,stat,cache,extra,get id(){return MG?'all':G.id},on:ON,merged:MG,load:id=>load(id,!!cache[id])};
    // ---- pemilih layer (di atas globe)
    const bar=h('div',{class:'gl-layers'+(MG?' gl-multi':''),role:MG?'group':'tablist','aria-label':MG?'Layer yang tampil di globe':null});
    const live=h('span',{class:'gl-live'});
    LAYERS.forEach(L=>bar.append(h('button',{class:'gl-lb','data-id':L.id,role:MG?null:'tab',title:MG?'Tampilkan / sembunyikan layer '+L.label:L.label,html:L.ic+'<span>'+L.label+'</span><em></em>',
      onclick:()=>{if(MG){toggleLayer(L.id);return}if(G.id!==L.id){G.id=L.id;show()}}})));
    box.append(bar,live);
    const setCount=(id,n)=>{const b=bar.querySelector(`[data-id="${id}"] em`);if(b)b.textContent=n==null?'':T.fmt(n,0)};
    // ---- scene per layer
    function sceneOf(id,d){
      if(id==='risk'){const risk=d.risk||{},countries={},labels=[];
        Object.entries(risk).sort((a,b)=>b[1].score-a[1].score).forEach(([n,r])=>{const c=RISKC[r.level];if(c)countries[n]=c;labels.push({name:n,level:r.level==='CRITICAL'?0:r.level==='HIGH'?1:2})});
        const pts=[];
        (d.hotspots||[]).forEach(p=>pts.push({lon:p.lon,lat:p.lat,shape:'glow',color:'rgba(245,158,11,.45)',r:5+Math.sqrt(p.count||1)*2.2,kind:'hot',obj:p,prio:-2}));
        (d.portwatch||[]).forEach(p=>{if(p.lat!=null)pts.push({lon:p.lon,lat:p.lat,color:'rgba(34,211,238,.75)',r:2.2,kind:'port',obj:p})});
        // BENCANA ALAM (dulu layer HAZARD): peristiwa alam NASA EONET (bintang, warna = kategori) + peringatan GDACS
        // (segitiga, warna = level, MERAH berdenyut). Data /api/geo/hazard (extra.hz, disegarkan tiap 5 menit)
        const hzd=extra.hz||{};
        (hzd.eonet||[]).forEach(e=>{if(e.lat!=null)pts.push({lon:e.lon,lat:e.lat,shape:'star',r:3.6,color:EOC[e.cat]||'#c8ccd6',kind:'eonet',obj:e,prio:0})});
        (hzd.gdacs||[]).forEach(a=>{if(a.lat!=null)pts.push({lon:a.lon,lat:a.lat,shape:'tri',r:a.level==='RED'?5:a.level==='ORANGE'?4.4:3.2,color:GDC[a.level]||GDC.GREEN,
          pulse:a.level==='RED',kind:'gdacs',obj:a,prio:(GDR[a.level]||0)+1})});
        (d.chokepoints||[]).forEach(c=>pts.push({lon:c.lon,lat:c.lat,shape:'diamond',color:LVC[c.level]||'#f5b544',kind:'choke',obj:c,prio:2}));
        (d.events||[]).forEach(e=>{if(e.lat!=null)pts.push({lon:e.lon,lat:e.lat,color:SEVC[e.sev]||'#3b82f6',r:e.sev==='CRITICAL'?4.5:3.4,pulse:e.sev==='CRITICAL',stroke:1,kind:'event',obj:e,prio:1})});
        // zona HOTSPOT pasar (indeks yang sama dengan webcam AUTO): cincin berwarna level, berdenyut bila HIGH / CRITICAL
        (((T.hot&&T.hot.get().rank)||[]).filter(z=>z.score>=15)).forEach(z=>pts.push({lon:z.lon,lat:z.lat,shape:'ring',color:LVC[z.level]||'#f5b544',
          r:z.level==='CRITICAL'?9:z.level==='HIGH'?8:6.5,pulse:z.level!=='ELEVATED',kind:'hz',obj:z,prio:3}));
        // gempa signifikan USGS (M5.5+, 24 jam): ukuran menurut magnitudo
        (d.quakes||[]).forEach(q=>pts.push({lon:q.lon,lat:q.lat,shape:'quake',color:QKC(q),r:2.2+Math.max(0,q.mag-5.5)*1.6,pulse:q.sev==='CRIT',kind:'eq',obj:q,prio:2}));
        // Pentagon Pizza Index (konteks OSINT "lembur?"): belah ketupat di Arlington, berdenyut bila LONJAKAN / EKSTREM
        const pz=extra.pizza;
        if(pz&&pz.lat!=null){const c=T.pizzaTag(pz).color;
          if(pz.level==='LONJAKAN'||pz.level==='EKSTREM')pts.push({lon:pz.lon,lat:pz.lat,color:c,r:3.6,pulse:true,stroke:1,prio:-9});
          pts.push({lon:pz.lon,lat:pz.lat,shape:'diamond',r:4.2,color:c,kind:'pizza',obj:pz,prio:3})}
        pts.push(...camPts());
        return {countries,labels,points:pts,pulse:pts.some(p=>p.pulse)}}
      if(id==='sea'){const st=stat.sea||{},pts=[],countries={},labels=[],lines=[];
        // negara: perubahan kunjungan kapal 7 hari vs 28 hari (hijau naik, merah turun)
        Object.entries(st.countries||{}).forEach(([n,c])=>{if(c.chg==null)return;countries[n]=[Math.abs(c.chg)<5?FLAT:c.chg>0?UP:DN,Math.min(.55,.14+Math.abs(c.chg)/60)]});
        Object.entries(st.countries||{}).filter(([,c])=>c.chg!=null&&c.d7>=5).sort((a,b)=>Math.abs(b[1].chg)-Math.abs(a[1].chg)).slice(0,14)
          .forEach(([n,c],i)=>labels.push({name:n,level:i<4?0:i<9?1:2,text:n+' '+T.sgn(c.chg,0)+'%'}));
        if(st.routes)lines.push({geo:st.routes,color:'rgba(76,201,240,.30)',width:.8});
        (st.ports||[]).forEach(p=>pts.push({lat:p[0],lon:p[1],color:chgCol(p[5]),r:1.1+Math.min(3.2,Math.sqrt(p[4]||0)*.42),kind:'wport',obj:p,prio:-1}));
        (st.pw_chokepoints||[]).forEach(c=>pts.push({lon:c.lon,lat:c.lat,shape:'diamond',r:3.4,color:c.chg_pct==null?'#9aa3b8':c.chg_pct<=-10?DN:c.chg_pct>=10?UP:'#e8d5a3',kind:'pwcp',obj:c,prio:2}));
        (d.vessels||[]).forEach(v=>pts.push({lat:v[0],lon:v[1],heading:v[2],shape:'ship',color:SHIPC[v[4]]||SHIPC.other,kind:'ship',obj:v,prio:0}));
        (d.chokepoints||[]).forEach(c=>pts.push({lon:c.lon,lat:c.lat,shape:'diamond',r:5,color:LVC[c.level]||'#f5b544',kind:'choke',obj:c,prio:3}));
        (d.incidents||[]).forEach(e=>{if(e.lat!=null)pts.push({lon:e.lon,lat:e.lat,color:SEVC[e.sev]||'#3b82f6',r:4,pulse:e.sev==='CRITICAL',stroke:1,kind:'inc',obj:e,prio:2})});
        return {countries,labels,lines,points:pts,pulse:pts.some(p=>p.pulse)}}
      if(id==='air'){const st=stat.air||{},countries={},labels=[],pts=[];
        // bandara dunia (titik kecil) -> peta penerbangan; negara diwarnai menurut jumlah pesawat militer di wilayah udaranya
        (st.airports||[]).forEach(a=>pts.push({lat:a[0],lon:a[1],color:'rgba(232,213,163,.42)',r:1.05,kind:'apt',obj:a,prio:-3}));
        Object.entries(d.countries||{}).sort((a,b)=>b[1].count-a[1].count).forEach(([n,c],i)=>{countries[n]=['#46d9ff',Math.min(.6,.18+c.count*.035)];labels.push({name:n,level:i<4?0:i<9?1:2,text:n+' · '+c.count})});
        (d.news||[]).forEach(n=>{if(n.lat!=null)pts.push({lon:n.lon,lat:n.lat,color:n.sev==='CRITICAL'?SEVC.CRITICAL:'#ffb86b',r:3.6,pulse:n.sev==='CRITICAL',stroke:1,kind:'anews',obj:n,prio:2})});
        (d.aircraft||[]).forEach(a=>pts.push({lon:a.lon,lat:a.lat,heading:a.trk,shape:'plane',color:a.emergency?'#ff3b4e':ROLEC[a.role]||ROLEC.OTHER,r:a.role==='BOMBER'||a.role==='ISR'||a.role==='TANKER'?1.15:.95,kind:'air',obj:a,prio:a.emergency?3:1}));
        (d.emergencies||[]).forEach(a=>pts.push({lon:a.lon,lat:a.lat,heading:a.trk,shape:'plane',color:'#ff3b4e',r:1.2,pulse:false,kind:'air',obj:a,prio:3},{lon:a.lon,lat:a.lat,color:'#ff3b4e',r:5,pulse:true,stroke:1,prio:-9}));
        ((extra.faa||{}).items||[]).forEach(a=>{if(a.lat!=null)pts.push({lon:a.lon,lat:a.lat,shape:'diamond',r:a.kind==='CLS'||a.kind==='GS'?4.4:3.6,color:FAC[a.kind]||FAC.DLY,kind:'faa',obj:a,prio:2})});
        return {countries,labels,points:pts,pulse:pts.some(p=>p.pulse)}}
      // cyber: peta titik (1 titik = 1 korban ransomware 45 hari, di dalam negaranya), negara berwarna menurut jumlah,
      // serangan yang diberitakan pers per negara, dan berita siber yang lokasinya jelas
      const countries={},labels=[],pts=[],now=Date.now()/1000;
      Object.values(d.countries||{}).sort((a,b)=>b.victims-a.victims).forEach((c,i)=>{const n=c.victims;if(n)countries[c.name]=[CYC,n>=60?.6:n>=15?.45:n>=5?.32:.2];
        labels.push({name:c.name,level:i<4?0:i<10?1:2,text:c.name+' · '+n})});
      (d.victims||[]).forEach(v=>{if(!v.dot)return;const fresh=v.ts&&now-v.ts<86400;
        pts.push({lat:v.dot[0],lon:v.dot[1],color:fresh?'#ff8bff':'rgba(214,92,255,.8)',r:fresh?2.6:1.7,pulse:fresh,kind:'vic',obj:v,prio:fresh?1:0})});
      const byP={};(d.press||[]).forEach(a=>{if(a.lat!=null)(byP[a.country]=byP[a.country]||{country:a.country,lat:a.lat,lon:a.lon,items:[]}).items.push(a)});
      Object.values(byP).forEach(c=>pts.push({lon:c.lon,lat:c.lat,shape:'diamond',r:3+Math.min(3,Math.sqrt(c.items.length)),color:'#ffb86b',kind:'press',obj:c,prio:2}));
      (d.news||[]).forEach(n=>{if(n.lat!=null)pts.push({lon:n.lon,lat:n.lat,color:'#ffd166',r:3.2,stroke:1,kind:'cnews',obj:n,prio:2})});
      ((extra.net||{}).outages||[]).forEach(o=>{if(o.lat!=null)pts.push({lon:o.lon,lat:o.lat,shape:'ring',color:IOC[o.level]||IOC.RINGAN,r:o.level==='BERAT'?7.5:6,pulse:o.level==='BERAT',kind:'ioda',obj:o,prio:2})});
      return {countries,labels,points:pts,pulse:pts.some(p=>p.pulse)};
    }
    // ---- GLOBAL RISK: scene gabungan semua layer yang tampil. Warna & label negara dari layer RISK (bila tampil; selain itu
    //      dari layer pertama yang tampil: siber -> udara -> maritim). Choke point yang sama di RISK & MARITIM digambar sekali;
    //      ±4000 bandara (layer udara) hanya tampil saat globe diperbesar (minK) agar putaran tetap ringan.
    const baseOf=()=>['risk','cyber','air','sea'].find(id=>ON[id]&&cache[id]);
    function mergedScene(){
      const sc={countries:{},labels:[],lines:[],points:[],pulse:false},seen=new Set(),base=baseOf();
      LAYERS.forEach(L=>{const id=L.id;if(!ON[id]||!cache[id])return;const s=sceneOf(id,cache[id]);
        if(id===base){sc.countries=s.countries||{};sc.labels=s.labels||[]}
        (s.lines||[]).forEach(l=>sc.lines.push(l));
        (s.points||[]).forEach(p=>{
          if(p.kind==='choke'&&p.obj&&p.obj.name){if(seen.has(p.obj.name))return;seen.add(p.obj.name)}
          if(p.kind==='apt')p.minK=2.2;
          sc.points.push(p)})});
      sc.pulse=sc.points.some(p=>p.pulse);
      return sc;
    }
    let dT=0;
    function drawAll(now){clearTimeout(dT);const run=()=>{if(T.gen!==gen0)return;gl.setScene(mergedScene());overlaysAll()};if(now)run();else dT=setTimeout(run,60)}
    function showAll(){
      [...bar.children].forEach(b=>{const on=!!ON[b.dataset.id];b.classList.toggle('on',on);b.setAttribute('aria-pressed',String(on))});
      if(opts.onLayer)opts.onLayer('all');
      if(!LAYERS.some(L=>cache[L.id])&&opts.onLoading)opts.onLoading('all');
      drawAll(true);tickLive();
      LAYERS.forEach(L=>{if(ON[L.id])load(L.id,!!cache[L.id])});
    }
    function toggleLayer(id){
      if(ON[id]&&LAYERS.filter(L=>ON[L.id]).length<=1)return;      // minimal satu layer tetap tampil
      ON[id]=!ON[id];showAll();
    }
    // ---- legenda & ringkasan di atas globe
    // legenda utama (kiri atas) bisa dilipat di ponsel: hanya judul yang tampil, ketuk untuk membuka
    let lgdOpen=false;                                               // legenda utama dibuka pengguna -> tetap terbuka saat data diperbarui
    const ovl=(cls,style,html)=>{if(opts.compact&&cls)return null;   // ringkas (dashboard): hanya legenda utama, terlipat
      const e=h('div',{class:'lgd '+(cls||'lgd-col')+(opts.compact&&!cls?' compact':'')+(!cls&&lgdOpen?' open':''),style});e.innerHTML=html;
      if(!cls)e.onclick=()=>{lgdOpen=e.classList.toggle('open')};box.append(e);return e};
    // layar pendek (mis. 1100x600): legenda utama yang menimpa kotak kiri/kanan bawah dilipat ke judulnya (klik = buka)
    function fitLgd(){const L=box.querySelector('.lgd.lgd-col');if(!L||opts.compact)return;L.classList.remove('fold');
      const a=L.getBoundingClientRect();if(!a.height)return;
      if([...box.querySelectorAll('.lgd.lcp,.lgd.lgpr')].some(e=>{const c=e.getBoundingClientRect();return c.height&&a.bottom>c.top-6&&a.right>c.left&&a.left<c.right}))L.classList.add('fold')}
    try{const ro=new ResizeObserver(()=>fitLgd());ro.observe(box);T.timers.push(()=>ro.disconnect())}catch(e){}
    const sw=(c,t,shape)=>`<div><i style="background:${c};${shape==='round'?'border-radius:50%':''}"></i>${t}</div>`;
    // kotak bawah layer RISK: CHOKE POINT ALERT (kiri) + GPR INDEX (kanan)
    function riskBoxes(d){
        ovl('lcp',{left:'8px',bottom:'8px',width:'250px'},'<div class="mut lgh">CHOKE POINT ALERT</div>'+(d.chokepoints||[]).slice(0,4).map(c=>`<div class="lrow"><span style="color:${LVC[c.level]}">${T.esc(c.name)}</span><span class="mut">${c.level}</span></div>`).join('')+(d.threat?`<div class="mut" style="margin-top:6px">THREAT: <span style="color:#ff5c78">CRIT ${d.threat.CRITICAL}</span> · <span style="color:#f97316">HIGH ${d.threat.HIGH}</span> · <span style="color:#3b82f6">ACTIVE ${d.threat.ACTIVE}</span></div>`:''));
        if(d.gpr){const g=d.gpr,age=T.gprAge?T.gprAge(g.asof):null,lv=g.live&&g.live.value!=null?g.live:null;
          ovl('lgpr',{right:'8px',bottom:'8px',width:'230px'},`<div class="mut lgh">GPR INDEX</div><div style="font-size:22px;font-weight:700">${T.fmt(g.latest,0)} <span class="${g.latest>=150?'dn':'warn'}" style="font-size:11px">${T.esc(g.level||'—')}</span>${lv?` <span style="font-size:11px;color:#46d9ff" title="Estimasi realtime dari berita geopolitik 24 jam">LIVE ≈ ${T.fmt(lv.value,0)}</span>`:''}</div>`
            +`<div class="mut" style="font-size:10px">${g.asof?'resmi per '+T.esc(g.asof)+(age!=null?' ('+(age===0?'hari ini':age+' hari lalu')+')':''):'data resmi tidak tersedia'}</div>${T.spark((g.series||[]).slice(-120).map(x=>x.v),210,36,'#3b82f6')}`)}
    }
    // legenda GLOBAL RISK: satu legenda bertingkat untuk semua layer yang tampil (bisa dilipat; dilipat otomatis di layar pendek)
    function overlaysAll(){
      box.querySelectorAll('.lgd').forEach(e=>e.remove());
      const on=LAYERS.filter(L=>ON[L.id]&&cache[L.id]).map(L=>L.id);if(!on.length)return;
      const base=baseOf(),dia=(c,t)=>`<div><i style="background:${c};transform:rotate(45deg);width:8px;height:8px"></i>${t}</div>`;
      let html=`<div class="mut lgh">GLOBAL RISK · ${on.length} LAYER</div>`;
      if(base!=='risk')html+=`<div class="mut" style="margin-bottom:3px">warna negara: ${({cyber:'jumlah korban ransomware',air:'jumlah pesawat militer',sea:'kunjungan kapal 7 hari vs 28 hari'})[base]||'—'}</div>`;
      if(on.includes('risk'))html+='<div class="mut lgs">RISIKO NEGARA</div>'+['CRITICAL','HIGH','ELEVATED','LOW'].map(k=>sw(RISKC[k][0],k)).join('')
        +sw('rgba(245,158,11,.6)','GDELT 24 jam','round')+sw(SEVC.CRITICAL,'event berita','round')
        +'<div class="mut lgs">BENCANA ALAM</div>'
        +`<div>${[GDC.RED,GDC.ORANGE,GDC.GREEN].map(c=>`<i class="lg-tri" style="background:${c}"></i>`).join('')}bencana GDACS</div>`
        +`<div>${['wildfires','severeStorms','volcanoes'].map(k=>`<i class="lg-star" style="background:${EOC[k]}"></i>`).join('')}peristiwa alam NASA</div>`+sw('#b197fc','gempa USGS M5.5+','round');
      if(on.includes('sea'))html+='<div class="mut lgs">MARITIM</div>'+['tanker','cargo','passenger'].map(k=>sw(SHIPC[k],'kapal '+k,'round')).join('')+sw('rgba(76,201,240,.85)','pelabuhan (kapal/hari)','round')+dia('#e8d5a3','choke point');
      if(on.includes('air'))html+='<div class="mut lgs">UDARA MILITER</div><div class="lg-roles">'+ROLE_ORDER.slice(0,6).map(r=>`<span><i style="background:${ROLEC[r]};border-radius:50%"></i>${r.toLowerCase()}</span>`).join('')+'</div>'
        +sw('#ff3b4e','squawk darurat','round')+'<div class="mut">bandara: perbesar globe</div>';
      if(on.includes('cyber'))html+='<div class="mut lgs">SIBER</div>'+sw('rgba(214,92,255,.9)','korban ransomware','round')+dia('#ffb86b','serangan diberitakan')
        +`<div><i style="background:none;border:2px solid ${IOC.BERAT};border-radius:50%;width:6px;height:6px"></i>internet padam (IODA)</div>`;
      ovl('',{left:'8px',top:'52px'},html);
      if(on.includes('risk'))riskBoxes(cache.risk);
      fitLgd();
    }
    function overlays(id,d){
      box.querySelectorAll('.lgd').forEach(e=>e.remove());
      if(id==='risk'){
        ovl('',{left:'8px',top:'52px'},'<div class="mut lgh">COUNTRY RISK</div>'+['CRITICAL','HIGH','ELEVATED','LOW'].map(k=>sw(RISKC[k][0],k)).join('')+'<div class="mut" style="margin-top:3px"><i style="background:#18202c;border:1px solid #2f3b4f"></i>no signal</div><div class="mut" style="margin-top:3px"><i style="background:rgba(245,158,11,.6);border-radius:50%"></i>GDELT 24 jam</div>'
          +`<div class="mut" style="margin-top:3px"><i style="background:${extra.pizza?T.pizzaTag(extra.pizza).color:PZC.NORMAL};transform:rotate(45deg);width:8px;height:8px"></i>Pentagon Pizza Index</div>`
          +'<div class="mut lgs">BENCANA ALAM</div>'
          +`<div>${[GDC.RED,GDC.ORANGE,GDC.GREEN].map(c=>`<i class="lg-tri" style="background:${c}"></i>`).join('')}GDACS merah · oranye · hijau</div>`
          +`<div>${['wildfires','severeStorms'].map(k=>`<i class="lg-star" style="background:${EOC[k]}"></i>`).join('')}kebakaran · badai (NASA)</div>`
          +`<div>${['volcanoes','floods'].map(k=>`<i class="lg-star" style="background:${EOC[k]}"></i>`).join('')}gunung api · banjir (NASA)</div>`+sw('#b197fc','gempa USGS M5.5+','round')
          +(opts.cams?'<div class="mut lgs">LIVE CAM · PERBESAR GLOBE</div>'+[['cctv','CCTV resmi'],['yt','webcam YouTube'],['windy','webcam Windy']].map(([k,t])=>sw(CAMC[k],t)).join('')
            +`<div><i style="background:${CAMC.link};transform:rotate(45deg);width:8px;height:8px"></i>tautan webcam (OSM)</div>`:''));
        riskBoxes(d);
      }else if(id==='sea'){const st=d.status||{},ss=stat.sea||{};
        ovl('',{left:'8px',top:'52px'},'<div class="mut lgh">MARITIME</div>'+sw(UP,'kunjungan kapal naik ≥10%','round')+sw('rgba(76,201,240,.85)','pelabuhan (ukuran = kapal/hari)','round')+sw(DN,'turun ≥10%','round')
          +'<div class="mut" style="margin-top:4px">negara: 7 hari vs 28 hari</div><div style="margin-top:4px"><i style="background:rgba(76,201,240,.5);height:2px;width:14px;vertical-align:3px"></i>rute pelayaran</div>'
          +'<div><i style="background:#e8d5a3;transform:rotate(45deg);width:8px;height:8px"></i>choke point (transit)</div>'+Object.entries(SHIPC).filter(([k])=>['tanker','cargo','passenger'].includes(k)).map(([k,c])=>sw(c,'kapal '+k+(st.kinds&&st.kinds[k]?' · '+st.kinds[k]:''),'round')).join('')+sw(SEVC.CRITICAL,'insiden (berita)','round'));
        ovl('lcp',{left:'8px',bottom:'8px',width:'270px'},`<div class="mut lgh">CAKUPAN</div><div>${T.fmt((ss.ports||[]).length,0)} pelabuhan · ${T.fmt((ss.pw_chokepoints||[]).length,0)} choke point · data s/d ${T.esc(ss.activity_date||'…')}</div><div>${T.fmt(st.vessels,0)} kapal AIS live · ${T.esc(st.coverage||'')}</div>${st.sources&&!st.sources.aisstream_configured?'<div class="mut" style="margin-top:4px">Kapal live global: isi AISSTREAM_API_KEY (gratis, aisstream.io)</div>':''}`);
      }else if(id==='air'){const sa=stat.air||{};
        ovl('',{left:'8px',top:'52px'},'<div class="mut lgh">PESAWAT MILITER</div>'+ROLE_ORDER.map(r=>sw(ROLEC[r],r.toLowerCase()+((d.roles||{})[r]?' · '+d.roles[r]:''),'round')).join('')+sw('#ff3b4e','squawk darurat 7700','round')
          +sw('rgba(232,213,163,.6)','bandara ('+T.fmt((sa.airports||[]).length,0)+')','round')+sw('#ffb86b','berita penerbangan','round')
          +`<div><i style="background:${FAC.GS};transform:rotate(45deg);width:8px;height:8px"></i>bandara AS: ground stop / tutup / delay (FAA)</div>`+'<div class="mut" style="margin-top:4px">negara: jumlah pesawat militer di wilayah udaranya</div>');
        ovl('lcp',{left:'8px',bottom:'8px',width:'260px'},'<div class="mut lgh">KAWASAN PANTAUAN</div>'+((d.regions||[]).slice(0,5).map(r=>`<div class="lrow"><span>${T.esc(r.name)}</span><b>${r.count}</b></div>`).join('')||'<div class="mut">tidak ada pesawat militer di kawasan pantauan</div>'));
      }else{
        ovl('',{left:'8px',top:'52px'},`<div class="mut lgh">CYBER (DILAPORKAN)</div>${sw('rgba(214,92,255,.9)','1 titik = 1 korban ransomware','round')}${sw('#ff8bff','korban baru 24 jam (berdenyut)','round')}<div><i style="background:#ffb86b;transform:rotate(45deg);width:8px;height:8px"></i>serangan diberitakan pers</div>${sw('#ffd166','berita siber (lokasi dari judul)','round')}`
          +`<div><i style="background:none;border:2px solid ${IOC.BERAT};border-radius:50%;width:6px;height:6px"></i>internet padam (IODA 24 jam)</div><div class="mut" style="margin-top:4px">${d.window_days||45} hari · posisi titik acak di dalam negara korban</div>`);
        ovl('lcp',{left:'8px',bottom:'8px',width:'250px'},'<div class="mut lgh">KELOMPOK PALING AKTIF</div>'+((d.groups||[]).slice(0,5).map(([g,n])=>`<div class="lrow"><span>${T.esc(g)}</span><b>${n}</b></div>`).join('')||'<div class="mut">—</div>'));
      }
      fitLgd();
    }
    // ---- muat & tampilkan
    function apply(id,d){
      cache[id]=d;stamp[id]=Date.now();
      if(id==='sea')setCount('sea',(d.vessels||[]).length);
      if(id==='air')setCount('air',d.total);
      if(id==='cyber')setCount('cyber',d.d1);
      if(id==='risk')setCount('risk',(d.events||[]).length);
      if(MG){if(ON[id])drawAll();if(opts.onData)opts.onData(id,d,api);tickLive();return}
      if(G.id!==id)return;
      gl.setScene(sceneOf(id,d));overlays(id,d);if(opts.onData)opts.onData(id,d,api);tickLive();camUi();
    }
    // ---- data tambahan per layer (sumber gratis tanpa key): dimuat saat layer itu tampil, disegarkan menurut umur datanya
    const EXTRA={risk:[['pizza','geo/pizza',600e3],['hz','geo/hazard',300e3]].concat(opts.compact?[]:[['adv','geo/advisory',3600e3]]),cyber:[['net','geo/net',900e3]],air:[['faa','geo/faa',300e3]]};
    function loadExtra(id){(EXTRA[id]||[]).forEach(([k,ep,ttl])=>{
      if(exTs[k]&&Date.now()-exTs[k]<ttl)return;exTs[k]=Date.now();
      T.api(ep,null,{bg:true,force:!!extra[k]}).then(x=>{if(T.gen!==gen0)return;extra[k]=x;if(shown(id)&&cache[id])apply(id,cache[id])})
        .catch(()=>{exTs[k]=Date.now()-ttl+60e3})})}                     // gagal -> dicoba lagi 1 menit kemudian
    // ---- LIVE CAM di area globe yang terlihat (layer RISK, menu GEO): perbesar globe -> kamera publik di area itu
    const CM=T.mem('geo.cams',{on:true});
    let camD=null,camKey='',camSeq=0,camLoading=false;
    const camChip=opts.cams?h('button',{class:'gl-cam',onclick:()=>{CM.on=!CM.on;camKey='';camD=null;redrawRisk();camView(gl.view?gl.view():null)}}):null;
    if(camChip)box.append(camChip);
    function camBox(v){                              // kotak lintang/bujur yang memuat tudung bola yang terlihat
      const r=Math.min(v.rad,60),s=Math.max(-90,v.lat-r),n=Math.min(90,v.lat+r);
      if(v.lat+r>=89||v.lat-r<=-89)return [s,-180,n,180];
      const c=Math.cos(v.lat*D2R),sr=Math.sin(r*D2R);
      if(sr>=c)return [s,-180,n,180];
      const dl=Math.asin(sr/c)/D2R;
      return [s,v.lon-dl,n,v.lon+dl];               // server menormalkan bujur (area yang melintasi garis tanggal didukung)
    }
    function camPts(){
      if(!opts.cams||!camD||!CM.on||G.id!=='risk')return [];
      const pts=[];
      (camD.clusters||[]).forEach(c=>pts.push({lon:c.lon,lat:c.lat,shape:'cluster',color:(c.srcs||[]).length===1&&c.srcs[0]==='yt'?CAMC.yt:CAMC.cctv,
        r:c.n>=100?13:c.n>=20?11:9,label:c.n>=1000?(Math.round(c.n/100)/10)+'k':String(c.n),kind:'ccl',obj:c,prio:4}));
      (camD.cams||[]).forEach(c=>pts.push({lon:c.lon,lat:c.lat,shape:'cam',color:CAMC[c.kind]||CAMC.cctv,r:c.kind==='yt'?1.2:1,kind:'cam',obj:c,prio:c.kind==='yt'?5:4}));
      (camD.windy||[]).forEach(w=>{if(w.lat!=null&&w.player)pts.push({lon:w.lon,lat:w.lat,shape:'cam',color:CAMC.windy,r:1,kind:'cam',prio:4,
        obj:{id:'wy:'+w.id,kind:'windy',name:w.title||w.city||'Windy webcam',srcname:'Windy Webcams',lat:w.lat,lon:w.lon,player:w.player,live:w.live,page:'https://www.windy.com/webcams/'+w.id}})});
      (camD.links||[]).forEach(l=>pts.push({lon:l.lon,lat:l.lat,shape:'diamond',r:3,color:CAMC.link,kind:'cam',obj:l,prio:3}));
      return pts;
    }
    function redrawRisk(){if(G.id==='risk'&&cache.risk)gl.setScene(sceneOf('risk',cache.risk));camUi()}
    function camUi(v){
      if(!camChip)return;
      v=v||(gl.view?gl.view():null);
      camChip.style.display=G.id==='risk'?'':'none';
      camChip.classList.toggle('off',!CM.on);
      if(!CM.on){camChip.textContent='LIVE CAM: MATI';camChip.title='Klik untuk menampilkan kamera publik saat globe diperbesar';return}
      if(!v||v.k<CAMK){camChip.textContent='LIVE CAM · perbesar globe';camChip.title='Perbesar (gulir / + / klik 2×) untuk melihat kamera publik di area itu · klik = matikan';return}
      const n=(camD?(camD.cams||[]).length+(camD.clusters||[]).reduce((a,c)=>a+c.n,0)+(camD.windy||[]).length+(camD.links||[]).length:0);
      if((camLoading&&!camD)||(camD&&camD.loading&&!n)){camChip.textContent='LIVE CAM · memuat…';return}   // indeks sumber CCTV masih dimuat
      camChip.textContent=n?'LIVE CAM · '+T.fmt(n,0)+' kamera di area ini':'LIVE CAM · belum ada kamera di area ini';
      camChip.title='CCTV resmi, webcam YouTube, Windy & tautan OSM di area yang terlihat · klik penanda = tampilkan · klik tombol ini = matikan';
    }
    function camView(v){
      if(!opts.cams)return;
      if(!v||G.id!=='risk'||!CM.on||v.k<CAMK){if(camD){camD=null;camKey='';redrawRisk()}else camUi(v);return}
      const b=camBox(v),osm=v.rad<=2.6?1:0,key=b.map(x=>Math.round(x*20)/20).join(',')+'|'+osm;
      if(key===camKey){camUi(v);return}
      camKey=key;const seq=++camSeq;camLoading=true;camUi(v);
      T.rawFetch('live/area',{s:b[0].toFixed(3),w:b[1].toFixed(3),n:b[2].toFixed(3),e:b[3].toFixed(3),limit:350,osm},{bg:true}).then(x=>{
        if(seq!==camSeq||T.gen!==gen0)return;
        camLoading=false;camD=x;redrawRisk();
        if(x.loading)setTimeout(()=>{if(seq===camSeq&&T.gen===gen0&&G.id==='risk'){camKey='';camView(gl.view())}},5000);   // indeks sumber masih dimuat
      }).catch(()=>{if(seq!==camSeq)return;camLoading=false;camKey='';camUi(v)});
    }
    function camPick(o){
      if(o.kind==='link'){if(o.page)window.open(o.page,'_blank','noopener,noreferrer');return}
      if(T.camMetaPut)T.camMetaPut(o);
      if(opts.onCam)opts.onCam(o.id,o);else location.hash='#live';
    }
    const STATIC={sea:'geo/sea_static',air:'geo/air_static'};
    function loadStatic(id){if(!STATIC[id]||stat[id])return;stat[id]={};   // sekali per sesi: pelabuhan/rute/bandara jarang berubah
      T.api(STATIC[id]).then(d=>{stat[id]=d;if(shown(id)&&cache[id])apply(id,cache[id])}).catch(()=>{stat[id]=null})}
    function load(id,force){const L=LAYERS.find(x=>x.id===id);loadStatic(id);loadExtra(id);
      return T.api(L.ep,L.params,{force:!!force,bg:!!force}).then(d=>apply(id,d)).catch(e=>{if(shown(id)&&!cache[id]&&opts.onError&&(!MG||!LAYERS.some(x=>cache[x.id])))opts.onError(id,e)})}
    function tickLive(){const t=MG?Math.max(0,...LAYERS.filter(L=>ON[L.id]).map(L=>stamp[L.id]||0)):stamp[G.id];live.innerHTML=t?`<i></i>LIVE · ${T.ago(t/1000)}`:'<i></i>memuat…'}
    function show(){
      if(MG){showAll();return}
      [...bar.children].forEach(b=>b.classList.toggle('on',b.dataset.id===G.id));
      if(opts.onLayer)opts.onLayer(G.id);
      if(cache[G.id])apply(G.id,cache[G.id]);else{if(opts.onLoading)opts.onLoading(G.id);gl.setScene(null);box.querySelectorAll('.lgd').forEach(e=>e.remove());tickLive()}
      load(G.id,!!cache[G.id]);
      camUi();if(opts.cams&&gl.view)camView(gl.view());
    }
    show();
    if(!MG&&G.id!=='risk')load('risk');       // tooltip negara & hitungan RISK tetap tersedia
    LAYERS.forEach(L=>T.every(L.every,()=>{if(shown(L.id)&&!document.hidden)load(L.id,true)}));
    // indeks hotspot berganti -> penanda zona di layer RISK diperbarui (tanpa menggambar ulang feed di sebelahnya)
    if(T.hot){T.timers.push(T.hot.on(()=>{if(MG){if(ON.risk&&cache.risk)drawAll()}else if(G.id==='risk'&&cache.risk)gl.setScene(sceneOf('risk',cache.risk))}));if(!T.hot.get().rank)T.hot.load().catch(()=>{})}
    T.every(5000,tickLive);
    T.every(60e3,()=>{if(document.hidden)return;if(MG)LAYERS.forEach(L=>{if(ON[L.id])loadExtra(L.id)});else loadExtra(G.id)});   // Pizza Index / bencana alam / FAA / IODA disegarkan menurut umurnya
    return api;
};
// ---- GOD EYES: CesiumJS lokal (vendor/cesium-1.148.1, Apache-2.0; ±6 MB, ±1,6 MB terkompresi) + godeye/*.js, diunduh saat
//      mode GOD EYES pertama kali dibuka. Berkas Cesium ada di folder bernomor versi (cache permanen, tanpa ?v=).
const CESIUM='vendor/cesium-1.148.1/';
const GE_CSS=[CESIUM+'Widgets/CesiumWidget/CesiumWidget.css','godeye/godeye.css'];
const GE_JS=[CESIUM+'Cesium.js','godeye/core.js','godeye/feeds.js','godeye/osm.js'];
const geLoaded=new Set();
let GEP=null;
T.loadGodEye=()=>GEP||(GEP=new Promise((ok,no)=>{
  const ver=f=>f.startsWith(CESIUM)||!window.__V?f:f+'?v='+encodeURIComponent(window.__V);
  const ready=()=>window.Cesium&&T.GE&&T.GE.mount&&(T.GE.feeds||[]).length;
  window.CESIUM_BASE_URL=new URL(CESIUM,location.href).href;          // Workers/, Assets/, ThirdParty/ dimuat dari sini
  const css=GE_CSS.filter(f=>!geLoaded.has(f)),js=GE_JS.filter(f=>!geLoaded.has(f));
  let left=css.length+js.length,failed=false;
  const fail=e=>{if(failed)return;failed=true;GEP=null;no(e)};
  const done=f=>{geLoaded.add(f);if(!failed&&--left===0){ready()?ok(T.GE):fail(new Error('modul GOD EYES tidak lengkap'))}};
  if(!left){ready()?ok(T.GE):fail(new Error('modul GOD EYES tidak lengkap'));return}
  css.forEach(f=>{const l=h('link',{rel:'stylesheet',href:ver(f)});l.onload=()=>done(f);l.onerror=()=>{l.remove();fail(new Error('gagal memuat '+f))};document.head.append(l)});
  js.forEach(f=>{const sc=document.createElement('script');sc.src=ver(f);sc.async=false;sc.onload=()=>done(f);sc.onerror=()=>{sc.remove();fail(new Error('gagal memuat '+f))};document.head.append(sc)});
}));
T.Views.geo=function(root){
  // GEOPOLITICAL RISK · dua mode (alamat sendiri, bisa dimuat ulang / dibagikan):
  //   #geo/eye  GOD EYES    : globe 3D nyata (godeye/*.js): peta dunia TANPA warna risiko -> citra satelit saat diperbesar ->
  //                           gedung 3D (fotorealistik bila token Cesium ion gratis diisi); pesawat & kapal realtime, CCTV live
  //                           menempel di peta per area/jalan, bencana, radar hujan, MODE JALAN setinggi mata
  //   #geo/risk GLOBAL RISK : SEMUA layer globe lama (Risk · Maritime · Airplane · Cyber) digabung dalam satu globe + feed gabungan
  //   Panel LIVE CAM lama di menu ini dihapus: CCTV kini tampil langsung di peta GOD EYES (menu LIVE tetap ada).
  const MD=T.mem('geo.mode',{m:'eye'});
  const sub=(location.hash.split('/')[1]||'').toLowerCase();
  const mode=sub==='risk'||sub==='eye'?sub:(MD.m==='risk'?'risk':'eye');
  MD.m=mode;
  if(sub!==mode){try{history.replaceState(null,'','#geo/'+mode)}catch(e){}}
  const body=h('div',{class:'vfill geo-v geo-'+mode});root.append(body);T.fit(true,'v-geo');
  const go=m=>{if(m!==mode)location.hash='#geo/'+m};
  // titik tujuan antarmode: GLOBAL RISK -> GOD EYES terbang ke titik itu; GOD EYES -> GLOBAL RISK memutar globe ke sana
  const eyeAt=(lon,lat,hgt)=>{if(lon==null||lat==null)return;T.state['geo.eye.goto']={lon,lat,h:hgt||2.2e5};go('eye')};
  const fsB=h('button',{type:'button',class:'geo-fs',title:'Layar penuh (Esc = keluar)','aria-label':'Layar penuh',html:SVG('<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>'),
    onclick:()=>{try{if(document.fullscreenElement)document.exitFullscreen();else if(body.requestFullscreen)body.requestFullscreen().catch(()=>{})}catch(e){}}});
  const onFS=()=>fsB.classList.toggle('on',document.fullscreenElement===body);
  document.addEventListener('fullscreenchange',onFS);
  T.timers.push(()=>{document.removeEventListener('fullscreenchange',onFS);try{if(document.fullscreenElement===body)document.exitFullscreen()}catch(e){}});
  const tab=(m,label,title,ic)=>h('button',{type:'button',role:'tab','aria-selected':String(m===mode),class:'geo-mb'+(m===mode?' on':''),'data-m':m,title,onclick:()=>go(m),html:ic+'<span>'+label+'</span>'});
  body.append(h('div',{class:'geo-modes',role:'tablist','aria-label':'Mode globe'},
    tab('eye','GOD EYES','Globe 3D nyata: citra satelit, gedung 3D, pesawat & kapal realtime, CCTV live di peta',SVG('<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3.2"/>')),
    tab('risk','GLOBAL RISK','Globe risiko gabungan: risiko negara, maritim, udara militer & siber dalam satu globe',SVG('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.2 3 14.8 0 18M12 3c-3 3.2-3 14.8 0 18"/>')),
    h('span',{class:'geo-mh'},mode==='eye'?'globe 3D nyata · citra satelit · pesawat · kapal · CCTV live':'risk · maritime · airplane · cyber — digabung dalam satu globe'),
    fsB));
  if(mode==='eye')eye();else risk();

  // ================================================================================================ GOD EYES
  function eye(){
    const host=h('div',{class:'ge-host vgrow'});body.append(host);
    host.append(h('div',{class:'ge-load'},h('b',null,'GOD EYES'),h('i'),h('span',null,'memuat globe 3D…')));
    const g0=T.gen,at=T.state['geo.eye.goto']||null;delete T.state['geo.eye.goto'];
    const toRisk=h('button',{type:'button',class:'btn',onclick:()=>go('risk')},'BUKA GLOBAL RISK');
    T.loadGodEye().then(GE=>{
      if(g0!==T.gen||!host.isConnected)return;
      const r=GE.mount(host,{mem:'geo.eye',at,fsEl:body,
        onRisk:v=>{if(v&&v.center)T.state['geo.risk.goto']={lon:v.lon,lat:v.lat,k:Math.max(1,Math.min(9,3000/Math.max(1,v.rad)))};go('risk')}});
      const f=r&&r.failed?host.querySelector('.ge-fail'):null;if(f)f.append(toRisk);
    }).catch(e=>{
      if(g0!==T.gen||!host.isConnected)return;
      host.replaceChildren(h('div',{class:'ge-fail'},h('b',null,'GOD EYES GAGAL DIMUAT'),h('span',null,(e&&e.message)||String(e)),
        h('div',{class:'row',style:{gap:'8px'}},h('button',{type:'button',class:'btn',onclick:()=>{T.dispose();root.innerHTML='';T.Views.geo(root)}},'COBA LAGI'),toRisk)));
    });
  }

  // ================================================================================================ GLOBAL RISK
  function risk(){
    const g=h('div',{class:'grid resp geogrid vgrow',style:{gridTemplateColumns:'2.2fr 1fr',height:'calc(100vh - 200px)',minHeight:'440px',gridTemplateRows:'minmax(0,1fr)','--mh':'440px'}});
    body.append(g);
    const M=T.panel('Global Risk Globe',{np:1}),R=T.panel('Global Risk Feed',{np:1});
    g.append(M.el,R.el);
    // Globe 3D mengisi wadahnya secara mutlak: ukurannya tidak bergantung pada panjang feed di sebelahnya.
    const box=h('div',{class:'mapbox'});M.body.append(box);M.body.style.overflow='hidden';
    let gl=null,stat={};
    M.head.append(h('button',{type:'button',class:'geo-eyeb',title:'Buka GOD EYES (globe 3D nyata + CCTV live) di area tengah globe ini',
      onclick:()=>{if(!gl)return;const v=gl.view();eyeAt(v.lon,v.lat,Math.max(3e5,Math.min(2e7,v.rad*111e3*1.6)))}},'◉ GOD EYES DI SINI'));
    // ---- panel kanan per layer (khusus menu GEOPOLITICAL RISK)
    const row=(o,lon,lat,...kids)=>h('div',{class:'feed',style:o,onmouseenter:()=>lon!=null&&gl.focus(lon,lat,Math.max(gl.k,2.4))},...kids);
    // penanda zona HOTSPOT pada berita: klik = GOD EYES terbang ke zona itu (CCTV live di peta); zona tanpa koordinat -> menu LIVE
    const HZH='buka GOD EYES di zona ini (CCTV live di peta)';
    const hzGo=id=>{const z=T.hot&&T.hot.zone(id);if(z&&z.lon!=null)eyeAt(z.lon,z.lat,2.2e5);else location.hash='#live/'+id};
    const hz=(...txt)=>T.hot?T.hot.slot(txt.filter(Boolean).join(' · '),hzGo,HZH):null;
    // gempa signifikan USGS (24 jam) di feed risk: magnitudo, tempat, PAGER, zona hotspot (klik = webcam zona)
    const quakeBox=qs=>qs.length?h('div',{class:'gf-sum gf-eq'},h('div',{class:'gf-h'},'GEMPA SIGNIFIKAN · USGS 24 JAM'),
      ...qs.slice(0,4).map(q=>h(q.link?'a':'div',{class:'gf-eqr'+(q.sev?' s-'+q.sev:''),href:q.link||null,target:q.link?'_blank':null,rel:'noopener',
          title:'M'+T.fmt(q.mag,1)+' · '+(q.place||'')+(q.depth!=null?' · kedalaman '+T.fmt(q.depth,0)+' km':'')+(q.tsunami?' · flag tsunami USGS':''),onmouseenter:()=>gl.focus(q.lon,q.lat,Math.max(gl.k,2.4))},
        h('b',null,'M'+T.fmt(q.mag,1)),h('span',{class:'pl'},q.place||'—'),q.alert_id?h('span',{class:'pg pg-'+q.alert},'PAGER '+q.alert_id):null,
        q.zone&&T.hot&&T.hot.zslot?T.hot.zslot(q.zone,hzGo,HZH):null,h('span',{class:'acc'},ago(q.ts))))):null;
    const put=(...kids)=>R.body.replaceChildren(...kids.flat().filter(k=>k!=null&&k!==false));   // anak kosong (null) tidak ikut ditulis
    const fo=(lon,lat,k)=>()=>lon!=null&&lat!=null&&gl.focus(lon,lat,Math.max(gl.k,k||2.4));
    // PENTAGON PIZZA INDEX: keramaian gerai pizza dekat Pentagon vs biasa -> hipotesis "sedang lembur?" (konteks, bukan sinyal)
    // isi kartu = T.pizzaBody (v_pizza.js), sama persis dengan panel tombol pizza di bar atas DASHBOARD
    const pizzaCard=pz=>{if(!pz)return null;
      const head=h('div',{class:'gf-h'},h('span',{class:'pz-ic',html:T.pizzaIcon}),'PENTAGON PIZZA INDEX · HIPOTESIS LEMBUR');
      if(!pz.ok)return h('div',{class:'gf-sum gf-pz'},head,h('div',{class:'mut'},'Data keramaian gerai sedang tidak tersedia; dicoba lagi otomatis.'));
      return h('div',{class:'gf-sum gf-pz',onmouseenter:fo(pz.lon,pz.lat,3)},head,T.pizzaBody(pz,{venues:4}));
    };
    // TRAVEL ADVISORY resmi AS: negara level 4 + perubahan level yang terlihat terminal
    const advCard=a=>{if(!a||!a.ok)return null;
      return h('div',{class:'gf-sum gf-adv'},h('div',{class:'gf-h'},'TRAVEL ADVISORY AS · '+(a.l4||[]).length+' NEGARA LEVEL 4 · '+(a.l3||[]).length+' LEVEL 3'),
        h('div',{class:'adv-chips'},...(a.l4||[]).slice(0,16).map(x=>h('a',{class:'chip adv4',href:x.link||null,target:'_blank',rel:'noopener',title:x.title||x.country},x.country))),
        (a.changes||[]).length?h('div',{class:'adv-ch'},...a.changes.slice(0,4).map(c=>h('div',{class:'lrow'},h('span',null,c.country),
          h('b',{class:c.up?'dn':'up'},'L'+c.frm+' → L'+c.to),h('span',{class:'mut'},ago(c.ts))))):null,
        (a.recent||[]).length?h('div',{class:'adv-rc'},'Diperbarui 14 hari: '+a.recent.slice(0,6).map(x=>x.country+' L'+x.level).join(' · ')):null);
    };
    // BENCANA ALAM (dulu layer HAZARD; kini bagian layer RISK): cuaca antariksa NOAA SWPC, peringatan GDACS (PBB & Komisi Eropa),
    // peristiwa alam aktif NASA EONET. Ringkas = GDACS oranye/merah + jumlah per kategori EONET; SEMUA = daftar lengkap.
    let bnAll=false,lastF=null;
    const BN_G=50,BN_E=60;                                 // daftar SEMUA: maks. baris per sumber (titik di globe tetap semuanya)
    const spaceRow=sp=>{if(!sp||!sp.now)return null;const p=sp.past24||{},f=(sp.fc||[])[0],v=x=>x==null?'—':x,c=x=>x>=3?'#ff5c78':x>=1?'#f5b544':'#ece7da';
      return h('div',{class:'bn-sw',title:'Skala NOAA 0–5: G = badai geomagnet · S = radiasi matahari · R = gangguan radio'
          +' · maks. 24 jam: G'+v(p.G)+' S'+v(p.S)+' R'+v(p.R)+(f?' · besok: G'+v(f.G)+(f.r_minor!=null?', peluang R1–R2 '+T.fmt(f.r_minor,0)+'%':''):'')
          +' · G3+ dapat mengganggu GPS, satelit & jaringan listrik'},
        h('span',{class:'bn-swl'},'CUACA ANTARIKSA'),...['G','S','R'].map(k=>h('b',{style:{color:c(sp.now[k])}},k+v(sp.now[k]))),
        h('span',{class:'bn-swv',style:{color:SWC[sp.level]||'#ece7da'}},sp.level),h('span',{class:'mut'},'badai geomagnet '+(sp.gtext||'')));
    };
    const bnRowG=a=>h(a.link?'a':'div',{class:'bn-r',href:a.link||null,target:a.link?'_blank':null,rel:'noopener',
        title:a.title+(a.sevtext?' · '+a.sevtext:'')+' · GDACS (PBB & Komisi Eropa)',onmouseenter:fo(a.lon,a.lat,2.6)},
      h('i',{class:'bn-tri',style:{background:GDC[a.level]||GDC.GREEN}}),h('b',{style:{color:GDC[a.level]||GDC.GREEN}},a.level),
      h('span',{class:'pl'},a.kind+(a.country?' · '+a.country:'')+(a.sevtext?' · '+a.sevtext:'')),
      a.zone&&T.hot&&T.hot.zslot?T.hot.zslot(a.zone,hzGo,HZH):null,h('span',{class:'acc'},ago(a.last_ts||a.ts)));
    const bnRowE=e=>h(e.link?'a':'div',{class:'bn-r',href:e.link||null,target:e.link?'_blank':null,rel:'noopener',
        title:e.kind+' · '+e.title+(e.by?' · '+e.by:'')+' · NASA EONET',onmouseenter:fo(e.lon,e.lat,2.6)},
      h('i',{class:'bn-star',style:{background:EOC[e.cat]||'#c8ccd6'}}),h('span',{class:'pl'},e.title),
      e.mag!=null?h('span',{class:'mut'},T.fmt(e.mag,0)+' '+(e.unit||'')):null,h('span',{class:'acc'},ago(e.ts)));
    const hazardCard=hz=>{if(!hz)return null;
      const gd=(hz.gdacs||[]).slice().sort((a,b)=>((GDR[b.level]||0)-(GDR[a.level]||0))||((b.last_ts||b.ts)-(a.last_ts||a.ts)));
      const hot=gd.filter(a=>a.level!=='GREEN'),green=gd.length-hot.length,eo=hz.eonet||[],cats={};
      eo.forEach(e=>{(cats[e.cat]=cats[e.cat]||{kind:e.kind,n:0}).n++});
      const n=gd.length+eo.length,more=[hot.length>4?'+'+(hot.length-4)+' oranye/merah':'',green?green+' peringatan hijau':''].filter(Boolean).join(' · ');
      const tog=n?h('button',{class:'bn-tog'+(bnAll?' on':''),type:'button',title:bnAll?'Tampilkan ringkas':'Tampilkan semua peringatan GDACS & peristiwa alam NASA EONET',
        onclick:()=>{bnAll=!bnAll;if(lastF)feed(...lastF)}},bnAll?'RINGKAS ▴':'SEMUA '+n+' ▾'):null;
      const chips=Object.keys(cats).length?h('div',{class:'adv-chips bn-cats'},...Object.entries(cats).sort((a,b)=>b[1].n-a[1].n)
        .map(([c,o])=>h('span',{class:'chip',style:{borderColor:EOC[c]||'#c8ccd6',color:EOC[c]||'#c8ccd6'}},o.kind+' · '+o.n))):null;
      return h('div',{class:'gf-sum gf-bn'},h('div',{class:'gf-h'},h('span',null,'BENCANA ALAM · GDACS · NASA EONET · NOAA'),tog),
        spaceRow(hz.space),
        bnAll&&gd.length?h('div',{class:'gf-h bn-sub'},'PERINGATAN BENCANA GDACS · '+gd.length):null,
        ...(bnAll?gd.slice(0,BN_G):hot.slice(0,4)).map(bnRowG),
        bnAll&&gd.length>BN_G?h('div',{class:'mut bn-more'},'+'+(gd.length-BN_G)+' peringatan lain (hijau / lebih lama) — semua titik tampil di globe'):null,
        !gd.length?h('div',{class:'mut bn-none'},'Tidak ada peringatan GDACS aktif.'):!bnAll&&!hot.length?h('div',{class:'mut bn-none'},'Tidak ada peringatan GDACS oranye/merah · '+green+' peringatan hijau'):null,
        !bnAll&&hot.length&&more?h('div',{class:'mut bn-more'},more+' — klik SEMUA'):null,
        bnAll&&eo.length?h('div',{class:'gf-h bn-sub'},'PERISTIWA ALAM AKTIF · NASA EONET · '+eo.length):null,
        chips||h('div',{class:'mut bn-none'},'Tidak ada peristiwa alam aktif yang tercatat (NASA EONET).'),
        ...(bnAll?eo.slice(0,BN_E).map(bnRowE):[]),
        bnAll&&eo.length>BN_E?h('div',{class:'mut bn-more'},'+'+(eo.length-BN_E)+' peristiwa lain (lebih lama) — semua titik tampil di globe'):null);
    };
    const iodaCard=net=>{const o=(net||{}).outages||[];if(!net)return null;
      return h('div',{class:'gf-sum gf-net'},h('div',{class:'gf-h'},'INTERNET PADAM · IODA 24 JAM'),
        o.length?h('div',null,...o.slice(0,6).map(x=>h('div',{class:'lrow gf-mv',onmouseenter:fo(x.lon,x.lat,2.4)},h('span',null,x.name),
          h('b',{style:{color:IOC[x.level]}},x.level),h('span',{class:'mut'},x.events+' kejadian')))):h('div',{class:'mut'},'Tidak ada gangguan internet tingkat negara yang tercatat.'));
    };
    const kevCard=net=>{const k=(net||{}).kev;if(!k)return null;
      return h('div',{class:'gf-sum gf-kev'},h('div',{class:'gf-h'},'CVE DIEKSPLOITASI AKTIF · CISA KEV · '+(k.items||[]).length+' DALAM 30 HARI'),
        (k.vendors||[]).length?h('div',{class:'adv-chips'},...k.vendors.slice(0,6).map(([v,n])=>h('span',{class:'chip'},v+' · '+n))):null,
        ...(k.items||[]).slice(0,6).map(x=>h('a',{class:'kev-r',href:x.link,target:'_blank',rel:'noopener',title:x.name},
          h('b',null,x.cve),h('span',null,x.vendor+' '+(x.product||'')),x.ransomware?h('span',{class:'kev-rw',title:'Dipakai kampanye ransomware'},'RANSOMWARE'):null,h('span',{class:'acc'},ago(x.ts)))));
    };
    const faaCard=f=>{if(!f||!Array.isArray(f.items))return null;const it=f.items;
      return h('div',{class:'gf-sum gf-faa'},h('div',{class:'gf-h'},'STATUS BANDARA AS · FAA'+(f.updated?' · '+f.updated:'')),
        it.length?h('div',null,...it.slice(0,8).map(a=>h('div',{class:'faa-r',onmouseenter:fo(a.lon,a.lat,3),title:a.reason||''},
          h('b',null,a.arpt),h('span',{class:'faa-k',style:{color:FAC[a.kind],borderColor:FAC[a.kind]}},a.label),
          h('span',{class:'faa-why'},a.reason||''),h('span',{class:'mut'},a.avg!=null?'±'+a.avg+' mnt':a.end?'s/d '+a.end:'')))):h('div',{class:'mut'},'Semua bandara AS beroperasi normal (tidak ada program FAA aktif).'));
    };
    function feed(id,d,api){
      if(id==='all'){renderAll(api);return}
      lastF=[id,d,api];
      const ex=(api&&api.extra)||{};
      const ph=R.head.firstChild;
      if(id==='risk'){ph.textContent='Geopolitical Events Feed';
        const top=Object.entries(d.risk||{}).sort((a,b)=>b[1].score-a[1].score).slice(0,8);
        const out=[];
        if(top.length)out.push(h('div',{class:'gf-sum'},h('div',{class:'gf-h'},'TOP COUNTRY RISK'),...top.map(([n,r])=>h('span',{class:'chip',style:{borderColor:(RISKC[r.level]||RISKC.LOW)[0],color:(RISKC[r.level]||RISKC.LOW)[0]}},n+' · '+r.level))));
        out.push(pizzaCard(ex.pizza),advCard(ex.adv));
        out.push(quakeBox(d.quakes||[]),hazardCard(ex.hz));
        out.push(...((d.events||[]).length?d.events.map(e=>h('a',{class:'feed',href:e.link,target:'_blank',rel:'noopener',style:{padding:'7px 10px',borderLeft:'3px solid '+SEVC[e.sev]},onmouseenter:()=>gl.focus(e.lon,e.lat,Math.max(gl.k,2.4))},
          h('div',{class:'m'},T.badge(e.sev),T.badge(e.cat,'TAG'),h('span',null,e.place),h('span',null,e.source),h('span',{class:'acc'},ago(e.ts)),hz(e.title,e.place)),h('div',{class:'tt'},e.title))):[h('div',{class:'msg'},'Belum ada event ter-geolokasi; menunggu feed berita.')]));
        put(...out);return}
      if(id==='sea'){ph.textContent='Maritime · Ports, Routes & AIS';const st=d.status||{},ss=stat.sea||{};
        const cs=Object.entries(ss.countries||{}).filter(([,c])=>c.chg!=null&&c.d7>=5);
        const mv=(arr,up)=>arr.slice().sort((a,b)=>up?b[1].chg-a[1].chg:a[1].chg-b[1].chg).slice(0,5).map(([n,c])=>h('div',{class:'lrow gf-mv'},h('span',null,n),h('b',{class:T.cls(c.chg)},T.sgn(c.chg,0)+'%'),h('span',{class:'mut'},T.fmt(c.d7,0)+'/hari')));
        const busy=(ss.ports||[]).filter(p=>p[4]!=null).sort((a,b)=>b[4]-a[4]).slice(0,8);
        put(
          h('div',{class:'gf-sum'},h('div',{class:'gf-h'},`AKTIVITAS PELABUHAN · 7 HARI vs 28 HARI · data s/d ${ss.activity_date||'…'}`),
            h('div',{class:'gf-2'},h('div',null,h('div',{class:'mut gf-sub'},'NAIK'),...mv(cs,true)),h('div',null,h('div',{class:'mut gf-sub'},'TURUN'),...mv(cs,false)))),
          h('div',{class:'gf-sum'},h('div',{class:'gf-h'},'PELABUHAN TERSIBUK (KAPAL/HARI)'),...busy.map(p=>h('div',{class:'lrow gf-mv',style:{cursor:'pointer'},onmouseenter:()=>gl.focus(p[1],p[0],Math.max(gl.k,3))},h('span',null,p[2]+' · '+p[3]),h('b',null,T.fmt(p[4],0)),h('span',{class:T.cls(p[5])},p[5]==null?'—':T.sgn(p[5],0)+'%')))),
          h('div',{class:'gf-sum'},h('div',{class:'gf-h'},'AIS'),h('div',{html:`${st.connected?'<span class="up">● live</span>':'<span class="dn">● offline</span>'} · ${T.fmt(st.vessels,0)} kapal · ${T.esc(st.coverage||'')}${st.error?' · <span class="dn">'+T.esc(st.error)+'</span>':''}`})),
          h('div',{class:'gf-sum'},h('div',{class:'gf-h'},'CHOKE POINTS'),T.table([{label:'Point',left:true,get:r=>r.name,cls:()=>'wrap'},{label:'Level',node:(_,r)=>T.badge(r.level)},{label:'Transit/d',get:r=>r.pw&&r.pw.transits,fmt:v=>v==null?'—':T.fmt(v,0)},{label:'7d vs 30d',get:r=>r.pw&&r.pw.chg_pct,fmt:v=>v==null?'—':T.sgn(v,0)+'%',cls:v=>T.cls(v)}],d.chokepoints||[])),
          h('div',{class:'gf-h',style:{padding:'8px 10px 2px'}},'INSIDEN MARITIM (BERITA 48 JAM)'),
          ...((d.incidents||[]).length?d.incidents.map(e=>h('a',{class:'feed',href:e.link,target:'_blank',rel:'noopener',style:{padding:'7px 10px',borderLeft:'3px solid '+(SEVC[e.sev]||'#3b82f6')},onmouseenter:()=>e.lat!=null&&gl.focus(e.lon,e.lat,Math.max(gl.k,2.4))},
            h('div',{class:'m'},T.badge(e.sev),h('span',null,e.place||'lokasi tidak disebut'),h('span',null,e.source),h('span',{class:'acc'},ago(e.ts)),hz(e.title,e.place)),h('div',{class:'tt'},e.title))):[h('div',{class:'msg'},'Belum ada insiden maritim di feed berita.')]));
        return}
      if(id==='air'){ph.textContent='Military Air Traffic · ADS-B';
        const list=(d.aircraft||[]).slice().sort((a,b)=>(b.emergency-a.emergency)||ROLE_ORDER.indexOf(a.role)-ROLE_ORDER.indexOf(b.role)||String(a.cs||'').localeCompare(String(b.cs||'')));
        put(faaCard(ex.faa),
          h('div',{class:'gf-sum'},h('div',{class:'gf-h'},`${T.fmt(d.total||0,0)} PESAWAT MILITER TERLACAK · ${T.esc(d.source||'')}`),
            ...ROLE_ORDER.filter(r=>(d.roles||{})[r]).map(r=>h('span',{class:'chip',style:{borderColor:ROLEC[r],color:ROLEC[r]}},r+' · '+d.roles[r])),
            h('div',{class:'mut',style:{fontSize:'10.5px',marginTop:'6px'}},`data diambil ${ago(d.ts)} · diperbarui tiap ${Math.round((d.poll_sec||240)/60)} menit (batas gratis adsb.lol 500 permintaan/hari) · hanya pesawat yang memancarkan ADS-B`)),
          Object.keys(d.countries||{}).length?h('div',{class:'gf-sum'},h('div',{class:'gf-h'},'WILAYAH UDARA DENGAN PESAWAT MILITER'),...Object.entries(d.countries).sort((a,b)=>b[1].count-a[1].count).slice(0,10).map(([n,c])=>h('span',{class:'chip'},n+' · '+c.count))):null,
          (d.emergencies||[]).length?h('div',{class:'gf-sum'},h('div',{class:'gf-h',style:{color:'#ff3b4e'}},'SQUAWK DARURAT'),...d.emergencies.map(a=>row({padding:'4px 0'},a.lon,a.lat,h('div',{class:'m'},h('b',null,a.cs||a.reg||a.hex),h('span',null,a.type||'?'),T.badge('SQUAWK '+a.sqk,'CRITICAL'),h('span',{class:'acc'},ft(a.alt)))))):null,
          (d.news||[]).length?h('div',{class:'gf-h',style:{padding:'8px 10px 2px'}},'BERITA PENERBANGAN & WILAYAH UDARA (48 JAM)'):null,
          ...(d.news||[]).slice(0,20).map(n=>h('a',{class:'feed',href:n.link,target:'_blank',rel:'noopener',style:{padding:'7px 10px',borderLeft:'3px solid '+(n.sev==='CRITICAL'?SEVC.CRITICAL:'#ffb86b')},onmouseenter:()=>n.lat!=null&&gl.focus(n.lon,n.lat,Math.max(gl.k,2.4))},
            h('div',{class:'m'},T.badge(n.sev),n.place?h('span',null,n.place):null,h('span',null,n.source),h('span',{class:'acc'},ago(n.ts))),h('div',{class:'tt'},n.title))),
          h('div',{class:'gf-h',style:{padding:'8px 10px 2px'}},'PESAWAT MILITER'),
          ...list.slice(0,150).map(a=>row({padding:'6px 10px',borderLeft:'3px solid '+(a.emergency?'#ff3b4e':ROLEC[a.role])},a.lon,a.lat,
            h('div',{class:'m'},h('b',{style:{color:'#ece7da'}},a.cs||a.reg||a.hex),h('span',null,a.type||'?'),h('span',{style:{color:ROLEC[a.role]}},a.role),a.emergency?T.badge('SQUAWK '+a.sqk,'CRITICAL'):null,h('span',{class:'acc'},ft(a.alt))),
            h('div',{class:'mut',style:{fontSize:'11px'}},`${a.gs==null?'—':T.fmt(a.gs,0)+' kt'} · arah ${a.trk==null?'—':T.fmt(a.trk,0)+'°'} · ${T.fmt(a.lat,2)}, ${T.fmt(a.lon,2)}`))));
        return}
      ph.textContent='Cyber Attacks · Reported';
      put(iodaCard(ex.net),kevCard(ex.net),
        h('div',{class:'gf-sum'},h('div',{class:'gf-h'},'KORBAN RANSOMWARE DIUMUMKAN'),
          h('div',{class:'gf-kpis'},h('div',null,h('b',null,T.fmt(d.d1||0,0)),h('span',null,'24 jam')),h('div',null,h('b',null,T.fmt(d.d7||0,0)),h('span',null,'7 hari')),h('div',null,h('b',null,T.fmt((d.victims||[]).length,0)),h('span',null,(d.window_days||45)+' hari')),h('div',null,h('b',null,T.fmt(Object.keys(d.countries||{}).length,0)),h('span',null,'negara'))),
          (d.error||d.src_error)?h('div',{class:'dn',style:{fontSize:'11px'}},'ransomware.live: '+(d.error||d.src_error)):null),
        h('div',{class:'gf-sum'},h('div',{class:'gf-h'},'NEGARA PALING TERDAMPAK'),...Object.values(d.countries||{}).sort((a,b)=>b.victims-a.victims).slice(0,10).map(c=>h('span',{class:'chip',style:{borderColor:CYC,color:CYC}},c.name+' · '+c.victims)),
          (d.sectors||[]).length?h('div',{class:'gf-h',style:{marginTop:'8px'}},'SEKTOR'):null,...(d.sectors||[]).slice(0,6).map(([n,c])=>h('span',{class:'chip'},n+' · '+c))),
        (d.press||[]).length?h('div',{class:'gf-h',style:{padding:'8px 10px 2px'}},'SERANGAN DIBERITAKAN PERS'):null,
        ...(d.press||[]).slice(0,20).map(a=>h(a.link?'a':'div',{class:'feed',href:a.link||null,target:a.link?'_blank':null,rel:'noopener',style:{padding:'7px 10px',borderLeft:'3px solid #ffb86b'},onmouseenter:()=>a.lat!=null&&gl.focus(a.lon,a.lat,Math.max(gl.k,2.2))},
          h('div',{class:'m'},h('span',null,a.country||'negara tidak pasti'),h('span',null,a.domain||''),h('span',{class:'acc'},ago(a.ts))),h('div',{class:'tt'},a.title))),
        h('div',{class:'gf-h',style:{padding:'8px 10px 2px'}},'BERITA SERANGAN SIBER'),
        ...((d.news||[]).slice(0,25).map(n=>h('a',{class:'feed',href:n.link,target:'_blank',rel:'noopener',style:{padding:'7px 10px',borderLeft:'3px solid #ffb86b'},onmouseenter:()=>n.lat!=null&&gl.focus(n.lon,n.lat,Math.max(gl.k,2.4))},
          h('div',{class:'m'},n.place?h('span',null,n.place):null,h('span',null,n.source),h('span',{class:'acc'},ago(n.ts))),h('div',{class:'tt'},n.title)))),
        h('div',{class:'gf-h',style:{padding:'8px 10px 2px'}},'KORBAN TERBARU (RANSOMWARE.LIVE)'),
        ...(d.victims||[]).slice(0,60).map(v=>h(v.link?'a':'div',{class:'feed',href:v.link||null,target:v.link?'_blank':null,rel:'noopener',style:{padding:'6px 10px',borderLeft:'3px solid '+CYC},onmouseenter:()=>v.dot&&gl.focus(v.dot[1],v.dot[0],Math.max(gl.k,2.4))},
          h('div',{class:'m'},h('span',{style:{color:CYC}},v.group),h('span',null,v.country||'negara tidak disebut'),v.sector?h('span',null,v.sector):null,h('span',{class:'acc'},ago(v.ts))),h('div',{class:'tt'},v.victim))));
    }
    // ---- feed GLOBAL RISK: SEMUA (gabungan semua layer) atau feed lengkap satu layer (RISK / MARITIM / UDARA / SIBER)
    const FF=T.mem('geo.feed',{f:'all'});
    const FL=[['all','SEMUA'],['risk','RISK'],['sea','MARITIM'],['air','UDARA'],['cyber','SIBER']];
    const fbar=h('div',{class:'geo-ff',role:'tablist','aria-label':'Isi feed'},...FL.map(([k,t])=>h('button',{type:'button',role:'tab','data-f':k,onclick:()=>setF(k)},t)));
    R.head.append(fbar);
    const paintF=()=>fbar.querySelectorAll('button').forEach(b=>{const on=b.dataset.f===FF.f;b.classList.toggle('on',on);b.setAttribute('aria-selected',String(on))});
    if(!FL.some(([k])=>k===FF.f))FF.f='all';
    paintF();
    let A=null,raT=0;
    function setF(k){FF.f=k;paintF();R.body.scrollTop=0;if(!A)return;
      if(k==='all'){renderAll(A);return}
      if(A.cache[k])feed(k,A.cache[k],A);else{put(h('div',{class:'msg'},'Memuat…'));A.load(k)}}
    function onData(id,d,api){
      if(FF.f==='all'){clearTimeout(raT);raT=setTimeout(()=>{if(R.body.isConnected&&FF.f==='all')renderAll(api)},120);return}
      if(FF.f===id)feed(id,d,api);
    }
    // SEMUA: KPI per layer · PERINGATAN AKTIF dari semua layer · kartu risiko (pizza, gempa, bencana) · ARUS PERISTIWA GABUNGAN
    function renderAll(api){
      lastF=['all',null,api];
      const C=api.cache,ex=api.extra||{},r=C.risk||{},sv=C.sea||{},a=C.air||{},c=C.cyber||{};
      R.head.firstChild.textContent='Global Risk Feed';
      const kpi=(k,label,val,sub,col)=>h('button',{type:'button',class:'gk',style:{'--c':col},title:'Buka feed lengkap '+label,onclick:()=>setF(k)},
        h('span',null,label),h('b',null,val==null?'—':T.fmt(val,0)),h('em',null,sub));
      const crit=(r.events||[]).filter(e=>e.sev==='CRITICAL').length;
      const kpis=h('div',{class:'gk-row'},
        kpi('risk','RISK',C.risk?(r.events||[]).length:null,crit+' critical',SEVC.CRITICAL),
        kpi('sea','MARITIM',C.sea?(sv.vessels||[]).length:null,(sv.incidents||[]).length+' insiden','#f5b544'),
        kpi('air','UDARA MIL.',C.air?a.total||0:null,(a.emergencies||[]).length+' darurat','#46d9ff'),
        kpi('cyber','SIBER 24J',C.cyber?c.d1||0:null,T.fmt(c.d7||0,0)+' / 7 hari',CYC));
      const al=[];
      (r.events||[]).filter(e=>e.sev==='CRITICAL').slice(0,4).forEach(e=>al.push({t:'RISK',c:SEVC.CRITICAL,txt:e.title,sub:[e.place,ago(e.ts)].filter(Boolean).join(' · '),lon:e.lon,lat:e.lat,link:e.link}));
      (a.emergencies||[]).slice(0,4).forEach(x=>al.push({t:'UDARA',c:'#ff3b4e',txt:'SQUAWK '+x.sqk+' · '+(x.cs||x.reg||x.hex)+' · '+(x.type||'?'),sub:ft(x.alt),lon:x.lon,lat:x.lat}));
      (r.chokepoints||[]).filter(x=>x.level==='CRITICAL'||x.level==='HIGH').slice(0,3).forEach(x=>al.push({t:'CHOKE',c:LVC[x.level],txt:x.name+' · '+x.level,sub:(x.mentions||0)+' penyebutan',lon:x.lon,lat:x.lat}));
      ((ex.hz||{}).gdacs||[]).filter(x=>x.level==='RED').slice(0,3).forEach(x=>al.push({t:'GDACS',c:GDC.RED,txt:x.title,sub:[x.country,ago(x.last_ts||x.ts)].filter(Boolean).join(' · '),lon:x.lon,lat:x.lat,link:x.link}));
      ((ex.net||{}).outages||[]).filter(x=>x.level==='BERAT').slice(0,3).forEach(x=>al.push({t:'INTERNET',c:IOC.BERAT,txt:x.name+' · internet padam berat',sub:x.events+' kejadian 24 jam',lon:x.lon,lat:x.lat}));
      ((ex.faa||{}).items||[]).filter(x=>x.kind==='CLS'||x.kind==='GS').slice(0,3).forEach(x=>al.push({t:'FAA',c:FAC[x.kind],txt:x.arpt+' · '+x.label,sub:x.reason||'',lon:x.lon,lat:x.lat}));
      const alertCard=h('div',{class:'gf-sum gf-al'},h('div',{class:'gf-h'},'PERINGATAN AKTIF · SEMUA LAYER · '+al.length),
        ...(al.length?al.map(x=>h(x.link?'a':'div',{class:'al-r',href:x.link||null,target:x.link?'_blank':null,rel:'noopener',onmouseenter:fo(x.lon,x.lat,2.6)},
          h('span',{class:'al-t',style:{'--c':x.c}},x.t),h('span',{class:'pl'},x.txt),x.sub?h('span',{class:'mut'},x.sub):null)):[h('div',{class:'mut'},'Tidak ada peringatan kritis saat ini.')]));
      const top=Object.entries(r.risk||{}).sort((x,y)=>y[1].score-x[1].score).slice(0,8);
      const ev=[];
      (r.events||[]).forEach(e=>ev.push({k:'RISK',c:SEVC[e.sev]||'#3b82f6',e,sev:e.sev}));
      (sv.incidents||[]).forEach(e=>ev.push({k:'MARITIM',c:'#f5b544',e,sev:e.sev}));
      (a.news||[]).forEach(e=>ev.push({k:'UDARA',c:'#46d9ff',e,sev:e.sev}));
      (c.news||[]).forEach(e=>ev.push({k:'SIBER',c:CYC,e}));
      (c.press||[]).forEach(e=>ev.push({k:'SIBER',c:'#ffb86b',e:Object.assign({},e,{place:e.country,source:e.domain})}));
      ev.sort((x,y)=>(y.e.ts||0)-(x.e.ts||0));
      const seenT=new Set(),evs=ev.filter(x=>{const t=String(x.e.title||'').toLowerCase().replace(/\s+/g,' ').slice(0,90);if(!t||seenT.has(t))return false;seenT.add(t);return true}).slice(0,120);
      put(kpis,alertCard,
        top.length?h('div',{class:'gf-sum'},h('div',{class:'gf-h'},'TOP COUNTRY RISK'),...top.map(([n,x])=>h('span',{class:'chip',style:{borderColor:(RISKC[x.level]||RISKC.LOW)[0],color:(RISKC[x.level]||RISKC.LOW)[0]}},n+' · '+x.level))):null,
        pizzaCard(ex.pizza),quakeBox(r.quakes||[]),hazardCard(ex.hz),
        h('div',{class:'gf-h',style:{padding:'8px 10px 2px'}},'ARUS PERISTIWA GABUNGAN · '+evs.length),
        ...(evs.length?evs.map(x=>h(x.e.link?'a':'div',{class:'feed',href:x.e.link||null,target:x.e.link?'_blank':null,rel:'noopener',style:{padding:'7px 10px',borderLeft:'3px solid '+x.c},
            onmouseenter:()=>x.e.lat!=null&&gl.focus(x.e.lon,x.e.lat,Math.max(gl.k,2.4))},
          h('div',{class:'m'},h('span',{class:'gtag',style:{'--c':x.c}},x.k),x.sev?T.badge(x.sev):null,x.e.place?h('span',null,x.e.place):null,x.e.source?h('span',null,x.e.source):null,
            h('span',{class:'acc'},ago(x.e.ts)),hz(x.e.title,x.e.place)),h('div',{class:'tt'},x.e.title))):[h('div',{class:'msg'},'Menunggu feed berita…')]));
    }
    A=T.geoGlobe(box,{mem:'geo.risk',merged:true,zoneHint:'klik = GOD EYES di zona ini',onData,
      onLoading:()=>put(h('div',{class:'msg'},'Memuat…')),
      onZone:z=>{if(z&&z.lon!=null)eyeAt(z.lon,z.lat,2.2e5);else if(z&&z.id)location.hash='#live/'+z.id},
      onError:(id,e)=>put(h('div',{class:'msg err'},e.message))});
    gl=A.gl;stat=A.stat;T._globe=gl;
    const gt=T.state['geo.risk.goto'];if(gt){delete T.state['geo.risk.goto'];gl.focus(gt.lon,gt.lat,gt.k)}
  }
};
})();
