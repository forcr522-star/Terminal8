"""MARKET > Chart (admin & user): katalog pair FUTURES (perpetual Binance USDS-M, futures CME/COMEX/NYMEX/CBOT/ICE, sisa SPOT)
dan mode spot lama, riwayat OHLC tanpa future leak (termasuk pair futures terbalik USDJPY = 1/6J), fallback sumber,
penyimpanan gambar per PEMILIK (admin / alamat IP user tanpa login: versi terbaru menang + jejak hapus, tidak pernah tercampur
antar IP), token halaman, data profil lama, hak akses + CSRF, hub tick realtime + SSE, dan pemeriksaan statis berkas frontend.
Tanpa jaringan: Binance / Binance Futures / Pyth / Yahoo diganti dunia tiruan (tests/mockworld.py)."""
import asyncio
import datetime as dt
import gzip
import json
import pathlib
import re
import shutil
import sqlite3
import subprocess
import time
import uuid

import pytest

import mockworld
from terminal import auth, config, store
from terminal.charts import db, history as H, live as L, net as CN, owners as OW, profiles as PF, settings as C, symbols as SY

WEB = pathlib.Path(__file__).resolve().parents[1] / "terminal" / "web"
ADM = {"x-access-key": "adm-key"}
USR = {"x-access-key": "usr-key"}
CSRF = {"X-Terminal-Chart": "1"}
A = "admin"
P1, P2 = "p:" + "1" * 16, "p:" + "2" * 16                    # profil nama + PIN versi lama
I1, I2 = "ip:203.0.113.7", "ip:2001:db8:5:6::/64"           # alamat IP user (IPv6 per jaringan /64)


def ts(*a):
    return int(dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp())


def drawing(i, u, **kw):
    d = dict(id=f"draw{i:04d}", tool="trend", pts=[{"t": 1.7e9, "p": 100.0}, {"t": 1.7e9 + 3600, "p": 101.5}], s={"c": "#2962ff"}, u=u)
    d.update(kw)
    return d


def tpl(i, u, tool="fib", **kw):
    d = dict(id=f"tpl{i:05d}", tool=tool, name=f"Setelan {i}", s={"c": "#f5b544", "lv": [{"v": 0.618, "c": "#2962ff"}]}, u=u)
    d.update(kw)
    return d


@pytest.fixture()
def world(monkeypatch):
    mockworld.install(monkeypatch)
    L.hub.reset()
    yield
    L.hub.reset()


@pytest.fixture()
def spot(world, monkeypatch):
    """Mode SPOT lama (CHART_MARKET=spot): katalog & riwayat dibangun untuk mode itu, lalu dikembalikan ke mode asli."""
    old = C.MARKET
    monkeypatch.setattr(C, "MARKET", "spot")
    SY.reset()
    H.reset()
    yield
    C.MARKET = old
    SY.reset()
    H.reset()


@pytest.fixture()
def chartdb():
    """Tabel CHART + profil lama dikosongkan sebelum & sesudah tes (data satu tes tidak tercampur tes lain)."""
    def wipe():
        db.ensure()
        for tb in ("chart_drawing", "chart_tpl", "chart_ws", "chart_profile"):
            store.execute(f"DELETE FROM {tb}")
        db._auto.update(at=0, src=None, drawings=0, templates=0, workspace=False, searched=0, skipped=None, error=None)
        db._auto.pop("profiles", None)
        PF.reset()
        OW.reset()
    wipe()
    yield
    wipe()


@pytest.fixture()
def keyed(monkeypatch):
    """Server dengan penjagaan menyala: admin 'adm-key', user 'usr-key'."""
    mockworld.install(monkeypatch)
    monkeypatch.setattr(config, "DEV_NO_AUTH", False)
    monkeypatch.setattr(auth, "DEV_NO_AUTH", False)
    monkeypatch.setattr(config, "ADMIN_KEY", "adm-key")
    monkeypatch.setattr(config, "USER_KEY", "usr-key")
    monkeypatch.setattr(config, "ACCESS_KEY", "")
    monkeypatch.setattr(config, "LLM_ENABLED", False)
    monkeypatch.setattr(C, "IMPORT_PREVIOUS", False)            # tes tidak mengambil data CHART dari database lain
    auth._cache.clear()
    from fastapi.testclient import TestClient
    from terminal import server
    with TestClient(server.app, follow_redirects=False) as c:
        yield c
    L.hub.reset()


# ------------------------------------------------------------------------------------------------ katalog: futures
async def test_futures_catalog_lists_every_pair_as_its_futures_contract(world):
    cat = await SY.catalog(force=True)
    items, by, alias = cat["items"], cat["by_id"], cat["alias"]
    ids = [r["id"] for r in items]
    assert len(ids) == len(set(ids)) and len(ids) >= 250 and all(SY.valid_sid(i) for i in ids)
    assert {r["kind"] for r in items} == {"perp", "fut", "spot"}
    # kripto: SEMUA perpetual USDS-M yang diperdagangkan, urut volume; kontrak kuartalan & yang sedang settle tidak ikut
    perps = [r for r in items if r["kind"] == "perp"]
    assert len(perps) >= 120 and all(r["id"].endswith(".P") and r["src"] == "binancef" and r["cls"] == "crypto" for r in perps)
    assert ids[0] == "BINANCE:BTCUSDT.P"
    btc = by["BINANCE:BTCUSDT.P"]
    assert (btc["sym"], btc["ref"], btc["exch"], btc["prec"]) == ("BTCUSDT.P", "BTCUSDT", "Binance USDS-M", 1)
    assert "BINANCE:BTCUSDT_261225.P" not in by and "BINANCE:OLDUSDT.P" not in by
    assert not any(r["src"] == "binance" for r in items)                       # tanpa duplikat spot bila daftar perpetual ada
    # forex: futures CME; pair USD/xxx dari kontrak xxx/USD dibalik (ID FUT:)
    eur, jpy = by["YAHOO:6E=F"], by["FUT:USDJPY"]
    assert (eur["sym"], eur["cls"], eur["src"], eur["kind"], eur["inv"]) == ("EURUSD", "forex", "yahoo", "fut", False)
    assert (jpy["sym"], jpy["ref"], jpy["kind"], jpy["inv"], jpy["exch"]) == ("USDJPY", "6J=F", "fut", True, "CME")
    assert [r["sym"] for r in items if r["cls"] == "forex"][:3] == ["EURUSD", "GBPUSD", "USDJPY"]   # mayor di depan
    # pair tanpa futures gratis tetap ada, berlabel SPOT
    assert (by["FX:EURCAD"]["src"], by["FX:EURCAD"]["kind"]) == ("pyth", "spot")
    assert (by["FX:USDIDR"]["src"], by["FX:USDIDR"]["ref"], by["FX:USDIDR"]["kind"]) == ("yahoo", "USDIDR=X", "spot")
    assert "FX:EURUSD" not in by and "FX:EURUSD_RR" not in by and "FX:XAUUSD" not in by
    # logam, energi, indeks, obligasi = kontrak bursa
    gold = by["YAHOO:GC=F"]
    assert (gold["sym"], gold["cls"], gold["kind"], gold["exch"]) == ("XAUUSD", "metal", "fut", "COMEX")
    assert by["YAHOO:CL=F"]["cls"] == "commodity" and by["YAHOO:ES=F"]["cls"] == "index" and by["YAHOO:ZN=F"]["cls"] == "bond"
    assert by["YAHOO:^GDAXI"]["kind"] == "spot" and "YAHOO:^GSPC" not in by       # S&P 500 cash diganti E-mini ES
    order = [r["cls"] for r in items]
    assert (order.index("crypto") < order.index("forex") < order.index("metal") < order.index("commodity") < order.index("index")
            < order.index("bond"))
    # ID mode lain -> ID futures setara (browser membuka pair setara dari tata letak lama; gambar tidak dipindah)
    for old, new in (("BINANCE:BTCUSDT", "BINANCE:BTCUSDT.P"), ("FX:EURUSD", "YAHOO:6E=F"), ("FX:USDJPY", "FUT:USDJPY"),
                     ("FX:XAUUSD", "YAHOO:GC=F"), ("YAHOO:^GSPC", "YAHOO:ES=F")):
        assert alias[old] == new, old
    assert all(v in by and k not in by for k, v in alias.items())
    pub = SY.public(cat)
    assert pub["market"] == "futures" and pub["v"] == cat["v"] and pub["alias"] == alias and "bond" in pub["classes"]
    assert len(pub["items"]) == len(items) and len(pub["items"][0]) == 7 and "src" not in pub
    assert next(p for p in pub["items"] if p[0] == "FUT:USDJPY")[6] == "fut"


async def test_spot_mode_keeps_the_old_spot_catalog(spot):
    cat = await SY.catalog(force=True)
    items, by = cat["items"], cat["by_id"]
    ids = [r["id"] for r in items]
    assert len(ids) == len(set(ids)) and len(ids) >= 300 and all(SY.valid_sid(i) for i in ids)
    assert sum(r["cls"] == "crypto" for r in items) >= 200 and sum(r["cls"] == "forex" for r in items) >= 25
    assert (by["BINANCE:BTCUSDT"]["src"], by["BINANCE:BTCUSDT"]["kind"]) == ("binance", "spot")
    assert (by["FX:EURUSD"]["cls"], by["FX:EURUSD"]["src"], by["FX:EURUSD"]["alt"]) == ("forex", "pyth", "EURUSD=X")
    assert (by["FX:XAUUSD"]["cls"], by["FX:XAUUSD"]["src"]) == ("metal", "pyth")
    assert (by["FX:USDIDR"]["src"], by["FX:USDIDR"]["ref"]) == ("yahoo", "USDIDR=X")      # tidak ada di Pyth -> Yahoo
    assert "FX:EURUSD_RR" not in by and not any(i.endswith(".P") for i in ids)
    order = [r["cls"] for r in items]
    assert order.index("crypto") < order.index("forex") < order.index("metal") < order.index("index")
    assert [r["sym"] for r in items if r["cls"] == "forex"][:3] == ["EURUSD", "GBPUSD", "USDJPY"]
    assert cat["alias"]["BINANCE:BTCUSDT.P"] == "BINANCE:BTCUSDT" and cat["alias"]["YAHOO:6E=F"] == "FX:EURUSD"
    pub = SY.public(cat)
    assert pub["market"] == "spot" and len(pub["items"][0]) == 7 and SY.KV.endswith("_spot")


async def test_catalog_keeps_last_good_list_when_a_source_fails(world, monkeypatch):
    good = await SY.catalog(force=True)
    n_perp = sum(r["src"] == "binancef" for r in good["items"])

    async def down(*a, **k):
        raise ConnectionError("fapi tidak terjangkau")
    monkeypatch.setattr(CN, "binancef", down)
    cat = await SY.catalog(force=True)
    assert sum(r["src"] == "binancef" for r in cat["items"]) == n_perp           # daftar perpetual lama tetap dipakai
    assert not any(r["src"] == "binance" for r in cat["items"])
    assert cat["src"]["binancef"]["ok"] is False and cat["src"]["binancef"]["stale"] is True
    assert cat["ts"] < time.time() - C.CATALOG_TTL + 700                         # dicoba lagi ±10 menit, bukan 12 jam


async def test_futures_catalog_uses_spot_crypto_when_perps_were_never_reachable(world, monkeypatch):
    """Binance Futures diblokir sejak awal (jaringan tertentu): kripto tetap lengkap dari Binance Spot, berlabel SPOT."""
    async def down(*a, **k):
        raise ConnectionError("fapi diblokir")
    monkeypatch.setattr(CN, "binancef", down)
    monkeypatch.setattr(SY, "_load_saved", lambda: False)                        # belum ada salinan katalog di database
    SY.reset()
    try:
        cat = await SY.catalog(force=True)
        crypto = [r for r in cat["items"] if r["src"] == "binance"]
        assert len(crypto) >= 200 and all(r["kind"] == "spot" and r["cls"] == "crypto" for r in crypto)
        assert not any(r["kind"] == "perp" for r in cat["items"])
        assert cat["alias"]["BINANCE:BTCUSDT.P"] == "BINANCE:BTCUSDT"            # tata letak futures membuka pair spot setara
        assert cat["src"]["binancef"]["ok"] is False and cat["src"]["binance"]["ok"] is True
        assert cat["by_id"]["YAHOO:6E=F"]["kind"] == "fut"                       # forex dkk. tetap futures
    finally:
        store.execute("DELETE FROM kv WHERE k=?", (SY.KV,))                      # katalog darurat tidak dipakai tes lain
        SY.reset()


async def test_terminal_assets_map_to_their_chart_pair(world, monkeypatch):
    """Aset menu lain (ticker, dashboard, pencarian: 'US500', 'Gold', 'EURUSD', 'US 10Y') langsung terbuka di MARKET › Chart:
    katalog membawa peta 'uni' (nama aset terminal, huruf besar) -> pair chart setara (futures; sisa spot)."""
    from terminal.universe import ALL_ASSETS
    cat = await SY.catalog(force=True)
    uni, by = cat["uni"], cat["by_id"]
    assert all(k == k.upper() and v in by for k, v in uni.items())
    for name, sid in (("US500", "YAHOO:ES=F"), ("GOLD", "YAHOO:GC=F"), ("CRUDE OIL WTI", "YAHOO:CL=F"), ("EURUSD", "YAHOO:6E=F"),
                      ("USDJPY", "FUT:USDJPY"), ("EURCAD", "FX:EURCAD"), ("BITCOIN", "BINANCE:BTCUSDT.P"), ("US 10Y", "YAHOO:ZN=F"),
                      ("US 30Y", "YAHOO:ZB=F"), ("USD INDEX", "YAHOO:DX-Y.NYB"), ("IDX COMPOSITE", "YAHOO:^JKSE")):
        assert uni.get(name) == sid, name
    assert sorted(a["sym"] for a in ALL_ASSETS if a["sym"].upper() not in uni) == ["US 13W"]   # T-bill 13 minggu: tanpa pair
    assert SY.public(cat)["uni"] == uni
    v0 = cat["v"]
    monkeypatch.setattr(SY, "universe_map", lambda by_id, alias: {"US500": "YAHOO:NQ=F"})
    try:
        SY._publish(cat["items"], cat["src"], cat["ts"])
        assert SY._cat["v"] != v0                     # peta berubah -> versi katalog berubah -> cache browser diperbarui
    finally:
        SY.reset()


async def test_spot_mode_maps_terminal_assets_to_spot_pairs(spot):
    cat = await SY.catalog(force=True)
    uni = cat["uni"]
    assert all(v in cat["by_id"] for v in uni.values())
    assert (uni["US500"], uni["EURUSD"], uni["USDJPY"], uni["BITCOIN"]) == ("YAHOO:^GSPC", "FX:EURUSD", "FX:USDJPY", "BINANCE:BTCUSDT")
    assert "US 10Y" not in uni                                                    # imbal hasil obligasi: tidak ada di katalog spot


# ------------------------------------------------------------------------------------------------ waktu bar & agregasi
def test_bucket_week_month_phase_and_next_month():
    assert H.bucket(ts(2026, 1, 1, 13, 47), "H4") == ts(2026, 1, 1, 12)
    assert H.bucket(ts(2026, 1, 1, 13, 47), "W1") == ts(2025, 12, 29)          # minggu dimulai Senin 00:00 UTC
    assert H.bucket(ts(2026, 3, 17, 5), "MN") == ts(2026, 3, 1)
    assert H.next_bucket(ts(2026, 12, 15), "MN") == ts(2027, 1, 1)
    assert H.bucket(ts(2026, 1, 1, 13, 47), "H1", phase=1800) == ts(2026, 1, 1, 13, 30)
    rows = [[ts(2026, 1, 5, 13, 30) + i * 3600, 1, 1, 1, 1, 0] for i in range(10)] + [[ts(2026, 1, 5, 23, 41, 7), 1, 1, 1, 1, 0]]
    assert H.phase_of(rows, "H1") == 1800                                       # indeks AS per 60m: 13:30, 14:30, ...
    assert H.phase_of([[ts(2026, 1, 5, i), 1, 1, 1, 1, 0] for i in range(10)], "H1") == 0
    assert H.phase_of(rows, "D1") == 0


def test_resample_drops_incomplete_first_bucket_and_aggregates_ohlcv():
    m1 = [[ts(2026, 1, 5, 10, 3) + 60 * i, 10 + i, 10.5 + i, 9.5 + i, 10.2 + i, 1.0] for i in range(12)]   # 10:03 .. 10:14
    out = H.resample(m1, "M5")
    assert [r[0] for r in out] == [ts(2026, 1, 5, 10, 5), ts(2026, 1, 5, 10, 10)]  # 10:00 tidak lengkap -> dibuang
    part = m1[2:7]
    assert out[0] == [part[0][0], part[0][1], max(r[2] for r in part), min(r[3] for r in part), part[-1][4], 5.0]


def test_clean_and_align_merge_live_point_and_drop_bad_rows():
    rows = [[ts(2026, 1, 5, 10), 1, 2, 0.5, 1.5, 10], [ts(2026, 1, 5, 10, 37, 42), 1.6, 2.5, 1.4, 1.8, 3],
            [ts(2026, 1, 5, 11), 1, 1, 1, float("nan"), 1], [ts(2026, 1, 5, 12), 1, 1, 1, 0, 1], [ts(2026, 1, 5, 13), 1, 1, 1, None, 1]]
    assert H.align(rows, "H1") == [[ts(2026, 1, 5, 10), 1.0, 2.5, 0.5, 1.8, 10.0]]
    fixed = H.clean([[100, 5, 4, 6, 5.5, 1]])[0]                               # high < open / low > close diperbaiki
    assert fixed[2] >= max(fixed[1], fixed[4]) and fixed[3] <= min(fixed[1], fixed[4])


def test_invert_swaps_high_and_low_and_drops_bad_prices():
    assert H.invert([[60, 2.0, 4.0, 1.0, 2.5, 7.0], [120, 0.0, 1.0, 1.0, 1.0, 1.0]]) == [[60, 0.5, 1.0, 0.25, 0.4, 7.0]]


# ------------------------------------------------------------------------------------------------ riwayat: paging tanpa future leak
async def test_history_pages_never_contain_bars_at_or_after_before(world):
    first = await H.bars("BINANCE:BTCUSDT.P", "H1")
    b = first["bars"]
    t = [r[0] for r in b]
    assert (first["src"], first["kind"], first["note"]) == ("binancef", "perp", None) and len(b) == C.HISTORY_LIMIT
    assert t == sorted(set(t)) and all(x % 3600 == 0 for x in t)
    assert t[-1] <= time.time() < t[-1] + 2 * 3600                              # bar terakhir = bar yang sedang berjalan
    older = await H.bars("BINANCE:BTCUSDT.P", "H1", before=t[0], limit=500)
    ob = older["bars"]
    assert len(ob) == 500 and all(r[0] < t[0] for r in ob)
    assert ob[-1][0] + 3600 == t[0]                                             # menyambung: tanpa celah & tanpa tumpang tindih
    for _t, o, h, l, c, v in b + ob:
        assert h >= max(o, c) and l <= min(o, c) and c > 0 and v >= 0


async def test_futures_history_forex_metal_bond_and_spot_leftovers(world):
    mid = H.bucket(time.time() - 40 * 86400, "H4")
    r = await H.bars("YAHOO:6E=F", "H4", before=mid, limit=300)
    t = [x[0] for x in r["bars"]]
    assert (r["src"], r["cls"], r["kind"]) == ("yahoo", "forex", "fut") and "6E" in r["note"] and "10 menit" in r["note"]
    assert len(t) == 300 and t == sorted(set(t)) and all(x % 14400 == 0 for x in t) and t[-1] < mid
    g = await H.bars("YAHOO:GC=F", "D1", limit=60)
    assert (g["cls"], g["kind"]) == ("metal", "fut") and len(g["bars"]) == 60 and all(x[0] % 86400 == 0 for x in g["bars"])
    bond = await H.bars("YAHOO:ZN=F", "H1", limit=100)
    assert bond["cls"] == "bond" and len(bond["bars"]) == 100
    cad = await H.bars("FX:EURCAD", "H1", limit=100)
    assert (cad["src"], cad["kind"]) == ("pyth", "spot") and "SPOT" in cad["note"] and cad["vol"] is False
    for sid, tf in (("BINANCE:BTCUSDT.P", "H5"), ("BINANCE:NOPEUSDT.P", "H1"), ("BINANCE:NOPEUSDT", "H1"), ("FX:ABCXYZ", "H1")):
        with pytest.raises(H.HistoryError):                                     # ID asing tetap ditolak (lihat juga tes SPOT lama)
            await H.bars(sid, tf)


async def test_old_spot_ids_with_drawings_still_open_as_spot_in_futures_mode(world):
    """Gambar yang dibuat di katalog spot versi sebelumnya (BINANCE:BTCUSDT, FX:EURUSD, ...) tidak hilang: ID itu tidak
    tampil di pemilih pair (tata letak lama dibuka sebagai futures lewat alias), tetapi riwayat & harga realtime-nya tetap
    dimuat bila dibuka dari tab "Digambar", berlabel SPOT dengan nama pair futures penggantinya."""
    cat = await SY.catalog(force=True)
    pub = {r[0] for r in cat["pub"]}
    want = {"BINANCE:BTCUSDT": ("binance", "BTCUSDT.P"), "FX:EURUSD": ("pyth", "EURUSD"), "FX:USDJPY": ("pyth", "USDJPY"),
            "FX:XAUUSD": ("pyth", "XAUUSD"), "YAHOO:^GSPC": ("yahoo", "US500")}
    for sid, (src, fut) in want.items():
        e = await SY.get(sid)
        assert sid not in pub and sid not in cat["by_id"] and cat["alias"][sid] != sid, sid
        assert e and (e["src"], e["kind"], e["legacy"]) == (src, "spot", fut), (sid, e and e["src"])
    assert await SY.get("BINANCE:NOPEUSDT") is None and await SY.get("FX:EURCAD") == cat["by_id"]["FX:EURCAD"]
    d = await H.bars("BINANCE:BTCUSDT", "H1", limit=50)
    assert (d["src"], d["kind"], len(d["bars"])) == ("binance", "spot", 50) and "versi lama" in d["note"] and "BTCUSDT.P" in d["note"]
    g = await H.bars("FX:XAUUSD", "H1", limit=50)
    assert (g["src"], g["kind"]) == ("pyth", "spot") and len(g["bars"]) == 50 and "XAUUSD" in g["note"]
    ok = await L.hub.resolve(["BINANCE:BTCUSDT", "FX:XAUUSD", "YAHOO:^GSPC", "BINANCE:NOPEUSDT"])
    assert ok == ["BINANCE:BTCUSDT", "FX:XAUUSD", "YAHOO:^GSPC"]
    assert L.hub.route["BINANCE:BTCUSDT"] == ("binance", "BTCUSDT") and L.hub.route["YAHOO:^GSPC"] == ("yahoo", "^GSPC")
    assert L.hub.route["FX:XAUUSD"][0] == "pyth"
    SY.reset()                                                                 # restart: katalog dari database tetap mengenalinya
    assert (await SY.get("FX:XAUUSD"))["legacy"] == "XAUUSD" and (await SY.get("BINANCE:BTCUSDT"))["src"] == "binance"


async def test_inverted_futures_pair_is_the_exact_reciprocal_of_the_contract(world):
    raw, _ = await H._yahoo("6J=F", "forex", "H4", 0, 60)
    want = {r[0]: r for r in H.invert(raw)}
    got = await H.bars("FUT:USDJPY", "H4", limit=60)
    bars = got["bars"]
    same = [r for r in bars[:-1] if r[0] in want]
    assert len(same) >= 50 and all(r == want[r[0]] for r in same)               # USDJPY = 1/6J bar demi bar, high = 1/low
    assert all(h >= max(o, c) and l <= min(o, c) for _t, o, h, l, c, _v in bars)
    assert 100 < bars[-1][4] < 200 and got["kind"] == "fut" and "USDJPY = 1 / 6J" in got["note"]


async def test_aggregated_replay_window_never_ends_with_a_cut_bar(world):
    """Replay: `before` = titik replay + 500 bar (bisa jatuh di tengah bar). Bar agregat (Yahoo H4 dari H1, Pyth M3 dari M1)
    yang terpotong tidak boleh terkirim setengah jadi: bar terakhir jendela harus identik dengan bar yang sama dari sumber."""
    for sid, tf, cut in (("YAHOO:GC=F", "H4", 2 * 3600 + 60), ("FUT:USDJPY", "H4", 3 * 3600), ("FX:EURCAD", "M3", 90)):
        latest = (await H.bars(sid, tf, limit=200))["bars"]
        mid = latest[100][0]
        r = await H.bars(sid, tf, before=mid + cut, limit=50)
        assert r["bars"][-1] == latest[99], (sid, tf)
        assert all(x[0] + C.TF_SEC[tf] <= mid + cut for x in r["bars"])
    assert H.cut_tail([[0, 1, 1, 1, 1, 0]], "H4", 7200) == []
    assert H.cut_tail([[0, 1, 1, 1, 1, 0]], "H4", 14400) == [[0, 1, 1, 1, 1, 0]]
    future = int(time.time()) + 3600
    forming = [[H.bucket(time.time(), "H4"), 1, 1, 1, 1, 0]]
    assert H.cut_tail(forming, "H4", future) == forming                        # bar berjalan (before di masa depan) tetap


async def test_perp_shows_spot_price_while_the_futures_api_is_blocked(world, monkeypatch):
    await SY.catalog(force=True)
    real = CN.binancef

    async def no_klines(path, params=None, *a, **k):
        if path.endswith("/klines"):
            raise ConnectionError("fapi diblokir")
        return await real(path, params, *a, **k)
    monkeypatch.setattr(CN, "binancef", no_klines)
    r = await H.bars("BINANCE:ETHUSDT.P", "H1", limit=120)
    assert r["src"] == "binance" and "SPOT" in r["note"] and len(r["bars"]) == 120 and r["kind"] == "perp"
    spot = {k[0] // 1000: float(k[4]) for k in await CN.binance("/api/v3/klines", {"symbol": "ETHUSDT", "interval": "1h", "limit": 200})}
    match = [x for x in r["bars"][:-1] if x[0] in spot]
    assert len(match) >= 100 and all(abs(x[4] - spot[x[0]]) < 1e-9 for x in match)   # harga spot asli, berlabel jelas
    entry = await SY.get("BINANCE:ETHUSDT.P")
    assert H.source_of(entry) == ("binance", "ETHUSDT")                          # realtime ikut sumber yang sama
    assert await L.hub.resolve(["BINANCE:ETHUSDT.P"]) == ["BINANCE:ETHUSDT.P"]
    assert L.hub.route["BINANCE:ETHUSDT.P"] == ("binance", "ETHUSDT")


async def test_spot_mode_pyth_down_falls_back_to_yahoo_for_fx_but_not_for_spot_gold(spot, monkeypatch):
    real = CN.pyth

    async def flaky(path, params=None, *a, **k):
        if "history" in path:
            raise ConnectionError("benchmarks pyth tidak terjangkau")
        return await real(path, params, *a, **k)
    monkeypatch.setattr(CN, "pyth", flaky)
    r = await H.bars("FX:EURUSD", "H1", limit=200)
    assert r["src"] == "yahoo" and "cadangan" in (r["note"] or "") and len(r["bars"]) == 200
    entry = await SY.get("FX:EURUSD")
    assert H.source_of(entry) == ("yahoo", "EURUSD=X")                         # realtime ikut sumber yang sama
    with pytest.raises(Exception):
        await H.bars("FX:XAUUSD", "H1", limit=50)                              # tanpa cadangan: galat jelas, bukan data lain
    mid = H.bucket(time.time() - 40 * 86400, "H4")
    monkeypatch.setattr(CN, "pyth", real)
    H.reset()
    p = await H.bars("FX:EURUSD", "H4", before=mid, limit=300)
    t = [x[0] for x in p["bars"]]
    assert (p["src"], p["cls"], p["vol"], p["kind"]) == ("pyth", "forex", False, "spot")
    assert len(t) == 300 and t == sorted(set(t)) and all(x % 14400 == 0 for x in t) and t[-1] < mid


# ------------------------------------------------------------------------------------------------ database gambar (per pemilik)
def test_db_newest_version_wins_and_tombstones_sync(chartdb):
    sym = "BINANCE:DBTESTUSDT.P"
    r = db.save(A, sym, [drawing(1, 1000), drawing(2, 1000)])
    assert (r["saved"], r["count"]) == (2, 2)
    r = db.save(A, sym, [drawing(1, 900, s={"c": "#ff0000"})])                # versi lebih tua dari perangkat lain
    assert (r["saved"], r["skipped"]) == (0, 1)
    assert next(x for x in db.load(A, sym)["items"] if x["id"] == "draw0001")["s"]["c"] == "#2962ff"
    rev = db.load(A, sym)["rev"]
    time.sleep(0.02)
    db.save(A, sym, deletes=[{"id": "draw0002", "u": 2000}])
    assert [x["id"] for x in db.load(A, sym)["items"]] == ["draw0001"]
    delta = db.load(A, sym, since=rev)
    assert [g["id"] for g in delta["deleted"]] == ["draw0002"] and not delta["items"] and delta["rev"] > rev
    assert db.save(A, sym, [drawing(2, 1500)])["saved"] == 0                 # versi lama tidak menghidupkan gambar terhapus
    assert db.save(A, sym, [drawing(2, 2500)])["saved"] == 1
    assert db.counts(A)[sym] == 2


def test_db_validation_and_safety_limits(chartdb, monkeypatch):
    sym = "BINANCE:VALIDUSDT.P"
    bad = [drawing(1, 5, id="ab"), drawing(1, 5, tool="Trend!"), drawing(1, 5, pts=[]), drawing(1, 5, pts=[{"t": float("nan"), "p": 1}]),
           drawing(1, 5, pts=[{"t": True, "p": 1}]), drawing(1, 0), drawing(1, "x"), drawing(1, 5, txt="x" * (C.MAX_DRAWING_BYTES + 1))]
    for d in bad:
        with pytest.raises(db.SaveError):
            db.save(A, sym, [d])
    for owner in ("", None, "Admin", "user", "p:123", "p:" + "G" * 16, P1 + " ", "admin;--", "ip:", "ip:1.2.3", "ip:300.1.1.1",
                  "ip:01.2.3.4", "ip:2001:db8::1", "ip:2001:db8::1/64", "ip:2001:DB8:5:6::/64", "ip:10.0.0.1/64", I1 + "/64"):
        with pytest.raises(db.SaveError):
            db.save(owner, sym, [drawing(1, 5)])
        with pytest.raises(db.SaveError):
            db.load(owner, sym)
    assert sym not in db.counts(A)
    assert db.validate(drawing(1, 10 ** 15))[3] <= int(time.time() * 1000) + 86400000    # jam perangkat terlalu maju dibatasi
    monkeypatch.setattr(C, "MAX_DRAWINGS", 3)
    lim = "BINANCE:LIMITUSDT.P"
    db.save(A, lim, [drawing(i, 10) for i in range(3)])
    with pytest.raises(db.SaveError):
        db.save(A, lim, [drawing(i, 10) for i in range(3, 6)])
    assert db.counts(A)[lim] == 3                                               # transaksi dibatalkan utuh


def test_db_prune_removes_old_tombstones_only(chartdb):
    sym = "BINANCE:PRUNEUSDT.P"
    db.save(A, sym, [drawing(1, 10), drawing(2, 10)], deletes=[])
    db.save(P1, sym, [drawing(1, 10)])
    db.save(A, sym, deletes=[{"id": "draw0002", "u": 20}])
    db.save(P1, sym, deletes=[{"id": "draw0001", "u": 20}])
    time.sleep(0.02)
    db.prune(days=1e-7)
    n = store.query("SELECT COUNT(*) AS n FROM chart_drawing WHERE sym=? AND del=1", (sym,))[0]["n"]
    assert n == 0 and db.counts(A)[sym] == 1 and db.counts(P1) == {}


def test_db_workspace_newest_wins(chartdb):
    k = "t" + uuid.uuid4().hex[:8]
    assert db.ws_save(A, k, {"layout": "4"}, 2000)["saved"]
    assert not db.ws_save(A, k, {"layout": "1"}, 1000)["saved"]
    w = db.ws_get(A, k)
    assert w["ws"] == {"layout": "4"} and w["u"] == 2000
    for args in ((A, "Bad Key!", {}, 1), (A, k, [], 1), (A, k, {"x": "y" * (db.MAX_WS_BYTES + 1)}, 3000), ("nobody", k, {}, 1)):
        with pytest.raises(db.SaveError):
            db.ws_save(*args)
    assert db.ws_get(A, "none-" + k)["ws"] is None and db.ws_get(P1, k)["ws"] is None


def test_db_every_owner_has_separate_drawings_templates_and_workspace(chartdb):
    sym = "BINANCE:BTCUSDT.P"
    db.save(A, sym, [drawing(1, 1000, s={"c": "#ff0000"})])
    db.save(I1, sym, [drawing(1, 1000, s={"c": "#00ff00"}), drawing(2, 1000)])
    assert db.save(I2, sym, [drawing(1, 500, s={"c": "#0000ff"})])["saved"] == 1      # id sama, pemilik lain: tidak bentrok

    def col(owner):
        return {x["id"]: x["s"]["c"] for x in db.load(owner, sym)["items"]}
    assert col(A) == {"draw0001": "#ff0000"} and col(I2) == {"draw0001": "#0000ff"}
    assert col(I1) == {"draw0001": "#00ff00", "draw0002": "#2962ff"}
    db.save(I1, sym, deletes=[{"id": "draw0001", "u": 2000}])                   # hapus gambar milik I1 saja
    assert set(col(I1)) == {"draw0002"} and set(col(I2)) == {"draw0001"} and set(col(A)) == {"draw0001"}
    assert db.load(I2, sym, since=0.0001)["deleted"] == []                      # jejak hapus I1 tidak bocor ke I2
    assert db.counts(A) == db.counts(I1) == db.counts(I2) == {sym: 1}
    db.tpl_save(I1, [tpl(1, 1000)])
    assert [x["id"] for x in db.tpl_load(I1)["items"]] == ["tpl00001"] and db.tpl_load(I2)["items"] == db.tpl_load(A)["items"] == []
    db.ws_save(I1, "main", {"layout": "4"}, 1000)
    assert db.ws_get(I1)["ws"] == {"layout": "4"} and db.ws_get(I2)["ws"] is None and db.ws_get(A)["ws"] is None
    ex = db.export_data(I1)                                                     # cadangan hanya berisi data pemiliknya
    assert list(ex["drawings"]) == [sym] and [d["id"] for d in ex["drawings"][sym]] == ["draw0002"] and len(ex["templates"]) == 1
    res = db.import_data(I2, ex, "merge")                                       # diimpor ke I2: hanya I2 yang berubah
    assert res["merge"]["drawings"]["added"] == 1 and set(col(I2)) == {"draw0001", "draw0002"} and set(col(A)) == {"draw0001"}
    st = db.owner_stats()
    assert (st[I1]["drawings"], st[I2]["drawings"], st[I2]["templates"], st[A]["drawings"]) == (1, 2, 1, 1)
    mine = db.summary(I1)
    assert "db" not in mine and "auto" not in mine and mine["limits"]["drawings"] == C.USER_MAX_DRAWINGS   # lokasi DB: admin saja
    assert "db" in db.summary(A, True) and db.summary(A, True)["drawings"] == 1 and "db" not in db.summary(A)
    assert db.summary(I1, True)["owners"] == 2 and "limits" in db.summary(I1, True)    # admin per IP: info admin + batas IP
    gone = db.delete_owner(I2)
    assert (gone["chart_drawing"], gone["chart_tpl"], gone["chart_ws"]) == (2, 1, 1)
    assert db.counts(I2) == {} and db.counts(I1) == {sym: 1} and db.counts(A) == {sym: 1}
    with pytest.raises(db.SaveError):
        db.delete_owner(A)
    store.execute("INSERT INTO chart_profile(id,name,nkey,salt,hash,iters,tv,created,seen) VALUES(?,?,?,?,?,?,1,1,1)",
                  ("1" * 16, "Budi", "budi", "0" * 32, "0" * 64, 1000))
    db.save(P1, sym, [drawing(7, 10)])                                          # profil lama: data + baris profil ikut terhapus
    assert PF.names()[P1][0] == "Budi" and db.delete_owner(P1)["chart_profile"] == 1 and PF.names() == {} and db.counts(P1) == {}


def test_db_per_ip_limits_do_not_apply_to_admin(chartdb, monkeypatch):
    monkeypatch.setattr(C, "USER_MAX_DRAWINGS", 3)
    monkeypatch.setattr(C, "USER_MAX_TEMPLATES", 2)
    db.save(I1, "BINANCE:BTCUSDT.P", [drawing(i, 10) for i in range(2)])
    with pytest.raises(db.SaveError, match="per alamat IP"):
        db.save(I1, "YAHOO:GC=F", [drawing(i, 10) for i in range(2, 4)])         # dihitung atas SEMUA pair alamat IP itu
    assert db.counts(I1) == {"BINANCE:BTCUSDT.P": 2}
    assert db.save(I2, "YAHOO:GC=F", [drawing(i, 10) for i in range(3)])["count"] == 3   # alamat IP lain punya batas sendiri
    assert db.save(A, "YAHOO:GC=F", [drawing(i, 10) for i in range(10)])["count"] == 10   # admin: hanya batas per pair
    with pytest.raises(db.SaveError):
        db.tpl_save(I1, [tpl(i, 10) for i in range(3)])
    assert db.tpl_load(I1)["items"] == [] and db.tpl_save(A, [tpl(i, 10) for i in range(3)])["count"] == 3


V1_SCHEMA = """
CREATE TABLE chart_drawing(sym TEXT NOT NULL, id TEXT NOT NULL, tool TEXT NOT NULL, body TEXT NOT NULL,
    u INTEGER NOT NULL, del INTEGER NOT NULL DEFAULT 0, saved REAL NOT NULL, PRIMARY KEY(sym, id));
CREATE INDEX ix_chart_drawing_saved ON chart_drawing(sym, saved);
CREATE TABLE chart_ws(k TEXT PRIMARY KEY, body TEXT NOT NULL, u INTEGER NOT NULL, saved REAL NOT NULL);
CREATE TABLE chart_tpl(id TEXT PRIMARY KEY, tool TEXT NOT NULL, body TEXT NOT NULL,
    u INTEGER NOT NULL, del INTEGER NOT NULL DEFAULT 0, saved REAL NOT NULL);
CREATE INDEX ix_chart_tpl_saved ON chart_tpl(saved);
"""


def _v1_db(path, rows, saved):
    """Database terminal versi lama (menu CHART khusus admin, tabel tanpa kolom owner)."""
    con = sqlite3.connect(str(path))
    con.executescript(V1_SCHEMA)
    for sym, d in rows:
        con.execute("INSERT INTO chart_drawing(sym,id,tool,body,u,del,saved) VALUES(?,?,?,?,?,0,?)",
                    (sym, d["id"], d["tool"], json.dumps(d), d["u"], saved))
    con.execute("INSERT INTO chart_tpl(id,tool,body,u,del,saved) VALUES(?,?,?,?,0,?)",
                ("tplold01", "fib", json.dumps(tpl(1, 50, id="tplold01")), 50, saved))
    con.execute("INSERT INTO chart_ws(k,body,u,saved) VALUES('main',?,?,?)", (json.dumps({"layout": "2v"}), 50, saved))
    con.commit()
    con.close()


def test_v1_tables_are_migrated_once_and_become_admin_data(tmp_path):
    f = tmp_path / "old.db"
    _v1_db(f, [("BINANCE:BTCUSDT", drawing(1, 10)), ("FX:EURUSD", drawing(2, 10))], saved=100.0)
    con = sqlite3.connect(str(f))
    try:
        con.execute("INSERT INTO chart_drawing(sym,id,tool,body,u,del,saved) VALUES('FX:EURUSD','gone0001','',?,30,1,100)", ("{}",))
        con.commit()
        assert sorted(db._legacy(con)) == ["chart_drawing", "chart_tpl", "chart_ws"]
        assert db._migrate(con) is True and db._legacy(con) == [] and db._migrate(con) is False
        con.executescript(db.SCHEMA)
        got = sorted(con.execute("SELECT owner, sym, id, del FROM chart_drawing").fetchall())
        assert got == [(A, "BINANCE:BTCUSDT", "draw0001", 0), (A, "FX:EURUSD", "draw0002", 0), (A, "FX:EURUSD", "gone0001", 1)]
        assert con.execute("SELECT owner, id FROM chart_tpl").fetchall() == [(A, "tplold01")]
        assert con.execute("SELECT owner, k FROM chart_ws").fetchall() == [(A, "main")]
        names = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
        assert not any(n.endswith("_v1") for n in names) and "ix_chart_drawing_own" in names
    finally:
        con.close()


# ------------------------------------------------------------------------------------------------ template + cadangan (unduh / impor)
def test_templates_newest_wins_tombstones_and_validation(chartdb, monkeypatch):
    r = db.tpl_save(A, [tpl(1, 1000), tpl(2, 1000, tool="trend", tfh=["M1", "H4", "M1"], **{"def": True})])
    assert (r["saved"], r["count"]) == (2, 2)
    assert db.tpl_save(A, [tpl(1, 900, name="lama")])["skipped"] == 1               # versi lebih tua tidak menimpa
    db.tpl_save(A, [tpl(1, 2000, name="  Fibo   emas  ")])
    got = {x["id"]: x for x in db.tpl_load(A)["items"]}
    assert got["tpl00001"]["name"] == "Fibo emas" and got["tpl00002"]["tfh"] == ["M1", "H4"] and got["tpl00002"]["def"] is True
    rev = db.tpl_load(A)["rev"]
    time.sleep(0.02)
    db.tpl_save(A, deletes=[{"id": "tpl00002", "u": 3000}])
    delta = db.tpl_load(A, since=rev)
    assert [x["id"] for x in delta["deleted"]] == ["tpl00002"] and [x["id"] for x in db.tpl_load(A)["items"]] == ["tpl00001"]
    for bad in (tpl(3, 5, name=" "), tpl(3, 5, name="x" * 65), tpl(3, 5, s=[1]), tpl(3, 5, s={"w": float("nan")}),
                tpl(3, 5, tfh=["H5"]), tpl(3, 5, tool="Fib!"), tpl(3, 5, id="../x"), tpl(3, 0)):
        with pytest.raises(db.SaveError):
            db.tpl_save(A, [bad])
    monkeypatch.setattr(C, "MAX_TEMPLATES", 12)
    with pytest.raises(db.SaveError):
        db.tpl_save(A, [tpl(i, 10) for i in range(10, 30)])
    assert len(db.tpl_load(A)["items"]) == 1                                     # transaksi dibatalkan utuh
    with pytest.raises(db.SaveError):                                            # NaN di gaya gambar: 422, bukan galat server
        db.save(A, "BINANCE:NANUSDT.P", [drawing(1, 5, s={"w": float("inf")})])


def _seed(owner=A):
    db.save(owner, "BINANCE:BTCUSDT.P", [drawing(1, 1000), drawing(2, 1000), drawing(3, 1000)])
    db.save(owner, "BINANCE:BTCUSDT.P", deletes=[{"id": "draw0003", "u": 1100}])
    db.save(owner, "YAHOO:6E=F", [drawing(4, 1000, tool="fib_retr", s={"lv": [{"v": 0.5}]}, txt="catatan", tfh=["H1"])])
    db.tpl_save(owner, [tpl(1, 1000), tpl(2, 1000, tool="trend")])
    db.ws_save(owner, "main", {"layout": "4", "panes": [{"sym": "YAHOO:6E=F", "tf": "H4"}]}, 1000)


def test_export_contains_every_part_and_records_scope(chartdb):
    _seed()
    db.save(P1, "BINANCE:ETHUSDT.P", [drawing(9, 1000)])                          # milik user: tidak ikut cadangan admin
    full = db.export_data(A)
    assert full["format"] == "terminal-chart" and full["version"] == 1 and full["kind"] == "backup" and full["scope"] == "all"
    assert {s: [d["id"] for d in v] for s, v in full["drawings"].items()} == {"BINANCE:BTCUSDT.P": ["draw0001", "draw0002"],
                                                                              "YAHOO:6E=F": ["draw0004"]}
    eur = full["drawings"]["YAHOO:6E=F"][0]
    assert eur["txt"] == "catatan" and eur["tfh"] == ["H1"] and eur["s"] == {"lv": [{"v": 0.5}]}
    assert [x["id"] for x in full["templates"]] == ["tpl00001", "tpl00002"] and full["tpl_scope"] == "all"
    assert full["workspace"]["ws"]["layout"] == "4" and full["counts"] == dict(pairs=2, drawings=3, templates=2, workspace=True)
    json.dumps(full, allow_nan=False)
    only = db.export_data(A, ["templates"], tools=["fib"])
    assert only["kind"] == "templates" and only["tpl_scope"] == ["fib"] and [x["tool"] for x in only["templates"]] == ["fib"]
    assert "drawings" not in only and "workspace" not in only
    one = db.export_data(A, ["drawings"], syms=["YAHOO:6E=F", "bad sym"])
    assert one["scope"] == ["YAHOO:6E=F"] and list(one["drawings"]) == ["YAHOO:6E=F"]
    assert db.export_data(P2)["counts"] == dict(pairs=0, drawings=0, templates=0, workspace=False)


def test_import_merge_adds_restores_and_keeps_newer(chartdb):
    _seed()
    backup = db.export_data(A)
    db.save(A, "BINANCE:BTCUSDT.P", deletes=[{"id": "draw0001", "u": 2000}])          # dihapus sesudah cadangan dibuat
    db.save(A, "BINANCE:BTCUSDT.P", [drawing(2, 3000, s={"c": "#00ff00"}), drawing(5, 3000)])   # diubah + gambar baru
    db.tpl_save(A, deletes=[{"id": "tpl00002", "u": 2000}])
    pre = db.import_data(A, backup, "merge", dry=True)
    assert pre["dry"] and pre["file"]["drawings"] == 3 and pre["file"]["templates"] == 2 and pre["current"]["drawings"] == 3
    assert pre["merge"]["drawings"] == dict(added=0, updated=0, restored=1, same=2, removed=0, pairs=2)
    assert pre["replace"]["drawings"]["removed"] == 1 and pre["replace"]["templates"]["restored"] == 1
    assert len(db.load(A, "BINANCE:BTCUSDT.P")["items"]) == 2                     # pratinjau tidak menulis apa pun
    res = db.import_data(A, backup, "merge")
    assert res["merge"]["drawings"]["restored"] == 1 and res["merge"]["templates"]["restored"] == 1
    items = {x["id"]: x for x in db.load(A, "BINANCE:BTCUSDT.P")["items"]}
    assert set(items) == {"draw0001", "draw0002", "draw0005"}                       # tidak ada yang dihapus
    assert items["draw0002"]["s"]["c"] == "#00ff00"                                 # versi database lebih baru tetap
    assert items["draw0001"]["u"] > 2000                                            # dipulihkan sebagai perubahan terbaru
    assert {x["id"] for x in db.tpl_load(A)["items"]} == {"tpl00001", "tpl00002"}
    again = db.import_data(A, backup, "merge", dry=True)["merge"]
    assert again["drawings"]["added"] + again["drawings"]["restored"] + again["drawings"]["updated"] == 0   # impor ulang: tanpa perubahan


def test_import_replace_makes_file_scope_identical(chartdb):
    _seed()
    _seed(P1)                                                                       # data user: tidak tersentuh impor admin
    backup = db.export_data(A)
    part = db.export_data(A, ["drawings", "templates"], syms=["YAHOO:6E=F"], tools=["fib"])
    db.save(A, "BINANCE:BTCUSDT.P", [drawing(2, 3000, s={"c": "#00ff00"}), drawing(5, 3000)])
    db.save(A, "BINANCE:ETHUSDT.P", [drawing(6, 3000)])
    db.save(A, "YAHOO:6E=F", [drawing(7, 3000)])
    db.tpl_save(A, [tpl(3, 3000), tpl(4, 3000, tool="trend")])
    db.import_data(A, part, "replace")                                              # cadangan sebagian: hanya 6E & template fib
    assert [x["id"] for x in db.load(A, "YAHOO:6E=F")["items"]] == ["draw0004"]
    assert len(db.load(A, "BINANCE:BTCUSDT.P")["items"]) == 3 and db.counts(A)["BINANCE:ETHUSDT.P"] == 1
    assert {x["id"] for x in db.tpl_load(A)["items"]} == {"tpl00001", "tpl00002", "tpl00004"}
    res = db.import_data(A, backup, "replace")                                      # cadangan penuh: semua pair & template
    assert res["replace"]["drawings"]["removed"] == 2 and res["replace"]["workspace"] is True
    assert {s: sorted(x["id"] for x in db.load(A, s)["items"]) for s in db.counts(A)} == {"BINANCE:BTCUSDT.P": ["draw0001", "draw0002"],
                                                                                         "YAHOO:6E=F": ["draw0004"]}
    assert db.load(A, "BINANCE:BTCUSDT.P")["items"][1]["s"]["c"] == "#2962ff"      # kembali ke versi file
    assert {x["id"] for x in db.tpl_load(A)["items"]} == {"tpl00001", "tpl00002"}
    assert db.ws_get(A, "main")["ws"]["layout"] == "4" and db.ws_get(A, "main")["u"] > 1000
    empty = dict(format="terminal-chart", version=1, scope="all", drawings={})
    assert db.import_data(A, empty, "replace", ["drawings"])["replace"]["drawings"]["removed"] == 3   # cadangan kosong = kosongkan
    assert db.counts(A) == {}
    assert db.counts(P1) == {"BINANCE:BTCUSDT.P": 2, "YAHOO:6E=F": 1} and len(db.tpl_load(P1)["items"]) == 2


def test_import_rejects_bad_files_and_skips_broken_items(chartdb, monkeypatch):
    lim = 1 << 20
    for raw, msg in ((b"", "kosong"), (b"{bukan json", "bukan JSON"), (b'{"format":"lain","version":1}', "format"),
                     (b'{"format":"terminal-chart","version":9}', "lebih baru"), (b'{"format":"terminal-chart","version":"1"}', "versi"),
                     (b'{"format":"terminal-chart","version":1,"x":NaN}', "bukan JSON"), (b"\x1f\x8b rusak", ".gz"),
                     (gzip.compress(b" " * (lim + 10)), "terlalu besar"), ("ÿ".encode("latin-1"), "UTF-8")):
        with pytest.raises(db.SaveError, match=msg):
            db.parse_backup(raw, lim)
    good = dict(format="terminal-chart", version=1, scope="all",
                drawings={"BINANCE:BTCUSDT.P": [drawing(1, 10), drawing(2, 10, pts=[]), {"id": 3}, drawing(4, 10, evil="x" * 50)],
                          "bad sym": [drawing(5, 10)], "YAHOO:6E=F": "rusak"},
                templates=[tpl(1, 10), tpl(2, 10, name="")])
    raw = gzip.compress(json.dumps(good).encode())
    data = db.parse_backup(raw, lim)
    res = db.import_data(A, data, "merge")
    assert res["file"]["bad_drawings"] == 4 and res["file"]["bad_templates"] == 1 and res["merge"]["drawings"]["added"] == 2
    stored = {x["id"]: x for x in db.load(A, "BINANCE:BTCUSDT.P")["items"]}
    assert set(stored) == {"draw0001", "draw0004"} and "evil" not in stored["draw0004"]    # field asing dibuang
    with pytest.raises(db.SaveError, match="tidak berisi"):
        db.import_data(A, dict(format="terminal-chart", version=1, drawings={"BINANCE:BTCUSDT.P": [{"id": 1}]}), "merge")
    with pytest.raises(db.SaveError):
        db.import_data(A, good, "overwrite")
    with pytest.raises(db.SaveError):
        db.import_data("bukan-pemilik", good, "merge")
    monkeypatch.setattr(C, "MAX_DRAWINGS", 3)
    big = dict(format="terminal-chart", version=1, drawings={"BINANCE:BTCUSDT.P": [drawing(i, 10) for i in range(10, 14)]},
               templates=[tpl(9, 10)])
    with pytest.raises(db.SaveError, match="dibatalkan"):
        db.import_data(A, big, "merge")
    assert db.counts(A)["BINANCE:BTCUSDT.P"] == 2 and len(db.tpl_load(A)["items"]) == 1   # semua atau tidak sama sekali


def _v2_db(path, rows, saved, profs=()):
    """Database terminal versi sebelumnya yang sudah per pemilik (admin + profil lama + alamat IP)."""
    con = sqlite3.connect(str(path))
    con.executescript(db.SCHEMA + PF.SCHEMA)
    for owner, sym, d in rows:
        con.execute("INSERT INTO chart_drawing(owner,sym,id,tool,body,u,del,saved) VALUES(?,?,?,?,?,?,0,?)",
                    (owner, sym, d["id"], d["tool"], json.dumps(d), d["u"], saved))
    for p in profs:
        con.execute("INSERT INTO chart_profile(id,name,nkey,salt,hash,iters,tv,created,seen) VALUES(?,?,?,?,?,?,?,?,?)",
                    tuple(p[c] for c in db.PROFILE_COLS))
    con.execute("INSERT INTO chart_ws(owner,k,body,u,saved) VALUES(?,?,?,?,?)", (P1, "main", json.dumps({"layout": "4"}), 60, saved))
    con.commit()
    con.close()


def test_previous_install_is_imported_only_into_an_empty_chart_db(chartdb, tmp_path):
    older, newer, other = tmp_path / "a" / "terminal.db", tmp_path / "b" / "terminal.db", tmp_path / "c" / "terminal.db"
    for f in (older, newer, other):
        f.parent.mkdir()
    _v1_db(older, [("BINANCE:BTCUSDT", drawing(1, 10))], saved=1000.0)
    budi = dict(id="1" * 16, name="Budi", nkey="budi", salt="a" * 32, hash="b" * 64, iters=200000, tv=1, created=1.0, seen=1.0)
    orphan = "p:" + "9" * 16                                                         # data tanpa baris profil: tidak diambil
    _v2_db(newer, [(A, "BINANCE:BTCUSDT.P", drawing(2, 20)), (P1, "YAHOO:GC=F", drawing(3, 20)), (orphan, "YAHOO:GC=F", drawing(4, 20)),
                   (I2, "YAHOO:GC=F", drawing(5, 20)), ("ip:bukan-ip", "YAHOO:GC=F", drawing(6, 20))],
           saved=2000.0, profs=[budi, dict(budi, id="2" * 16, name="x", nkey="x")])  # profil rusak (nama terlalu pendek) ditolak
    other.write_bytes(b"bukan database")
    res = db.import_previous(paths=[older, other, newer])
    assert res and res["src"] == str(newer) and res["profiles"] == 1 and res["owners"] == 3 and res["drawings"] == 3
    assert db._auto["src"] == str(newer) and db.summary(A, True)["auto"]["drawings"] == 3
    assert {s: [x["id"] for x in db.load(A, s)["items"]] for s in db.counts(A)} == {"BINANCE:BTCUSDT.P": ["draw0002"]}
    assert db.counts(P1) == {"YAHOO:GC=F": 1} and db.counts(orphan) == {} and db.ws_get(P1)["ws"] == {"layout": "4"}
    assert db.counts(I2) == {"YAHOO:GC=F": 1} and PF.names()[P1][0] == "Budi"        # data per IP & nama profil lama ikut
    db.save(A, "BINANCE:BTCUSDT.P", deletes=[{"id": "draw0002", "u": 99}])
    assert db.import_previous(paths=[older, newer]) is None                        # sudah berisi: tidak disentuh lagi
    assert db.counts(A) == {}


def test_previous_v1_install_becomes_admin_data(chartdb, tmp_path):
    f = tmp_path / "terminal.db"
    _v1_db(f, [("BINANCE:BTCUSDT", drawing(1, 10)), ("FX:EURUSD", drawing(2, 10))], saved=1000.0)
    res = db.import_previous(paths=[f])
    assert (res["owners"], res["drawings"], res["templates"], res["workspace"], res["profiles"]) == (1, 2, 1, True, 0)
    assert db.counts(A) == {"BINANCE:BTCUSDT": 1, "FX:EURUSD": 1} and db.ws_get(A)["ws"] == {"layout": "2v"}   # ID lama tetap
    assert [x["id"] for x in db.tpl_load(A)["items"]] == ["tplold01"]


# ------------------------------------------------------------------------------------------------ pemilik = alamat IP (tanpa login)
def test_client_ip_trusts_cloudflare_header_only_from_this_computer():
    ip = lambda peer, cf=None: OW.owner_for(OW.client_ip(peer, cf))              # noqa: E731
    assert ip("203.0.113.7") == I1                                                # koneksi langsung / X-Forwarded-For (uvicorn)
    assert ip("192.168.1.50", "198.51.100.9") == "ip:192.168.1.50"               # perangkat LAN tidak bisa memalsukan IP lewat header
    assert ip("203.0.113.7", "198.51.100.9") == I1
    assert ip("127.0.0.1", "198.51.100.9") == "ip:198.51.100.9"                  # cloudflared di komputer ini: header dipercaya
    assert ip("::1", "2001:db8:5:6:aaaa:bbbb:cccc:dddd") == I2                    # IPv6 per jaringan /64
    assert ip("2001:db8:5:6:1:2:3:4") == ip("2001:db8:5:6::99") == I2            # alamat privasi IPv6 berganti: data tetap sama
    assert ip("2001:db8:5:7::1") != I2
    assert ip("::ffff:203.0.113.7") == ip("127.0.0.1", "::ffff:203.0.113.7") == I1   # IPv4 dalam IPv6 = IPv4
    assert ip("127.0.0.1", "bukan-ip") == ip("127.0.0.1") == ip(None) == "ip:127.0.0.1"
    assert ip("testclient", "198.51.100.9") == "ip:198.51.100.9"                 # bukan koneksi jaringan (klien uji)
    assert ip("fe80::1%eth0") == "ip:fe80::/64"


def test_owner_names_are_strict():
    for good in (A, P1, I1, I2, "ip:10.0.0.1", "ip:::/64", "ip:fe80::/64"):
        assert OW.valid_owner(good), good
    for bad in (None, "", "Admin", "ip:", "ip:1.2.3", "ip:300.1.1.1", "ip:01.2.3.4", "ip:2001:db8::1", "ip:2001:db8::1/64",
                "ip:2001:DB8:5:6::/64", "ip:10.0.0.1/64", "ip:2001:db8::/48", "p:123", I1 + " ", "ip:1.2.3.4;--"):
        assert not OW.valid_owner(bad), bad
    assert (OW.label(A), OW.label(I1), OW.label(P1)) == ("admin", "IP 203.0.113.7", "profil lama")


def test_page_token_keeps_the_open_page_on_its_ip_and_is_signed(chartdb, monkeypatch):
    tok = OW.token(I1)
    res = lambda peer, cf, t, adm=False: OW.resolve(adm, peer, cf, t)            # noqa: E731
    assert res("127.0.0.1", "203.0.113.7", None) == (I1, False)
    assert res("127.0.0.1", "198.51.100.2", None) == ("ip:198.51.100.2", False)  # tanpa token: IP sekarang
    assert res("127.0.0.1", "198.51.100.2", tok) == (I1, False)                  # IP berganti, halaman masih terbuka: data sama
    owner, iat, sig = tok.split("|")
    for bad in (f"{I2}|{iat}|{sig}", f"{owner}|{iat}|{'0' * 40}", f"{owner}|{int(iat) + 1}|{sig}", "x" * 200, "rusak", "admin|1|x",
                OW.token(I1, iat=time.time() - OW.TOKEN_DAYS * 86400 - 60), OW.token(I1, iat=time.time() + 3600)):
        assert res("127.0.0.1", "198.51.100.2", bad) == ("ip:198.51.100.2", True), bad   # tidak sah -> 409, chart dibuka ulang
    old = OW.token(I1, iat=time.time() - OW.TOKEN_DAYS * 86400 - 60)
    assert res("127.0.0.1", "203.0.113.7", old) == (I1, False)                   # token habis, IP masih sama: lanjut
    assert res("127.0.0.1", "203.0.113.7", tok, adm=True) == (A, False)         # admin: satu data di semua perangkat
    monkeypatch.setattr(C, "ADMIN_PER_IP", True)
    assert res("127.0.0.1", "203.0.113.7", None, adm=True) == (I1, False)       # CHART_ADMIN_PER_IP=1: admin juga per IP
    OW.reset()
    store.kv_set(OW.KV_SECRET, "f" * 64)                                          # rahasia server berganti -> token lama tidak sah
    assert res("127.0.0.1", "198.51.100.2", tok) == ("ip:198.51.100.2", True)


# ------------------------------------------------------------------------------------------------ HTTP: hak akses, per IP, CSRF
def _at(ip, base=USR, tok=None, csrf=False):
    """Header permintaan dari alamat IP tertentu (lewat cloudflared di komputer ini) + token halaman."""
    out = {**base, "CF-Connecting-IP": ip}
    if tok:
        out["X-Chart-Owner"] = tok
    if csrf:
        out.update(CSRF)
    return out


def _body(sym, *items):
    return {"sym": sym, "upsert": list(items)}


OPEN_GETS = ["/api/chart/symbols", "/api/chart/history?sym=BINANCE:BTCUSDT.P&tf=H1&limit=100", "/chart/app.js", "/chart/engine.js",
             "/chart/chart.css", "/v_chart.js"]
OWNED_GETS = ["/api/chart/drawings?sym=BINANCE:BTCUSDT.P", "/api/chart/drawn", "/api/chart/workspace", "/api/chart/templates",
              "/api/chart/datainfo", "/api/chart/export"]
OWNED_POSTS = [("/api/chart/drawings", {"sym": "BINANCE:BTCUSDT.P", "upsert": []}), ("/api/chart/workspace", {"k": "main", "ws": {}, "u": 1}),
               ("/api/chart/templates", {"upsert": []})]


def test_user_opens_market_chart_without_login_and_data_follows_the_ip(keyed, chartdb):
    for u in OPEN_GETS:
        assert keyed.get(u, headers=USR).status_code == 200, u
    assert len(keyed.get("/api/chart/symbols", headers=USR).json()["items"]) >= 250
    keyed.cookies.set("terminal_chart_profile", "abc.1.2.sig", domain="testserver.local")   # cookie profil versi lama
    r = keyed.get("/api/chart/me", headers=_at("203.0.113.7"))
    me = r.json()
    assert (me["role"], me["owner"], me["ip"], me["market"]) == ("user", I1, "203.0.113.7", "futures")
    assert "admin_per_ip" not in me                                              # konfigurasi server hanya untuk admin
    assert OW.resolve(False, "127.0.0.1", "198.51.100.2", me["tok"]) == (I1, False) and "need_profile" not in me
    assert "terminal_chart_profile" in r.headers.get("set-cookie", "") and r.headers["cache-control"] == "no-store"   # dibersihkan
    for u in OWNED_GETS:
        assert keyed.get(u, headers=_at("203.0.113.7")).status_code == 200, u      # langsung boleh: tidak ada login profil
    for u, body in OWNED_POSTS:
        assert keyed.post(u, json=body, headers=_at("203.0.113.7", csrf=True)).status_code == 200, u
    assert keyed.post("/api/chart/import?dry=1", content=b"{}", headers=_at("203.0.113.7", csrf=True)).status_code == 422   # isi file
    for u in ("/api/chart/status", "/api/chart/owners"):
        assert keyed.get(u, headers=USR).status_code == 403, u                   # diagnosa & daftar data per IP: khusus admin
    assert keyed.post("/api/chart/owners", json={"action": "delete", "owner": I1}, headers={**USR, **CSRF}).status_code == 403
    for u in ("/api/chart/profile", "/api/chart/profiles"):                       # rute profil nama + PIN sudah tidak ada
        assert keyed.post(u, json={"action": "create", "name": "Budi", "pin": "1234"}, headers={**USR, **CSRF}).status_code in (404, 405), u
    for u in ("/api/chart/symbols", "/api/chart/me", "/api/chart/drawn", "/chart/app.js"):
        assert keyed.get(u).status_code == 401, u                               # tanpa kunci akses sama sekali
    page = keyed.get("/", headers=USR)
    assert page.status_code == 200 and 'window.__ROLE="user"' in page.text.replace("'", '"')
    adm = keyed.get("/api/chart/me", headers=_at("203.0.113.7", ADM)).json()
    assert (adm["role"], adm["owner"], adm["tok"], adm["ip"], adm["admin_per_ip"]) == ("admin", "admin", None, None, False)
    out = keyed.post("/logout", headers={**USR, "X-Terminal-Logout": "1"})
    assert out.status_code == 200 and "terminal_chart_profile" not in out.headers.get("set-cookie", "")


def test_two_ips_and_admin_never_share_drawings(keyed, chartdb):
    sym = "BINANCE:BTCUSDT.P"
    ha, hb = _at("203.0.113.7", csrf=True), _at("198.51.100.2", csrf=True)
    assert keyed.post("/api/chart/drawings", json=_body(sym, drawing(1, 1000, s={"c": "#ff0000"})), headers=ha).json()["saved"] == 1
    assert keyed.post("/api/chart/workspace", json={"k": "main", "ws": {"layout": "4"}, "u": 1000}, headers=ha).json()["saved"]
    assert keyed.post("/api/chart/templates", json={"upsert": [tpl(1, 1000)]}, headers=ha).json()["saved"] == 1
    gb = _at("198.51.100.2")                                                      # perangkat di alamat IP lain
    assert keyed.get(f"/api/chart/drawings?sym={sym}", headers=gb).json()["items"] == []
    assert keyed.get("/api/chart/drawn", headers=gb).json()["counts"] == {}
    assert keyed.get("/api/chart/workspace", headers=gb).json()["ws"] is None
    assert keyed.get("/api/chart/templates", headers=gb).json()["items"] == []
    assert keyed.get("/api/chart/export", headers=gb).json()["counts"]["drawings"] == 0
    assert keyed.post("/api/chart/drawings", json=_body(sym, drawing(1, 500, s={"c": "#0000ff"})), headers=hb).json()["saved"] == 1
    spoof = dict(_body(sym, drawing(2, 600)), owner="admin")
    assert keyed.post("/api/chart/drawings", json=spoof, headers=hb).status_code == 422   # pemilik tidak bisa dipilih lewat isi
    got = keyed.get(f"/api/chart/drawings?sym={sym}&owner={I2}", headers=_at("203.0.113.7")).json()["items"]   # parameter owner diabaikan
    assert [(x["id"], x["s"]["c"]) for x in got] == [("draw0001", "#ff0000")]   # gambar IP A tidak tertimpa gambar IP B
    assert keyed.get("/api/chart/export?owner=ip:198.51.100.2", headers=_at("203.0.113.7")).json()["counts"]["drawings"] == 1   # user: owner diabaikan
    assert keyed.get("/api/chart/workspace", headers=_at("203.0.113.7")).json()["ws"] == {"layout": "4"}
    same = _at("203.0.113.7", tok=None)                                           # perangkat lain di IP yang sama: data yang sama
    assert [x["id"] for x in keyed.get(f"/api/chart/drawings?sym={sym}", headers=same).json()["items"]] == ["draw0001"]
    assert keyed.get(f"/api/chart/drawings?sym={sym}", headers=_at("203.0.113.7", ADM)).json()["items"] == []   # admin: data sendiri
    assert (db.counts(I1), db.counts("ip:198.51.100.2"), db.counts(A)) == ({sym: 1}, {sym: 1}, {})


def test_open_page_keeps_saving_to_its_ip_after_the_ip_changes(keyed, chartdb):
    sym = "YAHOO:GC=F"
    tok = keyed.get("/api/chart/me", headers=_at("203.0.113.7")).json()["tok"]
    moved = _at("198.51.100.2", tok=tok, csrf=True)                               # HP pindah jaringan, halaman tetap terbuka
    assert keyed.post("/api/chart/drawings", json=_body(sym, drawing(1, 10)), headers=moved).json()["saved"] == 1
    assert [x["id"] for x in keyed.get(f"/api/chart/drawings?sym={sym}", headers=moved).json()["items"]] == ["draw0001"]
    assert db.counts(I1) == {sym: 1} and db.counts("ip:198.51.100.2") == {}      # tidak tercampur ke data IP baru
    owner, iat, sig = tok.split("|")
    forged = f"ip:198.51.100.9|{iat}|{sig}"
    for t in (forged, "rusak"):
        r = keyed.get(f"/api/chart/drawings?sym={sym}", headers=_at("198.51.100.2", tok=t))
        assert r.status_code == 409 and r.json()["owner_changed"] is True, t      # token palsu / rusak: dibuka ulang, tidak dipakai
        r = keyed.post("/api/chart/drawings", json=_body(sym, drawing(2, 10)), headers=_at("198.51.100.2", tok=t, csrf=True))
        assert r.status_code == 409, t
    assert db.counts("ip:198.51.100.9") == {} and db.counts("ip:198.51.100.2") == {}
    me = keyed.get("/api/chart/me", headers=_at("198.51.100.2", tok=tok)).json()   # muat ulang: pemilik dari IP sekarang
    assert me["owner"] == "ip:198.51.100.2" and me["tok"] != tok


def test_admin_lists_downloads_and_deletes_data_per_ip(keyed, chartdb):
    sym = "BINANCE:BTCUSDT.P"
    db.save(I1, sym, [drawing(1, 10), drawing(2, 10)])
    db.tpl_save(I1, [tpl(1, 10)])
    db.ws_save(I2, "main", {"layout": "2v"}, 10)
    db.ws_save(I1, "laststyle", {"v": 1, "tools": {"trend": {"s": {"c": "#ff0000"}, "u": 9}}}, 10)   # setelan terakhir alat gambar
    db.save(A, sym, [drawing(9, 10)])
    store.execute("INSERT INTO chart_profile(id,name,nkey,salt,hash,iters,tv,created,seen) VALUES(?,?,?,?,?,?,1,5,6)",
                  ("1" * 16, "Budi", "budi", "0" * 32, "0" * 64, 1000))
    db.save(P1, sym, [drawing(3, 10)])
    hd = _at("203.0.113.7", ADM, csrf=True)
    d = keyed.get("/api/chart/owners", headers=_at("203.0.113.7", ADM)).json()
    rows = {x["owner"]: x for x in d["items"]}
    assert set(rows) == {I1, I2, P1} and d["me"] == A and d["admin"]["drawings"] == 1 and d["admin_per_ip"] is False
    assert (rows[I1]["kind"], rows[I1]["label"], rows[I1]["drawings"], rows[I1]["pairs"], rows[I1]["templates"]) == ("ip", "IP 203.0.113.7", 2, 1, 1)
    assert (rows[I2]["drawings"], rows[I2]["workspace"]) == (0, True) and rows[I1]["saved"] > 0
    assert rows[I1]["workspace"] is False                                     # "laststyle" bukan tata letak (workspace "main")
    assert (rows[P1]["kind"], rows[P1]["name"], rows[P1]["drawings"]) == ("legacy", "Budi", 1)
    assert not ({"hash", "salt", "nkey"} & set(rows[P1]))
    ex = keyed.get(f"/api/chart/export?owner={I1}", headers=_at("198.51.100.2", ADM))
    assert ex.status_code == 200 and json.loads(ex.content)["counts"] == dict(pairs=1, drawings=2, templates=1, workspace=False)
    assert json.loads(keyed.get(f"/api/chart/export?owner={P1}", headers=ADM).content)["counts"]["drawings"] == 1   # profil lama
    assert keyed.get("/api/chart/export?owner=ip:bukan", headers=ADM).status_code == 422
    body = {"action": "delete", "owner": I1}
    assert keyed.post("/api/chart/owners", json=body, headers=ADM).status_code == 403          # tanpa header CSRF
    r = keyed.post("/api/chart/owners", json=body, headers=hd).json()
    assert r["ok"] and (r["removed"]["chart_drawing"], r["removed"]["chart_tpl"]) == (2, 1) and db.counts(I1) == {}
    assert r["removed"]["chart_ws"] == 1 and db.ws_get(I1, "laststyle")["ws"] is None   # setelan terakhir ikut terhapus
    assert keyed.post("/api/chart/owners", json={"action": "delete", "owner": P1}, headers=hd).json()["removed"]["chart_profile"] == 1
    for bad, code in (({"action": "delete", "owner": A}, 422), ({"action": "delete", "owner": "ip:1.2.3"}, 422),
                      ({"action": "nuke", "owner": I2}, 422)):
        assert keyed.post("/api/chart/owners", json=bad, headers=hd).status_code == code, bad
    assert keyed.post("/api/chart/owners", content=b"[]", headers={**hd, "Content-Type": "application/json"}).status_code == 400
    assert db.counts(A) == {sym: 1} and set(x["owner"] for x in keyed.get("/api/chart/owners", headers=ADM).json()["items"]) == {I2}


def test_cloudflare_header_from_a_lan_device_is_ignored(chartdb, keyed):
    from fastapi.testclient import TestClient
    from terminal import server
    with TestClient(server.app, follow_redirects=False, client=("192.168.1.50", 50000)) as lan:
        me = lan.get("/api/chart/me", headers={**USR, "CF-Connecting-IP": "203.0.113.7"}).json()
        assert me["owner"] == "ip:192.168.1.50"                                    # tidak bisa menyamar sebagai IP lain
        r = lan.post("/api/chart/drawings", json=_body("YAHOO:GC=F", drawing(1, 10)), headers={**USR, **CSRF, "CF-Connecting-IP": "203.0.113.7"})
        assert r.json()["saved"] == 1 and db.counts("ip:192.168.1.50") == {"YAHOO:GC=F": 1} and db.counts(I1) == {}


def test_admin_reads_futures_catalog_history_and_status(keyed):
    js = keyed.get("/chart/app.js", headers=ADM)
    assert js.status_code == 200 and "T.CA" in js.text
    d = keyed.get("/api/chart/symbols", headers=ADM).json()
    assert d["market"] == "futures" and len(d["items"]) >= 250 and d["v"] and set(d["classes"]) >= {"crypto", "forex", "metal", "bond"}
    assert d["alias"]["FX:EURUSD"] == "YAHOO:6E=F" and "src" not in d
    assert keyed.get(f"/api/chart/symbols?v={d['v']}", headers=ADM).json()["same"] is True
    u = keyed.get("/api/chart/symbols", headers=USR).json()
    assert u["v"] == d["v"] and u["items"] == d["items"]                          # pair & urutan sama untuk admin dan user
    h = keyed.get("/api/chart/history?sym=YAHOO:GC=F&tf=M15&limit=200", headers=ADM).json()
    assert (h["src"], h["cls"], h["kind"]) == ("yahoo", "metal", "fut") and len(h["bars"]) == 200
    jpy = keyed.get("/api/chart/history?sym=FUT:USDJPY&tf=H1&limit=100", headers=USR).json()
    assert jpy["kind"] == "fut" and len(jpy["bars"]) == 100 and 100 < jpy["bars"][-1][4] < 200
    assert "tidak dikenal" in keyed.get("/api/chart/history?sym=BINANCE:NOPEUSDT.P&tf=H1", headers=ADM).json()["error"]
    assert keyed.get("/api/chart/history?sym=bad%20sym&tf=H1", headers=ADM).status_code >= 400
    assert keyed.get("/api/chart/history?sym=BINANCE:BTCUSDT.P&tf=X9", headers=ADM).status_code >= 400
    assert keyed.get("/api/chart/stream?s=", headers=ADM).status_code == 422
    st = keyed.get("/api/chart/status", headers=ADM).json()
    assert st["catalog"]["n"] >= 250 and st["market"] == "futures" and "live" in st and isinstance(st["owners"], int)


def test_save_requires_csrf_header_and_valid_body(keyed, chartdb):
    item = {"id": "abcd1234", "tool": "trend", "pts": [{"t": 1.7e9, "p": 1.0}, {"t": 1.7e9 + 60, "p": 2.0}], "s": {}, "u": 5}
    body = {"sym": "BINANCE:ETHUSDT.P", "upsert": [item]}
    assert keyed.post("/api/chart/drawings", json=body, headers=ADM).status_code == 403              # tanpa header CSRF
    assert keyed.post("/api/chart/drawings", json=body, headers={**ADM, "X-Terminal-Chart": "0"}).status_code == 403
    assert keyed.post("/api/chart/workspace", json={"k": "main", "ws": {}, "u": 1}, headers=ADM).status_code == 403
    r = keyed.post("/api/chart/drawings", json=body, headers={**ADM, **CSRF})
    assert r.status_code == 200 and r.json()["saved"] == 1 and r.headers["cache-control"] == "no-store"
    got = keyed.get("/api/chart/drawings?sym=BINANCE:ETHUSDT.P", headers=ADM).json()
    assert [x["id"] for x in got["items"]] == ["abcd1234"] and got["rev"] > 0
    assert keyed.get("/api/chart/drawn", headers=ADM).json()["counts"]["BINANCE:ETHUSDT.P"] == 1
    for bad in ({"sym": "BINANCE:ETHUSDT.P", "upsert": [dict(item, pts=[{"t": "x", "p": 1}])]},
                {"sym": "BINANCE:ETHUSDT.P", "upsert": [dict(item, id="../etc")]},
                {"sym": "nope", "upsert": []}, {"sym": "BINANCE:ETHUSDT.P", "extra": 1},
                {"sym": "BINANCE:ETHUSDT.P", "upsert": {"id": "x"}}):
        assert keyed.post("/api/chart/drawings", json=bad, headers={**ADM, **CSRF}).status_code == 422, bad
    nan = b'{"sym":"BINANCE:ETHUSDT.P","upsert":[{"id":"abcd1235","tool":"trend","pts":[{"t":NaN,"p":1}],"u":5}]}'
    hj = {**ADM, **CSRF, "Content-Type": "application/json"}
    assert keyed.post("/api/chart/drawings", content=nan, headers=hj).status_code == 422
    assert keyed.post("/api/chart/drawings", content=b"bukan json", headers=hj).status_code == 400
    k = "w" + uuid.uuid4().hex[:8]
    assert keyed.post("/api/chart/workspace", json={"k": k, "ws": {"layout": "2v"}, "u": 50}, headers={**ADM, **CSRF}).json()["saved"]
    assert keyed.get(f"/api/chart/workspace?k={k}", headers=ADM).json()["ws"] == {"layout": "2v"}
    assert keyed.get("/api/chart/workspace?k=Bad!", headers=ADM).status_code == 422
    assert keyed.get("/api/chart/drawings?sym=BINANCE:ETHUSDT.P&since=nan", headers=ADM).status_code == 422


def test_backup_endpoints_csrf_and_roundtrip_stay_inside_the_owner(keyed, chartdb):
    db.save(A, "BINANCE:BTCUSDT.P", [drawing(1, 1000)])
    r = keyed.post("/api/chart/templates", json={"upsert": [tpl(1, 5)]}, headers=ADM)
    assert r.status_code == 403                                                    # tanpa header CSRF
    r = keyed.post("/api/chart/templates", json={"upsert": [tpl(1, 5)]}, headers={**ADM, **CSRF})
    assert r.status_code == 200 and r.json()["saved"] == 1
    assert keyed.post("/api/chart/templates", json={"upsert": [tpl(2, 5, name="")]}, headers={**ADM, **CSRF}).status_code == 422
    assert keyed.post("/api/chart/templates", json={"x": 1}, headers={**ADM, **CSRF}).status_code == 422
    assert [x["name"] for x in keyed.get("/api/chart/templates", headers=ADM).json()["items"]] == ["Setelan 1"]
    info = keyed.get("/api/chart/datainfo", headers=ADM).json()
    assert info["drawings"] == 1 and info["templates"] == 1 and info["import_max_mb"] == C.IMPORT_MAX_MB and "db" in info
    ex = keyed.get("/api/chart/export", headers=ADM)
    assert ex.status_code == 200 and "attachment" in ex.headers["content-disposition"] and ex.headers["cache-control"] == "no-store"
    raw = ex.content
    assert json.loads(raw)["counts"]["drawings"] == 1
    assert keyed.get("/api/chart/export?parts=nope", headers=ADM).status_code == 422
    db.save(A, "BINANCE:BTCUSDT.P", deletes=[{"id": "draw0001", "u": 5000}])
    hb = {**ADM, **CSRF, "Content-Type": "application/octet-stream"}
    assert keyed.post("/api/chart/import?dry=1", content=raw, headers=ADM).status_code == 403          # tanpa header CSRF
    pre = keyed.post("/api/chart/import?dry=1", content=raw, headers=hb).json()
    assert pre["dry"] and pre["merge"]["drawings"]["restored"] == 1 and not db.counts(A)
    done = keyed.post("/api/chart/import?mode=merge&parts=drawings", content=raw, headers=hb).json()
    assert done["merge"]["drawings"]["restored"] == 1 and "templates" not in done["merge"] and db.counts(A) == {"BINANCE:BTCUSDT.P": 1}
    assert keyed.post("/api/chart/import?mode=x", content=raw, headers=hb).status_code == 422
    assert keyed.post("/api/chart/import", content=b"halo", headers=hb).status_code == 422
    # user: cadangan admin diimpor ke data alamat IP-nya sendiri -> data admin tetap, alamat IP lain tidak melihatnya
    mine = keyed.get("/api/chart/datainfo", headers=_at("203.0.113.7")).json()
    assert mine["drawings"] == 0 and "db" not in mine and "auto" not in mine and mine["limits"]["drawings"] == C.USER_MAX_DRAWINGS
    hu = {**_at("203.0.113.7", csrf=True), "Content-Type": "application/octet-stream"}
    assert keyed.post("/api/chart/import", content=raw, headers={**_at("203.0.113.7"), "Content-Type": "application/octet-stream"}).status_code == 403
    res = keyed.post("/api/chart/import?mode=merge", content=raw, headers=hu).json()
    assert res["merge"]["drawings"]["added"] == 1 and res["merge"]["templates"]["added"] == 1
    assert db.counts(I1) == {"BINANCE:BTCUSDT.P": 1} and db.counts(A) == {"BINANCE:BTCUSDT.P": 1}
    assert len(db.tpl_load(A)["items"]) == 1 and len(db.tpl_load(I1)["items"]) == 1
    exu = json.loads(keyed.get("/api/chart/export", headers=_at("203.0.113.7")).content)
    assert exu["counts"]["drawings"] == 1 and exu["counts"]["templates"] == 1
    assert keyed.get("/api/chart/datainfo", headers=_at("198.51.100.2")).json()["drawings"] == 0


def test_import_size_limit(keyed, chartdb, monkeypatch):
    monkeypatch.setattr(C, "IMPORT_MAX_MB", 1)
    hb = {**ADM, **CSRF, "Content-Type": "application/octet-stream"}
    r = keyed.post("/api/chart/import?dry=1", content=b" " * (1048576 + 10), headers=hb)
    assert r.status_code == 413 and "terlalu besar" in r.json()["error"]

    def chunks():                                                                  # tanpa Content-Length (chunked): dibatasi saat dibaca
        for _ in range(3):
            yield b" " * 600000
    r = keyed.post("/api/chart/import?dry=1", content=chunks(), headers=hb)
    assert r.status_code == 422 and "terlalu besar" in r.json()["error"]


# ------------------------------------------------------------------------------------------------ realtime: hub + SSE
class _Cl:
    def __init__(self, syms):
        self.syms, self.got = set(syms), []

    def put(self, items):
        self.got.append(items)


def test_hub_merges_ticks_per_minute_drops_stale_and_filters_per_client():
    hub = L.Hub()
    a, b = _Cl({"BINANCE:AUSDT.P"}), _Cl({"BINANCE:BUSDT.P"})
    hub.clients |= {a, b}
    m = 1_800_000_000_000 - 1_800_000_000_000 % 60000
    hub.push("BINANCE:AUSDT.P", m + 1000, 10, 10, 10, 10, 1, 1)
    hub.push("BINANCE:AUSDT.P", m + 2000, 12, 12, 12, 12, 2, 1)
    hub.push("BINANCE:AUSDT.P", m + 3000, 9, 9, 9, 9, 3, 1)
    assert hub.push("BINANCE:AUSDT.P", m + 1500, 50, 50, 50, 50, 9, 1) is False    # tick basi tidak menimpa close
    hub.push("BINANCE:AUSDT.P", m + 61000, 11, 11, 11, 11, 1, 1)                     # menit berikutnya -> item baru
    hub.push("BINANCE:BUSDT.P", m + 5000, 7, 7, 7, 7, 0, 1)
    assert hub.flush() == 2 and hub.flush() == 0
    assert a.got == [[["BINANCE:AUSDT.P", m + 3000, 10, 12, 9, 9, 6, 3], ["BINANCE:AUSDT.P", m + 61000, 11, 11, 11, 11, 1, 1]]]
    assert b.got == [[["BINANCE:BUSDT.P", m + 5000, 7, 7, 7, 7, 0, 1]]]
    assert hub.stats["stale"] == 1 and hub.stats["pushed"] == 5
    snap = hub.snapshot(_Cl({"BINANCE:AUSDT.P", "BINANCE:BUSDT.P", "BINANCE:CUSDT.P"}))
    assert sorted(snap) == [["BINANCE:AUSDT.P", m + 61000, 11, 11, 11, 11, 0.0, 0], ["BINANCE:BUSDT.P", m + 5000, 7, 7, 7, 7, 0.0, 0]]


def test_yahoo_feed_inverts_usd_quoted_futures_bars():
    hub = L.Hub()
    f = L.YahooFeed(hub)
    t0 = 1_800_000_000 // 60 * 60
    res = {"timestamp": [t0, t0 + 60], "indicators": {"quote": [{"open": [0.0066, 0.00662], "high": [0.0067, 0.00665],
                                                                  "low": [0.0065, 0.0066], "close": [0.00662, 0.00664],
                                                                  "volume": [10, 20]}]}}
    assert f.emit("FUT:USDJPY", res, inv=True) == 1                               # pertama kali: hanya bar terbaru
    _m, t, o, h, l, c, v, n = hub.pending["FUT:USDJPY"][-1]
    assert t == (t0 + 60) * 1000 and (o, h, l, c) == pytest.approx((1 / 0.00662, 1 / 0.0066, 1 / 0.00665, 1 / 0.00664))
    assert h >= max(o, c) and l <= min(o, c) and v == 0.0


class _FakeWS:
    def __init__(self, url):
        self.url, self.sent, self.q = url, [], asyncio.Queue()

    async def send(self, text):
        self.sent.append(json.loads(text))

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self.q.get()
        if item is None:
            raise StopAsyncIteration
        return item


async def _until(cond, sec=3.0):
    end = time.time() + sec
    while not cond() and time.time() < end:
        await asyncio.sleep(0.01)
    return cond()


@pytest.mark.parametrize("kind,hosts,suffix", [("binance", "BINANCE_WS", ""), ("binancef", "BINANCE_FWS", ".P")])
async def test_binance_feed_subscribes_pairs_changed_during_handshake_and_reconnects(monkeypatch, kind, hosts, suffix):
    import sys
    import types
    gate, conns = asyncio.Event(), []

    class _Connect:
        def __init__(self, url, **kw):
            self.url = url

        async def __aenter__(self):
            await gate.wait()                                                   # handshake masih berjalan
            ws = _FakeWS(self.url)
            conns.append(ws)
            return ws

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setitem(sys.modules, "websockets", types.SimpleNamespace(connect=_Connect))
    monkeypatch.setattr(C, hosts, ["wss://fake-" + kind])
    btc, eth = "BINANCE:BTCUSDT" + suffix, "BINANCE:ETHUSDT" + suffix
    hub = L.Hub()
    hub._ensure()
    f = hub.feeds[kind]
    try:
        f.set({btc: "BTCUSDT"})
        await asyncio.sleep(0.05)
        f.set({btc: "BTCUSDT", eth: "ETHUSDT"})                                 # pair ditambah selama handshake
        gate.set()
        assert await _until(lambda: conns and conns[0].sent)
        ws = conns[0]
        assert ws.url == f"wss://fake-{kind}/stream?streams=btcusdt@aggTrade" and f.state["connected"]
        assert ws.sent == [{"method": "SUBSCRIBE", "params": ["ethusdt@aggTrade"], "id": 1}]
        ws.q.put_nowait(json.dumps({"stream": "ethusdt@aggTrade",
                                    "data": {"e": "aggTrade", "s": "ETHUSDT", "p": "3000.5", "q": "0.25", "T": 1_800_000_000_123}}))
        assert await _until(lambda: eth in hub.pending)
        assert hub.pending[eth][-1][1:] == [1_800_000_000_123, 3000.5, 3000.5, 3000.5, 3000.5, 0.25, 1]
        f.set({eth: "ETHUSDT"})                                                 # pair dilepas tanpa memutus koneksi
        assert await _until(lambda: len(ws.sent) == 2)
        assert ws.sent[-1] == {"method": "UNSUBSCRIBE", "params": ["btcusdt@aggTrade"], "id": 2} and len(conns) == 1
        ws.q.put_nowait(None)                                                   # server menutup koneksi -> sambung ulang
        assert await _until(lambda: len(conns) == 2)
        assert conns[1].url == f"wss://fake-{kind}/stream?streams=ethusdt@aggTrade" and conns[1].sent == []
    finally:
        f.stop()
    await asyncio.sleep(0.05)
    assert not [x for x in asyncio.all_tasks() if "_close_needed" in repr(x) or "_reader" in repr(x)]   # tanpa task yatim


def _ev(chunk):
    head, _, data = chunk.partition("\ndata: ")
    return head.replace("event: ", ""), json.loads(data)


async def test_sse_streams_merged_ticks_for_futures_pairs_and_keeps_feed_warm_after_close(world, monkeypatch):
    monkeypatch.setattr(C, "LIVE", True)
    monkeypatch.setattr(C, "PUSH_MS", 40)
    want = ["BINANCE:BTCUSDT.P", "YAHOO:6E=F", "FUT:USDJPY", "FX:EURCAD"]
    gen = L.sse(want, heartbeat=5)
    try:
        assert (await asyncio.wait_for(gen.__anext__(), 10)).startswith("retry:")
        kind, state = _ev(await asyncio.wait_for(gen.__anext__(), 10))
        assert kind == "st" and {s: state[s]["src"] for s in want} == {"BINANCE:BTCUSDT.P": "binancef", "YAHOO:6E=F": "yahoo",
                                                                        "FUT:USDJPY": "yahoo", "FX:EURCAD": "pyth"}
        assert L.hub.route["BINANCE:BTCUSDT.P"] == ("binancef", "BTCUSDT") and L.hub.route["FUT:USDJPY"] == ("yahoo", "1/6J=F")
        ticks, end = [], time.time() + 8
        while time.time() < end and {x[0] for x in ticks} != set(want):
            chunk = await asyncio.wait_for(gen.__anext__(), 8)
            if chunk.startswith("event: t"):
                ticks += _ev(chunk)[1]
        assert {x[0] for x in ticks} == set(want)
        for sid, t, o, h, l, c, v, n in ticks:
            assert h >= max(o, c) and l <= min(o, c) and t <= time.time() * 1000 + 1000 and n >= 1
        assert len(L.hub.clients) == 1 and set(L.hub.wanted()) == set(want)
        assert all(L.hub.feeds[k].state["connected"] for k in ("binancef", "yahoo", "pyth"))
        assert not L.hub.feeds["binance"].want                                    # perpetual tidak membuka feed spot
    finally:
        await gen.aclose()
    assert not L.hub.clients and set(L.hub.keep) == set(want)                 # masa tenggang: pindah chart tanpa jeda
    assert set(L.hub.wanted()) == set(want)


# ------------------------------------------------------------------------------------------------ frontend (statis)
def test_frontend_market_chart_tab_for_admin_and_user():
    idx = (WEB / "index.html").read_text()
    assert "v_chart.js" in idx and idx.index("v_chart.js") < idx.index("boot.js")
    core = (WEB / "core.js").read_text()
    assert "['chart'," not in core and "ADMIN_MODS" not in core                 # tidak ada menu CHART terpisah di sidebar
    mk = (WEB / "v_market.js").read_text()
    assert "{id:'chart',label:'Chart'}" in mk and "T.Views.marketChart(body,{asset})" in mk and "{id:'heatmap',label:'Heatmap'}" in mk
    v = (WEB / "v_chart.js").read_text()
    files = re.findall(r"'(chart/[a-z]+\.js)'", v)
    assert files == ["chart/engine.js", "chart/store.js", "chart/tools.js", "chart/tooldefs.js", "chart/props.js", "chart/app.js", "chart/data.js"]
    assert all((WEB / f).is_file() for f in files + ["chart/chart.css"])
    assert "T.role!=='admin'" not in v and "#market/chart" in v and "chart/me" in v   # admin & user; alamat lama #chart dialihkan
    st = (WEB / "chart" / "store.js").read_text()
    assert "'X-Terminal-Chart':'1'" in st and "owner_changed" in st and "'X-Chart-Owner'" in st and "CS.setOwner" in st   # CSRF, data per pemilik
    assert "ca-gate" not in v and "chart/profile" not in v and "need_profile" not in v                   # tanpa login profil chart
    app = (WEB / "chart" / "app.js").read_text()
    for t in ("candles", "bars", "line", "area", "heikin"):
        assert f"['{t}'," in app, t                                              # tombol gaya harga di bilah atas chart


def test_market_overview_tab_is_replaced_by_the_chart():
    """MARKET: tab Overview dihapus, Chart = tab bawaan. Isi Overview pindah ke chart: gaya harga (Line/Candle/Area/Bar/HA/
    Baseline...), Tabel data historis + unduh CSV, Bandingkan (garis %, pengganti Overlay %), dan aset dari ticker / dashboard /
    pencarian (T.openAsset) terbuka sebagai pair setara di chart. overview() lama hanya cadangan bila modul chart tidak ada."""
    mk = (WEB / "v_market.js").read_text()
    assert "let tab=CH?" in mk and "CH?{id:'chart',label:'Chart'}:{id:'overview',label:'Overview'}" in mk
    assert "let asset=T.pendingAsset||'';T.pendingAsset=null;" in mk
    v = (WEB / "v_chart.js").read_text()
    assert "CA.mount(host,me,{asset})" in v and "'#market/'+tab" in v
    app = (WEB / "chart" / "app.js").read_text()
    for s in ("const MAXC=3;", "history(pane){", "addCmp(p,id){", "delCmp(p,id){", "cmpMenu(anchor){", "_openAsset(name,load,final){",
              "Cat.uni[String(name).toUpperCase()]", "'Unduh CSV'", "'time_utc,open,high,low,close,volume'", "cmp:true",
              "this.bHist=", "this.bCmp="):
        assert s in app, s
    eng = (WEB / "chart" / "engine.js").read_text()
    assert "CE.asOf=" in eng and "cmpAt(s,i){" in eng and "_cmpCalc(){" in eng and "CE.cmpCols=" in eng
    assert C.MAX_STREAM_SYMS >= 4 * (1 + 3)                                     # 4 chart x (pair utama + 3 pembanding) realtime


NODE = shutil.which("node") or next((p for p in ("/opt/node22/bin/node",) if pathlib.Path(p).exists()), None)


@pytest.mark.skipif(not NODE, reason="node tidak tersedia")
def test_compare_line_is_an_as_of_join_without_future_leak():
    """Bandingkan: nilai pembanding di bar utama i = close bar pembanding terakhir yang DIBUKA <= waktu buka bar i (TF sama ->
    sudah tutup saat bar i tutup). Bar sesudah titik replay (lim) tidak pernah dipakai; celah data (akhir pekan futures vs
    kripto 24/7, bar hilang) memakai nilai terakhir yang sudah ada; normalisasi di bar pertama yang terlihat."""
    js = r"""
    globalThis.T={h:()=>null};require(process.argv[1]);const CE=T.CE,out=[];
    let seed=7;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647;
    const H=3600,t0=1767225600,B=[],Q=[];                      // 2026-01-01 00:00 UTC
    for(let i=0;i<600;i++){const c=100+i*0.1+rnd();B.push([t0+i*H,c,c+1,c-1,c,10])}
    for(let i=30;i<600;i++){const t=t0+i*H;if(new Date(t*1000).getUTCDay()===6||rnd()<0.1)continue;const c=50+rnd()*5;Q.push([t,c,c+1,c-1,c,5])}
    let bad=0;
    for(let k=0;k<2000;k++){const t=t0-2*H+Math.floor(rnd()*620*H);let j=-1;for(let m=0;m<Q.length;m++)if(Q[m][0]<=t)j=m;if(CE.asOf(Q,t)!==j)bad++}
    out.push(bad);
    const ch=Object.create(CE.Chart.prototype);Object.assign(ch,{bars:B,tf:'H1',cmp:[{id:'X',bars:Q}],_cmpV:[]});
    for(const [lim,a,b] of [[599,0,599],[599,200,450],[420,100,420],[420,380,420]]){
      ch.lim=lim;ch.vis=()=>[a,Math.min(b,lim)];
      const [x]=ch._cmpCalc();let e=0,n=0;
      if(x.a0+x.v.length-1>lim)e++;
      for(let k=0;k<x.v.length;k++){const i=x.a0+k,q=x.v[k],j=CE.asOf(Q,B[i][0]);
        if(j<0){if(!Number.isNaN(q))e++;continue}
        n++;if(q!==Q[j][4]||ch.cmpAt(ch.cmp[0],i)!==q)e++;
        if(CE.closeOf(Q[j][0],'H1')>CE.closeOf(B[i][0],'H1'))e++}
      const kb=x.a0+x.k;
      out.push([lim,a,b,n,e,kb>=a,Math.abs(x.v[x.k]*x.f-B[kb][4])<1e-9]);
    }
    const S=[[t0,1,1,1,1,0]];
    out.push([CE.tickInto(S,'H1',t0-1,2,2,2,2,1),CE.tickInto(S,'H1',t0+1800,2,3,0.5,2.5,1),S[0][4],
      CE.tickInto(S,'H1',t0+2*H+125,3,3,3,3,1),S.length,S[1][0]-t0]);
    console.log(JSON.stringify(out));
    """
    r = subprocess.run([NODE, "-e", js, str(WEB / "chart" / "engine.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out[0] == 0                                                          # pencarian biner as-of = pencarian linear
    for lim, a, b, n, e, base_visible, norm in out[1:5]:
        assert n > 0 and e == 0 and base_visible and norm, (lim, a, b, n, e)
    assert out[5] == [0, 1, 2.5, 2, 2, 7200]        # tick lama diabaikan; bar sama diperbarui; bar baru fase H1 yang sama


def test_chart_frontend_calls_only_existing_routes():
    # padanan test_all_menus untuk berkas chart: /api/chart/me|owners|drawings|... adalah rute biasa (bukan endpoint snapshot)
    from terminal import snapshots as SN
    from terminal.charts import routes as R                   # router chart (dipasang di server.app; diuji lewat HTTP di atas)
    routes = {r.path[5:] for r in R.router.routes if r.path.startswith("/api/chart/")}
    used = set()
    for f in sorted((WEB / "chart").glob("*.js")) + [WEB / "v_chart.js"]:
        s = f.read_text()
        used |= set(re.findall(r"\(\s*'(chart/[a-z/]+)'", s)) | set(re.findall(r"/api/(chart/[a-z/]+)", s))
    assert {"chart/me", "chart/owners", "chart/history", "chart/symbols", "chart/drawings", "chart/export",
            "chart/import", "chart/stream"} <= used and not ({"chart/profile", "chart/profiles"} & used)
    assert not (used - routes - set(SN.ENDPOINTS)), used - routes - set(SN.ENDPOINTS)


def test_chart_frontend_has_no_external_hosts_and_unique_keyframes():
    for f in sorted((WEB / "chart").iterdir()) + [WEB / "v_chart.js"]:
        s = f.read_text()
        assert not re.search(r"https?://", s), f.name           # semua data lewat server terminal: tanpa CDN / layanan luar
        assert "telegram" not in s.lower(), f.name
    names = lambda p: set(re.findall(r"@keyframes\s+([\w-]+)", p.read_text()))   # noqa: E731
    chart = names(WEB / "chart" / "chart.css")
    others = set().union(*(names(p) for p in WEB.glob("*.css")))
    assert chart and not (chart & others)


@pytest.mark.skipif(not NODE, reason="node tidak tersedia")
def test_chart_js_files_parse():
    for f in sorted((WEB / "chart").glob("*.js")) + [WEB / "v_chart.js"]:
        r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, f.name + "\n" + r.stderr
