import math

import pytest
from support.templates import FORMATS, SQUARE, TOL, close, inside, resolved_all, spec_of

from resumen.album.templates.checks import check_catalog
from resumen.album.templates.definitions import ALL, body_templates, catalog, spread_templates
from resumen.album.templates.resolution import resolve


def gap(a, b):
    return (max(b[0] - (a[0] + a[2]), a[0] - (b[0] + b[2])), max(b[1] - (a[1] + a[3]), a[1] - (b[1] + b[3])))


def mirror(r, spec):
    return (spec.width - r[0] - r[2], r[1], r[2], r[3])


def orientation(slot):
    """Vertical por debajo de 0,9 y apaisado por encima de 1,1."""
    return "portrait" if slot.aspect < 0.9 else "landscape" if slot.aspect > 1.1 else "square"


def templates_for(role):
    return [t for t in catalog().values() if t.role == role]


# --- invariantes de toda la biblioteca -----------------------------------------------


@pytest.mark.parametrize("fmt", FORMATS + ["portrait_a4"])
def test_catalog_passes_every_design_check(fmt):
    """Con los márgenes y la medianil de config.yaml: si alguien los toca, que salte aquí."""
    assert check_catalog(spec_of(fmt)) == []


@pytest.mark.parametrize("fmt", FORMATS)
def test_slots_inside_bleed_and_unbled_slots_inside_content(fmt):
    spec = spec_of(fmt)
    b = spec.bleed
    for t, side, r in resolved_all(spec):
        tw = spec.width * (2 if side == "spread" else 1)
        for s in r.slots:
            assert inside(s.rect, (-b, -b, tw + 2 * b, spec.height + 2 * b)), (t.id, side)
            if not s.bleed and side != "spread":
                assert inside(s.rect, spec.content_box(side)), (t.id, side)
            if side == "spread" and not s.bleed:  # dentro de la unión de las dos cajas
                lx = spec.content_box("left")[0]
                rx, _, rw, _ = spec.content_box("right")
                _, cy, _, ch = spec.content_box("right")
                assert inside(s.rect, (lx, cy, spec.width + rx + rw - lx, ch)), t.id


@pytest.mark.parametrize("fmt", FORMATS)
def test_no_overlaps_and_facing_neighbours_at_exactly_one_gutter(fmt):
    spec = spec_of(fmt)
    g = spec.gutter
    module = min(spec.col_width(), spec.row_height()) + g
    for t, side, r in resolved_all(spec):
        rects = [s.rect for s in r.slots]
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                dx, dy = gap(rects[i], rects[j])
                assert max(dx, dy) >= g - TOL, (t.id, side, i, j)
                facing = dx if dy < 0 else dy if dx < 0 else None
                if facing is not None:  # una medianil exacta o aire deliberado (≥ 1 módulo más)
                    assert abs(facing - g) < TOL or facing >= g + module - TOL, (t.id, side, i, j, facing)


@pytest.mark.parametrize("fmt", FORMATS)
def test_page_slot_edges_on_grid_lines_or_bleed(fmt):
    spec = spec_of(fmt)
    cx, cy, _, _ = spec.content_box("right")
    mx, my, g, b = spec.col_width() + spec.gutter, spec.row_height() + spec.gutter, spec.gutter, spec.bleed

    def on_grid(v, start, module, end=False):
        k = (v + (g if end else 0) - start) / (module / 4)  # cuartos de módulo
        return abs(k - round(k)) < 1e-6

    for t, side, r in resolved_all(spec):
        if side != "right":
            continue
        for s in r.slots:
            x, y, w, h = s.rect
            assert on_grid(x, cx, mx) or abs(x + b) < TOL, (t.id, "x0")
            assert on_grid(x + w, cx, mx, end=True) or abs(x + w - spec.width - b) < TOL, (t.id, "x1")
            assert on_grid(y, cy, my) or abs(y + b) < TOL, (t.id, "y0")
            assert on_grid(y + h, cy, my, end=True) or abs(y + h - spec.height - b) < TOL, (t.id, "y1")


@pytest.mark.parametrize("fmt", FORMATS)
def test_text_areas_headers_and_footers_inside_safe_box_and_clear_of_photos(fmt):
    spec = spec_of(fmt)
    for t, side, r in resolved_all(spec):
        page_sides = ("left", "right") if side == "spread" else (side,)
        for name, a in r.areas.items():
            assert any(
                inside(spec.to_page(a, ps) if side == "spread" else a, spec.safe_box(ps)) for ps in page_sides
            ), (t.id, name)
            for s in r.slots:
                assert max(gap(a, s.rect)) >= spec.gutter - TOL, (t.id, name)
        for boxes in (r.headers, r.footers):
            for ps, box in boxes.items():
                assert ps in page_sides
                assert inside(box, spec.safe_box(ps)), (t.id, side, ps)
                assert box[2] > 0 and box[3] > 0
                for s in r.slots:
                    rect = spec.to_page(s.rect, ps) if side == "spread" else s.rect
                    assert max(gap(box, rect)) >= spec.gutter / 2 - TOL, (t.id, side, ps)


@pytest.mark.parametrize("fmt", FORMATS)
def test_left_page_is_the_mirror_of_the_right(fmt):
    spec = spec_of(fmt)
    for t in catalog().values():
        if t.kind != "page":
            continue
        rr, rl = resolve(t, spec, "right"), resolve(t, spec, "left")
        for a, b in zip(rr.slots, rl.slots):
            assert close(mirror(a.rect, spec), b.rect), t.id
            assert math.isclose(a.aspect, b.aspect) and math.isclose(a.area, b.area)
        for name in rr.areas:
            assert close(mirror(rr.areas[name], spec), rl.areas[name]), (t.id, name)
        for x, y in ((rr.header, rl.header), (rr.footer, rl.footer)):
            assert (x is None) == (y is None), t.id
            if x is not None:
                assert close(mirror(x, spec), y), t.id


# --- cobertura de la biblioteca ---------------------------------------------------------


def test_every_photo_count_has_at_least_two_body_templates():
    for n in range(1, 7):
        assert len(body_templates(n)) >= 2, n
    assert all(t.kind == "page" and t.role == "body" for t in body_templates())
    assert sum(len(body_templates(n)) for n in range(1, 7)) == len(body_templates())


@pytest.mark.parametrize("fmt", SQUARE)
def test_every_photo_count_offers_all_portrait_and_mixed_pages(fmt):
    """El corpus es ~90 % vertical 3:4: cada cantidad 1–6 tiene una maqueta solo de verticales;
    de 2 a 5 hay además alguna que mezcla orientaciones."""
    spec = spec_of(fmt)
    for n in range(1, 7):
        kinds = []
        for t in body_templates(n):
            r = resolve(t, spec, "right")
            cover = [s for s in r.slots if s.fit == "cover"]
            if len(cover) == n:
                kinds.append({orientation(s) for s in cover})
        assert {"portrait"} in kinds, n
        if 2 <= n <= 5:
            assert any(k >= {"portrait", "landscape"} for k in kinds), n


@pytest.mark.parametrize("fmt", SQUARE)
def test_slot_aspects_cover_common_photo_shapes(fmt):
    spec = spec_of(fmt)
    aspects = [s.aspect for t in body_templates() for s in resolve(t, spec, "right").slots if s.fit == "cover"]
    # formas de cámara casi exactas; la tira (8×4 módulos = 2,08) conserva el 96 % de un 2:1
    for target, tol in ((0.75, 0.02), (1.0, 0.02), (4 / 3, 0.025), (1.5, 0.025), (2.0, 0.04)):
        assert any(abs(a / target - 1) < tol for a in aspects), target
    pano = [s.aspect for t in spread_templates() for s in resolve(t, spec, "spread").slots]
    assert max(pano) > 3  # panorámica del móvil


@pytest.mark.parametrize("fmt", SQUARE)
def test_portrait_slots_match_iphone_aspect_closely(fmt):
    """Los huecos verticales del cuerpo conservan ≥ 95 % de una foto 3:4; los que no, son 2:3
    deliberados (y aun así conservan ≥ 87 % de una 3:4)."""
    spec = spec_of(fmt)
    two_thirds = 0
    for t in body_templates():
        for s in resolve(t, spec, "right").slots:
            if s.fit == "cover" and orientation(s) == "portrait":
                kept = min(s.aspect / 0.75, 0.75 / s.aspect)
                if kept < 0.95:
                    assert abs(s.aspect / (2 / 3) - 1) < 0.02 and kept >= 0.87, (t.id, s.aspect)
                    two_thirds += 1
    assert two_thirds <= 2  # la excepción, no la regla


def test_roles_have_templates_with_the_expected_areas():
    for role in ("title", "front_map", "front_photo", "opening_text", "opening_photo", "closing"):
        assert templates_for(role), role
    assert all(set(t.areas) == {"title", "dates", "route"} for t in templates_for("title"))
    assert all(set(t.areas) == {"map", "summary"} for t in templates_for("front_map"))
    openings = templates_for("opening_text")
    assert all({"number", "title", "dates", "places"} <= set(t.areas) and not t.slots for t in openings)
    assert any("map" in t.areas for t in openings) and any("map" not in t.areas for t in openings)
    photos = templates_for("opening_photo") + templates_for("front_photo")
    assert all(t.count == 1 for t in photos)
    assert any(t.slots[0].bleed == ALL for t in templates_for("opening_photo"))
    assert any(t.slots[0].fit == "contain" for t in templates_for("opening_photo"))
    assert any(t.slots[0].bleed == ALL for t in templates_for("front_photo"))
    for t in templates_for("closing"):
        assert "colophon" in t.areas
        assert t.count == 0 if t.id == "closing-text" else t.count == 1 and t.slots[0].fit == "contain"
    assert all(not t.header and not t.footer for r in ("title", "front_map", "opening_text") for t in templates_for(r))


def test_spread_templates_include_bleed_and_margin_panoramas():
    spec = spec_of()
    spreads = spread_templates()
    assert spreads and all(t.kind == "spread" for t in spreads)
    assert spread_templates(1) and all(t.count == 1 for t in spread_templates(1))
    full = resolve(catalog()["s1-panorama-bleed"], spec, "spread").slots[0]
    b, W, H = spec.bleed, spec.width, spec.height
    assert close(full.rect, (-b, -b, 2 * W + 2 * b, H + 2 * b))
    assert full.sides == ("left", "right") and full.size == "hero"
    assert math.isclose(full.area, 1.0)
    margin = resolve(catalog()["s1-panorama"], spec, "spread").slots[0]
    assert close((margin.rect[0], margin.rect[0] + margin.rect[2]), (spec.margins.outer, 2 * W - spec.margins.outer))


def test_ids_are_unique_and_stable():
    ids = list(catalog())
    assert len(ids) == len(set(ids))
    assert ids == [
        "p1-bleed",
        "p1-bleed-outer",
        "p1-bleed-top",
        "p1-mat",
        "p1-mat-air",
        "p1-portrait",
        "p1-landscape",
        "p2-portraits",
        "p2-portraits-step",
        "p2-big-small",
        "p2-portrait-landscape",
        "p2-landscape-portrait",
        "p2-landscapes",
        "p2-landscapes-step",
        "p3-big-two",
        "p3-two-big",
        "p3-row",
        "p3-portrait-two",
        "p3-landscape-two",
        "p3-wide-two",
        "p3-strips",
        "p4-grid-portraits",
        "p4-grid-landscapes",
        "p4-big-three",
        "p4-wide-three",
        "p4-pinwheel",
        "p4-row",
        "p5-big-four",
        "p5-four-big",
        "p5-rows",
        "p5-rows-mixed",
        "p5-mosaic",
        "p6-grid-portraits",
        "p6-grid-landscapes",
        "p6-two-four",
        "p6-mosaic",
        "s1-panorama-bleed",
        "s1-panorama",
        "s3-bleed-two",
        "title",
        "front-map",
        "front-photo-bleed",
        "front-photo-mat",
        "opening-text-map",
        "opening-text",
        "opening-photo-bleed",
        "opening-photo-bleed-outer",
        "opening-photo-mat",
        "closing-top",
        "closing-side",
        "closing-text",
    ]
    for t in catalog().values():
        if t.kind == "page" and t.role == "body":
            assert t.id.startswith(f"p{t.count}-")
        if t.kind == "spread":
            assert t.id.startswith(f"s{t.count}-")


def test_sizes_are_consistent_with_areas():
    spec = spec_of()
    rank = {s: i for i, s in enumerate(("small", "medium", "large", "hero"))}
    for t, side, r in resolved_all(spec):
        for a in r.slots:
            assert a.size in rank
            if a.size == "hero":
                assert a.area >= 0.45 or (side == "spread" and a.area >= 0.25), t.id
            if a.size == "small":
                assert a.area <= 0.11, t.id
            for b in r.slots:  # dentro de una maqueta, más grande nunca es «menos»
                if a.area > b.area + 1e-3:
                    assert rank[a.size] >= rank[b.size], t.id
    assert all(t.family for t in catalog().values())
