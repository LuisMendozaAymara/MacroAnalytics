"""Límites de uso por IP para los endpoints que gastan OpenAI (despliegue público).

Desactivado por defecto (desarrollo y evaluación no cambian). En producción se activa con
``RATE_LIMIT_ENABLED=1``. Cada grupo tiene un tope por minuto y por día por IP, y los
endpoints costosos comparten además un tope diario global que acota el gasto aunque
alguien rote de IP.

Variables (todas opcionales):
- ``RATE_LIMIT_ENABLED``: 1 activa los límites (defecto 0).
- ``RATE_LIMIT_QUERY_PER_MIN`` / ``RATE_LIMIT_QUERY_PER_DAY``: consultas costosas por IP
  (``/query``, ``/ask``, ``/report``, ``/visualize``). Defecto 6 / 60.
- ``RATE_LIMIT_GLOBAL_PER_DAY``: consultas costosas por día entre todas las IP (defecto 600).
- ``RATE_LIMIT_SUGGEST_PER_MIN`` / ``RATE_LIMIT_SUGGEST_PER_DAY``: autocompletado
  (``/catalog/suggest``, usa embeddings). Defecto 40 / 1500.
- ``RATE_LIMIT_REGISTER_PER_DAY``: cuentas nuevas por IP y día (defecto 5).
- ``RATE_LIMIT_IP_HEADER``: cabecera con la IP real detrás del proxy (defecto
  ``x-forwarded-for``; se toma la primera IP de la lista).

El estado vive en memoria del proceso: se reinicia con el servicio, suficiente para una
sola instancia (plan gratuito).
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Callable, Optional


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def rate_limit_enabled() -> bool:
    return os.getenv("RATE_LIMIT_ENABLED", "0").strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class _Group:
    name: str
    matches: Callable[[str, str], bool]
    per_min: int
    per_day: int
    counts_global: bool = False


_COSTLY_POST = ("/query", "/ask", "/report", "/visualize")


def _groups() -> list[_Group]:
    return [
        _Group(
            "consulta",
            lambda m, p: m == "POST" and p in _COSTLY_POST,
            _env_int("RATE_LIMIT_QUERY_PER_MIN", 6),
            _env_int("RATE_LIMIT_QUERY_PER_DAY", 60),
            counts_global=True,
        ),
        _Group(
            "sugerencias",
            lambda m, p: m == "GET" and p == "/catalog/suggest",
            _env_int("RATE_LIMIT_SUGGEST_PER_MIN", 40),
            _env_int("RATE_LIMIT_SUGGEST_PER_DAY", 1500),
        ),
        _Group(
            "registro",
            lambda m, p: m == "POST" and p == "/auth/register",
            _env_int("RATE_LIMIT_REGISTER_PER_DAY", 5),
            _env_int("RATE_LIMIT_REGISTER_PER_DAY", 5),
        ),
    ]


class _Counter:
    """Ventanas fijas por minuto y por día (UTC) para una clave."""

    __slots__ = ("minute", "minute_count", "day", "day_count")

    def __init__(self) -> None:
        self.minute = -1
        self.minute_count = 0
        self.day = -1
        self.day_count = 0

    def hit(self, now: float, per_min: int, per_day: int) -> Optional[int]:
        """Cuenta un uso; devuelve segundos de espera si se supera un tope (y no cuenta)."""
        minute, day = int(now // 60), int(now // 86400)
        if minute != self.minute:
            self.minute, self.minute_count = minute, 0
        if day != self.day:
            self.day, self.day_count = day, 0
        if per_day > 0 and self.day_count >= per_day:
            return int((day + 1) * 86400 - now) + 1
        if per_min > 0 and self.minute_count >= per_min:
            return int((minute + 1) * 60 - now) + 1
        self.minute_count += 1
        self.day_count += 1
        return None


class RateLimitMiddleware:
    """Middleware ASGI. Debe registrarse *antes* que CORSMiddleware para que la respuesta
    429 lleve las cabeceras CORS y el navegador muestre el mensaje."""

    _MAX_KEYS = 50_000

    def __init__(self, app) -> None:
        self.app = app
        self.enabled = rate_limit_enabled()
        self.groups = _groups()
        self.global_per_day = _env_int("RATE_LIMIT_GLOBAL_PER_DAY", 600)
        self.ip_header = os.getenv("RATE_LIMIT_IP_HEADER", "x-forwarded-for").strip().lower().encode()
        self._counters: dict[tuple[str, str], _Counter] = {}
        self._global = _Counter()

    def _client_ip(self, scope) -> str:
        for key, value in scope.get("headers") or []:
            if key == self.ip_header:
                first = value.decode("latin-1").split(",")[0].strip()
                if first:
                    return first
        client = scope.get("client")
        return client[0] if client else "desconocido"

    def _check(self, scope) -> Optional[tuple[int, str]]:
        method, path = scope.get("method", ""), scope.get("path", "")
        group = next((g for g in self.groups if g.matches(method, path)), None)
        if group is None:
            return None
        now = time.time()
        if len(self._counters) > self._MAX_KEYS:
            self._counters.clear()
        counter = self._counters.setdefault((group.name, self._client_ip(scope)), _Counter())
        wait = counter.hit(now, group.per_min, group.per_day)
        if wait is not None:
            when = (
                f"en {max(1, -(-wait // 60))} minuto(s)" if wait <= 3600
                else f"en unas {max(1, round(wait / 3600))} hora(s)"
            )
            return wait, f"Alcanzaste el límite de uso de esta demostración. Inténtalo de nuevo {when}."
        if group.counts_global:
            wait = self._global.hit(now, 0, self.global_per_day)
            if wait is not None:
                return wait, (
                    "La demostración alcanzó su límite diario de consultas. "
                    "Vuelve a intentarlo mañana."
                )
        return None

    async def __call__(self, scope, receive, send) -> None:
        if not self.enabled or scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        blocked = self._check(scope)
        if blocked is None:
            await self.app(scope, receive, send)
            return
        wait, detail = blocked
        body = json.dumps({"detail": detail}, ensure_ascii=False).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": 429,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode()),
                (b"retry-after", str(wait).encode()),
            ],
        })
        await send({"type": "http.response.body", "body": body})
