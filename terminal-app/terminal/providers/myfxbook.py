"""Sentimen retail dari Myfxbook Community Outlook (gratis, perlu akun).

Snapshot disimpan di SQLite (tabel retail_snap) tiap polling sehingga grafik histori terbentuk selama bot berjalan.
Semua angka dibulatkan saat disimpan dan saat ditampilkan: API mentah/hasil hitung float menghasilkan
nilai seperti -678.1999999999998 atau 38.20285125461587% di UI.

RIWAYAT SAAT START (tanpa menunggu 20 menit):
  - API Myfxbook hanya memberi snapshot SAAT INI (tidak ada metode riwayat; dicek di dokumentasi API resmi), sehingga riwayat
    Myfxbook hanya bisa berasal dari snapshot yang pernah dikumpulkan terminal. Saat start, terminal MENCARI database
    terminal lain di komputer ini (versi/folder sebelumnya: data/terminal.db) lalu mengimpor snapshot retail yang belum ada
    -> pembaruan versi (ekstrak zip baru) tidak lagi mengulang riwayat dari nol. Lihat import_previous().
  - Riwayat jangka panjang yang langsung tersedia: posisi trader kecil CFTC (cftc.small_traders, mingguan, resmi).
"""
import asyncio
import os
import pathlib
import re
import sqlite3
import time
from ..http import get_json
from ..config import MYFXBOOK_EMAIL, MYFXBOOK_PASSWORD
from .. import store

BASE = "https://www.myfxbook.com/api"
POLL_EVERY = 20 * 60
_session = dict(id=None, ts=0, error=None, last_ok=0)
_import = dict(at=0, rows=0, files=[], searched=0, error=None)


def enabled():
    return bool(MYFXBOOK_EMAIL and MYFXBOOK_PASSWORD)


def _f(v, nd):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if x == x else None


def _i(v):
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


async def _login():
    j = await get_json(f"{BASE}/login.json", params={"email": MYFXBOOK_EMAIL, "password": MYFXBOOK_PASSWORD})
    if j.get("error"):
        raise RuntimeError(j.get("message", "login failed"))
    _session["id"] = j["session"]
    _session["ts"] = time.time()
    return _session["id"]


def parse_outlook(j, ts):
    """Respons get-community-outlook -> baris siap simpan. Simbol tanpa nama / tanpa posisi dibuang, angka dibulatkan."""
    rows = []
    for s in j.get("symbols", []):
        name = (s.get("name") or "").strip()
        if not name:
            continue
        lv, sv = _f(s.get("longVolume"), 2), _f(s.get("shortVolume"), 2)
        lp, sp = _i(s.get("longPositions")), _i(s.get("shortPositions"))
        lpct, spct = _f(s.get("longPercentage"), 2), _f(s.get("shortPercentage"), 2)
        if lpct is None and spct is None and lv is None:
            continue
        if lpct is None and spct is not None:
            lpct = round(100 - spct, 2)
        if spct is None and lpct is not None:
            spct = round(100 - lpct, 2)
        rows.append((ts, name, lpct, spct, lv, sv, lp, sp, _f(s.get("avgLongPrice"), 5), _f(s.get("avgShortPrice"), 5)))
    return rows


async def poll_once():
    if not enabled():
        _session["error"] = "MYFXBOOK_EMAIL / MYFXBOOK_PASSWORD belum diisi"
        return 0
    try:
        if not _session["id"]:
            await _login()
        j = await get_json(f"{BASE}/get-community-outlook.json", params={"session": _session["id"]})
        if j.get("error"):
            _session["id"] = None
            await _login()
            j = await get_json(f"{BASE}/get-community-outlook.json", params={"session": _session["id"]})
        if j.get("error"):
            raise RuntimeError(j.get("message", "outlook error"))
    except Exception as exc:
        _session["error"] = str(exc)[:160]
        _session["id"] = None
        return 0
    ts = int(time.time())
    rows = parse_outlook(j, ts)
    if rows:
        await asyncio.to_thread(store.executemany, "INSERT INTO retail_snap VALUES(?,?,?,?,?,?,?,?,?,?)", rows)
    _session["error"] = None
    _session["last_ok"] = ts
    return len(rows)


def status():
    return dict(enabled=enabled(), error=_session["error"], last_ok=_session["last_ok"], interval=POLL_EVERY,
                imported=dict(rows=_import["rows"], files=len(_import["files"]), at=_import["at"], searched=_import["searched"]))


# ------------------------------------------------------------------------------------------------ riwayat dari instalasi lain
IMPORT_DAYS = 120          # sama dengan masa simpan retail_snap (store.prune)
IMPORT_MAX_FILES = 40
_COLS = ("ts", "symbol", "long_pct", "short_pct", "long_vol", "short_vol", "long_pos", "short_pos", "avg_long", "avg_short")


def candidate_dbs(root=None, me=None, home=None, extra=None, budget=4.0):
    """Database terminal lain di sekitar folder ini: folder induk s/d 3 tingkat di atas aplikasi dan folder Downloads/
    Desktop/Documents pengguna, pola */data/terminal.db, */terminal-app/data/terminal.db, */*/terminal-app/data/terminal.db
    dan */*/data/terminal.db; ditambah RETAIL_IMPORT_DB (.env, path dipisah ';'). DB milik terminal ini dilewati."""
    from ..config import ROOT, DB_PATH
    root = pathlib.Path(root or ROOT).resolve()
    me = pathlib.Path(me or DB_PATH).resolve()
    home = pathlib.Path(home) if home else pathlib.Path.home()
    extra = os.getenv("RETAIL_IMPORT_DB", "") if extra is None else extra
    out, seen, t0 = [], {me}, time.time()

    def add(f):
        try:
            f = pathlib.Path(f).resolve()
        except Exception:
            return
        if f in seen or not f.is_file() or f.name.startswith("mock"):
            return
        seen.add(f)
        out.append(f)
    for part in re.split(r"[;\n]", extra or ""):
        if part.strip():
            add(part.strip())
    bases = [root.parent, root.parent.parent, root.parent.parent.parent]
    bases += [home / d for d in ("Downloads", "Desktop", "Documents", "OneDrive/Desktop", "OneDrive/Documents")]
    done = set()
    for b in bases:
        try:
            b = b.resolve()
        except Exception:
            continue
        if b in done or not b.is_dir() or b == pathlib.Path(b.anchor):
            continue
        done.add(b)
        for pat in ("*/data/terminal.db", "*/terminal-app/data/terminal.db", "*/*/terminal-app/data/terminal.db", "*/*/data/terminal.db"):
            try:
                for f in b.glob(pat):
                    add(f)
                    if len(out) >= IMPORT_MAX_FILES or time.time() - t0 > budget:
                        return out
            except Exception:
                continue
    return out


def _read_rows(path, since):
    """Baca retail_snap dari DB lain secara read-only (aman walau terminal itu masih berjalan: mode WAL)."""
    uri = pathlib.Path(path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        has = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='retail_snap'").fetchone()
        if not has:
            return []
        return con.execute(f"SELECT {','.join(_COLS)} FROM retail_snap WHERE ts>=? AND symbol IS NOT NULL", (since,)).fetchall()
    finally:
        con.close()


def import_previous(paths=None, days=IMPORT_DAYS):
    """Impor snapshot retail dari database terminal lain (versi/folder sebelumnya) yang belum ada di DB ini.
    Kunci unik = (simbol, ts). Berkas yang tidak berubah sejak impor terakhir dilewati (catatan di kv). Mengembalikan jumlah baris baru."""
    since = int(time.time()) - days * 86400
    files = candidate_dbs() if paths is None else [pathlib.Path(p) for p in paths]
    _import["searched"] = len(files)
    done = store.kv_get("retail_import_seen", {}) or {}
    have = {(r["symbol"], r["ts"]) for r in store.query("SELECT symbol, ts FROM retail_snap WHERE ts>=?", (since,))}
    added, used = 0, []
    for f in files:
        try:
            st = f.stat()
            sig = f"{st.st_size}:{int(st.st_mtime)}"
            if done.get(str(f)) == sig:
                continue
            rows = [r for r in _read_rows(f, since) if (r[1], r[0]) not in have]
            done[str(f)] = sig
            if rows:
                store.executemany("INSERT INTO retail_snap VALUES(?,?,?,?,?,?,?,?,?,?)", rows)
                have.update((r[1], r[0]) for r in rows)
                added += len(rows)
                used.append(str(f))
        except Exception as exc:
            _import["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
    store.kv_set("retail_import_seen", done)
    _import.update(at=int(time.time()), rows=_import["rows"] + added, files=_import["files"] + used)
    return added


def _net(lv, sv):
    return round((lv or 0) - (sv or 0), 2)


def _clean(r):
    """Bulatkan juga saat membaca: baris lama di SQLite (versi sebelumnya) bisa berisi float mentah seperti 38.20285125461587."""
    r = dict(r)
    for k, nd in (("long_pct", 2), ("short_pct", 2), ("long_vol", 2), ("short_vol", 2), ("avg_long", 5), ("avg_short", 5)):
        if r.get(k) is not None:
            r[k] = round(r[k], nd)
    return r


def latest_table():
    """Satu baris per simbol: snapshot terbaru + Δ volume + tren. Tiga query total (sebelumnya 2 query PER simbol)."""
    latest = [_clean(r) for r in store.query(
        "SELECT s.* FROM retail_snap s JOIN (SELECT symbol, MAX(ts) m FROM retail_snap GROUP BY symbol) x ON s.symbol=x.symbol AND s.ts=x.m ORDER BY s.symbol"
    )]
    if not latest:
        return []
    horizon = max(r["ts"] for r in latest) - 6 * 3600
    recent = store.query("SELECT symbol, ts, long_vol, short_vol FROM retail_snap WHERE ts>=? ORDER BY symbol, ts", (horizon,))
    by = {}
    for r in recent:
        by.setdefault(r["symbol"], []).append(r)
    out = []
    for r in latest:
        hist = by.get(r["symbol"], [])
        net = _net(r["long_vol"], r["short_vol"])
        # Δ Vol = perubahan net volume dibanding snapshot ±1 jam lalu; bila histori < 1 jam, dibanding snapshot paling awal yang ada.
        dvol = None
        older = [x for x in hist if x["ts"] < r["ts"]]
        if older:
            target = r["ts"] - 3600
            ref = min(older, key=lambda x: abs(x["ts"] - target))
            dvol = round(net - _net(ref["long_vol"], ref["short_vol"]), 2)
        trend = [_net(x["long_vol"], x["short_vol"]) for x in hist[-24:]]
        lp, sp = r["long_pos"] or 0, r["short_pos"] or 0
        out.append(dict(symbol=r["symbol"], net_vol=net, total_pos=lp + sp, long_pct=r["long_pct"], short_pct=r["short_pct"], long_pos=r["long_pos"], short_pos=r["short_pos"],
                        long_vol=r["long_vol"], short_vol=r["short_vol"], dvol=dvol, trend=trend, avg_long=r["avg_long"], avg_short=r["avg_short"], ts=r["ts"]))
    return out


def history(symbol, days=14, max_points=600):
    """Histori satu simbol (urut waktu). Bila terlalu banyak titik, diambil merata dan titik terakhir selalu dipertahankan."""
    days = max(1, min(int(days), 120))
    since = int(time.time()) - days * 86400
    rows = [_clean(r) for r in store.query("SELECT * FROM retail_snap WHERE symbol=? AND ts>=? ORDER BY ts ASC", (symbol, since))]
    out = [dict(r, net_vol=_net(r["long_vol"], r["short_vol"]), total_pos=(r["long_pos"] or 0) + (r["short_pos"] or 0)) for r in rows]
    if len(out) > max_points:
        step = len(out) / max_points
        out = [out[int(i * step)] for i in range(max_points - 1)] + [out[-1]]
    return out
