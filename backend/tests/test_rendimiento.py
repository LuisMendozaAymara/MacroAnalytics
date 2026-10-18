"""Pruebas de las optimizaciones de rendimiento (rama mejora-rendimiento).

- Pool de la BD: clasificación de errores de conexión, reintento de lecturas y descarte de
  conexiones creadas en otro bucle de eventos o caídas tras un periodo inactivo.
- BCRPData: caché en memoria con caducidad, copias independientes y concurrencia acotada.
- Caché de marcos del LLM por texto normalizado.
- Informe diferido: contrato de ``POST /query`` con ``report_mode="deferred"`` y de
  ``GET /query/{query_id}/report`` (mismo informe que en modo síncrono).
"""

import asyncio
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import exc as sa_exc

import main
from app.analysis import report_jobs
from app.bcrp import bcrp_client
from app.core import db as dbmod
from app.nlq import frame as frame_mod
from app.nlq import llm_orchestrator as orch
from app.nlq.llm_orchestrator import OrchestrationResult
from tests import llm_falso


# ---------------------------------------------------------------------------
# Pool de conexiones
# ---------------------------------------------------------------------------

def test_errores_de_conexion_se_reconocen():
    caida = sa_exc.DBAPIError("SELECT 1", {}, Exception("x"), connection_invalidated=True)
    assert dbmod.is_disconnect_error(caida)
    assert dbmod.is_disconnect_error(sa_exc.DisconnectionError("x"))
    assert dbmod.is_disconnect_error(ConnectionResetError("reset"))
    assert dbmod.is_disconnect_error(sa_exc.InterfaceError("q", {}, Exception("connection is closed")))
    assert dbmod.is_disconnect_error(Exception('prepared statement "__asyncpg_x__" does not exist'))
    assert not dbmod.is_disconnect_error(sa_exc.ProgrammingError("q", {}, Exception("syntax error")))
    assert not dbmod.is_disconnect_error(ValueError("dato inválido"))


def _sesiones_falsas(monkeypatch):
    abiertas: list[int] = []

    @asynccontextmanager
    async def get_session():
        abiertas.append(len(abiertas) + 1)
        yield SimpleNamespace(n=len(abiertas))

    monkeypatch.setattr(dbmod, "get_session", get_session)
    return abiertas


def test_run_with_retry_repite_con_otra_conexion_si_se_cayo(monkeypatch):
    abiertas = _sesiones_falsas(monkeypatch)

    async def trabajo(session):
        if session.n == 1:
            raise sa_exc.DBAPIError("SELECT", {}, Exception("connection was closed"), connection_invalidated=True)
        return f"ok en sesión {session.n}"

    assert asyncio.run(dbmod.run_with_retry(trabajo)) == "ok en sesión 2"
    assert abiertas == [1, 2]


def test_run_with_retry_no_repite_errores_que_no_son_de_conexion(monkeypatch):
    abiertas = _sesiones_falsas(monkeypatch)

    async def trabajo(session):
        raise sa_exc.ProgrammingError("SELECT", {}, Exception("column does not exist"))

    with pytest.raises(sa_exc.ProgrammingError):
        asyncio.run(dbmod.run_with_retry(trabajo))
    assert abiertas == [1]


def test_run_with_retry_se_rinde_tras_los_intentos(monkeypatch):
    abiertas = _sesiones_falsas(monkeypatch)

    async def trabajo(session):
        raise ConnectionResetError("reset")

    with pytest.raises(ConnectionResetError):
        asyncio.run(dbmod.run_with_retry(trabajo, attempts=3))
    assert abiertas == [1, 2, 3]


def test_checkout_descarta_conexion_de_otro_bucle():
    registro = SimpleNamespace(info={"loop_id": -1})

    async def prestar():
        dbmod._on_checkout(object(), registro, None)

    with pytest.raises(sa_exc.DisconnectionError):
        asyncio.run(prestar())


def test_checkout_valida_conexion_inactiva_con_ping(monkeypatch):
    monkeypatch.setattr(dbmod, "_PRE_PING_MODE", "idle")
    monkeypatch.setattr(dbmod, "_PING_IDLE_S", 30.0)
    pings: list[str] = []

    def conexion(falla: bool):
        def await_(coro):
            pings.append(coro)
            if falla:
                raise ConnectionResetError("cerrada por el pooler")
        return SimpleNamespace(driver_connection=SimpleNamespace(execute=lambda sql: sql), await_=await_)

    async def prestar(con, inactiva_s: float):
        registro = SimpleNamespace(info={"loop_id": id(asyncio.get_running_loop()),
                                         "checkin_at": time.monotonic() - inactiva_s})
        dbmod._on_checkout(con, registro, None)

    asyncio.run(prestar(conexion(falla=False), inactiva_s=5))   # recién usada: sin ping
    assert pings == []
    asyncio.run(prestar(conexion(falla=False), inactiva_s=120))  # inactiva y viva: ping de 1 ida y vuelta
    assert pings == [";"]
    with pytest.raises(sa_exc.DisconnectionError):
        asyncio.run(prestar(conexion(falla=True), inactiva_s=120))


def test_engine_usa_pool_reutilizable_con_el_pooler_de_transacciones():
    from urllib.parse import urlsplit

    from sqlalchemy.pool import NullPool

    parts = urlsplit("postgresql+asyncpg://u:p@aws-0-x.pooler.supabase.com:6543/postgres")
    kw = dbmod._engine_kwargs(parts)
    assert kw.get("poolclass") is not NullPool
    assert kw["pool_size"] >= 1 and kw["pool_recycle"] > 0
    ca = kw["connect_args"]
    assert ca["statement_cache_size"] == 0 and ca["prepared_statement_cache_size"] == 0
    a, b = ca["prepared_statement_name_func"](), ca["prepared_statement_name_func"]()
    assert a != b and a.startswith("__asyncpg_")


# ---------------------------------------------------------------------------
# BCRPData: caché y concurrencia
# ---------------------------------------------------------------------------

def _mock_bcrp(monkeypatch, handler):
    transport = httpx.MockTransport(handler)
    real_async = httpx.AsyncClient
    monkeypatch.setattr(bcrp_client.httpx, "AsyncClient",
                        lambda **kw: real_async(transport=transport, **kw))


def _respuesta(code: str, valor: str = "3.5") -> httpx.Response:
    return httpx.Response(200, json={
        "config": {"series": [{"name": f"Serie {code}"}]},
        "periods": [{"name": "Ene.2024", "values": [valor]}, {"name": "Feb.2024", "values": [valor]}],
    })


def test_bcrp_cache_evita_repetir_la_misma_peticion(monkeypatch):
    urls: list[str] = []

    def handler(request):
        urls.append(str(request.url))
        return _respuesta(request.url.path.split("/api/")[1].split("/")[0])

    _mock_bcrp(monkeypatch, handler)
    a = asyncio.run(bcrp_client.fetch_series_async(["PN01207PM", "PN01273PM"], "2024-01", "2024-02"))
    b = asyncio.run(bcrp_client.fetch_series_async(["PN01273PM"], "2024-01", "2024-02"))
    assert len(urls) == 2  # la segunda consulta sale entera de la caché
    assert b["observations"]["PN01273PM"] == a["observations"]["PN01273PM"]
    assert b["api_names"]["PN01273PM"] == "Serie PN01273PM"
    # Otro periodo es otra clave: sí se pide.
    asyncio.run(bcrp_client.fetch_series_async(["PN01273PM"], "2023-01", "2023-12"))
    assert len(urls) == 3
    assert bcrp_client.cache_stats()["aciertos"] == 1


def test_bcrp_cache_entrega_copias_independientes(monkeypatch):
    _mock_bcrp(monkeypatch, lambda request: _respuesta("PN01207PM"))
    a = asyncio.run(bcrp_client.fetch_series_async(["PN01207PM"], "2024-01", "2024-02"))
    a["observations"]["PN01207PM"][0]["value"] = -999.0
    a["observations"]["PN01207PM"].clear()
    b = asyncio.run(bcrp_client.fetch_series_async(["PN01207PM"], "2024-01", "2024-02"))
    assert [p["value"] for p in b["observations"]["PN01207PM"]] == [3.5, 3.5]


def test_bcrp_cache_caduca(monkeypatch):
    llamadas: list[int] = []

    def handler(request):
        llamadas.append(1)
        return _respuesta("PN01207PM")

    _mock_bcrp(monkeypatch, handler)
    monkeypatch.setattr(bcrp_client, "_CACHE_TTL_S", 0.05)
    asyncio.run(bcrp_client.fetch_series_async(["PN01207PM"], "2024-01", "2024-02"))
    time.sleep(0.1)
    asyncio.run(bcrp_client.fetch_series_async(["PN01207PM"], "2024-01", "2024-02"))
    assert len(llamadas) == 2


def test_bcrp_no_guarda_errores_de_red_pero_si_sin_datos(monkeypatch):
    estado = {"n": 0}

    def handler(request):
        estado["n"] += 1
        if "PN00001MM" in request.url.path:
            return httpx.Response(503)
        return httpx.Response(200, json={"config": {}, "periods": []})

    _mock_bcrp(monkeypatch, handler)
    for _ in range(2):
        with pytest.raises(bcrp_client.BcrpApiError):
            asyncio.run(bcrp_client.fetch_series_async(["PN00001MM"], "2024-01", "2024-02"))
    assert estado["n"] == 2  # el 503 no se guarda: se reintenta
    for _ in range(2):
        with pytest.raises(bcrp_client.BcrpNoDataError):
            asyncio.run(bcrp_client.fetch_series_async(["PN00002MM"], "2024-01", "2024-02"))
    assert estado["n"] == 3  # «sin datos» sí se guarda (un rato)


def test_bcrp_concurrencia_acotada_y_una_peticion_por_codigo(monkeypatch):
    activas = {"ahora": 0, "max": 0}
    rutas: list[str] = []

    async def handler(request):
        rutas.append(request.url.path)
        activas["ahora"] += 1
        activas["max"] = max(activas["max"], activas["ahora"])
        await asyncio.sleep(0.02)
        activas["ahora"] -= 1
        return _respuesta(request.url.path.split("/api/")[1].split("/")[0])

    _mock_bcrp(monkeypatch, handler)
    monkeypatch.setattr(bcrp_client, "_MAX_CONCURRENCY", 2)
    codes = [f"PN0000{i}MM" for i in range(6)]
    out = asyncio.run(bcrp_client.fetch_series_async(codes, "2024-01", "2024-02"))
    assert activas["max"] == 2
    assert all("-" not in r.split("/api/")[1].split("/")[0] for r in rutas)  # un código por URL
    assert list(out["observations"]) == codes


# ---------------------------------------------------------------------------
# Caché de marcos del LLM
# ---------------------------------------------------------------------------

def test_marco_del_llm_se_reutiliza_para_la_misma_pregunta(monkeypatch):
    fake = llm_falso.FakeOpenAI(frame=llm_falso.frame_data([{"mencion": "inflación", "indicador": "inflación"}]))
    llm_falso.install(monkeypatch, fake)
    f1 = asyncio.run(frame_mod.build_llm_frame("¿Cómo va la inflación?"))
    f2 = asyncio.run(frame_mod.build_llm_frame("  ¿cómo   va la INFLACIÓN?"))
    assert [c["kind"] for c in fake.calls] == ["marco_consulta"]
    assert [c.text for c in f1.concepts] == [c.text for c in f2.concepts]
    assert f1.usage and not f2.usage  # el acierto de caché no cuenta tokens
    f2.concepts.clear()  # el marco devuelto es una copia: no altera la caché
    f3 = asyncio.run(frame_mod.build_llm_frame("¿Cómo va la inflación?"))
    assert f3.concepts


# ---------------------------------------------------------------------------
# Informe diferido
# ---------------------------------------------------------------------------

def _datos(code: str) -> dict:
    pts = [{"date": f"{y}-{m:02d}", "value": 3.3 + 0.01 * (12 * (y - 2022) + m)}
           for y in (2022, 2023, 2024) for m in range(1, 13)]
    return {"observations": {code: pts}, "api_names": {code: "Tipo de cambio interbancario"}}


@pytest.fixture
def pipeline_falso(monkeypatch):
    """Sin LLM ni red: datos BCRP y contexto web simulados, trazas anuladas."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()

    async def fake_fetch(codes, date_from, date_to, language="esp"):
        return _datos(codes[0])

    from app.analysis.web_context import WebContextBundle

    async def fake_web(*a, **k):
        return WebContextBundle()

    registradas: list[dict] = []

    async def fake_register(**k):
        registradas.append(k)

    monkeypatch.setattr(main, "fetch_series_async", fake_fetch)
    monkeypatch.setattr(main, "fetch_web_context", fake_web)
    monkeypatch.setattr(main, "register_query", fake_register)
    monkeypatch.setattr(main, "clamp_date_range_with_note", lambda s, a, b, **k: (a, b, None))
    report_jobs.clear()
    yield registradas
    report_jobs.clear()


async def _consulta(modo: str, usuario: str = "ana") -> dict:
    req = main.NLQueryRequest(query_text="tipo de cambio de 2022 a 2024", report_mode=modo)
    res = OrchestrationResult(["PN01207PM"], "2022-01", "2024-12", "evolution", 0.9, "x")
    resp = await main._build_query_response(req, res, time.monotonic(), username=usuario)
    return resp.model_dump()


def test_modo_sincrono_es_el_de_siempre(pipeline_falso):
    out = asyncio.run(_consulta("sync"))
    assert out["economist_analysis"]
    assert "report" not in out["metadata"]
    assert main.NLQueryRequest(query_text="x").report_mode == "sync"


def test_informe_diferido_entrega_el_mismo_informe(pipeline_falso):
    sync = asyncio.run(_consulta("sync"))

    async def diferida():
        out = await _consulta("deferred")
        info = out["metadata"]["report"]
        assert info["mode"] == "deferred" and info["status"] == "pending"
        assert info["url"] == f"/query/{info['query_id']}/report"
        assert out["economist_analysis"] == ""
        rep = await main.query_report(info["query_id"], wait=5, username="ana")
        return out, rep

    out, rep = asyncio.run(diferida())
    # Gráficos idénticos a los del modo síncrono, sin esperar al informe.
    assert out["charts"] == sync["charts"]
    assert rep["status"] == "ready"
    assert rep["economist_analysis"] == sync["economist_analysis"]
    for campo in ("economist_used_llm", "report_sources", "report_checks", "web_sources",
                  "web_context_used", "openai_usage"):
        assert rep["metadata"][campo] == sync["metadata"][campo], campo
    # La consulta se registra una vez por modo (la diferida al terminar el informe).
    assert len(pipeline_falso) == 2


def test_informe_diferido_solo_para_su_usuario(pipeline_falso):
    async def run():
        out = await _consulta("deferred", usuario="ana")
        qid = out["metadata"]["report"]["query_id"]
        with pytest.raises(HTTPException) as otro:
            await main.query_report(qid, wait=0, username="beto")
        with pytest.raises(HTTPException) as inexistente:
            await main.query_report("no-existe", wait=0, username="ana")
        await report_jobs.wait(qid, timeout=5)
        return otro.value.status_code, inexistente.value.status_code

    assert asyncio.run(run()) == (404, 404)


def test_trabajo_de_informe_pendiente_error_y_tiempo_agotado(monkeypatch):
    report_jobs.clear()
    monkeypatch.setattr(report_jobs, "_TIMEOUT_S", 0.05)

    async def lento():
        await asyncio.sleep(1)
        return {"economist_analysis": "tarde", "metadata": {}}

    async def roto():
        raise RuntimeError("fallo interno")

    async def bien():
        await asyncio.sleep(0.01)
        return {"economist_analysis": "listo", "metadata": {"report_sources": []}}

    async def run():
        j_ok = report_jobs.submit(bien(), owner="ana")
        assert report_jobs.get(j_ok.query_id, owner="ana").public()["status"] == "pending"
        j_lento = report_jobs.submit(lento(), owner="ana")
        j_roto = report_jobs.submit(roto(), owner="ana")
        for j in (j_ok, j_lento, j_roto):
            await report_jobs.wait(j.query_id, timeout=2)
        return j_ok.public(), j_lento.public(), j_roto.public()

    ok, lento_, roto_ = asyncio.run(run())
    assert ok["status"] == "ready" and ok["economist_analysis"] == "listo"
    assert lento_["status"] == "error" and lento_["error"] == report_jobs.MSG_TIMEOUT
    assert roto_["status"] == "error" and "economist_analysis" not in roto_
    report_jobs.clear()
