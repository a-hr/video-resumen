"""Dónde poner el texto para no tapar caras."""

from __future__ import annotations

# Franja (arriba, abajo) que ocupa un texto en cada posición, en partes del alto; por preferencia
BANDS = {"center": (0.33, 0.60), "lower": (0.68, 0.92), "upper": (0.07, 0.30)}


def text_position(
    faces: list[list[float]], kb: dict, fit: str, img_w: int, img_h: int, out_w: int, out_h: int, margin: float
) -> str:
    """Dónde poner un texto sobre un plano sin tapar caras: center, upper o lower."""
    if fit == "cover":
        a, b = kb["start"], kb["end"]
        top, height = (a[1] + b[1]) / 2, (a[3] + b[3]) / 2
        spans = [((f[1] - top) / height, (f[1] + f[3] - top) / height) for f in faces]
    else:  # foto entera centrada (fondo desenfocado)
        height = img_h * min(out_w * margin / img_w, out_h * margin / img_h) / out_h
        top = (1 - height) / 2
        spans = [(top + f[1] * height, top + (f[1] + f[3]) * height) for f in faces]
    for name, (lo, hi) in BANDS.items():
        if not any(a < hi and b > lo for a, b in spans):
            return name
    return "lower"  # mejor tapar el cuerpo que la cara
