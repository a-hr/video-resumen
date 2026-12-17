"""Configuración: config.yaml y, encima, lo que cada equipo cambie en config.local.yaml."""

from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from . import paths
from .errors import UserError

CONFIG = paths.ROOT / "config.yaml"
LOCAL_CONFIG = paths.ROOT / "config.local.yaml"


def merge(base: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """`base` con los cambios encima: los diccionarios se combinan, lo demás se sustituye."""
    out = dict(base)
    for k, v in changes.items():
        if isinstance(out.get(k), dict) and (v is None or isinstance(v, dict)):  # None: una sección vacía («tools:»)
            out[k] = merge(out[k], v or {})
        else:
            out[k] = v
    return out


def _read(path: Path) -> dict[str, Any]:
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise UserError(f"{path.name} no es un YAML válido: {e}") from e
    if not isinstance(cfg, dict):
        raise UserError(f"{path.name} tiene que llevar secciones («clave: valor»), como config.local.example.yaml.")
    return cfg


@lru_cache
def load_config() -> dict[str, Any]:
    cfg = _read(CONFIG)
    return merge(cfg, _read(LOCAL_CONFIG)) if LOCAL_CONFIG.exists() else cfg


def check_option(what: str, value: str, options: Iterable[str]) -> str:
    """`value` si está entre lo que ofrece la configuración; `what` es su nombre con artículo («el estilo»)."""
    names = [str(o) for o in options]
    if value not in names:
        raise UserError(f"No existe {what} «{value}». Hay: {', '.join(names)}")
    return value
