"""Server berhenti mendadak (laporan pengguna): penjaga menyalakan ulang, link Cloudflare dipertahankan, crash tercatat.

Diuji tanpa jaringan: proses anak tiruan (kode keluar tertentu), cloudflared palsu (skrip sh), faulthandler sungguhan.
"""
import asyncio
import json
import os
import pathlib
import subprocess
import sys
import textwrap
import time

import pytest

from terminal import lifecycle as L, sysmon, tunnel as T

ROOT = pathlib.Path(__file__).resolve().parent.parent
ADOPT = str(ROOT / "tests" / "fake_cloudflared_adopt.sh")
posix_only = pytest.mark.skipif(os.name == "nt", reason="cloudflared palsu berupa skrip sh")


# ------------------------------------------------------------------------------------------- arti kode keluar
def test_describe_exit_windows_and_posix_codes():
    assert "ACCESS VIOLATION" in L.describe_exit(-1073741819, nt=True)            # %ERRORLEVEL% bertanda
    assert "ACCESS VIOLATION" in L.describe_exit(3221225477, nt=True)
    assert "STACK OVERFLOW" in L.describe_exit(-1073741571, nt=True)
    assert "RAM" in L.describe_exit(0xC0000017, nt=True)
    assert "Task Manager" in L.describe_exit(1, nt=True)
    assert "OOM" in L.describe_exit(-9, nt=False) and "SIGSEGV" in L.describe_exit(-11, nt=False)
    assert "SIGSEGV" in L.describe_exit(139, nt=False)                              # 128 + 11 dari shell
    assert L.describe_exit(L.EXIT_RESTART).startswith("restart terencana")
    assert L.describe_exit(None) == "tidak diketahui"


# ------------------------------------------------------------------------------------------- penjaga
def _child(tmp_path, body):
    """Skrip anak: menulis env yang diterimanya ke berkas lalu keluar sesuai urutan kode di codes.json."""
    script = tmp_path / "child.py"
    script.write_text(textwrap.dedent(f"""
        import json, os, sys, pathlib
        state = pathlib.Path({str(tmp_path)!r})
        runs = json.loads((state / "runs.json").read_text()) if (state / "runs.json").exists() else []
        runs.append({{k: os.environ.get(k) for k in ("TERMINAL_SUPERVISED", "TERMINAL_LAST_EXIT", "TERMINAL_RESTARTS", "TERMINAL_LAST_RESTART_TS")}})
        (state / "runs.json").write_text(json.dumps(runs))
        codes = {body!r}
        os._exit(codes[min(len(runs), len(codes)) - 1])
    """))
    return [sys.executable, str(script)]


def test_supervisor_restarts_after_crash_and_stops_on_user_exit(tmp_path):
    log = tmp_path / "server.log"
    waits = []
    code = L.supervise(_child(tmp_path, [1, 70, 0]), logfile=str(log), sleep=lambda s: waits.append(s) or False)
    assert code == 0
    runs = json.loads((tmp_path / "runs.json").read_text())
    assert len(runs) == 3 and all(r["TERMINAL_SUPERVISED"] == "1" for r in runs)
    assert runs[0]["TERMINAL_LAST_EXIT"] is None and runs[1]["TERMINAL_LAST_EXIT"] == "1" and runs[2]["TERMINAL_LAST_EXIT"] == "70"
    assert [r["TERMINAL_RESTARTS"] for r in runs] == ["0", "1", "2"]
    text = log.read_text(encoding="utf-8")
    assert text.count("BERHENTI MENDADAK") == 2 and "restart ke-2" in text and "Task Manager" in text
    assert waits[0] == 10                                       # mati cepat berulang -> jeda bertambah
    assert waits[1] >= 10


def test_supervisor_does_not_restart_config_error(tmp_path):
    assert L.supervise(_child(tmp_path, [2]), logfile=str(tmp_path / "s.log"), sleep=lambda s: False) == 2
    assert len(json.loads((tmp_path / "runs.json").read_text())) == 1


def test_supervisor_planned_restart_is_quick_and_rate_limited(tmp_path):
    waits = []
    assert L.supervise(_child(tmp_path, [75, 0]), logfile=str(tmp_path / "s.log"), sleep=lambda s: waits.append(s) or False) == 0
    runs = json.loads((tmp_path / "runs.json").read_text())
    assert waits == [2] and runs[1]["TERMINAL_LAST_EXIT"] == "75"
    assert float(runs[1]["TERMINAL_LAST_RESTART_TS"]) > time.time() - 60      # penjaga RAM: tahu kapan restart terakhir


def test_supervisor_ctrl_c_during_countdown_cancels(tmp_path):
    assert L.supervise(_child(tmp_path, [1, 0]), logfile=str(tmp_path / "s.log"), sleep=lambda s: True) == 0
    assert len(json.loads((tmp_path / "runs.json").read_text())) == 1


# ------------------------------------------------------------------------------------------- penanda sesi
def test_runfile_reports_previous_abrupt_stop(tmp_path):
    f = tmp_path / "run.json"
    a = L.RunFile(f)
    a.start(restarts=0)
    a.beat(mem=dict(proc_mb=2100.0, avail_mb=180.0, total_mb=4096.0, commit_pct=97.0, cpu_sys=99.0))
    # proses mati di sini (tanpa finish)
    prev = L.RunFile(f).previous()
    rep = L.previous_report(prev, "-1073741819")
    assert "MENDADAK" in rep and "ACCESS VIOLATION" in rep and "RAM server 2100 MB" in rep and "bebas 180/4096 MB" in rep
    b = L.RunFile(f)
    b.start()
    b.finish(reason="dihentikan pengguna", code=0)
    assert L.previous_report(L.RunFile(f).previous()) is None
    assert L.previous_report(None) is None


# ------------------------------------------------------------------------------------------- catatan crash
def test_native_crash_writes_all_thread_stacks_to_crash_log(tmp_path):
    crash = tmp_path / "crash.log"
    code = textwrap.dedent(f"""
        import sys, threading, time, faulthandler
        sys.path.insert(0, {str(ROOT)!r})
        from terminal import lifecycle
        assert lifecycle.enable_crash_log({str(crash)!r})
        threading.Thread(target=time.sleep, args=(30,), name="io_7", daemon=True).start()
        time.sleep(0.2)
        faulthandler._sigsegv()
    """)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60)
    assert p.returncode != 0
    text = crash.read_text(encoding="utf-8", errors="replace")
    assert "sesi server mulai" in text and "Fatal Python error" in text
    assert text.count("Thread 0x") >= 2 or text.count("Current thread") >= 1


def test_stall_dumper_records_who_blocks_the_loop(tmp_path):
    crash = tmp_path / "crash.log"
    code = textwrap.dedent(f"""
        import asyncio, sys, time
        sys.path.insert(0, {str(ROOT)!r})
        from terminal import lifecycle
        lifecycle.enable_crash_log({str(crash)!r})

        def blocking_parser():
            time.sleep(2.0)            # kerja sinkron yang menahan event loop

        async def main():
            t = asyncio.create_task(lifecycle.stall_dumper(after=0.6, every=0.1))
            await asyncio.sleep(0.3)
            blocking_parser()
            await asyncio.sleep(0.2)
            t.cancel()
        asyncio.run(main())
        lifecycle.close_crash_log("selesai")
    """)
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)
    text = crash.read_text(encoding="utf-8")
    assert "Timeout (0:00:00" in text and "blocking_parser" in text and "sesi server berakhir" in text


# ------------------------------------------------------------------------------------------- penjaga RAM
def test_memory_guard_needs_sustained_pressure_and_uptime(monkeypatch):
    monkeypatch.setattr(sysmon, "MEM_LIMIT_MB", 1000.0)
    monkeypatch.setitem(sysmon._state, "over", 0)
    monkeypatch.setitem(sysmon._state, "restart_ts", 0.0)
    big = dict(private_mb=1500.0, total_mb=8000.0, avail_mb=3000.0, commit_pct=60.0)
    assert sysmon.decide(big, uptime=3600) == "clean"          # 1x: belum
    assert sysmon.decide(big, uptime=3600) == "clean"          # 2x: belum
    v = sysmon.decide(big, uptime=3600)
    assert v.startswith("restart:") and "1500 MB" in v
    sysmon._state["over"] = 0
    for _ in range(5):
        assert not (sysmon.decide(big, uptime=60) or "").startswith("restart")   # baru start: tidak restart
    sysmon._state.update(over=0, restart_ts=time.time())
    for _ in range(5):
        assert not (sysmon.decide(big, uptime=9999) or "").startswith("restart")  # baru saja restart terencana
    sysmon._state["restart_ts"] = 0.0
    ok = dict(private_mb=400.0, total_mb=8000.0, avail_mb=5000.0, commit_pct=40.0)
    assert sysmon.decide(ok, uptime=9999) is None and sysmon._state["over"] == 0
    hog = dict(private_mb=900.0, total_mb=2048.0, avail_mb=60.0, commit_pct=98.0)          # di bawah batas, tapi PC penuh
    sysmon._state["over"] = 2
    assert sysmon.decide(hog, uptime=9999).startswith("restart:memori virtual")


def test_sysmon_snapshot_and_panel_line():
    s = sysmon.snapshot()
    assert s["threads"] >= 1
    if sys.platform.startswith("linux"):
        assert s["proc_mb"] > 5 and s["total_mb"] > 100 and "handles" in s
    line = sysmon.panel_line(s)
    assert "thread" in line and len(line) < 120
    assert "HAMPIR" in sysmon.panel_line(dict(total_mb=4096, avail_mb=100, threads=9))
    assert sysmon.summary(s).startswith("[sistem]")


# ------------------------------------------------------------------------------------------- link tetap setelah restart
async def _until(cond, n=200, dt=0.05):
    for _ in range(n):
        if cond():
            return True
        await asyncio.sleep(dt)
    return False


def _sup(tmp_path, port=1, **kw):
    return T.Supervisor(port, log=kw.pop("log", lambda m: None), check_every=0.05, down_window=0.4,
                        state_file=tmp_path / "tunnel.json", log_dir=tmp_path, **kw)


@pytest.fixture()
def fake_cf(monkeypatch):
    from terminal import config
    monkeypatch.setattr(config, "CLOUDFLARED_PATH", ADOPT)
    monkeypatch.setattr(config, "PUBLIC_URL", "")
    dead = set()

    async def fake_probe(url, timeout=12.0, client=None):
        return (False, 530, "error 1033 (tunnel tidak tersambung ke Cloudflare)") if url in dead else (True, 200, "ok")

    async def local_ok(port, timeout=5.0):
        return True
    monkeypatch.setattr(T, "probe", fake_probe)
    monkeypatch.setattr(T, "probe_local", local_ok)
    return dead


@posix_only
@pytest.mark.asyncio
async def test_restarted_server_adopts_running_tunnel_and_keeps_link(tmp_path, fake_cf):
    a = _sup(tmp_path)
    ta = asyncio.create_task(a.run())
    assert await _until(lambda: a.status["state"] == "active")
    url, pid = a.status["url"], a.tunnel.pid
    assert json.loads((tmp_path / "tunnel.json").read_text())["url"] == url
    a.keep_on_exit = True                                  # server crash / restart terencana
    ta.cancel()
    await asyncio.gather(ta, return_exceptions=True)
    assert T.pid_alive(pid) and (tmp_path / "tunnel.json").exists()

    logs = []
    b = _sup(tmp_path, log=logs.append)
    tb = asyncio.create_task(b.run())
    try:
        assert await _until(lambda: b.status["state"] == "active")
        assert b.status["url"] == url and b.tunnel.pid == pid and b.status["adopted"]
        assert b.status["restarts"] == 0 and b.status["connections"] >= 1 and b.status["edge"] == "sin01"
        assert any("diambil alih" in m for m in logs) and any("TIDAK berganti" in m for m in logs)
    finally:
        tb.cancel()                                        # Ctrl+C pengguna: cloudflared ikut dihentikan
        await asyncio.gather(tb, return_exceptions=True)
    assert await _until(lambda: not T.pid_alive(pid), n=100)
    assert not (tmp_path / "tunnel.json").exists()


@posix_only
@pytest.mark.asyncio
async def test_adopted_tunnel_that_no_longer_works_is_replaced(tmp_path, fake_cf):
    a = _sup(tmp_path)
    ta = asyncio.create_task(a.run())
    assert await _until(lambda: a.status["state"] == "active")
    old_url, old_pid = a.status["url"], a.tunnel.pid
    a.keep_on_exit = True
    ta.cancel()
    await asyncio.gather(ta, return_exceptions=True)
    fake_cf.add(old_url)                                   # link lama sudah mati di edge (530 / error 1033)
    b = _sup(tmp_path)
    b.verify_window = 0.3
    tb = asyncio.create_task(b.run())
    try:
        assert await _until(lambda: b.status["state"] == "active" and b.status["url"] not in (None, old_url), n=400)
        assert not b.status["adopted"]
        assert await _until(lambda: not T.pid_alive(old_pid), n=100)
        assert json.loads((tmp_path / "tunnel.json").read_text())["url"] == b.status["url"]
    finally:
        tb.cancel()
        await asyncio.gather(tb, return_exceptions=True)


@posix_only
@pytest.mark.asyncio
async def test_stale_or_foreign_tunnel_state_is_not_adopted(tmp_path, fake_cf):
    # PID yang sudah mati / dipakai program lain (bukan cloudflared) tidak boleh diambil alih maupun dihentikan
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        (tmp_path / "tunnel.json").write_text(json.dumps(dict(pid=other.pid, url="https://old-one.trycloudflare.com", port=1)))
        b = _sup(tmp_path)
        tb = asyncio.create_task(b.run())
        try:
            assert await _until(lambda: b.status["state"] == "active")
            assert b.status["url"] != "https://old-one.trycloudflare.com" and not b.status["adopted"]
            assert other.poll() is None                    # program lain tidak disentuh
        finally:
            tb.cancel()
            await asyncio.gather(tb, return_exceptions=True)
    finally:
        other.kill()
        other.wait()


@posix_only
@pytest.mark.asyncio
async def test_tunnel_for_other_port_is_stopped_not_adopted(tmp_path, fake_cf):
    a = _sup(tmp_path, port=1)
    ta = asyncio.create_task(a.run())
    assert await _until(lambda: a.status["state"] == "active")
    pid = a.tunnel.pid
    a.keep_on_exit = True
    ta.cancel()
    await asyncio.gather(ta, return_exceptions=True)
    b = _sup(tmp_path, port=2)                             # PORT di .env diubah: tunnel lama tidak berguna
    tb = asyncio.create_task(b.run())
    try:
        assert await _until(lambda: b.status["state"] == "active")
        assert not b.status["adopted"] and await _until(lambda: not T.pid_alive(pid), n=100)
    finally:
        tb.cancel()
        await asyncio.gather(tb, return_exceptions=True)


@posix_only
def test_cloudflared_survives_server_crash(tmp_path):
    """Server mati mendadak (os._exit, seperti crash native): cloudflared tetap hidup dan tercatat di tunnel.json."""
    code = textwrap.dedent(f"""
        import asyncio, os, sys
        sys.path.insert(0, {str(ROOT)!r})
        from terminal import config, tunnel as T
        config.CLOUDFLARED_PATH = {ADOPT!r}
        config.PUBLIC_URL = ""
        async def ok(*a, **k):
            return True, 200, "ok"
        T.probe = ok
        async def main():
            s = T.Supervisor(1, log=lambda m: None, check_every=0.05, state_file={str(tmp_path / 'tunnel.json')!r}, log_dir={str(tmp_path)!r})
            asyncio.create_task(s.run())
            for _ in range(200):
                if s.status["state"] == "active":
                    break
                await asyncio.sleep(0.05)
            print(s.tunnel.pid, flush=True)
            os._exit(1)
        asyncio.run(main())
    """)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    pid = int(p.stdout.strip().splitlines()[-1])
    try:
        time.sleep(0.5)
        assert T.pid_alive(pid) and T.is_cloudflared(pid)
        info = json.loads((tmp_path / "tunnel.json").read_text())
        assert info["pid"] == pid and info["url"].startswith("https://fake-")
    finally:
        T.pid_kill(pid)
    assert not T.pid_alive(pid)


@posix_only
def test_window_close_stops_recorded_cloudflared_only(tmp_path):
    """Jendela ditutup (X): cloudflared yang tercatat di tunnel.json dihentikan; PID milik program lain tidak disentuh."""
    state = tmp_path / "tunnel.json"
    cf = subprocess.Popen([ADOPT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        time.sleep(0.3)
        state.write_text(json.dumps(dict(pid=cf.pid, url="https://fake-1.trycloudflare.com", port=1)))
        assert L.stop_recorded_tunnel(state) is True
        cf.wait(timeout=10)
        assert not state.exists()
        state.write_text(json.dumps(dict(pid=other.pid, url="https://fake-2.trycloudflare.com", port=1)))
        assert L.stop_recorded_tunnel(state) is False and other.poll() is None and not state.exists()
        assert L.stop_recorded_tunnel(state) is False                     # tanpa catatan: tidak terjadi apa-apa
    finally:
        for p in (cf, other):
            if p.poll() is None:
                p.kill()
                p.wait()
    assert L.on_console_close(lambda: None) is (os.name == "nt")            # handler jendela hanya di Windows


def test_supervisor_switch_from_environment_or_dotenv(tmp_path):
    assert L.supervisor_wanted(str(tmp_path), environ={}) is True                         # bawaan: penjaga aktif
    (tmp_path / ".env").write_text("PORT=8787\nTERMINAL_SUPERVISOR=0   # tanpa penjaga\n")
    assert L.supervisor_wanted(str(tmp_path), environ={}) is False                        # .env dibaca sebelum config
    assert L.supervisor_wanted(str(tmp_path), environ={"TERMINAL_SUPERVISOR": "1"}) is True
    (tmp_path / ".env").write_text('TERMINAL_SUPERVISOR="1"\n')
    assert L.supervisor_wanted(str(tmp_path), environ={}) is True


# ------------------------------------------------------------------------------------------- Ctrl+C dua kali
def test_double_ctrl_c_needed_to_stop(monkeypatch):
    import main
    said = []

    class Loop:
        def call_soon_threadsafe(self, fn, *a):
            said.append(a[0] if a else "")

    class Srv:
        should_exit = force_exit = False
    srv = Srv()
    monkeypatch.setattr(main, "STOP", dict(reason=None, detail=None, srv=srv, loop=Loop(), first_int=0.0, double=True))
    main._on_sigint(2, None)
    assert not srv.should_exit and "SEKALI LAGI" in said[-1]          # salah tekan saat menyalin link: server tetap hidup
    main._on_sigint(2, None)
    assert srv.should_exit and main.STOP["reason"] == "user" and main.STOP["detail"] == "Ctrl+C"
    main._on_sigint(2, None)
    assert srv.force_exit
    srv2 = Srv()
    monkeypatch.setattr(main, "STOP", dict(reason=None, detail=None, srv=srv2, loop=Loop(), first_int=0.0, double=False))
    main._on_sigint(2, None)                                           # tanpa panel (log dialihkan): sekali cukup
    assert srv2.should_exit
    srv3 = Srv()
    monkeypatch.setattr(main, "STOP", dict(reason=None, detail=None, srv=srv3, loop=Loop(), first_int=0.0, double=True))
    main.request_restart("RAM server 3000 MB melewati batas")
    assert srv3.should_exit and main.STOP["reason"] == "restart"


def test_uvicorn_does_not_take_over_ctrl_c():
    import signal
    import uvicorn
    import main
    from terminal import server
    srv = main.TerminalServer(uvicorn.Config(server.app))
    prev = signal.signal(signal.SIGINT, main._on_sigint)
    try:
        with srv.capture_signals():
            assert signal.getsignal(signal.SIGINT) is main._on_sigint
            assert signal.getsignal(signal.SIGTERM) == srv._on_term
        assert signal.getsignal(signal.SIGTERM) != srv._on_term
    finally:
        signal.signal(signal.SIGINT, prev)
