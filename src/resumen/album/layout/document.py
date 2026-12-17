"""Del libro montado a album.json: formato, cubierta, estadísticas y avisos."""

from __future__ import annotations

from datetime import datetime

from resumen.album.geometry.spec import BookSpec
from resumen.album.models import SCHEMA, image_doc
from resumen.album.photo_warnings import cuts_faces, in_fold, is_minor

from .body_spreads import id_list
from .book import Book
from .elements import crop_doc, quad_doc


def album_document(book: Book, spreads_removed: int, timings: dict[str, float]) -> dict:
    story, trip = book.inp.story, book.inp.story["trip"]
    return {
        "schema": SCHEMA,
        "folder": story["folder"],
        "name": story["name"],
        "created": datetime.now().astimezone().isoformat(),
        "format": _format(book.spec),
        "pages": book.spec.pages,
        "style": book.ts.style_doc(book.inp.style),
        "title": trip["title"],
        "dates": trip.get("dates"),
        "cover": _cover(book),
        "spreads": book.spreads,
        "stats": _stats(book, spreads_removed),
        "warnings": book.warnings + _photo_warnings(book),
        "timings": timings,
    }


def _format(spec: BookSpec) -> dict:
    m = spec.margins
    return {
        "name": spec.name,
        "width_mm": spec.width,
        "height_mm": spec.height,
        "bleed_mm": spec.bleed,
        "safe_mm": spec.safe,
        "fold_mm": spec.fold,
        "dpi_target": spec.dpi_target,
        "dpi_min": spec.dpi_min,
        "gutter_mm": spec.gutter,
        "margins": {"top": m.top, "bottom": m.bottom, "outer": m.outer, "inner": m.inner},
        "columns": spec.columns,
        "rows": spec.rows,
    }


def _cover(book: Book) -> dict:
    """La foto de la cubierta, encuadrada para una página derecha entera con su sangrado."""
    spec, trip, photo_id = book.spec, book.inp.story["trip"], book.inp.story["cover"]
    w, h = spec.width + 2 * spec.bleed, spec.height + 2 * spec.bleed
    crop = book.photos.manual_crop(
        photo_id, (spec.width - spec.bleed, -spec.bleed, w, h), book.crops.get(photo_id, w / h)
    )
    return {
        "photo_id": photo_id,
        "image": image_doc(book.inp.assets[photo_id]),
        "crop": crop_doc(crop),
        "quad": quad_doc(crop),
        "dpi": round(book.crops.dpi(photo_id, crop, w, h), 1),
        "kept": round(crop.kept, 4),
        "title": trip["title"],
        "subtitle": trip.get("dates"),
    }


def _stats(book: Book, spreads_removed: int) -> dict:
    photos = book.placed()
    return {
        "photos": len(photos),
        "reserves_used": len(book.reserves_used),
        "skipped": len(book.skipped),
        "skipped_ids": book.skipped,
        "kept_mean": round(sum(e["kept"] for e in photos) / max(1, len(photos)), 4),
        "dpi_min": min((e["dpi"] for e in photos), default=0.0),
        "low_dpi": sum(e["dpi"] < book.spec.dpi_min for e in photos),
        "faces_cut": sum(any(map(cuts_faces, e["warnings"])) for e in photos),
        "faces_in_fold": sum(any(map(in_fold, e["warnings"])) for e in photos),
        "cost": round(sum(s["cost"] for s in book.spreads), 2),
        "spreads_removed": spreads_removed,
        "crop_cache": {"hits": book.crops.hits, "misses": book.crops.misses},
    }


def _photo_warnings(book: Book) -> list[str]:
    n, out = len(book.skipped), []
    if n:
        what = "1 foto elegida no cabe en su pliego" if n == 1 else f"{n} fotos elegidas no caben en sus pliegos"
        out.append(f"{what}: {id_list(book.skipped)}")
    return out + [
        f"Pág. {e['pages'][0]} · {e['photo_id']}: {w}" for e in book.placed() for w in e["warnings"] if not is_minor(w)
    ]
