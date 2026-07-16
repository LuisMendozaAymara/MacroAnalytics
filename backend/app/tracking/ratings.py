
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional


def _utcnow() -> datetime:
    """UTC sin tzinfo: compatible con columnas TIMESTAMP WITHOUT TIME ZONE."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

_MEMORY: dict[str, dict[str, dict]] = {}

_MAX_COMMENT = 400
_RECENT_COMMENTS = 8


def _clamp_stars(stars: int) -> int:
    return max(1, min(5, int(stars)))


def _empty_distribution() -> dict[str, int]:
    return {str(i): 0 for i in range(1, 6)}


def _summarize(votes: list[dict], voter_id: Optional[str]) -> dict:
    """Construye el resumen a partir de una lista de votos {stars, comment, ts, voter_id}."""
    count = len(votes)
    distribution = _empty_distribution()
    total = 0
    for v in votes:
        s = _clamp_stars(v["stars"])
        distribution[str(s)] += 1
        total += s

    average = round(total / count, 2) if count else 0.0

    my_rating: Optional[int] = None
    my_comment: Optional[str] = None
    if voter_id:
        for v in votes:
            if v.get("voter_id") == voter_id:
                my_rating = _clamp_stars(v["stars"])
                my_comment = v.get("comment")
                break

    recent = [
        {"stars": _clamp_stars(v["stars"]), "comment": v.get("comment"), "date": v["ts"]}
        for v in sorted(votes, key=lambda x: x["ts"], reverse=True)
        if v.get("comment")
    ][:_RECENT_COMMENTS]

    return {
        "count": count,
        "average": average,
        "distribution": distribution,
        "my_rating": my_rating,
        "my_comment": my_comment,
        "recent_comments": recent,
    }


def _memory_votes(series_code: str) -> list[dict]:
    bucket = _MEMORY.get(series_code, {})
    votes = []
    for voter_id, data in bucket.items():
        votes.append({
            "voter_id": voter_id,
            "stars": data["stars"],
            "comment": data.get("comment"),
            "ts": data["ts"].isoformat() if isinstance(data["ts"], datetime) else str(data["ts"]),
        })
    return votes


async def submit_rating(
    series_code: str,
    voter_id: str,
    stars: int,
    comment: Optional[str] = None,
) -> dict:
    """Registra o actualiza la valoración de un votante para una serie. Devuelve el resumen."""
    series_code = series_code.strip().upper()
    voter_id = voter_id.strip()
    stars = _clamp_stars(stars)
    comment = (comment or "").strip()[:_MAX_COMMENT] or None

    from app.core.db import is_db_available
    if is_db_available():
        try:
            from app.core.models import PerceptionRating
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            from app.core.db import get_session

            now = _utcnow()
            async with get_session() as session:
                stmt = (
                    pg_insert(PerceptionRating)
                    .values(
                        series_code=series_code,
                        voter_id=voter_id,
                        stars=stars,
                        comment=comment,
                        created_at=now,
                        updated_at=now,
                    )
                    .on_conflict_do_update(
                        constraint="uq_perception_series_voter",
                        set_={"stars": stars, "comment": comment, "updated_at": now},
                    )
                )
                await session.execute(stmt)
            from app.analysis.feedback_sentiment import schedule_rating_sentiment
            schedule_rating_sentiment(series_code, voter_id)
            return await get_rating_summary(series_code, voter_id)
        except Exception as exc:
            print(f"[Ratings] Error guardando en BD ({type(exc).__name__}): {exc}. Uso memoria.")

    # Fallback en memoria
    _MEMORY.setdefault(series_code, {})[voter_id] = {
        "stars": stars,
        "comment": comment,
        "ts": datetime.now(timezone.utc),
    }
    from app.analysis.feedback_sentiment import schedule_rating_sentiment
    schedule_rating_sentiment(series_code, voter_id)
    return _summarize(_memory_votes(series_code), voter_id)


async def get_rating_summary(series_code: str, voter_id: Optional[str] = None) -> dict:
    """Resumen agregado de valoraciones de una serie."""
    series_code = series_code.strip().upper()
    voter_id = (voter_id or "").strip() or None

    from app.core.db import is_db_available
    if is_db_available():
        try:
            from app.core.models import PerceptionRating
            from sqlalchemy import select
            from app.core.db import get_session

            async with get_session() as session:
                result = await session.execute(
                    select(PerceptionRating).where(PerceptionRating.series_code == series_code)
                )
                rows = result.scalars().all()

            votes = [
                {
                    "voter_id": r.voter_id,
                    "stars": r.stars,
                    "comment": r.comment,
                    "ts": (r.updated_at or r.created_at).isoformat()
                    if (r.updated_at or r.created_at)
                    else "",
                }
                for r in rows
            ]
            return _summarize(votes, voter_id)
        except Exception as exc:
            print(f"[Ratings] Error leyendo BD ({type(exc).__name__}): {exc}. Uso memoria.")

    return _summarize(_memory_votes(series_code), voter_id)


async def get_rating_averages(codes: list[str]) -> dict[str, dict]:
    """
    Agrega en una sola consulta la valoración media y el número de votos reales
    de varias series. Devuelve {code: {"average": float, "count": int}}.
    Solo incluye series con al menos un voto (dato real, no predeterminado).
    """
    norm = [c.strip().upper() for c in codes if c and c.strip()]
    if not norm:
        return {}

    from app.core.db import is_db_available

    if is_db_available():
        try:
            from app.core.models import PerceptionRating
            from sqlalchemy import select, func
            from app.core.db import get_session

            async with get_session() as session:
                result = await session.execute(
                    select(
                        PerceptionRating.series_code,
                        func.count().label("count"),
                        func.avg(PerceptionRating.stars).label("average"),
                    )
                    .where(PerceptionRating.series_code.in_(norm))
                    .group_by(PerceptionRating.series_code)
                )
                rows = result.all()

            return {
                row.series_code: {
                    "count": int(row.count),
                    "average": round(float(row.average), 2) if row.average is not None else 0.0,
                }
                for row in rows
            }
        except Exception as exc:
            print(f"[Ratings] Error agregando valoraciones ({type(exc).__name__}): {exc}. Uso memoria.")

    out: dict[str, dict] = {}
    for code in norm:
        votes = _memory_votes(code)
        if votes:
            total = sum(_clamp_stars(v["stars"]) for v in votes)
            out[code] = {"count": len(votes), "average": round(total / len(votes), 2)}
    return out
