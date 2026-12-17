"""Program yang berjalan di PC: nama, waktu CPU, RAM - dan menurunkan prioritas CPU program tertentu (AI lokal).

Kenapa: log server menunjukkan server sering BEKU 10-65 dtk sekaligus (thread pengawas pun tidak sempat berjalan). Itu
terjadi bila PC/VPS kekurangan CPU atau RAM - sering karena PROGRAM LAIN di PC yang sama (AI lokal Ollama, browser,
antivirus). Modul ini menunjukkan program mana yang memakai CPU/RAM saat itu, tanpa paket tambahan:
Windows lewat ctypes (Toolhelp32 + GetProcessTimes), Linux lewat /proc.

Semua fungsi TIDAK PERNAH melempar error: bila sesuatu tidak didukung atau gagal, hasilnya kosong / 0.
"""
import ctypes
import os
import time

MB = 1024 * 1024
ENABLED = os.getenv("SYSMON_PROGRAMS", "1").strip() != "0"     # 0 = jangan daftar program lain (hanya data server)

BELOW_NORMAL = 0x4000                  # BELOW_NORMAL_PRIORITY_CLASS
_LOWERABLE = {0x20, 0x8000, 0x80}      # NORMAL, ABOVE_NORMAL, HIGH -> diturunkan (IDLE / sudah rendah dibiarkan)
_QUERY = 0x1000                        # PROCESS_QUERY_LIMITED_INFORMATION
_SET_INFO = 0x0200                     # PROCESS_SET_INFORMATION


# Struktur Windows memakai tipe ctypes dasar (szExeFile uint16, bukan c_wchar yang 4 byte di Linux) -> tata letaknya sama
# di semua platform dan ukurannya bisa diuji di mana saja (x64: 568 & 72 byte, sama dengan SDK Windows).
class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", ctypes.c_uint32), ("cntUsage", ctypes.c_uint32), ("th32ProcessID", ctypes.c_uint32),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", ctypes.c_uint32), ("cntThreads", ctypes.c_uint32),
                ("th32ParentProcessID", ctypes.c_uint32), ("pcPriClassBase", ctypes.c_int32), ("dwFlags", ctypes.c_uint32),
                ("szExeFile", ctypes.c_uint16 * 260)]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


def exe_name(pe):
    """Nama exe dari PROCESSENTRY32W (UTF-16, diakhiri NUL)."""
    return bytes(pe.szExeFile).decode("utf-16-le", "replace").split("\0", 1)[0]


if os.name == "nt":
    from ctypes import wintypes
    _PMC = PROCESS_MEMORY_COUNTERS

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    _k32.Process32FirstW.restype = wintypes.BOOL
    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    _k32.Process32NextW.restype = wintypes.BOOL
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_ulonglong)] * 4
    _k32.GetProcessTimes.restype = wintypes.BOOL
    _k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
    _k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    _k32.GetPriorityClass.argtypes = [wintypes.HANDLE]
    _k32.GetPriorityClass.restype = wintypes.DWORD
    _k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _k32.SetPriorityClass.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL
    _INVALID = ctypes.c_void_p(-1).value

    def _names():
        """{pid: nama exe} semua proses."""
        out = {}
        snap = _k32.CreateToolhelp32Snapshot(0x2, 0)          # TH32CS_SNAPPROCESS
        if not snap or snap == _INVALID:
            return out
        try:
            pe = PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = _k32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                out[int(pe.th32ProcessID)] = exe_name(pe)
                ok = _k32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            _k32.CloseHandle(snap)
        return out

    def _list():
        """{(pid, waktu dibuat): (nama, detik CPU, RAM MB)} - proses yang tidak bisa dibuka dilewati."""
        out = {}
        for pid, name in _names().items():
            if pid == 0:                                       # "System Idle Process" bukan program
                continue
            h = _k32.OpenProcess(_QUERY, False, pid)
            if not h:
                continue
            try:
                c, e, k, u = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
                if not _k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
                    continue
                pmc = _PMC()
                pmc.cb = ctypes.sizeof(_PMC)
                ram = pmc.WorkingSetSize / MB if _k32.K32GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb) else 0.0
                out[(pid, int(c.value))] = (name, (k.value + u.value) / 1e7, ram)
            finally:
                _k32.CloseHandle(h)
        return out

    def _lower(names):
        changed = 0
        for pid, name in _names().items():
            if name.lower() not in names or pid == os.getpid():
                continue
            h = _k32.OpenProcess(_QUERY | _SET_INFO, False, pid)
            if not h:
                continue
            try:
                if _k32.GetPriorityClass(h) in _LOWERABLE and _k32.SetPriorityClass(h, BELOW_NORMAL):
                    changed += 1
            finally:
                _k32.CloseHandle(h)
        return changed
else:
    def _list():
        out = {}
        try:
            tck, page = os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE")
            pids = [d for d in os.listdir("/proc") if d.isdigit()]
        except (OSError, ValueError, AttributeError):
            return out
        for d in pids:
            try:
                with open(f"/proc/{d}/stat", "rb") as f:
                    raw = f.read().decode("utf-8", "replace")
                name = raw[raw.index("(") + 1: raw.rindex(")")]
                fl = raw[raw.rindex(")") + 2:].split()          # fl[0] = kolom ke-3 (state)
                out[(int(d), int(fl[19]))] = (name, (int(fl[11]) + int(fl[12])) / tck, int(fl[21]) * page / MB)
            except (OSError, ValueError, IndexError):
                continue
        return out

    def _lower(names):
        changed = 0
        for (pid, _), (name, _cpu, _ram) in _list().items():
            if name.lower() not in names or pid == os.getpid():
                continue
            try:
                if os.getpriority(os.PRIO_PROCESS, pid) < 10:
                    os.setpriority(os.PRIO_PROCESS, pid, 10)
                    changed += 1
            except OSError:
                pass
        return changed


def snapshot():
    """Potret semua program: dict(t=waktu monotonic, procs={(pid, mulai): (nama, detik CPU, RAM MB)})."""
    t = time.monotonic()
    if not ENABLED:
        return dict(t=t, procs={})
    try:
        procs = _list()
    except Exception:
        procs = {}
    return dict(t=t, procs=procs)


def usage(prev, cur, own=None):
    """Pemakaian per NAMA program (proses sejenis digabung, mis. banyak chrome.exe) di antara dua potret:
    [(nama, CPU % dari kapasitas SELURUH PC, RAM MB)], urut CPU terbesar. Server sendiri (own) tidak dihitung."""
    own = os.getpid() if own is None else own
    try:
        dt = cur["t"] - prev["t"]
        ncpu = os.cpu_count() or 1
        agg = {}
        for key, (name, cpu, ram) in cur["procs"].items():
            if key[0] == own:
                continue
            old = prev["procs"].get(key)
            # proses baru (dibuat setelah potret sebelumnya): seluruh waktu CPU-nya terjadi di selang ini
            d = max(0.0, cpu - old[1]) if old else max(0.0, cpu)
            a = agg.setdefault(name.lower(), [name, 0.0, 0.0])
            a[1] += d
            a[2] += ram or 0.0
        rows = [(nm, min(100.0, 100.0 * d / (dt * ncpu)) if dt > 0 else 0.0, ram) for nm, d, ram in agg.values()]
        return sorted(rows, key=lambda r: (-r[1], -r[2]))
    except Exception:
        return []


def fmt_top(rows, n=3, min_cpu=3.0, by="cpu"):
    """'ollama.exe 61%, MsMpEng.exe 12%' (by='cpu') atau 'ollama.exe 1.4 GB, chrome.exe 0.9 GB' (by='ram')."""
    if by == "ram":
        pick = sorted(rows, key=lambda r: -r[2])[:n]
        return ", ".join(f"{nm} {ram / 1024:.1f} GB" if ram >= 1024 else f"{nm} {ram:.0f} MB" for nm, _, ram in pick if ram >= 1)
    return ", ".join(f"{nm} {cpu:.0f}%" for nm, cpu, _ in rows[:n] if cpu >= min_cpu)


AI_NAMES = ("ollama.exe", "ollama_llama_server.exe", "llama-server.exe", "ollama", "ollama_llama_se", "llama-server")


def lower_priority(names=AI_NAMES):
    """Turunkan prioritas CPU program bernama `names` ke 'di bawah normal' (Windows) / nice 10 (Linux).
    Program tetap berjalan dan memakai CPU yang menganggur, tetapi website/tunnel didahulukan. Kembalikan jumlah proses
    yang diubah (yang sudah rendah tidak dihitung)."""
    try:
        return _lower({n.lower() for n in names})
    except Exception:
        return 0
