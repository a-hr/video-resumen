"""Búsqueda de la mejor ventana para un hueco."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import numpy as np

from resumen.album.geometry.spec import Rect

from .faces import PhotoZones, prepare_photo
from .score import THIRDS, Windows, score_windows
from .settings import EPS, Band, config
from .window import Crop, base_window, clean_rect, norm_band, norm_safe


def _axis(span: float, specials: list[np.ndarray], step: float) -> np.ndarray:
    """Posiciones candidatas en un eje: rejilla regular + posiciones exactas que importan
    (bordes de cara con su aire, salida del pliegue…), recortadas a [0, span] y ordenadas."""
    if span <= EPS:
        return np.zeros(1)
    grid = np.linspace(0.0, span, int(np.ceil(span / step)) + 1)
    extra = np.clip(np.concatenate(specials), 0.0, span) if specials else grid[:0]
    return np.unique(np.concatenate([grid, extra]))


def _specials(
    ph: PhotoZones, W: float, H: float, band: Band | None, safe: Rect | None, c: Mapping[str, Any]
) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """Posiciones exactas por eje: centrada/preferida, ventanas cuya zona segura empieza o
    acaba justo en el aire de cada cara (deseado y mínimo) o justo pasada su cabeza, las que
    cierran justo en su cuerpo, el centro de las caras en tercios y, con franja del pliegue,
    las que dejan cada cara justo a un lado u otro de ella."""
    sx = [np.array([0.5 * (1 - W)])]
    sy = [np.array([c["center_y"] * (1 - H)])]
    if len(ph.faces):
        f, a, m, hd, bd = ph.faces, ph.air, ph.air_min, ph.head, ph.body
        sx0, sy0, sw, sh = safe or (0.0, 0.0, 1.0, 1.0)
        lx, hx = sx0 * W, (sx0 + sw) * W  # bordes de la zona segura dentro de la ventana
        ly, hy = sy0 * H, (sy0 + sh) * H
        sx += [
            f[:, 0] - a[:, 0] - lx,
            f[:, 2] + a[:, 2] - hx,
            f[:, 0] - m[:, 0] - lx,
            f[:, 2] + m[:, 2] - hx,
            hd[:, 2] - lx,
            hd[:, 0] - hx,
            bd[:, 0],
            bd[:, 2] - W,
            ph.center[0] - W * THIRDS,
        ]
        sy += [
            f[:, 1] - a[:, 1] - ly,
            f[:, 3] + a[:, 3] - hy,
            f[:, 1] - m[:, 1] - ly,
            f[:, 3] + m[:, 3] - hy,
            hd[:, 3] - ly,
            hd[:, 1] - hy,
            bd[:, 3] - H,
            np.array([ph.center[1] - c["face_y"] * H]),
        ]
        if band:
            sx += [f[:, 2] - band[0] * W, f[:, 0] - band[1] * W]
    return sx, sy


def solve_window(ph: PhotoZones, aspect: float, band: Band | None, safe: Rect | None, c: Mapping[str, Any]) -> Crop:
    W1, H1 = base_window(ph.w, ph.h, aspect)
    zmax = float(c["max_zoom"])
    zooms = np.linspace(1.0, zmax, max(2, int(c["zoom_steps"]))) if zmax > 1 + 1e-6 else np.ones(1)
    step = float(c["search_step"])
    xs_all, ys_all, ws_all, hs_all = [], [], [], []
    for z in zooms:
        W, H = W1 / z, H1 / z
        sx, sy = _specials(ph, W, H, band, safe, c)
        # Con zoom la búsqueda es 2D: rejilla algo más gruesa para no disparar las candidatas.
        st = step if z == 1 else max(step, 1 / 48)
        xs, ys = _axis(1 - W, sx, st), _axis(1 - H, sy, st)
        gx, gy = np.meshgrid(xs, ys)
        xs_all.append(gx.ravel())
        ys_all.append(gy.ravel())
        ws_all.append(np.full(gx.size, W))
        hs_all.append(np.full(gx.size, H))
    X0, Y0 = np.concatenate(xs_all), np.concatenate(ys_all)
    W, H = np.concatenate(ws_all), np.concatenate(hs_all)
    r = score_windows(ph, Windows(X0, Y0, W, H), band, safe, c)
    i = int(np.argmin(r["cost"]))
    return Crop(
        rect=clean_rect(X0[i], Y0[i], W[i], H[i]),
        kept=float(r["kept"][i]),
        saliency_kept=float(r["sal"][i]),
        faces_cut=int(r["cut"][i]),
        faces_in_band=int(r["in_band"][i]),
        cost=max(0.0, float(r["cost"][i])),
    )


def best_crop(
    img_w: int,
    img_h: int,
    faces: Iterable[Sequence[float]] | None,
    saliency: Mapping[str, Any] | None,
    aspect: float,
    *,
    band: Band | None = None,
    safe: Sequence[float] | None = None,
    cfg: Mapping[str, Any] | None = None,
) -> Crop:
    """Mejor ventana de aspecto `aspect` (ancho/alto del hueco) para una foto.

    `faces` son todas las del análisis ([x, y, w, h, conf] normalizadas; aquí se quedan las
    importantes), `saliency` la de album_features.json (o None), `band` la franja x
    normalizada del hueco que cae en el pliegue y `safe` la zona del hueco (x, y, w, h
    normalizados) donde las caras quedan a salvo del corte; None = todo.
    """
    c = config(cfg)
    return solve_window(
        prepare_photo(img_w, img_h, faces, saliency, c), float(aspect), norm_band(band), norm_safe(safe), c
    )


def full_frame(
    img_w: int,
    img_h: int,
    faces: Iterable[Sequence[float]] | None = None,
    *,
    band: Band | None = None,
    safe: Sequence[float] | None = None,
    cfg: Mapping[str, Any] | None = None,
) -> Crop:
    """La foto entera (huecos `contain`: el marco toma el aspecto de la foto, nada se recorta).

    Con caras y franja del pliegue o zona segura, cuenta las caras que caerían mal.
    """
    c = config(cfg)
    return full_window(prepare_photo(img_w, img_h, faces, None, c), norm_band(band), norm_safe(safe), c)


def full_window(ph: PhotoZones, b: Band | None, sz: Rect | None, c: Mapping[str, Any]) -> Crop:
    """La foto entera sobre una foto ya preparada (lo comparten full_frame y CropCache.full)."""
    if not ((b or sz) and len(ph.faces)):
        return Crop(rect=(0.0, 0.0, 1.0, 1.0), kept=1.0, saliency_kept=1.0, faces_cut=0, faces_in_band=0, cost=0.0)
    r = score_windows(ph, Windows.one(0.0, 0.0, 1.0, 1.0), b, sz, c)
    return Crop(
        rect=(0.0, 0.0, 1.0, 1.0),
        kept=1.0,
        saliency_kept=1.0,
        faces_cut=int(r["cut"][0]),
        faces_in_band=int(r["in_band"][0]),
        cost=max(0.0, float(r["cost"][0])),
    )
