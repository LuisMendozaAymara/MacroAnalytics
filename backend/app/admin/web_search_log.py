"""Registro de búsquedas web complementarias (panel admin)."""
from __future__ import annotations

import json
from typing import Any

from app.core.db import get_session, is_db_available


async def log_web_search(
    *,
    query_text: str,
    search_query: str,
    snippets: list[dict[str, Any]],
    duration_ms: int,
    username: str | None = None,
    session_id: str | None = None,
) -> None:
    if not is_db_available():
        return
    try:
        from app.core.models import WebSearchLog

        async with get_session() as session:
            session.add(
                WebSearchLog(
                    query_text=query_text[:2000],
                    search_query=search_query[:500],
                    snippet_count=len(snippets),
                    snippets_json=json.dumps(snippets[:5], ensure_ascii=False),
                    duration_ms=duration_ms,
                    username=username,
                    session_id=session_id,
                )
            )
    except Exception as exc:
        print(f"[WebContext] Error registrando búsqueda: {exc}")
