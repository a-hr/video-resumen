"""Pliegos en JPG."""

from __future__ import annotations

import io
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

from resumen.album.geometry.units import MM_PER_INCH, PT_PER_INCH
from resumen.album.models import Album
from resumen.core.progress import Reporter


def export_spreads(pdf: Path, album: Album, out_dir: Path, dpi: int, quality: int, rep: Reporter) -> list[Path]:
    """Pliegos en JPG a corte (sin sangrado) para ver o compartir: salen del PDF ya hecho."""
    f = album.format
    k, b = dpi / MM_PER_INCH, f.bleed_mm
    W, H = round(f.width_mm * k), round(f.height_mm * k)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("pliego_*.jpg"):
        old.unlink()
    out = []
    doc = pdfium.PdfDocument(str(pdf))
    try:
        for spread in rep.track(album.spreads, len(album.spreads), "Pliegos en JPG"):
            pages = [p for p in spread.pages if p is not None]
            im = Image.new("RGB", (W * len(pages), H), album.style.paper)
            for i, p in enumerate(pages):
                full = doc[p - 1].render(scale=dpi / PT_PER_INCH).to_pil().convert("RGB")
                o = round(b * k)
                im.paste(full.crop((o, o, o + W, o + H)), (i * W, 0))
            path = out_dir / f"pliego_{spread.index + 1:02d}.jpg"
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=quality)
            path.write_bytes(buf.getvalue())
            out.append(path)
    finally:
        doc.close()
    return out
