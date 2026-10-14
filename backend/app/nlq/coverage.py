"""Cobertura temporal de las series según el catálogo (date_start / date_end).

El planificador elegía series sin mirar si tenían datos para el periodo pedido: «¿A
cuánto estuvo el dólar en 2024?» acababa en una cotización histórica de 1950–1957 y
«exportaciones del Perú 2023» en la serie de Amazonas que termina en 2022; la API del
BCRP devolvía entonces cero observaciones (HTTP 502). Estas utilidades permiten:

- ordenar candidatos poniendo primero los que cubren el periodo pedido y descartar los
  que no lo cubren cuando el usuario fijó un periodo;
- comprobar el plan final y, si ninguna serie cubre el periodo, cambiar a otra candidata
  válida o al rango más reciente disponible (si el usuario no fijó periodo).

Los metadatos del catálogo pueden ir algo rezagados respecto de la API (la fecha final
suele estar desactualizada en meses, no en años), por eso solo se considera que una serie
NO cubre el periodo si termina antes de que empiece o empieza después de que termine.
Sin fechas en el catálogo se asume cobertura (no se penaliza lo desconocido).
"""
from __future__ import annotations

from typing import Iterable, Optional

from app.catalog.date_utils import parse_catalog_date


def catalog_range(code: str) -> tuple[Optional[str], Optional[str]]:
    """(inicio, fin) en AAAA-MM según el catálogo, o (None, None) si no se conoce."""
    from app.catalog.metadata_catalog import get_catalog

    meta = get_catalog().get(code)
    if not meta:
        return None, None
    return parse_catalog_date(meta.date_start), parse_catalog_date(meta.date_end)


def covers_period(code: str, date_from: str, date_to: str) -> Optional[bool]:
    """True si el rango del catálogo se solapa con [date_from, date_to]; None si se desconoce."""
    start, end = catalog_range(code)
    if start is None and end is None:
        return None
    if end is not None and end < date_from[:7]:
        return False
    if start is not None and start > date_to[:7]:
        return False
    return True


def rank_codes(
    codes: Iterable[str],
    date_from: str,
    date_to: str,
    *,
    drop_uncovered: bool = False,
) -> list[str]:
    """Orden estable: primero las que cubren el periodo; las que no, al final (o fuera).

    Con ``drop_uncovered`` se quitan las que no cubren el periodo, salvo que no quede
    ninguna (entonces se devuelven todas, para no dejar al planificador sin opciones).
    """
    codes = list(codes)
    ok = [c for c in codes if covers_period(c, date_from, date_to) is not False]
    bad = [c for c in codes if c not in ok]
    if drop_uncovered and ok:
        return ok
    return ok + bad


def rank_candidates(
    candidates: list[dict],
    date_from: str,
    date_to: str,
    *,
    drop_uncovered: bool = False,
) -> list[dict]:
    """Igual que ``rank_codes`` para candidatos ``{"code": ...}`` del planificador."""
    order = rank_codes(
        [str(c.get("code", "")).upper() for c in candidates],
        date_from,
        date_to,
        drop_uncovered=drop_uncovered,
    )
    pos = {code: i for i, code in enumerate(order)}
    kept = [c for c in candidates if str(c.get("code", "")).upper() in pos]
    return sorted(kept, key=lambda c: pos[str(c.get("code", "")).upper()])


def latest_window(codes: list[str], years: int = 5) -> Optional[tuple[str, str]]:
    """Rango más reciente con datos según el catálogo: (fin − ``years`` años, fin)."""
    ends = [e for _s, e in (catalog_range(c) for c in codes) if e]
    if not ends:
        return None
    end = max(ends)
    start = f"{int(end[:4]) - years}-{end[5:7]}"
    starts = [s for s, _e in (catalog_range(c) for c in codes) if s]
    if starts and start < min(starts):
        start = min(starts)
    return start, end
