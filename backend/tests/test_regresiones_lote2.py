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
