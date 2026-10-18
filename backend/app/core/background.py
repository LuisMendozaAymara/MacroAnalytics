"""Tareas en segundo plano del proceso (trazas, informes diferidos).

``asyncio.create_task`` solo guarda una referencia débil a la tarea: si nadie la retiene,
el recolector puede destruirla a mitad de camino. ``spawn`` la retiene hasta que termina y
registra (sin propagar) cualquier excepción, para que una traza fallida nunca afecte a la
respuesta del usuario.
"""
from __future__ import annotations

import asyncio
from typing import Any, Coroutine

from app.core.runtime_log import debug

_TASKS: set[asyncio.Task] = set()


def _done(task: asyncio.Task) -> None:
    _TASKS.discard(task)
    if task.cancelled():
        return
    error = task.exception()
    if error is not None:
        debug(f"Tarea en segundo plano falló ({type(error).__name__}): {error}")


def spawn(coro: Coroutine[Any, Any, Any]) -> asyncio.Task:
    """Lanza ``coro`` sin esperarla y conserva una referencia fuerte hasta que termine."""
    task = asyncio.create_task(coro)
    _TASKS.add(task)
    task.add_done_callback(_done)
    return task


def pending() -> int:
    """N.º de tareas en segundo plano aún en curso (diagnóstico y pruebas)."""
    return len(_TASKS)
