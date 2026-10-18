"""Periodos de entidades: verificación cruzada con resultados web simulados.

Se aceptan solo si las fuentes coinciden (± 1 mes), la búsqueda consultó ≥ 2 dominios
distintos y dos consultas independientes coinciden; «desde que…» y «el actual…» tienen
el fin abierto (hoy). Si no, se pregunta el rango (nunca se adivina). Sin red ni BD;
frases propias.
"""

import asyncio
import json

import pytest

from app.nlq import frame as fr
from app.nlq import llm_orchestrator as orch
from app.nlq import temporal
from tests import llm_falso


@pytest.fixture
def cache_temporal(tmp_path, monkeypatch):
    monkeypatch.setattr(temporal, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(temporal, "CACHE_FILE", tmp_path / "periodos.json")
    monkeypatch.setattr(temporal, "_MEMO", {})  # sin copia en memoria entre pruebas
    return tmp_path / "periodos.json"


def _web(desde, hasta="", en_curso=False, fuentes=None, resoluble=True):
    return {
        "resoluble": resoluble, "etiqueta": "Periodo de prueba", "desde": desde, "hasta": hasta,
        "en_curso": en_curso, "confianza": 0.9, "nota": "",
        "fuentes": fuentes if fuentes is not None else [
            {"titulo": "A", "url": "https://diario-a.pe/x", "desde": desde, "hasta": hasta},
            {"titulo": "B", "url": "https://revista-b.com/y", "desde": desde, "hasta": hasta},
        ],
    }


def _resolver(monkeypatch, period, expresion, *, pages=None, **kw):
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(period=period, period_pages=pages))
    out = asyncio.run(temporal.resolve_entity_period(expresion, expresion, **kw))
    return (*out, fake)


def test_fuentes_coincidentes_y_dos_consultas_de_acuerdo(monkeypatch, cache_temporal):
    periodo, uso, fake = _resolver(monkeypatch, _web("2013-05", "2015-09"),
                                   "durante la gestión del ministro de prueba")
    assert (periodo.date_from, periodo.date_to) == ("2013-05", "2015-09")
    assert fake.kinds().count("periodo_entidad_web") == 2 and uso["web_calls"] == 2
    assert len(periodo.checks["dominios"]) >= 2
    clave = next(iter(json.loads(cache_temporal.read_text(encoding="utf-8"))))
    assert clave.startswith(f"v{temporal.RESOLVER_VERSION}:")


def test_fuentes_que_no_coinciden_no_se_aceptan(monkeypatch, cache_temporal):
    fuentes = [
        {"titulo": "A", "url": "https://diario-a.pe/x", "desde": "2013-05", "hasta": "2015-09"},
        {"titulo": "B", "url": "https://revista-b.com/y", "desde": "2013-05", "hasta": "2016-04"},
    ]
    periodo, uso, _ = _resolver(monkeypatch, _web("2013-05", "2015-09", fuentes=fuentes),
                                "durante la gestión del ministro de prueba")
    assert periodo is None and "fin" in uso["motivo"]
    assert llm_falso.sin_fechas_en_cache(cache_temporal)


def test_dos_consultas_que_discrepan_terminan_en_pregunta(monkeypatch, cache_temporal):
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "inflación", "indicador": "inflación"}]),
        selection=llm_falso.first_candidates,
        period=[_web("2019-01", "2020-06"), _web("2019-01", "2021-02")],
    ))
    r = asyncio.run(orch.plan_query("Inflación durante el mandato del alcalde de prueba"))
    assert isinstance(r, orch.ClarificationNeeded) and r.ask_user
    assert "rango de fechas" in r.question
    assert "no coinciden" in r.interpretation
    assert llm_falso.sin_fechas_en_cache(cache_temporal)


def test_una_sola_fuente_independiente_no_basta(monkeypatch, cache_temporal):
    paginas = ["https://es.sitio-unico.org/a", "https://en.sitio-unico.org/b"]
    fuentes = [{"titulo": "A", "url": "https://es.sitio-unico.org/a", "desde": "2013-05", "hasta": "2015-09"}]
    periodo, uso, _ = _resolver(monkeypatch, _web("2013-05", "2015-09", fuentes=fuentes),
                                "durante la gestión del ministro de prueba", pages=paginas)
    assert periodo is None and "independientes" in uso["motivo"]


def test_actual_es_abierto_hasta_hoy(monkeypatch, cache_temporal):
    periodo, _, _ = _resolver(monkeypatch, _web("2026-07", "", en_curso=True),
                              "desde que asumió la actual presidenta")
    assert periodo.date_from == "2026-07" and periodo.date_to == temporal.current_month()
    assert periodo.ongoing and periodo.open_end


def test_actual_con_un_periodo_ya_terminado_no_se_acepta(monkeypatch, cache_temporal):
    """Las fuentes describen a quien ocupó el cargo hasta hace meses (información
    desactualizada): «el actual» no puede ser un rango cerrado."""
    hace_meses = temporal.months_ago(4)
    periodo, uso, _ = _resolver(monkeypatch, _web("2025-11", hace_meses),
                                "bajo el gobierno actual")
    assert periodo is None and "vigente" in uso["motivo"]


def test_desde_que_fija_el_inicio_y_el_fin_es_hoy(monkeypatch, cache_temporal):
    periodo, _, _ = _resolver(monkeypatch, _web("2023-01", "2023-03"),
                              "desde que empezó la huelga de prueba")
    assert periodo.date_from == "2023-01" and periodo.date_to == temporal.current_month()
    # Leída de la caché meses después, sigue llegando hasta hoy.
    cacheado = asyncio.run(temporal.cache_get("desde que empezó la huelga de prueba"))
    assert cacheado.date_to == temporal.current_month()


def test_en_desde_que_solo_importa_que_coincida_el_inicio(monkeypatch, cache_temporal):
    periodo, _, _ = _resolver(monkeypatch, [_web("2023-01", "2023-03"), _web("2023-02", "")],
                              "desde que empezó la huelga de prueba")
    assert periodo is not None and periodo.date_from == "2023-01"
    periodo, uso, _ = _resolver(monkeypatch, [_web("2023-01", "2023-03"), _web("2023-08", "")],
                                "desde que comenzó el paro de prueba")
    assert periodo is None and "inicio" in uso["motivo"]


def test_entradas_de_versiones_anteriores_de_la_cache_se_ignoran(monkeypatch, cache_temporal):
    """Una entrada guardada por el resolvedor anterior (clave sin versión, quizá errónea)
    no se lee: se vuelve a verificar. No se borra nada a mano."""
    antigua = temporal.ResolvedPeriod(
        expression="durante la gestión del ministro de prueba", date_from="2010-01",
        date_to="2010-02", sources=[{"title": "x", "url": "https://x.org"}],
        expires_at="2099-01-01T00:00:00+00:00",
    ).to_dict()
    cache_temporal.write_text(json.dumps({"durante la gestion del ministro de prueba": antigua}),
                              encoding="utf-8")
    periodo, _, fake = _resolver(monkeypatch, _web("2013-05", "2015-09"),
                                 "durante la gestión del ministro de prueba")
    assert (periodo.date_from, periodo.date_to) == ("2013-05", "2015-09")
    assert "periodo_entidad_web" in fake.kinds()
    guardado = json.loads(cache_temporal.read_text(encoding="utf-8"))
    assert "durante la gestion del ministro de prueba" in guardado  # sigue ahí, sin leerse


def test_anio_dentro_del_evento_acota_y_no_es_el_periodo(monkeypatch, cache_temporal):
    texto = "Producción de electricidad durante la sequía de prueba de 2016"
    data = llm_falso.frame_data([{"mencion": "producción de electricidad",
                                  "indicador": "producción de electricidad"}])
    marco = fr.frame_from_llm_data(texto, data)
    assert marco.period.expression and marco.period.fallback == ("2016-01", "2016-12")
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=data, selection=llm_falso.first_candidates, period=_web("2016-02", "2016-05"),
    ))
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.OrchestrationResult)
    assert (r.date_from, r.date_to) == ("2016-02", "2016-05")


def test_anio_dentro_del_evento_sin_verificar_usa_el_anio(monkeypatch, cache_temporal):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()
    r = asyncio.run(orch.plan_query("Producción de electricidad durante la sequía de prueba de 2016"))
    assert isinstance(r, orch.OrchestrationResult)
    assert (r.date_from, r.date_to) == ("2016-01", "2016-12")


def test_periodo_que_no_toca_el_anio_pedido_se_rechaza(monkeypatch, cache_temporal):
    periodo, uso, _ = _resolver(monkeypatch, _web("2019-02", "2019-05"),
                                "durante la sequía de prueba de 2016",
                                bounds=("2016-01", "2016-12"))
    assert periodo is None and "año" in uso["motivo"]


def test_ciclo_es_una_pista_de_periodo():
    expr = temporal.find_entity_period_expression(
        "tasa de referencia durante el ciclo de recortes que siguió a la crisis")
    assert expr and expr.startswith("durante el ciclo de recortes")


def test_dominio_registrable():
    assert temporal.source_domain("https://www.tvperu.gob.pe/noticias/x") == "tvperu.gob.pe"
    assert temporal.source_domain("https://es.wikipedia.org/wiki/X") == "wikipedia.org"
    assert temporal.source_domain("https://elcomercio.pe/a") == "elcomercio.pe"


def test_lo_no_verificado_se_recuerda_poco_tiempo_sin_fechas(monkeypatch, cache_temporal):
    expr = "durante la gestión del ministro de prueba"
    _, uso, fake = _resolver(monkeypatch, [_web("2013-05", "2015-09"), _web("2014-08", "2015-09")], expr)
    assert "no coinciden" in uso["motivo"]
    entrada = next(iter(json.loads(cache_temporal.read_text(encoding="utf-8")).values()))
    assert entrada["unresolved"] and "date_from" not in entrada
    # Repetir la pregunta no vuelve a pagar las búsquedas (y no inventa fechas).
    periodo, uso2, fake2 = _resolver(monkeypatch, _web("2013-05", "2015-09"), expr)
    assert periodo is None and "periodo_entidad_web" not in fake2.kinds()
    assert "hace poco" in uso2["motivo"]


def test_una_fuente_discrepante_frente_a_una_mayoria_coincidente(monkeypatch, cache_temporal):
    fuentes = [
        {"titulo": "A", "url": "https://diario-a.pe/x", "desde": "2013-05", "hasta": "2015-09"},
        {"titulo": "B", "url": "https://revista-b.com/y", "desde": "2013-05", "hasta": "2015-09"},
        {"titulo": "C", "url": "https://blog-c.org/z", "desde": "2015-09", "hasta": ""},
    ]
    periodo, _, _ = _resolver(monkeypatch, _web("2013-05", "2015-09", fuentes=fuentes),
                              "durante la gestión del ministro de prueba")
    assert (periodo.date_from, periodo.date_to) == ("2013-05", "2015-09")
    assert all("blog-c" not in s["url"] for s in periodo.sources)
