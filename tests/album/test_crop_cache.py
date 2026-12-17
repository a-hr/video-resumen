"""El memo de recortes: mismo resultado que sin él, en cualquier orden."""

import pytest
from support.crops import CFG, px_aspect, sal_grid

from resumen.album.crop.cache import CropCache, photo_inputs
from resumen.album.crop.solve import best_crop, full_frame
from resumen.album.crop.window import refit


def test_cache_memoizes_and_is_order_independent():
    photos = {
        "a": {
            "width": 4032,
            "height": 3024,
            "faces": [[0.2, 0.3, 0.1, 0.13, 0.9]],
            "saliency": sal_grid(0.1, 0.2, 0.7, 0.9, floor=0.001),
        },
        "b": {"width": 3024, "height": 4032, "faces": [], "saliency": None},
    }
    c1, c2 = CropCache(photos, CFG), CropCache(photos, CFG)
    a1 = c1.get("a", 0.7502)
    a2 = c1.get("a", 0.7498)
    b2 = c2.get("a", 0.7498)
    b1 = c2.get("a", 0.7502)
    assert (a1, a2) == (b1, b2)  # no depende del orden de las consultas
    assert c1.misses == 1 and c1.hits == 1 and len(c1) == 1
    # el recorte devuelto tiene el aspecto exacto del hueco
    assert px_aspect(a1, 4032, 3024) == pytest.approx(0.7502, rel=1e-12)
    assert px_aspect(a2, 4032, 3024) == pytest.approx(0.7498, rel=1e-12)
    # franja o zona segura distintas, otra entrada; la zona segura «entera» es la misma que ninguna
    c1.get("a", 0.75, band=(0.0, 0.05))
    c1.get("a", 0.75, safe=(0.05, 0.05, 0.9, 0.9))
    c1.get("a", 0.75, safe=(0, 0, 1, 1))
    assert len(c1) == 3
    assert c1.full("b") == full_frame(3024, 4032)
    assert c1.size("b") == (3024, 4032)
    assert c1.dpi("b", c1.full("b"), 256.032, 341.376) == pytest.approx(300.0)
    assert c1.faces("a") == [pytest.approx([0.2, 0.3, 0.1, 0.13])]


def test_cache_refit_crosses_the_photo_aspect():
    photos = {"v": {"width": 3024, "height": 4032, "faces": [], "saliency": None}}
    cache = CropCache(photos, CFG)
    for a in (0.7496, 0.75, 0.7504):  # 0,75 = aspecto de la foto
        c = cache.get("v", a)
        assert px_aspect(c, 3024, 4032) == pytest.approx(a, rel=1e-12)
        x, y, w, h = c.rect
        assert x >= 0 and y >= 0 and x + w <= 1 + 1e-12 and y + h <= 1 + 1e-12
        assert c.kept == pytest.approx(w * h) and c.kept > 0.999
    assert cache.misses == 1


def test_refit_updates_kept_and_cost():
    base = best_crop(4032, 3024, [], None, 1.0, cfg=CFG)
    r = refit(base, 4032, 3024, 1.001, CFG)
    assert px_aspect(r, 4032, 3024) == pytest.approx(1.001)
    assert r.kept < base.kept and r.cost == pytest.approx(base.cost + (base.kept - r.kept))
    assert refit(base, 4032, 3024, 1.0, CFG) is base
    with pytest.raises(ValueError):
        refit(base, 4032, 3024, 0.0, CFG)


def test_cache_full_is_memoized_and_matches_full_frame():
    # los huecos `contain` también se consultan miles de veces: sin memo costaban casi un recorte
    face = [0.01, 0.4, 0.08, 0.1, 0.95]
    sal = sal_grid(0.1, 0.2, 0.7, 0.9, floor=0.001)
    cache = CropCache({"a": {"width": 4032, "height": 3024, "faces": [face], "saliency": sal}}, CFG)
    for band, safe in ((None, None), ((0.0, 0.05), None), (None, (0.05, 0.05, 0.9, 0.9))):
        assert cache.full("a", band, safe) == full_frame(4032, 3024, [face], band=band, safe=safe, cfg=CFG)
    misses = cache.misses
    assert cache.full("a", (0.0, 0.05)).faces_in_band == 1 and cache.misses == misses
    assert cache.full("a", safe=(0.05, 0.05, 0.9, 0.9)).faces_cut == 1


def test_photo_inputs_from_cache_files():
    assets = [{"id": "x", "width": 4032, "height": 3024}, {"id": "y", "width": 3024, "height": 4032}]
    analysis = {"features": {"x": {"faces": [[0.1, 0.1, 0.1, 0.1, 0.9]]}}}
    feats = {"features": {"x": {"saliency": {"grid": [1 / 256] * 256}}}}
    p = photo_inputs(assets, analysis, feats)
    assert p["x"]["faces"] == [[0.1, 0.1, 0.1, 0.1, 0.9]] and p["x"]["saliency"]["grid"][0] == 1 / 256
    assert p["y"] == {"width": 3024, "height": 4032, "faces": [], "saliency": None}
    assert photo_inputs(assets)["x"]["faces"] == []


def test_manual_crop_centers_zooms_and_stays_inside():
    from resumen.album.crop.cache import CropCache

    cache = CropCache({"a": {"width": 3000, "height": 4000, "faces": [[0.4, 0.1, 0.2, 0.1, 0.9]], "saliency": None}})
    full = cache.manual("a", 0.75, 0.5, 0.5, 1.0)
    assert full.rect == pytest.approx((0, 0, 1, 1)) and full.kept == pytest.approx(1) and full.faces_cut == 0
    sq = cache.manual("a", 1.0, 0.5, 0.5, 2.0)  # hueco cuadrado, al doble
    assert sq.rect == pytest.approx((0.25, 0.3125, 0.5, 0.375))
    assert (sq.rect[2] * 3000) / (sq.rect[3] * 4000) == pytest.approx(1.0)
    corner = cache.manual("a", 1.0, 1.0, 1.0, 2.0)  # al borde: sin salirse
    assert corner.rect[0] + corner.rect[2] == pytest.approx(1) and corner.rect[1] + corner.rect[3] == pytest.approx(1)
    assert corner.faces_cut == 1  # la cara queda fuera: se avisa
