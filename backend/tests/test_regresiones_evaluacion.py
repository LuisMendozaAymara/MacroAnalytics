"""Regresiones de los errores detectados en la evaluación de la tesis (rama ajuste-rag)."""

import asyncio

import httpx

from app.bcrp import bcrp_client


def _mock_bcrp(monkeypatch, handler):
    """Sustituye los clientes httpx del módulo por unos con transporte simulado."""
    transport = httpx.MockTransport(handler)
    real_async, real_sync = httpx.AsyncClient, httpx.Client
    monkeypatch.setattr(
        bcrp_client.httpx, "AsyncClient",
        lambda **kw: real_async(transport=transport, **kw),
    )
    monkeypatch.setattr(
        bcrp_client.httpx, "Client",
        lambda **kw: real_sync(transport=transport, **kw),
    )


# Respuestas reales de la API: cada código devuelve su propia columna.
_SERIES = {
    "PN01276PM": ("IPC SAE (var% mensual)", "0.009"),
    "PN01277PM": ("IPC SAE (var% 12 meses)", "2.86"),
}


def _handler_por_codigo(request: httpx.Request) -> httpx.Response:
    codes = request.url.path.split("/api/")[1].split("/")[0].split("-")
    # Simula el comportamiento real: columnas ordenadas por código, no por la URL.
    codes = sorted(codes)
    return httpx.Response(200, json={
        "config": {"series": [{"name": _SERIES[c][0]} for c in codes]},
        "periods": [{"name": "Ene.2024", "values": [_SERIES[c][1] for c in codes]}],
    })


def test_bug1_series_no_se_intercambian(monkeypatch):
    _mock_bcrp(monkeypatch, _handler_por_codigo)
    codes = ["PN01277PM", "PN01276PM"]
    for fetched in (
        bcrp_client.fetch_series(codes, "2024-01", "2024-01"),
        asyncio.run(bcrp_client.fetch_series_async(codes, "2024-01", "2024-01")),
    ):
        assert fetched["observations"]["PN01277PM"][0]["value"] == 2.86
        assert fetched["observations"]["PN01276PM"][0]["value"] == 0.009
        assert "12 meses" in fetched["api_names"]["PN01277PM"]
        assert "mensual" in fetched["api_names"]["PN01276PM"]


def test_bug1_una_serie_sin_datos_no_tumba_las_demas(monkeypatch):
    def handler(request):
        if "PN01276PM" in request.url.path:
            return httpx.Response(200, json={"config": {}, "periods": []})
        return _handler_por_codigo(request)

    _mock_bcrp(monkeypatch, handler)
    fetched = asyncio.run(
        bcrp_client.fetch_series_async(["PN01277PM", "PN01276PM"], "2024-01", "2024-01")
    )
    assert fetched["observations"]["PN01276PM"] == []
    assert fetched["observations"]["PN01277PM"][0]["value"] == 2.86


def test_bug2_rango_segun_frecuencia():
    url = bcrp_client._build_get_url
    assert url(["PM04863AA"], "2021-01", "2023-12").endswith("/PM04863AA/json/2021/2023/esp")
    assert url(["PN39868FQ"], "2023-01", "2023-12").endswith("/json/2023-1/2023-4/esp")
    assert url(["PN39868FQ"], "2023-05", "2023-08").endswith("/json/2023-2/2023-3/esp")
    assert url(["PD04637PD"], "2024-01", "2024-02").endswith("/json/2024-1-1/2024-2-29/esp")
    assert url(["PN01277PM"], "2018-01", "2018-12").endswith("/json/2018-1/2018-12/esp")
    assert bcrp_client.to_bcrp_period("2018-01") == "2018-1"


def test_bug3_series_diarias():
    from app.bcrp.data_processor import process_series

    assert bcrp_client.parse_bcrp_period("02.Ene.24") == "2024-01-02"
    assert bcrp_client.parse_bcrp_period("15.Dic.97") == "1997-12-15"
    assert bcrp_client.parse_bcrp_period("Ene.2024") == "2024-01"
    payload = {
        "config": {"series": [{"name": "TC Compra"}]},
        "periods": [
            {"name": "02.Ene.24", "values": ["n.d."]},
            {"name": "03.Ene.24", "values": ["3.732"]},
            {"name": "01.Feb.24", "values": ["3.80"]},
        ],
    }
    parsed, _ = bcrp_client._parse_response(payload, ["PD04637PD"])
    assert [o["date"] for o in parsed["PD04637PD"]] == ["2024-01-02", "2024-01-03", "2024-02-01"]
    # El rango mensual del planificador incluye todos los días del mes.
    kept = process_series(parsed["PD04637PD"], "2024-01", "2024-01", "evolution")
    assert [o["date"] for o in kept] == ["2024-01-02", "2024-01-03"]


def _meta(code, value_kind, unit="u"):
    from app.catalog.metadata_catalog import SeriesMeta
    return SeriesMeta(
        code=code, name=code, name_short=code, category="c", category_label="C",
        group="g", unit=unit, frequency="mensual", value_kind=value_kind,
        date_start="2020-01", date_end="2020-12", source="BCRP",
    )


def test_bug4_histograma_una_sola_variacion():
    from app.charts.chart_builder import build_chart_config
    from app.charts.chart_selector import ChartViewPlan

    dates = [f"2020-{m:02d}" for m in range(1, 8)]
    niveles = [100.0, 110.0, 99.0, 108.9, 119.79, 107.811, 118.5921]  # ±10% alternado
    plan = ChartViewPlan("histogram", "variation", "T", "R", 1, "S")

    def build(code, kind, values):
        raw = {code: [{"date": d, "value": v} for d, v in zip(dates, values)]}
        return build_chart_config(
            plan, main_code=code, serie_meta=_meta(code, kind), compare_code=None,
            compare_meta=None, raw_by_code=raw, api_names={},
            date_from=dates[0], date_to=dates[-1],
        )

    nivel = build("N", "level", niveles)["series"][0]["values"]
    assert [round(v, 6) for v in nivel] == [10.0, -10.0, 10.0, 10.0, -10.0, 10.0]
    pct = [1.5, -0.2, 0.3, 0.8, 2.0, -1.0, 0.4]
    assert build("P", "monthly_pct", pct)["series"][0]["values"] == pct


def test_bug5_consulta_con_departamento_no_lanza_nameerror():
    from app.nlq.llm_orchestrator import OrchestrationResult, _constrain_outcome_to_geography

    for query in ("inflación en Lima", "empleo en cusco"):
        outcome = OrchestrationResult(
            ["PN01273PM"], "2020-01", "2020-12", "evolution", 0.9, "x"
        )
        result = _constrain_outcome_to_geography(query, outcome)
        assert result.series == ["PN01273PM"]


def test_bug6_panorama_no_supera_seis_vistas(monkeypatch):
    import time

    import main
    from app.nlq.llm_orchestrator import OrchestrationResult

    codes = ["PN01273PM", "PN01276PM", "PN01277PM", "PN38705PM", "PN01207PM", "PN01217PM"]
    dates = [f"2023-{m:02d}" for m in range(1, 13)]

    async def fake_fetch(series, date_from, date_to):
        return {
            "observations": {
                c: [{"date": d, "value": 100.0 + i + j} for j, d in enumerate(dates)]
                for i, c in enumerate(series)
            },
            "api_names": {},
        }

    class _Web:
        def has_content(self):
            return False

        def to_source_dicts(self):
            return []

    async def fake_web(*a, **k):
        return _Web()

    async def fake_analysis(**k):
        return "síntesis", False, {}

    async def fake_register(**k):
        return None

    monkeypatch.setattr(main, "fetch_series_async", fake_fetch)
    monkeypatch.setattr(main, "fetch_web_context", fake_web)
    monkeypatch.setattr(main, "generate_overview_analysis", fake_analysis)
    monkeypatch.setattr(main, "register_query", fake_register)
    monkeypatch.setattr(
        main, "clamp_date_range_with_note", lambda s, a, b, **k: (a, b, None)
    )

    async def run():
        req = main.NLQueryRequest(query_text="panorama macroeconómico 2023")
        res = OrchestrationResult(codes, "2023-01", "2023-12", "overview", 0.9, "x")
        return await main._build_overview_response(req, res, time.monotonic())

    resp = asyncio.run(run())
    assert len(resp.charts) == 6
    assert resp.charts[0].metadata["view_analysis"] == "comparison"


def test_bug7_codigos_duplicados_se_eliminan(monkeypatch):
    import time

    import main
    from app.nlq.llm_orchestrator import OrchestrationResult

    vistos: list[list[str]] = []

    async def fake_overview(req, result, t0, username=None):
        vistos.append(list(result.series))
        return "ok"

    monkeypatch.setattr(main, "_build_overview_response", fake_overview)
    res = OrchestrationResult(
        ["PD04722MM", "PD04722MM", "PN01273PM"], "2023-01", "2023-12", "overview", 0.9, "x"
    )
    asyncio.run(main._build_query_response(
        main.NLQueryRequest(query_text="q"), res, time.monotonic()
    ))
    assert vistos == [["PD04722MM", "PN01273PM"]]


def test_bug7_descripcion_sin_cambio_dice_se_mantuvo():
    import main
    from app.charts import chart_builder

    data = [
        {"date": "2024-01", "value": 2.451},
        {"date": "2024-02", "value": 2.60},
        {"date": "2024-03", "value": 2.449},
    ]
    for fn in (chart_builder._generate_description, main._generate_description):
        text = fn("Tasa", "%", data, "evolution", "2024-01", "2024-03", "level")
        assert "se mantuvo en 2.45 %" in text and "disminuyó" not in text
        subida = fn("Tasa", "%", data[:2], "evolution", "2024-01", "2024-02", "level")
        assert "incrementó de 2.45 a 2.60" in subida
