"""Una maqueta resuelta a milímetros: huecos, pliegue, cabecera, pie y marcos."""

import copy
import json
import math
import pickle
from dataclasses import asdict

import pytest
from support.templates import FORMATS, TOL, close, inside, resolved_all, spec_of

from resumen.album.templates.checks import check_template
from resumen.album.templates.definitions import body_templates, catalog
from resumen.album.templates.model import SlotDef, Template
from resumen.album.templates.resolution import band_of, fit_contain, resolve, text_band


def test_band_marks_the_fold_zone_of_the_slot():
    spec = spec_of()
    W, b, f = spec.width, spec.bleed, spec.fold
    bleed = catalog()["p1-bleed"]
    right = resolve(bleed, spec, "right").slots[0]
    assert close(right.band, (0.0, (f + b) / (W + 2 * b)))
    left = resolve(bleed, spec, "left").slots[0]
    assert close(left.band, ((W - f + b) / (W + 2 * b), 1.0))
    # un hueco dentro de la caja de contenido nunca llega al pliegue (margen interior > fold)
    for t in body_templates():
        for side in ("left", "right"):
            for s in resolve(t, spec, side).slots:
                if "inner" not in s.bleed:
                    assert s.band is None, t.id
    pano = resolve(catalog()["s1-panorama-bleed"], spec, "spread").slots[0]
    assert close(pano.band, ((W - f + b) / (2 * W + 2 * b), (W + f + b) / (2 * W + 2 * b)))
    s3 = resolve(catalog()["s3-bleed-two"], spec, "spread").slots
    x, _, w, _ = s3[0].rect
    assert close(s3[0].band, ((W - f - x) / w, (W + f - x) / w))
    assert s3[1].band is None and s3[2].band is None


def test_band_of_helper_for_arbitrary_frames():
    spec = spec_of()
    assert band_of((5.0, 0, 10.0, 10), spec, "right") == (0.0, 0.5)
    assert band_of((20.0, 0, 10.0, 10), spec, "right") is None
    assert band_of((285.0, 0, 10.0, 10), spec, "left") == (0.5, 1.0)
    assert band_of((280.0, 0, 40.0, 10), spec, "spread") == (0.25, 0.75)


def test_spread_slot_crossing_the_spine_bleeds_only_on_its_outer_side():
    spec = spec_of()
    big, small1, small2 = resolve(catalog()["s3-bleed-two"], spec, "spread").slots
    x, y, w, h = big.rect
    assert close((x, y, h), (-spec.bleed, -spec.bleed, spec.height + 2 * spec.bleed))
    assert math.isclose(x + w + spec.gutter, small1.rect[0])  # una medianil hasta las pequeñas
    assert big.sides == ("left", "right") and small1.sides == small2.sides == ("right",)
    assert math.isclose(small1.rect[0] + small1.rect[2], 2 * spec.width - spec.margins.outer)


def test_signed_columns_place_spread_slots_on_either_page():
    spec = spec_of()
    W = spec.width
    t = Template(
        "x",
        "spread",
        "body",
        (
            SlotDef((-12, 0, 6, 4)),
            SlotDef((-6, 0, 6, 4), frozenset({"inner"})),
            SlotDef((0, 0, 6, 4), frozenset({"inner"})),
            SlotDef((6, 0, 6, 4)),
        ),
        family="x",
    )
    a, b, c, d = resolve(t, spec, "spread").slots
    assert close(a.rect, spec.grid_rect("left", 6, 0, 6, 4))
    xb, _, wb, _ = b.rect
    assert math.isclose(xb + wb, W + spec.bleed)  # sangra hasta pasar el lomo
    assert math.isclose(c.rect[0], W - spec.bleed)
    assert close(d.rect, spec.to_spread(spec.grid_rect("right", 6, 0, 6, 4), "right"))
    assert a.sides == b.sides == ("left",) and c.sides == d.sides == ("right",)


def test_area_and_face_box():
    spec = spec_of()
    s, b, W = spec.safe, spec.bleed, spec.width
    full = resolve(catalog()["p1-bleed"], spec, "right")
    assert math.isclose(full.slots[0].area, 1.0)
    fb = full.slots[0].face_box
    assert close(
        fb,
        (
            (s + b) / (W + 2 * b),
            (s + b) / (W + 2 * b),
            (W - 2 * s) / (W + 2 * b),
            (spec.height - 2 * s) / (spec.height + 2 * b),
        ),
    )
    inner = resolve(catalog()["p2-portraits"], spec, "right")
    assert all(sl.face_box == (0.0, 0.0, 1.0, 1.0) for sl in inner.slots)


def test_header_and_footer_sit_in_the_margins_aligned_with_the_content_box():
    spec = spec_of()
    cx, cy, cw, ch = spec.content_box("right")
    r = resolve(catalog()["p2-portraits"], spec, "right")
    hx, hy, hw, hh = r.header
    assert close((hx, hw), (cx, cw)) and math.isclose(hy, spec.safe)
    assert math.isclose(hy + hh, cy - spec.gutter / 2)
    fx, fy, fw, fh = r.footer
    assert close((fx, fw), (cx, cw)) and math.isclose(fy, cy + ch + spec.gutter / 2)
    assert math.isclose(fy + fh, spec.height - spec.safe)
    assert r.header_side == r.footer_side == "right"
    # igual en todas las páginas: los textos corridos forman un sistema
    for t in body_templates():
        rr = resolve(t, spec, "right")
        if rr.header:
            assert close((rr.header[1], rr.header[3]), (hy, hh)), t.id
        if rr.footer:
            assert close((rr.footer[1], rr.footer[3]), (fy, fh)), t.id


def test_bleeding_slots_take_the_header_or_footer_away():
    spec = spec_of()
    cat = catalog()
    full = resolve(cat["p1-bleed"], spec, "left")
    assert full.header is None and full.footer is None and not full.headers
    top = resolve(cat["p1-bleed-top"], spec, "right")
    assert top.header is None and top.footer is not None
    pano = resolve(cat["s1-panorama"], spec, "spread")
    assert set(pano.headers) == set(pano.footers) == {"left", "right"}
    assert pano.header_side == "left" and pano.footer_side == "right"
    assert pano.header == pano.headers["left"] and pano.footer == pano.footers["right"]
    s3 = resolve(cat["s3-bleed-two"], spec, "spread")
    assert set(s3.headers) == {"right"} and s3.header_side == "right"
    big = spec.to_page(s3.slots[0].rect, "right")
    assert s3.header[0] >= big[0] + big[2] + spec.gutter / 2 - TOL  # a la derecha de la foto a sangre


def test_header_flag_false_means_no_box_even_with_room():
    spec = spec_of()
    t = Template("x", "page", "body", (SlotDef((0, 2, 6, 6)),), header=False, footer=False, family="x")
    r = resolve(t, spec, "right")
    assert r.header is None and r.footer is None
    assert check_template(t, spec) == []


def test_header_takes_the_widest_free_stretch_when_a_slot_bleeds_through_the_top():
    spec = spec_of()
    t = Template("x", "page", "body", (SlotDef((7, 0, 5, 6), frozenset({"top", "outer"})),), family="x")
    r = resolve(t, spec, "right")
    x0 = r.slots[0].rect[0]
    hx, _, hw, _ = r.header
    assert math.isclose(hx, spec.content_box("right")[0])
    assert math.isclose(hx + hw, x0 - spec.gutter / 2)
    assert r.footer[2] == spec.content_box("right")[2]  # abajo no sangra


def test_text_band_is_inside_safe_box_in_every_format():
    for fmt in FORMATS:
        spec = spec_of(fmt)
        for side in ("left", "right"):
            for where in ("header", "footer"):
                y0, y1 = text_band(spec, side, where)
                _, sy, _, sh = spec.safe_box(side)
                assert sy - TOL <= y0 < y1 <= sy + sh + TOL, (fmt, side, where)


def test_fit_contain_keeps_aspect_and_alignment():
    box = (10.0, 20.0, 200.0, 100.0)
    x, y, w, h = fit_contain(box, 1.0)
    assert close((x, y, w, h), (60.0, 20.0, 100.0, 100.0))
    assert close(fit_contain(box, 4.0), (10.0, 45.0, 200.0, 50.0))
    assert close(fit_contain(box, 4.0, "top"), (10.0, 20.0, 200.0, 50.0))
    assert close(fit_contain(box, 4.0, "bottom"), (10.0, 70.0, 200.0, 50.0))
    assert close(fit_contain(box, 2.0), box)  # mismo aspecto: la caja entera
    # inner/outer según el lado: en una derecha el lomo está a la izquierda
    assert close(fit_contain(box, 1.0, "inner", "right"), (10.0, 20.0, 100.0, 100.0))
    assert close(fit_contain(box, 1.0, "outer", "right"), (110.0, 20.0, 100.0, 100.0))
    assert close(fit_contain(box, 1.0, "inner", "left"), (110.0, 20.0, 100.0, 100.0))
    assert close(fit_contain(box, 1.0, "outer", "left"), (10.0, 20.0, 100.0, 100.0))
    assert close(fit_contain(box, 1.0, "inner", "spread", spine_x=5.0), (10.0, 20.0, 100.0, 100.0))
    assert close(fit_contain(box, 1.0, "inner", "spread", spine_x=500.0), (110.0, 20.0, 100.0, 100.0))
    assert close(fit_contain(box, 1.0, "inner", "spread"), (60.0, 20.0, 100.0, 100.0))
    # caja centrada en el lomo: «inner» no tiene lado, se centra
    assert close(fit_contain(box, 1.0, "inner", "spread", spine_x=110.0), (60.0, 20.0, 100.0, 100.0))
    with pytest.raises(ValueError):
        fit_contain(box, 0.0)
    with pytest.raises(ValueError):
        fit_contain(box, 1.0, "diagonal")


def test_contain_slots_frame_any_photo_inside_their_box():
    spec = spec_of()
    for t, side, r in resolved_all(spec):
        for s in r.slots:
            if s.fit != "contain":
                continue
            for aspect in (0.46, 0.5625, 0.75, 1.0, 4 / 3, 1.78, 2.48):
                fr = fit_contain(s.rect, aspect, s.align, side, spine_x=spec.width)
                assert inside(fr, s.rect) and math.isclose(fr[2] / fr[3], aspect), (t.id, aspect)
                assert math.isclose(fr[2], s.rect[2]) or math.isclose(fr[3], s.rect[3])


def test_closing_side_photo_leans_towards_the_spine():
    spec = spec_of()
    s = resolve(catalog()["closing-side"], spec, "left").slots[0]
    fr = fit_contain(s.rect, 0.6, s.align, "left")
    assert math.isclose(fr[0] + fr[2], s.rect[0] + s.rect[2])  # izquierda: el lomo a la derecha


def test_resolve_is_cached_deterministic_and_read_only():
    spec = spec_of()
    t = catalog()["opening-text-map"]
    r1 = resolve(t, spec, "left")
    assert resolve(t, spec, "left") is r1
    assert resolve(t, spec_of(), "left") == r1  # spec igual → mismo resultado
    with pytest.raises(TypeError):
        r1.areas["map"] = (0, 0, 1, 1)
    with pytest.raises(TypeError):
        r1.headers["left"] = (0, 0, 1, 1)
    with pytest.raises(TypeError):
        r1.areas.update(map=(0, 0, 1, 1))
    assert hash(t) == hash(catalog()["opening-text-map"])
    # recalculado de cero (sin caché) da lo mismo
    resolve.cache_clear()
    r2 = resolve(t, spec_of(), "left")
    assert r2 is not r1 and r2 == r1


def test_catalog_templates_cannot_be_mutated():
    """Las maquetas son claves de la caché de `resolve`: mutar sus áreas la corrompería."""
    t = catalog()["opening-text-map"]
    with pytest.raises(TypeError):
        t.areas["map"] = (0, 0, 1, 1)
    with pytest.raises(TypeError):
        del t.areas["map"]
    own = Template("x", "page", "title", (), {"title": [0, 0, 12, 2]}, family="x")
    assert own.areas == {"title": (0, 0, 12, 2)} and isinstance(own.areas, dict)


def test_resolved_is_a_plain_serializable_value():
    """Un resultado se puede volcar a JSON, copiar y enviar a otro proceso (pickle)."""
    spec = spec_of()
    r = resolve(catalog()["opening-text-map"], spec, "left")
    assert pickle.loads(pickle.dumps(r)) == r
    assert copy.deepcopy(r) == r
    d = asdict(r)
    assert d["areas"]["map"] == r.areas["map"]
    assert json.loads(json.dumps(r.areas)) == {k: list(v) for k, v in r.areas.items()}
    s = resolve(catalog()["p2-portraits"], spec, "right")
    assert json.loads(json.dumps(s.headers))["right"] == list(s.header)


def test_slot_edges_have_a_fixed_order():
    """`edges` es lo que va a album.json: el orden de un frozenset cambia entre procesos."""
    spec = spec_of()
    full = resolve(catalog()["p1-bleed"], spec, "right").slots[0]
    assert full.edges == ("top", "bottom", "outer", "inner")
    top = resolve(catalog()["p1-bleed-top"], spec, "left").slots[0]
    assert top.edges == ("top", "outer", "inner")
    assert resolve(catalog()["p2-portraits"], spec, "left").slots[0].edges == ()
    for _, _, r in resolved_all(spec):
        for s in r.slots:
            assert set(s.edges) == s.bleed


def test_resolve_rejects_wrong_side():
    spec = spec_of()
    with pytest.raises(ValueError):
        resolve(catalog()["p1-bleed"], spec, "spread")
    with pytest.raises(ValueError):
        resolve(catalog()["s1-panorama"], spec, "left")
    with pytest.raises(ValueError):
        resolve(catalog()["p1-bleed"], spec, "middle")


def test_catalog_returns_a_copy():
    cat = catalog()
    cat.pop("p1-bleed")
    assert "p1-bleed" in catalog()
