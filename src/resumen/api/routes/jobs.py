"""Estado de los trabajos largos, de una vez o en directo (SSE)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from resumen.core.config import load_config

from ..deps import jobs
from ..jobs import Job

router = APIRouter(prefix="/api/jobs/{job_id}")


def known_job(job_id: str) -> Job:
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Trabajo desconocido")
    return job


KnownJob = Annotated[Job, Depends(known_job)]


@router.get("")
def get_job(job: KnownJob) -> dict:
    return job.snapshot()


@router.get("/events")
async def job_events(job: KnownJob) -> StreamingResponse:
    """Una instantánea del trabajo cada poco, si algo ha cambiado, hasta que termina."""
    interval = load_config()["api"]["events_interval_s"]

    async def stream() -> AsyncIterator[str]:
        last = None
        while True:
            snap = job.snapshot()
            data = json.dumps(snap, ensure_ascii=False)
            if data != last:
                yield f"data: {data}\n\n"
                last = data
            if snap["status"] != "running":
                break
            await asyncio.sleep(interval)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
