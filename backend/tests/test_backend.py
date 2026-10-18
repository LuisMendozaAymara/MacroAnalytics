"""Tests backend — python -m tests.test_backend"""

import sys


def test_geography():
    from app.nlq.geography import analyze_geography, detect_departments
    from app.analysis.rag import query_wants_regional_mineral_overview

    cases = [
        ("cobre en puno", ["puno"], "specific", "RD12966DM", False),
        ("cbre en puno", ["puno"], "specific", "RD12966DM", False),
        ("cobre en moqueg", ["moquegua"], "specific", "RD12964DM", False),
        ("cobre por regiones", [], "none", None, True),
    ]
    passed = 0
    for query, exp_depts, exp_status, exp_code, exp_overview in cases:
        depts = detect_departments(query)
        geo = analyze_geography(query)
        overview = query_wants_regional_mineral_overview(query)
        ok = (
            depts == exp_depts
            and geo.status == exp_status
            and (exp_code is None or (geo.primary_series and geo.primary_series[0] == exp_code))
            and overview == exp_overview
        )
        print(f"  [{'OK' if ok else 'FAIL'}] {query!r} -> {depts} {geo.status}")
        passed += int(ok)
    return passed, len(cases)


def test_chart_selector():
    from app.charts.chart_selector import select_chart_type
    cases = [
        ("evolution", False, 12, "line"),
        ("evolution", True, 12, "line"),
        ("variation", False, 12, "bar_signed"),
        ("variation", True, 12, "bar_grouped"),
        ("point", False, 1, "kpi"),
        ("point", False, 100, "kpi"),
        ("comparison", True, 30, "scatter"),
        ("comparison", True, 10, "bar_grouped"),
        ("comparison", False, 10, "line"),
    ]
    passed = 0
    for analysis, cmp, pts, expected in cases:
        result = select_chart_type(analysis, cmp, pts)
        ok = result == expected
        status = "OK" if ok else "FAIL"
        print(f"  [{status}] select_chart_type({analysis!r}, cmp={cmp}, pts={pts}) -> {result!r}")
        if ok:
            passed += 1
    return passed, len(cases)


def test_data_processor():
    from app.bcrp.data_processor import process_series
    obs = [
        {"date": "2020-01", "value": 100.0},
        {"date": "2020-02", "value": 102.0},
        {"date": "2020-03", "value": 101.0},
    ]
    passed = 0
    total = 0

    filtered = process_series(obs, "2020-01", "2020-03", "evolution", "level")
    ok = len(filtered) == 3
    print(f"  [{'OK' if ok else 'FAIL'}] Filtrado evolucion: {len(filtered)} puntos")
    passed += ok
    total += 1

    variation = process_series(obs, "2020-01", "2020-03", "variation", "level")
    ok = variation[0]["value"] is None and variation[1]["value"] == 2.0
    print(f"  [{'OK' if ok else 'FAIL'}] Variacion calculada desde niveles")
    passed += ok
    total += 1

    pct_series = [
        {"date": "2020-01", "value": 0.5},
        {"date": "2020-02", "value": 0.3},
    ]
    no_recalc = process_series(pct_series, "2020-01", "2020-02", "variation", "monthly_pct")
    ok = no_recalc[0]["value"] == 0.5 and no_recalc[1]["value"] == 0.3
    print(f"  [{'OK' if ok else 'FAIL'}] Serie % mensual no se recalcula")
    passed += ok
    total += 1

    point = process_series(obs, "2020-01", "2020-03", "point", "level")
    ok = len(point) == 1 and point[0]["date"] == "2020-03"
    print(f"  [{'OK' if ok else 'FAIL'}] Valor puntual: ultimo periodo")
    passed += ok
    total += 1

    return passed, total


def test_metadata_catalog():
    from app.catalog.metadata_catalog import get_catalog, FEATURED_COUNT

    cat = get_catalog()
    passed = 0
    total = 0

    ok = cat.size > 10000
    print(f"  [{'OK' if ok else 'FAIL'}] CSV cargado: {cat.size} series")
    passed += ok
    total += 1

    meta = cat.get("PD39793AM")
    ok = meta is not None and "expectativas" in meta.name.lower()
    ok = ok and meta.category == "expectativas_empresariales"
    print(f"  [{'OK' if ok else 'FAIL'}] PD39793AM expectativas desde CSV")
    passed += ok
    total += 1

    tc = cat.get("PN01217PM")
    ok = tc is not None and "compra" in tc.name.lower()
    print(f"  [{'OK' if ok else 'FAIL'}] PN01217PM tipo cambio compra")
    passed += ok
    total += 1

    # Destacadas derivadas del catálogo (panorama de referencia), ya no una lista fija.
    ok = 3 <= len(cat.list_featured()) <= FEATURED_COUNT
    print(f"  [{'OK' if ok else 'FAIL'}] Series destacadas: {len(cat.list_featured())}")
    passed += ok
    total += 1

    hits = cat.search("PD04722MM", limit=5)
    ok = len(hits) >= 1 and hits[0].code == "PD04722MM"
    print(f"  [{'OK' if ok else 'FAIL'}] Busqueda por codigo exacto")
    passed += ok
    total += 1

    hits = cat.search("bancario compra", limit=20)
    codes = {h.code for h in hits}
    ok = "PN01217PM" in codes
    print(f"  [{'OK' if ok else 'FAIL'}] Busqueda por nombre (bancario compra)")
    passed += ok
    total += 1

    ok = "code" in cat.columns and "name" in cat.columns
    print(f"  [{'OK' if ok else 'FAIL'}] Columnas CSV detectadas: {list(cat.columns.keys())}")
    passed += ok
    total += 1

    return passed, total


def test_bcrp_client_parser():
    from app.bcrp.bcrp_client import parse_bcrp_period, to_bcrp_period, _parse_response

    passed = 0
    total = 0

    ok = to_bcrp_period("2018-01") == "2018-1"
    print(f"  [{'OK' if ok else 'FAIL'}] to_bcrp_period")
    passed += ok
    total += 1

    ok = parse_bcrp_period("Ene.2020") == "2020-01"
    print(f"  [{'OK' if ok else 'FAIL'}] parse_bcrp_period mensual")
    passed += ok
    total += 1

    ok = parse_bcrp_period("T1.20") == "2020-03" and parse_bcrp_period("T3.25") == "2025-09"
    print(f"  [{'OK' if ok else 'FAIL'}] parse_bcrp_period trimestral")
    passed += ok
    total += 1

    sample = {
        "config": {"series": [{"name": "TC Compra test"}]},
        "periods": [{"name": "Ene.2020", "values": ["3.50"]}],
    }
    parsed, names = _parse_response(sample, ["PN01217PM"])
    ok = parsed["PN01217PM"][0]["value"] == 3.5 and "TC" in names["PN01217PM"]
    print(f"  [{'OK' if ok else 'FAIL'}] _parse_response + nombres API")
    passed += ok
    total += 1

    return passed, total


# ── Planificación de gráficos guiada por datos ──────────────────────────────

def _synthetic_series():
    """Tres series mensuales (72 puntos) con rasgos contrastantes."""
    import math
    import random

    rng = random.Random(7)
    dates = [f"{2019 + i // 12}-{i % 12 + 1:02d}" for i in range(72)]
    trend = [100 + 0.8 * i + rng.gauss(0, 0.4) for i in range(72)]
    seasonal = [
        50 + 0.05 * i + 8 * math.sin(2 * math.pi * (i % 12) / 12) + rng.gauss(0, 0.5)
        for i in range(72)
    ]
    noisy = [rng.gauss(0.2, 1.0) for _ in range(72)]
    return dates, {"tendencia": trend, "estacional": seasonal, "ruido_pct": noisy}


def _plans_for(values, dates, audience, value_kind="level", analysis="evolution"):
    from app.charts.chart_selector import plan_chart_views
    from app.charts.series_traits import compute_series_traits

    traits = compute_series_traits(values, dates, frequency="mensual", value_kind=value_kind)
    return plan_chart_views(
        analysis, False, traits.n_points, value_kind=value_kind,
        frequency="mensual", audience_level=audience, traits=traits,
        seed="consulta de prueba",
    )


class _Checker:
    def __init__(self):
        self.passed = 0
        self.total = 0

    def __call__(self, ok, msg):
        print(f"  [{'OK' if ok else 'FAIL'}] {msg}")
        self.passed += bool(ok)
        self.total += 1

    @property
    def result(self):
        return self.passed, self.total


def test_series_traits():
    from app.charts.series_traits import compute_series_traits

    dates, series = _synthetic_series()
    check = _Checker()

    t = compute_series_traits(series["tendencia"], dates, frequency="mensual")
    check(t.trend_strength > 0.9 and t.volatility < 0.3,
          f"Tendencia fuerte: R2={t.trend_strength:.2f} vol={t.volatility:.2f}")
    s = compute_series_traits(series["estacional"], dates, frequency="mensual")
    check(s.is_seasonal, f"Estacionalidad detectada: {s.seasonality:.2f}")
    n = compute_series_traits(series["ruido_pct"], dates, frequency="mensual", value_kind="monthly_pct")
    check(n.is_volatile and n.crosses_zero and n.is_pct,
          f"Ruido en %: vol={n.volatility:.2f}, cruza cero")
    check(not t.is_seasonal and not n.is_seasonal, "Sin estacionalidad en tendencia/ruido")
    empty = compute_series_traits([None, None], frequency="trimestral")
    check(empty.n_points == 0 and empty.frequency == 4, "Serie vacía/None -> rasgos neutros")
    short = compute_series_traits([1.0, 2.0, None, 3.0])
    check(short.n_points == 3 and short.seasonality == 0.0, "Serie corta sin error")
    return check.result


def test_chart_planning():
    from app.charts.chart_selector import plan_chart_views

    dates, series = _synthetic_series()
    check = _Checker()

    expected_count = {"ciudadano": 4, "estudiante": 5, "profesional": 6}
    combos = {}
    for name, values in series.items():
        kind = "monthly_pct" if name == "ruido_pct" else "level"
        for audience, count in expected_count.items():
            plans = _plans_for(values, dates, audience, value_kind=kind)
            types = [p.chart_type for p in plans]
            combos[(name, audience)] = types
            print(f"      {name:<11} {audience:<12} {types}")
            check(len(plans) == count, f"{name}/{audience}: {len(plans)} gráficos")
            check(types[0] == "kpi", f"{name}/{audience}: KPI primero")
            check(len(set(types)) == len(types), f"{name}/{audience}: sin tipos duplicados")
            featured = [p for p in plans if p.featured]
            check(
                2 <= len(featured) <= 3 and all(p.chart_type != "kpi" for p in featured),
                f"{name}/{audience}: {len(featured)} destacados (sin KPI)",
            )
            scores = [p.score for p in plans[1:]]
            check(scores == sorted(scores, reverse=True), f"{name}/{audience}: orden por puntaje")
            check("heatmap" not in types or name == "estacional",
                  f"{name}/{audience}: heatmap solo si estacional")

    distinct = {tuple(combos[(n, "profesional")]) for n in series}
    check(len(distinct) == 3, "Rasgos distintos -> conjuntos/orden distintos (profesional)")
    distinct_c = {tuple(combos[(n, "ciudadano")]) for n in series}
    check(len(distinct_c) >= 2, "Rasgos distintos -> planes distintos (ciudadano)")
    check("heatmap" in combos[("estacional", "profesional")], "Serie estacional -> heatmap (profesional)")
    check("heatmap" not in combos[("estacional", "ciudadano")], "Ciudadano evita heatmap")
    check("histogram" in combos[("ruido_pct", "profesional")], "Serie volátil -> histograma (profesional)")

    short = plan_chart_views("evolution", False, 12, audience_level="profesional",
                             values=series["estacional"][:12], dates=dates[:12])
    check("heatmap" not in [p.chart_type for p in short], "Sin heatmap con pocos puntos")

    var_plans = plan_chart_views("variation", False, 72, values=series["ruido_pct"], dates=dates,
                                 value_kind="monthly_pct", audience_level="profesional")
    traj = [p for p in var_plans if p.title_suffix == "Trayectoria de la variación"]
    check(all(p.view_analysis == "variation" for p in traj),
          "Trayectoria de la variación grafica la variación")

    point = plan_chart_views("point", False, 36, values=series["tendencia"][-36:],
                             dates=dates[-36:], audience_level="estudiante")
    windows = [p.recent_months for p in point if p.chart_type != "kpi"]
    check(all(w is None or w >= 12 for w in windows) and len(point) == 5,
          "Puntual: vistas con historial (ventanas ≥12)")

    tiny = plan_chart_views("evolution", False, 2, audience_level="ciudadano")
    check(len(tiny) >= 3, f"Mínimo 3 vistas con serie mínima ({len(tiny)})")

    a = [p.chart_type for p in _plans_for(series["estacional"], dates, "estudiante")]
    b = [p.chart_type for p in _plans_for(series["estacional"], dates, "estudiante")]
    check(a == b, "Selección determinista para la misma consulta")
    return check.result


def test_chart_builder_payloads():
    from main import ChartConfig
    from app.charts.chart_builder import build_chart_config
    from app.charts.chart_selector import ChartViewPlan
    from app.catalog.metadata_catalog import SeriesMeta

    dates, series = _synthetic_series()
    raw = {"X": [{"date": d, "value": v} for d, v in zip(dates, series["estacional"])]}
    meta = SeriesMeta(
        code="X", name="Serie X", name_short="Serie X", category="c", category_label="C",
        group="g", unit="u", frequency="mensual", value_kind="level",
        date_start=dates[0], date_end=dates[-1], source="BCRP",
    )
    check = _Checker()

    def build(ctype, view, recent=None, featured=False):
        plan = ChartViewPlan(ctype, view, "T", "R", 1, "S", recent_months=recent,
                             featured=featured, score=7.5)
        return build_chart_config(
            plan, main_code="X", serie_meta=meta, compare_code=None, compare_meta=None,
            raw_by_code=raw, api_names={}, date_from=dates[0], date_to=dates[-1],
        )

    dumped = ChartConfig(**build("heatmap", "variation", featured=True)).model_dump()
    check(bool(dumped.get("heatmap")) and len(dumped["heatmap"]["z"]) == 6,
          "ChartConfig conserva heatmap")
    check(dumped["metadata"]["featured"] is True and dumped["metadata"]["score"] == 7.5,
          "metadata.featured / metadata.score")
    wf = ChartConfig(**build("waterfall", "evolution", 12)).model_dump()
    check(bool(wf.get("waterfall")) and len(wf["waterfall"]["measures"]) == 12,
          "ChartConfig conserva waterfall")
    kpi = build("kpi", "evolution")
    check(len(kpi["series"][0]["values"]) == 2, "KPI con último dato y anterior")
    return check.result


def test_api(base_url: str = "http://localhost:8000"):
    try:
        import httpx
    except ImportError:
        print("  [SKIP] httpx no instalado")
        return 0, 0

    client = httpx.Client(base_url=base_url, timeout=60)
    passed = 0
    total = 0

    try:
        r = client.get("/series", params={"featured": "true"})
    except httpx.ConnectError:
        print(f"  [SKIP] Servidor no disponible en {base_url}")
        return 0, 0
    codes = {s["code"] for s in r.json()} if r.status_code == 200 else set()
    ok = r.status_code == 200 and "PN01217PM" in codes and "PN01288PM" not in codes
    print(f"  [{'OK' if ok else 'FAIL'}] GET /series catalogo actualizado")
    passed += ok
    total += 1

    r = client.get("/series", params={"q": "tipo cambio bancario", "limit": 30})
    search_codes = {s["code"] for s in r.json()} if r.status_code == 200 else set()
    ok = r.status_code == 200 and "PN01217PM" in search_codes
    print(f"  [{'OK' if ok else 'FAIL'}] GET /series?q=tipo cambio bancario")
    passed += ok
    total += 1

    r = client.get("/series", params={"q": "PN01217", "limit": 5})
    ok = r.status_code == 200 and r.json()[0]["code"] == "PN01217PM"
    print(f"  [{'OK' if ok else 'FAIL'}] GET /series?q=PN01217 (prefijo codigo)")
    passed += ok
    total += 1

    payload = {
        "series_code": "PN01217PM",
        "date_from": "2023-01",
        "date_to": "2023-06",
        "analysis_type": "evolution",
    }
    r = client.post("/visualize", json=payload)
    ok = r.status_code == 200 and r.json()["chart_type"] == "line"
    print(f"  [{'OK' if ok else 'FAIL'}] POST /visualize TC -> line")
    passed += ok
    total += 1

    payload["analysis_type"] = "comparison"
    r = client.post("/visualize", json=payload)
    ok = r.status_code == 400
    print(f"  [{'OK' if ok else 'FAIL'}] Comparacion sin 2da serie -> 400")
    passed += ok
    total += 1

    payload = {
        "series_code": "PN01271PM",
        "date_from": "2023-01",
        "date_to": "2023-06",
        "analysis_type": "variation",
    }
    r = client.post("/visualize", json=payload)
    ok = r.status_code == 200 and r.json()["chart_type"] == "bar_signed"
    print(f"  [{'OK' if ok else 'FAIL'}] Inflacion mensual variacion -> bar_signed")
    passed += ok
    total += 1

    return passed, total


if __name__ == "__main__":
    results = []
    print("\n" + "=" * 55)
    print("  OE2 — TEST SUITE (BCRPData API)")
    print("=" * 55)

    print("\n[1] Geography / cobre departamental")
    results.append(test_geography())

    print("\n[2] Chart Selector")
    results.append(test_chart_selector())

    print("\n[2b] Series traits")
    results.append(test_series_traits())

    print("\n[2c] Planificacion de graficos (datos + audiencia)")
    results.append(test_chart_planning())

    print("\n[2d] Payloads heatmap/waterfall/KPI")
    results.append(test_chart_builder_payloads())

    print("\n[3] Data Processor")
    results.append(test_data_processor())

    print("\n[4] Metadata CSV")
    results.append(test_metadata_catalog())

    print("\n[5] Parser BCRP API")
    results.append(test_bcrp_client_parser())

    print("\n[6] API Integration")
    import os
    base = os.environ.get("API_BASE_URL", "http://localhost:8002")
    results.append(test_api(base))

    total_p = sum(r[0] for r in results)
    total_t = sum(r[1] for r in results)
    print("\n" + "=" * 55)
    print(f"  RESULTADO: {total_p}/{total_t}")
    print("=" * 55 + "\n")
    sys.exit(0 if total_p == total_t else 1)
