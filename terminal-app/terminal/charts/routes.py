"""Endpoint /api/chart/... untuk menu MARKET > Chart. Terbuka untuk ADMIN dan USER TANPA login tambahan (cukup kunci
akses terminal), tetapi data gambar SELALU per pemilik (lihat owners.py):

  admin -> pemilik "admin" (semua sesi admin berbagi satu set gambar, termasuk data CHART lama;
           CHART_ADMIN_PER_IP=1 -> admin juga per alamat IP)
  user  -> pemilik "ip:<alamat>" = alamat IP pengunjung. Data alamat IP lain tidak pernah bisa dibaca atau ditimpa.

Pemilik tidak pernah diambil dari isi permintaan (body/query), hanya dari sesi (peran) + alamat IP koneksi. Header
X-Chart-Owner (token bertanda tangan dari /api/chart/me) menjaga halaman yang sedang terbuka tetap pada data yang sama
bila IP berganti di tengah jalan; token yang tidak sah lagi -> 409 {owner_changed: true} dan browser membuka ulang chart.

GET lewat mesin endpoint terminal (tanpa snapshot, selalu data langsung; respons user lewat saringan privasi):
  chart/symbols    katalog pair (futures). v=<versi> -> {same: true} bila browser sudah memegang versi yang sama
  chart/history    riwayat OHLC: sym, tf, before (muat mundur: bar dengan waktu buka < before), limit
  chart/status     status feed realtime & katalog (diagnosa, KHUSUS ADMIN)
GET per pemilik:
  /api/chart/me         peran, pemilik data (alamat IP), token halaman
  /api/chart/drawings   gambar satu pair. since=<rev> -> hanya perubahan sesudahnya (sinkron antar-perangkat)
  /api/chart/drawn      jumlah gambar per pair (tanda di pemilih pair)
  /api/chart/workspace  tata letak, pair & timeframe tiap chart, tema warna yang tersimpan
  /api/chart/templates  template gambar (gaya tersimpan per alat). since=<rev> -> hanya perubahan sesudahnya
  /api/chart/datainfo   isi data chart pemilik ini (jumlah pair, gambar, template) untuk dialog unduh/impor
  /api/chart/export?parts=...&syms=ID,ID&tools=fib,trend  -> file cadangan JSON (format terminal-chart)
                        admin: owner=<pemilik> -> cadangan data alamat IP / profil lama tertentu
  /api/chart/owners     daftar data chart per alamat IP (+ profil lama), KHUSUS ADMIN
POST (wajib header X-Terminal-Chart: 1):
  /api/chart/owners     {action: delete, owner}                             -> admin: hapus semua data satu pemilik
  /api/chart/drawings   {sym, upsert: [gambar...], delete: [{id, u}...]}   -> simpan (versi terbaru menang per gambar)
  /api/chart/workspace  {k, ws, u}                                          -> simpan workspace
  /api/chart/templates  {upsert: [template...], delete: [{id, u}...]}       -> simpan template gambar
  /api/chart/import?mode=merge|replace&parts=drawings,templates,workspace[&dry=1]
                        isi = file cadangan (.json / .json.gz) apa adanya   -> pratinjau (dry=1) atau impor
SSE:
  /api/chart/stream?s=ID,ID   harga realtime per tick untuk pair yang sedang dibuka (admin & user)
"""
import asyncio
import json
import math
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from .. import auth, snapshots as S
from . import db, history, live, owners, profiles, settings as C, symbols

ADMIN_ONLY = {"chart/status"}
NO_STORE = {"Cache-Control": "no-store"}
LEGACY_COOKIE = "terminal_chart_profile"            # cookie profil nama + PIN versi sebelumnya (dihapus bila masih ada)


def _check_sym(sym):
    if not symbols.valid_sid(sym):
        raise S.ParamError("parameter 'sym' tidak valid")


@S.endpoint("chart/symbols", store=False, group="CHART")
async def chart_symbols(v: str = ""):
    cat = await symbols.catalog()
    if v and v == cat["v"]:
        return dict(same=True, v=v)
    return symbols.public(cat)


@S.endpoint("chart/history", store=False, group="CHART")
async def chart_history(sym: str, tf: str = "H1", before: int = 0, limit: int = 0):
    _check_sym(sym)
    if tf not in C.TF_SEC:
        raise S.ParamError("parameter 'tf' tidak valid")
    try:
        return await history.bars(sym, tf, before, limit or None)
    except history.HistoryError as exc:
        return dict(error=str(exc))
    except Exception as exc:                  # sumber gagal: pesan jelas untuk admin (user: teks umum), chart mencoba lagi otomatis
        return dict(error=f"data {sym} belum bisa diambil ({type(exc).__name__}: {str(exc)[:200]})")


@S.endpoint("chart/status", store=False, group="CHART")
async def chart_status():
    cat = symbols._cat
    return dict(live=live.hub.status(), catalog=dict(n=len(cat["items"]), ts=cat["ts"], v=cat["v"], src=cat["src"]),
                fallback={k: v for k, v in history._fallback.items()}, market=C.MARKET, admin_per_ip=C.ADMIN_PER_IP,
                owners=await asyncio.to_thread(db.owner_count))


# ------------------------------------------------------------------------------------------------ pemilik data
router = APIRouter()
CSRF_HEADER = "x-terminal-chart"


def _json(data, status=200):
    return JSONResponse(data, status_code=status, headers=NO_STORE)


def _role(request):
    return getattr(request.state, "role", None)


def _admin(request):
    return _role(request) == auth.ADMIN


def _member(request):
    return _role(request) in (auth.ADMIN, auth.USER)


def _deny():
    return _json({"error": "khusus admin"}, 403)


def _forbidden():
    return _json({"error": "tidak diizinkan"}, 403)


def _owner_changed():
    return _json({"error": "Alamat IP Anda berubah: chart dibuka ulang dengan data untuk alamat IP ini.", "owner_changed": True}, 409)


def _no_csrf(request):
    """POST wajib membawa header X-Terminal-Chart: 1. Form/gambar dari situs lain tidak bisa memasang header kustom
    tanpa preflight CORS (yang tidak diizinkan server), jadi cookie sesi tidak bisa dipakai pihak lain."""
    if request.headers.get(CSRF_HEADER) != "1":
        return _json({"error": "header X-Terminal-Chart wajib"}, 403)
    return None


def _peer(request):
    return request.client.host if request.client else None


def _resolve(request):
    return owners.resolve(_admin(request), _peer(request), request.headers.get("cf-connecting-ip"),
                          request.headers.get(owners.TOKEN_HEADER))


async def _owner(request):
    """(pemilik, None) atau (None, respons tolak). Admin -> "admin"; user -> alamat IP (token halaman bila ada)."""
    if not _member(request):
        return None, _forbidden()
    owner, changed = await asyncio.to_thread(_resolve, request)      # rahasia token dibaca dari database sekali
    if changed:
        return None, _owner_changed()
    return owner, None


def _https(request):
    return request.headers.get("x-forwarded-proto", request.url.scheme) == "https"


async def _body(request):
    try:
        body = await request.json()
    except Exception:
        return None
    return body if isinstance(body, dict) else None


def _since(request):
    raw = request.query_params.get("since") or "0"
    try:
        v = float(raw)
    except ValueError:
        return None
    return v if math.isfinite(v) and v >= 0 else None


# ------------------------------------------------------------------------------------------------ siapa pemilik data
@router.get("/api/chart/me")
async def chart_me(request: Request):
    """Siapa yang membuka chart & ke mana datanya disimpan: admin, atau alamat IP pengunjung (tanpa login).
    tok = token halaman (dikirim browser di header X-Chart-Owner selama halaman terbuka)."""
    if not _member(request):
        return _forbidden()
    role = _role(request)
    owner = owners.ADMIN if role == auth.ADMIN and not C.ADMIN_PER_IP else owners.owner_for(
        owners.client_ip(_peer(request), request.headers.get("cf-connecting-ip")))
    tok = await asyncio.to_thread(owners.token, owner) if owners.is_ip(owner) else None
    me = dict(role=role, owner=owner, tok=tok, ip=owner[3:] if owners.is_ip(owner) else None, market=C.MARKET)
    if role == auth.ADMIN:                         # konfigurasi server (penyimpanan data admin) hanya untuk admin
        me["admin_per_ip"] = C.ADMIN_PER_IP
    resp = _json(me)
    if request.cookies.get(LEGACY_COOKIE):
        resp.delete_cookie(LEGACY_COOKIE, path="/", secure=_https(request), httponly=True, samesite="lax")
    return resp


@router.get("/api/chart/owners")
async def list_owners(request: Request):
    """Admin: data chart per alamat IP (+ profil lama nama + PIN): jumlah gambar/template, waktu simpan terakhir."""
    if not _admin(request):
        return _deny()

    def build():
        stats, legacy = db.owner_stats(), profiles.names()
        items = []
        for o, st in stats.items():
            if o == owners.ADMIN or not owners.valid_owner(o):
                continue
            name, created, seen = legacy.get(o, (None, None, None))
            items.append(dict(owner=o, kind="ip" if owners.is_ip(o) else "legacy", label=owners.label(o), name=name,
                              drawings=st["drawings"], pairs=st["pairs"], templates=st["templates"], workspace=st["workspace"],
                              kb=round(st["bytes"] / 1024, 1), saved=st["saved"] or seen or created or 0))
        for o, (name, created, seen) in legacy.items():
            if o not in stats:
                items.append(dict(owner=o, kind="legacy", label=owners.label(o), name=name, drawings=0, pairs=0, templates=0,
                                  workspace=False, kb=0.0, saved=seen or created or 0))
        items.sort(key=lambda x: -(x["saved"] or 0))
        adm = stats.get(owners.ADMIN)
        return dict(items=items, admin=dict(drawings=adm["drawings"], pairs=adm["pairs"], templates=adm["templates"]) if adm else None)

    data = await asyncio.to_thread(build)
    owner, _ = await asyncio.to_thread(_resolve, request)
    return _json(dict(data, me=owner, admin_per_ip=C.ADMIN_PER_IP))


@router.post("/api/chart/owners")
async def manage_owners(request: Request):
    """Admin: delete = hapus SEMUA gambar, template & tata letak satu alamat IP / profil lama (tidak bisa dibatalkan)."""
    if not _admin(request):
        return _deny()
    bad = _no_csrf(request)
    if bad:
        return bad
    body = await _body(request)
    if body is None:
        return _json({"error": "isi permintaan harus objek JSON"}, 400)
    act, owner = body.get("action"), body.get("owner")
    if act != "delete":
        return _json({"error": "aksi tidak dikenal"}, 422)
    if not owners.valid_owner(owner) or owner == owners.ADMIN:
        return _json({"error": "pemilik data tidak valid"}, 422)
    try:
        res = await asyncio.to_thread(db.delete_owner, owner)
    except db.SaveError as exc:
        return _json({"error": str(exc)}, 422)
    print(f"[chart] admin: data chart {owners.label(owner)} dihapus", flush=True)
    return _json(dict(ok=True, removed=res))


# ------------------------------------------------------------------------------------------------ baca data per pemilik
@router.get("/api/chart/drawings")
async def get_drawings(request: Request):
    owner, bad = await _owner(request)
    if bad:
        return bad
    sym, since = request.query_params.get("sym") or "", _since(request)
    if not symbols.valid_sid(sym):
        return _json({"error": "parameter 'sym' tidak valid"}, 422)
    if since is None:
        return _json({"error": "parameter 'since' tidak valid"}, 422)
    return _json(await asyncio.to_thread(db.load, owner, sym, since))


@router.get("/api/chart/drawn")
async def get_drawn(request: Request):
    owner, bad = await _owner(request)
    if bad:
        return bad
    return _json(dict(counts=await asyncio.to_thread(db.counts, owner)))


@router.get("/api/chart/workspace")
async def get_workspace(request: Request):
    owner, bad = await _owner(request)
    if bad:
        return bad
    k = request.query_params.get("k") or "main"
    if not db.WS_KEY_RE.match(k):
        return _json({"error": "parameter 'k' tidak valid"}, 422)
    return _json(await asyncio.to_thread(db.ws_get, owner, k))


@router.get("/api/chart/templates")
async def get_templates(request: Request):
    owner, bad = await _owner(request)
    if bad:
        return bad
    since = _since(request)
    if since is None:
        return _json({"error": "parameter 'since' tidak valid"}, 422)
    return _json(await asyncio.to_thread(db.tpl_load, owner, since))


@router.get("/api/chart/datainfo")
async def get_datainfo(request: Request):
    owner, bad = await _owner(request)
    if bad:
        return bad
    return _json(await asyncio.to_thread(db.summary, owner, _admin(request)))


# ------------------------------------------------------------------------------------------------ simpan per pemilik
@router.post("/api/chart/drawings")
async def save_drawings(request: Request):
    """Simpan perubahan gambar SATU pair (dipanggil auto-save & tombol SAVE). Transaksi tunggal: semua atau tidak sama sekali."""
    owner, bad = await _owner(request)
    if bad:
        return bad
    bad = _no_csrf(request)
    if bad:
        return bad
    body = await _body(request)
    if body is None:
        return _json({"error": "isi permintaan harus objek JSON"}, 400)
    unknown = [k for k in body if k not in ("sym", "upsert", "delete")]
    if unknown:
        return _json({"error": "kunci tidak dikenal: " + ", ".join(map(str, unknown))[:200]}, 422)
    sym = body.get("sym")
    if not symbols.valid_sid(sym):
        return _json({"error": "pair tidak valid"}, 422)
    up, rm = body.get("upsert") or [], body.get("delete") or []
    if not isinstance(up, list) or not isinstance(rm, list):
        return _json({"error": "upsert/delete harus daftar"}, 422)
    try:
        res = await asyncio.to_thread(db.save, owner, sym, up, rm)
    except db.SaveError as exc:
        return _json({"error": str(exc)}, 422)
    return _json(res)


@router.post("/api/chart/workspace")
async def save_workspace(request: Request):
    owner, bad = await _owner(request)
    if bad:
        return bad
    bad = _no_csrf(request)
    if bad:
        return bad
    body = await _body(request)
    if body is None:
        return _json({"error": "isi permintaan harus objek JSON"}, 400)
    try:
        res = await asyncio.to_thread(db.ws_save, owner, body.get("k") or "main", body.get("ws"), body.get("u"))
    except db.SaveError as exc:
        return _json({"error": str(exc)}, 422)
    return _json(res)


@router.post("/api/chart/templates")
async def save_templates(request: Request):
    """Simpan template gambar (dibuat dari dialog Pengaturan gambar -> Template, atau dikelola di Template gambar)."""
    owner, bad = await _owner(request)
    if bad:
        return bad
    bad = _no_csrf(request)
    if bad:
        return bad
    body = await _body(request)
    if body is None:
        return _json({"error": "isi permintaan harus objek JSON"}, 400)
    unknown = [k for k in body if k not in ("upsert", "delete")]
    if unknown:
        return _json({"error": "kunci tidak dikenal: " + ", ".join(map(str, unknown))[:200]}, 422)
    up, rm = body.get("upsert") or [], body.get("delete") or []
    if not isinstance(up, list) or not isinstance(rm, list):
        return _json({"error": "upsert/delete harus daftar"}, 422)
    try:
        res = await asyncio.to_thread(db.tpl_save, owner, up, rm)
    except db.SaveError as exc:
        return _json({"error": str(exc)}, 422)
    return _json(res)


def _parts(raw):
    if not raw:
        return list(db.PARTS)
    return [p for p in db.PARTS if p in {x.strip() for x in raw.split(",")}]


@router.get("/api/chart/export")
async def export_backup(request: Request):
    """Unduh cadangan chart MILIK SENDIRI: gambar semua pair (atau pair tertentu), template gambar, dan workspace dalam satu
    file JSON. File ini bisa diimpor lagi di terminal lain / alamat IP lain / sesudah database terhapus (menu Data -> Impor)."""
    owner, bad = await _owner(request)
    if bad:
        return bad
    q = request.query_params
    if q.get("owner") and _admin(request):                 # admin: cadangan data alamat IP / profil lama tertentu
        owner = q.get("owner")
        if not owners.valid_owner(owner):
            return _json({"error": "pemilik data tidak valid"}, 422)
    parts = _parts(q.get("parts"))
    if not parts:
        return _json({"error": "parameter 'parts' tidak valid (drawings, templates, workspace)"}, 422)
    syms = [x for x in (q.get("syms") or "").split(",") if x][:5000]
    tools = [x for x in (q.get("tools") or "").split(",") if x][:500]
    data = await asyncio.to_thread(db.export_data, owner, parts, syms or None, tools or None)
    body = await asyncio.to_thread(lambda: json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    kind = "templates" if data["kind"] == "templates" else "backup"
    name = f"chart-{kind}-{time.strftime('%Y%m%d-%H%M', time.gmtime())}Z.json"
    return Response(body, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}"',
                                                                   "Cache-Control": "no-store", "X-Chart-Counts": json.dumps(data["counts"])})


async def _read_limited(request, limit):
    n, chunks = 0, []
    async for chunk in request.stream():
        n += len(chunk)
        if n > limit:
            raise db.SaveError(f"file terlalu besar (maks. {limit // 1048576} MB)")
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/api/chart/import")
async def import_backup(request: Request):
    """Impor file cadangan chart ke data MILIK SENDIRI (isi permintaan = file apa adanya). dry=1: pratinjau kedua mode
    tanpa menulis apa pun. mode=merge (gabungkan, tidak ada yang dihapus) atau replace (cakupan file dibuat sama persis)."""
    owner, bad = await _owner(request)
    if bad:
        return bad
    bad = _no_csrf(request)
    if bad:
        return bad
    q = request.query_params
    mode = q.get("mode") or "merge"
    parts = _parts(q.get("parts"))
    if mode not in ("merge", "replace") or not parts:
        return _json({"error": "parameter mode/parts tidak valid"}, 422)
    limit = C.IMPORT_MAX_MB * 1048576
    cl = request.headers.get("content-length") or ""
    if cl.isdigit() and int(cl) > limit:
        return _json({"error": f"file terlalu besar (maks. {C.IMPORT_MAX_MB} MB)"}, 413)
    try:
        raw = await _read_limited(request, limit)
        data = await asyncio.to_thread(db.parse_backup, raw, limit)
        res = await asyncio.to_thread(db.import_data, owner, data, mode, parts, q.get("dry") == "1")
    except db.SaveError as exc:
        return _json({"error": str(exc)}, 422)
    if not res.get("dry"):
        st = res.get(mode) or {}
        print(f"[chart] impor cadangan {owner} ({mode}, {','.join(parts)}): gambar {st.get('drawings')}, "
              f"template {st.get('templates')}, workspace {bool(st.get('workspace'))}", flush=True)
    return _json(res)


@router.get("/api/chart/stream")
async def chart_stream(request: Request):
    """SSE harga realtime. Satu koneksi per halaman untuk semua chart (s = daftar ID pair dipisah koma)."""
    if not _member(request):
        return _forbidden()
    sids = [x for x in (request.query_params.get("s") or "").split(",") if symbols.valid_sid(x)][:C.MAX_STREAM_SYMS]
    if not sids:
        return _json({"error": "parameter 's' (daftar pair) wajib"}, 422)
    if len(live.hub.clients) >= C.MAX_CLIENTS:
        return _json({"error": "terlalu banyak koneksi chart realtime, coba lagi sebentar"}, 429)
    return StreamingResponse(live.sse(sids, request.is_disconnected), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})
