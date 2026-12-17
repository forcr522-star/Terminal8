"""Penyimpanan gambar (drawing) & workspace menu CHART di SQLite (data/terminal.db, tabel chart_*).

PEMILIK (kolom owner, ada di semua tabel chart): "admin" (semua sesi admin), "ip:<alamat>" (per alamat IP, tanpa login;
lihat owners.py) atau "p:<id>" (profil nama + PIN versi sebelumnya, hanya dikelola admin).
Setiap baca/tulis selalu dibatasi pemiliknya: user 1 tidak pernah membaca atau menimpa gambar user 2 / admin.
Database versi lama (tanpa kolom owner) dimigrasikan otomatis sekali dalam satu transaksi; semua isinya menjadi milik admin.

chart_drawing : satu baris = satu gambar milik satu pair (sym = ID pair, mis. BINANCE:BTCUSDT.P).
  body  JSON gambar dari browser (alat, titik waktu/harga, gaya, teks, kunci, sembunyi, visibilitas timeframe)
  u     waktu ubah terakhir (ms). Penggabungan per gambar: versi TERBARU menang. Dua browser yang mengubah gambar berbeda
        tidak saling menimpa, dan kiriman lama yang datang terlambat tidak mengembalikan versi lama.
  del   1 = gambar dihapus. Jejaknya disimpan CHART_TOMBSTONE_DAYS hari supaya perangkat lain ikut menghapusnya.
  saved waktu server saat disimpan (dipakai browser untuk mengambil perubahan dari perangkat lain).
chart_ws      : workspace (tata letak, pair & timeframe tiap chart, warna/tema), juga "versi terbaru menang".
chart_tpl     : template gambar (gaya tersimpan per alat, mis. "Fibo 1", "Fibo 2"), sama: terbaru menang + jejak hapus.

Cadangan: export_data() -> satu file JSON (format "terminal-chart") berisi gambar semua pair, template, dan workspace.
import_data() memasukkannya kembali (gabungkan / ganti) dalam SATU transaksi, dengan pratinjau (dry run) tanpa menulis.

TIDAK ada batas 30 gambar. CHART_MAX_DRAWINGS (bawaan 20.000 per pair) hanya pengaman database.
"""
import datetime as dt
import json
import math
import pathlib
import re
import sqlite3
import threading
import time
import zlib

from .. import store
from . import owners, profiles, settings as C, symbols

TABLES = {
    "chart_drawing": ("owner TEXT NOT NULL, sym TEXT NOT NULL, id TEXT NOT NULL, tool TEXT NOT NULL, body TEXT NOT NULL, "
                      "u INTEGER NOT NULL, del INTEGER NOT NULL DEFAULT 0, saved REAL NOT NULL, PRIMARY KEY(owner, sym, id)",
                      "sym, id, tool, body, u, del, saved"),
    "chart_ws": ("owner TEXT NOT NULL, k TEXT NOT NULL, body TEXT NOT NULL, u INTEGER NOT NULL, saved REAL NOT NULL, PRIMARY KEY(owner, k)",
                 "k, body, u, saved"),
    "chart_tpl": ("owner TEXT NOT NULL, id TEXT NOT NULL, tool TEXT NOT NULL, body TEXT NOT NULL, "
                  "u INTEGER NOT NULL, del INTEGER NOT NULL DEFAULT 0, saved REAL NOT NULL, PRIMARY KEY(owner, id)",
                  "id, tool, body, u, del, saved"),
}
SCHEMA = "".join(f"CREATE TABLE IF NOT EXISTS {t}({cols});\n" for t, (cols, _) in TABLES.items()) + """
CREATE INDEX IF NOT EXISTS ix_chart_drawing_own ON chart_drawing(owner, sym, saved);
CREATE INDEX IF NOT EXISTS ix_chart_tpl_own ON chart_tpl(owner, saved);
"""
ADMIN = "admin"
ID_RE = re.compile(r"^[A-Za-z0-9_\-]{4,64}$")
TOOL_RE = re.compile(r"^[a-z0-9_]{2,32}$")
WS_KEY_RE = re.compile(r"^[a-z0-9_\-]{1,32}$")
MAX_POINTS = 20000
MAX_WS_BYTES = 512 * 1024
MAX_TPL_BYTES = 64 * 1024
TPL_NAME_MAX = 64
# field gambar yang disimpan (sama dengan CS.pack di browser); field lain dari file impor diabaikan
DRAWING_KEYS = ("id", "tool", "pts", "s", "txt", "lock", "hide", "tfh", "z", "c", "u", "name")
FORMAT = "terminal-chart"                   # penanda file cadangan
FORMAT_VERSION = 1
PARTS = ("drawings", "templates", "workspace")
_ready = {"path": None}
_lock = threading.Lock()
_auto = dict(at=0, src=None, drawings=0, templates=0, workspace=False, searched=0, skipped=None, error=None)   # impor otomatis saat start


class SaveError(ValueError):
    pass


def _legacy(cx):
    """Tabel chart versi lama yang belum punya kolom owner."""
    out = []
    for t in TABLES:
        have = [r[1] for r in cx.execute(f"PRAGMA table_info({t})")]
        if have and "owner" not in have:
            out.append(t)
    return out


def _migrate(cx):
    """Tabel chart versi lama (tanpa kolom owner) -> tabel per pemilik. SATU transaksi tulis: gagal = tidak ada yang berubah.
    Semua gambar, template & workspace lama menjadi milik admin (dulu menu CHART khusus admin). Diperiksa ulang di dalam
    transaksi (BEGIN IMMEDIATE), jadi aman walau proses lain memigrasi pada saat yang sama."""
    if not _legacy(cx):
        return False
    if cx.in_transaction:
        cx.commit()
    cx.execute("BEGIN IMMEDIATE")
    try:
        todo = _legacy(cx)
        for t in todo:
            cols, old_cols = TABLES[t]
            cx.execute(f"ALTER TABLE {t} RENAME TO {t}_v1")
            cx.execute(f"CREATE TABLE {t}({cols})")
            cx.execute(f"INSERT INTO {t}(owner, {old_cols}) SELECT '{ADMIN}', {old_cols} FROM {t}_v1")
            cx.execute(f"DROP TABLE {t}_v1")
        cx.execute("COMMIT")
    except BaseException:
        if cx.in_transaction:
            cx.execute("ROLLBACK")
        raise
    if todo:
        print("[chart] database CHART diperbarui: data lama menjadi milik admin, data user tersimpan terpisah", flush=True)
    return bool(todo)


def ensure():
    path = str(store.DB_PATH) if hasattr(store, "DB_PATH") else ""
    if _ready["path"] == path:
        return
    with _lock:
        if _ready["path"] == path:
            return
        with store._lock:
            cx = store.conn()
            _migrate(cx)
            cx.executescript(SCHEMA)
            cx.commit()
        profiles.ensure()
        _ready["path"] = path


def _own(owner):
    if not owners.valid_owner(owner):
        raise SaveError("pemilik data chart tidak valid")
    return owner


def _user_limits(cx, owner):
    """Batas pengaman per pemilik USER (per alamat IP; admin hanya dibatasi per pair). Dipanggil sebelum commit -> semua atau tidak sama sekali."""
    if owner == ADMIN:
        return
    n, size = cx.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(body)), 0) FROM chart_drawing WHERE owner=? AND del=0", (owner,)).fetchone()
    if n > C.USER_MAX_DRAWINGS:
        raise SaveError(f"batas {C.USER_MAX_DRAWINGS:,} gambar per alamat IP terlampaui (hapus gambar lama dulu)")
    if size > C.USER_MAX_MB * 1048576:
        raise SaveError(f"batas ukuran gambar per alamat IP ({C.USER_MAX_MB} MB) terlampaui (hapus gambar lama dulu)")


def _tpl_max(owner):
    return C.MAX_TEMPLATES if owner == ADMIN else min(C.MAX_TEMPLATES, C.USER_MAX_TEMPLATES)


def _now_ms():
    return int(time.time() * 1000)


def _u(v):
    """Waktu ubah dari browser (ms). Jam perangkat yang terlalu maju dibatasi (maks. +1 hari dari jam server)."""
    try:
        u = int(v)
    except (TypeError, ValueError):
        raise SaveError("waktu ubah (u) tidak valid")
    if u <= 0:
        raise SaveError("waktu ubah (u) tidak valid")
    return min(u, _now_ms() + 86400000)


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _dump(obj, what="gambar"):
    """JSON ringkas. NaN/Infinity (bisa lolos dari JSON browser/file) ditolak sebagai SaveError, bukan galat server."""
    try:
        return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError):
        raise SaveError(f"{what} berisi angka tidak valid (NaN/Infinity)")


def _tfh(v, gid):
    if v is None:
        return None
    if not isinstance(v, list) or any(x not in C.TF_SEC for x in v):
        raise SaveError(f"daftar timeframe tersembunyi tidak valid ({gid})")
    return [tf for tf in C.TF_ORDER if tf in set(v)]


def prepare(d):
    """Periksa satu gambar -> (id, tool, objek bersih). Hanya field gambar yang dikenal yang disimpan; ukuran dibatasi."""
    if not isinstance(d, dict):
        raise SaveError("gambar harus objek JSON")
    gid, tool = d.get("id"), d.get("tool")
    if not isinstance(gid, str) or not ID_RE.match(gid):
        raise SaveError("id gambar tidak valid")
    if not isinstance(tool, str) or not TOOL_RE.match(tool):
        raise SaveError(f"alat gambar tidak valid ({gid})")
    pts = d.get("pts")
    if not isinstance(pts, list) or not pts or len(pts) > MAX_POINTS:
        raise SaveError(f"titik gambar tidak valid ({gid})")
    for p in pts:
        if not isinstance(p, dict) or not _finite(p.get("t")) or not _finite(p.get("p")):
            raise SaveError(f"titik gambar harus {{t, p}} angka ({gid})")
    if "s" in d and not isinstance(d["s"], dict):
        raise SaveError(f"gaya gambar harus objek ({gid})")
    obj = {k: d[k] for k in DRAWING_KEYS if k in d and d[k] is not None}
    obj["pts"] = [{"t": p["t"], "p": p["p"]} for p in pts]
    if "tfh" in obj:
        obj["tfh"] = _tfh(obj["tfh"], gid)
    obj["u"] = _u(d.get("u"))
    if len(_dump(obj).encode("utf-8")) > C.MAX_DRAWING_BYTES:
        raise SaveError(f"gambar terlalu besar ({gid})")
    return gid, tool, obj


def validate(d):
    """Periksa satu gambar dari browser -> (id, tool, body_json, u)."""
    gid, tool, obj = prepare(d)
    return gid, tool, _dump(obj), obj["u"]


def prepare_tpl(d):
    """Periksa satu template gambar -> (id, tool, objek bersih). Template = gaya (s) + visibilitas timeframe (tfh) satu alat."""
    if not isinstance(d, dict):
        raise SaveError("template harus objek JSON")
    tid, tool = d.get("id"), d.get("tool")
    if not isinstance(tid, str) or not ID_RE.match(tid):
        raise SaveError("id template tidak valid")
    if not isinstance(tool, str) or not TOOL_RE.match(tool):
        raise SaveError(f"alat template tidak valid ({tid})")
    name = d.get("name")
    name = " ".join(name.split()) if isinstance(name, str) else ""
    if not name or len(name) > TPL_NAME_MAX:
        raise SaveError(f"nama template wajib diisi, maks. {TPL_NAME_MAX} huruf ({tid})")
    st = d.get("s") if d.get("s") is not None else {}
    if not isinstance(st, dict):
        raise SaveError(f"gaya template harus objek ({tid})")
    obj = dict(id=tid, tool=tool, name=name, s=st, u=_u(d.get("u")))
    tfh = _tfh(d.get("tfh"), tid)
    if tfh:
        obj["tfh"] = tfh
    if d.get("def") is True:
        obj["def"] = True
    if _finite(d.get("c")):
        obj["c"] = int(d["c"])
    if len(_dump(obj, "template").encode("utf-8")) > MAX_TPL_BYTES:
        raise SaveError(f"template terlalu besar ({tid})")
    return tid, tool, obj


def save(owner, sym, upserts=(), deletes=()):
    """Simpan perubahan gambar satu pair milik `owner` dalam SATU transaksi. Kembali: jumlah disimpan / dilewati."""
    ensure()
    _own(owner)
    up = [validate(d) for d in upserts or []]
    rm = []
    for x in deletes or []:
        gid = x.get("id") if isinstance(x, dict) else None
        if not isinstance(gid, str) or not ID_RE.match(gid):
            raise SaveError("id gambar yang dihapus tidak valid")
        rm.append((gid, _u(x.get("u"))))
    now = time.time()
    saved = skipped = 0
    with store._lock:
        cx = store.conn()
        try:
            for gid, tool, body, u in up:
                cur = cx.execute(_DRAW_UP, (owner, sym, gid, tool, body, u, now))
                saved += cur.rowcount
                skipped += 1 - cur.rowcount
            for gid, u in rm:
                cur = cx.execute(_DRAW_RM, (owner, sym, gid, u, now))
                saved += cur.rowcount
                skipped += 1 - cur.rowcount
            n = cx.execute("SELECT COUNT(*) FROM chart_drawing WHERE owner=? AND sym=? AND del=0", (owner, sym)).fetchone()[0]
            if n > C.MAX_DRAWINGS:
                raise SaveError(f"batas pengaman {C.MAX_DRAWINGS:,} gambar per pair terlampaui")
            if up:
                _user_limits(cx, owner)
            cx.commit()
        except SaveError:
            cx.rollback()
            raise
        except Exception:
            cx.rollback()
            raise
    return dict(ok=True, saved=saved, skipped=skipped, count=n, rev=now)


def load(owner, sym, since=0.0):
    """Gambar satu pair milik `owner`. since > 0: hanya yang berubah sesudah `since` (termasuk yang dihapus) -> sinkron
    antar-perangkat pemilik yang sama."""
    ensure()
    _own(owner)
    if since:
        rows = store.query("SELECT id, body, u, del, saved FROM chart_drawing WHERE owner=? AND sym=? AND saved>? ORDER BY saved",
                           (owner, sym, float(since)))
    else:
        rows = store.query("SELECT id, body, u, del, saved FROM chart_drawing WHERE owner=? AND sym=? AND del=0", (owner, sym))
    items, gone = [], []
    rev = float(since or 0)
    for r in rows:
        rev = max(rev, r["saved"])
        if r["del"]:
            gone.append(dict(id=r["id"], u=r["u"]))
            continue
        try:
            items.append(json.loads(r["body"]))
        except ValueError:
            continue
    if not since:
        top = store.query("SELECT MAX(saved) AS m FROM chart_drawing WHERE owner=? AND sym=?", (owner, sym))
        rev = max(rev, (top[0]["m"] or 0.0) if top else 0.0)
    items.sort(key=lambda d: (d.get("z") or 0, d.get("c") or 0))
    return dict(sym=sym, items=items, deleted=gone, rev=rev)


def counts(owner):
    """Jumlah gambar aktif per pair milik `owner` (ditampilkan di pemilih pair)."""
    ensure()
    _own(owner)
    return {r["sym"]: r["n"] for r in store.query("SELECT sym, COUNT(*) AS n FROM chart_drawing WHERE owner=? AND del=0 GROUP BY sym",
                                                  (owner,))}


def owner_stats():
    """Per pemilik: jumlah pair, gambar, ukuran, template, ada workspace, waktu simpan terakhir (daftar admin)."""
    ensure()
    out = {}

    def row(o):
        return out.setdefault(o, dict(pairs=0, drawings=0, bytes=0, templates=0, workspace=False, saved=0.0))

    for r in store.query("SELECT owner, COUNT(DISTINCT CASE WHEN del=0 THEN sym END) AS p, SUM(del=0) AS n, "
                         "COALESCE(SUM(CASE WHEN del=0 THEN LENGTH(body) END),0) AS b, MAX(saved) AS s FROM chart_drawing GROUP BY owner", ()):
        x = row(r["owner"])
        x.update(pairs=r["p"] or 0, drawings=r["n"] or 0, bytes=r["b"] or 0)
        x["saved"] = max(x["saved"], r["s"] or 0.0)
    for r in store.query("SELECT owner, SUM(del=0) AS n, MAX(saved) AS s FROM chart_tpl GROUP BY owner", ()):
        x = row(r["owner"])
        x["templates"] = r["n"] or 0
        x["saved"] = max(x["saved"], r["s"] or 0.0)
    for r in store.query("SELECT owner, MAX(k='main') AS w, MAX(saved) AS s FROM chart_ws GROUP BY owner", ()):
        x = row(r["owner"])
        x["workspace"] = bool(r["w"])          # hanya tata letak "main"; "laststyle" = setelan terakhir alat gambar
        x["saved"] = max(x["saved"], r["s"] or 0.0)
    return out


def owner_count():
    """Jumlah pemilik selain admin yang punya data chart (per alamat IP + profil lama)."""
    return sum(1 for o in owner_stats() if o != ADMIN)


def delete_owner(owner):
    """Hapus SEMUA data CHART milik satu pemilik (alamat IP / profil lama beserta baris profilnya) dalam SATU transaksi.
    Dipakai admin (menu Data > Data chart per IP). Data admin tidak bisa dihapus di sini. Kembali: baris terhapus per tabel."""
    ensure()
    _own(owner)
    if owner == ADMIN:
        raise SaveError("data admin tidak bisa dihapus lewat fungsi ini")
    out = {}
    with store._lock:
        cx = store.conn()
        try:
            for t in TABLES:
                out[t] = cx.execute(f"DELETE FROM {t} WHERE owner=?", (owner,)).rowcount
            if owner.startswith("p:"):
                out["chart_profile"] = cx.execute("DELETE FROM chart_profile WHERE id=?", (owner[2:],)).rowcount
            cx.commit()
        except BaseException:
            cx.rollback()
            raise
    return out


def ws_get(owner, k="main"):
    ensure()
    _own(owner)
    rows = store.query("SELECT body, u, saved FROM chart_ws WHERE owner=? AND k=?", (owner, k))
    if not rows:
        return dict(k=k, ws=None, u=0, saved=0)
    try:
        ws = json.loads(rows[0]["body"])
    except ValueError:
        ws = None
    return dict(k=k, ws=ws, u=rows[0]["u"], saved=rows[0]["saved"])


def _ws_body(ws):
    if not isinstance(ws, dict):
        raise SaveError("workspace harus objek JSON")
    body = _dump(ws, "workspace")
    if len(body.encode("utf-8")) > MAX_WS_BYTES:
        raise SaveError("workspace terlalu besar")
    return body


def ws_save(owner, k, ws, u):
    ensure()
    _own(owner)
    if not isinstance(k, str) or not WS_KEY_RE.match(k):
        raise SaveError("nama workspace tidak valid")
    body = _ws_body(ws)
    u = _u(u)
    now = time.time()
    with store._lock:
        cx = store.conn()
        cur = cx.execute("INSERT INTO chart_ws(owner,k,body,u,saved) VALUES(?,?,?,?,?) ON CONFLICT(owner,k) DO UPDATE SET "
                         "body=excluded.body, u=excluded.u, saved=excluded.saved WHERE excluded.u >= chart_ws.u", (owner, k, body, u, now))
        cx.commit()
    return dict(ok=True, saved=bool(cur.rowcount), u=u, at=now)


def prune(days=None):
    """Jejak gambar & template yang dihapus lebih tua dari CHART_TOMBSTONE_DAYS hari dibuang (semua pemilik)."""
    ensure()
    cut = time.time() - (days or C.TOMBSTONE_DAYS) * 86400
    store.execute("DELETE FROM chart_drawing WHERE del=1 AND saved<?", (cut,))
    store.execute("DELETE FROM chart_tpl WHERE del=1 AND saved<?", (cut,))


# ------------------------------------------------------------------------------------------------ template gambar
def tpl_save(owner, upserts=(), deletes=()):
    """Simpan perubahan template milik `owner` (satu transaksi). Per template: versi terbaru (u) menang; hapus = jejak hapus."""
    ensure()
    _own(owner)
    up = [prepare_tpl(d) for d in upserts or []]
    rm = []
    for x in deletes or []:
        tid = x.get("id") if isinstance(x, dict) else None
        if not isinstance(tid, str) or not ID_RE.match(tid):
            raise SaveError("id template yang dihapus tidak valid")
        rm.append((tid, _u(x.get("u"))))
    now = time.time()
    saved = skipped = 0
    with store._lock:
        cx = store.conn()
        try:
            for tid, tool, obj in up:
                cur = cx.execute(_TPL_UP, (owner, tid, tool, _dump(obj, "template"), obj["u"], now))
                saved += cur.rowcount
                skipped += 1 - cur.rowcount
            for tid, u in rm:
                cur = cx.execute(_TPL_RM, (owner, tid, u, now))
                saved += cur.rowcount
                skipped += 1 - cur.rowcount
            n = cx.execute("SELECT COUNT(*) FROM chart_tpl WHERE owner=? AND del=0", (owner,)).fetchone()[0]
            if n > _tpl_max(owner):
                raise SaveError(f"batas pengaman {_tpl_max(owner):,} template terlampaui")
            cx.commit()
        except SaveError:
            cx.rollback()
            raise
        except Exception:
            cx.rollback()
            raise
    return dict(ok=True, saved=saved, skipped=skipped, count=n, rev=now)


def tpl_load(owner, since=0.0):
    """Semua template aktif milik `owner` (since=0) atau perubahan sesudah `since` (termasuk yang dihapus)."""
    ensure()
    _own(owner)
    if since:
        rows = store.query("SELECT id, body, u, del, saved FROM chart_tpl WHERE owner=? AND saved>? ORDER BY saved", (owner, float(since)))
    else:
        rows = store.query("SELECT id, body, u, del, saved FROM chart_tpl WHERE owner=? AND del=0", (owner,))
    items, gone, rev = [], [], float(since or 0)
    for r in rows:
        rev = max(rev, r["saved"])
        if r["del"]:
            gone.append(dict(id=r["id"], u=r["u"]))
            continue
        try:
            items.append(json.loads(r["body"]))
        except ValueError:
            continue
    if not since:
        top = store.query("SELECT MAX(saved) AS m FROM chart_tpl WHERE owner=?", (owner,))
        rev = max(rev, (top[0]["m"] or 0.0) if top else 0.0)
    items.sort(key=lambda d: (d.get("tool") or "", (d.get("name") or "").lower()))
    return dict(items=items, deleted=gone, rev=rev)


def summary(owner, admin=False):
    """Isi database chart milik `owner` (dialog unduh/impor): jumlah pair, gambar, template, ada workspace atau tidak.
    Lokasi database & info impor otomatis hanya untuk admin (info diagnostik); batas pengaman untuk data per alamat IP."""
    ensure()
    _own(owner)
    per = counts(owner)
    nt = store.query("SELECT COUNT(*) AS n FROM chart_tpl WHERE owner=? AND del=0", (owner,))[0]["n"]
    ws = store.query("SELECT u FROM chart_ws WHERE owner=? AND k='main'", (owner,))
    out = dict(pairs=len(per), drawings=sum(per.values()), per=per, templates=nt, workspace=bool(ws), ws_u=ws[0]["u"] if ws else 0,
               import_max_mb=C.IMPORT_MAX_MB)
    if admin:
        out.update(db=str(getattr(store, "DB_PATH", "")), auto=dict(_auto), owners=owner_count())
    if owner != ADMIN:
        out.update(limits=dict(drawings=C.USER_MAX_DRAWINGS, mb=C.USER_MAX_MB, templates=_tpl_max(owner)))
    return out


_DRAW_UP = ("INSERT INTO chart_drawing(owner,sym,id,tool,body,u,del,saved) VALUES(?,?,?,?,?,?,0,?) "
            "ON CONFLICT(owner,sym,id) DO UPDATE SET tool=excluded.tool, body=excluded.body, u=excluded.u, del=0, saved=excluded.saved "
            "WHERE excluded.u >= chart_drawing.u")
_DRAW_RM = ("INSERT INTO chart_drawing(owner,sym,id,tool,body,u,del,saved) VALUES(?,?,?,'','{}',?,1,?) "
            "ON CONFLICT(owner,sym,id) DO UPDATE SET body='{}', u=excluded.u, del=1, saved=excluded.saved WHERE excluded.u >= chart_drawing.u")
_TPL_UP = ("INSERT INTO chart_tpl(owner,id,tool,body,u,del,saved) VALUES(?,?,?,?,?,0,?) "
           "ON CONFLICT(owner,id) DO UPDATE SET tool=excluded.tool, body=excluded.body, u=excluded.u, del=0, saved=excluded.saved "
           "WHERE excluded.u >= chart_tpl.u")
_TPL_RM = ("INSERT INTO chart_tpl(owner,id,tool,body,u,del,saved) VALUES(?,?,'','{}',?,1,?) "
           "ON CONFLICT(owner,id) DO UPDATE SET body='{}', u=excluded.u, del=1, saved=excluded.saved WHERE excluded.u >= chart_tpl.u")


# ------------------------------------------------------------------------------------------------ cadangan: unduh
def export_data(owner, parts=PARTS, syms=None, tools=None):
    """Isi file cadangan milik `owner` (dict siap JSON). parts: drawings / templates / workspace. syms: hanya pair tertentu
    (None = semua). tools: hanya template alat tertentu (None = semua). 'scope' & 'tpl_scope' dicatat supaya impor mode GANTI
    tahu cakupannya. Gambar user lain tidak pernah ikut."""
    ensure()
    _own(owner)
    parts = [p for p in PARTS if p in set(parts or PARTS)]
    now = time.time()
    out = dict(format=FORMAT, version=FORMAT_VERSION, kind="templates" if parts == ["templates"] else "backup",
               app="Terminal · menu CHART", exported_at=dt.datetime.fromtimestamp(now, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               exported_ms=int(now * 1000))
    counts_ = dict(pairs=0, drawings=0, templates=0, workspace=False)
    if "drawings" in parts:
        want = sorted({x for x in syms or [] if symbols.valid_sid(x)})
        rows = store.query("SELECT sym, body FROM chart_drawing WHERE owner=? AND del=0 ORDER BY sym", (owner,))
        by = {}
        for r in rows:
            if want and r["sym"] not in want:
                continue
            try:
                by.setdefault(r["sym"], []).append(json.loads(r["body"]))
            except ValueError:
                continue
        for lst in by.values():
            lst.sort(key=lambda d: (d.get("z") or 0, d.get("c") or 0))
        out["scope"] = want or "all"
        out["drawings"] = by
        counts_.update(pairs=len(by), drawings=sum(len(v) for v in by.values()))
    if "templates" in parts:
        want_t = sorted({x for x in tools or [] if isinstance(x, str) and TOOL_RE.match(x)})
        items = [d for d in tpl_load(owner)["items"] if not want_t or d.get("tool") in want_t]
        out["tpl_scope"] = want_t or "all"
        out["templates"] = items
        counts_["templates"] = len(items)
    if "workspace" in parts:
        w = ws_get(owner, "main")
        if isinstance(w.get("ws"), dict):
            out["workspace"] = dict(ws=w["ws"], u=w["u"])
            counts_["workspace"] = True
    out["counts"] = counts_
    return out


# ------------------------------------------------------------------------------------------------ cadangan: impor
def parse_backup(raw, limit):
    """Bytes file unggahan -> dict cadangan. Menerima .json atau .json.gz; NaN/Infinity, format asing, dan versi lebih baru ditolak."""
    if not raw:
        raise SaveError("file kosong")
    if raw[:2] == b"\x1f\x8b":                                     # gzip: ekstrak dengan batas ukuran (bom zip ditolak)
        try:
            dz = zlib.decompressobj(16 + zlib.MAX_WBITS)
            out = dz.decompress(raw, limit + 1)
        except zlib.error:
            raise SaveError("file .gz rusak")
        if len(out) > limit or dz.unconsumed_tail:
            raise SaveError(f"isi file terlalu besar setelah diekstrak (maks. {limit // 1048576} MB)")
        raw = out
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SaveError("file bukan teks JSON (UTF-8)")

    def _no_const(c):
        raise ValueError(c)
    try:
        data = json.loads(text, parse_constant=_no_const)
    except (ValueError, RecursionError):
        raise SaveError("file bukan JSON yang valid")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise SaveError("bukan file cadangan chart terminal ini (format tidak dikenal)")
    ver = data.get("version")
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        raise SaveError("versi file cadangan tidak valid")
    if ver > FORMAT_VERSION:
        raise SaveError(f"file dibuat oleh versi terminal yang lebih baru (versi file {ver}, didukung {FORMAT_VERSION})")
    return data


def _file_items(data):
    """Isi file yang lolos pemeriksaan + jumlah yang dilewati karena rusak. Gambar per pair; ID ganda: yang terakhir dipakai."""
    bad = dict(drawings=0, templates=0)
    draws = {}
    raw_d = data.get("drawings")
    if raw_d is not None and not isinstance(raw_d, dict):
        raise SaveError("bagian 'drawings' di file rusak")
    for sym, lst in (raw_d or {}).items():
        if not symbols.valid_sid(sym) or not isinstance(lst, list):
            bad["drawings"] += len(lst) if isinstance(lst, list) else 1
            continue
        got = {}
        for d in lst:
            try:
                gid, tool, obj = prepare(d)
            except SaveError:
                bad["drawings"] += 1
                continue
            got[gid] = (tool, obj)
        if got:
            draws[sym] = got
    tpls = {}
    raw_t = data.get("templates")
    if raw_t is not None and not isinstance(raw_t, list):
        raise SaveError("bagian 'templates' di file rusak")
    for d in raw_t or []:
        try:
            tid, tool, obj = prepare_tpl(d)
        except SaveError:
            bad["templates"] += 1
            continue
        tpls[tid] = (tool, obj)
    ws = data.get("workspace")
    wsd = None
    if isinstance(ws, dict) and isinstance(ws.get("ws"), dict):
        try:
            _ws_body(ws["ws"])
            wsd = ws["ws"]
        except SaveError:
            pass
    return draws, tpls, wsd, bad


def _scope(v, ok):
    """'all' atau daftar (pair / alat) yang lolos pemeriksaan `ok`."""
    if v == "all":
        return "all"
    return {x for x in v if ok(x)} if isinstance(v, list) else set()


def _plan(cx, owner, mode, draws, tpls, wsd, data, parts, now_ms):
    """Rencana impor (belum ditulis): daftar operasi + statistik. Dipakai untuk pratinjau dan untuk impor sungguhan.
    GABUNGKAN: tidak ada yang dihapus. Belum ada / sudah dihapus -> ditambahkan (dipulihkan); sama-sama ada -> versi terbaru menang.
    GANTI    : cakupan file (pair yang ada di file, atau SEMUA pair bila file cadangan penuh) dibuat sama persis dengan file;
               gambar file ditulis sebagai perubahan terbaru dan gambar lain di cakupan itu dihapus. Template: per alat, sama."""
    ops, st = [], dict(mode=mode)
    if "drawings" in parts:
        s = dict(added=0, updated=0, restored=0, same=0, removed=0, pairs=0)
        target = set(draws)
        if mode == "replace":
            sc = _scope(data.get("scope"), symbols.valid_sid)
            if sc == "all":
                target |= {r[0] for r in cx.execute("SELECT DISTINCT sym FROM chart_drawing WHERE owner=? AND del=0", (owner,))}
            else:
                target |= sc
        for sym in sorted(target):
            ex = {r[0]: (r[1], r[2]) for r in cx.execute("SELECT id, u, del FROM chart_drawing WHERE owner=? AND sym=?", (owner, sym))}
            inc = draws.get(sym, {})
            touched = False
            for gid, (tool, obj) in inc.items():
                e = ex.get(gid)
                if mode == "replace":
                    u = max(now_ms, e[0] + 1) if e else now_ms
                    s["restored" if e and e[1] else "updated" if e else "added"] += 1
                elif e is None:
                    u = obj["u"]
                    s["added"] += 1
                elif e[1]:
                    u = max(obj["u"], e[0] + 1)                       # sudah dihapus di sini: dipulihkan dari file
                    s["restored"] += 1
                elif obj["u"] > e[0]:
                    u = obj["u"]
                    s["updated"] += 1
                else:
                    s["same"] += 1                                    # versi di database sama / lebih baru
                    continue
                ops.append(("d+", sym, gid, tool, dict(obj, u=u)))
                touched = True
            if mode == "replace":
                for gid, (u0, dl) in ex.items():
                    if not dl and gid not in inc:
                        ops.append(("d-", sym, gid, max(now_ms, u0 + 1)))
                        s["removed"] += 1
                        touched = True
            s["pairs"] += 1 if (touched or inc) else 0
        st["drawings"] = s
    if "templates" in parts:
        s = dict(added=0, updated=0, restored=0, same=0, removed=0)
        ex = {r[0]: (r[1], r[2], r[3]) for r in cx.execute("SELECT id, u, del, tool FROM chart_tpl WHERE owner=?", (owner,))}
        for tid, (tool, obj) in tpls.items():
            e = ex.get(tid)
            if mode == "replace":
                u = max(now_ms, e[0] + 1) if e else now_ms
                s["restored" if e and e[1] else "updated" if e else "added"] += 1
            elif e is None:
                u = obj["u"]
                s["added"] += 1
            elif e[1]:
                u = max(obj["u"], e[0] + 1)
                s["restored"] += 1
            elif obj["u"] > e[0]:
                u = obj["u"]
                s["updated"] += 1
            else:
                s["same"] += 1
                continue
            ops.append(("t+", tid, tool, dict(obj, u=u)))
        if mode == "replace":
            sc = _scope(data.get("tpl_scope"), lambda x: isinstance(x, str) and bool(TOOL_RE.match(x)))
            tools = {tool for tool, _ in tpls.values()} | (sc if isinstance(sc, set) else set())
            for tid, (u0, dl, tool) in ex.items():
                if not dl and tid not in tpls and (sc == "all" or tool in tools):
                    ops.append(("t-", tid, max(now_ms, u0 + 1)))
                    s["removed"] += 1
        st["templates"] = s
    if "workspace" in parts and wsd is not None:
        row = cx.execute("SELECT u FROM chart_ws WHERE owner=? AND k='main'", (owner,)).fetchone()
        u = max(now_ms, (row[0] + 1) if row else 0)
        ops.append(("w", wsd, u))
        st["workspace"] = True
    return ops, st


def _file_info(data, draws, tpls, wsd, bad):
    return dict(kind=data.get("kind"), exported_at=data.get("exported_at"), scope="all" if data.get("scope") == "all" else "pairs",
                pairs=len(draws), drawings=sum(len(v) for v in draws.values()), templates=len(tpls), workspace=wsd is not None,
                bad_drawings=bad["drawings"], bad_templates=bad["templates"],
                per={sym: len(v) for sym, v in sorted(draws.items())})


def import_data(owner, data, mode="merge", parts=PARTS, dry=False):
    """Masukkan file cadangan ke data milik `owner`. dry=True: hanya pratinjau kedua mode (tidak ada yang ditulis).
    Semua atau tidak sama sekali: batas pengaman (gambar per pair, batas per alamat IP, jumlah template) dicek sebelum commit."""
    ensure()
    _own(owner)
    if mode not in ("merge", "replace"):
        raise SaveError("mode impor harus 'merge' atau 'replace'")
    parts = [p for p in PARTS if p in set(parts or PARTS)]
    draws, tpls, wsd, bad = _file_items(data)
    info = _file_info(data, draws, tpls, wsd, bad)
    if not draws and not tpls and wsd is None and not (mode == "replace" and data.get("scope") == "all" and "drawings" in parts):
        if not dry:
            raise SaveError("file tidak berisi gambar, template, atau workspace yang bisa diimpor"
                            + (f" ({bad['drawings']} gambar & {bad['templates']} template rusak)" if bad["drawings"] or bad["templates"] else ""))
    now, now_ms = time.time(), _now_ms()
    with store._lock:
        cx = store.conn()
        if dry:
            plans = {m: _plan(cx, owner, m, draws, tpls, wsd, data, parts, now_ms)[1] for m in ("merge", "replace")}
            return dict(ok=True, dry=True, file=info, current=_current(cx, owner), **plans)
        ops, st = _plan(cx, owner, mode, draws, tpls, wsd, data, parts, now_ms)
        try:
            syms = set()
            for op in ops:
                if op[0] == "d+":
                    _, sym, gid, tool, obj = op
                    cx.execute(_DRAW_UP, (owner, sym, gid, tool, _dump(obj), obj["u"], now))
                    syms.add(sym)
                elif op[0] == "d-":
                    cx.execute(_DRAW_RM, (owner, op[1], op[2], op[3], now))
                elif op[0] == "t+":
                    _, tid, tool, obj = op
                    cx.execute(_TPL_UP, (owner, tid, tool, _dump(obj, "template"), obj["u"], now))
                elif op[0] == "t-":
                    cx.execute(_TPL_RM, (owner, op[1], op[2], now))
                elif op[0] == "w":
                    cx.execute("INSERT INTO chart_ws(owner,k,body,u,saved) VALUES(?,'main',?,?,?) ON CONFLICT(owner,k) DO UPDATE SET "
                               "body=excluded.body, u=excluded.u, saved=excluded.saved", (owner, _ws_body(op[1]), op[2], now))
            for sym in sorted(syms):
                n = cx.execute("SELECT COUNT(*) FROM chart_drawing WHERE owner=? AND sym=? AND del=0", (owner, sym)).fetchone()[0]
                if n > C.MAX_DRAWINGS:
                    raise SaveError(f"impor dibatalkan: {sym} akan punya {n:,} gambar (batas pengaman {C.MAX_DRAWINGS:,} per pair)")
            try:
                _user_limits(cx, owner)
            except SaveError as exc:
                raise SaveError("impor dibatalkan: " + str(exc))
            nt = cx.execute("SELECT COUNT(*) FROM chart_tpl WHERE owner=? AND del=0", (owner,)).fetchone()[0]
            if nt > _tpl_max(owner):
                raise SaveError(f"impor dibatalkan: jumlah template akan {nt:,} (batas pengaman {_tpl_max(owner):,})")
            cx.commit()
        except BaseException:
            cx.rollback()
            raise
    return dict(ok=True, dry=False, file=info, rev=now, **{mode: st})


def _current(cx, owner):
    per = {r[0]: r[1] for r in cx.execute("SELECT sym, COUNT(*) FROM chart_drawing WHERE owner=? AND del=0 GROUP BY sym", (owner,))}
    nt = cx.execute("SELECT COUNT(*) FROM chart_tpl WHERE owner=? AND del=0", (owner,)).fetchone()[0]
    ws = cx.execute("SELECT u FROM chart_ws WHERE owner=? AND k='main'", (owner,)).fetchone()
    return dict(pairs=len(per), drawings=sum(per.values()), templates=nt, workspace=ws is not None)


# ------------------------------------------------------------------------------------------------ dari instalasi sebelumnya
PROFILE_COLS = ("id", "name", "nkey", "salt", "hash", "iters", "tv", "created", "seen")


def is_empty():
    """Database ini belum pernah menyimpan apa pun dari menu CHART (gambar, jejak hapus, template, workspace, profil lama)."""
    ensure()
    return not any(store.query(f"SELECT 1 AS x FROM {t} LIMIT 1", ()) for t in (*TABLES, "chart_profile"))


def _profile_ok(p):
    """Baris profil dari database lain dipakai hanya bila bentuknya benar (hash PIN tetap hash, tidak pernah PIN asli)."""
    try:
        return (bool(profiles.PID_RE.match(p["id"])) and profiles.clean_name(p["name"]) == p["name"]
                and p["nkey"] == profiles.name_key(p["name"]) and re.fullmatch(r"[0-9a-f]{32}", p["salt"]) is not None
                and re.fullmatch(r"[0-9a-f]{64}", p["hash"]) is not None and 1000 <= int(p["iters"]) <= 10_000_000
                and int(p["tv"]) >= 1)
    except (TypeError, ValueError, KeyError):
        return False


def _read_previous(path):
    """Isi CHART dari database terminal lain (read-only; aman walau terminal itu masih berjalan)
    -> (waktu ubah terakhir, {pemilik: data cadangan}, [profil lama]). Database versi lama (tanpa kolom owner) = milik admin."""
    uri = pathlib.Path(path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'chart%'")}
        tables = [t for t in TABLES if t in have]
        if "chart_drawing" not in have:
            return None
        top = max((con.execute(f"SELECT MAX(saved) FROM {t}").fetchone()[0] or 0.0) for t in tables)
        own = {t: "owner" if "owner" in [r[1] for r in con.execute(f"PRAGMA table_info({t})")] else f"'{ADMIN}'" for t in tables}
        by = {}

        def bk(o):
            return by.setdefault(o, dict(format=FORMAT, version=FORMAT_VERSION, scope="all", drawings={}, templates=[], workspace=None))

        for o, sym, body, u in con.execute(f"SELECT {own['chart_drawing']}, sym, body, u FROM chart_drawing WHERE del=0"):
            try:
                d = dict(json.loads(body), u=u)
            except (ValueError, TypeError):
                continue
            if owners.valid_owner(o):
                bk(o)["drawings"].setdefault(sym, []).append(d)
        if "chart_tpl" in have:
            for o, body, u in con.execute(f"SELECT {own['chart_tpl']}, body, u FROM chart_tpl WHERE del=0"):
                try:
                    d = dict(json.loads(body), u=u)
                except (ValueError, TypeError):
                    continue
                if owners.valid_owner(o):
                    bk(o)["templates"].append(d)
        if "chart_ws" in have:
            for o, body, u in con.execute(f"SELECT {own['chart_ws']}, body, u FROM chart_ws WHERE k='main'"):
                try:
                    w = json.loads(body)
                except ValueError:
                    continue
                if owners.valid_owner(o):
                    bk(o)["workspace"] = dict(ws=w, u=u)
        profs = []
        if "chart_profile" in have:
            profs = [p for p in (dict(zip(PROFILE_COLS, r)) for r in con.execute(f"SELECT {', '.join(PROFILE_COLS)} FROM chart_profile"))
                     if _profile_ok(p)]
        ids = {p["id"] for p in profs}
        by = {o: d for o, d in by.items() if not o.startswith("p:") or o[2:] in ids}   # profil lama tanpa baris profil (yatim): tidak diambil
        if not by and not profs:
            return None
        return top, by, profs
    finally:
        con.close()


def _copy_profiles(profs):
    """Profil lama dari instalasi sebelumnya: hanya supaya data "p:<id>" tetap bernama di daftar admin (PIN tidak dipakai lagi)."""
    if not profs:
        return 0
    n = 0
    with store._lock:
        cx = store.conn()
        try:
            for p in profs:
                n += cx.execute("INSERT OR IGNORE INTO chart_profile(id,name,nkey,salt,hash,iters,tv,created,seen,fails,locked) "
                                "VALUES(?,?,?,?,?,?,?,?,?,0,0)", tuple(p[c] for c in PROFILE_COLS)).rowcount
            cx.commit()
        except BaseException:
            cx.rollback()
            raise
    return n


def import_previous(paths=None):
    """Saat start, HANYA bila database CHART ini masih kosong (mis. versi terminal baru diekstrak ke folder baru):
    gambar, template & tata letak diambil dari database terminal lain di komputer ini yang terakhir diubah
    (folder versi sebelumnya; pencarian sama dengan impor riwayat retail). Setiap pemilik (admin & tiap alamat IP) tetap
    terpisah. Database yang sudah berisi tidak pernah disentuh, jadi gambar yang sengaja dihapus tidak muncul lagi.
    Mengembalikan ringkasan impor atau None."""
    from ..providers import myfxbook
    if not is_empty():
        _auto.update(skipped="database CHART ini sudah berisi")
        return None
    files = myfxbook.candidate_dbs() if paths is None else [pathlib.Path(p) for p in paths]
    _auto["searched"] = len(files)
    best = None
    for f in files:
        try:
            got = _read_previous(f)
        except Exception as exc:
            _auto["error"] = f"{pathlib.Path(f).name}: {type(exc).__name__}: {str(exc)[:120]}"
            continue
        if got and (best is None or got[0] > best[1]):
            best = (f, got[0], got[1], got[2])
    if best is None:
        _auto.update(skipped="tidak ada database terminal lain yang berisi data CHART")
        return None
    src, _, owners, profs = best
    nprof = _copy_profiles(profs)
    tot = dict(drawings=0, templates=0, workspace=False, owners=0)
    for owner in sorted(owners, key=lambda o: o != ADMIN):
        try:
            res = import_data(owner, owners[owner], "merge", PARTS)
        except SaveError as exc:
            _auto["error"] = f"{owner}: {exc}"
            continue
        st = res.get("merge") or {}
        tot["drawings"] += (st.get("drawings") or {}).get("added", 0)
        tot["templates"] += (st.get("templates") or {}).get("added", 0)
        tot["workspace"] = tot["workspace"] or bool(st.get("workspace"))
        tot["owners"] += 1
    _auto.update(at=time.time(), src=str(src), profiles=nprof, skipped=None, **tot)
    return dict(ok=True, src=str(src), profiles=nprof, **tot)
