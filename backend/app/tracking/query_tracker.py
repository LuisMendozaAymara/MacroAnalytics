
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


def _utcnow() -> datetime:
    """UTC sin tzinfo: compatible con columnas TIMESTAMP WITHOUT TIME ZONE."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def register_query(
    series_codes: list[str],
    series_names: list[str],
    date_from: str,
    date_to: str,
    analysis_type: str,
    chart_type: str,
    query_text: str,
    session_id: str,
    execution_ms: int,
    *,
    username: str | None = None,
    success: bool = True,
    rag_used: bool = False,
    web_context_used: bool = False,
    chart_count: int | None = None,
    tokens_total: int | None = None,
    estimated_cost_usd: float | None = None,
    error_message: str | None = None,
) -> None:
    """
    Registra una consulta en user_queries e incrementa series_popularity.
    Operación asíncrona — no bloquea la respuesta al usuario.
    """
    from app.core.db import is_db_available, get_session
    if not is_db_available():
        return

    try:
        from app.core.models import UserQuery, SeriesPopularity
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        now = _utcnow()

        async with get_session() as session:
            # 1. Registrar la consulta
            session.add(
                UserQuery(
                    query_text=query_text[:2000],
                    series_codes=series_codes,
                    series_names=series_names,
                    date_from=date_from,
                    date_to=date_to,
                    analysis_type=analysis_type,
                    chart_type=chart_type,
                    session_id=session_id,
                    execution_ms=execution_ms,
                    username=username,
                    success=success,
                    rag_used=rag_used,
                    web_context_used=web_context_used,
                    chart_count=chart_count,
                    tokens_total=tokens_total,
                    estimated_cost_usd=estimated_cost_usd,
                    error_message=error_message[:2000] if error_message else None,
                )
            )

            # 2. Actualizar popularidad con upsert
            for code, name in zip(series_codes, series_names):
                stmt = (
                    pg_insert(SeriesPopularity)
                    .values(
                        series_code=code,
                        series_name=name,
                        query_count=1,
                        last_queried_at=now,
                    )
                    .on_conflict_do_update(
                        index_elements=["series_code"],
                        set_={
                            "query_count": SeriesPopularity.query_count + 1,
                            "last_queried_at": now,
                        },
                    )
                )
                await session.execute(stmt)

    except Exception as exc:
        print(f"[Tracker] Error registrando consulta: {exc}")


def _enrich_from_catalog(code: str, category: str, unit: str) -> tuple[str, str]:
    """Completa categoría/unidad desde el catálogo BCRP si faltan en la fila."""
    if category and unit:
        return category, unit
    try:
        from app.catalog.metadata_catalog import get_catalog

        meta = get_catalog().get(code)
        if meta:
            return (
                category or meta.category_label or meta.category or "",
                unit or meta.unit or "",
            )
    except Exception:
        pass
    return category or "", unit or ""


async def get_top_series(limit: int = 8) -> list[dict]:
    """
    Retorna las series más consultadas segun datos reales de uso.

    El orden combina volumen de consultas (principal) y recencia (desempate).
    No hay valores predeterminados: si nadie ha consultado nada todavia,
    devuelve una lista vacia y el frontend oculta la seccion.
    """
    from app.core.db import is_db_available

    if not is_db_available():
        return []

    try:
        from app.core.models import SeriesPopularity
        from sqlalchemy import select
        from app.core.db import get_session

        async with get_session() as session:
            result = await session.execute(
                select(SeriesPopularity)
                .where(SeriesPopularity.query_count > 0)
                .order_by(
                    SeriesPopularity.query_count.desc(),
                    SeriesPopularity.last_queried_at.desc().nullslast(),
                )
                .limit(limit)
            )
            rows = result.scalars().all()

        if not rows:
            return []

        # Valoración ciudadana media (dato real) para conectar ambos módulos.
        ratings_map: dict = {}
        try:
            from app.tracking.ratings import get_rating_averages

            ratings_map = await get_rating_averages([r.series_code for r in rows])
        except Exception:
            ratings_map = {}

        out: list[dict] = []
        for row in rows:
            category, unit = _enrich_from_catalog(
                row.series_code, row.category or "", row.unit or ""
            )
            rating = ratings_map.get(row.series_code, {})
            out.append(
                {
                    "series_code": row.series_code,
                    "series_name": row.series_name,
                    "category": category,
                    "unit": unit,
                    "query_count": row.query_count,
                    "last_queried_at": row.last_queried_at.isoformat()
                    if row.last_queried_at
                    else None,
                    "avg_rating": rating.get("average"),
                    "rating_count": rating.get("count", 0),
                }
            )
        return out
    except Exception as exc:
        print(f"[Tracker] Error leyendo popularidad: {exc}")
        return []
