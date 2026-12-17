"""Cada foto a su tamaño de impresión, en paralelo y con caché."""

from __future__ import annotations

import hashlib
import json
import math
import os
from concurrent.futures import as_completed
from pathlib import Path

import pillow_heif
from PIL import Image, ImageFilter, ImageOps

from resumen.album.geometry.framing import homography, quad_bounds, quad_px
from resumen.album.geometry.units import MM_PER_INCH
from resumen.core.parallel import process_pool
from resumen.core.paths import absolute, file_key
from resumen.core.progress import Reporter
from resumen.photos.ingest.derive import to_srgb

from .errors import RenderError

PRINT_VERSION = 1  # subir si cambia el tratamiento de las fotos


def print_size(
    rect_mm: tuple[float, float], crop: tuple[float, float, float, float], image: tuple[int, int], dpi: int, quad=None
) -> tuple[int, int]:
    """Píxeles de salida: los del hueco a `dpi`, o los que tenga el recorte si son menos."""
    want = (rect_mm[0] / MM_PER_INCH * dpi, rect_mm[1] / MM_PER_INCH * dpi)
    have = quad_px(quad, *image) if quad else (crop[2] * image[0], crop[3] * image[1])
    k = min(1.0, have[0] / want[0], have[1] / want[1])
    return max(1, round(want[0] * k)), max(1, round(want[1] * k))


def photo_job(
    original: str,
    image: tuple[int, int],
    crop: tuple[float, float, float, float],
    rect_mm: tuple[float, float],
    dpi: int,
    rcfg: dict,
    quad=None,
) -> dict:
    """Todo lo que determina el JPEG de una foto; su hash da nombre al fichero."""
    src = absolute(original)
    if not src.is_file():
        raise RenderError(f"No encuentro la foto original {original}. Vuelve a crear el álbum si la has movido")
    job = {
        "v": PRINT_VERSION,
        "key": file_key(src),
        "image": list(image),
        "crop": [round(v, 6) for v in crop],
        "size": list(print_size(rect_mm, crop, image, dpi, quad)),
        "quality": int(rcfg["jpeg_quality"]),
        "subsampling": int(rcfg["jpeg_subsampling"]),
        "sharpen": dict(rcfg["sharpen"]),
    }
    if quad:
        job["quad"] = [[round(v, 6) for v in p] for p in quad]
    name = hashlib.sha1(json.dumps(job, sort_keys=True).encode()).hexdigest()[:20]
    return {**job, "src": str(src), "name": f"{name}.jpg"}


def warp(im: Image.Image, quad, size: tuple[int, int]) -> Image.Image:
    """La parte de la foto que cubre el cuadrilátero, enderezada a `size` píxeles.

    Se transforma al doble de tamaño y se reduce: la interpolación de PIL al transformar no
    filtra, y sin eso las líneas finas saldrían dentadas.
    """
    w, h = im.size
    info = dict(im.info)
    x, y, bw, bh = quad_bounds(quad)
    box = (
        max(0, math.floor(x * w) - 4),
        max(0, math.floor(y * h) - 4),
        min(w, math.ceil((x + bw) * w) + 4),
        min(h, math.ceil((y + bh) * h) + 4),
    )
    pw, ph = quad_px(quad, w, h)
    k = min(1.0, 2 * max(size[0] / pw, size[1] / ph))  # px de trabajo por px de la foto
    small = (max(1, round((box[2] - box[0]) * k)), max(1, round((box[3] - box[1]) * k)))
    im = im.resize(small, Image.Resampling.LANCZOS, box=box) if k < 1 else im.crop(box)
    kx, ky = small[0] / (box[2] - box[0]), small[1] / (box[3] - box[1])
    big = (2 * size[0], 2 * size[1])
    m = homography([((px * w - box[0]) * kx, (py * h - box[1]) * ky) for px, py in quad])  # hueco 0–1 → px
    m = m / [big[0], big[1], 1.0]  # px de salida → px
    out = im.transform(big, Image.Transform.PERSPECTIVE, m.ravel()[:8].tolist(), Image.Resampling.BICUBIC)
    out = out.resize(size, Image.Resampling.LANCZOS)
    out.info.update(info)
    return out


def make_photo(job: dict, out_dir: str) -> str:
    """Un JPEG de imprenta (en un proceso aparte). Devuelve su nombre."""
    out = Path(out_dir) / job["name"]
    with Image.open(job["src"]) as im:
        im = ImageOps.exif_transpose(im)
        if im.size != tuple(job["image"]):
            raise RenderError(f"{Path(job['src']).name} ha cambiado desde que se analizó: vuelve a crear el álbum")
        w, h = im.size
        x, y, cw, ch = job["crop"]
        box = (max(0.0, x * w), max(0.0, y * h), min(float(w), (x + cw) * w), min(float(h), (y + ch) * h))
        size = tuple(job["size"])
        quad = job.get("quad")
        shrunk = size[0] < 0.98 * (quad_px(quad, w, h)[0] if quad else box[2] - box[0])
        if im.mode not in ("RGB", "RGBA", "L"):
            im = im.convert("RGB")
        # (el perfil va en im.info)
        im = to_srgb(warp(im, quad, size) if quad else im.resize(size, Image.Resampling.LANCZOS, box=box))
    s = job["sharpen"]
    if shrunk and s.get("percent"):  # solo compensa la reducción: sin ella, no hace falta
        im = im.filter(ImageFilter.UnsharpMask(radius=s["radius"], percent=s["percent"], threshold=s["threshold"]))
    tmp = out.with_suffix(f".{os.getpid()}.tmp")
    im.save(tmp, "JPEG", quality=job["quality"], subsampling=job["subsampling"], optimize=True)
    tmp.replace(out)
    return job["name"]


def _init_worker() -> None:
    pillow_heif.register_heif_opener()


def make_photos(jobs: list[dict], out_dir: Path, workers: int, rep: Reporter) -> int:
    """Genera las que falten; devuelve cuántas eran nuevas."""
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = {j["name"]: j for j in jobs if not (out_dir / j["name"]).exists()}
    if not todo:
        return 0
    with process_pool(min(workers, len(todo)), initializer=_init_worker) as pool:
        futures = [pool.submit(make_photo, j, str(out_dir)) for j in todo.values()]
        try:
            for f in rep.track(as_completed(futures), len(futures), "Fotos a resolución de imprenta"):
                f.result()
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return len(todo)
