"""PDF de imprenta: tamaños, fotos, textos y comprobaciones, sobre un libro pequeño sintético."""

import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from PIL import Image

from resumen.album.models import Album
from resumen.album.pdf import document
from resumen.album.pdf.cover import spine_mm
from resumen.album.pdf.document import save_pdf
from resumen.album.pdf.errors import RenderError
from resumen.album.pdf.fonts import Fonts, static_font, typesetter
from resumen.album.pdf.photos import make_photo, photo_job, print_size
from resumen.album.pdf.pipeline import print_state, run_render
from resumen.album.pdf.preflight import check_design, inspect_pdf, run_preflight, short_bleed
from resumen.album.pdf.spreads import export_spreads
from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.jsonio import write_json
from resumen.core.paths import rel
from resumen.core.progress import Reporter

RED, GREEN, BLUE = (200, 40, 40), (40, 160, 60), (40, 60, 200)
RCFG = load_config()["album"]["render"]


def _image(tmp, name, size, left=RED, right=GREEN, exif=None):
    """Mitad izquierda de un color y mitad derecha de otro."""
    im = Image.new("RGB", size, left)
    im.paste(right, (size[0] // 2, 0, size[0], size[1]))
    path = tmp / name
    im.save(path, quality=95, **({"exif": exif} if exif else {}))
    return path


def _photo(path, size, rect, pages, **kw):
    ref = {"original": rel(path), "work": rel(path), "thumb": rel(path), "width": size[0], "height": size[1]}
    return {
        "type": "photo",
        "id": f"ph-{path.stem}",
        "pages": pages,
        "rect": rect,
        "photo_id": path.stem,
        "image": ref,
        "crop": [0, 0, 1, 1],
        "dpi": 300,
        "kept": 1,
        **kw,
    }


def _text(text, rect, page, **kw):
    return {
        "type": "text",
        "id": f"tx-{page}-{text[:5]}",
        "pages": [page],
        "rect": rect,
        "text": text,
        "style": "title",
        "font": "serif",
        "weight": 500,
        "size_pt": 40,
        "color": "#23211e",
        **kw,
    }


@pytest.fixture
def book(tmp_path, monkeypatch):
    """4 páginas: título | foto a doble página | cierre con mapa."""
    pano = _image(tmp_path, "PANO.jpg", (3060, 1530))
    small = _image(tmp_path, "PEQUE.jpg", (400, 400), BLUE, BLUE)
    cover = _image(tmp_path, "PORTADA.jpg", (1200, 1200), BLUE, GREEN)
    fonts = [
        {"key": k, "family": k, "path": p, "variable": "[" in p}
        for k, p in load_config()["album"]["style"]["fonts"].items()
    ]
    doc = {
        "schema": "resumen.album/1",
        "folder": "samples/X",
        "name": "X",
        "created": "2026-01-01T00:00:00",
        "format": {
            "name": "square30",
            "width_mm": 300,
            "height_mm": 300,
            "bleed_mm": 3,
            "safe_mm": 12,
            "fold_mm": 10,
            "dpi_target": 300,
            "dpi_min": 200,
            "gutter_mm": 5,
            "margins": {"top": 18, "bottom": 24, "outer": 18, "inner": 22},
            "columns": 12,
            "rows": 12,
        },
        "pages": 4,
        "style": {"paper": "#ffffff", "ink": "#23211e", "muted": "#8a847a", "fonts": fonts},
        "title": "Ávila y Tarifa",
        "dates": "1–3 de mayo",
        "cover": {
            "photo_id": "PORTADA",
            "image": _photo(cover, (1200, 1200), [0, 0, 1, 1], [1])["image"],
            "crop": [0, 0, 1, 1],
            "title": "Ávila y Tarifa",
            "subtitle": "1–3 de mayo",
        },
        "spreads": [
            {
                "index": 0,
                "kind": "title",
                "pages": [None, 1],
                "templates": [None, "title"],
                "elements": [_text("ÁVILA", [350, 100, 200, 20], 1)],
            },
            {
                "index": 1,
                "kind": "body",
                "pages": [2, 3],
                "templates": ["pano"],
                "elements": [_photo(pano, (3060, 1530), [-3, -3, 606, 306], [2, 3], bleed=["top", "bottom", "outer"])],
            },
            {
                "index": 2,
                "kind": "closing",
                "pages": [4, None],
                "templates": ["closing", None],
                "elements": [
                    _photo(small, (400, 400), [100, 50, 60, 60], [4], dpi=169.3),
                    {
                        "type": "map",
                        "id": "m",
                        "pages": [4],
                        "rect": [40, 150, 200, 80],
                        "stroke": "#8a847a",
                        "fill": "#23211e",
                        "polylines": [[[10, 10], [150, 60]]],
                        "points": [{"x": 10, "y": 10, "r": 1.3}],
                        "labels": [{"x": 14, "y": 12, "text": "Ávila", "size_pt": 8}],
                    },
                ],
            },
        ],
    }
    out, cache = tmp_path / "output", tmp_path / "cache" / "X"
    monkeypatch.setattr(paths, "OUTPUT", out)
    monkeypatch.setattr(paths, "CACHE", cache.parent)
    write_json(cache / "album.json", doc)
    return doc, out, cache


def _page(path, n, dpi=72):
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(path))
    im = doc[n - 1].render(scale=dpi / 72).to_pil().convert("RGB")
    doc.close()
    return im


def _at(im, x, y):
    """Color en (x, y) mm desde el corte."""
    k = im.width / 306
    return im.getpixel((round((x + 3) * k), round((y + 3) * k)))


def near(a, b, tol=12):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_book_pages_boxes_and_fonts(book):
    _, out, cache = book
    doc = run_render("samples/X", Reporter())
    assert [f["name"] for f in doc["files"]] == ["X_album_30x30.pdf", "X_album_30x30_cubierta.pdf"]
    got = inspect_pdf(out / "X_album_30x30.pdf")
    assert len(got["pages"]) == 4 and not got["loose_fonts"]
    for p in got["pages"]:
        assert p["size"] == pytest.approx((306, 306), abs=0.01) and p["trim"] == pytest.approx(
            (3, 3, 303, 303), abs=0.01
        )
    assert not [c for c in doc["checks"] if c["level"] == "error" and "PEQUE" not in c["message"]], doc["checks"]
    assert any("PEQUE (pág. 4): 169 ppp" in c["message"] for c in doc["checks"])
    assert not list(out.glob(".*")) and (cache / "print.json").exists()


def test_panorama_is_split_between_its_two_pages(book):
    _, out, _ = book
    run_render("samples/X", Reporter())
    left, right = _page(out / "X_album_30x30.pdf", 2), _page(out / "X_album_30x30.pdf", 3)
    for x in (-2, 150, 298):
        assert near(_at(left, x, 150), RED) and near(_at(right, x + 2, 150), GREEN)
    assert near(_at(left, 150, -2), RED) and near(_at(left, 150, 302), RED), "a sangre arriba y abajo"
    # En el sangrado del lomo asoma la otra mitad: al encuadernar no queda un filo blanco
    assert near(_at(left, 302, 150), GREEN) and near(_at(right, -2, 150), RED)


def test_text_ink_sits_on_its_baseline(book):
    doc, out, _ = book
    run_render("samples/X", Reporter())
    im = np.asarray(_page(out / "X_album_30x30.pdf", 1, 288).convert("L"))
    ys, xs = np.where(im < 128)
    k = im.shape[1] / 306
    ts = typesetter(Album.model_validate(doc))
    el = doc["spreads"][0]["elements"][0]
    base = el["rect"][1] + ts.baseline("serif", 40, 1.2, 500)
    assert (ys.max() + 1) / k - 3 == pytest.approx(base, abs=0.35)  # mayúsculas: apoyan en la línea base
    assert xs.min() / k - 3 == pytest.approx(50, abs=0.8)  # alineado a la izquierda de su caja
    assert np.ptp(xs) / k < ts.measure("ÁVILA", "serif", 40, 500)[0] - 1, "con interletraje (AV) ocupa menos"


def test_kerning_comes_from_the_font_itself(book):
    """Sin depender de cómo esté compilado Pillow; y sin ligaduras, que ReportLab no dibuja."""
    fonts = Fonts(typesetter(Album.model_validate(book[0])))
    name = fonts.name("serif", 500)
    assert fonts.length(name, "AV") < fonts.length(name, "A") + fonts.length(name, "V") - 0.05
    assert fonts.length(name, "fi") == pytest.approx(fonts.length(name, "f") + fonts.length(name, "i"), abs=0.03)
    runs, width = fonts.runs(name, "AVE")
    assert len(runs) > 1 and "".join(r for _, r in runs) == "AVE" and width == pytest.approx(fonts.length(name, "AVE"))


def test_a_variable_font_without_weight_prints_as_it_is_measured(book):
    ts = typesetter(Album.model_validate(book[0]))
    assert ts.default_weight("serif") == 300 and ts.default_weight("sans") is None
    fonts = Fonts(ts)
    name = fonts.name("serif", None)
    assert name == fonts.name("serif", 300) != fonts.name("serif", 400)
    assert fonts.length(name, "R") == pytest.approx(ts.em_width("R", "serif", None, 0), abs=0.002)


def test_wrap_cover_has_spine_and_front_on_the_right(book):
    _, out, _ = book
    doc = run_render("samples/X", Reporter(), spine=20)
    assert doc["spine_mm"] == 20 and doc["files"][1]["size_mm"] == [626, 306]
    im = _page(out / "X_album_30x30_cubierta.pdf", 1)
    k = im.width / 626
    at = lambda x, y: im.getpixel((round((x + 3) * k), round((y + 3) * k)))  # noqa: E731
    assert at(150, 100) == (255, 255, 255) and near(at(320 + 100, 100), BLUE) and near(at(320 + 200, 100), GREEN)
    spine = np.asarray(im.convert("L"))[:, round(305 * k) : round(321 * k)]
    assert (spine < 128).any()


def test_spine_is_estimated_from_the_pages():
    assert spine_mm(80, {"spine_mm": None, "sheet_mm": 0.25, "boards_mm": 4}) == 14
    assert spine_mm(80, {"spine_mm": 11.5, "sheet_mm": 0.25, "boards_mm": 4}) == 11.5


def test_print_size_never_enlarges():
    assert print_size((254, 254), (0, 0, 1, 1), (6000, 6000), 300) == (3000, 3000)
    assert print_size((254, 254), (0, 0, 0.5, 0.5), (3000, 3000), 300) == (1500, 1500)


def test_photo_is_cropped_on_the_oriented_image(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # girada: la izquierda pasa arriba
    path = _image(tmp_path, "GIRADA.jpg", (800, 600), exif=exif)
    job = photo_job(rel(path), (600, 800), (0, 0.5, 1, 0.5), (60, 40), 100, RCFG)
    make_photo(job, str(tmp_path))
    im = Image.open(tmp_path / job["name"])
    assert im.size == (236, 157) and near(im.getpixel((100, 100)), GREEN)


def test_photo_cache_is_reused_and_pruned(book):
    doc, _, cache = book
    run_render("samples/X", Reporter())
    before = {p.name: p.stat().st_mtime_ns for p in (cache / "album_print").iterdir()}
    assert len(before) == 3
    run_render("samples/X", Reporter())
    assert {p.name: p.stat().st_mtime_ns for p in (cache / "album_print").iterdir()} == before
    doc["spreads"][2]["elements"][0]["crop"] = [0.25, 0.25, 0.5, 0.5]
    write_json(cache / "album.json", doc)
    run_render("samples/X", Reporter())
    after = {p.name for p in (cache / "album_print").iterdir()}
    assert len(after) == 3 and len(after & set(before)) == 2


def test_missing_or_changed_originals_are_explained(book, tmp_path):
    doc, out, _ = book
    _image(tmp_path, "PEQUE.jpg", (500, 400))
    with pytest.raises(RenderError, match="PEQUE.jpg ha cambiado"):
        run_render("samples/X", Reporter())
    (tmp_path / "PEQUE.jpg").unlink()
    with pytest.raises(RenderError, match="No encuentro la foto original"):
        run_render("samples/X", Reporter())
    assert not out.exists(), "sin PDF a medias"


def test_print_state_knows_if_the_pdf_is_current(book):
    doc, out, cache = book
    assert print_state("samples/X", doc) is None
    run_render("samples/X", Reporter())
    assert print_state("samples/X", doc)["fresh"]
    assert print_state("samples/X", {**doc, "created": "otra", "timings": {"a": 1}})["fresh"]
    doc["spreads"][0]["elements"][0]["text"] = "OTRO"
    assert not print_state("samples/X", doc)["fresh"]
    (out / "X_album_30x30.pdf").unlink()
    assert print_state("samples/X", doc) is None


def test_static_font_keeps_its_weight_and_gets_its_own_name():
    from fontTools.ttLib import TTFont

    path = paths.ROOT / load_config()["album"]["style"]["fonts"]["serif"]
    a, b = (TTFont(static_font(path, w)) for w in (400, 600))
    assert "fvar" not in a and a["name"].getDebugName(6) != b["name"].getDebugName(6)
    gid = a.getBestCmap()[ord("l")]
    assert a["hmtx"][gid] != b["hmtx"][gid]
    assert static_font(paths.ROOT / "assets/fonts/Montserrat-Medium.ttf", None).name == "Montserrat-Medium.ttf"


def test_preflight_flags_design_problems(book):
    doc, _, _ = book
    pano = doc["spreads"][1]["elements"][0]
    pano["warnings"] = ["Cara en el pliegue"]
    doc["spreads"][0]["elements"][0]["text"] = "Kioto 京都"
    album = Album.model_validate(doc)
    msgs = [c["message"] for c in check_design(album, Fonts(typesetter(album)))]
    assert any("4 páginas" in m for m in msgs)
    assert "PANO (págs. 2–3): cara en el pliegue" in msgs
    assert any("no tiene «京都»" in m for m in msgs)
    pano["rect"] = [-1, 0, 602, 301]
    album = Album.model_validate(doc)
    assert short_bleed(album.spreads[1].elements[0], album) == ["izquierda", "derecha", "arriba", "abajo"]


def test_inner_edge_at_the_spine_needs_no_bleed(book):
    doc, _, _ = book
    el = doc["spreads"][2]["elements"][0]
    el["rect"] = [150, 50, 150, 150]  # llega al lomo, sin pasar
    album = Album.model_validate(doc)
    assert short_bleed(album.spreads[2].elements[0], album) == []
    el["rect"] = [0, 50, 150, 150]
    album = Album.model_validate(doc)
    assert short_bleed(album.spreads[2].elements[0], album) == ["izquierda"]


def test_preflight_reads_the_real_pdf(book):
    """Si el fichero no es lo que dice la maqueta, se nota."""
    doc, out, _ = book
    run_render("samples/X", Reporter())
    album = Album.model_validate({**doc, "pages": 6})
    pdfs = out / "X_album_30x30.pdf", out / "X_album_30x30_cubierta.pdf"
    msgs = [c["message"] for c in run_preflight(album, Fonts(typesetter(album)), *pdfs, 310) if c["level"] == "error"]
    assert "Interior: tiene 4 páginas y debería tener 6" in msgs
    assert "Cubierta: tamaño o corte incorrectos en pág. 1" in msgs


def test_two_books_at_once_do_not_spoil_each_other(tmp_path):
    """ReportLab guarda el modo de compresión en un ajuste global, y cada carpeta se exporta en su hilo."""
    photo = tmp_path / "foto.jpg"
    Image.new("RGB", (64, 64), "red").save(photo)

    def draw(c):
        c.drawImage(str(photo), 0, 0)
        c.showPage()

    begun, first_done = threading.Event(), threading.Event()

    def first(c):
        assert begun.wait(10)
        draw(c)

    def second(c):
        begun.set()
        assert first_done.wait(10)
        draw(c)

    with ThreadPoolExecutor(2) as pool:
        one = pool.submit(save_pdf, first, tmp_path / "uno.pdf", "Uno")
        two = pool.submit(save_pdf, second, tmp_path / "dos.pdf", "Dos")
        one.result()
        first_done.set()
        two.result()
    for name in ("uno.pdf", "dos.pdf"):
        assert b"ASCII85" not in (tmp_path / name).read_bytes()


def test_pdf_open_in_another_program_is_explained(book, monkeypatch):
    """Windows no deja sustituir un fichero abierto."""

    def locked(tmp, dest):
        raise PermissionError(13, "en uso", str(dest))

    monkeypatch.setattr(document, "replace_file", locked)
    with pytest.raises(RenderError, match="cierra el PDF"):
        run_render("samples/X", Reporter())
    assert list(book[1].iterdir()) == []


def test_spreads_as_jpg(book, tmp_path):
    doc, out, _ = book
    run_render("samples/X", Reporter())
    files = export_spreads(
        out / "X_album_30x30.pdf", Album.model_validate(doc), tmp_path / "pliegos", 50, 85, Reporter()
    )
    assert [f.name for f in files] == ["pliego_01.jpg", "pliego_02.jpg", "pliego_03.jpg"]
    sizes = [Image.open(f).size for f in files]
    assert sizes[0][0] == sizes[0][1] and sizes[1][0] == 2 * sizes[1][1]
    assert near(Image.open(files[1]).getpixel((10, 300)), RED)
