"""Mejoras posteriores a la línea base del golden set v3 (calibradas solo con split=dev).

- Frecuencia: si la comparación con una serie anual externa se descarta, la principal vuelve
  a su frecuencia original (antes quedaba como un promedio anual rotulado «AAAA-01»).
- Lecturas alternativas de un término suelto en ``metadata.alternativas``.
- Guardia de dominio: «euro», «la bolsa», «¿está todo más caro?» y nombres de departamentos
  solos están en dominio (dev: t2_amb_09, t2_amb_08, t2_amb_10).
"""
import asyncio
import time

import pytest


def _fake_io(monkeypatch, main, obs_for):
    from app.analysis import report_jobs
    from app.analysis.web_context import WebContextBundle

    async def fake_fetch(codes, date_from, date_to, language="esp"):
        return {"observations": {c: obs_for(c) for c in codes}, "api_names": {}}

    async def fake_web(*a, **k):
        return WebContextBundle()

    async def fake_register(**k):
        return None

    monkeypatch.setattr(main, "fetch_series_async", fake_fetch)
    monkeypatch.setattr(main, "fetch_web_context", fake_web)
    monkeypatch.setattr(main, "register_query", fake_register)
    report_jobs.clear()


def test_comparacion_anual_descartada_restaura_la_frecuencia_mensual(monkeypatch):
    import main
    from app.analysis import report_jobs
    from app.nlq.llm_orchestrator import OrchestrationResult, reset_openai_circuit

    monkeypatch.setenv("OPENAI_API_KEY", "")
    reset_openai_circuit()
    mensual = [{"date": f"2024-{m:02d}", "value": float(m)} for m in range(1, 13)]

    def obs_for(code):
        # La serie anual del Banco Mundial tiene un solo dato en el periodo: no hay comparación.
        return [{"date": "2024-01", "value": 3.4}] if code.startswith("WB:") else mensual

    _fake_io(monkeypatch, main, obs_for)
    req = main.NLQueryRequest(query_text="construcción crecimiento 2024", report_mode="sync")
    res = OrchestrationResult(["PN01724AM", "WB:NY.GDP.MKTP.KD.ZG:PER"], "2024-01", "2024-12",
                              "evolution", 0.9, "x", period_explicit=True)
    out = asyncio.run(main._build_query_response(req, res, time.monotonic())).model_dump()
    md = out["metadata"]
    assert md["frequency"] == "mensual"
    assert md["series_codes"] == ["PN01724AM"]
    assert "promedio" not in (md["period_note"] or "")
    linea = next(c for c in out["charts"] if c["chart_type"] != "kpi")
    fechas = [p["date"] for p in linea["series"][0]["data"]] if "data" in linea["series"][0] else None
    valores = linea["series"][0].get("values") or [p["value"] for p in linea["series"][0]["data"]]
    assert len(valores) == 12 and 6.5 not in valores  # no es el promedio anual
    if fechas:
        assert fechas[0] == "2024-01" and fechas[-1] == "2024-12"
    report_jobs.clear()


def test_comparacion_anual_con_datos_sigue_alineando(monkeypatch):
    import main
    from app.analysis import report_jobs
    from app.nlq.llm_orchestrator import OrchestrationResult, reset_openai_circuit

    monkeypatch.setenv("OPENAI_API_KEY", "")
    reset_openai_circuit()

    def obs_for(code):
        if code.startswith("WB:"):
            return [{"date": f"{y}-01", "value": 6000.0 + 100 * (y - 2015)} for y in range(2015, 2025)]
        return [{"date": f"{y}-{m:02d}", "value": 2.0 + m / 10 + (y - 2015) / 5}
                for y in range(2015, 2025) for m in range(1, 13)]

    _fake_io(monkeypatch, main, obs_for)
    req = main.NLQueryRequest(query_text="inflación vs PBI per cápita del Banco Mundial", report_mode="sync")
    res = OrchestrationResult(["PN01271PM", "WB:NY.GDP.PCAP.KD:PER"], "2015-01", "2024-12",
                              "comparison", 0.9, "x", period_explicit=True)
    md = asyncio.run(main._build_query_response(req, res, time.monotonic())).model_dump()["metadata"]
    assert md["frequency"] == "anual" and "promedio" in (md["period_note"] or "")
    report_jobs.clear()


@pytest.mark.parametrize("consulta, en_dominio", [
    ("euro", True),
    ("la bolsa", True),
    ("¿Las cosas están más caras que el año pasado?", True),
    ("Piura", True),
    ("Madre de Dios", True),
    ("¿Va a llover mañana en Cusco?", False),
    ("¿Dónde compro una bolsa de tela?", False),
])
def test_vocabulario_de_dominio(consulta, en_dominio):
    from app.nlq.domain_guard import assess_domain

    assert assess_domain(consulta).strong_vocab is en_dominio


def _cc(texto):
    from app.nlq.frame import Concept
    from app.nlq.retrieval_plan import ConceptCandidates

    return ConceptCandidates(concept=Concept(text=texto))


def test_lecturas_alternativas_de_un_termino_suelto():
    from app.catalog.metadata_catalog import get_catalog
    from app.nlq.llm_orchestrator import reading_alternatives

    alts = reading_alternatives("liquidez", _cc("liquidez"), ["PN09831MM"])
    assert alts and len(alts) >= 2
    cat = get_catalog()
    principal = cat.get("PN09831MM").group
    for o in alts:
        assert o["series"][0] != "PN09831MM"
        assert cat.get(o["series"][0]).group != principal
        assert "liquidez" in f"{o['label']} {o['description']}".lower()


@pytest.mark.parametrize("consulta", [
    "liquidez en 2024",            # con año
    "liquidez en Piura",           # con departamento
    "¿Cómo está la economía?",     # panorama
])
def test_sin_lecturas_alternativas_si_la_consulta_esta_calificada(consulta):
    from app.nlq.llm_orchestrator import reading_alternatives

    assert reading_alternatives(consulta, _cc("liquidez"), ["PN09831MM"]) is None
