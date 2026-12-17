"""Cuerpos de las peticiones. Lo que depende de config.yaml se comprueba en `work.check_settings`."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from resumen.album.edits import Op


class TripBody(BaseModel):
    code: str  # el de la carpeta que se acaba de elegir
    name: str


class Settings(BaseModel):
    """Ajustes del vídeo. Los textos en blanco cuentan como no escritos: sale el automático."""

    music: str | None = None
    duration: str = "60"
    template: str = "vacaciones"
    format: str = "vertical"
    title: str | None = None
    subtitle: str | None = None
    name: str | None = None
    outro: str | None = None

    @field_validator("title", "subtitle", "name", "outro")
    @classmethod
    def blank_is_none(cls, v: str | None) -> str | None:
        return (v or "").strip() or None


class OverrideBody(BaseModel):
    id: str
    state: Literal["pinned", "excluded"] | None = None
    settings: Settings | None = None


class EditBody(BaseModel):
    ops: list[Op] = Field(min_length=1, max_length=50)  # type: ignore[valid-type]


class AlternativesBody(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=24)


class ExportBody(BaseModel):
    wrap: bool = False  # cubierta con contra y lomo
    spine_mm: float | None = Field(None, ge=1, le=80)  # None = estimado
