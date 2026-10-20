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

    if n_series == 2:
        # Dos indicadores nombrados se comparan aunque el LLM marque «panorama» (el
        # panorama es de 3 a 6 series); un tema del catálogo o un desglose sí es panorama.
        if any(cc.concept.is_theme or cc.analysis == "overview" for cc in concepts):
            return "overview"
        return "comparison"
    if n_series >= 3:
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


def _name_toks(code: str) -> frozenset[str]:
    from app.catalog import series_ranker as sr

    f = sr.get_index().features.get(code)
    return f.name_toks if f is not None else frozenset()


def _same_reading(a: str, b: str) -> bool:
    """Misma lectura de un indicador: el nombre de una contiene al de la otra
    («Consumo Privado» y «Demanda Interna - Consumo Privado»; otra frecuencia o unidad)."""
    ta, tb = _name_toks(a), _name_toks(b)
    return bool(ta and tb) and (ta <= tb or tb <= ta)


def _concept_fit(cc: ConceptCandidates, code: str, frame: QueryFrame) -> float:
    """Cobertura del texto del concepto por la serie (ranker de metadatos)."""
    from app.catalog import series_ranker as sr
    from app.nlq.frame import concept_intent

    cand = next((c for c in cc.candidates if c.code == code), None)
    if cand is not None and cand.coverage:
        return cand.coverage
    try:
        ranked = sr.rank(cc.concept.search_text(), limit=1, restrict=[code],
                         intent=concept_intent(cc.concept, None))
    except Exception:
        return 0.0
    return ranked[0].coverage if ranked else 0.0


def _covering_replacement(cc: ConceptCandidates, code: str, used: set[str],
                          df: str, dt: str) -> Optional[str]:
    """Candidata del MISMO concepto con datos en el periodo y la misma lectura."""
    from app.nlq.coverage import covers_period

    for cand in cc.candidates:
        c = cand.code
        if c in used or c == code or covers_period(c, df, dt) is not True:
            continue
        if _same_reading(code, c):
            return c
    return None


def _next_for_concept(cc: ConceptCandidates, used: set[str], frame: QueryFrame) -> Optional[str]:
    """Siguiente candidata con confianza del concepto, distinta de las ya usadas (ni la
    misma serie en otra frecuencia o unidad)."""
    from app.catalog import series_ranker as sr

    for cand in cc.candidates:
        c = cand.code
        if c in used or any(_same_reading(c, u) for u in used):
            continue
        if _concept_fit(cc, c, frame) >= sr.CONFIDENT_COVERAGE:
            return c
    return None


def assign_concept_series(
    frame: QueryFrame,
    concepts: list[ConceptCandidates],
    selection: Selection,
) -> tuple[list[list[str]], list[str]]:
    """Series por concepto (1:1 con el orden de la pregunta) y notas.

    - Variante mensual cuando el concepto no fija frecuencia, geografía ni tema.
    - Una serie sin datos en el periodo se cambia por otra candidata del MISMO concepto y
      la misma lectura que sí los tenga (antes se quitaba y el concepto quedaba sin serie).
    - Si dos conceptos eligen la misma serie, la conserva el que mejor la describe y el
      otro toma su siguiente candidata con confianza (o queda sin serie, con aviso).
    """
    from app.nlq.coverage import covers_period

    p = frame.period
    per_concept: list[list[str]] = []
    for cc, codes in zip(concepts, selection.codes):
        if cc.countries and codes:
            # Fuente externa: el indicador elegido, una serie por país pedido.
            from app.sources.planning import expand_countries

            per_concept.append(expand_countries(codes[0], cc.countries))
            continue
        plain = not (cc.concept.frequency or cc.concept.departments or cc.concept.is_theme
                     or cc.concept.regional_breakdown)
        chosen: list[str] = []
        for code in codes:
            c = prefer_monthly(code) if plain else code
            if c not in chosen:
                chosen.append(c)
        per_concept.append(chosen)
    notes: list[str] = []
    multi = len(concepts) >= 2
    used: set[str] = set()
    owner: dict[str, int] = {}
    for i, cc in enumerate(concepts):
        out: list[str] = []
        for code in per_concept[i]:
            if multi and covers_period(code, p.date_from, p.date_to) is False:
                alt = _covering_replacement(cc, code, used | set(out), p.date_from, p.date_to)
                if alt is not None:
                    debug(f"Cobertura por concepto: {code} → {alt} («{cc.concept.text}»)")
                    code = alt
            if code in used:
                j = owner[code]
                if _concept_fit(cc, code, frame) > _concept_fit(concepts[j], code, frame) + 0.05:
                    # Este concepto describe mejor la serie: el anterior busca otra.
                    per_concept[j] = [c for c in per_concept[j] if c != code]
                    alt = _next_for_concept(concepts[j], used | set(out), frame)
                    if alt is not None:
                        per_concept[j].append(alt)
                        used.add(alt)
                        owner[alt] = j
                    owner[code] = i
                    out.append(code)
                continue
            out.append(code)
            used.add(code)
            owner[code] = i
        per_concept[i] = out
    if multi:
        for i, cc in enumerate(concepts):
            if per_concept[i]:
                continue
            alt = _next_for_concept(cc, used, frame) if cc.candidates else None
            if alt is not None and any(c.code == alt for c in cc.candidates[:3]):
                per_concept[i] = [alt]
                used.add(alt)
                continue
            notes.append(cc.note if cc.note.startswith("No encontré") else
                         f"No encontré en el catálogo del BCRP una serie para «{cc.concept.mention or cc.concept.text}».")
    return per_concept, notes


def build_result(
    frame: QueryFrame,
    concepts: list[ConceptCandidates],
    selection: Selection,
) -> Optional[OrchestrationResult]:
    """Une las series elegidas (en el orden de los conceptos) y valida el plan."""
    per_concept, missing_notes = assign_concept_series(frame, concepts, selection)
    series: list[str] = []
    for codes in per_concept:
        for code in codes:
            if code not in series:
                series.append(code)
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
    if any(":" in c for c in outcome.series):
        from app.sources.planning import adjust_period, describe_sources

        adjust_period(frame, outcome)
        mixed = describe_sources(outcome.series)
        if mixed:
            outcome.period_note = f"{mixed} {outcome.period_note}" if outcome.period_note else mixed
    n_before = len(outcome.series)
    outcome = enforce_coverage(frame.query, outcome)
    if len(outcome.series) != n_before and len(outcome.series) >= 2:
        # La cobertura quitó series: el tipo se decide con las que quedan.
        outcome.analysis_type = validate_analysis_type(
            decide_analysis(frame, concepts, selection, len(outcome.series))
        )
    point_if_single_period(frame.query, outcome)
    if missing_notes and outcome.series:
        note = " ".join(missing_notes)
        outcome.period_note = f"{note} {outcome.period_note}" if outcome.period_note else note
    # Series por concepto (en el orden de la pregunta): las guarda la caché de planes.
    outcome.trace = {"series_por_concepto": [
        [c for c in codes if c in outcome.series] for codes in per_concept
    ]}
    if missing_notes:
        outcome.trace["conceptos_sin_serie"] = missing_notes
    return outcome
