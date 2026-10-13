"""Semilla determinista de la consulta para desempatar planes gráficos.

La selección de vistas depende de los datos (rasgos de la serie) y de la
audiencia; la semilla solo aporta un pequeño ruido reproducible para que
candidatos casi empatados varíen entre consultas distintas.
"""
from __future__ import annotations

import hashlib


def plan_seed(*parts: str) -> str:
    return "|".join(p.strip() for p in parts if p and p.strip())


def _hash_int(seed: str) -> int:
    return int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16)


def seed_hash(seed: str) -> int:
    return _hash_int(seed)


def seed_jitter(seed: str, *parts: object, scale: float = 1.0) -> float:
    """Valor determinista en [0, scale) para la combinación semilla + partes."""
    if not seed:
        return 0.0
    key = seed + "#" + "|".join(str(p) for p in parts)
    return (_hash_int(key) % 10_000) / 10_000 * scale
