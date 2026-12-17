"""Movimiento real de una Live Photo.

Flujo óptico denso entre fotogramas; el movimiento de la cámara (pulso, giro leve) se
modela con una afín ajustada por RANSAC y se descuenta. Lo que queda es movimiento de
la escena (gente, olas, coches), que es lo que hace bonito un plano en movimiento.
"""

from __future__ import annotations

import subprocess

import cv2
import numpy as np

from resumen.core.tools import tool

MOTION_VERSION = "m2"
_SIZE = 160
_STEP = 4


class ClipError(RuntimeError):
    """El clip no se puede decodificar."""


def _residual_motion(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    m = _SIZE // 10
    ys, xs = np.mgrid[m : _SIZE - m : _STEP, m : _SIZE - m : _STEP]
    src = np.stack([xs.ravel(), ys.ravel()], 1).astype(np.float32)
    dst = src + flow[ys.ravel(), xs.ravel()]
    M, _ = cv2.estimateAffine2D(src, dst, ransacReprojThreshold=0.5)
    if M is None:
        return 0.0, 0.0, 0.0
    pred = src @ M[:, :2].T + M[:, 2]
    res = np.linalg.norm(dst - pred, axis=1)
    camera = float(np.linalg.norm(flow[ys.ravel(), xs.ravel()] - (dst - pred), axis=1).mean())
    return float(res.mean()) / _SIZE, float((res > 1.0).mean()), camera / _SIZE


def live_motion(video_path: str, fps: int = 10) -> dict:
    cmd = [
        tool("ffmpeg"),
        "-v",
        "error",
        "-nostdin",  # varios a la vez dejarían la terminal sin eco
        "-i",
        video_path,
        "-vf",
        f"fps={fps},scale={_SIZE}:{_SIZE},format=gray",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True)
    raw = res.stdout
    n = len(raw) // (_SIZE * _SIZE)
    if res.returncode != 0 and n < 2:  # con un clip dañado a medias valen los fotogramas que haya
        raise ClipError(f"No se puede leer {video_path}: {res.stderr.decode('utf-8', 'replace')[-300:]}")
    if n < 2:
        return {"motion": 0.0, "moving_area": 0.0, "shake": 0.0, "curve": [], "frames": n}
    frames = np.frombuffer(raw[: n * _SIZE * _SIZE], np.uint8).reshape(n, _SIZE, _SIZE)
    curve, areas, shakes = [], [], []
    for a, b in zip(frames, frames[1:]):
        r, area, cam = _residual_motion(a, b)
        curve.append(round(r, 5))
        areas.append(area)
        shakes.append(cam)
    return {
        "motion": round(float(np.mean(curve)), 5),
        "motion_p75": round(float(np.percentile(curve, 75)), 5),
        "moving_area": round(float(np.mean(areas)), 4),
        "shake": round(float(np.mean(shakes)), 5),
        "curve": curve,
        "frames": n,
    }
