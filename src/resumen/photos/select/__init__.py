"""Etapa 2b: filtros, duplicados, puntuación y selección → .cache/<carpeta>/selection.json

Es barata (no recalcula features): se puede repetir con otro N, otros umbrales u
otros overrides en un segundo.
"""

from .inputs import evaluate, load_inputs
from .overrides import load_overrides, save_overrides
from .pipeline import run_select

__all__ = ["evaluate", "load_inputs", "load_overrides", "run_select", "save_overrides"]
