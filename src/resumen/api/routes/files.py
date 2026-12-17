"""Miniaturas, fotos de trabajo y fotogramas de .cache/derived/."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from resumen.core import paths

DERIVED_RE = re.compile(r"[0-9a-f]{16}_([tw]|[fs][0-9]{5})\.jpg")

router = APIRouter(prefix="/api/derived")


@router.get("/{filename}")
def derived(filename: str) -> FileResponse:
    if not DERIVED_RE.fullmatch(filename):
        raise HTTPException(400, "Fichero no válido")
    path = paths.DERIVED / filename
    if not path.is_file():
        raise HTTPException(404, "No existe")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})
