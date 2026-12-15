"""Pemantau sumber daya PC & proses server (RAM, CPU, handle, thread) - tanpa paket tambahan (ctypes / /proc).

Kenapa: terminal pernah berhenti MENDADAK setelah beberapa jam, didahului "server tertahan" 12-38 dtk. Itu khas PC/VPS
yang kehabisan RAM (Windows menukar memori ke disk sehingga semua program melambat, lalu proses yang meminta memori
gagal/crash) atau CPU yang penuh terus. Modul ini:
  * menampilkan baris SISTEM di panel server (RAM server, RAM PC bebas, CPU PC) - kondisi PC terlihat langsung;
  * mencatat ringkasan ke data/server.log setiap SYSMON_LOG_MIN menit dan menyimpan kondisi terakhir di data/run.json
    (jejak bila server mati lagi);
  * memberi PERINGATAN bila RAM PC hampir habis, lalu membersihkan cache server;
  * PENJAGA RAM: bila RAM server melewati batas (MEM_LIMIT_MB, bawaan 60% RAM PC) atau memori virtual PC hampir penuh
    akibat server, server dinyalakan ulang secara TERENCANA (hanya bila dijalankan lewat penjaga main.py) sebelum
    Windows mematikannya paksa. Link Cloudflare tetap sama (cloudflared diambil alih).
"""
import asyncio
import collections
import gc
import os
import sys
import threading
import time

from . import procs

MB = 1024 * 1024
LOG_EVERY = max(1.0, float(os.getenv("SYSMON_LOG_MIN", "10") or 10)) * 60      # dtk antar catatan di server.log
SAMPLE_EVERY = 5.0                                                             # dtk antar pengukuran (panel)
MEM_LIMIT_MB = float(os.getenv("MEM_LIMIT_MB", "0") or 0)                      # 0 = otomatis (60% RAM PC, min. 1500 MB)
MEM_GUARD = os.getenv("MEM_GUARD", "1").strip() != "0"
LOW_AVAIL_PCT = 10.0             # RAM PC bebas < 10% -> peringatan + bersihkan cache
COMMIT_CRIT_PCT = 95.0           # memori virtual (RAM+pagefile) terpakai >= 95% -> kritis
MIN_UPTIME_RESTART = 20 * 60     # restart terencana paling cepat 20 mnt setelah start
RESTART_COOLDOWN = 2 * 3600      # paling banyak satu restart terencana per 2 jam

_state = dict(last=None, line=None, warned=0.0, cleaned=0.0, over=0, restart_ts=0.0)


# ----------------------------------------------------------------------------------------------- pengukuran
if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class _PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                    ("PrivateUsage", ctypes.c_size_t)]

    class _MSX(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.GetCurrentProcess.restype = wintypes.HANDLE
    _k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
    _k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    _k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MSX)]
    _k32.GlobalMemoryStatusEx.restype = wintypes.BOOL
    _k32.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _k32.GetProcessHandleCount.restype = wintypes.BOOL
    _k32.GetSystemTimes.argtypes = [ctypes.POINTER(ctypes.c_ulonglong)] * 3
    _k32.GetSystemTimes.restype = wintypes.BOOL

    def _proc():
        out = {}
        pmc = _PMC()
        pmc.cb = ctypes.sizeof(_PMC)
        h = _k32.GetCurrentProcess()
        if _k32.K32GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            out.update(proc_mb=pmc.WorkingSetSize / MB, peak_mb=pmc.PeakWorkingSetSize / MB, private_mb=pmc.PrivateUsage / MB)
        n = wintypes.DWORD()
        if _k32.GetProcessHandleCount(h, ctypes.byref(n)):
            out["handles"] = int(n.value)
        return out

    def _system():
        m = _MSX()
        m.dwLength = ctypes.sizeof(_MSX)
        if not _k32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return {}
        commit_total, commit_free = m.ullTotalPageFile, m.ullAvailPageFile
        return dict(total_mb=m.ullTotalPhys / MB, avail_mb=m.ullAvailPhys / MB, load_pct=float(m.dwMemoryLoad),
                    commit_limit_mb=commit_total / MB,
                    commit_pct=(100.0 * (commit_total - commit_free) / commit_total) if commit_total else None)

    def _cpu_times():
        idle, kern, user = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if not _k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
            return None
        total = kern.value + user.value           # waktu kernel sudah termasuk idle
        return total - idle.value, total, None    # (sibuk, total, steal) - Windows tidak melaporkan steal

    _CPU_UNIT = 1e-7                              # FILETIME: 100 ns

    def _faults():
        pmc = _PMC()
        pmc.cb = ctypes.sizeof(_PMC)
        if _k32.K32GetProcessMemoryInfo(_k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return int(pmc.PageFaultCount)
        return None
else:
    def _read(path):
        try:
            with open(path, encoding="ascii", errors="ignore") as f:
                return f.read()
        except OSError:
            return ""

    def _kv(text):
        out = {}
        for line in text.splitlines():
            k, _, v = line.partition(":")
            parts = v.split()
            if parts and parts[0].isdigit():
                out[k.strip()] = int(parts[0])
        return out

    def _proc():
        st = _kv(_read("/proc/self/status"))
        out = {}
        if "VmRSS" in st:
            out.update(proc_mb=st["VmRSS"] / 1024, peak_mb=st.get("VmHWM", st["VmRSS"]) / 1024,
                       private_mb=(st.get("RssAnon", st["VmRSS"])) / 1024)
        else:
            try:
                import resource
                r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                out.update(peak_mb=r / (MB if sys.platform == "darwin" else 1024))
            except Exception:
                pass
        try:
            out["handles"] = len(os.listdir("/proc/self/fd"))
        except OSError:
            pass
        return out

    def _system():
        mi = _kv(_read("/proc/meminfo"))
        if "MemTotal" not in mi:
            return {}
        total, avail = mi["MemTotal"] / 1024, mi.get("MemAvailable", mi.get("MemFree", 0)) / 1024
        out = dict(total_mb=total, avail_mb=avail, load_pct=100.0 * (1 - avail / total) if total else None)
        if mi.get("CommitLimit"):
            out.update(commit_limit_mb=mi["CommitLimit"] / 1024, commit_pct=100.0 * mi.get("Committed_AS", 0) / mi["CommitLimit"])
        return out

    def _cpu_times():
        line = _read("/proc/stat").split("\n", 1)[0].split()
        if not line or line[0] != "cpu":
            return None
        vals = [int(x) for x in line[1:9]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        return total - idle, total, (vals[7] if len(vals) > 7 else None)   # (sibuk, total, steal = waktu diambil host VM)

    try:
        _CPU_UNIT = 1.0 / os.sysconf("SC_CLK_TCK")
    except (ValueError, OSError, AttributeError):
        _CPU_UNIT = 0.01

    def _faults():
        raw = _read("/proc/self/stat")
        try:
            f = raw[raw.rindex(")") + 2:].split()
            return int(f[7]) + int(f[9])            # minflt + majflt
        except (ValueError, IndexError):
            return None


_cpu_prev = dict(sys=None, proc=None, wall=None)


def _cpu():
    """(CPU PC %, CPU server % dari total semua core) sejak pemanggilan sebelumnya."""
    out = {}
    try:
        t = _cpu_times()
    except Exception:
        t = None
    if t and _cpu_prev["sys"]:
        busy, total = t[0] - _cpu_prev["sys"][0], t[1] - _cpu_prev["sys"][1]
        if total > 0:
            out["cpu_sys"] = max(0.0, min(100.0, 100.0 * busy / total))
    _cpu_prev["sys"] = t
    now, pt = time.monotonic(), time.process_time()
    if _cpu_prev["wall"] is not None and now > _cpu_prev["wall"]:
        out["cpu_proc"] = max(0.0, 100.0 * (pt - _cpu_prev["proc"]) / ((now - _cpu_prev["wall"]) * (os.cpu_count() or 1)))
    _cpu_prev.update(proc=pt, wall=now)
    return out


def snapshot():
    """Satu pengukuran (dict). Aman dipanggil dari thread mana pun; nilai yang tidak tersedia tidak dicantumkan."""
    snap = dict(ts=time.time(), threads=threading.active_count())
    for fn in (_proc, _system, _cpu):
        try:
            snap.update(fn())
        except Exception:
            pass
    try:
        from . import http
        snap["cache"] = len(http._cache)
    except Exception:
        pass
    return snap


# ----------------------------------------------------------------------------------------------- diagnosa macet
# Log server lama: 790x "server tertahan" dalam 6 jam (36% waktu), dan pada ~70% macet >= 10 dtk thread pengawas pun
# hampir tidak sempat berjalan -> SELURUH proses beku, bukan satu fungsi lambat. Penyebabnya hanya bisa dibedakan bila
# kondisi PC saat itu tercatat: GC Python, RAM habis (paging), CPU penuh oleh program lain, atau VPS ditahan host.
GC_NOTE_SEC = 0.05                     # jeda GC >= ini dicatat (koleksi kecil biasa hanya beberapa milidetik)
DIAG_SEC = float(os.getenv("WATCHDOG_DIAG_SEC", "5") or 5)    # macet >= ini dtk diberi baris DIAG
_gc = dict(t0=0.0, hist=collections.deque(maxlen=128), max=0.0, max_gen=None)


def _gc_cb(phase, info):
    """Dipanggil CPython di awal/akhir setiap koleksi GC (GIL dipegang, GC tidak bersarang). HANYA mencatat angka: jangan
    print/log di sini - print bisa menunggu kunci log yang sedang dipegang thread yang sama -> deadlock."""
    if phase == "start":
        _gc["t0"] = time.perf_counter()
        return
    dur = time.perf_counter() - _gc["t0"]
    if dur >= GC_NOTE_SEC:
        gen = info.get("generation")
        _gc["hist"].append((time.monotonic(), dur, gen))
        if dur > _gc["max"]:
            _gc.update(max=dur, max_gen=gen)


def install_gc_meter():
    """Pasang pengukur jeda GC (sekali)."""
    if _gc_cb not in gc.callbacks:
        gc.callbacks.append(_gc_cb)


def gc_overlap(t0, t1):
    """Detik jeda GC yang jatuh di dalam selang [t0, t1] (waktu monotonic)."""
    tot = 0.0
    for end, dur, _ in list(_gc["hist"]):
        a, b = max(t0, end - dur), min(t1, end)
        if b > a:
            tot += b - a
    return tot


def gc_take_max():
    """(jeda GC terlama sejak pemanggilan sebelumnya, generasi), lalu nol lagi - untuk baris [sistem] berkala."""
    m, g = _gc["max"], _gc["max_gen"]
    _gc.update(max=0.0, max_gen=None)
    return m, g


def _mark():
    """Penanda murah kondisi saat ini: waktu, CPU PC, CPU server, page fault server, RAM PC."""
    m = dict(t=time.monotonic(), proc=time.process_time())
    for k, fn in (("sys", _cpu_times), ("faults", _faults), ("mem", _system)):
        try:
            m[k] = fn()
        except Exception:
            m[k] = None
    return m


def verdict(d):
    """Dugaan penyebab macet dari hasil FreezeProbe.measure()."""
    dur = d.get("dur") or 0.0
    top = [r for r in d.get("top") or [] if r[1] >= 5]
    total, avail, commit = d.get("total_mb"), d.get("avail_mb"), d.get("commit_pct")
    if dur and d.get("gc", 0.0) >= 0.5 * dur:
        return "GC Python (pembersih memori) menahan semua thread"
    if (commit is not None and commit >= 90) or (total and avail is not None and avail < 0.10 * total):
        return "RAM PC hampir habis: Windows menukar memori ke disk (paging)"
    if (d.get("steal") or 0) >= 20 or (d.get("acct") is not None and d["acct"] < 75):
        return "VPS ditahan host (CPU steal / jatah CPU VPS habis)"
    cs, cp = d.get("cpu_sys"), d.get("cpu_proc") or 0.0
    one_core = 100.0 / (d.get("ncpu") or os.cpu_count() or 1)      # CPU % satu core penuh, dari kapasitas seluruh PC
    if cs is not None and cs >= 85:
        if cp < 0.5 * cs:
            return "CPU PC penuh oleh program lain" + (f" ({top[0][0]})" if top else "")
        return "CPU PC penuh oleh server sendiri"
    if d.get("frozen"):
        if cp >= 0.6 * one_core:
            return "seluruh proses tertahan oleh kerja server sendiri (satu thread memegang GIL: kode C panjang / GC)"
        if cs is None or cs < 60:
            return "seluruh proses tertahan padahal CPU tidak penuh: disk lambat / paging / VPS ditahan host"
        return "seluruh proses tertahan (CPU sibuk)"
    return "event loop menunggu kode server (lihat lokasi di atas)"


def _kilo(n):
    return f"{n / 1e6:.1f}M" if n >= 1e6 else (f"{n / 1e3:.0f}k" if n >= 1e3 else str(int(n)))


def fmt_diag(d):
    """Satu baris ringkas untuk log watchdog."""
    bits = []
    if d.get("frozen"):
        bits.append(f"PROSES BEKU (pengawas jalan {d.get('ran', 0)}/{d.get('expected', 0):.0f}x)")
    if d.get("cpu_sys") is not None:
        bits.append(f"CPU PC {d['cpu_sys']:.0f}% (server {d.get('cpu_proc', 0.0):.0f}%)")
    if d.get("total_mb"):
        bits.append(f"RAM PC bebas {_gb(d.get('avail_mb') or 0.0)}/{_gb(d['total_mb'])}")
    if d.get("commit_pct") is not None:
        bits.append(f"memori virtual {d['commit_pct']:.0f}%")
    if d.get("faults") is not None:
        bits.append(f"page fault +{_kilo(d['faults'])}")
    bits.append(f"GC {d.get('gc', 0.0):.1f} dtk")
    if (d.get("steal") or 0) >= 5:
        bits.append(f"CPU steal {d['steal']:.0f}%")
    if d.get("acct") is not None and d["acct"] < 90:
        bits.append(f"waktu CPU tercatat {d['acct']:.0f}%")
    top = procs.fmt_top(d.get("top") or [], min_cpu=5.0)
    if top:
        bits.append(f"tersibuk: {top}")
    return ", ".join(bits) + f" => {d.get('verdict') or verdict(d)}"


class FreezeProbe:
    """Dipakai watchdog (di thread watchdog, bukan event loop). tick(): selama server sehat, simpan penanda kondisi PC
    tiap ~1 dtk dan potret program tiap ~10 dtk (murah). describe(): sesudah macet, bandingkan penanda SEBELUM macet
    dengan kondisi sekarang -> CPU PC/server, RAM, page fault, jeda GC, program tersibuk, dan dugaan penyebab."""

    def __init__(self, programs=True, mark_every=1.0, programs_every=10.0):
        self.programs = bool(programs and procs.ENABLED)
        self.mark_every, self.programs_every = mark_every, programs_every
        self._marks = collections.deque(maxlen=8)
        self._pm = None

    def tick(self):
        now = time.monotonic()
        if not self._marks or now - self._marks[-1]["t"] >= self.mark_every:
            self._marks.append(_mark())
        if self.programs and (self._pm is None or now - self._pm["t"] >= self.programs_every):
            self._pm = procs.snapshot()

    def _before(self, t_from):
        best = None
        for m in list(self._marks):
            if m["t"] <= t_from:
                best = m
        return best or (self._marks[0] if self._marks else None)

    def measure(self, t_from, dur, ran, expected):
        end = _mark()
        beg = self._before(t_from) or end
        ncpu = os.cpu_count() or 1
        out = dict(dur=dur, ran=ran, expected=expected, frozen=bool(expected >= 5 and ran < 0.3 * expected), ncpu=ncpu)
        dt = end["t"] - beg["t"]
        if dt > 0.5:
            out["cpu_proc"] = max(0.0, min(100.0, 100.0 * (end["proc"] - beg["proc"]) / (dt * ncpu)))
            if beg.get("sys") and end.get("sys"):
                busy, total = end["sys"][0] - beg["sys"][0], end["sys"][1] - beg["sys"][1]
                if total > 0:
                    out["cpu_sys"] = max(0.0, min(100.0, 100.0 * busy / total))
                    if beg["sys"][2] is not None and end["sys"][2] is not None:
                        out["steal"] = max(0.0, 100.0 * (end["sys"][2] - beg["sys"][2]) / total)
                    elif dt >= 3.0:
                        # waktu CPU yang dicatat Windows dibanding waktu dinding: jauh < 100% = VPS tidak dijalankan host
                        out["acct"] = 100.0 * total * _CPU_UNIT / (dt * ncpu)
            if beg.get("faults") is not None and end.get("faults") is not None:
                out["faults"] = max(0, end["faults"] - beg["faults"])
        out["gc"] = gc_overlap(beg["t"], end["t"])
        for k in ("avail_mb", "total_mb", "commit_pct"):
            v = (end.get("mem") or {}).get(k)
            if v is not None:
                out[k] = v
        if self.programs and self._pm is not None:
            out["top"] = procs.usage(self._pm, procs.snapshot())
        out["verdict"] = verdict(out)
        return out

    def describe(self, t_from, dur, ran, expected):
        return fmt_diag(self.measure(t_from, dur, ran, expected))


async def _log_extras():
    """Tambahan baris [sistem] berkala: jeda GC terlama + program lain terberat (CPU rata-rata & RAM) sejak catatan lalu."""
    extra = ""
    m, _g = gc_take_max()
    if m >= 0.5:
        extra += f" | GC terlama {m:.1f} dtk"
    if procs.ENABLED:
        cur = await asyncio.to_thread(procs.snapshot)
        prev = _state.get("pm_log")
        _state["pm_log"] = cur
        rows = procs.usage(prev or cur, cur)
        c = procs.fmt_top(rows, min_cpu=2.0) if prev else ""
        r = procs.fmt_top(rows, by="ram")
        if c:
            extra += f" | CPU program lain: {c}"
        if r:
            extra += f" | RAM program lain: {r}"
    return extra


def limit_mb(snap=None):
    """Batas RAM server untuk restart terencana: MEM_LIMIT_MB, atau 60% RAM PC (min. 1500 MB)."""
    if MEM_LIMIT_MB > 0:
        return MEM_LIMIT_MB
    total = (snap or _state["last"] or {}).get("total_mb")
    return max(1500.0, 0.6 * total) if total else 0.0


def _gb(mb):
    return f"{mb / 1024:.1f} GB" if mb >= 1024 else f"{mb:.0f} MB"


def panel_line(snap=None):
    """Baris SISTEM untuk panel server (ringkas, +-80 kolom)."""
    s = snap or _state["last"]
    if not s:
        return "mengukur ..."
    bits = []
    if s.get("private_mb") is not None or s.get("proc_mb") is not None:
        bits.append(f"RAM server {_gb(s.get('private_mb') or s.get('proc_mb'))}")
    if s.get("avail_mb") is not None and s.get("total_mb"):
        bits.append(f"PC bebas {_gb(s['avail_mb'])}/{_gb(s['total_mb'])}")
    if s.get("cpu_sys") is not None:
        bits.append(f"CPU PC {s['cpu_sys']:.0f}%")
    bits.append(f"thread {s.get('threads', '?')}")
    warn = pressure(s)
    return (f"!! {warn} | " if warn else "") + " | ".join(bits)


def pressure(s):
    """Teks peringatan bila PC kekurangan RAM (None bila aman)."""
    if not s:
        return None
    total, avail = s.get("total_mb"), s.get("avail_mb")
    if s.get("commit_pct") is not None and s["commit_pct"] >= COMMIT_CRIT_PCT:
        return "MEMORI VIRTUAL PC HAMPIR PENUH"
    if total and avail is not None and 100.0 * avail / total < LOW_AVAIL_PCT:
        return "RAM PC HAMPIR HABIS"
    return None


def summary(s):
    """Satu baris untuk data/server.log."""
    parts = []
    if s.get("proc_mb") is not None:
        parts.append(f"RAM server {s.get('private_mb', s['proc_mb']):.0f} MB (working set {s['proc_mb']:.0f}, puncak {s.get('peak_mb', 0):.0f})")
    if s.get("total_mb"):
        parts.append(f"RAM PC bebas {s.get('avail_mb', 0):.0f}/{s['total_mb']:.0f} MB")
    if s.get("commit_pct") is not None:
        parts.append(f"memori virtual PC {s['commit_pct']:.0f}% dari {s.get('commit_limit_mb', 0):.0f} MB")
    if s.get("cpu_sys") is not None:
        parts.append(f"CPU PC {s['cpu_sys']:.0f}%")
    if s.get("cpu_proc") is not None:
        parts.append(f"CPU server {s['cpu_proc']:.0f}%")
    parts.append(f"thread {s.get('threads')}")
    if s.get("handles") is not None:
        parts.append(f"handle {s['handles']}")
    if s.get("cache") is not None:
        parts.append(f"cache {s['cache']}")
    return "[sistem] " + " | ".join(parts)


def mem_brief(s):
    """Ringkasan untuk data/run.json (dibaca laporan sesi sebelumnya bila server mati mendadak)."""
    s = s or {}
    return {k: round(v, 1) if isinstance(v, float) else v for k, v in s.items()
            if k in ("proc_mb", "private_mb", "peak_mb", "avail_mb", "total_mb", "commit_pct", "cpu_sys", "cpu_proc", "threads", "handles")}


def trim_cache():
    """Buang separuh entri cache memori server yang paling lama (data tetap ada di SQLite). Dipanggil dari event loop
    (pemilik cache) supaya tidak bentrok dengan penulisan cache."""
    try:
        from . import http
        keep = max(500, len(http._cache) // 2)
        drop = len(http._cache) - keep
        if drop > 0:
            for k, _ in sorted(http._cache.items(), key=lambda kv: kv[1][0])[:drop]:
                http._cache.pop(k, None)
            return drop
    except Exception:
        pass
    return 0


def decide(s, uptime, now=None):
    """Keputusan penjaga RAM untuk satu pengukuran: None | 'clean' | 'restart:<alasan>'.
    Restart hanya bila kondisi bertahan 3 pengukuran berturut-turut (bukan lonjakan sesaat)."""
    now = now or time.time()
    lim = limit_mb(s)
    mine = s.get("private_mb") or s.get("proc_mb") or 0.0
    total = s.get("total_mb") or 0.0
    over_limit = lim > 0 and mine > lim
    # memori virtual PC hampir penuh DAN server pemakai besar (>= 25% RAM PC): server penyebab utama, restart membantu
    hog = bool(total) and s.get("commit_pct") is not None and s["commit_pct"] >= COMMIT_CRIT_PCT and mine >= 0.25 * total
    if over_limit or hog:
        _state["over"] += 1
    else:
        _state["over"] = 0
    if _state["over"] >= 3 and uptime >= MIN_UPTIME_RESTART and now - _state["restart_ts"] >= RESTART_COOLDOWN:
        why = (f"RAM server {mine:.0f} MB melewati batas {lim:.0f} MB" if over_limit
               else f"memori virtual PC {s['commit_pct']:.0f}% penuh (server memakai {mine:.0f} MB)")
        return "restart:" + why
    if pressure(s) or (lim > 0 and mine > 0.85 * lim):
        return "clean"
    return None


async def run(log=print, on_restart=None, on_sample=None, started=None, supervised=None):
    """Loop pemantau (task asyncio). on_restart(alasan): dipanggil sekali bila restart terencana diperlukan.
    on_sample(snap): dipanggil tiap pengukuran (mis. menyimpan kondisi terakhir ke data/run.json)."""
    started = started or time.time()
    supervised = (os.environ.get("TERMINAL_SUPERVISED") == "1") if supervised is None else supervised
    try:
        _state["restart_ts"] = float(os.environ.get("TERMINAL_LAST_RESTART_TS", "0") or 0)
    except ValueError:
        pass
    last_log = 0.0
    while True:
        s = await asyncio.to_thread(snapshot)
        _state["last"] = s
        _state["line"] = panel_line(s)
        now = time.time()
        if on_sample:
            try:
                on_sample(s)
            except Exception:
                pass
        if now - last_log >= LOG_EVERY:
            last_log = now
            try:
                extra = await _log_extras()
            except Exception:
                extra = ""
            log(summary(s) + extra)
        verdict = decide(s, now - started, now) if MEM_GUARD else None
        if verdict == "clean" and now - _state["cleaned"] > 300:
            _state["cleaned"] = now
            n = trim_cache()
            await asyncio.to_thread(gc.collect)
            warn = pressure(s)
            if warn and now - _state["warned"] > 900:
                _state["warned"] = now
                log(f"[sistem] PERINGATAN: {warn} ({summary(s)[9:]}). Cache server dibersihkan ({n} entri). "
                    "Tutup program lain yang berat (browser, AI lokal) atau tambah RAM VPS - bila RAM habis, Windows "
                    "bisa mematikan program secara paksa.")
        elif verdict and verdict.startswith("restart:"):
            if supervised and on_restart:
                _state["restart_ts"] = now
                log(f"[sistem] {verdict[8:]} - server dinyalakan ulang secara TERENCANA (link Cloudflare tetap sama) ...")
                on_restart(verdict[8:])
                return
            if now - _state["warned"] > 900:
                _state["warned"] = now
                log(f"[sistem] PERINGATAN: {verdict[8:]}. Jalankan lewat start.bat agar server dapat dinyalakan ulang "
                    "otomatis sebelum RAM habis.")
        await asyncio.sleep(SAMPLE_EVERY)
