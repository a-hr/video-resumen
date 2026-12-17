"""Fuentes de la vista HTML."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import ImageFont

from resumen.album.models import FontRef
from resumen.core import paths
from resumen.core.html import css_token, rel_url
from resumen.core.paths import absolute

VARIABLE_WEIGHTS = (300, 700)  # rango del eje wght si la fuente no lo dice


@dataclass(frozen=True)
class ViewFont:
    key: str
    family: str  # nombre CSS propio de la vista (album-<clave>)
    fallback: str
    variable: bool
    url: str | None  # None si el fichero no está: se usa la de reserva
    weights: tuple[int, int] | None
    default_weight: int | None = None  # instancia por defecto del eje wght (fuentes variables)


def _weight_axis(path: Path) -> tuple[int, int, int]:
    """(mínimo, por defecto, máximo) del eje wght de una fuente variable (Pillow).

    El valor por defecto importa: un texto sin `weight` se mide (`texts.measure`) y se
    imprimirá con la instancia por defecto de la fuente (300 en Cormorant), no con el 400 que
    pondría el navegador. Si no se puede leer, el rango de Cormorant y 400.
    """
    try:
        for ax in ImageFont.truetype(str(path), 12).get_variation_axes():
            name = ax.get("name")
            name = name.decode() if isinstance(name, bytes) else str(name)
            if name.lower() in ("weight", "wght"):
                lo, hi = int(ax["minimum"]), int(ax["maximum"])
                return lo, int(min(max(ax.get("default", 400), lo), hi)), hi
    except OSError:  # no es variable, o no se puede leer
        pass
    return VARIABLE_WEIGHTS[0], 400, VARIABLE_WEIGHTS[1]


def css_weight(weight: int | None, font: ViewFont | None) -> int | None:
    """Peso CSS de un texto: solo en fuentes variables (en las estáticas no se sintetiza
    negrita) y, sin `weight`, el de la instancia por defecto de la fuente."""
    if font is None or not font.variable:
        return None
    return int(weight) if weight else font.default_weight


def install_fonts(fonts: list[FontRef], dest: Path, base: Path) -> dict[str, ViewFont]:
    """Copia las fuentes del estilo a `dest` (si faltan o cambiaron) y prepara su @font-face.

    Se copian porque el servidor local de la vista solo sirve `.cache/`. Una fuente que no
    existe no rompe la vista: se usa una de reserva del sistema y la cabecera lo avisa.
    """
    out: dict[str, ViewFont] = {}
    for f in fonts:
        src = absolute(f.path)
        fallback = (
            '"Iowan Old Style", Palatino, Georgia, serif'
            if "serif" in f.key
            else '-apple-system, "Helvetica Neue", Arial, sans-serif'
        )
        url, weights, default = None, None, None
        if src.is_file():
            dst = dest / src.name
            st = src.stat()
            # copy2 conserva la fecha: otra fecha (más nueva o más vieja) es otra versión
            if not dst.exists() or dst.stat().st_size != st.st_size or dst.stat().st_mtime != st.st_mtime:
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            url = rel_url(dst, base)
            if f.variable:
                lo, default, hi = _weight_axis(src)
                weights = (lo, hi)
        out[f.key] = ViewFont(
            key=f.key,
            family=f"album-{css_token(f.key)}",
            fallback=fallback,
            variable=f.variable,
            url=url,
            weights=weights,
            default_weight=default,
        )
    return out


def font_faces(fonts: dict[str, ViewFont]) -> str:
    rules = []
    for f in fonts.values():
        if not f.url:
            continue
        weight = f"font-weight:{f.weights[0]} {f.weights[1]};" if f.weights else ""
        rules.append(f'@font-face{{font-family:"{f.family}";src:url("{f.url}");{weight}font-display:block;}}')
    return "\n".join(rules)


def font_family(key: str, fonts: dict[str, ViewFont]) -> str:
    f = fonts.get(key)
    if f is None:
        return '"Iowan Old Style", Georgia, serif' if "serif" in key else '-apple-system, "Helvetica Neue", sans-serif'
    return f'"{f.family}", {f.fallback}'


def default_fonts_dir(html_dir: Path) -> Path:
    """`.cache/fonts/` si el HTML está dentro de `.cache/` (lo que sirve `cache-static`, y así
    todas las vistas comparten una copia); si no, `fonts/` junto al HTML."""
    base, cache = Path(html_dir).resolve(), paths.CACHE.resolve()
    return cache / "fonts" if base == cache or cache in base.parents else base / "fonts"
