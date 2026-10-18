
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Any, Optional

import httpx
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    InternalServerError,
    OpenAIError,
    RateLimitError,
)
from app.catalog.series_catalog import get_compact_as_text, validate_codes
from app.core.runtime_log import debug, warn
from app.nlq.domain_guard import (
    OutOfDomain,
    assess_domain,
    best_rag_distance,
    post_planning_refusal,
    pre_planning_refusal,
)


@dataclass
class OrchestrationResult:
    series: list[str]
    date_from: str
    date_to: str
    analysis_type: str  # evolution | variation | comparison | point
    confidence: float
    explanation: str
    used_llm: bool = False
    rag_used: bool = False
    rag_docs: list[dict] | None = None
    openai_tokens: dict[str, int] | None = None
    # Tiempos reales de la recuperación que produjo rag_docs (embed_ms, search_ms).
    rag_metrics: dict[str, int] | None = None
    # Otras series candidatas válidas (en orden) por si las elegidas no tienen datos.
    alternatives: list[str] | None = None
    # True si el usuario fijó el periodo (año explícito o «últimos N años»).
    period_explicit: bool = False
    # Aviso para el usuario cuando el plan cambió de serie o de rango por falta de datos.
    period_note: str | None = None



_PLACEHOLDER_KEYS = frozenset({"sk-...", "sk-your-key-here", "sk-PONGA_SU_KEY_AQUI"})
_DEFAULT_MODEL = "gpt-4o-mini"


def _read_api_key() -> str:
    return os.getenv("OPENAI_API_KEY", "").strip()


# ---------------------------------------------------------------------------
# Resiliencia ante caídas del proveedor (RNF03)
# ---------------------------------------------------------------------------
# Errores que indican que el proveedor no responde (red, tiempo de espera, cuota o
# 5xx). Ante ellos el sistema debe degradar al planificador por reglas, no fallar.
PROVIDER_ERRORS: tuple[type[BaseException], ...] = (
    APIConnectionError,  # incluye APITimeoutError
    APITimeoutError,
    RateLimitError,
    InternalServerError,
    httpx.HTTPError,
)

# Reintentos y tiempos de espera acotados: con los valores por defecto del SDK
# (2 reintentos, 600 s) una caída tardaba 30–65 s por consulta antes del fallback.
_OPENAI_MAX_RETRIES = int(os.getenv("OPENAI_MAX_RETRIES", "1"))
_OPENAI_TIMEOUT_S = float(os.getenv("OPENAI_TIMEOUT_S", "15"))
_OPENAI_CONNECT_TIMEOUT_S = float(os.getenv("OPENAI_CONNECT_TIMEOUT_S", "5"))
# Tras un fallo de conexión, se considera el proveedor caído durante este lapso:
# las llamadas siguientes van directo al modo local sin esperar otro timeout.
_OPENAI_COOLDOWN_S = float(os.getenv("OPENAI_COOLDOWN_S", "60"))
_openai_down_until = 0.0


def is_provider_error(exc: BaseException) -> bool:
    """True si la excepción corresponde a una caída/indisponibilidad del proveedor."""
    return isinstance(exc, PROVIDER_ERRORS)


def mark_openai_unreachable(reason: str = "") -> None:
    """Abre el «cortocircuito»: OpenAI se trata como no disponible un tiempo."""
    global _openai_down_until
    if _OPENAI_COOLDOWN_S <= 0:
        return
    if not openai_circuit_open():
        warn(
            f"OpenAI no responde ({reason or 'error de conexión'}). "
            f"Modo local durante {int(_OPENAI_COOLDOWN_S)} s."
        )
    _openai_down_until = time.monotonic() + _OPENAI_COOLDOWN_S


def openai_circuit_open() -> bool:
    return time.monotonic() < _openai_down_until


def reset_openai_circuit() -> None:
    global _openai_down_until
    _openai_down_until = 0.0


class _CircuitBreakerTransport(httpx.AsyncBaseTransport):
    """Transporte httpx que detecta caídas de red del proveedor y corta en seco
    las peticiones mientras dura el enfriamiento (incluidos los reintentos del SDK)."""

    def __init__(self) -> None:
        self._inner = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if openai_circuit_open():
            raise httpx.ConnectError(
                "OpenAI marcado como no disponible (enfriamiento activo).", request=request
            )
        try:
            return await self._inner.handle_async_request(request)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            # Solo fallos de conexión: un ReadTimeout aislado no desactiva el LLM.
            mark_openai_unreachable(type(exc).__name__)
            raise

    async def aclose(self) -> None:
        await self._inner.aclose()


def is_openai_available() -> bool:
    """True si hay una clave real (no placeholder) y el proveedor no está marcado caído."""
    key = _read_api_key()
    if not key:
        return False
    if key in _PLACEHOLDER_KEYS or key.startswith("sk-PONGA"):
        return False
    if not key.startswith("sk-"):
        return False
    return not openai_circuit_open()


@lru_cache(maxsize=1)
def _build_openai_client() -> AsyncOpenAI:
    from openai import DefaultAsyncHttpxClient

    return AsyncOpenAI(
        max_retries=_OPENAI_MAX_RETRIES,
        timeout=httpx.Timeout(_OPENAI_TIMEOUT_S, connect=_OPENAI_CONNECT_TIMEOUT_S),
        http_client=DefaultAsyncHttpxClient(transport=_CircuitBreakerTransport()),
    )


def get_openai_client() -> AsyncOpenAI:
    """Cliente async; clave en OPENAI_API_KEY (reintentos y timeouts acotados)."""
    if not is_openai_available():
        raise RuntimeError(
            "OpenAI no configurado o no disponible. Defina OPENAI_API_KEY en backend/.env"
        )
    return _build_openai_client()




def _openai_model() -> str:
    return os.getenv("OPENAI_MODEL", _DEFAULT_MODEL).strip() or _DEFAULT_MODEL


def _log_openai_error(exc: Exception) -> None:
    if isinstance(exc, AuthenticationError):
        warn(
            "Clave OpenAI inválida (401). "
            "Revise OPENAI_API_KEY en backend/.env"
        )
    elif isinstance(exc, RateLimitError):
        warn("Límite o cuota de OpenAI agotada (429). Usando respuesta local.")
    elif isinstance(exc, APIConnectionError):
        warn("Sin conexión con la API de OpenAI. Usando respuesta local.")
    elif isinstance(exc, APIStatusError):
        warn(f"Error HTTP OpenAI ({exc.status_code}): {exc}. Usando respuesta local.")
    elif isinstance(exc, OpenAIError):
        warn(f"Error OpenAI: {exc}. Usando respuesta local.")
    else:
        warn(f"Error inesperado en OpenAI: {exc}. Usando respuesta local.")


@dataclass
class ClarificationOption:
    id: str
    label: str
    description: str
    series: list[str]
    date_from: str
    date_to: str
    analysis_type: str


@dataclass
class ClarificationNeeded:
    original_query: str
    interpretation: str
    question: str
    options: list[ClarificationOption]
    allow_free_text: bool = True
    context: dict | None = None
    used_llm: bool = False
    openai_tokens: dict[str, int] | None = None
    # True → se pregunta al usuario; False → se ejecutan las opciones directamente.
    ask_user: bool = False



def _try_regional_mineral_overview(query_text: str) -> OrchestrationResult | None:
    """
    Resuelve directamente producción minera por departamento cuando la consulta
    lo pide (p. ej. «zinc por regiones»). Evita que GPT elija cotización LME.
    """
    from app.analysis.rag import (
        extract_commodity_from_query,
        find_departmental_production_codes,
        query_wants_regional_mineral_overview,
    )

    if not query_wants_regional_mineral_overview(query_text):
        return None

    codes = find_departmental_production_codes(query_text)
    valid, _ = validate_codes(codes)
    if len(valid) < 2:
        return None

    date_from, date_to = _detect_dates_from_text(query_text)
    commodity = extract_commodity_from_query(query_text) or "mineral"
    debug(
        f"Overview departamental: {commodity} → {len(valid)} series "
        f"({', '.join(valid[:4])}{'…' if len(valid) > 4 else ''})"
    )
    return OrchestrationResult(
        series=valid,
        date_from=date_from,
        date_to=date_to,
        analysis_type="overview",
        confidence=0.94,
        explanation=(
            f"Producción de {commodity} por departamento ({len(valid)} regiones). "
            "Series de volumen minero BCRP, no cotización internacional."
        ),
        used_llm=False,
        rag_used=True,
    )


def _same_geography(code_a: str, code_b: str) -> bool:
    """False si los grupos de dos series nombran departamentos distintos.

    ``prefer_monthly_code`` empareja por nombre corto y «Total Exportaciones» de Piura
    (trimestral) acababa en «Total Exportaciones» de Amazonas (mensual).
    """
    from app.catalog.metadata_catalog import get_catalog
    from app.nlq.geography import detect_departments

    cat = get_catalog()
    a, b = cat.get(code_a), cat.get(code_b)
    if not a or not b:
        return True
    return detect_departments(a.group or "") == detect_departments(b.group or "")


def _prefer_monthly_series(outcome: OrchestrationResult) -> OrchestrationResult:
    from app.catalog.series_catalog import prefer_monthly_code

    preferred = []
    for code in outcome.series:
        monthly = prefer_monthly_code(code)
        preferred.append(monthly if _same_geography(code, monthly) else code)
    outcome.series = preferred
    return outcome


def _constrain_outcome_to_geography(
    query_text: str,
    outcome: OrchestrationResult,
) -> OrchestrationResult:
    """
    Si la consulta nombra departamento(s), evita planes GPT con regiones incorrectas
    o comparaciones espurias (p. ej. Arequipa cuando se pidió Puno).
    """
    try:
        from app.analysis.rag import (
            extract_commodity_from_query,
            find_departmental_production_codes,
            series_looks_departmental,
            series_looks_like_lme_quote,
        )
        from app.nlq.geography import analyze_geography, detect_departments, _display, _norm as geo_norm
        from app.catalog.metadata_catalog import get_catalog
    except Exception:
        return outcome

    geo = analyze_geography(query_text)
    if geo.status == "specific" and geo.primary_series:
        outcome.series = geo.primary_series[:6]
        outcome.analysis_type = (
            geo.analysis_type
            if geo.analysis_type != "comparison" or len(geo.primary_series) >= 2
            else "evolution"
        )
        if geo.interpretation:
            outcome.explanation = geo.interpretation
        return outcome

    depts = detect_departments(query_text)
    if not depts:
        return outcome

    cat = get_catalog()
    commodity = extract_commodity_from_query(query_text)

    def _dept_of_code(code: str) -> str | None:
        meta = cat.get(code)
        if not meta:
            return None
        name = meta.name_short or meta.name
        if not series_looks_departmental(name):
            return None
        return geo_norm(name.split(" - ", 1)[1].split("(")[0].strip())

    if len(depts) == 1 and commodity:
        codes = find_departmental_production_codes(query_text, max_regions=1)
        valid, _ = validate_codes(codes)
        if valid:
            outcome.series = valid
            outcome.analysis_type = "evolution"
            dname = _display(depts[0])
            outcome.explanation = (
                f"Producción de {commodity} en {dname} "
                "(serie departamental del BCRP)."
            )
            return outcome

    if len(depts) >= 2 and commodity:
        codes = find_departmental_production_codes(query_text, max_regions=len(depts))
        valid, _ = validate_codes(codes)
        if len(valid) >= 2:
            outcome.series = valid[:2]
            outcome.analysis_type = "comparison"
            return outcome

    # Filtrar series del plan que no correspondan a departamentos mencionados
    dept_set = set(depts)
    filtered = [
        c for c in outcome.series
        if (d := _dept_of_code(c)) is None or d in dept_set
    ]
    if filtered and len(filtered) < len(outcome.series):
        outcome.series = filtered
        if len(filtered) == 1:
            outcome.analysis_type = "evolution"
    elif len(depts) == 1 and len(outcome.series) >= 2:
        # Comparación con una serie ajena al departamento pedido
        only = [c for c in outcome.series if (_dept_of_code(c) or "") in dept_set]
        if len(only) == 1:
            outcome.series = only
            outcome.analysis_type = "evolution"

    # Quitar cotizaciones LME si hay intención departamental
    if depts and commodity:
        non_lme = [
            c for c in outcome.series
            if (m := cat.get(c))
            and not series_looks_like_lme_quote(
                m.name_short or m.name, m.group or "", m.category_label or ""
            )
        ]
        if non_lme:
            outcome.series = non_lme[:6]
            if len(outcome.series) == 1:
                outcome.analysis_type = "evolution"

    return outcome


def _wants_comparison_query(text: str) -> bool:
    from app.nlq.comparison_resolver import wants_comparison
    return wants_comparison(text)


def _explicit_year_in_query(text: str) -> bool:
    from app.nlq.query_planner import normalize_text
    return bool(re.search(r"\d{4}", normalize_text(text)))


def _query_has_relative_period(text: str) -> bool:
    from app.nlq.query_planner import normalize_text
    q = _number_words_to_digits(normalize_text(text))
    if re.search(r"ultim[oa]s?\s+\d+\s*(anos?|meses?)|\b(ultim[oa]|esta|este)\s+(semana|mes)\b", q):
        return True
    if re.search(r"este\s+ano|ano pasado|ano anterior|lo que va del?\s+ano", q):
        return True
    return False


def _align_dates_with_query(query_text: str, outcome: OrchestrationResult) -> OrchestrationResult:
    """Prioriza el periodo que fija el texto sobre el que propone el planificador.

    Si el texto trae un periodo reconocible («de 2022 a 2024», «diciembre de 2024»,
    «últimos 5 años») manda el texto: el LLM a veces lo reinterpreta (p. ej. «fin de
    periodo de 2022 a 2024» → desde 2022-12). Sin año explícito se usa el rango por
    defecto calculado desde hoy.
    """
    explicit = _detect_explicit_dates(query_text)
    if explicit is not None:
        outcome.date_from, outcome.date_to = explicit
    elif not _explicit_year_in_query(query_text):
        outcome.date_from, outcome.date_to = _years_ago(5), _current_month()
    return outcome


def _explicit_period(text: str) -> bool:
    """True si el usuario fijó el periodo (año explícito, periodo relativo o gobierno)."""
    from app.nlq.query_planner import detect_presidential_period

    return (
        _explicit_year_in_query(text)
        or _query_has_relative_period(text)
        or detect_presidential_period(text) is not None
    )


# Sin periodo explícito, las series que terminaron hace más de estos años se descartan
# de los candidatos (p. ej. cotizaciones de 1950–1957 ante «¿a cuánto está el dólar?»).
_STALE_SERIES_YEARS = 15


def _rank_by_query_period(query_text: str, candidates: list[dict]) -> list[dict]:
    """Ordena candidatos según cubran el periodo pedido (ver ``app.nlq.coverage``).

    - Periodo explícito: se descartan las series sin datos en ese periodo.
    - Sin periodo: se relegan las que no cubren el rango por defecto y se descartan las
      que terminaron hace más de ``_STALE_SERIES_YEARS`` años.
    Si no queda ninguna, se conserva la lista original.
    """
    from app.nlq.coverage import rank_candidates

    if not candidates:
        return candidates
    date_from, date_to = _detect_dates_from_text(query_text)
    if _explicit_period(query_text):
        return rank_candidates(candidates, date_from, date_to, drop_uncovered=True)
    ranked = rank_candidates(candidates, date_from, date_to)
    return rank_candidates(ranked, _years_ago(_STALE_SERIES_YEARS), date_to, drop_uncovered=True)


def _series_label(code: str) -> str:
    from app.catalog.metadata_catalog import get_catalog

    meta = get_catalog().get(code)
    return f"«{(meta.name_short or meta.name) if meta else code}» ({code})"


def _fix_analysis_type_for_count(outcome: OrchestrationResult) -> None:
    n = len(outcome.series)
    if outcome.analysis_type == "comparison" and n < 2:
        outcome.analysis_type = "evolution"
    elif outcome.analysis_type == "overview" and n < 2:
        outcome.analysis_type = "evolution"


def _dedupe_series(outcome: OrchestrationResult) -> OrchestrationResult:
    """Quita códigos repetidos conservando el orden.

    El plan podía traer el mismo código varias veces (PN01234PM ×3): el LLM los repite o
    ``prefer_monthly_code`` lleva varias series diarias/anuales a la misma mensual.
    """
    outcome.series = list(dict.fromkeys(
        str(c).strip().upper() for c in outcome.series if str(c).strip()
    ))
    if outcome.alternatives:
        outcome.alternatives = [
            c for c in dict.fromkeys(outcome.alternatives) if c not in outcome.series
        ]
    _fix_analysis_type_for_count(outcome)
    return outcome


# Palabras demasiado comunes en los nombres del catálogo para indicar el tema.
_GENERIC_WORDS = frozenset({
    "peru", "total", "nacional", "mensual", "millones", "miles", "valores", "indice",
    "variacion", "porcentual", "promedio", "periodo", "segun", "sobre",
})


def _topic_words(text: str) -> set[str]:
    from app.nlq.query_planner import normalize_text

    return {
        w for w in re.findall(r"[a-z]+", normalize_text(text or ""))
        if len(w) >= 5 and w not in _GENERIC_WORDS
    }


def _rank_alternatives(query_text: str, original: str, alternatives: list[str]) -> list[str]:
    """Ordena las candidatas de reemplazo por afinidad temática con la consulta y con la
    serie que no tenía datos (antes se tomaba sin más la primera candidata RAG, p. ej.
    «BCI Perú» en lugar de una serie de exportaciones)."""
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


def _enforce_coverage(query_text: str, outcome: OrchestrationResult) -> OrchestrationResult:
    """Garantiza que el plan tenga series con datos (según catálogo) en su periodo.

    1. Si algunas series cubren el periodo y otras no, se quitan las que no.
    2. Si ninguna lo cubre y el usuario no fijó periodo, se respeta la serie elegida y se
       usa su rango más reciente (p. ej. arribos a hospedajes, que terminan en 2019),
       salvo que sea obsoleta (terminó hace más de ``_STALE_SERIES_YEARS`` años).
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
        _fix_analysis_type_for_count(outcome)
        return outcome

    original = outcome.series[0]
    explicit = _explicit_period(query_text)
    stale = all(
        covers_period(c, _years_ago(_STALE_SERIES_YEARS), _current_month()) is False
        for c in outcome.series
    )
    window = latest_window(outcome.series)

    def _use_latest_window() -> OrchestrationResult:
        outcome.date_from, outcome.date_to = window
        outcome.period_note = (
            f"{_series_label(original)} solo tiene datos hasta {window[1]}; mostramos "
            f"el rango más reciente disponible ({window[0]}–{window[1]})."
        )
        return outcome

    if not explicit and not stale and window:
        return _use_latest_window()

    alternatives = _rank_alternatives(query_text, original, [
        c for c in (outcome.alternatives or [])
        if c not in outcome.series and covers_period(c, df, dt) is True
    ])
    if alternatives:
        outcome.series = alternatives[:1]
        _fix_analysis_type_for_count(outcome)
        outcome.period_note = (
            f"{_series_label(original)} no tiene datos para {df}–{dt}; mostramos "
            f"{_series_label(alternatives[0])}, que sí los tiene."
        )
        debug(f"Cobertura: {original} → {alternatives[0]} ({df}–{dt})")
        return outcome

    if not explicit and window:
        return _use_latest_window()
    return outcome



def _auto_execute_from_options(
    query_text: str,
    options: list[ClarificationOption],
    *,
    interpretation: str = "",
) -> OrchestrationResult:
    """Ejecuta de inmediato todos los indicadores candidatos (sin menú de selección)."""
    codes: list[str] = []
    for opt in options:
        for code in opt.series:
            c = str(code).strip().upper()
            if c and c not in codes:
                codes.append(c)

    valid, _ = validate_codes(codes[:6])
    if not valid:
        valid, _ = validate_codes([opt.series[0] for opt in options if opt.series][:1])
    if not valid:
        raise ValueError("No hay series válidas para ejecutar.")

    date_from, date_to = _detect_dates_from_text(query_text)
    wants_cmp = _wants_comparison_query(query_text)

    if wants_cmp and len(valid) >= 2:
        analysis_type = "comparison"
        valid = valid[:2]
    elif len(valid) >= 3:
        analysis_type = "overview"
    elif len(valid) == 2:
        analysis_type = "comparison"
    else:
        analysis_type = "evolution"

    explanation = interpretation.strip() or (
        f"Mostramos {len(valid)} indicadores relacionados con tu consulta."
    )
    return OrchestrationResult(
        series=valid,
        date_from=date_from,
        date_to=date_to,
        analysis_type=_validate_analysis_type(analysis_type),
        confidence=0.78,
        explanation=explanation[:500],
        used_llm=True,
        rag_used=True,
    )


def _auto_execute_from_clarification(
    query_text: str, clar: ClarificationNeeded
) -> OrchestrationResult:
    return _auto_execute_from_options(
        query_text, clar.options, interpretation=clar.interpretation
    )


def _finalize_plan_outcome(
    query_text: str,
    outcome: OrchestrationResult | ClarificationNeeded,
) -> OrchestrationResult | ClarificationNeeded:
    from app.analysis.rag import apply_regional_overview_if_needed

    if isinstance(outcome, ClarificationNeeded) and outcome.ask_user:
        # Consulta genuinamente ambigua: el usuario elige la lectura.
        return outcome
    if isinstance(outcome, ClarificationNeeded):
        outcome = _auto_execute_from_clarification(query_text, outcome)

    regional = _try_regional_mineral_overview(query_text)
    if regional is not None:
        outcome = regional

    outcome = _prefer_monthly_series(outcome)
    outcome = _constrain_outcome_to_geography(query_text, outcome)
    outcome = _align_dates_with_query(query_text, outcome)
    outcome = apply_regional_overview_if_needed(query_text, outcome)
    outcome = _dedupe_series(outcome)
    outcome = _enforce_coverage(query_text, outcome)
    outcome.period_explicit = _explicit_period(query_text)
    _point_if_single_period(query_text, outcome)
    return outcome


def _point_if_single_period(query_text: str, outcome: OrchestrationResult) -> None:
    """Un solo indicador en un solo mes fijado por el usuario («la inflación a diciembre
    de 2024», «reservas a fines de junio de 2025») es un valor puntual. Si pide datos
    diarios de ese mes («tipo de cambio diario en marzo») sigue siendo una evolución."""
    from app.catalog import series_ranker as sr
    from app.catalog.metadata_catalog import get_catalog

    if len(outcome.series) != 1 or outcome.analysis_type not in ("evolution", "variation"):
        return
    if not outcome.period_explicit or outcome.date_from != outcome.date_to:
        return
    if _detect_explicit_dates(query_text) != (outcome.date_from, outcome.date_to):
        return
    meta = get_catalog().get(outcome.series[0])
    if (meta and meta.frequency == "diaria") or sr.parse_query(query_text).frequency == "diaria":
        return
    outcome.analysis_type = "point"


async def plan_query(
    query_text: str,
    clarification_answer: Optional[str] = None,
    clarification_context: Optional[dict] = None,
) -> OrchestrationResult | ClarificationNeeded | OutOfDomain:
    """
    Planifica la consulta. Por defecto ejecuta directamente; devuelve
    ``ClarificationNeeded`` (``ask_user=True``) solo si la consulta es genuinamente
    ambigua (ver ``clarification_policy``) y ``OutOfDomain`` si no trata de
    estadísticas del BCRP.
    """
    if clarification_answer and clarification_context:
        resolved = _resolve_clarification_answer(
            clarification_answer, clarification_context
        )
        if resolved:
            return _finalize_plan_outcome(query_text, resolved)
        query_text = (
            f"{clarification_context.get('original_query', query_text)}. "
            f"Aclaración del usuario: {clarification_answer}"
        )

    # Guardia de dominio (no aplica a respuestas de aclaración: el usuario ya eligió).
    strong_vocab = True
    doubt = None
    if not clarification_answer:
        refusal = pre_planning_refusal(query_text, llm_available=is_openai_available())
        if refusal is not None:
            return refusal
        assessment = assess_domain(query_text)
        strong_vocab = assessment.strong_vocab
        # Otro país o tema ajeno con palabras económicas incidentales: los atajos por
        # reglas responderían con series peruanas; decide primero el LLM.
        doubt = assessment.doubt_reason

        # Política de aclaración determinista (calibrada con el golden set v1):
        # lectura dominante → se responde; varias lecturas sin dominante → se pregunta.
        decided = None if doubt else _plan_by_clarification_policy(query_text)
        if decided is not None:
            return _finalize_plan_outcome(query_text, decided)

    if (not strong_vocab or doubt) and is_openai_available():
        # Sin vocabulario económico claro (o con señal de duda): decide el planificador
        # LLM (puede declarar la consulta fuera de dominio). Los atajos por reglas no
        # aplican aquí.
        try:
            outcome = await _plan_with_openai(query_text)
            if isinstance(outcome, OutOfDomain):
                return outcome
            return _finalize_plan_outcome(query_text, outcome)
        except Exception as exc:
            _log_openai_error(exc)
        # El LLM falló: misma regla que sin LLM (sin vocabulario económico → rechazo).
        refusal = pre_planning_refusal(query_text, llm_available=False)
        if refusal is not None:
            return refusal

    if not clarification_answer:
        try:
            from app.nlq.comparison_resolver import resolve_comparison_query
            cmp = await resolve_comparison_query(query_text)
            if cmp is not None:
                return _finalize_plan_outcome(query_text, cmp)
        except Exception:
            pass

    regional = _try_regional_mineral_overview(query_text)
    if regional is not None:
        return _finalize_plan_outcome(query_text, regional)

    geo_outcome = _plan_geography(query_text)
    if geo_outcome is not None:
        return _finalize_plan_outcome(query_text, geo_outcome)

    # Ruta principal: RAG + GPT (sin capas de constantes que desvían la consulta)
    if is_openai_available() and strong_vocab:
        try:
            outcome = await _plan_with_openai(query_text)
            if isinstance(outcome, OutOfDomain):
                return outcome
            return _finalize_plan_outcome(query_text, outcome)
        except Exception as exc:
            _log_openai_error(exc)

    # Sin OpenAI: panorama macro, tema explícito (commodity/sector) o recuperación
    # híbrida (BM25 sin red; denso si hay embeddings) + ranker del catálogo.
    if not clarification_answer:
        overview = _plan_overview(query_text)
        if overview is not None:
            return _finalize_plan_outcome(query_text, overview)

        theme = _plan_thematic(query_text)
        if theme is not None:
            return _finalize_plan_outcome(query_text, theme)

        # Término genérico sin lectura dominante en el catálogo («tasas de interés»,
        # «expectativas») y sin LLM que desambigüe: se pregunta con las lecturas del
        # catálogo en vez de graficar la primera.
        from app.catalog.series_ranker import parse_query
        from app.nlq.clarification_policy import is_generic_short_query

        intent = parse_query(query_text)
        if (
            len(intent.groups) == 1
            and not intent.wants_regional_breakdown
            and is_generic_short_query(query_text)
        ):
            clar = _catalog_clarification(query_text, ambiguous=True)
            if len(clar.options) >= 3:
                return clar

        rag_outcome = await _plan_with_rag(query_text)
        if rag_outcome is not None:
            return _finalize_plan_outcome(query_text, rag_outcome)

    try:
        fallback = await _plan_fallback(query_text)
    except Exception as exc:
        if not is_provider_error(exc):
            raise
        # Última red de seguridad (RNF03): planificador puramente por reglas.
        _log_openai_error(exc)
        fallback = _orchestrate_fallback(query_text)
    return _finalize_plan_outcome(query_text, fallback)


def _plan_overview(query_text: str) -> OrchestrationResult | None:
    """Panorama macro (≥ 3 indicadores clave) para «¿Cómo está la economía?» y similares."""
    from app.nlq.query_planner import is_overview_query, resolve_overview_series

    if not is_overview_query(query_text):
        return None
    codes = resolve_overview_series()
    if len(codes) < 3:
        return None
    date_from, date_to = _detect_dates_from_text(query_text)
    return OrchestrationResult(
        series=codes,
        date_from=date_from,
        date_to=date_to,
        analysis_type="overview",
        confidence=0.9,
        explanation="Panorama macroeconómico general del Perú con indicadores clave.",
        used_llm=False,
    )


def _plan_theme_overview(query_text: str) -> OrchestrationResult | None:
    """Pregunta general sobre un tema («¿cómo anda el mercado laboral?») → panorama de
    las series de referencia de sus categorías del catálogo (lectura dominante)."""
    from app.nlq.query_themes import plan_theme_overview

    plan = plan_theme_overview(query_text)
    if plan is None:
        return None
    valid, _ = validate_codes(plan.codes)
    if len(valid) < 2:
        return None
    date_from, date_to = _detect_dates_from_text(query_text)
    return OrchestrationResult(
        series=valid[:6],
        date_from=date_from,
        date_to=date_to,
        analysis_type="overview",
        confidence=0.9,
        explanation=plan.interpretation,
        used_llm=False,
    )


def _commodity_clarification(query_text: str, commodity: str) -> ClarificationNeeded | None:
    """«cobre» a secas: ¿cotización internacional o producción (nacional / por región)?

    Las series de cada lectura las elige el ranker del catálogo (antes: subcadenas
    fijas de nombres de grupo).
    """
    from app.nlq.clarification_policy import commodity_labels
    from app.nlq.query_themes import production_series, quote_series

    date_from, date_to = _detect_dates_from_text(query_text)
    label = commodity_labels().get(commodity, commodity)

    options: list[ClarificationOption] = []
    quote = quote_series(commodity)
    if quote:
        options.append(ClarificationOption(
            id="cotizacion", label=f"Precio internacional del {label}",
            description="Cotización internacional mensual (US$), referencia de mercado.",
            series=[quote], date_from=date_from, date_to=date_to, analysis_type="evolution",
        ))
    national = production_series(commodity)
    if national:
        options.append(ClarificationOption(
            id="produccion", label=f"Producción nacional de {label}",
            description="Volumen producido en el Perú (serie mensual del BCRP).",
            series=[national], date_from=date_from, date_to=date_to, analysis_type="evolution",
        ))
    try:
        from app.analysis.rag import find_departmental_production_codes

        regional, _ = validate_codes(
            find_departmental_production_codes(f"producción de {label} por departamento")
        )
    except Exception:
        regional = []
    if len(regional) >= 2:
        options.append(ClarificationOption(
            id="regiones", label=f"Producción de {label} por departamento",
            description="Comparación de la producción entre las principales regiones.",
            series=regional[:6], date_from=date_from, date_to=date_to, analysis_type="overview",
        ))
    if len(options) < 2:
        return None
    clar = _build_user_clarification(
        query_text,
        options,
        interpretation=(
            f"«{query_text.strip()}» puede referirse al precio internacional del {label} "
            "o a su producción en el Perú: son series distintas."
        ),
        question=f"¿Qué quieres ver del {label}?",
    )
    clar.used_llm = False
    return clar


def _plan_by_clarification_policy(
    query_text: str,
) -> OrchestrationResult | ClarificationNeeded | None:
    """Decisiones deterministas de la política de aclaración (antes del LLM).

    - Panorama general → ejecutar el panorama (lectura dominante).
    - Término canónico suelto («reservas», «dólar») → ejecutar su serie de referencia.
    - Mineral suelto («cobre») → preguntar: cotización vs. producción.
    """
    from app.nlq.clarification_policy import ambiguous_commodity, is_short_unqualified_query

    overview = _plan_overview(query_text)
    if overview is not None:
        return overview
    theme_overview = _plan_theme_overview(query_text)
    if theme_overview is not None:
        return theme_overview
    if not is_short_unqualified_query(query_text):
        return None
    commodity = ambiguous_commodity(query_text)
    if commodity:
        return _commodity_clarification(query_text, commodity)
    from app.nlq.query_themes import has_clear_thematic_intent

    if has_clear_thematic_intent(query_text):
        # «indicadores del sector pesquero»: panorama del tema, no una sola serie.
        theme = _plan_thematic(query_text)
        if theme is not None:
            return theme
    canon = _plan_canonical(query_text)
    if canon is not None and len(canon.series) == 1:
        return canon
    return None


def _plan_catalog_reference(
    query_text: str,
    *,
    retrieval: list[str] | None = None,
) -> OrchestrationResult | None:
    """Serie(s) de referencia del catálogo para los conceptos de la consulta.

    Sustituye a las tablas de conceptos/indicadores escritas a mano: el ranker del
    catálogo (cobertura léxica por campo + metadatos) elige una serie por concepto
    («PBI y desempleo» → dos). ``retrieval``: códigos de la recuperación híbrida (BM25 y,
    si hay OpenAI, densa), que suman como señal. None si nada cubre la consulta con
    confianza (el llamador debe aclarar en vez de adivinar).
    """
    from app.catalog import series_ranker as sr
    from app.nlq.indicators import _analysis_for_single
    from app.nlq.typos import correct_query_typos

    date_from, date_to = _detect_dates_from_text(query_text)
    period = (date_from, date_to) if _explicit_period(query_text) else None
    text = correct_query_typos(query_text)
    concepts = sr.resolve_concepts(text, period=period, retrieval=retrieval)
    if not concepts:
        return None
    codes = _concept_codes(concepts)
    valid, _ = validate_codes(codes)
    if not valid:
        return None
    if len(valid) == 1:
        analysis_type = _analysis_for_single(query_text)
    elif len(valid) == 2:
        analysis_type = "comparison"
    else:
        analysis_type = "overview"
    ranked = sr.rank(text, limit=12, period=period, retrieval=retrieval)
    alternatives = [r.code for r in ranked if r.code not in valid and r.coverage >= sr.CONFIDENT_COVERAGE]
    names = ", ".join(_series_label(c) for c in valid[:3])
    return OrchestrationResult(
        series=valid[:6],
        date_from=date_from,
        date_to=date_to,
        analysis_type=analysis_type,
        confidence=round(min(0.95, 0.6 + 0.35 * min(c.coverage for c in concepts)), 2),
        explanation=f"Serie(s) del catálogo BCRP que mejor responden a tu consulta: {names}.",
        used_llm=False,
        alternatives=alternatives,
    )


def _concept_codes(concepts: list) -> list[str]:
    """Código por concepto; con varios conceptos, el que pide explícitamente la
    cotización o la producción de un producto («el precio del cobre») usa la misma
    serie que la consulta temática de ese producto."""
    from app.nlq.query_themes import commodity_series_for

    codes: list[str] = []
    for c in concepts:
        code = c.code
        if len(concepts) >= 2:
            code = commodity_series_for(str(c.explain.get("concepto") or "")) or code
        if code not in codes:
            codes.append(code)
    return codes


def _multi_concept_codes(query_text: str) -> list[str]:
    """Series de la consulta si nombra ≥ 2 indicadores distintos (si no, [])."""
    from app.catalog import series_ranker as sr
    from app.nlq.typos import correct_query_typos

    date_from, date_to = _detect_dates_from_text(query_text)
    period = (date_from, date_to) if _explicit_period(query_text) else None
    concepts = sr.resolve_concepts(correct_query_typos(query_text), period=period)
    return _concept_codes(concepts) if len(concepts) >= 2 else []


def _catalog_clarification(query_text: str, *, ambiguous: bool = False) -> ClarificationNeeded:
    """Se pregunta con opciones del catálogo en lugar de graficar una serie que no se
    pidió: ninguna serie cubre la consulta con confianza (opciones cercanas o, si no hay,
    el panorama de referencia) o, con ``ambiguous``, el término abarca varias lecturas
    (una opción por grupo del catálogo)."""
    from app.catalog import series_ranker as sr
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    date_from, date_to = _detect_dates_from_text(query_text)
    min_cov = sr.CONFIDENT_COVERAGE if ambiguous else 0.25
    picks = [r.code for r in sr.diversified(sr.rank(query_text, limit=60), limit=4, min_coverage=min_cov)]
    if ambiguous:
        interpretation = (
            f"«{query_text.strip()}» abarca varios indicadores distintos del catálogo del BCRP."
        )
        options = [
            ClarificationOption(
                id=f"cat{i + 1}", label=cat.get(c).name_short[:100],
                description=f"{cat.get(c).group} · {cat.get(c).frequency}"[:280],
                series=[c], date_from=date_from, date_to=date_to, analysis_type="evolution",
            )
            for i, c in enumerate(picks) if cat.get(c)
        ]
        clar = _build_user_clarification(
            query_text, options, interpretation=interpretation,
            question="¿Cuál de estos indicadores quieres ver?",
        )
        clar.used_llm = False
        return clar
    from_panorama = not picks
    if from_panorama:
        picks = sr.panorama_series(limit=4)
    options: list[ClarificationOption] = []
    for i, code in enumerate(picks):
        meta = cat.get(code)
        if not meta:
            continue
        options.append(ClarificationOption(
            id=f"cat{i + 1}",
            label=meta.name_short[:100],
            description=f"{meta.category_label} · {meta.frequency} · {meta.date_start}–{meta.date_end}"[:280],
            series=[code],
            date_from=date_from,
            date_to=date_to,
            analysis_type="evolution",
        ))
    interpretation = (
        f"No encontré en el catálogo del BCRP una serie que responda con claridad a "
        f"«{query_text.strip()}»."
    )
    question = (
        "¿Te sirve alguno de estos indicadores principales?" if from_panorama
        else "¿Te refieres a alguno de estos indicadores?"
    )
    clar = _build_user_clarification(query_text, options, interpretation=interpretation, question=question)
    clar.used_llm = False
    return clar


def _plan_regional(query_text: str) -> OrchestrationResult | None:
    try:
        from app.nlq.regional_groups import find_regional_group
    except Exception:
        return None
    group = find_regional_group(query_text)
    if group is None:
        return None
    valid, _ = validate_codes(group.codes)
    if len(valid) < 2:
        return None
    date_from, date_to = _detect_dates_from_text(query_text)
    analysis_type = _validate_analysis_type(group.analysis_type)
    return OrchestrationResult(
        series=valid[:6],
        date_from=date_from,
        date_to=date_to,
        analysis_type=analysis_type,
        confidence=0.93,
        explanation=group.interpretation,
        used_llm=False,
    )


def _plan_thematic(query_text: str) -> OrchestrationResult | None:
    """
    Ejecución determinista para consultas temáticas: cotizaciones de commodities,
    panoramas sectoriales (agricultura, minería, pesca), etc.
    """
    try:
        from app.nlq.query_themes import plan_thematic
    except Exception:
        return None

    plan = plan_thematic(query_text)
    if plan is None:
        return None

    valid, _ = validate_codes(plan.codes)
    if not valid:
        return None
    if len(valid) == 1:
        # «¿Cómo reaccionan las exportaciones ante el precio del cobre?»: el producto es
        # solo uno de los indicadores nombrados; lo resuelve la ruta de varios conceptos.
        multi = _multi_concept_codes(query_text)
        if len(multi) >= 2 and valid[0] in multi:
            return None

    date_from, date_to = _detect_dates_from_text(query_text)
    analysis_type = _validate_analysis_type(plan.analysis_type)
    if analysis_type == "comparison" and len(valid) < 2:
        analysis_type = "evolution"

    return OrchestrationResult(
        series=valid[:6],
        date_from=date_from,
        date_to=date_to,
        analysis_type=analysis_type,
        confidence=0.94,
        explanation=plan.interpretation,
        used_llm=False,
    )


async def _plan_with_rag(
    query_text: str,
) -> OrchestrationResult | ClarificationNeeded | None:
    """
    Planifica con la recuperación híbrida de series (BM25 en memoria siempre; denso con
    pgvector si hay OpenAI y BD) y el ranker del catálogo. Funciona SIN OpenAI: BM25 +
    metadatos bastan para elegir la serie de referencia. Las consultas por región se
    resuelven con las familias regionales del catálogo (Geografía = RE).
    Devuelve None si nada cubre la consulta con confianza (el llamador aclara).
    """
    try:
        from app.analysis.rag import (
            find_departmental_production_codes,
            is_rag_available,
            is_series_retrieval_available,
            query_suggests_regional_commodity,
            query_wants_production_volume,
            query_wants_regional_breakdown,
            retrieve,
            series_candidates_for_query,
        )
        from app.catalog import series_ranker as sr
        from app.nlq.query_planner import normalize_text
        from app.nlq.typos import correct_query_typos
    except Exception:
        return None

    if not is_series_retrieval_available():
        return None

    try:
        hits = await series_candidates_for_query(
            correct_query_typos(query_text), k=12, max_distance=0.72
        )
    except Exception as exc:
        # Ni BM25 ni embeddings disponibles: se sigue con el plan por reglas.
        warn(f"Recuperación de series no disponible para planificar ({type(exc).__name__}): {exc}")
        return None
    hits = _rank_by_query_period(query_text, hits)

    rag_docs: list[dict] = []
    rag_metrics: dict = {}
    if is_rag_available():
        try:
            from app.admin.rag_log import save_rag_log

            docs, metrics = await retrieve(
                query_text, k=12, doc_types=["series"], max_distance=0.72, return_metrics=True
            )
            rag_docs = docs
            rag_metrics = metrics
            await save_rag_log(
                query_text=query_text,
                source="nlq_planner",
                docs=docs,
                embed_ms=metrics.get("embed_ms"),
                search_ms=metrics.get("search_ms"),
            )
        except Exception:
            pass

    q = normalize_text(query_text)
    date_from, date_to = _detect_dates_from_text(query_text)
    wants_regional = (
        query_wants_regional_breakdown(query_text)
        or (query_wants_production_volume(query_text) and " por " in q)
        or query_suggests_regional_commodity(query_text)
    )
    if wants_regional:
        codes = find_departmental_production_codes(query_text) or sr.regional_codes_for(query_text)
        valid, _ = validate_codes(codes)
        if len(valid) >= 2:
            label = _series_label(valid[0]).split(" - ")[0].strip("«")
            return OrchestrationResult(
                series=valid,
                date_from=date_from,
                date_to=date_to,
                analysis_type="overview",
                confidence=0.88,
                explanation=(
                    f"Comparación regional de {label} entre {len(valid)} departamentos "
                    "(series BCRP por departamento)."
                ),
                used_llm=False,
                rag_used=True,
                rag_docs=rag_docs or None,
                rag_metrics=rag_metrics or None,
            )

    retrieval = [str(h["code"]).upper() for h in hits if h.get("code")]
    outcome = _plan_catalog_reference(query_text, retrieval=retrieval)
    if outcome is None:
        return None
    outcome.rag_used = bool(retrieval)
    outcome.rag_docs = rag_docs or None
    outcome.rag_metrics = rag_metrics or None
    outcome.alternatives = list(dict.fromkeys(
        (outcome.alternatives or []) + [c for c in retrieval if c not in outcome.series]
    ))
    return outcome


def _plan_canonical(query_text: str) -> OrchestrationResult | None:
    """
    Ejecución determinista cuando la consulta apunta a indicadores macro
    canónicos (PBI, inflación, tipo de cambio, tasa de referencia, etc.).
    Evita que la búsqueda de texto libre confunda el indicador (p. ej. "PBI de
    Perú" → Petroperú/Electroperú). Devuelve None si no hay match claro.
    """
    try:
        from app.nlq.indicators import plan as canonical_plan
    except Exception:
        return None

    date_from, date_to = _detect_dates_from_text(query_text)
    # Con periodo explícito, la referencia debe tener datos en él («exportaciones del
    # primer trimestre de 2024» no es una serie de 1898-1933).
    period = (date_from, date_to) if _explicit_period(query_text) else None
    plan = canonical_plan(query_text, period=period)
    if plan is None:
        return None

    valid, _ = validate_codes(plan.codes)
    if not valid:
        return None

    analysis_type = _validate_analysis_type(plan.analysis_type)
    if analysis_type == "comparison" and len(valid) < 2:
        analysis_type = "evolution"

    from app.nlq.indicators import canonical_candidates

    chosen = valid[:6] if plan.is_overview else valid[:2]
    return OrchestrationResult(
        series=chosen,
        date_from=date_from,
        date_to=date_to,
        analysis_type=analysis_type,
        confidence=0.95,
        explanation=plan.interpretation,
        used_llm=False,
        alternatives=[
            c["code"] for c in canonical_candidates(query_text, limit=8)
            if c["code"] not in chosen
        ],
    )


def _plan_geography(
    query_text: str,
) -> OrchestrationResult | ClarificationNeeded | None:
    """
    Enruta consultas con intención geográfica (por departamento):
    - specific   → ejecuta la(s) serie(s) departamental(es) directamente.
    - unsupported→ aclara que el indicador no existe por departamento y ofrece alternativas.
    - clarify    → ofrece los indicadores departamentales disponibles.
    """
    try:
        from app.nlq.geography import analyze_geography
    except Exception:
        return None

    geo = analyze_geography(query_text)
    if geo.status == "none":
        return None

    date_from, date_to = _detect_dates_from_text(query_text)

    if geo.status == "specific" and geo.primary_series:
        analysis_type = _validate_analysis_type(geo.analysis_type)
        if analysis_type == "comparison" and len(geo.primary_series) < 2:
            analysis_type = "evolution"
        return OrchestrationResult(
            series=geo.primary_series[:2],
            date_from=date_from,
            date_to=date_to,
            analysis_type=analysis_type,
            confidence=0.9,
            explanation=geo.interpretation or "Indicador departamental del BCRP.",
            used_llm=False,
        )

    # unsupported / clarify → construir opciones
    options: list[ClarificationOption] = []

    if geo.status == "unsupported" and geo.national_codes:
        valid_nat, _ = validate_codes(geo.national_codes)
        if valid_nat:
            options.append(
                ClarificationOption(
                    id="nacional",
                    label=f"Ver {geo.theme_label} a nivel nacional",
                    description="El BCRP publica este indicador solo a nivel nacional / Lima.",
                    series=valid_nat[:1],
                    date_from=date_from,
                    date_to=date_to,
                    analysis_type="evolution",
                )
            )

    for i, opt in enumerate(geo.options[:6]):
        valid, _ = validate_codes([opt.code])
        if not valid:
            continue
        options.append(
            ClarificationOption(
                id=opt.code,
                label=opt.label[:120],
                description=opt.description[:280],
                series=valid,
                date_from=date_from,
                date_to=date_to,
                analysis_type=_validate_analysis_type(opt.analysis_type),
            )
        )

    if not options:
        return None

    if geo.status == "unsupported" and len(options) >= 2:
        # Lo pedido no existe (p. ej. inflación de Arequipa: el BCRP solo publica el IPC
        # de Lima): se pregunta en vez de graficar series que el usuario no pidió.
        clar = _build_user_clarification(
            query_text,
            options,
            interpretation=geo.note or geo.interpretation,
            question=(
                f"El BCRP no publica «{geo.theme_label}» por departamento. "
                "¿Quieres ver el dato nacional o un indicador disponible para la región?"
            ),
        )
        clar.used_llm = False
        return clar

    return _auto_execute_from_options(
        query_text,
        options,
        interpretation=geo.interpretation or geo.note or "Indicadores geográficos relacionados.",
    )


async def orchestrate(query_text: str) -> OrchestrationResult:
    """Compatibilidad: ejecuta directo sin aclaración intermedia."""
    return await plan_query(query_text)



_SYSTEM_PROMPT = """\
Eres un asistente experto en estadísticas macroeconómicas del BCRP \
(Banco Central de Reserva del Perú).
Tu ÚNICA función es mapear la consulta del usuario a series del catálogo BCRP \
y parámetros de tiempo.
Responde EXCLUSIVAMENTE con un objeto JSON válido. \
NO incluyas texto adicional, markdown ni bloques de código.

El JSON debe tener EXACTAMENTE esta estructura (sin campos adicionales):
{
  "series": ["CODIGO1"],
  "date_from": "YYYY-MM",
  "date_to": "YYYY-MM",
  "analysis_type": "evolution",
  "confidence": 0.9,
  "explanation": "breve explicación"
}

Reglas estrictas:
- "series": lista de 1 o 2 códigos EXACTOS del catálogo adjunto
- "analysis_type": SOLO uno de: evolution | variation | comparison | point
  * evolution → serie temporal, historia, tendencia
  * variation → cambio porcentual, variación, crecimiento mes a mes
  * comparison → comparar dos series, vs, versus
  * point → último valor, valor actual
- "date_from" y "date_to": formato YYYY-MM
- Si el usuario dice "últimos N años": date_from = N años antes de hoy
- Si dice "en YYYY": date_from = YYYY-01, date_to = YYYY-12
- Si no especifica fechas: últimos 5 años
- Contexto Peru (interpreta fechas aunque no estén en metadatos):
  * "pandemia" / "covid" / "cuarentena" → date_from 2020-03, date_to 2021-12
  * "pospandemia" / "post pandemia" → date_from 2022-01, date_to 2023-12
- Elige SOLO entre los códigos del catálogo adjunto (vienen ordenados por pertinencia).
- Prefiere la serie agregada de referencia del concepto (p. ej. la variación del IPC \
de Lima para inflación, el tipo de cambio interbancario promedio para «el dólar», la \
tasa de referencia de la política monetaria para «tasa del BCRP»)
- NO elijas subseries sectoriales salvo que el usuario las pida explícitamente
- Prefiere series mensuales para consultas sin frecuencia explícita
- Si el usuario pide "comparar": usa "comparison" y selecciona 2 series distintas
"""

_SYSTEM_PLANNER_PROMPT = """\
Eres un asistente experto en estadísticas del BCRP (Perú).
Interpreta preguntas en lenguaje natural — incluidas preguntas largas, históricas \
o sobre sectores/gobiernos— y mapea a series del catálogo.

Responde SOLO con JSON válido (sin markdown).

Estructura:
{
  "action": "execute" | "clarify" | "fuera_de_dominio",
  "confidence": 0.85,
  "interpretation": "resumen de lo que entendiste en 1-2 frases",
  "series": ["CODIGO"],
  "date_from": "YYYY-MM",
  "date_to": "YYYY-MM",
  "analysis_type": "evolution",
  "explanation": "breve",
  "clarification_question": "pregunta al usuario",
  "options": [
    {
      "id": "opt1",
      "label": "título corto",
      "description": "qué mide y por qué es relevante",
      "series": ["CODIGO"],
      "date_from": "YYYY-MM",
      "date_to": "YYYY-MM",
      "analysis_type": "evolution"
    }
  ]
}

Reglas:
- action="fuera_de_dominio" si la consulta NO trata de economía o estadísticas del Perú \
  publicadas por el BCRP (p. ej., criptomonedas, consejos de inversión personal, cultura \
  general, traducciones, deportes, clima). En ese caso deja "series" vacío y explica en \
  "interpretation" por qué no corresponde. NUNCA fuerces series sin relación.
- Las preguntas sobre los propios datos del BCRP (disponibilidad, rezago de publicación, \
  metodología) SÍ están en dominio.
- action="clarify" con 2 a 4 "options" (una lectura distinta cada una) y una \
  "clarification_question" breve SOLO si la consulta es un término genérico que abarca \
  indicadores DISTINTOS sin una lectura dominante. Ejemplo: «tasas de interés» puede ser \
  la tasa de referencia del BCRP, las tasas activas (préstamos) o las pasivas (depósitos).
- Si existe una lectura dominante, usa action="execute": «¿cómo vamos con los precios?» → \
  inflación (IPC); «tipo de cambio del dólar» → tipo de cambio.
- En los demás casos action="execute" siempre que haya series candidatas; no uses \
  action="clarify" solo para que el usuario elija entre series parecidas
- Si hay varios indicadores similares, inclúyelos todos en "series" (hasta 6) con analysis_type \
  "overview" o "comparison" si piden comparar
- action="clarify" sin options si no existe ninguna serie razonable en el catálogo
- fuera del caso ambiguo anterior, preferir execute con múltiples series a ofrecer options
- NO ofrezcas series irrelevantes (ej. energía eléctrica si preguntan por minería)
- analysis_type: evolution | variation | comparison | point | overview
  * overview → dashboard con 3 a 6 series relacionadas (p. ej. producción por departamento)
- "cómo le fue" / desempeño / evolución → evolution
- series: 1 a 6 códigos EXACTOS del catálogo (usa varias cuando pidan por región/departamento)
- fechas YYYY-MM

Desambiguación producción vs precio — CRÍTICO:
- Si piden "producción", "extracción", "toneladas" o "por región/departamento": elige series \
  departamentales de volumen (formato «Producto - Departamento», geo=RE). NUNCA cotizaciones.
- Si piden "cotización", "precio internacional" o "LME": entonces sí series de cotizaciones \
  (categoría o grupo «Cotizaciones…» del catálogo adjunto).
- Si piden "por región" sin nombrar un departamento: action="execute" con 3-6 series del mismo \
  producto en distintos departamentos y analysis_type="overview".

Contexto Perú — gobiernos (si el usuario los menciona):
<<GOBIERNOS>>

Otros contextos:
- pandemia/covid → 2020-03 a 2021-12
- últimos N años → calcular desde HOY (fecha actual del servidor)
- Si piden comparar dos conceptos (oro/zinc, desempleo/pobreza): analysis_type="comparison" \
  y dos series distintas en "series"
- El tipo de cambio / precio del dólar («¿a cuánto está el dólar?») es una consulta \
  económica, nunca "fuera_de_dominio".
- Elige SOLO series cuya cobertura (columnas desde/hasta del catálogo) incluya el periodo \
  pedido; descarta series históricas que terminaron antes.
- Prefiere series mensuales salvo que la pregunta pida anual/trimestral
- Prefiere la serie agregada de referencia del concepto (la candidata que lo nombra sin \
  sub-ítems); NUNCA uses códigos que no estén en el catálogo adjunto.
- action="clarify" SOLO si ninguna serie del catálogo adjunto encaja claramente; \
  las options DEBEN ser específicas al tema de la consulta (mismo sector/commodity), \
  NUNCA repitas siempre las mismas series genéricas si la pregunta es distinta

Desagregación geográfica (por departamento) — IMPORTANTE:
- La columna "geo" del catálogo adjunto indica RE (serie departamental/regional) o PE/vacío \
  (nacional). Solo las series RE están desagregadas por departamento.
- Si piden un indicador por departamento y entre las candidatas NO hay ninguna serie RE de ese \
  indicador (p. ej. inflación/IPC, que el BCRP publica para Lima Metropolitana), usa \
  action="clarify" y explícalo en "interpretation"; NO devuelvas la serie nacional como si \
  fuera departamental.
- Si el catálogo adjunto incluye series con el nombre del departamento, prefiérelas cuando \
la pregunta mencione ese departamento.
"""


def _planner_system_prompt() -> str:
    """Prompt del planificador con los periodos presidenciales del archivo de datos
    (``data/gobiernos_peru.json``; el gobierno en curso queda abierto hasta hoy)."""
    from app.nlq.query_planner import presidential_periods_for_prompt

    return _SYSTEM_PLANNER_PROMPT.replace("<<GOBIERNOS>>", presidential_periods_for_prompt())


async def _plan_with_openai(
    query_text: str,
) -> OrchestrationResult | ClarificationNeeded | OutOfDomain:
    from app.nlq.query_planner import (
        format_candidates_for_prompt,
        format_rag_hint,
        gather_planner_candidates,
        is_complex_query,
    )

    client = get_openai_client()
    model = _openai_model()
    from app.nlq.typos import correct_query_typos

    corrected = correct_query_typos(query_text)
    limit = 45 if is_complex_query(query_text) else 35
    candidates = await gather_planner_candidates(query_text, limit=limit)
    # Solo series con datos en el periodo pedido (o, sin periodo, no obsoletas).
    candidates = _rank_by_query_period(query_text, candidates)
    catalog_text = format_candidates_for_prompt(candidates)
    rag_hint = format_rag_hint(candidates)

    rag_context = ""
    planner_rag_docs: list[dict] = []
    planner_rag_metrics: dict = {}
    try:
        from app.analysis.rag import fetch_rag_context_for_planner
        rag_context, planner_rag_docs, planner_rag_metrics = await fetch_rag_context_for_planner(
            query_text
        )
    except Exception:
        pass

    messages: list[dict[str, str]] = [
        {"role": "system", "content": _planner_system_prompt()},
        {
            "role": "user",
            "content": (
                f"{rag_context}{rag_hint}"
                f"Catálogo de series candidatas:\n{catalog_text}\n\n"
                f"Fecha de referencia (hoy): {date.today().isoformat()[:7]}\n"
                f"Consulta del usuario: {query_text}"
                + (
                    f"\nConsulta con typos corregidos: {corrected}"
                    if corrected != query_text else ""
                )
            ),
        },
    ]

    token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0}
    data, usage = await _request_orchestration_json(
        client, model, messages, max_tokens=900
    )
    _add_usage(token_usage, usage)

    action = str(data.get("action", "execute")).strip().lower()
    refusal = post_planning_refusal(
        query_text,
        planner_says_ood=action == "fuera_de_dominio",
        rag_distance=best_rag_distance(candidates),
    )
    if refusal is not None:
        debug(f"Consulta fuera de dominio ({refusal.reason}): {query_text[:80]}")
        refusal.openai_tokens = token_usage
        return refusal
    if action == "fuera_de_dominio":
        # Consulta claramente peruana (vocabulario fuerte, sin otro país ni tema ajeno:
        # esos casos ya los rechazó post_planning_refusal): no se acepta la negativa
        # del LLM. Antes se saltaba a la búsqueda semántica, que para «¿A cuánto estuvo
        # el dólar en 2024?» devolvía cotizaciones de 1950–1957; ahora se intenta
        # primero el indicador canónico o temático (determinista) y solo después el
        # resto de reglas.
        deterministic = (
            _plan_canonical(query_text)
            or _plan_thematic(query_text)
            or _plan_catalog_reference(query_text)
        )
        if deterministic is not None:
            debug(f"LLM declaró fuera de dominio; plan determinista: {deterministic.series}")
            deterministic.openai_tokens = token_usage
            return deterministic
        raise ValueError("El planificador declaró fuera de dominio una consulta económica.")

    outcome = _parse_planner_response(data, query_text, token_usage)
    if _planner_wants_fallback_clarify(data):
        fallback = await _plan_fallback(query_text)
        if isinstance(fallback, ClarificationNeeded):
            fallback.interpretation = (
                str(data.get("interpretation", ""))[:600] or fallback.interpretation
            )
            fallback.openai_tokens = token_usage
            fallback.used_llm = True
            return fallback
    if isinstance(outcome, ClarificationNeeded):
        outcome.used_llm = True
        outcome.openai_tokens = token_usage
        return outcome

    series_codes = outcome.series
    valid, invalid = validate_codes(series_codes)
    if invalid:
        messages.extend([
            {"role": "assistant", "content": json.dumps(data, ensure_ascii=False)},
            {
                "role": "user",
                "content": (
                    f"Los códigos {invalid} NO existen. "
                    "Usa solo códigos del catálogo o action=clarify con opciones válidas."
                ),
            },
        ])
        data, usage = await _request_orchestration_json(
            client, model, messages, temperature=0.0, max_tokens=900
        )
        _add_usage(token_usage, usage)
        outcome = _parse_planner_response(data, query_text, token_usage)
        if isinstance(outcome, ClarificationNeeded):
            outcome.used_llm = True
            outcome.openai_tokens = token_usage
            return outcome
        valid, invalid = validate_codes(outcome.series)
        if not valid:
            raise ValueError(f"Series inválidas: {invalid}")

    outcome = _correct_planner_outcome(query_text, outcome, candidates)
    outcome.alternatives = [
        str(c["code"]).upper() for c in candidates
        if c.get("code") and str(c["code"]).upper() not in outcome.series
    ]
    outcome.rag_used = bool(planner_rag_docs)
    outcome.rag_docs = planner_rag_docs or None
    outcome.rag_metrics = planner_rag_metrics or None
    outcome.openai_tokens = token_usage
    debug(
        f"Planificador OpenAI: {token_usage['total_tokens']} tokens "
        f"({token_usage['calls']} llamada(s), modelo {model})"
    )
    return outcome


def _parse_planner_response(
    data: dict[str, Any],
    query_text: str,
    token_usage: dict[str, int],
) -> OrchestrationResult | ClarificationNeeded:
    action = str(data.get("action", "execute")).lower()
    confidence = float(data.get("confidence", 0.8))
    interpretation = str(data.get("interpretation", ""))[:600]

    force_clarify = action == "clarify" or confidence < 0.72
    options_raw = data.get("options") or []

    if force_clarify and options_raw:
        options = _parse_clarification_options(options_raw)
        from app.nlq.clarification_policy import should_ask_user

        if should_ask_user(query_text, planner_action=action, n_options=len(options)):
            return _build_user_clarification(
                query_text,
                options,
                interpretation=interpretation,
                question=str(data.get("clarification_question") or ""),
            )
        if options:
            return _auto_execute_from_options(
                query_text,
                options,
                interpretation=interpretation or "Indicadores relacionados con tu consulta.",
            )

    series_codes = _extract_series_codes(data)
    result = _build_orchestration_result(data, series_codes)
    result.explanation = interpretation or result.explanation

    return result


def _build_user_clarification(
    query_text: str,
    options: list[ClarificationOption],
    *,
    interpretation: str,
    question: str,
) -> ClarificationNeeded:
    """Aclaración que se devuelve al usuario (con el contexto para reenviar su elección)."""
    options = options[:4]
    question = question.strip()[:300] or "¿A cuál de estos indicadores te refieres?"
    interpretation = interpretation.strip() or (
        f"«{query_text.strip()}» puede referirse a varios indicadores del BCRP."
    )
    context = {
        "original_query": query_text,
        "options": [
            {
                "id": o.id,
                "label": o.label,
                "series": list(o.series),
                "date_from": o.date_from,
                "date_to": o.date_to,
                "analysis_type": o.analysis_type,
            }
            for o in options
        ],
    }
    return ClarificationNeeded(
        original_query=query_text,
        interpretation=interpretation[:600],
        question=question,
        options=options,
        context=context,
        used_llm=True,
        ask_user=True,
    )


def _planner_wants_fallback_clarify(data: dict[str, Any]) -> bool:
    action = str(data.get("action", "execute")).lower()
    confidence = float(data.get("confidence", 0.8))
    options_raw = data.get("options") or []
    return (action == "clarify" or confidence < 0.72) and not options_raw


def _parse_clarification_options(raw: list[Any]) -> list[ClarificationOption]:
    options: list[ClarificationOption] = []
    for i, item in enumerate(raw[:5]):
        if not isinstance(item, dict):
            continue
        series_raw = item.get("series") or []
        if not series_raw:
            continue
        codes = list(dict.fromkeys(str(c).strip().upper() for c in series_raw[:6]))
        valid, _ = validate_codes(codes)
        if not valid:
            continue
        df, dt = _parse_dates(item.get("date_from"), item.get("date_to"))
        options.append(
            ClarificationOption(
                id=str(item.get("id") or f"opt{i + 1}"),
                label=str(item.get("label") or valid[0])[:120],
                description=str(item.get("description") or "")[:280],
                series=valid,
                date_from=df,
                date_to=dt,
                analysis_type=_validate_analysis_type(
                    str(item.get("analysis_type", "evolution"))
                ),
            )
        )
    return options


def _resolve_clarification_answer(
    answer: str,
    context: dict,
) -> OrchestrationResult | None:
    answer_norm = answer.strip().lower()
    options_data = context.get("options") or []

    for opt in options_data:
        if not isinstance(opt, dict):
            continue
        opt_id = str(opt.get("id", "")).lower()
        label = str(opt.get("label", "")).lower()
        if answer_norm == opt_id or answer_norm in label or label in answer_norm:
            series = [str(c).upper() for c in opt.get("series", [])]
            valid, _ = validate_codes(series)
            if not valid:
                continue
            df, dt = _parse_dates(opt.get("date_from"), opt.get("date_to"))
            return OrchestrationResult(
                series=valid,
                date_from=df,
                date_to=dt,
                analysis_type=_validate_analysis_type(
                    str(opt.get("analysis_type", "evolution"))
                ),
                confidence=0.88,
                explanation=f"Seleccionaste: {opt.get('label', valid[0])}",
                used_llm=True,
                rag_used=bool(context.get("rag_used"))
                or str(opt.get("id", "")).lower().startswith("rag"),
            )
    return None


async def _plan_fallback(query_text: str) -> OrchestrationResult | ClarificationNeeded:
    """Sin plan del LLM: recuperación híbrida + catálogo; si nada encaja, aclarar."""
    rag = await _plan_with_rag(query_text)
    if rag is not None:
        return rag
    return _orchestrate_fallback(query_text)


async def _orchestrate_with_openai(query_text: str) -> OrchestrationResult:
    """chat.completions con JSON estructurado."""
    client = get_openai_client()
    model = _openai_model()
    catalog_text = get_compact_as_text(query_text, limit=40)

    rag_context = ""
    orchestrator_rag_docs: list[dict] = []
    orchestrator_rag_metrics: dict = {}
    try:
        from app.analysis.rag import fetch_rag_context_for_planner
        rag_context, orchestrator_rag_docs, orchestrator_rag_metrics = (
            await fetch_rag_context_for_planner(query_text)
        )
    except Exception:
        pass

    messages: list[dict[str, str]] = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"{rag_context}Catálogo de series disponibles:\n{catalog_text}\n\n"
                f"Consulta del usuario: {query_text}"
            ),
        },
    ]

    token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0}

    data, usage = await _request_orchestration_json(client, model, messages)
    _add_usage(token_usage, usage)
    series_codes = _extract_series_codes(data)

    valid, invalid = validate_codes(series_codes)
    if invalid:
        messages.extend([
            {"role": "assistant", "content": json.dumps(data, ensure_ascii=False)},
            {
                "role": "user",
                "content": (
                    f"Los códigos {invalid} NO existen en el catálogo. "
                    "Selecciona solo códigos de la columna CODIGO del catálogo."
                ),
            },
        ])
        data, usage = await _request_orchestration_json(
            client, model, messages, temperature=0.0
        )
        _add_usage(token_usage, usage)
        series_codes = _extract_series_codes(data)
        valid, invalid = validate_codes(series_codes)
        if not valid:
            raise ValueError(
                f"OpenAI no pudo identificar series válidas. Inválidos: {invalid}"
            )
        series_codes = valid

    result = _build_orchestration_result(data, series_codes)
    result.rag_used = bool(orchestrator_rag_docs)
    result.rag_docs = orchestrator_rag_docs or None
    result.rag_metrics = orchestrator_rag_metrics or None
    result.openai_tokens = token_usage
    debug(
        f"Orquestador OpenAI: {token_usage['total_tokens']} tokens "
        f"({token_usage['calls']} llamada(s), modelo {model})"
    )
    return result


async def _request_orchestration_json(
    client: AsyncOpenAI,
    model: str,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.1,
    max_tokens: int = 300,
) -> tuple[dict[str, Any], dict[str, int]]:
    response = await client.chat.completions.create(
        model=model,
        messages=messages,
        response_format={"type": "json_object"},
        temperature=temperature,
        max_tokens=max_tokens,
    )
    raw_json = response.choices[0].message.content or "{}"
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"OpenAI devolvió JSON inválido: {raw_json[:200]}") from exc
    if not isinstance(data, dict):
        raise ValueError("OpenAI no devolvió un objeto JSON.")
    usage = _usage_from_response(response)
    return data, usage


def _usage_from_response(response: Any) -> dict[str, int]:
    u = getattr(response, "usage", None)
    if not u:
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    return {
        "prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
        "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
        "total_tokens": int(getattr(u, "total_tokens", 0) or 0),
    }


def _add_usage(acc: dict[str, int], usage: dict[str, int]) -> None:
    acc["prompt_tokens"] += usage.get("prompt_tokens", 0)
    acc["completion_tokens"] += usage.get("completion_tokens", 0)
    acc["total_tokens"] += usage.get("total_tokens", 0)
    acc["calls"] = acc.get("calls", 0) + 1


def _extract_series_codes(data: dict[str, Any]) -> list[str]:
    series_raw = data.get("series", [])
    if not series_raw or not isinstance(series_raw, list):
        raise ValueError("OpenAI no devolvió códigos de serie válidos.")
    return list(dict.fromkeys(str(code).strip().upper() for code in series_raw[:6]))


def _correct_planner_outcome(
    query_text: str,
    outcome: OrchestrationResult,
    candidates: list[dict],
) -> OrchestrationResult:
    """
    Corrige respuestas GPT que eligen LME/cotización cuando la consulta pide
    desglose regional, usando catálogo y candidatos RAG.
    """
    from app.analysis.rag import (
        find_departmental_production_codes,
        query_suggests_regional_commodity,
        query_wants_production_volume,
        query_wants_regional_breakdown,
        series_looks_departmental,
        series_looks_like_lme_quote,
    )
    from app.catalog.metadata_catalog import get_catalog

    wants_reg = (
        query_wants_regional_breakdown(query_text)
        or query_wants_production_volume(query_text)
        or query_suggests_regional_commodity(query_text)
    )
    if not wants_reg:
        return outcome

    try:
        from app.nlq.geography import detect_departments

        depts = detect_departments(query_text)
        if len(depts) == 1:
            codes = find_departmental_production_codes(query_text, max_regions=1)
            valid, _ = validate_codes(codes)
            if valid:
                outcome.series = valid
                outcome.analysis_type = "evolution"
                return outcome
    except Exception:
        pass

    cat = get_catalog()
    dept_in_outcome = sum(
        1
        for code in outcome.series
        if (m := cat.get(code))
        and series_looks_departmental(m.name_short or m.name)
        and not series_looks_like_lme_quote(
            m.name_short or m.name, m.group or "", m.category_label or ""
        )
    )
    if outcome.analysis_type == "overview" and dept_in_outcome >= 2:
        return outcome

    catalog_codes = find_departmental_production_codes(query_text)
    valid_catalog, _ = validate_codes(catalog_codes)
    if len(valid_catalog) >= 2:
        outcome.series = valid_catalog
        outcome.analysis_type = "overview"
        outcome.explanation = (
            f"Comparación entre {len(valid_catalog)} regiones "
            "(producción minera departamental BCRP)."
        )
        return outcome

    if len(outcome.series) == 1:
        meta = cat.get(outcome.series[0])
        if meta and series_looks_like_lme_quote(
            meta.name_short or meta.name, meta.group or "", meta.category_label or ""
        ):
            dept_codes = [
                c["code"]
                for c in candidates
                if series_looks_departmental(c.get("name_short") or c.get("name", ""))
                and not series_looks_like_lme_quote(
                    c.get("name_short") or c.get("name", ""),
                    c.get("group") or "",
                )
            ]
            valid, _ = validate_codes(dept_codes[:6])
            if len(valid) >= 2:
                outcome.series = valid
                outcome.analysis_type = "overview"
                outcome.explanation = (
                    "Producción minera departamental (series regionales del BCRP)."
                )
                return outcome

    if len(outcome.series) <= 1:
        by_product: dict[str, list[str]] = {}
        for c in candidates:
            name = c.get("name_short") or c.get("name", "")
            if not series_looks_departmental(name):
                continue
            if series_looks_like_lme_quote(name, c.get("group") or ""):
                continue
            product = name.split(" - ", 1)[0].strip().lower()
            by_product.setdefault(product, []).append(c["code"])

        best: list[str] = []
        for codes in by_product.values():
            if len(codes) > len(best):
                best = codes
        valid, _ = validate_codes(best[:6])
        if len(valid) >= 2:
            outcome.series = valid
            outcome.analysis_type = "overview"
            outcome.explanation = (
                f"Comparación entre {len(valid)} regiones según series departamentales BCRP."
            )

    return outcome


def _build_orchestration_result(
    data: dict[str, Any],
    series_codes: list[str],
) -> OrchestrationResult:
    date_from, date_to = _parse_dates(data.get("date_from"), data.get("date_to"))
    analysis_type = _validate_analysis_type(data.get("analysis_type", "evolution"))

    if analysis_type == "comparison" and len(series_codes) < 2:
        analysis_type = "evolution"
    if analysis_type == "overview" and len(series_codes) < 2:
        analysis_type = "evolution" if len(series_codes) == 1 else "comparison"

    return OrchestrationResult(
        series=series_codes,
        date_from=date_from,
        date_to=date_to,
        analysis_type=analysis_type,
        confidence=float(data.get("confidence", 0.8)),
        explanation=str(data.get("explanation", ""))[:500],
        used_llm=True,
    )



_ANALYSIS_KEYWORDS: dict[str, list[str]] = {
    "comparison": [
        "comparar", "compara", "comparación", "comparacion",
        " vs ", " versus ", "frente a", "diferencia entre", "contra",
    ],
    "variation": [
        "variación", "variacion", "var%", "var.", "crecimiento",
        "cambio", "variación porcentual", "mes a mes", "mensual",
        "subió", "bajó", "aumento", "disminución",
    ],
    "point": [
        "último valor", "valor actual", "hoy", "actualmente",
        "dato actual", "cuánto está", "a cuánto está",
    ],
    "evolution": [
        "evolución", "evolucion", "historia", "histórico", "historico",
        "tendencia", "serie temporal", "a lo largo", "durante",
    ],
}

_MONTHS_ES = {
    "enero": "01", "febrero": "02", "marzo": "03", "abril": "04",
    "mayo": "05", "junio": "06", "julio": "07", "agosto": "08",
    "septiembre": "09", "octubre": "10", "noviembre": "11", "diciembre": "12",
}


_ORDINALS = {
    "primer": 1, "primero": 1, "primera": 1, "1er": 1, "1ro": 1, "1": 1, "i": 1,
    "segundo": 2, "segunda": 2, "2do": 2, "2": 2, "ii": 2,
    "tercer": 3, "tercero": 3, "tercera": 3, "3er": 3, "3ro": 3, "3": 3, "iii": 3,
    "cuarto": 4, "cuarta": 4, "4to": 4, "4": 4, "iv": 4,
}


_NUMBER_WORDS = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciocho": 18, "veinte": 20, "veinticuatro": 24,
    "treinta": 30, "treinta y seis": 36,
}
_NUMBER_WORDS_RE = re.compile(
    r"\b(ultim[oa]s?|pasad[oa]s?)\s+("
    + "|".join(sorted((re.escape(w) for w in _NUMBER_WORDS), key=len, reverse=True))
    + r")\s+(anos?|meses?|trimestres?)\b"
)


def _number_words_to_digits(q: str) -> str:
    """«últimos seis meses» → «ultimos 6 meses» (texto ya normalizado)."""
    return _NUMBER_WORDS_RE.sub(
        lambda m: f"{m.group(1)} {_NUMBER_WORDS[m.group(2)]} {m.group(3)}", q
    )


def _ordinal_period(n: int, unit: str, year: str) -> tuple[str, str] | None:
    """(desde, hasta) de un trimestre o semestre numerado de un año."""
    if unit == "trimestre":
        return f"{year}-{3 * n - 2:02d}", f"{year}-{3 * n:02d}"
    if n > 2:
        return None
    return (f"{year}-01", f"{year}-06") if n == 1 else (f"{year}-07", f"{year}-12")


def _current_month() -> str:
    today = date.today()
    return f"{today.year}-{today.month:02d}"


def _months_ago(n: int) -> str:
    today = date.today()
    y, m = divmod(today.month - 1 - n, 12)
    return f"{today.year + y}-{m + 1:02d}"


def _years_ago(n: int) -> str:
    today = date.today()
    return f"{today.year - n}-{today.month:02d}"


def _parse_dates(
    raw_from: Optional[str],
    raw_to: Optional[str],
) -> tuple[str, str]:
    """Normaliza las fechas del LLM o aplica defaults."""
    today = _current_month()

    def clean(s: Optional[str]) -> Optional[str]:
        if not s:
            return None
        s = str(s).strip()
        # YYYY-MM → válido
        if re.fullmatch(r"\d{4}-\d{2}", s):
            return s
        # YYYY → YYYY-01
        if re.fullmatch(r"\d{4}", s):
            return f"{s}-01"
        return None

    df = clean(raw_from)
    dt = clean(raw_to)

    if not df:
        df = _years_ago(5)
    if not dt:
        dt = today

    # Asegurar df <= dt
    if df > dt:
        df, dt = dt, df

    return df, dt


def _detect_dates_from_text(text: str) -> tuple[str, str]:
    """Extrae rango de fechas del texto de la consulta (relativo a hoy)."""
    return _detect_explicit_dates(text) or (_years_ago(5), _current_month())


def _detect_explicit_dates(text: str) -> tuple[str, str] | None:
    """Rango que el texto fija explícitamente, o None si no reconoce ninguno."""
    from app.nlq.query_planner import normalize_text

    q = normalize_text(text)
    text_lower = text.lower()
    today = _current_month()
    current_year = date.today().year

    # «durante el gobierno de Humala»: periodo del archivo de gobiernos (sin año explícito).
    if not re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", q):
        from app.nlq.query_planner import detect_presidential_period

        period = detect_presidential_period(text)
        if period:
            return period[0], period[1]

    def _try_patterns(source: str) -> tuple[str, str] | None:
        patterns = [
            (
                r"este\s+ano|lo que va del?\s+ano",
                lambda m: (f"{current_year}-01", today),
            ),
            (
                # Con un año explícito, «el año anterior» es relativo a ese año («cada mes
                # de 2024 frente al mismo mes del año anterior»): manda el año escrito.
                r"ano pasado|ano anterior",
                lambda m: None if re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", m.string) else (
                    f"{current_year - 1}-01", f"{current_year - 1}-12"
                ),
            ),
            # «primer trimestre de 2024», «segundo semestre del 2023», «III trimestre 2022».
            (
                r"\b(" + "|".join(sorted(_ORDINALS, key=len, reverse=True)) + r")\s+"
                r"(trimestre|semestre|mitad)\s+(?:de\s+|del\s+)?(?:ano\s+)?((?:19|20)\d{2})\b",
                lambda m: _ordinal_period(_ORDINALS[m.group(1)], m.group(2), m.group(3)),
            ),
            # Relativos a hoy, salvo que haya un año escrito («la inflación de los últimos
            # doce meses a diciembre de 2024» es la de diciembre de 2024).
            (
                r"ultim[oa]s?\s+(\d+)\s*anos?",
                lambda m: None if has_year else (_years_ago(int(m.group(1))), today),
            ),
            (
                r"ultim[oa]s?\s+(\d+)\s*meses?",
                lambda m: None if has_year else (_months_ago(int(m.group(1))), today),
            ),
            # «la última semana», «este mes», «el último mes»: el mes más reciente.
            (
                r"\b(?:ultim[oa]|esta|este)\s+(?:semana|mes)\b",
                lambda m: None if has_year else (_months_ago(1), today),
            ),
            (
                r"(?:desde|de)\s+(\d{4})\s+(?:hasta|a)\s+(\d{4})",
                lambda m: (f"{m.group(1)}-01", f"{m.group(2)}-12"),
            ),
            # «entre 2015 y 2019» (antes caía en el rango por defecto).
            (
                r"entre\s+(?:el\s+)?(\d{4})\s+y\s+(?:el\s+)?(\d{4})",
                lambda m: (f"{m.group(1)}-01", f"{m.group(2)}-12"),
            ),
            # «2020 a 2024», «2015 al 2019», «2021 hasta 2024» (sin «de»/«desde» delante).
            (
                r"(?<!\d)((?:19|20)\d{2})\s+(?:a|al|hasta)\s+((?:19|20)\d{2})(?!\d)",
                lambda m: (f"{m.group(1)}-01", f"{m.group(2)}-12"),
            ),
            # Rango de meses: «desde enero de 2020 hasta junio de 2024».
            (
                r"(?:desde|de|entre)\s+(" + "|".join(_MONTHS_ES) + r")\s+(?:de\s+|del\s+)?(\d{4})"
                r"\s+(?:hasta|a|y)\s+(" + "|".join(_MONTHS_ES) + r")\s+(?:de\s+|del\s+)?(\d{4})",
                lambda m: (
                    f"{m.group(2)}-{_MONTHS_ES[m.group(1)]}",
                    f"{m.group(4)}-{_MONTHS_ES[m.group(3)]}",
                ),
            ),
            # Meses de un mismo año: «de enero a junio de 2025».
            (
                r"(?:desde|de|entre)\s+(" + "|".join(_MONTHS_ES) + r")\s+(?:hasta|a|al|y)\s+("
                + "|".join(_MONTHS_ES) + r")\s+(?:de\s+|del\s+)?(\d{4})",
                lambda m: (
                    f"{m.group(3)}-{_MONTHS_ES[m.group(1)]}",
                    f"{m.group(3)}-{_MONTHS_ES[m.group(2)]}",
                ),
            ),
            # Mes concreto: «diciembre de 2024», «en marzo 2023».
            (
                r"\b(" + "|".join(_MONTHS_ES) + r")\s+(?:de|del)?\s*(\d{4})\b",
                lambda m: (
                    f"{m.group(2)}-{_MONTHS_ES[m.group(1)]}",
                    f"{m.group(2)}-{_MONTHS_ES[m.group(1)]}",
                ),
            ),
            # Cierre de un año: «a fines de 2023», «al cierre del 2022».
            (
                r"\b(?:fines|finales|cierre)\s+(?:de|del)\s+(?:ano\s+)?((?:19|20)\d{2})\b",
                lambda m: (f"{m.group(1)}-12", f"{m.group(1)}-12"),
            ),
            (
                # \b: sin él, «de» casaba dentro de «desde 2015» y daba solo ese año.
                r"\b(?:en|del?|ano)\s+(?:el\s+ano\s+)?(\d{4})(?!\s*-)",
                lambda m: (f"{m.group(1)}-01", f"{m.group(1)}-12"),
            ),
            (
                r"(\d{4})\s*[-–]\s*(\d{4})",
                lambda m: (f"{m.group(1)}-01", f"{m.group(2)}-12"),
            ),
            (r"desde\s+(\d{4})", lambda m: (f"{m.group(1)}-01", today)),
            (r"hasta\s+(\d{4})", lambda m: (_years_ago(5), f"{m.group(1)}-12")),
            # Último recurso: un año suelto («IPC de Lima durante 2023», «... 2024»).
            (
                r"(?<!\d)((?:19|20)\d{2})(?!\d)",
                lambda m: (f"{m.group(1)}-01", f"{m.group(1)}-12"),
            ),
        ]
        for pattern, extractor in patterns:
            m = re.search(pattern, source)
            if m:
                result = extractor(m)
                if isinstance(result, tuple) and len(result) == 2:
                    return result
        return None

    has_year = bool(re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", q))
    q = _number_words_to_digits(q)
    for src in (q, text_lower):
        found = _try_patterns(src)
        if found:
            return found
    return None


def _detect_analysis_type(text: str, n_series: int) -> str:
    """Detecta el tipo de análisis por palabras clave."""
    text_lower = text.lower()

    if n_series >= 2:
        return "comparison"

    for analysis_type, keywords in _ANALYSIS_KEYWORDS.items():
        if any(kw in text_lower for kw in keywords):
            return analysis_type

    return "evolution"


def _orchestrate_fallback(query_text: str) -> OrchestrationResult | ClarificationNeeded:
    """Último recurso sin LLM ni recuperación: catálogo en memoria (sin red).

    Orden: grupo regional, lectura dominante, tema (commodity/sector) y serie de
    referencia del catálogo. Si nada cubre la consulta con confianza se devuelve una
    aclaración con opciones del catálogo: ya no se grafica una serie fija (antes el
    tipo de cambio PN01217PM) ni las «destacadas» cuando la consulta no encaja.
    """
    regional = _plan_regional(query_text)
    if regional is not None:
        return regional
    canon = _plan_canonical(query_text)
    if canon is not None:
        return canon
    theme = _plan_thematic(query_text)
    if theme is not None:
        return theme
    reference = _plan_catalog_reference(query_text)
    if reference is not None:
        return reference
    return _catalog_clarification(query_text)


def _validate_analysis_type(raw: str) -> str:
    valid = {"evolution", "variation", "comparison", "point", "overview"}
    return raw if raw in valid else "evolution"
