"""Identificador de cada foto: el nombre del fichero, que es como la reconoce el usuario."""

from __future__ import annotations

from pathlib import Path


def photo_ids(images: list[Path], folder: Path) -> dict[Path, str]:
    """Un id distinto por foto: «IMG_1»; si ya está cogido, «IMG_1.JPG»; si también, «dia2_IMG_1.JPG».

    Sin «/», que parten las rutas de la API. Van en el orden de `images`, así que son los mismos
    en cada ingesta mientras no cambien las fotos que comparten nombre.
    """
    out: dict[Path, str] = {}
    used: set[str] = set()
    for img in images:
        full = "_".join(img.relative_to(folder).parts)
        options = [img.stem, img.name, full, *(f"{full}_{n}" for n in range(2, len(images) + 2))]
        out[img] = next(i for i in options if i not in used)
        used.add(out[img])
    return out
