import math
import re
import time
from ..providers import news as N
from ..analytics import sentiment as S

THEMES = [
    dict(id="oil_supply", kw=["opec", "crude", "oil prices", "brent", "hormuz", "tanker", "oil supply", "oil output", "wti"], region="Commodity", title="Pasokan Minyak & Harga Energi", asset="Commodity",
         fx={"Brent Oil": 1, "Crude Oil WTI": 1, "USDCAD": -1, "Inflation Expectation": 1}, text="Pergerakan harga minyak mengubah ekspektasi inflasi dan arus perdagangan energi; importir energi tertekan sementara eksportir diuntungkan."),
    dict(id="fed", kw=["federal reserve", "fed ", "fomc", "powell", "rate cut", "rate hike", "treasury yield"], region="United States", title="Arah Kebijakan The Fed", asset="Rates",
         fx={"US 10Y": 1, "USD Index": 1, "Gold": -1, "US100": -1}, text="Sinyal kebijakan The Fed menggeser ekspektasi suku bunga, yield obligasi AS dan penguatan dolar."),
    dict(id="us_equity", kw=["wall street", "s&p 500", "nasdaq", "dow jones", "stocks rally", "stock market", "equities"], region="United States", title="Pasar Saham AS", asset="Equity",
         fx={"US500": 1, "US100": 1, "US30": 1, "VIX": -1}, text="Sentimen risiko di pasar saham AS menjadi acuan selera risiko global."),
    dict(id="us_inflation", kw=["inflation", "cpi", "pce", "consumer prices", "producer prices"], region="United States", title="Data Inflasi & Harga", asset="Macro",
         fx={"US 10Y": 1, "USD Index": 1, "Gold": -1}, text="Data harga yang lebih panas dari perkiraan menaikkan yield dan menekan aset berdurasi panjang."),
    dict(id="jobs", kw=["jobs report", "payroll", "unemployment", "jobless claims", "labor market"], region="United States", title="Pasar Tenaga Kerja AS", asset="Macro",
         fx={"USD Index": 1, "US 10Y": 1, "US500": 1}, text="Kondisi tenaga kerja memengaruhi jalur pemangkasan suku bunga dan arah dolar."),
    dict(id="ecb_euro", kw=["ecb", "lagarde", "euro zone", "eurozone", "bund", "european central bank"], region="Europe", title="Kebijakan ECB & Zona Euro", asset="Rates",
         fx={"EURUSD": 1, "Bund 10Y": 1, "DAX30": -1}, text="Keputusan dan sinyal ECB menggeser valuasi euro dan ekuitas Eropa."),
    dict(id="boe_uk", kw=["bank of england", "boe", "gilt", "sterling", "uk inflation"], region="Europe", title="Bank of England & Poundsterling", asset="Rates",
         fx={"GBPUSD": 1, "FTSE100": -1}, text="Arah kebijakan BoE dan yield gilt menentukan tekanan pada poundsterling."),
    dict(id="boj_yen", kw=["bank of japan", "boj", "yen", "nikkei", "ueda"], region="Asia", title="Bank of Japan & Yen", asset="FX",
         fx={"USDJPY": -1, "Nikkei225": -1}, text="Normalisasi kebijakan BoJ memengaruhi yen, carry trade dan ekuitas Jepang."),
    dict(id="china", kw=["china economy", "pboc", "yuan", "china stimulus", "beijing", "china exports", "china's"], region="Asia", title="Ekonomi & Stimulus China", asset="Equity",
         fx={"HK50": 1, "CSI1000": 1, "Copper": 1, "AUDUSD": 1}, text="Stimulus dan data ekonomi China menentukan permintaan komoditas dan sentimen pasar Asia."),
    dict(id="midEast", kw=["iran", "israel", "gaza", "houthi", "red sea", "yemen", "strait"], region="Middle East", title="Eskalasi Timur Tengah", asset="Geopolitical",
         fx={"Gold": 1, "Brent Oil": 1, "USDCHF": -1, "US500": -1}, text="Eskalasi konflik mendorong aset safe-haven dan premi risiko pasokan energi."),
    dict(id="ukraine", kw=["ukraine", "russia", "kyiv", "moscow", "nato", "sanctions on russia"], region="Europe", title="Perang Rusia–Ukraina", asset="Geopolitical",
         fx={"Wheat": 1, "Natural Gas": 1, "EURUSD": -1}, text="Perkembangan perang dan sanksi memengaruhi pasokan gas, biji-bijian dan sentimen Eropa."),
    dict(id="crypto", kw=["bitcoin", "ethereum", "crypto", "stablecoin", "spot etf", "solana"], region="Crypto", title="Pasar Kripto", asset="Crypto",
         fx={"Bitcoin": 1, "Ethereum": 1, "Solana": 1}, text="Arus ETF dan regulasi menentukan sentimen aset kripto."),
    dict(id="gold", kw=["gold price", "gold rally", "bullion", "safe haven", "gold hits"], region="Commodity", title="Emas & Aset Safe-Haven", asset="Commodity",
         fx={"Gold": 1, "Silver": 1, "USD Index": -1}, text="Permintaan safe-haven dan ekspektasi suku bunga riil menggerakkan emas."),
    dict(id="tech_ai", kw=["nvidia", "artificial intelligence", "ai stocks", "semiconductor", "chipmaker", "big tech"], region="United States", title="Teknologi & AI", asset="Equity",
         fx={"US100": 1, "Nvidia": 1}, text="Siklus belanja AI dan laporan keuangan big tech menentukan arah indeks teknologi."),
    dict(id="tariff", kw=["tariff", "trade war", "trade deal", "export controls", "trade talks"], region="Global", title="Tarif & Perang Dagang", asset="Macro",
         fx={"USDCNY": 1, "US500": -1, "Copper": -1}, text="Kebijakan tarif menekan perdagangan global dan rantai pasok."),
    dict(id="indonesia", kw=["ihsg", "rupiah", "bank indonesia", "bi rate", "indonesia economy", "danantara", "saham indonesia"], region="Indonesia", title="Pasar Indonesia (IHSG & Rupiah)", asset="Equity",
         fx={"IDX Composite": 1, "USDIDR": -1}, text="Arus asing, kebijakan BI dan sentimen global menentukan IHSG dan rupiah."),
]
_N = re.compile(r"[^a-z0-9 .&%/-]")

# ------------------------------------------------------------------------------------------------ polaritas per tema
# Arah di `fx` berlaku untuk polaritas +1. Dulu arah diambil dari SENTIMEN judul -> terbalik untuk tema konflik & makro:
# "Missile strike hits port" (sentimen negatif) membuat Gold BEARISH dan US500 BULLISH, "inflation hotter than expected"
# membuat yield BEARISH. Kini tiap tema punya kata kunci polaritasnya sendiri; sentimen hanya untuk tema harga langsung.
ESC = ["attack", "attacks", "strike", "strikes", "airstrike", "missile", "missiles", "drone", "drones", "killed", "kills", "explosion", "blast",
       "seized", "seize", "seizes", "blockade", "invasion", "invade", "offensive", "shelling", "escalat", "war", "troops", "retaliat", "sanction",
       "hits", "mine", "threat", "threatens", "nuclear", "mobiliz", "closes", "closure", "shot down", "bomb", "bombing", "raid", "clashes"]
DEESC = ["ceasefire", "cease-fire", "truce", "peace", "talks", "negotiat", "deal", "agreement", "de-escalat", "withdraw", "pullback", "pull back",
         "release", "released", "reopen", "reopens", "eases", "easing tensions", "calm", "resume", "resumes", "hostages freed", "lifts sanctions"]
POL = {
    "oil_supply": dict(up=["output cut", "cuts output", "cut output", "production cut", "disrupt", "outage", "attack", "sanction", "shortage", "draw",
                           "seized", "blockade", "halt", "explosion", "fire at", "rally", "jump", "jumps", "surge", "surges", "rise", "rises", "climbs",
                           "higher", "spike", "spikes"],
                       down=["output rises", "output rose", "raise output", "raises output", "boost output", "boosts output", "increase output",
                             "output hike", "glut", "surplus", "build", "stockpiles rise", "inventories rose", "demand concerns", "demand worries",
                             "ceasefire", "truce", "falls", "fell", "slump", "slumps", "tumble", "tumbles", "drop", "drops", "lower", "decline",
                             "slides", "eases", "sinks"]),
    "fed": dict(up=["rate hike", "hikes", "hike", "hawkish", "higher for longer", "no rush to cut", "fewer cuts", "tighten", "rate rise", "inflation concern"],
                down=["rate cut", "rate cuts", "cuts rates", "cut rates", "dovish", "easing", "lower rates", "more cuts", "cut interest", "slashes"]),
    "us_inflation": dict(up=["hotter", "higher than expected", "accelerat", "rises", "rose", "jumps", "surges", "sticky", "beats", "above forecast",
                             "above expectations", "climbs", "picks up", "heats up"],
                         down=["cools", "cooler", "eases", "slows", "lower than expected", "falls", "fell", "below forecast", "below expectations",
                               "softer", "moderates", "slowest"]),
    "jobs": dict(up=["unemployment falls", "unemployment rate falls", "jobless claims fall", "jobless claims drop", "beats", "better than expected",
                     "strong", "adds", "hiring jumps", "surge"],
                 down=["unemployment rises", "unemployment rate rises", "jobless claims rise", "jobless claims jump", "misses", "worse than expected",
                       "weak", "slows", "layoffs", "job cuts", "cuts jobs"]),
    "ecb_euro": dict(up=["rate hike", "hike", "hawkish", "raise rates", "tighten", "no more cuts", "holds rates"],
                     down=["rate cut", "cuts rates", "cut rates", "dovish", "easing", "lower rates"]),
    "boe_uk": dict(up=["rate hike", "hike", "hawkish", "raise rates", "tighten", "holds rates", "inflation rises"],
                   down=["rate cut", "cuts rates", "cut rates", "dovish", "easing", "lower rates", "inflation falls"]),
    "boj_yen": dict(up=["rate hike", "hike", "hawkish", "raise rates", "intervention", "intervene", "yen surges", "yen jumps", "yen strengthens", "yen rallies",
                        "normaliz", "tighten"],
                    down=["dovish", "easing", "yen falls", "yen weakens", "yen slides", "yen slumps", "keeps rates low", "negative rates"]),
    "china": dict(up=["stimulus", "rate cut", "cuts rates", "rrr cut", "support measures", "growth beats", "rebound", "exports rise", "exports jump", "recovery"],
                  down=["slowdown", "deflation", "slows", "contraction", "property crisis", "default", "exports fall", "weak demand", "misses"], sent=True),
    "midEast": dict(up=ESC, down=DEESC),
    "ukraine": dict(up=ESC, down=DEESC),
    "tariff": dict(up=["new tariffs", "raises tariffs", "tariff hike", "impose", "imposes", "trade war", "export controls", "retaliat", "ban", "escalat"],
                   down=["trade deal", "truce", "pause", "exemption", "lowers tariffs", "cuts tariffs", "tariff relief", "agreement", "talks progress", "delay"]),
}


def _hits(text, kws):
    """Jumlah kata kunci yang cocok; frasa panjang dicocokkan dulu lalu dihapus ("output rises" tidak ikut dihitung sebagai "rises")."""
    n = 0
    for k in sorted(kws, key=len, reverse=True):
        rx = re.compile(r"(?<![a-z])" + re.escape(k))
        if rx.search(text):
            n += 1
            text = rx.sub(" ", text)
    return n, text


def polarity(theme_id, title):
    """+1 / -1 / 0 untuk satu judul terhadap tema (arah `fx` berlaku untuk +1)."""
    t = " " + title.lower() + " "
    rule = POL.get(theme_id)
    if rule:
        dn, rest = _hits(t, rule["down"])        # de-eskalasi / penurunan dicek dulu: "peace talks after missile strike" tetap dihitung
        up, _ = _hits(rest, rule["up"])
        if up != dn:
            return 1 if up > dn else -1
        if not rule.get("sent"):
            return 0
    s = S.score(title)
    return 1 if s > 0 else (-1 if s < 0 else 0)


_memo = dict(key=None, at=0.0, val=None)
MEMO_SEC = 120


def build(hours=36):
    """Katalis dari headline. Hasil disimpan sampai feed berubah (maks. MEMO_SEC): dulu dihitung ulang di setiap
    pemanggilan (dashboard, intel, bot, agent) dan satu hitungan bisa menahan server ±5 dtk di PC lambat."""
    key = (hours, len(N._items), N._state.get("last_fetch"))
    if _memo["key"] == key and time.time() - _memo["at"] < MEMO_SEC:
        return _memo["val"]
    out = _build(hours)
    _memo.update(key=key, at=time.time(), val=out)
    return out


MEMO_MIN_SEC = 30


async def build_async(hours=36):
    """Versi untuk kode async: dihitung di jalur komputasi (tidak di event loop). Hasil yang berumur < MEMO_MIN_SEC dipakai
    langsung tanpa antre: feed berita cepat diperiksa tiap 3 dtk sehingga kunci memo build() hampir selalu berubah, dan katalis
    (beberapa detik untuk puluhan ribu judul) dihitung ulang di SETIAP pemanggilan - dashboard, intel, agent dan analisa sinyal
    tiap pair - di jalur komputasi tunggal yang juga dipakai analisa sinyal (antrean panjang -> analisa melewati batas waktu)."""
    m = _memo
    if m["val"] is not None and m["key"] is not None and m["key"][0] == hours and time.time() - m["at"] < MEMO_MIN_SEC:
        return m["val"]
    from .. import cpu
    return await cpu.run(build, hours)


def _build(hours):
    items = N.all_items(hours * 3600)
    out = []
    for th in THEMES:
        hits = []
        for it in items:
            t = f" {it['title'].lower()} "
            if any(k in t for k in th["kw"]):
                hits.append(it)
        if not hits:
            continue
        sent = sum(S.score(i["title"]) for i in hits)
        crit = sum(1 for i in hits if i["prio"] == "CRIT")
        high = sum(1 for i in hits if i["prio"] == "HIGH")
        t1 = sum(1 for i in hits if i["t1"])
        off = sum(1 for i in hits if i.get("off"))
        srcs = len({i["source"] for i in hits} | {x for i in hits for x in (i.get("srcs") or [])})
        # rilis resmi (bank sentral / statistik) menambah kekuatan; banyak penerbit berbeda = katalis terkonfirmasi
        strength = math.log1p(len(hits)) * 20 + crit * 8 + high * 3 + t1 * 2 + off * 3
        # polaritas tertimbang: berita penting, sumber tier-1 dan yang lebih baru lebih berbobot (paruh-hidup 12 jam)
        now = time.time()
        pol_w = tot_w = 0.0
        for i in hits:
            w = (3.0 if i["prio"] == "CRIT" else 2.0 if i["prio"] == "HIGH" else 1.0) * (2.0 if i.get("off") else 1.5 if i["t1"] else 1.0) * 0.5 ** (max(0, now - i["ts"]) / 43200)
            p = polarity(th["id"], i["title"])
            pol_w += p * w
            tot_w += w * (1 if p else 0)
        sign = 1 if pol_w > 0 else (-1 if pol_w < 0 else 0)
        agree = abs(pol_w) / tot_w if tot_w else 0.0
        # BIAS tema = arah instrumen utamanya (fx pertama) sehingga label tidak bertentangan dengan panah instrumen
        lead = next(iter(th["fx"].values()), 1)
        bias = "BULLISH" if sign * lead > 0 else ("BEARISH" if sign * lead < 0 else "NEUTRAL")
        impact = "HIGH" if strength >= 55 else ("MEDIUM" if strength >= 32 else "LOW")
        instruments = []
        for sym, d in th["fx"].items():
            instruments.append(dict(sym=sym, dir=("BULLISH" if d * (sign or 1) > 0 else "BEARISH") if sign else "NEUTRAL", weight=min(99, int(strength))))
        out.append(dict(id=th["id"], title=th["title"], region=th["region"], asset=th["asset"], text=th["text"], impact=impact, bias=bias, strength=round(strength, 1), count=len(hits), crit=crit, sent=sent,
                        sources=srcs, official=off,
                        polarity=round(pol_w, 2), agree=round(agree, 2),
                        instruments=instruments, headlines=[dict(title=i["title"], source=i["source"], ts=i["ts"], link=i["link"]) for i in hits[:6]], ts=hits[0]["ts"]))
    out.sort(key=lambda x: -x["strength"])
    return out


def graph(cats):
    nodes, links, seen = [], [], set()

    def add(id_, name, cat, size):
        if id_ not in seen:
            seen.add(id_)
            nodes.append(dict(id=id_, name=name, category=cat, symbolSize=size))
    for c in cats[:8]:
        cid, tid = "c:" + c["id"], "t:" + c["id"]
        add(cid, c["title"], 0, 18 + min(c["count"], 30))
        add(tid, c["bias"] + " · " + c["asset"], 1, 22)
        links.append(dict(source=cid, target=tid, value=c["strength"], bias=c["bias"]))
        ids = "i:" + c["asset"]
        add(ids, c["asset"] + " impact", 2, 26)
        links.append(dict(source=tid, target=ids, value=c["strength"], bias=c["bias"]))
        for ins in c["instruments"][:4]:
            iid = "s:" + ins["sym"]
            add(iid, ins["sym"], 3, 16)
            links.append(dict(source=ids, target=iid, value=ins["weight"], bias=ins["dir"]))
    return dict(nodes=nodes, links=links, categories=["Catalyst", "Thesis", "Impact", "Instrument"])
