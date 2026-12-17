"""Fuentes incrustadas e interletraje."""

from __future__ import annotations

import re
from pathlib import Path

import uharfbuzz as hb
from fontTools import ttLib
from fontTools.varLib import instancer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from resumen.album.models import Album
from resumen.album.styles import styled
from resumen.album.texts.typesetter import Typesetter
from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.files import atomic_path
from resumen.core.paths import file_key

# ReportLab no las dibuja: que tampoco cuenten al medir
_NO_LIGATURES = dict.fromkeys(("liga", "clig", "calt", "dlig"), False)
MIN_KERN = 0.002  # em: por debajo no se ve


def static_font(path: Path, weight: int | None) -> Path:
    """Fuente estática para incrustar: la misma si ya lo es; si es variable, fijada a ese peso."""
    if weight is None:
        return path
    family = re.sub(r"[^A-Za-z-]", "", path.stem.split("[")[0])
    out = paths.CACHE / "fonts" / "static" / f"{family}-{weight}-{file_key(path)}.ttf"
    if out.exists():
        return out
    with ttLib.TTFont(path) as font:
        if "fvar" not in font:
            return path
        axes = {ax.axisTag: ax.defaultValue for ax in font["fvar"].axes}
        static = instancer.instantiateVariableFont(font, {**axes, "wght": weight})
        # Nombre propio: dos pesos con el mismo nombre PostScript se confundirían en el PDF
        ps = out.stem.rsplit("-", 1)[0]
        for rec in static["name"].names:
            if rec.nameID in (3, 6):
                rec.string = ps
            elif rec.nameID == 4:
                rec.string = ps.replace("-", " ")
        with atomic_path(out) as tmp:
            static.save(tmp)
    return out


class Fonts:
    """Fuentes del libro registradas en ReportLab, con medidas e interletraje."""

    def __init__(self, ts: Typesetter):
        self.ts = ts
        self._names: dict[tuple[str, int | None], str] = {}
        self._shapers: dict[str, hb.Font] = {}
        self._cmaps: dict[str, set[int]] = {}
        self._len: dict[tuple[str, str], float] = {}

    def name(self, key: str, weight: int | None) -> str:
        w = self.ts.weight_for(key, weight) or self.ts.default_weight(key)
        if (key, w) not in self._names:
            path = static_font(self.ts.font_paths[key], w)
            pdfmetrics.registerFont(TTFont(path.stem, str(path)))
            self._shapers[path.stem] = hb.Font(hb.Face(hb.Blob(path.read_bytes())))
            self._cmaps[path.stem] = set(pdfmetrics.getFont(path.stem).face.charToGlyph)
            self._names[(key, w)] = path.stem
        return self._names[(key, w)]

    def length(self, name: str, text: str) -> float:
        """Avance en em, con el interletraje de la fuente."""
        if (name, text) not in self._len:
            font, buf = self._shapers[name], hb.Buffer()
            buf.add_str(text)
            buf.guess_segment_properties()
            hb.shape(font, buf, _NO_LIGATURES)
            self._len[(name, text)] = sum(g.x_advance for g in buf.glyph_positions) / font.face.upem
        return self._len[(name, text)]

    def runs(self, name: str, text: str, tracking: float = 0.0) -> tuple[list[tuple[float, str]], float]:
        """([(x, trozo)], ancho) en em: se corta donde el interletraje mueve la letra siguiente."""
        runs: list[tuple[float, str]] = []
        x = start = 0.0
        buf = ""
        for i, c in enumerate(text):
            buf += c
            x += self.length(name, c)
            if i + 1 < len(text):
                x += tracking
                nxt = text[i + 1]
                kern = self.length(name, c + nxt) - self.length(name, c) - self.length(name, nxt)
                if abs(kern) > MIN_KERN:
                    runs.append((start, buf))
                    x += kern
                    start, buf = x, ""
        if buf:
            runs.append((start, buf))
        return runs, x

    def missing(self, name: str, text: str) -> str:
        """Caracteres que la fuente no tiene (en el PDF saldrían como un recuadro)."""
        return "".join(dict.fromkeys(c for c in text if not c.isspace() and ord(c) not in self._cmaps[name]))


def typesetter(album: Album) -> Typesetter:
    """Con las fuentes y colores del documento y los tamaños de su estilo (los usa la cubierta)."""
    st = album.style
    acfg = styled(load_config()["album"], st.name)
    return Typesetter(
        {
            **acfg["style"],
            "paper": st.paper,
            "ink": st.ink,
            "muted": st.muted,
            "fonts": {f.key: f.path for f in st.fonts},
        },
        min(album.format.width_mm, album.format.height_mm) / 300.0,
        acfg.get("texts"),
    )
