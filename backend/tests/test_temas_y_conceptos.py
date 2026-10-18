"""Temas generales, indicadores nombrados y política de aclaración (sin OpenAI).

Consultas inventadas para estas pruebas (no provienen de ningún conjunto de evaluación).
Sin red ni BD: la recuperación usa solo BM25 y el catálogo en memoria.
"""

import asyncio

import pytest

import app.analysis.rag as rag
from app.catalog import series_ranker as sr
from app.catalog.metadata_catalog import get_catalog
from app.nlq import llm_orchestrator as orch


@pytest.fixture
def sin_openai(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()

    async def no_denso(*_a, **_k):
        raise AssertionError("sin OpenAI no se consulta el ranking denso")

    monkeypatch.setattr(rag, "retrieve", no_denso)
    yield


def _plan(texto: str):
    return asyncio.run(orch.plan_query(texto))


def _nombre(code: str) -> str:
    return get_catalog().get(code).name.lower()


def _nombres(r) -> str:
    return " | ".join(_nombre(c) for c in r.series)


# ---------------------------------------------------------------------------
# Temas generales → panorama de las series de referencia de sus categorías
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto, palabras", [
    ("¿qué tal anda el intercambio comercial del país?", ("exportaciones", "importaciones")),
    ("cuéntame sobre el sector bancario", ("crédito", "liquidez")),
    ("¿cómo vienen las cuentas fiscales?", ("resultado",)),
    ("háblame del mercado de trabajo", ("desempleo",)),
    ("¿qué tal la postura monetaria del banco central?", ("referencia",)),
])
def test_tema_general_da_panorama_del_catalogo(sin_openai, texto, palabras):
    r = _plan(texto)
    assert isinstance(r, orch.OrchestrationResult), (texto, r)
    assert r.analysis_type == "overview" and len(r.series) >= 3, (texto, r.series)
    nombres = _nombres(r)
    assert all(p in nombres for p in palabras), (texto, nombres)


def test_sectores_economicos_salen_de_la_categoria_del_pbi_por_sectores(sin_openai):
    r = _plan("¿cómo evolucionaron los sectores económicos?")
    assert isinstance(r, orch.OrchestrationResult) and r.analysis_type == "overview"
    assert len(r.series) >= 4
    cat = get_catalog()
    assert {cat.get(c).category_label for c in r.series} == {"PBI por sectores"}


def test_tema_general_respeta_el_periodo(sin_openai):
    r = _plan("¿cómo le fue al mercado laboral en 2022?")
    assert isinstance(r, orch.OrchestrationResult) and r.analysis_type == "overview"
    assert (r.date_from, r.date_to) == ("2022-01", "2022-12")


@pytest.mark.parametrize("texto", [
    "precios del zinc",                              # un producto concreto
    "índice de precios al por mayor",                # un índice concreto
    "depósitos del sistema financiero en Cusco",     # departamento
    "tasa de política monetaria en 2023",            # equivale a la tasa de referencia
    "crédito del sistema financiero en dólares",     # un indicador dentro del tema
])
def test_pregunta_concreta_no_es_un_tema(texto):
    assert sr.detect_theme(texto) is None, texto


def test_temas_sin_codigos_en_el_vocabulario():
    import re

    from app.catalog.series_ranker import VOCAB_PATH

    texto = VOCAB_PATH.read_text(encoding="utf-8")
    assert not re.search(r"\b[PR][A-Z]\d{5}[A-Z]{2}\b", texto)
    temas = sr.vocabulary().themes
    assert len(temas) >= 6
    etiquetas = {m.category_label for m in get_catalog().iter_series()}
    for t in temas:
        assert set(t.categories) <= etiquetas, (t.name, set(t.categories) - etiquetas)


# ---------------------------------------------------------------------------
# Indicador nombrado + palabras ajenas al catálogo → se responde, no se pregunta
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto, palabra", [
    ("¿Hasta dónde llegó la tasa de referencia durante 2022?", "referencia"),
    ("¿En cuánto quedó la inflación a doce meses en junio de 2023?", "ipc"),
    ("¿Qué nivel tocaron las reservas internacionales a fines de 2021?", "reservas"),
    ("¿Cómo se comportaron las importaciones durante el segundo trimestre de 2023?",
     "importaciones"),
])
def test_indicador_nombrado_con_periodo_se_responde(sin_openai, texto, palabra):
    r = _plan(texto)
    assert isinstance(r, orch.OrchestrationResult), (texto, r)
    assert palabra in _nombre(r.series[0]), (texto, r.series)


def test_inflacion_a_doce_meses_usa_la_variacion_anual(sin_openai):
    r = _plan("¿En cuánto quedó la inflación a doce meses en junio de 2023?")
    meta = get_catalog().get(r.series[0])
    assert meta.value_kind == "annual_pct"
    assert (r.date_from, r.date_to) == ("2023-06", "2023-06")


@pytest.mark.parametrize("texto, palabras", [
    ("¿Se acelera el PBI cuando suben los términos de intercambio?", ("pbi", "intercambio")),
    ("¿Influye el tipo de cambio sobre la inflación?", ("cambio", "ipc")),
    ("¿Cómo responde la TAMN ante la tasa de referencia?", ("tamn", "referencia")),
])
def test_relacion_entre_indicadores_nombrados_planifica_todos(sin_openai, texto, palabras):
    r = _plan(texto)
    assert isinstance(r, orch.OrchestrationResult), (texto, r)
    assert len(r.series) == len(palabras) and r.analysis_type == "comparison", (texto, r.series)
    nombres = _nombres(r)
    assert all(p in nombres for p in palabras), (texto, nombres)


def test_precio_de_un_producto_frente_a_otro_indicador_usa_su_cotizacion(sin_openai):
    from app.nlq.query_themes import quote_series

    r = _plan("¿Qué vínculo hay entre el precio del oro y el tipo de cambio?")
    assert isinstance(r, orch.OrchestrationResult) and len(r.series) == 2
    assert quote_series("oro") in r.series
    assert any("cambio" in _nombre(c) for c in r.series)


def test_indicador_que_especifica_a_otro_es_un_solo_concepto():
    # «importaciones de petróleo» no son dos indicadores que comparar.
    assert len(sr.resolve_concepts("importaciones de petróleo")) == 1
    assert sr.named_concepts("importaciones de petróleo") == []


@pytest.mark.parametrize("texto", [
    "valor del índice de confianza gatuna",
    "nivel de la tasa de alegría monetaria",
])
def test_calificadores_desconocidos_siguen_pidiendo_aclaracion(sin_openai, texto):
    r = _plan(texto)
    assert isinstance(r, orch.ClarificationNeeded) and r.ask_user, (texto, r)


def test_componente_sin_y_con_exclusion():
    con = sr.rank("variación del IPC alimentos y energía", limit=1)[0]
    sin = sr.rank("variación del IPC sin alimentos y energía", limit=1)[0]
    assert " sin " not in f" {_nombre(con.code)} "
    assert " sin " in f" {_nombre(sin.code)} "


# ---------------------------------------------------------------------------
# Periodos: trimestres, semestres y cierres de año
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto, esperado", [
    ("importaciones del segundo trimestre de 2023", ("2023-04", "2023-06")),
    ("tipo de cambio en el primer semestre de 2022", ("2022-01", "2022-06")),
    ("PBI del 4to trimestre de 2021", ("2021-10", "2021-12")),
    ("reservas internacionales a fines de 2021", ("2021-12", "2021-12")),
    ("producción minera de 2023 frente al año anterior", ("2023-01", "2023-12")),
])
def test_periodos_por_trimestre_semestre_y_cierre(texto, esperado):
    assert orch._detect_explicit_dates(texto) == esperado


def test_trimestre_ordinal_no_es_un_concepto_ni_una_frecuencia():
    intent = sr.parse_query("exportaciones del tercer trimestre de 2021")
    assert [g.text for g in intent.groups] == ["exportaciones"]
    assert intent.frequency is None


def test_referencia_con_periodo_explicito_tiene_datos_en_el_periodo(sin_openai):
    from app.nlq.coverage import covers_period

    r = _plan("Importaciones del primer trimestre de 2022")
    assert isinstance(r, orch.OrchestrationResult)
    assert (r.date_from, r.date_to) == ("2022-01", "2022-03")
    assert covers_period(r.series[0], r.date_from, r.date_to) is not False


# ---------------------------------------------------------------------------
# Geografía y guardia de dominio
# ---------------------------------------------------------------------------

def test_palabra_del_catalogo_no_se_confunde_con_un_departamento():
    from app.nlq.geography import detect_departments

    assert detect_departments("préstamos hipotecarios de la banca") == []
    assert detect_departments("colocaciones de la banca en 2022") == []
    assert detect_departments("créditos en Abancay") == ["apurimac"]
    assert detect_departments("depósitos en Arekipa") == ["arequipa"]


@pytest.mark.parametrize("texto", [
    "¿Cómo están las finanzas públicas del país?",
    "¿Cómo les va a los sectores productivos este año?",
    "panorama del mercado de capitales",
    "resultado económico del gobierno",
])
def test_temas_economicos_del_catalogo_estan_en_dominio(texto):
    from app.nlq.domain_guard import assess_domain, pre_planning_refusal

    assert assess_domain(texto).strong_vocab, texto
    assert pre_planning_refusal(texto, llm_available=False) is None, texto


@pytest.mark.parametrize("texto", [
    "¿Quién ganó la copa del mundo de 1986?",
    "dame una receta de ceviche",
    "¿Cuál es el PBI de Argentina?",
])
def test_temas_ajenos_y_otros_paises_siguen_rechazados_sin_llm(texto):
    from app.nlq.domain_guard import pre_planning_refusal

    assert pre_planning_refusal(texto, llm_available=False) is not None, texto


# ---------------------------------------------------------------------------
# Serie exacta: moneda, variantes, frecuencia y medida (señales de los metadatos)
# ---------------------------------------------------------------------------

def _f(code: str):
    return sr.get_index().features[code]


@pytest.mark.parametrize("texto, moneda", [
    ("depósitos en dólares", "ME"),
    ("depósitos de las empresas bancarias en soles", "MN"),
    ("crédito hipotecario en moneda nacional", "MN"),
    ("colocaciones en moneda extranjera de la banca", "ME"),
])
def test_moneda_pedida_elige_la_serie_de_esa_moneda(texto, moneda):
    intent = sr.parse_query(texto)
    assert intent.currency == moneda
    # «en dólares» es la moneda, no el concepto «tipo de cambio».
    assert all("cambio" not in g.text for g in intent.groups), intent.groups
    top = sr.rank(texto, limit=1)[0]
    assert _f(top.code).currency == moneda, (texto, top.code)


def test_sin_moneda_pedida_una_serie_de_una_sola_moneda_cuenta_menos():
    idx = sr.get_index()
    code = next(c for c, f in idx.features.items() if f.currency == "MN" and "credito" in f.name_toks)
    sin = sr.parse_query("crédito al sector privado")
    con = sr.parse_query("crédito al sector privado en soles")
    assert sin.currency == "" and con.currency == "MN"
    s_sin = sr.score_series(idx, idx.features[code], sin, sr._matchers(idx, sin)).score
    s_con = sr.score_series(idx, idx.features[code], con, sr._matchers(idx, con)).score
    assert s_con > s_sin


def test_saldo_de_un_credito_no_su_tasa_de_interes():
    top = sr.rank("crédito hipotecario en moneda nacional", limit=1)[0]
    assert get_catalog().get(top.code).category_label != "Tasas de interés"
    tasa = sr.rank("tasa de interés del crédito hipotecario en moneda nacional", limit=1)[0]
    assert get_catalog().get(tasa.code).category_label == "Tasas de interés"


def test_estructura_porcentual_solo_si_se_pide():
    top = sr.rank("exportaciones no tradicionales", limit=1)[0]
    assert not _f(top.code).share
    pedido = sr.rank("estructura porcentual de las exportaciones no tradicionales", limit=1)[0]
    assert _f(pedido.code).share


def test_valor_frente_a_volumen_de_un_producto():
    valor = sr.rank("valor exportado de zinc", limit=1)[0]
    volumen = sr.rank("volumen exportado de zinc", limit=1)[0]
    assert _f(valor.code).measure == "valor", valor.code
    assert _f(volumen.code).measure == "volumen", volumen.code


def test_frecuencia_pedida_mantiene_la_variante_de_referencia():
    mensual = sr.rank("tipo de cambio", limit=1)[0]
    diario = sr.rank("tipo de cambio diario", limit=1)[0]
    assert _f(diario.code).frequency == "diaria"
    palabras = sr._residual(_f(mensual.code), {"tipo", "cambio"})
    assert palabras & sr._residual(_f(diario.code), {"tipo", "cambio"})


def test_precio_diario_de_un_producto_usa_la_cotizacion_diaria(sin_openai):
    r = _plan("cotización diaria de la plata en mayo de 2024")
    assert isinstance(r, orch.OrchestrationResult)
    meta = get_catalog().get(r.series[0])
    assert meta.frequency == "diaria" and "plata" in meta.name.lower()


def test_exportaciones_de_un_producto_no_son_su_cotizacion(sin_openai):
    from app.nlq.query_themes import quote_series

    r = _plan("valor de las exportaciones de zinc")
    assert isinstance(r, orch.OrchestrationResult)
    assert r.series[0] != quote_series("zinc")
    assert "export" in get_catalog().get(r.series[0]).group.lower()


def test_serie_historica_no_es_la_referencia_sin_periodo():
    from app.catalog.date_utils import parse_catalog_date

    top = sr.rank("superávit fiscal del gobierno", limit=1)[0]
    fin = parse_catalog_date(get_catalog().get(top.code).date_end) or ""
    assert fin >= "2015", (top.code, fin)
    # Con un periodo antiguo explícito, la histórica sí vale.
    antiguo = sr.rank("exportaciones", limit=1, period=("1925-01", "1925-12"))[0]
    assert (parse_catalog_date(get_catalog().get(antiguo.code).date_start) or "9999") <= "1925-12"


def test_lo_que_va_del_ano_es_un_periodo_explicito():
    assert orch._explicit_period("reservas en lo que va del año")
    desde, hasta = orch._detect_explicit_dates("reservas en lo que va del año")
    assert desde.endswith("-01") and hasta == orch._current_month()


def test_sigla_del_catalogo_esta_en_dominio():
    from app.nlq.domain_guard import pre_planning_refusal

    assert pre_planning_refusal("TIPMN", llm_available=False) is None
    assert pre_planning_refusal("¿Qué es la NASA?", llm_available=False) is not None


# ---------------------------------------------------------------------------
# Periodos en palabras y tipo de análisis
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto, meses", [
    ("reservas en los últimos nueve meses", 9),
    ("tipo de cambio de los últimos tres meses", 3),
])
def test_ultimos_n_meses_en_palabras(texto, meses):
    assert orch._detect_explicit_dates(texto) == (orch._months_ago(meses), orch._current_month())


@pytest.mark.parametrize("texto, esperado", [
    ("desempleo de marzo a agosto de 2023", ("2023-03", "2023-08")),
    ("IPC entre febrero y mayo de 2022", ("2022-02", "2022-05")),
    # Un año escrito manda sobre «los últimos doce meses» (variación a 12 meses).
    ("inflación de los últimos doce meses a junio de 2023", ("2023-06", "2023-06")),
])
def test_meses_de_un_mismo_ano(texto, esperado):
    assert orch._detect_explicit_dates(texto) == esperado


@pytest.mark.parametrize("texto, tipo", [
    ("¿Cuánto marcaron las reservas internacionales a fines de marzo de 2024?", "point"),
    ("tasa de referencia en noviembre de 2023", "point"),
    ("tipo de cambio diario en abril de 2024", "evolution"),
    ("tasa de referencia durante 2023", "evolution"),
])
def test_un_mes_concreto_es_un_valor_puntual(sin_openai, texto, tipo):
    r = _plan(texto)
    assert isinstance(r, orch.OrchestrationResult)
    assert r.analysis_type == tipo, (texto, r.analysis_type, r.date_from, r.date_to)
