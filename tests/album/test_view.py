import os
import re
from html.parser import HTMLParser

import pytest
from support.demo_album import PANO_CROP, PANO_RECT, B, H, W, image, make_album, photo, text

from resumen.album.checks import spec_of
from resumen.album.models import (
    Cover,
    MapLabel,
    Spread,
)
from resumen.album.view.book import GUIDES, render_album_view, write_album_view
from resumen.core import paths
from resumen.core.html import rel_url


@pytest.fixture
def page(album, tmp_path):
    out = tmp_path / "Viaje" / "album.html"
    write_album_view(album, out)
    return out.read_text(encoding="utf-8")


def section(html_text: str, sid: str) -> str:
    m = re.search(rf'<section class="[^"]*" id="{sid}">(.*?)</section>', html_text, re.S)
    assert m, sid
    return m.group(1)


def element(html_text: str, data_id: str) -> str:
    m = re.search(rf'<div class="el ph[^"]*" style="[^"]*" data-id="{data_id}">.*?</div>', html_text, re.S)
    assert m, data_id
    return m.group(0)


class _Balance(HTMLParser):
    """Comprueba que cada etiqueta abierta se cierra en orden (HTML bien formado).

    Solo los vacíos de HTML pueden ir sin cerrar: los elementos SVG (rect, circle…) tienen que
    llevar «/>», o el navegador anidaría lo que viene detrás dentro de ellos.
    """

    VOID = {"meta", "img", "input", "br", "hr", "link", "source"}

    def __init__(self):
        super().__init__()
        self.stack: list[str] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"</{tag}> con {self.stack[-3:]} abiertas")
        else:
            self.stack.pop()


# --- estructura -------------------------------------------------------------------------------


def test_every_spread_is_drawn_with_its_metadata(page):
    for i in range(1, 5):
        assert f'id="s{i}"' in page and f'href="#s{i}"' in page
    for label in ("Título", "Inicio", "Cuerpo", "Cierre"):
        assert label in page
    assert "pág. 1" in page and "págs. 2–3" in page and "págs. 4–5" in page and "pág. 6" in page
    s3 = section(page, "s3")
    assert "coste <b>1,25</b>" in s3
    assert "recorte <b>0,80</b>" in s3 and "ritmo <b>0,45</b>" in s3
    assert "color <b>" not in s3  # desglose sin ceros
    assert s3.index("recorte") < s3.index("ritmo")  # de mayor a menor
    assert ">1.1</span>" in s3 and ">1.2</span>" in s3
    assert "4 · p1-a" in s3 and "5 · p1-b" in s3  # nº de página y maqueta bajo cada página
    assert "3 fotos" in s3


def test_html_is_well_formed(page):
    p = _Balance()
    p.feed(page)
    p.close()
    assert not p.errors
    assert p.stack == []


def test_header_summarises_the_book(page):
    assert "<h1>Viaje</h1>" in page
    assert "Páginas <b>6</b> (4 pliegos)" in page
    assert "Fotos <b>5</b>" in page
    assert "ppp mínimos <b>150</b>" in page
    assert "Bajo 200 ppp <b>1</b>" in page and "Bajo 300 ppp <b>2</b>" in page  # 150 y 250
    assert "Coste <b>1,65</b>" in page
    assert "Aviso de prueba" in page
    assert "paginación <b>0,42 s</b>" in page
    assert "kept_mean" in page  # resto de estadísticas, en un desplegable


def test_spread_template_label_spans_both_pages(derived, tmp_path):
    pano = Spread(
        index=3,
        kind="body",
        pages=(4, 5),
        templates=["pano-bleed"],
        elements=[photo(derived, "B", PANO_RECT, [4, 5], PANO_CROP)],
    )
    al = make_album(derived)
    al.spreads[2] = pano
    s3 = section(render_album_view(al, tmp_path / "v" / "album.html"), "s3")
    assert f'--x:{B:g};--w:{2 * W:g}">págs. 4–5 · pano-bleed' in s3


def test_cover_is_drawn_as_a_right_page_with_its_dpi(derived, tmp_path):
    al = make_album(
        derived,
        cover=Cover(
            photo_id="A", image=image(derived, "a"), crop=(0.125, 0, 0.75, 1), title="Viaje", subtitle="agosto"
        ),
    )
    out = render_album_view(al, tmp_path / "v" / "album.html")
    cov = re.search(r'id="cubierta">(.*?)</section>', out, re.S).group(1)
    # 3000 px en 306 mm → 249 ppp: por debajo del objetivo
    assert "249 ppp" in cov and 'class="b low"' in cov
    assert f"--cx:{W:g};--cw:{W + 2 * B:g}" in cov
    assert "agosto" in cov
    # Si el contrato trae los ppp de la cubierta, mandan sobre los calculados
    al.cover.dpi = 412.0
    cov = re.search(r'id="cubierta">(.*?)</section>', render_album_view(al, tmp_path / "v" / "album.html"), re.S).group(
        1
    )
    assert "412 ppp" in cov and "249 ppp" not in cov


# --- fotos ------------------------------------------------------------------------------------


def test_photo_is_placed_in_mm_and_cropped(page):
    el = element(page, "B")
    assert "--x:22;--y:18;--w:200;--h:180" in el
    # crop (0,1; 0,2; 0,5; 0,6): imagen al 200 % × 166,67 % desplazada −20 % y −33,33 %
    assert "width:200%;height:166.6667%;left:-20%;top:-33.3333%" in el
    assert 'loading="lazy"' in el


def test_image_paths_are_relative_to_the_html(page, derived, tmp_path):
    rel = os.path.relpath(derived / "b_w.jpg", tmp_path / "Viaje")
    assert rel == "../derived/b_w.jpg"
    assert f'src="{rel}"' in element(page, "B")


def test_rel_url_from_cache_folder_and_encoding():
    assert rel_url(".cache/derived/abc_w.jpg", paths.CACHE / "Viaje") == "../derived/abc_w.jpg"
    assert (
        rel_url(paths.CACHE / "fonts" / "Cormorant[wght].ttf", paths.CACHE / "Viaje")
        == "../fonts/Cormorant%5Bwght%5D.ttf"
    )


def test_dpi_and_warning_badges(page):
    s3 = section(page, "s3")
    assert '<span class="b bad">150 ppp</span>' in s3
    assert '<span class="b low">250 ppp</span>' in s3
    assert "320 ppp</span>" not in s3  # con ppp de sobra no hay distintivo
    assert '<span class="b warn">⚠ 1</span>' in s3
    assert "<li>C: cara en el pliegue</li>" in s3
    assert "<li>C: 150 ppp (mínimo 200)</li>" in s3 and "<li>D: 250 ppp (objetivo 300)</li>" in s3
    assert re.search(r'<section class="spread k-body warn" id="s3">', page)
    assert re.search(r'<a href="#s3" class="k-body warn"', page)
    assert '<span class="b role">portada</span>' in section(page, "s2")


def test_marks_sit_inside_the_trim_of_their_page(page):
    s2 = section(page, "s2")
    ov = re.search(r'<a class="el ov"[^>]*style="([^"]*)"', s2).group(1)
    assert ov == f"--x:{W:g};--y:0;--w:{W:g};--h:{H:g}"


def test_inner_bleed_does_not_paint_over_the_facing_page(page, derived, tmp_path):
    # Portada a sangre en la pág. 3: su sangrado interior (x 297–300) se recorta en el lomo
    assert "clip-path:inset(0 calc(0 * var(--mm)) 0 calc(3 * var(--mm)))" in element(page, "A")
    assert "clip-path" not in element(page, "B")
    # Una panorámica de las dos páginas no se recorta
    al = make_album(derived)
    al.spreads[2].elements[0] = photo(derived, "B", PANO_RECT, [4, 5], PANO_CROP)
    assert "clip-path" not in element(render_album_view(al, tmp_path / "v" / "album.html"), "B")


def test_single_page_keeps_its_own_inner_bleed(derived, tmp_path):
    # En la pág. 1 no hay página enfrente: su sangrado interior se ve (atenuado), no se recorta
    al = make_album(derived)
    al.spreads[0].elements.append(
        photo(derived, "Z", (W - B, -B, W + 2 * B, H + 2 * B), [1], (0.125, 0, 0.75, 1), key="e")
    )
    assert "clip-path" not in element(render_album_view(al, tmp_path / "v" / "album.html"), "Z")


def test_missing_work_image_gets_a_placeholder(derived, tmp_path):
    (derived / "b_w.jpg").unlink()
    out = render_album_view(make_album(derived), tmp_path / "v" / "album.html")
    assert 'class="el ph missing"' in element(out, "B")
    assert "no encuentro la imagen de trabajo" in out
    assert 'class="el ph"' in element(out, "C")


# --- textos y mapas ---------------------------------------------------------------------------


def test_text_uses_book_typography(page):
    m = re.search(r'<div class="el tx st-title" style="([^"]*)"', page)
    css = m.group(1)
    assert "font-size:calc(19.05 * var(--mm))" in css  # 54 pt = 19,05 mm
    assert "&quot;album-serif&quot;" in css
    assert "font-weight:500" in css  # eje wght de la fuente variable
    assert "text-align:center" in css and "justify-content:flex-end" in css
    cap = re.search(r'<div class="el tx st-caption" style="([^"]*)"', page).group(1)
    assert "letter-spacing:0.04em" in cap and "--tr:0.04" in cap and "text-align:right" in cap
    assert "font-weight" not in cap  # fuente estática: sin negrita sintética
    col = re.search(r'<div class="el tx st-colophon".*?</div></div>', page, re.S).group(0)
    assert "font-weight:400" in col
    assert col.count('<div class="ln">') == 2  # las líneas las parte el maquetador
    assert "line-height:1.5" in col


def test_variable_font_without_weight_uses_its_default_instance(derived, tmp_path):
    # Sin `weight`, texts.py mide (y el PDF imprimirá) la instancia por defecto de la fuente
    # (Cormorant: 300), no el 400 que pondría el navegador por su cuenta
    al = make_album(derived)
    al.spreads[3].elements[1].weight = None
    al.spreads[1].elements[0].labels.append(MapLabel(x=20, y=30, text="Venecia", size_pt=15, font="serif"))
    out = render_album_view(al, tmp_path / "v" / "album.html")
    col = re.search(r'<div class="el tx st-colophon" style="([^"]*)"', out).group(1)
    assert "font-weight:300" in col
    label = re.search(r"<text [^>]*>Venecia</text>", out).group(0)
    assert 'font-weight="300"' in label
    assert "font-weight" not in re.search(r"<text [^>]*>Roma", out).group(0)  # sans estática: nada


def test_map_is_inline_svg_in_mm(page):
    svg = re.search(r'<svg class="el mp".*?</svg>', page, re.S).group(0)
    assert "--x:30;--y:40;--w:240;--h:200" in svg
    assert 'viewBox="0 0 240 200"' in svg
    assert 'points="10,20 50.5,60 200,150"' in svg
    assert 'stroke-dasharray="1.2 1"' in svg and 'stroke-width="0.35"' in svg
    assert svg.count("<circle") == 2 and 'class="em"' in svg
    assert 'text-anchor="end"' in svg and 'font-size="2.8222"' in svg  # 8 pt
    assert "Roma &lt;norte&gt;" in svg


def test_map_marks_keep_the_contract_geometry(page):
    """Lo que se ve mide lo que dice album.json: la discontinua con extremos rectos (con
    «round» cada trazo crecería medio grosor por lado) y el halo de papel por debajo del punto
    (centrado en el borde se comería medio grosor de su radio)."""
    svg = re.search(r'<svg class="el mp".*?</svg>', page, re.S).group(0)
    line = re.search(r"<polyline [^>]*>", svg).group(0)
    assert 'stroke-dasharray="1.2 1"' in line and 'stroke-linecap="butt"' in line
    circles = re.findall(r"<circle [^>]*>", svg)
    assert circles and all('paint-order="stroke"' in c for c in circles)


def test_solid_route_keeps_round_caps(derived, tmp_path):
    al = make_album(derived)
    al.spreads[1].elements[0].dash_mm = None
    out = render_album_view(al, tmp_path / "v" / "album.html")
    line = re.search(r"<polyline [^>]*>", out).group(0)
    assert "stroke-dasharray" not in line and 'stroke-linecap="round"' in line


def test_everything_user_supplied_is_escaped(derived, tmp_path):
    evil = '<script>alert(1)</script> & "x"'
    al = make_album(derived, title=evil, name=evil, warnings=[evil])
    al.spreads[2].elements[1].warnings.append('<img src=x onerror="alert(2)">')
    al.spreads[3].elements[1].text = evil
    al.spreads[3].elements[1].color = "red;background:url(x)"  # no es hex: se ignora
    out = render_album_view(al, tmp_path / "v" / "album.html")
    assert "<script>alert" not in out and 'onerror="alert' not in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; &quot;x&quot;" in out
    assert "background:url(x)" not in out
    assert out.count("<script>") == 1  # solo el nuestro


# --- guías y páginas sueltas --------------------------------------------------------------------


def test_single_pages_are_drawn_on_their_side(page):
    # (None, 1): solo la derecha, con su sangrado; (6, None): solo la izquierda
    assert f'style="--cx:{W:g};--cw:{W + 2 * B:g}"' in section(page, "s1")
    assert f'style="--cx:0;--cw:{W + 2 * B:g}"' in section(page, "s4")
    assert f'style="--cx:0;--cw:{2 * W + 2 * B:g}"' in section(page, "s3")


def test_guides_follow_the_book_spec(page, album):
    spec = spec_of(album)
    s3 = section(page, "s3")
    guides = re.search(r'<svg class="el guides".*?</svg>', s3, re.S).group(0)
    assert f'viewBox="{-B:g} {-B:g} {2 * W + 2 * B:g} {H + 2 * B:g}"' in guides
    trim = re.search(r'<g class="trim">(.*?)</g>', guides).group(1)
    assert trim.count("<rect") == 2
    safe = re.search(r'<g class="safe">(.*?)</g>', guides).group(1)
    sx, sy, sw, sh = spec.to_spread(spec.safe_box("right"), "right")
    assert f'<rect x="{sx:g}" y="{sy:g}" width="{sw:g}" height="{sh:g}"/>' in safe
    grid = re.search(r'<g class="grid">(.*?)</g>', guides).group(1)
    assert grid.count("<rect") == 2 * (1 + spec.columns + spec.rows)
    fold = re.search(r'<g class="fold">(.*?)</g>', guides).group(1)
    assert f'x="{W - 10:g}" y="0" width="20"' in fold
    # Página suelta: solo media franja de pliegue, la de su lado
    fold1 = re.search(r'<g class="fold">(.*?)</g>', section(page, "s1")).group(1)
    assert f'x="{W:g}" y="0" width="10"' in fold1


def test_toolbar_and_default_guides(page):
    body = re.search(r"<body[^>]*>", page).group(0)
    assert 'class="g-trim g-bleed g-marks"' in body
    for g, _, _ in GUIDES:
        assert f'data-g="{g}"' in page
    assert 'id="zoom"' in page and 'id="fit"' in page and 'id="real"' in page
    assert f'data-sw="{2 * W + 2 * B:g}"' in body


# --- comprobaciones ---------------------------------------------------------------------------


def test_problems_reach_the_page(derived, tmp_path):
    al = make_album(derived)
    al.spreads[2].elements.append(text("bad", 4, (5, 5, 100, 10), "cerca del corte"))
    out = render_album_view(al, tmp_path / "v" / "album.html")
    assert "<li>texto «cerca del corte»: fuera de la zona segura</li>" in section(out, "s3")


# --- contrato y determinismo --------------------------------------------------------------------


def test_accepts_the_model_dump_and_is_deterministic(album, tmp_path):
    out = tmp_path / "Viaje" / "album.html"
    a = render_album_view(album.model_dump(by_alias=True), out)
    b = render_album_view(album, out)
    assert a == b
    assert write_album_view(album.model_dump(by_alias=True), out) == out
    assert out.read_text(encoding="utf-8") == a


def test_chapter_name_comes_from_its_opening(derived, tmp_path):
    al = make_album(derived)
    al.spreads[1] = Spread(
        index=2,
        kind="opening",
        pages=(2, 3),
        chapter="c1",
        templates=["o", "p"],
        elements=[
            text("n", 2, (30, 30, 100, 6), "II", style="chapter_number"),
            text("t", 2, (30, 40, 200, 20), "Bolonia", style="chapter_title", font="serif", size=46),
        ],
    )
    out = render_album_view(al, tmp_path / "v" / "album.html")
    assert '<span class="chap">II · Bolonia</span>' in section(out, "s3")
