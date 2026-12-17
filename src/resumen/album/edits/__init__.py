"""Ediciones del usuario sobre el álbum: `.cache/<carpeta>/album_overrides.json`.

Son **restricciones, no parches**: el libro se reconstruye siempre entero y de forma
determinista a partir de los datos y de este documento (por eso deshacer es volver al
documento anterior).

Dos modos de elegir fotos:
- **automático** (`selection` = null): elige la curación; `photos` fija o excluye (CLI).
- **manual** (`selection` = lista): el álbum lleva exactamente esas fotos, sin reservas. El
  primer cambio hecho en la web lo activa con el libro tal como se ve (`freeze`): fotos,
  papeles y **todos los pliegos** (`spreads`). Cada edición toca solo el pliego afectado y los
  demás se conservan; tras cada reconstrucción se vuelve a escribir lo que ha quedado
  (`sync_book`). Un pliego `pinned` es el que el usuario ha fijado a propósito: es el último
  que la maqueta suelta, y sobrevive a «recolocar».

Todo se referencia por **id de foto** (nunca por nº de capítulo, escena o pliego, que cambian
al reconstruir): el nombre de una escena se guarda con una foto suya, un pie con la primera
foto de su página y un pliego con las fotos de cada hueco.

Aquí solo hay lógica pura; `apply_op` recibe story.json, album.json y una función que busca la
mejor maqueta para unas fotos.
"""

from .apply import (
    BestLayout,
    EditError,
    apply_op,
)
from .document import (
    EDITS_FILE,
    Edits,
    HeldSpread,
    ManualCrop,
    Roles,
    load_edits,
    save_edits,
)
from .operations import (
    LAYOUT_ONLY,
    AddToSpread,
    ArrangeSpread,
    Include,
    LockSpread,
    Op,
    Relayout,
    Remove,
    Replace,
    Reset,
    SetCrop,
    SetFrames,
    SetPages,
    SetRole,
    SetStyle,
    SetTemplate,
    SetText,
)
from .snapshot import (
    freeze,
    held_of,
    home_scenes,
    median_ts,
    photo_elements,
    placed_ids,
    sync_book,
    timestamps,
)

__all__ = [
    "AddToSpread",
    "ArrangeSpread",
    "BestLayout",
    "EDITS_FILE",
    "EditError",
    "Edits",
    "HeldSpread",
    "Include",
    "LAYOUT_ONLY",
    "LockSpread",
    "ManualCrop",
    "Op",
    "Relayout",
    "Remove",
    "Replace",
    "Reset",
    "Roles",
    "SetCrop",
    "SetFrames",
    "SetPages",
    "SetRole",
    "SetStyle",
    "SetTemplate",
    "SetText",
    "apply_op",
    "freeze",
    "held_of",
    "home_scenes",
    "load_edits",
    "median_ts",
    "photo_elements",
    "placed_ids",
    "save_edits",
    "sync_book",
    "timestamps",
]
