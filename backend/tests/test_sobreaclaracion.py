"""Sobre-aclaración: una pregunta que nombra un indicador concreto se responde.

El LLM se simula con ``tests.llm_falso`` (sin red ni BD). Frases de prueba propias (no
provienen de ningún conjunto de evaluación).
"""

import asyncio

import pytest

from app.catalog.metadata_catalog import get_catalog
from app.nlq import domain_guard as dg
from app.nlq import frame as fr
from app.nlq import llm_orchestrator as orch
from app.nlq.domain_guard import OutOfDomain
from tests import llm_falso


def _plan(texto: str):
    return asyncio.run(orch.plan_query(texto))


def _elige_por_nombre(fragmento: str):
    """Selección simulada que elige, entre las candidatas del prompt, la que contiene
    ``fragmento`` en su nombre (como haría un modelo que lee los metadatos)."""
    def seleccion(enum, user):
        concept, codigo = 0, None
        for line in user.splitlines():
            if line.startswith("Concepto "):
                concept = int(line.split()[1].rstrip(":"))
            parts = line.split("|")
            if len(parts) > 3 and parts[0] in enum and fragmento in parts[2]:
                codigo = parts[0]
                break
        return {"selecciones": [{"concepto": concept, "codigos": [codigo] if codigo else [],
                                 "justificacion": "por nombre"}],
                "tipo_analisis": "", "explicacion": "x", "aclarar": False,
                "concepto_a_aclarar": -1}
    return seleccion


def test_sin_lectura_dominante_elige_el_llm_y_no_se_pregunta(monkeypatch):
    """El ranker de metadatos no tiene lectura dominante para el concepto, pero la serie
    está entre las candidatas: la elige el LLM (antes terminaba en aclaración)."""
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{
            "mencion": "rendimiento del bono del Tesoro peruano a diez años en soles",
            "indicador": "rendimiento de bonos soberanos a 10 años", "moneda": "MN",
        }]),
        selection=_elige_por_nombre("a 10 años (en S/)"),
    ))
    r = _plan("¿Qué rendimiento paga el bono del Tesoro peruano a diez años en soles?")
    assert isinstance(r, orch.OrchestrationResult)
    assert "10 años (en S/)" in get_catalog().get(r.series[0]).name
    assert "seleccion_series" in fake.kinds()


def test_si_el_llm_no_elige_ninguna_candidata_se_ofrecen_opciones(monkeypatch):
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{
            "mencion": "bonos que colocan las firmas",
            "indicador": "emisiones de bonos por parte de las empresas",
        }]),
        selection=_elige_por_nombre("texto que ninguna serie contiene"),
    ))
    r = _plan("¿Cuántos bonos colocan las firmas?")
    assert isinstance(r, orch.ClarificationNeeded) and r.options


def test_moneda_del_llm_solo_si_la_pregunta_la_nombra():
    data = llm_falso.frame_data([{"mencion": "remesas", "indicador": "remesas del exterior",
                                  "moneda": "MN"}])
    assert fr.frame_from_llm_data("remesas que mandan los familiares desde afuera", data) \
        .concepts[0].currency == ""
    assert fr.frame_from_llm_data("remesas recibidas en soles", data).concepts[0].currency == "MN"
    data_me = llm_falso.frame_data([{"mencion": "crédito", "indicador": "crédito", "moneda": "ME"}])
    assert fr.frame_from_llm_data("crédito en dólares", data_me).concepts[0].currency == "ME"


def test_un_solo_indicador_no_es_panorama():
    data = llm_falso.frame_data([{"mencion": "hipotecas", "indicador": "créditos hipotecarios"}],
                                panorama=True)
    assert fr.frame_from_llm_data("hipotecas para comprar casa", data).overview is False
    tema = llm_falso.frame_data([{"mencion": "pesca", "indicador": "pesca", "es_tema": True}],
                                panorama=True)
    assert fr.frame_from_llm_data("¿cómo anda la pesca?", tema).overview is True


def test_prompt_de_comprension_lleva_las_categorias_del_catalogo(monkeypatch):
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "PBI", "indicador": "producto bruto interno"}]),
        selection=llm_falso.first_candidates,
    ))
    _plan("¿Cómo va el PBI?")
    user = fake.calls[0]["messages"][-1]["content"]
    categorias = {m.category_label for m in get_catalog().iter_series() if m.category_label}
    assert "Categorías del catálogo" in user
    assert sum(1 for c in categorias if c in user) == len(categorias)


@pytest.mark.parametrize("texto", [
    "¿Cuánto cuesta la tonelada de trigo en los mercados internacionales?",
    "¿Cuánto vale el azúcar en el mercado mundial?",
])
def test_precio_internacional_de_un_producto_del_catalogo_esta_en_dominio(monkeypatch, texto):
    assert dg.assess_domain(texto).strong_vocab
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([], en_dominio=False),
        selection=llm_falso.first_candidates,
    ))
    r = _plan(texto)
    assert isinstance(r, orch.OrchestrationResult)
    assert get_catalog().get(r.series[0]).category_label == "Cotizaciones internacionales"


def test_medio_de_pago_que_el_catalogo_publica_no_se_rechaza(monkeypatch):
    texto = "Montos de las transferencias intrabancarias con Plin"
    assert dg.catalog_names_query(texto)
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([], en_dominio=False),
        selection=llm_falso.first_candidates,
    ))
    r = _plan(texto)
    assert isinstance(r, orch.OrchestrationResult)
    assert "Plin" in get_catalog().get(r.series[0]).name


@pytest.mark.parametrize("texto", [
    "¿Cómo se hace un pastel de chocolate?",
    "horario de atención del banco de la nación",
    "¿Quién ganó el partido de anoche?",
])
def test_coincidencia_con_el_catalogo_no_abre_temas_ajenos(texto):
    assert not dg.catalog_names_query(texto)


def test_juicio_fuera_de_dominio_se_respeta_sin_serie_que_se_llame_asi(monkeypatch):
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([], en_dominio=False), selection=llm_falso.first_candidates,
    ))
    assert isinstance(_plan("¿Cómo se hace un pastel de chocolate?"), OutOfDomain)


def test_ciudad_convertida_en_departamento_usa_la_serie_regional_que_la_nombra(monkeypatch):
    """El LLM devuelve el departamento de un puerto; el análisis por temas regionales no
    encuentra el tema, pero la serie RE del departamento que nombra el puerto sí existe."""
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{
            "mencion": "anchoveta descargada en el puerto de Pisco",
            "indicador": "volumen de desembarque de anchoveta en la pesca", "departamentos": ["Ica"],
        }]),
        selection=llm_falso.first_candidates,
    ))
    r = _plan("Toneladas de anchoveta descargada en el puerto de Pisco")
    assert isinstance(r, orch.OrchestrationResult)
    meta = get_catalog().get(r.series[0])
    assert meta.is_regional and "Pisco" in meta.name


def test_serie_regional_que_solo_nombra_el_departamento_no_se_elige(monkeypatch):
    """«la región X» no basta: una serie RE cuyo nombre es solo el departamento (gasto de
    los gobiernos regionales) no responde a «cuánto prestan los bancos»."""
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{
            "mencion": "préstamos de las cajas a los vecinos de la región Ucayali",
            "indicador": "cartera de créditos de las empresas bancarias",
            "departamentos": ["Ucayali"],
        }]),
        selection=llm_falso.first_candidates,
    ))
    r = _plan("¿Cuánto les prestan las cajas a los vecinos de la región Ucayali?")
    if isinstance(r, orch.OrchestrationResult):
        assert all("gobiernos regionales" not in get_catalog().get(c).group for c in r.series)


def test_indicador_no_publicado_por_departamento_sigue_preguntando(monkeypatch):
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "inflación", "indicador": "inflación",
                                     "departamentos": ["Cusco"]}]),
        selection=llm_falso.first_candidates,
    ))
    r = _plan("¿Cuánta inflación hubo en el Cusco?")
    assert isinstance(r, orch.ClarificationNeeded)
