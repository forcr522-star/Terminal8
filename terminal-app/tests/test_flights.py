"""GOD EYES: pesawat area (adsb.fi / airplanes.live) — parsing, pembulatan area, cache bersama, pembatas laju, cadangan."""
import asyncio
import time

import pytest

from terminal.providers import flights as F

SAMPLE = {"now": 1797356008.001, "resultCount": 4, "aircraft": [
    {"hex": "A64D32", "flight": "N505H   ", "r": "N505H", "t": "b505", "desc": "BELL 505 JetRanger X", "ownOp": "TURNING INC",
     "alt_baro": 800, "gs": 88.0, "track": 201.32, "squawk": "0430", "category": "A7", "lat": 51.512565, "lon": -0.842285, "seen_pos": 0.4},
    {"hex": "43c6f1", "flight": "RRR123", "t": "A400", "dbFlags": 1, "alt_baro": "ground", "gs": 3, "true_heading": 87.5,
     "lat": 51.47, "lon": -0.45, "seen_pos": 2},
    {"hex": "abcdef", "alt_baro": 35000, "lat": 52.0, "lon": 0.1, "seen_pos": 600},      # posisi terlalu tua -> dibuang
    {"hex": "nopos", "alt_baro": 1000},                                                    # tanpa posisi -> dibuang
]}


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    F._cache.clear()
    F._inflight.clear()
    F._gate.update(next=0.0, loop=None, lock=None)
    monkeypatch.setattr(F, "MIN_GAP", 0.0)
    yield
    F._cache.clear()
    F._inflight.clear()


def test_compact_parses_readsb_rows():
    rows = F.compact(SAMPLE)
    assert len(rows) == 2
    a, b = rows
    assert a[0] == "a64d32" and abs(a[1] - 51.512565) < 1e-4 and abs(a[2] + 0.842285) < 1e-4 and a[3] == 800 and a[4] == 88 and a[5] == 201.3
    assert a[6] == "N505H" and a[7] == "B505" and a[8] == "N505H" and a[9] == 0 and a[10] == "0430"
    assert a[12] == "BELL 505 JetRanger X" and a[13] == "TURNING INC" and a[14] == "A7"
    assert b[3] == 0 and b[5] == 87.5 and b[9] == 1                # darat = 0 ft, arah dari true_heading, militer (dbFlags bit 0)
    assert b[15] == "TRANSPORT" and a[15] is None                  # peran militer (A400) seperti layer AIRPLANE; sipil tanpa peran
    # format airplanes.live ('ac') sama
    assert F.compact({"ac": SAMPLE["aircraft"][:1]})[0][0] == "a64d32"


def test_quantize_shares_nearby_views_and_wraps_longitude():
    k = F.quantize(51.47, -0.45, 20)
    assert k[2] == 25 and F.quantize(k[0] + 0.02, k[1] - 0.02, 24) == k       # geser sedikit -> area yang sama
    lat, lon, r = F.quantize(10, 190, 300)
    assert r == 250 and -180 <= lon < 180 and abs(lon - (-170)) <= 1.1         # radius dibatasi, bujur dinormalkan
    assert F.quantize(0, 0, 0.2)[2] == F.STEPS[0]
    assert F.quantize(89.9, 0, 50)[0] <= 85


async def test_area_is_shared_and_cached(monkeypatch):
    calls = []

    async def fake(url, **kw):
        calls.append(url)
        await asyncio.sleep(0.01)
        return SAMPLE
    monkeypatch.setattr(F, "get_json", fake)
    r1, r2 = await asyncio.gather(F.area(51.47, -0.45, 20), F.area(51.48, -0.46, 22))
    assert len(calls) == 1 and "opendata.adsb.fi" in calls[0]                # satu permintaan untuk dua penonton
    assert r1["n"] == 2 and r1["src"] == "adsb.fi" and r1["stale"] is False and r2["ac"] == r1["ac"]
    r3 = await F.area(51.47, -0.45, 20)
    assert len(calls) == 1 and r3["age"] >= 0 and r3["stale"] is False       # masih segar -> dari cache


async def test_falls_back_to_second_source_then_serves_stale(monkeypatch):
    seen = []

    async def flaky(url, **kw):
        seen.append(url)
        if "adsb.fi" in url:
            raise RuntimeError("adsb.fi down")
        return {"ac": SAMPLE["aircraft"][:1], "now": 1797356008000}
    monkeypatch.setattr(F, "get_json", flaky)
    r = await F.area(40.0, -74.0, 50)
    assert r["src"] == "airplanes.live" and r["n"] == 1 and any("airplanes.live" in u for u in seen)
    assert abs(r["ts"] - 1797356008.0) < 1                                     # 'now' milidetik dinormalkan ke detik

    async def dead(url, **kw):
        raise RuntimeError("semua mati")
    monkeypatch.setattr(F, "get_json", dead)
    key = F.quantize(40.0, -74.0, 50)
    F._cache[key] = (time.time() - 30, F._cache[key][1])                      # kedaluwarsa tetapi masih < STALE
    r = await F.area(40.0, -74.0, 50)
    assert r["stale"] is True and r["n"] == 1 and r["age"] >= 30
    F._cache.clear()
    r = await F.area(40.0, -74.0, 50)
    assert r["stale"] is True and r["n"] == 0 and r["ac"] == [] and r["error"]


async def test_rate_gate_never_exceeds_source_limit(monkeypatch):
    monkeypatch.setattr(F, "MIN_GAP", 0.2)
    monkeypatch.setattr(F, "MAX_WAIT", 0.5)
    stamps = []

    async def fake(url, **kw):
        stamps.append(time.monotonic())
        return SAMPLE
    monkeypatch.setattr(F, "get_json", fake)
    # 5 area berbeda sekaligus: maks. 3 lolos (0 / 0,2 / 0,4 dtk), sisanya antrean penuh -> kosong + stale (tanpa hasil lama)
    res = await asyncio.gather(*(F.area(10 * i, 10 * i, 25) for i in range(5)))
    assert len(stamps) == 3
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    assert all(g >= 0.18 for g in gaps)
    assert sum(1 for r in res if r["n"] == 2) == 3 and sum(1 for r in res if r["stale"] and r["n"] == 0) == 2


def test_endpoint_validates_and_returns_rows(client, monkeypatch):
    async def fake(url, **kw):
        return SAMPLE
    monkeypatch.setattr(F, "get_json", fake)
    r = client.get("/api/geo/flights", params={"lat": 51.47, "lon": -0.45, "r": 30})
    assert r.status_code == 200
    d = r.json()
    assert d["n"] == 2 and d["r"] == 50 and len(d["ac"][0]) == 16
    assert client.get("/api/geo/flights", params={"lat": 120, "lon": 0}).status_code == 422
    g = client.get("/api/geo/godeye").json()
    assert g["ion"] is None and g["terrain"] == "terrarium" and "photoreal" not in g      # gedung 3D tidak dipakai lagi


def test_godeye_token_is_passed_through_when_configured(client, monkeypatch):
    from terminal import config
    monkeypatch.setattr(config, "CESIUM_ION_TOKEN", "eyJ-test-token")
    g = client.get("/api/geo/godeye").json()
    assert g["ion"] == "eyJ-test-token" and g["terrain"] == "ion" and "photoreal" not in g


def test_cesium_vendor_is_local_versioned_and_cached(client):
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent / "terminal" / "web" / "vendor"
    d = next(root.glob("cesium-*"))
    assert (d / "Cesium.js").exists() and (d / "Workers").is_dir() and (d / "LICENSE.md").exists()
    r = client.get("/vendor/" + d.name + "/Workers/createPolygonGeometry.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert "immutable" in r.headers.get("cache-control", "")
    w = client.get("/vendor/" + d.name + "/ThirdParty/draco_decoder.wasm")
    assert w.status_code == 200 and w.headers["content-type"] == "application/wasm"
    assert "immutable" not in client.get("/vendor/" + d.name + "/tidak-ada.js").headers.get("cache-control", "")
