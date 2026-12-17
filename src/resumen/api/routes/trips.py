"""Añadir viajes: el usuario elige la carpeta en una ventana del sistema y le pone nombre.

La web no manda rutas: recibe el código de la última elección y lo devuelve con el nombre.
"""

from __future__ import annotations

from fastapi import APIRouter

from resumen.core.errors import UserError
from resumen.core.trips import name_of, same_folder
from resumen.photos.folders import photo_folders
from resumen.photos.trips import add_trip

from ..folder_choice import cancel_choice, find_choice, start_choice
from ..schemas import TripBody

router = APIRouter(prefix="/api/trips")


@router.post("/folder-choice")
def open_window() -> dict:
    """Abre la ventana en este ordenador. Cómo va se pregunta con el código que devuelve."""
    return {"code": start_choice("Elige la carpeta con las fotos del viaje").code}


@router.get("/folder-choice/{code}")
def get_choice(code: str) -> dict:
    choice = find_choice(code)
    if choice is None:  # se ha abierto otra después, o la app se ha reiniciado
        return {"status": "cancelled"}
    if choice.status == "error":
        raise UserError(choice.error)
    if choice.status != "chosen":
        return {"status": choice.status}
    folder = choice.folder
    return {
        "status": "chosen",
        "code": code,
        "folder": folder.name or str(folder),  # la raíz de un disco de Windows no tiene nombre
        "path": str(folder),
        "photos": choice.photos,
        "trip": next((name_of(p) for p in photo_folders() if same_folder(p, folder)), None),  # si ya está en la lista
    }


@router.delete("/folder-choice/{code}")
def close_window(code: str) -> dict:
    cancel_choice(code)
    return {"status": "cancelled"}


@router.post("")
def post_trip(body: TripBody) -> dict:
    """Añade el viaje (o le cambia el nombre, si la carpeta ya estaba) y devuelve su clave."""
    choice = find_choice(body.code)
    if choice is None or choice.folder is None:
        raise UserError("Vuelve a elegir la carpeta.")
    return {"name": add_trip(choice.folder, body.name)}
