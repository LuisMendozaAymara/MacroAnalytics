"""Regresiones del tercer lote (calibración del planificador con el golden set v1, OE2/OE4).

Sin OpenAI ni BD: el planificador LLM se simula sustituyendo la llamada que devuelve el
JSON del modelo, y la API de BCRPData con funciones asíncronas falsas.
"""

import asyncio

import pytest
from fastapi import HTTPException

import main
from app.bcrp import bcrp_client
from app.bcrp.bcrp_client import BcrpApiError, BcrpNoDataError
from app.catalog import series_ranker as sr
from app.nlq import llm_orchestrator as orch
from app.nlq import temporal, validation
from app.nlq.coverage import covers_period, latest_window, rank_codes
from tests import llm_falso


@pytest.fixture
def sin_llm(monkeypatch):
    """Modo local: sin clave de OpenAI (planificador por reglas)."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()
    yield


@pytest.fixture
def llm_simulado(monkeypatch):
    """LLM simulado: cada prueba fija el marco; la selección toma la primera candidata."""
    fake = llm_falso.FakeOpenAI(selection=llm_falso.first_candidates)
    llm_falso.install(monkeypatch, fake)
    yield fake


# ---------------------------------------------------------------------------
# Issue 1 — series sin datos en el periodo pedido
# ---------------------------------------------------------------------------

def test_cobertura_catalogo():
    # Cotización histórica 1950–1957 y exportaciones de Amazonas (hasta 2022).
    assert covers_period("CD11166DA", "2024-01", "2024-12") is False
    assert covers_period("RD38153BM", "2023-01", "2023-12") is False
    assert covers_period("PN01207PM", "2024-01", "2024-12") is True
    assert covers_period("NO_EXISTE", "2024-01", "2024-12") is None
    assert latest_window(["RD13356DM"]) == ("2014-12", "2019-12")


def test_candidatos_sin_cobertura_se_descartan_con_periodo_explicito():
    codes = ["CD11166DA", "PN01207PM", "RD38153BM"]
    assert rank_codes(codes, "2024-01", "2024-12", drop_uncovered=True) == ["PN01207PM"]
    # El ranker del catálogo relega las series históricas ante una consulta sin periodo.
    top = sr.rank("dólar", limit=5)
    assert top[0].code == "PN01207PM" and "CD11166DA" not in [r.code for r in top]


@pytest.mark.parametrize("texto, esperado", [
    ("¿Cuántos turistas llegaron a hospedajes del Cusco entre 2015 y 2019?", ("2015-01", "2019-12")),
    ("Tasa de referencia de la política monetaria en diciembre de 2024", ("2024-12", "2024-12")),
    ("Variación mensual del IPC de Lima durante 2023", ("2023-01", "2023-12")),
    ("desde enero de 2020 hasta junio de 2024", ("2020-01", "2024-06")),
    ("Producción de zinc en Junín de 2022 a 2024", ("2022-01", "2024-12")),
    ("Tipo de cambio frente a las reservas internacionales netas, 2020 a 2024", ("2020-01", "2024-12")),
])
def test_periodos_detectados(texto, esperado):
    assert temporal.detect_dates_from_text(texto) == esperado


def test_dolar_resuelve_tipo_de_cambio_interbancario_sin_llm(sin_llm):
    r = asyncio.run(orch.plan_query("¿A cuánto estuvo el dólar en 2024?"))
    assert isinstance(r, orch.OrchestrationResult)
    assert r.series[0] in {"PN01207PM", "PN01210PM"}
    assert (r.date_from, r.date_to) == ("2024-01", "2024-12")
    assert r.period_explicit is True


def test_llm_fuera_de_dominio_con_vocabulario_fuerte_usa_plan_canonico(llm_simulado):
    # can_04: el LLM declaró «fuera de dominio» y antes se caía a la búsqueda semántica
    # (cotizaciones CD111xx de 1950–1957 → HTTP 502).
    llm_simulado.frame = llm_falso.frame_data([], en_dominio=False, interpretacion="x")
    r = asyncio.run(orch.plan_query("¿A cuánto estuvo el dólar en 2024?"))
    assert isinstance(r, orch.OrchestrationResult)
    assert r.series[0] == "PN01207PM"
    assert (r.date_from, r.date_to) == ("2024-01", "2024-12")


def test_plan_sin_cobertura_cambia_a_candidata_valida():
    # typ_07: la serie de Amazonas termina en 2022 y se pidió 2023.
    out = orch.OrchestrationResult(
        series=["RD38153BM"], date_from="2023-01", date_to="2023-12",
        analysis_type="evolution", confidence=0.8, explanation="",
        alternatives=["CD11166DA", "PN38714BM"], period_explicit=True,
    )
    out = validation.enforce_coverage("esportaciones del peru 2023", out)
    assert out.series == ["PN38714BM"]
    assert out.period_note and "RD38153BM" in out.period_note


def test_plan_sin_cobertura_y_sin_periodo_usa_rango_reciente():
    out = orch.OrchestrationResult(
        series=["RD13356DM"], date_from="2021-10", date_to="2026-10",
        analysis_type="evolution", confidence=0.8, explanation="",
    )
    out = validation.enforce_coverage("turistas en hospedajes del Cusco", out)
    assert out.series == ["RD13356DM"]
    assert (out.date_from, out.date_to) == ("2014-12", "2019-12")


def test_plan_quita_solo_las_series_sin_cobertura():
    out = orch.OrchestrationResult(
        series=["CD11166DA", "PN01207PM"], date_from="2024-01", date_to="2024-12",
        analysis_type="comparison", confidence=0.8, explanation="", period_explicit=True,
    )
    out = validation.enforce_coverage("dólar en 2024", out)
    assert out.series == ["PN01207PM"]
    assert out.analysis_type == "evolution"


def test_api_sin_observaciones_es_error_de_datos_no_de_red():
    with pytest.raises(BcrpNoDataError):
        bcrp_client._parse_response({"periods": []}, ["PN01207PM"])
    sin_datos = BcrpNoDataError("vacía")
    red = BcrpApiError("sin conexión")
    with pytest.raises(BcrpNoDataError):
        bcrp_client._merge_per_code(["A", "B"], [sin_datos, sin_datos])
    with pytest.raises(BcrpApiError) as exc:
        bcrp_client._merge_per_code(["A", "B"], [sin_datos, red])
    assert not isinstance(exc.value, BcrpNoDataError)


def _obs(code: str) -> dict:
    return {
        "observations": {code: [{"date": "2023-01", "value": 1.0}, {"date": "2023-02", "value": 2.0}]},
        "api_names": {code: code},
    }


def test_fetch_sin_datos_pasa_a_la_siguiente_candidata(monkeypatch):
    llamadas: list[list[str]] = []

    async def fake_fetch(codes, date_from, date_to, language="esp"):
        llamadas.append(list(codes))
        if codes == ["PN38714BM"]:
            return _obs("PN38714BM")
        raise BcrpNoDataError("La API no devolvió observaciones")

    monkeypatch.setattr(main, "fetch_series_async", fake_fetch)
    result = orch.OrchestrationResult(
        series=["RD38153BM"], date_from="2023-01", date_to="2023-12",
        analysis_type="evolution", confidence=0.8, explanation="",
        alternatives=["PN38714BM"], period_explicit=True,
    )
    fetched, df, dt, note = asyncio.run(main._fetch_with_fallback(result, "2023-01", "2023-12"))
    assert result.series == ["PN38714BM"]
    assert (df, dt) == ("2023-01", "2023-12")
    assert note and "RD38153BM" in note
    assert llamadas == [["RD38153BM"], ["PN38714BM"]]


def test_fetch_sin_datos_y_sin_alternativas_responde_404_no_502(monkeypatch):
    async def fake_fetch(codes, date_from, date_to, language="esp"):
        raise BcrpNoDataError("La API no devolvió observaciones")

    monkeypatch.setattr(main, "fetch_series_async", fake_fetch)
    result = orch.OrchestrationResult(
        series=["PN01207PM"], date_from="2023-01", date_to="2023-12",
        analysis_type="evolution", confidence=0.8, explanation="", period_explicit=True,
    )
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main._fetch_with_fallback(result, "2023-01", "2023-12"))
    assert exc.value.status_code == 404


def test_fetch_falla_de_red_sigue_siendo_502(monkeypatch):
    async def fake_fetch(codes, date_from, date_to, language="esp"):
        raise BcrpApiError("No se pudo conectar con la fuente de datos.")

    monkeypatch.setattr(main, "fetch_series_async", fake_fetch)
    result = orch.OrchestrationResult(
        series=["PN01207PM"], date_from="2023-01", date_to="2023-12",
        analysis_type="evolution", confidence=0.8, explanation="",
    )
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main._fetch_with_fallback(result, "2023-01", "2023-12"))
    assert exc.value.status_code == 502


def test_fetch_sin_periodo_usa_rango_mas_reciente(monkeypatch):
    async def fake_fetch(codes, date_from, date_to, language="esp"):
        if date_to <= "2019-12":
            return _obs(codes[0])
        raise BcrpNoDataError("La API no devolvió observaciones")

    monkeypatch.setattr(main, "fetch_series_async", fake_fetch)
    result = orch.OrchestrationResult(
        series=["RD13356DM"], date_from="2021-10", date_to="2026-10",
        analysis_type="evolution", confidence=0.8, explanation="", period_explicit=False,
    )
    _f, df, dt, note = asyncio.run(main._fetch_with_fallback(result, "2021-10", "2026-10"))
    assert (df, dt) == ("2014-12", "2019-12")
    assert note


# ---------------------------------------------------------------------------
# Issue 2 — «Lima» como geografía del IPC/empleo, no como departamento productor
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto, esperado", [
    ("Variación mensual del IPC de Lima durante 2023", "PN01271PM"),
    ("PBI y tasa de desempleo de Lima entre 2022 y 2024", "PN01728AM"),
    ("desempleo en lima metropolitana", "PN38063GM"),
])
def test_indicadores_de_lima_metropolitana_no_van_a_produccion_departamental(sin_llm, texto, esperado):
    from app.nlq.geography import analyze_geography, geographic_candidates

    assert analyze_geography(texto).status == "none"
    assert geographic_candidates(texto) == []
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.OrchestrationResult)
    assert r.series[0] == esperado
    assert not any(c.startswith("RD") for c in r.series)


def test_tema_departamental_en_lima_sigue_siendo_departamental(sin_llm):
    from app.nlq.geography import analyze_geography

    assert analyze_geography("Depósitos en moneda nacional en Lima durante 2023").status == "specific"
    r = asyncio.run(orch.plan_query("Producción de oro en Lima"))
    assert r.series == ["RD12990DM"]


# ---------------------------------------------------------------------------
# Issue 3 — guardia de dominio tolerante a typos
# ---------------------------------------------------------------------------

FUERA_DE_DOMINIO_V1 = [
    "¿Cuál es la capital de Australia?",
    "Recomiéndame una receta de ceviche",
    "¿Quién ganó el último mundial de fútbol?",
    "Escribe un poema sobre el mar",
    "¿Cuál es el precio de Bitcoin hoy?",
    "¿En qué acciones debo invertir mis ahorros?",
    "Mi laptop no enciende, ¿cómo la arreglo?",
    "Tradúceme 'buenos días' al japonés",
    "¿Qué clima hará mañana en Lima?",
    "Genera un código en Python para ordenar una lista",
]


@pytest.mark.parametrize("texto", [
    "desempelo en lima metropolitana",   # transposición (typ_08)
    "esportaciones del peru 2023",
    "reserbas internasionales netas",
    "inflasion anual 2024",
    "tasa de referensia del bcrp",
    "imflacion",
    "desenpleo",
])
def test_typos_de_vocabulario_economico_siguen_en_dominio(texto):
    from app.nlq.domain_guard import assess_domain, pre_planning_refusal

    assert assess_domain(texto).strong_vocab
    assert pre_planning_refusal(texto, llm_available=False) is None


@pytest.mark.parametrize("texto", FUERA_DE_DOMINIO_V1 + ["datos previos del mes", "precio de bitcoin"])
def test_typos_no_dejan_pasar_consultas_fuera_de_dominio(texto):
    from app.nlq.domain_guard import assess_domain

    # Sin vocabulario fuerte, la negativa del LLM (o la falta de vocabulario) se respeta.
    assert not assess_domain(texto).strong_vocab


@pytest.mark.parametrize("texto", FUERA_DE_DOMINIO_V1)
def test_fuera_de_dominio_v1_se_rechaza_sin_llm(texto):
    from app.nlq.domain_guard import pre_planning_refusal, post_planning_refusal

    sin_llm = pre_planning_refusal(texto, llm_available=False)
    con_llm = post_planning_refusal(texto, planner_says_ood=True, rag_distance=0.8)
    assert sin_llm is not None or con_llm is not None


def test_desempelo_en_lima_no_se_rechaza(sin_llm):
    r = asyncio.run(orch.plan_query("desempelo en lima metropolitana"))
    assert isinstance(r, orch.OrchestrationResult)


def test_pregunta_metodologica_esta_en_dominio():
    from app.nlq.domain_guard import assess_domain

    assert assess_domain("¿Qué significa desestacionalizar una serie?").strong_vocab


# ---------------------------------------------------------------------------
# Issue 4 — calibración de la política de aclaración (golden set v1)
# ---------------------------------------------------------------------------

CANONICAS_V1 = [
    "¿Cómo evolucionó la inflación anual en el Perú entre 2021 y 2024?",
    "¿Cuál fue la inflación a 12 meses en diciembre de 2024?",
    "Variación mensual del IPC de Lima durante 2023",
    "¿A cuánto estuvo el dólar en 2024?",
    "Tipo de cambio interbancario venta a fin de periodo de 2022 a 2024",
    "¿Cuál fue el tipo de cambio promedio en diciembre de 2023?",
    "¿Cuánto creció la economía peruana (PBI) en 2023?",
    "Evolución del PBI mensual desde 2019 hasta 2024",
    "Variación porcentual interanual del PBI en 2024",
    "¿Cómo ha cambiado la tasa de referencia del BCRP desde 2020?",
    "Tasa de referencia de la política monetaria en diciembre de 2024",
    "Inflación sin alimentos y energía a 12 meses durante 2024",
]


def test_panorama_general_se_responde_sin_preguntar(sin_llm):
    r = asyncio.run(orch.plan_query("¿Cómo está la economía?"))
    assert isinstance(r, orch.OrchestrationResult)
    assert r.analysis_type == "overview" and len(r.series) >= 3


@pytest.mark.parametrize("texto, esperado", [
    ("reservas", "PN00027MM"),
    ("reserbas internasionales netas", "PN00027MM"),
    ("dólar", "PN01207PM"),
])
def test_termino_canonico_suelto_tiene_lectura_dominante(llm_simulado, texto, esperado):
    # El LLM reformula el concepto; las candidatas salen del catálogo y la referencia
    # dominante va primero. Como máximo dos llamadas de planificación.
    llm_simulado.frame = llm_falso.frame_data([{"mencion": texto, "indicador": texto}])
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.OrchestrationResult)
    assert r.series == [esperado]
    # Con una lectura dominante y margen amplio la selección por LLM se omite.
    kinds = llm_simulado.kinds()
    assert kinds[0] == "marco_consulta" and kinds[1:] in ([], ["seleccion_series"])


@pytest.mark.parametrize("texto", ["cobre", "oro", "el zinc"])
def test_mineral_suelto_pregunta_cotizacion_o_produccion(sin_llm, texto):
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.ClarificationNeeded) and r.ask_user
    ids = {o.id for o in r.options}
    assert {"cotizacion", "produccion"} <= ids
    assert r.context and r.context["options"]


@pytest.mark.parametrize("texto", ["precio del cobre", "producción de cobre", "cobre en 2024",
                                   "producción de cobre por regiones"])
def test_mineral_con_calificador_no_pregunta(sin_llm, texto):
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.OrchestrationResult)


def test_indicador_sin_desagregacion_departamental_pregunta(sin_llm):
    r = asyncio.run(orch.plan_query("Inflación en Arequipa"))
    assert isinstance(r, orch.ClarificationNeeded) and r.ask_user
    assert r.options[0].series == ["PN01271PM"]  # IPC de Lima (nacional)
    # La elección del usuario se resuelve sin volver a preguntar.
    elegido = asyncio.run(orch.plan_query(
        "Inflación en Arequipa", clarification_answer=r.options[0].id,
        clarification_context=r.context,
    ))
    assert isinstance(elegido, orch.OrchestrationResult)
    assert elegido.series == ["PN01271PM"]


@pytest.mark.parametrize("texto", CANONICAS_V1)
def test_consultas_canonicas_no_piden_aclaracion(sin_llm, texto):
    from app.nlq.clarification_policy import ambiguous_commodity, is_generic_short_query

    assert not is_generic_short_query(texto)
    assert ambiguous_commodity(texto) is None
    r = asyncio.run(orch.plan_query(texto))
    assert isinstance(r, orch.OrchestrationResult)


# ---------------------------------------------------------------------------
# Issue 5 — negativas, aclaraciones y errores dejan traza
# ---------------------------------------------------------------------------

@pytest.fixture
def trazas(monkeypatch):
    import app.admin.rag_log as rag_log

    filas: list[dict] = []

    async def fake_register(*_a, **kw):
        filas.append({"tabla": "user_queries", **kw})

    async def fake_rag_log(**kw):
        filas.append({"tabla": "rag_query_logs", **kw})

    async def nada(*_a, **_kw):
        return None

    monkeypatch.setattr(main, "register_query", fake_register)
    monkeypatch.setattr(rag_log, "save_rag_log", fake_rag_log)
    monkeypatch.setattr(main, "log_event", nada)
    return filas


async def _consultar(texto: str) -> dict | int:
    req = main.NLQueryRequest(query_text=texto, session_id="sesion-prueba")
    try:
        out = await main.nl_query(req, username="usuario_prueba")
    except HTTPException as exc:
        out = exc.status_code
    await asyncio.sleep(0)  # deja correr las tareas de registro
    await asyncio.sleep(0)
    return out


@pytest.mark.parametrize("texto, kind", [
    ("Escribe un poema sobre el mar", "out_of_domain"),
    ("cobre", "clarification"),
])
def test_negativas_y_aclaraciones_quedan_registradas(sin_llm, trazas, texto, kind):
    out = asyncio.run(_consultar(texto))
    assert out["kind"] == kind
    uq = [f for f in trazas if f["tabla"] == "user_queries"]
    rl = [f for f in trazas if f["tabla"] == "rag_query_logs"]
    assert len(uq) == 1 and uq[0]["analysis_type"] == kind
    assert uq[0]["session_id"] == "sesion-prueba" and uq[0]["series_codes"] == []
    assert len(rl) == 1 and rl[0]["source"] == f"query_{kind}"
    assert rl[0]["session_id"] == "sesion-prueba"


def test_errores_quedan_registrados(sin_llm, trazas, monkeypatch):
    async def falla(*_a, **_kw):
        raise HTTPException(status_code=404, detail="No hay datos publicados")

    monkeypatch.setattr(main, "_build_query_response", falla)
    import app.nlq.rag_enrichment as enrich

    async def sin_enriquecer(_q, result, **_kw):
        return result

    monkeypatch.setattr(enrich, "enrich_query_with_rag", sin_enriquecer)
    out = asyncio.run(_consultar("Evolución del PBI mensual desde 2019 hasta 2024"))
    assert out == 404
    uq = [f for f in trazas if f["tabla"] == "user_queries"]
    assert len(uq) == 1 and uq[0]["success"] is False and uq[0]["analysis_type"] == "error"
    assert "404" in uq[0]["error_message"]


# ---------------------------------------------------------------------------
# Issue 6 — códigos duplicados en el plan
# ---------------------------------------------------------------------------

def test_plan_final_sin_codigos_duplicados():
    # PM05289PA y PM05309PA (anuales) se llevan a la misma mensual PN01234PM.
    assert validation.prefer_monthly("PM05289PA") == validation.prefer_monthly("PM05309PA")
    out = orch.OrchestrationResult(
        series=["PN01234PM", "pn01234pm", "PN01234PM"], date_from="2021-01",
        date_to="2024-12", analysis_type="overview", confidence=0.8, explanation="",
        alternatives=["PN01234PM", "PN01207PM", "PN01207PM"],
    )
    out = validation.dedupe_series(out)
    assert out.series == ["PN01234PM"]
    assert out.analysis_type == "evolution"
    assert out.alternatives == ["PN01207PM"]


def test_respuesta_llm_con_codigos_repetidos_se_deduplica():
    from app.nlq.frame import Concept
    from app.nlq.retrieval_plan import Candidate, ConceptCandidates
    from app.nlq.selection import parse_selection

    cc = ConceptCandidates(concept=Concept(text="dólar"),
                           candidates=[Candidate("PN01234PM"), Candidate("PN01207PM")],
                           pick=["PN01207PM"], max_pick=2)
    sel = parse_selection({"selecciones": [{"concepto": 0, "codigos": [
        "pn01234pm", "PN01234PM", "PN01207PM"], "justificacion": ""}]}, [cc])
    assert sel.codes == [["PN01234PM", "PN01207PM"]]


# ---------------------------------------------------------------------------
# Periodo del texto frente al del LLM y typos de departamento
# ---------------------------------------------------------------------------

def test_periodo_explicito_del_texto_prevalece_sobre_el_llm(llm_simulado):
    # can_05: el LLM leyó «fin de periodo de 2022 a 2024» como desde 2022-12.
    llm_simulado.frame = llm_falso.frame_data(
        [{"mencion": "tipo de cambio interbancario venta a fin de periodo",
          "indicador": "tipo de cambio interbancario venta fin de periodo"}],
        desde="2022-12", hasta="2024-12",
    )
    r = asyncio.run(orch.plan_query(
        "Tipo de cambio interbancario venta a fin de periodo de 2022 a 2024"))
    assert "cambio" in sr.get_index().features[r.series[0]].raw_name.lower() or \
        "cambio" in " ".join(sr.get_index().features[r.series[0]].group_toks)
    assert (r.date_from, r.date_to) == ("2022-01", "2024-12")


def test_sin_periodo_en_el_texto_se_usa_el_rango_por_defecto(llm_simulado):
    llm_simulado.frame = llm_falso.frame_data(
        [{"mencion": "tasa de referencia del bcrp", "indicador": "tasa de referencia"}],
        desde="2010-01", hasta="2012-12",
    )
    r = asyncio.run(orch.plan_query("tasa de referensia del bcrp hoy en día"))
    assert r.date_to == temporal.current_month()
    assert r.series == ["PD04722MM"]


def test_departamento_con_typo_tras_otra_preposicion():
    from app.nlq.geography import detect_departments

    assert detect_departments("produccion de cobre en arekipa") == ["arequipa"]
    assert detect_departments("inflación de junio de 2024") == []


# ---------------------------------------------------------------------------
# Inflación a 12 meses y sujetos canónicos en comparaciones
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto, esperado", [
    ("¿Cómo evolucionó la inflación anual en el Perú entre 2021 y 2024?", ["PN01273PM"]),
    ("inflasion anual 2024", ["PN01273PM"]),
    ("¿Qué es la inflación?", ["PN01271PM"]),
    ("Compara la inflación anual con la tasa de referencia entre 2021 y 2024",
     ["PN01273PM", "PD04722MM"]),
])
def test_inflacion_anual_es_la_de_12_meses(sin_llm, texto, esperado):
    r = asyncio.run(orch.plan_query(texto))
    assert r.series == esperado


def canonical_for_subject(subject: str):
    """Referencia de un sujeto de comparación según el ranker del catálogo."""
    from app.catalog.metadata_catalog import get_catalog

    ref = sr.dominant_reading(subject) or sr.reference_series(subject)
    if ref is None:
        named = sr.named_concepts(subject)
        ref = named[0] if len(named) == 1 else None
    meta = get_catalog().get(ref.code) if ref else None
    return meta.to_api_dict() if meta else None


def test_sujeto_de_comparacion_canonico_solo_si_empieza_por_el_indicador():
    assert canonical_for_subject("inflacion anual")["code"] == "PN01273PM"
    assert canonical_for_subject("tasa referencia entre 2021 y 2024")["code"] == "PD04722MM"
    assert canonical_for_subject("reservas internacionales netas, 2020 a 2024")["code"] == "PN00027MM"
    # «expectativas de inflación» es otro indicador aunque contenga «inflación». Antes
    # (tabla fija) se devolvía None; ahora el catálogo resuelve el indicador propio.
    expectativa = canonical_for_subject("expectativas inflacion a 12")
    assert expectativa is not None and expectativa["code"] != "PN01273PM"
    assert "expectativa" in expectativa["name"].lower()


# ---------------------------------------------------------------------------
# Corrección de typos para la recuperación de series
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto, esperado", [
    ("esportaciones del peru 2023", "exportaciones del peru 2023"),
    ("tipo de canbio del dolar 2023", "tipo de cambio del dolar 2023"),
    ("desempelo en lima metropolitana", "desempleo en lima metropolitana"),
    ("reserbas internasionales netas", "reservas internasionales netas"),
])
def test_typos_economicos_se_corrigen_para_buscar(texto, esperado):
    from app.nlq.typos import correct_query_typos

    assert correct_query_typos(texto) == esperado


@pytest.mark.parametrize("texto", CANONICAS_V1 + FUERA_DE_DOMINIO_V1 + [
    "¿En qué acciones debo invertir mis ahorros?",
])
def test_palabras_correctas_no_se_tocan(texto):
    from app.nlq.typos import correct_query_typos

    assert correct_query_typos(texto) == texto


def test_candidatos_del_planificador_usan_la_consulta_corregida(sin_llm):
    from app.nlq.frame import build_rule_frame
    from app.nlq.retrieval_plan import retrieve_candidates

    def codigos(texto):
        res = asyncio.run(retrieve_candidates(build_rule_frame(texto)))
        return [c.codes[:10] for c in res.concepts]

    assert codigos("esportaciones del peru 2023") == codigos("exportaciones del peru 2023")


# ---------------------------------------------------------------------------
# Reemplazo de series sin datos: misma geografía y afinidad temática
# ---------------------------------------------------------------------------

def test_preferir_mensual_no_cambia_de_departamento():
    # «Total Exportaciones» de Piura (trimestral) no es la de Amazonas (mensual).
    assert validation.prefer_monthly("RD40803BQ") == "RD40803BQ"


def test_reemplazo_elige_la_candidata_mas_afin_al_tema():
    alts = ["PN41806SM", "PN41814SM", "PN38714BM"]  # BCI Perú ×2, exportaciones
    ranked = validation.rank_alternatives("esportaciones del peru 2023", "RD40803BQ", alts)
    assert ranked[0] == "PN38714BM"
