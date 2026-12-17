import pytest

from resumen.core import paths
from resumen.core.download import download
from resumen.core.errors import UserError
from resumen.core.files import atomic_path, replace_file
from resumen.core.locks import folder_lock


def test_atomic_path_replaces_only_when_everything_goes_well(tmp_path):
    dest = tmp_path / "nueva" / "datos.json"
    with atomic_path(dest) as tmp:
        tmp.write_text("uno")
        assert not dest.exists() and tmp.suffix == ".json"
    with pytest.raises(OSError), atomic_path(dest) as tmp:
        tmp.write_text("dos, a medias")
        raise OSError
    assert dest.read_text() == "uno" and list(dest.parent.iterdir()) == [dest]


def test_replace_waits_while_windows_has_the_file_open(tmp_path, monkeypatch):
    tmp, dest = tmp_path / "a", tmp_path / "b"
    tmp.write_text("nuevo")
    real, failures = type(tmp).replace, iter([PermissionError, PermissionError])

    def replace(self, other):
        for e in failures:
            raise e
        return real(self, other)

    monkeypatch.setattr(type(tmp), "replace", replace)
    replace_file(tmp, dest)
    assert dest.read_text() == "nuevo"


def test_folder_names_the_app_uses_are_rejected():
    for name in ("derived", "Music"):
        with pytest.raises(UserError, match="no se puede llamar"):
            paths.cache_dir(f"samples/{name}")


def test_cache_dir_is_the_folder_name_and_is_not_created(workspace):
    assert paths.cache_dir("samples/Viaje/") == paths.cache_dir("Viaje") == paths.CACHE / "Viaje"
    assert not (paths.CACHE / "Viaje").exists()


class _Response:
    def __init__(self, data: bytes, size: int):
        self.headers, self.chunks = {"Content-Length": str(size)}, [data, b""]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n):
        return self.chunks.pop(0)


@pytest.mark.parametrize(
    ("data", "size", "sha", "error"),
    [
        (b"a medias", 100, None, "se ha cortado"),
        (b"muy largo" * 10, 90, None, "máximo"),
        (b"otro", 4, "0" * 64, "no es el fichero esperado"),
    ],
)
def test_bad_downloads_leave_nothing(tmp_path, monkeypatch, data, size, sha, error):
    monkeypatch.setattr("resumen.core.download._open", lambda url, timeout: _Response(data, size))
    max_bytes = 50 if size == 90 else 1000
    with pytest.raises((OSError, RuntimeError), match=error):
        download("https://ejemplo.test/f.bin", tmp_path / "f.bin", max_bytes, sha256=sha)
    assert list(tmp_path.iterdir()) == []


def test_locks_are_per_folder_and_reentrant():
    lock = folder_lock("samples/A")
    assert lock is folder_lock("samples/A/") and lock is not folder_lock("samples/B")
    assert lock is not folder_lock("samples/A", "render")
    with lock, folder_lock("samples/A"):
        pass
