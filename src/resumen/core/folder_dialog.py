"""La ventana del sistema para elegir una carpeta.

El navegador no dice dónde está una carpeta: solo deja subir una copia, y un viaje ocupa varios GB.
Como la app corre en el mismo ordenador, la ventana la abre ella. Además, así solo se puede añadir una
carpeta que alguien ha elegido delante de la pantalla: por la API no entra ninguna ruta.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from .errors import UserError

APPLE_SCRIPT = """on run argv
    tell current application to activate
    POSIX path of (choose folder with prompt (item 1 of argv) default location (path to pictures folder))
end run"""

# La ventana de detrás, invisible, es para que la de elegir salga por delante del navegador
POWERSHELL = """$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form -Property @{{ TopMost = $true; ShowInTaskbar = $false; Opacity = 0 }}
$owner.Show(); $owner.Activate()
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = '{prompt}'
if ($dialog.ShowDialog($owner) -eq 'OK') {{ [Console]::Out.Write($dialog.SelectedPath) }}"""

_guard = threading.RLock()
_open: subprocess.Popen | None = None


def command(prompt: str, platform: str = sys.platform) -> list[str]:
    """La orden que abre la ventana y escribe la ruta elegida."""
    if platform == "darwin":
        return ["osascript", "-e", APPLE_SCRIPT, prompt]
    if platform == "win32":
        script = POWERSHELL.format(prompt=prompt.replace("'", "''"))
        return ["powershell", "-NoProfile", "-STA", "-Command", script]
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        if path := shutil.which("zenity"):
            return [path, "--file-selection", "--directory", f"--title={prompt}"]
        if path := shutil.which("kdialog"):
            return [path, "--title", prompt, "--getexistingdirectory", str(Path.home())]
    raise UserError(
        "No hay con qué abrir la ventana para elegir carpeta. Instala zenity (o kdialog), "
        "o copia las fotos en una carpeta dentro de samples/ y recarga la página."
    )


def open_dialog(prompt: str) -> subprocess.Popen:
    """Abre la ventana y vuelve enseguida; cierra la que hubiera de antes."""
    global _open
    cmd = command(prompt)
    with _guard:
        close_dialog()
        try:
            _open = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                encoding="utf-8", errors="replace",
            )  # fmt: skip
        except OSError as e:
            raise UserError(f"No se ha podido abrir la ventana para elegir carpeta: {e}") from e
        return _open


def close_dialog(which: subprocess.Popen | None = None) -> None:
    """Cierra la ventana abierta, si la hay (con `which`, solo si es esa)."""
    global _open
    with _guard:
        if _open and which in (None, _open):
            _open.terminate()
            _open = None


def wait_for_folder(window: subprocess.Popen) -> Path | None:
    """Espera a que el usuario elija. None si cancela o si la ventana se cierra desde aquí."""
    global _open
    out, err = window.communicate()
    with _guard:
        closed = _open is not window
        if not closed:
            _open = None
    if closed or _cancelled(window.returncode, err):
        return None
    if window.returncode:
        raise UserError(f"No se ha podido abrir la ventana para elegir carpeta: {err.strip()[-300:]}")
    chosen = out.strip("\r\n")
    return Path(chosen) if chosen else None


def _cancelled(code: int, err: str, platform: str = sys.platform) -> bool:
    if platform == "darwin":
        return code < 0 or "-128" in err  # userCanceledErr
    return platform != "win32" and code == 1
