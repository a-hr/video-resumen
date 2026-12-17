"""Croquis de la ruta para la vista de la estructura: un punto por foto y el nombre de cada sitio."""

from __future__ import annotations

import html
import math
from dataclasses import dataclass

from .elements import cycle_color

WIDTH, HEIGHT, PAD = 640, 420, 36  # px
IN_BOOK = ("selected", "hero", "cover", "closer")


@dataclass(frozen=True)
class _Projection:
    """Grados → px, con el viaje centrado y sin deformar."""

    lons_per_lat: float  # lo que encoge un grado de longitud a esta latitud
    x0: float
    y0: float
    width: float
    height: float
    scale: float

    def __call__(self, lat: float, lon: float) -> tuple[float, float]:
        left = PAD + (WIDTH - 2 * PAD - self.width * self.scale) / 2
        bottom = HEIGHT - PAD - (HEIGHT - 2 * PAD - self.height * self.scale) / 2
        return left + (lon * self.lons_per_lat - self.x0) * self.scale, bottom - (lat - self.y0) * self.scale


def _project(points: list[tuple[float, float]]) -> _Projection:
    lats, lons = [p[0] for p in points], [p[1] for p in points]
    k = math.cos(math.radians(sum(lats) / len(lats)))
    w, h = (max(lons) - min(lons)) * k, max(lats) - min(lats)
    least = max(w, h, 1e-4) * 0.3  # un viaje en línea recta no se estira hasta llenar el cuadro
    scale = min((WIDTH - 2 * PAD) / max(w, least), (HEIGHT - 2 * PAD) / max(h, least))
    return _Projection(k, min(lons) * k, min(lats), w, h, scale)


def route_svg(story: dict, assets: dict[str, dict]) -> str:
    dots = []
    for it in story["items"]:
        g = assets[it["id"]].get("gps")
        if it["chapter"] is not None and g:
            dots.append((g["lat"], g["lon"], it["chapter"], it["status"]))
    scenes = [sc for ch in story["chapters"] for sc in ch["scenes"] if sc["center"]]
    centers = [(sc["center"]["lat"], sc["center"]["lon"]) for sc in scenes]
    if not dots and not centers:
        return '<p class="mute">Sin GPS: no hay mapa.</p>'
    xy = _project([d[:2] for d in dots] + centers)

    route = " ".join(f"{x:.1f},{y:.1f}" for x, y in (xy(*c) for c in centers))
    circles = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{3.2 if status in IN_BOOK else 2}" '
        f'fill="{cycle_color(chapter)}" opacity="{0.9 if status != "candidate" else 0.35}"/>'
        for lat, lon, chapter, status in dots
        for x, y in [xy(lat, lon)]
    )
    # Primero los capítulos, en su centro; luego las escenas que quepan
    names = [(ch["center"], ch["name"], 13, 700) for ch in story["chapters"] if ch.get("center")]
    names += [(sc["center"], sc["name"], 11, 400) for sc in scenes if not sc["generic"]]
    labels = _labels([(*xy(c["lat"], c["lon"]), name, size, weight) for c, name, size, weight in names])
    return (
        f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="Ruta del viaje">'
        f'<polyline points="{route}" fill="none" stroke="currentColor" stroke-opacity=".35" stroke-width="1.5" '
        f'stroke-dasharray="4 3"/>{circles}{labels}'
        f'<text x="{WIDTH - PAD}" y="{HEIGHT - 10}" text-anchor="end" font-size="11">'
        f"{story['trip']['km']:.1f} km entre escenas</text></svg>"
    )


def _labels(wanted: list[tuple[float, float, str, int, int]]) -> str:
    """Rótulos (x, y, nombre, cuerpo, peso) junto a su punto; el que pisaría a otro no se pone."""
    placed: list[tuple[float, float, float, float]] = []
    out = ""
    for x, y, name, size, weight in wanted:
        w = 0.58 * size * len(name)  # anchura aproximada: basta para que no se pisen
        sides = ((6, "start"), (-6, "end"))
        for dx, anchor in reversed(sides) if x > WIDTH * 0.7 else sides:
            left = x + dx - (w if anchor == "end" else 0)
            box = (left, y - 6 - size, left + w, y - 4)
            if box[0] < 0 or box[2] > WIDTH or any(_overlap(box, other) for other in placed):
                continue
            placed.append(box)
            out += (
                f'<text x="{x + dx:.1f}" y="{y - 6:.1f}" text-anchor="{anchor}" '
                f'style="font-size:{size}px;font-weight:{weight}">{html.escape(name)}</text>'
            )
            break
    return out


def _overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
