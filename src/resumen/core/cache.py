"""Caché SQLite de features por fichero y extractor.

Cada extractor (calidad, caras, CLIP, movimiento…) guarda su resultado con su propia
versión: cambiar un extractor solo invalida lo suyo. La clave del fichero ya incluye
ruta + mtime + tamaño (ver paths.file_key).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

import numpy as np

from resumen.core import paths


class FeatureCache:
    def __init__(self, path: Path | None = None):
        paths.CACHE.mkdir(parents=True, exist_ok=True)
        # WAL y una espera larga: la web y la CLI pueden analizar a la vez
        self._conn = sqlite3.connect(path or paths.CACHE / "features.sqlite", timeout=60, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS features ("
                " key TEXT, extractor TEXT, version TEXT, data TEXT, blob BLOB,"
                " PRIMARY KEY (key, extractor))"
            )
            self._conn.commit()

    def get(self, key: str, extractor: str, version: str) -> tuple[Any, bytes | None] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT version, data, blob FROM features WHERE key=? AND extractor=?",
                (key, extractor),
            ).fetchone()
        if row is None or row[0] != version:
            return None
        return json.loads(row[1]), row[2]

    def put(self, key: str, extractor: str, version: str, data: Any, blob: bytes | None = None):
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO features VALUES (?,?,?,?,?)",
                (key, extractor, version, json.dumps(data), blob),
            )
            self._conn.commit()

    def get_array(self, key: str, extractor: str, version: str) -> np.ndarray | None:
        hit = self.get(key, extractor, version)
        if hit is None or hit[1] is None:
            return None
        return np.frombuffer(hit[1], dtype=np.float32).copy()

    def put_array(self, key: str, extractor: str, version: str, arr: np.ndarray):
        self.put(key, extractor, version, {"shape": list(arr.shape)}, np.asarray(arr, dtype=np.float32).tobytes())
