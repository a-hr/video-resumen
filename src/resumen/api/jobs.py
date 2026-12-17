"""Trabajos largos (análisis, render) en segundo plano con progreso para SSE.

Cada trabajo corre en su hilo y recibe un JobReporter: el pipeline informa como siempre
(etapas y avances) y aquí se traduce a un % global por fases ponderadas.
"""

from __future__ import annotations

import threading
import time
import traceback
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from resumen.core.errors import UserError
from resumen.core.progress import Reporter

KINDS = {"analyze": "el análisis", "render": "el vídeo", "album": "el álbum", "pdf": "el PDF"}


class FolderBusy(RuntimeError):
    """La carpeta ya tiene un trabajo en marcha."""


@dataclass
class Job:
    id: str
    kind: str  # clave de KINDS
    folder: str
    status: str = "running"  # running | done | error
    progress: float = 0.0  # 0–1 global
    phase: str = ""
    stage: str = ""
    detail: str = ""
    log: list[dict] = field(default_factory=list)  # etapas terminadas con su tiempo
    result: dict | None = None
    error: str | None = None
    started: float = field(default_factory=time.time)
    finished: float | None = None

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "folder": self.folder,
            "status": self.status,
            "progress": round(self.progress, 4),
            "phase": self.phase,
            "stage": self.stage,
            "detail": self.detail,
            "log": self.log[-30:],
            "result": self.result,
            "error": self.error,
            "elapsed": round((self.finished or time.time()) - self.started, 1),
        }


class JobReporter(Reporter):
    """Fases con peso; dentro de cada fase, el avance de la etapa en curso."""

    def __init__(self, job: Job, phases: list[tuple[str, float]]):
        super().__init__()
        self.on_event = self._on_event  # el Reporter base lo guarda como atributo
        self.job = job
        self.weights = dict(phases)
        self.order = [p for p, _ in phases]
        self.current: str | None = None

    def _base(self) -> float:
        if self.current is None:
            return 0.0
        return sum(self.weights[p] for p in self.order[: self.order.index(self.current)])

    def _set(self, frac: float) -> None:
        w = self.weights.get(self.current, 0.0) if self.current else 0.0
        self.job.progress = max(self.job.progress, min(1.0, self._base() + w * max(0.0, min(1.0, frac))))

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        self.current = name
        self.job.phase = name
        self._set(0.0)
        yield
        self._set(1.0)

    def _on_event(self, stage: str, frac: float, msg: str) -> None:
        if frac < 0:  # mensaje informativo
            self.job.detail = msg
            return
        # Algunas etapas del pipeline marcan por sí mismas la fase (p. ej. «Segmentos…»)
        for p in self.order:
            if stage.startswith(p) and p != self.current:
                self.current = p
                self.job.phase = p
        if msg == "inicio":
            self.job.stage, self.job.detail = stage, ""
        elif frac >= 1.0 and msg.endswith(" s"):
            self.job.log.append({"stage": stage, "seconds": float(msg.split()[0])})
        else:
            self.job.detail = msg
        self._set(frac)


class JobManager:
    def __init__(self):
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    def running_for(self, folder: str) -> Job | None:
        return next((j for j in list(self.jobs.values()) if j.folder == folder and j.status == "running"), None)

    def start(self, kind: str, folder: str, phases: list[tuple[str, float]], fn: Callable[[JobReporter], dict]) -> Job:
        with self.lock:
            busy = self.running_for(folder)
            if busy:
                raise FolderBusy(f"Espera a que termine {KINDS[busy.kind]} de «{folder}»: ya está en marcha")
            job = Job(id=uuid.uuid4().hex[:12], kind=kind, folder=folder)
            self.jobs[job.id] = job

        def run() -> None:
            rep = JobReporter(job, phases)
            try:
                job.result = fn(rep)
                job.progress = 1.0
                job.status = "done"
            except Exception as e:  # el mensaje llega a la interfaz
                job.error = str(e) or e.__class__.__name__
                job.status = "error"
                if not isinstance(e, UserError):
                    traceback.print_exc()
            finally:
                job.finished = time.time()

        threading.Thread(target=run, daemon=True, name=f"job-{job.id}").start()
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)
