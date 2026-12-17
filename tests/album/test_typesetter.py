"""El motor tipográfico: medidas, ajuste y saltos de línea."""

import unicodedata

import pytest
from PIL import ImageFont
from support.book_text import ALBUM, STYLE, typesetter

from resumen.album.geometry.units import PT_MM
from resumen.album.models import TextElement
from resumen.album.texts.content import fmt_number
from resumen.album.texts.typesetter import Typesetter
from resumen.core import paths


@pytest.fixture(scope="module")
def ts():
    return typesetter()


def test_measure_matches_freetype_at_any_size(ts):
    """La medida a 1000 px/em escalada coincide con FreeType a otro cuerpo (72 pt = 1 pulgada)."""
    font = ImageFont.truetype(str(paths.ROOT / STYLE["fonts"]["sans"]), 200, layout_engine=ImageFont.Layout.BASIC)
    text = "Palazzo Contarini · 17:40"
    expected = font.getlength(text) / 200 * 25.4
    assert ts.measure(text, "sans", 72)[0] == pytest.approx(expected, rel=2e-3)
    w10, lh10 = ts.measure(text, "sans", 10)
    w20, lh20 = ts.measure(text, "sans", 20)
    assert w20 == pytest.approx(2 * w10) and lh20 == pytest.approx(2 * lh10)
    assert lh10 == pytest.approx(10 * 1.2 * PT_MM)


def test_tracking_counts_between_letters(ts):
    w0 = ts.measure("ROMA", "sans", 10)[0]
    w1 = ts.measure("ROMA", "sans", 10, tracking=0.2)[0]
    assert w1 - w0 == pytest.approx(3 * 0.2 * 10 * PT_MM)


def test_variable_font_weight_changes_width(ts):
    assert ts.is_variable("serif") and not ts.is_variable("sans")
    light = ts.measure("Bolonia", "serif", 46, weight=300)[0]
    bold = ts.measure("Bolonia", "serif", 46, weight=700)[0]
    assert bold > light
    assert ts.weight_for("serif", 900) == 700  # recortado al eje
    assert ts.weight_for("sans", 600) is None  # estática: sin peso


def test_fit_shrinks_exactly_to_width(ts):
    text = "Palazzo dei Banchieri"
    full = ts.measure(text, "serif", 46, 500)[0]
    assert ts.fit(text, "serif", full + 1, 46, 20, 500) == 46
    s = ts.fit(text, "serif", full * 0.7, 46, 20, 500)
    assert s < 46 and ts.measure(text, "serif", s, 500)[0] <= full * 0.7
    assert ts.measure(text, "serif", s + 0.2, 500)[0] > full * 0.7  # el mayor que cabe
    assert ts.fit(text, "serif", 10, 46, 20, 500) == 20  # no cabe: el mínimo


def test_wrap_balanced_and_avoids_short_word_at_line_end(ts):
    lines = ts.wrap("Santiago de Compostela", "serif", 46, 110, 500)
    assert lines == ["Santiago de", "Compostela"] or lines == ["Santiago", "de Compostela"]
    assert not lines[0].endswith(" de")  # «Santiago de / Compostela» se evita si se puede
    lines = ts.wrap("uno dos tres cuatro cinco seis siete ocho nueve diez", "sans", 10, 60)
    widths = [ts.measure(x, "sans", 10)[0] for x in lines]
    assert all(w <= 60 for w in widths)
    assert max(widths) - min(widths) < 25  # equilibradas, no una larga y otra corta
    assert ts.wrap("a\nb c", "sans", 10, 500) == ["a", "b c"]  # saltos explícitos


def test_wrap_lists_break_between_items_and_drop_separator(ts):
    route = "Venecia · Bolonia · Siena · Florencia · Santiago de Compostela"
    full = ts.measure(route, "serif_italic", 17, 400)[0]
    for frac in (0.75, 0.55, 0.4):
        lines = ts.wrap(route, "serif_italic", 17, full * frac, 400)
        assert len(lines) >= 2
        assert all(not ln.startswith("·") and not ln.endswith("·") for ln in lines), lines
        assert " · ".join(lines) == route  # se parte entre elementos, nunca dentro
        assert all(ts.measure(ln, "serif_italic", 17, 400)[0] <= full * frac + 1e-6 for ln in lines)
    # un elemento que no cabe entero: por palabras, y el «·» nunca abre línea
    lines = ts.wrap("Santiago de Compostela · Roma", "serif", 46, 90, 500)
    assert all(not ln.startswith("·") and not ln.endswith("·") for ln in lines), lines


@pytest.mark.parametrize("width", [40, 55, 70, 90, 120])
def test_wrap_lines_never_exceed_the_column(ts, width):
    text = "Palazzo dei Banchieri · Loggia dei Lanzi · Museo de Arte Antiga de la ciudad de Lisboa"
    for font, size, weight in (("sans", 8.5, None), ("serif", 30, 500)):
        for ln in ts.wrap(text, font, size, width, weight):
            if " " in ln:  # una palabra sola puede no caber
                assert ts.measure(ln, font, size, weight)[0] <= width + 1e-6, (ln, width)


def test_block_rule_shrink_then_split(ts):
    # cabe: a su tamaño, una línea
    b = ts.block("Roma", "chapter_title", 150)
    assert b.lines == ("Roma",) and b.size_pt == 46
    # algo largo: se reduce un poco en una línea
    name = "Santiago de Compostela"
    w = ts.measure(name, "serif", 46, 500)[0]
    b = ts.block(name, "chapter_title", w * 0.9)
    assert len(b.lines) == 1 and 0.85 * 46 < b.size_pt < 46
    # muy largo para una línea: se parte en dos más grandes antes que una diminuta
    b = ts.block(name, "chapter_title", w * 0.5)
    assert len(b.lines) == 2 and b.size_pt >= 46 * 0.6
    assert all(ts.measure(x, "serif", b.size_pt, 500)[0] <= w * 0.5 for x in b.lines)
    # el alto también manda
    b = ts.block(name, "chapter_title", w * 0.5, max_h=20)
    assert b.height <= 20
    # imposible: None (no se sale nunca)
    assert ts.block(name, "chapter_title", 5, 1) is None
    assert ts.block("   ", "title", 100) is None


def test_block_geometry_and_case(ts):
    b = ts.block("isola della giudecca", "scene", 200)
    assert b.lines == ("ISOLA DELLA GIUDECCA",)
    assert b.top <= b.ink_top <= b.cap_top < b.first_baseline
    assert b.first_baseline == b.last_baseline
    assert b.ink_bottom <= b.bottom


def test_min_legible_size_on_small_formats():
    small = typesetter(200 / 300)
    assert small.size("caption") == 6.0  # 7 × 0,67 = 4,7 → mínimo legible
    assert small.size("title") == pytest.approx(36.0)  # los grandes escalan sin más
    assert small.size("scene") == 6.0


def test_element_validates_and_applies_style(ts):
    el = ts.element("p007-scene", [7], (300, 10, 100, 4), "Ribeira", "scene", align="right")
    TextElement(**el)
    assert el["text"] == "RIBEIRA" and el["font"] == "sans" and el["weight"] is None
    assert el["tracking"] == 0.2 and el["color"] == "#23211e"
    el = ts.element("p001-title", [1], (300, 10, 200, 30), "Italia", "title")
    assert el["weight"] == 500 and el["size_pt"] == 54
    nfd = unicodedata.normalize("NFD", "Venecia")
    assert ts.element("x", [1], (0, 0, 1, 1), nfd, "title")["text"] == "Venecia"  # NFC


def test_style_doc(ts):
    doc = ts.style_doc()
    fams = {f["key"]: f for f in doc["fonts"]}
    assert fams["serif"]["family"] == "Cormorant Garamond" and fams["serif"]["variable"]
    assert fams["sans"]["family"] == "Montserrat" and not fams["sans"]["variable"]
    assert fams["sans"]["path"] == "assets/fonts/Montserrat-Medium.ttf"


def test_config_overrides_styles():
    custom = Typesetter({**STYLE, "text": {"caption": {"color": "#ff0000", "tracking": 0.1}}}, 1.0, ALBUM["texts"])
    assert custom.style("caption")["color"] == "#ff0000" and custom.style("caption")["tracking"] == 0.1
    assert custom.style("caption")["size"] == 7
    with pytest.raises(ValueError):
        Typesetter({**STYLE, "text": {"caption": {"font": "nope"}}}, 1.0)


def test_non_breaking_spaces_survive(ts):
    """Los grupos de cifras van con espacio de no separación («12 345»): ni se pierde al
    normalizar ni se parte la línea ahí."""
    text = f"Recorrido total de {fmt_number(12345)} km por la costa"
    assert "\u00a0" in ts.cased(text, "colophon")
    for w in (8, 12, 20, 30):
        lines = ts.wrap(ts.cased(text, "colophon"), "sans", 8.5, w)
        assert any("12\u00a0345" in ln for ln in lines), (w, lines)
