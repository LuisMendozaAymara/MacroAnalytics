"""Regresiones del cuarto lote (errores hallados en la evaluación final de la tesis).

Sin OpenAI ni BD ni red: la API de BCRPData se sustituye por respuestas sintéticas y
el planificador LLM, por una función que devuelve el JSON fijado en cada prueba. Las
frases de prueba son propias (no provienen de ningún golden set).
"""

import asyncio

import pytest

from app.bcrp import bcrp_client
from app.catalog import metadata_catalog
from app.catalog.date_utils import parse_catalog_date
from app.nlq import llm_orchestrator as orch
from app.nlq import temporal
from tests import llm_falso
from app.nlq.domain_guard import assess_domain, post_planning_refusal, pre_planning_refusal


# ---------------------------------------------------------------------------
# Septiembre en series diarias ("15.Set.25")
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("etiqueta", "esperado"),
    [
        ("15.Set.25", "2025-09-15"),
        ("01.Set.2024", "2024-09-01"),
        ("30.Sep.25", "2025-09-30"),
        ("02.Sept.25", "2025-09-02"),
        ("31.Dic.24", "2024-12-31"),
        ("Set.2025", "2025-09"),
        ("Sep.2025", "2025-09"),
        ("Dic.2024", "2024-12"),
    ],
)
def test_etiquetas_de_septiembre_y_diciembre_se_parsean(etiqueta, esperado):
    assert bcrp_client.parse_bcrp_period(etiqueta) == esperado


def test_respuesta_diaria_conserva_las_observaciones_de_septiembre():
    payload = {
        "config": {"series": [{"name": "Tipo de cambio sintético"}]},
        "periods": [
            {"name": "29.Ago.25", "values": ["3.55"]},
            {"name": "15.Set.25", "values": ["3.52"]},
            {"name": "16.Set.25", "values": ["n.d."]},
            {"name": "01.Oct.25", "values": ["3.48"]},
        ],
    }
    obs, _ = bcrp_client._parse_response(payload, ["PD99999DD"])
    fechas = [o["date"] for o in obs["PD99999DD"]]
    assert fechas == ["2025-08-29", "2025-09-15", "2025-09-16", "2025-10-01"]
    assert obs["PD99999DD"][1]["value"] == pytest.approx(3.52)


def test_fecha_de_catalogo_con_setiembre():
    assert parse_catalog_date("Set-2025") == "2025-09"
    assert parse_catalog_date("Sep-2025") == "2025-09"


# ---------------------------------------------------------------------------
# Series en puntos básicos (spreads): nivel con unidad «pbs», no porcentaje
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("nombre", "grupo"),
    [
        ("Spread - Bono soberano X (pbs)", "Tasas de interés: Spread (variación en pbs)"),
        ("Diferencial de rendimiento en puntos básicos", "Indicadores de riesgo"),
        ("Prima de riesgo país (pb)", "Indicadores de riesgo"),
    ],
)
def test_series_en_puntos_basicos_son_nivel_en_pbs(nombre, grupo):
    assert metadata_catalog._infer_value_kind(nombre, grupo) == "level"
    assert metadata_catalog._infer_unit(nombre, grupo, "") == "pbs"
    # Metadatos guardados por la versión anterior (en BD) se corrigen al leerlos.
    assert metadata_catalog.refine_unit_and_kind(nombre, grupo, "%", "monthly_pct") == ("pbs", "level")
    assert metadata_catalog.refine_unit_and_kind(nombre, grupo, "—", "monthly_pct") == ("pbs", "level")


def test_variaciones_porcentuales_no_se_confunden_con_pbs():
    assert metadata_catalog._infer_value_kind("Índice de precios (var% 12 meses)", "Inflación") == "annual_pct"
    assert metadata_catalog._infer_value_kind("Producto bruto interno (variación porcentual)", "PBI") == "monthly_pct"
    assert metadata_catalog._infer_unit("PBI (var%)", "Producción", "") == "%"


def test_spreads_embig_del_catalogo_son_nivel_en_pbs():
    cat = metadata_catalog.get_catalog()
    spreads = [m for m in cat._by_code.values() if "(pbs)" in m.name]
    if not spreads:
        pytest.skip("El catálogo cargado no contiene spreads en pbs")
    assert all(m.value_kind == "level" and m.unit == "pbs" for m in spreads)


# ---------------------------------------------------------------------------
# Fuera de dominio: economía de otros países y temas ajenos
# ---------------------------------------------------------------------------

@pytest.fixture
def sin_llm(monkeypatch):
    """Modo local: sin clave de OpenAI (planificador por reglas)."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()
    yield


@pytest.fixture
def llm_simulado(monkeypatch):
    """LLM simulado (comprensión + selección). Devuelve (cliente, llamadas)."""
    fake = llm_falso.FakeOpenAI(selection=llm_falso.first_candidates)
    llm_falso.install(monkeypatch, fake)
    yield fake, fake.calls


_OOD_LLM = llm_falso.frame_data([], en_dominio=False, interpretacion="otro país")

# Rama de fuentes múltiples: los indicadores de otros países que publican el Banco Mundial
# o el FMI ya NO son «fuera de dominio» (cambia la conducta OE4 de la tesis en esta rama;
# ver docs/fuentes_de_datos.md). Siguen rechazándose los que no están en esas fuentes.
ECONOMIA_EXTRANJERA_CON_DATOS = [
    "¿Cuánto creció el PBI de Bolivia el año pasado?",
    "inflación anual en Uruguay",
    "tasa de desempleo en Francia",
    "deuda pública de Italia",
    "PBI de Chile",
]

ECONOMIA_EXTRANJERA = [
    "precio de la vivienda en España",
    "tasa de política monetaria de Chile",
    "¿Cómo está la economía mexicana?",
]

TEMAS_INTERNACIONALES_PUBLICADOS = [
    "inflación de Estados Unidos en 2023",
    "rendimiento de los bonos del Tesoro de EE.UU.",
    "tipo de cambio del real brasileño",
    "cotización del euro frente al sol",
    "EMBIG de Colombia y Ecuador",
    "riesgo país de Venezuela",
    "precio internacional del trigo",
    "exportaciones peruanas a Japón",
    "importaciones desde Alemania",
    "inflación de socios comerciales",
]

PERUANAS_SIN_DUDA = [
    "¿Qué índice se usa para medir la inflación?",
    "comparar el PBI del Perú con el de Chile",
    "evolución del crédito hipotecario en soles",
    "¿Cómo afecta la inflación a mis ahorros?",
    "reservas internacionales netas del BCRP",
    "producción de oro en La Libertad",
]


@pytest.mark.parametrize("texto", ECONOMIA_EXTRANJERA)
def test_economia_de_otro_pais_se_detecta(texto):
    a = assess_domain(texto)
    assert a.foreign_subject is not None
    assert a.doubt_reason == "economía de otro país"
    # El juicio «fuera_de_dominio» del LLM se respeta aunque haya vocabulario fuerte.
    r = post_planning_refusal(texto, planner_says_ood=True, rag_distance=0.2)
    assert r is not None and r.reason == "economía de otro país"
    # Si el LLM sí planifica, no se rechaza por reglas.
    assert post_planning_refusal(texto, planner_says_ood=False, rag_distance=0.2) is None


@pytest.mark.parametrize("texto", TEMAS_INTERNACIONALES_PUBLICADOS + PERUANAS_SIN_DUDA)
def test_temas_publicados_por_el_bcrp_y_consultas_peruanas_no_dudan(texto):
    a = assess_domain(texto)
    assert a.doubt_reason is None, (texto, a)
    assert pre_planning_refusal(texto, llm_available=False) is None
    # Con vocabulario fuerte y sin duda, la negativa del LLM se sigue sustituyendo.
    assert post_planning_refusal(texto, planner_says_ood=True, rag_distance=0.2) is None


@pytest.mark.parametrize("texto", ECONOMIA_EXTRANJERA_CON_DATOS)
def test_economia_de_otro_pais_con_datos_externos_esta_en_dominio(texto):
    a = assess_domain(texto)
    assert a.foreign_subject is None and a.doubt_reason is None, (texto, a)
    assert pre_planning_refusal(texto, llm_available=False) is None
    assert post_planning_refusal(texto, planner_says_ood=True, rag_distance=0.2) is None


@pytest.mark.parametrize(("texto", "pais"), [("PBI de Chile", "CHL"), ("inflación anual en Uruguay", "URY")])
def test_llm_fuera_de_dominio_en_economia_extranjera_con_datos_se_planifica(llm_simulado, texto, pais):
    """El LLM marca «fuera de dominio» sin conceptos: las reglas planifican con las series
    del Banco Mundial o del FMI del país nombrado (nunca con una serie peruana)."""
    fake, llamadas = llm_simulado
    fake.frame = dict(_OOD_LLM)
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.OrchestrationResult), r
    assert r.series and all(c.split(":")[0] in ("WB", "IMF") and c.endswith(f":{pais}") for c in r.series)
    assert llamadas


@pytest.mark.parametrize("texto", ["precio de la vivienda en España"])
def test_llm_fuera_de_dominio_en_economia_extranjera_sin_datos_se_respeta(llm_simulado, texto):
    fake, llamadas = llm_simulado
    fake.frame = dict(_OOD_LLM)
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.OutOfDomain)
    assert r.reason == "economía de otro país"
    assert llamadas


def test_llm_fuera_de_dominio_en_consulta_peruana_se_sigue_sustituyendo(llm_simulado):
    fake, _ = llm_simulado
    fake.frame = dict(_OOD_LLM)
    r = asyncio.run(orch.plan_query("¿A cuánto estuvo el dólar en 2024?"))
    assert isinstance(r, orch.OrchestrationResult)
    assert r.series[0] == "PN01207PM"


def test_economia_extranjera_sin_llm_se_rechaza(sin_llm):
    r = asyncio.run(orch.plan_query("precio de la vivienda en España"))
    assert isinstance(r, orch.OutOfDomain)
    assert r.reason == "economía de otro país"
    assert "Banco Mundial" in r.message


def test_economia_extranjera_con_datos_sin_llm_usa_el_banco_mundial(sin_llm):
    r = asyncio.run(orch.plan_query("¿Cuánto creció el PBI de Bolivia el año pasado?"))
    assert isinstance(r, orch.OrchestrationResult), r
    # La tasa de crecimiento que publica la fuente, no un nivel con variación calculada.
    assert r.series == ["WB:NY.GDP.MKTP.KD.ZG:BOL"]


@pytest.mark.parametrize(
    ("texto", "tema"),
    [
        ("¿Qué equipo ganó la copa libertadores?", "deportes"),
        ("resumen del partido de fútbol de ayer", "deportes"),
        ("¿De qué trata la novela Los ríos profundos?", "literatura y entretenimiento"),
        ("recomiéndame una película de terror", "literatura y entretenimiento"),
        ("¿Cómo declaro una lista en JavaScript?", "programación"),
        ("explícame este algoritmo de ordenamiento", "programación"),
        ("¿Qué medicamento sirve para el dolor de cabeza?", "salud y medicina"),
        ("síntomas de una infección estomacal", "salud y medicina"),
    ],
)
def test_temas_ajenos_sin_vocabulario_economico_se_rechazan(texto, tema):
    a = assess_domain(texto)
    assert not a.strong_vocab
    for llm in (True, False):
        r = pre_planning_refusal(texto, llm_available=llm)
        assert r is not None and r.reason == tema


@pytest.mark.parametrize(
    ("texto", "tema"),
    [
        ("¿Qué caja municipal me conviene para un crédito?", "asesoría financiera personal"),
        ("¿Cómo pido un préstamo personal en el banco?", "asesoría financiera personal"),
        ("¿Me recomiendas abrir un depósito a plazo?", "asesoría financiera personal"),
        ("¿Quién será el próximo presidente del Banco Central?", "especulación sobre cargos o personas"),
        ("¿Quién será la siguiente ministra de Economía?", "especulación sobre cargos o personas"),
    ],
)
def test_asesoria_personal_y_cargos_se_rechazan_siempre(texto, tema):
    for llm in (True, False):
        r = pre_planning_refusal(texto, llm_available=llm)
        assert r is not None and r.reason == tema


def test_tema_ajeno_con_palabra_economica_respeta_al_llm(llm_simulado):
    texto = "¿Cuál es el salario de un futbolista profesional?"
    a = assess_domain(texto)
    assert a.strong_vocab and a.unrelated_topic == "deportes"
    assert pre_planning_refusal(texto, llm_available=True) is None
    fake, _ = llm_simulado
    fake.frame = dict(_OOD_LLM)
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.OutOfDomain)
    assert r.reason == "deportes"


@pytest.mark.parametrize("texto", [
    "evolución de la deuda de los hogares con tarjetas de crédito",
    "tasa de interés de préstamos personales en 2024",
    "¿Cuántos créditos hipotecarios otorgó la banca?",
    "gasto público en salud y educación",
    "PBI durante la pandemia de covid",
    "¿Cómo le fue a la economía con el nuevo gobierno?",
])
def test_consultas_economicas_cercanas_no_se_rechazan(texto):
    a = assess_domain(texto)
    assert a.out_of_scope_topic is None, (texto, a)
    assert a.doubt_reason is None, (texto, a)
    assert pre_planning_refusal(texto, llm_available=False) is None


# ---------------------------------------------------------------------------
# «desde AAAA» sin LLM: hasta hoy, no solo ese año
# ---------------------------------------------------------------------------

def test_desde_un_anio_llega_hasta_hoy():
    inicio, fin = temporal.detect_explicit_dates("Compara la inflación y la tasa de referencia desde 2015")
    assert inicio == "2015-01"
    assert fin == temporal.current_month()


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("inflación de 2015", ("2015-01", "2015-12")),
        ("PBI en 2020", ("2020-01", "2020-12")),
        ("tipo de cambio desde 2015 hasta 2019", ("2015-01", "2019-12")),
    ],
)
def test_anio_suelto_y_rangos_no_cambian(texto, esperado):
    assert temporal.detect_explicit_dates(texto) == esperado
