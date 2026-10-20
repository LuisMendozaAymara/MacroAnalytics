from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.admin.service import (
    get_ai_analytics,
    get_dashboard_summary,
    get_knowledge_overview,
    get_metadata_analytics,
    get_rag_log_detail,
    get_usage_stats,
    list_events,
    list_feedback,
    list_query_logs,
    list_rag_logs,
    list_users,
)
from app.analysis.rag import reindex_all
from app.security.auth import require_admin

router = APIRouter(prefix="/admin", tags=["admin"])


class ReindexBody(BaseModel):
    include_series: bool = True
    series_limit: Optional[int] = None
    force: bool = False


@router.get("/dashboard")
async def admin_dashboard(_admin: str = Depends(require_admin)):
    return await get_dashboard_summary()


@router.get("/analytics/ai")
async def admin_ai_analytics(
    days: int = Query(30, ge=1, le=365),
    _admin: str = Depends(require_admin),
):
    return await get_ai_analytics(days=days)


@router.get("/analytics/metadata")
async def admin_metadata_analytics(_admin: str = Depends(require_admin)):
    """Palabras clave y agregaciones del catálogo BCRP (CSV de metadatos)."""
    return get_metadata_analytics()


@router.get("/analytics/feedback-sentiment")
async def admin_feedback_sentiment(
    refresh: bool = Query(True),
    _admin: str = Depends(require_admin),
):
    """Dashboard de sentimiento de valoraciones (GPT + heurísticas)."""
    from app.analysis.feedback_sentiment import get_feedback_sentiment_analytics
    return await get_feedback_sentiment_analytics(refresh=refresh)


@router.post("/feedback/analyze")
async def admin_feedback_analyze(_admin: str = Depends(require_admin)):
    """Fuerza re-análisis de valoraciones pendientes."""
    from app.analysis.feedback_sentiment import analyze_pending_ratings
    result = await analyze_pending_ratings(limit=100)
    return {"ok": True, **result}


@router.post("/catalog/import-metadata")
async def admin_import_metadata(
    replace: bool = Query(False),
    _admin: str = Depends(require_admin),
):
    """Importa el CSV BCRP a series_metadata en Supabase."""
    from app.catalog.catalog_store import import_csv_to_db, load_catalog_from_db, set_catalog_instance

    result = await import_csv_to_db(replace=replace)
    catalog = await load_catalog_from_db()
    set_catalog_instance(catalog)
    return {**result, "catalog_size": catalog.size, "catalog_source": catalog.source_label}


@router.get("/rag/logs")
async def admin_rag_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    source: Optional[str] = Query(None),
    _admin: str = Depends(require_admin),
):
    return await list_rag_logs(limit=limit, offset=offset, source=source)


@router.get("/rag/logs/{log_id}")
async def admin_rag_log_detail(log_id: int, _admin: str = Depends(require_admin)):
    detail = await get_rag_log_detail(log_id)
    if not detail:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Registro RAG no encontrado.")
    return detail


@router.get("/knowledge")
async def admin_knowledge(_admin: str = Depends(require_admin)):
    return await get_knowledge_overview()


@router.post("/knowledge/reindex")
async def admin_reindex(body: ReindexBody, _admin: str = Depends(require_admin)):
    from app.admin.event_log import log_event
    result = await reindex_all(
        include_series=body.include_series,
        series_limit=body.series_limit,
        force=body.force,
    )
    await log_event(
        level="info",
        category="rag",
        message="Reindexación RAG solicitada desde panel admin",
        detail=result,
        username=_admin,
    )
    return result


@router.post("/fuentes/actualizar")
async def admin_fuentes_actualizar(_admin: str = Depends(require_admin)):
    """Lanza ahora la ingesta de documentos oficiales (BCRP/INEI) en segundo plano.

    No espera a que termine: el avance se consulta con ``GET /admin/fuentes/estado``.
    Si ya hay una ejecución en curso no se lanza otra (``started: false``).
    """
    from app.admin.event_log import log_event
    from app.fuentes import ingesta

    started = ingesta.lanzar_en_segundo_plano(motivo=f"manual ({_admin})")
    await log_event(
        level="info",
        category="fuentes",
        message="Ingesta de fuentes solicitada desde el panel admin"
        + ("" if started else " (ya había una en curso)"),
        username=_admin,
    )
    return {"started": started, "estado": ingesta.estado_publico()}


@router.get("/fuentes/estado")
async def admin_fuentes_estado(_admin: str = Depends(require_admin)):
    """Última ejecución (documentos nuevos, errores, costo), ejecución en curso y próxima."""
    from app.fuentes import ingesta

    return ingesta.estado_publico()


@router.get("/usage")
async def admin_usage(
    limit: int = Query(20, ge=1, le=100),
    _admin: str = Depends(require_admin),
):
    return await get_usage_stats(limit=limit)


@router.get("/feedback")
async def admin_feedback(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _admin: str = Depends(require_admin),
):
    return await list_feedback(limit=limit, offset=offset)


@router.get("/events")
async def admin_events(
    limit: int = Query(80, ge=1, le=500),
    offset: int = Query(0, ge=0),
    level: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    _admin: str = Depends(require_admin),
):
    return await list_events(limit=limit, offset=offset, level=level, category=category)


@router.get("/queries")
async def admin_queries(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _admin: str = Depends(require_admin),
):
    return await list_query_logs(limit=limit, offset=offset)


@router.get("/users")
async def admin_users(_admin: str = Depends(require_admin)):
    return {"items": await list_users()}
