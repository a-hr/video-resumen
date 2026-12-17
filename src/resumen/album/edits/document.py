"""Documento de ediciones del usuario (album_overrides.json)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from resumen.album.geometry.framing import MAX_TILT
from resumen.core.jsonio import read_json, write_json
from resumen.core.paths import folder_cache

EDITS_FILE = "album_overrides.json"


# --- documento -----------------------------------------------------------------------


class Roles(BaseModel):
    cover: str | None = None
    closer: str | None = None
    heroes: list[str] = []  # cada una abre el capítulo al que pertenece


class ManualCrop(BaseModel):
    """Encuadre a mano: centro (normalizado, foto orientada) y zoom sobre el mayor recorte posible.

    Sin el aspecto: si la foto cambia de hueco, el encuadre se adapta al nuevo.
    """

    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)
    zoom: float = Field(1.0, ge=1, le=20)
    # Giros, en grados (ver `framing`): la foto gira sobre su centro en el sentido del reloj…
    angle: float = Field(0.0, ge=-180, le=180)
    yaw: float = Field(0.0, ge=-MAX_TILT, le=MAX_TILT)  # …se inclina sobre el eje vertical…
    pitch: float = Field(0.0, ge=-MAX_TILT, le=MAX_TILT)  # …y sobre el horizontal…
    flip_x: bool = False  # …o se ve en espejo
    flip_y: bool = False

    @property
    def turned(self) -> bool:
        return bool(self.angle or self.yaw or self.pitch or self.flip_x or self.flip_y)


class HeldSpread(BaseModel):
    """Pliego de cuerpo que se conserva: maquetas y, por página, las fotos en el orden de los huecos."""

    templates: list[str] = Field(min_length=1, max_length=2)  # [izq., der.] o [de pliego]
    pages: list[list[str]] = Field(min_length=1, max_length=2)
    anchor: float | None = None  # su momento en el capítulo (no cambia al cambiar fotos)
    pinned: bool = False  # fijado a propósito por el usuario

    @property
    def ids(self) -> list[str]:
        return [i for p in self.pages for i in p]


class Edits(BaseModel):
    photos: dict[str, Literal["pinned", "excluded"]] = {}
    selection: list[str] | None = None
    roles: Roles = Roles()
    texts: dict[str, str] = {}  # title | dates | chapter:<id> | scene:<id> | caption:<id>
    crops: dict[str, ManualCrop] = {}
    templates: dict[str, str] = {}  # maqueta de las páginas de una foto (portada, aperturas, cierre)
    spreads: list[HeldSpread] = []
    pages: int | None = None
    frames: dict[str, list[float]] = {}  # Live Photos: [t] = ese fotograma; cuatro = secuencia
    style: str | None = None  # clave de album.styles; None = el de por defecto

    def is_empty(self) -> bool:
        """Sin cambios del usuario (el estilo no cuenta: no hay nada que deshacer de las fotos)."""
        return self == Edits(style=self.style)


def load_edits(folder: Path | str, base: Path | None = None) -> Edits:
    p = (base or folder_cache(folder)) / EDITS_FILE
    return Edits.model_validate(read_json(p)) if p.exists() else Edits()


def save_edits(folder: Path | str, ed: Edits) -> None:
    ed.photos = dict(sorted(ed.photos.items()))
    write_json(folder_cache(folder) / EDITS_FILE, ed.model_dump(mode="json"))
