"""Persistencia de trazas RAG para inspección admin."""
from __future__ import annotations

import json
from typing import Any, Optional


async def save_rag_log(
    *,
    query_text: str,
    source: str,
    docs: list[dict],
    context_sent: Optional[str] = None,
    response_text: Optional[str] = None,
    embed_ms: Optional[int] = None,
    search_ms: Optional[int] = None,
    llm_ms: Optional[int] = None,
    tokens_total: Optional[int] = None,
    estimated_cost_usd: Optional[float] = None,
    username: Optional[str] = None,
    session_id: Optional[str] = None,
) -> Optional[int]:
    from app.core.db import is_db_available, get_session
    if not is_db_available():
        return None
    try:
        from app.core.models import RagQueryLog
        slim_docs = [
            {
                "doc_type": d.get("doc_type"),
                "ref_id": d.get("ref_id"),
                "title": d.get("title"),
                "distance": d.get("distance"),
                "similarity": round(1 - float(d["distance"]), 4) if d.get("distance") is not None else None,
                "content_preview": (d.get("content") or "")[:280],
            }
            for d in docs
        ]
        async with get_session() as session:
            row = RagQueryLog(
                query_text=query_text[:2000],
                source=source[:32],
                username=username,
                session_id=session_id,
                docs_json=json.dumps(slim_docs, ensure_ascii=False),
                context_sent=(context_sent or "")[:12000] or None,
                response_text=(response_text or "")[:8000] or None,
                embed_ms=embed_ms,
                search_ms=search_ms,
                llm_ms=llm_ms,
                tokens_total=tokens_total,
                estimated_cost_usd=estimated_cost_usd,
            )
            session.add(row)
            await session.flush()
            return row.id
    except Exception as exc:
        print(f"[RAG Log] Error: {exc}")
        return None


def docs_to_context(docs: list[dict], max_chars: int = 6000) -> str:
    parts: list[str] = []
    for d in docs:
        sim = d.get("similarity")
        if sim is None and d.get("distance") is not None:
            sim = round(1 - float(d["distance"]), 4)
        parts.append(
            f"[{d.get('doc_type')}|{d.get('ref_id')}|sim={sim}] {d.get('title')}\n{d.get('content', '')[:800]}"
        )
    text = "\n\n---\n\n".join(parts)
    return text[:max_chars]
