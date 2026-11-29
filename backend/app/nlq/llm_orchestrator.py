"""Planificador NLQ: de la pregunta a un plan de series (sin códigos escritos a mano).

Flujo por etapas (cada una en su módulo):

0. Guardia de dominio (``domain_guard``): rechaza lo que no es estadística del BCRP.
1. Comprensión → ``QueryFrame`` (``frame``): con LLM, una llamada con salida estructurada
   estricta; sin LLM, los extractores por reglas producen el mismo tipo.
   Periodo (``temporal``): fechas del idioma por reglas; las que dependen de una entidad
   o evento («durante el gobierno de X») las resuelve el LLM con búsqueda web (con caché
   persistente); sin LLM ni caché se pregunta el rango.
2. Recuperación por concepto (``retrieval_plan``): RAG híbrido BM25 + denso con fusión
   RRF, filtros de metadatos y jerarquía del catálogo (temas → grupos → series).
3. Selección (``selection``): con LLM, una llamada restringida a las candidatas; sin
   LLM, la elección del ranker de metadatos.
4. Validación (``validation``): códigos existentes, cobertura del periodo y tipo de
   análisis; luego selección de gráficos, relaciones e informe (``main.py``).

Coste por consulta: como máximo 2 llamadas al LLM para planificar (comprensión +
selección), más una resolución de periodo con búsqueda web solo si la pregunta depende
de una entidad y no está en caché. Los embeddings de todos los conceptos se piden en una
sola petición. El cortocircuito de OpenAI (RNF03) degrada todo al modo sin LLM.
"""
from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass, field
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

from app.catalog.series_catalog import validate_codes
from app.core.runtime_log import debug, warn
from app.nlq.domain_guard import (
    OutOfDomain,
    assess_domain,
    best_rag_distance,
    out_of_domain,
    post_planning_refusal,
    pre_planning_refusal,
)


@dataclass
class OrchestrationResult:
    series: list[str]
    date_from: str
    date_to: str
    analysis_type: str  # evolution | variation | comparison | point | overview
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
    # True si el usuario fijó el periodo (fechas, periodo relativo o entidad resuelta).
    period_explicit: bool = False
    # Aviso para el usuario cuando el plan cambió de serie o de rango por falta de datos.
    period_note: str | None = None
    # Traza del planificador: marco, latencia por etapa y resolución del periodo.
    trace: dict | None = None
    # Otras lecturas de un término suelto con varias acepciones («crédito», «liquidez»):
    # se responde con la principal y se ofrecen estas para cambiar con un clic.
    reading_alternatives: list[dict] | None = None


# ---------------------------------------------------------------------------
# Cliente OpenAI y resiliencia ante caídas del proveedor (RNF03)
# ---------------------------------------------------------------------------

_PLACEHOLDER_KEYS = frozenset({"sk-...", "sk-your-key-here", "sk-PONGA_SU_KEY_AQUI"})
_DEFAULT_MODEL = "gpt-4o-mini"

# Errores que indican que el proveedor no responde (red, tiempo de espera, cuota o
# 5xx). Ante ellos el sistema degrada al planificador por reglas, no falla.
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
# Tras un fallo de conexión, se considera el proveedor caído durante este lapso.
_OPENAI_COOLDOWN_S = float(os.getenv("OPENAI_COOLDOWN_S", "60"))
_openai_down_until = 0.0


def _read_api_key() -> str:
    return os.getenv("OPENAI_API_KEY", "").strip()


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
        # Conexiones keep-alive reutilizadas entre llamadas (marco → selección → informe):
        # con el vencimiento por defecto de httpx (5 s) la conexión TLS se cerraba entre
        # etapas y cada llamada pagaba un nuevo apretón de manos.
        self._inner = httpx.AsyncHTTPTransport(
            limits=httpx.Limits(
                max_connections=50,
                max_keepalive_connections=20,
                keepalive_expiry=float(os.getenv("OPENAI_KEEPALIVE_S", "90")),
            ),
        )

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
    if not key or key in _PLACEHOLDER_KEYS or key.startswith("sk-PONGA"):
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


def openai_model() -> str:
    return os.getenv("OPENAI_MODEL", _DEFAULT_MODEL).strip() or _DEFAULT_MODEL


_openai_model = openai_model  # nombre previo (feedback_sentiment)


def usage_from_response(response: Any) -> dict[str, int]:
    u = getattr(response, "usage", None)
    if not u:
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    return {
        "prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
        "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
        "total_tokens": int(getattr(u, "total_tokens", 0) or 0),
    }


def _add_usage(acc: dict[str, int], usage: dict | None) -> None:
    if not usage or not int(usage.get("total_tokens", 0) or 0):
        return
    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
        acc[k] = acc.get(k, 0) + int(usage.get(k, 0) or 0)
    # La resolución de un periodo hace dos consultas web en paralelo.
    acc["calls"] = acc.get("calls", 0) + int(usage.get("web_calls", 0) or 1)


def _log_openai_error(exc: Exception) -> None:
    if isinstance(exc, AuthenticationError):
        warn("Clave OpenAI inválida (401). Revise OPENAI_API_KEY en backend/.env")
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


# ---------------------------------------------------------------------------
# Aclaraciones
# ---------------------------------------------------------------------------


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


def build_user_clarification(
    query_text: str,
    options: list[ClarificationOption],
    *,
    interpretation: str,
    question: str,
    used_llm: bool = False,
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
                "id": o.id, "label": o.label, "series": list(o.series),
                "date_from": o.date_from, "date_to": o.date_to,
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
        used_llm=used_llm,
        ask_user=True,
    )


def _options_from_dicts(raw: list[dict], date_from: str, date_to: str) -> list[ClarificationOption]:
    out: list[ClarificationOption] = []
    for i, o in enumerate(raw):
        valid, _ = validate_codes([str(c).upper() for c in o.get("series") or []])
        if not valid:
            continue
        out.append(ClarificationOption(
            id=str(o.get("id") or f"opt{i + 1}"),
            label=str(o.get("label") or valid[0])[:120],
            description=str(o.get("description") or "")[:280],
            series=valid,
            date_from=date_from,
            date_to=date_to,
            analysis_type=str(o.get("analysis_type") or "evolution"),
        ))
    return out


def _auto_execute_from_options(
    query_text: str, options: list[ClarificationOption], *, interpretation: str = ""
) -> OrchestrationResult:
    """Ejecuta de inmediato todos los indicadores candidatos (sin menú de selección)."""
    from app.nlq.frame import detect_relation
    from app.nlq.temporal import detect_dates_from_text

    codes: list[str] = []
    for opt in options:
        for code in opt.series:
            c = str(code).strip().upper()
            if c and c not in codes:
                codes.append(c)
    valid, _ = validate_codes(codes[:6])
    if not valid:
        raise ValueError("No hay series válidas para ejecutar.")
    date_from, date_to = detect_dates_from_text(query_text)
    if detect_relation(query_text) and len(valid) >= 2:
        analysis_type, valid = "comparison", valid[:2]
    elif len(valid) >= 3:
        analysis_type = "overview"
    elif len(valid) == 2:
        analysis_type = "comparison"
    else:
        analysis_type = "evolution"
    return OrchestrationResult(
        series=valid, date_from=date_from, date_to=date_to, analysis_type=analysis_type,
        confidence=0.78,
        explanation=(interpretation.strip() or
                     f"Mostramos {len(valid)} indicadores relacionados con tu consulta.")[:500],
    )


def _auto_execute_from_clarification(query_text: str, clar: ClarificationNeeded) -> OrchestrationResult:
    return _auto_execute_from_options(query_text, clar.options, interpretation=clar.interpretation)


def _resolve_clarification_answer(answer: str, context: dict) -> OrchestrationResult | None:
    from app.nlq.temporal import parse_dates
    from app.nlq.validation import validate_analysis_type

    answer_norm = answer.strip().lower()
    for opt in context.get("options") or []:
        if not isinstance(opt, dict):
            continue
        opt_id = str(opt.get("id", "")).lower()
        label = str(opt.get("label", "")).lower()
        if answer_norm == opt_id or answer_norm in label or label in answer_norm:
            valid, _ = validate_codes([str(c).upper() for c in opt.get("series", [])])
            if not valid:
                continue
            df, dt = parse_dates(opt.get("date_from"), opt.get("date_to"))
            return OrchestrationResult(
                series=valid, date_from=df, date_to=dt,
                analysis_type=validate_analysis_type(str(opt.get("analysis_type", "evolution"))),
                confidence=0.88,
                explanation=f"Seleccionaste: {opt.get('label', valid[0])}",
                used_llm=False,
                period_explicit=bool(context.get("period_explicit")),
            )
    return None


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


def _ms(t0: float) -> int:
    return int((time.monotonic() - t0) * 1000)


async def _best_rag_distance(query_text: str) -> float | None:
    """Distancia densa de la serie más cercana (para la guardia tras el LLM)."""
    try:
        from app.analysis.rag import series_candidates_for_query

        return best_rag_distance(await series_candidates_for_query(query_text, k=8, max_distance=1.0))
    except Exception:
        return None


def _external_answerable(query_text: str) -> bool:
    try:
        from app.sources.planning import external_answerable

        return external_answerable(query_text)
    except Exception:
        return False


async def _understand(query_text: str, llm: bool, tokens: dict, trace: dict):
    """Etapa 1: marco con LLM (si hay) o por reglas. Devuelve marco u OutOfDomain."""
    from app.nlq.frame import build_llm_frame, build_rule_frame

    frame = None
    if llm:
        try:
            frame = await build_llm_frame(query_text)
            _add_usage(tokens, frame.usage)
        except Exception as exc:
            _log_openai_error(exc)
            trace["comprension_error"] = type(exc).__name__
            frame = None
    if frame is not None and not frame.in_domain and frame.concepts and _external_answerable(query_text):
        # Indicador de otro país que publican el Banco Mundial o el FMI: ya no se rechaza.
        frame.in_domain = True
        trace["dominio"] = "otro país con datos del Banco Mundial/FMI"
    if frame is not None and not frame.in_domain:
        refusal = post_planning_refusal(
            query_text, planner_says_ood=True, rag_distance=await _best_rag_distance(query_text)
        )
        if refusal is not None:
            refusal.openai_tokens = tokens
            return refusal
        # Consulta claramente peruana con vocabulario fuerte: no se acepta la negativa
        # del LLM y se planifica con las reglas.
        frame = None
    if frame is not None and not (frame.concepts or frame.overview):
        frame = None
    if frame is not None and not assess_domain(query_text).any_vocab:
        # Sin ningún vocabulario económico, además del juicio del LLM se exige que alguna
        # serie del catálogo esté cerca (misma regla que antes de las etapas).
        refusal = post_planning_refusal(
            query_text, planner_says_ood=False, rag_distance=await _best_rag_distance(query_text)
        )
        if refusal is not None:
            refusal.openai_tokens = tokens
            return refusal
    if frame is None:
        if llm and trace.get("comprension_error") is None:
            # El LLM no dio un marco útil y no hay vocabulario: guardia sin LLM.
            refusal = pre_planning_refusal(query_text, llm_available=False)
            if refusal is not None:
                return refusal
        frame = build_rule_frame(query_text)
    return frame


async def _resolve_period(frame, query_text: str, llm: bool, tokens: dict, trace: dict) -> None:
    from app.nlq.temporal import resolve_entity_period

    p = frame.period
    if not p.expression or p.source != "pendiente":
        return
    resolved, usage = await resolve_entity_period(
        p.expression, query_text, llm_available=llm, bounds=p.fallback,
    )
    _add_usage(tokens, usage)
    if resolved is None:
        motivo = str((usage or {}).get("motivo") or "")
        trace["periodo"] = {"expresion": p.expression, "resuelto": False, "motivo": motivo}
        if p.fallback is not None:
            # El evento no se verificó, pero el usuario escribió su año: ese es el periodo.
            p.date_from, p.date_to = p.fallback
            p.explicit, p.source = True, "reglas"
            trace["periodo"]["usado"] = "año de la consulta"
            return
        p.source = "sin_resolver"
        p.unresolved_reason = motivo
        return
    df, dt = resolved.date_from, resolved.date_to
    if p.fallback is not None:
        # El año que escribió el usuario acota el evento («la pandemia en 2020»).
        df, dt = max(df, p.fallback[0]), min(dt, p.fallback[1])
    p.date_from, p.date_to = df, dt
    p.resolved = resolved
    p.explicit = True
    p.source = "cache" if resolved.method == "cache" else "api"
    trace["periodo"] = {
        "expresion": p.expression, "desde": p.date_from, "hasta": p.date_to,
        "etiqueta": resolved.label, "metodo": resolved.method, "fuentes": resolved.sources,
        "verificacion": resolved.checks,
    }


def speculative_enabled() -> bool:
    """Recuperación especulativa en paralelo con la comprensión (``SPECULATIVE_RETRIEVAL``,
    activada por defecto; ``0`` la apaga)."""
    return os.getenv("SPECULATIVE_RETRIEVAL", "1").strip().lower() not in ("0", "off", "no", "false")


async def _await_speculative(task, trace: dict):
    """Resultado de la recuperación especulativa (None si falló: la etapa 2 busca sola)."""
    if task is None:
        return None
    try:
        return await task
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        trace["especulativa_error"] = type(exc).__name__
        warn(f"Recuperación especulativa no disponible ({type(exc).__name__}): {exc}")
        return None


async def _apply_plan_cache(query_text: str, frame, concepts, spec, trace: dict) -> None:
    """Planes validados similares (caché semántica) como señal de la recuperación."""
    from app.nlq import plan_cache

    if not plan_cache.read_enabled() or not frame.concepts:
        return
    lookup = getattr(spec, "plan_lookup", None) if spec is not None else None
    if lookup is None:
        lookup = await plan_cache.search(query_text)
    hints = plan_cache.hints_for(frame, lookup)
    if hints:
        plan_cache.apply_hints(concepts, hints)
    if lookup.entries or lookup.error:
        trace["cache_planes"] = lookup.trace()


def _concept_clarification(frame, concepts, *, used_llm: bool,
                           llm_selection: bool = False) -> ClarificationNeeded | None:
    """Aclaración si el (único) concepto es ambiguo, no existe por departamento o si
    ningún concepto se pudo resolver.

    Con selección por LLM (``llm_selection``), que el ranker de metadatos no tenga una
    lectura dominante NO basta para preguntar: el LLM elige entre las candidatas
    recuperadas y solo si no elige ninguna se ofrecen opciones (ver ``plan_query``).
    """
    p = frame.period
    if len(concepts) == 1 and concepts[0].status in ("ambiguous", "unsupported"):
        cc = concepts[0]
        options = _options_from_dicts(cc.options, p.date_from, p.date_to)
        if len(options) >= 2:
            return build_user_clarification(
                frame.query, options, interpretation=cc.note, question=cc.question,
                used_llm=used_llm,
            )
    if llm_selection and any(cc.candidates for cc in concepts):
        return None
    if concepts and all(not cc.pick for cc in concepts):
        cc = concepts[0]
        if not cc.options:
            from app.nlq.retrieval_plan import _generic_options

            _generic_options(cc, frame, ambiguous=False)
        options = _options_from_dicts(cc.options, p.date_from, p.date_to)
        return build_user_clarification(
            frame.query, options, interpretation=cc.note, question=cc.question,
            used_llm=used_llm,
        )
    return None


def _period_clarification(frame, outcome: OrchestrationResult) -> ClarificationNeeded:
    """El periodo depende de una entidad que no se pudo resolver: se pregunta el rango."""
    expr = frame.period.expression
    option = ClarificationOption(
        id="ultimos5",
        label="Ver los últimos 5 años",
        description="Mientras tanto, muestra el periodo por defecto.",
        series=list(outcome.series),
        date_from=outcome.date_from,
        date_to=outcome.date_to,
        analysis_type=outcome.analysis_type,
    )
    clar = build_user_clarification(
        frame.query,
        [option],
        interpretation=(
            f"Para el periodo «{expr}» necesito sus fechas: no las guardo en el sistema y "
            "ahora no puedo verificarlas con la búsqueda web"
            + (f" ({frame.period.unresolved_reason})." if frame.period.unresolved_reason else ".")
        ),
        question=(
            f"¿Qué rango de fechas corresponde a «{expr}»? Escribe tu consulta con el "
            "periodo, por ejemplo «de 2011 a 2016» o «desde julio de 2021»."
        ),
    )
    clar.used_llm = False
    return clar


MAX_READING_ALTERNATIVES = 4


def reading_alternatives(query_text: str, cc, chosen: list[str]) -> list[dict] | None:
    """Lecturas alternativas de un término suelto, o ``None`` si la lectura es única.

    Solo para consultas breves sin año, periodo, comparación ni departamento
    (``is_short_unqualified_query``). Se toma una serie por grupo del catálogo entre las
    que cubren el término con confianza y lo nombran; se excluyen las del mismo grupo que
    la serie elegida (variantes de la misma lectura). Hacen falta al menos dos lecturas
    distintas. No cambia la serie respondida: solo ofrece otras al usuario.
    """
    from app.catalog import series_ranker as sr
    from app.catalog.metadata_catalog import get_catalog
    from app.nlq.clarification_policy import is_short_unqualified_query
    from app.nlq.query_planner import is_overview_query

    if not chosen or not is_short_unqualified_query(query_text) or is_overview_query(query_text):
        return None
    from app.nlq.clarification_policy import content_words

    stems = {w[:5] for w in content_words(query_text) if len(w) >= 4}
    if not stems:
        return None
    cat = get_catalog()
    main = cat.get(chosen[0])
    if main is None:
        return None
    seen_groups = {sr.norm(main.group)}
    ranked = sr.rank(cc.concept.search_text(), limit=60)
    options: list[dict] = []
    for r in sr.diversified(ranked, limit=MAX_READING_ALTERNATIVES + 2, min_coverage=sr.CONFIDENT_COVERAGE):
        meta = cat.get(r.code)
        if meta is None or r.code in chosen or sr.norm(meta.group) in seen_groups:
            continue
        # La lectura debe nombrar el término (descarta coincidencias solo por la categoría).
        words = set(sr.norm(f"{meta.name_short} {meta.group}").split())
        if not any(w[:5] in stems for w in words if len(w) >= 4):
            continue
        seen_groups.add(sr.norm(meta.group))
        options.append({
            "label": meta.name_short[:100],
            "description": f"{meta.group} · {meta.frequency}"[:280],
            "series": [r.code],
            "analysis_type": "evolution",
        })
        if len(options) >= MAX_READING_ALTERNATIVES:
            break
    return options if len(options) >= 2 else None


async def plan_query(
    query_text: str,
    clarification_answer: Optional[str] = None,
    clarification_context: Optional[dict] = None,
) -> OrchestrationResult | ClarificationNeeded | OutOfDomain:
    """Planifica la consulta por etapas (ver el docstring del módulo).

    Devuelve ``ClarificationNeeded`` (``ask_user=True``) si la consulta es genuinamente
    ambigua o su periodo no se puede resolver, y ``OutOfDomain`` si no trata de
    estadísticas del BCRP.
    """
    from app.nlq.retrieval_plan import retrieve_candidates
    from app.nlq.selection import select_with_llm, select_without_llm
    from app.nlq.validation import build_result, dedupe_series, enforce_coverage

    t_start = time.monotonic()
    if clarification_answer and clarification_context:
        resolved = _resolve_clarification_answer(clarification_answer, clarification_context)
        if resolved is not None:
            resolved = dedupe_series(resolved)
            return enforce_coverage(query_text, resolved)
        query_text = (
            f"{clarification_context.get('original_query', query_text)}. "
            f"Aclaración del usuario: {clarification_answer}"
        )

    llm = is_openai_available()
    if not clarification_answer:
        refusal = pre_planning_refusal(query_text, llm_available=llm)
        if refusal is not None:
            return refusal
    tokens: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0}
    trace: dict[str, Any] = {"etapas_ms": {}}

    # Recuperación especulativa en paralelo con la comprensión: embeddings y búsquedas de
    # la pregunta cruda (y de las menciones que extraen las reglas), contexto del glosario
    # y consulta a la caché de planes. Se reutiliza en la etapa 2 si los conceptos coinciden.
    spec_task = None
    if llm and speculative_enabled():
        from app.nlq.retrieval_plan import speculate

        spec_task = asyncio.create_task(speculate(query_text))

    # Etapa 1 — comprensión (+ resolución del periodo por la API si hace falta).
    t = time.monotonic()
    frame = await _understand(query_text, llm, tokens, trace)
    if isinstance(frame, OutOfDomain):
        if spec_task is not None:
            spec_task.cancel()
        return frame
    trace["etapas_ms"]["comprension"] = _ms(t)
    t = time.monotonic()
    await _resolve_period(frame, query_text, llm and is_openai_available(), tokens, trace)
    trace["etapas_ms"]["periodo"] = _ms(t)

    # Etapa 2 — recuperación por concepto.
    t = time.monotonic()
    spec = await _await_speculative(spec_task, trace)
    retrieval = await retrieve_candidates(
        frame, with_context=llm and frame.source == "llm", speculative=spec,
    )
    concepts = retrieval.concepts
    await _apply_plan_cache(query_text, frame, concepts, spec, trace)
    trace["etapas_ms"]["recuperacion"] = _ms(t)
    trace["recuperacion"] = retrieval.metrics

    fuentes = retrieval.metrics.get("fuentes") or {}
    if fuentes.get("sin_datos_extranjeros") and not any(cc.pick for cc in concepts):
        # Otro país sin el indicador en el Banco Mundial ni en el FMI: no se responde con
        # una serie peruana (ni se ofrecen opciones del BCRP).
        refusal = out_of_domain(query_text, "economía de otro país", used_llm=frame.source == "llm")
        refusal.openai_tokens = tokens
        return refusal

    used_llm = frame.source == "llm"
    llm_selection = llm and is_openai_available() and frame.source == "llm"
    clar = _concept_clarification(frame, concepts, used_llm=used_llm, llm_selection=llm_selection)
    if clar is not None:
        clar.openai_tokens = tokens
        return clar

    # Etapa 3 — selección (solo entre candidatas). Con un único concepto cuya lectura el
    # ranker decide con margen (o que coincide con un plan validado casi idéntico), la
    # llamada al LLM se omite.
    t = time.monotonic()
    selection = None
    if llm_selection:
        from app.nlq.selection import decisive_reason, selection_skip_mode

        reason = decisive_reason(frame, concepts)
        skip_mode = selection_skip_mode()
        if reason:
            trace["seleccion_decisiva"] = {"motivo": reason, "margen": [cc.margin for cc in concepts],
                                           "modo": skip_mode}
        if reason and skip_mode == "omitir":
            selection = select_without_llm(frame, concepts)
            llm_selection = False
    if llm_selection:
        try:
            selection = await select_with_llm(frame, concepts, context=retrieval.context)
            _add_usage(tokens, selection.usage)
            if selection.rejected:
                trace["codigos_rechazados"] = selection.rejected
        except Exception as exc:
            _log_openai_error(exc)
            trace["seleccion_error"] = type(exc).__name__
    if selection is None:
        selection = select_without_llm(frame, concepts)
    trace["etapas_ms"]["seleccion"] = _ms(t)
    if selection.clarify_concept is not None and len(concepts) == 1:
        from app.nlq.clarification_policy import should_ask_user
        from app.nlq.retrieval_plan import _generic_options

        cc = concepts[selection.clarify_concept]
        _generic_options(cc, frame, ambiguous=True)
        options = _options_from_dicts(cc.options, frame.period.date_from, frame.period.date_to)
        if should_ask_user(frame.query, planner_action="clarify", n_options=len(options)):
            clar = build_user_clarification(
                frame.query, options, interpretation=frame.interpretation or cc.note,
                question=cc.question, used_llm=True,
            )
            clar.openai_tokens = tokens
            return clar

    # Etapa 4 — validación.
    t = time.monotonic()
    outcome = build_result(frame, concepts, selection)
    trace["etapas_ms"]["validacion"] = _ms(t)
    if outcome is None:
        for cc in concepts:
            cc.pick = []  # nada válido: se ofrecen opciones del catálogo
        clar = _concept_clarification(frame, concepts[:1], used_llm=used_llm)
        if clar is not None:
            clar.openai_tokens = tokens
            return clar
        raise ValueError("No se encontraron series válidas para la consulta.")
    if frame.period.source == "sin_resolver":
        return _period_clarification(frame, outcome)
    if frame.period.resolved is not None:
        r = frame.period.resolved
        note = f"Periodo «{r.label or frame.period.expression}»: {r.date_from} a {r.date_to}"
        if r.sources:
            note += " (fuentes: " + ", ".join(s.get("url", "") for s in r.sources[:2]) + ")"
        outcome.period_note = f"{note}." + (f" {outcome.period_note}" if outcome.period_note else "")

    if len(concepts) == 1 and outcome.analysis_type != "overview":
        outcome.reading_alternatives = reading_alternatives(frame.query, concepts[0], outcome.series)
        if outcome.reading_alternatives:
            trace["lecturas_alternativas"] = [o["series"][0] for o in outcome.reading_alternatives]

    trace.update(outcome.trace or {})
    if "seleccion_decisiva" in trace and selection.used_llm:
        chosen = [list(codes[:1]) for codes in selection.codes]
        trace["seleccion_decisiva"]["llm_coincide"] = chosen == [list(cc.pick[:1]) for cc in concepts]
        trace["seleccion_decisiva"]["llm_eligio"] = [c[0] if c else None for c in chosen]
    outcome.used_llm = used_llm or selection.used_llm
    outcome.openai_tokens = tokens
    outcome.rag_used = bool(retrieval.rag_docs) or any(
        c.origin == "hibrido" for cc in concepts for c in cc.candidates
    )
    outcome.rag_docs = retrieval.rag_docs or None
    outcome.rag_metrics = {
        "embed_ms": retrieval.metrics.get("embed_ms", 0),
        "search_ms": retrieval.metrics.get("search_ms", 0),
    } if retrieval.rag_docs else None
    trace["etapas_ms"]["total"] = _ms(t_start)
    trace["marco"] = frame.to_trace()
    trace["llamadas_llm"] = tokens.get("calls", 0)
    if selection.justifications and any(selection.justifications):
        trace["justificaciones"] = selection.justifications
    outcome.trace = trace
    # En segundo plano: guardar la traza abre una conexión a la BD (~3 s con el pooler
    # remoto) y no cambia el plan.
    if retrieval.rag_docs:
        task = asyncio.create_task(_log_retrieval(query_text, retrieval))
        _BACKGROUND.add(task)  # referencia fuerte hasta que termine
        task.add_done_callback(_BACKGROUND.discard)
    debug(
        f"Plan: {outcome.series} {outcome.date_from}→{outcome.date_to} {outcome.analysis_type} "
        f"(marco={frame.source}, selección={'llm' if selection.used_llm else 'ranker'}, "
        f"{trace['etapas_ms']['total']} ms; etapas {trace['etapas_ms']}; búsqueda {trace.get('recuperacion')})"
    )
    return outcome


_BACKGROUND: set = set()


async def _log_retrieval(query_text: str, retrieval) -> None:
    if not retrieval.rag_docs:
        return
    try:
        from app.admin.rag_log import save_rag_log

        await save_rag_log(
            query_text=query_text, source="nlq_planner", docs=retrieval.rag_docs,
            embed_ms=retrieval.metrics.get("embed_ms"), search_ms=retrieval.metrics.get("search_ms"),
        )
    except Exception:
        pass


async def orchestrate(query_text: str) -> OrchestrationResult:
    """Compatibilidad: ejecuta directo sin aclaración intermedia."""
    return await plan_query(query_text)
