"""Imágenes auxiliares: velo de texto, máscara redondeada y sombra (cacheadas)."""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from resumen.core import paths
from resumen.core.files import atomic_path


def _cached(name: str, draw: Callable[[], Image.Image]) -> Path:
    """Se dibuja una vez. Varios segmentos pueden pedir la misma a la vez: ninguno debe verla a medias."""
    path = paths.CACHE / "render_assets" / name
    if not path.exists():
        with atomic_path(path) as tmp:
            draw().save(tmp)
    return path


def _black(alpha: Image.Image) -> Image.Image:
    img = Image.new("RGBA", alpha.size, (0, 0, 0, 0))
    img.putalpha(alpha)
    return img


def scrim(width: int, height: int, peak: float) -> Path:
    """Banda negra con opacidad máxima en el centro y 0 en los bordes (suave, sin cortes)."""

    def draw() -> Image.Image:
        col = Image.new("L", (1, height))
        for y in range(height):
            col.putpixel((0, y), int(255 * peak * math.sin(math.pi * (y + 0.5) / height) ** 1.6))
        return _black(col.resize((width, height)))

    return _cached(f"scrim_{width}x{height}_{int(peak * 100)}.png", draw)


def rounded_mask(w: int, h: int, r: int) -> Path:
    """Máscara (L) de un rectángulo con esquinas redondeadas, antialiasada."""

    def draw() -> Image.Image:
        s = 4
        big = Image.new("L", (w * s, h * s), 0)
        ImageDraw.Draw(big).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r * s, fill=255)
        return big.resize((w, h), Image.Resampling.LANCZOS)

    return _cached(f"mask_{w}x{h}_r{r}.png", draw)


def soft_shadow(w: int, h: int, r: int, pad: int, blur: int, opacity: float) -> Path:
    """Sombra (RGBA) del tamaño de la foto + margen `pad` a cada lado."""

    def draw() -> Image.Image:
        alpha = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
        ImageDraw.Draw(alpha).rounded_rectangle((pad, pad, pad + w, pad + h), radius=r, fill=int(255 * opacity))
        return _black(alpha.filter(ImageFilter.GaussianBlur(blur)))

    return _cached(f"shadow_{w}x{h}_r{r}_p{pad}_b{blur}_{int(opacity * 100)}.png", draw)
