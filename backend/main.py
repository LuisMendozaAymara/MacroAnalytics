
from __future__ import annotations

import asyncio
import dataclasses
import os
import re
import time
from contextlib import asynccontextmanager
from typing import Literal, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from pathlib import Path

load_dotenv(Path(__file__).resolve().parent / ".env")

from app.core.runtime_log import configure_logging, debug, warn

configure_logging()

BC_RP_SOURCE = "Banco Central de Reserva del Perú"

from app.bcrp.bcrp_client import BcrpApiError, BcrpNoDataError, fetch_series
# Datos de cualquier fuente (BCRP sin prefijo; Banco Mundial, FMI, MEF e INEI con prefijo):
# misma firma y misma forma de respuesta que el cliente de BCRPData.
from app.sources import fetch_series_async
from app import sources as data_sources
from app.catalog.metadata_catalog import get_catalog
from app.charts.chart_selector import (
    _MAX_VIEWS,
    overview_pair_extra,
    plan_chart_views,
    plan_overview_combined,
    plan_overview_view,
    select_chart_type,
)
from app.charts.chart_builder import build_all_charts, build_chart_config
from app.charts.relation_builder import (
    build_overview_combined,
    build_overview_pair_chart,
    effective_unit,
    pair_relation_from_raw,
    refresh_relation_texts,
    relation_from_points,
)
from app.charts.context import plan_seed
from app.charts.series_traits import traits_from_points
from app.analysis.economist_analyst import (
    generate_economist_analysis,
    generate_economist_report,
    generate_overview_analysis,
    prefetch_report_documents,
)
from app.analysis import report_jobs
from app.core.background import spawn
from app.analysis.web_context import WebContextBundle, fetch_web_context
from app.bcrp.data_processor import process_series
from app.catalog.series_catalog import get_all_for_api, search_catalog
from app.nlq.llm_orchestrator import (
    orchestrate,
    plan_query,
    OrchestrationResult,
    ClarificationNeeded,
    OutOfDomain,
)
from app.tracking.query_tracker import get_top_series, register_query
from app.tracking.ratings import get_rating_summary, submit_rating
from app.security.auth import (
    authenticate_user,
    register_user,
    require_auth,
    require_admin,
    is_admin,
    revoke_token,
    DEFAULT_ADMIN_USERNAME,
)
from app.admin.routes import router as admin_router
from app.admin.cost_utils import estimate_total_cost
from app.admin.event_log import log_event
from app.analysis.assistant import answer_question
from app.analysis.rag import rag_stats, reindex_all
from app.catalog.display_labels import display_label, humanize_charts
from app.catalog.date_utils import (
    _years_before,
    clamp_date_range,
    clamp_date_range_with_note,
    current_month,
    parse_catalog_date,
)


async def _point_history(
    main_code: str,
    raw_by_code: dict[str, list[dict]],
    date_from: str,
    date_to: str,
    years: int = 3,
) -> tuple[dict[str, list[dict]], str]:
    """Historial de contexto para consultas puntuales (≥ `years` años hasta date_to)."""
    history_from = _years_before(date_to, years)
    if history_from >= date_from:
        return raw_by_code, date_from
    try:
        fetched = await fetch_series_async([main_code], history_from, date_to)
    except BcrpApiError:
        return raw_by_code, date_from
    history = fetched["observations"].get(main_code) or []
    if len([o for o in history if o.get("value") is not None]) < 2:
        return raw_by_code, date_from
    return {**raw_by_code, main_code: history}, history_from


def _single_series_chart_dict(
    *,
    code: str,
    meta,
    data: list[dict],
    label: str,
    chart_type: str,
    date_from: str,
    date_to: str,
    color: str,
    section_order: int,
    section_title: str,
    chart_reason: str,
) -> dict:
    valid = [p for p in data if p["value"] is not None]
    category_label = meta.category_label or meta.category
    cfg: dict = {
        "chart_type": chart_type,
        "title": f"{label} ({date_from} – {date_to})",
        "x_label": "Período",
        "y_label": label,
        "unit": meta.unit,
        "series": [{
            "name": label,
            "dates": [p["date"] for p in data],
            "values": [p["value"] for p in data],
            "color": color,
        }],
        "description": _generate_description(
            label=label,
            unit=meta.unit,
            data=data,
            analysis_type="evolution",
            date_from=date_from,
            date_to=date_to,
            value_kind=meta.value_kind,
        ),
        "metadata": {
            "series_code": code,
            "api_name": label,
            "category": meta.category,
            "category_label": category_label,
            "source": data_sources.source_label(code),
            "frequency": meta.frequency,
            "n_points": len(valid),
            "chart_reason": chart_reason,
            "view_analysis": "evolution",
            "section_order": section_order,
            "section_title": section_title,
        },
    }
    if chart_type == "area":
        cfg["series"][0]["fill"] = "tozeroy"
    return cfg


def _assert_period_has_data(date_from: str, codes: list[str] | None = None) -> None:
    """Si el periodo solicitado está íntegramente en el futuro, no hay datos publicados
    (salvo series con proyecciones, como el WEO del FMI)."""
    today = current_month()
    if codes and data_sources.allows_future(codes):
        return
    if date_from > today:
        year = date_from[:4]
        raise HTTPException(
            status_code=404,
            detail=(
                f"Aún no hay datos publicados para {year}. El BCRP publica con rezago; "
                f"el último periodo disponible llega hasta {today}."
            ),
        )


def _tag_sources(chart_dicts: list[dict]) -> None:
    """Fuente de cada serie en la leyenda cuando una vista mezcla proveedores
    («Inflación (BCRP)», «PIB per cápita - Chile (Banco Mundial)») y lista de fuentes por
    código en ``metadata.sources``."""
    for cfg in chart_dicts:
        md = cfg.get("metadata") or {}
        codes = [c for c in (md.get("series_codes") or [md.get("series_code")]) if c]
        if not codes:
            continue
        md["sources"] = {c: data_sources.source_label(c) for c in codes}
        provs = [data_sources.provider_of(c) for c in codes]
        series = cfg.get("series") or []
        if len(set(provs)) > 1 and len(series) == len(codes):
            for s, p in zip(series, provs):
                tag = f" ({data_sources.PROVIDER_SHORT.get(p, p)})"
                if s.get("name") and not str(s["name"]).endswith(tag):
                    s["name"] = f"{s['name']}{tag}"
                s["source"] = data_sources.PROVIDER_LABELS.get(p, p)


def _join_notes(*notes: str | None) -> str | None:
    joined = " ".join(n.strip() for n in notes if n and n.strip())
    return joined or None


def _has_values(observations: list[dict]) -> bool:
    return any(p.get("value") is not None for p in observations or [])


def _no_data_detail(result: OrchestrationResult, date_from: str, date_to: str) -> str:
    cat = get_catalog()
    meta = cat.get(result.series[0]) if result.series else None
    label = f"«{meta.name_short}»" if meta else "este indicador"
    return (
        f"No hay datos publicados de {label} para {date_from}–{date_to}. "
        "Prueba con otro periodo o con un indicador relacionado."
    )


async def _fetch_with_fallback(
    result: OrchestrationResult,
    date_from: str,
    date_to: str,
) -> tuple[dict, str, str, str | None]:
    """Consulta BCRPData y, si las series elegidas no tienen observaciones, se recupera.

    Antes, una serie sin datos en el periodo terminaba en HTTP 502 («la API no devolvió
    observaciones»). Ahora, en este orden:
    1. sin periodo fijado por el usuario → misma serie en su rango más reciente disponible;
    2. siguiente serie candidata del planificador con datos en el periodo;
    3. si nada funciona → 404 con un mensaje claro (no es una falla de la fuente).
    Devuelve (fetched, date_from, date_to, nota) y actualiza ``result`` si cambia de serie.
    """
    from app.nlq.coverage import covers_period, latest_window

    try:
        return await fetch_series_async(result.series, date_from, date_to), date_from, date_to, None
    except BcrpNoDataError:
        pass
    except BcrpApiError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    if not result.period_explicit:
        window = latest_window(result.series)
        if window and window != (date_from, date_to):
            try:
                fetched = await fetch_series_async(result.series, *window)
                note = (
                    f"No hay datos en {date_from}–{date_to}; mostramos el rango más reciente "
                    f"disponible ({window[0]}–{window[1]})."
                )
                return fetched, window[0], window[1], note
            except BcrpApiError:
                pass

    for alt in [c for c in (result.alternatives or []) if c not in result.series][:3]:
        if covers_period(alt, date_from, date_to) is False:
            continue
        try:
            fetched = await fetch_series_async([alt], date_from, date_to)
        except BcrpApiError:
            continue
        if not _has_values(fetched["observations"].get(alt, [])):
            continue
        original = result.series[0]
        result.series = [alt]
        if result.analysis_type in ("comparison", "overview"):
            result.analysis_type = "evolution"
        note = (
            f"La serie {original} no tiene datos para {date_from}–{date_to}; mostramos "
            f"{alt}, la siguiente serie candidata con datos."
        )
        return fetched, date_from, date_to, note

    raise HTTPException(status_code=404, detail=_no_data_detail(result, date_from, date_to))


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.core.db import init_db
    from app.catalog.catalog_store import bootstrap_metadata_catalog

    await init_db()
    from app.core.db import warm_pool

    debug(f"Pool de la BD precalentado: {await warm_pool()} conexiones")

    cat = await bootstrap_metadata_catalog()
    debug(f"Catálogo cargado: {cat.size} series · {cat.source_label}")

    # Precalienta el índice BM25 de la recuperación híbrida (~4 s) para que no lo pague
    # la primera consulta. Un fallo aquí nunca impide arrancar la API.
    try:
        from app.analysis import rag

        await rag.warm_series_bm25_index()
    except Exception as exc:
        warn(f"No se pudo precalentar el índice BM25 de series ({type(exc).__name__}): {exc}")

    # Índice del ranker del catálogo (~2 s) y popularidad real como desempate.
    try:
        from app.catalog import series_ranker

        await asyncio.to_thread(series_ranker.get_index)
        from app.tracking.query_tracker import get_top_series

        top = await get_top_series(limit=200)
        series_ranker.set_popularity({t["series_code"]: t["query_count"] for t in top})
    except Exception as exc:
        warn(f"No se pudo precalentar el ranker del catálogo ({type(exc).__name__}): {exc}")

    # Catálogos de fuentes externas (Banco Mundial, FMI, MEF, INEI): carga y actualización
    # programada en segundo plano (SOURCES_CATALOG_INTERVAL_HOURS; 0 la desactiva).
    try:
        from app.sources.catalog import get_external_catalog
        from app.sources.refresh import start_scheduler

        ext = await asyncio.to_thread(get_external_catalog)
        debug(f"Catálogo de fuentes externas: {ext.counts()} indicadores")
        start_scheduler()
    except Exception as exc:
        warn(f"No se pudo iniciar el catálogo de fuentes externas ({type(exc).__name__}): {exc}")

    # Documentos oficiales (BCRP/INEI): índice del informe precargado en segundo plano e
    # ingesta programada (DOC_INGEST_INTERVAL_HOURS; 0 la desactiva). Nunca bloquean.
    ingest_task = None
    try:
        from app.core.background import spawn
        from app.fuentes import ingesta, recuperacion

        spawn(recuperacion.calentar_indice())
        ingest_task = ingesta.iniciar_programador()
    except Exception as exc:
        warn(f"No se pudo iniciar la ingesta de fuentes ({type(exc).__name__}): {exc}")

    yield

    if ingest_task is not None:
        ingest_task.cancel()

    # Apagado: cierra el cliente HTTP compartido de BCRPData y el pool de la BD.
    from app.bcrp.bcrp_client import aclose_shared_client
    from app.core.db import engine
    from app.sources.base import aclose_client as aclose_sources_client
    from app.sources.refresh import stop_scheduler

    await stop_scheduler()
    await aclose_shared_client()
    await aclose_sources_client()
    await engine.dispose()



app = FastAPI(
    title="MacroAnalytics API",
    description="MacroAnalytics — exploración de indicadores macroeconómicos del BCRP en lenguaje natural.",
    version="2.0.0",
    lifespan=lifespan,
)

_cors_origins_env = os.getenv("CORS_ORIGINS", "").strip()
_cors_origins = (
    [o.strip() for o in _cors_origins_env.split(",") if o.strip()]
    if _cors_origins_env
    else ["*"]
)

# Despliegue: CORS_ORIGIN_REGEX admite además los dominios de vista previa (p. ej. Vercel).
_cors_origin_regex = os.getenv("CORS_ORIGIN_REGEX", "").strip() or None

from app.security.rate_limit import RateLimitMiddleware  # noqa: E402

# Antes que CORS: así la respuesta 429 también lleva las cabeceras CORS.
app.add_middleware(RateLimitMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_origin_regex,
    allow_credentials=_cors_origins != ["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(admin_router)

from app.admin.fuentes_datos_routes import router as fuentes_datos_router  # noqa: E402

app.include_router(fuentes_datos_router)



class NLQueryRequest(BaseModel):
    """Consulta en lenguaje natural (v2)."""
    query_text: str
    session_id: str = ""
    clarification_answer: Optional[str] = None
    clarification_context: Optional[dict] = None
    audience_level: str = "ciudadano"
    # "sync" (por defecto): la respuesta incluye el informe del analista, como siempre.
    # "deferred": la respuesta sale con gráficos, plan y datos en cuanto están listos y el
    # informe se recoge después con GET /query/{query_id}/report (metadata.report).
    report_mode: Literal["sync", "deferred"] = "sync"


class ClarificationOptionModel(BaseModel):
    id: str
    label: str
    description: str
    series_codes: list[str]
    date_from: str
    date_to: str
    analysis_type: str


class ClarificationResponse(BaseModel):
    kind: str = "clarification"
    original_query: str
    interpretation: str
    question: str
    options: list[ClarificationOptionModel]
    allow_free_text: bool = True
    context: dict


class OutOfDomainResponse(BaseModel):
    """Negativa amable: la consulta no trata de estadísticas del BCRP (HTTP 200)."""
    kind: str = "out_of_domain"
    original_query: str
    message: str
    # Igual al mensaje: mantiene el contrato de error ({detail}) para clientes antiguos.
    detail: str
    reason: str
    suggestions: list[str]


class LegacyQueryRequest(BaseModel):
    """Consulta estructurada (v1 — mantener compatibilidad)."""
    series_code: str
    date_from: str
    date_to: str
    analysis_type: str
    compare_series_code: Optional[str] = None
    chart_override: Optional[str] = None
    audience_level: str = "ciudadano"


class ChartConfig(BaseModel):
    chart_type: str
    title: str
    x_label: str
    y_label: str
    unit: str
    series: list[dict]
    description: str
    metadata: dict
    heatmap: dict | None = None
    waterfall: dict | None = None


class QueryResponse(BaseModel):
    """Respuesta v2: múltiples gráficos + análisis económico."""
    query_text: str
    charts: list[ChartConfig]
    economist_analysis: str
    metadata: dict


class SparkPoint(BaseModel):
    date: str
    value: Optional[float]


class PopularSeries(BaseModel):
    series_code: str
    series_name: str
    category: str
    unit: str
    query_count: int
    sparkline: list[SparkPoint] = []
    avg_rating: Optional[float] = None
    rating_count: int = 0
    last_queried_at: Optional[str] = None


class AuthRequest(BaseModel):
    username: str
    password: str


class AuthResponse(BaseModel):
    token: str
    username: str
    expires_in: int
    is_admin: bool = False


class MeResponse(BaseModel):
    username: str
    is_admin: bool


class RatingRequest(BaseModel):
    """Valoración de percepción ciudadana sobre un indicador."""
    series_code: str
    voter_id: str
    stars: int
    comment: Optional[str] = None


class AskRequest(BaseModel):
    """Pregunta conceptual al asistente educativo (RAG)."""
    question: str
    level: str = "ciudadano"
    session_id: str = ""


class ReindexRequest(BaseModel):
    include_series: bool = True
    series_limit: Optional[int] = None
    force: bool = False



_sparkline_cache: dict[str, tuple[float, list[dict]]] = {}
_SPARKLINE_TTL = 3600  # 1 hora


async def _get_sparkline(code: str, months: int = 12) -> list[dict]:
    now = time.time()
    cached = _sparkline_cache.get(code)
    if cached and (now - cached[0]) < _SPARKLINE_TTL:
        return cached[1]

    from app.nlq.temporal import current_month as _current_month, months_ago as _months_ago
    meta = get_catalog().get(code)
    if meta is not None and meta.frequency == "anual":
        months = max(months, 120)
    date_from = _months_ago(months)
    date_to = _current_month()

    try:
        fetched = await fetch_series_async([code], date_from, date_to)
        obs = fetched["observations"].get(code, [])
        result = [{"date": p["date"], "value": p["value"]} for p in obs if p["value"] is not None]
        _sparkline_cache[code] = (now, result)
        return result
    except BcrpApiError:
        return []



@app.get("/")
async def health():
    cat = get_catalog()
    from app.core.db import is_db_available
    from app.nlq.llm_orchestrator import is_openai_available

    llm_ok = is_openai_available()

    return {
        "status": "ok",
        "version": "2.0",
        "service": "MacroAnalytics",
        "catalog_series": cat.size,
        "catalog_source": cat.source_label,
        "db_available": is_db_available(),
        "llm_configured": llm_ok,
        "llm_provider": "openai" if llm_ok else "local",
        "multi_chart": True,
        "economist_analysis": True,
    }


@app.get("/health")
async def health_check():
    """Comprobación ligera para la plataforma de despliegue (no consulta servicios externos)."""
    from app.core.db import is_db_available

    return {"status": "ok", "db_available": is_db_available()}


@app.get("/glossary")
def list_glossary():
    """Glosario de términos para la interfaz (misma fuente que el RAG del backend)."""
    from app.analysis.rag_corpus import glossary_terms

    return glossary_terms()


@app.get("/catalog")
def list_catalog(
    limit: int = Query(500, ge=1, le=2000),
):
    """Catálogo completo de series BCRP (desde el CSV)."""
    return get_all_for_api(limit=limit)


@app.get("/catalog/search")
def search_catalog_endpoint(
    q: str = Query(..., min_length=1, description="Texto a buscar"),
    limit: int = Query(20, ge=1, le=100),
):
    """Búsqueda en el catálogo por código o nombre."""
    return search_catalog(q=q, limit=limit)


@app.get("/catalog/suggest")
async def suggest_catalog_endpoint(
    q: str = Query(..., min_length=2, description="Texto parcial de la consulta"),
    limit: int = Query(8, ge=1, le=20),
):
    """Sugerencias de series (RAG semántico con fallback a búsqueda textual)."""
    from app.catalog.series_catalog import suggest_series

    return await suggest_series(q, limit=limit)


@app.post("/auth/register", response_model=AuthResponse)
async def auth_register(req: AuthRequest):
    token, username, expires_in = await register_user(req.username, req.password)
    return AuthResponse(
        token=token, username=username, expires_in=expires_in, is_admin=is_admin(username)
    )


@app.post("/auth/login", response_model=AuthResponse)
async def auth_login(req: AuthRequest):
    token, username, expires_in = await authenticate_user(req.username, req.password)
    return AuthResponse(
        token=token, username=username, expires_in=expires_in, is_admin=is_admin(username)
    )


@app.get("/auth/me", response_model=MeResponse)
async def auth_me(username: str = Depends(require_auth)):
    return MeResponse(username=username, is_admin=is_admin(username))


@app.post("/auth/logout")
async def auth_logout(authorization: Optional[str] = Header(None)):
    """Revoca el token actual (cierre de sesión del lado del servidor)."""
    if authorization and authorization.startswith("Bearer "):
        revoke_token(authorization[7:].strip())
    return {"ok": True}


@app.get("/ratings")
async def read_ratings_batch(codes: str = Query(...), voter_id: str = Query("")):
    """Resumen de valoraciones para varios indicadores (códigos separados por coma)."""
    code_list = list(dict.fromkeys(c.strip().upper() for c in codes.split(",") if c.strip()))[:12]
    # En paralelo: cada resumen es una lectura independiente en la BD remota.
    summaries = await asyncio.gather(*(get_rating_summary(code, voter_id) for code in code_list))
    return dict(zip(code_list, summaries))


@app.get("/ratings/{series_code}")
async def read_ratings(series_code: str, voter_id: str = Query("")):
    """Resumen de valoración de percepción ciudadana para un indicador."""
    return await get_rating_summary(series_code, voter_id)


@app.post("/ratings")
async def create_rating(req: RatingRequest):
    """Registra o actualiza la valoración (1–5 estrellas) de un votante."""
    if not 1 <= req.stars <= 5:
        raise HTTPException(status_code=400, detail="La valoración debe estar entre 1 y 5 estrellas.")
    if not req.voter_id.strip():
        raise HTTPException(status_code=400, detail="Falta el identificador del votante.")
    return await submit_rating(
        series_code=req.series_code,
        voter_id=req.voter_id,
        stars=req.stars,
        comment=req.comment,
    )


@app.post("/ask")
async def ask_assistant(req: AskRequest):
    """Asistente educativo conceptual con RAG, adaptado al nivel de aprendizaje."""
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="La pregunta no puede estar vacía.")
    return await answer_question(req.question.strip(), level=req.level, k=6)


@app.get("/rag/status")
async def rag_status():
    """Estado del corpus RAG (documentos indexados por tipo)."""
    from app.analysis.rag import is_rag_available
    stats = await rag_stats()
    stats["rag_available"] = is_rag_available()
    return stats


@app.post("/rag/reindex")
async def rag_reindex(req: ReindexRequest, username: str = Depends(require_admin)):
    """Reindexa el corpus RAG. Solo administrador."""
    return await reindex_all(
        include_series=req.include_series,
        series_limit=req.series_limit,
        force=req.force,
    )


def _track_non_result(
    req: NLQueryRequest,
    *,
    username: str | None,
    kind: str,
    t0: float,
    message: str = "",
    tokens: dict | None = None,
    success: bool = True,
    error: str | None = None,
) -> None:
    """Registra en user_queries y rag_query_logs las consultas sin gráficos.

    Negativas (fuera de dominio), aclaraciones y errores no dejaban traza: la
    trazabilidad de la evaluación (OE4) solo contaba las consultas con resultado.
    Se guarda una fila mínima con el tipo de salida en ``analysis_type`` / ``source``.
    """
    from app.admin.rag_log import save_rag_log

    tokens = tokens or {}
    prompt_t = int(tokens.get("prompt_tokens", 0) or 0)
    completion_t = int(tokens.get("completion_tokens", 0) or 0)
    cost = estimate_total_cost(prompt_tokens=prompt_t, completion_tokens=completion_t)
    execution_ms = int((time.monotonic() - t0) * 1000)
    spawn(
        register_query(
            series_codes=[],
            series_names=[],
            date_from=None,
            date_to=None,
            analysis_type=kind,
            chart_type=None,
            query_text=req.query_text or (req.clarification_answer or ""),
            session_id=req.session_id,
            execution_ms=execution_ms,
            username=username,
            success=success,
            chart_count=0,
            tokens_total=int(tokens.get("total_tokens", 0) or 0),
            estimated_cost_usd=cost,
            error_message=error,
        )
    )
    spawn(
        save_rag_log(
            query_text=req.query_text or (req.clarification_answer or ""),
            source=f"query_{kind}"[:32],
            docs=[],
            response_text=message or error or None,
            tokens_total=int(tokens.get("total_tokens", 0) or 0) or None,
            estimated_cost_usd=cost or None,
            username=username,
            session_id=req.session_id or None,
        )
    )


def _log_report_rag(
    req: "NLQueryRequest", report, *, username: str | None, tokens_total: int | None = None
) -> None:
    """Traza RAG del informe del analista: fuentes numeradas [n], bloque documental y chequeos."""
    if not report.sources:
        return
    import json

    from app.admin.rag_log import save_rag_log

    context = report.documental_block
    if report.checks:
        context += "\n\nCHEQUEOS DEL INFORME: " + json.dumps(report.checks, ensure_ascii=False)
    spawn(
        save_rag_log(
            query_text=req.query_text,
            source="economist_report",
            docs=report.sources,
            context_sent=context,
            response_text=report.text,
            tokens_total=tokens_total or None,
            username=username,
            session_id=req.session_id or None,
        )
    )


@app.post("/query")
async def nl_query(req: NLQueryRequest, username: str = Depends(require_auth)):
    """
    Endpoint principal v2.
    Puede devolver aclaración (kind=clarification) o gráficos (kind=result).
    """
    if not req.query_text.strip() and not req.clarification_answer:
        raise HTTPException(status_code=400, detail="La consulta no puede estar vacía.")

    t0 = time.monotonic()

    try:
        outcome = await plan_query(
            req.query_text,
            clarification_answer=req.clarification_answer,
            clarification_context=req.clarification_context,
        )
    except Exception as exc:
        # Trazas en segundo plano: escribir en la BD remota no debe retrasar la respuesta.
        spawn(log_event(
            level="error",
            category="query",
            message=f"Error interpretando consulta: {exc}",
            detail={"query_text": req.query_text[:500]},
            username=username,
        ))
        _track_non_result(
            req, username=username, kind="error", t0=t0, success=False,
            error=f"HTTP 422: no se pudo interpretar la consulta: {exc}"[:2000],
        )
        raise HTTPException(status_code=422, detail=f"No se pudo interpretar la consulta: {exc}")

    if isinstance(outcome, OutOfDomain):
        spawn(log_event(
            level="info",
            category="query",
            message=f"Consulta fuera de dominio ({outcome.reason})",
            detail={"query_text": req.query_text[:500]},
            username=username,
        ))
        _track_non_result(
            req, username=username, kind="out_of_domain", t0=t0,
            message=f"{outcome.reason}: {outcome.message}", tokens=outcome.openai_tokens,
        )
        return OutOfDomainResponse(
            original_query=outcome.original_query,
            message=outcome.message,
            detail=outcome.message,
            reason=outcome.reason,
            suggestions=outcome.suggestions,
        ).model_dump()

    if isinstance(outcome, ClarificationNeeded) and outcome.ask_user:
        # Consulta genuinamente ambigua: se devuelven las opciones para que el usuario
        # elija; su elección vuelve como clarification_answer + clarification_context.
        _track_non_result(
            req, username=username, kind="clarification", t0=t0,
            message=outcome.question, tokens=outcome.openai_tokens,
        )
        return ClarificationResponse(
            original_query=outcome.original_query,
            interpretation=outcome.interpretation,
            question=outcome.question,
            options=[
                ClarificationOptionModel(
                    id=o.id,
                    label=o.label,
                    description=o.description,
                    series_codes=list(o.series),
                    date_from=o.date_from,
                    date_to=o.date_to,
                    analysis_type=o.analysis_type,
                )
                for o in outcome.options
            ],
            allow_free_text=outcome.allow_free_text,
            context=outcome.context or {},
        ).model_dump()

    if isinstance(outcome, ClarificationNeeded):
        from app.nlq.llm_orchestrator import _auto_execute_from_clarification
        outcome = _auto_execute_from_clarification(req.query_text, outcome)

    result: OrchestrationResult = outcome
    planned_series = list(dict.fromkeys(result.series))
    from app.nlq.rag_enrichment import enrich_query_with_rag

    result = await enrich_query_with_rag(
        req.query_text,
        result,
        username=username,
        session_id=req.session_id,
    )
    try:
        response = await _build_query_response(req, result, t0, username=username)
    except HTTPException as exc:
        _track_non_result(
            req, username=username, kind="error", t0=t0, success=False,
            error=f"HTTP {exc.status_code}: {exc.detail}"[:2000], tokens=result.openai_tokens,
        )
        raise
    payload = response.model_dump()
    payload["kind"] = "result"
    _remember_plan(req, result, planned_series, payload)
    return payload


def _remember_plan(req: NLQueryRequest, result: OrchestrationResult, planned: list[str],
                   payload: dict) -> None:
    """Caché semántica de planes: solo respuestas validadas (gráficos con datos de TODAS
    las series planificadas, sin cambios de serie) y nunca respuestas a una aclaración."""
    from app.nlq import plan_cache

    if req.clarification_answer or not plan_cache.write_enabled() or not payload.get("charts"):
        return
    executed = list((payload.get("metadata") or {}).get("series_codes") or [])
    if list(dict.fromkeys(executed)) != planned or list(dict.fromkeys(result.series)) != planned:
        return
    spawn(plan_cache.remember(req.query_text, result, executed))


@app.get("/query/{query_id}/report")
async def query_report(
    query_id: str,
    wait: float = Query(0, ge=0, le=30, description="Segundos máximos de espera si aún no está listo"),
    username: str = Depends(require_auth),
):
    """Informe del analista de una consulta hecha con ``report_mode="deferred"``.

    ``status``: ``pending`` (aún se genera), ``ready`` (incluye ``economist_analysis`` y los
    campos de ``metadata`` del informe: fuentes [n], chequeos, contexto web, uso de OpenAI)
    o ``error`` (con un mensaje; los gráficos ya entregados siguen siendo válidos). Con
    ``wait`` > 0 la petición espera hasta ese tiempo a que termine (sondeo largo).
    """
    job = report_jobs.get(query_id, owner=username)
    if job is None:
        raise HTTPException(
            status_code=404,
            detail="El informe no existe o ya expiró. Vuelve a realizar la consulta.",
        )
    if job.status == "pending" and wait > 0:
        await report_jobs.wait(query_id, timeout=wait)
    return job.public()


def _relation_label_for(api_names: dict, cat, level: str, query_text: str):
    """Etiqueta humanizada por código para redactar las vistas relacionales."""
    def label_for(code: str) -> str | None:
        meta = cat.get(code)
        raw = api_names.get(code) or (meta.name_short if meta else "")
        return display_label(raw, level=level, meta=meta, query_text=query_text) if raw else None
    return label_for


async def _build_query_response(
    req: NLQueryRequest,
    result: OrchestrationResult,
    t0: float,
    username: str | None = None,
) -> QueryResponse:
    # El planificador puede repetir códigos (p. ej. ['PD04722MM', 'PD04722MM']);
    # se eliminan duplicados conservando el orden antes de consultar y graficar.
    result.series = list(dict.fromkeys(result.series))
    if result.analysis_type == "overview":
        return await _build_overview_response(req, result, t0, username=username)

    _assert_period_has_data(result.date_from, result.series)
    requested_from, requested_to = result.date_from, result.date_to
    date_from, date_to, period_note = clamp_date_range_with_note(
        result.series,
        result.date_from,
        result.date_to,
        requested_from=requested_from,
        requested_to=requested_to,
    )
    fetched, date_from, date_to, fetch_note = await _fetch_with_fallback(
        result, date_from, date_to
    )
    result.date_from = date_from
    result.date_to = date_to
    period_note = _join_notes(result.period_note, period_note, fetch_note)

    raw_by_code = fetched["observations"]
    api_names = fetched["api_names"]

    # Si la serie principal vino vacía pero otra del plan tiene datos, se promueve esa.
    with_data = [c for c in result.series if _has_values(raw_by_code.get(c, []))]
    if with_data and with_data[0] != result.series[0]:
        period_note = _join_notes(
            period_note,
            f"La serie {result.series[0]} no tiene datos en el periodo; mostramos {with_data[0]}.",
        )
        result.series = with_data
        if result.analysis_type == "comparison" and len(with_data) < 2:
            result.analysis_type = "evolution"

    cat = get_catalog()
    main_code = result.series[0]
    serie_meta = cat.get(main_code)
    if not serie_meta:
        raise HTTPException(status_code=404, detail="No encontramos ese indicador.")

    compare_code = result.series[1] if len(result.series) > 1 else None
    compare_meta = cat.get(compare_code) if compare_code else None

    # Series de fuentes y frecuencias distintas (BCRP mensual frente a Banco Mundial anual):
    # la de mayor frecuencia se agrega a la común más baja (promedio de periodos completos).
    # Se guarda el estado previo: si la comparación se descarta después (p. ej. la serie
    # anual tiene un solo dato en el periodo), la principal vuelve a su frecuencia original
    # en lugar de quedarse como un promedio anual sin nada con qué compararlo.
    before_align = (raw_by_code, serie_meta, result.date_from, period_note)
    aligned = False
    if compare_meta and compare_meta.frequency != serie_meta.frequency and (
        data_sources.is_external(main_code) or data_sources.is_external(compare_code)
    ):
        from app.sources.align import align_frequencies

        aligned_raw, metas, align_note = align_frequencies(
            raw_by_code, {main_code: serie_meta, compare_code: compare_meta}
        )
        if align_note:
            raw_by_code = aligned_raw
            aligned = True
            serie_meta, compare_meta = metas[main_code], metas[compare_code]
            if serie_meta.frequency == "anual":
                result.date_from = f"{result.date_from[:4]}-01"
            period_note = _join_notes(period_note, align_note)

    main_data = process_series(
        observations=raw_by_code[main_code],
        date_from=result.date_from,
        date_to=result.date_to,
        analysis_type=result.analysis_type,
        value_kind=serie_meta.value_kind,
    )
    if not main_data:
        from app.nlq.temporal import years_ago

        alt_from = years_ago(5)
        alt_to = current_month()
        main_data = process_series(
            observations=raw_by_code[main_code],
            date_from=alt_from,
            date_to=alt_to,
            analysis_type=result.analysis_type,
            value_kind=serie_meta.value_kind,
        )
        if main_data:
            result.date_from = alt_from
            result.date_to = alt_to
            fallback_msg = (
                f"No encontramos datos en el periodo solicitado; "
                f"mostramos el rango disponible más reciente ({alt_from[:7]}–{alt_to[:7]})."
            )
            period_note = f"{period_note} {fallback_msg}".strip() if period_note else fallback_msg
        else:
            raise HTTPException(
                status_code=404,
                detail=(
                    "No hay datos publicados para este indicador en el periodo solicitado. "
                    "Prueba ampliando el rango de fechas o elige otro indicador relacionado."
                ),
            )

    compare_data = None
    if compare_code and compare_meta and compare_code in raw_by_code:
        compare_data = process_series(
            observations=raw_by_code[compare_code],
            date_from=result.date_from,
            date_to=result.date_to,
            analysis_type=result.analysis_type,
            value_kind=compare_meta.value_kind,
        )

    compare_valid = (
        [p for p in compare_data if p["value"] is not None]
        if compare_data
        else []
    )
    has_comparison = len(compare_valid) >= 2

    # Si la comparación no tiene datos suficientes, quedarse solo con la serie principal.
    if result.analysis_type == "comparison" and not has_comparison:
        result.analysis_type = "evolution"
        result.series = [main_code]
        compare_code = compare_meta = None
        compare_data = None
    if aligned and not has_comparison:
        result.series = [main_code]
        compare_code = compare_meta = None
        compare_data = None
        raw_by_code, serie_meta, result.date_from, period_note = before_align
        main_data = process_series(
            observations=raw_by_code[main_code],
            date_from=result.date_from,
            date_to=result.date_to,
            analysis_type=result.analysis_type,
            value_kind=serie_meta.value_kind,
        ) or main_data
    n_points = len([p for p in main_data if p["value"] is not None]) or len(main_data)

    # Datos para los gráficos: en consultas puntuales el resultado es un solo
    # punto, así que las vistas de contexto usan el historial reciente.
    chart_raw, chart_from = raw_by_code, result.date_from
    trait_data = main_data
    if result.analysis_type == "point":
        chart_raw, chart_from = await _point_history(
            main_code, raw_by_code, result.date_from, result.date_to
        )
        trait_data = process_series(
            observations=chart_raw.get(main_code, []),
            date_from=chart_from,
            date_to=result.date_to,
            analysis_type="evolution",
            value_kind=serie_meta.value_kind,
        ) or main_data

    traits = traits_from_points(
        trait_data,
        frequency=serie_meta.frequency,
        # La variación calculada desde niveles ya es una tasa en %.
        value_kind="monthly_pct" if result.analysis_type == "variation" else serie_meta.value_kind,
    )
    # Relación del par principal/comparada (niveles alineados por fecha): decide
    # las vistas relacionales (brecha, base 100, regresión, rezagos…).
    relation = (
        pair_relation_from_raw(
            main_code=main_code, serie_meta=serie_meta,
            compare_code=compare_code, compare_meta=compare_meta,
            raw_by_code=chart_raw, date_from=chart_from, date_to=result.date_to,
        )
        if has_comparison and compare_code and compare_meta and result.analysis_type != "point"
        else None
    )
    view_plans = plan_chart_views(
        result.analysis_type,
        has_comparison,
        max(traits.n_points, 1),
        value_kind=serie_meta.value_kind,
        frequency=serie_meta.frequency,
        meta=serie_meta,
        audience_level=req.audience_level,
        traits=traits,
        seed=plan_seed(req.query_text, main_code, result.analysis_type),
        relation=relation,
    )

    chart_dicts = build_all_charts(
        view_plans,
        main_code=main_code,
        serie_meta=serie_meta,
        compare_code=compare_code,
        compare_meta=compare_meta,
        raw_by_code=chart_raw,
        api_names=api_names,
        date_from=chart_from,
        date_to=result.date_to,
        relation=relation,
    )

    humanize_charts(
        chart_dicts,
        level=req.audience_level,
        cat=cat,
        query_text=req.query_text,
    )
    refresh_relation_texts(
        chart_dicts, _relation_label_for(api_names, cat, req.audience_level, req.query_text)
    )
    _tag_sources(chart_dicts)

    if len(chart_dicts) < 2:
        raise HTTPException(
            status_code=422,
            detail="No fue posible generar visualizaciones suficientes para esta consulta.",
        )

    main_label = display_label(
        api_names.get(main_code) or serie_meta.name_short,
        level=req.audience_level,
        meta=serie_meta,
        query_text=req.query_text,
    )
    data_summary = _generate_description(
        label=main_label,
        unit=serie_meta.unit,
        data=main_data,
        analysis_type=result.analysis_type,
        date_from=result.date_from,
        date_to=result.date_to,
        value_kind=serie_meta.value_kind,
        llm_explanation=result.explanation,
        source=data_sources.sources_text(result.series[:2]),
    )
    chart_summaries = [
        f"{c['title']}: {c['description']}" for c in chart_dicts[:4]
    ]

    web_labels = [main_label] + [
        api_names.get(c, cat.get(c).name_short if cat.get(c) else c)
        for c in result.series[1:4]
    ]

    # En consultas puntuales main_data es un solo punto: usar el historial.
    economist_series = trait_data if result.analysis_type == "point" else main_data
    # Series efectivamente graficadas (la principal primero): el informe recupera sus
    # fichas del catálogo por código y, en comparaciones, recibe las cifras de ambas.
    charted_series = [{
        "code": main_code, "label": main_label, "unit": serie_meta.unit,
        "data": economist_series, "source": data_sources.source_label(main_code),
    }]
    if has_comparison and compare_code and compare_meta:
        charted_series.append({
            "code": compare_code,
            "label": display_label(
                api_names.get(compare_code) or compare_meta.name_short,
                level=req.audience_level,
                meta=compare_meta,
                query_text=req.query_text,
            ),
            "unit": compare_meta.unit,
            "data": compare_data,
            "source": data_sources.source_label(compare_code),
        })

    async def produce_report() -> dict:
        """Contexto web + informe del analista (y su traza RAG). Los documentos del informe
        se recuperan en paralelo con el contexto web (son independientes)."""
        web_bundle, documents = await asyncio.gather(
            fetch_web_context(
                req.query_text,
                analysis_type=result.analysis_type,
                username=username,
                session_id=req.session_id,
                indicator_labels=web_labels,
                date_from=result.date_from,
                date_to=result.date_to,
            ),
            prefetch_report_documents(
                req.query_text, charted_series,
                date_from=result.date_from, date_to=result.date_to,
                category=serie_meta.category_label or serie_meta.category,
            ),
        )
        report = await generate_economist_report(
            query_text=req.query_text,
            orchestration=result,
            main_label=main_label,
            unit=serie_meta.unit,
            category_label=serie_meta.category_label or serie_meta.category,
            date_from=result.date_from,
            date_to=result.date_to,
            data_summary=data_summary,
            chart_summaries=chart_summaries,
            audience_level=req.audience_level,
            web_context=web_bundle,
            series=economist_series,
            charted_series=charted_series,
            documents=documents,
        )
        _log_report_rag(
            req, report, username=username, tokens_total=report.usage.get("total_tokens")
        )
        return {
            "economist_analysis": report.text,
            "economist_used_llm": report.used_llm,
            "economist_tokens": report.usage,
            "web_bundle": web_bundle,
            "report_sources": report.public_sources(),
            "report_checks": report.checks,
        }

    primary_chart_type = chart_dicts[0]["chart_type"]
    orch_tokens = result.openai_tokens or {
        "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0,
    }

    def track(execution_ms: int, economist_tokens: dict, web_used: bool) -> None:
        prompt_t = orch_tokens.get("prompt_tokens", 0) + economist_tokens.get("prompt_tokens", 0)
        completion_t = orch_tokens.get("completion_tokens", 0) + economist_tokens.get("completion_tokens", 0)
        spawn(
            register_query(
                series_codes=result.series,
                series_names=[
                    api_names.get(c, cat.get(c).name_short if cat.get(c) else c)
                    for c in result.series
                ],
                date_from=result.date_from,
                date_to=result.date_to,
                analysis_type=result.analysis_type,
                chart_type=primary_chart_type,
                query_text=req.query_text,
                session_id=req.session_id,
                execution_ms=execution_ms,
                username=username,
                success=True,
                rag_used=bool(getattr(result, "rag_used", False)),
                web_context_used=web_used,
                chart_count=len(chart_dicts),
                tokens_total=orch_tokens.get("total_tokens", 0) + economist_tokens.get("total_tokens", 0),
                estimated_cost_usd=estimate_total_cost(
                    prompt_tokens=prompt_t, completion_tokens=completion_t
                ),
            )
        )

    def report_metadata(part: dict) -> dict:
        """Campos de metadata que dependen del informe."""
        economist_tokens = part["economist_tokens"]
        return {
            "economist_used_llm": part["economist_used_llm"],
            "openai_usage": {
                "orchestrator": orch_tokens,
                "economist": economist_tokens,
                "total_tokens": orch_tokens.get("total_tokens", 0) + economist_tokens.get("total_tokens", 0),
                "total_calls": orch_tokens.get("calls", 0) + economist_tokens.get("calls", 0),
            },
            "web_sources": part["web_bundle"].to_source_dicts(),
            "web_context_used": part["web_bundle"].has_content(),
            # Fuentes numeradas [n] del informe (RAG) y chequeo posterior (solo advierte).
            "report_sources": part["report_sources"],
            "report_checks": part["report_checks"],
        }

    deferred = req.report_mode == "deferred"
    if deferred:
        # Gráficos y datos ya: el informe se genera en segundo plano y se recoge con
        # GET /query/{query_id}/report. Sus campos van vacíos hasta entonces.
        execution_ms = int((time.monotonic() - t0) * 1000)

        async def report_job() -> dict:
            part = None
            try:
                part = await produce_report()
                return {"economist_analysis": part["economist_analysis"],
                        "metadata": report_metadata(part)}
            finally:
                track(
                    execution_ms,
                    part["economist_tokens"] if part else {},
                    part["web_bundle"].has_content() if part else False,
                )

        job = report_jobs.submit(report_job(), owner=username)
        economist_text = ""
        report_fields = report_metadata(_PENDING_REPORT_PART)
    else:
        part = await produce_report()
        economist_text = part["economist_analysis"]
        report_fields = report_metadata(part)
        track(int((time.monotonic() - t0) * 1000), part["economist_tokens"],
              part["web_bundle"].has_content())

    shared_metadata = {
        "series_code": main_code,
        "series_codes": result.series,
        "api_name": main_label,
        "category": serie_meta.category,
        "category_label": serie_meta.category_label,
        "source": data_sources.sources_text(result.series),
        "sources": {c: data_sources.source_label(c) for c in result.series},
        "frequency": serie_meta.frequency,
        "n_points": n_points,
        "used_llm": result.used_llm,
        "orchestrator_used_llm": result.used_llm,
        "confidence": result.confidence,
        "llm_explanation": result.explanation,
        "economist_used_llm": report_fields["economist_used_llm"],
        "chart_count": len(chart_dicts),
        "openai_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        "openai_usage": report_fields["openai_usage"],
        "web_sources": report_fields["web_sources"],
        "web_context_used": report_fields["web_context_used"],
        "report_sources": report_fields["report_sources"],
        "report_checks": report_fields["report_checks"],
        "period_note": period_note,
        "date_from": result.date_from,
        "date_to": result.date_to,
        "analysis_type": result.analysis_type,
        "planner_explanation": result.explanation,
        # Traza del planificador por etapas (marco, latencias, periodo resuelto).
        "planner": result.trace or {},
        # Otras lecturas del término (se responde con la principal y se ofrecen estas).
        "alternativas": [
            o for o in (result.reading_alternatives or []) if o["series"][0] not in result.series
        ] or None,
    }
    if deferred:
        shared_metadata["report"] = _deferred_report_info(job)

    for chart in chart_dicts:
        chart["metadata"].update({
            "used_llm": result.used_llm,
            "confidence": result.confidence,
            "llm_explanation": result.explanation,
        })

    return QueryResponse(
        query_text=req.query_text,
        charts=[ChartConfig(**c) for c in chart_dicts],
        economist_analysis=economist_text,
        metadata=shared_metadata,
    )


# Campos del informe mientras se genera en segundo plano (modo diferido).
_PENDING_REPORT_PART = {
    "economist_used_llm": False,
    "economist_tokens": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0},
    "web_bundle": WebContextBundle(),
    "report_sources": [],
    "report_checks": {},
}


def _deferred_report_info(job) -> dict:
    """``metadata.report`` de una respuesta con informe diferido."""
    return {
        "mode": "deferred",
        "status": job.status,
        "query_id": job.query_id,
        "url": f"/query/{job.query_id}/report",
    }


async def _build_overview_response(
    req: NLQueryRequest,
    result: OrchestrationResult,
    t0: float,
    username: str | None = None,
) -> QueryResponse:
    """Panorama macroeconómico: un gráfico por indicador clave + síntesis narrativa."""
    _assert_period_has_data(result.date_from, result.series)
    requested_from, requested_to = result.date_from, result.date_to
    date_from, date_to, period_note = clamp_date_range_with_note(
        result.series,
        result.date_from,
        result.date_to,
        requested_from=requested_from,
        requested_to=requested_to,
    )
    fetched, date_from, date_to, fetch_note = await _fetch_with_fallback(
        result, date_from, date_to
    )
    result.date_from, result.date_to = date_from, date_to
    period_note = _join_notes(result.period_note, period_note, fetch_note)

    raw_by_code = fetched["observations"]
    api_names = fetched["api_names"]
    cat = get_catalog()

    palette = ["#3d8fd4", "#2dd4bf", "#f0a93a", "#a78bfa", "#4ade80", "#38bdf8"]
    chart_dicts: list[dict] = []
    indicators: list[dict] = []

    main_code = main_label = None
    main_unit = main_category = main_freq = ""
    main_n = 0
    order = 1
    overview_seed = plan_seed(req.query_text, *result.series)
    used_chart_types: set[str] = set()

    series_payload: list[tuple[str, object, list[dict], str]] = []

    for i, code in enumerate(result.series):
        meta = cat.get(code)
        if not meta:
            continue
        data = process_series(
            observations=raw_by_code.get(code, []),
            date_from=date_from,
            date_to=date_to,
            analysis_type="evolution",
            value_kind=meta.value_kind,
        )
        valid = [p for p in data if p["value"] is not None]
        if len(valid) < 2:
            continue
        label = api_names.get(code) or meta.name_short
        series_payload.append((code, meta, data, label))

    # Gráfico comparado solo si hay al menos dos series con datos reales. Su tipo
    # sale de los datos: brecha (misma unidad), base 100 o doble eje (unidades o
    # magnitudes distintas) o líneas superpuestas.
    combined_payload = series_payload
    if len(series_payload) >= 2 and any(data_sources.is_external(c) for c, *_r in series_payload):
        # Fuentes con frecuencias distintas: el gráfico conjunto y la relación usan la
        # frecuencia común más baja (los paneles individuales conservan la suya).
        from app.sources.align import align_frequencies

        aligned, metas, align_note = align_frequencies(
            {c: d for c, _m, d, _l in series_payload}, {c: m for c, m, _d, _l in series_payload}
        )
        if align_note:
            combined_payload = [
                (c, metas[c], aligned[c], lbl) for c, _m, _d, lbl in series_payload
                if len([p for p in aligned[c] if p["value"] is not None]) >= 2
            ]
            period_note = _join_notes(period_note, align_note)
    if len(combined_payload) >= 2:
        combined_type = plan_overview_combined(
            [(data, effective_unit(meta), meta.value_kind) for _c, meta, data, _l in combined_payload[:6]]
        )
        combined = build_overview_combined(
            combined_type, combined_payload, palette=palette, date_from=date_from, date_to=date_to
        )
        if combined:
            combined["metadata"]["section_order"] = order
            chart_dicts.append(combined)
            order += 1
        # Vista analítica del primer par (regresión o rezagos); nunca para ciudadanos.
        # Va antes de los paneles individuales: si no caben todos en el límite de
        # vistas, se recortan los últimos paneles (sus series siguen en el gráfico
        # conjunto y en la síntesis), no la relación.
        if len(combined_payload) >= 2:
            pair_rel = relation_from_points(
                combined_payload[0][2], combined_payload[0][1],
                combined_payload[1][2], combined_payload[1][1],
            )
            extra_type = overview_pair_extra(pair_rel, req.audience_level)
            extra = (
                build_overview_pair_chart(extra_type, pair_rel, combined_payload, section_order=order)
                if extra_type else None
            )
            if extra:
                chart_dicts.append(extra)
                order += 1

    for i, (code, meta, data, label) in enumerate(series_payload):
        series_traits = traits_from_points(
            data, frequency=meta.frequency, value_kind=meta.value_kind
        )
        plan = dataclasses.replace(
            plan_overview_view(
                series_traits,
                audience_level=req.audience_level,
                meta=meta,
                seed=plan_seed(overview_seed, code),
                used_types=used_chart_types,
            ),
            title_suffix=label[:40],
            section_order=order,
            section_title=label[:40],
        )
        used_chart_types.add(plan.chart_type)
        built = build_chart_config(
            plan,
            main_code=code,
            serie_meta=meta,
            compare_code=None,
            compare_meta=None,
            raw_by_code=raw_by_code,
            api_names=api_names,
            date_from=date_from,
            date_to=date_to,
        )
        if built:
            built["title"] = f"{label} ({date_from} – {date_to})"
            built["series"][0]["color"] = palette[i % len(palette)]
            built["metadata"]["section_order"] = order
            built["metadata"]["section_title"] = label[:40]
            built["metadata"]["chart_reason"] = "Indicador incluido en la vista comparativa"
            chart_dicts.append(built)
        else:
            chart_dicts.append(
                _single_series_chart_dict(
                    code=code,
                    meta=meta,
                    data=data,
                    label=label,
                    chart_type="line",
                    date_from=date_from,
                    date_to=date_to,
                    color=palette[i % len(palette)],
                    section_order=order,
                    section_title=label[:40],
                    chart_reason="Indicador incluido en la vista comparativa",
                )
            )
        order += 1

        valid = [p for p in data if p["value"] is not None]
        first, last = valid[0], valid[-1]
        category_label = meta.category_label or meta.category
        indicators.append({
            "code": code,
            "label": label,
            "source": data_sources.source_label(code),
            "unit": meta.unit,
            "category": category_label,
            "first": first["value"],
            "last": last["value"],
            "last_date": last["date"],
        })
        if main_code is None:
            main_code, main_label = code, label
            main_unit, main_category, main_freq = meta.unit, category_label, meta.frequency
            main_n = len(valid)

    # Máximo de vistas por respuesta (chart_selector._MAX_VIEWS = 6): con el gráfico
    # conjunto más 6 series se llegaba a 7; se descartan los individuales sobrantes
    # (sus indicadores siguen en la síntesis).
    del chart_dicts[_MAX_VIEWS:]

    min_required = 1 if len(series_payload) == 1 else 2
    if len(chart_dicts) < min_required:
        raise HTTPException(
            status_code=422,
            detail="No fue posible construir el dashboard con las series seleccionadas.",
        )

    humanize_charts(
        chart_dicts,
        level=req.audience_level,
        cat=cat,
        query_text=req.query_text,
    )
    refresh_relation_texts(
        chart_dicts, _relation_label_for(api_names, cat, req.audience_level, req.query_text)
    )
    _tag_sources(chart_dicts)

    for ind in indicators:
        ind["label"] = display_label(
            ind["label"],
            level=req.audience_level,
            meta=cat.get(ind.get("code", "")),
            query_text=req.query_text,
        )

    async def produce_report() -> dict:
        """Contexto web + síntesis del panorama."""
        web_bundle = await fetch_web_context(
            req.query_text,
            analysis_type=result.analysis_type,
            username=username,
            session_id=req.session_id,
            indicator_labels=[ind["label"] for ind in indicators[:6]],
            date_from=date_from,
            date_to=date_to,
        )
        text_, used_llm_, tokens_ = await generate_overview_analysis(
            query_text=req.query_text,
            indicators=indicators,
            date_from=date_from,
            date_to=date_to,
            audience_level=req.audience_level,
            web_context=web_bundle,
        )
        return {"economist_analysis": text_, "economist_used_llm": used_llm_,
                "economist_tokens": tokens_, "web_bundle": web_bundle}

    if main_code:
        main_label = display_label(
            main_label or api_names.get(main_code) or "",
            level=req.audience_level,
            meta=cat.get(main_code),
            query_text=req.query_text,
        )

    def track(execution_ms: int, economist_tokens: dict, web_used: bool) -> None:
        spawn(
            register_query(
                series_codes=result.series,
                series_names=[ind["label"] for ind in indicators],
                date_from=date_from,
                date_to=date_to,
                analysis_type="overview",
                chart_type="line",
                query_text=req.query_text,
                session_id=req.session_id,
                execution_ms=execution_ms,
                username=username,
                success=True,
                rag_used=bool(getattr(result, "rag_used", False)),
                web_context_used=web_used,
                chart_count=len(chart_dicts),
                tokens_total=economist_tokens.get("total_tokens", 0),
                estimated_cost_usd=estimate_total_cost(
                    prompt_tokens=economist_tokens.get("prompt_tokens", 0),
                    completion_tokens=economist_tokens.get("completion_tokens", 0),
                ),
            )
        )

    def report_metadata(part: dict) -> dict:
        economist_tokens = part["economist_tokens"]
        return {
            "economist_used_llm": part["economist_used_llm"],
            "openai_usage": {
                "economist": economist_tokens,
                "total_tokens": economist_tokens.get("total_tokens", 0),
                "total_calls": economist_tokens.get("calls", 0),
            },
            "web_sources": part["web_bundle"].to_source_dicts(),
            "web_context_used": part["web_bundle"].has_content(),
        }

    deferred = req.report_mode == "deferred"
    if deferred:
        execution_ms = int((time.monotonic() - t0) * 1000)

        async def report_job() -> dict:
            part = None
            try:
                part = await produce_report()
                return {"economist_analysis": part["economist_analysis"],
                        "metadata": report_metadata(part)}
            finally:
                track(
                    execution_ms,
                    part["economist_tokens"] if part else {},
                    part["web_bundle"].has_content() if part else False,
                )

        job = report_jobs.submit(report_job(), owner=username)
        economist_text = ""
        report_fields = report_metadata(_PENDING_REPORT_PART)
    else:
        part = await produce_report()
        economist_text = part["economist_analysis"]
        report_fields = report_metadata(part)
        track(int((time.monotonic() - t0) * 1000), part["economist_tokens"],
              part["web_bundle"].has_content())

    shared_metadata = {
        "series_code": main_code,
        "series_codes": result.series,
        "api_name": main_label,
        "category": main_category,
        "category_label": main_category,
        "source": data_sources.sources_text(result.series),
        "sources": {c: data_sources.source_label(c) for c in result.series},
        "frequency": main_freq,
        "n_points": main_n,
        "used_llm": result.used_llm,
        "orchestrator_used_llm": result.used_llm,
        "confidence": result.confidence,
        "llm_explanation": result.explanation,
        "economist_used_llm": report_fields["economist_used_llm"],
        "chart_count": len(chart_dicts),
        "openai_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        "openai_usage": report_fields["openai_usage"],
        "overview": True,
        "web_sources": report_fields["web_sources"],
        "web_context_used": report_fields["web_context_used"],
        "period_note": period_note,
        "date_from": result.date_from,
        "date_to": result.date_to,
        "analysis_type": result.analysis_type,
        "planner_explanation": result.explanation,
        # Traza del planificador por etapas (marco, latencias, periodo resuelto).
        "planner": result.trace or {},
    }
    if deferred:
        shared_metadata["report"] = _deferred_report_info(job)

    return QueryResponse(
        query_text=req.query_text,
        charts=[ChartConfig(**c) for c in chart_dicts],
        economist_analysis=economist_text,
        metadata=shared_metadata,
    )


_TRAILING_PARENS = re.compile(r"\s*\([^()]*\)\s*$")


def _popular_card_name(meta) -> str:
    """«Grupo: serie» del catálogo sin la unidad entre paréntesis (p. ej. «Producción de
    productos mineros según departamentos: Cobre - Arequipa»)."""
    group = _TRAILING_PARENS.sub("", (meta.group or "").strip())
    short = _TRAILING_PARENS.sub("", (meta.name_short or "").strip())
    if group and short and short.lower() not in group.lower():
        return f"{group}: {short}"
    return short or group or meta.name


@app.get("/popular")
async def popular_series(limit: int = Query(8, ge=1, le=20)):
    """
    TOP series más consultadas con sparkline de los últimos 12 meses.
    """
    top = await get_top_series(limit=limit)
    cat = get_catalog()
    # Sparklines en paralelo (BCRPData acota la concurrencia y guarda las respuestas).
    sparklines = await asyncio.gather(
        *(_get_sparkline(item["series_code"], months=12) for item in top)
    )

    results = []
    for item, sparkline in zip(top, sparklines):
        code = item["series_code"]
        meta = cat.get(code)
        # Nombre, categoría y unidad desde el catálogo vigente: lo guardado en
        # series_popularity es la etiqueta del momento de la consulta (versiones
        # anteriores llamaban «cotización del cobre» a series de producción regional).
        if meta:
            name, category, unit = _popular_card_name(meta), meta.category_label, meta.unit
        else:
            name, category, unit = item["series_name"], item.get("category", ""), item.get("unit", "")

        results.append({
            "series_code": code,
            "series_name": name,
            "category": category,
            "unit": unit,
            "query_count": item["query_count"],
            "sparkline": sparkline,
            "avg_rating": item.get("avg_rating"),
            "rating_count": item.get("rating_count", 0),
            "last_queried_at": item.get("last_queried_at"),
        })

    return results


@app.get("/series/{code}/preview")
async def series_preview(
    code: str,
    months: int = Query(12, ge=1, le=60),
):
    """Últimos N meses de una serie para sparklines."""
    code = code.strip().upper()
    cat = get_catalog()
    if not cat.get(code):
        raise HTTPException(status_code=404, detail="No encontramos ese indicador.")

    data = await _get_sparkline(code, months=months)
    return {"series_code": code, "data": data}



@app.get("/series/categories")
def list_categories():
    return get_catalog().list_categories()


@app.get("/series")
def list_series(
    featured: bool = Query(False),
    q: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    frequency: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    """Endpoint v1 mantenido para compatibilidad."""
    cat = get_catalog()
    if featured and not q and not category:
        items = cat.list_featured()
    else:
        items = cat.search(query=q or "", category=category, frequency=frequency, limit=limit)
    return [m.to_api_dict() for m in items]


@app.get("/series/{code}")
def get_series_detail(code: str):
    meta = get_catalog().get(code)
    if not meta:
        raise HTTPException(status_code=404, detail="No encontramos ese indicador.")
    return meta.to_api_dict()


@app.post("/visualize", response_model=ChartConfig)
def generate_visualization_v1(req: LegacyQueryRequest):
    """Endpoint v1 mantenido para compatibilidad con clientes existentes."""
    cat = get_catalog()
    serie_meta = cat.get(req.series_code)
    if not serie_meta:
        raise HTTPException(
            status_code=404,
            detail="No encontramos ese indicador.",
        )

    if req.series_code == req.compare_series_code:
        raise HTTPException(status_code=400, detail="Las dos series deben ser distintas.")

    if req.analysis_type == "comparison" and not req.compare_series_code:
        raise HTTPException(
            status_code=400, detail="Comparación requiere una segunda serie."
        )

    compare_meta = None
    if req.compare_series_code:
        compare_meta = cat.get(req.compare_series_code)
        if not compare_meta:
            raise HTTPException(status_code=404, detail="Serie de comparación no encontrada.")

    codes = [req.series_code]
    if req.compare_series_code:
        codes.append(req.compare_series_code)

    _assert_period_has_data(req.date_from)
    date_from, date_to = clamp_date_range(codes, req.date_from, req.date_to)

    try:
        fetched = fetch_series(codes, date_from, date_to)
    except BcrpApiError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    raw_by_code = fetched["observations"]
    api_names = fetched["api_names"]

    main_data = process_series(
        observations=raw_by_code[req.series_code],
        date_from=date_from,
        date_to=date_to,
        analysis_type=req.analysis_type,
        value_kind=serie_meta.value_kind,
    )
    if not main_data:
        raise HTTPException(status_code=404, detail="No hay datos en el rango solicitado.")

    compare_data = None
    if req.compare_series_code and compare_meta:
        compare_data = process_series(
            observations=raw_by_code[req.compare_series_code],
            date_from=date_from,
            date_to=date_to,
            analysis_type=req.analysis_type,
            value_kind=compare_meta.value_kind,
        )

    has_comparison = bool(compare_data and len(compare_data) > 0)
    n_points = len([p for p in main_data if p["value"] is not None]) or len(main_data)
    chart_type = req.chart_override or select_chart_type(req.analysis_type, has_comparison, n_points)

    colors = ["#3d8fd4", "#e57373", "#66bb6a", "#ffb74d"]
    main_label = api_names.get(req.series_code) or serie_meta.name_short
    plotly_series = [
        {
            "name": main_label,
            "dates": [p["date"] for p in main_data],
            "values": [p["value"] for p in main_data],
            "color": colors[0],
        }
    ]
    if compare_data and compare_meta and req.compare_series_code:
        compare_label = api_names.get(req.compare_series_code) or compare_meta.name_short
        plotly_series.append({
            "name": compare_label,
            "dates": [p["date"] for p in compare_data],
            "values": [p["value"] for p in compare_data],
            "color": colors[1],
        })

    description = _generate_description(
        label=main_label, unit=serie_meta.unit, data=main_data,
        analysis_type=req.analysis_type, date_from=date_from,
        date_to=date_to, value_kind=serie_meta.value_kind,
    )
    title = _build_title(
        analysis_type=req.analysis_type, main_label=main_label,
        compare_label=(
            api_names.get(req.compare_series_code) or compare_meta.name_short
            if req.compare_series_code and compare_meta else None
        ),
        date_from=date_from, date_to=date_to,
    )

    return ChartConfig(
        chart_type=chart_type, title=title,
        x_label="Período", y_label=main_label,
        unit=serie_meta.unit, series=plotly_series,
        description=description,
        metadata={
            "series_code": req.series_code,
            "api_name": api_names.get(req.series_code, serie_meta.name),
            "category": serie_meta.category,
            "category_label": serie_meta.category_label,
            "source": BC_RP_SOURCE,
            "frequency": serie_meta.frequency,
            "n_points": len(main_data),
            "chart_reason": _chart_reason(req.analysis_type, has_comparison, n_points, chart_type),
        },
    )


@app.post("/report", response_model=QueryResponse)
async def generate_report(req: LegacyQueryRequest):
    """Consulta estructurada → múltiples gráficos contextualizados (v2)."""
    t0 = time.monotonic()
    cat = get_catalog()
    serie_meta = cat.get(req.series_code)
    if not serie_meta:
        raise HTTPException(
            status_code=404,
            detail="No encontramos ese indicador.",
        )

    if req.series_code == req.compare_series_code:
        raise HTTPException(status_code=400, detail="Las dos series deben ser distintas.")

    if req.analysis_type == "comparison" and not req.compare_series_code:
        raise HTTPException(status_code=400, detail="Comparación requiere una segunda serie.")

    codes = [req.series_code]
    if req.compare_series_code:
        compare_meta = cat.get(req.compare_series_code)
        if not compare_meta:
            raise HTTPException(status_code=404, detail="Serie de comparación no encontrada.")
        codes.append(req.compare_series_code)

    main_label = serie_meta.name_short or serie_meta.name
    rag_query = " ".join(
        p
        for p in (
            main_label,
            serie_meta.category_label or serie_meta.category,
            serie_meta.group,
            req.analysis_type,
        )
        if p
    )
    query_text = f"{main_label} ({req.date_from} – {req.date_to})"

    result = OrchestrationResult(
        series=codes,
        date_from=req.date_from,
        date_to=req.date_to,
        analysis_type=req.analysis_type,
        confidence=1.0,
        explanation="Consulta estructurada desde el panel de indicador y período.",
        used_llm=False,
    )

    nl_req = NLQueryRequest(
        query_text=query_text,
        session_id="structured",
        audience_level=req.audience_level,
    )
    from app.nlq.rag_enrichment import enrich_query_with_rag
    result = await enrich_query_with_rag(
        rag_query,
        result,
        session_id="structured",
        series_codes=codes,
    )
    return await _build_query_response(nl_req, result, t0)



def _generate_description(
    label: str,
    unit: str,
    data: list[dict],
    analysis_type: str,
    date_from: str,
    date_to: str,
    value_kind: str,
    llm_explanation: str = "",
    source: str = BC_RP_SOURCE,
) -> str:
    valid = [p for p in data if p["value"] is not None]
    if not valid:
        return "No se encontraron datos válidos en el período seleccionado."

    values = [p["value"] for p in valid]
    first, last = valid[0], valid[-1]
    mn, mx = min(values), max(values)
    avg = sum(values) / len(values)

    if analysis_type == "evolution":
        change = last["value"] - first["value"]
        # Si inicio y fin coinciden a 2 decimales, "disminuyó de 2.45 a 2.45" no tiene sentido.
        if f"{first['value']:.2f}" == f"{last['value']:.2f}":
            trend = f"se mantuvo en {last['value']:.2f} {unit}"
        else:
            direction = "incrementó" if change > 0 else "disminuyó"
            trend = f"{direction} de {first['value']:.2f} a {last['value']:.2f} {unit}"
        base = (
            f"Entre {date_from} y {date_to}, {label} {trend} "
            f"(variación de {change:+.2f}). "
            f"Máximo {mx:.2f}, mínimo {mn:.2f}, promedio {avg:.2f}. "
            f"Fuente: {source}."
        )
    elif analysis_type == "variation":
        if value_kind in ("monthly_pct", "annual_pct", "cumulative_pct"):
            intro = f"{label} expresa variación en % según los metadatos de la fuente."
        else:
            intro = f"Variación calculada desde niveles de {label}."
        positive = sum(1 for v in values if v > 0)
        base = (
            f"{intro} Entre {date_from} y {date_to}: "
            f"{positive} de {len(values)} períodos con variación positiva; "
            f"máxima {mx:+.2f}%, mínima {mn:+.2f}%. Fuente: {source}."
        )
    elif analysis_type == "point":
        base = (
            f"Último valor disponible de {label}: {last['value']:.2f} {unit} "
            f"({last['date']}). Fuente: {source}."
        )
    else:
        base = (
            f"{label}: promedio {avg:.2f} {unit} en {date_from}–{date_to}. "
            f"Fuente: {source}."
        )

    return base


def _build_title(
    analysis_type: str,
    main_label: str,
    compare_label: Optional[str],
    date_from: str,
    date_to: str,
) -> str:
    labels = {
        "evolution": "Evolución",
        "variation": "Variación",
        "comparison": "Comparación",
        "point": "Valor puntual",
    }
    prefix = labels.get(analysis_type, "Serie")
    base = f"{prefix}: {main_label}"
    if compare_label:
        base += f" vs {compare_label}"
    return f"{base} ({date_from} – {date_to})"


def _chart_reason(
    analysis_type: str, has_comparison: bool, n_points: int, chart_type: str
) -> str:
    reasons = {
        ("point", False): "Valor del último período disponible",
        ("variation", False): "Variación respecto al período anterior",
        ("variation", True): "Variación de dos indicadores en barras agrupadas",
        ("comparison", True): (
            "Relación entre indicadores (≥24 observaciones)" if chart_type == "scatter"
            else "Comparación período a período"
        ),
        ("evolution", False): "Evolución en el tiempo",
        ("evolution", True): "Evolución de dos indicadores en el tiempo",
    }
    return reasons.get((analysis_type, has_comparison), "Evolución histórica")
