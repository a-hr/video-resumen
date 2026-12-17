"""Volcado de GeoNames de un país: se descarga una vez y se guarda solo lo que sirve para nombrar.

La petición solo revela el país, nunca coordenadas ni fotos. Queda en .cache/geo/<CC>-<versión>.npz.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable
from pathlib import Path

import numpy as np

from resumen.core import paths
from resumen.core.download import download
from resumen.core.text import fold_name

GEO_VERSION = "g3"

BARRIO, TOWN, LANDMARK = 0, 1, 2
# fmt: off
TOWN_CODES = {"PPL", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLA5", "PPLC", "PPLL", "PPLF", "PPLG", "PPLS"}
BARRIO_CODES = {"PPLX"}
# Monumentos y lugares con nombre que pueden titular una escena (peso = cuánto «suenan» por tipo)
LANDMARK_WEIGHT = {
    **dict.fromkeys([
        "CSTL", "MNMT", "CTHL", "MSTY", "MUS", "PAL", "TOWR", "LTHSE", "RUIN", "AMTH", "HSTS", "ANS", "OBPT",
        "GRTO", "CAVE", "BCH", "CAPE", "WTRF", "VLC", "PK", "ARCH", "FT", "TMPL", "SHRN", "WALLA",
    ], 1.0),
    **dict.fromkeys([
        "SQR", "BDG", "GDN", "PRK", "PIER", "MAR", "HBR", "BAY", "COVE", "PT", "CLF", "HLL", "MT", "THTR",
        "OPRA", "MKT", "LK", "BCHS", "ZOO", "PRMN", "CVNT", "MSQE", "SYG", "LIBR",
    ], 0.7),
    "CH": 0.4,
}
# Idioma local por país: si un monumento no tiene nombre en español, mejor el local que el
# inglés que GeoNames suele usar como principal («Spanish Steps» → «Scalinata di Piazza di Spagna»)
LOCAL_LANG = {
    "IT": "it", "VA": "it", "SM": "it", "PT": "pt", "BR": "pt", "FR": "fr", "MC": "fr", "DE": "de", "AT": "de",
    "NL": "nl", "HR": "hr", "SI": "sl", "CZ": "cs", "PL": "pl", "DK": "da", "SE": "sv", "NO": "no", "FI": "fi",
    "HU": "hu", "RO": "ro", "TR": "tr",
}
# fmt: on
# Lo que se guarda de cada sitio (más `name_es` y `name_local`)
COLUMNS = {
    "name": str,
    "code": str,
    "kind": np.int8,
    "lat": np.float64,
    "lon": np.float64,
    "population": np.int64,
    "fame": np.int32,
    "ascii": str,
    "alts": str,
}


def ensure_country(cc: str, cfg: dict, log: Callable[[str], None]) -> Path | None:
    """Ruta al .npz filtrado del país, descargándolo la primera vez. None si no se puede."""
    out = paths.GEO / f"{cc}-{GEO_VERSION}.npz"
    if out.exists():
        return out
    paths.GEO.mkdir(parents=True, exist_ok=True)
    for old in paths.GEO.glob(f"{cc}-g*.npz"):  # versiones anteriores
        old.unlink()
    max_bytes = int(cfg["max_download_mb"] * 1e6)
    main, alt = paths.GEO / f"{cc}.zip", paths.GEO / f"{cc}-alt.zip"
    try:
        log(f"Descargando nomenclátor de GeoNames para {cc} (solo una vez)")
        download(f"{cfg['source']}/{cc}.zip", main, max_bytes)
        try:
            download(f"{cfg['source']}/alternatenames/{cc}.zip", alt, max_bytes)
            alt_lines = _read_zip_txt(alt, cc)
        except Exception as e:  # sin nombres en español no pasa nada
            log(f"Sin nombres alternativos para {cc}: {e}")
            alt_lines = None
        data = parse_country(_read_zip_txt(main, cc), alt_lines, LOCAL_LANG.get(cc))
        part = out.with_name(f"{out.stem}.part.npz")
        np.savez_compressed(part, **data)
        part.replace(out)
        return out
    except Exception as e:
        log(f"Sin nomenclátor para {cc} ({e}): se usarán solo las ciudades")
        return None
    finally:
        main.unlink(missing_ok=True)
        alt.unlink(missing_ok=True)


def _kind(code: str) -> int | None:
    if code in BARRIO_CODES:
        return BARRIO
    if code in TOWN_CODES:
        return TOWN
    return LANDMARK if code in LANDMARK_WEIGHT else None


def parse_country(main_lines, alt_lines, local_lang: str | None = None) -> dict[str, np.ndarray]:
    """Filtra el volcado de un país a barrios, poblaciones y monumentos.

    Guarda la fama (nº de nombres alternativos), el nombre en español y en el idioma local
    y, para poblaciones conocidas, sus nombres alternativos (para reconocer «Mantova» como
    «Mantua»). Entre varios nombres en español gana el preferido y, a igualdad, el que más
    se parece al principal («Castillo Sant'Angelo» antes que «Mausoleo de Adriano»).
    """
    rows: dict[str, tuple] = {}
    for line in main_lines:
        f = line.rstrip("\n").split("\t")
        if len(f) < 15:
            continue
        code = f[7]
        if (kind := _kind(code)) is None:
            continue
        alts = [x for x in f[3].split(",") if x]
        keep_alts = "|".join(alts) if kind == TOWN and len(alts) >= 3 else ""
        rows[f[0]] = (f[1], code, kind, float(f[4]), float(f[5]), int(f[14] or 0), len(alts), f[2], keep_alts)
    best: dict[tuple[str, str], tuple[tuple, str]] = {}  # (geonameid, idioma) → (rango, nombre)
    for line in alt_lines or ():
        f = line.rstrip("\n").split("\t")
        if len(f) < 8 or f[1] not in rows or f[2] not in ("es", local_lang):
            continue
        if f[6] == "1" or f[7] == "1":  # coloquial o histórico
            continue
        rank = (f[4] == "1", len(_tokens(f[3]) & _tokens(rows[f[1]][0])))
        key = (f[1], f[2])
        if key not in best or rank > best[key][0]:
            best[key] = (rank, f[3])
    cols = zip(*rows.values()) if rows else [()] * len(COLUMNS)
    return {
        **{name: np.array(col, dtype=dtype) for (name, dtype), col in zip(COLUMNS.items(), cols)},
        "name_es": np.array([best.get((i, "es"), (0, ""))[1] for i in rows], dtype=str),
        "name_local": np.array([best.get((i, local_lang), (0, ""))[1] if local_lang else "" for i in rows], dtype=str),
    }


def _read_zip_txt(path: Path, cc: str):
    with zipfile.ZipFile(path) as z:
        with z.open(f"{cc}.txt") as raw:
            yield from io.TextIOWrapper(raw, encoding="utf-8")


def _tokens(s: str) -> set[str]:
    return {t for t in "".join(c if c.isalnum() else " " for c in fold_name(s)).split() if len(t) > 2}
