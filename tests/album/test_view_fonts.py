"""Las fuentes del libro en la vista: se copian una vez y se declaran con su peso."""

import re
import shutil

from support.demo_album import FONTS, make_album

from resumen.album.models import (
    FontRef,
    Style,
)
from resumen.album.view.book import render_album_view
from resumen.album.view.fonts import default_fonts_dir
from resumen.core import paths


def test_fonts_are_copied_once_and_declared(album, tmp_path, monkeypatch):
    out = tmp_path / "Viaje" / "album.html"
    html_text = render_album_view(album, out)
    fonts = tmp_path / "Viaje" / "fonts"
    assert (fonts / "CormorantGaramond[wght].ttf").is_file() and (fonts / "Montserrat-Medium.ttf").is_file()
    assert 'src:url("fonts/CormorantGaramond%5Bwght%5D.ttf");font-weight:300 700;' in html_text
    face = re.search(r'@font-face\{font-family:"album-sans";[^}]*\}', html_text).group(0)
    assert "font-weight" not in face

    calls = []
    monkeypatch.setattr(shutil, "copy2", lambda *a, **k: calls.append(a))
    render_album_view(album, out)
    assert calls == []  # ya estaban: no se copian otra vez


def test_missing_font_falls_back_with_a_note(derived, tmp_path):
    style = Style(
        paper="#fff",
        ink="#222",
        muted="#888",
        fonts=[*FONTS, FontRef(key="sans_bold", family="X", path="assets/fonts/NoExiste.ttf")],
    )
    out = render_album_view(make_album(derived, style=style), tmp_path / "v" / "album.html")
    assert "No encuentro la fuente «sans_bold»" in out
    assert "album-sans_bold" not in re.search(r"<style>(.*?)</style>", out, re.S).group(1).split("\n:root")[0]


def test_default_fonts_dir():
    assert default_fonts_dir(paths.CACHE / "Viaje") == paths.CACHE.resolve() / "fonts"
    assert default_fonts_dir(paths.ROOT / "output") == (paths.ROOT / "output").resolve() / "fonts"
