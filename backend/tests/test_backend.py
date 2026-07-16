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
    from app.catalog.metadata_catalog import get_catalog, FEATURED_CODES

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

    ok = len(cat.list_featured()) == len(FEATURED_CODES)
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
