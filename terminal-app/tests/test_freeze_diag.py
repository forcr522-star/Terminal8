"""Diagnosa server macet (laporan pengguna: data/server.log 6 jam, 790x "server tertahan", 36% waktu, lalu mati sendiri).

Pada ~70% macet >= 10 dtk di log itu thread pengawas pun nyaris tidak berjalan -> seluruh proses beku. Penyebabnya baru
bisa dibedakan bila kondisi PC dicatat saat itu. Diuji di sini:
  * baris DIAG watchdog membedakan: event loop saja / proses beku oleh kerja server sendiri / CPU PC penuh oleh program lain
    / GC Python / RAM habis / VPS ditahan host;
  * daftar program (CPU/RAM per nama) dan penurunan prioritas AI lokal (Ollama) - struktur Windows cocok dengan SDK;
  * pengukur jeda GC tidak pernah mencetak dari dalam GC (cegah deadlock kunci log);
  * versi tampil di start.bat, panel, dan server.log.
"""
import asyncio
import ctypes
import gc
import os
import pathlib
import shutil
import subprocess
import sys
import time

import pytest

from terminal import config, llm, procs, sysmon, watchdog

ROOT = pathlib.Path(__file__).resolve().parent.parent
posix_only = pytest.mark.skipif(os.name == "nt", reason="memakai /proc dan nice Linux")
BITS64 = ctypes.sizeof(ctypes.c_void_p) == 8


# ------------------------------------------------------------------------------------------- daftar program
def test_windows_structs_match_sdk_layout():
    assert ctypes.sizeof(procs.PROCESSENTRY32W) == (568 if BITS64 else 556)
    assert procs.PROCESSENTRY32W.szExeFile.offset == (44 if BITS64 else 36)
    assert procs.PROCESSENTRY32W.th32DefaultHeapID.offset == (16 if BITS64 else 12)
    assert ctypes.sizeof(procs.PROCESS_MEMORY_COUNTERS) == (72 if BITS64 else 40)
    pe = procs.PROCESSENTRY32W()
    raw = "ollama.exe".encode("utf-16-le")
    ctypes.memmove(ctypes.addressof(pe) + procs.PROCESSENTRY32W.szExeFile.offset, raw, len(raw))
    assert procs.exe_name(pe) == "ollama.exe"


def test_usage_merges_same_name_counts_new_processes_and_skips_self():
    ncpu = os.cpu_count() or 1
    prev = dict(t=100.0, procs={(1, 1): ("chrome.exe", 10.0, 300.0), (2, 1): ("chrome.exe", 5.0, 200.0),
                                (3, 1): ("ollama.exe", 50.0, 1200.0), (9, 1): ("python.exe", 1.0, 900.0)})
    cur = dict(t=110.0, procs={(1, 1): ("chrome.exe", 12.0, 310.0), (2, 1): ("chrome.exe", 6.0, 210.0),
                               (3, 1): ("ollama.exe", 50.0 + 0.8 * 10 * ncpu, 1300.0),     # 80% seluruh PC
                               (4, 7): ("MsMpEng.exe", 1.0, 150.0),                        # proses baru di selang ini
                               (9, 1): ("python.exe", 99.0, 950.0)})                       # server sendiri
    rows = procs.usage(prev, cur, own=9)
    names = [r[0] for r in rows]
    assert names[0] == "ollama.exe" and "python.exe" not in names
    assert abs(rows[0][1] - 80.0) < 0.01
    chrome = next(r for r in rows if r[0] == "chrome.exe")
    assert abs(chrome[1] - 100.0 * 3.0 / (10 * ncpu)) < 0.01 and chrome[2] == 520.0     # 2 proses digabung
    assert next(r for r in rows if r[0] == "MsMpEng.exe")[1] > 0
    assert procs.fmt_top(rows, n=1) == "ollama.exe 80%"
    assert procs.fmt_top(rows, by="ram").startswith("ollama.exe 1.3 GB, chrome.exe 520 MB")
    assert procs.usage({}, cur) == []                                                      # data rusak -> kosong, tanpa error


@posix_only
def test_real_snapshot_sees_busy_program():
    hog = subprocess.Popen([sys.executable, "-c", "import time\nt=time.time()\nwhile time.time()-t<5: pass"])
    try:
        a = procs.snapshot()
        time.sleep(1.0)
        b = procs.snapshot()
        assert any(k[0] == os.getpid() for k in b["procs"])
        mine = [r for r in procs.usage(a, b) if r[1] > 0]
        assert mine and mine[0][1] >= 50.0 / (os.cpu_count() or 1)                # satu core penuh terlihat
    finally:
        hog.kill()
        hog.wait()


@posix_only
def test_lower_priority_only_named_programs(tmp_path):
    fake = tmp_path / "ollama"                     # program bernama "ollama" (salinan sleep)
    shutil.copy(shutil.which("sleep"), fake)
    other = subprocess.Popen(["sleep", "30"])
    ai = subprocess.Popen([str(fake), "30"])
    try:
        time.sleep(0.2)
        before = os.getpriority(os.PRIO_PROCESS, os.getpid())
        assert procs.lower_priority() == 1
        assert os.getpriority(os.PRIO_PROCESS, ai.pid) == 10
        assert os.getpriority(os.PRIO_PROCESS, other.pid) == 0                  # program lain tidak disentuh
        assert os.getpriority(os.PRIO_PROCESS, os.getpid()) == before          # server sendiri tidak disentuh
        assert procs.lower_priority() == 0                                      # sudah rendah: tidak dihitung lagi
    finally:
        for p in (ai, other):
            p.kill()
            p.wait()


@posix_only
def test_calm_priority_logs_and_respects_switch(tmp_path, monkeypatch):
    fake = tmp_path / "ollama"
    shutil.copy(shutil.which("sleep"), fake)
    ai = subprocess.Popen([str(fake), "30"])
    lines = []
    try:
        time.sleep(0.2)
        monkeypatch.setattr(config, "LLM_ENABLED", True)
        monkeypatch.setattr(config, "OLLAMA_LOW_PRIORITY", False)
        assert asyncio.run(llm.calm_priority(log=lines.append)) == 0 and not lines
        monkeypatch.setattr(config, "OLLAMA_LOW_PRIORITY", True)
        assert asyncio.run(llm.calm_priority(log=lines.append)) == 1
        assert "prioritas CPU Ollama diturunkan (1 proses)" in lines[0]
    finally:
        ai.kill()
        ai.wait()


# ------------------------------------------------------------------------------------------- GC & dugaan penyebab
def test_gc_meter_records_pauses_and_never_prints(monkeypatch, capsys):
    monkeypatch.setattr(sysmon, "GC_NOTE_SEC", 0.0)
    sysmon._gc["hist"].clear()
    sysmon.gc_take_max()
    sysmon.install_gc_meter()
    sysmon.install_gc_meter()
    assert gc.callbacks.count(sysmon._gc_cb) == 1                             # dipasang sekali saja
    t0 = time.monotonic()
    gc.collect()
    t1 = time.monotonic()
    assert sysmon._gc["hist"] and sysmon.gc_overlap(t0 - 1, t1 + 1) > 0
    assert sysmon.gc_overlap(t1 + 5, t1 + 9) == 0
    m, gen = sysmon.gc_take_max()
    assert m > 0 and gen == 2 and sysmon.gc_take_max() == (0.0, None)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("d,expect", [
    (dict(dur=10, gc=7.0, cpu_sys=30), "GC Python"),
    (dict(dur=10, total_mb=4096, avail_mb=200, commit_pct=70, cpu_sys=40), "RAM PC hampir habis"),
    (dict(dur=10, total_mb=8192, avail_mb=3000, commit_pct=93), "RAM PC hampir habis"),
    (dict(dur=10, steal=35, cpu_sys=50), "VPS ditahan host"),
    (dict(dur=10, acct=55, cpu_sys=50), "VPS ditahan host"),
    (dict(dur=10, cpu_sys=98, cpu_proc=12, top=[("ollama.exe", 70.0, 1300.0)]), "CPU PC penuh oleh program lain (ollama.exe)"),
    (dict(dur=10, cpu_sys=97, cpu_proc=80), "CPU PC penuh oleh server sendiri"),
    (dict(dur=10, frozen=True, cpu_sys=26, cpu_proc=25, ncpu=4), "kerja server sendiri"),
    (dict(dur=10, frozen=True, cpu_sys=8, cpu_proc=2, ncpu=4), "disk lambat / paging"),
    (dict(dur=10, cpu_sys=20, cpu_proc=5, ncpu=4), "event loop menunggu kode server"),
])
def test_verdict_rules(d, expect):
    assert expect in sysmon.verdict(d)


def test_diag_line_is_compact_and_readable():
    d = dict(dur=35.0, ran=4, expected=170, frozen=True, cpu_sys=98.0, cpu_proc=9.0, total_mb=4096, avail_mb=410,
             commit_pct=93.0, faults=125_000, gc=0.0, top=[("ollama.exe", 71.0, 1400.0), ("MsMpEng.exe", 19.0, 200.0)])
    line = sysmon.fmt_diag(d)
    assert line.startswith("PROSES BEKU (pengawas jalan 4/170x), CPU PC 98% (server 9%), RAM PC bebas 410 MB/4.0 GB")
    assert "memori virtual 93%" in line and "page fault +125k" in line and "tersibuk: ollama.exe 71%, MsMpEng.exe 19%" in line
    assert line.endswith("=> RAM PC hampir habis: Windows menukar memori ke disk (paging)")


# ------------------------------------------------------------------------------------------- watchdog + probe sungguhan
def _run_with_watchdog(body, monkeypatch, diag_sec=1.0, programs=False):
    lines = []
    for k, v in dict(beat=0.0, stalls=0, worst=0.0, running=False).items():
        monkeypatch.setitem(watchdog._state, k, v)

    async def main():
        watchdog.start(log=lines.append, threshold=0.3, probe=sysmon.FreezeProbe(programs=programs), diag_sec=diag_sec)
        await asyncio.sleep(1.3)                  # probe sempat mengambil penanda kondisi sebelum macet
        await body()
        await asyncio.sleep(0.8)
    asyncio.run(main())
    return [ln for ln in lines if "server tertahan" in ln]


def _gil_hold(sec):
    """Kode C yang memegang GIL tanpa jeda (seperti GC atau pustaka C panjang): thread lain - termasuk pengawas - berhenti."""
    t = time.perf_counter()
    sum(range(2_000_000))
    per = (time.perf_counter() - t) / 2_000_000
    sum(range(int(sec / per)))


def test_watchdog_diag_loop_only_vs_whole_process_freeze(monkeypatch):
    async def loop_only():
        time.sleep(2.0)                           # hanya event loop yang tertahan; thread lain bebas

    async def frozen():
        _gil_hold(2.2)

    a = _run_with_watchdog(loop_only, monkeypatch)
    assert a and "DIAG:" in a[0] and "PROSES BEKU" not in a[0] and "event loop menunggu kode server" in a[0], a
    b = _run_with_watchdog(frozen, monkeypatch)
    assert b and "PROSES BEKU (pengawas jalan" in b[0] and "kerja server sendiri" in b[0], b
    assert watchdog._state["last_diag"] and "PROSES BEKU" in watchdog._state["last_diag"]


def test_short_stall_has_no_diag(monkeypatch):
    async def short():
        time.sleep(0.8)
    lines = _run_with_watchdog(short, monkeypatch, diag_sec=5.0)
    assert lines and "DIAG" not in lines[0]


@posix_only
def test_watchdog_names_program_hogging_the_cpu(monkeypatch):
    hogs = []

    async def busy_pc():
        hogs.extend(subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(os.cpu_count() or 2))
        await asyncio.sleep(1.2)                 # potret program sebelum macet
        time.sleep(2.0)
    try:
        lines = _run_with_watchdog(busy_pc, monkeypatch, programs=True)
    finally:
        for h in hogs:
            h.kill()
            h.wait()
    assert lines and "CPU PC penuh oleh program lain" in lines[-1] and "tersibuk: python" in lines[-1], lines


def test_periodic_sistem_line_adds_gc_and_programs(monkeypatch):
    sysmon._state.pop("pm_log", None)
    sysmon._gc.update(max=1.7, max_gen=2)
    first = asyncio.run(sysmon._log_extras())
    assert "GC terlama 1.7 dtk" in first and sysmon._gc["max"] == 0.0
    if sys.platform.startswith("linux"):
        assert "RAM program lain:" in first and "CPU program lain" not in first      # CPU butuh dua potret
    monkeypatch.setattr(procs, "ENABLED", False)
    assert asyncio.run(sysmon._log_extras()) == ""


# ------------------------------------------------------------------------------------------- versi terlihat
def test_version_shown_in_start_bat_panel_and_log():
    v = config.VERSION
    assert f"versi {v}" in (ROOT / "start.bat").read_text(encoding="utf-8")
    main = (ROOT / "main.py").read_text(encoding="utf-8")
    assert 'v{config.VERSION} ==' in main and '[server] versi {config.VERSION}' in main
    assert v in (ROOT / "README.md").read_text(encoding="utf-8")
