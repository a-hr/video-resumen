"""Arrancar la app: un solo proceso, o API y Vite con recarga para desarrollar."""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Callable, Iterator

import uvicorn

from resumen.core import paths
from resumen.core.errors import UserError

from . import web

HOST = "127.0.0.1"  # nunca otra: la API da acceso a las fotos sin contraseña
WINDOWS = sys.platform == "win32"


def check_port(port: int) -> None:
    """Falla con un mensaje claro si ya hay algo escuchando, o el sistema no deja usarlo."""
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex((HOST, port)) == 0:
            raise UserError(
                f"El puerto {port} está ocupado. Puede que la app ya esté en marcha: prueba {url(port)}. "
                f"Si no, usa otro: `uv run resumen serve --port {port + 10}`."
            )
    with socket.socket() as s:
        if not WINDOWS:  # como uvicorn: si no, fallaría unos segundos después de cerrar la app
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((HOST, port))
        except OSError as e:
            raise UserError(f"No se puede usar el puerto {port} ({e.strerror}): prueba otro con --port.") from e


def url(port: int) -> str:
    return f"http://{HOST}:{port}"


def serve(port: int, open_browser: bool, say: Callable[[str], None]) -> None:
    """La web compilada y la API en un solo proceso, hasta Ctrl+C."""
    check_port(port)
    web.build(say)
    # Al cerrar no se espera a las conexiones de progreso: durarían lo que el trabajo en marcha
    server = uvicorn.Server(
        uvicorn.Config("resumen.api:app", host=HOST, port=port, log_level="warning", timeout_graceful_shutdown=2)
    )

    def announce() -> None:
        while not server.started:
            time.sleep(0.1)
        say(f"[bold green]Lista en {url(port)}[/] (para parar, Ctrl+C)")
        if open_browser:
            webbrowser.open(url(port))

    threading.Thread(target=announce, daemon=True).start()
    with contextlib.suppress(KeyboardInterrupt):
        server.run()


def serve_dev(port: int, web_port: int, open_browser: bool, say: Callable[[str], None]) -> None:
    """API con recarga y Vite, cada uno en su proceso. Cuando uno termina, se para el otro."""
    check_port(port)
    check_port(web_port)
    web.install(say)
    api = [sys.executable, "-m", "uvicorn", "resumen.api.app:dev_app", "--factory", "--host", HOST]
    api += ["--port", str(port), "--reload", "--reload-dir", str(paths.ROOT / "src")]
    vite = web.npm("run", "dev", "--", "--host", HOST, "--port", str(web_port), "--strictPort")
    say(f"[bold green]Web en {url(web_port)}[/] · API en {url(port)}/api/docs (para parar, Ctrl+C)")
    with together([api, vite], {**os.environ, "RESUMEN_API": url(port)}) as procs:
        if open_browser:
            threading.Thread(target=_open_when_ready, args=(web_port,), daemon=True).start()
        while all(p.poll() is None for p in procs):
            time.sleep(0.3)
        raise UserError("Se ha parado la API o la web: el motivo está más arriba.")


def _open_when_ready(port: int) -> None:
    for _ in range(60):
        with socket.socket() as s:
            if s.connect_ex((HOST, port)) == 0:
                webbrowser.open(url(port))
                return
        time.sleep(0.5)


@contextlib.contextmanager
def together(commands: list[list[str]], env: dict[str, str]) -> Iterator[list[subprocess.Popen]]:
    """Lanza los procesos y, pase lo que pase, los para todos al salir (Ctrl+C incluido)."""
    # Grupo propio para cada uno: npm y uvicorn lanzan otros procesos, y hay que pararlos con ellos
    own_group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
    procs: list[subprocess.Popen] = []
    with _quit_like_ctrl_c(), contextlib.suppress(KeyboardInterrupt):
        try:
            for command in commands:
                procs.append(subprocess.Popen(command, env=env, cwd=paths.ROOT, **own_group))
            yield procs
        finally:
            for p in procs:
                stop(p)


@contextlib.contextmanager
def _quit_like_ctrl_c() -> Iterator[None]:
    """Que cerrar la terminal, o un `kill`, también pase por el `finally` que para los procesos."""
    signals = [getattr(signal, s) for s in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK") if hasattr(signal, s)]

    def quit_(*_) -> None:
        for s in signals:  # una segunda señal cortaría la limpieza a medias
            signal.signal(s, signal.SIG_IGN)
        raise KeyboardInterrupt

    before = {s: signal.signal(s, quit_) for s in signals}
    try:
        yield
    finally:
        for s, handler in before.items():
            signal.signal(s, handler)


def stop(proc: subprocess.Popen, patience: float = 5) -> None:
    """Para un proceso y los que haya lanzado."""
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(patience)  # taskkill no espera a que termine
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError):  # ya no queda nadie en el grupo
            os.killpg(proc.pid, sig)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(patience)
            return
