"""Costes sueltos: ppp, prominencia, escena partida, color y asimetría."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np

from resumen.album.geometry.spec import BookSpec


def dpi_penalty(dpi: np.ndarray | float, spec: BookSpec, cfg: Mapping[str, Any]) -> np.ndarray:
    """0 desde dpi_target; cuadrático hasta `dpi_weight` en dpi_min; por debajo, mucho más."""
    d = np.asarray(dpi, dtype=float)
    t = (spec.dpi_target - d) / max(1.0, spec.dpi_target - spec.dpi_min)
    below = cfg["dpi_weight"] + cfg["dpi_below_min"] * (spec.dpi_min - d) / spec.dpi_min
    return np.where(d >= spec.dpi_target, 0.0, np.where(d >= spec.dpi_min, cfg["dpi_weight"] * t * t, below))


def prominence_cost(value: np.ndarray | float, q: np.ndarray | float, cfg: Mapping[str, Any]) -> np.ndarray:
    """Coste de mostrar una foto de valor `value` (0–1) en un hueco de prominencia `q` (0–1).

    `w_strong · v · (1 − q)`: una foto pierde en proporción a su valor por no ir grande, así
    que la mejor del grupo se lleva la página y, entre páginas, sola en su página ahorra más
    de lo que cuesta apretar a las demás (de ahí el contraste). `w_weak · (1 − v) · (q − suelo)`
    por encima de `prominence_floor`: a una floja le cuesta ir grande, pero no gana nada por
    ir diminuta (si no, se llenarían páginas de sellos sin necesidad). Lineal en q: dentro de
    una página, la asignación pone las mejores en los huecos mayores.
    """
    v, q = np.asarray(value, dtype=float), np.asarray(q, dtype=float)
    floor = float(cfg["prominence_floor"])
    return cfg["w_strong_small"] * v * (1 - q) + cfg["w_weak_big"] * (1 - v) * np.clip(q - floor, 0.0, None)


def split_cost(size: int, smaller: int, cfg: Mapping[str, Any]) -> float:
    """Coste de cortar entre pliegos una escena de `size` elegidas dejando `smaller` en la parte menor.

    Hasta `scene_fit` la escena cabe en un pliego: `w_split` entero. Más grande, baja en rampa
    hasta `w_split_big` al doble de `scene_fit` (partirla es inevitable, pero mejor en un cambio
    de escena). Y una sola foto de la escena separada del resto (una «viuda») suma `w_orphan`.
    """
    fit, hi, lo = float(cfg["scene_fit"]), float(cfg["w_split"]), float(cfg["w_split_big"])
    ramp = 1.0 if size <= fit else min(1.0, max(0.0, (2 * fit - size) / fit))
    return lo + (hi - lo) * ramp + (cfg["w_orphan"] if smaller <= 1 else 0.0)


def prominence(area: np.ndarray | float, cfg: Mapping[str, Any]) -> np.ndarray:
    """Prominencia 0–1 de un hueco por su área (fracción de página), en escala logarítmica:
    a la vista, un hueco el doble de grande no «pesa» el doble."""
    lo, hi = float(cfg["prominence_lo"]), float(cfg["prominence_hi"])
    a = np.maximum(np.asarray(area, dtype=float), 1e-6)
    return np.clip(np.log(a / lo) / math.log(hi / lo), 0.0, 1.0)


def color_cost(a: np.ndarray, b: np.ndarray, c: Mapping[str, Any]) -> np.ndarray:
    d = np.sqrt(((a - b) ** 2).sum(-1))
    pen = np.clip((d - c["color_threshold"]) / c["color_range"], 0.0, 1.0) * c["w_color"]
    return np.where(np.isnan(pen), 0.0, pen)


def density_class(count: np.ndarray, c: Mapping[str, Any]) -> np.ndarray:
    return np.where(count <= c["airy_max"], 1, np.where(count >= c["dense_min"], 3, 2))


def asymmetry(k1, k2, code1, code2, bleed1, bleed2, c: Mapping[str, Any]):
    """Páginas enfrentadas con el mismo nº de fotos: o la misma maqueta (simetría) o un
    contraste claro (una a sangre y la otra no). Lo de en medio parece un descuido."""
    return c["w_asymmetry"] * ((k1 == k2) & (code1 != code2) & (bleed1 == bleed2))
