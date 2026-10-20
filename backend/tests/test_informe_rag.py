"""Informe del analista con RAG: contexto documental, fuentes numeradas y chequeo posterior.

Sin red ni BD ni OpenAI: la recuperación y el cliente de OpenAI se simulan.
"""

import asyncio
from unittest import mock

import pytest

import main  # noqa: F401  (carga .env y el catálogo como en producción)
import app.analysis.rag as rag
from app.analysis import economist_analyst as ea
from app.catalog.metadata_catalog import get_catalog
from app.nlq.llm_orchestrator import OrchestrationResult

LEVELS = ("ciudadano", "estudiante", "profesional")
SERIE = [{"date": f"{2021 + i // 12}-{i % 12 + 1:02d}", "value": 2.0 + i * 0.1} for i in range(48)]
SERIE_B = [{"date": f"{2021 + i // 12}-{i % 12 + 1:02d}", "value": 0.25 + i * 0.15} for i in range(48)]
ORCH = OrchestrationResult(series=["PN01273PM", "PD04722MM"], date_from="2021-01", date_to="2024-12",
                           analysis_type="comparison", confidence=0.9, explanation="")
KW = dict(main_label="inflación anual", unit="%", category_label="Precios", date_from="2021-01",
          date_to="2024-12", data_summary="Entre 2021-01 y 2024-12 la inflación pasó de 2.00 a 6.70.",
          chart_summaries=["Evolución: línea", "Comparación: dos series"])
CHARTED = [
    {"code": "PN01273PM", "label": "inflación anual", "unit": "%", "data": SERIE},
    {"code": "PD04722MM", "label": "tasa de referencia", "unit": "%", "data": SERIE_B},
]
DOCS = [
    {"doc_type": "series", "ref_id": "PN01273PM", "title": "IPC Lima var% 12m",
     "content": "Serie PN01273PM: Índice de precios Lima Metropolitana (var% 12 meses). Unidad: %."},
    {"doc_type": "glossary", "ref_id": "inflacion", "title": "Inflación",
     "content": "Inflación. Aumento generalizado y sostenido de los precios. " + "x " * 400,
     "distance": 0.31},
]


class _FakeClient:
    """Cliente OpenAI simulado que registra las solicitudes."""

    def __init__(self, text="Texto [1] del informe sobre inflación anual y tasa de referencia en 2023."):
        self.calls = []
        outer = self

        class _Choice:
            finish_reason = "stop"

            class message:  # noqa: N801
                content = text

        class _Resp:
            choices = [_Choice()]
            usage = None

        class _Comp:
            async def create(self, **kw):
                outer.calls.append(kw)
                return _Resp()

        self.chat = mock.Mock()
        self.chat.completions = _Comp()


def _run_report(level="estudiante", docs=None, rag_ok=True, client=None, **extra):
    client = client or _FakeClient()

    async def fake_docs(query_text, charted, **kw):
        return list(docs or [])

    with mock.patch.object(ea, "get_openai_client", return_value=client), \
         mock.patch.object(ea, "is_openai_available", return_value=True), \
         mock.patch.object(ea, "_report_documents", side_effect=fake_docs) if rag_ok \
         else mock.patch("app.analysis.rag.is_rag_available", return_value=False):
        rep = asyncio.run(ea.generate_economist_report(
            query_text="Compara la inflación anual con la tasa de referencia", orchestration=ORCH,
            audience_level=level, series=SERIE, **KW, **extra))
    return rep, client


# ---------------------------------------------------------------------------
# Prompt y contexto
# ---------------------------------------------------------------------------

def test_prompt_sin_documentos_es_el_de_siempre():
    for level in LEVELS:
        spec = ea.get_audience_spec(level)
        assert spec.economist_system_for(False) is spec.economist_system
        rag_prompt = spec.economist_system_for(True)
        assert ea._NO_CITE_RULE in spec.economist_system
        assert ea._NO_CITE_RULE not in rag_prompt
        assert "[1]" in rag_prompt and "NUNCA tomes cifras de los documentos" in rag_prompt
        assert "cubre TODAS" in rag_prompt and "«Período»" in rag_prompt
        assert spec.rag_hint and spec.rag_hint in rag_prompt
    assert len({ea.get_audience_spec(l).economist_system_for(True) for l in LEVELS}) == 3


def test_bloque_documental_numerado_y_recortado():
    block = ea._documental_block(DOCS)
    assert block.startswith("CONTEXTO DOCUMENTAL")
    assert "[1] Ficha de serie PN01273PM — IPC Lima var% 12m:" in block
    assert "[2] Glosario — Inflación:" in block
    largo = block.splitlines()[2]
    assert len(largo) < ea._REPORT_DOC_CHARS + 60 and largo.endswith("…")
    assert ea._documental_block([]) == ""
    assert ea.public_report_sources(DOCS) == [
        {"n": 1, "doc_type": "series", "ref_id": "PN01273PM", "title": "IPC Lima var% 12m",
         "source": "BCRP — catálogo de series", "date": None, "period": None, "page": None, "url": None},
        {"n": 2, "doc_type": "glossary", "ref_id": "inflacion", "title": "Inflación",
         "source": ea._OWN_SOURCE, "date": None, "period": None, "page": None, "url": None},
    ]


def test_bloque_de_comparacion_por_nivel():
    c = ea._compare_block(CHARTED[1:], "ciudadano")
    e = ea._compare_block(CHARTED[1:], "estudiante")
    p = ea._compare_block(CHARTED[1:], "profesional")
    assert "tasa de referencia" in c and "alrededor de" in c
    assert "inicio 0.25" in e and "promedio" in e
    assert "Último: 7.30 %" in p and "desviación estándar" in p
    assert ea._compare_block(None, "ciudadano") == ""
    assert ea._compare_block([{"label": "x", "data": []}], "ciudadano") == ""


def test_informe_con_rag_entrega_documentos_y_ambas_series():
    rep, client = _run_report(docs=DOCS, charted_series=CHARTED)
    req = client.calls[0]
    system, user = req["messages"][0]["content"], req["messages"][1]["content"]
    assert system == ea.get_audience_spec("estudiante").economist_system_for(True)
    assert "CONTEXTO DOCUMENTAL" in user and "[2] Glosario" in user
    assert "Series comparadas" in user and "tasa de referencia" in user
    assert rep.used_llm and rep.public_sources()[0]["ref_id"] == "PN01273PM"
    assert rep.checks["citations"] == [1] and rep.checks["invalid_citations"] == []
    assert rep.checks["comparison_ok"] is True and rep.checks["period_ok"] is True
    # max_tokens no cambia con el modo documental
    assert req["max_tokens"] == ea.get_audience_spec("estudiante").max_tokens


@pytest.mark.parametrize("level", LEVELS)
def test_sin_rag_la_solicitud_es_identica_a_la_anterior(level):
    """Sin RAG: mismo prompt y mismo contexto que antes (sin series comparadas ni documentos)."""
    rep, client = _run_report(level=level, rag_ok=False, charted_series=CHARTED)
    req = client.calls[0]
    expected_ctx = ea._build_context(query_text="Compara la inflación anual con la tasa de referencia",
                                     orchestration=ORCH, audience_level=level, series=SERIE, **KW)
    assert req["messages"][0]["content"] == ea.get_audience_spec(level).economist_system
    assert req["messages"][1]["content"] == f"{expected_ctx}\n\n{ea.get_audience_spec(level).length_hint()}"
    assert rep.sources == [] and rep.public_sources() == []


def test_interruptor_apaga_la_recuperacion(monkeypatch):
    monkeypatch.setenv("ECONOMIST_REPORT_RAG", "0")
    assert asyncio.run(ea._report_documents("inflación", CHARTED)) == []
    monkeypatch.setenv("ECONOMIST_REPORT_RAG", "1")
    assert ea.is_report_rag_enabled()


def test_fallback_local_no_reporta_fuentes():
    class _Boom:
        class chat:  # noqa: N801
            class completions:  # noqa: N801
                @staticmethod
                async def create(**kw):
                    raise RuntimeError("401")

    rep, _ = _run_report(docs=DOCS, client=_Boom(), charted_series=CHARTED)
    assert not rep.used_llm and rep.sources == [] and rep.documental_block == ""
    assert rep.text


def test_report_documents_combina_fichas_y_conceptos_sin_duplicados():
    async def fake_series(codes):
        return [{"doc_type": "series", "ref_id": c, "title": c, "content": c} for c in codes]

    async def fake_retrieve(q, k, doc_types):
        assert k == ea._REPORT_CONCEPT_K and doc_types == ["glossary", "methodology"]
        assert "inflación anual" in q  # la consulta incluye las series graficadas
        return [DOCS[1], DOCS[1]]

    with mock.patch.object(rag, "is_rag_available", return_value=True), \
         mock.patch.object(rag, "series_documents_by_code", side_effect=fake_series), \
         mock.patch.object(rag, "retrieve", side_effect=fake_retrieve):
        docs = asyncio.run(ea._report_documents("¿Cómo va la inflación?", CHARTED))
    assert [(d["doc_type"], d["ref_id"]) for d in docs] == [
        ("series", "PN01273PM"), ("series", "PD04722MM"), ("glossary", "inflacion")]


# ---------------------------------------------------------------------------
# Fichas por código
# ---------------------------------------------------------------------------

def test_fichas_por_codigo_desde_catalogo_sin_bd():
    codes = sorted(get_catalog()._by_code)[:2]  # noqa: SLF001
    with mock.patch("app.core.db.is_db_available", return_value=False):
        docs = asyncio.run(rag.series_documents_by_code([codes[1], "NOEXISTE", codes[0], codes[1]]))
    assert [d["ref_id"] for d in docs] == [codes[1], codes[0]]
    meta = get_catalog().get(codes[0])
    assert docs[1]["content"] == rag.series_document(meta)["content"]
    assert "Unidad:" in docs[1]["content"] and "Frecuencia:" in docs[1]["content"]
    assert docs[1]["distance"] is None and docs[1]["match"] == "code"
    assert asyncio.run(rag.series_documents_by_code([])) == []


# ---------------------------------------------------------------------------
# Chequeo posterior
# ---------------------------------------------------------------------------

def test_chequeo_periodo():
    ok = ea.check_report("Entre 2021 y 2024 la inflación subió a 6.70 %.", date_from="2021-01", date_to="2024-12")
    assert ok["period_ok"] and ok["allowed_years"] == [2021, 2024]
    malo = ea.check_report("En 2019 y 2025 hubo choques.", date_from="2021-01", date_to="2024-12")
    assert not malo["period_ok"] and malo["years_outside"] == [2019, 2025] and malo["warnings"]
    # Cifras con decimales o miles no cuentan como años
    assert ea.check_report("Reservas de 2,050.3 y 2019.5 millones.", date_from="2023-01",
                           date_to="2023-12")["period_ok"]
    # Las fechas de los datos entregados (historial de un dato puntual) amplían el rango
    assert ea.check_report("Frente a 2023 bajó.", date_from="2024-12", date_to="2024-12",
                           data_dates=["2023-01", "2024-12"])["period_ok"]


def test_chequeo_comparacion():
    labels = ["Tipo de cambio interbancario compra", "Tipo de cambio interbancario venta"]
    solo = ea.check_report("El tipo de cambio de compra cerró en 3.70.", date_from="2024-01",
                           date_to="2024-12", series_labels=labels)
    assert solo["comparison_ok"] is False and solo["missing_series"] == [labels[1]]
    ambos = ea.check_report("Las cotizaciones de compra y de venta se movieron juntas.",
                            date_from="2024-01", date_to="2024-12", series_labels=labels)
    assert ambos["comparison_ok"] is True
    plural = ea.check_report("Las exportaciones superaron a las importaciones.", date_from="2022-01",
                             date_to="2024-12", series_labels=["Exportaciones", "Importación de bienes"])
    assert plural["comparison_ok"] is True
    assert ea.check_report("x", date_from="2024-01", date_to="2024-12",
                           series_labels=["solo una"])["comparison_ok"] is None


def test_chequeo_citas():
    r = ea.check_report("Concepto [1] y [2, 3]; además [7].", date_from="", date_to="", n_sources=3)
    assert r["citations"] == [1, 2, 3, 7] and r["invalid_citations"] == [7]
    assert ea.check_report("Sin fuentes [1].", date_from="", date_to="")["invalid_citations"] == [1]


# ---------------------------------------------------------------------------
# Traza RAG del informe (rag_query_logs)
# ---------------------------------------------------------------------------

def test_traza_rag_del_informe():
    import app.admin.rag_log as rag_log

    calls = []

    async def fake_save(**kw):
        calls.append(kw)

    req = main.NLQueryRequest(query_text="inflación vs tasa", session_id="s1")
    rep = ea.EconomistReport(text="Texto [1].", used_llm=True, usage={}, sources=DOCS,
                             documental_block="CONTEXTO DOCUMENTAL ...",
                             checks={"warnings": [], "period_ok": True})
    vacio = ea.EconomistReport(text="t", used_llm=True, usage={})

    async def run():
        with mock.patch.object(rag_log, "save_rag_log", side_effect=fake_save):
            main._log_report_rag(req, vacio, username="u")
            main._log_report_rag(req, rep, username="u", tokens_total=321)
            await asyncio.sleep(0)

    asyncio.run(run())
    assert len(calls) == 1
    kw = calls[0]
    assert kw["source"] == "economist_report" and kw["docs"] == DOCS
    assert kw["context_sent"].startswith("CONTEXTO DOCUMENTAL") and "CHEQUEOS DEL INFORME" in kw["context_sent"]
    assert kw["response_text"] == "Texto [1]." and kw["tokens_total"] == 321
    assert kw["session_id"] == "s1" and kw["username"] == "u"
