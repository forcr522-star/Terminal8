"""PETA SISTEM menu THINKING: topologi NYATA terminal yang dibaca dari kode & katalog sumber, bukan gambar tetap.

Simpul dan hubungan diturunkan otomatis setiap kali graf dibangun:
  sumber berita : katalog jaringan berita (providers/newsnet_sources.json) - RSS/Atom, Google/Bing News, Telegram, Bluesky
  host data     : alamat https:// yang ditulis di kode tiap modul + host yang BENAR-BENAR dihubungi (jejak terminal/http.py)
  modul         : semua berkas Python paket terminal (penyedia data, analitik, sinyal, likuiditas, chart, agent, inti)
  endpoint      : registri snapshots.ENDPOINTS (per menu) -> modul yang dipanggil fungsi endpoint (dibaca dari AST)
  menu          : berkas web/*.js -> endpoint yang dipanggil (string path endpoint di kode tampilan) + komponen bersama
  job latar     : tugas yang dijalankan server.py saat start (asyncio.create_task) -> modul yang dijalankan (+ interval)
  tabel         : CREATE TABLE di kode -> modul yang menulis/membaca (SQL & fungsi bantu store di kode modul)
  tahap         : fungsi nyata pipeline newsnet / lapisan http / mesin snapshot (hanya yang ADA di kode yang digambar)
  agent         : 6 agent bus + modul yang dibaca tiap agent (AST agents/run.py) + kabel lama (server -> news -> analis -> febrian)

Arus (flow) = kejadian nyata yang dicatat modul lain: pemeriksaan tiap sumber berita, push Bluesky, permintaan HTTP
(host -> modul peminta), hitung ulang endpoint, penulisan database, dorongan SSE, dan denyut agent. Modul ini hanya MEMBACA
jejak tersebut - tidak mengubah perilaku apa pun.
"""
import ast
import collections
import hashlib
import re
import threading
import time
from pathlib import Path

PKG = Path(__file__).resolve().parent
WEB = PKG / "web"

CATS = [("src", "SUMBER BERITA"), ("host", "HOST DATA"), ("ing", "INGESTI & JARINGAN"), ("job", "JOB LATAR"), ("data", "PENYEDIA DATA"),
        ("ana", "ANALITIK & SINYAL"), ("liq", "LIKUIDITAS & CHART"), ("agent", "AGEN"), ("api", "API & SNAPSHOT"), ("rt", "REALTIME & NOTIFIKASI"),
        ("ui", "MENU & PENGGUNA"), ("store", "PENYIMPANAN"), ("sys", "SISTEM SERVER")]
# (id, judul, kategori, jalur). Jalur = urutan arus kiri -> kanan (lanskap) / atas -> bawah (potret). Disusun supaya kabel terbanyak
# menghubungkan jalur BERTETANGGA (penyeberangan jalur 411 -> 114 kabel): sumber -> ingesti; host data & HTTP (dipakai ingesti DAN
# penyedia data) di antara keduanya; penyedia data + analitik satu jalur (saling impor); endpoint bersama penyimpanan & sistem
# (tujuan tulis/impor mereka); menu & realtime paling akhir. Kabel yang tetap menyeberang dirutekan lewat koridor kosong.
CLUSTERS = [("src:rss", "SUMBER RSS / ATOM", "src", 0), ("src:q", "KUERI GOOGLE & BING NEWS", "src", 0), ("src:tg", "CHANNEL TELEGRAM", "src", 0),
            ("src:bsky", "AKUN BLUESKY · PUSH", "src", 0),
            ("ing", "INGESTI BERITA", "ing", 1), ("job", "JOB LATAR", "job", 1),
            ("host", "HOST DATA EKSTERNAL", "host", 2), ("net", "JARINGAN & CACHE HTTP", "ing", 2),
            ("data", "PENYEDIA DATA", "data", 3), ("ana", "ANALITIK & AI", "ana", 3), ("sig", "MESIN SINYAL", "ana", 3),
            ("liq", "LIKUIDITAS · HEATMAP", "liq", 3), ("chart", "CHART", "liq", 3), ("agent", "AGEN", "agent", 3),
            ("api", "MESIN SNAPSHOT", "api", 4), ("ep", "ENDPOINT API", "api", 4), ("store", "PENYIMPANAN", "store", 4),
            ("sys", "SISTEM SERVER", "sys", 4),
            ("rt", "REALTIME & NOTIFIKASI", "rt", 5), ("ui", "MENU TERMINAL", "ui", 5)]
SRC_CLUSTER = {"rss": "src:rss", "gnews": "src:q", "bing": "src:q", "tg": "src:tg", "bsky": "src:bsky"}

_PKG_CLUSTER = {"providers": "data", "analytics": "ana", "signals": "sig", "heatmap": "liq", "charts": "chart", "agents": "agent"}
_MOD_CLUSTER = {"providers.newsnet": "ing", "providers.bsky_stream": "ing", "providers.news": "ing", "providers.social": "ing",
                "providers.xfeed": "ing", "http": "net", "health": "net", "cpu": "net", "preload": "api", "snapshots": "api", "api": "api",
                "privacy": "api", "store": "store", "stream": "rt", "notify": "rt", "notify_watch": "rt", "llm": "ana"}
UTIL = {"config", "cpu", "threads", "lifecycle", "layout", "panel", "universe"}       # dipakai hampir semua modul: bukan arus data
SINK = {"store", "stream", "notify", "agents.bus", "health", "ops"}                    # penerima: arus pengimpor -> modul ini
NO_HOSTS = {"config", "universe", "auth", "providers.newsnet"}   # tautan tampilan/contoh; sumber newsnet = titik sumber, bukan host
_URL = re.compile(r"https?://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
_LOCAL = re.compile(r"^(?:127\.|0\.0\.0\.0|localhost)|xxxx|example\.")

# Tahap fungsi nyata: (id, klaster, label, modul, atribut yang WAJIB ada di modul itu - bila hilang, tahap tidak digambar)
STAGES = [
    ("nn.run", "ing", "Penjadwal adaptif · jeda host · anggaran RPS", "providers.newsnet", "run"),
    ("nn.job", "ing", "Pekerja paralel (semaphore)", "providers.newsnet", "_job"),
    ("nn.get", "ing", "GET kondisional · ETag / If-Modified-Since", "providers.newsnet", "http_get"),
    ("nn.304", "ing", "304 · tidak berubah", "providers.newsnet", "poll"),
    ("nn.same", "ing", "Hash isi sama · lewati parse", "providers.newsnet", "poll"),
    ("nn.thr", "ing", "Batas 429 · host menunggu", "providers.newsnet", "_Throttle"),
    ("nn.err", "ing", "Gagal · backoff / karantina", "providers.newsnet", "_HttpErr"),
    ("nn.parse", "ing", "Parser RSS/Atom · Bing · Telegram", "providers.newsnet", "_prepare"),
    ("nn.lang", "ing", "Saringan bahasa (en/id/ms)", "providers.newsnet", "lang_ok"),
    ("nn.noise", "ing", "Saringan noise riset pasar", "providers.newsnet", "NOISE"),
    ("nn.gate", "ing", "Gerbang relevansi", "providers.newsnet", "relevant"),
    ("nn.cls", "ing", "Klasifikasi kategori & prioritas", "providers.news", "_enrich_new"),
    ("nn.ingest", "ing", "Dedup & masuk feed", "providers.news", "ingest"),
    ("nn.adapt", "ing", "Interval adaptif (ramai ↑ / sepi ↓)", "providers.newsnet", "_adapt"),
    ("nn.prune", "ing", "Pangkas item > 24 jam", "providers.newsnet", "prune"),
    ("nn.push", "ing", "Jetstream WebSocket (push)", "providers.bsky_stream", "run"),
    ("h.pool", "net", "Pool klien · pulih sendiri", "http", "client"),
    ("h.sem", "net", "Batas koneksi per host", "http", "_sem"),
    ("h.fetch", "net", "fetch · retry & backoff", "http", "fetch"),
    ("h.cool", "net", "Host cooldown (gagal beruntun)", "http", "cooling"),
    ("h.thr", "net", "Penahan 429 bersama", "http", "throttled"),
    ("h.doh", "net", "DNS-over-HTTPS cadangan", "http", "_via_doh"),
    ("h.imp", "net", "Impersonasi browser (TLS)", "http", "_impersonated"),
    ("h.cache", "net", "Cache TTL + disk", "http", "cached"),
    ("h.rev", "net", "Revisi data → browser", "http", "bump"),
    ("sn.plan", "api", "Preload tahap 1 · semua menu", "preload", "phase1"),
    ("sn.deep", "api", "Preload tahap 2 · ekor panjang", "preload", "phase2"),
    ("sn.ref", "api", "Penyegar TTL", "snapshots", "refresher"),
    ("sn.comp", "api", "Hitung endpoint", "snapshots", "_compute"),
    ("sn.valid", "api", "Validasi · data kosong tak menimpa", "snapshots", "_do_refresh"),
    ("sn.persist", "api", "Simpan snapshot", "snapshots", "_persist"),
    ("sn.evict", "api", "Batas snapshot di RAM", "snapshots", "_evict"),
    ("sn.serve", "api", "Sajikan /api · hit / miss", "snapshots", "serve"),
    ("sn.priv", "api", "Saringan peran USER", "privacy", "for_user"),
]
# Alur antar tahap = urutan kendali di kode (newsnet.poll/run, http.fetch, snapshots._do_refresh). d = jeda (tanda // di peta).
PIPE = [("hub:rss", "nn.run"), ("hub:q", "nn.run"), ("hub:tg", "nn.run"), ("hub:bsky", "nn.push"),
        ("nn.run", "nn.job"), ("nn.job", "nn.get"), ("nn.get", "nn.304"), ("nn.get", "nn.same"), ("nn.get", "nn.thr"), ("nn.get", "nn.err"),
        ("nn.get", "nn.parse"), ("nn.parse", "nn.lang"), ("nn.lang", "nn.noise"), ("nn.noise", "nn.gate"), ("nn.gate", "nn.cls"),
        ("nn.cls", "nn.ingest"), ("nn.push", "nn.cls"), ("nn.304", "nn.adapt"), ("nn.same", "nn.adapt"), ("nn.ingest", "nn.adapt"),
        ("nn.adapt", "nn.run", "d"), ("nn.thr", "nn.run", "d"), ("nn.err", "nn.run", "d"), ("nn.ingest", "m:providers.news"),
        ("nn.prune", "m:providers.news", "d"), ("m:providers.newsnet", "nn.run"),
        ("h.pool", "h.sem"), ("h.sem", "h.fetch"), ("h.fetch", "h.cool"), ("h.fetch", "h.thr"), ("h.fetch", "h.doh"), ("h.fetch", "h.imp"),
        ("h.cool", "h.fetch", "d"), ("h.thr", "h.fetch", "d"), ("h.fetch", "h.cache"), ("h.cache", "m:http"), ("h.cache", "h.rev"),
        ("sn.plan", "sn.comp"), ("sn.deep", "sn.comp"), ("sn.ref", "sn.comp", "d"), ("sn.comp", "sn.valid"), ("sn.valid", "sn.persist"),
        ("sn.persist", "t:snapshots"), ("sn.persist", "sn.evict"), ("t:snapshots", "sn.serve"), ("sn.valid", "sn.serve"),
        ("sn.serve", "sn.priv"), ("sn.priv", "m:server"), ("m:server", "v:core"), ("m:stream", "v:core"), ("v:core", "user"),
        ("m:notify", "v:sw"), ("v:sw", "user"), ("h.rev", "v:core")]
# Kabel lama peta agent (dipertahankan apa adanya).
AGENT_CABLES = [("server", "news"), ("news", "technical"), ("news", "fundamental"), ("news", "volume"), ("news", "quant"), ("news", "febrian"),
                ("server", "technical"), ("technical", "fundamental"), ("fundamental", "volume"), ("volume", "quant"), ("quant", "febrian")]
# Rute partikel per hasil pemeriksaan sumber (kode newsnet.FLOW): 0 berita baru, 1 diparse tanpa baru, 2 = 304, 3 = isi sama, 4 gagal, 5 = 429
ROUTES = {"p0": ["nn.run", "nn.job", "nn.get", "nn.parse", "nn.lang", "nn.noise", "nn.gate", "nn.cls", "nn.ingest", "m:providers.news",
                 "m:stream", "v:core", "user"],
          "p1": ["nn.run", "nn.job", "nn.get", "nn.parse", "nn.lang", "nn.noise", "nn.gate"],
          "p2": ["nn.run", "nn.job", "nn.get", "nn.304", "nn.adapt"],
          "p3": ["nn.run", "nn.job", "nn.get", "nn.same", "nn.adapt"],
          "p4": ["nn.run", "nn.job", "nn.get", "nn.err"],
          "p5": ["nn.run", "nn.thr"],
          "b": ["nn.push", "nn.cls", "nn.ingest", "m:providers.news", "m:stream", "v:core", "user"],
          "news_agent": ["m:providers.news", "ag:news"],
          "s": ["m:stream", "v:core", "user"]}                       # dorongan SSE (berita / notifikasi) ke browser
# Kunci lencana angka langsung di peta -> id simpul. Browser memakai kunci ini (bukan id), sehingga id boleh disamarkan (privacy.py).
ALIAS = {"run": "nn.run", "job": "nn.job", "ingest": "nn.ingest", "push": "nn.push", "fetch": "h.fetch", "cache": "h.cache",
         "stream": "m:stream", "serve": "sn.serve", "store": "m:store", "core": "v:core", "user": "user"}
SRC_KINDS = ["rss", "gnews", "bing", "tg", "bsky"]


# ------------------------------------------------------------------------------------------------ analisis kode (statis, sekali)
def _modules():
    out = {}
    for p in sorted(PKG.rglob("*.py")):
        rel = p.relative_to(PKG)
        if "__pycache__" in rel.parts or rel.name == "__init__.py" or rel.parts[0] == "web":
            continue
        out[".".join(rel.with_suffix("").parts)] = p
    return out


def _resolve(mod, node, mods):
    """ImportFrom -> {alias: modul terminal}. Nama yang bukan modul dipetakan ke modul asalnya."""
    if node.level:
        base = mod.split(".")[:-1]
        if node.level > 1:
            base = base[:len(base) - (node.level - 1)]
    elif (node.module or "").split(".")[0] == "terminal":
        base = []
    else:
        return {}
    tail = [x for x in (node.module or "").split(".") if x]
    if not node.level:
        tail = tail[1:]
    target = ".".join(base + tail)
    out = {}
    for a in node.names:
        sub = ".".join(x for x in (target, a.name) if x)
        if sub in mods:
            out[a.asname or a.name] = sub
        elif target in mods:
            out[a.asname or a.name] = target
    return out


class _Code:
    """Hasil baca seluruh kode paket (sekali per proses; kode tidak berubah saat berjalan)."""

    def __init__(self):
        self.mods = _modules()
        self.src, self.tree, self.alias, self.funcs, self.doc, self.cache = {}, {}, {}, {}, {}, {}
        for m, p in self.mods.items():
            try:
                s = p.read_text("utf-8", "replace")
                t = ast.parse(s)
            except Exception:
                continue
            self.src[m], self.tree[m] = s, t
            al = {}
            for n in ast.walk(t):
                if isinstance(n, ast.ImportFrom):
                    al.update(_resolve(m, n, self.mods))
            self.alias[m] = al
            self.funcs[m] = {n.name: n for n in t.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            d = ast.get_docstring(t) or ""
            self.doc[m] = d.strip().split("\n")[0][:160]

    def memo(self, key, fn):
        """Hasil analisis statis disimpan (kode tidak berubah selama proses berjalan)."""
        if key not in self.cache:
            self.cache[key] = fn()
        return self.cache[key]

    def imports(self, m):
        return set(self.alias.get(m, {}).values()) - {m}

    def refs(self, m, fn_node, depth=3, seen=None):
        """Modul terminal yang dipakai satu fungsi (ikut fungsi bantu di modul yang sama, maks. `depth` tingkat)."""
        al, fs = self.alias.get(m, {}), self.funcs.get(m, {})
        seen = seen if seen is not None else set()
        out = set()
        local = {}
        for n in ast.walk(fn_node):
            if isinstance(n, ast.ImportFrom):
                local.update(_resolve(m, n, self.mods))
        for n in ast.walk(fn_node):
            if isinstance(n, ast.Name):
                tgt = local.get(n.id) or al.get(n.id)
                if tgt and tgt != m:
                    out.add(tgt)
                elif depth > 0 and n.id in fs and n.id not in seen and fs[n.id] is not fn_node:
                    seen.add(n.id)
                    out |= self.refs(m, fs[n.id], depth - 1, seen)
        return out

    def hosts(self, m):
        if m in NO_HOSTS:
            return set()
        return {h.lower() for h in _URL.findall(self.src.get(m, "")) if not _LOCAL.search(h.lower())}


_CODE = None
_CODE_LOCK = threading.Lock()


def code():
    global _CODE
    with _CODE_LOCK:
        if _CODE is None:
            _CODE = _Code()
        return _CODE


# ------------------------------------------------------------------------------------------------ bagian graf
def _mcluster(m):
    return _MOD_CLUSTER.get(m) or _PKG_CLUSTER.get(m.split(".")[0]) or "sys"


def _mlabel(m):
    return m.split(".")[-1] if m.count(".") <= 1 or not m.startswith("signals.one") else "one." + m.split(".")[-1]


_SQL_W = re.compile(r"(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM)\s+(\w+)", re.I)
_SQL_R = re.compile(r"(?<!DELETE )(?:FROM|JOIN)\s+(\w+)", re.I)
_TABLE = re.compile(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)", re.I)
_STORE_W = {"kv_set": "kv", "cache_set": "cache", "snap_put": "snapshots", "snap_touch": "snapshots", "snap_delete": "snapshots"}
_STORE_R = {"kv_get": "kv", "cache_get": "cache", "snap_all": "snapshots", "snap_get": "snapshots"}


def _tables(c):
    owner = {}
    for m, s in c.src.items():
        for t in _TABLE.findall(s):
            owner.setdefault(t, m)
    rw = collections.defaultdict(lambda: [set(), set()])        # modul -> [tulis, baca]
    for m, s in c.src.items():
        for t in _SQL_W.findall(s):
            if t in owner:
                rw[m][0].add(t)
        for t in _SQL_R.findall(s):
            if t in owner and t not in rw[m][0]:
                rw[m][1].add(t)
        if m != "store":
            for fn, t in _STORE_W.items():
                if re.search(r"\bstore\." + fn + r"\(", s) and t in owner:
                    rw[m][0].add(t)
            for fn, t in _STORE_R.items():
                if re.search(r"\bstore\." + fn + r"\(", s) and t in owner:
                    rw[m][1].add(t)
    return owner, rw


def _jobs(c):
    """server.py: asyncio.create_task(...) saat start -> [(nama, interval|None, modul[], komentar)]."""
    m = "server"
    t, s = c.tree.get(m), c.src.get(m, "")
    if t is None:
        return []
    lines = s.splitlines()
    fs, al = c.funcs.get(m, {}), c.alias.get(m, {})
    out = []

    def num(n):
        try:
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
                return float(n.value)
            if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Mult, ast.Add)):
                a, b = num(n.left), num(n.right)
                return a * b if isinstance(n.op, ast.Mult) else a + b
        except Exception:
            return None
        return None

    for n in ast.walk(t):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "create_task" and n.args):
            continue
        call = n.args[0]
        if not isinstance(call, ast.Call):
            continue
        note = lines[n.lineno - 1].split("#", 1)[1].strip() if "#" in lines[n.lineno - 1] else ""
        f = call.func
        if isinstance(f, ast.Name) and f.id == "_loop" and call.args and isinstance(call.args[0], ast.Name):
            name = call.args[0].id
            every = num(call.args[1]) if len(call.args) > 1 else None
            mods = c.refs(m, fs[name]) if name in fs else set()
            out.append((name.strip("_"), every, sorted(mods), note))
        elif isinstance(f, ast.Name) and f.id in fs:
            out.append((f.id.strip("_"), None, sorted(c.refs(m, fs[f.id])), note))
        elif isinstance(f, ast.Attribute):
            root = f
            parts = []
            while isinstance(root, ast.Attribute):
                parts.insert(0, root.attr)
                root = root.value
            if isinstance(root, ast.Name):
                tgt = al.get(root.id)
                if tgt:
                    out.append((_mlabel(tgt) + "." + ".".join(parts), None, [tgt], note))
                elif root.id == "asyncio" and parts == ["to_thread"]:
                    continue
    return out


def _views(c, eps):
    """web/*.js -> (simpul tampilan, endpoint yang dipanggil, komponen yang dipakai)."""
    out = {}
    if not WEB.is_dir():
        return out
    labels = {}
    core = WEB / "core.js"
    if core.is_file():
        for vid, lab in re.findall(r"\['(\w+)','[^']*','([^']+)'\]", core.read_text("utf-8", "replace")):
            labels[vid] = lab
    files = {}
    for p in sorted(WEB.glob("*.js")):
        if p.name == "sw.js":
            files["sw"] = [p]
        else:
            files[p.stem] = [p]
    for d in ("chart", "godeye"):
        if (WEB / d).is_dir():
            files[d + "/"] = sorted((WEB / d).glob("*.js"))
    # endpoint dipanggil: T.api('x'...) / '/api/x' (semua path), atau literal ber-'/' yang sama dengan path endpoint (tabel lapisan,
    # mis. {ep:'geo/risk'}). Literal tanpa '/' seperti 'dashboard' juga nama menu -> hanya dihitung lewat T.api / /api/.
    call = re.compile(r"""T\.api\(\s*['"`]([a-z][a-z0-9_/-]{1,60})['"`]|/api/([a-z][a-z0-9_/-]{1,60})""")
    lit = re.compile(r"""['"`]([a-z][a-z0-9_-]*/[a-z0-9_/-]{1,60})['"`]""")
    exports = {}
    texts = {}
    for k, ps in files.items():
        s = "\n".join(p.read_text("utf-8", "replace") for p in ps)
        texts[k] = s
        for name in re.findall(r"^\s*T\.([A-Za-z_]\w*)\s*=", s, re.M):
            exports.setdefault(name, k)
        vid = re.search(r"T\.Views\.(\w+)\s*=", s)
        if k == "sw":
            lab = "Service worker notifikasi"
        elif k == "core":
            lab = "Inti terminal (stream, API, navigasi)"
        elif k == "boot":
            lab = "Boot · ticker & prefetch"
        elif k.endswith("/"):
            lab = {"chart/": "Mesin chart (alat gambar)", "godeye/": "GOD EYES (Cesium)"}.get(k, k)
        elif vid:
            lab = labels.get(vid.group(1), vid.group(1).upper())
        else:
            lab = k[2:].upper() + " · komponen" if k.startswith("v_") else k
        found = {a or b for a, b in call.findall(s)} | set(lit.findall(s))
        ep = sorted({x.strip("/") for x in found if x.strip("/") in eps})
        out[k] = dict(label=lab, eps=ep, menu=bool(vid), uses=set(), stream="/api/stream" in s)
    used = {k: set(re.findall(r"\bT\.([A-Za-z_]\w*)", s)) for k, s in texts.items()}
    for name, k in exports.items():
        if k in ("core", "boot"):
            continue
        for other in texts:
            if other != k and other not in ("core", "boot") and name in used[other]:
                out[other]["uses"].add(k)
    for d in ("chart/", "godeye/"):
        if d in out:
            for other, s in texts.items():
                if other != d and not other.endswith("/") and re.search(r"['\"`]" + d[:-1] + r"/", s):
                    out[other]["uses"].add(d)
    return out


def _agent_reads(c):
    """agents/run.py: fungsi _<id agent> -> modul yang dibaca agent itu (AST)."""
    m = "agents.run"
    fs = c.funcs.get(m, {})
    out = {}
    for aid in ("news", "technical", "fundamental", "volume", "quant", "febrian"):
        fn = fs.get("_" + aid)
        if fn is not None:
            out[aid] = sorted(x for x in c.refs(m, fn, depth=2) if x not in UTIL and x != "agents.bus")
    return out


# ------------------------------------------------------------------------------------------------ graf lengkap
_G = {"v": None, "at": 0.0, "key": None, "sid": {}, "host": {}, "mod": {}, "ep": {}, "table": {}, "agent": {}}
_G_LOCK = threading.Lock()
MIN_AGE = 60           # detik: host yang baru teramati (jejak http) / katalog baru masuk graf paling cepat tiap MIN_AGE


def _sources():
    from .providers import newsnet
    if not newsnet._SRC and not newsnet._BSKY:
        try:
            newsnet.load()
        except Exception:
            pass
    rows = [(s.id, s.kind, s.group, s.tier, s.name, s.host, s.region) for s in newsnet._SRC.values()]
    rows += [("bsky:" + b["d"], "bsky", b.get("g", "SOC"), b.get("t", 3), b.get("n") or b["h"], "bsky.app", b.get("r", "GL"))
             for b in newsnet._BSKY]
    return rows, dict(newsnet.GROUP_LABEL), dict(newsnet.KIND_LABEL)


def _observed():
    """(host, modul) yang benar-benar terjadi di jejak http (terminal/http.py RECENT + akumulasi)."""
    from . import http as H
    return set(getattr(H, "SEEN_PAIRS", set()))


def build(now=None):
    """Bangun graf lengkap (dipanggil di thread: membaca ±150 berkas sekali, selanjutnya hanya bagian dinamis)."""
    from . import snapshots as S
    c = code()
    now = now or time.time()
    nodes, index, edges, eset = [], {}, [], set()

    def node(nid, label, cl, kind, **kw):
        if nid in index:
            return index[nid]
        index[nid] = len(nodes)
        nodes.append(dict(id=nid, l=label, c=cl, k=kind, **kw))
        return index[nid]

    def edge(a, b, typ, d=None):
        if a not in index or b not in index or a == b:
            return
        key = (index[a], index[b])
        if key in eset:
            return
        eset.add(key)
        edges.append([index[a], index[b], typ] + ([d] if d else []))

    # --- sumber berita (titik): hub per klaster sumber
    rows, glabel, klabel = _sources()
    for k, cl in (("rss", "src:rss"), ("q", "src:q"), ("tg", "src:tg"), ("bsky", "src:bsky")):
        node("hub:" + k, {"rss": "RSS/Atom", "q": "Google & Bing", "tg": "Telegram", "bsky": "Bluesky"}[k], cl, "hub")
    # --- modul (semua berkas kode)
    mods = sorted(c.src)
    for m in mods:
        if m in UTIL:
            continue
        node("m:" + m, _mlabel(m), _mcluster(m), "mod", d=c.doc.get(m) or None, path=m)
    # --- tahap fungsi nyata
    import importlib
    for sid, cl, label, mod, attr in STAGES:
        try:
            mo = importlib.import_module("terminal." + mod)
            if hasattr(mo, attr):
                node(sid, label, cl, "stage", m="m:" + mod)
        except Exception:
            continue
    # --- endpoint API (per menu)
    eps = dict(S.ENDPOINTS)
    for path in sorted(eps, key=lambda p: (eps[p].group or "", p)):
        node("ep:" + path, path, "ep", "ep", sg=(eps[path].group or path.split("/")[0]).upper(), ttl=eps[path].ttl)
    # --- tabel database
    owner, rw = c.memo("tables", lambda: _tables(c))
    for t in sorted(owner):
        node("t:" + t, t, "store", "table", m="m:" + owner[t])
    # --- tampilan web
    views = c.memo(("views", tuple(sorted(eps))), lambda: _views(c, eps))
    for k, v in views.items():
        node("v:" + k.rstrip("/"), v["label"], "ui", "view", menu=v["menu"])
    node("user", "BROWSER PENGGUNA", "ui", "user")
    # --- job latar
    jobs = c.memo("jobs", lambda: _jobs(c))
    from . import ops
    jobs = [j for j in jobs if any(m not in UTIL for m in j[2])]       # tugas tanpa modul terminal (mis. gc) bukan arus data
    for name, every, jm, note in jobs:
        label = ops.LABELS.get(name + "_job" if not name.endswith("job") else name) or name
        node("job:" + name, label, "job", "job", every=every, note=note or None, fn=name)
    # --- agent
    from .agents import bus
    for a in bus.AGENTS:
        node("ag:" + a["id"], a["name"], "agent", "agent")
    # --- host data (statis dari kode + teramati saat berjalan)
    host_mods = collections.defaultdict(set)
    for m in mods:
        for h in c.hosts(m):
            host_mods[h].add(m)
    for h, m in _observed():
        if m in c.src and m not in NO_HOSTS:
            host_mods[h].add(m)
    news_hosts = {r[5] for r in rows}
    for h in sorted(host_mods):
        if h in news_hosts and host_mods[h] <= {"providers.newsnet"}:
            continue
        node("h:" + h, h, "host", "host")

    # === hubungan
    for e in PIPE:
        edge(e[0], e[1], "pipe", e[2] if len(e) > 2 else None)
    for a, b in AGENT_CABLES:
        edge("m:server" if a == "server" else "ag:" + a, "ag:" + b, "cable")
    for h, ms in host_mods.items():
        for m in ms:
            if m == "http":
                edge("h:" + h, "h.doh", "net")              # DNS-over-HTTPS cadangan milik lapisan http sendiri
            else:
                edge("h:" + h, "m:" + m, "net")
    for m in mods:
        for tgt in c.imports(m):
            if tgt in UTIL or m in UTIL or m in ("api", "server") or tgt == "api":
                continue
            if tgt in SINK:
                edge("m:" + m, "m:" + tgt, "sink")
            elif tgt == "http":
                edge("h.cache", "m:" + m, "imp")
            elif tgt == "snapshots":
                continue
            else:
                edge("m:" + tgt, "m:" + m, "imp")
    for path, ep in eps.items():
        fn = ep.fn
        mod = (fn.__module__ or "").replace("terminal.", "", 1)
        fnode = c.funcs.get(mod, {}).get(fn.__name__)
        refs = c.memo(("ep", path), lambda: c.refs(mod, fnode) if fnode is not None else set())
        for tgt in sorted(refs):
            if tgt in UTIL or tgt in ("http", "config"):
                continue
            edge("m:" + tgt, "ep:" + path, "call")
    for m, (w, r) in rw.items():
        for t in w:
            edge("m:" + m, "t:" + t, "rw")
        for t in r:
            edge("t:" + t, "m:" + m, "rd")
    for k, v in views.items():
        vid = "v:" + k.rstrip("/")
        for p in v["eps"]:
            edge("ep:" + p, vid, "use")
        for u in v["uses"]:
            edge("v:" + u.rstrip("/"), vid, "comp")
        if v["menu"]:
            edge(vid, "user", "ui")
        if v["stream"] and k != "core":
            edge("m:stream", vid, "rt")
    for name, every, jm, note in jobs:
        for m in jm:
            if m in UTIL:
                continue
            edge("job:" + name, "m:" + m, "job", every)
            if m == "snapshots":
                edge("job:" + name, "sn.ref", "job", every)
            if m == "providers.newsnet":
                edge("job:" + name, "nn.run", "job", every)
    for aid, ms in c.memo("agents", lambda: _agent_reads(c)).items():
        for m in ms:
            edge("m:" + m, "ag:" + aid, "read")
        edge("ag:" + aid, "m:agents.bus", "sink")
    edge("sn.comp", "m:api", "eng")
    edge("m:api", "sn.valid", "eng")
    deg = collections.Counter()
    for a, b, *_ in edges:
        deg[a] += 1
        deg[b] += 1
    for i, n in enumerate(list(nodes)):
        if deg[i]:
            continue
        if n["k"] == "ep":                                   # endpoint tanpa modul lain: dihitung oleh modul api sendiri
            edge("m:api", n["id"], "call")
        elif n["k"] == "mod":                                # modul yang diwakili tahapnya (mis. privacy -> saringan USER)
            st = next((x["id"] for x in nodes if x["k"] == "stage" and x.get("m") == n["id"]), None)
            if st:
                edge(n["id"], st, "own")

    # --- titik sumber (larik ringkas)
    kinds = [k for k in SRC_KINDS if any(r[1] == k for r in rows)] + sorted({r[1] for r in rows} - set(SRC_KINDS))
    groups = sorted({r[2] for r in rows}, key=lambda g: (list(glabel).index(g) if g in glabel else 99, g))
    kpos, gpos = {k: i for i, k in enumerate(kinds)}, {g: i for i, g in enumerate(groups)}
    src = dict(n=len(rows), kinds=[dict(k=k, label=klabel.get(k, k), n=sum(1 for r in rows if r[1] == k), cl=SRC_CLUSTER.get(k, "src:rss"))
                                   for k in kinds],
               groups=[dict(g=g, label=glabel.get(g, g)) for g in groups],
               k=[kpos[r[1]] for r in rows], g=[gpos[r[2]] for r in rows], t=[int(r[3] or 3) for r in rows],
               name=[r[4] for r in rows], host=[r[5] for r in rows])

    stats = collections.Counter(n["k"] for n in nodes)
    g = dict(built=round(now, 3), cats=[dict(id=i, label=l) for i, l in CATS],
             clusters=[dict(id=i, label=l, cat=k, lane=ln) for i, l, k, ln in CLUSTERS],
             nodes=nodes, edges=edges, src=src, routes={k: [x for x in v if x in index] for k, v in ROUTES.items()},
             alias={k: v for k, v in ALIAS.items() if v in index},
             stats=dict(nodes=len(nodes), edges=len(edges), sources=len(rows), hosts=stats.get("host", 0), modules=stats.get("mod", 0),
                        endpoints=stats.get("ep", 0), views=stats.get("view", 0), tables=stats.get("table", 0), jobs=stats.get("job", 0),
                        stages=stats.get("stage", 0), agents=stats.get("agent", 0)))
    sig = hashlib.sha1(repr(([n["id"] for n in nodes], edges, len(rows))).encode()).hexdigest()[:12]
    g["v"] = sig
    maps = dict(sid={r[0]: i for i, r in enumerate(rows)}, host={n["id"][2:]: i for i, n in enumerate(nodes) if n["k"] == "host"},
                mod={n["id"][2:]: i for i, n in enumerate(nodes) if n["k"] == "mod"},
                ep={n["id"][3:]: i for i, n in enumerate(nodes) if n["k"] == "ep"},
                table={n["id"][2:]: i for i, n in enumerate(nodes) if n["k"] == "table"},
                agent={n["id"][3:]: i for i, n in enumerate(nodes) if n["k"] == "agent"},
                index=index, host_mods={h: sorted(ms) for h, ms in host_mods.items()})
    return g, maps


def _catalog_key():
    try:
        from .providers import newsnet
        return (len(newsnet._SRC), len(newsnet._BSKY), newsnet.STATE.get("built"), len(_observed()))
    except Exception:
        return None


def stale(now=None):
    """Perlu dibangun ulang? Belum ada graf, atau katalog sumber / host teramati berubah (paling cepat tiap MIN_AGE dtk)."""
    now = now or time.time()
    return _G["v"] is None or (_catalog_key() != _G["key"] and now - _G["at"] >= MIN_AGE)


def graph(force=False):
    """Graf ter-cache. Pembangunan membaca kode sekali per proses; berikutnya hanya bagian dinamis (sumber & host teramati)."""
    with _G_LOCK:
        now = time.time()
        if not force and not stale(now):
            return _G["v"]
        key = _catalog_key()
        g, mp = build(now)
        _G.update(v=g, at=now, key=key, maps=mp)
        return g


def maps():
    """Peta id -> indeks graf yang SEDANG berlaku (tanpa membangun ulang di event loop, kecuali belum pernah dibangun)."""
    if _G["v"] is None:
        graph()
    return _G.get("maps") or {}


# ------------------------------------------------------------------------------------------------ arus (kejadian nyata)
FLOW_MAX = 900


def flow(since=0.0, now=None, admin=True):
    """Kejadian sejak `since` (detik epoch): [jenis, t, ...] terurut waktu. Jenis:
      p  pemeriksaan sumber berita   [p, t, idx sumber, kode, baru, ms]   kode 0 baru,1 diparse,2 = 304,3 isi sama,4 gagal,5 = 429
      b  push Bluesky                [b, t, idx sumber]
      h  permintaan HTTP             [h, t, simpul host, simpul modul, ok, ms]
      e  hitung ulang endpoint       [e, t, simpul endpoint, ok, ms]
      w  tulis database              [w, t, simpul tabel, simpul modul, baris]
      s  dorongan SSE ke browser     [s, t, 0 berita | 1 notifikasi]
      g  denyut agent                [g, t, simpul agent asal, simpul agent tujuan]"""
    from . import http as H, store, stream, snapshots as S
    from .providers import newsnet
    now = now or time.time()
    if not since or since < now - 30:
        since = now - 4.0
    mp = maps()
    sid, hidx, midx, eidx, tidx, aidx = (mp.get(k) or {} for k in ("sid", "host", "mod", "ep", "table", "agent"))
    hmods = mp.get("host_mods") or {}
    ev = []
    for t, s_id, code_, n, ms in list(getattr(newsnet, "FLOW", ())):
        if t > since and s_id in sid:
            ev.append(["p" if not s_id.startswith("bsky:") else "b", t, sid[s_id]] + ([code_, n, ms] if not s_id.startswith("bsky:") else []))
    for r in list(H.RECENT):
        t = r.get("t") or 0
        if t <= since:
            continue
        host = r.get("host") or ""
        h = hidx.get(host)
        if h is None:
            continue
        m = r.get("mod")
        if m not in midx:
            # peminta tak terlihat (permintaan di task terpisah): modul yang menulis host ini di kodenya, penyedia data didahulukan
            cand = sorted((x for x in hmods.get(host, []) if x in midx), key=lambda x: (not x.startswith("providers."), x))
            m = cand[0] if cand else "http"
        ok = isinstance(r.get("st"), int) and r["st"] < 400
        ev.append(["h", t, h, midx.get(m, midx.get("http", -1)), 1 if ok else 0, r.get("ms") or 0])
    for t, path, ok, ms in list(getattr(S, "COMPUTED", ())):
        if t > since and path in eidx and not path.startswith(("thinking/", "agent/")):
            ev.append(["e", t, eidx[path], 1 if ok else 0, ms])
    for w in list(store.WRITES):
        t = w.get("t") or 0
        if t > since and w.get("table") in tidx:
            ev.append(["w", t, tidx[w["table"]], midx.get(w.get("mod") or "", midx.get("store", -1)), w.get("rows") or 1])
    for _seq, kind, _data, ts in list(getattr(stream, "_recent", ())):
        if ts > since and kind in ("news", "notify"):
            ev.append(["s", round(ts, 3), 0 if kind == "news" else 1])
    try:
        from .agents import bus
        for p in bus.state().get("pulses") or []:
            at = p.get("at") or 0
            if at > since and p.get("src") in aidx and p.get("dst") in aidx:
                ev.append(["g", round(at, 3), aidx[p["src"]], aidx[p["dst"]]])
    except Exception:
        pass
    ev.sort(key=lambda x: x[1])
    more = len(ev) > FLOW_MAX
    ev = ev[-FLOW_MAX:]
    out = dict(now=round(now, 3), v=(_G.get("v") or {}).get("v"), ev=ev, more=more)
    if admin:
        out["st"] = source_status(now)
    return out


def source_status(now=None):
    """Status per sumber & host (ADMIN): indeks sumber mati/gagal + host bermasalah. Dibuang untuk USER (privacy)."""
    from .providers import newsnet
    now = now or time.time()
    mp = maps()
    sid, hidx = mp.get("sid") or {}, mp.get("host") or {}
    dead, err = [], []
    for s in list(newsnet._SRC.values()):
        i = sid.get(s.id)
        if i is None:
            continue
        if s.dead_until and s.dead_until > now:
            dead.append(i)
        elif s.fail:
            err.append(i)
    bad = []
    try:
        from . import health
        for x in (health.snapshot() or {}).get("hosts") or []:
            if x.get("level") in ("bad", "retry") and x.get("host") in hidx:
                bad.append(hidx[x["host"]])
    except Exception:
        pass
    return dict(dead=dead, fail=err, hosts=bad)
