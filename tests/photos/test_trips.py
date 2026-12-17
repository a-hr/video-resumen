"""Añadir viajes: carpetas que valen, nombres y claves."""

import errno
import genericpath
import os
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from resumen.core import paths
from resumen.core.errors import UserError
from resumen.core.jsonio import read_json, write_json
from resumen.core.trips import given_name, key_of, name_of
from resumen.photos.folders import find_folder, in_cache, photo_folders
from resumen.photos.trips import add_trip, check_folder, known_folder


@pytest.fixture
def photos(workspace):
    """Crea una carpeta con una foto en algún sitio del disco."""

    def make(path: str | Path) -> Path:
        folder = workspace / path
        folder.mkdir(parents=True)
        (folder / "IMG_1.JPG").write_bytes(b"x")
        return folder

    return make


def test_a_trip_keeps_its_photos_where_they_are(photos):
    folder = photos("disco/DCIM")
    key = add_trip(folder, "  Verano   en Oporto ")
    assert key == "Verano en Oporto" and name_of(folder) == "Verano en Oporto"
    assert photo_folders() == [folder] and find_folder(key) == folder
    assert paths.cache_dir(folder) == paths.CACHE / key
    assert not in_cache(folder, "assets.json") and not list(paths.SAMPLES.iterdir())


def test_two_folders_with_the_same_name_do_not_mix(photos):
    a, b = photos("uno/Fotos"), photos("dos/Fotos")
    assert paths.cache_dir(a) == paths.cache_dir(b), "sin añadirlas, solo cuenta el nombre de la carpeta"
    add_trip(a, "Uno")
    add_trip(b, "Dos")
    assert paths.cache_dir(a) != paths.cache_dir(b)
    assert [name_of(p) for p in photo_folders()] == ["Dos", "Uno"]


def test_changing_the_name_keeps_the_key(photos):
    folder = photos("Fotos")
    key = add_trip(folder, "Oprto")
    assert add_trip(folder, "Oporto") == key
    assert name_of(folder) == "Oporto" and len(photo_folders()) == 1


def test_a_folder_of_samples_keeps_what_it_already_had(photos):
    folder = photos(paths.SAMPLES / "Braga_2025")
    assert given_name(folder) is None and name_of(folder) == "Braga_2025"
    assert add_trip(known_folder(folder), "Fin de semana en Braga") == "Braga_2025"
    assert name_of(folder) == "Fin de semana en Braga" and photo_folders() == [folder]
    assert paths.cache_dir(folder) == paths.CACHE / "Braga_2025"


def test_folders_inside_the_project_are_saved_relative(photos, workspace, monkeypatch):
    monkeypatch.setattr(paths, "ROOT", workspace)
    folder = photos(paths.SAMPLES / "Braga")
    add_trip(folder, "Braga con Ana")
    assert read_json(paths.CACHE / "trips.json") == {"Braga": {"name": "Braga con Ana", "folder": "samples/Braga"}}
    assert name_of("samples/Braga") == "Braga con Ana"


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Roma / Nápoles: 2025", "Roma Nápoles 2025"),
        ("..", "Viaje"),
        ("CON", "Viaje CON"),
        ("Music", "Music 2"),
        ("¡Qué bien! #1 100%", "¡Qué bien! #1 100%"),
        ("Samoa", "Samoa 2"),
        ("a" * 60, "a" * 40),
    ],
)
def test_keys_are_safe_file_names(name, key, photos):
    (paths.CACHE / "samoa").mkdir(parents=True)  # lo que queda de una carpeta que ya no está
    folder = photos("Fotos")
    assert add_trip(folder, name) == key
    assert name_of(folder) == name and find_folder(unicodedata.normalize("NFD", key)) == folder


@pytest.mark.parametrize(
    ("name", "message"), [(" \n ", "Ponle un nombre"), ("a" * 61, "demasiado largo"), ("OPORTO", "Ya hay un viaje")]
)
def test_names_that_do_not_work(name, message, photos):
    add_trip(photos("Uno"), "Oporto")
    with pytest.raises(UserError, match=message):
        add_trip(photos("Dos"), name)


def test_a_new_folder_in_samples_never_shares_the_cache_of_an_added_trip(photos):
    added = photos("Fotos")
    add_trip(added, "Oporto")
    late = photos(paths.SAMPLES / "oporto")
    assert photo_folders() == [added]
    with pytest.raises(UserError, match="cambia el nombre de la carpeta"):
        paths.cache_dir(late)


@pytest.mark.parametrize("name", ["León", "león", unicodedata.normalize("NFD", "León")])
def test_adding_a_folder_of_samples_never_takes_the_key_of_another_trip(name, photos):
    added = photos("disco/DCIM")
    add_trip(added, "León")
    late = photos(paths.SAMPLES / name)
    key = add_trip(known_folder(late), "Otro León")
    assert key == "Otro León" and paths.cache_dir(late) != paths.cache_dir(added)
    assert {name_of(p) for p in photo_folders()} == {"León", "Otro León"}


def test_a_folder_of_samples_with_a_reserved_name_can_be_used(photos):
    folder = photos(paths.SAMPLES / "Music")
    assert add_trip(folder, "Festival") == "Festival"
    assert paths.cache_dir(folder) == paths.CACHE / "Festival"


def test_what_was_done_from_the_terminal_is_kept(photos):
    """Antes de añadirla, una carpeta de fuera tiene su caché por su nombre. Solo si es la suya."""
    mine, other = photos("uno/Oporto"), photos("dos/Oporto")
    write_json(paths.CACHE / "Oporto" / "assets.json", {"folder": paths.rel(mine)})
    assert add_trip(other, "Con Ana") == "Con Ana"
    assert add_trip(mine, "Verano") == "Oporto" and in_cache(mine, "assets.json")


def test_the_terminal_may_have_written_the_path_another_way(photos, workspace):
    folder = photos("disco/Fotos/Oporto")
    try:
        (workspace / "enlace").symlink_to(folder.parent, target_is_directory=True)
    except OSError:
        pytest.skip("este sistema no deja crear enlaces")
    write_json(paths.CACHE / "Oporto" / "assets.json", {"folder": str(workspace / "enlace" / "Oporto")})
    assert add_trip(folder, "Verano") == "Oporto"


def test_a_place_that_does_not_answer_hides_only_its_trip(photos, monkeypatch):
    far, near = photos("red/Fotos"), photos(paths.SAMPLES / "Braga")
    add_trip(far, "Oporto")
    real = os.stat

    def stat(path, *args, **kwargs):
        if isinstance(path, str | Path) and "red" in Path(path).parts:
            raise OSError(errno.EHOSTDOWN, "el servidor no responde")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", stat)
    monkeypatch.setattr(os.path, "isdir", genericpath.isdir)  # en Windows no pasa por os.stat
    assert photo_folders() == [near]


def test_old_results_are_not_taken_for_those_of_a_new_trip(photos):
    paths.OUTPUT.mkdir()
    (paths.OUTPUT / "Roma_vacaciones_vertical.mp4").write_bytes(b"x")
    assert add_trip(photos("Fotos"), "Roma") == "Roma 2"


def test_a_trip_is_the_same_through_a_link(photos, workspace, monkeypatch):
    folder = photos("disco/fotos/Braga")
    link = workspace / "enlace"
    try:
        link.symlink_to(folder.parent, target_is_directory=True)
    except OSError:
        pytest.skip("este sistema no deja crear enlaces")
    key = add_trip(folder, "Braga con Ana")
    assert key_of(link / "Braga") == key
    monkeypatch.setattr(paths, "ROOT", workspace)
    assert paths.typed("enlace/Braga") == '"enlace/Braga"', "como lo teclea el usuario"


def test_two_trips_added_at_once_do_not_overwrite_each_other(photos):
    folders = [photos(f"disco {k}/Fotos") for k in range(8)]
    with ThreadPoolExecutor(8) as pool:
        keys = list(pool.map(add_trip, folders, [f"Oporto{'.' * k}" for k in range(8)]))
    assert len(set(keys)) == len(photo_folders()) == 8


def test_folders_that_are_not_a_trip(photos, workspace, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: workspace / "casa")
    (workspace / "casa" / "vacía").mkdir(parents=True)
    for folder, message in {
        workspace / "casa": "mucho más que un viaje",
        Path(workspace.anchor): "mucho más que un viaje",
        paths.SAMPLES: "mucho más que un viaje",
        paths.ROOT / "src": "de la propia app",
        paths.DERIVED: "de la propia app",
        workspace / "casa" / "vacía": "no hay fotos",
    }.items():
        with pytest.raises(UserError, match=message):
            check_folder(folder)
    assert check_folder(photos(paths.SAMPLES / "Viaje")) == 1


def test_a_folder_the_system_protects_is_explained(photos, monkeypatch):
    folder = photos("Fotos")

    def refuse(self):
        raise PermissionError

    monkeypatch.setattr(Path, "iterdir", refuse)
    with pytest.raises(UserError, match="no deja leer"):
        check_folder(folder)


def test_a_trip_on_a_disconnected_disk_is_not_listed_but_not_forgotten(photos):
    folder = photos("disco/Fotos")
    key = add_trip(folder, "Oporto")
    folder.rename(folder.with_name("fuera"))
    assert photo_folders() == [] and key_of(folder) == key
    folder.with_name("fuera").rename(folder)
    assert photo_folders() == [folder]
