"""Lectura de imágenes con OpenCV."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def read_image(path: str | Path, flags: int = cv2.IMREAD_COLOR) -> np.ndarray | None:
    """Como `cv2.imread` (None si no hay imagen), que en Windows no abre rutas con tildes."""
    data = np.fromfile(path, np.uint8) if Path(path).is_file() else np.empty(0, np.uint8)
    return cv2.imdecode(data, flags) if data.size else None
