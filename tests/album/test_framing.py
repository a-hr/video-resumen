"""Encuadres girados: el hueco nunca se sale de la foto y cada giro hace lo que dice (puro)."""

import itertools
import math

import numpy as np
import pytest
from PIL import Image

from resumen.album.crop.cache import CropCache
from resumen.album.geometry.framing import (
    faces_in,
    frame_quad,
    homography,
    quad_area,
    quad_aspect,
    quad_bounds,
    quad_px,
    to_frame,
)
from resumen.album.pdf.photos import print_size, warp

W, H = 3000, 4000


def test_without_turns_it_is_the_plain_crop():
    plain = CropCache({"a": {"width": W, "height": H}}).manual("a", 1.2, 0.7, 0.1, 1.5)
    quad = frame_quad(1.2, W, H, 0.7, 0.1, 1.5)
    assert quad_bounds(quad) == pytest.approx(plain.rect, abs=1e-6) and quad_area(quad) == pytest.approx(plain.kept)


@pytest.mark.parametrize(
    "aspect,angle,yaw,pitch",
    list(itertools.product((0.5, 0.75, 1.4), (-180, -90, -44, 3, 90, 133), (-30, 0, 12), (-30, 0, 25))),
)
def test_never_leaves_empty_corners_and_fills_the_photo(aspect, angle, yaw, pitch):
    for x, y in ((0, 0), (0.5, 0.5), (1, 0.9)):
        q = frame_quad(aspect, W, H, x, y, 1.0, angle, yaw, pitch)
        x0, y0, w, h = quad_bounds(q)
        assert x0 >= 0 and y0 >= 0 and x0 + w <= 1 + 1e-9 and y0 + h <= 1 + 1e-9
        assert max(w, h) == pytest.approx(1, abs=1e-6)  # zoom 1 = el mayor posible


def test_turning_keeps_the_shape_and_goes_clockwise():
    q = frame_quad(1.5, W, H, 0.5, 0.5, 2, 10)
    a, b, c, d = [(x * W, y * H) for x, y in q]
    assert math.dist(a, b) / math.dist(b, c) == pytest.approx(1.5) and math.dist(a, c) == pytest.approx(math.dist(b, d))
    # La foto gira como el reloj: lo que estaba a la derecha del centro baja
    right = to_frame(q, np.array([[0.6, 0.5]]))[0]
    assert right[0] > 0.5 and right[1] > 0.5


def test_quarter_turn_and_mirrors():
    ids = lambda q: [(round(x, 4), round(y, 4)) for x, y in q]  # noqa: E731
    up = ids(frame_quad(0.75, W, H, 0.5, 0.5))
    assert up == [(0, 0), (1, 0), (1, 1), (0, 1)]
    assert ids(frame_quad(0.75, W, H, 0.5, 0.5, flip_x=True)) == [up[1], up[0], up[3], up[2]]
    assert ids(frame_quad(0.75, W, H, 0.5, 0.5, flip_y=True)) == [up[3], up[2], up[1], up[0]]
    assert ids(frame_quad(4 / 3, W, H, 0.5, 0.5, angle=90)) == [up[3], up[0], up[1], up[2]]


def test_tilting_makes_a_trapezoid():
    (a, b, c, d) = frame_quad(0.75, W, H, 0.5, 0.5, 1.3, pitch=15)
    assert abs((b[0] - a[0]) - (c[0] - d[0])) > 0.05 and a[1] == pytest.approx(b[1])
    (a, b, c, d) = frame_quad(0.75, W, H, 0.5, 0.5, 1.3, yaw=15)
    assert abs((d[1] - a[1]) - (c[1] - b[1])) > 0.05 and a[0] == pytest.approx(d[0])


@pytest.mark.parametrize(
    "kw", [{"angle": -90}, {"angle": 12, "flip_x": True}, {"yaw": 25, "pitch": -18, "angle": 7, "zoom": 2}]
)
def test_the_frame_aspect_can_be_recovered(kw):
    """Con esto la comprobación de imprenta distingue una foto inclinada de una deformada."""
    for aspect in (0.6, 1.0, 1.9):
        q = [tuple(round(v, 6) for v in p) for p in frame_quad(aspect, W, H, 0.3, 0.7, **kw)]
        assert quad_aspect(q, W, H) == pytest.approx(aspect, rel=1e-4)


def test_homography_goes_and_comes_back():
    q = frame_quad(0.9, W, H, 0.4, 0.6, 1.2, 17, 9, -14)
    assert to_frame(q, np.array(q)) == pytest.approx(np.array([[0, 0], [1, 0], [1, 1], [0, 1]]), abs=1e-9)
    p = homography(q) @ [0.5, 0.5, 1]
    assert 0 < p[0] / p[2] < 1


def test_faces():
    q = frame_quad(0.75, W, H, 0.5, 0.5, 2, 20)
    assert faces_in(q, [(0.45, 0.45, 0.1, 0.1)], (0.4, 0.6)) == (0, 1)
    assert faces_in(q, [(0.0, 0.0, 0.1, 0.1)], (0.4, 0.6)) == (1, 0)
    assert faces_in(q, [], None) == (0, 0)


def test_print_shows_what_the_frame_covers():
    """Una rejilla de colores: cada punto del hueco sale del punto de la foto que le toca."""
    yy, xx = np.mgrid[0:400, 0:300]
    im = Image.fromarray(np.dstack([xx * 255 / 299, yy * 255 / 399, 0 * xx]).round().astype(np.uint8))
    for kw in ({"angle": 12}, {"angle": -90}, {"yaw": 20, "pitch": -10, "angle": 5}, {"flip_x": True, "zoom": 1.7}):
        q = frame_quad(1.3, 300, 400, 0.45, 0.6, **kw)
        size = print_size((20, 20 / 1.3), (0, 0, 1, 1), (300, 400), 100, q)
        out = np.asarray(warp(im, q, size), float)
        assert out.shape[:2] == size[::-1]
        for u, v in ((0.1, 0.1), (0.5, 0.5), (0.9, 0.2), (0.15, 0.85)):
            px, py = int(u * size[0]), int(v * size[1])
            p = homography(q) @ [(px + 0.5) / size[0], (py + 0.5) / size[1], 1]
            assert out[py, px, :2] == pytest.approx([p[0] / p[2] * 255, p[1] / p[2] * 255], abs=3), kw


def test_print_never_enlarges():
    q = frame_quad(1.0, 300, 400, 0.5, 0.5, 2, 30)
    size = print_size((100, 100), (0, 0, 1, 1), (300, 400), 300, q)
    assert size[0] == size[1] == round(quad_px(q, 300, 400)[0])
