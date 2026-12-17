"""Tipos de las maquetas."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, get_args

from resumen.album.geometry.spec import EDGES, Rect, Side

Kind = Literal["page", "spread"]
Role = Literal["body", "title", "front_map", "front_photo", "opening_text", "opening_photo", "closing"]
Fit = Literal["cover", "contain"]
Align = Literal["center", "top", "bottom", "inner", "outer"]
Size = Literal["hero", "large", "medium", "small"]
Grid = tuple[float, float, float, float]  # col, row, colspan, rowspan (módulos)
ResolvedSide = Literal["left", "right", "spread"]

EPS = 1e-6


class FrozenDict(dict):
    """dict de solo lectura.

    Las maquetas y sus resoluciones se cachean y se comparten: mutar sus diccionarios
    corrompería la caché para todo el proceso. A diferencia de `MappingProxyType`, sigue
    siendo un `dict`: se puede serializar a JSON, copiar, `pickle` y `dataclasses.asdict`.
    """

    __slots__ = ()

    def _readonly(self, *args, **kwargs):
        raise TypeError("Diccionario de solo lectura (las maquetas resueltas se cachean)")

    __setitem__ = __delitem__ = __ior__ = _readonly  # type: ignore[assignment]
    clear = pop = popitem = setdefault = update = _readonly  # type: ignore[assignment]

    def __reduce__(self):
        return (type(self), (dict(self),))


def _check_literal(value: object, lit: object, what: str) -> None:
    if value not in get_args(lit):
        raise ValueError(f"{what}: valor desconocido {value!r} (admite {', '.join(get_args(lit))})")


# --- definición ------------------------------------------------------------------


@dataclass(frozen=True)
class SlotDef:
    """Hueco de foto en unidades de retícula.

    `bleed`: bordes que se llevan al sangrado (top/bottom/outer/inner). Solo se puede sangrar
    por un borde que ya toca la caja de contenido (fila 0, última fila, columna del lomo o la
    exterior): así una foto a sangre nunca «salta» por encima de otra.
    `fit = "contain"`: la caja es un marco máximo; la foto va entera con su propio aspecto
    (paspartú), colocada según `align` (`fit_contain`).
    """

    grid: Grid
    bleed: frozenset[str] = frozenset()
    fit: Fit = "cover"
    align: Align = "center"
    size: Size = "medium"

    def __post_init__(self) -> None:
        bad = set(self.bleed) - set(EDGES)
        if bad:
            raise ValueError(f"Bordes de sangrado desconocidos: {sorted(bad)}")
        if self.grid[2] <= 0 or self.grid[3] <= 0:
            raise ValueError(f"Hueco sin tamaño: {self.grid}")
        # Literal no se comprueba en ejecución: una errata («contian») pasaría en silencio
        _check_literal(self.fit, Fit, "Ajuste")
        _check_literal(self.align, Align, "Alineación")
        _check_literal(self.size, Size, "Tamaño")


@dataclass(frozen=True)
class Template:
    """Maqueta de página o de pliego.

    `areas`: cajas con nombre para textos y mapas («title», «map», «colophon»…), en retícula.
    `header`/`footer`: la maqueta deja sitio para el nombre de escena arriba / el pie abajo
    (si un hueco sangra por ese margen, no). `family` agrupa variantes para el ritmo: la
    paginación evita repetir familia en páginas seguidas.
    `areas` no cuenta para el hash (los dict no lo tienen) pero sí para la igualdad; se
    guarda como `FrozenDict` porque las maquetas se cachean al resolverlas.
    """

    id: str
    kind: Kind
    role: Role
    slots: tuple[SlotDef, ...]
    areas: dict[str, Grid] = field(default_factory=dict, hash=False)
    header: bool = True
    footer: bool = True
    family: str = ""

    def __post_init__(self) -> None:
        _check_literal(self.kind, Kind, "Tipo de maqueta")
        _check_literal(self.role, Role, "Papel")
        object.__setattr__(self, "slots", tuple(self.slots))
        object.__setattr__(self, "areas", FrozenDict({k: tuple(v) for k, v in self.areas.items()}))

    @property
    def count(self) -> int:
        """Nº de fotos de la maqueta."""
        return len(self.slots)


# --- resuelto ---------------------------------------------------------------------


@dataclass(frozen=True)
class Slot:
    """Hueco resuelto a milímetros.

    - `rect`: coordenadas de página (maqueta de página) o de pliego (maqueta de pliego);
      incluye el sangrado si lo hay. Para `contain` es la caja máxima (`fit_contain` da el marco).
    - `aspect`: ancho/alto de `rect` (lo que pide el recorte; en `contain`, el de la caja).
    - `area`: fracción del corte de la página (o del pliego) que cubre el hueco.
    - `band`: tramo x normalizado (0–1) **del hueco** que cae en la zona del pliegue (o más
      allá del lomo, en el sangrado interior): ahí no deben ir caras. None si no la toca.
    - `face_box`: parte del hueco (x, y, w, h normalizado) a más de `safe` del corte: fuera
      de ella las caras se acercan demasiado a la guillotina. El pliegue va aparte (`band`).
    - `sides`: páginas que ocupa el hueco ("left", "right" o ambas en una panorámica).
    """

    rect: Rect
    aspect: float
    fit: Fit
    align: Align
    size: Size
    bleed: frozenset[str]
    area: float
    band: tuple[float, float] | None
    face_box: Rect
    sides: tuple[Side, ...]

    @property
    def edges(self) -> tuple[str, ...]:
        """Bordes a sangre en orden fijo (top, bottom, outer, inner).

        Para escribir `PhotoElement.bleed`: el orden de un frozenset de cadenas cambia de un
        proceso a otro (hash aleatorio) y album.json dejaría de ser reproducible.
        """
        return tuple(e for e in EDGES if e in self.bleed)


@dataclass(frozen=True)
class Resolved:
    """Maqueta resuelta para un lado (o para el pliego entero).

    Huecos y áreas van en las coordenadas de su tipo (página o pliego). Las cajas de cabecera
    y de pie van **siempre en coordenadas de página** de su lado (`headers`/`footers`: lado →
    caja), dentro de `safe_box`, alineadas con la caja de contenido y a media medianil de los
    huecos; ahí se componen el nombre de la escena y los pies. Los objetos se cachean: no
    mutar (`areas`, `headers` y `footers` son `FrozenDict`, de solo lectura).
    """

    template: Template
    side: ResolvedSide
    slots: tuple[Slot, ...]
    areas: dict[str, Rect]
    headers: dict[str, Rect]
    footers: dict[str, Rect]

    @property
    def header_side(self) -> Side | None:
        """Página de la cabecera: la propia; en un pliego, la izquierda (donde empieza) si hay sitio."""
        return _first(self.headers, (self.side,) if self.side != "spread" else ("left", "right"))

    @property
    def footer_side(self) -> Side | None:
        """Página del pie: la propia; en un pliego, la derecha (fin de la lectura) si hay sitio."""
        return _first(self.footers, (self.side,) if self.side != "spread" else ("right", "left"))

    @property
    def header(self) -> Rect | None:
        """Caja de la cabecera (mm de página de `header_side`) o None."""
        s = self.header_side
        return self.headers[s] if s else None

    @property
    def footer(self) -> Rect | None:
        """Caja del pie (mm de página de `footer_side`) o None."""
        s = self.footer_side
        return self.footers[s] if s else None


def _first(boxes: Mapping[str, Rect], order: tuple[str, ...]) -> Side | None:
    for s in order:
        if s in boxes:
            return s  # type: ignore[return-value]
    return None
