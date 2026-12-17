"""Siklus hidup server: PENJAGA yang menyalakan ulang server bila berhenti mendadak, catatan crash, penanda sesi.

Latar belakang (laporan pengguna, Windows VPS): setelah berjalan beberapa jam jendela server menampilkan
"TERMINAL SERVER berhenti" TANPA pesan error. Proses Python mati mendadak (crash modul native, RAM PC habis, atau
dihentikan dari luar) - website dan link Cloudflare ikut mati sampai start.bat dijalankan ulang manual, dan link
berganti. Didahului puluhan "[watchdog] server tertahan 12-38 dtk": PC/VPS sedang sangat kekurangan CPU/RAM.

Sekarang:
  * `python main.py` berjalan sebagai PENJAGA kecil (tanpa impor berat) yang menjalankan server sebagai proses anak
    di jendela yang sama. Bila server berhenti tidak normal, penjaga mencatat sebabnya (kode keluar + artinya) lalu
    menyalakannya ulang otomatis (10 dtk; lebih lama bila berulang cepat). Ctrl+C 2x dan kesalahan konfigurasi
    (mis. port dipakai) TIDAK dinyalakan ulang. TERMINAL_SUPERVISOR=0 mematikan penjaga.
  * cloudflared tidak ikut mati bersama server dan diambil alih server yang baru (terminal/tunnel.py) -> link
    Cloudflare TETAP sama setelah restart. Ctrl+C 2x atau jendela ditutup (on_console_close) tetap menghentikannya.
  * data/crash.log (faulthandler): tumpukan SEMUA thread saat crash native, dan saat event loop tertahan >= 20 dtk
    (ditulis thread C, tidak butuh GIL) - bukti penyebab untuk perbaikan berikutnya.
  * data/run.json: penanda sesi. Sesi yang tidak berakhir normal dilaporkan saat start berikutnya (kapan terakhir
    hidup, RAM terakhir, kode keluar).
Modul ini sengaja ringan (hanya pustaka standar) karena juga dipakai proses penjaga.
"""
import asyncio
import faulthandler
import json
import os
import platform
import subprocess
import sys
import time

EXIT_OK = 0           # berhenti normal (Ctrl+C 2x)
EXIT_CONFIG = 2       # kesalahan konfigurasi saat start (port dipakai, server gagal start): tidak dinyalakan ulang
EXIT_CRASH_PY = 70    # error Python tak tertangani di server (traceback di data/server.log)
EXIT_RESTART = 75     # restart terencana (penjaga RAM): langsung dinyalakan ulang
NO_RESTART = (EXIT_OK, EXIT_CONFIG)

# NTSTATUS (Windows) -> arti. %ERRORLEVEL% / returncode bisa negatif (int 32-bit bertanda).
_NT = {
    0xC0000005: "crash native: ACCESS VIOLATION (modul C/C++ membaca/menulis memori yang salah)",
    0xC00000FD: "crash native: STACK OVERFLOW",
    0xC0000409: "crash native: fail-fast / stack buffer overrun",
    0xC0000374: "crash native: HEAP CORRUPTION (memori proses rusak)",
    0xC0000017: "RAM habis (STATUS_NO_MEMORY)",
    0xC000012D: "memori virtual habis (RAM + pagefile penuh, STATUS_COMMITMENT_LIMIT)",
    0xC000013A: "dihentikan Ctrl+C / jendela ditutup",
    0xC000001D: "crash native: instruksi CPU tidak dikenal",
    0xC0000135: "DLL tidak ditemukan",
    0xC0000142: "DLL gagal inisialisasi (sering karena RAM/desktop heap habis)",
}
_SIG = {9: "dibunuh paksa (SIGKILL) - sering karena RAM habis (OOM killer)", 11: "crash native (SIGSEGV)",
        6: "abort: Fatal Python error (lihat data/crash.log)", 15: "dihentikan (SIGTERM)", 2: "Ctrl+C (SIGINT)",
        7: "crash native (SIGBUS)", 4: "crash native (SIGILL)", 1: "terminal ditutup (SIGHUP)"}
_PLAIN = {EXIT_OK: "berhenti normal", 1: "dihentikan paksa dari luar (Task Manager / taskkill) atau error tak terduga",
          EXIT_CONFIG: "kesalahan konfigurasi saat start", 3: "abort: Fatal Python error (lihat data/crash.log)",
          EXIT_CRASH_PY: "error Python tak tertangani (traceback di data/server.log)", EXIT_RESTART: "restart terencana (penjaga RAM)",
          120: "error saat interpreter ditutup"}


def describe_exit(code, nt=None):
    """Arti kode keluar proses server (Windows: NTSTATUS; Linux/macOS: sinyal)."""
    if code is None or code == "":
        return "tidak diketahui"
    try:
        code = int(code)
    except (TypeError, ValueError):
        return f"kode {code}"
    nt = (os.name == "nt") if nt is None else nt
    if code < 0 and not nt and -code < 128:             # returncode POSIX: -nomor sinyal (NTSTATUS selalu jauh lebih besar)
        return _SIG.get(-code, f"dihentikan sinyal {-code}")
    u = code & 0xFFFFFFFF
    if u in _NT:
        return f"{_NT[u]} (0x{u:08X})"
    if code in _PLAIN:
        return _PLAIN[code]
    if u >= 0xC0000000:
        return f"crash native (NTSTATUS 0x{u:08X})"
    if not nt and 128 < code < 160 and code - 128 in _SIG:       # konvensi shell: 128 + nomor sinyal
        return _SIG[code - 128]
    return f"kode {code}"


def fmt_dur(sec):
    s = int(max(0, sec or 0))
    if s < 60:
        return f"{s} dtk"
    if s < 3600:
        return f"{s // 60} mnt"
    d, rem = divmod(s, 86400)
    h, m = divmod(rem // 60, 60)
    return (f"{d} hari " if d else "") + f"{h} jam {m:02d} mnt"


def _stamp(ts=None):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts or time.time()))


# ----------------------------------------------------------------------------------------------- catatan crash
_crash = dict(fh=None, path=None, limit=6 * 1024 * 1024)


def enable_crash_log(path, max_bytes=2 * 1024 * 1024):
    """faulthandler -> `path`: saat crash native (access violation, stack overflow, abort) tumpukan semua thread ditulis
    ke file ini. File dibuka sepanjang hidup proses (dibutuhkan faulthandler). True bila aktif."""
    try:
        path = os.fspath(path)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > max_bytes:
            os.replace(path, path + ".1")
        fh = open(path, "a", encoding="utf-8", errors="replace")
        fh.write(f"\n=== sesi server mulai {_stamp()} | pid {os.getpid()} | Python {sys.version.split()[0]} | {platform.platform()} ===\n")
        fh.flush()
        faulthandler.enable(file=fh, all_threads=True)
        _crash.update(fh=fh, path=path)
        return True
    except Exception:
        return False


def close_crash_log(reason):
    fh = _crash["fh"]
    if fh is None:
        return
    try:
        faulthandler.cancel_dump_traceback_later()
    except Exception:
        pass
    try:
        fh.write(f"=== sesi server berakhir {_stamp()}: {reason} ===\n")
        fh.flush()
    except Exception:
        pass


async def stall_dumper(after=20.0, every=2.0):
    """Bila event loop tertahan >= `after` dtk, tumpukan SEMUA thread ditulis ke data/crash.log oleh thread C milik
    faulthandler (tetap berjalan walau GIL dipegang thread lain) - menunjukkan siapa yang menahan server.
    Dipasang ulang tiap `every` dtk selama loop sehat; satu dump per kejadian macet."""
    fh = _crash["fh"]
    if fh is None or after <= 0:
        return
    try:
        while True:
            try:
                if os.path.getsize(_crash["path"]) > _crash["limit"]:
                    return                       # sudah cukup bukti; jangan menumbuhkan file tanpa batas
            except OSError:
                pass
            faulthandler.dump_traceback_later(after, repeat=False, file=fh, exit=False)
            await asyncio.sleep(every)
    finally:
        try:
            faulthandler.cancel_dump_traceback_later()
        except Exception:
            pass


# ----------------------------------------------------------------------------------------------- penanda sesi
class RunFile:
    """data/run.json - penanda sesi server: mulai, terakhir hidup, RAM terakhir, berakhir normal atau tidak."""

    def __init__(self, path):
        self.path = os.fspath(path)
        self.data = {}

    def previous(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else None
        except Exception:
            return None

    def _write(self):
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def start(self, **info):
        now = time.time()
        self.data = dict(pid=os.getpid(), started=now, alive=now, clean=False, **info)
        self._write()

    def beat(self, **info):
        if not self.data:
            return
        self.data.update(alive=time.time(), **info)
        self._write()

    def finish(self, reason, code):
        if not self.data:
            return
        self.data.update(alive=time.time(), ended=time.time(), clean=True, reason=reason, code=code)
        self._write()


def previous_report(prev, last_exit=None):
    """Kalimat log tentang sesi SEBELUMNYA bila tidak berakhir normal (None bila normal / tidak ada data)."""
    if not prev or prev.get("clean"):
        return None
    started, alive = prev.get("started"), prev.get("alive") or prev.get("started")
    txt = "[server] sesi sebelumnya berhenti MENDADAK"
    if started:
        txt += f" (mulai {_stamp(started)}, terakhir terlihat hidup {_stamp(alive)}, berjalan {fmt_dur((alive or started) - started)})"
    if last_exit not in (None, ""):
        txt += f" - kode keluar {last_exit}: {describe_exit(last_exit)}"
    mem = prev.get("mem") or {}
    if mem:
        bits = []
        if mem.get("proc_mb") is not None:
            bits.append(f"RAM server {mem['proc_mb']:.0f} MB")
        if mem.get("avail_mb") is not None and mem.get("total_mb"):
            bits.append(f"RAM PC bebas {mem['avail_mb']:.0f}/{mem['total_mb']:.0f} MB")
        if mem.get("commit_pct") is not None:
            bits.append(f"memori virtual terpakai {mem['commit_pct']:.0f}%")
        if mem.get("cpu_sys") is not None:
            bits.append(f"CPU PC {mem['cpu_sys']:.0f}%")
        if bits:
            txt += " | kondisi terakhir: " + ", ".join(bits)
    return txt + ". Detail crash (bila ada): data/crash.log"


# ----------------------------------------------------------------------------------------------- proses (pid)
# Dipakai tunnel.py (mengambil alih cloudflared sesi sebelumnya) dan penjaga (jendela ditutup -> cloudflared berhenti).
if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _k32.GetExitCodeProcess.restype = wintypes.BOOL
    _k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    _k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.TerminateProcess.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL
    _QUERY, _TERMINATE, _STILL_ACTIVE = 0x1000, 0x0001, 259

    def pid_alive(pid):
        h = _k32.OpenProcess(_QUERY, False, int(pid))
        if not h:
            return ctypes.get_last_error() == 5          # ERROR_ACCESS_DENIED: proses ada (milik pengguna lain)
        try:
            code = wintypes.DWORD()
            return bool(_k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == _STILL_ACTIVE
        finally:
            _k32.CloseHandle(h)

    def pid_image(pid):
        h = _k32.OpenProcess(_QUERY, False, int(pid))
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(len(buf))
            return buf.value if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
        finally:
            _k32.CloseHandle(h)

    def pid_kill(pid, grace=5.0):
        h = _k32.OpenProcess(_TERMINATE | _QUERY, False, int(pid))
        if not h:
            return
        try:
            _k32.TerminateProcess(h, 1)
        finally:
            _k32.CloseHandle(h)
        end = time.monotonic() + grace
        while time.monotonic() < end and pid_alive(pid):
            time.sleep(0.1)
else:
    def pid_alive(pid):
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False
        try:                                              # zombie (sudah keluar, belum dipungut induknya) = mati
            with open(f"/proc/{int(pid)}/stat", "rb") as f:
                return f.read().rsplit(b") ", 1)[-1][:1] != b"Z"
        except OSError:
            return True

    def pid_image(pid):
        try:
            with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
                return f.read().replace(b"\0", b" ").decode(errors="ignore").strip()
        except OSError:
            pass
        try:
            out = subprocess.run(["ps", "-p", str(int(pid)), "-o", "command="], capture_output=True, text=True, timeout=5)
            return out.stdout.strip()
        except Exception:
            return ""

    def pid_kill(pid, grace=5.0):
        import signal
        pid = int(pid)
        try:
            group = os.getpgid(pid) == pid               # dijalankan dengan sesi sendiri -> hentikan seluruh grupnya
        except OSError:
            group = False
        send = os.killpg if group else os.kill
        try:
            send(pid, signal.SIGTERM)
        except OSError:
            return
        end = time.monotonic() + grace
        while time.monotonic() < end and pid_alive(pid):
            time.sleep(0.1)
        if pid_alive(pid):
            try:
                send(pid, signal.SIGKILL)
            except OSError:
                pass


def is_cloudflared(pid):
    """Proses `pid` masih cloudflared? (PID bisa dipakai ulang program lain setelah cloudflared mati.)"""
    return "cloudflared" in (pid_image(pid) or "").lower()


def stop_recorded_tunnel(state_path):
    """Hentikan cloudflared yang tercatat di tunnel.json (hanya bila pid itu memang masih cloudflared) & hapus catatannya."""
    try:
        with open(state_path, encoding="utf-8") as f:
            pid = json.load(f).get("pid")
    except Exception:
        return False
    killed = False
    try:
        if isinstance(pid, int) and pid > 0 and pid_alive(pid) and is_cloudflared(pid):
            pid_kill(pid, grace=2.0)
            killed = True
    except Exception:
        pass
    try:
        os.remove(state_path)
    except OSError:
        pass
    return killed


_close_handlers = []          # callback ctypes harus tetap direferensikan selama proses hidup


def on_console_close(fn):
    """Windows: jalankan fn() saat jendela konsol ditutup (tombol X), SEBELUM Windows mengakhiri proses.

    Tanpa ini cloudflared (berjalan terpisah agar selamat saat server crash) tertinggal hidup setelah jendela ditutup.
    Hanya CTRL_CLOSE_EVENT; Ctrl+C / Ctrl+Break tetap ditangani Python seperti biasa (handler mengembalikan FALSE
    -> handler berikutnya dipanggil). Kembalikan True bila terpasang."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

        def handler(ctrl_type):
            if ctrl_type == 2:                                  # CTRL_CLOSE_EVENT
                try:
                    fn()
                except Exception:
                    pass
            return False

        cb = proto(handler)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.SetConsoleCtrlHandler.argtypes = [proto, wintypes.BOOL]
        k32.SetConsoleCtrlHandler.restype = wintypes.BOOL
        if not k32.SetConsoleCtrlHandler(cb, True):
            return False
        _close_handlers.append(cb)
        return True
    except Exception:
        return False


def supervisor_wanted(root, environ=None):
    """Penjaga aktif? TERMINAL_SUPERVISOR dari lingkungan, atau dari .env (dibaca sebelum config dimuat). Bawaan aktif."""
    env = os.environ if environ is None else environ
    val = env.get("TERMINAL_SUPERVISOR")
    if val is None:
        try:
            with open(os.path.join(root, ".env"), encoding="utf-8-sig", errors="replace") as f:
                for line in f:
                    key, sep, rest = line.strip().partition("=")
                    if sep and key.strip().removeprefix("export ").strip() == "TERMINAL_SUPERVISOR":
                        val = rest.split(" #", 1)[0].strip().strip("'\"")
        except OSError:
            pass
    return (val or "1").strip() != "0"


# ----------------------------------------------------------------------------------------------- penjaga
def _append_log(logfile, line):
    if not logfile:
        return
    try:
        os.makedirs(os.path.dirname(logfile) or ".", exist_ok=True)
        with open(logfile, "a", encoding="utf-8", errors="replace") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}\n")
    except Exception:
        pass


def _say(msg, logfile):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    try:
        print(line, flush=True)
    except Exception:
        pass
    _append_log(logfile, msg)


def _wait_child(p):
    while True:
        try:
            return p.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            continue
        except KeyboardInterrupt:
            continue          # Ctrl+C juga diterima server (anak); anak yang memutuskan berhenti atau tidak


def _countdown(sec):
    """Tunggu `sec` dtk. True bila pengguna menekan Ctrl+C (batalkan penyalaan ulang)."""
    end = time.monotonic() + sec
    try:
        while time.monotonic() < end:
            time.sleep(0.2)
    except KeyboardInterrupt:
        return True
    return False


def _restore_cursor():
    """Panel server menyembunyikan kursor; bila server mati mendadak kursor tetap tersembunyi."""
    try:
        if sys.stdout.isatty():
            from .panel import enable_vt
            if enable_vt():
                sys.stdout.write("\x1b[?25h")
                sys.stdout.flush()
    except Exception:
        pass


def supervise(cmd, logfile=None, env=None, delays=(10, 20, 40, 60, 120), quick=180.0, max_restarts=None, sleep=_countdown):
    """Jalankan `cmd` (server) sebagai proses anak; nyalakan ulang bila berhenti tidak normal. Kembalikan kode akhir.

    Kode anak 0 (Ctrl+C 2x) dan 2 (konfigurasi) mengakhiri penjaga; 75 (restart terencana) dinyalakan ulang segera;
    kode lain (crash) dinyalakan ulang setelah `delays` - makin lama bila server mati < `quick` dtk berturut-turut."""
    base = dict(os.environ if env is None else env)
    restarts, fast, last = 0, 0, None
    while True:
        e = dict(base, TERMINAL_SUPERVISED="1", TERMINAL_RESTARTS=str(restarts))
        if last is not None:
            e["TERMINAL_LAST_EXIT"] = str(last)
        t0 = time.monotonic()
        try:
            p = subprocess.Popen(cmd, env=e)
        except OSError as exc:
            _say(f"[penjaga] gagal menjalankan server: {exc}", logfile)
            return 1
        code = _wait_child(p)
        lived = time.monotonic() - t0
        if code in NO_RESTART:
            return code
        _restore_cursor()
        if max_restarts is not None and restarts >= max_restarts:
            _say(f"[penjaga] server berhenti (kode {code}: {describe_exit(code)}); batas {max_restarts} restart tercapai.", logfile)
            return code
        if code == EXIT_RESTART:
            delay, what = 2, "RESTART TERENCANA"
            base["TERMINAL_LAST_RESTART_TS"] = str(time.time())     # penjaga RAM: paling banyak 1 restart per 2 jam
        else:
            fast = fast + 1 if lived < quick else 0
            delay, what = delays[min(max(fast - 1, 0), len(delays) - 1)], "BERHENTI MENDADAK"
        restarts += 1
        last = code
        _say(f"[penjaga] server {what} setelah {fmt_dur(lived)} - kode keluar {code}: {describe_exit(code)}. "
             f"Dinyalakan ulang otomatis dalam {delay} dtk (restart ke-{restarts}; Ctrl+C = batal). "
             "Link Cloudflare dipertahankan bila cloudflared masih hidup.", logfile)
        if sleep(delay):
            _say("[penjaga] penyalaan ulang dibatalkan pengguna.", logfile)
            return EXIT_OK


def launch(script, argv=()):
    """Mode bawaan `python main.py`: penjaga + server sebagai proses anak (`TERMINAL_SUPERVISED=1`)."""
    from . import config, layout
    layout.set_console_title(layout.SERVER_TITLE)
    logfile = os.path.join(os.fspath(config.DATA_DIR), "server.log")
    on_console_close(lambda: stop_recorded_tunnel(os.path.join(os.fspath(config.DATA_DIR), "tunnel.json")))
    return supervise([sys.executable, script, *argv], logfile=logfile)
