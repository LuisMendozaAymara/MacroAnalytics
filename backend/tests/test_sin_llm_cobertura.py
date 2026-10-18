"""Modo sin LLM: cobertura del marco por reglas (idioma + señales del catálogo).

Frases propias (no provienen de ningún conjunto de evaluación). Sin red ni BD.
"""

import asyncio

import pytest

from app.catalog.metadata_catalog import get_catalog
from app.nlq import commodities as cm
from app.nlq import frame as fr
from app.nlq import llm_orchestrator as orch
from app.nlq import temporal


@pytest.fixture
def sin_openai(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setattr(temporal, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(temporal, "CACHE_FILE", tmp_path / "periodos.json")
    monkeypatch.setattr(temporal, "_MEMO", {})
    orch.reset_openai_circuit()
    yield


def _plan(texto):
    return asyncio.run(orch.plan_query(texto))


@pytest.mark.parametrize("texto, resto", [
    ("¿Cómo se movieron las exportaciones durante el gobierno de Fulano de Tal?",
     "¿Cómo se movieron las exportaciones ?"),
    ("¿Qué pasó con la inflación tras la pandemia?", "¿Qué pasó con la inflación ?"),
    ("Producción de electricidad durante El Niño costero de 2017", "Producción de electricidad"),
])
def test_quitar_la_expresion_respeta_tildes_y_signos(texto, resto):
    """Los índices del texto normalizado no son los del original («¿», tildes): antes
    quedaban restos de la expresión («…Tal?» → «l») como si fueran un concepto."""
    assert temporal.strip_entity_expression(texto) == resto


def test_entidad_con_signo_inicial_conserva_el_concepto(sin_openai):
    periodo = temporal.ResolvedPeriod(
        expression="durante el gobierno de fulano de tal", date_from="2012-01", date_to="2013-06",
        sources=[{"title": "x", "url": "https://x.org"}],
    )
    asyncio.run(temporal.cache_put(periodo))
    r = _plan("¿Cómo se movió la inflación durante el gobierno de Fulano de Tal?")
    assert isinstance(r, orch.OrchestrationResult)
    assert (r.date_from, r.date_to) == ("2012-01", "2013-06")
    assert "IPC" in get_catalog().get(r.series[0]).name_short


def test_que_esta_haciendo_es_una_pregunta_general():
    assert fr.is_general_form("¿Qué está haciendo el banco central con las tasas?")
    assert "haciendo" not in fr.general_focus("¿Qué están haciendo los bancos con el crédito?")


def test_tema_sin_cuadros_se_resuelve_por_conceptos(sin_openai):
    """Si ningún cuadro del catálogo trata el «tema» de una pregunta general, sus
    conceptos se resuelven uno a uno en vez de terminar en una aclaración."""
    marco = fr.build_rule_frame("¿Cómo marcha el comercio de servicios con el exterior, incluyendo los viajes?")
    assert not any(c.is_theme for c in marco.concepts)
    r = _plan("¿Cómo marcha el comercio de servicios con el exterior, incluyendo los viajes?")
    assert isinstance(r, orch.OrchestrationResult)
    assert "Servicios" in get_catalog().get(r.series[0]).group


def test_una_sola_serie_que_cubre_lo_pedido_se_responde(sin_openai):
    r = _plan("Transferencias con Plin")
    assert isinstance(r, orch.OrchestrationResult)
    assert "Plin" in get_catalog().get(r.series[0]).name


@pytest.mark.parametrize("producto", ["plomo", "zinc", "cobre"])
def test_produccion_nacional_prefiere_la_serie_pe(producto):
    meta = get_catalog().get(cm.production_series(producto))
    assert not meta.is_regional


def test_indicador_departamental_nombrado_por_el_ranker(sin_openai):
    r = _plan("Impuesto general a las ventas recaudado por la SUNAT en Loreto")
    assert isinstance(r, orch.OrchestrationResult) and len(r.series) == 1
    meta = get_catalog().get(r.series[0])
    assert meta.is_regional and "SUNAT" in meta.group and "Loreto" in meta.name


def test_departamento_sin_indicador_nombrado_no_toma_una_serie_cualquiera(sin_openai):
    """Sin una serie RE que cubra lo pedido, no se elige por parecido parcial («región»
    → gasto de los gobiernos regionales)."""
    r = _plan("¿Cuánto les prestan los bancos a los vecinos de la región Loreto?")
    if isinstance(r, orch.OrchestrationResult):
        assert all("gobiernos regionales" not in get_catalog().get(c).group for c in r.series)
