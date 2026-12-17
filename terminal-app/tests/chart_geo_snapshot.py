"""Potret geometri SEMUA alat gambar MENU CHART pada lingkungan sintetis yang tetap (bar, skala, ukuran plot sama persis).

Dipakai untuk membuktikan bahwa perubahan dialog/opsi gaya tidak mengubah gambar lama: setiap alat digambar dengan gaya
pabrik, gaya pabrik + teks + terpilih, dan semua opsi ya/tidak dibalik. Hasil primitif (garis, poligon, teks, ...) dibulatkan
lalu di-hash per alat & varian.

    MOCK_KEYS=1 python tests/run_mock_server.py 8765 &
    python tests/chart_geo_snapshot.py out.json            # tulis potret
    python tests/chart_geo_snapshot.py out.json base.json  # bandingkan dengan potret lama (exit 1 bila berbeda)
"""
import hashlib
import json
import os
import sys
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://127.0.0.1:8765")

SNAP_JS = r"""(FLIPS)=>{
const CT=T.CT,CE=T.CE,N=400,sec=3600,t0=1699999200,pw=1000,ph=600,bs=8,lim=N-1,lo=80,hi=130;
const f=k=>100+10*Math.sin(k/15)+3*Math.sin(k/4.7)+k*0.02;
const bars=[];for(let i=0;i<N;i++){const o=f(i),c=f(i+0.8),hh=Math.max(o,c)+0.6+0.4*Math.abs(Math.sin(i)),l=Math.min(o,c)-0.6-0.3*Math.abs(Math.cos(i));
  bars.push([t0+i*sec,o,hh,l,c,1000+500*Math.sin(i/7)])}
const x=i=>pw-(lim-i+0.5)*bs,ix=X=>lim+0.5-(pw-X)/bs,y=p=>ph*(hi-p)/(hi-lo),py=Y=>hi-Y*(hi-lo)/ph,it=t=>(t-t0)/sec,ti=i=>t0+Math.round(i)*sec;
const th={bg:'#0b0f17',text:'#c8d0dc',sel:'#4c8dff',tz:'UTC',fs:11};
const E0={c:null,pw,ph,th,prec:2,tf:'H1',sec,tz:'UTC',bs,lim,bars,hasVol:true,sel:null,hov:null,
  fp:v=>CE.fmtPrice(v,2),x,i:ix,y,p:py,xt:t=>x(it(t)),it,ti};
const T_=k=>t0+k*sec;
const PTS=[{t:T_(200),p:105},{t:T_(260),p:118},{t:T_(300),p:98},{t:T_(330),p:112},{t:T_(350),p:101},{t:T_(370),p:115},{t:T_(385),p:104}];
const ptsFor=(name,tl)=>{
  if(tl.scr)return [{t:0.3,p:0.4}];
  if(name==='long')return [{t:T_(300),p:105},{t:T_(340),p:112},{t:T_(340),p:101}];
  if(name==='short')return [{t:T_(300),p:105},{t:T_(340),p:98},{t:T_(340),p:109}];
  if(name==='barpat')return [{t:T_(200),p:105},{t:T_(240),p:118},{t:T_(300),p:110}];
  const n=tl.n>0?tl.n:5;return PTS.slice(0,n).map(q=>({t:q.t,p:q.p}));
};
const rnd=(k,v)=>k==='_box'||k==='_a'||k==='_b'?undefined:typeof v==='number'?Math.round(v*1000)/1000:v;
// opsi ya/tidak versi awal (dibalik semua pada varian "flip"); opsi baru diuji terpisah pada varian "neu"
const LEG=new Set(['el','er','b','st','lbl','pr','rev','tl','fill','mid','bd','show','ang','ah','cl']);
const NEU={al:true,ar:true,mp:true,pl:true,stP:false,stA:false,stp:'c',sta:false,it:true,fon:false,bgon:false,bdon:true,bdc:'#ff0000',
  tah:'r',tav:'b',mc:'#00ff00',mw:2,md:0,tlc:'#123456',tlw:3,tld:2,one:true,oc:'#abcdef',pct:true,lp:'c',lpv:'t',lfs:14};
const out={},flips={};
for(const name of Object.keys(CT.TOOLS).sort()){
  const tl=CT.TOOLS[name],defS=tl.def||{};
  const bools=FLIPS&&FLIPS[name]?FLIPS[name]:(tl.props||[]).filter(k=>LEG.has(k));flips[name]=bools;
  const neu=Object.fromEntries((tl.props||[]).filter(k=>k in NEU).map(k=>[k,NEU[k]]));
  const variants={def:{s:{},txt:undefined,sel:false},txt:{s:{},txt:'Uji teks\nbaris 2',sel:true},flip:{s:Object.fromEntries(bools.map(k=>[k,!defS[k]])),txt:'Uji',sel:false}};
  if(Object.keys(neu).length)variants.neu={s:neu,txt:'Uji',sel:true};
  for(const [vn,v] of Object.entries(variants)){
    const D={id:'d1',tool:name,pts:ptsFor(name,tl),s:JSON.parse(JSON.stringify(v.s))};if(v.txt!==undefined)D.txt=v.txt;
    const E=Object.assign({},E0,{sel:v.sel?'d1':null});
    const P=tl.scr?D.pts.map(q=>({x:q.t*pw,y:q.p*ph})):D.pts.map(q=>({x:E.xt(q.t),y:E.y(q.p)}));
    const S=Object.assign({},tl.def,D.s);
    let prims,hd;try{prims=tl.geo(P,D,S,E)||[]}catch(e){prims='ERR '+e.message}
    try{hd=tl.noh?[]:tl.hdl?tl.hdl(P,D,S,E):P.map((p,i)=>({x:p.x,y:p.y,k:i}))}catch(e){hd='ERR '+e.message}
    out[name+'/'+vn]=JSON.stringify({prims,hd},rnd);
  }
}
return {out,flips}}"""


def snapshot(flips=None):
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1400, "height": 800})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(BASE + "/?key=admin-test#market/chart")
        pg.wait_for_function("()=>window.T&&T.CT&&T.CT.TOOLS&&Object.keys(T.CT.TOOLS).length>80&&T.CT.PROPS", timeout=30000)
        res = pg.evaluate(SNAP_JS, flips)
        b.close()
        return res["out"], res["flips"], errs


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "chart_geo.json"
    base_doc = None
    if len(sys.argv) > 2:
        with open(sys.argv[2]) as f:
            base_doc = json.load(f)
    res, flips, errs = snapshot(base_doc.get("flips") if base_doc else None)
    hashes = {k: hashlib.sha1(v.encode()).hexdigest()[:16] for k, v in sorted(res.items())}
    with open(out, "w") as f:
        json.dump({"hash": hashes, "flips": flips, "raw": res}, f, indent=0, sort_keys=True)
    bad = [k for k, v in res.items() if '"ERR ' in v or v.startswith('"ERR')]
    print(f"{len(res)} potret ({len(set(k.split('/')[0] for k in res))} alat) -> {out}; error JS: {errs or '-'}; error geo: {bad or '-'}")
    if base_doc:
        base = base_doc["hash"]
        diff = [k for k in sorted(base) if not k.endswith('/neu') and base.get(k) != hashes.get(k)]
        extra = sorted(set(hashes) - set(base))
        print(("SAMA PERSIS" if not diff else f"BERBEDA: {len(diff)} -> {diff[:40]}") + f" ({len(base)} potret lama; {len(extra)} potret opsi baru)")
        sys.exit(1 if diff else 0)
    sys.exit(1 if errs or bad else 0)


if __name__ == "__main__":
    main()
