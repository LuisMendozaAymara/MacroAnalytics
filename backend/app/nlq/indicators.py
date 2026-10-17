"""Indicadores con lectura dominante, resueltos desde el catálogo (sin códigos fijos).

Antes este módulo era una tabla escrita a mano (8 indicadores, ~45 alias y sus códigos
BCRP). Ahora la «serie de referencia» de cada concepto la elige el ranker del catálogo
(``app.catalog.series_ranker``) con los metadatos de las ~17 000 series: cobertura léxica
por campo, frecuencia, vigencia, agregado frente a sub-ítem, tipo de valor y geografía.
El vocabulario coloquial («dólar» → tipo de cambio) vive en
``data/nlq_vocabulario.json``.

Se conserva la API previa (``detect_indicators``, ``plan``, ``canonical_candidates``,
``canonical_for_subject``) para el resto del planificador.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.catalog import series_ranker as sr
from app.nlq.query_planner import normalize_text


@dataclass(frozen=True)
class CanonicalIndicator:
    """Concepto de la consulta resuelto a su serie de referencia del catálogo."""

    key: str  # código de la serie de referencia
    label: str  # nombre de la serie en el catálogo
    aliases: tuple[str, ...]  # texto del concepto en la consulta
    codes: tuple[str, ...]  # referencia + variantes de la misma lectura (alternativas)


def _label(code: str) -> str:
    from app.catalog.metadata_catalog import get_catalog

    meta = get_catalog().get(code)
    if not meta:
        return code
    return f"{meta.name_short} — {meta.group}" if meta.group else meta.name_short


def _alternatives(query: str, top: sr.RankedSeries, *, limit: int = 4) -> tuple[str, ...]:
    """Referencia y, después, otras variantes de la MISMA lectura (para cobertura)."""
    idx = sr.get_index()
    intent = sr.parse_query(query)
    qt = sr.query_tokens(idx, intent)
    out = [top.code]
    for r in sr.rank(query, limit=20, intent=intent):
        if r.code not in out and sr._same_reading(idx, top.code, r.code, qt):
            out.append(r.code)
        if len(out) >= limit:
            break
    return tuple(out)


def _indicator(query: str, ref: sr.RankedSeries, text: str) -> CanonicalIndicator:
    return CanonicalIndicator(
        key=ref.code,
        label=_label(ref.code),
        aliases=(text,),
        codes=_alternatives(text, ref),
    )


def detect_indicators(query: str) -> list[CanonicalIndicator]:
    """Conceptos con lectura dominante en la consulta, en orden de aparición.

    Una consulta con un solo concepto («¿a cuánto está el dólar?») devuelve su serie
    de referencia solo si el catálogo tiene una lectura clara (no para «tasas de
    interés», que abarca varias). Con varios conceptos («PBI y desempleo») devuelve
    uno por tramo.
    """
    concepts = sr.resolve_concepts(query)
    if len(concepts) >= 2:
        parts = [p for p in sr._SPLIT_RE.split(normalize_text(query)) if p and p.strip()]
        out: list[CanonicalIndicator] = []
        for ref, part in zip(concepts, parts):
            out.append(_indicator(part, ref, part.strip()))
        return out
    dominant = sr.dominant_reading(query)
    if dominant is None:
        return []
    return [_indicator(query, dominant, query.strip())]


def canonical_candidates(query: str, limit: int = 4) -> list[dict]:
    """Series de referencia de los conceptos de la consulta (para el prompt del LLM):
    primero la preferida de cada concepto y luego sus variantes."""
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    matched = detect_indicators(query)
    ordered: list[str] = []
    for rank in range(max((len(i.codes) for i in matched), default=0)):
        for ind in matched:
            if rank < len(ind.codes) and ind.codes[rank] not in ordered:
                ordered.append(ind.codes[rank])
    out: list[dict] = []
    for code in ordered:
        meta = cat.get(code)
        if meta:
            out.append(meta.to_api_dict())
        if len(out) >= limit:
            break
    return out


def canonical_for_subject(subject: str) -> dict | None:
    """Serie de referencia para el sujeto de una comparación («inflación anual», «tasa
    de referencia»), o None si el catálogo no tiene una lectura clara para él."""
    from app.catalog.metadata_catalog import get_catalog

    ref = sr.dominant_reading(subject) or sr.reference_series(subject)
    if ref is None:
        return None
    meta = get_catalog().get(ref.code)
    return meta.to_api_dict() if meta else None


@dataclass
class CanonicalPlan:
    codes: list[str]
    labels: list[str]
    analysis_type: str
    interpretation: str
    is_overview: bool


def plan(query: str) -> Optional[CanonicalPlan]:
    """Plan determinista si la consulta apunta claramente a series de referencia.

    None si no hay concepto con lectura dominante (la consulta queda para el LLM, la
    búsqueda híbrida o una aclaración con opciones del catálogo).
    """
    matched = detect_indicators(query)
    if not matched:
        return None
    codes: list[str] = []
    labels: list[str] = []
    for ind in matched:
        if ind.key not in codes:
            codes.append(ind.key)
            labels.append(ind.label)

    if len(codes) == 1:
        return CanonicalPlan(
            codes=codes,
            labels=labels,
            analysis_type=_analysis_for_single(query),
            interpretation=f"Consulta directa sobre {labels[0]} (serie BCRP {codes[0]}).",
            is_overview=False,
        )
    if len(codes) == 2:
        return CanonicalPlan(
            codes=codes,
            labels=labels,
            analysis_type="comparison",
            interpretation=f"Comparación entre {labels[0]} y {labels[1]}.",
            is_overview=False,
        )
    return CanonicalPlan(
        codes=codes[:6],
        labels=labels[:6],
        analysis_type="overview",
        interpretation="Panorama con varios indicadores solicitados: " + ", ".join(labels[:6]) + ".",
        is_overview=True,
    )


def _analysis_for_single(query: str) -> str:
    q = normalize_text(query)
    if any(k in q for k in ("ultimo valor", "valor actual", "cuanto esta", "a cuanto esta", "dato actual")):
        return "point"
    if any(k in q for k in ("variacion", "var%", "crecimiento", "mes a mes", "cuanto subio", "cuanto bajo")):
        return "variation"
    return "evolution"
