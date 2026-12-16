(function(){
const h=T.h;
function arc(a,b,n=24){
  const mx=(a[0]+b[0])/2,my=(a[1]+b[1])/2,dx=b[1]-a[1],dy=b[0]-a[0],len=Math.hypot(dx,dy),k=Math.min(0.28*len,22);
  const cx=mx+(len?(-dx/len)*k:0)*(dy>=0?1:1),cy=my+(len?(dy/len)*k:0);
  const pts=[];for(let i=0;i<=n;i++){const t=i/n;pts.push([(1-t)*(1-t)*a[0]+2*(1-t)*t*cx+t*t*b[0],(1-t)*(1-t)*a[1]+2*(1-t)*t*cy+t*t*b[1]])}
  return pts;
}
T.Views.supply=function(root){
  let cc='US',flow='X',pairCode=null;
  const bar=h('div',{class:'row',style:{marginBottom:'8px'}});
  // LAYAR PENUH: baris atas = peta rute | peringkat mitra | analisis pasangan (bergulir di dalam panel), baris bawah = 3 panel
  // eksposur. Ponsel / layar pendek: bertumpuk seperti semula (tinggi tetap). Susunan di hud.css (.v-supply).
  const body=h('div',{class:'vfill sc-v'});root.append(bar,body);T.fit(true,'v-supply');
  function go(){
    T.dispose();
    bar.replaceChildren(h('span',{class:'mut'},'REPORTER:'),T.select(T.countries.map(c=>({v:c[0],l:c[0]+' · '+c[1]})),cc,v=>{cc=v;pairCode=null;go()}),
      h('span',{class:'mut',style:{marginLeft:'8px'}},'FLOW MODE:'),T.tabs([{id:'X',label:'Exports'},{id:'M',label:'Imports'}],flow,f=>{flow=f;go()},'sm'));
    bar.lastChild.style.margin=0;
    const wrap=h('div',{class:'vcol vgrow sc-wrap'});body.replaceChildren(wrap);
    T.load(wrap,T.api('supply/overview',{cc,flow}),d=>{
      if(!d.partners.length){wrap.append(h('div',{class:'msg'},'Data perdagangan (BACI/OEC) tidak tersedia untuk reporter/periode ini'));return}
      const name=T.cname(cc);
      wrap.append(h('div',{class:'grid sc-k',style:{gridTemplateColumns:'repeat(auto-fit,minmax(150px,1fr))',marginBottom:'8px'}},
        ...[['Exports',T.big(d.exports,'$')],['Imports',T.big(d.imports,'$')],['Trade balance',T.big(d.balance,'$'),T.cls(d.balance)],['Top-5 concentration',T.fmt(d.concentration,1)+'%'],['Partners',d.partners_count],['Dataset year',d.year]].map(([l,v,c])=>h('div',{class:'kpi'},h('div',{class:'l'},l),h('div',{class:'v '+(c||''),style:{fontSize:'18px'}},v)))));
      const g=h('div',{class:'grid resp vrow vgrow sc-a',style:{gridTemplateColumns:'2fr 1fr',marginBottom:'8px','--fg':'1.3','--mh':'calc(250*var(--u))'}});
      const M=T.panel(`${name} ${flow==='X'?'exports':'imports'} network routes`,{np:1,grow:true,cls:'sc-map',style:{'--fg':'1.45'},bodyStyle:{height:'var(--sc-h)'}}),
        R=T.panel(`Partner ranking (${flow==='X'?'exports':'imports'})`,{np:1,grow:true,cls:'sc-rank',style:{'--fg':'.78'},bodyStyle:{height:'var(--sc-h)'}});
      g.append(M.el,R.el);wrap.append(g);
      const mapEl=h('div',{class:'map',style:{height:'100%'}});M.body.append(mapEl);
      const map=T.map(mapEl,[25,20],2);
      const o=[d.origin.lat,d.origin.lon];
      const mx=d.partners[0].value||1;
      d.partners.forEach(p=>{if(p.lat==null)return;
        L.polyline(arc(o,[p.lat,p.lon]),{color:'#34d399',weight:1+4*p.value/mx,opacity:.55}).bindTooltip(`${p.name}: ${T.big(p.value,'$')}`).addTo(map);
        L.circleMarker([p.lat,p.lon],{radius:4,color:'#34d399',fillOpacity:.9,weight:0}).addTo(map)});
      L.circleMarker(o,{radius:6,color:'#60a5fa',fillOpacity:1}).addTo(map);
      R.body.append(...d.partners.map((p,i)=>h('div',{style:{padding:'6px 10px',borderBottom:'1px solid #121820',cursor:'pointer'},onclick:()=>{pairCode=p.oid;pair.go();P.el.scrollIntoView({behavior:'smooth',block:'nearest'})}},
        h('div',{class:'row'},h('span',{class:'mut'},String(i+1).padStart(2,'0')),h('b',null,p.name),h('span',{style:{marginLeft:'auto'},class:'up'},T.big(p.value,'$'))),
        h('div',{class:'bar2',style:{marginTop:'3px'}},h('i',{style:{width:(p.value/mx*100)+'%',background:'#10b981'}})))));
      // Pasangan dagang: SEMUA mitra di daftar bisa dibuka (BACI/OEC). BACI merekonsiliasi ekspor & impor menjadi satu angka,
      // jadi yang ditampilkan adalah pangsa, peringkat, tren, ketergantungan dua arah dan produk utama — bukan "selisih mirror".
      const P=T.panel('Bilateral pair intelligence · dependency & asymmetry',{grow:true,cls:'sc-pair',style:{'--fg':'1.4',gridColumn:'1/-1'},bodyStyle:{minHeight:'150px'}});
      const opts=d.partners.map(p=>({v:p.oid,l:p.name}));
      const pct=v=>v==null?'n/a':T.fmt(v,1)+'%';
      const yoy=v=>v==null?'':' · '+(v>=0?'+':'')+T.fmt(v,1)+'% YoY';
      const pair={go(){
        const oid=pairCode&&opts.some(o=>o.v===pairCode)?pairCode:opts[0].v;
        const head=extra=>h('div',{class:'row',style:{marginBottom:'8px'}},h('span',{class:'mut'},'PARTNER:'),T.select(opts,oid,v=>{pairCode=v;pair.go()}),extra||null);
        P.body.replaceChildren(head(),h('div',{class:'msg'},'Memuat…'));
        T.api('supply/pair',{cc,oid}).then(x=>{
          if(x.error||x.exports==null&&x.imports==null){P.body.replaceChildren(head(),h('div',{class:'msg'},'Data pasangan tidak tersedia: '+(x.error||'tidak ada arus tercatat')));return}
          const nm=x.partner;
          const kpi=(l,v,sub,c)=>h('div',{class:'kpi'},h('div',{class:'l'},l),h('div',{class:'v '+(c||''),style:{fontSize:'17px'}},v),sub?h('div',{class:'s'},sub):null);
          const k=h('div',{class:'grid',style:{gridTemplateColumns:'repeat(auto-fit,minmax(170px,1fr))',marginBottom:'10px'}},
            kpi(`${cc} → ${nm} · ekspor`,T.big(x.exports,'$'),`${pct(x.ex_share)} ekspor ${cc} · #${x.ex_rank||'–'} dari ${x.n_dest||'–'}${yoy(x.ex_yoy)}`),
            kpi(`${cc} ← ${nm} · impor`,T.big(x.imports,'$'),`${pct(x.im_share)} impor ${cc} · #${x.im_rank||'–'} dari ${x.n_src||'–'}${yoy(x.im_yoy)}`),
            kpi('Bilateral net',T.big(x.net,'$'),x.net>=0?`surplus ${cc}`:`defisit ${cc}`,T.cls(x.net)),
            kpi('Turnover (ekspor + impor)',T.big(x.turnover,'$'),`tahun data ${x.year}`));
          // ketergantungan dua arah: pangsa di sisi mitra vs pangsa di sisi pelapor
          const mx=Math.max(1,x.partner_import_share||0,x.ex_share||0,x.partner_export_share||0,x.im_share||0);
          const bar=(lab,v,col)=>h('div',{class:'pa-row'},h('span',{class:'pa-l'},lab),h('span',{class:'pa-bar'},h('i',{style:{width:(v==null?0:Math.max(1.5,v/mx*100))+'%',background:col}})),h('b',{class:'pa-v'},pct(v)));
          const verdict=(a)=>a==null?h('div',{class:'pa-ver mut'},'asimetri tidak dapat dihitung'):
            h('div',{class:'pa-ver'},Math.abs(a)<1?'seimbang (selisih < 1 pp)':(a>0?`${nm} lebih bergantung pada ${cc}`:`${cc} lebih bergantung pada ${nm}`),h('em',{class:a>0?'up':'dn'},` ${a>0?'+':''}${T.fmt(a,1)} pp`));
          const asym=h('div',{class:'pa'},
            h('div',{class:'pa-h'},`Arus ${cc} → ${nm}`),
            bar(`${nm}: impor dari ${cc}`,x.partner_import_share,'#f5b544'),bar(`${cc}: ekspor ke ${nm}`,x.ex_share,'#46d9ff'),verdict(x.asym_exports),
            h('div',{class:'pa-h',style:{marginTop:'12px'}},`Arus ${nm} → ${cc}`),
            bar(`${nm}: ekspor ke ${cc}`,x.partner_export_share,'#f5b544'),bar(`${cc}: impor dari ${nm}`,x.im_share,'#46d9ff'),verdict(x.asym_imports),
            h('div',{class:'pa-note'},'pp = poin persen. Pangsa lebih besar di satu sisi = sisi itu lebih rentan bila arus terganggu.'));
          const tr=T.chartBox('210px');
          const tops=(lab,rows)=>h('div',{class:'pa-top'},h('div',{class:'pa-h'},lab),...(rows||[]).map(r=>h('div',{class:'pa-tr'},h('span',null,r.name),h('b',null,pct(r.share)))));
          const g3=h('div',{class:'grid resp',style:{gridTemplateColumns:'1.1fr 1fr 1fr',gap:'12px'}},asym,h('div',null,h('div',{class:'pa-h'},'Tren 5 tahun (BACI)'),tr),
            h('div',null,tops(`Produk ${cc} → ${nm} (HS2)`,x.top_exports),tops(`Produk ${nm} → ${cc} (HS2)`,x.top_imports)));
          P.body.replaceChildren(head(h('span',{class:'mut'},`${cc} ⇄ ${nm} · ${x.year} · ${x.source||''}`)),k,g3);
          T.chart(tr,{grid:T.grid({left:44,right:8,top:24,bottom:22}),tooltip:T.tip({valueFormatter:v=>T.big(v,'$')}),legend:{top:0,textStyle:{color:'#8a8f9c',fontSize:10},itemWidth:10,itemHeight:6},
            xAxis:T.axis({type:'category',data:x.trend.map(t=>String(t.year))}),yAxis:T.axis({type:'value',axisLabel:{formatter:v=>T.big(v),color:'#8a8f9c',fontSize:9}}),
            series:[{name:`${cc} → ${nm}`,type:'bar',data:x.trend.map(t=>t.exports),itemStyle:{color:'#46d9ff'}},{name:`${nm} → ${cc}`,type:'bar',data:x.trend.map(t=>t.imports),itemStyle:{color:'#f5b544'}}]});
        }).catch(e=>P.body.replaceChildren(head(),h('div',{class:'msg err'},e.message)));
      }};
      g.append(P.el);pair.go();                  // layar penuh: kolom ke-3 baris atas; bertumpuk: selebar penuh di bawah peta
      const g2=h('div',{class:'grid resp vrow vgrow sc-b',style:{gridTemplateColumns:'1fr 1fr 1fr',marginTop:'8px','--fg':'1','--mh':'calc(200*var(--u))'}});
      const B=T.panel('Partner bubble exposure',{grow:true,bodyStyle:{height:'300px',padding:'4px'}}),H=T.panel('Partner exposure heatmap',{np:1,grow:true,bodyStyle:{height:'300px'}}),S=T.panel('Trade by sector (HS2)',{grow:true,bodyStyle:{height:'300px',padding:'4px'}});
      g2.append(B.el,H.el,S.el);wrap.append(g2);
      const bb=T.chartBox();B.body.append(bb);
      T.chart(bb,{tooltip:{backgroundColor:'#07090c',textStyle:{color:'#e6e1d3'},formatter:p=>`${p.data.name}<br>${T.big(p.data.v,'$')}`},series:[{type:'graph',layout:'force',force:{repulsion:90,gravity:.08},roam:false,label:{show:true,color:'#d1fae5',fontSize:10},itemStyle:{color:'rgba(16,185,129,.25)',borderColor:'#10b981'},
        data:d.partners.slice(0,12).map(p=>({name:p.name,v:p.value,symbolSize:20+60*Math.sqrt(p.value/mx)}))}]});
      const hm=Math.max(1,...d.heat.map(r=>Math.abs(r.net)));
      H.body.append(T.table([{label:'Partner',left:true,get:r=>r.name},{label:'Exp',k:'exp',fmt:v=>T.big(v,'$')},{label:'Imp',k:'imp',fmt:v=>T.big(v,'$')},{label:'Net',html:(_,r)=>`<div class="cell" style="background:${T.heat(r.net,hm)}">${T.big(r.net,'$')}</div>`}],d.heat));
      T.api('supply/sectors',{cc,flow}).then(s=>{const b=T.chartBox();S.body.append(b);
        T.chart(b,{grid:{left:110,right:20,top:6,bottom:16},tooltip:T.tip({trigger:'item'}),xAxis:T.axis({type:'value',axisLabel:{formatter:v=>T.big(v),color:'#8a8f9c'}}),yAxis:T.axis({type:'category',inverse:true,data:s.items.map(i=>i.name),axisLabel:{color:'#9aa3b8',fontSize:9}}),series:[{type:'bar',data:s.items.map(i=>i.value),itemStyle:{color:'#3b82f6'}}]})}).catch(e=>S.body.append(h('div',{class:'msg err'},e.message)));
    });
  }
  go();
};
})();
