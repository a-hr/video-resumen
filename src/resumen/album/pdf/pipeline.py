"""Exportación: fotos, interior, cubierta, comprobaciones y print.json."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from resumen.album.models import Album, Cover, PhotoElement
from resumen.album.styles import styled
from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.jsonio import read_json, write_json
from resumen.core.paths import folder_cache
from resumen.core.progress import Reporter

from .cover import cover_window, draw_cover, spine_mm
from .document import draw_interior, save_pdf
from .errors import RenderError
from .fonts import Fonts, typesetter
from .photos import make_photos, photo_job
from .preflight import run_preflight
from .sheet import Sheet


def content_hash(album: dict) -> str:
    """Huella de lo que se imprime (no de la fecha ni de los costes): dice si el PDF está al día."""
    doc = {
        "format": album["format"],
        "pages": album["pages"],
        "style": album["style"],
        "cover": album["cover"],
        "spreads": [{"pages": s["pages"], "elements": s["elements"]} for s in album["spreads"]],
    }
    return hashlib.sha1(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def output_names(album: Album) -> tuple[str, str]:
    f = album.format
    stem = f"{album.name}_album_{f.width_mm / 10:g}x{f.height_mm / 10:g}"
    return f"{stem}.pdf", f"{stem}_cubierta.pdf"


def print_state(folder: Path | str, album: dict) -> dict | None:
    """El último PDF de la carpeta, si sigue en output/, y si es del álbum tal como está ahora."""
    p = folder_cache(folder) / "print.json"
    if not p.exists():
        return None
    doc = read_json(p)
    if not all((paths.OUTPUT / f["name"]).is_file() for f in doc["files"]):
        return None
    return {**doc, "fresh": doc["album"] == content_hash(album)}


def run_render(folder: Path | str, rep: Reporter, wrap: bool | None = None, spine: float | None = None) -> dict:
    """album.json → output/<carpeta>_album_30x30.pdf + _cubierta.pdf, con sus comprobaciones.

    `wrap`: cubierta envolvente (contra + lomo + frontal); por defecto, la config. `spine`: lomo en mm
    (la cubierta será envolvente). Devuelve el documento que se guarda en `.cache/<carpeta>/print.json`.
    """
    fc = folder_cache(folder)
    if not (fc / "album.json").exists():
        raise RenderError("Falta la maqueta: crea antes el álbum (`uv run resumen album layout`)")
    doc = read_json(fc / "album.json")
    album = Album.model_validate(doc)
    if album.cover is None:
        raise RenderError("El álbum no tiene portada: vuelve a crearlo")
    rcfg = styled(load_config()["album"], album.style.name)["render"]
    ccfg = rcfg["cover"]
    if spine:
        ccfg, wrap = {**ccfg, "spine_mm": spine}, True
    back = spine_mm(album.pages, ccfg) if (ccfg["wrap"] if wrap is None else wrap) else None

    photos = _print_photos(album, rcfg, fc / "album_print", rep)
    inside, outside = (paths.OUTPUT / name for name in output_names(album))
    f, fonts = album.format, Fonts(typesetter(album))
    width = f.width_mm if back is None else 2 * f.width_mm + back

    def cover(c) -> None:
        sheet = Sheet(c, fonts, width, f.height_mm, f.bleed_mm, album.style.paper)
        draw_cover(sheet, album, album.cover, photos["cover"], ccfg, back)
        c.showPage()

    with rep.stage("PDF"):
        save_pdf(lambda c: draw_interior(c, album, fonts, photos), inside, album.title)
        save_pdf(cover, outside, f"{album.title} · cubierta")
    with rep.stage("Comprobaciones de imprenta"):
        checks = run_preflight(album, fonts, inside, outside, width)
    _prune(fc / "album_print", photos)

    def file_doc(kind: str, path: Path, trim_width: float) -> dict:
        size = [trim_width + 2 * f.bleed_mm, f.height_mm + 2 * f.bleed_mm]
        return {"kind": kind, "name": path.name, "bytes": path.stat().st_size, "size_mm": size}

    out = {
        "created": datetime.now().astimezone().isoformat(),
        "album": content_hash(doc),
        "pages": album.pages,
        "files": [file_doc("interior", inside, f.width_mm), file_doc("cubierta", outside, width)],
        "spine_mm": back,
        "checks": checks,
        "timings": dict(rep.timings),
    }
    write_json(fc / "print.json", out)
    return out


def _print_photos(album: Album, rcfg: dict, cache: Path, rep: Reporter) -> dict[str, Path]:
    """JPEG de imprenta de cada foto colocada (por id de elemento) y de la cubierta (`cover`)."""

    def job(el: PhotoElement | Cover, size_mm: tuple[float, float]) -> dict:
        im = el.image
        return photo_job(im.original, (im.width, im.height), el.crop, size_mm, album.format.dpi_target, rcfg, el.quad)

    placed = (el for s in album.spreads for el in s.elements if isinstance(el, PhotoElement))
    jobs = {p.id: job(p, p.rect[2:]) for el in placed for p in el.pieces()}
    jobs["cover"] = job(album.cover, cover_window(album, rcfg["cover"])[2:])
    with rep.stage(f"Fotos a resolución de imprenta ({len(jobs)})"):
        make_photos(list(jobs.values()), cache, int(rcfg["workers"]), rep)
    return {k: cache / j["name"] for k, j in jobs.items()}


def _prune(cache: Path, photos: dict[str, Path]) -> None:
    """Borra las fotos de imprenta que ya no usa el álbum."""
    used = {p.name for p in photos.values()}
    for p in cache.iterdir():
        if p.name not in used:
            p.unlink()
