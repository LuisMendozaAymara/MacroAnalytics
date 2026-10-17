"""Pruebas de las estadísticas relacionales (contra valores a mano y numpy)."""
import math
import random

import numpy as np
import pytest

from app.charts.relations import (
    align_series,
    best_lag,
    compute_pair_relation,
    cross_correlation,
    lag_sentence,
    lagged_correlation,
    linear_fit,
    magnitude_ratio,
    pearson,
    period_changes,
    rebase_100,
    rolling_correlation,
    spread,
    unit_key,
)


def _dates(n, start=2015):
    return [f"{start + i // 12}-{i % 12 + 1:02d}" for i in range(n)]


def test_pearson_a_mano():
    # x = 1..5, y = 2,4,5,4,5 → r = 6 / sqrt(10 · 6) = 0,7746
    r = pearson([1, 2, 3, 4, 5], [2, 4, 5, 4, 5])
    assert r == pytest.approx(6 / math.sqrt(60), abs=1e-12)


def test_pearson_none_y_varianza_nula():
    assert pearson([1, None, 3, 4], [2, 5, None, 8]) is None  # solo 2 pares
    assert pearson([1, 1, 1, 1], [1, 2, 3, 4]) is None
    assert pearson([1, 2, 3, None, 5], [2, 4, 6, 100, 10]) == pytest.approx(1.0)


def test_linear_fit_a_mano_y_numpy():
    fit = linear_fit([1, 2, 3, 4, 5], [2, 4, 5, 4, 5])
    # slope = Sxy / Sxx = 6 / 10; intercept = 4 − 0,6 · 3 = 2,2
    assert fit.slope == pytest.approx(0.6)
    assert fit.intercept == pytest.approx(2.2)
    assert fit.r2 == pytest.approx(0.6, abs=1e-12)
    rng = np.random.default_rng(7)
    x = rng.normal(size=80)
    y = 3.0 - 1.7 * x + rng.normal(scale=0.5, size=80)
    fit = linear_fit(list(x), list(y))
    slope, intercept = np.polyfit(x, y, 1)
    assert fit.slope == pytest.approx(slope, rel=1e-9)
    assert fit.intercept == pytest.approx(intercept, rel=1e-9)
    assert fit.r == pytest.approx(np.corrcoef(x, y)[0, 1], rel=1e-9)
    assert fit.n == 80


def test_lagged_correlation_convencion_y_numpy():
    rng = np.random.default_rng(3)
    x = rng.normal(size=120)
    y = np.empty(120)
    y[:4] = rng.normal(size=4)
    y[4:] = x[:-4] + rng.normal(scale=0.3, size=116)  # x adelanta a y en 4
    c = lagged_correlation(list(x), list(y), 4)
    assert c.n == 116
    assert c.r == pytest.approx(np.corrcoef(x[:-4], y[4:])[0, 1], rel=1e-9)
    c_neg = lagged_correlation(list(x), list(y), -2)
    assert c_neg.r == pytest.approx(np.corrcoef(x[2:], y[:-2])[0, 1], rel=1e-9)
    ccf = cross_correlation(list(x), list(y), 12)
    assert [c.lag for c in ccf] == list(range(-12, 13))
    best = best_lag(ccf)
    assert best.lag == 4 and best.r > 0.9
    # Si y se adelanta, el mejor rezago es negativo.
    assert best_lag(cross_correlation(list(y), list(x), 12)).lag == -4


def test_best_lag_empate_prefiere_menor_rezago():
    from app.charts.relations import LagCorrelation

    ccf = [LagCorrelation(-3, 0.801, 30), LagCorrelation(1, -0.8, 30), LagCorrelation(5, 0.5, 30)]
    assert best_lag(ccf).lag == 1
    assert best_lag([LagCorrelation(0, None, 2)]) is None


def test_rolling_correlation_numpy():
    rng = np.random.default_rng(11)
    x = rng.normal(size=40)
    y = 0.5 * x + rng.normal(size=40)
    roll = rolling_correlation(list(x), list(y), 12)
    assert roll[:11] == [None] * 11
    for i in (11, 20, 39):
        assert roll[i] == pytest.approx(np.corrcoef(x[i - 11 : i + 1], y[i - 11 : i + 1])[0, 1], rel=1e-9)


def test_transformaciones():
    assert rebase_100([50, 75, None, 100], 50) == [100.0, 150.0, None, 200.0]
    assert rebase_100([1, 2], 0) == [None, None]
    assert spread([5, 3, None], [2, 4, 1]) == [3, -1, None]
    ch = period_changes([100, 110, None, 99], is_pct=False)
    assert ch[0] is None and ch[1] == pytest.approx(10.0) and ch[2] is None and ch[3] is None
    assert period_changes([1.5, -0.2], is_pct=True) == [1.5, -0.2]
    assert period_changes([-1, 2, 5], is_pct=False) == [None, 3, 3]  # diferencia simple
    assert magnitude_ratio([1, 2, 3], [10, 20, 30]) == pytest.approx(10.0)
    assert unit_key("Var% 12 meses", "annual_pct") == "%"
    assert unit_key("Millones de S/", "level") == unit_key("millones de  S/", "level")


def test_align_series_por_fecha():
    a = [{"date": "2020-01", "value": 1}, {"date": "2020-02", "value": None},
         {"date": "2020-03", "value": 3}, {"date": "2020-04", "value": 4}]
    b = [{"date": "2020-04", "value": 40}, {"date": "2020-01", "value": 10},
         {"date": "2020-02", "value": 20}]
    al = align_series(a, b)
    assert al.dates == ["2020-01", "2020-04"] and al.xs == [1, 4] and al.ys == [10, 40]


def test_compute_pair_relation_elegibilidad():
    rng = random.Random(5)
    d = _dates(60)
    a = [100 + i + rng.gauss(0, 1) for i in range(60)]
    b = [95 + i + rng.gauss(0, 1) for i in range(60)]
    rel = compute_pair_relation(
        [{"date": x, "value": v} for x, v in zip(d, a)],
        [{"date": x, "value": v} for x, v in zip(d, b)],
        main_unit="S/", compare_unit="S/",
    )
    assert rel.n == 60 and rel.comparable and rel.same_unit
    types = rel.eligible_types()
    assert {"difference", "spread", "scatter_regression", "lag_correlation",
            "rolling_correlation"} <= set(types)
    assert "index100" not in types and "dual_axis" not in types
    assert rel.pearson_r == pytest.approx(np.corrcoef(a, b)[0, 1], rel=1e-9)
    # Rezagos sobre variaciones % de los niveles.
    ca, cb = np.diff(a) / np.array(a[:-1]) * 100, np.diff(b) / np.array(b[:-1]) * 100
    lag0 = next(c for c in rel.lags if c.lag == 0)
    assert lag0.r == pytest.approx(np.corrcoef(ca, cb)[0, 1], rel=1e-9)
    md = rel.as_metadata()
    assert set(md) >= {"pearson_r", "r2", "n", "best_lag", "best_lag_r", "slope"}

    # Unidades distintas y magnitudes positivas → base 100.
    rel2 = compute_pair_relation(
        [{"date": x, "value": v} for x, v in zip(d[:20], a)],
        [{"date": x, "value": v * 1000} for x, v in zip(d[:20], b)],
        main_unit="S/ por US$", compare_unit="Millones US$",
    )
    assert not rel2.comparable
    assert rel2.eligible_types() == ["index100"]  # doble eje solo si no cabe la base 100
    assert rel2.primary_simple_type() == "index100"


def test_lag_sentence():
    from app.charts.relations import LagCorrelation

    s = lag_sentence("el crédito", "la inversión", LagCorrelation(3, 0.62, 40))
    assert s.startswith("el crédito tiende a anticipar a la inversión en 3 meses")
    s = lag_sentence("A", "B", LagCorrelation(-1, -0.5, 40))
    assert "B tiende a anticipar a A en 1 mes " in s and "opuesto" in s
    assert "contemporánea" in lag_sentence("A", "B", LagCorrelation(0, 0.9, 40))
    assert "No se aprecia" in lag_sentence("A", "B", LagCorrelation(2, 0.1, 40))
