"""Caché semántica de planes, conceptos 1:1, marco consolidado y latencia del plan.

Sin red ni BD: el LLM se simula con ``tests.llm_falso`` y la caché de planes usa un
almacén en memoria. Las frases son propias (no provienen de los conjuntos de evaluación).
"""

import asyncio

import pytest

from app.nlq import frame as fr
from app.nlq import llm_orchestrator as orch
from app.nlq import plan_cache
from app.nlq import retrieval_plan as rp
from app.nlq import selection as sel
from app.nlq import validation
from tests import llm_falso


def _plan(texto: str):
    return asyncio.run(orch.plan_query(texto))


def _frame(query: str, concepts: list[fr.Concept], period=("2024-01", "2024-12"), explicit=True):
    return fr.QueryFrame(query=query, concepts=concepts,
                         period=fr.PeriodSpec(period[0], period[1], explicit=explicit))


@pytest.fixture
def cache_memoria(monkeypatch):
    monkeypatch.setenv("PLAN_CACHE", "1")

    async def _sin_vector(_query):
        return None

    # Sin red: otra prueba puede haber cargado la clave de OpenAI en el proceso.
    monkeypatch.setattr(plan_cache, "query_vector", _sin_vector)
    store = plan_cache.MemoryStore()
    plan_cache.set_store(store)
    return store


# ---------------------------------------------------------------------------
# Configuración de la caché
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("valor, modo", [
    ("0", "off"), ("off", "off"), ("escritura", "escritura"), ("1", "lectura_escritura"),
])
def test_modo_de_la_cache_por_variable_de_entorno(monkeypatch, valor, modo):
    monkeypatch.setenv("PLAN_CACHE", valor)
    assert plan_cache.mode() == modo
    assert plan_cache.read_enabled() == (modo == "lectura_escritura")
    assert plan_cache.write_enabled() == (modo != "off")


def test_sin_variable_la_cache_esta_encendida(monkeypatch):
    monkeypatch.delenv("PLAN_CACHE", raising=False)
    assert plan_cache.mode() == "lectura_escritura"


# ---------------------------------------------------------------------------
# Pistas: similitud, calificadores y periodo
# ---------------------------------------------------------------------------

def _entry(query: str, concepts: list[dict], vector=None) -> plan_cache.PlanEntry:
    return plan_cache.PlanEntry(query=query, concepts=concepts, date_from="2021-01",
                                date_to="2025-12", vector=vector, namespace="app")


def _rec(text, codes, **quals):
    c = fr.Concept(text=text, mention=text, **quals)
    return plan_cache.concept_record(c, codes)


def test_pista_solo_con_calificadores_iguales(cache_memoria):
    cache_memoria.entries.append(_entry(
        "reservas internacionales netas del banco central",
        [_rec("reservas internacionales netas", ["PN00027MM"])],
    ))
    lookup = asyncio.run(plan_cache.search("reservas internacionales netas del banco central hoy"))
    assert lookup.entries, "Jaccard alto sin embeddings"
    igual = _frame("q", [fr.Concept(text="reservas internacionales netas")])
    assert [h.codes for h in plan_cache.hints_for(igual, lookup)] == [["PN00027MM"]]
    otra_moneda = _frame("q", [fr.Concept(text="reservas internacionales netas", currency="MN")])
    assert plan_cache.hints_for(otra_moneda, lookup) == []


def test_pista_descarta_series_sin_datos_en_el_periodo(cache_memoria):
    cache_memoria.entries.append(_entry(
        "consumo privado del peru", [_rec("consumo privado", ["PD39575DA"])],
    ))
    lookup = asyncio.run(plan_cache.search("consumo privado del peru"))
    frame = _frame("consumo privado del peru", [fr.Concept(text="consumo privado")],
                   period=("2024-01", "2024-12"))
    assert plan_cache.hints_for(frame, lookup) == []  # la serie anual termina en 2021


def test_similitud_coseno_bajo_el_umbral_no_cuenta(cache_memoria, monkeypatch):
    cache_memoria.entries.append(_entry("a", [_rec("tipo de cambio", ["PN01207PM"])], vector=[1.0, 0.0]))
    lookup = asyncio.run(plan_cache.search("b", vector=[0.6, 0.8]))  # coseno 0,6
    assert lookup.entries == []
    lookup = asyncio.run(plan_cache.search("b", vector=[0.99, 0.141]))  # coseno ≈ 0,99
    assert len(lookup.entries) == 1


def test_aplicar_pista_pone_la_serie_previa_al_frente():
    cc = rp.ConceptCandidates(concept=fr.Concept(text="tipo de cambio"),
                              candidates=[rp.Candidate("PN01210PM"), rp.Candidate("PN01207PM")],
                              pick=["PN01210PM"])
    plan_cache.apply_hints([cc], [plan_cache.CacheHint(0, ["PN01207PM"], 0.93, "dólar hoy")])
    assert cc.codes[:2] == ["PN01207PM", "PN01210PM"] and cc.candidates[0].origin == "cache"
    assert cc.pick == ["PN01210PM"], "similar pero no idéntica: decide la selección"
    plan_cache.apply_hints([cc], [plan_cache.CacheHint(0, ["PN01207PM"], 0.99, "dólar hoy")])
    assert cc.pick == ["PN01207PM"], "casi idéntica: pasa a ser la recomendada"


# ---------------------------------------------------------------------------
# Escritura: solo respuestas validadas
# ---------------------------------------------------------------------------

def _resultado(series, per_concept, frame):
    r = orch.OrchestrationResult(series=series, date_from="2021-01", date_to="2025-12",
                                 analysis_type="evolution", confidence=0.9, explanation="")
    r.trace = {"series_por_concepto": per_concept, "marco": frame.to_trace()}
    return r


def test_solo_se_guardan_planes_validados(cache_memoria):
    frame = _frame("tipo de cambio", [fr.Concept(text="tipo de cambio")])
    r = _resultado(["PN01207PM"], [["PN01207PM"]], frame)
    assert not asyncio.run(plan_cache.remember("tipo de cambio", r, ["PN01210PM"]))  # otra serie
    assert cache_memoria.entries == []
    assert asyncio.run(plan_cache.remember("tipo de cambio", r, ["PN01207PM"]))
    assert cache_memoria.entries[0].concepts[0]["codes"] == ["PN01207PM"]


def test_modo_escritura_guarda_pero_no_lee(monkeypatch):
    monkeypatch.setenv("PLAN_CACHE", "escritura")
    store = plan_cache.MemoryStore()
    plan_cache.set_store(store)
    frame = _frame("tipo de cambio", [fr.Concept(text="tipo de cambio")])
    asyncio.run(plan_cache.remember("tipo de cambio", _resultado(["PN01207PM"], [["PN01207PM"]], frame),
                                    ["PN01207PM"]))
    assert len(store.entries) == 1
    assert asyncio.run(plan_cache.search("tipo de cambio")).entries == []


def test_apagada_no_guarda(monkeypatch):
    monkeypatch.setenv("PLAN_CACHE", "0")
    store = plan_cache.MemoryStore()
    plan_cache.set_store(store)
    frame = _frame("tipo de cambio", [fr.Concept(text="tipo de cambio")])
    asyncio.run(plan_cache.remember("tipo de cambio", _resultado(["PN01207PM"], [["PN01207PM"]], frame),
                                    ["PN01207PM"]))
    assert store.entries == []


def test_archivo_persiste_entre_instancias(tmp_path):
    path = tmp_path / "planes.json"
    store = plan_cache.FileStore(path)
    asyncio.run(store.add(_entry("tipo de cambio", [_rec("tipo de cambio", ["PN01207PM"])], vector=[0.1, 0.2])))
    again = plan_cache.FileStore(path)
    assert [e.query for e in again.entries] == ["tipo de cambio"]
    assert again.entries[0].vector == [0.1, 0.2]


def test_el_planificador_usa_la_pista_en_la_seleccion(monkeypatch, cache_memoria):
    """Ruta con LLM: el plan validado de una consulta parecida llega al prompt de
    selección como señal (no se copia: decide el LLM entre las candidatas)."""
    monkeypatch.setenv("SELECTION_SKIP", "nunca")
    cache_memoria.entries.append(_entry(
        "como evoluciono el tipo de cambio interbancario este año",
        [_rec("tipo de cambio interbancario", ["PN01207PM"])],
    ))
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "tipo de cambio interbancario",
                                     "indicador": "tipo de cambio interbancario"}]),
        selection=llm_falso.first_candidates,
    ))
    r = _plan("como evoluciono el tipo de cambio interbancario en el año")
    assert isinstance(r, orch.OrchestrationResult) and r.series == ["PN01207PM"]
    prompt = next(c for c in fake.calls if c["kind"] == "seleccion_series")["messages"][-1]["content"]
    assert "Plan validado de una consulta parecida" in prompt
    assert r.trace["cache_planes"]["pistas"][0]["series"] == ["PN01207PM"]


# ---------------------------------------------------------------------------
# Marco consolidado (conceptos que el LLM añadió sin que la pregunta los nombre)
# ---------------------------------------------------------------------------

def test_un_indicador_nombrado_no_se_amplia_a_panorama():
    data = llm_falso.frame_data([
        {"mencion": "Consumo de harina de pescado", "indicador": "consumo de harina de pescado"},
        {"mencion": "Consumo de harina de pescado", "indicador": "exportaciones de harina de pescado"},
        {"mencion": "Consumo de harina de pescado", "indicador": "producción pesquera"},
    ], panorama=True)
    frame = fr.frame_from_llm_data("Consumo de harina de pescado", data)
    assert [c.text for c in frame.concepts] == ["consumo de harina de pescado"]
    assert not frame.overview and frame.adjustments


def test_conceptos_no_nombrados_se_descartan_si_la_pregunta_no_es_general():
    data = llm_falso.frame_data([
        {"mencion": "el subsector pecuario", "indicador": "PBI del subsector pecuario"},
        {"mencion": "producción de carne", "indicador": "producción de carne"},
    ])
    frame = fr.frame_from_llm_data("¿Cómo se desempeñó el subsector pecuario en 2023?", data)
    assert [c.text for c in frame.concepts] == ["PBI del subsector pecuario"]


def test_pregunta_general_conserva_la_descomposicion():
    data = llm_falso.frame_data([
        {"mencion": "la pesca", "indicador": "PBI pesca"},
        {"mencion": "la pesca", "indicador": "producción pesquera"},
    ], panorama=True)
    frame = fr.frame_from_llm_data("¿Cómo le va a la pesca?", data)
    assert len(frame.concepts) == 2


def test_porcentaje_del_pbi_es_tipo_de_valor_y_no_concepto():
    data = llm_falso.frame_data([
        {"mencion": "deuda pública", "indicador": "deuda pública"},
        {"mencion": "PBI", "indicador": "producto bruto interno"},
    ])
    frame = fr.frame_from_llm_data("Deuda pública como porcentaje del PBI en 2023", data)
    assert [c.text for c in frame.concepts] == ["deuda pública"]
    assert frame.concepts[0].value_kind == "porcentaje_pbi"


def test_conceptos_repetidos_se_quitan():
    data = llm_falso.frame_data([
        {"mencion": "sueldos", "indicador": "remuneraciones"},
        {"mencion": "salarios", "indicador": "remuneraciones"},
    ])
    frame = fr.frame_from_llm_data("sueldos y salarios", data)
    assert len(frame.concepts) == 1


# ---------------------------------------------------------------------------
# Series 1:1 con los conceptos
# ---------------------------------------------------------------------------

def _cc(text, candidates, pick, coverage=1.0):
    return rp.ConceptCandidates(
        concept=fr.Concept(text=text, mention=text, frequency="anual"),
        candidates=[rp.Candidate(c, coverage=coverage) for c in candidates], pick=list(pick),
    )


def test_serie_sin_datos_se_cambia_por_otra_del_mismo_concepto():
    frame = _frame("consumo privado e importaciones de bienes de consumo", [], period=("2023-01", "2024-12"))
    concepts = [
        _cc("consumo privado", ["PD39575DA", "PN00533MM", "PN02541AQ"], ["PD39575DA"]),
        _cc("importaciones de bienes de consumo", ["PN38719BM"], ["PN38719BM"]),
    ]
    per, notes = validation.assign_concept_series(
        frame, concepts, sel.Selection(codes=[["PD39575DA"], ["PN38719BM"]]))
    # Misma lectura («Consumo Privado» ⊂ «Demanda Interna - Consumo Privado»), con datos.
    assert per == [["PN02541AQ"], ["PN38719BM"]] and notes == []


def test_misma_serie_en_dos_conceptos_la_conserva_el_que_mejor_la_describe():
    frame = _frame("q", [], explicit=False)
    a = _cc("inflación esperada", ["PN01273PM", "PD12912AM"], [], coverage=0.4)
    a.candidates[1].coverage = 0.9
    b = _cc("inflación", ["PN01273PM"], ["PN01273PM"], coverage=1.0)
    per, notes = validation.assign_concept_series(
        frame, [a, b], sel.Selection(codes=[["PN01273PM"], ["PN01273PM"]]))
    assert per == [["PD12912AM"], ["PN01273PM"]] and notes == []


def test_concepto_sin_serie_queda_avisado():
    frame = _frame("q", [], explicit=False)
    a = _cc("tasa de la reserva federal", ["PD04722MM"], [], coverage=0.2)
    b = _cc("tipo de cambio", ["PN01207PM"], ["PN01207PM"])
    per, notes = validation.assign_concept_series(frame, [a, b], sel.Selection(codes=[[], ["PN01207PM"]]))
    assert per == [[], ["PN01207PM"]]
    assert notes and "reserva federal" in notes[0]


def test_dos_indicadores_se_comparan_aunque_el_llm_marque_panorama():
    frame = _frame("q", [fr.Concept(text="a"), fr.Concept(text="b")])
    frame.overview = True
    concepts = [rp.ConceptCandidates(concept=c) for c in frame.concepts]
    assert validation.decide_analysis(frame, concepts, sel.Selection(codes=[[], []]), 2) == "comparison"


# ---------------------------------------------------------------------------
# Latencia: selección omitida y recuperación especulativa
# ---------------------------------------------------------------------------

def test_seleccion_decisiva_solo_con_margen_y_un_concepto():
    frame = _frame("q", [fr.Concept(text="reservas internacionales netas")])
    cc = rp.ConceptCandidates(concept=frame.concepts[0], candidates=[rp.Candidate("PN00027MM", coverage=1.0)],
                              pick=["PN00027MM"], margin=0.3)
    assert sel.decisive_reason(frame, [cc]) == "ranker con margen"
    cc.margin = 0.02
    assert sel.decisive_reason(frame, [cc]) == ""
    cc.margin = 0.3
    otro = rp.ConceptCandidates(concept=fr.Concept(text="tipo de cambio"), pick=["PN01207PM"], margin=0.3)
    assert sel.decisive_reason(frame, [cc, otro]) == ""
    otro.candidates = [rp.Candidate("PN01207PM", coverage=1.0)]
    assert sel.decisive_reason(frame, [cc, otro]) == "ranker con margen", "cada concepto decisivo"
    otro.margin = 0.01
    assert sel.decisive_reason(frame, [cc, otro]) == ""
    cc.cache_hint = {"series": ["PN00028MM"], "similitud": 0.95}
    assert sel.decisive_reason(frame, [cc]) == "", "un plan similar distinto: decide el LLM"


def test_seleccion_omitida_ahorra_la_llamada(monkeypatch):
    monkeypatch.setenv("SELECTION_SKIP", "omitir")
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "reservas internacionales netas",
                                     "indicador": "reservas internacionales netas"}]),
        selection=llm_falso.first_candidates,
    ))
    r = _plan("reservas internacionales netas")
    assert isinstance(r, orch.OrchestrationResult) and r.series == ["PN00027MM"]
    assert fake.kinds() == ["marco_consulta"]
    assert r.trace["seleccion_decisiva"]["motivo"] == "ranker con margen"


def test_recuperacion_especulativa_se_reutiliza(monkeypatch):
    llamadas: list[list[str]] = []
    original = rp.hybrid_codes

    async def contada(texts, **kw):
        llamadas.append(list(texts))
        return await original(texts, **kw)

    monkeypatch.setattr(rp, "hybrid_codes", contada)
    spec = asyncio.run(rp.speculate("evolución de las reservas internacionales netas",
                                    with_plan_cache=False))
    assert llamadas and spec.texts[0] == "evolución de las reservas internacionales netas"
    llamadas.clear()
    frame = _frame("evolución de las reservas internacionales netas",
                   [fr.Concept(text="reservas internacionales netas", mention="reservas internacionales netas")],
                   explicit=False)
    res = asyncio.run(rp.retrieve_candidates(frame, speculative=spec))
    assert res.concepts[0].pick == ["PN00027MM"]
    # La mención coincide con la que extrajeron las reglas, o el único concepto reutiliza
    # los densos de la pregunta: no hay una segunda ronda de embeddings.
    assert all(not t or len(t) == 1 for t in llamadas)
    assert res.metrics["especulativa"]["nuevos"] == 0


# ---------------------------------------------------------------------------
# Modo sin LLM: temas por la jerarquía del catálogo
# ---------------------------------------------------------------------------

@pytest.fixture
def sin_openai(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()
    yield


def test_foco_formado_por_pares_de_etiquetas_del_catalogo_esta_en_dominio():
    from app.nlq.domain_guard import _names_catalog_label_pair

    assert _names_catalog_label_pair("¿Cómo les va a los fondos mutuos?")
    assert not _names_catalog_label_pair("¿Cuál es el horario de los fondos mutuos?")
    assert not _names_catalog_label_pair("receta de pastel de chocolate")


def test_de_que_manera_no_se_corrige_a_minera():
    from app.nlq.typos import correct_query_typos

    assert "minera" not in correct_query_typos("¿De qué manera crece la liquidez del banco central?")


def test_pregunta_general_sobre_un_departamento_da_sus_indicadores(sin_openai):
    from app.catalog.metadata_catalog import get_catalog

    r = _plan("¿Cómo le va a la economía de Cusco?")
    assert isinstance(r, orch.OrchestrationResult) and len(r.series) >= 2
    assert all(get_catalog().get(c).is_regional for c in r.series)


def test_adjetivo_agente_equivale_al_sustantivo_de_accion():
    from app.catalog import series_ranker as sr

    assert "construccion" in sr._expand(sr.get_index(), "constructora")
    assert "exportacion" in sr._expand(sr.get_index(), "exportadora")


def test_plan_sin_vector_se_compara_por_jaccard_aunque_la_consulta_tenga_vector(cache_memoria):
    cache_memoria.entries.append(_entry(
        "reservas internacionales netas del banco central",
        [_rec("reservas internacionales netas", ["PN00027MM"])],
    ))
    lookup = asyncio.run(plan_cache.search(
        "reservas internacionales netas del banco central hoy", vector=[0.1, 0.2, 0.3]))
    assert lookup.entries
