"""Klien HTTP bersama memulihkan diri dari kebocoran slot pool httpcore 1.0.x di balik proxy HTTP (HTTPS_PROXY).

Terukur: bila TLS ke target gagal SETELAH CONNECT lewat proxy (terowongan diputus), slot pool tidak dikembalikan. Dengan pool
habis, SEMUA permintaan HTTPS ke SEMUA host (termasuk yang sehat) gagal PoolTimeout selamanya. Uji memakai proxy palsu lokal."""
import asyncio

import httpx
import pytest

from terminal import health, http as H


async def _proxy_drops_tunnel(reader, writer):
    try:
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")     # lalu terowongan diputus -> TLS ke target EOF
        await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()


@pytest.fixture()
def small_pool(monkeypatch):
    for k in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy", "HTTPS_PROXY", "https_proxy"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(H, "MAX_CONNECTIONS", 2)
    monkeypatch.setattr(H, "MAX_KEEPALIVE", 1)
    monkeypatch.setattr(H, "POOL_TIMEOUT", 0.3)
    monkeypatch.setattr(H, "POOL_CLOSE_GRACE", 0.05)
    monkeypatch.setattr(H, "POOL", dict(timeouts=0, resets=0, last_reset=None))
    monkeypatch.setattr(H, "_pool_to", [])

    async def none(*a, **k):
        return None
    monkeypatch.setattr(H, "_via_doh", none)              # uji hanya pool: tanpa cadangan DoH / TLS Chrome
    monkeypatch.setattr(H, "_impersonated", none)
    health.reset()
    H._strikes.clear(), H._cool.clear(), H._throttle.clear()
    monkeypatch.setattr(H, "_client", None)
    yield
    health.reset()
    H._strikes.clear(), H._cool.clear(), H._throttle.clear()


async def test_shared_client_recovers_from_leaked_pool_behind_proxy(small_pool, monkeypatch):
    proxy = await asyncio.start_server(_proxy_drops_tunnel, "127.0.0.1", 0)
    monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{proxy.sockets[0].getsockname()[1]}")
    try:
        for host in ("a.invalid", "b.invalid"):                          # 2 kegagalan TLS lewat proxy = 2 slot bocor (pool 2)
            with pytest.raises(httpx.ConnectError):
                await H.fetch(f"https://{host}/x", retries=0, quiet=True)
        old = H.client()
        with pytest.raises(httpx.PoolTimeout):                           # pool HTTPS habis: permintaan lain tidak dapat slot
            await H.fetch("https://c.invalid/x", retries=2, quiet=True)  # 2 PoolTimeout (ulangan timeout dibatasi 1x)
        assert H.POOL["resets"] == 0 and H.client() is old
        # PoolTimeout ke-3 -> klien diganti -> ulangan memakai pool baru: permintaan SAMPAI ke proxy lagi (ConnectError dari
        # terowongan yang diputus, bukan PoolTimeout) = slot pool tersedia kembali
        with pytest.raises(httpx.ConnectError):
            await H.fetch("https://d.invalid/x", retries=2, quiet=True)
        assert H.POOL["resets"] == 1 and H.POOL["timeouts"] == 3 and H.client() is not old
        await asyncio.sleep(0.2)
        assert old.is_closed                                             # klien lama ditutup setelah masa tenggang
    finally:
        await H.client().aclose()
        proxy.close()


async def test_pool_timeout_counts_as_local_trouble_not_source_failure(small_pool, monkeypatch):
    proxy = await asyncio.start_server(_proxy_drops_tunnel, "127.0.0.1", 0)
    monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{proxy.sockets[0].getsockname()[1]}")
    try:
        for host in ("a.invalid", "b.invalid"):
            with pytest.raises(httpx.ConnectError):
                await H.fetch(f"https://{host}/x", retries=0, quiet=True)
        with pytest.raises(httpx.PoolTimeout):
            await H.fetch("https://healthy.example/x", retries=0)
        h = next(x for x in health.snapshot()["hosts"] if x["host"] == "healthy.example")
        assert h.get("local_fail") == 1 and not h.get("fail") and not H.cooling("healthy.example")
    finally:
        await H.client().aclose()
        proxy.close()


async def test_isolated_pool_timeouts_do_not_reset(small_pool):
    c = H.client()
    assert H._pool_timeout() is False and H._pool_timeout() is False and H.client() is c
    H._pool_to[:] = [t - H.POOL_RESET_WINDOW - 1 for t in H._pool_to]  # di luar jendela: tidak dihitung
    assert H._pool_timeout() is False and H.client() is c
    assert H._pool_timeout() is False and H._pool_timeout() is True and H.client() is not c
    await asyncio.sleep(0.1)
    assert c.is_closed
    await H.client().aclose()
