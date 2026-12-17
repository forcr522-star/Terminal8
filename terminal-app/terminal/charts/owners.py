"""Pemilik data CHART tanpa login: gambar, template & tata letak disimpan per ALAMAT IP.

Masuk terminal cukup dengan kunci akses (ADMIN_KEY / USER_KEY). Menu MARKET > Chart tidak meminta login lagi.

Pemilik (kolom owner di semua tabel chart_*):
  "admin"        semua sesi ADMIN: satu set data di semua perangkat admin (termasuk data CHART lama).
                 CHART_ADMIN_PER_IP=1 -> admin juga per alamat IP (sama seperti user).
  "ip:<alamat>"  USER: satu set data per alamat IP. IPv4 apa adanya (ip:203.0.113.7). IPv6 per jaringan /64
                 (ip:2001:db8:5:6::/64) karena satu rumah / HP mendapat satu /64 dan 64 bit terakhirnya berganti-ganti.
  "p:<id>"       profil nama + PIN dari versi sebelumnya. Tidak dipakai lagi untuk masuk; datanya tetap tersimpan dan
                 admin bisa mengunduh / menghapusnya (menu Data > Data chart per IP).

Alamat IP pengunjung (tidak pernah diambil dari isi permintaan):
  - lewat Cloudflare tunnel: uvicorn memakai X-Forwarded-For dari cloudflared (proxy tepercaya di 127.0.0.1). Bila koneksi
    tetap tercatat dari komputer ini sendiri, header CF-Connecting-IP dipakai. Header itu HANYA dipercaya dari komputer
    ini (cloudflared), jadi perangkat lain di jaringan lokal tidak bisa memalsukan IP lewat header.
  - akses langsung (jaringan lokal / komputer ini): alamat koneksinya.

Token halaman: /api/chart/me memberi token bertanda tangan (HMAC dengan rahasia server) berisi pemilik saat chart dibuka.
Browser mengirimnya di header X-Chart-Owner pada setiap permintaan data chart. Bila IP berganti di tengah jalan (HP pindah
Wi-Fi <-> data seluler), halaman yang sedang terbuka tetap membaca & menyimpan ke data yang sama, jadi data dua IP tidak
pernah tercampur. Muat ulang halaman = pemilik dihitung lagi dari IP saat itu.
"""
import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time

from .. import store
from . import settings as C

ADMIN = "admin"
TOKEN_HEADER = "x-chart-owner"
TOKEN_DAYS = 30
KV_SECRET = "chart_owner_secret"
OWNER_RE = re.compile(r"^(admin|p:[0-9a-f]{16}|ip:[0-9a-f.:]{2,39}(?:/64)?)$")

_lock = threading.Lock()
_secret = {"path": None, "key": None}


# ------------------------------------------------------------------------------------------------ alamat IP
def _addr(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 64:
        return None
    try:
        return ipaddress.ip_address(value.strip().split("%")[0])
    except ValueError:
        return None


def client_ip(peer, cf_header=None):
    """Alamat IP pengunjung dari alamat koneksi (sesudah X-Forwarded-For diproses uvicorn) + header CF-Connecting-IP.
    CF-Connecting-IP dipercaya hanya bila koneksi datang dari komputer ini (cloudflared) atau bukan koneksi jaringan."""
    ip = _addr(peer)
    if ip is not None and ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip is None or ip.is_loopback:
        cf = _addr(cf_header)
        if cf is not None:
            return cf.ipv4_mapped if cf.version == 6 and cf.ipv4_mapped else cf
    return ip


def ip_key(ip):
    """Bentuk baku alamat untuk pemilik: IPv4 apa adanya, IPv6 jaringan /64."""
    if ip is None:
        return "127.0.0.1"
    if ip.version == 6:
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def owner_for(ip):
    return "ip:" + ip_key(ip)


def is_ip(owner):
    return isinstance(owner, str) and owner.startswith("ip:")


def valid_owner(owner):
    if not isinstance(owner, str) or not OWNER_RE.match(owner):
        return False
    if not is_ip(owner):
        return True
    v = owner[3:]
    try:
        if v.endswith("/64"):
            net = ipaddress.ip_network(v, strict=True)
            return net.version == 6 and str(net) == v
        ip = ipaddress.ip_address(v)
        return ip.version == 4 and str(ip) == v
    except ValueError:
        return False


# ------------------------------------------------------------------------------------------------ token halaman
def _db_path():
    return str(store.DB_PATH) if hasattr(store, "DB_PATH") else ""


def _key():
    path = _db_path()
    if _secret["path"] == path and _secret["key"]:
        return _secret["key"]
    with _lock:
        if _secret["path"] == path and _secret["key"]:
            return _secret["key"]
        val = store.kv_get(KV_SECRET)
        if not (isinstance(val, str) and re.fullmatch(r"[0-9a-f]{64}", val)):
            val = secrets.token_hex(32)
            store.kv_set(KV_SECRET, val)
        _secret.update(path=path, key=bytes.fromhex(val))
        return _secret["key"]


def _sig(msg):
    return hmac.new(_key(), ("chart-owner:" + msg).encode(), hashlib.sha256).hexdigest()[:40]


def token(owner, iat=None):
    msg = f"{owner}|{int(iat if iat is not None else time.time())}"
    return f"{msg}|{_sig(msg)}"


def read_token(value):
    """Isi header X-Chart-Owner -> (pemilik tertulis, sah) atau None bila bentuknya rusak.
    sah = tanda tangan cocok dan umur token <= TOKEN_DAYS hari."""
    if not isinstance(value, str) or len(value) > 160:
        return None
    parts = value.split("|")
    if len(parts) != 3 or not parts[1].isdigit() or not is_ip(parts[0]) or not valid_owner(parts[0]):
        return None
    msg = f"{parts[0]}|{parts[1]}"
    age = time.time() - int(parts[1])
    ok = hmac.compare_digest(_sig(msg), parts[2]) and -300 < age < TOKEN_DAYS * 86400
    return parts[0], ok


def resolve(role_admin, peer, cf_header, tok):
    """(pemilik, berubah). berubah=True: token halaman milik IP lain dan tidak sah lagi -> browser membuka ulang chart."""
    if role_admin and not C.ADMIN_PER_IP:
        return ADMIN, False
    cur = owner_for(client_ip(peer, cf_header))
    if not tok:
        return cur, False
    got = read_token(tok)
    if got is None:
        return cur, True
    owner, ok = got
    if ok or owner == cur:
        return owner, False
    return cur, True


def label(owner):
    """Teks yang ditampilkan untuk pemilik."""
    if owner == ADMIN:
        return "admin"
    if is_ip(owner):
        return "IP " + owner[3:]
    return "profil lama"


def reset():
    """Dipakai pengujian."""
    _secret.update(path=None, key=None)
