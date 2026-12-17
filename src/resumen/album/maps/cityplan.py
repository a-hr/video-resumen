"""Plano de ciudad detrás de la ruta: calles, agua y verde de OpenStreetMap, en vectores.

Los datos llegan en cuadros («teselas») vectoriales de OpenFreeMap: se piden solo los que toca
el mapa, una vez, y se guardan ya filtrados en `.cache/geo/tiles/`. El servicio ve qué cuadros
se piden, es decir, la zona de la ciudad; ni fotos, ni nombres, ni los puntos del viaje.

- **Formato:** Mapbox Vector Tile (protobuf) con el esquema de OpenMapTiles. El lector de aquí
  hace lo justo (`read_tile`): tres capas y las etiquetas que deciden qué es cada cosa.
- **Dibujo:** un tono liso, verde, agua y calles, y nada más: ni edificios ni rótulos. El grosor
  de cada calle es el suyo de verdad a esa escala, con un mínimo para que la imprenta lo saque.
- **Salida:** la geometría no va en album.json (serían megas en cada edición): se guarda en
  `<carpeta>/album_maps/<hash>.json` para el PDF y `.svg` para las vistas, y el álbum los nombra.
- Sin red, el mapa sale como siempre: los puntos y la ruta sobre el papel.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from resumen.core.files import atomic_path

from .geometry import Box, clip_line, clip_ring, ring_area, thin, thin_line
from .mvt import AREAS, KINDS
from .tiles import TILE_VERSION, ensure_tiles, load_tile, tile_lonlat, tiles_in

DRAW_VERSION = 1  # subir si cambia el dibujo


@dataclass(frozen=True)
class Drawing:
    """Ficheros de un plano ya dibujado."""

    data: Path  # capas en mm, para el PDF
    svg: Path  # lo mismo, para las vistas


def zoom_for(mm_per_km: float, cfg: dict) -> int:
    """Nivel de detalle: el que da calles legibles a esta escala."""
    return next(
        (int(z) for z, least in sorted(cfg["zoom_mm_per_km"].items(), key=lambda e: -int(e[0])) if mm_per_km >= least),
        0,
    )


def layers(
    tiles: list[tuple[int, int, int]],
    to_mm: Callable[[np.ndarray], np.ndarray],
    size: tuple[float, float],
    mm_per_km: float,
    cfg: dict,
    k: float = 1.0,
) -> list[dict]:
    """Capas de abajo arriba: {fill | stroke, width, paths} en mm dentro de una caja de `size`."""
    pad = cfg["max_road_mm"] * k
    box = (-pad, -pad, size[0] + pad, size[1] + pad)
    tol, min_area = cfg["detail_mm"], cfg["min_area_mm2"]
    got: dict[str, list] = {kind: [] for kind in KINDS}
    for t in tiles:
        for kind, p in load_tile(t):
            mm = to_mm(tile_lonlat(p, *t))
            lo, hi = mm.min(0), mm.max(0)
            if lo[0] > box[2] or lo[1] > box[3] or hi[0] < box[0] or hi[1] < box[1]:
                continue
            if kind in AREAS:
                r = thin(clip_ring(mm, box), tol)
                if len(r) >= 3 and ring_area(r) >= min_area:
                    got[kind].append(r)
            else:
                got[kind] += [thin_line(q, tol) for q in clip_line(mm, box)]
    out = []
    for kind in KINDS:
        if not got[kind] or kind in cfg["hide"] or (kind == "path" and mm_per_km < cfg["paths_from_mm_per_km"] * k):
            continue
        paths = [[(round(float(x), 2), round(float(y), 2)) for x, y in p] for p in got[kind]]
        if kind in AREAS:
            out.append({"fill": cfg[kind], "paths": paths})
            continue
        real = cfg["road_m"][kind] * mm_per_km / 1000
        out.append(
            {
                "stroke": cfg["water" if kind == "river" else "road"],
                "paths": paths,
                "width": round(min(max(real, cfg["min_road_mm"] * k), cfg["max_road_mm"] * k), 3),
            }
        )
    return out


def svg(size: tuple[float, float], ground: str, layers: list[dict]) -> str:
    w, h = size
    body = [f'<rect width="{w}" height="{h}" fill="{ground}"/>']
    for la in layers:
        d = "".join("M" + "L".join(f"{x:g} {y:g}" for x, y in p) + ("Z" if "fill" in la else "") for p in la["paths"])
        look = (
            f'fill="{la["fill"]}"'
            if "fill" in la
            else f'fill="none" stroke="{la["stroke"]}" stroke-width="{la["width"]}" '
            f'stroke-linecap="round" stroke-linejoin="round"'
        )
        body.append(f'<path {look} d="{d}"/>')
    box = f'width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}"'
    return f'<svg xmlns="http://www.w3.org/2000/svg" {box}>{"".join(body)}</svg>'


def draw(
    folder: Path,
    window: Box,
    to_mm: Callable[[np.ndarray], np.ndarray],
    size: tuple[float, float],
    mm_per_km: float,
    cfg: dict,
    k: float = 1.0,
    log: Callable[[str], None] = lambda _: None,
    *,
    keep: int = 40,
    retry_s: float = 600,
) -> Drawing | None:
    """El plano de una caja, guardado en `folder`. None si no hay datos (sin red, o demasiado lejos).

    `window`: la caja en lon/lat; `to_mm`: de lon/lat a mm dentro de ella; `k`: escala del formato;
    `keep`: cuántos dibujos se guardan (deshacer o cambiar de estilo no los recalcula).
    """
    z = zoom_for(mm_per_km / k, cfg)
    if not z:
        return None
    tiles = tiles_in(window, z)
    if len(tiles) > cfg["max_tiles"] or not ensure_tiles(tiles, cfg["source"], log, retry_s=retry_s):
        return None
    corners = to_mm(np.array([[window[0], window[1]], [window[2], window[3]]]))
    made_of = json.dumps(
        [DRAW_VERSION, TILE_VERSION, tiles, np.round(corners, 2).tolist(), size, round(k, 4), cfg], sort_keys=True
    )
    name = hashlib.sha1(made_of.encode()).hexdigest()[:16]
    out = Drawing(folder / f"{name}.json", folder / f"{name}.svg")
    if out.data.exists() and out.svg.exists():
        for p in (out.data, out.svg):
            os.utime(p)  # en uso: que la poda no lo tome por viejo
        return out
    got = layers(tiles, to_mm, size, mm_per_km, cfg, k)
    with atomic_path(out.svg) as tmp:  # una vez hechos se reutilizan siempre: ni uno a medias
        tmp.write_text(svg(size, cfg["ground"], got), encoding="utf-8", newline="\n")
    doc = {"size": size, "ground": cfg["ground"], "layers": got}
    with atomic_path(out.data) as tmp:
        tmp.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    for old in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[keep:]:
        old.unlink(missing_ok=True)
        old.with_suffix(".svg").unlink(missing_ok=True)
    return out
