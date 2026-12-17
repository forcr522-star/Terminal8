"""GPR index: data resmi AI-GPR (kolom & tanggal tervalidasi, umur data, terlambat) + GPR LIVE dari berita 24 jam (tanpa data masa depan)."""
import asyncio
import time

import numpy as np
import pandas as pd
import pytest

from terminal.providers import gpr
from terminal.signals import fundamental as F


def run(c):
    return asyncio.run(c)


DAYS = pd.date_range("2026-01-01", periods=300)
VALS = 100 + 25 * np.sin(np.arange(300) / 20)
TODAY = "2026-10-30"


@pytest.mark.parametrize("csv,col", [
    ("date,GPR_AI,GPR_AI_ACT,GPR_AI_THREAT,n_articles\n" + "\n".join(f"{d:%Y-%m-%d},{x:.2f},{x * .4:.2f},{x * .6:.2f},{int(3000 + x)}" for d, x in zip(DAYS, VALS)), "GPR_AI"),
    ("DAY,N10D,GPRD,GPRD_ACT,GPRD_THREAT,GPRD_MA7\n" + "\n".join(f"{d:%Y%m%d},{int(3000 + x)},{x:.2f},{x * .4:.2f},{x * .6:.2f},{x:.2f}" for d, x in zip(DAYS, VALS)), "GPRD"),
    ("Date,count,gpr_index\n" + "\n".join(f"{d:%m/%d/%Y},{int(3000 + x)},{x:.2f}" for d, x in zip(DAYS, VALS)), "gpr_index"),
])
def test_official_csv_picks_gpr_column_not_components_or_counts(csv, col):
    d = gpr.parse(csv, today=TODAY)
    assert d["col"] == col and d["asof"] == "2026-10-27" and d["latest"] == pytest.approx(VALS[-1], abs=0.01)
    assert d["level"] == gpr.level(d["latest"]) and len(d["series"]) == 300


def test_unknown_columns_raise_instead_of_showing_wrong_series():
    with pytest.raises(ValueError):
        gpr.parse("date,foo,bar\n" + "\n".join(f"{d:%Y-%m-%d},{int(3000 + x)},{x:.4f}" for d, x in zip(DAYS, VALS)), today=TODAY)


def test_future_and_empty_rows_dropped():
    rows = [f"{d:%Y-%m-%d},{x:.2f}" for d, x in zip(DAYS, VALS)] + ["2027-05-01,999", "2026-10-28,"]
    d = gpr.parse("date,GPR_AI\n" + "\n".join(rows), today=TODAY)
    assert d["asof"] == "2026-10-27" and d["latest"] < 999


def test_refreshed_hourly_and_age():
    assert gpr.daily._ttl == 3600
    now = time.mktime(time.strptime("2026-10-30 12:00", "%Y-%m-%d %H:%M"))
    assert gpr.age_days("2026-10-27", now) == 3


@pytest.mark.parametrize("title,geo", [
    ("Russia launches missile attack on Kyiv", True), ("Israel strikes Hezbollah targets", True), ("Houthi attack disrupts Red Sea shipping", True),
    ("Iran threatens retaliation after attack", True), ("Gencatan senjata Gaza disepakati", True),
    ("US-China trade war escalates", False), ("Heart attack risk rises", False), ("Stocks rocket higher on earnings", False),
    ("Nuclear power plant restarts in Japan", False), ("Cyberattack hits bank", False), ("Fed holds rates steady", False),
])
def test_geopolitical_headline_classifier(title, geo):
    assert gpr.is_geo(title) is geo


def _rows(days, shares, now, per_day=100, live_share=None):
    """Berita sintetis: per hari `per_day` judul, porsi geopolitik = share hari itu; 24 jam terakhir = live_share."""
    out = []
    for i, (d, sh) in enumerate(zip(days, shares)):
        t0 = int(pd.Timestamp(d).timestamp()) + 3600
        k = int(round(sh * per_day))
        out += [(t0 + j * 60, "Missile strike hits border town" if j < k else "Stocks edge higher as earnings beat") for j in range(per_day)]
    if live_share is not None:
        k = int(round(live_share * per_day))
        out = [r for r in out if now - r[0] > 86400]
        out += [(int(now) - 600 - j * 300, "Troops mass near border" if j < k else "Bond yields steady") for j in range(per_day)]
    return out


def test_live_nowcast_regression_calibrated_to_official_scale():
    now = pd.Timestamp("2026-10-30 12:00").timestamp()
    days = pd.date_range("2026-09-20", "2026-10-28")
    official = [100 + 400 * (0.05 + 0.03 * np.sin(i / 4)) for i in range(len(days))]          # GPR = 100 + 400*share
    shares = [0.05 + 0.03 * np.sin(i / 4) for i in range(len(days))]
    off = dict(series=[dict(d=f"{d:%Y-%m-%d}", v=v) for d, v in zip(days, official)], avg30=float(np.mean(official[-30:])))
    lv = gpr.nowcast(_rows(days, shares, now, live_share=0.15), off, now=now)
    assert lv["method"] == "regresi" and lv["r"] > 0.95 and lv["fit_days"] >= 30
    assert lv["share24"] == pytest.approx(0.15) and lv["value"] == pytest.approx(100 + 400 * 0.15, rel=0.05)
    assert lv["n24"] == 100 and lv["geo24"] == 15 and lv["top"] and lv["level"] == gpr.level(lv["value"])


def test_live_nowcast_ratio_fallback_and_minimum_news():
    now = pd.Timestamp("2026-10-30 12:00").timestamp()
    days = pd.date_range("2026-10-10", "2026-10-28")
    rows = _rows(days, [0.05] * len(days), now, live_share=0.10)
    lv = gpr.nowcast(rows, dict(series=[], avg30=110.0), now=now)                 # belum ada riwayat GPR resmi yang tumpang tindih
    assert lv["method"] == "rasio" and lv["value"] == pytest.approx(220.0, rel=0.05)
    assert gpr.nowcast(rows[-30:], dict(avg30=110.0), now=now) is None            # < 40 berita dalam 24 jam: tidak menebak


def test_live_nowcast_ignores_future_news():
    now = pd.Timestamp("2026-10-30 12:00").timestamp()
    days = pd.date_range("2026-10-10", "2026-10-28")
    rows = _rows(days, [0.05] * len(days), now, live_share=0.05)
    future = [(int(now) + 7200 + j, "War breaks out") for j in range(500)]
    assert gpr.nowcast(rows + future, dict(series=[], avg30=110.0), now=now)["value"] == gpr.nowcast(rows, dict(series=[], avg30=110.0), now=now)["value"]


def _off(asof):
    return dict(latest=130.0, level="HIGH", change=1.0, change_pct=0.8, asof=asof, avg30=120.0, avg90=110.0, hi180=150.0, lo180=90.0,
                series=[dict(d=asof, v=130.0)])


def test_overview_flags_stale_official_and_bot_switches_to_live(monkeypatch):
    old = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 20 * 86400))

    async def daily():
        return _off(old)

    async def live(off=None):
        return dict(value=160.0, level="EXTREME", method="rasio", share24=0.1, n24=200, geo24=20, top=[])
    monkeypatch.setattr(gpr, "daily", daily)
    monkeypatch.setattr(gpr, "live", live)
    g = run(gpr.overview())
    assert g["stale"] and g["age_days"] >= 20 and g["live"]["value"] == 160.0
    assert gpr.effective(g) == (160.0, "GPR live (berita 24 jam)")
    s, _, drv = F.score_drivers(F.entity("Gold"), dict(policy={}, overview=[], regime={}, cot={}, retail=None, gpr=g, news=None), "intraday")
    d = next(x for x in drv if x["key"] == "gpr")
    assert "GPR live" in d["text"] and d["score"] > 0                               # emas = safe-haven saat risiko naik
    fresh = dict(_off(time.strftime("%Y-%m-%d", time.gmtime())), stale=False, live=None)
    assert gpr.effective(fresh) == (130.0, "GPR")
    assert gpr.effective(dict(g, live=None)) is None                               # resmi basi & tanpa LIVE: tidak dipakai bot


def test_overview_without_official_uses_live_only(monkeypatch):
    async def daily():
        raise RuntimeError("HTTP 503")

    async def live(off=None):
        return dict(value=140.0, level="HIGH", method="rasio", share24=0.08, n24=120, geo24=10, top=[])
    monkeypatch.setattr(gpr, "daily", daily)
    monkeypatch.setattr(gpr, "live", live)
    g = run(gpr.overview())
    assert g["latest"] is None and g["live"]["value"] == 140.0 and g["stale"] and "503" in g["error"]

    async def nolive(off=None):
        return None
    monkeypatch.setattr(gpr, "live", nolive)
    with pytest.raises(ValueError):
        run(gpr.overview())


def test_dashboard_and_geo_api_carry_date_age_and_live(client):
    d = client.get("/api/dashboard").json()["gpr"]
    assert d["asof"] and d["age_days"] == 0 and d["stale"] is False and "live" in d and d["spark"]
    g = client.get("/api/geo/overview").json()["gpr"]
    assert g["latest"] == 135.0 and "stale" in g
