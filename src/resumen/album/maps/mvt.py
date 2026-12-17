"""Lector de teselas vectoriales (MVT), sin dependencias."""

from __future__ import annotations

import gzip
import struct
from collections.abc import Iterator

import numpy as np

#: Lo que se guarda de cada cuadro. Las calles, de menor a mayor: en ese orden se pintan.
ROADS = ("path", "minor", "tertiary", "secondary", "primary", "motorway")
KINDS = ("green", "water", "river", *ROADS)
AREAS = ("green", "water")
_ROAD_OF = {
    "motorway": "motorway",
    "trunk": "motorway",
    "primary": "primary",
    "secondary": "secondary",
    "tertiary": "tertiary",
    "minor": "minor",
    "service": "path",
    "path": "path",
    "track": "path",
    "pier": "path",
}


# --- lector de teselas -------------------------------------------------------------------


def _varint(b: bytes, at: int) -> tuple[int, int]:
    out = shift = 0
    while True:
        c = b[at]
        at += 1
        out |= (c & 0x7F) << shift
        if c < 0x80:
            return out, at
        shift += 7


def _fields(b: bytes) -> Iterator[tuple[int, int | bytes]]:
    """(número, valor) de cada campo de un mensaje protobuf."""
    at = 0
    while at < len(b):
        key, at = _varint(b, at)
        wire = key & 7
        if wire == 0:
            v, at = _varint(b, at)
        elif wire == 2:
            n, at = _varint(b, at)
            v, at = b[at : at + n], at + n
        elif wire in (1, 5):
            n = 8 if wire == 1 else 4
            v, at = b[at : at + n], at + n
        else:
            raise ValueError(f"tesela: tipo de campo {wire} desconocido")
        yield key >> 3, v


def _packed(b: bytes) -> list[int]:
    out, at = [], 0
    while at < len(b):
        v, at = _varint(b, at)
        out.append(v)
    return out


def _value(b: bytes):
    for n, v in _fields(b):
        if n == 1:
            return v.decode("utf-8", "replace")
        if n in (2, 3):
            return struct.unpack("<f" if n == 2 else "<d", v)[0]
        return v
    return None


def _geometry(cmds: list[int]) -> list[list[tuple[int, int]]]:
    """Partes (líneas o anillos) de una figura, en unidades del cuadro."""
    parts: list[list[tuple[int, int]]] = []
    x = y = at = 0
    while at < len(cmds):
        op, n = cmds[at] & 7, cmds[at] >> 3
        at += 1
        if op == 7:  # cerrar: los anillos se cierran solos
            continue
        for _ in range(n):
            a, b = cmds[at], cmds[at + 1]
            at += 2
            x += (a >> 1) ^ -(a & 1)
            y += (b >> 1) ^ -(b & 1)
            if op == 1:
                parts.append([(x, y)])
            else:
                parts[-1].append((x, y))
    return parts


def _kind(layer: str, tags: dict) -> str | None:
    cls = tags.get("class")
    if tags.get("brunnel") == "tunnel":
        return None  # metro, túneles y ríos enterrados no se ven
    if layer == "water":
        return "water"
    if layer == "waterway":
        return "river" if cls in ("river", "canal") else None
    if layer == "landcover":
        return "green" if cls in ("grass", "wood") else None
    if layer == "transportation":
        # Las peatonales vienen como «path», pero en un casco histórico son las calles
        return "minor" if tags.get("subclass") == "pedestrian" else _ROAD_OF.get(cls)
    return None


def read_tile(data: bytes) -> dict[str, list[np.ndarray]]:
    """Las figuras de un cuadro por tipo (`KINDS`), en 0–1 desde su esquina superior izquierda."""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    out: dict[str, list[np.ndarray]] = {k: [] for k in KINDS}
    for n, layer in _fields(data):
        if n != 3:
            continue
        name, extent, feats, keys, values = "", 4096, [], [], []
        for k, v in _fields(layer):
            if k == 1:
                name = v.decode()
            elif k == 2:
                feats.append(v)
            elif k == 3:
                keys.append(v.decode())
            elif k == 4:
                values.append(v)
            elif k == 5:
                extent = v
        if name not in ("water", "waterway", "landcover", "transportation"):
            continue
        values = [_value(v) for v in values]
        for f in feats:
            tags, shape, geom = [], 0, b""
            for k, v in _fields(f):
                if k == 2:
                    tags = _packed(v)
                elif k == 3:
                    shape = v
                elif k == 4:
                    geom = v
            kind = _kind(name, {keys[a]: values[b] for a, b in zip(tags[::2], tags[1::2])})
            if kind is None or shape != (3 if kind in AREAS else 2):
                continue
            least = 3 if shape == 3 else 2
            out[kind] += [np.array(p, dtype=float) / extent for p in _geometry(_packed(geom)) if len(p) >= least]
    return out
