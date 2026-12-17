"""Saringan informasi diagnostik untuk peran USER (pengunjung biasa).

Admin melihat semuanya. User TIDAK boleh melihat informasi internal server:
  - teks error / jenis exception / URL sumber yang gagal,
  - daftar endpoint/menu yang gagal diperbarui (popup DATA TERSIMPAN DI SERVER),
  - status per sumber data (sumber mana yang hidup / mati, channel/akun feed yang dipakai),
  - lokasi database dan konfigurasi feed,
  - nama teknis bagian dalam server (jalur endpoint, nama modul kode, host, tabel database, fungsi job): DISAMARKAN, bukan dihapus -
    peta & panel THINKING tetap utuh (jumlah, kabel, arus), hanya namanya diganti nama samaran.
Data pasar, hasil analisa, berita, dan log bot tetap tampil apa adanya.

Penyaringan dilakukan di server (bukan hanya disembunyikan di tampilan) agar tidak bisa dibaca lewat /api langsung.
Respons yang tersimpan (snapshot) dipakai bersama semua pengunjung -> hasil saringan di-cache per isi snapshot,
jadi tiap versi data hanya diurai sekali.
"""
import collections
import hashlib
import json
import re
import secrets
import threading

from . import snapshots as S

GENERIC = "Data sementara tidak tersedia. Server mencoba ulang otomatis."
SHORT = "tidak tersedia"
# kunci yang dibuang seluruhnya untuk user
DROP = frozenset({"errors", "last_url", "via", "db", "accounts_cfg", "rss", "llm_status", "public_url", "local_url", "health",
                  "watchdog", "failed_hosts", "disabled"})
# pola byte yang menandakan respons mungkin berisi info diagnostik (cek cepat sebelum mengurai JSON)
_TRIGGERS = (b'"error', b'_error"', b'"errors"', b'"last_url"', b'"via"', b'"db"', b'"accounts_cfg"', b'"sources":{', b'"health"', b'"public_url"')
_BIG = 256 * 1024
_cache = collections.OrderedDict()          # (path, query) -> (body asli, body tersaring)
_CACHE_MAX = 192


def _is_err_key(k):
    return k == "error" or k.endswith("_error")


# Pesan teknis = bocoran internal (nama exception, URL/host sumber, kode HTTP, timeout, path berkas). Pesan penjelasan biasa
# untuk pengguna (mis. "pair ini tidak dipantau") tetap ditampilkan.
_TECH = re.compile(r"\b[A-Z][A-Za-z]*(?:Error|Exception|Timeout|Exit)\b|https?://|\bHTTP\s?\d{3}\b|\b\d{3} (?:Client|Server) Error|"
                   r"\b[a-z][\w-]*\.[a-z][\w.-]*\b|time ?out|traceback|errno|[A-Za-z]:\\|\.py\b|\.db\b|\bsqlite", re.I)


_EXC_PREFIX = re.compile(r"^\s*[A-Za-z_.]*(?:Error|Exception|Warning)\s*:\s*")


def technical(msg):
    return isinstance(msg, str) and bool(_TECH.search(msg))


def clean(msg, fallback):
    """Pesan error untuk user: awalan nama exception dibuang; bila isinya teknis -> teks umum."""
    if not isinstance(msg, str):
        return msg
    m = _EXC_PREFIX.sub("", msg).strip()
    return fallback if not m or technical(m) else m


# ------------------------------------------------------------------------------------------------ nama samaran (USER)
# Jalur endpoint, nama modul, host, tabel, dan fungsi job = denah bagian dalam server (bahan penyusup mencari celah). Untuk USER
# diganti nama samaran: nomor urut per jenis, STABIL selama proses berjalan dan sama di semua respons (peta & panel THINKING
# menyebut nama yang sama). Id simpul diganti kode acak berkunci per proses -> tidak bisa ditebak balik dari nama asli.
_ALIAS = {}
_ALIAS_N = collections.Counter()
_ALIAS_LOCK = threading.Lock()
_ID_KEY = secrets.token_bytes(16)


def alias_no(kind, key):
    """Nomor samaran stabil untuk (jenis, nama asli): 1, 2, 3, ... menurut urutan pertama kali terlihat."""
    k = (kind, key)
    n = _ALIAS.get(k)
    if n is None:
        with _ALIAS_LOCK:
            n = _ALIAS.get(k)
            if n is None:
                _ALIAS_N[kind] += 1
                n = _ALIAS[k] = _ALIAS_N[kind]
    return n


def table_alias(name):
    return f"Tabel data {alias_no('table', str(name)):02d}"


def opaque_id(rid):
    return "n" + hashlib.blake2s(str(rid).encode(), key=_ID_KEY, digest_size=5).hexdigest()


def scrub(o):
    """Salinan objek tanpa info diagnostik. Kunci error* bernilai -> diganti teks umum; status per sumber (dict) dibuang."""
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if k in DROP:
                continue
            if _is_err_key(k):
                out[k] = (clean(v, SHORT) if v else v) if not isinstance(v, (dict, list)) else None
                continue
            if k == "sources" and isinstance(v, dict):          # peta status per sumber -> rahasia admin
                continue
            out[k] = scrub(v)
        return out
    if isinstance(o, list):
        return [scrub(v) for v in o]
    return o


def _snapshots_view(d):
    """Popup DATA TERSIMPAN: user hanya melihat ringkasan per menu, tanpa daftar endpoint gagal & pesan error."""
    keep = ("stored", "planned", "ready", "bytes", "updated", "oldest", "groups", "failing", "inflight")
    out = {k: d.get(k) for k in keep if k in d}
    pl = d.get("preload") or {}
    out["preload"] = {k: pl.get(k) for k in ("phase", "done", "total", "started", "finished")}
    return out


# Isi analisa pair (menu SIGNAL) untuk USER: hasil analisa tampil (arah, level setup, zona, struktur, likuiditas, fib, status filter),
# tetapi CARA KERJA strategi tidak dikirim (rahasia pemilik): daftar cek keputusan, statistik walk-forward, parameter, diagnosa &
# kandidat yang ditahan (berisi ambang aturan), riwayat setup internal, rincian validasi/tangga target, lapisan fundamental.
_SIG_ONE_DROP = ("checklist", "stats", "params", "diag", "blocked", "setups", "new", "issued", "lots", "contract")
_SIG_SETUP_DROP = ("checks", "filters", "ladder", "trigger", "tp1_src", "tp2_src", "pivots", "score")


def _signal_detail_view(d):
    one = d.get("one")
    if isinstance(one, dict):
        for k in _SIG_ONE_DROP:
            one.pop(k, None)
        cb = one.get("combo")
        if isinstance(cb, dict):
            fams = [dict(family=f.get("family"), vote=f.get("vote"), active=f.get("active")) for f in cb.get("families") or [] if isinstance(f, dict)]
            one["combo"] = dict({k: cb.get(k) for k in ("dir", "regime", "htf", "htf_label", "bull", "bear", "recent", "tf", "mode") if k in cb}, families=fams)
        st = one.get("setup")
        if isinstance(st, dict):
            for k in _SIG_SETUP_DROP:
                st.pop(k, None)
    d.pop("layers", None)
    if d.get("reason"):
        d["reason"] = "menunggu setup yang lolos semua syarat"
    return d


def _ops_view(d):
    """Menu THINKING (thinking/ops) untuk USER: arus kerja terminal tetap terlihat (jumlah, laju, durasi, jenis), tanpa nama/host/URL
    sumber, status per sumber, teks error, daftar endpoint, kunci database, maupun info proses server. Nama tabel database &
    nama job yang menyebut penyedia/teknologi diganti nama samaran (tetap tampil, tidak dihapus)."""
    from . import ops
    for j in d.get("jobs") or []:
        if isinstance(j, dict):
            j.pop("err", None)
            j.pop("running", None)
            if j.get("kind") == "stream":
                j.pop("detail", None)
            if isinstance(j.get("name"), str):
                j["name"] = ops.USER_NAMES.get(j["name"], j["name"])
    h = d.get("http")
    if isinstance(h, dict):
        h.pop("pool", None)
        h["recent"] = [dict(t=r.get("t"), ms=r.get("ms"), kb=r.get("kb"), ok=isinstance(r.get("st"), int) and r["st"] < 400)
                       for r in h.get("recent") or [] if isinstance(r, dict)]
    w = d.get("writes")
    if isinstance(w, dict):
        w["recent"] = [dict(t=r.get("t"), op=r.get("op"), table=table_alias(r["table"]) if r.get("table") else None, rows=r.get("rows"),
                            ms=r.get("ms")) for r in w.get("recent") or [] if isinstance(r, dict)]
        per = collections.Counter()
        for name, n in w.get("top") or []:
            per[table_alias(str(name).split(":", 1)[0])] += n
        w["top"] = per.most_common(12)
    n = d.get("news")
    if isinstance(n, dict):
        n["polls"] = [dict(t=r.get("t"), kind=r.get("kind"), ms=r.get("ms"), items=r.get("items"), ok=r.get("st") == "ok")
                      for r in n.get("polls") or [] if isinstance(r, dict)]
        n.pop("running", None)
        # temuan baru: judul + jenis + latensi saja (nama sumber = channel/akun yang dipantau -> admin)
        n["recent"] = [dict(t=r.get("t"), kind=r.get("kind"), group=r.get("group"), title=r.get("title"), lat=r.get("lat"),
                            prio=r.get("prio"), tier=r.get("tier")) for r in n.get("recent") or [] if isinstance(r, dict)]
        js = n.get("jetstream")
        if isinstance(js, dict):
            n["jetstream"] = {k: js.get(k) for k in ("connected", "accounts", "posts") if k in js}
    d.pop("sources", None)
    d.pop("proc", None)
    return d


# Label samaran PETA SISTEM untuk USER. Tahap fungsi yang menyebut teknik/jalur internal diberi nama umum; tahap lain tetap.
_STAGE_USER = {"h.imp": "Klien HTTP alternatif", "h.doh": "Resolusi nama cadangan", "sn.priv": "Saringan tampilan",
               "sn.serve": "Sajikan data · hit / miss", "sn.comp": "Hitung data menu", "nn.get": "Permintaan kondisional (hemat kuota)",
               "nn.push": "Aliran push Bluesky", "sn.evict": "Batas cache memori"}
# modul kode -> "<peran klaster> NN"
_MOD_USER = {"ing": "Modul ingesti", "net": "Modul jaringan", "data": "Penyedia data", "ana": "Modul analitik", "sig": "Modul sinyal",
             "liq": "Modul likuiditas", "chart": "Modul chart", "agent": "Modul agen", "api": "Modul layanan", "store": "Modul penyimpanan",
             "sys": "Modul sistem", "rt": "Modul realtime", "ui": "Modul tampilan", "job": "Modul job"}
_VIEW_USER = {"v:boot": "Pemuat awal terminal", "v:core": "Inti terminal", "v:sw": "Notifikasi browser"}
_CLUSTER_USER = {"ep": "LAYANAN DATA"}
_CAT_USER = {"api": "LAYANAN & SNAPSHOT"}
_NODE_DROP = ("d", "note", "path", "fn", "m", "ttl")      # docstring/komentar kode, jalur modul, nama fungsi, modul pemilik, TTL
_KEEP_ID = ("hub:", "ag:")                                # id yang tidak membuka apa pun (gerbang sumber, agent) + "user"


def _node_alias(n, ops):
    rid, k = str(n.get("id") or ""), n.get("k")
    if k == "mod":
        return f"{_MOD_USER.get(n.get('c'), 'Modul')} {alias_no(('mod', n.get('c')), rid):02d}"
    if k == "stage":
        return _STAGE_USER.get(rid, n.get("l"))
    if k == "ep":
        sg = str(n.get("sg") or "DATA")
        return f"{sg} · layanan {alias_no(('ep', sg), rid):02d}"
    if k == "table":
        return table_alias(n.get("l") or rid)
    if k == "host":
        return f"Host data {alias_no('host', rid):02d}"
    if k == "job":
        lab = n.get("l") or ""
        if lab in ops.LABELS.values():
            return ops.USER_NAMES.get(lab, lab)
        return ops.USER_JOBS.get(n.get("fn") or "") or f"Job latar {alias_no('job', rid):02d}"
    if k == "view" and not n.get("menu"):
        return _VIEW_USER.get(rid) or f"Komponen tampilan {alias_no('view', rid):02d}"
    return n.get("l")


def _graph_view(d):
    """PETA SISTEM untuk USER: struktur, jumlah, kabel, dan arus tetap utuh; nama sumber/host berita tidak dikirim; jalur endpoint,
    nama modul, host data, tabel, fungsi job, dan tahap yang menyebut teknik internal diganti NAMA SAMARAN; keterangan modul
    (docstring/komentar kode bisa menyebut akun feed / variabel konfigurasi) tidak dikirim; id simpul diganti kode acak."""
    from . import ops
    src = d.get("src")
    if isinstance(src, dict):
        src.pop("name", None)
        src.pop("host", None)
    ids = {}
    for n in d.get("nodes") or []:
        if not isinstance(n, dict):
            continue
        n["l"] = _node_alias(n, ops)
        for x in _NODE_DROP:
            n.pop(x, None)
        rid = str(n.get("id") or "")
        if rid and rid != "user" and not rid.startswith(_KEEP_ID):
            ids[rid] = n["id"] = opaque_id(rid)
    rt = d.get("routes")
    if isinstance(rt, dict):                                 # rute partikel & kunci lencana memakai id samaran yang sama
        d["routes"] = {k: [ids.get(x, x) for x in v] for k, v in rt.items() if isinstance(v, list)}
    al = d.get("alias")
    if isinstance(al, dict):
        d["alias"] = {k: ids.get(v, v) for k, v in al.items()}
    for key, names in (("clusters", _CLUSTER_USER), ("cats", _CAT_USER)):
        for c in d.get(key) or []:
            if isinstance(c, dict) and c.get("id") in names:
                c["label"] = names[c["id"]]
    return d


def _flow_view(d):
    """Arus PETA SISTEM untuk USER: aktivitas tetap terlihat (titik sumber mana yang diperiksa / menerbitkan, arus modul), tetapi
    tanpa status per sumber/host/endpoint: gagal & 429 tampil sebagai pemeriksaan biasa (304), ok/ms tidak dikirim."""
    d.pop("st", None)
    out = []
    for e in d.get("ev") or []:
        if not isinstance(e, list) or not e:
            continue
        e = list(e)
        if e[0] == "p" and len(e) >= 6:
            if e[3] in (4, 5):
                e[3] = 2
            e[5] = 0
        elif e[0] == "h" and len(e) >= 6:
            e[4], e[5] = 1, 0
        elif e[0] == "e" and len(e) >= 5:
            e[3], e[4] = 1, 0
        out.append(e)
    d["ev"] = out
    return d


def _view(path, body):
    try:
        d = json.loads(body)
    except Exception:
        return body
    if isinstance(d, dict) and d.get("error") and isinstance(d["error"], str):
        msg = clean(d["error"], GENERIC)
        if msg == GENERIC:
            return S.encode({"error": GENERIC})
        d["error"] = msg
    if path == "snapshots" and isinstance(d, dict):
        d = _snapshots_view(d)
    elif path == "squawk" and isinstance(d, dict):                 # status feed (akun/channel/sumber) = info admin
        d = {k: v for k, v in d.items() if k not in ("x", "social", "sources")}
    elif path == "signal/detail" and isinstance(d, dict):          # cara kerja strategi = rahasia pemilik
        d = _signal_detail_view(d)
    elif path == "thinking/ops" and isinstance(d, dict):           # operasi terminal: tanpa sumber/host/error/kunci DB
        d = _ops_view(d)
    elif path == "thinking/graph" and isinstance(d, dict):         # peta sistem: tanpa nama sumber/host & keterangan internal
        d = _graph_view(d)
    elif path == "thinking/flow" and isinstance(d, dict):          # arus peta sistem: tanpa status per sumber/host/endpoint
        d = _flow_view(d)
    return S.encode(scrub(d))


def needs(path, body):
    return path in ("snapshots", "squawk", "signal/detail", "thinking/ops", "thinking/graph", "thinking/flow") or any(t in body for t in _TRIGGERS)


async def for_user(path, query, body):
    """Body JSON versi user. Cepat bila tidak ada pola diagnostik; snapshot besar diurai di thread parse."""
    if not needs(path, body):
        return body
    key = (path, query)
    hit = _cache.get(key)
    if hit is not None and hit[0] is body:
        _cache.move_to_end(key)
        return hit[1]
    if len(body) > _BIG:
        from . import cpu
        out = await cpu.parse(_view, path, body)
    else:
        out = _view(path, body)
    _cache[key] = (body, out)
    _cache.move_to_end(key)
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)
    return out
