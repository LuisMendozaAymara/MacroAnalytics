"""Catálogo compacto para prompts del orquestador."""

from __future__ import annotations

from app.catalog.metadata_catalog import SeriesMeta, get_catalog


def get_all_for_api(limit: int = 500) -> list[dict]:
    """
    Devuelve el catálogo completo (o hasta `limit` entradas) para GET /catalog.
    """
    cat = get_catalog()
    items = list(cat._by_code.values())
    return [m.to_api_dict() for m in items[:limit]]


def search_catalog(q: str, limit: int = 20) -> list[dict]:
    """
    Búsqueda de texto libre para GET /catalog/search?q=.
    """
    cat = get_catalog()
    results = cat.search(query=q, limit=limit)
    return [m.to_api_dict() for m in results]


async def suggest_series(q: str, limit: int = 8) -> dict:
    """
    Sugerencias para autocompletado: RAG semántico si está disponible;
    fallback a búsqueda textual del catálogo.
    """
    query = q.strip()
    if not query:
        return {"source": "text", "suggestions": []}

    try:
        from app.analysis.rag import is_rag_available, series_candidates_for_query

        if is_rag_available() and len(query) >= 3:
            hits = await series_candidates_for_query(query, k=limit, max_distance=0.72)
            if hits:
                for row in hits:
                    dist = row.get("rag_distance")
                    if dist is not None:
                        row["rag_score"] = round(1.0 - float(dist), 4)
                return {"source": "rag", "suggestions": hits}
    except Exception:
        pass

    # Sin embeddings: ranker del catálogo (índice invertido, sin barrer las ~17 000
    # series); la búsqueda textual clásica queda para códigos y casos sin conceptos.
    try:
        from app.catalog.series_ranker import rank

        cat = get_catalog()
        ranked = [cat.get(r.code) for r in rank(query, limit=limit)]
        rows = [m.to_api_dict() for m in ranked if m is not None]
        if rows:
            return {"source": "text", "suggestions": rows}
    except Exception:
        pass
    return {"source": "text", "suggestions": search_catalog(query, limit=limit)}


def get_compact_for_llm(query: str, limit: int = 35) -> list[dict]:
    """
    Retorna un subconjunto compacto del catálogo para el prompt del LLM.
    Formato minimalista para reducir tokens al máximo.

    Candidatas del ranker del catálogo (cobertura léxica por campo + metadatos). Ya no
    se rellena con series «destacadas» fijas: si hay pocas, el LLM ve pocas.
    """
    from app.catalog.series_ranker import rank

    cat = get_catalog()
    candidates: list[SeriesMeta] = [
        m for m in (cat.get(r.code) for r in rank(query, limit=limit)) if m is not None
    ]

    return [
        {
            "c": m.code,
            "n": m.name_short,
            "cat": m.category_label,
            "u": m.unit,
            "f": m.frequency,
            "ini": m.date_start,
            "fin": m.date_end,
        }
        for m in candidates
    ]


def get_compact_as_text(query: str, limit: int = 35) -> str:
    """
    Versión en texto plano (pipe-delimitado) del catálogo compacto.
    Más eficiente en tokens que JSON.

    Formato: CODIGO|nombre|categoría|unidad|frecuencia|desde|hasta
    """
    items = get_compact_for_llm(query, limit)
    lines = ["CODIGO|nombre|categoría|unidad|frecuencia|desde|hasta"]
    for it in items:
        lines.append(
            f"{it['c']}|{it['n']}|{it['cat']}|{it['u']}|{it['f']}|{it['ini']}|{it['fin']}"
        )
    return "\n".join(lines)


def validate_codes(codes: list[str]) -> tuple[list[str], list[str]]:
    """
    Separa códigos en válidos (existen en el CSV) e inválidos.
    Retorna: (válidos, inválidos)
    """
    cat = get_catalog()
    valid = [c for c in codes if cat.get(c) is not None]
    invalid = [c for c in codes if cat.get(c) is None]
    return valid, invalid


def prefer_monthly_code(code: str) -> str:
    """
    Si existe la misma serie en frecuencia mensual (p. ej. RD14268DQ → RD12957DM),
    devuelve el código mensual para mejor compatibilidad con la API y gráficos.
    """
    cat = get_catalog()
    meta = cat.get(code)
    if not meta or meta.frequency == "mensual":
        return code
    target = (meta.name_short or meta.name).strip()
    for candidate in cat._by_code.values():  # noqa: SLF001
        if candidate.frequency != "mensual":
            continue
        if (candidate.name_short or candidate.name).strip() == target:
            return candidate.code
    return code
