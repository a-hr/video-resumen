"""Ingesta: ficheros, Live Photos, EXIF y derivados → assets.json."""

from .pipeline import run_ingest

__all__ = ["run_ingest"]
