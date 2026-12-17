"""Comprobaciones de imprenta: la maqueta (album.json) y los PDF tal como han quedado.

Cada una es {level, message}: `error` = no lo mandes así; `warning` = mira esto antes; `ok` = lo
que se ha comprobado. Lo del PDF se lee del fichero con pdfium, no se da por hecho.
"""

from __future__ import annotations

import ctypes
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from resumen.album.checks import GEOM_TOL_MM, check_album, check_spread, pages_label, spec_of
from resumen.album.geometry.units import PT_PER_MM
from resumen.album.models import Album, MapElement, PhotoElement
from resumen.album.photo_warnings import cuts_faces, in_fold
from resumen.core.config import load_config

from .fonts import Fonts


def _check(level: str, message: str) -> dict:
    return {"level": level, "message": message}


def short_bleed(el: PhotoElement, album: Album) -> list[str]:
    """Bordes de una foto que tocan o pasan el corte sin llegar al sangrado: al guillotinar
    quedaría un filo blanco."""
    f = album.format
    x, y, w, h = el.rect
    left = 0.0 if min(p % 2 for p in el.pages) == 0 else f.width_mm
    right = 2 * f.width_mm if max(p % 2 for p in el.pages) == 1 else f.width_mm
    reach = {"izquierda": left - x, "derecha": x + w - right, "arriba": -y, "abajo": y + h - f.height_mm}
    # El lado del lomo no se guillotina: ahí basta con llegar
    spine = None if len(el.pages) > 1 else ("derecha" if el.pages[0] % 2 == 0 else "izquierda")
    return [side for side, over in reach.items() if side != spine and -GEOM_TOL_MM <= over < f.bleed_mm - GEOM_TOL_MM]


def check_design(album: Album, fonts: Fonts) -> list[dict]:
    """Lo que depende de la maqueta: páginas, geometría, resolución, caras y letras."""
    return _check_layout(album) + _check_photos(album) + _check_glyphs(album, fonts)


def _check_layout(album: Album) -> list[dict]:
    out, spec = [], spec_of(album)
    least = int(load_config()["album"]["pages"]["min"])
    if album.pages % 2:
        out.append(_check("error", f"El libro tiene un nº impar de páginas ({album.pages})"))
    if album.pages < least:
        out.append(_check("warning", f"{album.pages} páginas: muchas imprentas piden al menos {least}"))
    out += [_check("error", m) for m in check_album(album, spec)]
    for s in album.spreads:
        out += [_check("error", f"{pages_label(s.pages)}: {m}") for m in check_spread(s, spec)]
    return out


def _check_photos(album: Album) -> list[dict]:
    out, f = [], album.format
    photos = [el for s in album.spreads for el in s.elements if isinstance(el, PhotoElement)]
    for el in photos:
        who = f"{el.photo_id} ({pages_label(el.pages)})"
        if sides := short_bleed(el, album):
            out.append(_check("error", f"{who}: le falta sangrado por {' y '.join(sides)}"))
        if el.dpi < f.dpi_min:
            out.append(_check("warning", f"{who}: {el.dpi:.0f} ppp, puede verse borrosa (mínimo {f.dpi_min})"))
        # Los avisos de resolución ya están dichos arriba, con su cifra
        out += [_check("warning", f"{who}: {w[0].lower()}{w[1:]}") for w in el.warnings if cuts_faces(w) or in_fold(w)]
    lowest = min((el.dpi for el in photos), default=0.0)
    if photos and lowest >= f.dpi_min:
        out.append(_check("ok", f"{len(photos)} fotos, todas a {lowest:.0f} ppp o más"))
    return out


def _check_glyphs(album: Album, fonts: Fonts) -> list[dict]:
    """Caracteres que las fuentes del álbum no tienen: saldrían como un cuadrado."""
    out = []
    for el in (el for s in album.spreads for el in s.elements):
        if isinstance(el, PhotoElement):
            continue
        for tx in el.labels if isinstance(el, MapElement) else [el]:
            if bad := fonts.missing(fonts.name(tx.font, tx.weight), tx.text):
                quote = " ".join(tx.text.split())[:40]
                what = f"la letra del álbum no tiene «{bad}» (en «{quote}»)"
                out.append(_check("warning", f"{pages_label(el.pages)}: {what}"))
    return out


def inspect_pdf(path: Path) -> dict:
    """Páginas (mm), corte y fuentes sin incrustar, leídos del PDF."""
    doc = pdfium.PdfDocument(str(path))
    pages, loose = [], set()
    try:
        for page in doc:
            w, h = page.get_size()
            trim = tuple(v / PT_PER_MM for v in page.get_trimbox())
            pages.append({"size": (w / PT_PER_MM, h / PT_PER_MM), "trim": trim})
            for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT]):
                font = raw.FPDFTextObj_GetFont(obj.raw)
                if raw.FPDFFont_GetIsEmbedded(font) != 1:
                    buf = ctypes.create_string_buffer(128)
                    raw.FPDFFont_GetBaseFontName(font, buf, 128)
                    loose.add(buf.value.decode(errors="replace"))
            page.close()
    finally:
        doc.close()
    return {"pages": pages, "loose_fonts": sorted(loose)}


def check_pdf(path: Path, label: str, n_pages: int, trim: tuple[float, float], bleed: float) -> list[dict]:
    """Nº de páginas, tamaño con sangrado, corte y fuentes incrustadas del PDF ya escrito."""
    got, out = inspect_pdf(path), []
    if len(got["pages"]) != n_pages:
        out.append(_check("error", f"{label}: tiene {len(got['pages'])} páginas y debería tener {n_pages}"))
    want, box = (trim[0] + 2 * bleed, trim[1] + 2 * bleed), (bleed, bleed, trim[0] + bleed, trim[1] + bleed)
    bad = [
        k
        for k, p in enumerate(got["pages"], 1)
        if any(abs(a - b) > GEOM_TOL_MM for a, b in zip((*p["size"], *p["trim"]), (*want, *box)))
    ]
    if bad:
        out.append(_check("error", f"{label}: tamaño o corte incorrectos en {pages_label(bad)}"))
    if got["loose_fonts"]:
        out.append(_check("error", f"{label}: letras sin incrustar ({', '.join(got['loose_fonts'])})"))
    if not out:
        size = f"{want[0]:g} × {want[1]:g} mm".replace(".", ",")
        n = "1 página" if n_pages == 1 else f"{n_pages} páginas"
        out.append(_check("ok", f"{label}: {n} de {size} con {bleed:g} mm de sangrado y letras incrustadas"))
    return out


def run_preflight(album: Album, fonts: Fonts, inside: Path, outside: Path, cover_width: float) -> list[dict]:
    f = album.format
    checks = (
        check_design(album, fonts)
        + check_pdf(inside, "Interior", album.pages, (f.width_mm, f.height_mm), f.bleed_mm)
        + check_pdf(outside, "Cubierta", 1, (cover_width, f.height_mm), f.bleed_mm)
    )
    rank = {"error": 0, "warning": 1, "ok": 2}
    return sorted(checks, key=lambda c: rank[c["level"]])
