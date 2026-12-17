"""Features baratas por imagen: calidad técnica, hash perceptual y caras (YuNet).

Se ejecutan en procesos aparte; cada proceso crea su detector una sola vez.
"""

from __future__ import annotations

import cv2
import imagehash
import numpy as np
from PIL import Image

from resumen.core.images import read_image

QUALITY_VERSION = "q3"
FACES_VERSION = "yunet-2023mar-1"

_detector = None


def init_worker(yunet_path: str, score_threshold: float) -> None:
    global _detector
    cv2.setNumThreads(1)
    _detector = new_detector(yunet_path, score_threshold)


def new_detector(yunet_path: str, score_threshold: float) -> cv2.FaceDetectorYN:
    """El modelo se pasa ya leído: en Windows, OpenCV no abre rutas con acentos."""
    model = np.fromfile(yunet_path, np.uint8)
    return cv2.FaceDetectorYN.create("onnx", model, np.empty(0, np.uint8), (320, 320), score_threshold, 0.3, 100)


def crete_blur(g: np.ndarray) -> float:
    """Métrica de re-blur de Crété-Roffet (2007): 0 = nítida, 1 = muy borrosa.

    Mide cuánto cambian los bordes al volver a desenfocar; no depende de cuánta
    textura tenga la escena (un cielo liso no la hace «borrosa»).
    """
    f = g.astype(np.float32)
    k = np.ones((1, 9), np.float32) / 9
    out = []
    for axis_k in (k, k.T):
        b = cv2.filter2D(f, -1, axis_k)
        ax = 1 if axis_k.shape[0] == 1 else 0
        d_f = np.abs(np.diff(f, axis=ax))
        d_b = np.abs(np.diff(b, axis=ax))
        s_f = d_f.sum()
        s_v = np.maximum(0, d_f - d_b).sum()
        out.append((s_f - s_v) / s_f if s_f > 0 else 1.0)
    return float(max(out))


def quality_features(img: np.ndarray, thumb_path: str) -> dict:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    s = 1024 / max(h, w)
    g = cv2.resize(gray, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    lap = cv2.Laplacian(g, cv2.CV_64F)
    # Nitidez por teselas: una foto con fondo desenfocado y sujeto nítido no es «borrosa»
    th, tw = g.shape[0] // 6, g.shape[1] // 6
    tiles = [lap[i * th : (i + 1) * th, j * tw : (j + 1) * tw].var() for i in range(6) for j in range(6)]
    # Crété por teselas con textura: la zona más nítida manda (sujeto enfocado, fondo bokeh)
    crete_tiles = [
        crete_blur(g[i * th : (i + 1) * th, j * tw : (j + 1) * tw])
        for i in range(6)
        for j in range(6)
        if g[i * th : (i + 1) * th, j * tw : (j + 1) * tw].std() > 12
    ]
    small = cv2.resize(img, (256, 256), interpolation=cv2.INTER_AREA).astype(np.float32)
    b, gch, r = small[..., 0], small[..., 1], small[..., 2]
    rg, yb = r - gch, 0.5 * (r + gch) - b
    colorfulness = float(np.hypot(rg.std(), yb.std()) + 0.3 * np.hypot(rg.mean(), yb.mean())) / 255
    gn = g.astype(np.float32) / 255
    with Image.open(thumb_path) as t:
        phash = str(imagehash.phash(t))
    return {
        "sharpness": float(lap.var()),
        "sharpness_tile": float(np.percentile(tiles, 90)),
        "blur_crete": crete_blur(g),
        "blur_crete_best": float(np.percentile(crete_tiles, 10)) if crete_tiles else 1.0,
        "brightness": float(gn.mean()),
        "contrast": float(gn.std()),
        "dark_frac": float((gn < 0.05).mean()),
        "bright_frac": float((gn > 0.96).mean()),
        "colorfulness": colorfulness,
        "phash": phash,
    }


def detect_faces(img: np.ndarray, detector: cv2.FaceDetectorYN | None = None) -> list[list[float]]:
    """Caras como [x, y, w, h, score] normalizados a 0–1 (`detector`: por defecto, el del proceso)."""
    detector = detector or _detector
    h, w = img.shape[:2]
    s = min(1.0, 1280 / max(h, w))
    small = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img
    sh, sw = small.shape[:2]
    detector.setInputSize((sw, sh))
    _, faces = detector.detect(small)
    out = []
    for f in faces if faces is not None else []:
        x, y, fw, fh = (float(v) for v in f[:4])
        x, y = max(0.0, x), max(0.0, y)
        out.append([round(x / sw, 4), round(y / sh, 4), round(fw / sw, 4), round(fh / sh, 4), round(float(f[-1]), 3)])
    return out


def analyze_image(work_path: str, thumb_path: str, need_quality: bool, need_faces: bool) -> dict:
    img = read_image(work_path)
    if img is None:
        raise RuntimeError(f"No se pudo leer {work_path}")
    out: dict = {}
    if need_quality:
        out["quality"] = quality_features(img, thumb_path)
    if need_faces:
        out["faces"] = detect_faces(img)
    return out
