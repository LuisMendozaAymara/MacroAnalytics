"""Análisis de sentimiento de valoraciones y comentarios (GPT + heurísticas)."""
from __future__ import annotations

import asyncio
import json
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import desc, func, or_, select

from app.core.db import get_session, is_db_available
from app.core.runtime_log import debug, warn
from app.nlq.llm_orchestrator import get_openai_client, is_openai_available

_POSITIVE_WORDS = frozenset({
    "bueno", "buena", "excelente", "positivo", "positiva", "mejora", "mejor",
    "confianza", "estable", "crecimiento", "favorable", "optimista", "claro",
})
_NEGATIVE_WORDS = frozenset({
    "malo", "mala", "negativo", "negativa", "preocupante", "preocupacion", "caida",
    "crisis", "inflacion", "caro", "cara", "desconfianza", "peor", "alarmante",
})

_MEMORY_SENTIMENT: dict[str, dict[str, Any]] = {}
_BATCH_SIZE = 12


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _memory_key(series_code: str, voter_id: str) -> str:
    return f"{series_code}:{voter_id}"


def _stars_heuristic(stars: int) -> tuple[str, float]:
    if stars >= 4:
        return "positive", 0.55 + (stars - 4) * 0.2
    if stars == 3:
        return "neutral", 0.0
    return "negative", -0.55 - (3 - stars) * 0.2


def _local_text_sentiment(comment: str, stars: int) -> tuple[str, float, str]:
    tokens = re.findall(r"[a-záéíóúñ]{4,}", comment.lower())
    pos = sum(1 for t in tokens if t in _POSITIVE_WORDS)
    neg = sum(1 for t in tokens if t in _NEGATIVE_WORDS)
    label, score = _stars_heuristic(stars)
    if pos > neg:
        label, score = "positive", min(1.0, score + 0.15 * pos)
    elif neg > pos:
        label, score = "negative", max(-1.0, score - 0.15 * neg)
    theme = tokens[0] if tokens else "valoración"
    return label, round(score, 3), theme[:80]


async def _analyze_comments_gpt(
    items: list[dict[str, Any]],
) -> tuple[dict[int, dict[str, Any]], dict[str, int]]:
    """Analiza un lote de comentarios con GPT. Retorna mapa id -> resultado."""
    if not items or not is_openai_available():
        return {}, {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    client = get_openai_client()
    from app.nlq.llm_orchestrator import _openai_model

    payload = [
        {
            "id": it["id"],
            "stars": it["stars"],
            "series_code": it["series_code"],
            "comment": it["comment"],
        }
        for it in items
    ]
    system = (
        "Eres analista de experiencia de usuario en MacroAnalytics, plataforma de indicadores del BCRP. "
        "Clasifica comentarios de valoraciones en español. Responde SOLO JSON válido con forma "
        '{"items":[{"id":number,"sentiment":"positive"|"neutral"|"negative","score":number,"theme":string}]}. '
        "score entre -1 y 1. theme: tema breve (máx 6 palabras)."
    )
    user = json.dumps(payload, ensure_ascii=False)

    try:
        resp = await client.chat.completions.create(
            model=_openai_model(),
            temperature=0.2,
            max_tokens=900,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        raw = resp.choices[0].message.content or "{}"
        parsed = json.loads(raw)
        usage = {
            "prompt_tokens": resp.usage.prompt_tokens if resp.usage else 0,
            "completion_tokens": resp.usage.completion_tokens if resp.usage else 0,
            "total_tokens": resp.usage.total_tokens if resp.usage else 0,
        }
        out: dict[int, dict[str, Any]] = {}
        for row in parsed.get("items", []):
            rid = int(row.get("id", 0))
            label = str(row.get("sentiment", "neutral")).lower()
            if label not in ("positive", "neutral", "negative"):
                label = "neutral"
            score = float(row.get("score", 0))
            score = max(-1.0, min(1.0, score))
            theme = str(row.get("theme", "")).strip()[:120] or "general"
            out[rid] = {"sentiment_label": label, "sentiment_score": round(score, 3), "sentiment_theme": theme}
        return out, usage
    except Exception as exc:
        warn(f"GPT sentimiento valoraciones: {exc}")
        return {}, {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


async def _analyze_single_rating(
    rating_id: int,
    stars: int,
    comment: Optional[str],
    series_code: str,
) -> dict[str, Any]:
    if comment and comment.strip():
        if is_openai_available():
            gpt_map, _ = await _analyze_comments_gpt(
                [{"id": rating_id, "stars": stars, "series_code": series_code, "comment": comment.strip()}]
            )
            if rating_id in gpt_map:
                return gpt_map[rating_id]
        label, score, theme = _local_text_sentiment(comment.strip(), stars)
    else:
        label, score = _stars_heuristic(stars)
        theme = f"{stars} estrellas"
    return {"sentiment_label": label, "sentiment_score": score, "sentiment_theme": theme}


async def analyze_rating_by_key(series_code: str, voter_id: str) -> None:
    """Analiza una valoración tras registrarse (best-effort, en segundo plano)."""
    series_code = series_code.strip().upper()
    voter_id = voter_id.strip()
    if not is_db_available():
        from app.tracking.ratings import _MEMORY

        bucket = _MEMORY.get(series_code, {}).get(voter_id)
        if not bucket:
            return
        label, score = _stars_heuristic(int(bucket.get("stars", 3)))
        theme = "general"
        if bucket.get("comment"):
            label, score, theme = _local_text_sentiment(str(bucket["comment"]), int(bucket.get("stars", 3)))
        _MEMORY_SENTIMENT[_memory_key(series_code, voter_id)] = {
            "sentiment_label": label,
            "sentiment_score": score,
            "sentiment_theme": theme,
            "sentiment_analyzed_at": _utcnow().isoformat(),
        }
        return

    from app.core.models import PerceptionRating

    async with get_session() as session:
        row = await session.scalar(
            select(PerceptionRating).where(
                PerceptionRating.series_code == series_code,
                PerceptionRating.voter_id == voter_id,
            )
        )
        if not row:
            return
        result = await _analyze_single_rating(row.id, row.stars, row.comment, row.series_code)
        row.sentiment_label = result["sentiment_label"]
        row.sentiment_score = result["sentiment_score"]
        row.sentiment_theme = result["sentiment_theme"]
        row.sentiment_analyzed_at = _utcnow()


def schedule_rating_sentiment(series_code: str, voter_id: str) -> None:
    """Dispara análisis asíncrono sin bloquear la petición HTTP."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(analyze_rating_by_key(series_code, voter_id))
    except RuntimeError:
        pass


async def analyze_pending_ratings(limit: int = 60) -> dict[str, int]:
    """Procesa valoraciones sin análisis o con comentario actualizado."""
    tokens = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    analyzed = 0

    if not is_db_available():
        return {"newly_analyzed": 0, **tokens}

    from app.core.models import PerceptionRating

    async with get_session() as session:
        rows = await session.execute(
            select(PerceptionRating)
            .where(
                or_(
                    PerceptionRating.sentiment_analyzed_at.is_(None),
                    PerceptionRating.updated_at > PerceptionRating.sentiment_analyzed_at,
                )
            )
            .order_by(desc(PerceptionRating.updated_at))
            .limit(limit)
        )
        pending = list(rows.scalars().all())

    if not pending:
        return {"newly_analyzed": 0, **tokens}

    with_comment = [r for r in pending if r.comment and r.comment.strip()]
    without_comment = [r for r in pending if not r.comment or not r.comment.strip()]

    for batch_start in range(0, len(with_comment), _BATCH_SIZE):
        batch = with_comment[batch_start : batch_start + _BATCH_SIZE]
        gpt_items = [
            {"id": r.id, "stars": r.stars, "series_code": r.series_code, "comment": r.comment}
            for r in batch
        ]
        gpt_map, usage = await _analyze_comments_gpt(gpt_items)
        for key in tokens:
            tokens[key] += usage.get(key, 0)

        async with get_session() as session:
            for r in batch:
                db_row = await session.get(PerceptionRating, r.id)
                if not db_row:
                    continue
                if r.id in gpt_map:
                    res = gpt_map[r.id]
                else:
                    label, score, theme = _local_text_sentiment(r.comment or "", r.stars)
                    res = {"sentiment_label": label, "sentiment_score": score, "sentiment_theme": theme}
                db_row.sentiment_label = res["sentiment_label"]
                db_row.sentiment_score = res["sentiment_score"]
                db_row.sentiment_theme = res["sentiment_theme"]
                db_row.sentiment_analyzed_at = _utcnow()
                analyzed += 1

    if without_comment:
        async with get_session() as session:
            for r in without_comment:
                db_row = await session.get(PerceptionRating, r.id)
                if not db_row:
                    continue
                label, score = _stars_heuristic(r.stars)
                db_row.sentiment_label = label
                db_row.sentiment_score = score
                db_row.sentiment_theme = f"{r.stars} estrellas"
                db_row.sentiment_analyzed_at = _utcnow()
                analyzed += 1

    debug(f"Sentimiento valoraciones: {analyzed} registros analizados")
    return {"newly_analyzed": analyzed, **tokens}


def _extract_themes(comments: list[str]) -> list[dict[str, Any]]:
    counter: Counter[str] = Counter()
    for text in comments:
        for token in re.findall(r"[a-záéíóúñ]{4,}", text.lower()):
            if token not in {"para", "como", "este", "esta", "pero", "muy", "bien"}:
                counter[token] += 1
    return [{"term": t, "count": c} for t, c in counter.most_common(20)]


async def get_feedback_sentiment_analytics(*, refresh: bool = True) -> dict[str, Any]:
    """Dashboard de sentimiento: analiza pendientes y devuelve agregados."""
    analysis_meta = {"used_llm": is_openai_available(), "newly_analyzed": 0, "tokens": 0}

    if refresh:
        batch = await analyze_pending_ratings(limit=80)
        analysis_meta["newly_analyzed"] = batch.get("newly_analyzed", 0)
        analysis_meta["tokens"] = batch.get("total_tokens", 0)

    if not is_db_available():
        from app.tracking.ratings import _MEMORY

        items: list[dict[str, Any]] = []
        for series_code, voters in _MEMORY.items():
            for voter_id, data in voters.items():
                key = _memory_key(series_code, voter_id)
                sent = _MEMORY_SENTIMENT.get(key, {})
                if not sent and refresh:
                    await analyze_rating_by_key(series_code, voter_id)
                    sent = _MEMORY_SENTIMENT.get(key, {})
                label = sent.get("sentiment_label") or _stars_heuristic(int(data.get("stars", 3)))[0]
                score = sent.get("sentiment_score")
                if score is None:
                    score = _stars_heuristic(int(data.get("stars", 3)))[1]
                items.append({
                    "id": key,
                    "series_code": series_code,
                    "stars": data.get("stars"),
                    "comment": data.get("comment"),
                    "sentiment_label": label,
                    "sentiment_score": score,
                    "sentiment_theme": sent.get("sentiment_theme"),
                    "updated_at": sent.get("sentiment_analyzed_at"),
                })
        return _build_analytics_payload(items, analysis_meta)

    from app.core.models import PerceptionRating

    async with get_session() as session:
        rows = await session.execute(
            select(PerceptionRating).order_by(desc(PerceptionRating.updated_at)).limit(200)
        )
        ratings = list(rows.scalars().all())

    items = [
        {
            "id": r.id,
            "series_code": r.series_code,
            "stars": r.stars,
            "comment": r.comment,
            "sentiment_label": r.sentiment_label or _stars_heuristic(r.stars)[0],
            "sentiment_score": r.sentiment_score if r.sentiment_score is not None else _stars_heuristic(r.stars)[1],
            "sentiment_theme": r.sentiment_theme,
            "updated_at": (r.updated_at or r.created_at).isoformat() if (r.updated_at or r.created_at) else None,
        }
        for r in ratings
    ]
    payload = _build_analytics_payload(items, analysis_meta)
    payload["gpt_summary"] = await _build_gpt_summary(payload)
    return payload


def _build_analytics_payload(items: list[dict[str, Any]], analysis_meta: dict[str, Any]) -> dict[str, Any]:
    total = len(items)
    with_comments = sum(1 for i in items if i.get("comment"))
    labels = [str(i.get("sentiment_label") or "neutral") for i in items]
    label_counter = Counter(labels)
    stars_counter = Counter(str(i.get("stars", 0)) for i in items)
    scores = [float(i["sentiment_score"]) for i in items if i.get("sentiment_score") is not None]

    by_series: dict[str, dict[str, Any]] = {}
    for it in items:
        code = str(it.get("series_code", ""))
        bucket = by_series.setdefault(code, {"series_code": code, "count": 0, "positive": 0, "neutral": 0, "negative": 0, "score_sum": 0.0})
        bucket["count"] += 1
        lbl = str(it.get("sentiment_label") or "neutral")
        bucket[lbl] = bucket.get(lbl, 0) + 1
        bucket["score_sum"] += float(it.get("sentiment_score") or 0)

    by_series_list = []
    for b in by_series.values():
        by_series_list.append({
            "series_code": b["series_code"],
            "count": b["count"],
            "positive": b.get("positive", 0),
            "neutral": b.get("neutral", 0),
            "negative": b.get("negative", 0),
            "avg_score": round(b["score_sum"] / b["count"], 3) if b["count"] else 0,
        })
    by_series_list.sort(key=lambda x: x["count"], reverse=True)

    timeline_counter: dict[str, Counter[str]] = {}
    for it in items:
        raw = it.get("updated_at")
        day = str(raw)[:10] if raw else "sin-fecha"
        lbl = str(it.get("sentiment_label") or "neutral")
        timeline_counter.setdefault(day, Counter())[lbl] += 1

    timeline = [
        {
            "date": day,
            "positive": counts.get("positive", 0),
            "neutral": counts.get("neutral", 0),
            "negative": counts.get("negative", 0),
        }
        for day, counts in sorted(timeline_counter.items(), reverse=True)[:14]
    ][::-1]

    comments = [str(i["comment"]) for i in items if i.get("comment")]
    themes = _extract_themes(comments)

    positive = label_counter.get("positive", 0)
    neutral = label_counter.get("neutral", 0)
    negative = label_counter.get("negative", 0)
    denom = total or 1

    return {
        "ok": True,
        "openai_available": is_openai_available(),
        "last_updated": _utcnow().isoformat(),
        "summary": {
            "total_ratings": total,
            "with_comments": with_comments,
            "average_stars": round(sum(int(i.get("stars") or 0) for i in items) / denom, 2) if total else None,
            "positive_pct": round(100 * positive / denom, 1),
            "neutral_pct": round(100 * neutral / denom, 1),
            "negative_pct": round(100 * negative / denom, 1),
            "average_score": round(sum(scores) / len(scores), 3) if scores else 0,
        },
        "distribution": {
            "sentiment": [
                {"label": "Positivo", "key": "positive", "count": positive},
                {"label": "Neutral", "key": "neutral", "count": neutral},
                {"label": "Negativo", "key": "negative", "count": negative},
            ],
            "stars": [{"label": f"{s} ★", "count": stars_counter.get(str(s), 0)} for s in range(5, 0, -1)],
        },
        "by_series": by_series_list[:12],
        "themes": themes,
        "timeline": timeline,
        "recent": items[:25],
        "analysis_meta": analysis_meta,
        "gpt_summary": None,
    }


async def _build_gpt_summary(payload: dict[str, Any]) -> Optional[str]:
    if not is_openai_available() or not payload.get("recent"):
        s = payload.get("summary", {})
        return (
            f"De {s.get('total_ratings', 0)} valoraciones, "
            f"{s.get('positive_pct', 0)}% positivas, {s.get('neutral_pct', 0)}% neutrales y "
            f"{s.get('negative_pct', 0)}% negativas (promedio {s.get('average_stars', '—')} estrellas)."
        )

    sample = [
        {
            "stars": r.get("stars"),
            "sentiment": r.get("sentiment_label"),
            "comment": (r.get("comment") or "")[:180],
        }
        for r in payload.get("recent", [])[:8]
        if r.get("comment")
    ]
    if not sample:
        s = payload["summary"]
        return (
            f"Valoraciones mayormente basadas en estrellas: "
            f"{s.get('positive_pct')}% positivas y promedio {s.get('average_stars')} ★."
        )

    client = get_openai_client()
    from app.nlq.llm_orchestrator import _openai_model

    prompt = (
        "Resume en 2 oraciones el tono general de estas valoraciones de usuarios en MacroAnalytics. "
        "Español claro, tono institucional, sin markdown.\n\n"
        f"Agregados: {json.dumps(payload['summary'], ensure_ascii=False)}\n"
        f"Muestra: {json.dumps(sample, ensure_ascii=False)}"
    )
    try:
        resp = await client.chat.completions.create(
            model=_openai_model(),
            temperature=0.3,
            max_tokens=160,
            messages=[
                {"role": "system", "content": "Analista de experiencia de usuario del BCRP."},
                {"role": "user", "content": prompt},
            ],
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception as exc:
        warn(f"Resumen GPT sentimiento: {exc}")
        s = payload["summary"]
        return (
            f"{s.get('positive_pct')}% de percepciones positivas; "
            f"promedio {s.get('average_stars')} estrellas en el catálogo valorado."
        )
