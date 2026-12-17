"""Descarga (una vez) y verificación de los modelos pequeños en .cache/models/."""

from __future__ import annotations

import hashlib
from pathlib import Path

from resumen.core import paths
from resumen.core.download import download
from resumen.core.errors import UserError

MAX_BYTES = 10_000_000

# nombre: (url, sha256)
MODEL_FILES = {
    "yunet": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "laion_aesthetic_b32": (
        "https://github.com/LAION-AI/aesthetic-predictor/raw/main/sa_0_4_vit_b_32_linear.pth",
        "c7b14cead230694acc7b9447974d3cad78003c72da032e402a303b6c2429e85f",
    ),
}


def model_path(name: str) -> Path:
    """Ruta al modelo, que se descarga si no está (o está dañado)."""
    url, sha = MODEL_FILES[name]
    dest = paths.MODELS / url.rsplit("/", 1)[1]
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == sha:
        return dest
    try:
        download(url, dest, MAX_BYTES, sha256=sha)
    except (OSError, RuntimeError) as e:
        raise UserError(
            f"No se ha podido descargar el modelo {dest.name} ({e}). Hace falta internet la primera vez: "
            f"vuelve a intentarlo, o bájalo de {url} y déjalo en {paths.rel(paths.MODELS)}/."
        ) from e
    return dest
