"""Cliente de la API para los tests, y esperar a que un trabajo acabe."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from resumen.api import app

client = TestClient(app)


def wait(job: dict, seconds: float = 120) -> dict:
    """La instantánea del trabajo cuando termina."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        snap = client.get(f"/api/jobs/{job['id']}").json()
        if snap["status"] != "running":
            return snap
        time.sleep(0.05)
    raise AssertionError(f"el trabajo no termina: {snap}")
