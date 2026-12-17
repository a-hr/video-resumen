import pytest

from resumen.album.geometry.spec import spec_from_config

ACFG = {
    "format": "square30",
    "formats": {
        "square30": {"width_mm": 300, "height_mm": 300},
        "square20": {"width_mm": 200, "height_mm": 200},
        "landscape_a4": {"width_mm": 297, "height_mm": 210},
    },
    "print": {"bleed_mm": 3, "safe_mm": 12, "fold_mm": 10, "dpi_target": 300, "dpi_min": 200},
    "grid": {
        "columns": 12,
        "rows": 12,
        "gutter_mm": 5,
        "margin_top_mm": 18,
        "margin_bottom_mm": 24,
        "margin_outer_mm": 18,
        "margin_inner_mm": 22,
    },
}


def approx(a, b, eps=1e-9):
    return all(abs(x - y) < eps for x, y in zip(a, b))


def test_pages_and_spreads():
    s = spec_from_config(ACFG, 8)
    assert s.spreads() == [(None, 1), (2, 3), (4, 5), (6, 7), (8, None)]
    assert [s.side(p) for p in (1, 2, 3, 8)] == ["right", "left", "right", "left"]
    with pytest.raises(ValueError):
        spec_from_config(ACFG, 7)


def test_content_box_is_mirrored_and_grid_fills_it():
    s = spec_from_config(ACFG, 24)
    assert s.content_box("right") == (22, 18, 260, 258)
    assert s.content_box("left") == (18, 18, 260, 258)
    assert approx(s.grid_rect("right", 0, 0, 12, 12), s.content_box("right"))
    assert approx(s.grid_rect("left", 0, 0, 12, 12), s.content_box("left"))
    # col 0 está junto al lomo en las dos páginas
    r, lft = s.grid_rect("right", 0, 0, 1, 1), s.grid_rect("left", 0, 0, 1, 1)
    assert r[0] == 22 and abs(lft[0] + lft[2] - (300 - 22)) < 1e-9
    # 3:4 y 4:3 salen casi exactos con esta retícula
    _, _, w, h = s.grid_rect("right", 0, 0, 6, 8)
    assert abs(w / h - 0.75) < 0.01
    _, _, w, h = s.grid_rect("right", 0, 0, 8, 6)
    assert abs(w / h - 4 / 3) < 0.03


def test_bleed_extension_respects_inner_and_outer():
    s = spec_from_config(ACFG, 24)
    box = s.grid_rect("right", 0, 0, 6, 12)
    x, y, w, h = s.extend_to_bleed(box, "right", {"inner", "top"})
    assert (x, y) == (-3, -3) and abs(x + w - (box[0] + box[2])) < 1e-9
    x, y, w, h = s.extend_to_bleed(s.trim_box(), "left", {"top", "bottom", "inner", "outer"})
    assert (x, y, w, h) == (-3, -3, 306, 306)
    x, _, w, _ = s.extend_to_bleed(s.grid_rect("left", 0, 0, 6, 6), "left", {"inner"})
    assert abs(x + w - 303) < 1e-9


def test_safe_box_and_spread_coords():
    s = spec_from_config(ACFG, 24)
    sx, sy, sw, sh = s.safe_box("right")
    assert sx >= s.fold and sy == 12 and sx + sw == 288
    assert s.to_spread((10, 0, 5, 5), "right") == (310, 0, 5, 5)
    assert s.to_page(s.to_spread((10, 0, 5, 5), "left"), "left") == (10, 0, 5, 5)


def test_other_formats_scale_margins():
    s = spec_from_config(ACFG, 24, "square20")
    assert abs(s.scale - 2 / 3) < 1e-9 and abs(s.gutter - 5 * 2 / 3) < 1e-9
    assert s.bleed == 3  # el sangrado es de imprenta: no se escala
    a4 = spec_from_config(ACFG, 24, "landscape_a4")
    assert a4.width == 297 and a4.height == 210 and abs(a4.scale - 0.7) < 1e-9
    x, y, w, h = a4.grid_rect("right", 0, 0, 12, 12)
    assert abs(x + w - (297 - a4.margins.outer)) < 1e-9 and abs(y + h - (210 - a4.margins.bottom)) < 1e-9
