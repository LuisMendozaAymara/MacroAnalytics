"""Regresiones del segundo lote de la evaluación de la tesis (resiliencia, dominio, aclaración).

No se llama a OpenAI ni a la BD: el proveedor caído se simula con un transporte httpx
que lanza ``ConnectError`` (equivalente a ``OPENAI_BASE_URL`` apuntando a un puerto cerrado).
"""

import asyncio
import time

import httpx
import pytest
from openai import APIConnectionError

import main  # noqa: F401  (carga .env y el catálogo como en producción)
from app.nlq import llm_orchestrator as orch


def _connection_error() -> APIConnectionError:
    return APIConnectionError(request=httpx.Request("POST", "https://api.openai.com/v1/embeddings"))


@pytest.fixture
def proveedor_caido(monkeypatch):
    """Clave presente pero el proveedor no responde (red caída)."""
    intentos: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        intentos.append(str(request.url))
        raise httpx.ConnectError("Connection refused", request=request)

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-simulado")
    monkeypatch.setattr(orch.httpx, "AsyncHTTPTransport", lambda: httpx.MockTransport(handler))
    orch._build_openai_client.cache_clear()
    orch.reset_openai_circuit()
    # RAG "configurado" (BD presente) para recorrer la misma ruta que en producción.
    import app.analysis.rag as rag
    monkeypatch.setattr(rag, "is_rag_available", lambda: orch.is_openai_available())
    yield intentos
    orch._build_openai_client.cache_clear()
    orch.reset_openai_circuit()


def test_fix1_planificador_degrada_a_reglas_si_proveedor_cae(proveedor_caido):
    from app.catalog.metadata_catalog import get_catalog

    get_catalog()  # la carga inicial del catálogo no forma parte de la latencia medida
    t0 = time.monotonic()
    result = asyncio.run(orch.plan_query("Evolución del PBI mensual desde 2019 hasta 2024"))
    elapsed = time.monotonic() - t0

    assert isinstance(result, orch.OrchestrationResult)
    assert result.series
    assert result.used_llm is False
    # El cortocircuito evita reintentos: una sola petición llega a la red y el resto
    # de llamadas (planificador, embeddings) cae al modo local sin esperar. El tiempo
    # restante es la búsqueda textual en el catálogo (CPU), no esperas de red.
    assert len(proveedor_caido) == 1
    assert elapsed < 15
    assert orch.openai_circuit_open()
    assert not orch.is_openai_available()


def test_fix1_plan_with_rag_captura_error_de_embeddings(monkeypatch):
    import app.analysis.rag as rag

    async def falla(*a, **k):
        raise _connection_error()

    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag, "series_candidates_for_query", falla)
    assert asyncio.run(orch._plan_with_rag("tipo de cambio 2023")) is None


def test_fix1_plan_query_sobrevive_aunque_todo_lo_semantico_falle(monkeypatch):
    """Aun sin cortocircuito (enfriamiento 0), el error del proveedor no llega al usuario."""
    import app.analysis.rag as rag

    async def falla(*a, **k):
        raise _connection_error()

    monkeypatch.setattr(orch, "_OPENAI_COOLDOWN_S", 0)
    monkeypatch.setattr(orch, "is_openai_available", lambda: False)
    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag, "series_candidates_for_query", falla)
    monkeypatch.setattr(orch, "_plan_fallback", falla)
    result = asyncio.run(orch.plan_query("tipo de canbio del dolar 2023"))
    assert result.series and result.used_llm is False


def test_fix1_ask_devuelve_respuesta_local_si_proveedor_cae(monkeypatch):
    import app.analysis.rag as rag
    from app.analysis.assistant import answer_question

    async def falla(*a, **k):
        raise _connection_error()

    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag, "retrieve", falla)
    out = asyncio.run(answer_question("¿Qué es la inflación subyacente?"))
    assert out["used_llm"] is False
    assert out["answer"]


def test_fix1_cliente_openai_con_reintentos_y_timeout_acotados(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-simulado")
    orch._build_openai_client.cache_clear()
    orch.reset_openai_circuit()
    try:
        client = orch.get_openai_client()
        assert client.max_retries <= 1
        assert client.timeout.read <= 15 and client.timeout.connect <= 5
    finally:
        orch._build_openai_client.cache_clear()


# ---------------------------------------------------------------------------
# Fix 2: consultas fuera de dominio
# ---------------------------------------------------------------------------
# Textos de ejemplo propios (no del golden set test); la calibración usa solo dev.

def test_fix2_guardia_reglas_rechaza_temas_fuera_de_alcance():
    from app.nlq.domain_guard import pre_planning_refusal

    for q in (
        "¿A cuánto está el ethereum?",
        "¿Qué acciones me conviene comprar este año?",
        "Traduce 'gracias' al francés",
    ):
        r = pre_planning_refusal(q, llm_available=True)
        assert r is not None, q
        assert "BCRP" in r.message or "MacroAnalytics" in r.message


def test_fix2_guardia_no_rechaza_consultas_economicas():
    from app.nlq.domain_guard import assess_domain, pre_planning_refusal

    for q in (
        "inflasion en lima 2022",           # typo
        "¿Cómo va la economía?",
        "exportaciones de café",
        "precio del oro",
        "¿Cómo vamos con los precios?",
        "crédito hipotecario en Arequipa",
        "¿Por qué no hay datos de este mes?",
    ):
        assert pre_planning_refusal(q, llm_available=False) is None, q
    assert assess_domain("inflasion 2024").strong_vocab
    assert not assess_domain("¿Qué es lo más importante del fútbol?").any_vocab


def test_fix2_sin_llm_y_sin_vocabulario_se_rechaza():
    from app.nlq.domain_guard import pre_planning_refusal

    assert pre_planning_refusal("¿Quién ganó el mundial de 2014?", llm_available=False)
    # Con LLM decide el planificador (no se rechaza por reglas).
    assert pre_planning_refusal("¿Quién ganó el mundial de 2014?", llm_available=True) is None


def test_fix2_juicio_del_planificador_y_distancia_rag():
    from app.nlq.domain_guard import OOD_RAG_DISTANCE, post_planning_refusal

    q = "¿Quién ganó el mundial de 2014?"
    assert post_planning_refusal(q, planner_says_ood=True, rag_distance=0.3)
    assert post_planning_refusal(q, planner_says_ood=False, rag_distance=OOD_RAG_DISTANCE + 0.1)
    # Vocabulario débil («datos») y una serie cercana: la negativa del LLM no basta.
    q2 = "¿Por qué no hay datos de este mes?"
    assert post_planning_refusal(q2, planner_says_ood=True, rag_distance=OOD_RAG_DISTANCE - 0.05) is None
    assert post_planning_refusal(q2, planner_says_ood=True, rag_distance=None)
    # Vocabulario fuerte: nunca se rechaza tras planificar.
    assert post_planning_refusal("tipo de cambio 2020", planner_says_ood=True, rag_distance=0.9) is None


def test_fix2_planificador_llm_fuera_de_dominio(monkeypatch):
    """El LLM responde action=fuera_de_dominio → plan_query devuelve OutOfDomain."""

    async def fake_json(client, model, messages, **k):
        return {"action": "fuera_de_dominio", "interpretation": "No es economía.", "series": []}, {
            "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}

    async def fake_candidates(query, limit=35):
        return []

    import app.nlq.query_planner as qp
    monkeypatch.setattr(orch, "is_openai_available", lambda: True)
    monkeypatch.setattr(orch, "get_openai_client", lambda: object())
    monkeypatch.setattr(orch, "_request_orchestration_json", fake_json)
    monkeypatch.setattr(qp, "gather_planner_candidates", fake_candidates)
    res = asyncio.run(orch.plan_query("¿Quién ganó el mundial de 2014?"))
    assert isinstance(res, orch.OutOfDomain)


def test_fix2_endpoint_devuelve_kind_out_of_domain(monkeypatch):
    async def noop(**k):
        return None

    monkeypatch.setattr(main, "log_event", noop)
    monkeypatch.setattr(orch, "is_openai_available", lambda: False)
    req = main.NLQueryRequest(query_text="Traduce 'gracias' al francés")
    payload = asyncio.run(main.nl_query(req, username="test"))
    assert payload["kind"] == "out_of_domain"
    assert payload["detail"] == payload["message"]
    assert "fuera del alcance" in payload["message"] or "BCRP" in payload["message"]
    assert payload["suggestions"]


# ---------------------------------------------------------------------------
# Fix 3: aclaración de consultas ambiguas
# ---------------------------------------------------------------------------

def test_fix3_filtro_de_termino_generico():
    from app.nlq.clarification_policy import is_generic_short_query

    assert is_generic_short_query("tasas de interés")
    for q in (
        "dólar",                                   # lectura dominante (tipo de cambio)
        "inflación",                               # indicador canónico
        "tasas de interés en 2023",                # periodo explícito
        "tasas de interés de los últimos 3 años",  # periodo relativo
        "depósitos en Arequipa",                   # departamento
        "compara oro y zinc",                      # comparación
        "evolución mensual de la producción minera nacional de oro en kilos",  # larga
    ):
        assert not is_generic_short_query(q), q


_OPCIONES = [
    {"id": "ref", "label": "Tasa de referencia del BCRP", "series": ["PD04722MM"],
     "date_from": "2020-01", "date_to": "2024-12", "analysis_type": "evolution"},
    {"id": "activa", "label": "Tasa activa (préstamos)", "series": ["PN07807NM"],
     "date_from": "2020-01", "date_to": "2024-12", "analysis_type": "evolution"},
    {"id": "interbancaria", "label": "Tasa interbancaria", "series": ["PD04692MD"],
     "date_from": "2020-01", "date_to": "2024-12", "analysis_type": "evolution"},
]


def _planner_clarify():
    return {"action": "clarify", "confidence": 0.5,
            "interpretation": "Hay varias tasas de interés.",
            "clarification_question": "¿Qué tasa te interesa?", "options": _OPCIONES}


def test_fix3_parse_devuelve_aclaracion_solo_si_es_generica():
    tok = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0}
    out = orch._parse_planner_response(_planner_clarify(), "tasas de interés", tok)
    assert isinstance(out, orch.ClarificationNeeded) and out.ask_user
    assert [o.id for o in out.options] == ["ref", "activa", "interbancaria"]
    assert out.context["options"][0]["series"] == ["PD04722MM"]
    # Con periodo explícito hay suficiente contexto: se ejecuta como antes.
    out2 = orch._parse_planner_response(_planner_clarify(), "tasas de interés en 2023", tok)
    assert isinstance(out2, orch.OrchestrationResult)


def test_fix3_endpoint_pregunta_y_luego_ejecuta_la_opcion_elegida(monkeypatch):
    import app.nlq.query_planner as qp
    import app.nlq.rag_enrichment as rag_enrichment

    async def fake_json(client, model, messages, **k):
        return _planner_clarify(), {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}

    async def fake_candidates(query, limit=35):
        return []

    async def identity(query, result, **k):
        return result

    elegidos = []

    class _Resp:
        def model_dump(self):
            return {"charts": []}

    async def fake_build(req, result, t0, username=None):
        elegidos.append(list(result.series))
        return _Resp()

    monkeypatch.setattr(orch, "is_openai_available", lambda: True)
    monkeypatch.setattr(orch, "get_openai_client", lambda: object())
    monkeypatch.setattr(orch, "_request_orchestration_json", fake_json)
    monkeypatch.setattr(qp, "gather_planner_candidates", fake_candidates)
    monkeypatch.setattr(rag_enrichment, "enrich_query_with_rag", identity)
    monkeypatch.setattr(main, "_build_query_response", fake_build)

    payload = asyncio.run(main.nl_query(
        main.NLQueryRequest(query_text="tasas de interés"), username="test"))
    assert payload["kind"] == "clarification"
    assert len(payload["options"]) == 3
    assert payload["options"][1]["series_codes"] == ["PN07807NM"]
    assert elegidos == []  # no se auto-ejecutó

    payload2 = asyncio.run(main.nl_query(main.NLQueryRequest(
        query_text=payload["original_query"],
        clarification_answer="activa",
        clarification_context=payload["context"],
    ), username="test"))
    assert payload2["kind"] == "result"
    assert elegidos == [["PN07807NM"]]


# ---------------------------------------------------------------------------
# Fix 4: tiempos reales en la traza RAG del pipeline
# ---------------------------------------------------------------------------

def test_fix4_traza_reutiliza_tiempos_del_planificador(monkeypatch):
    import app.admin.rag_log as rag_log
    import app.analysis.rag as rag
    from app.nlq.rag_enrichment import enrich_query_with_rag

    guardados = []

    async def fake_save(**k):
        guardados.append(k)

    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag_log, "save_rag_log", fake_save)
    doc = {"doc_type": "series", "ref_id": "PN01273PM", "title": "IPC", "content": "x",
           "category": "precios", "distance": 0.2, "similarity": 0.8}
    res = orch.OrchestrationResult(["PN01273PM"], "2023-01", "2023-12", "evolution", 0.9, "x",
                                   rag_docs=[doc], rag_metrics={"embed_ms": 140, "search_ms": 35})
    asyncio.run(enrich_query_with_rag("inflación 2023", res))
    assert guardados[0]["embed_ms"] == 140 and guardados[0]["search_ms"] == 35
