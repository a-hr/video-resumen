"""Avisos de una foto colocada (`PhotoElement.warnings`): cómo se escriben y cómo se reconocen.

El contrato los guarda como frases para el usuario. Quien necesite distinguirlos (estadísticas,
comprobaciones de imprenta) lo pregunta aquí, en vez de buscar palabras por su cuenta.
"""

from __future__ import annotations

from resumen.album.crop.window import Crop
from resumen.album.geometry.spec import BookSpec

_LOW = "Resolución baja"
_TIGHT = "Resolución justa"
_FACE_CUT = "Cara cortada o sin aire"
_FACES_CUT = "caras cortadas"
_FACE_IN_FOLD = "Cara en el pliegue"


def photo_warnings(dpi: float, crop: Crop, spec: BookSpec) -> list[str]:
    out = []
    if dpi < spec.dpi_min:
        out.append(f"{_LOW}: {dpi:.0f} ppp (mínimo {spec.dpi_min})")
    elif dpi < spec.dpi_target:
        out.append(f"{_TIGHT}: {dpi:.0f} ppp")
    if crop.faces_cut:
        out.append(_FACE_CUT if crop.faces_cut == 1 else f"{crop.faces_cut} {_FACES_CUT}")
    if crop.faces_in_band:
        out.append(_FACE_IN_FOLD)
    return out


def is_minor(warning: str) -> bool:
    """Por debajo del objetivo pero imprimible: se enseña en la foto, no en la lista del libro."""
    return warning.startswith(_TIGHT)


def cuts_faces(warning: str) -> bool:
    return warning == _FACE_CUT or warning.endswith(_FACES_CUT)


def in_fold(warning: str) -> bool:
    return warning == _FACE_IN_FOLD
