"""Indikator memuat: SATU spinner yang berputar di tempat.

Laporan pengguna: layar "Memuat…" tampak dobel - lingkaran berputar DAN ikut bergeser ke kanan. Sebabnya nama animasi
"shimmer" didefinisikan dua kali (style.css: kilau latar, ui.css: translateX). Definisi terakhir menang untuk SEMUA
pemakai, sehingga seluruh kotak memuat (spinner + teks) meluncur ke kanan berulang-ulang. Uji di sini menjaga agar:
nama @keyframes unik, kotak memuat tidak punya animasi/latar bergerak, spinner tidak menyusut (tetap bulat), pesan memuat
Live TV mengisi seluruh area video, dan spinner menu lama tidak ikut terpotret transisi pindah menu."""
import pathlib
import re

from terminal import config

WEB = pathlib.Path(config.WEB_DIR)
SHEETS = ("style.css", "ui.css", "hud.css")   # urutan dimuat di index.html (yang terakhir menang)


def _css(name):
    return re.sub(r"/\*.*?\*/", "", (WEB / name).read_text(encoding="utf-8"), flags=re.S)


def _rules(css, selector):
    """Isi deklarasi semua aturan yang selektornya persis `selector` (abaikan @media pembungkus)."""
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        sels = [s.strip() for s in m.group(1).split(",")]
        if selector in sels:
            out.append(m.group(2))
    return out


def test_stylesheets_loaded_in_expected_order():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    pos = [html.index(f'href="{s}"') for s in SHEETS]
    assert pos == sorted(pos)


def test_keyframe_names_are_unique_across_stylesheets():
    seen = {}
    for name in SHEETS:
        for kf in re.findall(r"@keyframes\s+([\w-]+)", _css(name)):
            assert kf not in seen, f"@keyframes {kf} didefinisikan di {seen[kf]} dan {name}: yang terakhir menimpa semua pemakai"
            seen[kf] = name


def test_every_used_animation_name_is_defined():
    defined = set()
    used = set()
    for name in SHEETS:
        css = _css(name)
        defined |= set(re.findall(r"@keyframes\s+([\w-]+)", css))
        for decl in re.findall(r"animation(?:-name)?\s*:\s*([^;}]+)", css):
            for part in decl.split(","):
                words = [w for w in part.split() if re.fullmatch(r"[a-zA-Z][\w-]*", w)]
                names = [w for w in words if w not in {"none", "linear", "ease", "ease-in", "ease-out", "ease-in-out", "infinite",
                                                        "both", "forwards", "backwards", "alternate", "reverse", "normal",
                                                        "alternate-reverse", "running", "paused", "step-start", "step-end",
                                                        "important", "var"}]
                used.update(names[:1])
    assert used - defined == set()


def test_loading_box_itself_never_animates_or_moves():
    for name in SHEETS:
        for body in _rules(_css(name), ".msg.loading"):
            assert "animation" not in body, f"{name}: .msg.loading tidak boleh beranimasi (hanya spinner yang berputar)"
            assert "gradient" not in body and "background-position" not in body, f"{name}: tanpa kilau bergerak"
            assert "transform" not in body
        assert not _rules(_css(name), ".msg.loading::after") and not _rules(_css(name), ".msg.loading::before")


def test_spinner_rotates_in_place_and_keeps_its_shape():
    style = _css("style.css")
    spin = " ".join(_rules(style, ".msg.loading .spin"))
    assert "flex:none" in spin.replace(" ", "")                     # tidak menyusut jadi elips di kotak sempit
    assert "transform-origin:50% 50%" in spin
    assert "animation:spin" in spin.replace(" ", "")
    frames = re.search(r"@keyframes\s+spin\s*\{(.*?)\}\s*\}", style, flags=re.S).group(1)
    assert "rotate(" in frames and "translate" not in frames


def test_loading_message_centers_safely_and_wraps():
    body = " ".join(_rules(_css("style.css"), ".msg.loading")).replace(" ", "")
    assert "flex-wrap:wrap" in body and "justify-content:safecenter" in body


def test_livetv_loading_message_spans_whole_video_area():
    body = " ".join(_rules(_css("style.css"), ".ltv-grid>.msg")).replace(" ", "")
    assert "grid-column:1/-1" in body and "grid-row:1/-1" in body


def test_menu_switch_hides_old_spinner_before_transition_snapshot():
    boot = (WEB / "boot.js").read_text(encoding="utf-8")
    hide = boot.index("view.querySelectorAll('.msg.loading')")
    assert hide < boot.index("document.startViewTransition(()")
