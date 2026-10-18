"""Etapa 4 — Validación del plan y construcción del resultado.

Comprueba que los códigos existan en el catálogo, que cubran el periodo (si no, cambia
a una candidata que sí lo cubra o al rango más reciente de la serie) y fija el tipo de
análisis según el número de series, la relación pedida y el periodo. Después el plan
sigue a la selección de gráficos, las vistas relacionales y el informe.
"""
from __future__ import annotations

import re
from typing import Optional

from app.catalog.series_catalog import validate_codes
from app.core.runtime_log import debug
from app.nlq import temporal
from app.nlq.frame import QueryFrame
from app.nlq.llm_orchestrator import OrchestrationResult
from app.nlq.retrieval_plan import ConceptCandidates
from app.nlq.selection import Selection

# Sin periodo explícito, las series que terminaron hace más de estos años se consideran
# obsoletas (p. ej. cotizaciones de 1950–1957 ante «¿a cuánto está el dólar?»).
STALE_SERIES_YEARS = 15
VALID_ANALYSIS = ("evolution", "variation", "comparison", "point", "overview")


def series_label(code: str) -> str:
    from app.catalog.metadata_catalog import get_catalog

    meta = get_catalog().get(code)
    return f"«{(meta.name_short or meta.name) if meta else code}» ({code})"


def validate_analysis_type(raw: str) -> str:
    return raw if raw in VALID_ANALYSIS else "evolution"


def fix_analysis_type_for_count(outcome: OrchestrationResult) -> None:
    n = len(outcome.series)
    if outcome.analysis_type in ("comparison", "overview") and n < 2:
        outcome.analysis_type = "evolution"


def dedupe_series(outcome: OrchestrationResult) -> OrchestrationResult:
    """Quita códigos repetidos conservando el orden."""
    outcome.series = list(dict.fromkeys(
        str(c).strip().upper() for c in outcome.series if str(c).strip()
    ))
    if outcome.alternatives:
        outcome.alternatives = [
            c for c in dict.fromkeys(outcome.alternatives) if c not in outcome.series
        ]
    fix_analysis_type_for_count(outcome)
    return outcome


def _same_geography(code_a: str, code_b: str) -> bool:
    from app.catalog.metadata_catalog import get_catalog
    from app.nlq.geography import detect_departments

    cat = get_catalog()
    a, b = cat.get(code_a), cat.get(code_b)
    if not a or not b:
        return True
    return detect_departments(a.group or "") == detect_departments(b.group or "")


def prefer_monthly(code: str) -> str:
    """La misma serie en frecuencia mensual, si existe y es de la misma geografía."""
    from app.catalog.series_catalog import prefer_monthly_code

    monthly = prefer_monthly_code(code)
    return monthly if _same_geography(code, monthly) else code


_GENERIC_WORDS = frozenset({
    "peru", "total", "nacional", "mensual", "millones", "miles", "valores", "indice",
    "variacion", "porcentual", "promedio", "periodo", "segun", "sobre",
})


def _topic_words(text: str) -> set[str]:
    return {
        w for w in re.findall(r"[a-z]+", temporal.normalize_text(text or ""))
        if len(w) >= 5 and w not in _GENERIC_WORDS
    }


def rank_alternatives(query_text: str, original: str, alternatives: list[str]) -> list[str]:
    """Candidatas de reemplazo ordenadas por afinidad con la consulta y con la serie
    que no tenía datos."""
    from app.catalog.metadata_catalog import get_catalog
    from app.nlq.typos import correct_query_typos

    cat = get_catalog()
    meta = cat.get(original)
    sources = [
        _topic_words(correct_query_typos(query_text)),
        _topic_words(f"{meta.name_short} {meta.name}" if meta else ""),
    ]

    def score(code: str) -> int:
        m = cat.get(code)
        words = _topic_words(f"{m.name_short} {m.name} {m.group}" if m else "")
        return sum(len(words & src) for src in sources)

    return sorted(alternatives, key=score, reverse=True)


def enforce_coverage(query_text: str, outcome: OrchestrationResult) -> OrchestrationResult:
    """Garantiza que el plan tenga series con datos (según catálogo) en su periodo.

    1. Si algunas series cubren el periodo y otras no, se quitan las que no.
    2. Si ninguna lo cubre y el usuario no fijó periodo, se usa el rango más reciente de
       la serie elegida (salvo que sea obsoleta).
    3. Si no, se cambia a la siguiente candidata válida que cubra el periodo.
    4. Último recurso sin periodo fijado: el rango más reciente de la serie elegida.
    """
    from app.nlq.coverage import covers_period, latest_window

    if not outcome.series:
        return outcome
    df, dt = outcome.date_from, outcome.date_to
    flags = [covers_period(c, df, dt) for c in outcome.series]
    if all(f is not False for f in flags):
        return outcome
    covered = [c for c, f in zip(outcome.series, flags) if f is not False]
    if covered:
        outcome.series = covered
        fix_analysis_type_for_count(outcome)
        return outcome

    original = outcome.series[0]
    explicit = outcome.period_explicit
    stale = all(
        covers_period(c, temporal.years_ago(STALE_SERIES_YEARS), temporal.current_month()) is False
        for c in outcome.series
    )
    window = latest_window(outcome.series)

    def _use_latest_window() -> OrchestrationResult:
        outcome.date_from, outcome.date_to = window
        outcome.period_note = (
            f"{series_label(original)} solo tiene datos hasta {window[1]}; mostramos "
            f"el rango más reciente disponible ({window[0]}–{window[1]})."
        )
        return outcome

    if not explicit and not stale and window:
        return _use_latest_window()
    alternatives = rank_alternatives(query_text, original, [
        c for c in (outcome.alternatives or [])
        if c not in outcome.series and covers_period(c, df, dt) is True
    ])
    if alternatives:
        outcome.series = alternatives[:1]
        fix_analysis_type_for_count(outcome)
        outcome.period_note = (
            f"{series_label(original)} no tiene datos para {df}–{dt}; mostramos "
            f"{series_label(alternatives[0])}, que sí los tiene."
        )
        debug(f"Cobertura: {original} → {alternatives[0]} ({df}–{dt})")
        return outcome
    if not explicit and window:
        return _use_latest_window()
    return outcome


def point_if_single_period(query_text: str, outcome: OrchestrationResult) -> None:
    """Un solo indicador en un solo mes fijado por el usuario («la inflación a diciembre
    de 2024») es un valor puntual, salvo que pida datos diarios de ese mes."""
    from app.catalog import series_ranker as sr
    from app.catalog.metadata_catalog import get_catalog

    if len(outcome.series) != 1 or outcome.analysis_type not in ("evolution", "variation"):
        return
    if not outcome.period_explicit or outcome.date_from != outcome.date_to:
        return
    if temporal.detect_explicit_dates(query_text) != (outcome.date_from, outcome.date_to):
        return
    meta = get_catalog().get(outcome.series[0])
    if (meta and meta.frequency == "diaria") or sr.parse_query(query_text).frequency == "diaria":
        return
    outcome.analysis_type = "point"


def decide_analysis(frame: QueryFrame, concepts: list[ConceptCandidates], selection: Selection,
                    n_series: int) -> str:
    """Tipo de análisis coherente con el número de series y lo pedido."""
    from app.nlq.frame import analysis_hint

    if n_series >= 2:
        if frame.overview or any(cc.concept.is_theme or cc.analysis == "overview" for cc in concepts):
            return "overview"
        if n_series == 2:
            return "comparison"
        return "overview"
    if len(concepts) == 1 and concepts[0].analysis in ("point", "variation"):
        return concepts[0].analysis
    hint = analysis_hint(frame.query)
    if hint:
        return hint
    if selection.used_llm and selection.analysis_type == "variation":
        # «point» lo deciden las reglas (un mes concreto); el LLM lo sobreusaba.
        return selection.analysis_type
    if frame.source == "llm":
        return "variation" if frame.analysis_type == "variation" else "evolution"
    return frame.analysis_type if frame.analysis_type in ("point", "variation") else "evolution"


def build_result(
    frame: QueryFrame,
    concepts: list[ConceptCandidates],
    selection: Selection,
) -> Optional[OrchestrationResult]:
    """Une las series elegidas (en el orden de los conceptos) y valida el plan."""
    series: list[str] = []
    for cc, codes in zip(concepts, selection.codes):
        for code in codes:
            chosen = code if cc.concept.frequency or cc.concept.departments or cc.concept.is_theme \
                or cc.concept.regional_breakdown else prefer_monthly(code)
            if chosen not in series:
                series.append(chosen)
    valid, invalid = validate_codes(series)
    if invalid:
        debug(f"Códigos descartados en la validación (no están en el catálogo): {invalid}")
    if not valid:
        return None
    alternatives: list[str] = []
    for cc in concepts:
        alternatives.extend(c for c in cc.codes if c not in valid)
    p = frame.period
    notes = [cc.note for cc in concepts if cc.note]
    explanation = selection.explanation if selection.used_llm and selection.explanation else (
        " ".join(notes) if notes else
        "Serie(s) del catálogo BCRP que mejor responden a tu consulta: "
        + ", ".join(series_label(c) for c in valid[:3]) + "."
    )
    outcome = OrchestrationResult(
        series=valid[:6],
        date_from=p.date_from,
        date_to=p.date_to,
        analysis_type="evolution",
        confidence=0.9 if selection.used_llm else 0.85,
        explanation=explanation[:500],
        used_llm=selection.used_llm or frame.source == "llm",
        alternatives=list(dict.fromkeys(alternatives)),
        period_explicit=p.explicit,
    )
    outcome.analysis_type = validate_analysis_type(
        decide_analysis(frame, concepts, selection, len(outcome.series))
    )
    outcome = dedupe_series(outcome)
    outcome = enforce_coverage(frame.query, outcome)
    point_if_single_period(frame.query, outcome)
    return outcome
