"""PETA SISTEM (menu THINKING): graf nyata dari kode (terminal/topology.py), arus per sumber / host / endpoint / tabel, dan
saringan peran USER. Tanpa internet: arus diisi langsung ke jejak modul (newsnet.FLOW, http.RECENT, snapshots.COMPUTED, ...)."""
import asyncio
import collections
import json
import time

import pytest

from terminal import api, http as H, privacy, snapshots as S, store, stream, topology as TP
from terminal.providers import newsnet as N
from test_newsnet import Fake, by_name, net, rss  # noqa: F401  (fixture jaringan uji kecil)


@pytest.fixture(scope="module")
def g():
    TP._G.update(v=None, at=0.0, key=None)
    return TP.graph(force=True)


def _ids(g):
    return {n["id"]: i for i, n in enumerate(g["nodes"])}


def _has(g, a, b, typ=None):
    ix = _ids(g)
    if a not in ix or b not in ix:
        return False
    return any(e[0] == ix[a] and e[1] == ix[b] and (typ is None or e[2] == typ) for e in g["edges"])


# ------------------------------------------------------------------------------------------------ graf dari kode
def test_graph_is_read_from_real_code_and_catalog(g):
    st = g["stats"]
    assert st["nodes"] == len(g["nodes"]) and st["edges"] == len(g["edges"])
    assert st["sources"] >= 2000 and st["modules"] >= 80 and st["endpoints"] >= 80 and st["views"] >= 20 and st["hosts"] >= 60
    assert st["tables"] >= 8 and st["jobs"] >= 10 and st["stages"] >= 25 and st["agents"] == 6 and st["edges"] >= 700
    ix = _ids(g)
    for nid in ("ep:ticker", "ep:thinking/ops", "ep:thinking/graph", "ep:thinking/flow", "m:providers.yahoo", "m:providers.news",
                "h:query1.finance.yahoo.com", "v:v_think", "v:core", "t:news", "t:kv", "t:snapshots", "job:news_job", "ag:news",
                "nn.get", "nn.parse", "h.fetch", "sn.serve", "user", "hub:rss", "hub:bsky"):
        assert nid in ix, nid
    # semua endpoint registri tergambar, semua sisi merujuk simpul yang ada, tidak ada simpul yatim
    assert {n["id"][3:] for n in g["nodes"] if n["k"] == "ep"} == set(S.ENDPOINTS)
    deg = collections.Counter()
    for e in g["edges"]:
        assert 0 <= e[0] < len(g["nodes"]) and 0 <= e[1] < len(g["nodes"]) and e[0] != e[1]
        deg[e[0]] += 1
        deg[e[1]] += 1
    assert not [n["id"] for i, n in enumerate(g["nodes"]) if not deg[i]]
    clusters = {c["id"] for c in g["clusters"]}
    assert all(n["c"] in clusters for n in g["nodes"])


def test_edges_follow_real_calls_imports_and_ui_usage(g):
    assert _has(g, "h:query1.finance.yahoo.com", "m:providers.yahoo", "net")      # URL di kode modul -> host -> modul
    assert _has(g, "m:providers.yahoo", "ep:ticker", "call")                     # ticker() -> _quotes_for() -> yahoo.quotes (AST)
    assert _has(g, "m:providers.news", "ep:ticker", "call")                      # news.ticker_alert()
    assert _has(g, "ep:thinking/ops", "v:v_think", "use")                       # v_think.js: T.api('thinking/ops')
    assert _has(g, "ep:dashboard", "v:v_dashboard", "use") and _has(g, "v:v_dashboard", "user", "ui")
    assert _has(g, "h.cache", "m:providers.yahoo", "imp")                        # yahoo memakai lapisan http
    assert _has(g, "m:providers.news", "m:stream", "sink")                       # news.ingest -> stream.publish
    assert _has(g, "m:stream", "v:core") and _has(g, "v:core", "user")
    assert _has(g, "job:news_job", "m:providers.news", "job")
    assert [e[3] for e in g["edges"] if e[0] == _ids(g)["job:news_job"]][0] == 15     # interval job = jeda (tanda //)
    assert _has(g, "m:providers.news", "t:news", "rw")                          # INSERT INTO news di kode modul
    assert _has(g, "m:providers.news", "ag:news", "read")                        # agents/run.py _news() membaca feed berita
    for a, b in TP.AGENT_CABLES:                                                  # kabel lama peta agent tetap ada
        assert _has(g, "m:server" if a == "server" else "ag:" + a, "ag:" + b, "cable"), (a, b)
    for a, b, *_ in TP.PIPE:                                                      # alur tahap pipeline lengkap
        assert _has(g, a, b, "pipe"), (a, b)


def test_sources_are_every_catalog_entry_in_catalog_order(g):
    src = g["src"]
    assert src["n"] == len(N._SRC) + len(N._BSKY) == len(src["k"]) == len(src["g"]) == len(src["t"]) == len(src["name"])
    assert sum(k["n"] for k in src["kinds"]) == src["n"]
    kinds = [k["k"] for k in src["kinds"]]
    assert kinds[:5] == ["rss", "gnews", "bing", "tg", "bsky"]
    order = [s.id for s in N._SRC.values()] + ["bsky:" + b["d"] for b in N._BSKY]
    assert TP.maps()["sid"] == {sid: i for i, sid in enumerate(order)}
    first = next(iter(N._SRC.values()))
    assert src["name"][0] == first.name and kinds[src["k"][0]] == first.kind


def test_routes_only_use_existing_nodes(g):
    ix = _ids(g)
    assert all(x in ix for r in g["routes"].values() for x in r)
    assert g["routes"]["p0"][0] == "nn.run" and g["routes"]["p0"][-1] == "user" and "nn.parse" in g["routes"]["p0"]
    assert g["routes"]["p2"][-2:] == ["nn.304", "nn.adapt"]


def test_rebuild_is_cached_until_catalog_or_observed_hosts_change(g, monkeypatch):
    assert TP.graph() is g and not TP.stale()
    monkeypatch.setattr(H, "SEEN_PAIRS", set(H.SEEN_PAIRS) | {("api.newhost.example", "providers.yahoo")})
    assert not TP.stale(now=TP._G["at"] + 5)                         # berubah, tapi belum MIN_AGE
    assert TP.stale(now=TP._G["at"] + TP.MIN_AGE + 1)
    g2 = TP.graph(force=True)
    assert "h:api.newhost.example" in _ids(g2) and _has(g2, "h:api.newhost.example", "m:providers.yahoo", "net")
    monkeypatch.setattr(H, "SEEN_PAIRS", set(H.SEEN_PAIRS) - {("api.newhost.example", "providers.yahoo")})
    TP.graph(force=True)


# ------------------------------------------------------------------------------------------------ jejak arus (hook pasif)
class _Resp:
    status_code = 200
    content = b"x" * 512


def test_http_note_records_requesting_module_and_pair():
    ns = {"__name__": "terminal.providers.yahoo", "H": H, "R": _Resp, "time": time}
    exec("def go():\n    H._note('https://query1.finance.yahoo.com/v7/q?x=1', R(), time.perf_counter())", ns)
    ns["go"]()
    r = list(H.RECENT)[-1]
    assert r["host"] == "query1.finance.yahoo.com" and r["mod"] == "providers.yahoo"
    assert ("query1.finance.yahoo.com", "providers.yahoo") in H.SEEN_PAIRS


def test_store_write_records_writer_module(monkeypatch):
    monkeypatch.setattr(store, "WRITES", collections.deque(maxlen=160))
    ns = {"__name__": "terminal.providers.news", "store": store}
    exec("def go():\n    store.kv_set('topology_test_key', 1)", ns)
    ns["go"]()
    w = list(store.WRITES)[-1]
    assert (w["table"], w["mod"]) == ("kv", "providers.news")
    store.execute("DELETE FROM kv WHERE k=?", ("topology_test_key",))


async def test_snapshot_compute_is_logged_ok_and_failed(monkeypatch):
    monkeypatch.setattr(S, "COMPUTED", collections.deque(maxlen=600))     # bersih: tes lain bisa sudah memenuhi deque (maks 600)
    ep = S.ENDPOINTS["thinking/ops"]
    await S._compute(ep, {}, False)
    assert len(S.COMPUTED) == 1
    t, path, ok, ms = S.COMPUTED[-1]
    assert path == "thinking/ops" and ok is True and ms >= 0

    class Boom:
        path, fn = "x/boom", None

        @staticmethod
        async def fn():
            raise RuntimeError("gagal")
    with pytest.raises(RuntimeError):
        await S._compute(Boom, {}, False)
    assert S.COMPUTED[-1][1:3] == ("x/boom", False)


async def test_scheduled_poll_outcomes_are_logged_per_source(net, monkeypatch):
    monkeypatch.setattr(N, "FLOW", collections.deque(maxlen=4000))
    s = by_name("Wire Fast")
    now = time.time()
    body = rss([("Gold edges higher as dollar slips ahead of US data", now - 5)])
    seq = iter([(200, {"etag": '"a"'}, body), (304, {}, b""), (500, {}, b""), (429, {"retry-after": "60"}, b"")])
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: next(seq)))
    sem = asyncio.Semaphore(4)
    for _ in range(4):
        await sem.acquire()
        await N._job(s, sem)
    codes = [(sid, code, n) for _t, sid, code, n, _ms in N.FLOW]
    assert codes == [(s.id, 0, 1), (s.id, 2, 0), (s.id, 4, 0), (s.id, 5, 0)]
    s2 = by_name("Central Bank X")                     # host lain (a.example sedang ditahan 429 di atas - benar ikut menunggu)
    monkeypatch.setattr(N, "http_get", Fake(lambda u, h: (200, {}, rss([("x" * 30, now - 99999)]))))   # basi -> diparse, 0 baru
    await sem.acquire()
    await N._job(s2, sem)
    assert N.FLOW[-1][1:4] == (s2.id, 1, 0)
    it = dict(id="bsky-test-1", ts=now - 1, title="Gold edges higher", prio="")
    N.note_push(it, dict(handle="wire.example", name="Wire Example", group="WIRE", tier=1), seen=now)
    assert N.FLOW[-1][1:4] == ("bsky:did:plc:net1", 0, 1)


def test_flow_maps_every_event_kind_to_graph_indices(g, monkeypatch):
    now = time.time()
    mp = TP.maps()
    sid = next(iter(N._SRC.values())).id
    did = "bsky:" + N._BSKY[0]["d"]
    monkeypatch.setattr(N, "FLOW", collections.deque([(now - 1, sid, 0, 3, 120), (now - 0.9, did, 0, 1, 0), (now - 50, sid, 2, 0, 5)]))
    monkeypatch.setattr(H, "RECENT", collections.deque([dict(t=now - 0.8, host="query1.finance.yahoo.com", path="/", st=200, ms=40, kb=1, mod="providers.yahoo"),
                                                        dict(t=now - 0.7, host="query1.finance.yahoo.com", path="/", st=503, ms=9, kb=0, mod=None)]))
    monkeypatch.setattr(S, "COMPUTED", collections.deque([(now - 0.6, "ticker", True, 33), (now - 0.6, "thinking/ops", True, 1)]))
    monkeypatch.setattr(store, "WRITES", collections.deque([dict(t=now - 0.5, op="INSERT", table="news", key=None, rows=2, ms=1.0, mod="providers.news")]))
    monkeypatch.setattr(stream, "_recent", collections.deque([(1, "news", {}, now - 0.4), (2, "notify", {}, now - 0.3)]))
    d = TP.flow(since=now - 2, now=now)
    kinds = [e[0] for e in d["ev"]]
    assert kinds == ["p", "b", "h", "h", "e", "w", "s", "s"]                       # terurut waktu; kejadian lama & THINKING sendiri tidak
    p, b, h1, h2, e, w, s1, s2 = d["ev"]
    assert p[2] == mp["sid"][sid] and p[3:] == [0, 3, 120] and b[2] == mp["sid"][did]
    assert h1[2] == mp["host"]["query1.finance.yahoo.com"] and h1[3] == mp["mod"]["providers.yahoo"] and h1[4] == 1
    assert h2[3] == mp["mod"]["providers.yahoo"] and h2[4] == 0                   # modul tak terlihat -> dari host statis
    assert e[2] == mp["ep"]["ticker"] and w[2] == mp["table"]["news"] and w[3] == mp["mod"]["providers.news"]
    assert (s1[2], s2[2]) == (0, 1) and d["v"] == g["v"] and "st" in d
    # since lama / kosong -> hanya beberapa detik terakhir (tidak memutar ulang riwayat)
    assert [x[0] for x in TP.flow(since=0, now=now)["ev"]][:1] == ["p"] and len(TP.flow(since=0, now=now + 10)["ev"]) == 0


# ------------------------------------------------------------------------------------------------ peran USER
def test_user_graph_hides_source_and_host_names_and_code_notes(g):
    body = json.dumps(g).encode()
    out = json.loads(privacy._view("thinking/graph", body))
    assert "name" not in out["src"] and "host" not in out["src"] and out["src"]["n"] == g["src"]["n"]
    assert not any(k in n for n in out["nodes"] for k in ("d", "note", "path", "fn", "m", "ttl"))
    assert len(out["edges"]) == len(g["edges"]) and out["edges"] == g["edges"] and out["stats"] == g["stats"]
    assert "yahoo.com" not in json.dumps(out["src"]) and privacy.needs("thinking/graph", b"{}")


def test_user_graph_disguises_technical_names_but_keeps_every_node(g):
    """Peta untuk USER: jalur endpoint, nama modul, host, tabel, fungsi job, dan id simpul DISAMARKAN (bukan dihapus):
    jumlah simpul/kabel sama, setiap simpul tetap berlabel, rute partikel & lencana menunjuk simpul yang sama."""
    out = json.loads(privacy._view("thinking/graph", json.dumps(g).encode()))
    assert len(out["nodes"]) == len(g["nodes"]) and [n["k"] for n in out["nodes"]] == [n["k"] for n in g["nodes"]]
    secret = {n["l"] for n in g["nodes"] if n["k"] in ("ep", "table", "host")} | {n["path"] for n in g["nodes"] if n.get("path")}
    secret |= {n["fn"] for n in g["nodes"] if n.get("fn")} | {n["id"] for n in g["nodes"] if n["k"] not in ("hub", "agent", "user")}
    secret |= {n["l"] for n in g["nodes"] if n["k"] == "mod"} - {""}
    text = json.dumps(out, ensure_ascii=False)
    strings = {x for n in out["nodes"] for x in (n["id"], n["l"])} | {c["label"] for c in out["clusters"] + out["cats"]}
    leaked = sorted(x for x in secret if x in strings)
    assert not leaked, leaked[:10]
    for word in ("providers.", "analytics.", "signals.", "heatmap.db", "/api", "Impersonasi", "DNS-over-HTTPS", "Saringan peran USER",
                 "ENDPOINT API", "Myfxbook", "FinancialJuice", "8.8.8.8", "1.1.1.1"):
        assert word not in text, word
    assert all(n["l"] for n in out["nodes"]), "setiap simpul tetap berlabel (samaran)"
    by = {n["k"]: [] for n in out["nodes"]}
    for n in out["nodes"]:
        by[n["k"]].append(n["l"])
    assert all(x.startswith("Host data ") for x in by["host"]) and all(x.startswith("Tabel data ") for x in by["table"])
    assert all(" · layanan " in x for x in by["ep"]) and len(set(by["ep"])) == len(by["ep"]) and len(set(by["mod"])) == len(by["mod"])
    # id samaran: unik, acak, kecuali pengguna / gerbang sumber / agent; rute & lencana dipetakan ke id samaran yang sama
    ids = [n["id"] for n in out["nodes"]]
    assert len(set(ids)) == len(ids)
    assert all(a == b for a, b, n in zip(ids, (n["id"] for n in g["nodes"]), g["nodes"]) if n["k"] in ("hub", "agent", "user"))
    old2new = {a["id"]: b["id"] for a, b in zip(g["nodes"], out["nodes"])}
    assert out["routes"] == {k: [old2new[x] for x in v] for k, v in g["routes"].items()}
    assert out["alias"] == {k: old2new[v] for k, v in g["alias"].items()} and {"stream", "store", "core", "run", "user"} <= set(out["alias"])
    assert out["routes"]["s"] == [old2new["m:stream"], old2new["v:core"], "user"]
    assert next(c["label"] for c in out["clusters"] if c["id"] == "ep") == "LAYANAN DATA"
    # nama samaran stabil: graf yang sama -> nama & id yang sama (peta dan panel THINKING menyebut nama yang sama)
    again = json.loads(privacy._view("thinking/graph", json.dumps(g).encode()))
    assert [(n["id"], n["l"]) for n in again["nodes"]] == [(n["id"], n["l"]) for n in out["nodes"]]
    t_news = next(n["l"] for a, n in zip(g["nodes"], out["nodes"]) if a["id"] == "t:news")
    assert privacy.table_alias("news") == t_news


def test_admin_graph_keeps_real_names(g):
    assert {"m:stream", "v:core", "user"} <= {n["id"] for n in g["nodes"]} and g["routes"]["s"] == ["m:stream", "v:core", "user"]
    assert g["alias"]["stream"] == "m:stream" and g["alias"]["store"] == "m:store" and g["alias"]["run"] == "nn.run"
    assert any(n["k"] == "ep" and "/" in n["l"] for n in g["nodes"]) and any(n.get("path") for n in g["nodes"])


def test_user_ops_disguises_table_and_provider_names():
    from terminal import ops
    d = dict(jobs=[dict(kind="server", name=ops.LABELS["news_fast_job"]), dict(kind="server", name=ops.LABELS["retail_job"]),
                   dict(kind="snapshot", name="Penyegar snapshot menu (semua endpoint)", running=["macro/overview"]),
                   dict(kind="stream", name="Bluesky Jetstream (push WebSocket)", detail="jetstream1.us-east.bsky.network · 3 posting"),
                   dict(kind="server", name=ops.LABELS["prune_job"])],
             writes=dict(n=3, recent=[dict(t=1, op="REPLACE", table="hm_col", key="BTCUSDT", rows=2, ms=0.3, mod="heatmap.db")],
                         top=[["hm_col:BTCUSDT", 9], ["hm_col:ETHUSDT", 3], ["kv", 2]]))
    out = json.loads(privacy._view("thinking/ops", json.dumps(d).encode()))
    names = [j["name"] for j in out["jobs"]]
    assert names == ["Feed cepat (akun pilihan)", "Sentimen retail", "Penyegar data menu", "Aliran push Bluesky", ops.LABELS["prune_job"]]
    assert "detail" not in out["jobs"][3] and "running" not in out["jobs"][2]
    w = out["writes"]
    assert w["recent"] == [dict(t=1, op="REPLACE", table=privacy.table_alias("hm_col"), rows=2, ms=0.3)]
    assert w["top"] == [[privacy.table_alias("hm_col"), 12], [privacy.table_alias("kv"), 2]]
    text = json.dumps(out)
    assert not any(x in text for x in ("hm_col", "BTCUSDT", "heatmap", "Myfxbook", "FinancialJuice", "Bloomberg", "endpoint", "jetstream1"))


def test_user_flow_has_activity_but_no_per_source_status():
    d = dict(now=1, v="x", more=False, st=dict(dead=[1], fail=[2], hosts=[3]),
             ev=[["p", 1, 5, 4, 0, 99], ["p", 1, 6, 5, 0, 9], ["p", 1, 7, 0, 2, 50], ["h", 1, 3, 4, 0, 70], ["e", 1, 9, 0, 12], ["b", 1, 8]])
    out = json.loads(privacy._view("thinking/flow", json.dumps(d).encode()))
    assert "st" not in out
    assert out["ev"] == [["p", 1, 5, 2, 0, 0], ["p", 1, 6, 2, 0, 0], ["p", 1, 7, 0, 2, 0], ["h", 1, 3, 4, 1, 0], ["e", 1, 9, 1, 0], ["b", 1, 8]]


def test_endpoints_registered_for_all_roles(client):
    assert {"thinking/graph", "thinking/flow"} <= set(S.ENDPOINTS)
    assert not {"thinking/graph", "thinking/flow"} & api.ADMIN_ONLY
    r = client.get("/api/thinking/graph")
    assert r.status_code == 200 and r.json()["stats"]["sources"] >= 2000
    r = client.get("/api/thinking/flow", params={"since": time.time() - 3})
    assert r.status_code == 200 and isinstance(r.json()["ev"], list) and r.json()["v"]
