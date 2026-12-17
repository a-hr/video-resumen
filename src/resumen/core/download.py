"""Descargas únicas de datos y modelos públicos."""

from __future__ import annotations

import hashlib
import urllib.request
from http.client import HTTPResponse
from pathlib import Path

from .files import atomic_path

USER_AGENT = "resumen-album/0.1"  # genérico: no identifica a nadie


def _open(url: str, timeout: float) -> HTTPResponse:
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout)


def fetch(url: str, timeout: float, max_bytes: int) -> bytes:
    """El contenido en memoria (ficheros pequeños)."""
    with _open(url, timeout) as r:
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise RuntimeError(f"{url} ocupa más de {max_bytes / 1e6:.0f} MB")
    return data


def download(url: str, dest: Path, max_bytes: int, timeout: float = 60, sha256: str | None = None) -> None:
    """A un fichero, que solo aparece cuando está entero (y es el que se esperaba, con `sha256`)."""
    with _open(url, timeout) as r, atomic_path(dest) as tmp:
        size = int(r.headers.get("Content-Length") or 0)
        done, digest = 0, hashlib.sha256()
        with tmp.open("wb") as f:
            while size <= max_bytes and (chunk := r.read(1 << 20)):
                done += len(chunk)
                if done > max_bytes:
                    break
                digest.update(chunk)
                f.write(chunk)
        if max(size, done) > max_bytes:
            raise RuntimeError(f"{url} ocupa {max(size, done) / 1e6:.0f} MB (máximo {max_bytes / 1e6:.0f} MB)")
        if size and done != size:  # `read` no avisa de que la conexión se ha cortado
            raise OSError(f"La descarga de {url} se ha cortado")
        if sha256 and digest.hexdigest() != sha256:
            raise RuntimeError(f"{url} no es el fichero esperado")
