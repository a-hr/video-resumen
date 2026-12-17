"""Rótulos de escena y pies: en su franja, sin encoger."""

import pytest
from support.book_text import ALBUM, FORMATS, photo, spec_for, typesetter
from support.text_checks import check_text, page_rect

from resumen.album.geometry.units import PT_MM
from resumen.album.layout.text_pages import caption_footer, scene_header


@pytest.fixture(scope="module")
def ts():
    return typesetter()


@pytest.fixture(scope="module")
def spec():
    return spec_for()


@pytest.mark.parametrize("page,align", [(6, "left"), (7, "right")])
def test_scene_header_outer_side_and_bottom(ts, spec, page, align):
    side = spec.side(page)
    cb, sb = spec.content_box(side), spec.safe_box(side)
    header = (cb[0], sb[1], cb[2], cb[1] - sb[1] - 1.5)
    el = scene_header(ts, spec, page, header, "Isola della Giudecca")
    assert el["text"] == "ISOLA DELLA GIUDECCA" and el["align"] == align
    check_text(ts, spec, el, header)
    assert page_rect(spec, el)[1] + page_rect(spec, el)[3] >= header[1] + header[3] - 2
    assert scene_header(ts, spec, page, None, "X") is None
    assert scene_header(ts, spec, page, header, None) is None


@pytest.mark.parametrize("fmt", FORMATS)
def test_scene_header_fits_the_margin_band_at_its_size(fmt):
    """La franja de cabecera (de la zona segura a media medianil de la caja) es estrecha:
    el rótulo cabe a su cuerpo en todos los formatos y su línea base no baila."""
    spec = spec_for(fmt)
    ts = typesetter(spec.scale)
    for page in (6, 7):
        side = spec.side(page)
        cb, sb = spec.content_box(side), spec.safe_box(side)
        band = (cb[0], sb[1], cb[2], cb[1] - spec.gutter / 2 - sb[1])
        ys = set()
        for name in ("Roma", "Ávila", "Isola della Giudecca", "Campo Santa Margherita e Mercato"):
            el = scene_header(ts, spec, page, band, name)
            assert el["size_pt"] == ts.size("scene"), (fmt, el["size_pt"])
            check_text(ts, spec, el, band)
            ys.add(round(el["rect"][1], 4))
        assert len(ys) == 1


def test_caption_footer_drops_places_before_shrinking(ts, spec):
    side = spec.side(7)
    cb, sb = spec.content_box(side), spec.safe_box(side)
    y = cb[1] + cb[3] + 3
    footer = (cb[0], y, cb[2], sb[1] + sb[3] - y)
    photos = [
        photo("17:40", "Palazzo Contarini"),
        photo("17:48", "Campo Santa Margherita"),
        photo("18:05", "Ponte dell'Accademia"),
    ]
    el = caption_footer(ts, spec, 7, footer, photos, avoid=["Isola della Giudecca"])
    assert el["text"] == "Palazzo Contarini · Campo Santa Margherita · Ponte dell'Accademia · 17:40–18:05"
    assert el["align"] == "right" and el["size_pt"] == 7
    check_text(ts, spec, el, footer)
    narrow = (footer[0], footer[1], 60, footer[3])
    el = caption_footer(ts, spec, 7, narrow, photos)
    assert el["size_pt"] == 7 and el["text"].endswith("17:40–18:05")
    assert el["text"].count("·") < 3
    check_text(ts, spec, el, narrow)
    assert caption_footer(ts, spec, 7, footer, [{"taken_at": None, "geo": None}]) is None


def test_caption_is_a_discreet_note(ts, spec):
    side = spec.side(9)
    cb, sb = spec.content_box(side), spec.safe_box(side)
    y = cb[1] + cb[3] + spec.gutter / 2
    footer = (cb[0], y, cb[2], sb[1] + sb[3] - y)
    photos = [
        photo("10:15", "Igreja de São Francisco do Porto"),
        photo("11:05", "Miradouro da Vitória"),
        photo("13:20", "Jardins do Palácio de Cristal"),
    ]
    el = caption_footer(ts, spec, 9, footer, photos)
    w = ts.measure(el["text"], el["font"], el["size_pt"], el["weight"], el["tracking"])[0]
    assert w <= ALBUM["texts"]["caption_max_width"] * footer[2] + 1e-6
    assert el["text"].endswith("10:15–13:20") and el["text"].startswith("Igreja de São Francisco do Porto")
    assert el["size_pt"] == ts.size("caption")  # se quitan lugares, no se encoge
    check_text(ts, spec, el, footer)


def test_caption_never_leaves_a_tight_band(ts, spec):
    """Una franja de pie justa para una línea: la caja no se sale por abajo."""
    side = spec.side(7)
    cb = spec.content_box(side)
    lh = ts.size("caption") * ts.style("caption")["line_height"] * PT_MM
    band = (cb[0], cb[1] + cb[3] + 2.0, cb[2], lh + 1e-4)
    el = caption_footer(ts, spec, 7, band, [photo("17:40", "Palazzo Contarini")])
    x, y, w, h = page_rect(spec, el)
    assert y >= band[1] - 1e-6 and y + h <= band[1] + band[3] + 1e-6
