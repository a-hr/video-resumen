"""Costa de Natural Earth para el mapa general: una descarga, recortada a la zona."""

from __future__ import annotations

import io
import struct
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from resumen.core import paths
from resumen.core.download import download

from .geometry import Box, clip_ring, ring_area, thin

COAST_VERSION = "ne10m-1"
FILES = ("ne_10m_land", "ne_10m_minor_islands")
MAX_BYTES = 12_000_000


@dataclass(frozen=True)
class Land:
    """Anillos de tierra: `points` (N, 2) lon/lat; el anillo k es points[start[k]:start[k + 1]]."""

    points: np.ndarray
    start: np.ndarray
    bounds: np.ndarray  # (K, 4): lon y lat mínimas, lon y lat máximas

    @staticmethod
    def of(rings: list[np.ndarray]) -> Land:
        start = np.cumsum([0, *(len(r) for r in rings)])
        bounds = np.array([[*r.min(0), *r.max(0)] for r in rings], dtype=float).reshape(-1, 4)
        return Land(np.concatenate(rings) if rings else np.zeros((0, 2)), start, bounds)

    def rings(self, lon0: float, lat0: float, lon1: float, lat1: float):
        """Anillos cuya caja toca la ventana."""
        b = self.bounds
        for k in np.flatnonzero((b[:, 0] <= lon1) & (b[:, 2] >= lon0) & (b[:, 1] <= lat1) & (b[:, 3] >= lat0)):
            yield self.points[self.start[k] : self.start[k + 1]]


def read_shp(data: bytes) -> list[np.ndarray]:
    """Anillos de un shapefile de polígonos (tipo 5): lo justo, sin dependencias."""
    rings, at = [], 100
    while at + 8 <= len(data):
        words = struct.unpack(">i", data[at + 4 : at + 8])[0]
        rec, at = data[at + 8 : at + 8 + 2 * words], at + 8 + 2 * words
        if len(rec) < 44 or struct.unpack("<i", rec[:4])[0] != 5:
            continue
        n_parts, n_points = struct.unpack("<2i", rec[36:44])
        parts = [*struct.unpack(f"<{n_parts}i", rec[44 : 44 + 4 * n_parts]), n_points]
        pts = np.frombuffer(rec, "<f8", 2 * n_points, 44 + 4 * n_parts).reshape(-1, 2)
        rings += [pts[a:b].copy() for a, b in zip(parts, parts[1:]) if b - a >= 4]
    return rings


def land_path(base: Path | None = None) -> Path:
    return (base or paths.GEO) / f"land-{COAST_VERSION}.npz"


def ensure_land(source: str, log: Callable[[str], None] = lambda _: None, base: Path | None = None) -> bool:
    """Descarga la costa si falta. False si no se pudo (los mapas saldrán sin ella)."""
    out = land_path(base)
    if out.exists():
        return True
    out.parent.mkdir(parents=True, exist_ok=True)
    rings: list[np.ndarray] = []
    log("Descargando la costa de Natural Earth (solo una vez)")
    try:
        for name in FILES:
            tmp = out.with_name(f"{name}.zip")
            try:
                download(f"{source}/{name}.zip", tmp, MAX_BYTES)
                with zipfile.ZipFile(tmp) as z:
                    rings += read_shp(z.read(f"{name}.shp"))
            finally:
                tmp.unlink(missing_ok=True)
        land = Land.of(rings)
        buf = io.BytesIO()
        np.savez_compressed(buf, points=land.points.astype(np.float32), start=land.start)
        part = out.with_suffix(".part")
        part.write_bytes(buf.getvalue())
        part.replace(out)
        return True
    except Exception as e:
        log(f"Sin costa en los mapas: {e}")
        return False


@lru_cache(maxsize=2)
def _load(path: str) -> Land:
    with np.load(path) as z:
        pts, start = z["points"].astype(float), z["start"]
    return Land.of([pts[a:b] for a, b in zip(start, start[1:])])


def load_land(base: Path | None = None) -> Land | None:
    p = land_path(base)
    return _load(str(p)) if p.exists() else None


def land_shapes(
    land: Land,
    to_mm: Callable[[np.ndarray], np.ndarray],
    window: Box,
    box: Box,
    *,
    tol: float,
    min_area: float,
    max_cover: float,
) -> list[list[tuple[float, float]]]:
    """Tierra dentro de `box` (mm), lista para dibujar.

    `to_mm` proyecta (N, 2) lon/lat a mm; `window`: la misma caja en lon/lat, para no mirar el
    mundo entero. `tol` simplifica la línea (mm) y las manchas de menos de `min_area` (mm²) no salen.
    Vacía si la tierra llena más de `max_cover`: sin mar a la vista, un tono liso no diría nada.
    """
    out, covered = [], 0.0
    for ring in land.rings(*window):
        got = thin(clip_ring(to_mm(ring), box), tol)
        if len(got) >= 3 and (a := ring_area(got)) >= min_area:
            covered += a
            out.append([(round(float(x), 2), round(float(y), 2)) for x, y in got])
    total = (box[2] - box[0]) * (box[3] - box[1])
    return out if covered <= max_cover * total else []
