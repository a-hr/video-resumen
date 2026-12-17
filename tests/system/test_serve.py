"""`resumen serve`: cuándo se compila la web, puertos y parar los procesos. No arranca la app."""

import os
import signal
import socket
import sys
import time

import pytest

from resumen.core.errors import UserError
from resumen.system import server, web


@pytest.fixture
def frontend(tmp_path, monkeypatch):
    """Una web con las dependencias instaladas y compilada."""
    for name, age in {
        "package.json": 50,
        "package-lock.json": 50,
        "src/app/App.tsx": 40,
        "node_modules/.package-lock.json": 30,
        "node_modules/react/index.js": 5,
        "dist/index.html": 20,
        "dist/assets/index.js": 20,
    }.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
        aged(p, age)
    monkeypatch.setattr(web, "FRONTEND", tmp_path)
    return tmp_path


def aged(p, seconds):
    then = time.time() - seconds
    os.utime(p, (then, then))


def test_the_web_is_built_only_when_it_changes(frontend):
    assert not web.is_stale(frontend)
    aged(frontend / "src/app/App.tsx", 0)
    assert web.is_stale(frontend)
    aged(frontend / "dist/index.html", -10)
    assert not web.is_stale(frontend)
    (frontend / "dist/index.html").unlink()
    assert web.is_stale(frontend)


def test_dependencies_are_installed_only_when_the_lock_changes(frontend):
    assert not web.needs_install(frontend)
    aged(frontend / "package-lock.json", 0)
    assert web.needs_install(frontend)
    aged(frontend / "package-lock.json", 50)
    (frontend / "node_modules/.package-lock.json").unlink()
    assert web.needs_install(frontend)


@pytest.fixture
def npm_calls(frontend, monkeypatch):
    calls = []
    monkeypatch.setattr(web, "is_stale", lambda: True)
    monkeypatch.setattr(web, "needs_install", lambda: True)
    monkeypatch.setattr(web, "_run", lambda args, failed: calls.append(args[3:]))
    return calls


def test_build_installs_first(npm_calls, monkeypatch):
    monkeypatch.setattr(web.node, "problem", lambda: None)
    web.build(lambda text: None)
    assert [c[0] for c in npm_calls] == ["ci", "run"]


def test_without_node_the_old_web_is_used_or_it_is_explained(frontend, npm_calls, monkeypatch):
    monkeypatch.setattr(web.node, "problem", lambda: "no está instalado")
    said = []
    web.build(said.append)
    assert not npm_calls and "Node no está instalado" in said[0]
    (frontend / "dist/index.html").unlink()
    with pytest.raises(UserError, match="Hace falta Node"):
        web.build(said.append)


def test_a_failed_build_shows_why():
    with pytest.raises(UserError, match="(?s)No compila.*error TS2307"):
        web._run([sys.executable, "-c", "print('error TS2307'); raise SystemExit(2)"], "No compila")


def test_busy_port():
    with socket.socket() as s:
        s.bind((server.HOST, 0))
        s.listen()
        port = s.getsockname()[1]
        with pytest.raises(UserError, match=f"El puerto {port} está ocupado"):
            server.check_port(port)
    server.check_port(port)


CHILD = """
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
time.sleep(60)
"""


@pytest.mark.skipif(sys.platform == "win32", reason="mira los procesos con señales de Unix")
def test_everything_stops_together():
    with server.together([[sys.executable, "-c", CHILD]] * 2, dict(os.environ)) as procs:
        time.sleep(0.5)  # que les dé tiempo a lanzar los suyos
        signal.raise_signal(signal.SIGTERM)
    assert all(p.poll() is not None for p in procs)
    for p in procs:
        with pytest.raises(ProcessLookupError):
            for _ in range(50):
                os.killpg(p.pid, 0)
                time.sleep(0.05)


def test_an_impatient_second_ctrl_c_leaves_nothing_running(monkeypatch):
    real = server.stop

    def stop_and_press_again(proc):
        signal.raise_signal(signal.SIGINT)
        real(proc)

    monkeypatch.setattr(server, "stop", stop_and_press_again)
    with server.together([[sys.executable, "-c", CHILD]] * 2, dict(os.environ)) as procs:
        signal.raise_signal(signal.SIGINT)
    assert all(p.poll() is not None for p in procs)


def test_one_process_ending_stops_the_rest():
    quick, slow = ([sys.executable, "-c", code] for code in ("pass", CHILD))
    with server.together([quick, slow], dict(os.environ)) as procs:
        procs[0].wait(20)
    assert procs[1].poll() is not None
