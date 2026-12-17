"""Un segmento por plano: filtros de FFmpeg para foto (Ken Burns), foto sobre fondo
desenfocado y clip de Live Photo (con su conversión de color a BT.709).

Cada segmento se renderiza a un intermedio casi sin pérdida y se cachea por el hash de
lo que lo define: si al regenerar un plano no cambia, no se vuelve a renderizar.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image

from resumen.core.color import color_filter
from resumen.core.files import atomic_path
from resumen.core.paths import absolute
from resumen.core.tools import run_tool, tool

from .assets import rounded_mask, soft_shadow
from .ffmpeg import COLOR_TAGS

RENDER_VERSION = "r3"


def segment_spec(shot: dict, fmt: dict, pre: int, post: int, rcfg: dict) -> dict:
    """Todo lo que define el segmento (y nada más): su hash es la clave de caché."""
    return {
        "version": RENDER_VERSION,
        "media": shot["media"],
        "fit": shot["fit"],
        "kenburns": shot["kenburns"],
        "frames": shot["end_frame"] - shot["start_frame"],
        "pre": pre,
        "post": post,
        "width": fmt["width"],
        "height": fmt["height"],
        "fps": fmt["fps"],
        "prescale": rcfg["prescale"],
        "margin": rcfg["blur_pad_margin"],
        "crf": rcfg["intermediate_crf"],
    }


def spec_hash(spec: dict) -> str:
    return hashlib.sha1(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:16]


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


def fit_size(iw: int, ih: int, W: int, H: int, margin: float) -> tuple[int, int]:
    """Tamaño de la foto entera dentro del cuadro (para el fondo desenfocado)."""
    s = min(W * margin / iw, H * margin / ih)
    return _even(iw * s), _even(ih * s)


def eased(pre: int, frames: int) -> str:
    """Progreso 0→1 con ease-in-out según el fotograma de salida de zoompan (`on`)."""
    return f"((1-cos(PI*clip((on-{pre})/{max(1, frames - 1)},0,1)))/2)"


def zoompan_expr(kb: dict, pre: int, frames: int, total: int, out_w: int, out_h: int, fps: int) -> tuple[tuple, str]:
    """(R en coordenadas normalizadas, filtro zoompan) para una ventana pequeña dentro de R."""
    R = max(kb["start"], kb["end"], key=lambda r: r[2])

    def inside(r: tuple) -> tuple[float, float, float]:
        return (r[0] - R[0]) / R[2], (r[1] - R[1]) / R[3], r[2] / R[2]

    (sx, sy, sw), (ex, ey, ew) = inside(kb["start"]), inside(kb["end"])
    e = eased(pre, frames)
    zp = (
        f"zoompan=z='1/({sw:.6f}+({ew - sw:.6f})*{e})'"
        f":x='({sx:.6f}+({ex - sx:.6f})*{e})*iw':y='({sy:.6f}+({ey - sy:.6f})*{e})*ih'"
        f":d={total}:s={out_w}x{out_h}:fps={fps}"
    )
    return R, zp


def _crop(R: tuple) -> str:
    """Recorte relativo al tamaño REAL de entrada (los MOV de Live Photo traen «clean
    aperture» y se decodifican algo más pequeños que lo que anuncia ffprobe)."""
    x, y, w, h = R
    return (
        f"crop=w='min(iw*{w:.6f},iw)':h='min(ih*{h:.6f},ih)'"
        f":x='min(iw*{x:.6f},iw-out_w)':y='min(ih*{y:.6f},ih-out_h)':exact=1"
    )


def _background(W: int, H: int) -> str:
    """Fondo: la misma imagen llenando el cuadro, muy desenfocada y oscurecida."""
    w, h = _even(W / 10), _even(H / 10)
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=4,"
        f"eq=brightness=-0.14:saturation=1.2,scale={W}:{H}:flags=bicubic,format=gbrp"
    )


def still_input(image: Path, fps: int) -> list[str]:
    """Imagen fija como entrada que no se acaba."""
    return ["-loop", "1", "-framerate", str(fps), "-i", str(image)]


def _framed(fw: int, fh: int, W: int, total: int, fps: int) -> tuple[list[str], str]:
    """Foto encima con esquinas redondeadas y sombra suave: entradas 1 (máscara) y 2 (sombra).

    Espera [fgraw] y [bg] en el grafo y deja [v].
    """
    k = W / 1080
    r = max(6, round(0.025 * min(fw, fh)))
    pad, off = round(48 * k), round(12 * k)
    mask = rounded_mask(fw, fh, r)
    shadow = soft_shadow(fw, fh, r, pad, round(20 * k), 0.6)
    inputs = [arg for image in (mask, shadow) for arg in still_input(image, fps)]
    graph = (
        f"[1:v]format=gray,trim=end_frame={total},setpts=N/({fps}*TB)[m];"
        f"[fgraw]format=rgba[fgr];[fgr][m]alphamerge[fg];"
        f"[2:v]format=rgba,trim=end_frame={total},setpts=N/({fps}*TB)[sh];"
        f"[bg][sh]overlay=(W-w)/2:(H-h)/2+{off}:format=gbrp:shortest=1[bg2];"
        f"[bg2][fg]overlay=(W-w)/2:(H-h)/2:format=gbrp:shortest=1[v]"
    )
    return inputs, graph


def photo_graph(spec: dict) -> tuple[list[str], str]:
    """(entradas, grafo) de una foto con Ken Burns; el grafo acaba en [v]."""
    W, H, fps, scale = spec["width"], spec["height"], spec["fps"], spec["prescale"]
    pre, frames = spec["pre"], spec["frames"]
    total = pre + frames + spec["post"]
    path = absolute(spec["media"]["path"])
    if spec["fit"] == "cover":
        R, zoom = zoompan_expr(spec["kenburns"], pre, frames, total, W, H, fps)
        graph = f"[0:v]{_crop(R)},scale={W * scale}:{H * scale}:flags=lanczos,format=gbrp,{zoom}[v]"
        return ["-i", str(path)], graph
    with Image.open(path) as im:
        fw, fh = fit_size(*im.size, W, H, spec["margin"])
    R, zoom = zoompan_expr(spec["kenburns"], pre, frames, total, fw, fh, fps)
    extra, framed = _framed(fw, fh, W, total, fps)
    graph = (
        f"[0:v]split=2[a][b];"
        f"[a]{_background(W, H)},loop=loop={total - 1}:size=1,setpts=N/({fps}*TB)[bg];"
        f"[b]{_crop(R)},scale={fw * scale}:{fh * scale}:flags=lanczos,format=gbrp,{zoom}[fgraw];{framed}"
    )
    return ["-i", str(path), *extra], graph


def video_graph(spec: dict) -> tuple[list[str], str]:
    """(entradas, grafo) de un clip de Live Photo; el grafo acaba en [v]."""
    m, W, H, fps = spec["media"], spec["width"], spec["height"], spec["fps"]
    pre, post = spec["pre"], spec["post"]
    total = pre + spec["frames"] + post
    seconds = m["clip_out"] - m["clip_in"] + 0.1
    inputs = ["-ss", f"{m['clip_in']:.3f}", "-t", f"{seconds:.3f}", "-i", str(absolute(m["path"]))]
    head = (
        f"[0:v]{color_filter(m.get('color'))},setpts=(PTS-STARTPTS)/{m['speed']},fps={fps},"
        f"tpad=start_mode=clone:start={pre}:stop_mode=clone:stop={post + 2}"
    )
    if spec["fit"] == "cover":
        return inputs, f"{head},{_crop(spec['kenburns']['start'])},scale={W}:{H}:flags=lanczos[v]"
    fw, fh = fit_size(m["width"], m["height"], W, H, spec["margin"])
    extra, framed = _framed(fw, fh, W, total, fps)
    graph = (
        f"{head},trim=end_frame={total},split=2[a][b];[a]{_background(W, H)}[bg];"
        f"[b]scale={fw}:{fh}:flags=lanczos[fgraw];{framed}"
    )
    return [*inputs, *extra], graph


def segment_cmd(spec: dict, out: Path) -> list[str]:
    inputs, graph = (photo_graph if spec["media"]["type"] == "image" else video_graph)(spec)
    total = spec["pre"] + spec["frames"] + spec["post"]
    graph += ";[v]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1[out]"
    cmd = [tool("ffmpeg"), "-v", "error", "-y", "-nostdin", *inputs, "-filter_complex", graph, "-map", "[out]"]
    cmd += ["-frames:v", str(total), "-an", "-r", str(spec["fps"])]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", str(spec["crf"]), "-threads", "2"]
    return [*cmd, *COLOR_TAGS, str(out)]


def render_segment(spec: dict, out: Path) -> Path:
    with atomic_path(out) as tmp:
        res = run_tool(segment_cmd(spec, tmp))
        if res.returncode != 0 or not tmp.exists():
            raise RuntimeError(f"FFmpeg falló en el segmento {out.name}:\n{res.stderr[-1500:]}")
    return out
