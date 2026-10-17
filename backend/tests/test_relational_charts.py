"""Selección y construcción de vistas relacionales para consultas multi-serie."""
import random

import numpy as np
import pytest

from app.catalog.metadata_catalog import SeriesMeta
from app.charts.chart_builder import build_all_charts
from app.charts.chart_selector import (
    overview_pair_extra,
    plan_chart_views,
    plan_overview_combined,
)
from app.charts.relation_builder import (
    build_overview_combined,
    pair_relation_from_raw,
    refresh_relation_texts,
)
from app.charts.relations import ADVANCED_RELATION_TYPES
from app.charts.series_traits import compute_series_traits

N = 72
DATES = [f"{2019 + i // 12}-{i % 12 + 1:02d}" for i in range(N)]


def _meta(code, unit, kind="level", freq="mensual"):
    return SeriesMeta(
        code=code, name=f"Serie {code}", name_short=f"Serie {code}", category="c",
        category_label="C", group="g", unit=unit, frequency=freq, value_kind=kind,
        date_start="2000-01", date_end="2030-12", source="BCRP",
    )


def _raw(values, dates=DATES):
    return [{"date": d, "value": v} for d, v in zip(dates, values)]


def _pair(seed=1):
    """A adelanta a B en 3 meses (sobre variaciones), mismas unidades."""
    rng = random.Random(seed)
    shocks = [rng.gauss(0, 1) for _ in range(N + 3)]
    a, b = [100.0], [98.0]
    for i in range(1, N):
        a.append(a[-1] * (1 + (0.3 + shocks[i + 3]) / 100))
        b.append(b[-1] * (1 + (0.3 + shocks[i] + rng.gauss(0, 0.2)) / 100))
    return a, b


def _plans(audience, rel, values):
    t = compute_series_traits(values, DATES, frequency="mensual")
    return plan_chart_views(
        "comparison", True, t.n_points, frequency="mensual", audience_level=audience,
        traits=t, seed="consulta comparativa", relation=rel,
    )


@pytest.fixture(scope="module")
def same_unit():
    a, b = _pair()
    raw = {"A": _raw(a), "B": _raw(b)}
    metas = (_meta("A", "Millones de S/"), _meta("B", "Millones de S/"))
    rel = pair_relation_from_raw(
        main_code="A", serie_meta=metas[0], compare_code="B", compare_meta=metas[1],
        raw_by_code=raw, date_from=DATES[0], date_to=DATES[-1],
    )
    return a, b, raw, metas, rel


@pytest.fixture(scope="module")
def mixed_units():
    a, b = _pair(2)
    b = [v * 40 for v in b]
    raw = {"A": _raw(a), "B": _raw(b)}
    metas = (_meta("A", "S/ por US$"), _meta("B", "Millones de US$"))
    rel = pair_relation_from_raw(
        main_code="A", serie_meta=metas[0], compare_code="B", compare_meta=metas[1],
        raw_by_code=raw, date_from=DATES[0], date_to=DATES[-1],
    )
    return a, b, raw, metas, rel


@pytest.mark.parametrize("audience,count", [("ciudadano", 4), ("estudiante", 5), ("profesional", 6)])
def test_reglas_generales(same_unit, mixed_units, audience, count):
    for a, _b, _raw_, _metas, rel in (same_unit, mixed_units):
        plans = _plans(audience, rel, a)
        types = [p.chart_type for p in plans]
        assert len(plans) == count
        assert types[0] == "kpi"
        assert len(set(types)) == len(types)
        assert "scatter" not in types  # la dispersión pasa a ser la de regresión


def test_audiencias_misma_unidad(same_unit):
    a, _b, _raw_, _metas, rel = same_unit
    ciud = [p.chart_type for p in _plans("ciudadano", rel, a)]
    assert "difference" in ciud
    assert not set(ciud) & set(ADVANCED_RELATION_TYPES)
    est = [p.chart_type for p in _plans("estudiante", rel, a)]
    assert {"difference", "scatter_regression"} <= set(est)
    prof = [p.chart_type for p in _plans("profesional", rel, a)]
    assert {"difference", *ADVANCED_RELATION_TYPES} <= set(prof)


def test_audiencias_unidades_distintas(mixed_units):
    a, _b, _raw_, _metas, rel = mixed_units
    assert not rel.comparable
    ciud = [p.chart_type for p in _plans("ciudadano", rel, a)]
    assert "index100" in ciud and "difference" not in ciud and "spread" not in ciud
    prof = [p.chart_type for p in _plans("profesional", rel, a)]
    assert "index100" in prof and "lag_correlation" in prof
    # La línea superpuesta con unidades distintas queda penalizada frente a base 100.
    plans = _plans("estudiante", rel, a)
    scores = {p.chart_type: p.score for p in plans}
    assert scores["index100"] > scores.get("line", -99)


def test_doble_eje_solo_sin_base_100():
    pct = [{"date": d, "value": v} for d, v in zip(DATES, [(-1) ** i * 0.5 + 0.1 * i for i in range(N)])]
    lvl = _raw([1000 + 10 * i for i in range(N)])
    rel = pair_relation_from_raw(
        main_code="P", serie_meta=_meta("P", "Var%", "monthly_pct"), compare_code="L",
        compare_meta=_meta("L", "Millones de S/"), raw_by_code={"P": pct, "L": lvl},
        date_from=DATES[0], date_to=DATES[-1],
    )
    assert rel.eligible("dual_axis") and not rel.eligible("index100")
    assert rel.primary_simple_type() == "dual_axis"


def test_pocas_observaciones_sin_vistas_analiticas(same_unit):
    a, b, _raw_, metas, _rel = same_unit
    raw = {"A": _raw(a[:20], DATES[:20]), "B": _raw(b[:20], DATES[:20])}
    rel = pair_relation_from_raw(
        main_code="A", serie_meta=metas[0], compare_code="B", compare_meta=metas[1],
        raw_by_code=raw, date_from=DATES[0], date_to=DATES[19],
    )
    t = compute_series_traits(a[:20], DATES[:20], frequency="mensual")
    plans = plan_chart_views("comparison", True, 20, audience_level="profesional",
                             traits=t, relation=rel)
    types = {p.chart_type for p in plans}
    assert not types & set(ADVANCED_RELATION_TYPES)
    assert "difference" in types


def test_builder_estadisticas_y_textos(same_unit):
    a, b, raw, metas, rel = same_unit
    plans = _plans("profesional", rel, a)
    charts = build_all_charts(
        plans, main_code="A", serie_meta=metas[0], compare_code="B", compare_meta=metas[1],
        raw_by_code=raw, api_names={"A": "Serie A", "B": "Serie B"},
        date_from=DATES[0], date_to=DATES[-1], relation=rel,
    )
    by_type = {c["chart_type"]: c for c in charts}
    required = {"chart_type", "title", "x_label", "y_label", "unit", "series", "description", "metadata"}
    for c in charts:  # mismo contrato que ChartConfig en main.py
        assert required <= set(c) and c["title"] and c["description"]
    assert {"difference", "scatter_regression", "lag_correlation", "rolling_correlation"} <= set(by_type)

    sc = by_type["scatter_regression"]["metadata"]["relations"]
    assert sc["n"] == N
    assert sc["pearson_r"] == pytest.approx(np.corrcoef(a, b)[0, 1], abs=1e-4)
    slope, _ = np.polyfit(a, b, 1)
    assert sc["slope"] == pytest.approx(slope, rel=1e-4)
    assert sc["r2"] == pytest.approx(sc["pearson_r"] ** 2, abs=1e-3)
    assert "r = " in by_type["scatter_regression"]["description"]

    lag = by_type["lag_correlation"]
    assert lag["series"][0]["dates"] == [str(k) for k in range(-12, 13)]
    rel_md = lag["metadata"]["relations"]
    # A adelanta a B en 3 meses: rezago positivo y frase interpretativa.
    assert rel_md["best_lag"] == 3 and rel_md["best_lag_r"] > 0.8
    assert "Serie A tiende a anticipar a Serie B en 3 meses" in lag["description"]
    ca = np.diff(a) / np.array(a[:-1]) * 100
    cb = np.diff(b) / np.array(b[:-1]) * 100
    assert rel_md["best_lag_r"] == pytest.approx(np.corrcoef(ca[:-3], cb[3:])[0, 1], abs=1e-4)

    roll = by_type["rolling_correlation"]["series"][0]["values"]
    assert roll[:11] == [None] * 11
    # La primera ventana tolera la variación inicial faltante (11 de 12 pares).
    assert roll[11] == pytest.approx(np.corrcoef(ca[:11], cb[:11])[0, 1], abs=1e-4)
    assert roll[-1] == pytest.approx(np.corrcoef(ca[-12:], cb[-12:])[0, 1], abs=1e-4)

    diff = by_type["difference"]
    assert diff["series"][0]["values"] == pytest.approx(a)
    assert "Brecha promedio" in diff["description"]


def test_builder_index100(mixed_units):
    a, b, raw, metas, rel = mixed_units
    plans = [p for p in _plans("ciudadano", rel, a) if p.chart_type == "index100"]
    charts = build_all_charts(
        plans, main_code="A", serie_meta=metas[0], compare_code="B", compare_meta=metas[1],
        raw_by_code=raw, api_names={}, date_from=DATES[0], date_to=DATES[-1], relation=rel,
    )
    (c,) = charts
    assert c["unit"] == "Índice (base 100)"
    assert c["series"][0]["values"][0] == pytest.approx(100.0)
    assert c["series"][1]["values"][-1] == pytest.approx(b[-1] / b[0] * 100, rel=1e-9)
    assert f"Base 100 = {DATES[0]}" in c["description"]


def test_refresh_textos_con_etiquetas_finales(same_unit):
    a, b, raw, metas, rel = same_unit
    plans = [p for p in _plans("profesional", rel, a)
             if p.chart_type in ("lag_correlation", "difference")]
    charts = build_all_charts(
        plans, main_code="A", serie_meta=metas[0], compare_code="B", compare_meta=metas[1],
        raw_by_code=raw, api_names={}, date_from=DATES[0], date_to=DATES[-1], relation=rel,
    )
    for c in charts:  # simula la humanización que deforma nombres derivados
        for s in c["series"]:
            s["name"] = "xx"
    refresh_relation_texts(charts, {"A": "el crédito", "B": "la inversión"}.get)
    by_type = {c["chart_type"]: c for c in charts}
    assert by_type["difference"]["series"][0]["name"] == "el crédito"
    assert "el crédito tiende a anticipar a la inversión" in by_type["lag_correlation"]["description"]
    assert "el crédito vs la inversión" in by_type["lag_correlation"]["title"]


def test_overview_combinado():
    pts = lambda vals: _raw(vals)  # noqa: E731
    up = [100 + i for i in range(N)]
    assert plan_overview_combined([(pts(up), "S/", "level"), (pts([v * 1.1 for v in up]), "S/", "level")]) == "difference"
    assert plan_overview_combined([(pts(up), "S/", "level")] * 3) == "line"
    assert plan_overview_combined([(pts(up), "S/", "level"), (pts([v * 50 for v in up]), "US$", "level")]) == "index100"
    assert plan_overview_combined([(pts([1.0, -0.5] * 36), "%", "monthly_pct"), (pts(up), "US$", "level")]) == "dual_axis"

    items = [("A", _meta("A", "S/"), pts(up), "A"), ("B", _meta("B", "US$"), pts([v * 50 for v in up]), "B"),
             ("C", _meta("C", "t"), pts([v * 3 for v in up]), "C")]
    cfg = build_overview_combined("index100", items, palette=["#1", "#2", "#3"],
                                  date_from=DATES[0], date_to=DATES[-1])
    assert cfg["chart_type"] == "index100" and len(cfg["series"]) == 3
    assert all(s["values"][0] == pytest.approx(100.0) for s in cfg["series"])
    assert cfg["metadata"]["relations"]["index_base_date"] == DATES[0]


def test_overview_extra_por_audiencia(same_unit):
    *_, rel = same_unit
    assert overview_pair_extra(rel, "ciudadano") is None
    assert overview_pair_extra(rel, "estudiante") == "scatter_regression"
    assert overview_pair_extra(rel, "profesional") == "lag_correlation"


def test_unidad_desconocida_y_etiquetas_repetidas():
    from app.charts.relation_builder import display_unit, effective_unit
    from app.charts.relations import compute_pair_relation

    rin = _meta("R", "—")
    rin = rin.__class__(**{**rin.__dict__, "name_short": "Reservas Internacionales Netas (millones US$)"})
    assert display_unit(rin) == "millones US$"
    chile = _meta("C", "—")
    assert display_unit(chile) == "" and effective_unit(chile) == "grupo g"
    pts = _raw([100 + i for i in range(30)])
    # «—» en ambas no cuenta como misma unidad.
    assert not compute_pair_relation(pts, pts, main_unit="—", compare_unit="—").same_unit
    assert plan_overview_combined([(pts, "—", "level"), (pts, "—", "level")]) == "index100"

    a, b = _pair()
    raw = {"A": _raw(a), "B": _raw(b)}
    metas = (_meta("A", "S/"), _meta("B", "S/"))
    rel = pair_relation_from_raw(main_code="A", serie_meta=metas[0], compare_code="B",
                                 compare_meta=metas[1], raw_by_code=raw,
                                 date_from=DATES[0], date_to=DATES[-1])
    plans = [p for p in _plans("estudiante", rel, a) if p.chart_type == "difference"]
    charts = build_all_charts(plans, main_code="A", serie_meta=metas[0], compare_code="B",
                              compare_meta=metas[1], raw_by_code=raw,
                              api_names={"A": "TCR bilateral - Chile", "B": "TCR bilateral - Colombia"},
                              date_from=DATES[0], date_to=DATES[-1], relation=rel)
    refresh_relation_texts(charts, lambda code: "tipo de cambio")
    assert "Chile vs Colombia" in charts[0]["title"]
    assert [s["name"] for s in charts[0]["series"]] == ["Chile", "Colombia"]
