"""Strategi ONE untuk satu pair: data -> engine (bar tertutup saja) -> filter terminal -> jurnal -> payload menu SIGNAL.

Filter dokumen (K1-K6, batas harian, kunci re-entry) dan filter terminal yang bisa dihitung per bar tanpa melihat masa
depan (volume pemicu, lonjakan volatilitas, statistik walk-forward per tipe setup) dijalankan DI DALAM engine. Filter yang
hanya ada "saat ini" - berita/kejadian mendadak (fundamental), batas risiko portofolio, aturan JPY (RM4) dan rugi harian
seluruh akun - diperiksa saat setup akan diterbitkan. Setup yang ditahan dicatat (veto) dan engine diputar ulang tanpa
setup itu, sehingga keadaan engine (K3, batas harian) selalu sama dengan yang benar-benar diterbitkan.
"""
import asyncio
import json
import math
import time
import types

import pandas as pd

from ... import store
from ...universe import BY_SYM
from .. import market as MK
from ..config import MODES, RISK, SWAP_FRAC_PER_DAY, cluster_of
from . import journal as J
from .contract import quote_of, spec_of
from .engine import Engine, lots
from .params import PARAMS, SPREAD_FRAC

ONE_BARS = 4000            # bar tertutup terakhir yang diputar ulang (M5: +-14 hari pasar 24 jam)
# KOMBINASI v4 menahan posisi beberapa hari (batas waktu, signals/orb): jendela putar ulang M5 diperpanjang supaya urutan posisi
# (K3, satu posisi per pair) di akhir jendela sama dengan uji 10 tahun - jendela >= 2x batas waktu posisi.
COMBO_BARS = {"scalp": 12000, "intraday": 4000, "swing": 4000}
MIN_BARS = 300
EQUITY = 10000.0           # contoh ekuitas untuk lot di tampilan (USD); risiko = Risk_Percent dokumen
LIVE = {}                  # key setup -> keadaan live untuk tabel order
VETO_KEY = "one_veto:"


def digits(price):
    p = abs(price or 0)
    return 2 if p >= 1000 else 3 if p >= 100 else 4 if p >= 10 else 5


def _r(v, nd=6):
    if v is None:
        return None
    try:
        f = float(v)
    except Exception:
        return None
    return None if not math.isfinite(f) else round(f, nd)


def completed(df, minutes, now=None, feed_at=None):
    """Bar FINAL saja (signals/market.final_bars): bar berjalan dan bar terbaru yang belum disusul bar berikutnya (sumber
    tertunda / revisi) tidak dipakai - setup live = setup yang akan muncul di uji replay data final. feed_at = waktu data
    diambil dari sumber (data lama dari cache saat sumber gagal: bar yang masih berjalan saat itu bukan bar final)."""
    return MK.final_bars(df, minutes, now, feed_at=feed_at)


# ------------------------------------------------------------------------------------------- veto (filter "saat ini")
def veto_get(sym, mode):
    try:
        v = store.kv_get(f"{VETO_KEY}{sym}:{mode}", []) or []
    except Exception:
        v = []
    return v


def veto_add(sym, mode, key, reason):
    v = [x for x in veto_get(sym, mode) if x.get("key") != key]
    v.append(dict(key=key, reason=reason, at=time.time()))
    try:
        store.kv_set(f"{VETO_KEY}{sym}:{mode}", v[-300:])
    except Exception:
        pass


def live_veto(sym, side, fund):
    """Filter terminal yang hanya bisa dinilai saat ini. None bila lolos."""
    blk = (fund or {}).get("block")
    if blk:
        return f"BERITA: {blk}"
    if J.day_r(PARAMS["Session_TZ_Hours"]) <= -PARAMS["Max_Daily_Loss_R"]:
        return f"RM2: rugi akun hari ini >= {PARAMS['Max_Daily_Loss_R']}R (semua pair)"
    from .. import journal as MJ
    rows_one = J.active_all()
    rows_multi = MJ.active_all()
    n_open = len(rows_one) + len(rows_multi)
    if n_open >= RISK["max_open"]:
        return f"RISIKO: batas posisi terbuka ({RISK['max_open']}) tercapai"
    cl = cluster_of(sym)
    if sum(1 for r in rows_one + rows_multi if cluster_of(r["sym"]) == cl) >= RISK["max_cluster"]:
        return f"RISIKO: batas posisi per cluster {cl} ({RISK['max_cluster']}) tercapai"
    risk_open = len(rows_one) * PARAMS["Risk_Percent"] / 100 + sum(float((r["plan"] or {}).get("risk_pct") or 0) / 100 for r in rows_multi)
    if risk_open + PARAMS["Risk_Percent"] / 100 > RISK["max_open_risk"] + 1e-9:
        return f"RISIKO: batas risiko portofolio ({RISK['max_open_risk'] * 100:.1f}%) tercapai"
    if sym.upper().endswith("JPY"):
        same = [r for r in rows_one if r["sym"].upper().endswith("JPY") and r["side"] == side and r["sym"] != sym]
        if len(same) >= 2:
            return "RM4: sudah 2 pasangan JPY dengan arah yang sama"
    return None


# ------------------------------------------------------------------------------------------- engine
def _costs(a, mode):
    """(spread sebagai pecahan harga, swap per bar) - biaya yang sama untuk engine dan pelacak order jurnal."""
    return SPREAD_FRAC.get(a["cls"], 0.0001), SWAP_FRAC_PER_DAY.get(a["cls"], 0.00001) / max(1, MODES[mode]["bars_per_day"])


def _engine(df, a, mode, veto_keys, combo=False, extra=None, cls=Engine, d1=None, hist=None, orb_cfg=None):
    """Mesin ONE. combo=True: STRATEGI KOMBINASI v4 - setup O (signals/orb): pemicu ORB, arah yang diizinkan = gerbang tren D1
    (d1 = bar D1 tertutup) x arah kelas aset x konsensus 10 METODE gaya ini (signals/combo) sebagai filter K5; kunci setup
    berawalan "K|" sehingga tidak tertukar dengan setup STRATEGI ONE. hist = seluruh bar tertutup (df = ekornya) supaya range
    pembukaan di awal jendela putar ulang dihitung dari data lengkap.
    extra / cls / orb_cfg hanya untuk alat uji (tools/signal_replay.py, tools/combo_backtest.py): parameter varian yang diuji
    dan subkelas pengamat Engine (mencatat filter yang menolak kandidat tanpa mengubah keputusan). Bot live memakai bawaan."""
    cfg = MODES[mode]
    ts = [int(pd.Timestamp(x).timestamp()) for x in df.index]
    sp, swap = _costs(a, mode)
    vol = df["v"].values if "v" in df else None
    bias, info, orb = None, None, None
    params = MK.params(mode)                                       # jam pasar dari data: batal saat tutup (M5/H1), tahan sebelum tutup
    if combo:
        from .. import combo as CB, orb as ORB
        side, info = CB.build(df, mode, key=a["sym"])             # konsensus 10 METODE gaya ini
        params.update(CB.params(mode))
        if mode == "swing" and d1 is None:
            d1 = hist if hist is not None else df
        orb = ORB.inputs(df, d1, a, mode, mode_side=side, cfg=orb_cfg, key=a["sym"], hist=hist)
        bias = orb["bias"]
        info = dict(info or {}, gate=dict(dir=int(orb["gate"][-1]) if len(df) else 0, allowed=int(bias[-1]) if len(df) else 0,
                                          d1=orb["d1"], tradable=orb["tradable"]))
    if extra:
        params.update(extra)
    E = cls(df["o"].values, df["h"].values, df["l"].values, df["c"].values, ts, v=vol, cost=2 * sp, swap_bar=swap, spread_frac=sp,
               bar_sec=cfg["minutes"] * 60, veto=veto_keys, bias=bias, params=params, orb=orb)
    E.combo = info
    return E.run()


def _plan_of(s, E, a, mode, nd, vpu, strategy="one"):
    d = s.as_dict(E.ts)
    lt = lots(EQUITY, PARAMS["Risk_Percent"], d["E1"], d["E2"], d["SL"], vpu, split=d.get("split") or PARAMS["Ladder_Lot_Split"]) if vpu else None
    keep = ("type", "side", "E1", "E2", "SL", "sl_now", "TP1", "TP2", "rr_final", "score", "reentry_no", "invalidation", "tp1_src", "tp2_src",
            "zone", "backup", "pivots", "trigger", "checks", "filters", "atr", "unit", "sl_adjusted", "status", "reason", "exit_reason", "tp1_done",
            "fill_bar", "closed_bar", "mfe", "mae", "entry", "flat_ts", "fill_px", "split")
    out = {k: d.get(k) for k in keep}
    out.update(created_ts=d["created_ts"], expiry_bars=PARAMS["Pending_Expiry_Bars"], digits=nd, tf=MODES[mode]["tf"], tf_minutes=MODES[mode]["minutes"],
               lots=lt, equity=EQUITY, risk_pct=PARAMS["Risk_Percent"], strategy=strategy,
               fill_ts=E.ts[s.fill_bar] if s.fill_bar is not None else None, closed_ts=E.ts[s.closed_bar] if s.closed_bar is not None else None)
    return out


def _live(s, price):
    """R terealisasi + mengambang posisi terbuka (harga terakhir, termasuk bar berjalan)."""
    r_real = s.pnl - s.cost_acc - s.swap_acc
    r_float = 0.0
    if s.status == "OPEN" and price is not None:
        pn = s.d * price
        r_float = sum(g["open"] * (pn - g["entry_n"]) / s.unit for g in s.legs)
    return dict(status=s.status, price=price, r_real=r_real, r_float=r_float, r_total=r_real + r_float, tp1_done=s.tp1_done,
                sl_now=s.px(s.sl_now_n), e2_filled=len(s.legs) > 1, fill_bar=s.fill_bar)


# ------------------------------------------------------------------------------------------- inti sinkron (thread CPU)
def analyze_frame(df_all, sym, mode, fund=None, now=None, use_journal=True, new_ok=None, vpu=None, issue=True, combo=False, feed_at=None,
                  d1_all=None):
    """d1_all = bar D1 aset (gerbang tren KOMBINASI v4 untuk gaya M5/H1; hanya bar D1 yang sudah tutup yang dipakai)."""
    cfg = MODES[mode]
    strat = "combo" if combo else "one"
    a = BY_SYM[sym.upper()]
    mk = MK.state(df_all.index, cfg["minutes"], now, feed_at)      # pasar buka / tutup sekarang (data + jam dinding)
    full = completed(df_all, cfg["minutes"], now, feed_at)
    df = full.iloc[-(COMBO_BARS.get(mode, ONE_BARS) if combo else ONE_BARS):]
    if len(df) < MIN_BARS:
        raise ValueError(f"data {cfg['tf']} tidak cukup untuk strategi ONE ({len(df)} bar, perlu {MIN_BARS})")
    d1 = None
    if combo and mode != "swing" and d1_all is not None and len(d1_all):
        d1 = completed(d1_all, MODES["swing"]["minutes"], now)
    veto = veto_get(a["sym"], mode) if use_journal else []
    veto_keys = {v["key"] for v in veto}

    def run():
        e = _engine(df, a, mode, veto_keys, combo, d1=d1, hist=full if combo else None)
        if mk["open"] is False and e.P.get("Market_Close_Cancel"):
            e.close_market(mk["since"])                            # pasar tutup sekarang: limit batal (= putar ulang sesudah buka)
        return e
    E = run()
    view = E                                                       # riwayat setup & statistik jendela di menu = putar ulang biasa
    if combo and use_journal:
        E = _without_ghosts(E, run, a, mode, veto_keys)            # keputusan (K3/K4, order baru) tanpa posisi hantu
    last = E.n - 1
    price_live = float(df_all["c"].iloc[-1])
    nd = digits(price_live)
    issued, vetoed_now = [], []
    if use_journal:
        done = set()
        # 1) order yang sudah terbit dulu: dari engine bila setup-nya masih sama persis, selain itu dari level jurnal (tracker)
        alien = _sync_rows(E, df, df_all, a, mode, nd, vpu, strat, combo, price_live, now, done, mk, feed_at)
        known = {r["key"]: r for r in J.recent(400, a["sym"], mode)}
        # setup yang sama (strategi, tipe, arah, bar pembuatan) tidak diterbitkan dua kali walau levelnya berubah karena revisi data
        seen = {_ident(_is_combo_key(r["key"]), r["type"], r["side"], r["bar_ts"]) for r in known.values()}
        for _ in range(3):                                         # terbitkan setup PENDING baru; veto -> putar ulang tanpa setup itu
            fresh = [s for s in E.active if s.status == "PENDING" and s.key not in known and s.key not in veto_keys
                     and _ident(combo, s.type, "BUY" if s.d > 0 else "SELL", str(df.index[s.created])) not in seen]
            if not fresh or not issue or mk["open"] is False or (new_ok is not None and not new_ok()):
                break                                              # pasar tutup: tidak ada order baru (akan langsung batal)
            changed = False
            for s in fresh:
                why = _k3_alien(s, alien) or live_veto(a["sym"], "BUY" if s.d > 0 else "SELL", fund)
                if why:
                    veto_add(a["sym"], mode, s.key, why)
                    veto_keys.add(s.key)
                    vetoed_now.append(dict(key=s.key, type=s.type, side="BUY" if s.d > 0 else "SELL", reason=why))
                    changed = True
            if changed:
                E = run()
                continue
            for s in fresh:
                plan = _plan_of(s, E, a, mode, nd, vpu, strat)
                rid = J.create(s.key, a["sym"], mode, s.type, "BUY" if s.d > 0 else "SELL", str(df.index[s.created]), plan)
                issued.append(rid)
                known[s.key] = J.by_key(s.key)
            break
        _sync_rows(E, df, df_all, a, mode, nd, vpu, strat, combo, price_live, now, done, mk, feed_at)   # 2) order yang baru terbit (keadaan live)
    out = build_payload(E, df, df_all, a, mode, fund, nd, vpu, issued, vetoed_now, veto, strat, view=view)
    out["market"] = dict(mk, cancel_on_close=bool(E.P.get("Market_Close_Cancel")), close_soon=E.close_soon(E.n - 1))
    if mk["open"] is False and out["signal"] == "WAIT":
        out["reason"] = f"PASAR TUTUP sejak {MK.hhmm(mk['since'])} UTC (tidak ada perdagangan {mk['idle_min']:.0f} mnt) - analisa berlanjut saat pasar buka"
    return out


# ------------------------------------------------------------------------------------------- sinkron order jurnal
def _is_combo_key(key):
    return str(key or "").startswith("K|")


def _ident(combo, typ, side, bar_ts):
    """Identitas setup tanpa harga: engine memasang paling banyak satu setup per bar, jadi (strategi, tipe, arah, bar) = setup yang sama."""
    return bool(combo), str(typ), str(side), str(bar_ts)


def _same_setup(row, s):
    """Setup putar ulang = order jurnal bila semua levelnya sama persis (kunci hanya memuat E1; SL/TP bisa berbeda bila data direvisi)."""
    pl = row["plan"] or {}
    for k, v in (("E1", s.px(s.E1n)), ("E2", s.px(s.E2n)), ("SL", s.px(s.info.get("SL0n"))), ("TP1", s.px(s.TP1n)), ("TP2", s.px(s.TP2n))):
        p = pl.get(k)
        if p is None or v is None:
            if p is None and v is None:
                continue
            return False
        if abs(float(p) - float(v)) > 1e-9 * max(1.0, abs(float(v))):
            return False
    return True


GHOST = {}                 # KOMBINASI: kunci setup putar ulang yang tidak pernah diterbitkan, per (pair, gaya) - lihat _without_ghosts
GHOST_MAX = 2000


def _without_ghosts(E, run, a, mode, veto_keys):
    """KOMBINASI v4 menahan posisi berhari-hari (batas waktu), jadi slot K3 (satu posisi per pair) di putar ulang jendela bisa
    ditempati posisi "hantu": setup yang lahir SEBELUM bar terakhir tetapi tidak pernah diterbitkan (bot belum berjalan saat itu,
    atau awal jendela memotong urutan posisi sehingga putar ulang mengambil setup yang di uji penuh tertahan posisi lain). Hantu
    menahan sinyal baru padahal tidak ada order nyata. Putar ulang diulang tanpa hantu (seperti veto) sampai stabil, sehingga slot
    K3 = order jurnal yang benar-benar aktif (order jurnal yang tidak dikenal putar ulang tetap menahan lewat _k3_alien) dan bot
    yang berjalan terus menerbitkan urutan posisi yang sama dengan uji 10 tahun (keputusan di ujung jendela = keputusan uji penuh).
    Kunci hantu disimpan di memori (bukan daftar veto yang tampil di menu)."""
    issued = {r["key"] for r in J.recent(400, a["sym"], mode)}
    gk = GHOST.setdefault((a["sym"], mode), set())
    if len(gk) > GHOST_MAX:                                        # kunci lama di luar jendela: dikenali ulang bila perlu
        gk.clear()
    known = gk - issued                                            # hantu dari putaran sebelumnya: langsung dibuang (1 putaran)
    for _ in range(12):
        g = {s.key for s in E.setups if s.created < E.n - 1 and s.key not in issued and s.key not in veto_keys}
        if not g:
            break
        g |= known - veto_keys
        known = set()
        gk |= g
        veto_keys |= g
        E = run()
    return E


def _k3_alien(s, alien):
    """K3 di tingkat jurnal: order aktif yang tidak dikenal putar ulang engine tetap menempati slot "satu setup aktif per pair"."""
    for row, x in alien:
        if s.type != "E" or x.d == s.d:
            return f"K3: order #{row['id']} ({row['type']} {row['side']}) di pair ini masih aktif"
    return None


def _track_ctx(df_all, a, mode, combo, now=None, bos=(), feed_at=None):
    """Bar tertutup, parameter & biaya untuk melacak order dari level jurnalnya sendiri (tracker.track) - sama untuk analisa
    penuh (_sync_rows) dan pelacak harga (track_market_rows)."""
    from . import tracker as TR
    full = completed(df_all, MODES[mode]["minutes"], now, feed_at)
    P = dict(PARAMS, **MK.params(mode))
    if combo:
        from .. import combo as CB
        P.update(CB.params(mode))
    sp, swap = _costs(a, mode)
    return dict(o=full["o"].values, h=full["h"].values, l=full["l"].values, c=full["c"].values, ts=TR.epochs(full.index), P=P,
                cost=2 * sp, swap=swap, bos=bos, last=full.index[-1] if len(full) else None)


def _track_row(row, ctx, bar_sec):
    """Satu order jurnal dilacak dari levelnya sendiri pada bar tertutup `ctx`; jurnal diperbarui bila keadaannya berubah.

    Mengembalikan (setup, ok). setup None = bar pembuatannya tidak ada lagi di data (limit yang sudah lewat masa berlakunya ->
    EXPIRED). ok False = data ini lebih lama dari isi yang sudah tercatat (order OPEN, tetapi waktu isinya belum ada di data):
    jurnal & keadaan live tidak ditimpa. Dulu order kembali ke PENDING lalu "terisi" lagi (notifikasi terisi dua kali) bila dua
    analisa dengan data berbeda umur bergantian menulis jurnal."""
    from . import tracker as TR
    ts = ctx["ts"]
    s, _x = TR.track(row, ctx["o"], ctx["h"], ctx["l"], ctx["c"], ts, ctx["P"], cost=ctx["cost"], swap_bar=ctx["swap"],
                     bos=ctx["bos"], bar_sec=bar_sec)
    if s is None:                                              # bar pembuatan sudah tidak ada di data sumber
        pl = row["plan"] or {}
        exp = int(pl.get("expiry_bars") or PARAMS["Pending_Expiry_Bars"])
        last_ts = ts[-1] if ts else 0
        if row["status"] == "PENDING" and pl.get("created_ts") is not None and last_ts - int(pl["created_ts"]) > (exp + 1) * bar_sec:
            J.update(row["id"], "EXPIRED", 0.0, note=f"C1: tidak terisi dalam {exp} bar (riwayat bar sejak order dibuat tidak tersedia lagi)")
        return None, True
    if row["status"] == "OPEN" and s.status == "PENDING":
        return s, False
    if s.status != row["status"] or s.status in J.ACTIVE:
        closed_at = ts[s.closed_bar] + bar_sec if s.closed_bar is not None else None
        J.update(row["id"], s.status, (s.pnl - s.cost_acc - s.swap_acc) if s.status not in J.CANCELLED else 0.0,
                 plan=TR.plan_update(row["plan"], s, ts), note=s.reason, closed_at=closed_at)
    return s, True


def _sync_rows(E, df, df_all, a, mode, nd, vpu, strat, combo, price_live, now, done, mk=None, feed_at=None):
    """Perbarui order aktif jurnal untuk pair, gaya & mesin (ONE / KOMBINASI) ini; id di `done` dilewati lalu ditambahkan.

    - Setup masih dihasilkan putar ulang dengan level sama persis -> status dari engine (konsisten dengan uji replay).
    - Selain itu (setup hilang dari putar ulang, level berbeda, atau engine "membatalkan" isi yang sudah tercatat) -> order
      dilacak dari level jurnalnya sendiri (tracker.track) pada semua bar tertutup sejak order dibuat. Dulu order seperti ini
      dibiarkan: limit tetap "Menunggu E1/E2" selamanya walau harga sudah melewati SL / masa berlakunya habis.
    - Pasar TUTUP sekarang (mk.open False: >= Market_Gap_Min menit tanpa perdagangan, sumber data segar) -> limit yang belum
      terisi dibatalkan dengan alasan "PASAR TUTUP" (gaya M5/H1). Putar ulang sesudah pasar buka memberi hasil yang sama
      (Engine.step membatalkan limit pada celah data).
    Mengembalikan [(baris, setup)] order aktif yang tidak dikenal engine (untuk K3 di tingkat jurnal)."""
    cfg = MODES[mode]
    bar_sec = cfg["minutes"] * 60
    eng = {s.key: s for s in E.setups}
    run = df_all[df_all.index > df.index[-1]]                      # bar yang masih berjalan (hanya untuk tampilan sementara)
    ctx = None
    alien = []
    shut = bool(mk and mk.get("open") is False and E.P.get("Market_Close_Cancel"))
    for row in J.active_all(a["sym"]):
        if row["mode"] != mode or _is_combo_key(row["key"]) != combo or row["id"] in done:
            continue
        done.add(row["id"])
        s = eng.get(row["key"])
        if s is not None and (not _same_setup(row, s) or (row["status"] == "OPEN" and s.status in ("PENDING",) + J.CANCELLED)):
            s = None
        if s is not None:
            r = s.pnl - s.cost_acc - s.swap_acc
            plan = _plan_of(s, E, a, mode, nd, vpu, strat)
            if s.status != row["status"] or s.status in J.ACTIVE:
                closed_at = E.ts[s.closed_bar] + bar_sec if s.closed_bar is not None and s.status not in J.ACTIVE else None
                J.update(row["id"], s.status, r if s.status not in J.CANCELLED else 0.0, plan=plan, note=s.reason, closed_at=closed_at)
        else:
            if ctx is None:
                ctx = _track_ctx(df_all, a, mode, combo, now, [(ev["dir"], E.ts[ev["bar"]]) for ev in E.S.bos], feed_at)
            s, ok = _track_row(row, ctx, bar_sec)
            if s is None:
                LIVE.pop(row["key"], None)
                continue
            if s.status in J.ACTIVE:
                alien.append((row, s))
            if not ok:                                             # data lebih lama dari jurnal: keadaan order tidak ditimpa
                continue
        st = s.status
        if shut and st == "PENDING":                              # pasar tutup sekarang: limit dipindah ke TERTUTUP
            why = MK.close_reason(mk["since"], int(E.P.get("Market_Gap_Min") or MK.GAP_MIN))
            J.update(row["id"], "CANCEL", 0.0, note=why, closed_at=mk["since"])
            alien[:] = [x for x in alien if x[0]["id"] != row["id"]]
            st = "CANCEL"
        if st in J.ACTIVE:
            LIVE[row["key"]] = dict(_live(s, price_live), sym=a["sym"], asof=int(time.time()), prov=provisional(s, run))
        else:
            LIVE.pop(row["key"], None)
    return alien


def _is_market(row):
    return _is_combo_key(row["key"]) and (row["plan"] or {}).get("entry") == "market"


def track_market_rows(df_all, sym, mode, now=None, feed_at=None):
    """Pelacak HARGA order KOMBINASI v4 (order market setup O) untuk satu pair & gaya: hanya bar harga tertutup - tanpa berita,
    fundamental, konsensus 10 METODE atau putar ulang engine.

    Order market selalu dilacak dari level jurnalnya sendiri di analisa penuh (_sync_rows -> _track_row: setup putar ulang tidak
    pernah "sama persis" dengan order market karena order market tidak punya E2), dengan bar, parameter & biaya yang sama
    (_track_ctx) - hasil di sini = hasil analisa penuh. Bedanya: tidak ikut tertahan saat sumber berita/fundamental atau jalur
    analisa lambat. Dulu pelacak order KOMBINASI menjalankan analisa penuh (batas 180 dtk) hanya untuk memeriksa SL/TP: satu
    sumber lambat -> batas waktu terlewati -> posisi tetap "berjalan" walau sudah kena SL, dan slot K3 (satu posisi per pair)
    tertahan sehingga tidak ada sinyal baru. Dijalankan di jalur CPU (cpu.run), berurutan dengan analyze_frame, sehingga jurnal
    tidak ditulis bersamaan. Mengembalikan jumlah order aktif KOMBINASI pair & gaya ini yang BUKAN order market (limit versi
    lama: tetap dilacak analisa penuh)."""
    a = BY_SYM[sym.upper()]
    cfg = MODES[mode]
    rows = [r for r in J.active_all(a["sym"]) if r["mode"] == mode and _is_combo_key(r["key"])]
    mine = [r for r in rows if _is_market(r)]
    if not mine:
        return len(rows)
    ctx = _track_ctx(df_all, a, mode, True, now, (), feed_at)
    if ctx["last"] is None:
        return len(rows)
    bar_sec = cfg["minutes"] * 60
    mk = MK.state(df_all.index, cfg["minutes"], now, feed_at)
    shut = bool(mk.get("open") is False and ctx["P"].get("Market_Close_Cancel"))
    run = df_all[df_all.index > ctx["last"]]
    price_live = float(df_all["c"].iloc[-1])
    for row in mine:
        s, ok = _track_row(row, ctx, bar_sec)
        if s is None:
            LIVE.pop(row["key"], None)
            continue
        if not ok:
            continue
        st = s.status
        if shut and st == "PENDING":                              # pasar tutup sekarang: order yang belum terisi batal (sama dengan _sync_rows)
            J.update(row["id"], "CANCEL", 0.0, note=MK.close_reason(mk["since"], int(ctx["P"].get("Market_Gap_Min") or MK.GAP_MIN)),
                     closed_at=mk["since"])
            st = "CANCEL"
        if st in J.ACTIVE:
            LIVE[row["key"]] = dict(_live(s, price_live), sym=a["sym"], asof=int(time.time()), prov=provisional(s, run))
        else:
            LIVE.pop(row["key"], None)
    return len(rows) - len(mine)


def fib_out(E, ts, nd, mode):
    """Fib ekspansi pada leg aktif bar terakhir (signals/fibx): level untuk chart + zona harga sekarang. None bila tidak ada leg
    yang sedang ekspansi. Kausal: hanya bar tertutup."""
    from .. import fibx
    try:
        f = fibx.snapshot(E.h, E.l, E.c, E.atr, ts)
    except Exception:
        return None
    if not f:
        return None
    for lv in f["levels"]:
        lv["price"] = _r(lv["price"], nd)
    f["H"], f["L"] = _r(f["H"], nd), _r(f["L"], nd)
    return f


def provisional(s, run):
    """Keadaan SEMENTARA setup aktif pada bar yang masih berjalan (tidak ditulis ke jurnal; status final tetap dari engine
    pada bar tutup). PENDING: E1 tersentuh (tanpa TP1 di bar yang sama, aturan C2) -> 'OPEN'. OPEN: SL berjalan tersentuh
    -> 'SL' / 'BE', TP2 tersentuh -> 'TP2'. Harga dinormalisasi seperti engine (n = arah x harga)."""
    if run is None or not len(run):
        return None
    hi, lo = float(run["h"].max()), float(run["l"].min())
    lo_n, hi_n = (lo, hi) if s.d > 0 else (-hi, -lo)
    if s.status == "PENDING" and (getattr(s, "info", None) or {}).get("market"):   # order market: terisi di open bar berjalan
        return "OPEN"
    if s.status == "PENDING":
        return "OPEN" if lo_n <= s.E1n and hi_n < s.TP1n else None
    if s.status == "OPEN":
        if lo_n <= s.sl_now_n:
            return "BE" if s.tp1_done else "SL"
        if hi_n >= s.TP2n:
            return "TP2"
    return None


# ------------------------------------------------------------------------------------------- payload
def build_payload(E, df, df_all, a, mode, fund, nd, vpu, issued, vetoed_now, veto, strategy="one", view=None):
    """view = putar ulang untuk riwayat setup & statistik jendela (bawaan E). KOMBINASI live: putar ulang biasa, sedangkan E
    (keputusan, setup aktif, daftar cek) = putar ulang tanpa posisi hantu (_without_ghosts)."""
    V = E if view is None else view
    cfg = MODES[mode]
    S, P = E.S, E.P
    last = E.n - 1
    ts = E.ts
    T = lambda i: ts[i] if i is not None and 0 <= i < len(ts) else None   # noqa: E731
    price = float(df_all["c"].iloc[-1])
    atr = E.atr[last]
    act = [s for s in E.active if s.status in ("PENDING", "OPEN")]
    cur = act[-1] if act else None
    new = [s for s in E.setups if s.created == last]
    since = max(0, last - 200)

    def zone_out(z):
        d = z.as_dict()
        d.update(born_ts=T(z.born), base_first_ts=T(z.base_first), ended_ts=T(z.ended), impulse_ts=T(z.impulse_start))
        return d
    zones = [zone_out(z) for z in S.zones if (z.state not in ("BROKEN", "EXPIRED") or (z.ended or 0) >= since) and z.born >= since - 300]
    zones = sorted(zones, key=lambda z: -z["born"])[:40]
    levels = []
    for lv in S.levels:
        if lv.state == "ACTIVE" or (lv.ended or 0) >= since:
            dd = lv.as_dict()
            first = min(lv.swings) if lv.swings else lv.born
            dd.update(first_ts=T(first), born_ts=T(lv.born), ended_ts=T(lv.ended))
            if lv.sweep:
                dd["sweep"] = dict(lv.sweep, r_ts=T(lv.sweep["r"]), s_ts=T(lv.sweep["s"]))
            levels.append(dd)
    levels = sorted(levels, key=lambda x: -x["born"])[:30]
    swings = [dict(s.as_dict(), ts=T(s.index)) for s in S.swings[-60:]]
    pivots = [dict(p.as_dict(), ts=T(p.index)) for p in S.pivots[-14:]]
    bos = [dict(dir="BULL" if e["dir"] > 0 else "BEAR", bar=e["bar"], ts=T(e["bar"]), level=e["swing"].price, swing_ts=T(e["swing"].index), choch=e["choch"])
           for e in S.bos[-14:]]
    rng = dict(S.range, first_ts=T(S.range["first_index"]), last_ts=T(S.range["last_index"])) if S.range else None
    recent = sorted(V.setups, key=lambda s: -s.created)[:14]
    setups = [dict(s.as_dict(ts), created_ts=T(s.created), fill_ts=T(s.fill_bar), closed_ts=T(s.closed_bar)) for s in recent]
    for x in setups:
        x["live"] = _live(next(s for s in recent if s.key == x["key"]), price)
    diag = {k: dict(v, ts=T(v["bar"])) for k, v in E.diag.items()}
    real = [s for s in V.setups if s.status in J.DONE]
    rs = [s.pnl - s.cost_acc - s.swap_acc for s in real]
    type_stats = {t: V.type_stats(t) for t in ("O" if V.orb is not None else "ABCDE")}
    day = E._dstat(last)
    pct = E._atr_pct(last)
    # ---------------------------------------------------------------- daftar cek keputusan (Bagian 21) untuk bar terakhir
    trig = []
    if S.ev_pivot_changed.get(1):
        trig.append("pivot HIGH baru (A/C buy)")
    if S.ev_pivot_changed.get(-1):
        trig.append("pivot LOW baru (A/C sell)")
    if S.ev_bos:
        trig.append(", ".join(("CHoCH " if e["choch"] else "BOS ") + ("bullish" if e["dir"] > 0 else "bearish") for e in S.ev_bos))
    if E.btrig[1] or E.btrig[-1]:
        trig.append("menunggu swing baru sesudah break (setup B)")
    if E.orb is not None and E.orb["d"][last]:
        trig.append("breakout range pembukaan " + ("ke atas" if E.orb["d"][last] > 0 else "ke bawah"))
    if S.ev_sweeps:
        trig.append(f"{len(S.ev_sweeps)} sweep likuiditas")
    last_diag = max(E.diag.values(), key=lambda v: v["bar"]) if E.diag else None
    ses_ok = E._session_ok(last)
    soon = E.close_soon(last)
    check = [
        dict(item="Bar baru tertutup", ok=True, note=f"bar {str(df.index[-1])[:16]} UTC"),
        dict(item="Update swing, pivot, BOS, zona, likuiditas", ok=True,
             note=f"{len(S.swings)} swing · {len(S.bos)} BOS · {sum(1 for z in S.live_zones if z.state in ('FRESH', 'TESTED'))} zona FRESH/TESTED · {sum(1 for lv in S.live_levels)} level likuiditas aktif"),
        dict(item="Filter konteks (jam pasar, harian, setup aktif)", ok=ses_ok and soon is None and day["r"] > -P["Max_Daily_Loss_R"] and day["n"] < P["Max_NewSetups_Per_Day"],
             note=("24 jam selama pasar buka" if not P.get("Session_Filter") else E._session_text().replace("di luar ", "") + (" buka" if ses_ok else " TUTUP"))
                  + (f" · {MK.preclose_reason(soon)}" if soon else "") + f" · hari ini {day['n']} setup, {day['r']:+.2f}R" + (f" · setup aktif #{cur.id}" if cur else "")),
        dict(item="Ada pemicu (breakout range pembukaan O)?" if E.orb is not None else "Ada pemicu (pivot A/C, BOS B, sweep+BOS D, TP2 E)?", ok=bool(trig),
             note="; ".join(trig) if trig else "tidak ada pemicu di bar terakhir"),
    ]
    if last_diag:
        check.append(dict(item="Evaluasi setup terakhir", ok=last_diag["ok"], note=f"{last_diag['type']} {last_diag['side']} ({str(df.index[last_diag['bar']])[:16]}): {last_diag['code']} - {last_diag['msg']}"))
    if cur and cur.info.get("market"):                                                   # setup O (KOMBINASI v4): order market
        dd = cur.as_dict(ts)
        check += [
            dict(item="Arah searah gerbang tren D1 & konsensus?", ok=True, note="lolos K5"),
            dict(item="SL di luar range pembukaan / volatilitas harian?", ok=True, note=f"jarak SL {(cur.E1n - cur.SLn) / max(1e-12, cur.atr):.2f} ATR {cfg['tf']}"),
            dict(item="TP1 & TP2 kelipatan risiko", ok=True, note=f"TP1 {(cur.TP1n - cur.E1n) / (cur.E1n - cur.SLn):.2f}R · TP2 {cur.rr_final():.2f}R"),
            dict(item="Order market di open bar berikutnya", ok=True, note="lolos V3"),
            dict(item="Batas waktu posisi", ok=True, note=(f"tutup paling lambat {pd.Timestamp(dd['flat_ts'], unit='s'):%Y-%m-%d %H:%M} UTC" if dd.get("flat_ts") else "-")),
        ]
    elif cur:
        dd = cur.as_dict(ts)
        risk_atr = (cur.E1n - cur.SLn) / max(1e-12, cur.atr)
        check += [
            dict(item="Zona FRESH/TESTED/FLIP yang cocok (atau PRZ / garis LVL)?", ok=True,
                 note=(f"zona #{dd['zone']['id']} {dd['zone']['state']}" + (" FLIP" if dd['zone']['is_flip'] else "") if dd.get("zone") else "tanpa zona (PRZ / garis level / proyeksi)")),
            dict(item=f"SL dalam [{P['SL_Min_ATR']}, {P['SL_Max_ATR']}] ATR?", ok=P["SL_Min_ATR"] - 1e-9 <= risk_atr <= P["SL_Max_ATR"], note=f"{risk_atr:.2f} ATR" + (" (diperlebar V1)" if dd.get("sl_adjusted") else "")),
            dict(item="TP1 RR >= 1.0 dan TP2 RR >= 1.5?", ok=True, note=f"TP1 {(cur.TP1n - cur.E1n) / (cur.E1n - cur.SLn):.2f}R · TP2 {cur.rr_final():.2f}R"),
            dict(item="Harga belum melewati E1 saat dipasang?", ok=True, note="lolos V3"),
            dict(item="Skor tertinggi -> lot -> 2 limit order", ok=True, note=f"skor {cur.score} · tipe {cur.type}"),
            dict(item="Zona cadangan & level invalidasi disimpan", ok=True,
                 note=("cadangan: " + ("zona" if (dd.get("backup") or {}).get("kind") == "zone" else "PRZ" if dd.get("backup") else "tidak ada")) + f" · invalidasi {dd['invalidation']:.{nd}f}"),
        ]
    # ---------------------------------------------------------------- filter
    fl = (fund or {})
    sh = fl.get("shock") or {}
    filters = dict(
        news=dict(ok=not fl.get("block"), block=fl.get("block"), note=fl.get("note"),
                  shock=dict(score=sh.get("score"), guard=bool(sh.get("guard")), n=len(sh.get("matched") or [])) if sh else None),
        volume=dict(has_volume=E._has_volume, min_rvol=P["Term_Volume_MinRVOL"],
                    last=(cur.filters.get("volume") if cur else None)),
        quant=dict(atr_pct=pct, spike_max=P["Term_Quant_SpikePct"], spike=bool(pct is not None and pct > P["Term_Quant_SpikePct"]),
                   min_n=P["Term_Quant_MinN"], gate_lcb=P["Term_Quant_GateLCB"],
                   types={t: dict(v, blocked=bool(v["n"] >= P["Term_Quant_MinN"] and v["lcb"] is not None and v["lcb"] <= P["Term_Quant_GateLCB"])) for t, v in type_stats.items()}),
        risk=dict(day_r=day["r"], day_n=day["n"], max_day_r=P["Max_Daily_Loss_R"], max_day_n=P["Max_NewSetups_Per_Day"],
                  account_day_r=J.day_r(P["Session_TZ_Hours"]), locks={("BUY" if k > 0 else "SELL"): v for k, v in E.locks.items()}),
        vetoed=vetoed_now, veto_recent=veto[-8:],
    )
    blocked = [e for e in E.events if e["kind"] == "blocked"][-12:]
    for e in blocked:
        e["ts"] = T(e["bar"])
    lt = None
    if cur and vpu:
        lt = lots(EQUITY, P["Risk_Percent"], cur.px(cur.E1n), cur.px(cur.E2n), cur.px(cur.SLn), vpu, split=cur.info.get("split", P["Ladder_Lot_Split"]))
    size, unit, scale = spec_of(a)
    signal = ("BUY" if cur.d > 0 else "SELL") if cur else "WAIT"
    state = ("NEW" if cur and cur.created == last else cur.status) if cur else "WAIT"
    reason = None
    if not cur:
        bl = blocked[-1] if blocked and blocked[-1]["bar"] >= last - 3 else None
        reason = (f"{bl['type']} {bl['side']} ditahan {bl['code']}: {bl['msg']}" if bl else
                  (f"{last_diag['type']} {last_diag['side']}: {last_diag['code']} - {last_diag['msg']}" if last_diag else "belum ada setup"))
        if E.orb is not None and not E.orb.get("tradable"):
            reason = "aset ini tidak diperdagangkan STRATEGI KOMBINASI (uji 10 tahun: tidak ada edge sesudah biaya)"
        elif E.orb is not None and not E.orb.get("d1"):
            reason = "data D1 untuk gerbang tren belum tersedia"
    k = min(E.n, 160)
    candles = [[ts[i], _r(E.o[i], nd), _r(E.h[i], nd), _r(E.l[i], nd), _r(E.c[i], nd)] for i in range(E.n - k, E.n)]
    one = dict(
        setup=(dict(cur.as_dict(ts), created_ts=T(cur.created), fill_ts=T(cur.fill_bar), live=_live(cur, price)) if cur else None),
        new=[s.key for s in new], issued=issued, setups=setups,
        structure=dict(trend=S.trend(), last_bos=bos[-1] if bos else None, swings=swings, pivots=pivots, bos=bos),
        zones=zones, liquidity=levels, range=rng, diag=diag, checklist=check, filters=filters, blocked=blocked,
        stats=dict(window=dict(n=len(rs), sum_r=sum(rs), win=(sum(1 for x in rs if x > 0) / len(rs)) if rs else None,
                               placed=len(E.setups), bars=E.n, first_ts=ts[0], last_ts=ts[-1]),
                   types=type_stats, journal=J.stats(a["sym"], mode)),
        lots=lt, contract=dict(size=size, unit=unit, scale=scale, quote=quote_of(a), value_per_unit_usd=vpu, equity=EQUITY, risk_pct=P["Risk_Percent"]),
        params=dict(tf=cfg["tf"], fractal=[P["Fractal_Left"], P["Fractal_Right"]], expiry=P["Pending_Expiry_Bars"],
                    session="24 jam selama pasar buka" if not P.get("Session_Filter") else E._session_text().replace("di luar sesi ", "")),
        candles=candles,
    )
    if strategy == "combo":                    # hasil konsensus saja (parameter & aturan strategi tidak dikirim)
        one["combo"] = {k: v for k, v in (getattr(E, "combo", None) or {}).items() if k not in ("min_fam", "margin", "strict", "tp1")}
    one["fib"] = fib_out(E, ts, nd, mode)
    sh_out = None
    if sh:
        sh_out = dict(score=sh.get("score"), guard=sh.get("guard"), reaction=sh.get("reaction"),
                      events=[dict(type=m["type"], title=m["title"][:140], place=m["place"], ts=m["ts"], sev=m["sev"], sources=m["sources"], expected=m["expected"])
                              for m in (sh.get("matched") or [])[:4]])
    return dict(strategy=strategy, symbol=a["sym"], name=a["name"], cls=a["cls"], mode=mode, mode_label=cfg["label"], tf=cfg["tf"], htf=cfg["htf_label"],
                be=True, bars=E.n, asof=str(df.index[-1] + pd.Timedelta(minutes=cfg["minutes"])), price=_r(price, nd), atr=_r(atr, nd), digits=nd,
                signal=signal, state=state, reason=reason, plan=None, votes=None, one=one,
                layers=dict(fundamental=dict(score=_r(fl.get("score"), 2), conf=_r(fl.get("conf"), 2), block=fl.get("block"), drivers=fl.get("drivers", []),
                                             note=fl.get("note"), shock=sh_out, world=fl.get("world")),
                            quant=dict(atr_pct=_r(pct, 3))))


# ------------------------------------------------------------------------------------------- async
async def usd_per_unit(a):
    """Nilai 1.0 pergerakan harga per 1 lot dalam USD (ukuran kontrak x skala x kurs kuotasi->USD)."""
    size, _u, scale = spec_of(a)
    q = quote_of(a)
    if q == "USD":
        return size * scale
    from ...providers import yahoo
    direct, inv = BY_SYM.get((q + "USD").upper()), BY_SYM.get(("USD" + q).upper())
    try:
        if direct:
            p = (await yahoo.quotes((direct["y"],))).get(direct["y"], {}).get("price")
            return size * scale * p if p else None
        if inv:
            p = (await yahoo.quotes((inv["y"],))).get(inv["y"], {}).get("price")
            return size * scale / p if p else None
        y = f"{q}=X"
        p = (await yahoo.quotes((y,))).get(y, {}).get("price")
        return size * scale / p if p else None
    except Exception:
        return None


FUND_TIMEOUT = 45         # detik: batas tunggu data fundamental/berita per analisa (lihat _fund)
FUND_KEEP = 900           # detik: hasil fundamental terakhir pair & gaya ini dipakai bila pengambilan baru melewati batas
_FUND = {}                # (pair, gaya) -> dict(task, val, at)


async def _fund(sym, mode):
    """fundamental.gather dengan batas waktu FUND_TIMEOUT. Dulu analisa menunggu tanpa batas: sumber berita/dunia yang lambat
    (atau antrean jalur CPU untuk katalis) membuat seluruh analisa melewati batas runner (180 dtk) - tidak ada sinyal baru dan
    order tidak dipantau. Pengambilan tetap selesai di latar (shield, satu pengambilan per pair & gaya) dan hasilnya dipakai
    analisa berikutnya; sementara itu dipakai hasil terakhir (maks. FUND_KEEP detik). Tanpa hasil sama sekali -> error, sama
    dengan saat pengambilan gagal (analisa berjalan tanpa data fundamental)."""
    from .. import fundamental
    from ...http import background
    loop = asyncio.get_running_loop()
    ent = _FUND.setdefault((sym, mode), {})
    task = ent.get("task")
    if task is None or task.done() or task.get_loop() is not loop:
        task = background(fundamental.gather(sym, mode))

        def keep(f, ent=ent):
            if not f.cancelled() and f.exception() is None:
                ent.update(val=f.result(), at=time.time())
        task.add_done_callback(keep)
        ent["task"] = task
    try:
        return await asyncio.wait_for(asyncio.shield(task), FUND_TIMEOUT)
    except asyncio.TimeoutError:
        if ent.get("val") is not None and time.time() - ent.get("at", 0) <= FUND_KEEP:
            return ent["val"]
        raise


async def analyze(sym, mode, new_ok=None, issue=True, combo=False):
    from ... import cpu
    from ...providers import yahoo
    a = BY_SYM.get(sym.upper())
    if not a:
        raise ValueError(f"simbol tidak dikenal: {sym}")
    if mode not in MODES:
        raise ValueError("mode harus scalp/intraday/swing")
    cfg = MODES[mode]
    df = await yahoo.ohlcv(a["y"], cfg["yf_period"], cfg["yf_interval"])
    if df is None or len(df) == 0:
        raise ValueError(f"data harga {sym} tidak tersedia dari sumber")
    feed_at = MK.fetched_at(yahoo.ohlcv, a["y"], cfg["yf_period"], cfg["yf_interval"])
    d1 = None
    if combo and mode != "swing":                                  # gerbang tren D1 KOMBINASI v4 (data yang sama dengan gaya swing)
        sw = MODES["swing"]
        try:
            d1 = await yahoo.ohlcv(a["y"], sw["yf_period"], sw["yf_interval"])
        except Exception:
            d1 = None
    fund = None
    try:
        fund = await _fund(a["sym"], mode)
        fund = _shock(fund, df, mode)
    except Exception:
        fund = None
    vpu = await usd_per_unit(a)
    return await cpu.run(analyze_frame, df, a["sym"], mode, fund, None, True, new_ok, vpu, issue, combo, feed_at, d1)


def _shock(fund, df, mode):
    """Penahan kejadian mendadak memakai fungsi yang sama dengan strategi 10 metode (reaksi harga bar tutup)."""
    if not fund or not fund.get("shock"):
        return fund
    from ..service import shock_check, completed as _c
    from .core import atr_mt5
    cfg = MODES[mode]
    d2 = _c(df, cfg["minutes"])
    h, l, c = d2["h"].tolist(), d2["l"].tolist(), d2["c"].tolist()
    atr = [x if x is not None else float("nan") for x in atr_mt5(h, l, c, PARAMS["ATR_Period"])]
    x = types.SimpleNamespace(n=len(c), c=c, atr=atr)
    try:
        return shock_check(fund, d2, x, mode)
    except Exception:
        return fund


def summary_row(row, live=None):
    """Satu order ONE untuk tabel menu SIGNAL."""
    pl = row["plan"] or {}
    st = row["status"]
    nd = pl.get("digits") or digits(pl.get("E1"))
    e1, sl = pl.get("E1"), pl.get("SL")
    risk = abs((e1 or 0) - (sl or 0))
    rr = [round(abs(t - e1) / risk, 2) if (t is not None and risk) else None for t in (pl.get("TP1"), pl.get("TP2"))]
    out = dict(id=row["id"], key=row["key"], sym=row["sym"], name=(BY_SYM.get(row["sym"].upper()) or {}).get("name", row["sym"]), type=row["type"],
               side="LONG" if row["side"] == "BUY" else "SHORT",
               kind=(("BUY" if row["side"] == "BUY" else "SELL") + (" LIMIT" if st == "PENDING" and pl.get("entry") != "market" else "")),
               digits=nd, tf=pl.get("tf"), tf_minutes=pl.get("tf_minutes"), E1=e1, E2=pl.get("E2"), SL=sl, TP1=pl.get("TP1"), TP2=pl.get("TP2"), rr=rr,
               rr_final=pl.get("rr_final"), score=pl.get("score"), status=st, reason=row.get("note") or pl.get("reason"), created=row["created"],
               closed=row["closed"], issued=pl.get("created_ts"), expiry_bars=pl.get("expiry_bars"), lots=pl.get("lots"), r=None, tp1_done=pl.get("tp1_done"),
               sl_now=pl.get("sl_now"), fill_ts=pl.get("fill_ts"), reentry_no=pl.get("reentry_no"), zone=pl.get("zone"), strategy=pl.get("strategy") or "one",
               entry=pl.get("entry") or "limit", flat_ts=pl.get("flat_ts"), fill_px=pl.get("fill_px"))
    if st in J.ACTIVE:
        lv = live or LIVE.get(row["key"]) or {}
        out.update(price=lv.get("price"), r=_r(lv.get("r_total"), 2) if lv else None, r_real=_r(lv.get("r_real"), 2) if lv else None,
                   tp1_done=lv.get("tp1_done", out["tp1_done"]), sl_now=lv.get("sl_now", out["sl_now"]), e2_filled=lv.get("e2_filled"))
        if st == "PENDING" and lv.get("price") is not None and risk:
            out["dist_r"] = round(abs(lv["price"] - e1) / risk, 2)
    else:
        out["r"] = None if st in J.CANCELLED else round(float(row["r"]), 2)
    return out
