"""Las órdenes: nombres, errores en una línea y el recorrido entero con un viaje inventado."""

import json
import unicodedata

import pytest
from support import trip as T
from typer.testing import CliRunner

from resumen.cli import app
from resumen.cli.common import schema_text
from resumen.core import paths

ORDERS = [
    *([o] for o in ("doctor", "serve", "prepare", "ingest", "analyze", "select", "sheet", "override")),
    *([o] for o in ("timeline", "render", "make", "schema")),
    *(["music", o] for o in ("list", "add", "analyze")),
    *(["album", o] for o in ("story", "layout", "render", "make", "schema", "override")),
]


def run(*args, code=0):
    r = CliRunner().invoke(app, [str(a) for a in args])
    assert r.exit_code == code, f"{r.output}\n{r.exception!r}"
    return " ".join(r.output.split())  # rich parte las líneas al ancho de la terminal


@pytest.mark.parametrize("order", ORDERS)
def test_every_order_explains_itself(order):
    assert "Usage" in run(*order, "--help")


def test_a_console_without_utf8_is_enough():
    """En Windows, la salida redirigida va en cp1252, que no tiene «→»."""
    r = CliRunner(charset="cp1252").invoke(app, ["--help"])
    assert r.exit_code == 0, repr(r.exception)


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["ingest", "samples/no-existe"], "No existe la carpeta"),
        (["album", "story", "samples/music"], "no se puede llamar «music»"),
        (["album", "layout", "{trip}", "--style", "raro"], "No existe el estilo «raro». Hay: clasico, minimal"),
        (["album", "layout", "{trip}", "--format", "a4"], "No existe el formato «a4»"),
        (["timeline", "{trip}", "-m", "x", "-t", "boda"], "No existe la plantilla «boda»"),
        (["timeline", "{trip}", "-m", "x", "-f", "cuadrado"], "No existe el formato «cuadrado»"),
        (["make", "{trip}", "-m", "x", "-d", "mucho"], "No entiendo la duración «mucho»"),
        (["render", "{trip}"], "resumen timeline"),
        (["music", "analyze", "upload:0"], "canción"),
    ],
)
def test_errors_the_user_can_fix_have_no_traceback(ready_trip, args, message):
    out = run(*(a.format(trip=ready_trip.folder) for a in args), code=1)
    assert message in out and "Traceback" not in out


@pytest.mark.ffmpeg
def test_a_wrong_song_is_noticed_before_analyzing(ready_trip, monkeypatch):
    monkeypatch.setattr("resumen.cli.video.ingest", lambda folder: pytest.fail("no hay que llegar a leer las fotos"))
    assert "No encuentro la canción «no-existe»" in run("make", ready_trip.folder, "-m", "no-existe", code=1)


def test_a_bug_keeps_its_traceback(ready_trip, monkeypatch):
    monkeypatch.setattr("resumen.photos.select.pipeline.run_select", lambda *a: 1 / 0)
    r = CliRunner().invoke(app, ["select", str(ready_trip.folder)])
    assert isinstance(r.exception, ZeroDivisionError)


def test_without_the_previous_stage_it_says_what_to_run(ready_trip):
    (ready_trip.cache / "analysis.json").unlink()
    (ready_trip.cache / "selection.json").unlink()
    for order in (["album", "layout"], ["sheet"]):
        assert f'uv run resumen prepare "{ready_trip.folder}"' in run(*order, ready_trip.folder, code=1)


def test_the_cache_takes_the_name_on_disk(ready_trip):
    """Teclear las tildes de otra forma no abre una segunda caché para las mismas fotos."""
    typed = ready_trip.folder.with_name(unicodedata.normalize("NFC", T.NAME))
    if not typed.is_dir():
        pytest.skip("este disco distingue las dos formas")
    run("select", typed)
    assert [p.name for p in paths.CACHE.iterdir() if p.is_dir() and p.name != "music"] == [ready_trip.name]


@pytest.mark.parametrize(
    ("order", "file", "key"),
    [(("override",), "overrides.json", None), (("album", "override"), "album_overrides.json", "photos")],
)
def test_pin_and_exclude_for_video_and_album(ready_trip, order, file, key):
    def saved():
        doc = json.loads((ready_trip.cache / file).read_text(encoding="utf-8"))
        return doc[key] if key else doc

    run(*order, ready_trip.folder, "--pin", "IMG_0001", "--exclude", "IMG_0002")
    assert saved() == {"IMG_0001": "pinned", "IMG_0002": "excluded"}
    run(*order, ready_trip.folder, "--clear", "IMG_0001")
    assert saved() == {"IMG_0002": "excluded"}
    run(*order, ready_trip.folder, "--reset")
    assert saved() == {}


def test_album_from_photos_to_pdf(ready_trip):
    out = run("album", "make", ready_trip.folder, "--style", "minimal", "--jpg")
    assert "Álbum listo" in out and "Aviso:" in out
    album = json.loads((ready_trip.cache / "album.json").read_text(encoding="utf-8"))
    assert album["style"]["name"] == "minimal"
    assert {p.suffix for p in paths.OUTPUT.iterdir()} == {".pdf", ""}  # interior, cubierta y la carpeta de pliegos


@pytest.mark.ffmpeg
def test_prepare_and_timeline(ready_trip):
    assert "fotos analizadas" in run("prepare", ready_trip.folder, "--n", 8)
    assert "planos" in run("timeline", ready_trip.folder, "-m", "bombo", "-d", 30)
    assert (ready_trip.cache / "timeline.html").exists() and (ready_trip.cache / "contact_sheet.html").exists()


def test_music_without_songs(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "MUSIC", tmp_path / "music")
    monkeypatch.setattr(paths, "CACHE", tmp_path / "cache")
    assert "No hay canciones" in run("music", "list")


def schemas():
    from resumen.album.models import Album
    from resumen.video.timeline.models import Timeline

    return {"album": (Album, ("album", "schema")), "timeline": (Timeline, ("schema",))}


@pytest.mark.parametrize("name", ["album", "timeline"])
def test_the_published_schema_is_up_to_date(name):
    model, order = schemas()[name]
    text = (paths.ROOT / "docs" / f"{name}.schema.json").read_text(encoding="utf-8")
    assert text == schema_text(model), f"ejecuta `resumen {' '.join(order)}`"


def test_schemas_are_written_where_asked(tmp_path):
    for name, (_, order) in schemas().items():
        run(*order, "--out", tmp_path / "x" / f"{name}.json")
        assert json.loads((tmp_path / "x" / f"{name}.json").read_text(encoding="utf-8"))["properties"]
