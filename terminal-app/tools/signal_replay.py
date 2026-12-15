"""Uji replay walk-forward SIGNAL pada data NYATA - mesin, parameter, biaya & aturan pasar SAMA PERSIS dengan bot live.

Untuk apa: membandingkan angka "backtest" dengan trading live secara jujur, dan menguji perubahan (frekuensi vs win rate)
SEBELUM dipakai. Setiap keputusan diambil bar demi bar hanya dari bar yang sudah tutup (tanpa data masa depan / repaint);
limit dibatalkan saat pasar tutup (celah data >= 30 mnt, gaya M5/H1) persis seperti bot live.

Pemakaian (di komputer yang menjalankan terminal, dari folder terminal):
  Windows : .venv\\Scripts\\python tools\\signal_replay.py --sym GBPUSD --mode scalp
  Linux   : .venv/bin/python tools/signal_replay.py --sym GBPUSD,EURUSD,USDJPY --mode intraday
  CSV     : ... --csv GBPUSD_M5_2026-10-01_2026-12-01.csv --sym GBPUSD --mode scalp   (MARKET > Chart > tabel data > Unduh CSV)
  MT5     : ... --csv GBPUSD_M5.csv --tz-offset 2 --sym GBPUSD --mode scalp         (ekspor bar MT5, jam server UTC+2)
  Varian  : ... --variant Session_Filter=1 --variant combo.hold_d=10 --variant Max_NewSetups_Per_Day=5
  D1      : ... --csv GBPUSD_M5_mt5.csv --d1-csv GBPUSD_D1_mt5.csv --tz-offset 2 --sym GBPUSD --mode scalp
Tanpa --csv data diambil dari sumber yang sama dengan bot (Yahoo, periode bawaan gaya: M5 59 hari, H1 360 hari, D1 5 tahun).
STRATEGI KOMBINASI gaya M5/H1 juga memakai bar D1 pair yang sama (seperti bot): --d1-csv, atau sumber bot (Yahoo) bila tidak
diberikan; bila sumber gagal, D1 dibentuk dari bar CSV itu sendiri (hari UTC) dan dicatat di layar.

Keluaran: (1) tabel per varian untuk SEMUA data / IS 60% awal / OOS 40% akhir: setup dipasang, trade (terisi & selesai),
trade per hari, fill rate, WIN RATE (TP1 tercapai - definisi yang sama dengan angka setelan KOMBINASI), win bersih (R > 0),
rata-rata R sesudah biaya, profit factor, drawdown maks (R), rugi beruntun terpanjang; (2) verdict tiap varian (frekuensi
naik TANPA win rate turun, diukur di OOS); (3) alasan order batal (teks sama dengan kolom Status menu SIGNAL); (4) dampak
filter: kandidat yang ditolak tiap filter + hasil "bayangan"-nya bila tetap diambil; (5) per jam UTC: apakah jam yang dulu di
luar sesi (16-24 UTC) lebih buruk; (6) peluang rugi beruntun dari win rate (3x SL berturut-turut wajar atau tidak).

Batas: batas portofolio lintas pair (maks posisi, cluster, rugi harian akun), berita, dan veto live tidak dimodelkan; jendela
4000 bar bot live diganti seluruh data (setup di awal data bisa sedikit berbeda karena pemanasan indikator).
"""
import argparse
import difflib
import math
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if __name__ == "__main__":                 # dijalankan langsung: DB terminal yang sedang dipakai bot tidak pernah disentuh
    os.environ["DB_PATH"] = str(Path(tempfile.gettempdir()) / "terminal_signal_replay.db")

import pandas as pd  # noqa: E402

from terminal.signals import combo as CB, orb as ORB  # noqa: E402
from terminal.signals.config import MODES  # noqa: E402
from terminal.signals import market as MK  # noqa: E402
from terminal.signals.one import board as OB, service as OS  # noqa: E402
from terminal.signals.one.engine import Engine  # noqa: E402
from terminal.signals.one.journal import CANCELLED  # noqa: E402
from terminal.signals.one.params import PARAMS  # noqa: E402
from terminal.universe import BY_SYM  # noqa: E402

DONE = ("TP2", "TP1", "SL", "TIME")       # TIME = ditutup batas waktu posisi (KOMBINASI)
WIN = ("TP2", "TP1")                       # TP1 tercapai (TP1 lalu breakeven / batas waktu sesudah TP1 juga dihitung win)
SEGMENTS = ("SEMUA", "IS", "OOS")
OLD_SESSION_OUT = range(16, 24)            # K2 lama 07:00-23:00 UTC+7 = 00:00-16:00 UTC; jam keputusan 16-24 UTC dulu ditolak
GATE = {"K1": "K1 spread terlalu besar", "K2": "K2 jam pasar (sesi / sebelum pasar tutup)", "K3": "K3 sudah ada setup aktif di pair",
        "K4": "K4 batas harian (rugi / jumlah setup)", "K5": "K5 arah gerbang tren / konsensus / bias", "K6": "K6 tipe, skor, fib ekspansi",
        "RE3": "RE3 arah dikunci sesudah re-entry SL", "VETO": "VETO berita / risiko", "VOL": "VOL volume pemicu lemah",
        "QNT": "QNT volatilitas ekstrem / tipe negatif", "PRIORITAS": "lolos filter, kalah prioritas di bar sama", "DIPASANG": "lolos filter -> dipasang"}
# setelan KOMBINASI (awalan combo.): konsensus (signals/combo.CONFIG) + setup O (signals/orb.CONFIG)
COMBO_CB = dict(min_fam=int, margin=int)
COMBO_ORB = dict(sessions=str, or_min=int, win_min=int, agree=int, mode_filter=str, k=float, tp1=float, tp2=float, hold_d=float, period=str,
                 or_n=int, cut=int)
COMBO_KEYS = dict(COMBO_CB, **COMBO_ORB)


# ------------------------------------------------------------------------------------------- pengamat (tanpa mengubah keputusan)
class Probe(Engine):
    """Engine yang sama persis + catatan filter yang menolak tiap kandidat, ditempel ke salinan bayangannya (sh.gate).
    Engine membuat salinan bayangan tepat sebelum context(); di sini hasil context hanya DIBACA."""

    def _shadow_copy(self, s):
        sh = super()._shadow_copy(s)
        self._probe = sh
        return sh

    def context(self, t, s):
        res = super().context(t, s)
        sh, self._probe = getattr(self, "_probe", None), None
        if sh is not None:
            sh.gate = res[0] if res else "OK"
        return res


# ------------------------------------------------------------------------------------------- data
def load_csv(path, tz_offset=0.0):
    """Bar dari CSV: format MARKET > Chart > Unduh CSV (time_utc,open,high,low,close,volume; waktu buka bar UTC) atau ekspor bar
    MT5 (<DATE> <TIME> <OPEN> <HIGH> <LOW> <CLOSE> <TICKVOL> ...). tz_offset = selisih jam sumber terhadap UTC (MT5: jam server)."""
    raw = pd.read_csv(path, sep=None, engine="python")
    col = {str(c).strip().strip("<>").strip().lower(): c for c in raw.columns}
    if "date" in col and "time" in col:
        when = raw[col["date"]].astype(str).str.replace(".", "-", regex=False) + " " + raw[col["time"]].astype(str)
        idx = pd.to_datetime(when)
    else:
        name = next((k for k in ("time_utc", "time", "datetime", "timestamp", "date") if k in col), None)
        if name is None:
            raise SystemExit(f"{path}: kolom waktu tidak ditemukan (butuh time_utc / time / datetime / <DATE>+<TIME>)")
        w = raw[col[name]]
        if pd.api.types.is_numeric_dtype(w):
            idx = pd.to_datetime(w, unit="ms" if float(w.max()) > 1e11 else "s")
        else:
            idx = pd.to_datetime(w, utc=True).dt.tz_localize(None)
    pick = dict(o=("open",), h=("high",), l=("low",), c=("close",), v=("volume", "tickvol", "vol", "real_volume"))
    src = {k: next((col[n] for n in names if n in col), None) for k, names in pick.items()}
    miss = [k for k in "ohlc" if src[k] is None]
    if miss:
        raise SystemExit(f"{path}: kolom harga tidak lengkap (butuh open, high, low, close)")
    df = pd.DataFrame({k: pd.to_numeric(raw[src[k]], errors="coerce").values for k in "ohlc"})
    df["v"] = pd.to_numeric(raw[src["v"]], errors="coerce").fillna(0.0).astype(float).values if src["v"] is not None else 0.0
    df.index = pd.DatetimeIndex(idx) - pd.Timedelta(hours=float(tz_offset or 0.0))
    df = df.dropna(subset=["o", "h", "l", "c"])
    return df[~df.index.duplicated(keep="last")].sort_index()


def load_live(a, mode, period=None):
    """Data yang sama dengan bot live (Yahoo, simbol & periode gaya) - hanya bar FINAL (signals/market.final_bars)."""
    from terminal.providers import yahoo
    cfg = MODES[mode]
    df = yahoo._ohlcv_sync(a["y"], period or cfg["yf_period"], cfg["yf_interval"])
    if df is None or not len(df):
        raise SystemExit(f"data {a['sym']} {cfg['tf']} tidak tersedia dari sumber (coba lagi nanti atau pakai --csv)")
    return MK.final_bars(df, cfg["minutes"])


def bar_minutes(index):
    d = pd.Series(index).diff().dropna().dt.total_seconds() / 60.0
    d = d[d > 0]
    return float(d.median()) if len(d) else None


def check_frame(df, mode, src):
    cfg = MODES[mode]
    got = bar_minutes(df.index)
    if got is None or abs(got - cfg["minutes"]) > 0.01 * cfg["minutes"]:
        raise SystemExit(f"{src}: bar {got or 0:g} menit, gaya {mode} butuh {cfg['tf']} ({cfg['minutes']} menit) - ekspor ulang dengan timeframe {cfg['tf']}")
    if len(df) < OS.MIN_BARS:
        raise SystemExit(f"{src}: hanya {len(df)} bar, perlu minimal {OS.MIN_BARS}")
    return df


# ------------------------------------------------------------------------------------------- varian
def parse_pairs(items):
    out = {}
    for item in items or ():
        for part in str(item).split(","):
            if not part.strip():
                continue
            k, eq, v = part.partition("=")
            if not eq or not k.strip():
                raise SystemExit(f"format salah: {part!r} (contoh: Max_NewSetups_Per_Day=5 atau combo.min_score=1)")
            out[k.strip()] = v.strip()
    return out


def _coerce(v, typ):
    s = str(v).strip()
    if s.lower() in ("none", "null", "-"):
        return None
    if typ is bool:
        if s.lower() in ("1", "true", "ya", "yes", "on"):
            return True
        if s.lower() in ("0", "false", "tidak", "no", "off"):
            return False
        raise SystemExit(f"nilai {s!r} harus 1/0 (ya/tidak)")
    if typ is int:
        return int(float(s))
    if typ is float:
        return float(s)
    return s


def overrides(raw):
    """{kunci: nilai teks} -> (parameter mesin ONE, setelan KOMBINASI). Kunci tidak dikenal ditolak dengan saran ejaan."""
    eng, cmb = {}, {}
    for k, v in raw.items():
        if k.startswith("combo."):
            key = k[6:]
            if key not in COMBO_KEYS:
                hint = difflib.get_close_matches(key, list(COMBO_KEYS), 3)
                raise SystemExit(f"setelan KOMBINASI tidak dikenal: {key}" + (f" (maksud Anda: {', '.join('combo.' + h for h in hint)}?)" if hint else ""))
            cmb[key] = _coerce(v, COMBO_KEYS[key])
        elif k in PARAMS:
            ref = PARAMS[k]
            eng[k] = _coerce(v, bool if isinstance(ref, bool) else int if isinstance(ref, int) else float if isinstance(ref, float) else str)
        else:
            hint = difflib.get_close_matches(k, list(PARAMS), 3)
            raise SystemExit(f"parameter tidak dikenal: {k}" + (f" (maksud Anda: {', '.join(hint)}?)" if hint else ""))
    return eng, cmb


class combo_config:
    """Setelan KOMBINASI sementara untuk satu varian (cache konsensus dikosongkan agar dihitung ulang)."""

    def __init__(self, mode, changes):
        self.mode, self.changes, self.old = mode, dict(changes or {}), None

    def __enter__(self):
        if self.changes:
            self.old = (CB.CONFIG[self.mode], ORB.CONFIG[self.mode])
            CB.CONFIG[self.mode] = dict(self.old[0], **{k: v for k, v in self.changes.items() if k in COMBO_CB})
            ORB.CONFIG[self.mode] = dict(self.old[1], **{k: v for k, v in self.changes.items() if k in COMBO_ORB})
            CB._cache.clear()
            ORB._cache.clear()
        return self

    def __exit__(self, *exc):
        if self.old is not None:
            CB.CONFIG[self.mode], ORB.CONFIG[self.mode] = self.old
            CB._cache.clear()
            ORB._cache.clear()
        return False


# ------------------------------------------------------------------------------------------- putar ulang & catatan
def replay(df, a, mode, combo=True, extra=None, d1=None):
    return OS._engine(df, a, mode, set(), combo, extra=extra, cls=Probe, d1=d1, hist=df)


def daily_from(df):
    """Bar D1 (hari UTC) dari bar intraday - cadangan bila bar D1 sumber tidak tersedia."""
    g = df.resample("1D")
    d = pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last(), "v": g["v"].sum()})
    return d.dropna(subset=["o", "h", "l", "c"])


def _sig(s):
    return s.created, s.type, s.d, round(float(s.E1n), 10)


def _rec(E, s, sym, bar_sec, cut, gate=None):
    dec = int(E.ts[s.created]) + bar_sec                                  # keputusan diambil saat bar pembuatan tutup
    return dict(sym=sym, bar=s.created, at=dec, hour=time.gmtime(dec).tm_hour, type=s.type, side="BUY" if s.d > 0 else "SELL",
                status=s.status, reason=s.reason or "", filled=s.fill_bar is not None, done=s.status in DONE,
                win=s.status in WIN or (s.status in DONE and bool(s.tp1_done)),
                r=float(s.pnl - s.cost_acc - s.swap_acc), closed=int(E.ts[s.closed_bar]) + bar_sec if s.closed_bar is not None else None,
                seg="IS" if s.created < cut else "OOS", gate=gate)


def records(E, sym, mode, split=0.6):
    """(setup dipasang, kandidat bayangan + filter penolaknya, tanggal per bagian data) dari satu putar ulang."""
    bar_sec = MODES[mode]["minutes"] * 60
    cut = int(E.n * split)
    placed = {_sig(s) for s in E.setups}
    trades = [_rec(E, s, sym, bar_sec, cut) for s in E.setups]
    cands = []
    for sh in list(E.shadow_done) + list(E.shadow_active):
        g = getattr(sh, "gate", "?")
        if g == "OK":
            g = "DIPASANG" if _sig(sh) in placed else "PRIORITAS"
        cands.append(_rec(E, sh, sym, bar_sec, cut, g))
    day = [int(t) // 86400 for t in E.ts]
    dates = dict(SEMUA=set(day), IS=set(day[:cut]), OOS=set(day[cut:]))
    return trades, cands, dates


# ------------------------------------------------------------------------------------------- statistik
def max_dd(rs):
    peak = eq = dd = 0.0
    for x in rs:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


def longest_loss(rs):
    best = cur = 0
    for x in rs:
        cur = cur + 1 if x < 0 else 0
        best = max(best, cur)
    return best


def p_loss_run(n, q, k=3):
    """Peluang minimal satu rangkaian >= k rugi berturut-turut dalam n trade independen dengan peluang rugi q per trade."""
    if n < k or q <= 0:
        return 0.0
    st, hit = [1.0] + [0.0] * (k - 1), 0.0
    for _ in range(n):
        new = [0.0] * k
        for j, p in enumerate(st):
            new[0] += p * (1 - q)
            if j + 1 >= k:
                hit += p * q
            else:
                new[j + 1] += p * q
        st = new
    return hit


def summary(trades, ndays):
    placed = len(trades)
    waiting = sum(1 for t in trades if t["status"] == "PENDING")
    filled = [t for t in trades if t["filled"]]
    done = sorted((t for t in filled if t["done"]), key=lambda t: (t["closed"], t["sym"], t["bar"]))
    rs = [t["r"] for t in done]
    n = len(rs)
    out = dict(placed=placed, filled=len(filled), fill=len(filled) / max(1, placed - waiting) if placed > waiting else None, trades=n,
               per_day=n / max(1, ndays), win=None, net=None, avg=None, pf=None, dd=0.0, streak=0, loss=None)
    if n:
        gp, gl = sum(x for x in rs if x > 0), -sum(x for x in rs if x < 0)
        out.update(win=sum(1 for t in done if t["win"]) / n, net=sum(1 for x in rs if x > 0) / n, avg=sum(rs) / n,
                   pf=gp / gl if gl > 0 else math.inf, dd=max_dd(rs), streak=longest_loss(rs), loss=sum(1 for x in rs if x < 0) / n)
    return out


def by_segment(trades, dates):
    return {seg: summary([t for t in trades if seg == "SEMUA" or t["seg"] == seg], len(dates[seg])) for seg in SEGMENTS}


def verdict(base, var, min_n=30):
    """Varian layak hanya bila di OOS (data yang tidak dipakai memilih): trade/hari naik >= 10%, win rate TP1 tidak turun lebih
    dari 2 poin, dan rata-rata R tetap > 0. Sampel < min_n trade: belum bisa disimpulkan."""
    b, v = base["OOS"], var["OOS"]
    if v["trades"] < min_n or b["trades"] < min_n:
        return f"BELUM BISA DISIMPULKAN: sampel OOS kecil ({v['trades']} trade, perlu >= {min_n}) - tambah data / pair"
    why = []
    if v["per_day"] < b["per_day"] * 1.10:
        why.append("frekuensi tidak naik >= 10%")
    if v["win"] < b["win"] - 0.02:
        why.append(f"win rate turun {100 * (b['win'] - v['win']):.1f} poin")
    if v["avg"] <= 0:
        why.append("rata-rata R tidak positif")
    return "LOLOS: lebih sering, win rate terjaga" if not why else "TIDAK LOLOS: " + ", ".join(why)


# ------------------------------------------------------------------------------------------- tampilan
def _pct(x):
    return "-" if x is None else f"{100 * x:.0f}%"


def _r(x):
    return "-" if x is None else f"{x:+.2f}R"


def _pf(x):
    return "-" if x is None else ("inf" if x == math.inf else f"{x:.2f}")


def table(head, rows, out):
    w = [max([len(str(h))] + [len(str(r[i])) for r in rows]) for i, h in enumerate(head)]

    def line(cells):
        return "  ".join(str(c).ljust(w[i]) if i == 0 else str(c).rjust(w[i]) for i, c in enumerate(cells))
    out(line(head))
    out("  ".join("-" * x for x in w))
    for r in rows:
        out(line(r))


def _group(rows, key):
    """[(kunci, setup, terisi, trade selesai, win TP1, rata-rata R)] per kelompok."""
    agg = {}
    for t in rows:
        agg.setdefault(key(t), []).append(t)
    res = []
    for k, ts in agg.items():
        done = [t for t in ts if t["filled"] and t["done"]]
        n = len(done)
        res.append((k, len(ts), sum(1 for t in ts if t["filled"]), n, _pct(sum(1 for t in done if t["win"]) / n if n else None),
                    _r(sum(t["r"] for t in done) / n if n else None)))
    return res


def report(results, mode, syms, out=print):
    """results: [(nama varian, trades, cands, dates)] - varian pertama = BAWAAN."""
    out("")
    out(f"UJI REPLAY SIGNAL · gaya {MODES[mode]['label']} · {', '.join(syms)}")
    out("win = TP1 tercapai (TP1 lalu breakeven ikut dihitung) · R = hasil per trade sesudah biaya spread & swap · IS = 60% bar awal, OOS = 40% akhir")
    rows, segs = [], {}
    for name, trades, _c, dates in results:
        segs[name] = by_segment(trades, dates)
        for seg in SEGMENTS:
            s = segs[name][seg]
            rows.append((name if seg == "SEMUA" else "", seg, s["placed"], s["trades"], f"{s['per_day']:.2f}", _pct(s["fill"]), _pct(s["win"]),
                         _pct(s["net"]), _r(s["avg"]), _pf(s["pf"]), f"{s['dd']:.1f}R", s["streak"]))
    out("")
    table(("Varian", "Bagian", "Setup", "Trade", "Trade/hari", "Fill", "Win TP1", "Win R>0", "Rata R", "PF", "DD maks", "Rugi beruntun"), rows, out)
    base_name = results[0][0]
    if len(results) > 1:
        out("")
        out("Verdict varian (dibanding BAWAAN, diukur di OOS):")
        for name, *_ in results[1:]:
            out(f"  {name}: {verdict(segs[base_name], segs[name])}")

    _n, trades, cands, dates = results[0]
    out("")
    out(f"Rincian {base_name}:")
    done = [t for t in trades if t["filled"] and t["done"]]
    s = segs[base_name]["SEMUA"]
    if s["trades"]:
        q = s["loss"]
        n = s["trades"]
        exp_run = math.log(max(1.0, n * (1 - q))) / math.log(1 / q) if 0 < q < 1 else 0.0
        out(f"  Rugi per trade {_pct(q)} -> peluang 3 rugi berturut-turut pada 3 trade tertentu {_pct(q ** 3)}, peluang minimal sekali 3x rugi "
            f"beruntun dalam {n} trade {_pct(p_loss_run(n, q, 3))}; rugi beruntun terpanjang yang wajar ~{exp_run:.0f} (terjadi: {s['streak']}).")

    canc = [t for t in trades if t["status"] in CANCELLED]
    out("")
    out(f"Order batal: {len(canc)} dari {len(trades)} setup ({_pct(len(canc) / len(trades)) if trades else '-'})")
    if canc:
        agg = {}
        for t in canc:
            k = OB.status_text(t["status"], t["reason"])
            agg[k] = agg.get(k, 0) + 1
        table(("Alasan (kolom Status SIGNAL)", "Jumlah", "Porsi"), [(k, v, _pct(v / len(canc))) for k, v in sorted(agg.items(), key=lambda x: -x[1])], out)

    out("")
    out("Dampak filter: kandidat setup yang ditolak + hasil bayangannya bila tetap diambil (tanpa interaksi antar order)")
    rows = _group(cands, lambda t: t["gate"])
    order = list(GATE)
    rows.sort(key=lambda r: order.index(r[0]) if r[0] in order else len(order))
    table(("Filter", "Kandidat", "Terisi", "Trade", "Win TP1", "Rata R"), [(GATE.get(r[0], r[0]),) + r[1:] for r in rows], out)
    out("  Filter yang baik menolak kandidat dengan win rate / rata-rata R LEBIH RENDAH dari 'dipasang'. Filter yang menolak kandidat")
    out("  sama baiknya hanya mengurangi frekuensi -> calon dilonggarkan (uji dulu sebagai --variant, lihat verdict OOS).")

    if MODES[mode]["minutes"] < 1440 and done:
        out("")
        out("Per jam keputusan (UTC) - * = jam yang dulu di luar sesi K2 (07:00-23:00 UTC+7)")
        rows = _group(trades, lambda t: t["hour"])
        rows.sort()
        table(("Jam UTC", "Setup", "Terisi", "Trade", "Win TP1", "Rata R"), [(f"{r[0]:02d}{'*' if r[0] in OLD_SESSION_OUT else ''}",) + r[1:] for r in rows], out)
        new = [t for t in done if t["hour"] in OLD_SESSION_OUT]
        old = [t for t in done if t["hour"] not in OLD_SESSION_OUT]
        for lab, grp in (("jam sesi lama 00-16 UTC", old), ("jam baru 16-24 UTC", new)):
            if grp:
                out(f"  {lab}: {len(grp)} trade · win {_pct(sum(1 for t in grp if t['win']) / len(grp))} · rata-rata {_r(sum(t['r'] for t in grp) / len(grp))}")

    if len(syms) > 1:
        out("")
        rows = []
        for sym in syms:
            st = summary([t for t in trades if t["sym"] == sym], 1)
            rows.append((sym, st["placed"], st["trades"], _pct(st["win"]), _r(st["avg"]), _pf(st["pf"]), st["streak"]))
        table(("Pair", "Setup", "Trade", "Win TP1", "Rata R", "PF", "Rugi beruntun"), rows, out)
    out("")
    out("Catatan: batas portofolio lintas pair, berita & veto live tidak dimodelkan. Angka masa lalu, bukan jaminan; OOS < 30 trade = sampel kecil.")


def save_trades(path, trades):
    rows = [dict(pair=t["sym"], dibuat_utc=pd.Timestamp(t["at"], unit="s"), tipe=t["type"], arah=t["side"], status=t["status"],
                 status_teks=OB.status_text(t["status"], t["reason"]), alasan=t["reason"], terisi=t["filled"], r=round(t["r"], 4),
                 tutup_utc=pd.Timestamp(t["closed"], unit="s") if t["closed"] else None, bagian=t["seg"]) for t in trades]
    pd.DataFrame(rows).to_csv(path, index=False)


# ------------------------------------------------------------------------------------------- CLI
def run(frames, mode, combo, base, variants, split, log=lambda m: print(m, file=sys.stderr), d1s=None):
    """frames: {simbol: DataFrame bar final}, d1s: {simbol: bar D1} (gerbang tren KOMBINASI gaya M5/H1). base / variants:
    {kunci: nilai teks}. Mengembalikan [(nama, trades, cands, dates)]."""
    plans = [("BAWAAN", dict(base))] + [(name, dict(base, **v)) for name, v in variants]
    out = []
    for name, raw in plans:
        eng, cmb = overrides(raw)
        trades, cands = [], []
        dates = {seg: set() for seg in SEGMENTS}
        with combo_config(mode, cmb if combo else {}):
            for sym, df in frames.items():
                t0 = time.time()
                E = replay(df, BY_SYM[sym.upper()], mode, combo, eng, (d1s or {}).get(sym))
                tr, cd, dt = records(E, sym, mode, split)
                trades += tr
                cands += cd
                for seg in SEGMENTS:
                    dates[seg] |= dt[seg]
                log(f"  {name:<28} {sym:<8} {E.n:>6} bar · {len(tr):>4} setup · {time.time() - t0:5.1f} dtk")
        out.append((name, trades, cands, dates))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Uji replay walk-forward SIGNAL pada data nyata (mesin sama dengan bot live).")
    ap.add_argument("--sym", required=True, help="pair, pisahkan koma: GBPUSD,EURUSD")
    ap.add_argument("--mode", default="scalp", choices=sorted(MODES), help="gaya: scalp (M5), intraday (H1), swing (D1)")
    ap.add_argument("--strategy", default="combo", choices=("combo", "one"), help="combo = STRATEGI KOMBINASI (bawaan bot), one = STRATEGI ONE")
    ap.add_argument("--csv", action="append", default=[], help="file CSV bar (satu per pair, urutan sama dengan --sym)")
    ap.add_argument("--d1-csv", action="append", default=[], help="file CSV bar D1 (satu per pair, urutan sama dengan --sym) untuk KOMBINASI M5/H1")
    ap.add_argument("--tz-offset", type=float, default=0.0, help="jam sumber CSV minus UTC (MT5 jam server, mis. 2 atau 3)")
    ap.add_argument("--period", default=None, help="periode data Yahoo (bawaan sama dengan bot), mis. 2y untuk H1")
    ap.add_argument("--split", type=float, default=0.6, help="porsi in-sample (sisanya out-of-sample), bawaan 0.6")
    ap.add_argument("--set", action="append", default=[], help="ubah setelan dasar: Kunci=Nilai (boleh dipisah koma)")
    ap.add_argument("--variant", action="append", default=[], help="varian pembanding: Kunci=Nilai[,Kunci2=Nilai2] (boleh berulang)")
    ap.add_argument("--out", default=None, help="simpan daftar setup/trade varian BAWAAN ke CSV")
    args = ap.parse_args(argv)

    syms = [s.strip().upper() for s in args.sym.split(",") if s.strip()]
    bad = [s for s in syms if s not in BY_SYM]
    if bad:
        raise SystemExit(f"pair tidak dikenal: {', '.join(bad)}")
    syms = [BY_SYM[s]["sym"] for s in syms]                                # nama kanonik (mis. GOLD -> Gold)
    if args.csv and len(args.csv) != len(syms):
        raise SystemExit("jumlah --csv harus sama dengan jumlah pair di --sym")
    if args.d1_csv and len(args.d1_csv) != len(syms):
        raise SystemExit("jumlah --d1-csv harus sama dengan jumlah pair di --sym")
    if not 0.2 <= args.split <= 0.9:
        raise SystemExit("--split harus di antara 0.2 dan 0.9")
    base = parse_pairs(args.set)
    variants = [(v, parse_pairs([v])) for v in args.variant]
    for _n, v in [("", base)] + variants:
        overrides(v)                                                       # validasi semua kunci sebelum memuat data
    frames = {}
    for i, sym in enumerate(syms):
        a = BY_SYM[sym.upper()]
        src = args.csv[i] if args.csv else f"Yahoo {a['y']}"
        df = load_csv(args.csv[i], args.tz_offset) if args.csv else load_live(a, args.mode, args.period)
        frames[sym] = check_frame(df, args.mode, src)
        print(f"data {sym}: {len(df)} bar {MODES[args.mode]['tf']} {df.index[0]} -> {df.index[-1]} UTC ({src})", file=sys.stderr)
    d1s = {}
    if args.strategy == "combo" and args.mode != "swing":                 # gerbang tren D1 (sama dengan bot)
        for i, sym in enumerate(syms):
            a, df = BY_SYM[sym.upper()], frames[sym]
            d1, src = None, None
            if args.d1_csv:
                d1, src = load_csv(args.d1_csv[i], args.tz_offset), args.d1_csv[i]
            else:
                span = (df.index[-1] - df.index[0]).days
                try:
                    d1, src = load_live(a, "swing", "max" if span > 4 * 365 else None), f"Yahoo {a['y']}"
                except (SystemExit, Exception):                           # sumber gagal -> D1 dari bar CSV
                    d1 = None
            if d1 is None or not len(d1):
                d1, src = daily_from(df), "dibentuk dari bar CSV (hari UTC)"
            d1s[sym] = d1
            print(f"data {sym}: {len(d1)} bar D1 {d1.index[0]} -> {d1.index[-1]} ({src})", file=sys.stderr)
    results = run(frames, args.mode, args.strategy == "combo", base, variants, args.split, d1s=d1s)
    report(results, args.mode, syms)
    if args.out:
        save_trades(args.out, results[0][1])
        print(f"\ndaftar setup disimpan: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
