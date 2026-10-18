"""Enriquecimiento RAG en cada consulta (NL y manual)."""
from __future__ import annotations

from app.nlq.llm_orchestrator import OrchestrationResult


async def _fetch_series_rag_docs(codes: list[str]) -> list[dict]:
    """Recupera del índice el documento RAG de series ya elegidas (consulta manual)."""
    if not codes:
        return []
    try:
        from sqlalchemy import select
        from app.core.db import is_db_available, run_with_retry
        from app.core.models import RagDocument
    except Exception:
        return []
    if not is_db_available():
        return []

    async def _read(session) -> list[dict]:
        rows = await session.execute(
            select(RagDocument).where(
                RagDocument.doc_type == "series",
                RagDocument.ref_id.in_([c.upper() for c in codes]),
            )
        )
        return [
            {
                "doc_type": doc.doc_type,
                "ref_id": doc.ref_id,
                "title": doc.title,
                "content": doc.content,
                "category": doc.category,
                "distance": 0.0,
                "similarity": 1.0,
            }
            for doc in rows.scalars().all()
        ]

    return await run_with_retry(_read)


async def enrich_query_with_rag(
    query_text: str,
    result: OrchestrationResult,
    *,
    username: str | None = None,
    session_id: str = "",
    series_codes: list[str] | None = None,
) -> OrchestrationResult:
    """
    Recupera contexto semántico y registra traza para el panel admin.
    En consulta manual (series_codes) incluye siempre la ficha RAG de la serie elegida.
    """
    try:
        from app.analysis.rag import is_rag_available, retrieve
        from app.admin.rag_log import docs_to_context, save_rag_log
    except Exception:
        return result

    if not is_rag_available():
        return result

    docs: list[dict] = []
    metrics = {"embed_ms": 0, "search_ms": 0}
    is_structured = session_id == "structured" or bool(series_codes)

    if result.rag_docs:
        # Documentos ya recuperados por el planificador: se registran sus tiempos reales.
        docs = list(result.rag_docs)
        metrics = dict(getattr(result, "rag_metrics", None) or metrics)
    elif query_text.strip():
        try:
            retrieved, metrics = await retrieve(
                query_text.strip(),
                k=8,
                doc_types=["series", "glossary", "methodology"],
                max_distance=0.78,
                return_metrics=True,
            )
            docs = list(retrieved)
        except Exception:
            pass

    if series_codes:
        seen = {d.get("ref_id") for d in docs}
        for extra in await _fetch_series_rag_docs(series_codes):
            if extra.get("ref_id") not in seen:
                docs.append(extra)
                seen.add(extra.get("ref_id"))

    if not docs:
        return result

    result.rag_used = True
    source = "structured_query" if is_structured else "query_pipeline"
    # En segundo plano: la escritura de la traza abre una sesión en la BD remota y no
    # cambia la respuesta (antes se esperaba aquí, en el camino crítico de /query).
    from app.core.background import spawn

    spawn(save_rag_log(
        query_text=query_text or (series_codes[0] if series_codes else ""),
        source=source,
        docs=docs,
        context_sent=docs_to_context(docs)[:12000],
        embed_ms=metrics.get("embed_ms"),
        search_ms=metrics.get("search_ms"),
        username=username,
        session_id=session_id or None,
    ))
    return result
