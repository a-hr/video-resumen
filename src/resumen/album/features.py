"""Features que solo necesita el álbum (cacheadas por versión en FeatureCache):

- saliencia (residuo espectral): dónde está lo interesante, para recortar sin perderlo;
- paleta (k-means en Lab): tono y temperatura, para casar fotos enfrentadas;
- fotogramas de las Live Photos: la nitidez de cada uno y unos cuantos repartidos por el tramo
  con más movimiento, para proponer en la web cuáles elegir.

Salida: .cache/<carpeta>/album_features.json
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np

from resumen.core.cache import FeatureCache
from resumen.core.config import load_config
from resumen.core.images import read_image
from resumen.core.jsonio import read_json, write_json
from resumen.core.parallel import process_pool, workers
from resumen.core.paths import absolute, folder_cache
from resumen.core.progress import Reporter
from resumen.core.tools import tool

IMAGE_VERSION = "ai2"
LIVE_VERSION = "al1"
GRID = 16  # rejilla de saliencia guardada (GRID×GRID, suma 1)
_SAL_SIZE = 64  # el residuo espectral funciona a escala pequeña


def spectral_saliency(gray: np.ndarray) -> np.ndarray:
    """Mapa de saliencia (Hou y Zhang, 2007) normalizado a suma 1, del tamaño de `gray`.

    La FFT trata la imagen como periódica: sin relleno, el borde superior «choca» con el
    inferior y un cielo liso aparecía saliente. Se rellena en espejo un cuarto por lado y se
    recorta el centro.
    """
    h, w = gray.shape[:2]
    q = max(1, min(h, w) // 4)
    g = cv2.copyMakeBorder(gray.astype(np.float32), q, q, q, q, cv2.BORDER_REFLECT_101)
    f = np.fft.fft2(g)
    log_amp = np.log(np.abs(f) + 1e-6).astype(np.float32)
    residual = log_amp - cv2.blur(log_amp, (3, 3))
    sal = np.abs(np.fft.ifft2(np.exp(residual + 1j * np.angle(f)))) ** 2
    sal = cv2.GaussianBlur(sal.astype(np.float32), (0, 0), h / 20)[q : q + h, q : q + w]
    s = float(sal.sum())
    return sal / s if s > 0 else np.full_like(sal, 1 / sal.size)


def saliency_features(rgb: np.ndarray) -> dict:
    """Rejilla de saliencia, centro de masa y caja que contiene el 70 % de la masa (0–1)."""
    gray = cv2.cvtColor(cv2.resize(rgb, (_SAL_SIZE, _SAL_SIZE), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    sal = spectral_saliency(gray)
    grid = cv2.resize(sal, (GRID, GRID), interpolation=cv2.INTER_AREA)
    grid = grid / grid.sum()
    ys, xs = np.mgrid[0:GRID, 0:GRID]
    cx = float((grid * (xs + 0.5)).sum() / GRID)
    cy = float((grid * (ys + 0.5)).sum() / GRID)
    col, row = grid.sum(0), grid.sum(1)

    def span(p: np.ndarray, mass: float = 0.7) -> tuple[float, float]:
        c = np.cumsum(p)
        lo = int(np.searchsorted(c, (1 - mass) / 2))
        hi = int(np.searchsorted(c, 1 - (1 - mass) / 2))
        return lo / GRID, (min(hi, GRID - 1) + 1) / GRID

    x0, x1 = span(col)
    y0, y1 = span(row)
    return {
        "grid": [round(float(v), 5) for v in grid.ravel()],
        "center": [round(cx, 3), round(cy, 3)],
        "box": [round(x0, 3), round(y0, 3), round(x1 - x0, 3), round(y1 - y0, 3)],
        # concentrada (sujeto claro) ↔ repartida (paisaje, textura)
        "peak": round(float(grid.max() * GRID * GRID), 2),
    }


def palette_features(rgb: np.ndarray, k: int = 5) -> dict:
    small = cv2.resize(rgb, (64, 64), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small.astype(np.float32) / 255, cv2.COLOR_RGB2LAB).reshape(-1, 3)
    cv2.setRNGSeed(0)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5)
    _, labels, centers = cv2.kmeans(lab, k, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.ravel(), minlength=k) / len(labels)
    order = np.argsort(-counts)
    rgb_c = cv2.cvtColor(centers[order].reshape(1, -1, 3).astype(np.float32), cv2.COLOR_LAB2RGB)[0]
    colors = ["#" + "".join(f"{int(round(min(1, max(0, c)) * 255)):02x}" for c in col) for col in rgb_c]
    L, a, b = lab.mean(0)
    chroma = float(np.hypot(lab[:, 1], lab[:, 2]).mean())
    return {
        "colors": colors,
        "weights": [round(float(counts[i]), 3) for i in order],
        "lab": [round(float(L), 2), round(float(a), 2), round(float(b), 2)],
        "chroma": round(chroma, 2),
    }


def image_features(thumb_path: str) -> dict:
    bgr = read_image(thumb_path)
    if bgr is None:
        raise RuntimeError(f"No se pudo leer {thumb_path}")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    return {"saliency": saliency_features(rgb), "palette": palette_features(rgb)}


def _init_worker() -> None:
    cv2.setNumThreads(1)


def _laplacian_var(gray: np.ndarray) -> float:
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def live_frames(video_path: str, work_path: str, width: int, height: int, fps: int, size: int) -> dict:
    """Nitidez de cada fotograma del clip comparada con la de la foto fija a la misma escala."""
    s = size / max(width, height, 1)
    w, h = max(2, int(round(width * s / 2)) * 2), max(2, int(round(height * s / 2)) * 2)
    vf = f"fps={fps},scale={w}:{h}:flags=area,format=gray"
    cmd = [tool("ffmpeg"), "-v", "error", "-nostdin", "-i", video_path, "-vf", vf]
    cmd += ["-f", "rawvideo", "-pix_fmt", "gray", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (w * h)
    frames = np.frombuffer(raw[: n * w * h], np.uint8).reshape(n, h, w) if n else np.zeros((0, h, w), np.uint8)
    sharp = [_laplacian_var(f) for f in frames]
    still = read_image(work_path, cv2.IMREAD_GRAYSCALE)
    still_sharp = _laplacian_var(cv2.resize(still, (w, h), interpolation=cv2.INTER_AREA)) if still is not None else 0.0
    best = int(np.argmax(sharp)) if sharp else 0
    return {
        "fps": fps,
        "frames": n,
        "size": [w, h],
        "sharpness": [round(v, 1) for v in sharp],
        "best_t": round(best / fps, 3) if sharp else None,
        "best_sharpness": round(sharp[best], 1) if sharp else 0.0,
        "still_sharpness": round(still_sharp, 1),
    }


def sequence_times(curve: list[float], curve_hz: float, duration: float, k: int, window_s: float = 1.6) -> list[float]:
    """k instantes repartidos en la ventana del clip con más movimiento (para una secuencia)."""
    if not curve or duration <= 0:
        return []
    win = max(1, int(round(window_s * curve_hz)))
    c = np.asarray(curve, dtype=float)
    if len(c) <= win:
        start = 0
    else:
        sums = np.convolve(c, np.ones(win), mode="valid")
        start = int(np.argmax(sums))
    t0 = start / curve_hz
    t1 = min(duration - 0.05, t0 + window_s)
    if t1 <= t0:
        return [round(t0, 3)]
    return [round(t0 + (t1 - t0) * i / (k - 1), 3) for i in range(k)] if k > 1 else [round(t0, 3)]


class _Extractor:
    """Saca una clase de features de las fotos que no la tengan ya en la caché."""

    def __init__(self, extractor: str, version: str, rep: Reporter):
        self.cache, self.extractor, self.version, self.rep = FeatureCache(), extractor, version, rep

    def cached(self, keys: Iterable[str]) -> dict[str, dict]:
        hits = {k: self.cache.get(k, self.extractor, self.version) for k in keys}
        return {k: hit[0] for k, hit in hits.items() if hit}

    def collect(self, jobs: dict[Future, str], label: str) -> dict[str, dict]:
        """Resultados de los trabajos (futuro → clave), guardados según llegan."""
        out = {}
        for job in self.rep.track(as_completed(jobs), len(jobs), label):
            out[jobs[job]] = job.result()
            self.cache.put(jobs[job], self.extractor, self.version, out[jobs[job]])
        return out


def _images(assets: list[dict], fcfg: dict, rep: Reporter) -> dict[str, dict]:
    """Saliencia y paleta de cada foto, por su clave."""
    ex = _Extractor("album_image", IMAGE_VERSION, rep)
    out = ex.cached(a["key"] for a in assets)
    todo = [a for a in assets if a["key"] not in out]
    with rep.stage(f"Saliencia y paleta ({len(todo)} nuevas de {len(assets)})"):
        if todo:
            with process_pool(fcfg["workers"], initializer=_init_worker) as pool:
                jobs = {pool.submit(image_features, str(absolute(a["thumb"]))): a["key"] for a in todo}
                out |= ex.collect(jobs, "Saliencia y paleta")
    return out


def _clips(lives: list[dict], fcfg: dict, rep: Reporter) -> dict[str, dict]:
    """Nitidez por fotograma de cada Live Photo, por la clave de su vídeo."""
    ex = _Extractor("album_live", LIVE_VERSION, rep)
    out = ex.cached(a["video_key"] for a in lives)
    todo = [a for a in lives if a["video_key"] not in out]

    def frames(a: dict) -> dict:
        paths = str(absolute(a["video"])), str(absolute(a["work"]))
        size = a["live"]["width"], a["live"]["height"]
        return live_frames(*paths, *size, fcfg["live_frames_fps"], fcfg["live_frames_size"])

    with rep.stage(f"Fotogramas de Live Photos ({len(todo)} nuevas de {len(lives)})"):
        with ThreadPoolExecutor(workers(fcfg["live_workers"])) as pool:
            out |= ex.collect({pool.submit(frames, a): a["video_key"] for a in todo}, "Fotogramas")
    return out


def run_album_features(folder: Path | str, rep: Reporter) -> dict:
    cfg = load_config()
    fcfg, hz = cfg["album"]["features"], cfg["analysis"]["motion_fps"]
    fc = folder_cache(folder)
    # Cada edición del álbum pasa por aquí: si nada de lo que entra ha cambiado, vale lo que hay
    inputs = [[p.stat().st_mtime_ns, p.stat().st_size] for p in (fc / "assets.json", fc / "analysis.json")]
    used = [fcfg[k] for k in ("live_frames_fps", "live_frames_size", "sequence_frames")]
    made_from = [*inputs, IMAGE_VERSION, LIVE_VERSION, hz, *used]
    out_path = fc / "album_features.json"
    if out_path.exists() and (old := read_json(out_path)).get("made_from") == made_from:
        return old

    ingest = read_json(fc / "assets.json")
    assets, feats = ingest["assets"], read_json(fc / "analysis.json")["features"]
    lives = [a for a in assets if a.get("video")]
    images, clips = _images(assets, fcfg, rep), _clips(lives, fcfg, rep)
    out = {a["id"]: dict(images[a["key"]]) for a in assets}
    for a in lives:
        live = out[a["id"]]["live"] = dict(clips[a["video_key"]])
        # Secuencias: baratas, a partir de la curva de movimiento del análisis
        if m := feats.get(a["id"], {}).get("motion"):
            curve = m.get("curve", [])
            live["sequence"] = sequence_times(curve, hz, a["live"]["duration"], fcfg["sequence_frames"])
            live["motion"] = m["motion"]

    doc = {
        "folder": ingest["folder"],
        "features": out,
        "versions": {"image": IMAGE_VERSION, "live": LIVE_VERSION},
        "made_from": made_from,
    }
    write_json(out_path, doc)
    return doc
