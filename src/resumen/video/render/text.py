"""Rótulos: medida con la fuente real, dos líneas y animación."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import ImageFont

from resumen.core.paths import absolute

from .assets import scrim


def filter_path(path: Path) -> str:
    """Ruta como valor de un filtro. FFmpeg la lee dos veces: como opción (donde «:» y «'» separan)
    y, antes, como parte del grafo, donde va entre comillas simples."""
    option = path.as_posix().replace("\\", r"\\").replace(":", r"\:").replace("'", r"\'")
    return "'" + option.replace("'", r"'\''") + "'"


@dataclass
class _Block:
    """Título (en una o dos líneas) y subtítulo, centrados en torno a una altura. Medidas en píxeles."""

    lines: list[str]
    size: int
    subtitle: str | None
    subtitle_size: int

    @property
    def line_gap(self) -> int:
        return int(self.size * 0.12)

    @property
    def title_height(self) -> int:
        return len(self.lines) * self.size + (len(self.lines) - 1) * self.line_gap

    @property
    def subtitle_offset(self) -> int:
        """De la parte de arriba del bloque a la del subtítulo."""
        return self.title_height + int(self.size * 0.35)

    @property
    def height(self) -> int:
        return self.subtitle_offset + self.subtitle_size if self.subtitle else self.title_height


def _fit(text: str, subtitle: str | None, fonts: tuple[Path, Path], width: int, height: int, tcfg: dict) -> _Block:
    """Una línea si cabe con buen tamaño; si no, dos."""
    room = tcfg["title_width"] * width
    largest = int(min(tcfg["max_size"][0] * width, tcfg["max_size"][1] * height))
    lines, size = [text], fit_font_size(fonts[0], text, room, largest)
    if size < tcfg["two_lines_below"] * width and " " in text:
        lines = split_two_lines(text)
        size = min(fit_font_size(fonts[0], line, room, largest) for line in lines)
    sub_size = 0
    if subtitle:
        sub_largest = int(max(0.032 * width, min(0.30 * size, 0.05 * width)))
        sub_size = fit_font_size(fonts[1], subtitle, tcfg["subtitle_width"] * width, sub_largest)
    return _Block(lines, size, subtitle, sub_size)


def _drawtext(font: str, file: Path, text: str, size: int, y: str, style: str, extra: str = "") -> str:
    """El texto va en un fichero y sin expandir: así vale cualquier carácter, también «%»."""
    file.write_text(text, encoding="utf-8", newline="\n")
    return (
        f"drawtext=fontfile={font}:textfile={filter_path(file)}:expansion=none:fontsize={size}"
        f"{extra}:x=(w-text_w)/2:y='{y}'{style}"
    )


def text_layers(tl: dict, cfg: dict, workdir: Path) -> tuple[list[dict], list[str]]:
    """(velos, drawtexts) de los textos de la timeline.

    Fuente según la plantilla, tamaño medido con la fuente real, bloque centrado donde la
    timeline dijo que no hay caras, velo degradado detrás, y entrada con fundido y una leve subida.
    FFmpeg tiene que ejecutarse en `workdir`: ahí van las fuentes, con nombres sencillos. En Windows no
    abre una ruta con tildes (C:/Users/José) y pondría otra letra sin avisar.
    """
    width, height = tl["format"]["width"], tl["format"]["height"]
    tcfg = cfg["render"]["text"]
    template = cfg["templates"][tl["template"]]
    fonts = absolute(template["fonts"]["title"]), absolute(template["fonts"]["subtitle"])
    font_files = "title.ttf", "subtitle.ttf"
    for font, name in zip(fonts, font_files):
        shutil.copyfile(font, workdir / name)
    scrims, draws = [], []
    for k, t in enumerate(tl["texts"]):
        sub = t.get("subtitle")
        block = _fit(t["text"], sub.upper() if sub and template["subtitle_upper"] else sub, fonts, width, height, tcfg)
        center = tcfg["center_y"][t["position"]] * height
        top = int(center - block.height / 2)

        a, b = t["start"], t["end"]
        fade_in, fade_out = min(tcfg["fade_in_s"], (b - a) / 3), min(tcfg["fade_out_s"], (b - a) / 3)
        band = int(max(0.22 * height, block.height * 2.6))
        band_top = int(min(max(0, center - band / 2), height - band))
        image = scrim(width, band, tcfg["scrim"])
        scrims.append({"path": image, "y": band_top, "a": a, "b": b, "fin": fade_in, "fout": fade_out})

        alpha = f"max(0,min(1,min((t-{a:.3f})/{fade_in:.3f},({b:.3f}-t)/{fade_out:.3f})))"
        rise = f"{0.02 * height:.1f}*pow(1-min(1,max(0,(t-{a:.3f})/0.8)),3)"
        style = (
            f":fontcolor=white:shadowcolor=black@0.35:shadowx=0:shadowy={max(2, block.size // 28)}"
            f":alpha='{alpha}':enable='between(t,{a:.3f},{b:.3f})'"
        )
        title = "\n".join(block.lines)
        spacing = f":line_spacing={block.line_gap}:text_align=C"
        file = workdir / f"text_{k}.txt"
        draws.append(_drawtext(font_files[0], file, title, block.size, f"{top}+{rise}", style, spacing))
        if sub:
            y = f"{top + block.subtitle_offset}+{rise}"
            file = workdir / f"subtitle_{k}.txt"
            draws.append(_drawtext(font_files[1], file, block.subtitle, block.subtitle_size, y, style))
    return scrims, draws


def fit_font_size(font_path: Path, text: str, max_width: float, max_size: int) -> int:
    """Mayor tamaño (px) con el que `text` cabe en `max_width`, medido con la fuente real."""
    lo, hi = 8, max(9, max_size)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if ImageFont.truetype(str(font_path), mid).getlength(text) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return lo


def split_two_lines(text: str) -> list[str]:
    """Parte en dos líneas por el espacio más cercano al centro."""
    spaces = [i for i, c in enumerate(text) if c == " "]
    if not spaces:
        return [text]
    mid = min(spaces, key=lambda i: abs(i - len(text) / 2))
    return [text[:mid].strip(), text[mid + 1 :].strip()]
