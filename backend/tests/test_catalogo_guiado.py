"""Resolución guiada por el catálogo (sin tablas de códigos) y sin OpenAI.

Consultas inventadas para estas pruebas (no provienen de ningún conjunto de evaluación).
Sin red ni BD: el ranking denso no está disponible y la recuperación usa solo BM25.
"""

import asyncio
import re

import pytest

import app.analysis.rag as rag
from app.catalog import series_ranker as sr
from app.catalog.metadata_catalog import get_catalog
from app.nlq import llm_orchestrator as orch

_CODE_RE = re.compile(r"\bP[A-Z]\d{5}[A-Z]{2}\b|\bRD\d{5}[A-Z]{2}\b")


@pytest.fixture
def sin_openai(monkeypatch):
    """Modo local: sin clave de OpenAI; el ranking denso no debe consultarse."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()

    async def no_denso(*_a, **_k):
        raise AssertionError("sin OpenAI no se consulta el ranking denso")

    monkeypatch.setattr(rag, "retrieve", no_denso)
    yield


def _plan(texto: str):
    return asyncio.run(orch.plan_query(texto))


def _meta(code: str):
    return get_catalog().get(code)


# ---------------------------------------------------------------------------
# Planificación con BM25 + catálogo, sin OpenAI
# ---------------------------------------------------------------------------

def test_recuperacion_de_series_disponible_sin_openai(sin_openai):
    assert not rag.is_rag_available()
    assert rag.is_lexical_rag_available()
    hits = asyncio.run(rag.series_candidates_for_query("terminos de intercambio", k=5))
    assert hits and all(h["rag_origen"] == "bm25" for h in hits)


@pytest.mark.parametrize("texto, palabras", [
    ("evolución de los términos de intercambio", ("intercambio",)),
    ("producción nacional de plata", ("plata",)),
    ("consumo interno de cemento últimos 3 años", ("cemento",)),
])
def test_plan_sin_openai_elige_serie_del_catalogo(sin_openai, texto, palabras):
    r = _plan(texto)
    assert isinstance(r, orch.OrchestrationResult)
    assert r.used_llm is False
    name = _meta(r.series[0]).name.lower()
    assert all(p in name for p in palabras), (texto, r.series, name)


def test_plan_con_rag_usa_bm25_y_alternativas(sin_openai):
    r = asyncio.run(orch._plan_with_rag("liquidez de las empresas bancarias"))
    assert isinstance(r, orch.OrchestrationResult)
    assert r.rag_used is True
    assert "liquidez" in _meta(r.series[0]).name.lower()
    assert r.alternatives and r.series[0] not in r.alternatives


def test_dos_conceptos_dan_comparacion(sin_openai):
    r = _plan("tasa de desempleo y tipo de cambio desde 2019")
    assert isinstance(r, orch.OrchestrationResult)
    assert r.analysis_type == "comparison" and len(r.series) == 2
    names = " ".join(_meta(c).name.lower() for c in r.series)
    assert "desempleo" in names and "tipo de cambio" in names
    assert r.date_from == "2019-01"


def test_gobierno_fija_el_periodo_desde_el_archivo_de_datos():
    from app.nlq.query_planner import detect_presidential_period, presidential_periods

    start, end, nombre = detect_presidential_period("la inflación durante el gobierno de Vizcarra")
    assert (start, end) == ("2018-03", "2020-11") and "Vizcarra" in nombre
    # El último gobierno queda abierto hasta el mes actual (no hasta una fecha fija).
    assert presidential_periods()[-1][1] == orch._current_month()
    assert orch._detect_explicit_dates("exportaciones durante el gobierno de Humala") == (
        "2011-07", "2016-07",
    )


# ---------------------------------------------------------------------------
# Geografía desde la columna «Geografía» (RE) del catálogo
# ---------------------------------------------------------------------------

def test_catalogo_lee_la_columna_geografia():
    cat = get_catalog()
    regionales = [m for m in cat.iter_series() if m.geography == "RE"]
    assert len(regionales) > 4000
    assert all(m.is_regional for m in regionales[:50])
    assert sum(1 for m in cat.iter_series() if m.geography == "PE") > 1000


@pytest.mark.parametrize("texto, depto", [
    ("depósitos del sistema financiero en Tacna", "tacna"),
    ("generación de electricidad en Ucayali", "ucayali"),
    ("arribos de turistas a Puno", "puno"),
])
def test_tema_departamental_resuelto_con_series_RE(texto, depto):
    from app.nlq.geography import analyze_geography

    geo = analyze_geography(texto)
    assert geo.status == "specific", (texto, geo)
    meta = _meta(geo.primary_series[0])
    assert meta.geography == "RE"
    assert depto in sr.get_index().features[meta.code].departments


def test_indicador_sin_serie_regional_se_reporta_como_nacional():
    from app.nlq.geography import analyze_geography

    geo = analyze_geography("tipo de cambio en Cajamarca")
    assert geo.status == "unsupported"
    nacional = _meta(geo.national_codes[0])
    assert nacional.geography != "RE" and "cambio" in nacional.name.lower()
    # Las opciones son series publicadas para ese departamento.
    assert geo.options and all(
        "cajamarca" in sr.get_index().features[o.code].departments for o in geo.options
    )


def test_familia_regional_de_un_producto():
    codes = sr.regional_codes_for("producción de plomo por departamentos", max_regions=4)
    assert len(codes) == 4
    feats = [sr.get_index().features[c] for c in codes]
    assert all(f.regional and len(f.departments) == 1 for f in feats)
    assert all("plomo" in f.name_toks for f in feats)
    assert len({next(iter(f.departments)) for f in feats}) == 4


# ---------------------------------------------------------------------------
# Sin coincidencia → aclaración con opciones del catálogo (nunca una serie fija)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto", [
    "valor del índice de lealtad bancaria",
    "estadísticas de la tasa de felicidad monetaria",
])
def test_sin_coincidencia_pregunta_en_vez_de_graficar_otra_serie(sin_openai, texto):
    r = _plan(texto)
    assert isinstance(r, orch.ClarificationNeeded) and r.ask_user
    assert r.options and r.context["options"]
    assert all("PN01217PM" not in o.series for o in r.options)


def test_ultimo_recurso_sin_red_no_devuelve_tipo_de_cambio_fijo():
    out = orch._orchestrate_fallback("indicador inexistente de prueba xyzw")
    assert isinstance(out, orch.ClarificationNeeded) and out.ask_user
    assert all(o.series != ["PN01217PM"] for o in out.options)


def test_prompts_del_llm_sin_codigos_de_serie():
    assert not _CODE_RE.search(orch._SYSTEM_PROMPT)
    assert not _CODE_RE.search(orch._planner_system_prompt())
    assert "<<GOBIERNOS>>" not in orch._planner_system_prompt()


# ---------------------------------------------------------------------------
# Vocabulario derivado del catálogo
# ---------------------------------------------------------------------------

def test_productos_con_dos_lecturas_salen_del_catalogo():
    productos = sr.dual_reading_products()
    assert {"cobre", "oro", "zinc"} <= set(productos)
    from app.nlq.query_themes import production_series, quote_series

    q, p = quote_series("plata"), production_series("plata")
    assert q and p and q != p
    assert "cotizacion" in sr.get_index().features[q].group_toks | sr.get_index().features[q].cat_toks
    assert "produccion" in sr.get_index().features[p].group_toks


def test_lectura_dominante_solo_si_el_catalogo_la_tiene():
    assert sr.dominant_reading("tasas de interés") is None
    ref = sr.dominant_reading("términos de intercambio")
    assert ref is not None and "intercambio" in _meta(ref.code).name.lower()


def test_destacadas_sin_lista_fija():
    destacadas = get_catalog().list_featured()
    assert 3 <= len(destacadas) <= 6
    assert len({m.code for m in destacadas}) == len(destacadas)


def test_perfil_de_grafico_desde_metadatos():
    from app.charts.indicator_profile import detect_indicator_profile

    cat = get_catalog()
    # Unidad «(S/ por US$)» del grupo → tipo de cambio; «(¢US$ por libras)» → precio.
    tc = next(m for m in cat.iter_series() if "S/ por US$" in m.group and m.value_kind == "level")
    assert detect_indicator_profile(tc) == "exchange"
    lme = next(m for m in cat.iter_series() if "US$ por libras" in m.name and m.value_kind == "level")
    assert detect_indicator_profile(lme) == "price"


def test_glosario_para_la_interfaz():
    from app.analysis.rag_corpus import GLOSSARY, glossary_terms

    terms = glossary_terms()
    assert len(terms) >= len(GLOSSARY)
    by_term = {t["term"]: t for t in terms}
    assert "IPC" in by_term and "Índice de Precios al Consumidor" in by_term["IPC"]["aliases"]
    # Las equivalencias del vocabulario NLQ también marcan el término.
    assert "dolar" in by_term["Tipo de cambio"]["aliases"]


# ---------------------------------------------------------------------------
# Tabla importada antes de las columnas nuevas: el arranque la completa
# ---------------------------------------------------------------------------

def test_arranque_completa_catalogo_sin_geografia(monkeypatch):
    import asyncio

    from app.catalog import catalog_store as cs

    llamadas: list[dict] = []

    async def importar(path=None, *, replace=False, reindex=True):
        llamadas.append({"replace": replace, "reindex": reindex})
        return {"imported": 3}

    async def cargar():
        return cs.MetadataCatalog.from_csv(cs.DEFAULT_CSV)

    async def filas():
        return 16922

    async def con_detalle():
        return 0

    monkeypatch.setattr(cs, "is_db_available", lambda: True)
    monkeypatch.setattr(cs, "count_metadata_rows", filas)
    monkeypatch.setattr(cs, "count_rows_with_catalog_details", con_detalle)
    monkeypatch.setattr(cs, "import_csv_to_db", importar)
    monkeypatch.setattr(cs, "load_catalog_from_db", cargar)

    asyncio.run(cs.bootstrap_metadata_catalog())
    # Upsert (sin vaciar la tabla) y sin reindexar el RAG.
    assert llamadas == [{"replace": False, "reindex": False}]


# ---------------------------------------------------------------------------
# Corte de red al leer series_metadata: el arranque no se cae
# ---------------------------------------------------------------------------

def test_arranque_usa_csv_si_falla_la_lectura_de_la_bd(monkeypatch):
    import asyncio

    from app.catalog import catalog_store as cs

    async def filas():
        return 16922

    async def con_detalle():
        return 16922

    async def falla():
        raise ConnectionResetError("pooler cerró la conexión")

    monkeypatch.setattr(cs, "is_db_available", lambda: True)
    monkeypatch.setattr(cs, "count_metadata_rows", filas)
    monkeypatch.setattr(cs, "count_rows_with_catalog_details", con_detalle)
    monkeypatch.setattr(cs, "load_catalog_from_db", falla)

    cat = asyncio.run(cs.bootstrap_metadata_catalog())
    assert cat.size > 10000


def test_lectura_por_paginas_reune_todas_las_filas(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    from app.catalog import catalog_store as cs

    codigos = [f"PN{i:05d}PM" for i in range(5)]
    vistos: list[str] = []

    async def pagina(after, limit):
        vistos.append(after)
        resto = [c for c in codigos if c > after][:limit]
        return [SimpleNamespace(series_code=c) for c in resto]

    monkeypatch.setattr(cs, "_LOAD_PAGE", 2)
    monkeypatch.setattr(cs, "_fetch_metadata_page", pagina)
    monkeypatch.setattr(cs, "_row_to_meta", lambda row: SimpleNamespace(category="x", category_label="X"))
    monkeypatch.setattr(cs.MetadataCatalog, "from_records", classmethod(lambda cls, recs, **kw: recs))

    recs = asyncio.run(cs.load_catalog_from_db())
    assert list(recs) == codigos
    assert vistos == ["", "PN00001PM", "PN00003PM"]
