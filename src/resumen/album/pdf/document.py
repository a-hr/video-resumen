"""Interior del libro."""

from __future__ import annotations

from pathlib import Path

from PIL import ImageCms

from resumen.album.models import Album, PhotoElement, TextElement
from resumen.core.files import replace_file

from .errors import RenderError
from .fonts import Fonts
from .sheet import Sheet


def _canvas(path: Path, title: str):
    from reportlab.pdfbase.pdfdoc import PDFArray, PDFDictionary, PDFName, PDFStream, PDFString
    from reportlab.pdfgen.canvas import Canvas

    c = Canvas(str(path), pageCompression=1, pdfVersion=(1, 4))
    c.setTitle(title)
    c.setAuthor("")
    c.setSubject("Álbum de fotos")
    c.setCreator("resumen")
    doc = c._doc
    icc = PDFStream(PDFDictionary({"N": 3}), ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    intent = PDFDictionary(
        {
            "Type": PDFName("OutputIntent"),
            "S": PDFName("GTS_PDFA1"),
            "OutputConditionIdentifier": PDFString("sRGB IEC61966-2.1"),
            "Info": PDFString("sRGB IEC61966-2.1"),
            "DestOutputProfile": doc.Reference(icc),
        }
    )
    cat = doc.Catalog
    cat.__Defaults__ = {**cat.__Defaults__, "Lang": PDFString("es-ES"), "OutputIntents": PDFArray([intent])}
    return c


def save_pdf(draw, path: Path, title: str) -> None:
    """Dibuja y guarda de una vez: si algo falla no queda un PDF a medias."""
    from reportlab import rl_config

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    rl_config.useA85 = 0  # sin ASCII85: las fotos ocuparían un 25 % más
    try:
        c = _canvas(tmp, title)
        draw(c)
        c.save()
        replace_file(tmp, path)
    except PermissionError as e:
        raise RenderError(f"No se puede sustituir {path.name}: cierra el PDF si lo tienes abierto.") from e
    finally:
        tmp.unlink(missing_ok=True)


def draw_interior(c, album: Album, fonts: Fonts, photos: dict[str, Path]) -> None:
    f = album.format
    sheet = Sheet(c, fonts, f.width_mm, f.height_mm, f.bleed_mm, album.style.paper)
    for spread in album.spreads:
        for k, page in enumerate(spread.pages):
            if page is None:
                continue
            sheet.begin(k * f.width_mm)
            for el in spread.elements:
                if page not in el.pages:
                    continue
                if isinstance(el, PhotoElement):
                    for piece in el.pieces():
                        sheet.photo(piece.rect, photos[piece.id])
                elif isinstance(el, TextElement):
                    sheet.text(el)
                else:
                    sheet.map(el, album.style.ink)
            c.showPage()
