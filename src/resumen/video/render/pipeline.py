"""Render: segmentos en paralelo, montaje y audio → output/*.mp4."""

from __future__ import annotations

import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.files import replace_file
from resumen.core.jsonio import read_json
from resumen.core.locks import folder_lock
from resumen.core.parallel import workers as cores
from resumen.core.paths import absolute, folder_cache, typed
from resumen.core.progress import Reporter
from resumen.core.tools import require_ffmpeg, run_tool

from .ffmpeg import COLOR_TAGS, run_ffmpeg
from .graph import assemble_graph, half_fades
from .segments import render_segment, segment_spec, spec_hash, still_input
from .text import text_layers


def output_path(key: str, tl: dict) -> Path:
    """Dónde va el vídeo del viaje con esa clave."""
    return paths.OUTPUT / f"{key}_{tl['template']}_{tl['format']['name']}.mp4"


def run_render(folder: Path | str, rep: Reporter, workers: int | None = None, timeline: dict | None = None) -> Path:
    """Vídeo de `timeline` (por defecto, la última guardada de la carpeta)."""
    cfg = load_config()
    fc = folder_cache(folder)
    if timeline is None and not (fc / "timeline.json").exists():
        raise UserError(f"«{fc.name}» aún no tiene montaje: `uv run resumen timeline {typed(folder)} -m <canción>`.")
    tl = timeline or read_json(fc / "timeline.json")
    _check_files(tl)
    ffmpeg = require_ffmpeg()

    out = output_path(fc.name, tl)
    with folder_lock(folder, "render"):  # otro render de la carpeta borraría los segmentos de este
        _render(ffmpeg, tl, cfg, fc, out, workers or cfg["render"]["workers"], rep)
    return out


def _render(ffmpeg: str, tl: dict, cfg: dict, fc: Path, out: Path, n_workers: int, rep: Reporter) -> None:
    seg_dir = fc / "segments"
    specs = [
        segment_spec(s, tl["format"], pre, post, cfg["render"]) for s, (pre, post) in zip(tl["shots"], half_fades(tl))
    ]
    segments = [seg_dir / f"{spec_hash(sp)}.mkv" for sp in specs]
    _render_segments(dict(zip(segments, specs)), cores(n_workers), rep)

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=fc, prefix="render-") as tmp:
        work = Path(tmp)
        lengths = [sp["pre"] + sp["frames"] + sp["post"] for sp in specs]
        with rep.stage("Montaje, textos y fundidos (H.264)"):
            video = _assemble(ffmpeg, tl, segments, lengths, cfg, work, rep)
        with rep.stage("Audio y mux (+faststart)"):
            _mux(ffmpeg, tl, video, cfg["render"]["audio_bitrate"], out)

    for f in set(seg_dir.glob("*.mkv")) - set(segments):  # los de montajes anteriores
        f.unlink(missing_ok=True)


def _check_files(tl: dict) -> None:
    """Que sigan ahí la canción y las fotos que usa la timeline."""
    if not absolute(tl["audio"]["path"]).exists():
        raise UserError(f"No encuentro la canción «{tl['audio']['title']}»: vuelve a elegirla.")
    if gone := [s["photo_id"] for s in tl["shots"] if not absolute(s["media"]["path"]).exists()]:
        raise UserError(f"Faltan fotos del montaje ({', '.join(gone[:5])}): vuelve a analizar la carpeta.")


def _render_segments(wanted: dict[Path, dict], n_workers: int, rep: Reporter) -> None:
    """Los que ya existen con el mismo hash se reutilizan."""
    todo = {path: spec for path, spec in wanted.items() if not path.exists()}
    with (
        rep.stage(f"Segmentos ({len(todo)} nuevos de {len(wanted)})"),
        ThreadPoolExecutor(max_workers=n_workers) as pool,
    ):
        futs = [pool.submit(render_segment, spec, path) for path, spec in todo.items()]
        try:
            for fut in rep.track(as_completed(futs), len(futs), "Segmentos"):
                fut.result()
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)  # con uno mal, los demás sobran
            raise


def _assemble(
    ffmpeg: str, tl: dict, segments: list[Path], lengths: list[int], cfg: dict, work: Path, rep: Reporter
) -> Path:
    """Vídeo montado, sin audio."""
    rcfg, fps = cfg["render"], tl["format"]["fps"]
    scrims, draws = text_layers(tl, cfg, work)
    graph, total = assemble_graph(tl, lengths, draws, scrims)
    if total != tl["frames"]:
        raise RuntimeError(f"El montaje suma {total} fotogramas y la timeline {tl['frames']}")
    graph_file = work / "assemble.txt"  # en un fichero: no cabría en una línea de órdenes de Windows
    graph_file.write_text(graph, encoding="utf-8", newline="\n")
    out = work / "video.mp4"
    cmd = [str(Path(ffmpeg).absolute()), "-v", "error", "-y", "-nostdin"]
    for path in segments:
        cmd += ["-i", str(path)]
    for sc in scrims:
        cmd += still_input(sc["path"], fps)
    cmd += ["-/filter_complex", str(graph_file), "-map", "[vout]", "-frames:v", str(total), "-r", str(fps)]
    cmd += ["-c:v", "libx264", "-preset", rcfg["preset"], "-crf", str(rcfg["crf"])]
    cmd += ["-profile:v", "high", "-pix_fmt", "yuv420p", *COLOR_TAGS, str(out)]
    run_ffmpeg(cmd, rep, "Montaje", total, cwd=work)  # ahí están las fuentes
    return out


def _mux(ffmpeg: str, tl: dict, video: Path, bitrate: str, out: Path) -> None:
    """Añade el tramo de la canción, con sus fundidos."""
    audio, seconds = tl["audio"], tl["frames"] / tl["format"]["fps"]
    filters = [f"afade=t=out:st={seconds - audio['fade_out']:.3f}:d={audio['fade_out']:.3f}", "aresample=48000"]
    if audio["fade_in"] > 0:
        filters.insert(0, f"afade=t=in:st=0:d={audio['fade_in']:.3f}")
    tmp = out.with_suffix(".tmp.mp4")
    cmd = [ffmpeg, "-v", "error", "-y", "-nostdin", "-i", str(video)]
    cmd += ["-ss", f"{audio['start']:.4f}", "-t", f"{seconds:.4f}", "-i", str(absolute(audio["path"]))]
    cmd += ["-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-af", ",".join(filters)]
    cmd += ["-c:a", "aac", "-b:a", bitrate, "-ac", "2", "-t", f"{seconds:.4f}", "-movflags", "+faststart", str(tmp)]
    try:
        res = run_tool(cmd)
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg falló al mezclar el audio:\n{res.stderr[-2000:]}")
        replace_file(tmp, out)
    except PermissionError as e:
        raise UserError(f"No se puede sustituir {out.name}: cierra el vídeo si lo tienes abierto.") from e
    finally:
        tmp.unlink(missing_ok=True)
