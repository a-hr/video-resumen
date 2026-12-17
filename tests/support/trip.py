"""Un viaje inventado que recorre la app entera sin red, sin exiftool y sin descargar modelos.

Las fotos son dibujos con su EXIF (fecha y GPS de dos monumentos públicos). Lo caro del análisis
(calidad, caras y CLIP) se deja hecho en la caché, así que el resto del código es el de verdad.
"""

from __future__ import annotations

import colorsys
import math
import struct
import subprocess
import unicodedata
import wave
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import ExifTags, Image, ImageDraw

from resumen.core import paths
from resumen.core.cache import FeatureCache
from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.progress import Reporter
from resumen.core.tools import tool

# Con espacio, coma y la eñe descompuesta, como la guarda macOS
NAME = unicodedata.normalize("NFD", "Puente de otoño, 1")
TOLEDO, SEGOVIA = (39.8571, -4.0236), (40.9480, -4.1178)
START = datetime(2031, 10, 11, 10, 0)
N_PHOTOS, N_TOLEDO = 18, 13
EXIF, GPS = ExifTags.IFD.Exif, ExifTags.IFD.GPSInfo
DIM = 512  # la de CLIP ViT-B/32


@dataclass
class Trip:
    """Un viaje ya preparado, con su propia copia de la caché."""

    name: str
    folder: Path
    cache: Path
    live: str | None  # la única Live Photo (None sin ffmpeg)
    song: str | None  # una canción de music/ (None sin ffmpeg)


def has_ffmpeg() -> bool:
    try:
        return bool(tool("ffmpeg") and tool("ffprobe"))
    except UserError:
        return False


# --- fotos -------------------------------------------------------------------------------


def make_photos(folder: Path) -> None:
    folder.mkdir(parents=True)
    for k in range(N_PHOTOS):
        day, place, n = (0, TOLEDO, k) if k < N_TOLEDO else (1, SEGOVIA, k - N_TOLEDO)
        taken = START + timedelta(days=day, minutes=25 * n)
        size = (1500, 2000) if k % 3 else (2000, 1500)
        exif = _exif(taken, place[0] + 0.0004 * n, place[1])
        _drawing(k, size).save(folder / f"IMG_{k + 1:04d}.JPG", quality=88, exif=exif)


def _drawing(k: int, size: tuple[int, int]) -> Image.Image:
    sky, ground, sun = (
        tuple(int(255 * c) for c in colorsys.hsv_to_rgb((k / N_PHOTOS + shift) % 1, 0.5, value))
        for shift, value in ((0, 0.85), (0.4, 0.45), (0.15, 0.95))
    )
    im = Image.new("RGB", size, sky)
    d, (w, h) = ImageDraw.Draw(im), size
    d.rectangle((0, h * 0.62, w, h), fill=ground)
    cx, r = w * (0.2 + 0.6 * ((k * 7) % N_PHOTOS) / N_PHOTOS), w / 9
    d.ellipse((cx - r, h * 0.3 - r, cx + r, h * 0.3 + r), fill=sun)
    return im


def _exif(taken: datetime, lat: float, lon: float) -> Image.Exif:
    def dms(deg: float) -> tuple[float, float, float]:
        minutes = 60 * (abs(deg) % 1)
        return int(abs(deg)), int(minutes), round(60 * (minutes % 1), 3)

    exif = Image.Exif()
    exif[ExifTags.Base.Make], exif[ExifTags.Base.Model] = "Inventada", "Modelo 1"
    exif.get_ifd(EXIF)[ExifTags.Base.DateTimeOriginal] = f"{taken:%Y:%m:%d %H:%M:%S}"
    exif.get_ifd(EXIF)[ExifTags.Base.OffsetTimeOriginal] = "+02:00"
    tags = {1: "N" if lat >= 0 else "S", 2: dms(lat), 3: "E" if lon >= 0 else "W", 4: dms(lon)}
    exif.get_ifd(GPS).update(tags)
    return exif


def read_exif(files: list[Path], *_) -> dict[Path, dict]:
    """Lo que daría exiftool de estas fotos, leído con Pillow."""

    def degrees(dms, ref: str) -> float:
        return (float(dms[0]) + float(dms[1]) / 60 + float(dms[2]) / 3600) * (-1 if ref in "SW" else 1)

    out = {}
    for f in files:
        if f.suffix != ".JPG":
            continue
        with Image.open(f) as im:
            exif = im.getexif()
        taken, gps = exif.get_ifd(EXIF), exif.get_ifd(GPS)
        out[f] = {
            "FileType": "JPEG",
            "Make": exif[ExifTags.Base.Make],
            "Model": exif[ExifTags.Base.Model],
            "DateTimeOriginal": taken[ExifTags.Base.DateTimeOriginal],
            "OffsetTimeOriginal": taken[ExifTags.Base.OffsetTimeOriginal],
            "GPSLatitude": degrees(gps[2], gps[1]),
            "GPSLongitude": degrees(gps[4], gps[3]),
        }
    return out


def make_clip(photo: Path) -> None:
    """Convierte una foto en Live Photo: un clip con su mismo nombre."""
    source = "testsrc2=size=360x480:rate=30:duration=2.5"
    cmd = [tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", source, "-pix_fmt", "yuv420p"]
    subprocess.run([*cmd, str(photo.with_suffix(".MOV"))], check=True)


def make_song(path: Path, seconds: float = 40, bpm: float = 120, rate: int = 22050) -> None:
    """Un bombo a tempo fijo, más fuerte cada cuatro golpes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.arange(int(seconds * rate)) / rate
    beat = 60 / bpm
    since, strong = t % beat, (t // beat).astype(int) % 4 == 0
    y = np.sin(2 * math.pi * 110 * since) * np.exp(-12 * since) * np.where(strong, 0.9, 0.5)
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", ""))
        f.writeframes(struct.pack(f"<{len(y)}h", *(y * 32000).astype(int).tolist()))


# --- análisis ya hecho -------------------------------------------------------------------


def _unit(v: np.ndarray) -> np.ndarray:
    return (v / np.linalg.norm(v, axis=-1, keepdims=True)).astype(np.float32)


def fill_cache(assets: list[dict]) -> None:
    """Lo que habrían calculado YuNet, el movimiento y CLIP: a cada foto, una escena y un fondo propio."""
    from resumen.photos.analyze.clip import clip_version, text_embeddings
    from resumen.photos.analyze.image_features import FACES_VERSION, QUALITY_VERSION
    from resumen.photos.analyze.motion import MOTION_VERSION

    cfg, cache, rng = load_config(), FeatureCache(), np.random.default_rng(7)
    acfg = cfg["analysis"]

    class FakeClip:
        def embed_texts(self, texts: list[str]) -> np.ndarray:
            return _unit(rng.normal(size=(len(texts), DIM)))

    texts = {
        k: text_embeddings(list(v.values()) if isinstance(v, dict) else v, acfg, cache, FakeClip)
        for k, v in cfg["prompts"].items()
    }
    scenes = list(cfg["prompts"]["scene"])
    for k, a in enumerate(assets):
        people = k % 4 == 2
        scene = ("group" if k % 8 == 2 else "portrait") if people else ("landscape", "city", "detail")[k % 3]
        base = texts["scene"][scenes.index(scene)] + 0.6 * texts["photo"][k % len(texts["photo"])]
        noise = _unit(rng.normal(size=DIM))
        cache.put_array(a["key"], "clip", clip_version(acfg), _unit(base + 0.9 * noise))
        cache.put(a["key"], "faces", FACES_VERSION, [[0.4, 0.3, 0.12, 0.09, 0.9]] if people else [])
        cache.put(a["key"], "quality", QUALITY_VERSION, _quality(k, rng))
        if a["video"]:
            motion = {"motion": 0.008, "curve": [0.002, 0.004, 0.01, 0.012, 0.01, 0.006] * 4}
            cache.put(a["video_key"], "motion", MOTION_VERSION, motion)
    paths.MODELS.mkdir(parents=True, exist_ok=True)
    np.savez(paths.MODELS / "laion_aesthetic_b32.npz", w=rng.normal(size=DIM), b=np.array([5.0]))


def _quality(k: int, rng: np.random.Generator) -> dict:
    blur = round(0.2 + 0.003 * ((k * 5) % N_PHOTOS), 4)
    return {
        "sharpness": 900.0,
        "sharpness_tile": 2500.0,
        "blur_crete": blur + 0.05,
        "blur_crete_best": blur,
        "brightness": 0.47,
        "contrast": 0.22,
        "dark_frac": 0.02,
        "bright_frac": 0.01,
        "colorfulness": 0.15,
        "phash": f"{int(rng.integers(0, 2**63)):016x}",
    }


# --- el viaje entero ---------------------------------------------------------------------


def use_folders(mp, root: Path, originals: Path) -> None:
    """Que la app use estas rutas: las fotos y sus derivados, de `originals`; lo que cambia, de `root`."""
    mp.setattr(paths, "SAMPLES", originals / "samples")
    mp.setattr(paths, "MUSIC", originals / "music")
    mp.setattr(paths, "DERIVED", originals / "derived")
    mp.setattr(paths, "MODELS", originals / "models")
    mp.setattr(paths, "GEO", originals / "geo")
    mp.setattr(paths, "CACHE", root / "cache")
    mp.setattr(paths, "OUTPUT", root / "output")
    mp.setattr("resumen.photos.ingest.pipeline.read_exif", read_exif)
    # Un libro a la medida de tan pocas fotos: dos capítulos, y páginas con más de una
    mp.setitem(load_config()["album"]["pages"], "min", 14)
    mp.setitem(load_config()["album"]["structure"], "min_chapter_photos", 4)


def build(root: Path) -> None:
    """Ingesta, análisis, selección y álbum, en `root` y con el código de la app."""
    from resumen.album.service import rebuild
    from resumen.photos.analyze.pipeline import run_analyze
    from resumen.photos.ingest.pipeline import run_ingest
    from resumen.photos.select.pipeline import run_select

    folder, rep = paths.SAMPLES / NAME, Reporter()
    make_photos(folder)
    if has_ffmpeg():
        make_clip(folder / "IMG_0004.JPG")
        make_song(paths.MUSIC / "Bombo.wav")
    fill_cache(run_ingest(folder, rep)["assets"])
    run_analyze(folder, rep)
    run_select(folder, None, rep)
    rebuild(folder, rep)
