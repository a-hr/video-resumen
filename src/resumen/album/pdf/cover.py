"""Cubierta, con o sin lomo."""

from __future__ import annotations

from pathlib import Path

from resumen.album.geometry.units import PT_MM
from resumen.album.models import Album, Cover, TextElement

from .sheet import Sheet


def spine_mm(pages: int, ccfg: dict) -> float:
    """Ancho del lomo: el que diga la imprenta o el estimado por el papel y las tapas."""
    if ccfg.get("spine_mm"):
        return float(ccfg["spine_mm"])
    return round(pages / 2 * float(ccfg["sheet_mm"]) + float(ccfg["boards_mm"]), 1)


def cover_window(album: Album, ccfg: dict) -> tuple[float, float, float, float]:
    """Ventana de la foto en la cubierta (mm de página): mismo aspecto que el recorte de portada."""
    f = album.format
    w = f.width_mm * float(ccfg["photo_width"])
    h = w * (f.height_mm + 2 * f.bleed_mm) / (f.width_mm + 2 * f.bleed_mm)
    return ((f.width_mm - w) / 2, f.height_mm * float(ccfg["photo_top"]), w, h)


def draw_cover(sheet: Sheet, album: Album, cover: Cover, photo: Path, ccfg: dict, spine: float | None) -> None:
    """Foto enmarcada por el papel, título y fechas. Con lomo: contracubierta | lomo | cubierta."""
    f, ts = album.format, sheet.fonts.ts
    front = (f.width_mm + spine) if spine is not None else 0.0
    sheet.begin(0.0)
    wx, wy, ww, wh = cover_window(album, ccfg)
    sheet.photo((front + wx, wy, ww, wh), photo)
    room = f.height_mm - f.safe_mm - (wy + wh)
    title = ts.block(cover.title, "title", ww, room * 0.6, size_pt=float(ccfg["title_pt"]) * ts.scale)
    dates = ts.block(cover.subtitle or "", "title_dates", ww, room * 0.3)
    gap = float(ccfg["gap_mm"]) * ts.scale
    blocks = [b for b in (title, dates) if b]
    y = wy + wh + (room - sum(b.height for b in blocks) - gap * (len(blocks) - 1)) / 2
    cx = front + f.width_mm / 2
    for b in blocks:
        el = ts.block_element(b.style, [1], (cx - ww / 2, y, ww, b.height), b, "center")
        sheet.text(TextElement(**el))
        y += b.height + gap
    if spine is not None and title and spine >= float(ccfg["spine_text_min_mm"]):
        _spine_text(sheet, album, cover, spine, ccfg)


def _spine_text(sheet: Sheet, album: Album, cover: Cover, spine: float, ccfg: dict) -> None:
    """Título en el lomo, de abajo arriba (como en los libros en español) y centrado en él."""
    f, ts, c = album.format, sheet.fonts.ts, sheet.c
    st = ts.style("title")
    size = min(float(ccfg["spine_pt"]) * ts.scale, 0.5 * spine / PT_MM)
    text = " ".join(cover.title.split())
    size = ts.fit(text, st["font"], f.height_mm - 4 * f.safe_mm, size, 4.0, st["weight"])
    font = sheet.fonts.name(st["font"], st["weight"])
    cap = ts.metrics(st["font"], size, st["weight"])[2]
    runs, width = sheet.fonts.runs(font, text)
    c.saveState()
    c.translate(sheet.x(f.width_mm + spine / 2 + cap / 2), sheet.y(f.height_mm / 2))
    c.rotate(90)
    c.setFillColor(album.style.ink)
    for at, run in runs:
        t = c.beginText((at - width / 2) * size, 0)
        t.setFont(font, size)
        t.setCharSpace(0)  # el espaciado del último texto sigue puesto en la página
        t.textOut(run)
        c.drawText(t)
    c.restoreState()
