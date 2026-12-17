"""Descarga y caché de las teselas de la zona."""

from __future__ import annotations

import io
import json
import math
import time
import urllib.error
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from resumen.core import paths
from resumen.core.download import fetch
from resumen.core.files import atomic_path

from .geometry import Box
from .mvt import KINDS, read_tile

TILE_VERSION = 1  # subir si cambia lo que se guarda de cada cuadro
MAX_TILE_BYTES = 6_000_000


def tile_at(lon: float, lat: float, z: int) -> tuple[float, float]:
    """Posición en la cuadrícula del mundo (Mercator) a un nivel de detalle."""
    n, s = 2**z, math.radians(max(-85.0, min(85.0, lat)))
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(s)) / math.pi) / 2 * n


def tile_lonlat(p: np.ndarray, z: int, x: int, y: int) -> np.ndarray:
    """De 0–1 dentro de un cuadro a (lon, lat)."""
    n = 2**z
    return np.column_stack(
        [(p[:, 0] + x) / n * 360 - 180, np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (p[:, 1] + y) / n))))]
    )


def tiles_in(window: Box, z: int) -> list[tuple[int, int, int]]:
    """Cuadros que tocan una ventana (lon y lat mínimas, lon y lat máximas)."""
    x0, y1 = tile_at(window[0], window[1], z)
    x1, y0 = tile_at(window[2], window[3], z)
    n = 2**z
    return [
        (z, x % n, y)
        for y in range(max(0, int(y0)), min(n - 1, int(y1)) + 1)
        for x in range(math.floor(x0), math.floor(x1) + 1)
    ]


def tiles_dir() -> Path:
    return paths.GEO / "tiles"


def _tile_file(t: tuple[int, int, int]) -> Path:
    return tiles_dir() / f"{t[0]}-{t[1]}-{t[2]}-v{TILE_VERSION}.npz"


def _get(url: str, timeout: float) -> bytes:
    return fetch(url, timeout, MAX_TILE_BYTES)


_failed_at = -math.inf  # último fallo de red


def _store(t: tuple[int, int, int], data: bytes) -> None:
    parts = read_tile(data) if data else {k: [] for k in KINDS}
    flat = [(KINDS.index(k), p) for k in KINDS for p in parts[k]]
    buf = io.BytesIO()
    np.savez_compressed(
        buf,
        kind=np.array([k for k, _ in flat], dtype=np.uint8),
        start=np.cumsum([0, *(len(p) for _, p in flat)]).astype(np.int64),
        points=(np.concatenate([p for _, p in flat]) if flat else np.zeros((0, 2))).astype(np.float32),
    )
    with atomic_path(_tile_file(t)) as tmp:
        tmp.write_bytes(buf.getvalue())


def ensure_tiles(
    tiles: list[tuple[int, int, int]],
    source: str,
    log: Callable[[str], None] = lambda _: None,
    timeout: float = 10.0,
    retry_s: float = 600,
) -> bool:
    """Descarga los cuadros que falten. False si alguno no se ha podido (el mapa saldrá sin plano);
    entonces no vuelve a intentarlo en `retry_s`, para no frenar cada edición."""
    global _failed_at
    missing = [t for t in tiles if not _tile_file(t).exists()]
    if not missing:
        return True
    if time.monotonic() - _failed_at < retry_s:
        return False
    log(f"Descargando el plano de la zona ({len(missing)} cuadros, solo una vez)")
    tiles_dir().mkdir(parents=True, exist_ok=True)
    try:
        url = json.loads(_get(source, timeout))["tiles"][0]  # lleva la fecha de los datos: cambia cada semana

        def one(t: tuple[int, int, int]) -> None:
            try:
                data = _get(url.format(z=t[0], x=t[1], y=t[2]), timeout)
            except urllib.error.HTTPError as e:
                if e.code != 404:  # 404: ahí no hay nada
                    raise
                data = b""
            _store(t, data)

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(one, missing))
        return True
    except Exception as e:
        _failed_at = time.monotonic()
        log(f"Sin plano de fondo en el mapa: {e}")
        return False


def load_tile(t: tuple[int, int, int]) -> Iterator[tuple[str, np.ndarray]]:
    with np.load(_tile_file(t)) as z:
        kind, start, pts = z["kind"], z["start"], z["points"].astype(float)
    for k, a, b in zip(kind, start, start[1:]):
        yield KINDS[k], pts[a:b]
