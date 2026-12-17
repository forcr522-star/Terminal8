// =====================================================================================================================
// MARKET › CHART · pemuat
//   Tab "Chart" di menu MARKET (Chart · Heatmap; tab bawaan, pengganti Overview), terbuka untuk admin & user TANPA login
//   tambahan (cukup kunci akses terminal). Berkas chart (chart/*.js + chart.css, ±330 KB; ±105 KB terkompresi) baru
//   diunduh saat tab Chart dibuka. Aset yang dibuka dari menu lain (T.openAsset: ticker, dashboard, pencarian) tampil
//   di chart aktif sebagai pair setaranya (peta "uni" katalog server).
//   PEMILIK DATA: admin = "admin" (satu set data di semua perangkat admin). User = alamat IP-nya: gambar, template &
//   tata letak setiap alamat IP tersimpan terpisah di database server — IP lain tidak pernah melihat / mengubahnya.
//   /api/chart/me memberi token halaman (owner + tanda tangan server): selama halaman terbuka data tetap milik IP saat
//   chart dibuka, walau IP berganti di tengah jalan. Muat ulang = pemilik dihitung lagi dari IP saat itu.
//   Alamat lama #chart (menu CHART di sidebar versi sebelumnya) diarahkan ke #market/chart.
// =====================================================================================================================
(function(){
const h=T.h;
const FILES=['chart/engine.js','chart/store.js','chart/tools.js','chart/tooldefs.js','chart/props.js','chart/app.js','chart/data.js'];
const ver=()=>window.__V?'?v='+encodeURIComponent(window.__V):'';
let P=null;
// skrip diunduh paralel tetapi dijalankan berurutan (async=false), CSS ditunggu agar ukuran chart benar sejak awal
T.loadChart=()=>P||(P=new Promise((ok,no)=>{
  if(T.CA&&T.CA.mount){ok(T.CA);return}
  let left=FILES.length+1,failed=false;
  const done=()=>{if(!failed&&--left===0)T.CA&&T.CA.mount?ok(T.CA):fail(new Error('modul chart tidak lengkap'))};
  const fail=e=>{if(failed)return;failed=true;P=null;no(e)};
  if(document.getElementById('ca-css'))left--;
  else{const l=h('link',{id:'ca-css',rel:'stylesheet',href:'chart/chart.css'+ver()});l.onload=done;l.onerror=()=>{l.remove();fail(new Error('gagal memuat chart.css'))};document.head.append(l)}
  for(const f of FILES){
    const s=document.createElement('script');s.src=f+ver();s.async=false;
    s.onload=done;s.onerror=()=>{s.remove();fail(new Error('gagal memuat '+f))};document.head.append(s);
  }
}));

// ------------------------------------------------------------------ alamat: #market/chart (bisa dimuat ulang / dibagikan)
// alamat lama #chart -> #market/chart. Pendengar ini terdaftar SEBELUM boot.js, jadi boot langsung membaca alamat yang benar.
const legacy=()=>{if(location.hash.split('/')[0]==='#chart'){try{history.replaceState(null,'','#market/chart')}catch(e){location.hash='#market/chart'}}};
legacy();addEventListener('hashchange',legacy);

// ------------------------------------------------------------------ rute /api/chart/me|owners (bukan endpoint snapshot: fetch
// langsung tanpa cache; 401 = sesi terminal habis). Token halaman ikut dikirim (header X-Chart-Owner).
async function get(path,opt){
  opt=Object.assign({credentials:'same-origin',cache:'no-store'},opt||{});
  const tok=T.CS&&T.CS.tok;if(tok&&path!=='chart/me')opt.headers=Object.assign({'X-Chart-Owner':tok},opt.headers||{});
  const r=await fetch('/api/'+path,opt);
  if(r.status===401){location.reload();throw new Error('Sesi berakhir. Memuat ulang…')}
  let j=null;try{j=await r.json()}catch(e){}
  if(!j)throw new Error('Server tidak menjawab (HTTP '+r.status+'). Coba lagi.');
  if(j.owner_changed&&T.CS)T.CS.lost(tok);
  if(j.error){const e=new Error(j.error);e.status=r.status;throw e}
  return j;
}
const post=(path,body)=>get(path,{method:'POST',headers:{'Content-Type':'application/json','X-Terminal-Chart':'1'},body:JSON.stringify(body)});
T.chartApi={get,post};

// ------------------------------------------------------------------ tab MARKET › Chart
T.Views.marketChart=function(body,opt){
  const g=T.gen,host=h('div',{class:'ca-host'});
  let asset=opt&&opt.asset?String(opt.asset):'';            // dipakai sekali (pembukaan pertama), lalu tersimpan di workspace
  body.replaceChildren(host);
  const live=()=>g===T.gen&&host.isConnected;
  let CA=null;
  T.timers.push(()=>{if(CA&&CA.host===ctl)CA.host=null;if(T.CS&&T.CS.onLost===lost)T.CS.onLost=null});
  const busy=txt=>host.replaceChildren(h('div',{class:'ca-hmsg msg loading'},h('span',{class:'spin'}),txt));
  const fail=e=>{if(live())host.replaceChildren(h('div',{class:'ca-hmsg msg err'},'Chart gagal dimuat: '+e.message+'. Buka tab Chart lagi atau muat ulang halaman.'))};
  busy('Memuat chart…');
  Promise.all([T.loadChart(),get('chart/me')]).then(([ca,me])=>{if(!live())return;CA=ca;CA.host=ctl;T.CS.onLost=lost;open(me)}).catch(fail);

  function open(me){
    if(!live())return;
    host.replaceChildren();
    CA.mount(host,me,{asset});asset='';
  }
  // alamat IP berganti & token halaman tidak sah lagi (server 409 owner_changed): chart dibuka ulang dengan data IP
  // sekarang. Perubahan yang belum terkirim tetap di browser (localStorage pemilik lama) dan terkirim begitu pemilik
  // yang sama dipakai lagi di browser ini — tidak pernah tercampur ke data IP lain.
  let lostAt=0,reopening=false;
  function lost(){
    if(!live()||reopening)return;
    if(Date.now()-lostAt<15000){if(CA&&CA.cur)CA.cur.destroy();fail(new Error('alamat IP berubah-ubah'));return}
    lostAt=Date.now();
    T.toast('Alamat IP berubah','Chart dibuka ulang dengan data untuk alamat IP ini. Data alamat IP sebelumnya tetap tersimpan.','info',7000);
    ctl.reopen();
  }
  const ctl={
    reopen:()=>{
      if(!live()||reopening)return;
      reopening=true;if(CA&&CA.cur)CA.cur.destroy();busy('Memuat chart…');
      get('chart/me').then(me=>{reopening=false;open(me)}).catch(e=>{reopening=false;fail(e)});
    },
  };
};
// tab MARKET yang aktif dicatat di alamat (#market/chart, #market/heatmap) tanpa memicu navigasi ulang: muat ulang
// halaman = tetap di tab yang sama. #market saja = tab Chart (bawaan).
T.Views.marketChart.hash=tab=>{
  if(location.hash.split('/')[0]!=='#market')return;
  const want=tab==='chart'||tab==='heatmap'?'#market/'+tab:'#market';
  if(location.hash!==want){try{history.replaceState(null,'',want)}catch(e){}}
};
})();
