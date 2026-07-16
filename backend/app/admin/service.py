"""Agregaciones y consultas para el panel de administración."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select, desc, cast, Date, Integer, case

from app.admin.system_metrics import collect_system_metrics
from app.analysis.rag import is_rag_available, rag_stats
from app.core.db import is_db_available, get_session


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _days_ago(n: int) -> datetime:
    return _utcnow() - timedelta(days=n)


async def get_dashboard_summary() -> dict[str, Any]:
    if not is_db_available():
        return {"ok": False, "reason": "Base de datos no disponible"}

    from app.core.models import User, UserQuery, RagQueryLog, PerceptionRating, WebSearchLog

    since_30 = _days_ago(30)
    async with get_session() as session:
        total_queries = await session.scalar(select(func.count()).select_from(UserQuery)) or 0
        queries_30d = await session.scalar(
            select(func.count()).select_from(UserQuery).where(UserQuery.created_at >= since_30)
        ) or 0
        total_users = await session.scalar(select(func.count()).select_from(User)) or 0
        success_count = await session.scalar(
            select(func.count()).select_from(UserQuery).where(UserQuery.success.is_(True))
        ) or 0
        avg_ms = await session.scalar(
            select(func.avg(UserQuery.execution_ms)).where(UserQuery.execution_ms.isnot(None))
        )
        rag_queries = await session.scalar(
            select(func.count()).select_from(UserQuery).where(UserQuery.rag_used.is_(True))
        ) or 0
        total_tokens = await session.scalar(
            select(func.coalesce(func.sum(UserQuery.tokens_total), 0))
        ) or 0
        total_cost = await session.scalar(
            select(func.coalesce(func.sum(UserQuery.estimated_cost_usd), 0.0))
        ) or 0.0
        rag_logs = await session.scalar(select(func.count()).select_from(RagQueryLog)) or 0
        web_searches = await session.scalar(select(func.count()).select_from(WebSearchLog)) or 0
        web_queries = await session.scalar(
            select(func.count()).select_from(UserQuery).where(UserQuery.web_context_used.is_(True))
        ) or 0
        ratings_count = await session.scalar(select(func.count()).select_from(PerceptionRating)) or 0

    rag = await rag_stats()
    rag["rag_available"] = is_rag_available()

    success_rate = round(100 * success_count / total_queries, 1) if total_queries else 0
    rag_pct = round(100 * rag_queries / total_queries, 1) if total_queries else 0
    web_pct = round(100 * web_queries / total_queries, 1) if total_queries else 0

    return {
        "ok": True,
        "kpis": {
            "total_queries": total_queries,
            "queries_30d": queries_30d,
            "total_users": total_users,
            "success_rate_pct": success_rate,
            "avg_response_ms": round(float(avg_ms), 1) if avg_ms else None,
            "rag_usage_pct": rag_pct,
            "web_search_count": int(web_searches),
            "web_context_usage_pct": web_pct,
            "total_tokens": int(total_tokens),
            "estimated_cost_usd": round(float(total_cost), 4),
            "rag_indexed_docs": sum(rag.get("counts", {}).values()) if isinstance(rag.get("counts"), dict) else 0,
            "rag_query_logs": rag_logs,
            "ratings_count": ratings_count,
        },
        "rag": rag,
        "system": collect_system_metrics(),
    }


async def get_ai_analytics(days: int = 30) -> dict[str, Any]:
    if not is_db_available():
        return {"ok": False, "reason": "Base de datos no disponible"}

    from app.core.models import UserQuery, RagQueryLog, WebSearchLog

    since = _days_ago(days)
    async with get_session() as session:
        daily = await session.execute(
            select(
                cast(UserQuery.created_at, Date).label("day"),
                func.count().label("queries"),
                func.sum(case((UserQuery.rag_used.is_(True), 1), else_=0)).label("rag_count"),
                func.sum(case((UserQuery.web_context_used.is_(True), 1), else_=0)).label("web_count"),
                func.avg(UserQuery.execution_ms).label("avg_ms"),
                func.coalesce(func.sum(UserQuery.tokens_total), 0).label("tokens"),
            )
            .where(UserQuery.created_at >= since)
            .group_by(cast(UserQuery.created_at, Date))
            .order_by(cast(UserQuery.created_at, Date))
        )
        daily_rows = [
            {
                "date": str(r.day),
                "queries": r.queries,
                "rag_queries": int(r.rag_count or 0),
                "web_queries": int(r.web_count or 0),
                "avg_ms": round(float(r.avg_ms), 1) if r.avg_ms else None,
                "tokens": int(r.tokens or 0),
            }
            for r in daily.all()
        ]

        by_analysis = await session.execute(
            select(UserQuery.analysis_type, func.count())
            .where(UserQuery.created_at >= since)
            .group_by(UserQuery.analysis_type)
            .order_by(desc(func.count()))
        )
        analysis_dist = [{"type": t or "unknown", "count": c} for t, c in by_analysis.all()]

        by_chart = await session.execute(
            select(UserQuery.chart_type, func.count())
            .where(UserQuery.created_at >= since, UserQuery.chart_type.isnot(None))
            .group_by(UserQuery.chart_type)
            .order_by(desc(func.count()))
        )
        chart_dist = [{"type": t or "unknown", "count": c} for t, c in by_chart.all()]

        rag_timing = await session.execute(
            select(
                func.avg(RagQueryLog.embed_ms),
                func.avg(RagQueryLog.search_ms),
                func.avg(RagQueryLog.llm_ms),
                func.avg(RagQueryLog.tokens_total),
                func.count(),
            ).where(RagQueryLog.created_at >= since)
        )
        rt = rag_timing.one()
        total_q = await session.scalar(
            select(func.count()).select_from(UserQuery).where(UserQuery.created_at >= since)
        ) or 0
        rag_q = await session.scalar(
            select(func.count()).select_from(UserQuery).where(
                UserQuery.created_at >= since, UserQuery.rag_used.is_(True)
            )
        ) or 0
        web_q = await session.scalar(
            select(func.count()).select_from(UserQuery).where(
                UserQuery.created_at >= since, UserQuery.web_context_used.is_(True)
            )
        ) or 0
        web_search_total = await session.scalar(
            select(func.count()).select_from(WebSearchLog).where(WebSearchLog.created_at >= since)
        ) or 0

    return {
        "ok": True,
        "days": days,
        "rag_usage_pct": round(100 * rag_q / total_q, 1) if total_q else 0,
        "web_context_usage_pct": round(100 * web_q / total_q, 1) if total_q else 0,
        "web_search_count": int(web_search_total),
        "avg_timings_ms": {
            "embedding": round(float(rt[0]), 1) if rt[0] else None,
            "vector_search": round(float(rt[1]), 1) if rt[1] else None,
            "llm_generation": round(float(rt[2]), 1) if rt[2] else None,
        },
        "avg_rag_tokens": round(float(rt[3]), 1) if rt[3] else None,
        "rag_log_count": int(rt[4] or 0),
        "daily_trends": daily_rows,
        "analysis_distribution": analysis_dist,
        "chart_distribution": chart_dist,
    }


async def list_rag_logs(
    *,
    limit: int = 50,
    offset: int = 0,
    source: Optional[str] = None,
) -> dict[str, Any]:
    if not is_db_available():
        return {"items": [], "total": 0}

    from app.core.models import RagQueryLog

    async with get_session() as session:
        base = select(RagQueryLog)
        if source:
            base = base.where(RagQueryLog.source == source)
        count_q = select(func.count()).select_from(RagQueryLog)
        if source:
            count_q = count_q.where(RagQueryLog.source == source)
        total = await session.scalar(count_q) or 0
        result = await session.execute(
            base.order_by(desc(RagQueryLog.created_at)).limit(limit).offset(offset)
        )
        items = []
        for row in result.scalars().all():
            docs = []
            if row.docs_json:
                try:
                    docs = json.loads(row.docs_json)
                except json.JSONDecodeError:
                    docs = []
            items.append({
                "id": row.id,
                "query_text": row.query_text,
                "source": row.source,
                "username": row.username,
                "doc_count": len(docs),
                "embed_ms": row.embed_ms,
                "search_ms": row.search_ms,
                "llm_ms": row.llm_ms,
                "tokens_total": row.tokens_total,
                "estimated_cost_usd": row.estimated_cost_usd,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            })
    return {"items": items, "total": total, "limit": limit, "offset": offset}


async def get_rag_log_detail(log_id: int) -> Optional[dict]:
    if not is_db_available():
        return None
    from app.core.models import RagQueryLog
    async with get_session() as session:
        row = await session.get(RagQueryLog, log_id)
        if not row:
            return None
        docs = json.loads(row.docs_json) if row.docs_json else []
        return {
            "id": row.id,
            "query_text": row.query_text,
            "source": row.source,
            "username": row.username,
            "session_id": row.session_id,
            "documents": docs,
            "context_sent": row.context_sent,
            "response_text": row.response_text,
            "embed_ms": row.embed_ms,
            "search_ms": row.search_ms,
            "llm_ms": row.llm_ms,
            "tokens_total": row.tokens_total,
            "estimated_cost_usd": row.estimated_cost_usd,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }


async def get_knowledge_overview() -> dict[str, Any]:
    from app.analysis.rag_corpus import glossary_documents, methodology_documents
    stats = await rag_stats()
    stats["rag_available"] = is_rag_available()
    glossary = glossary_documents()
    methodology = methodology_documents()
    return {
        "ok": True,
        "index": stats,
        "corpus": {
            "glossary_terms": len(glossary),
            "methodology_notes": len(methodology),
            "series_indexed": stats.get("counts", {}).get("series", 0),
        },
        "glossary_preview": [{"ref_id": g["ref_id"], "title": g["title"]} for g in glossary[:20]],
        "methodology_preview": [{"ref_id": m["ref_id"], "title": m["title"]} for m in methodology[:15]],
    }


def get_metadata_analytics() -> dict[str, Any]:
    """Análisis del CSV de metadatos BCRP (no requiere base de datos)."""
    from app.catalog.metadata_analytics import analyze_metadata_catalog
    return analyze_metadata_catalog()


async def get_usage_stats(limit: int = 20) -> dict[str, Any]:
    if not is_db_available():
        return {"ok": False}

    from app.core.models import SeriesPopularity, UserQuery

    async with get_session() as session:
        pop = await session.execute(
            select(SeriesPopularity)
            .order_by(SeriesPopularity.query_count.desc())
            .limit(limit)
        )
        top_series = [
            {
                "series_code": r.series_code,
                "series_name": r.series_name,
                "category": r.category,
                "query_count": r.query_count,
                "last_queried_at": r.last_queried_at.isoformat() if r.last_queried_at else None,
            }
            for r in pop.scalars().all()
        ]

        charts = await session.execute(
            select(UserQuery.chart_type, func.count())
            .where(UserQuery.chart_type.isnot(None))
            .group_by(UserQuery.chart_type)
            .order_by(desc(func.count()))
        )
        chart_types = [{"chart_type": t, "count": c} for t, c in charts.all()]

        texts = await session.execute(
            select(UserQuery.query_text)
            .order_by(desc(UserQuery.created_at))
            .limit(500)
        )
        keywords = _extract_keywords([r[0] for r in texts.all() if r[0]])

    return {"ok": True, "top_series": top_series, "chart_types": chart_types, "keywords": keywords}


def _extract_keywords(texts: list[str], top_n: int = 25) -> list[dict]:
    stop = {
        "de", "la", "el", "en", "y", "a", "los", "las", "del", "por", "para", "con",
        "que", "como", "ultimos", "ultimo", "anos", "ano", "mes", "meses", "peru",
        "muestrame", "dame", "dashboard", "grafico", "graficos", "evolucion",
    }
    counter: Counter[str] = Counter()
    for text in texts:
        tokens = re.findall(r"[a-záéíóúñ]{4,}", text.lower())
        for t in tokens:
            t = t.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
            if t not in stop:
                counter[t] += 1
    return [{"term": w, "count": c} for w, c in counter.most_common(top_n)]


async def list_feedback(limit: int = 50, offset: int = 0) -> dict[str, Any]:
    if not is_db_available():
        return {"items": [], "total": 0}
    from app.core.models import PerceptionRating
    async with get_session() as session:
        total = await session.scalar(select(func.count()).select_from(PerceptionRating)) or 0
        rows = await session.execute(
            select(PerceptionRating)
            .order_by(desc(PerceptionRating.updated_at))
            .limit(limit)
            .offset(offset)
        )
        items = [
            {
                "series_code": r.series_code,
                "voter_id": r.voter_id,
                "stars": r.stars,
                "comment": r.comment,
                "created_at": r.created_at.isoformat(),
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows.scalars().all()
        ]
        avg = await session.scalar(select(func.avg(PerceptionRating.stars)))
    return {
        "items": items,
        "total": total,
        "average_stars": round(float(avg), 2) if avg else None,
    }


async def list_events(
    *,
    limit: int = 80,
    offset: int = 0,
    level: Optional[str] = None,
    category: Optional[str] = None,
) -> dict[str, Any]:
    if not is_db_available():
        return {"items": [], "total": 0}
    from app.core.models import SystemEvent
    async with get_session() as session:
        base = select(SystemEvent)
        if level:
            base = base.where(SystemEvent.level == level)
        if category:
            base = base.where(SystemEvent.category == category)
        count_q = select(func.count()).select_from(SystemEvent)
        if level:
            count_q = count_q.where(SystemEvent.level == level)
        if category:
            count_q = count_q.where(SystemEvent.category == category)
        total = await session.scalar(count_q) or 0
        rows = await session.execute(
            base.order_by(desc(SystemEvent.created_at)).limit(limit).offset(offset)
        )
        items = [
            {
                "id": r.id,
                "level": r.level,
                "category": r.category,
                "message": r.message,
                "detail": json.loads(r.detail_json) if r.detail_json else None,
                "username": r.username,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows.scalars().all()
        ]
    return {"items": items, "total": total}


async def list_query_logs(limit: int = 50, offset: int = 0) -> dict[str, Any]:
    if not is_db_available():
        return {"items": [], "total": 0}
    from app.core.models import UserQuery
    async with get_session() as session:
        total = await session.scalar(select(func.count()).select_from(UserQuery)) or 0
        rows = await session.execute(
            select(UserQuery)
            .order_by(desc(UserQuery.created_at))
            .limit(limit)
            .offset(offset)
        )
        items = [
            {
                "query_id": str(r.query_id),
                "query_text": r.query_text,
                "username": r.username,
                "session_id": r.session_id,
                "series_codes": r.series_codes,
                "analysis_type": r.analysis_type,
                "chart_type": r.chart_type,
                "chart_count": r.chart_count,
                "success": r.success,
                "rag_used": r.rag_used,
                "web_context_used": getattr(r, "web_context_used", False),
                "execution_ms": r.execution_ms,
                "tokens_total": r.tokens_total,
                "estimated_cost_usd": r.estimated_cost_usd,
                "error_message": r.error_message,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows.scalars().all()
        ]
    return {"items": items, "total": total}


async def list_users() -> list[dict]:
    if not is_db_available():
        return []
    from app.core.models import User
    async with get_session() as session:
        rows = await session.execute(select(User).order_by(User.created_at))
        return [
            {
                "id": u.id,
                "username": u.username,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in rows.scalars().all()
        ]
