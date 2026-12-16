"""Menu THINKING: ringkasan operasi terminal (terminal/ops.py, endpoint thinking/ops).

Semua hanya MEMBACA keadaan modul lain: statistik job latar server._loop, jejak permintaan http (tanpa query string / token),
jejak penulisan database (tabel + nama kunci kv, tanpa nilai), dan versi USER yang tidak memuat nama/host sumber, teks error,
kunci database, maupun info proses server (aturan terminal/privacy.py)."""
import asyncio
import collections
import json
import time

import httpx
import pytest

from terminal import api, http as H, ops, privacy, server, store


class _Resp:
    status_code = 200
    content = b"x" * 2048


async def test_loop_records_job_stats_and_keeps_running_after_error():
    calls = []

    async def _trace_job():
        calls.append(time.time())
        if len(calls) == 1:
            raise RuntimeError("gagal sekali")

    ops.JOBS.pop("trace_job", None)
    t = asyncio.create_task(server._loop(_trace_job, 0.01))
    for _ in range(200):
        await asyncio.sleep(0.01)
        if len(calls) >= 3:
            break
    t.cancel()
    with pytest.raises(asyncio.CancelledError):
        await t
    j = ops.JOBS.pop("trace_job")
    assert len(calls) >= 3, "loop harus tetap berjalan setelah exception (perilaku lama)"
    assert j["runs"] >= 2 and j["errors"] == 1 and j["err"].startswith("RuntimeError: gagal sekali")
    assert j["ms"] is not None and j["next"] and j["every"] == 0.01


def test_http_trace_hides_query_string_and_long_tokens():
    before = H.OPS["req"]
    t0 = time.perf_counter()
    H._note("https://api.example.com/v1/abcdefghijklmnopqrstuvwxyz0123456789/items?key=SECRET123&x=1", _Resp(), t0)
    H._note("https://api.example.com/v2/data/123456789012345", None, t0, exc=httpx.ConnectTimeout("boom"))
    ok, bad = list(H.RECENT)[-2:]
    assert ok["host"] == "api.example.com" and ok["path"] == "/v1/…/items" and ok["st"] == 200 and ok["kb"] == 2.0
    assert bad["path"] == "/v2/data/…" and bad["st"] == "ConnectTimeout"
    o = H.ops()
    assert o["req"] == before + 2 and o["req_min"] >= 2 and "SECRET123" not in json.dumps(o) and "key=" not in json.dumps(o)


def test_store_write_trace_records_table_and_kv_key_but_never_values(monkeypatch):
    # jejak terisolasi: tes lain di sesi yang sama juga menulis, sedangkan ringkasan "top" hanya memuat 12 tabel tersibuk
    monkeypatch.setattr(store, "WRITES", collections.deque(maxlen=160))
    monkeypatch.setattr(store, "_W_T", collections.deque(maxlen=6000))
    monkeypatch.setattr(store, "WSTATS", {"n": 0, "rows": 0, "ms": 0.0})
    store.kv_set("trace_test_key", {"rahasia": "nilai-yang-tidak-boleh-tercatat"})
    w = list(store.WRITES)[-1]
    assert (w["op"], w["table"], w["key"], w["rows"]) == ("REPLACE", "kv", "trace_test_key", 1) and w["ms"] >= 0
    s = store.writes()
    assert s["n"] == 1 and s["rows"] == 1 and s["per_min"] == 1 and "nilai-yang-tidak-boleh-tercatat" not in json.dumps(s)
    assert dict(s["top"]) == {"kv:trace_test_key": 1}
    store.execute("DELETE FROM kv WHERE k=?", ("trace_test_key",))


def test_snapshot_has_every_section_and_is_cached():
    ops._cache.update(t=0.0, v=None)
    a = ops.snapshot(max_age=60)
    for k in ("now", "jobs", "http", "writes", "stream", "news", "src_levels", "sources", "snapshots", "proc"):
        assert k in a, k
    assert {j["kind"] for j in a["jobs"]} >= {"snapshot", "newsnet", "stream", "agent"}
    assert sum(1 for j in a["jobs"] if j["kind"] == "agent") == 6
    assert ops.snapshot(max_age=60) is a                     # banyak penonton tidak menggandakan kerja
    ops._cache.update(t=0.0, v=None)


def test_user_view_drops_sources_hosts_errors_db_keys_and_process():
    d = dict(
        now=1.0,
        jobs=[dict(kind="server", name="Feed", state="error", err="ConnectTimeout: https://x.example/a"),
              dict(kind="snapshot", name="Penyegar", running=["macro/overview"], detail="1/2 siap"),
              dict(kind="stream", name="Jetstream", detail="jetstream2.us-east.bsky.network · 3 posting · 740 akun")],
        http=dict(req=3, ok=2, fail=1, pool=dict(resets=1), recent=[dict(t=1, host="api.secret.example", path="/v1/x", st=200, ms=5, kb=1.0),
                                                                    dict(t=2, host="h.example", path="/y", st="ConnectTimeout", ms=9, kb=0)]),
        writes=dict(n=2, recent=[dict(t=1, op="REPLACE", table="kv", key="feed_config_x", rows=1, ms=0.2)],
                    top=[["kv:feed_config_x", 3], ["kv:other", 2], ["news", 5]]),
        news=dict(polls=[dict(t=1, name="Secret Channel", kind="tg", host="t.me", ms=40, items=1, st="HTTP 403")],
                  running=[dict(name="Secret Feed", kind="rss", host="x.example", sec=1.0)],
                  jetstream=dict(connected=True, host="jetstream.example", accounts=742, posts=3),
                  recent=[dict(t=3, id="abc", src="Secret Bsky Account", source="Secret Bsky Account", kind="bsky", group="MKT",
                               title="Gold edges higher", lat=0.7, prio="HIGH", tier=1)]),
        src_levels=dict(ok=5, bad=1, total=6),
        sources=dict(hosts=[dict(host="api.secret.example", level="bad", err="HTTP 500")]),
        proc=dict(cpu=3.0, mb=200.0))
    assert privacy.needs("thinking/ops", b"{}")
    out = json.loads(privacy._view("thinking/ops", json.dumps(d).encode()))
    text = json.dumps(out)
    for leak in ("api.secret.example", "h.example", "x.example", "t.me", "jetstream.example", "ConnectTimeout", "HTTP 403", "HTTP 500",
                 "feed_config_x", "macro/overview", "Secret Channel", "Secret Feed", "Secret Bsky Account", '"proc"', '"sources"', '"pool"'):
        assert leak not in text, leak
    assert out["http"]["recent"] == [dict(t=1, ms=5, kb=1.0, ok=True), dict(t=2, ms=9, kb=0, ok=False)]
    kv, news = privacy.table_alias("kv"), privacy.table_alias("news")        # nama tabel asli disamarkan untuk USER
    assert out["writes"]["recent"] == [dict(t=1, op="REPLACE", table=kv, rows=1, ms=0.2)]
    assert dict(map(tuple, out["writes"]["top"])) == {kv: 5, news: 5} and kv != news and kv.startswith("Tabel data ")
    assert '"table": "kv"' not in text and all(name.startswith("Tabel data ") for name, _ in out["writes"]["top"])
    assert out["news"]["polls"] == [dict(t=1, kind="tg", ms=40, items=1, ok=False)]
    assert out["news"]["recent"] == [dict(t=3, kind="bsky", group="MKT", title="Gold edges higher", lat=0.7, prio="HIGH", tier=1)]
    assert out["news"]["jetstream"] == dict(connected=True, accounts=742, posts=3) and out["src_levels"]["bad"] == 1


def test_endpoint_access_ops_for_all_roles_but_source_status_admin_only():
    assert "thinking/ops" not in api.ADMIN_ONLY and "thinking/state" not in api.ADMIN_ONLY
    assert {"news/net", "news/net/sources"} <= api.ADMIN_ONLY


def test_thinking_ops_endpoint(client):
    r = client.get("/api/thinking/ops")
    assert r.status_code == 200
    d = r.json()
    assert isinstance(d["jobs"], list) and d["http"]["req"] >= 0 and "per_min" in d["writes"] and "clients" in d["stream"]


def test_per_kind_rows_survive_user_privacy_filter():
    # privacy.DROP membuang kunci "rss" di semua tingkat -> statistik per jenis dikirim sebagai daftar, bukan dict {"rss": ...}
    rows = ops._kind_rows({"rss": 1217, "gnews": 78, "bsky": 742},
                          {"rss": dict(n=1217, ok=239, err=2, dead=1, wait=975, polls_min=241), "tg": dict(n=23, ok=4, polls_min=4)})
    by = {r["kind"]: r for r in rows}
    assert [r["kind"] for r in rows] == ["rss", "gnews", "bsky", "tg"]
    assert by["rss"] == dict(kind="rss", n=1217, ok=239, err=2, dead=1, wait=975, polls_min=241)
    assert by["bsky"]["n"] == 742 and by["bsky"]["polls_min"] == 0 and by["tg"]["n"] == 23
    out = json.loads(privacy._view("thinking/ops", json.dumps(dict(news=dict(kinds=rows))).encode()))
    assert [r["kind"] for r in out["news"]["kinds"]] == ["rss", "gnews", "bsky", "tg"] and out["news"]["kinds"][0]["n"] == 1217
    assert ops._kind_rows(None, None) == []
