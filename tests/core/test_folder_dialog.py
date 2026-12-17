"""La ventana para elegir carpeta, con programas de mentira en su lugar."""

import sys
import threading
from pathlib import Path

import pytest

from resumen.core import folder_dialog
from resumen.core.errors import UserError


def choose():
    return folder_dialog.wait_for_folder(folder_dialog.open_dialog("Elige"))


@pytest.fixture
def window(monkeypatch):
    """Cambia la ventana por un programa de Python."""

    def use(code: str) -> None:
        monkeypatch.setattr(folder_dialog, "command", lambda prompt: [sys.executable, "-c", code])

    return use


def test_the_chosen_folder(window):
    window("print('/fotos/Mi viaje ')")
    assert choose() == Path("/fotos/Mi viaje ")


def test_nothing_chosen(window):
    window("")
    assert choose() is None


@pytest.mark.parametrize(
    ("platform", "code", "err", "cancelled"),
    [
        ("darwin", 1, "execution error: User canceled. (-128)", True),
        ("darwin", 1, "execution error: otra cosa (-1743)", False),
        ("linux", 1, "", True),
        ("linux", 255, "cannot open display", False),
        ("win32", 1, "Add-Type : no se encuentra", False),
    ],
)
def test_cancelling_is_not_failing(platform, code, err, cancelled):
    assert folder_dialog._cancelled(code, err, platform) == cancelled


def test_a_window_that_cannot_open_is_explained(window, monkeypatch):
    window("import sys; sys.exit('sin pantalla')")
    monkeypatch.setattr(folder_dialog, "_cancelled", lambda code, err: False)
    with pytest.raises(UserError, match="sin pantalla"):
        choose()
    monkeypatch.setattr(folder_dialog, "command", lambda prompt: ["programa-que-no-existe"])
    with pytest.raises(UserError, match="No se ha podido abrir"):
        choose()


def waiting_for(window) -> tuple[threading.Thread, list]:
    got = []
    thread = threading.Thread(target=lambda: got.append(folder_dialog.wait_for_folder(window)))
    thread.start()
    return thread, got


def test_a_second_window_closes_the_first(window):
    window("import time; time.sleep(60)")
    thread, got = waiting_for(folder_dialog.open_dialog("Elige"))
    window("print('/fotos')")
    assert choose() == Path("/fotos")
    thread.join(10)
    assert got == [None]


def test_closing_the_window_is_like_cancelling(window):
    window("import time; time.sleep(60)")
    mine = folder_dialog.open_dialog("Elige")
    thread, got = waiting_for(mine)
    folder_dialog.close_dialog(which=object())
    assert mine.poll() is None, "no es la que se pedía cerrar"
    folder_dialog.close_dialog(mine)
    thread.join(10)
    assert got == [None] and mine.poll() is not None
    folder_dialog.close_dialog()


def test_each_system_has_its_window(monkeypatch):
    assert folder_dialog.command("Elige", "darwin")[0] == "osascript"
    assert "Elige l''una" in folder_dialog.command("Elige l'una", "win32")[-1]
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(folder_dialog.shutil, "which", lambda name: f"/bin/{name}" if name == "kdialog" else None)
    assert folder_dialog.command("Elige", "linux")[0] == "/bin/kdialog"
    monkeypatch.delenv("DISPLAY")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    with pytest.raises(UserError, match="zenity"):
        folder_dialog.command("Elige", "linux")
