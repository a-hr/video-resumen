"""Cabeza estética LAION: una capa lineal sobre los embeddings de CLIP ViT-B/32."""

from __future__ import annotations

import numpy as np

from resumen.core import paths
from resumen.core.files import atomic_path

from .models import model_path


def laion_head() -> tuple[np.ndarray, float]:
    """(pesos, sesgo). Se guarda en numpy la primera vez, para no volver a cargar torch."""
    npz = paths.MODELS / "laion_aesthetic_b32.npz"
    if not npz.exists():
        import torch

        sd = torch.load(model_path("laion_aesthetic_b32"), map_location="cpu", weights_only=True)
        with atomic_path(npz) as tmp:
            np.savez(tmp, w=sd["weight"].numpy().reshape(-1), b=sd["bias"].numpy().reshape(-1))
    with np.load(npz) as d:
        return d["w"].astype(np.float32), float(d["b"][0])
