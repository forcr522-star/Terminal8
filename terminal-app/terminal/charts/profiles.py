"""Profil CHART lama (nama + PIN) dari versi sebelumnya — TIDAK dipakai lagi untuk masuk.

Sekarang data CHART disimpan per alamat IP tanpa login (lihat owners.py). Tabel chart_profile tetap ada hanya supaya:
  - data profil lama (pemilik "p:<id>") tetap bernama di daftar admin (menu Data > Data chart per IP), dan admin bisa
    mengunduh cadangannya untuk diimpor user ke data IP-nya, atau menghapusnya;
  - impor otomatis dari instalasi terminal sebelumnya tetap membawa nama profil itu.
PIN hanya pernah tersimpan sebagai hash PBKDF2 (tidak pernah apa adanya) dan tidak diperiksa lagi.
"""
import re
import threading

from .. import store

SCHEMA = """
CREATE TABLE IF NOT EXISTS chart_profile(
    id TEXT PRIMARY KEY, name TEXT NOT NULL, nkey TEXT NOT NULL UNIQUE, salt TEXT NOT NULL, hash TEXT NOT NULL,
    iters INTEGER NOT NULL, tv INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL, seen REAL NOT NULL,
    fails INTEGER NOT NULL DEFAULT 0, locked REAL NOT NULL DEFAULT 0
);
"""
NAME_MIN, NAME_MAX = 3, 24
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._\-]*$")
PID_RE = re.compile(r"^[0-9a-f]{16}$")

_ready = {"path": None}
_lock = threading.Lock()


def _db_path():
    return str(store.DB_PATH) if hasattr(store, "DB_PATH") else ""


def ensure():
    path = _db_path()
    if _ready["path"] == path:
        return
    with _lock:
        if _ready["path"] == path:
            return
        with store._lock:
            store.conn().executescript(SCHEMA)
            store.conn().commit()
        _ready["path"] = path


def owner_of(pid):
    return "p:" + pid


def name_key(name):
    return " ".join(str(name).split()).casefold()


def clean_name(name):
    if not isinstance(name, str):
        raise ValueError("nama profil wajib diisi")
    name = " ".join(name.split())
    if not NAME_MIN <= len(name) <= NAME_MAX or not NAME_RE.match(name):
        raise ValueError("nama profil tidak valid")
    return name


def names():
    """{pemilik "p:<id>": (nama, dibuat, terakhir dipakai)} untuk daftar admin."""
    ensure()
    return {owner_of(r["id"]): (r["name"], r["created"], r["seen"])
            for r in store.query("SELECT id, name, created, seen FROM chart_profile", ())}


def count():
    ensure()
    return store.query("SELECT COUNT(*) AS n FROM chart_profile", ())[0]["n"]


def reset():
    """Dipakai pengujian."""
    _ready["path"] = None
