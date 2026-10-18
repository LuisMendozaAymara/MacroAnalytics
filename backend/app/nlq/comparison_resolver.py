"""Resolución de consultas comparativas vía RAG + GPT (sin listas fijas de códigos)."""
from __future__ import annotations

import json
import re
from typing import Any

from app.nlq.llm_orchestrator import OrchestrationResult, get_openai_client, is_openai_available
from app.nlq.query_planner import normalize_text


def wants_comparison(query: str) -> bool:
    q = normalize_text(query)
    keywords = (
        "comparar", "compara", "comparacion", " vs ", " versus ", "frente a",
        "diferencia entre", " contra ", "contra el", "contra la", "entre el",
        "entre la", " y el ", " y la ",
    )
    return any(kw in f" {q} " for kw in keywords)


def _split_comparison_subjects(query: str) -> list[str]:
    """Extrae los dos (o más) conceptos a comparar del texto."""
    raw = query.strip()
    q = normalize_text(raw)

    patterns = [
        r"compar(?:ar|a|acion)\s+(?:el|la|los|las)?\s*(.+?)\s+(?:con|y|vs|versus|contra|frente a)\s+(?:el|la|los|las)?\s*(.+)",
        r"(.+?)\s+(?:vs|versus|contra|frente a)\s+(.+)",
        r"diferencia entre\s+(?:el|la|los|las)?\s*(.+?)\s+y\s+(?:el|la|los|las)?\s*(.+)",
        r"(?:evolucion|evolucionar|evoluciono)\s+(?:del|de la|de los|de las)?\s*(.+?)\s+y\s+(?:del|de la|de los|de las)?\s*(.+)",
    ]
    for pat in patterns:
        m = re.search(pat, q, re.I)
        if m:
            a, b = m.group(1).strip(), m.group(2).strip()
            a = _clean_subject(a)
            b = _clean_subject(b)
            if a and b and a != b:
                return [a, b]

    # "oro y zinc" / "desempleo y pobreza"
    m = re.search(
        r"(?:precio|valor|produccion|tasa|indice|nivel)?\s*(?:del|de la|de los|de las)?\s*"
        r"(\w+(?:\s+\w+)?)\s+y\s+(?:del|de la|de los|de las)?\s*(\w+(?:\s+\w+)?)",
        q,
    )
    if m:
        a, b = _clean_subject(m.group(1)), _clean_subject(m.group(2))
        if a and b and a != b:
            return [a, b]

    return []


def _clean_subject(text: str) -> str:
    text = re.sub(
        r"\b(en|del|de|la|el|los|las|peru|peruano|peruana|ultimos|ultimas|"
        r"anos|ano|meses|mes|evolucion|evoluciono|como|que|muestrame|muestra)\b",
        " ",
        normalize_text(text),
    )
    return re.sub(r"\s+", " ", text).strip()


async def _gpt_extract_subjects(query: str) -> list[str]:
    if not is_openai_available():
        return []
    import os

    client = get_openai_client()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    prompt = (
        "Identifica los dos indicadores o conceptos económicos que el usuario quiere COMPARAR "
        "en Perú. Responde JSON: {\"subjects\": [\"concepto1\", \"concepto2\"]}. "
        "Ejemplos: oro/zinc, desempleo/pobreza, inflación/tipo de cambio. "
        "Si no hay comparación clara, subjects=[]."
    )
    try:
        resp = await client.chat.completions.create(
            model=model,
            temperature=0,
            max_tokens=120,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": query},
            ],
        )
        data = json.loads(resp.choices[0].message.content or "{}")
        raw = data.get("subjects") or []
        out = [_clean_subject(str(s)) for s in raw if str(s).strip()]
        return [s for s in out if s][:2]
    except Exception:
        return []


async def _rag_series_for_subject(subject: str) -> dict[str, Any] | None:
    # Un indicador canónico («inflación anual», «tasa de referencia», «tipo de cambio»)
    # tiene serie de referencia: la búsqueda semántica elegía variantes (p. ej. PN01296PM).
    try:
        from app.nlq.indicators import canonical_for_subject

        canon = canonical_for_subject(subject)
        if canon:
            return canon
    except Exception:
        pass
    try:
        from app.analysis.rag import is_rag_available, series_candidates_for_query
    except Exception:
        return None
    if not is_rag_available() or not subject:
        return None

    for q in (f"{subject} indicador BCRP Perú", f"{subject} serie economica Peru"):
        hits = await series_candidates_for_query(q, k=6, max_distance=0.78)
        if hits:
            return hits[0]
    return None


def _catalog_label(code: str) -> str:
    from app.catalog.metadata_catalog import get_catalog

    meta = get_catalog().get(code)
    return (meta.name_short or meta.name) if meta else code


async def resolve_comparison_query(query_text: str) -> OrchestrationResult | None:
    """
    Resuelve «compara X con Y» a dos series BCRP vía RAG (+ GPT para desambiguar conceptos).
    """
    if not wants_comparison(query_text):
        return None
    try:
        from app.nlq.query_themes import detect_commodities

        # «compara oro y zinc»: varios productos → plan temático (cotizaciones por
        # defecto, producción si se pide), no un sujeto suelto por producto.
        if len(detect_commodities(normalize_text(query_text))) >= 2:
            return None
    except Exception:
        pass

    from app.catalog.series_catalog import validate_codes
    from app.nlq.llm_orchestrator import _detect_dates_from_text, _multi_concept_codes

    # Indicadores nombrados según el catálogo («relación entre el precio del cobre y el
    # tipo de cambio»): más fiable que recortar sujetos con expresiones regulares
    # («el tipo» a secas no es un indicador).
    multi, _ = validate_codes(_multi_concept_codes(query_text)[:6])
    if len(multi) >= 2:
        date_from, date_to = _detect_dates_from_text(query_text)
        labels = [_catalog_label(c) for c in multi]
        return OrchestrationResult(
            series=multi,
            date_from=date_from,
            date_to=date_to,
            analysis_type="comparison" if len(multi) == 2 else "overview",
            confidence=0.9,
            explanation=f"Comparación de {', '.join(labels[:-1])} y {labels[-1]} (series BCRP).",
            used_llm=False,
        )

    subjects = _split_comparison_subjects(query_text)
    if len(subjects) < 2:
        subjects = await _gpt_extract_subjects(query_text)

    codes: list[str] = []
    labels: list[str] = []

    if len(subjects) >= 2:
        for subj in subjects[:2]:
            hit = await _rag_series_for_subject(subj)
            if not hit:
                continue
            code = str(hit.get("code", "")).upper()
            if code and code not in codes:
                codes.append(code)
                labels.append(hit.get("name_short") or hit.get("name") or subj)

    if len(codes) < 2:
        try:
            from app.analysis.rag import is_rag_available, series_candidates_for_query
            if is_rag_available():
                hits = await series_candidates_for_query(query_text, k=10, max_distance=0.72)
                seen: set[str] = set()
                for h in hits:
                    code = str(h.get("code", "")).upper()
                    if not code or code in seen:
                        continue
                    seen.add(code)
                    codes.append(code)
                    labels.append(h.get("name_short") or h.get("name") or code)
                    if len(codes) >= 2:
                        break
        except Exception:
            pass

    valid, _ = validate_codes(codes[:2])
    if len(valid) < 2:
        return None

    date_from, date_to = _detect_dates_from_text(query_text)
    label_txt = " y ".join(labels[:2]) if labels else "indicadores seleccionados"
    return OrchestrationResult(
        series=valid[:2],
        date_from=date_from,
        date_to=date_to,
        analysis_type="comparison",
        confidence=0.88,
        explanation=f"Comparación de {label_txt} según series BCRP relacionadas con tu consulta.",
        used_llm=is_openai_available(),
        rag_used=True,
    )
