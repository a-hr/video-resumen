"""Lo que cumple cualquier recorte, con fotos al azar (semilla fija) y con las de verdad."""

import json
import random
import time

import pytest
from support.crops import (
    CFG,
    _random_photo,
    clean_window_exists,
    clip_face,
    eyes_visible,
    holds,
    need_box,
    overlap_x,
    px_aspect,
)

from resumen.album.crop.cache import CropCache, photo_inputs
from resumen.album.crop.faces import significant_faces
from resumen.album.crop.solve import best_crop


def test_invariants_on_random_inputs():
    rng = random.Random(7)
    for _ in range(300):
        w, h, faces, sal = _random_photo(rng)
        aspect = rng.choice([0.5, 0.75, 1.0, 1.333, 1.5, 2.0, 3.0, 2.07])
        band = rng.choice([None, (0.0, 0.06), (0.47, 0.53), (0.94, 1.0)])
        safe = rng.choice([None, None, (0.05, 0.05, 0.9, 0.9), (0.0, 0.04, 0.95, 0.92)])
        c = best_crop(w, h, faces, sal, aspect, band=band, safe=safe, cfg=CFG)
        x, y, cw, ch = c.rect
        sx, sy, sw, sh = safe or (0, 0, 1, 1)
        zone = (x + sx * cw, y + sy * ch, sw * cw, sh * ch)
        assert x >= 0 and y >= 0 and x + cw <= 1 + 1e-12 and y + ch <= 1 + 1e-12
        assert px_aspect(c, w, h) == pytest.approx(aspect)
        assert max(cw, ch) == pytest.approx(1.0)  # la ventana más grande (sin zoom)
        assert c.kept == pytest.approx(cw * ch) and 0 <= c.saliency_kept <= 1 + 1e-9 and c.cost >= 0
        sig = [clip_face(f) for f in significant_faces(faces, CFG)]
        if c.faces_cut == 0:
            assert all(holds(need_box(f, w, h), zone) for f in sig)
        elif safe is None:
            # solo se corta una cara si no caben todas con su aire mínimo
            boxes = [need_box(f, w, h) for f in sig]
            span_x = max(b[2] for b in boxes) - min(b[0] for b in boxes)
            span_y = max(b[3] for b in boxes) - min(b[1] for b in boxes)
            assert span_x > cw + 1e-9 or span_y > ch + 1e-9 or band is not None
        if band and c.faces_in_band == 0:
            bx0, bx1 = x + band[0] * cw, x + band[1] * cw
            for f in sig:
                if overlap_x(f, c.rect) > 1e-6 and holds((f[0], f[1], f[0] + f[2], f[1] + f[3]), c.rect):
                    assert f[0] + f[2] <= bx0 + 1e-6 or f[0] >= bx1 - 1e-6
        assert best_crop(w, h, faces, sal, aspect, band=band, safe=safe, cfg=CFG) == c


def test_never_cuts_or_folds_a_face_when_a_clean_window_exists():
    # el invariante central del álbum («nunca se corta una cara»), también con pliegue y zona segura
    rng = random.Random(11)
    checked = 0
    for _ in range(400):
        w, h, faces, sal = _random_photo(rng)
        aspect = rng.choice([0.5, 0.75, 1.0, 1.333, 1.5, 2.0, 3.0, 2.07])
        band = rng.choice([None, (0.0, 0.06), (0.47, 0.53), (0.94, 1.0), (0.3, 0.4)])
        safe = rng.choice([None, (0.05, 0.05, 0.9, 0.9), (0.0, 0.04, 0.95, 0.92)])
        c = best_crop(w, h, faces, sal, aspect, band=band, safe=safe, cfg=CFG)
        sig = significant_faces(faces, CFG)
        if sig and (c.faces_cut or c.faces_in_band):
            checked += 1
            assert not clean_window_exists(w, h, sig, aspect, band, safe), (w, h, aspect, band, safe, faces)
    assert checked > 50  # el caso difícil aparece de verdad


@pytest.mark.slow
def test_fast_enough_for_pagination():
    rng = random.Random(3)
    photos = [_random_photo(rng) for _ in range(60)]
    t = time.perf_counter()
    n = 0
    for w, h, faces, sal in photos:
        for a in (0.75, 1.0, 1.5, 2.0):
            best_crop(w, h, faces, sal, a, cfg=CFG)
            n += 1
    per_call = (time.perf_counter() - t) / n
    assert per_call < 0.005  # ≈0,2 ms en un M2; margen para máquinas lentas


@pytest.mark.local
def test_real_photos_only_cut_faces_that_do_not_fit(real_cache):
    def read(name: str) -> dict:
        return json.loads((real_cache / name).read_text(encoding="utf-8"))

    photos = photo_inputs(read("assets.json")["assets"], read("analysis.json"), read("album_features.json"))
    cache = CropCache(photos, CFG)
    for pid in sorted(photos)[:200]:
        w, h = cache.size(pid)
        boxes = [need_box(f, w, h) for f in cache.faces(pid)]
        for aspect, band in ((0.75, None), (1.0, None), (1.333, None), (2.0, None), (2.07, (0.45, 0.55))):
            c = cache.get(pid, aspect, band)
            assert px_aspect(c, w, h) == pytest.approx(aspect)
            if boxes:
                # nunca una foto de gente sin nadie: de alguna cara se ven los ojos
                assert max(eyes_visible(f, c.rect) for f in cache.faces(pid)) >= 0.5
            if c.faces_cut == 0:
                # tolerancia: el ajuste al aspecto exacto encoge la ventana ≤ 0,07 %
                assert all(holds(b, c.rect, tol=1e-3) for b in boxes)
            elif band is None:
                # (con pliego puede preferir apretar una cara a dejarla en el lomo)
                span_x = max(b[2] for b in boxes) - min(b[0] for b in boxes)
                span_y = max(b[3] for b in boxes) - min(b[1] for b in boxes)
                assert span_x > c.rect[2] - 1e-3 or span_y > c.rect[3] - 1e-3
