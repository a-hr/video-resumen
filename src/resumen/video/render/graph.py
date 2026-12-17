"""Grafo de montaje: cortes, fundidos y textos."""

from __future__ import annotations


def _fade_frames(shot: dict, fps: int) -> int:
    """Fotogramas del fundido de entrada (par, para repartirlo a los dos lados del corte); 0 = corte seco."""
    tr = shot["transition_in"]
    return int(round(tr["duration"] * fps / 2)) * 2 if tr["type"] == "crossfade" else 0


def half_fades(tl: dict) -> list[tuple[int, int]]:
    """(fotogramas extra antes, después) de cada plano para poder fundirse con el vecino.

    Un fundido de d fotogramas se centra en el corte: d/2 antes y d/2 después.
    """
    halves = [0, *(_fade_frames(s, tl["format"]["fps"]) // 2 for s in tl["shots"][1:]), 0]
    return list(zip(halves, halves[1:]))


def assemble_graph(
    tl: dict, seg_frames: list[int], draws: list[str], scrims: list[dict] | None = None
) -> tuple[str, int]:
    """Grafo que une los segmentos (concat o xfade), pone velos y textos, y fundidos.

    Los velos son entradas extra (después de los segmentos) que duran todo el vídeo y solo
    se ven en su intervalo (fundido de alfa), así no hay que sincronizar nada.
    """
    fps = tl["format"]["fps"]
    n = len(seg_frames)
    parts = [f"[{k}:v]settb=1/{fps},setpts=N[s{k}]" for k in range(n)]
    acc, length = "s0", seg_frames[0]
    for k in range(1, n):
        d = _fade_frames(tl["shots"][k], fps)
        out = f"j{k}"
        if d:
            parts.append(
                f"[{acc}][s{k}]xfade=transition=fade:duration={d / fps:.4f}"
                f":offset={(length - d) / fps:.4f},settb=1/{fps},setpts=N[{out}]"
            )
            length += seg_frames[k] - d
        else:
            parts.append(f"[{acc}][s{k}]concat=n=2:v=1:a=0,settb=1/{fps},setpts=N[{out}]")
            length += seg_frames[k]
        acc = out
    for i, sc in enumerate(scrims or []):
        a, b = sc["a"], sc["b"]
        parts.append(
            f"[{n + i}:v]format=rgba,trim=end_frame={tl['frames']},settb=1/{fps},setpts=N,"
            f"fade=t=in:st={a:.3f}:d={sc['fin']:.3f}:alpha=1,"
            f"fade=t=out:st={b - sc['fout']:.3f}:d={sc['fout']:.3f}:alpha=1[v{i}]"
        )
        parts.append(f"[{acc}][v{i}]overlay=0:{sc['y']}:enable='between(t,{a:.3f},{b:.3f})'[o{i}]")
        acc = f"o{i}"
    fade_out = tl["fade_out"]
    out_at = tl["frames"] / fps - fade_out
    post = [f"fade=t=in:st=0:d={tl['fade_in']:.3f}", f"fade=t=out:st={out_at:.3f}:d={fade_out:.3f}"]
    chain = ",".join(draws + post + ["format=yuv420p"])
    parts.append(f"[{acc}]{chain}[vout]")
    return ";".join(parts), length
