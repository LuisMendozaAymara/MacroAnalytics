"""Planificador por etapas: marco tipado, periodos por la API, selección restringida.

El LLM se simula con ``tests.llm_falso`` (salidas estructuradas por nombre de esquema);
no hay red ni BD. Las frases de prueba son propias (no provienen de ningún conjunto de
evaluación).
"""

import asyncio
import json
from datetime import date

import pytest

import app.analysis.rag as rag
from app.catalog import series_ranker as sr
from app.catalog.metadata_catalog import get_catalog
from app.nlq import frame as fr
from app.nlq import llm_orchestrator as orch
from app.nlq import temporal
from tests import llm_falso


@pytest.fixture
def cache_temporal(tmp_path, monkeypatch):
    """Caché de periodos aislada en un archivo temporal (sin BD)."""
    monkeypatch.setattr(temporal, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(temporal, "CACHE_FILE", tmp_path / "periodos.json")
    monkeypatch.setattr(temporal, "_MEMO", {})  # sin copia en memoria entre pruebas
    return tmp_path / "periodos.json"


@pytest.fixture
def sin_openai(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()
    yield


def _plan(texto: str):
    return asyncio.run(orch.plan_query(texto))


def _periodo_web(desde="2016-07", hasta="2018-03", en_curso=False, etiqueta="Gobierno de prueba"):
    return {"resoluble": True, "etiqueta": etiqueta, "desde": desde, "hasta": hasta,
            "en_curso": en_curso, "confianza": 0.9,
            "fuentes": [{"titulo": "Fuente", "url": "https://ejemplo.org/gobierno",
                         "desde": desde, "hasta": hasta}], "nota": ""}


# ---------------------------------------------------------------------------
# Etapa 1 — reglas del idioma y expresiones que dependen de una entidad
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto, esperado", [
    ("recaudación durante la gestión de la ministra de economía anterior",
     "durante la gestion de la ministra de economia anterior"),
    ("exportaciones desde que asumió el actual presidente",
     "desde que asumio el actual presidente"),
    ("¿cómo cayó la producción durante la cuarentena?", "durante la cuarentena"),
    ("pesca tras el fenómeno El Niño costero", "tras el fenomeno el nino costero"),
    ("inflación bajo el actual gobierno", "bajo el actual gobierno"),
])
def test_expresion_de_entidad_se_reconoce_sin_listas(texto, esperado):
    assert temporal.find_entity_period_expression(texto) == esperado
    # No es una fecha que el idioma fije por sí solo.
    assert temporal.detect_explicit_dates(texto) is None


@pytest.mark.parametrize("texto", [
    "ingresos del gobierno general en 2023",
    "gasto no financiero del gobierno central",
    "inversión de los gobiernos regionales",
])
def test_conceptos_del_catalogo_con_gobierno_no_son_periodos(texto):
    assert temporal.find_entity_period_expression(texto) is None


def test_decadas_y_meses_sin_ano_son_reglas_del_idioma():
    assert temporal.detect_explicit_dates("precios en los años ochenta") == ("1980-01", "1989-12")
    assert temporal.detect_explicit_dates("la década de 1990") == ("1990-01", "1999-12")
    desde, hasta = temporal.detect_explicit_dates("tasa interbancaria desde marzo")
    assert desde.endswith("-03") and hasta == temporal.current_month()
    assert desde <= hasta


def test_frecuencia_en_locuciones_no_es_un_concepto():
    intent = sr.parse_query("tipo de cambio día por día en mayo de 2024")
    assert intent.frequency == "diaria"
    assert all("dia" not in g.text for g in intent.groups)
    assert sr.parse_query("cotización del oro mes a mes").frequency == "mensual"


def test_marco_por_reglas_tipado(sin_openai):
    frame = fr.build_rule_frame("Crédito al sector privado en dólares frente a la inflación desde 2020")
    assert frame.source == "reglas" and frame.relation == "comparar"
    assert frame.period.explicit and frame.period.date_from == "2020-01"
    assert len(frame.concepts) == 2
    credito = next(c for c in frame.concepts if "credito" in sr.norm(c.text))
    assert credito.currency == "ME"


# ---------------------------------------------------------------------------
# Etapa 1 con LLM — salida estructurada estricta
# ---------------------------------------------------------------------------

def test_esquema_del_marco_es_estricto_y_sin_codigos():
    def revisar(schema):
        if schema.get("type") == "object":
            assert schema.get("additionalProperties") is False
            assert set(schema["required"]) == set(schema["properties"])
            for sub in schema["properties"].values():
                revisar(sub)
        elif schema.get("type") == "array":
            revisar(schema["items"])

    revisar(fr.FRAME_SCHEMA)
    texto = json.dumps(fr.FRAME_SCHEMA, ensure_ascii=False) + fr.FRAME_SYSTEM
    assert "series" not in fr.FRAME_SCHEMA["properties"]
    assert not any(n in texto for n in ("Vizcarra", "Humala", "Boluarte", "PN0", "PD0"))


def test_marco_del_llm_se_valida(monkeypatch):
    data = llm_falso.frame_data([
        {"mencion": "morosidad de la banca", "indicador": "cartera atrasada empresas bancarias",
         "moneda": "XX", "frecuencia": "semanal", "tipo_valor": "nivel",
         "departamentos": ["Áncash", "Gotham"]},
    ], relacion="otra", tipo="raro", desde="2024-02", hasta="2023-01")
    frame = fr.frame_from_llm_data("morosidad de la banca en Áncash entre 2023 y 2024", data)
    c = frame.concepts[0]
    assert c.currency == "" and c.frequency == "" and c.value_kind == "nivel"
    assert c.departments == ["ancash"]  # «Gotham» no es un departamento del catálogo
    assert frame.relation == "" and frame.analysis_type == ""
    # Las fechas que fija el idioma mandan sobre las del modelo.
    assert (frame.period.date_from, frame.period.date_to) == ("2023-01", "2024-12")


# ---------------------------------------------------------------------------
# Periodo por la API (búsqueda web) + caché persistente
# ---------------------------------------------------------------------------

def test_periodo_de_gobierno_se_resuelve_con_busqueda_web_y_se_cachea(monkeypatch, cache_temporal):
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data(
            [{"mencion": "inflación", "indicador": "inflación"}],
            expresion="durante el gobierno de Pedro Pablo Kuczynski",
        ),
        selection=llm_falso.first_candidates,
        period=_periodo_web("2016-07", "2018-03", etiqueta="Gobierno de Pedro Pablo Kuczynski"),
    ))
    r = _plan("¿Cómo se movió la inflación durante el gobierno de Pedro Pablo Kuczynski?")
    assert isinstance(r, orch.OrchestrationResult)
    assert (r.date_from, r.date_to) == ("2016-07", "2018-03")
    assert r.period_explicit and "ejemplo.org" in (r.period_note or "")
    web = [c for c in fake.calls if c["kind"] == "periodo_entidad_web"]
    # Dos consultas independientes (en paralelo) que deben coincidir.
    assert len(web) == 2 and all(w["tools"][0]["type"] == "web_search" for w in web)
    assert all("web_search_call.action.sources" in (w["include"] or []) for w in web)
    assert r.trace["periodo"]["metodo"] == "web"
    guardado = json.loads(cache_temporal.read_text(encoding="utf-8"))
    assert any(v["date_from"] == "2016-07" for v in guardado.values())

    # Segunda vez: sale de la caché, sin llamada de resolución (0 tokens).
    fake.calls.clear()
    r2 = _plan("¿Cómo se movió la inflación durante el gobierno de Pedro Pablo Kuczynski?")
    assert (r2.date_from, r2.date_to) == ("2016-07", "2018-03")
    assert "periodo_entidad_web" not in fake.kinds()
    assert r2.trace["periodo"]["metodo"] == "cache"


def test_expresion_del_llm_sin_pista_del_idioma_no_dispara_busqueda(monkeypatch, cache_temporal):
    """Si el LLM marca una «entidad» donde el idioma no ve ninguna («del país»), no se
    hace la resolución por la web (ni su costo)."""
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "minería", "indicador": "PBI minería"}],
                                   expresion="minería en el Perú"),
        selection=llm_falso.first_candidates,
        period=_periodo_web("2026-01", "2026-10"),
    ))
    r = _plan("¿Cómo le va a la minería del país?")
    assert isinstance(r, orch.OrchestrationResult)
    assert "periodo_entidad_web" not in fake.kinds()
    assert r.period_explicit is False


def test_periodo_en_curso_llega_hasta_hoy_y_caduca_antes(monkeypatch, cache_temporal):
    fake = llm_falso.FakeOpenAI(period=_periodo_web("2025-10", "", en_curso=True))
    llm_falso.install(monkeypatch, fake)
    periodo, uso = asyncio.run(temporal.resolve_entity_period("bajo el actual gobierno"))
    assert periodo.ongoing and periodo.date_to == temporal.current_month()
    assert uso["total_tokens"] > 0
    entrada = next(iter(json.loads(cache_temporal.read_text(encoding="utf-8")).values()))
    from datetime import datetime, timezone

    restante = datetime.fromisoformat(entrada["expires_at"]) - datetime.now(timezone.utc)
    assert restante.total_seconds() <= 3 * 86400 + 60  # periodo abierto: caducidad corta


def test_periodo_invalido_del_modelo_se_descarta(monkeypatch, cache_temporal):
    futuro = f"{date.today().year + 2}-01"
    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(period=_periodo_web(futuro, futuro)))
    periodo, _ = asyncio.run(temporal.resolve_entity_period("durante el próximo gobierno"))
    assert periodo is None
    assert llm_falso.sin_fechas_en_cache(cache_temporal)


def test_sin_llm_ni_cache_se_pregunta_el_rango(sin_openai, cache_temporal):
    r = _plan("reservas internacionales desde que asumió el actual presidente")
    assert isinstance(r, orch.ClarificationNeeded) and r.ask_user
    assert "desde que asumio el actual presidente" in r.question
    assert r.options[0].id == "ultimos5" and r.options[0].series


def test_sin_llm_usa_la_cache_resuelta_antes(sin_openai, cache_temporal):
    periodo = temporal.ResolvedPeriod(
        expression="durante la cuarentena", date_from="2020-03", date_to="2020-06",
        label="Cuarentena", sources=[{"title": "x", "url": "https://ejemplo.org"}],
    )
    asyncio.run(temporal.cache_put(periodo))
    r = _plan("producción de electricidad durante la cuarentena")
    assert isinstance(r, orch.OrchestrationResult)
    assert (r.date_from, r.date_to) == ("2020-03", "2020-06")


# ---------------------------------------------------------------------------
# Etapa 3 — selección restringida a las candidatas
# ---------------------------------------------------------------------------

def test_seleccion_rechaza_codigos_fuera_de_las_candidatas(monkeypatch):
    monkeypatch.setenv("SELECTION_SKIP", "nunca")  # se fuerza la llamada de selección

    def seleccion(enum, user):
        return {"selecciones": [{"concepto": 0, "codigos": ["PN99999ZZ", "PN01207PM"],
                                 "justificacion": "x"}],
                "tipo_analisis": "evolution", "explicacion": "x", "aclarar": False,
                "concepto_a_aclarar": -1}

    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "PBI", "indicador": "producto bruto interno"}]),
        selection=seleccion,
    ))
    r = _plan("¿Cómo va el PBI?")
    assert isinstance(r, orch.OrchestrationResult)
    # Ni el código inventado ni uno real que no era candidata del concepto.
    assert "PN99999ZZ" not in r.series and "PN01207PM" not in r.series
    assert "pbi" in get_catalog().get(r.series[0]).name.lower()
    assert set(r.trace["codigos_rechazados"]) == {"PN99999ZZ", "PN01207PM"}
    sel = next(c for c in fake.calls if c["kind"] == "seleccion_series")
    enum = sel["schema"]["schema"]["properties"]["selecciones"]["items"]["properties"]["codigos"]["items"]["enum"]
    assert "PN99999ZZ" not in enum and enum


def test_como_maximo_dos_llamadas_y_prompt_sin_codigos_en_la_comprension(monkeypatch):
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([
            {"mencion": "tasa de referencia", "indicador": "tasa de referencia de política monetaria"},
            {"mencion": "inflación", "indicador": "inflación a 12 meses", "tipo_valor": "var_12_meses"},
        ], relacion="rezago"),
        selection=llm_falso.first_candidates,
    ))
    r = _plan("¿Con qué demora reacciona la inflación a la tasa de referencia?")
    assert isinstance(r, orch.OrchestrationResult)
    assert r.analysis_type == "comparison" and len(r.series) == 2
    # La selección por LLM se omite si cada concepto tiene una lectura con margen.
    assert fake.kinds()[0] == "marco_consulta" and fake.kinds()[1:] in ([], ["seleccion_series"])
    marco = fake.calls[0]["messages"]
    assert not any(code in m["content"] for m in marco for code in ("PD04722MM", "PN01273PM"))
    assert r.openai_tokens["calls"] == len(fake.kinds())
    assert set(r.trace["etapas_ms"]) >= {"comprension", "periodo", "recuperacion", "seleccion"}


def test_busqueda_con_mencion_y_reformulacion(monkeypatch):
    """Una reformulación del LLM con palabras ajenas al catálogo no deja al concepto sin
    candidatas: la mención literal del usuario también se busca, y la recomendada por
    los metadatos va marcada en el prompt de selección."""
    fake = llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{
            "mencion": "el tipo de cambio",
            "indicador": "cotización del sol frente a la divisa estadounidense en plaza",
        }]),
        selection=llm_falso.first_candidates,
    ))
    r = _plan("¿A cuánto anda el tipo de cambio?")
    assert isinstance(r, orch.OrchestrationResult)
    assert r.series == ["PN01207PM"] and r.analysis_type == "evolution"
    prompt = next(c for c in fake.calls if c["kind"] == "seleccion_series")["messages"][-1]["content"]
    assert "codigo|rec|" in prompt and "PN01207PM|*|" in prompt


def test_si_la_seleccion_falla_decide_el_ranker(monkeypatch):
    monkeypatch.setenv("SELECTION_SKIP", "nunca")  # se fuerza la llamada de selección

    def rompe(enum, user):
        raise RuntimeError("fallo simulado")

    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "reservas", "indicador": "reservas internacionales netas"}]),
        selection=rompe,
    ))
    r = _plan("reservas internacionales")
    assert isinstance(r, orch.OrchestrationResult) and r.series == ["PN00027MM"]
    assert r.trace["seleccion_error"] == "RuntimeError"


def test_embeddings_de_los_conceptos_en_una_sola_peticion(monkeypatch):
    from app.nlq import retrieval_plan

    lotes = []

    async def embed(texts):
        lotes.append(list(texts))
        return [[0.0] * 4 for _ in texts]

    async def por_vector(v, **k):
        return [], 0

    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag, "embed_queries", embed)
    monkeypatch.setattr(rag, "retrieve_by_vector", por_vector)
    codes, metrics, _docs, _ctx = asyncio.run(retrieval_plan.hybrid_codes(
        ["tipo de cambio", "inflación", "reservas"], context_query="pregunta completa"))
    assert len(lotes) == 1 and lotes[0][-1] == "pregunta completa"
    assert len(codes) == 3 and all(codes)  # BM25 sigue aportando aunque el denso no traiga nada


def test_busquedas_de_series_y_contexto_van_en_paralelo(monkeypatch):
    """Cada búsqueda densa abre su conexión a la BD: la del contexto (glosario y
    metodología) no debe esperar a las de los conceptos."""
    from app.nlq import retrieval_plan

    activas, maximo = [0], [0]

    async def embed(texts):
        return [[0.0] * 4 for _ in texts]

    async def por_vector(v, **k):
        activas[0] += 1
        maximo[0] = max(maximo[0], activas[0])
        await asyncio.sleep(0.01)
        activas[0] -= 1
        return [], 10

    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    monkeypatch.setattr(rag, "embed_queries", embed)
    monkeypatch.setattr(rag, "retrieve_by_vector", por_vector)
    asyncio.run(retrieval_plan.hybrid_codes(["tipo de cambio", "inflación"], context_query="pregunta"))
    assert maximo[0] == 3


def test_embeddings_repetidos_salen_de_la_cache(monkeypatch):
    enviados = []

    async def embed_texts(texts):
        enviados.append(list(texts))
        return [[float(len(t))] for t in texts]

    monkeypatch.setattr(rag, "embed_texts", embed_texts)
    rag._embed_cache.clear()
    asyncio.run(rag.embed_queries(["inflación", "pbi"]))
    asyncio.run(rag.embed_queries(["inflación", "desempleo"]))
    assert enviados == [["inflación", "pbi"], ["desempleo"]]


# ---------------------------------------------------------------------------
# Datos estáticos eliminados
# ---------------------------------------------------------------------------

def test_no_quedan_tablas_de_gobiernos():
    from app.paths import DATA_DIR

    assert not (DATA_DIR / "gobiernos_peru.json").exists()
    import app.nlq.query_planner as qp

    assert not hasattr(qp, "detect_presidential_period")


def test_departamentos_derivados_del_catalogo():
    from app.nlq.geography import _departments, canonical_department

    deps = _departments()
    assert len(deps) == 25  # 24 departamentos + Callao, según la columna Geografía = RE
    assert deps["junin"]["display"] == "Junín"
    assert canonical_department("Huancayo") is None  # una ciudad no es un departamento
