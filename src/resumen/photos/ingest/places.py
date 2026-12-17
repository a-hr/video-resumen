"""Ciudad y región de cada coordenada, sin red (reverse_geocoder)."""

from __future__ import annotations

from importlib import resources


def place_names(coords: list[tuple[float, float]]) -> list[dict]:
    if not coords:
        return []
    import reverse_geocoder as rg

    # La biblioteca abriría su lista de ciudades con la codificación del sistema: en Windows,
    # los acentos saldrían mal. El buscador se crea una vez y se reutiliza.
    with (resources.files(rg) / rg.RG_FILE).open(encoding="utf-8", newline="") as cities:
        res = rg.RGeocoder(mode=1, verbose=False, stream=cities).query(coords)
    return [{"city": r["name"], "region": r["admin1"], "country": r["cc"]} for r in res]
