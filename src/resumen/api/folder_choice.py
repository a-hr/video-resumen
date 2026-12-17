"""La carpeta que se está eligiendo en la ventana del sistema. La web pregunta cada poco cómo va.

No se contesta de una vez al elegir porque Safari corta las peticiones que pasan de un minuto sin respuesta.
"""

from __future__ import annotations

import subprocess
import threading
import traceback
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from resumen.core.errors import UserError
from resumen.core.folder_dialog import close_dialog, open_dialog, wait_for_folder
from resumen.photos.trips import check_folder, known_folder


@dataclass
class FolderChoice:
    window: subprocess.Popen
    code: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: Literal["open", "chosen", "cancelled", "error"] = "open"
    folder: Path | None = None
    photos: int = 0
    error: str | None = None

    def wait(self) -> None:
        try:
            chosen = wait_for_folder(self.window)
            if chosen is None:
                self.status = "cancelled"
                return
            folder = known_folder(chosen)
            self.photos = check_folder(folder)
            self.folder, self.status = folder, "chosen"
            _keep(self)
        except Exception as e:  # el mensaje llega a la interfaz
            self.error, self.status = str(e) or e.__class__.__name__, "error"
            if not isinstance(e, UserError):
                traceback.print_exc()


_last: FolderChoice | None = None
_last_chosen: FolderChoice | None = None  # sigue valiendo si se abre otra ventana y se cancela


def _keep(choice: FolderChoice) -> None:
    global _last_chosen
    if choice is _last:
        _last_chosen = choice


def start_choice(prompt: str) -> FolderChoice:
    global _last
    choice = _last = FolderChoice(open_dialog(prompt))
    threading.Thread(target=choice.wait, daemon=True, name="elegir-carpeta").start()
    return choice


def find_choice(code: str) -> FolderChoice | None:
    """La última que se ha abierto, o la última en la que se eligió una carpeta que vale."""
    return next((c for c in (_last, _last_chosen) if c and c.code == code), None)


def cancel_choice(code: str) -> None:
    if choice := find_choice(code):
        close_dialog(choice.window)
