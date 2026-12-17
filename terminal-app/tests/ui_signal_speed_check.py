"""Uji UI menu SIGNAL (Chromium): kecepatan buka menu & tab order bawah.
  * respons server dibuat LAMBAT (2,5 dtk, seperti lewat tunnel/Yahoo lambat): kunjungan ulang & setelah prefetch tetap langsung tergambar
  * tab TERBUKA / LIMIT / TERTUTUP: order sementara (bar berjalan) & order lama strategi lain tampil dengan keterangan/lencana

    python tests/run_mock_server.py 8765 &   lalu:   python tests/ui_signal_speed_check.py ./shots
"""
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
BASE = os.environ.get("BASE", "http://127.0.0.1:8765")
ok = []


def check(name, cond, info=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, info if not cond else "")


DELAY = {"ms": 0}
NOW = int(time.time())
ROW = dict(sym="EURUSD", name="EUR/USD", digits=5, mode="intraday", tf="H1", side="LONG", entry=1.1, sl=1.095, tp=[1.105, 1.11, 1.12], rr=[1, 2, 4], risk=0.005,
           weights=[0.5, 0.3, 0.2], be=True, created=NOW - 7200, closed=None, issued=NOW - 3600, expiry_bars=8, max_hold=48, tf_minutes=60, price=1.1002, hits=0,
           strategy="multi", strategy_label="10M")
def one_fmt(o):
    """Format kolom tabel board KOMBINASI (sama dengan signals/one/board.from_multi untuk order lama 10 METODE)."""
    rr = list(o.get("rr") or [None, None])
    return dict(o, E1=o.get("entry"), E2=None, SL=o.get("sl"), TP1=(o.get("tp") or [None])[0], TP2=(o.get("tp") or [None, None])[1], rr=rr[:2],
                type="10M" if o.get("strategy") == "multi" else "A", lots=None, tp1_done=(o.get("hits") or 0) >= 1, e2_filled=False, reentry_no=None)


# order lama 10 METODE & STRATEGI ONE (strategi kini hanya KOMBINASI): tetap tampil di tab yang sama dengan lencana strateginya
ORDERS = dict(
    open=[one_fmt(dict(ROW, id=901, kind="BUY", status="OPEN", db_status="PENDING", prov="Entry tersentuh di bar berjalan · dikonfirmasi saat bar tutup", r=0.04, status_txt="Berjalan"))],
    limit=[one_fmt(dict(ROW, id=902, sym="GBPUSD", kind="SELL LIMIT", side="SHORT", status="PENDING", db_status="PENDING", prov=None, dist_r=0.6, status_txt="Menunggu entry",
                        strategy="one", strategy_label="ONE"))],
    closed=[one_fmt(dict(ROW, id=903, kind="BUY", status="TPMAX", r=3.2, hits=3, closed=NOW - 600, status_txt="TP MAX tercapai"))],
    stats=dict(n=1, win=1.0, sum_r=3.2, avg_r=3.2, float_r=0.04, cancelled=0, fill_rate=1.0, strategy="combo"))


# Waktu diukur DI DALAM halaman (MutationObserver): route handler Python yang tidur tidak ikut terhitung.
ARM = """(sel)=>{window.__t0=performance.now();window.__t1=null;
  const done=()=>{const e=document.querySelector(sel.q);return e&&(!sel.text||e.textContent===sel.text)};
  const mo=new MutationObserver(()=>{if(!window.__t1&&done()){window.__t1=performance.now();mo.disconnect()}});
  mo.observe(document.body,{childList:true,subtree:true,characterData:true});}"""
WAIT = "()=>window.__t1!==null"
TOOK = "()=>window.__t1-window.__t0"


def slow(route):
    time.sleep(DELAY["ms"] / 1000)
    r = route.fetch()
    body = r.text()
    if "/api/signal/board" in route.request.url:
        d = json.loads(body)
        d["orders"] = ORDERS
        body = json.dumps(d)
    route.fulfill(response=r, body=body)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("PW_CHROMIUM") or None)
    ctx = b.new_context(viewport={"width": 1600, "height": 950})
    ctx.route("https://www.youtube.com/**", lambda r: r.fulfill(status=200, content_type="text/javascript", body=""))
    pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/api/signal/**", slow)
    pg.goto(BASE + "/#dashboard"); pg.wait_for_timeout(3000)
    J = pg.evaluate

    # ---- kunjungan pertama (data belum ada di browser): tampil setelah respons datang
    pg.evaluate("location.hash='#signal'")
    pg.wait_for_selector(".sg-row", timeout=30000); pg.wait_for_timeout(1200)
    check("kunjungan pertama: list pair & chart tampil", pg.locator(".sg-row").count() >= 1 and pg.locator(".sg-cc canvas").count() >= 1)
    # ---- tab bawah: order sementara (bar berjalan) di TERBUKA + keterangannya
    tabs = pg.locator(".sg-tabs button").all_inner_texts()
    check("tab TERBUKA (1) / LIMIT (1) / TERTUTUP (1)", tabs[:3] == ["TERBUKA (1)", "LIMIT (1)", "TERTUTUP (1)"], tabs)
    pg.click(".sg-tabs button >> nth=0"); pg.wait_for_timeout(200)
    check("order yang entry-nya tersentuh di bar berjalan tampil di TERBUKA dengan keterangan 'sementara'",
          "bar berjalan" in pg.locator(".sg-orders .sg-prov").first.inner_text() and "BUY" in pg.locator(".sg-orders tbody tr").first.inner_text())
    pg.click(".sg-tabs button >> nth=1"); pg.wait_for_timeout(200)
    check("LIMIT: order lama strategi lain (ONE) tampil dengan lencana + status", pg.locator(".sg-orders .sg-tag.STRAT").inner_text() == "ONE"
          and "Menunggu E1/E2" in pg.locator(".sg-orders tbody tr").first.inner_text())
    pg.click(".sg-tabs button >> nth=2"); pg.wait_for_timeout(200)
    check("TERTUTUP: riwayat dengan hasil & status", "TP MAX tercapai" in pg.locator(".sg-orders tbody tr").first.inner_text())
    pg.screenshot(path=os.path.join(OUT, "signal_tabs.png"))

    # ---- kunjungan ulang dengan server LAMBAT: langsung tergambar dari data tersimpan
    DELAY["ms"] = 2500
    pg.evaluate("location.hash='#macro'"); pg.wait_for_timeout(1500)
    J(ARM, {"q": ".sg-row"})
    pg.evaluate("location.hash='#signal'")
    pg.wait_for_function(WAIT, timeout=15000)
    dt = J(TOOK)
    loading = J("()=>{const m=document.querySelector('.sg-cbox .msg');return m&&m.style.display!=='none'?m.textContent:''}")
    check("kunjungan ulang (server lambat 2,5 dtk): list pair & order tampil < 600 ms", dt < 600, round(dt))
    check("kunjungan ulang: chart langsung tampil (tanpa 'Memuat…')", loading == "" and pg.locator(".sg-cc canvas").count() >= 1, loading)
    pg.wait_for_timeout(3500)

    # ---- prefetch: kursor menyentuh menu SIGNAL -> data diambil sebelum diklik
    pg2 = ctx.new_page()
    pg2.on("pageerror", lambda e: errs.append(str(e)))
    DELAY["ms"] = 0
    pg2.goto(BASE + "/#dashboard"); pg2.wait_for_timeout(3000)
    reqs = []
    pg2.on("request", lambda r: reqs.append(r.url) if "/api/signal/board" in r.url else None)
    pg2.route("**/api/signal/**", slow)
    pg2.hover("#rail a[data-id=signal]"); pg2.wait_for_timeout(2500)
    check("prefetch saat kursor menyentuh menu SIGNAL", len(reqs) >= 1, reqs)
    DELAY["ms"] = 2500
    pg2.evaluate(ARM, {"q": ".sg-row"})
    pg2.evaluate("location.hash='#signal'")
    pg2.wait_for_function(WAIT, timeout=15000)
    dt2 = pg2.evaluate(TOOK)
    check("setelah prefetch: klik SIGNAL langsung tergambar < 600 ms walau server lambat", dt2 < 600, round(dt2))
    pg2.wait_for_timeout(3000)
    # ---- pilih pair lain lalu kembali: pair yang pernah dibuka langsung tergambar
    DELAY["ms"] = 0
    rows = pg2.locator(".sg-row")
    if rows.count() >= 2:
        s2 = rows.nth(1).get_attribute("data-sym")
        pg2.evaluate("document.querySelectorAll('.sg-row')[1].click()"); pg2.wait_for_timeout(2500)
        pg2.evaluate("document.querySelectorAll('.sg-row')[0].click()"); pg2.wait_for_timeout(2500)
        DELAY["ms"] = 2500
        pg2.evaluate(ARM, {"q": ".sg-chead b", "text": s2})
        pg2.evaluate(f"document.querySelector('.sg-row[data-sym={json.dumps(s2)}]').click()")
        pg2.wait_for_function(WAIT, timeout=15000)
        dt3 = pg2.evaluate(TOOK)
        check("pilih pair yang pernah dibuka: chart langsung berganti < 600 ms", dt3 < 600, round(dt3))
        pg2.wait_for_timeout(3000)
    check("tanpa error JavaScript", not errs, errs[:3])
    for pp in (pg, pg2):
        pp.unroute_all(behavior="ignoreErrors")
    b.close()

print(f"\n{sum(ok)}/{len(ok)} lulus")
sys.exit(0 if all(ok) else 1)
