"""TRAVEL ADVISORY AS (Departemen Luar Negeri AS, RSS publik, tanpa key) — KONTEKS risiko negara.

Level resmi: 1 Normal · 2 Waspada · 3 Pertimbangkan ulang · 4 JANGAN BEPERGIAN. Kenaikan level (mis. 2 -> 4) biasanya
mengikuti eskalasi keamanan (perang, kudeta, kerusuhan) dan sering disertai evakuasi staf kedutaan.
Terminal menyimpan level terakhir per negara (SQLite) dan mencatat PERUBAHAN level yang terlihat sejak terminal berjalan
(waktu = saat perubahan terlihat atau tanggal terbit RSS bila lebih awal; tidak pernah dari masa depan).
Dipakai: kartu di feed GEO (layer RISK) + tooltip. Tidak mengubah keputusan SIGNAL.
"""
import re
import time
from calendar import timegm

import feedparser

from ..http import get_text, cached
from .. import health, store

URL = "https://travel.state.gov/_res/rss/TAsTWs.xml"
health.mark_optional("travel.state.gov")
HDR = {"User-Agent": "MarketTerminal/1.0 (open-data client)"}
KEY = "advisory_us_v1"
KEEP_DAYS = 60
LABEL = {1: "Normal", 2: "Waspada", 3: "Pertimbangkan ulang", 4: "Jangan bepergian"}
_LV = re.compile(r"\bLevel\s*([1-4])\b", re.I)


def parse(text):
    """RSS -> {negara: {level, title, link, ts}}. Judul resmi: '<Negara> - Level N: <teks>'. Tanpa level -> dilewati."""
    fp = feedparser.parse(text or "")
    out = {}
    for e in fp.entries or []:
        title = str(e.get("title") or "").strip()
        m = _LV.search(title)
        if not m:
            continue
        country = re.split(r"\s+[-–—]\s+Level", title, maxsplit=1, flags=re.I)[0].strip()[:80]
        if not country:
            continue
        tt = e.get("published_parsed") or e.get("updated_parsed")
        ts = float(timegm(tt)) if tt else None
        link = str(e.get("link") or "")
        lvl = int(m.group(1))
        cur = out.get(country)
        if cur is None or (ts or 0) > (cur["ts"] or 0):
            out[country] = dict(level=lvl, label=LABEL[lvl], title=title[:140], ts=ts,
                                link=link if link.startswith("https://travel.state.gov/") else None)
    return out


def track(levels, state, now=None):
    """Bandingkan dengan level tersimpan -> state baru {levels:{negara:level}, changes:[...]} (perubahan terbaru dulu)."""
    now = time.time() if now is None else now
    state = dict(state or {})
    prev = dict(state.get("levels") or {})
    changes = list(state.get("changes") or [])
    for c, d in levels.items():
        old = prev.get(c)
        if old is not None and old != d["level"]:
            when = min(now, d["ts"]) if d.get("ts") and d["ts"] >= now - 7 * 86400 else now
            changes.append(dict(country=c, frm=old, to=d["level"], ts=when, up=d["level"] > old))
        prev[c] = d["level"]
    cut = now - KEEP_DAYS * 86400
    changes = sorted([x for x in changes if x["ts"] >= cut and x["ts"] <= now], key=lambda x: -x["ts"])[:60]
    return dict(levels=prev, changes=changes)


@cached(3 * 3600, persist=True, stale_ok=48 * 3600)
async def levels():
    txt = await get_text(URL, headers=HDR, retries=1, quiet=True)
    out = parse(txt)
    if not out:
        raise ValueError("travel advisory: kosong")
    return out


async def summary(now=None):
    now = time.time() if now is None else now
    try:
        lv = await levels()
    except Exception:
        lv = None
    st = store.kv_get(KEY, {}) or {}
    if lv:
        st = track(lv, st, now)
        try:
            store.kv_set(KEY, st)
        except Exception:
            pass
    if not lv:
        return dict(ok=False, changes=st.get("changes") or [], source="US State Dept (travel.state.gov)")
    l4 = sorted([dict(country=c, **d) for c, d in lv.items() if d["level"] == 4], key=lambda x: x["country"])
    l3 = sorted([dict(country=c, **d) for c, d in lv.items() if d["level"] == 3], key=lambda x: x["country"])
    recent = sorted([dict(country=c, **d) for c, d in lv.items() if d.get("ts") and now - d["ts"] <= 14 * 86400 and d["ts"] <= now],
                    key=lambda x: -x["ts"])[:12]
    cnt = {k: sum(1 for d in lv.values() if d["level"] == k) for k in (1, 2, 3, 4)}
    return dict(ok=True, l4=l4, l3=l3, recent=recent, changes=st.get("changes") or [], count=cnt, n=len(lv),
                levels={c: d["level"] for c, d in lv.items()}, source="US State Dept (travel.state.gov)")
