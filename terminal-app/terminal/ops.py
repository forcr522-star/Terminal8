"""Status operasional terminal untuk menu THINKING: job latar, arus data (permintaan ke sumber), pencatatan (tulis database),
sumber, klien, dan proses. Hanya MEMBACA keadaan modul lain - tidak mengubah perilaku apa pun.

Job latar `server._loop` mencatat sendiri jadwalnya di sini (job_wait / job_start / job_end)."""
import time

JOBS = {}
LABELS = {"news_job": "Feed berita bawaan (RSS penerbit & lembaga)", "news_fast_job": "Feed cepat (Bloomberg, FinancialJuice)",
          "prune_job": "Pangkas database lama", "retail_job": "Sentimen retail (Myfxbook)", "llm_job": "AI lokal: ringkasan katalis"}
# Nama tampilan untuk USER (privacy.py): nama yang menyebut penyedia feed / teknologi internal diganti nama umum (tidak dihapus).
USER_NAMES = {"Feed cepat (Bloomberg, FinancialJuice)": "Feed cepat (akun pilihan)", "Sentimen retail (Myfxbook)": "Sentimen retail",
              "Penyegar snapshot menu (semua endpoint)": "Penyegar data menu", "Bluesky Jetstream (push WebSocket)": "Aliran push Bluesky"}
# Job latar tanpa label (nama fungsi kode) -> nama umum untuk USER di PETA SISTEM; job baru tanpa entri -> "Job latar NN".
USER_JOBS = {"notify.run": "Pengirim notifikasi push", "notify_watch.run": "Pemicu notifikasi", "notify_watch.release_loop": "Jam rilis data ekonomi",
             "bsky_stream.run": "Aliran push Bluesky", "social.run": "Feed sosial pilihan", "newsnet.run": "Jaringan sumber berita",
             "xfeed.run": "Feed tambahan (opsional)", "retail_import": "Impor sentimen retail", "chart_import": "Impor data chart",
             "ais.run": "Pelacak kapal (AIS)", "llm_boot": "Persiapan AI lokal", "snapshots.refresher": "Penyegar data menu",
             "runner.analysis_loop": "Analisa sinyal 24 jam", "runner.tracker_loop": "Pemantau order sinyal",
             "board.warm_loop": "Persiapan chart sinyal", "engine.manager.run": "Pengumpul trade & candle", "alerts.run": "Notifikasi likuiditas"}


def _job(name, every):
    return JOBS.setdefault(name, dict(name=name, label=LABELS.get(name, name), every=every, runs=0, errors=0, last=None, ms=None,
                                      running=False, next=None, err=None))


def job_wait(name, every, first):
    _job(name, every)["next"] = time.time() + first


def job_start(name, every):
    j = _job(name, every)
    j.update(running=True, last=time.time())
    return j


def job_end(j, exc=None):
    now = time.time()
    j["runs"] += 1
    j["ms"] = int((now - (j["last"] or now)) * 1000)
    j["running"] = False
    j["next"] = now + j["every"]
    if exc is not None:
        j["errors"] += 1
        j["err"] = f"{type(exc).__name__}: {exc}"[:160]


_cache = {"t": 0.0, "v": None}
_cpu_prev = {"p": None, "w": None}


def _cpu_self():
    """CPU proses server (% dari semua core) sejak ringkasan sebelumnya - pengukur milik modul ini sendiri."""
    import os
    p, w = time.process_time(), time.monotonic()
    out = None
    if _cpu_prev["w"] is not None and w > _cpu_prev["w"]:
        out = max(0.0, 100.0 * (p - _cpu_prev["p"]) / ((w - _cpu_prev["w"]) * (os.cpu_count() or 1)))
    _cpu_prev.update(p=p, w=w)
    return out


def _kind_rows(by_kind, stats):
    """Statistik per jenis sumber berita sebagai DAFTAR [{kind, n, ok, err, dead, wait, polls_min}], bukan dict berkunci nama jenis:
    filter privasi (privacy.DROP) membuang kunci "rss" di semua tingkat, jadi dict {"rss": ...} akan hilang di versi USER."""
    by_kind, stats = by_kind or {}, stats or {}
    rows = []
    for k in list(by_kind) + [k for k in stats if k not in by_kind]:
        x = stats.get(k) or {}
        rows.append(dict(kind=k, n=by_kind.get(k, x.get("n", 0)), ok=x.get("ok", 0), err=x.get("err", 0), dead=x.get("dead", 0),
                         wait=x.get("wait", 0), polls_min=x.get("polls_min", 0)))
    return rows


def snapshot(max_age=1.0):
    """Satu ringkasan untuk menu THINKING (di-cache max_age dtk: banyak penonton tidak menggandakan kerja)."""
    now = time.time()
    if _cache["v"] is not None and now - _cache["t"] < max_age:
        return _cache["v"]
    v = _build(now)
    _cache.update(t=now, v=v)
    return v


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _build(now):
    from . import http as H, store, stream, health, snapshots as S, sysmon
    from .providers import newsnet, bsky_stream, news
    from .agents import bus
    jobs = []
    for j in JOBS.values():
        jobs.append(dict(kind="server", name=j["label"], state="berjalan" if j["running"] else ("error" if j["err"] and j["errors"] and
                    j["runs"] and j["errors"] == j["runs"] else "menunggu"), every=j["every"], runs=j["runs"], last=j["last"], ms=j["ms"],
                    next=j["next"], err=j["err"]))
    snap = _safe(lambda: S.summary(), {}) or {}
    busy = sorted(list(getattr(S, "_inflight", {}).keys()))[:10]
    jobs.append(dict(kind="snapshot", name="Penyegar snapshot menu (semua endpoint)", state="berjalan" if busy else "menunggu",
                     detail=f"{snap.get('ready', 0)}/{snap.get('planned', 0)} siap · {snap.get('failing', 0)} gagal",
                     running=[str(k)[:60] for k in busy]))
    net = _safe(lambda: newsnet.ops(), {}) or {}
    nsum = _safe(lambda: newsnet.summary(recent=24), {}) or {}
    jobs.append(dict(kind="newsnet", name="Jaringan sumber berita (penjadwal adaptif)", state="berjalan" if net.get("inflight") else
                     ("menunggu" if nsum.get("running") else "mati"), detail=f"{net.get('inflight', 0)}/{net.get('workers', 0)} pekerja · "
                     f"{nsum.get('polls_min', 0)} cek/mnt", running=[f"{r['name']} ({r['kind']}, {r['sec']} dtk)" for r in net.get("running", [])]))
    js = _safe(lambda: bsky_stream.status(), {}) or {}
    jobs.append(dict(kind="stream", name="Bluesky Jetstream (push WebSocket)", state="tersambung" if js.get("connected") else "putus",
                     detail=f"{js.get('host') or '—'} · {js.get('posts', 0)} posting · {len(js.get('accounts') or {})} akun"))
    st = _safe(lambda: bus.state(), {}) or {}
    for aid, a in (st.get("agents") or {}).items():
        jobs.append(dict(kind="agent", name=f"Agent {a.get('name', aid)}", state=a.get("status") or "off", detail=a.get("activity") or "",
                         task=a.get("task"), last=a.get("updated")))
    procs = dict(_safe(lambda: sysmon._state.get("last"), None) or {})
    if not procs:                                   # pemantau sistem belum berjalan: ukur ringan sendiri (tanpa mengganggu sysmon)
        procs.update(_safe(sysmon._proc, {}) or {})
        procs.update(_safe(sysmon._system, {}) or {})
        procs["cpu_proc"] = _cpu_self()
    hs = _safe(lambda: health.snapshot(), {}) or {}
    hosts = hs.get("hosts") or []
    levels = {}
    for x in hosts:
        levels[x.get("level") or "?"] = levels.get(x.get("level") or "?", 0) + 1
    order = {"bad": 0, "retry": 1, "covered": 2, "optional": 3, "ok": 4}
    top = sorted(hosts, key=lambda x: (order.get(x.get("level"), 3), -(x.get("fail") or 0)))[:24]
    return dict(
        now=now,
        jobs=jobs,
        http=_safe(lambda: H.ops(), {}),
        writes=_safe(lambda: store.writes(), {}),
        stream=_safe(lambda: stream.status(), {}),
        news=dict(items=len(getattr(news, "_items", {}) or {}), net_total=nsum.get("total"), kinds=_kind_rows(nsum.get("by_kind"), net.get("kinds")),
                  net_health=nsum.get("health"), polls_min=nsum.get("polls_min"), new_min=nsum.get("new_min"), lat=nsum.get("lat"),
                  backlog=nsum.get("backlog"), recent=(nsum.get("recent") or [])[-24:], polls=net.get("recent", []),
                  running=net.get("running") or [], inflight=net.get("inflight"), workers=net.get("workers"),
                  jetstream=nsum.get("jetstream") or {}),
        src_levels=dict(levels, total=len(hosts)),           # jumlah per tingkat (semua peran); rincian host di "sources" (admin)
        sources=dict(levels=levels, total=len(hosts), bad=hs.get("bad"), hosts=[dict(host=x.get("host"), level=x.get("level"),
                     fail=x.get("fail"), ok=x.get("ok"), via=x.get("via"), err=(x.get("error") or x.get("local_error") or "")[:90])
                     for x in top]),
        snapshots=dict(planned=snap.get("planned"), ready=snap.get("ready"), failing=snap.get("failing"), stored=snap.get("stored"),
                       mb=round((snap.get("bytes") or 0) / 1048576, 2), inflight=snap.get("inflight")),
        proc=dict(cpu=procs.get("cpu_proc"), cpu_sys=procs.get("cpu_sys"), mb=procs.get("proc_mb"), ram_pct=procs.get("load_pct"),
                  threads=procs.get("threads"), cache=procs.get("cache")),
    )
