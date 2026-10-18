"""Informes del analista diferidos (``POST /query`` con ``report_mode="deferred"``).

La respuesta de ``/query`` sale en cuanto están el plan, los datos y los gráficos; el
informe (contexto web + RAG documental + LLM) se genera en segundo plano y el cliente lo
recoge con ``GET /query/{query_id}/report``. Los trabajos viven en memoria del proceso
(con caducidad), así que el cliente debe consultar al mismo proceso que atendió la
consulta: suficiente para el prototipo con un solo proceso de uvicorn.
"""
from __future__ import annotations

import asyncio
import os
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Coroutine, Optional
from uuid import uuid4

from app.core.background import spawn
from app.core.runtime_log import warn

# Tiempo máximo para producir el informe; pasado este lapso el trabajo termina con error
# (los gráficos ya se entregaron y siguen siendo válidos).
_TIMEOUT_S = float(os.getenv("REPORT_JOB_TIMEOUT_S", "90"))
# Cuánto se conserva un informe terminado para que el cliente lo recoja.
_TTL_S = float(os.getenv("REPORT_JOB_TTL_S", "900"))
_MAX_JOBS = int(os.getenv("REPORT_JOB_MAX", "500"))

MSG_TIMEOUT = "El informe tardó demasiado en generarse. Los gráficos y los datos siguen siendo válidos."
MSG_ERROR = "No se pudo generar el informe en este momento. Los gráficos y los datos siguen siendo válidos."


@dataclass
class ReportJob:
    query_id: str
    owner: Optional[str]
    created: float
    status: str = "pending"  # pending | ready | error
    result: Optional[dict] = None
    error: Optional[str] = None
    finished: Optional[float] = None
    task: Optional[asyncio.Task] = field(default=None, repr=False)

    def public(self) -> dict[str, Any]:
        """Cuerpo de ``GET /query/{query_id}/report``."""
        out: dict[str, Any] = {"query_id": self.query_id, "status": self.status}
        if self.status == "ready" and self.result is not None:
            out["economist_analysis"] = self.result.get("economist_analysis", "")
            out["metadata"] = self.result.get("metadata", {})
        if self.status == "error":
            out["error"] = self.error or MSG_ERROR
        end = self.finished if self.finished is not None else time.monotonic()
        out["elapsed_ms"] = int((end - self.created) * 1000)
        return out


_JOBS: "OrderedDict[str, ReportJob]" = OrderedDict()


def _purge() -> None:
    now = time.monotonic()
    for qid in [q for q, j in _JOBS.items() if j.finished is not None and now - j.finished > _TTL_S]:
        _JOBS.pop(qid, None)
    # Límite duro: se descartan primero los terminados más antiguos.
    while len(_JOBS) > _MAX_JOBS:
        victim = next((q for q, j in _JOBS.items() if j.status != "pending"), None)
        if victim is None:
            victim = next(iter(_JOBS))
        _JOBS.pop(victim, None)


def submit(coro: Coroutine[Any, Any, dict], *, owner: Optional[str]) -> ReportJob:
    """Registra y lanza el trabajo. ``coro`` debe devolver
    ``{"economist_analysis": str, "metadata": dict}``."""
    _purge()
    job = ReportJob(query_id=uuid4().hex, owner=owner, created=time.monotonic())

    async def _run() -> None:
        try:
            job.result = await asyncio.wait_for(coro, timeout=_TIMEOUT_S)
            job.status = "ready"
        except asyncio.TimeoutError:
            job.status, job.error = "error", MSG_TIMEOUT
            warn(f"Informe diferido {job.query_id}: tiempo agotado ({_TIMEOUT_S:.0f} s).")
        except Exception as exc:  # el informe nunca debe tumbar el proceso
            job.status, job.error = "error", MSG_ERROR
            warn(f"Informe diferido {job.query_id} falló ({type(exc).__name__}): {exc}")
        finally:
            job.finished = time.monotonic()

    _JOBS[job.query_id] = job
    job.task = spawn(_run())
    return job


def get(query_id: str, *, owner: Optional[str] = None) -> Optional[ReportJob]:
    """Trabajo por id; ``None`` si no existe, caducó o pertenece a otro usuario."""
    _purge()
    job = _JOBS.get(query_id)
    if job is None or (owner is not None and job.owner is not None and job.owner != owner):
        return None
    return job


async def wait(query_id: str, *, timeout: float) -> Optional[ReportJob]:
    """Espera (sin cancelarlo) a que el trabajo termine, como máximo ``timeout`` s."""
    job = _JOBS.get(query_id)
    if job is None:
        return None
    if job.status == "pending" and job.task is not None and timeout > 0:
        await asyncio.wait({job.task}, timeout=timeout)
    return job


def clear() -> None:
    """Pruebas: olvida todos los trabajos (no cancela los que estén en curso)."""
    _JOBS.clear()
