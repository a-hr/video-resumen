"""De coordenadas a milímetros."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from resumen.core.geo import haversine_km

from .geometry import Box

KM_PER_DEG_LAT = 110.574
KM_PER_DEG_LON = 111.320  # en el ecuador; × cos(lat)


@dataclass
class MapPlace:
    lat: float
    lon: float
    labels: list[str] = field(default_factory=list)
    emphasis: bool = False
    weight: float = 0.0
    order: int = 0
    x: float = 0.0
    y: float = 0.0
    r: float = 0.0

    @property
    def label(self) -> str | None:
        return " · ".join(self.labels[:2]) or None


def merge_stops(stops: list[dict], same_km: float) -> tuple[list[MapPlace], list[int]]:
    """Lugares únicos (paradas a menos de `same_km` se funden) y la secuencia de visita
    (índices de lugar, sin repetir consecutivos)."""
    places: list[MapPlace] = []
    seq: list[int] = []
    for k, s in enumerate(stops):
        if s.get("lat") is None or s.get("lon") is None:
            continue
        lat, lon = float(s["lat"]), float(s["lon"])
        if not (math.isfinite(lat) and math.isfinite(lon)):  # un NaN envenenaría la proyección
            continue
        idx = next(
            (
                i
                for i, p in enumerate(places)
                if (haversine_km({"lat": p.lat, "lon": p.lon}, {"lat": lat, "lon": lon}) or 0.0) <= same_km
            ),
            None,
        )
        if idx is None:
            places.append(MapPlace(lat, lon, order=k))
            idx = len(places) - 1
        p = places[idx]
        label = (s.get("label") or "").strip()
        if label and label not in p.labels:
            p.labels.append(label)
        p.emphasis = p.emphasis or bool(s.get("emphasis"))
        p.weight += float(s.get("weight") or 0.0)
        if not seq or seq[-1] != idx:
            seq.append(idx)
    return places, seq


def project(
    places: list[MapPlace], w: float, h: float, margin: float, min_span_km: float, shrink: float = 1.0
) -> float:
    """Coloca los lugares (mm, y hacia abajo) centrados en la caja sin deformar. Devuelve la
    escala (mm por km). Las longitudes se toman respecto a la primera parada (un viaje que
    cruza el antimeridiano no da la vuelta al mundo)."""
    lat0 = math.radians(sum(p.lat for p in places) / len(places))
    ref = places[0].lon
    xs = [(((p.lon - ref + 180) % 360) - 180) * KM_PER_DEG_LON * math.cos(lat0) for p in places]
    ys = [-p.lat * KM_PER_DEG_LAT for p in places]
    dx, dy = max(xs) - min(xs), max(ys) - min(ys)
    aw, ah = max(w - 2 * margin, 1e-3), max(h - 2 * margin, 1e-3)
    scale = (
        min(aw / dx if dx > 0 else math.inf, ah / dy if dy > 0 else math.inf, min(aw, ah) / max(min_span_km, 1e-6))
        * shrink
    )
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    for p, x, y in zip(places, xs, ys):
        p.x, p.y = w / 2 + (x - cx) * scale, h / 2 + (y - cy) * scale
    return scale


@dataclass(frozen=True)
class Projection:
    """La de `project`, para llevar cualquier otra cosa (la costa) al mismo dibujo."""

    lon: float  # de referencia
    lat: float  # media de los lugares
    x0: float  # mm de la longitud de referencia y del ecuador
    y0: float
    mm_per_km: float

    def to_mm(self, lonlat: np.ndarray) -> np.ndarray:
        d = (lonlat[:, 0] - self.lon) * KM_PER_DEG_LON * math.cos(math.radians(self.lat))
        return np.column_stack([self.x0 + d * self.mm_per_km, self.y0 - lonlat[:, 1] * KM_PER_DEG_LAT * self.mm_per_km])

    def window(self, box: Box) -> Box:
        """La caja en (lon, lat) mínimas y máximas."""
        kx = KM_PER_DEG_LON * math.cos(math.radians(self.lat)) * self.mm_per_km
        ky = KM_PER_DEG_LAT * self.mm_per_km
        return (
            self.lon + (box[0] - self.x0) / kx,
            (self.y0 - box[3]) / ky,
            self.lon + (box[2] - self.x0) / kx,
            (self.y0 - box[1]) / ky,
        )


def projection_of(places: list[MapPlace], mm_per_km: float) -> Projection:
    """Deducida de los lugares ya colocados por `project`."""
    lat = sum(p.lat for p in places) / len(places)
    p = places[0]
    return Projection(p.lon, lat, p.x, p.y + p.lat * KM_PER_DEG_LAT * mm_per_km, mm_per_km)
