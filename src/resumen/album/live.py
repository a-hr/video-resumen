"""Fotogramas de las Live Photos en el álbum: otro instante, o una secuencia de cuatro.

Los elige el usuario en la web; la maqueta nunca los pone sola: en un viaje real, el movimiento
medido casi siempre era de la cámara (el barrido al guardar el móvil), y las fotos movidas no
tenían ningún fotograma más nítido que las salvara.

Un fotograma es un JPG sRGB a la resolución del clip (≈1308×1744) en `.cache/derived/`: para
el resto del álbum, una foto más. Se imprime bien hasta ≈15 cm de ancho.
"""

from __future__ import annotations

import subprocess
import threading
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from resumen.album.crop.solve import best_crop
from resumen.album.geometry.units import MM_PER_INCH
from resumen.core import paths
from resumen.core.cache import FeatureCache
from resumen.core.color import clip_color, color_filter
from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.files import atomic_path
from resumen.core.images import read_image
from resumen.core.paths import absolute, rel
from resumen.core.tools import tool
from resumen.photos.analyze.image_features import FACES_VERSION, detect_faces, new_detector
from resumen.photos.analyze.models import model_path

from .features import IMAGE_VERSION, image_features
from .models import image_doc

SEQUENCE = 4  # dos por dos, con la medianil del libro
SMALL = 512  # lado largo de las miniaturas
END_MARGIN = 0.08  # s: el último fotograma puede no existir

_lock = threading.Lock()
_detector: Any = None


class FrameError(UserError):
    """No se puede sacar ese fotograma."""


def clamp_time(asset: Mapping[str, Any], t: float) -> float:
    return round(min(max(0.0, float(t)), max(0.0, float(asset["live"]["duration"]) - END_MARGIN)), 3)


def frame_file(asset: Mapping[str, Any], t: float, small: bool = False) -> Path:
    """JPG del instante `t` del clip (lo extrae si falta)."""
    t = clamp_time(asset, t)
    out = paths.DERIVED / f"{asset['video_key']}_{'s' if small else 'f'}{round(t * 1000):05d}.jpg"
    if out.exists():
        return out
    lv = asset["live"]
    # Miniatura: se reduce antes de convertir el color, que es lo que cuesta
    size = f"scale={SMALL}:{SMALL}:force_original_aspect_ratio=decrease:flags=area," if small else ""
    src = absolute(asset["video"])
    if not src.is_file():
        raise FrameError(f"No encuentro el vídeo de la Live Photo {asset['id']}")
    cmd = [tool("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1"]
    cmd += ["-vf", f"{size}{color_filter(clip_color(lv))},format=rgb24", "-c:v", "ppm", "-f", "image2pipe", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    if not raw:
        raise FrameError(f"No se puede leer ese instante de la Live Photo {asset['id']}")
    with atomic_path(out) as tmp:
        Image.open(BytesIO(raw)).save(tmp, "JPEG", quality=85 if small else 95, subsampling=2 if small else 0)
    return out


def frame_asset(asset: Mapping[str, Any], t: float) -> dict[str, Any]:
    """La foto con ese fotograma en lugar de la imagen fija."""
    full, small = frame_file(asset, t), frame_file(asset, t, small=True)
    with Image.open(full) as im:
        w, h = im.size
    return {**asset, "image": rel(full), "work": rel(full), "thumb": rel(small), "width": w, "height": h}


def frame_features(asset: Mapping[str, Any], t: float, cache: FeatureCache | None = None) -> dict[str, Any]:
    """Caras, saliencia y paleta del fotograma, como las de una foto (cacheadas)."""
    global _detector
    cache = cache or FeatureCache()
    key, version = f"{asset['video_key']}:{round(clamp_time(asset, t) * 1000)}", f"{FACES_VERSION}+{IMAGE_VERSION}"
    if hit := cache.get(key, "album_frame", version):
        return hit[0]
    path = frame_file(asset, t)
    with _lock:  # el detector no admite dos hilos a la vez
        if _detector is None:
            _detector = new_detector(str(model_path("yunet")), load_config()["analysis"]["face_score_threshold"])
        faces = detect_faces(read_image(path), _detector)
    out = {"faces": faces, **image_features(str(frame_file(asset, t, small=True)))}
    cache.put(key, "album_frame", version, out)
    return out


def use_frames(
    frames: Mapping[str, list[float]], assets: list[dict], analysis: dict, feats: dict
) -> tuple[list[dict], dict, dict, dict[str, float]]:
    """(fotos, análisis, features, {foto: instante}) con los fotogramas sueltos que eligió el usuario."""
    picked = {a["id"]: frames[a["id"]][0] for a in assets if a.get("video") and len(frames.get(a["id"]) or ()) == 1}
    if not picked:
        return assets, analysis, feats, {}
    cache = FeatureCache()
    by_id = {a["id"]: a for a in assets}
    got = {i: frame_features(by_id[i], t, cache) for i, t in picked.items()}
    analysis = {
        **analysis,
        "features": {
            **analysis["features"],
            **{i: {**analysis["features"].get(i, {}), "faces": f["faces"]} for i, f in got.items()},
        },
    }
    feats = {
        **feats,
        "features": {
            **feats["features"],
            **{
                i: {**feats["features"].get(i, {}), "saliency": f["saliency"], "palette": f["palette"]}
                for i, f in got.items()
            },
        },
    }
    return [frame_asset(a, picked[a["id"]]) if a["id"] in picked else a for a in assets], analysis, feats, picked


# --- secuencias ----------------------------------------------------------------------------


def split_rect(rect, gutter: float, trim) -> list[tuple[float, float, float, float]]:
    """Un hueco partido en 2 × 2 con la medianil del libro, en orden de lectura.

    Las cuatro partes son iguales **dentro del corte** (`trim`): si la foto va a sangre, las de
    fuera son algo mayores, lo que se llevará la guillotina.
    """

    def halves(a: float, size: float, lo: float, hi: float) -> tuple[tuple[float, float], tuple[float, float]]:
        mid = (max(a, lo) + min(a + size, hi)) / 2
        return (a, mid - gutter / 2 - a), (mid + gutter / 2, a + size - mid - gutter / 2)

    xs = halves(rect[0], rect[2], trim[0], trim[0] + trim[2])
    ys = halves(rect[1], rect[3], trim[1], trim[1] + trim[3])
    return [(x, y, w, h) for y, h in ys for x, w in xs]


def sequence_frames(
    asset: Mapping[str, Any], times: list[float], rect, gutter: float, trim, crop_cfg: Mapping[str, Any] | None
) -> list[dict]:
    """Los fotogramas de una secuencia colocados en el hueco de su foto (`LiveFrame` del contrato)."""
    cache = FeatureCache()
    with ThreadPoolExecutor(SEQUENCE) as pool:
        shots = list(pool.map(lambda t: frame_asset(asset, t), times))
    out = []
    for t, shot, r in zip(times, shots, split_rect(rect, gutter, trim)):
        f = frame_features(asset, t, cache)
        crop = best_crop(shot["width"], shot["height"], f["faces"], f["saliency"], r[2] / r[3], cfg=crop_cfg)
        dpi = min(crop.rect[2] * shot["width"] / r[2], crop.rect[3] * shot["height"] / r[3]) * MM_PER_INCH
        out.append(
            {
                "t": clamp_time(asset, t),
                "rect": tuple(round(v, 3) for v in r),
                "image": image_doc(shot),
                "crop": tuple(round(v, 5) for v in crop.rect),
                "dpi": round(dpi, 1),
                "faces_cut": crop.faces_cut,
            }
        )
    return out


# --- para elegir -----------------------------------------------------------------------------


def strip_times(live: Mapping[str, Any], duration: float, count: int) -> list[float]:
    """`count` instantes repartidos por el clip: en cada tramo, el fotograma más nítido."""
    sharp, fps = live.get("sharpness") or [], float(live.get("fps") or 10)
    end = max(0.0, duration - END_MARGIN)
    n = min(len(sharp), int(end * fps) + 1)
    if n <= count:
        return [round(k / fps, 3) for k in range(n)]
    cuts = [round(k * n / count) for k in range(count + 1)]
    return [round(max(range(a, b), key=lambda k: (sharp[k], -k)) / fps, 3) for a, b in zip(cuts, cuts[1:])]


def suggested(live: Mapping[str, Any], strip: list[float]) -> list[float]:
    """Cuatro de la tira para una secuencia: repartidos donde hay más movimiento."""
    if len(strip) <= SEQUENCE:
        return list(strip)
    want = live.get("sequence") or []
    if len(want) != SEQUENCE:
        want = [strip[round(k * (len(strip) - 1) / (SEQUENCE - 1))] for k in range(SEQUENCE)]
    out: list[float] = []
    for k, t in enumerate(want):  # sin repetir y dejando sitio a los que faltan
        free = [s for s in strip[: len(strip) - (SEQUENCE - 1 - k)] if not out or s > out[-1]]
        out.append(min(free, key=lambda s: abs(s - t)))
    return out
