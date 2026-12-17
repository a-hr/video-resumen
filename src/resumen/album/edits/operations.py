"""Operaciones que admite el editor."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from .document import HeldSpread, ManualCrop

MAX_TEXT = 120


class Include(BaseModel):
    """Poner o quitar fotos del álbum."""

    op: Literal["include"]
    ids: list[str] = Field(min_length=1, max_length=5000)
    value: bool


class Remove(BaseModel):
    """Quitar una foto desde el visor: su pliego se recompone y los demás no se tocan."""

    op: Literal["remove"]
    id: str


class Replace(BaseModel):
    """Poner `new` en el sitio de `old` (si `new` ya está en el libro, se intercambian)."""

    op: Literal["replace"]
    old: str
    new: str


class SetRole(BaseModel):
    """`id` pasa a ser la portada, el cierre o la apertura de su capítulo; la anterior vuelve al cuerpo."""

    op: Literal["role"]
    role: Literal["cover", "closer", "hero"]
    id: str


class SetText(BaseModel):
    op: Literal["text"]
    key: str = Field(pattern=r"^(title|dates|(chapter|scene|caption):.{1,200})$")
    value: str | None = None  # None = volver al automático; "" = sin texto


class SetCrop(BaseModel):
    op: Literal["crop"]
    id: str
    crop: ManualCrop | None = None


class SetTemplate(BaseModel):
    """Maqueta de la página de una foto con papel propio (portada, apertura, cierre)."""

    op: Literal["template"]
    id: str
    template: str | None = None


class SetPages(BaseModel):
    """Nº de páginas. En manual es una orden de una vez: recoloca el libro y lo que salga se conserva."""

    op: Literal["pages"]
    value: int | None = None


class LockSpread(BaseModel):
    op: Literal["lock"]
    spread: int
    value: bool


class ArrangeSpread(BaseModel):
    """«Otra maqueta»: las mismas fotos, otra composición."""

    op: Literal["arrange"]
    spread: int
    layout: HeldSpread


class Relayout(BaseModel):
    """Recolocar el libro entero con las mismas fotos (menos los pliegos fijados)."""

    op: Literal["relayout"]


class AddToSpread(BaseModel):
    op: Literal["add"]
    spread: int
    id: str


class SetFrames(BaseModel):
    """Live Photo: otro fotograma (un instante), una secuencia (cuatro) o la foto normal (None)."""

    op: Literal["frames"]
    id: str
    times: list[Annotated[float, Field(ge=0, le=60)]] | None = None

    @field_validator("times")
    @classmethod
    def _one_or_four(cls, v):
        if v is not None and len(v) not in (1, 4):
            raise ValueError("Hace falta un instante, o cuatro para una secuencia")
        return None if v is None else sorted(v)


class SetStyle(BaseModel):
    """Aspecto del libro entero: letra, márgenes y fotos a sangre o con margen."""

    op: Literal["style"]
    value: str = Field(pattern=r"^[a-z0-9_-]{1,40}$")


class Reset(BaseModel):
    """Volver a lo automático: todo (menos el estilo, que no es una corrección), o solo las fotos."""

    op: Literal["reset"]
    what: Literal["all", "selection"] = "all"


Op = Annotated[
    Include
    | Remove
    | Replace
    | SetRole
    | SetText
    | SetCrop
    | SetTemplate
    | SetPages
    | LockSpread
    | ArrangeSpread
    | AddToSpread
    | Relayout
    | SetFrames
    | SetStyle
    | Reset,
    Field(discriminator="op"),
]

LAYOUT_ONLY = (SetCrop, SetTemplate, SetStyle, SetFrames)
"""Operaciones que no tocan la estructura: basta con rehacer la maqueta (salvo que pasen a manual)."""
