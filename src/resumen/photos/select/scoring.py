"""Puntuación de fotos: CLIP + heurísticas.

Para puntuar de otra manera basta con otra clase que cumpla `Scorer`, registrarla en
SCORERS y elegirla en `scoring.scorer`.
"""

from __future__ import annotations

import math
from typing import Protocol

import numpy as np


class Scorer(Protocol):
    name: str

    def score(self, assets: list[dict], feats: dict[str, dict]) -> dict[str, dict]:
        """Devuelve {id: {"total": 0–1, <componente>: 0–1, ...}}."""
        ...


def _robust_norm(values: list[float]) -> list[float]:
    """Escala a 0–1 con los percentiles 5 y 95 de la carpeta."""
    v = np.asarray(values, dtype=float)
    if len(v) == 0:
        return []
    lo, hi = np.percentile(v, 5), np.percentile(v, 95)
    if hi - lo < 1e-9:
        return [0.5] * len(v)
    return list(np.clip((v - lo) / (hi - lo), 0, 1))


def visible_faces(faces: list[list[float]], min_area: float) -> list[list[float]]:
    """Las caras que cuentan: sin las diminutas del fondo."""
    return [f for f in faces if f[2] * f[3] >= min_area]


def people_score(faces: list[list[float]], min_area: float, cfg: dict) -> tuple[float, int]:
    """(0–1 según número y tamaño de las caras, cuántas hay)."""
    faces = visible_faces(faces, min_area)
    if not faces:
        return 0.0, 0
    n, side = len(faces), math.sqrt(max(f[2] * f[3] for f in faces))
    size = min(1.0, side / cfg["full_face_side"])
    return cfg["any"] + cfg["count"] * min(n, 5) / 5 + cfg["size"] * size, n


def exposure_score(quality: dict, cfg: dict) -> float:
    """1 = bien expuesta; baja al alejarse del brillo ideal y con zonas quemadas o negras."""
    score = max(0.0, 1 - abs(quality["brightness"] - cfg["ideal_brightness"]) / cfg["brightness_range"])
    score *= 1 - min(1.0, quality["bright_frac"] * 5) * 0.5
    return score * (1 - min(1.0, max(0.0, quality["dark_frac"] - 0.1) * 2) * 0.5)


class HeuristicClipScorer:
    name = "heuristic_clip"

    def __init__(self, cfg: dict):
        self.cfg = cfg["scoring"]
        self.min_face_area = cfg["faces"]["min_area"]

    def _technical(self, asset: dict, quality: dict, sharpness: float) -> float:
        w = self.cfg["technical"]
        resolution = (asset.get("width", 0) * asset.get("height", 0)) / (w["full_megapixels"] * 1e6)
        return (
            w["sharpness"] * sharpness
            + w["exposure"] * exposure_score(quality, self.cfg["exposure"])
            + w["resolution"] * min(1.0, resolution)
        )

    def score(self, assets: list[dict], feats: dict[str, dict]) -> dict[str, dict]:
        f = [feats[a["id"]] for a in assets]
        aesthetic = _robust_norm([x["clip"]["aesthetic_zs"] for x in f])
        if all(x["clip"].get("aesthetic_laion") is not None for x in f):
            laion = _robust_norm([x["clip"]["aesthetic_laion"] for x in f])
            share = self.cfg["laion_share"]
            aesthetic = [share * la + (1 - share) * zs for la, zs in zip(laion, aesthetic)]
        sharp = _robust_norm([-x["quality"]["blur_crete_best"] for x in f])

        out = {}
        for k, (a, x) in enumerate(zip(assets, f)):
            people, n_faces = people_score(x.get("faces", []), self.min_face_area, self.cfg["people"])
            motion = (x.get("motion") or {}).get("motion", 0.0)
            comps = {
                "aesthetic": aesthetic[k],
                "technical": self._technical(a, x["quality"], sharp[k]),
                "people": people,
                "motion": min(1.0, motion / self.cfg["motion_ref"]),
            }
            total = sum(self.cfg["weights"][c] * v for c, v in comps.items())
            out[a["id"]] = {"total": round(total, 4), **{c: round(v, 4) for c, v in comps.items()}, "faces": n_faces}
        return out


SCORERS = {"heuristic_clip": HeuristicClipScorer}


def get_scorer(cfg: dict) -> Scorer:
    return SCORERS[cfg["scoring"]["scorer"]](cfg)
