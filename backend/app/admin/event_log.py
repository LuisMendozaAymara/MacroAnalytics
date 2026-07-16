"""Registro de eventos del sistema para el panel admin."""
from __future__ import annotations

import json
from typing import Any, Optional


async def log_event(
    *,
    level: str,
    category: str,
    message: str,
    detail: Optional[dict[str, Any]] = None,
    username: Optional[str] = None,
) -> None:
    from app.core.db import is_db_available, get_session
    if not is_db_available():
        print(f"[Event:{level}] {category}: {message}")
        return
    try:
        from app.core.models import SystemEvent
        async with get_session() as session:
            session.add(
                SystemEvent(
                    level=level[:16],
                    category=category[:32],
                    message=message[:4000],
                    detail_json=json.dumps(detail, ensure_ascii=False)[:8000] if detail else None,
                    username=username,
                )
            )
    except Exception as exc:
        print(f"[Event] Error persistiendo evento: {exc}")
