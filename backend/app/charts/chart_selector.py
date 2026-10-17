"""Planificación de vistas gráficas guiada por los datos y por la audiencia.

Para cada consulta se arma un *pool* de vistas candidatas según el tipo de
análisis. Cada candidata recibe un puntaje:

    base (relevancia para el análisis)
  + bonos por rasgos de la serie (volatilidad, estacionalidad, tendencia…)
  + bonos por perfil del indicador (tipo de cambio, volúmenes, tasas…)
  + bonos por audiencia (ciudadano / estudiante / profesional)
  + un pequeño ruido determinista derivado de la consulta (desempate)

Luego se seleccionan vistas de forma voraz con diversidad (sin repetir tipo de
gráfico mientras queden alternativas). El KPI va siempre primero y el resto
se ordena por puntaje, de modo que el informe cambia con los datos.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence

from app.catalog.metadata_catalog import SeriesMeta
from app.charts.context import seed_jitter
from app.charts.indicator_profile import detect_indicator_profile
from app.charts.relations import (
    ADVANCED_RELATION_TYPES,
    MAGNITUDE_RATIO_MAX,
    PairRelation,
    magnitude_ratio,
    unit_key,
)
from app.charts.series_traits import (
    SeriesTraits,
    compute_series_traits,
    periods_per_year,
)

_SCATTER_MIN_POINTS = 24
_HEATMAP_MIN_POINTS = 24
_MIN_VIEWS = 3
_MAX_VIEWS = 6
_PCT_KINDS = ("monthly_pct", "annual_pct", "cumulative_pct")

AUDIENCE_LEVELS = ("ciudadano", "estudiante", "profesional")
_AUDIENCE_COUNT = {"ciudadano": 4, "estudiante": 5, "profesional": 6}
_FEATURED_COUNT = {"ciudadano": 2, "estudiante": 3, "profesional": 3}

# Preferencias por audiencia: vistas simples para ciudadanos, analíticas
# para profesionales; estudiantes en un punto intermedio.
_AUDIENCE_BONUS: dict[str, dict[str, float]] = {
    "ciudadano": {
        "line": 3.0, "area": 2.0, "bar_signed": 2.0, "step": 1.0,
        "bar_level": 1.0, "hbar": 0.5, "bar_grouped": 1.0,
        "heatmap": -4.0, "histogram": -4.0, "scatter": -3.0, "waterfall": -3.0,
        "difference": 2.0, "index100": 2.0, "dual_axis": -1.0, "spread": -1.0,
        "scatter_regression": -6.0, "lag_correlation": -8.0, "rolling_correlation": -8.0,
    },
    "estudiante": {
        "line": 1.0, "area": 1.0, "bar_signed": 1.0, "step": 0.5,
        "bar_level": 0.5, "bar_grouped": 0.5,
        "difference": 1.0, "index100": 1.0, "dual_axis": 0.5, "scatter_regression": 1.0,
        "lag_correlation": -1.0, "rolling_correlation": -1.5,
    },
    "profesional": {
        "heatmap": 3.0, "histogram": 3.0, "scatter": 3.0, "waterfall": 2.5,
        "bar_signed": 1.5, "step": 0.5, "area": -1.0, "bar_level": -0.5,
        "hbar": -0.5,
        "scatter_regression": 3.0, "lag_correlation": 3.5, "rolling_correlation": 3.0,
        "spread": 1.5, "dual_axis": 1.0,
    },
}

# Afinidad perfil del indicador (palabras clave del catálogo) → tipo de gráfico.
_PROFILE_BONUS: dict[str, dict[str, float]] = {
    "exchange": {"step": 4.0},
    "policy": {"step": 4.0, "waterfall": 1.0},
    "volume": {"hbar": 3.0, "bar_level": 2.0},
    "structural": {"hbar": 2.5, "bar_level": 2.0, "waterfall": 1.0},
    "rate": {"bar_signed": 2.0, "waterfall": 1.0},
    "price": {"area": 1.0, "histogram": 1.0},
    "employment": {"bar_signed": 1.0, "histogram": 1.0},
    "index": {"line": 1.0, "heatmap": 1.0},
}

_SAME_VIEW_PENALTY = 1.5
_JITTER_SCALE = 0.9


@dataclass(frozen=True)
class ChartViewPlan:
    """Vista gráfica dentro de un informe multi-gráfico."""

    chart_type: str
    view_analysis: str
    title_suffix: str
    reason: str
    section_order: int
    section_title: str
    recent_months: int | None = None
    featured: bool = False
    score: float = 0.0


@dataclass(frozen=True)
class SeriesChartProfile:
    """Perfil analítico para elegir visualizaciones."""

    analysis_type: str
    has_comparison: bool
    n_points: int
    value_kind: str
    frequency: str


def normalize_audience(level: str | None) -> str:
    lvl = (level or "").strip().lower()
    return lvl if lvl in AUDIENCE_LEVELS else "estudiante"


def select_chart_type(
    analysis_type: str,
    has_comparison: bool,
    n_points: int,
) -> str:
    """Compatibilidad v1 — gráfico principal único para POST /visualize."""
    if analysis_type == "point":
        return "kpi"
    if has_comparison:
        if analysis_type == "comparison" and n_points >= _SCATTER_MIN_POINTS:
            return "scatter"
        if analysis_type in ("comparison", "variation"):
            return "bar_grouped"
        return "line"
    if analysis_type == "variation":
        return "bar_signed"
    return "line"


# ── Candidatas ───────────────────────────────────────────────────────────────

def _cand(
    chart_type: str,
    view_analysis: str,
    title: str,
    reason: str,
    section_title: str,
    base: float,
    recent_months: int | None = None,
) -> ChartViewPlan:
    return ChartViewPlan(
        chart_type=chart_type,
        view_analysis=view_analysis,
        title_suffix=title,
        reason=reason,
        section_order=0,
        section_title=section_title,
        recent_months=recent_months,
        score=base,
    )


def _heatmap_eligible(t: SeriesTraits) -> bool:
    return t.frequency == 12 and t.n_points >= _HEATMAP_MIN_POINTS and t.is_seasonal


def _analytic_tail(t: SeriesTraits, offset: float = 0.0) -> list[ChartViewPlan]:
    """Vistas analíticas comunes (distribución, estacionalidad, descomposición)."""
    n = t.n_points
    out: list[ChartViewPlan] = []
    if n >= 12:
        out.append(_cand(
            "histogram", "variation", "Distribución de cambios",
            "Frecuencia de las variaciones: muestra cuán dispersos son los cambios",
            "Distribución", 2.5 + offset,
        ))
    if _heatmap_eligible(t):
        view = "evolution" if t.is_pct else "variation"
        out.append(_cand(
            "heatmap", view, "Mapa estacional",
            "Patrón mes × año: la serie muestra estacionalidad marcada",
            "Estacionalidad", 3.0 + offset,
        ))
    if n >= 6:
        out.append(_cand(
            "waterfall", "evolution", "Descomposición del cambio",
            "Contribución de cada período al cambio acumulado reciente",
            "Descomposición", 2.5 + offset, recent_months=12,
        ))
    return out


def _pool_evolution(t: SeriesTraits) -> list[ChartViewPlan]:
    n = t.n_points
    pool = [
        _cand("kpi", "evolution", "Indicador actual",
              "Último dato oficial — lectura rápida del indicador", "Resumen", 100.0),
        _cand("line", "evolution", "Evolución completa",
              "Trayectoria histórica en todo el período consultado", "Panorama", 8.0),
        _cand("step", "evolution", "Evolución escalonada",
              "Resalta saltos discretos y períodos sin cambio", "Panorama", 4.0),
        _cand("area", "evolution", "Tendencia acumulada",
              "Área bajo la curva para visualizar magnitud y dirección", "Tendencia", 5.5),
    ]
    if n >= 3:
        pool.append(_cand(
            "bar_signed", "variation",
            "Valores con signo" if t.is_pct else "Variación período a período",
            "Tasas positivas y negativas por período" if t.is_pct
            else "Cambios porcentuales respecto al período anterior",
            "Variación", 5.0 + (1.0 if t.is_pct else 0.0),
        ))
        recent = 24 if n >= 36 else (12 if n >= 12 else None)
        pool.append(_cand(
            "bar_level", "evolution",
            f"Últimos {recent} períodos" if recent else "Niveles por período",
            "Comparación visual de magnitudes recientes", "Ventana reciente",
            3.5, recent_months=recent,
        ))
    if n >= 6:
        pool.append(_cand(
            "hbar", "evolution", "Períodos recientes",
            "Ranking visual de los últimos tramos", "Ventana reciente",
            2.5, recent_months=12,
        ))
    pool.extend(_analytic_tail(t))
    return pool


def _pool_variation(t: SeriesTraits, native_pct: bool) -> list[ChartViewPlan]:
    n = t.n_points
    pool = [
        _cand("kpi", "variation", "Última variación",
              "Dato más reciente de la variación", "Resumen", 100.0),
        _cand("bar_signed", "variation", "Variación con signo",
              "Serie en % nativa del BCRP" if native_pct
              else "Variación calculada desde niveles", "Variación", 9.0),
        _cand("line", "variation", "Trayectoria de la variación",
              "Evolución de la tasa de variación en el tiempo", "Tendencia", 6.5),
    ]
    if not native_pct:
        pool.append(_cand(
            "area", "evolution", "Niveles subyacentes",
            "Serie en niveles que origina la variación", "Niveles", 5.0,
        ))
        if n >= 3:
            pool.append(_cand(
                "bar_level", "evolution", "Niveles recientes",
                "Magnitud de los niveles en los últimos períodos", "Niveles",
                3.0, recent_months=12,
            ))
    if n >= 12:
        pool.append(_cand(
            "area", "variation", "Variación reciente",
            "Enfoque en los últimos 12 períodos de variación", "Ventana reciente",
            3.0, recent_months=12,
        ))
    if n >= 6:
        pool.append(_cand(
            "hbar", "variation", "Variaciones recientes",
            "Ranking de las últimas variaciones", "Ventana reciente",
            2.5, recent_months=12,
        ))
    tail = _analytic_tail(t, offset=0.5)
    pool.extend(
        replace(c, view_analysis="variation") if c.chart_type == "heatmap" else c
        for c in tail
    )
    return pool


def _pool_point(t: SeriesTraits) -> list[ChartViewPlan]:
    """Consultas de valor puntual: el contexto usa el historial de la serie."""
    n = t.n_points
    pool = [
        _cand("kpi", "evolution", "Indicador puntual",
              "Valor del último período disponible", "Resumen", 100.0),
        _cand("line", "evolution", "Contexto histórico",
              "Evolución reciente para situar el dato actual", "Panorama", 8.0),
        _cand("step", "evolution", "Contexto escalonado",
              "Saltos recientes del indicador", "Panorama", 3.5),
    ]
    if n >= 3:
        pool.append(_cand(
            "bar_signed", "variation", "Variaciones recientes",
            "Cambios período a período antes del dato actual", "Variación",
            5.5, recent_months=12,
        ))
        pool.append(_cand(
            "bar_level", "evolution", "Niveles recientes",
            "Magnitud del indicador en los últimos períodos", "Ventana reciente",
            4.5, recent_months=12,
        ))
    if n >= 6:
        pool.append(_cand(
            "area", "evolution", "Tendencia reciente",
            "Dirección del indicador en el corto plazo", "Tendencia",
            5.0, recent_months=24 if n >= 24 else None,
        ))
        pool.append(_cand(
            "hbar", "evolution", "Últimos períodos",
            "Ranking de los últimos tramos", "Ventana reciente",
            2.5, recent_months=12,
        ))
    pool.extend(_analytic_tail(t, offset=-0.5))
    return pool


def _relational_candidates(rel: PairRelation) -> list[ChartViewPlan]:
    """Vistas relacionales elegibles según los rasgos del par de series."""
    specs = {
        "difference": (
            "Brecha entre series",
            "Misma unidad y magnitud comparable: el área marca cuándo una supera a la otra",
            "Comparación", 9.5,
        ),
        "index100": (
            "Evolución en base 100",
            "Unidades o magnitudes distintas: ambas series rebasadas a 100 en la fecha inicial común",
            "Comparación", 9.5,
        ),
        "dual_axis": (
            "Comparación en doble eje",
            "Unidades o magnitudes distintas: cada serie con su propio eje vertical",
            "Comparación", 8.0,
        ),
        "spread": (
            "Diferencial entre series",
            "Misma unidad: diferencia punto a punto entre la serie principal y la comparada",
            "Diferencial", 6.0,
        ),
        "scatter_regression": (
            "Correlación y regresión",
            f"Dispersión con recta de regresión (≥{_SCATTER_MIN_POINTS} observaciones comunes)",
            "Correlación", 6.5,
        ),
        "lag_correlation": (
            "Adelantos y rezagos",
            "Correlación cruzada por rezagos (−12 a +12 meses) sobre las variaciones",
            "Correlación", 6.0,
        ),
        "rolling_correlation": (
            "Correlación móvil",
            "Estabilidad de la relación: correlación en ventanas móviles de 12 períodos",
            "Correlación", 5.0,
        ),
    }
    return [
        _cand(ctype, "comparison", title, reason, section, base)
        for ctype, (title, reason, section, base) in specs.items()
        if rel.eligible(ctype)
    ]


def _pool_comparison(t: SeriesTraits, rel: PairRelation | None = None) -> list[ChartViewPlan]:
    n = t.n_points
    pool = [
        _cand("kpi", "evolution", "Valor reciente principal",
              "Último dato de la serie principal", "Resumen", 100.0),
        _cand("line", "evolution", "Evolución comparada",
              "Trayectoria temporal de ambas series", "Panorama", 9.0),
        _cand("bar_grouped", "comparison", "Comparación por período",
              "Niveles lado a lado en cada fecha", "Comparación",
              7.0 - (1.5 if n > 36 else 0.0), recent_months=24 if n > 36 else None),
        _cand("area", "evolution", "Tendencia serie principal",
              "Área bajo la curva de la serie principal", "Tendencia", 3.5),
    ]
    if n >= _SCATTER_MIN_POINTS:
        pool.append(_cand(
            "scatter", "comparison", "Correlación",
            f"Relación estadística entre ambas variables (≥{_SCATTER_MIN_POINTS} obs.)",
            "Correlación", 6.0,
        ))
    if n >= 3:
        pool.append(_cand(
            "bar_signed", "variation", "Variación serie principal",
            "Cambios período a período de la serie principal", "Variación", 4.5,
        ))
        pool.append(_cand(
            "bar_level", "evolution", "Magnitudes recientes",
            "Barras de los últimos períodos", "Ventana reciente",
            2.5, recent_months=12,
        ))
    pool.extend(_analytic_tail(t, offset=-0.5))
    if rel is None or rel.n < 3:
        return pool
    # Con el par de series disponible la dispersión simple pasa a ser la de
    # regresión; las vistas superpuestas en un solo eje se penalizan si las
    # unidades/magnitudes difieren (la lectura sería engañosa) y la línea
    # comparada cede ante la brecha cuando ambas se miden igual.
    adjusted: list[ChartViewPlan] = []
    for c in pool:
        if c.chart_type == "scatter":
            continue
        if c.chart_type in ("line", "bar_grouped") and not rel.comparable:
            c = replace(c, score=c.score - 7.0)
        elif c.chart_type == "line" and rel.eligible("difference"):
            c = replace(c, score=c.score - 5.0)
        adjusted.append(c)
    return adjusted + _relational_candidates(rel)


# ── Puntaje ──────────────────────────────────────────────────────────────────

def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _trait_bonus(plan: ChartViewPlan, t: SeriesTraits) -> float:
    vol = _clamp01((t.volatility - 0.3) / 0.7)
    sign = _clamp01((t.sign_changes - 0.2) / 0.5)
    ctype = plan.chart_type
    if ctype == "line":
        bonus = 2.0 * t.trend_strength
        if plan.view_analysis == "variation":
            bonus += 2.0 * (1.0 - vol)  # tasas suaves se leen bien como línea
        return bonus
    if ctype == "area":
        return 3.0 * t.trend_strength - (3.0 if t.crosses_zero or t.near_zero else 0.0)
    if ctype == "step":
        return 5.0 * t.flat_share
    if ctype == "bar_signed":
        return 2.0 * vol + 3.0 * sign + (1.5 if t.crosses_zero else 0.0)
    if ctype == "histogram":
        return 4.0 * vol + (1.0 if t.n_points >= 36 else 0.0)
    if ctype == "heatmap":
        return 8.0 * t.seasonality
    if ctype == "waterfall":
        return 2.0 * sign + (1.0 if t.has_break else 0.0)
    if ctype in ("bar_level", "hbar"):
        return (1.0 if t.has_break else 0.0) + (1.0 if t.n_points < 12 else 0.0)
    if ctype == "scatter":
        return 1.0 if t.n_points >= 48 else 0.0
    return 0.0


def _relation_bonus(plan: ChartViewPlan, rel: PairRelation | None) -> float:
    """Bonos por la fuerza de la relación medida en los datos del par."""
    if rel is None:
        return 0.0
    ctype = plan.chart_type
    if ctype == "scatter_regression" and rel.pearson_r is not None:
        return 2.0 * abs(rel.pearson_r) + (0.5 if rel.n >= 48 else 0.0)
    if ctype == "lag_correlation" and rel.best is not None and rel.best.r is not None:
        return 2.0 * abs(rel.best.r) + (1.0 if rel.best.lag != 0 else 0.0)
    if ctype == "rolling_correlation":
        vals = [r for r in rel.rolling if r is not None]
        # Correlación inestable (amplio rango) → la vista móvil aporta más.
        return min(2.0, (max(vals) - min(vals))) if len(vals) >= 2 else 0.0
    if ctype == "spread":
        signs = {x > y for x, y in zip(rel.aligned.xs, rel.aligned.ys) if x != y}
        return 1.5 if len(signs) == 2 else 0.0  # las series se cruzan
    return 0.0


def _score_pool(
    pool: Sequence[ChartViewPlan],
    t: SeriesTraits,
    *,
    audience: str,
    profile: str,
    seed: str,
    rel: PairRelation | None = None,
) -> list[ChartViewPlan]:
    aud = _AUDIENCE_BONUS.get(audience, {})
    prof = _PROFILE_BONUS.get(profile, {})
    scored: list[ChartViewPlan] = []
    for c in pool:
        if c.chart_type == "kpi":
            scored.append(c)
            continue
        score = (
            c.score
            + _trait_bonus(c, t)
            + _relation_bonus(c, rel)
            + prof.get(c.chart_type, 0.0)
            + aud.get(c.chart_type, 0.0)
            + seed_jitter(seed, c.chart_type, c.view_analysis, c.recent_months,
                          scale=_JITTER_SCALE)
        )
        scored.append(replace(c, score=round(score, 3)))
    return scored


def _view_key(p: ChartViewPlan) -> tuple[str, str, int | None]:
    return (p.chart_type, p.view_analysis, p.recent_months)


def _select_diverse(
    candidates: Sequence[ChartViewPlan],
    count: int,
    required: Sequence[ChartViewPlan] = (),
) -> list[ChartViewPlan]:
    """Selección voraz: mejor puntaje sin repetir tipo mientras haya alternativas.

    `required` entra primero (vistas garantizadas por audiencia).
    """
    chosen: list[ChartViewPlan] = list(required)[:count]
    taken = {_view_key(c) for c in chosen}
    rest = [c for c in candidates if _view_key(c) not in taken]
    while len(chosen) < count and rest:
        used = {c.chart_type for c in chosen}
        fresh = [c for c in rest if c.chart_type not in used]
        pool = fresh or rest

        def adjusted(c: ChartViewPlan) -> float:
            same_view = sum(
                1 for x in chosen
                if (x.view_analysis, x.recent_months) == (c.view_analysis, c.recent_months)
            )
            return c.score - _SAME_VIEW_PENALTY * same_view

        best = max(pool, key=lambda c: (adjusted(c), c.chart_type, c.view_analysis))
        chosen.append(replace(best, score=round(adjusted(best), 3)))
        key = _view_key(best)
        rest = [c for c in rest if _view_key(c) != key]
    return chosen


def _finalize(
    kpi: ChartViewPlan | None,
    others: list[ChartViewPlan],
    featured_n: int,
) -> list[ChartViewPlan]:
    others = sorted(others, key=lambda p: -p.score)
    featured_keys = {_view_key(p) for p in others[:featured_n]}
    ordered = ([kpi] if kpi else []) + others
    return [
        replace(
            p,
            section_order=i,
            featured=p.chart_type != "kpi" and _view_key(p) in featured_keys,
        )
        for i, p in enumerate(ordered, start=1)
    ]


# Vistas relacionales garantizadas por audiencia (si los datos las permiten):
# la más sencilla para todos y, además, las analíticas para estudiantes y
# profesionales.
_REQUIRED_ADVANCED: dict[str, tuple[str, ...]] = {
    "ciudadano": (),
    "estudiante": ("scatter_regression",),
    "profesional": ADVANCED_RELATION_TYPES,
}


def _required_relational(
    scored: Sequence[ChartViewPlan],
    rel: PairRelation | None,
    audience: str,
) -> list[ChartViewPlan]:
    if rel is None:
        return []
    by_type = {c.chart_type: c for c in scored}
    wanted = [rel.primary_simple_type(), *_REQUIRED_ADVANCED.get(audience, ())]
    return [by_type[t] for t in wanted if t and t in by_type]


def plan_overview_combined(
    series: Sequence[tuple[Sequence[dict], str, str]],
) -> str:
    """Tipo del gráfico conjunto de un panorama multi-serie según los datos.

    `series` = [(puntos {date, value}, unidad, value_kind), …]. Misma unidad y
    magnitud comparable → líneas superpuestas (con brecha si son dos); unidades
    o magnitudes distintas → base 100 si todas son niveles positivos, doble eje
    con dos series; si nada aplica, líneas superpuestas.
    """
    clean = [
        ([float(p["value"]) for p in pts if p.get("value") is not None], unit, kind)
        for pts, unit, kind in series
    ]
    clean = [c for c in clean if len(c[0]) >= 2]
    if len(clean) < 2:
        return "line"
    keys = {unit_key(u, k) for _, u, k in clean}
    same_unit = len(keys) == 1 and "" not in keys  # unidad desconocida ≠ misma unidad
    ratios = [magnitude_ratio(clean[0][0], vals) for vals, _, _ in clean[1:]]
    comparable = same_unit and all(r is None or r <= MAGNITUDE_RATIO_MAX for r in ratios)
    if comparable:
        return "difference" if len(clean) == 2 else "line"
    all_positive_levels = all(
        min(vals) > 0 and unit_key(u, k) != "%" for vals, u, k in clean
    )
    if all_positive_levels:
        return "index100"
    return "dual_axis" if len(clean) == 2 else "line"


def overview_pair_extra(rel: PairRelation | None, audience_level: str) -> str | None:
    """Vista analítica extra del par principal en un panorama (no para ciudadanos)."""
    if rel is None:
        return None
    audience = normalize_audience(audience_level)
    order = {
        "profesional": ("lag_correlation", "scatter_regression"),
        "estudiante": ("scatter_regression",),
    }.get(audience, ())
    return next((t for t in order if rel.eligible(t)), None)


def _resolve_traits(
    traits: SeriesTraits | None,
    *,
    values: Sequence[float | None] | None,
    dates: Sequence[str] | None,
    n_points: int,
    value_kind: str,
    frequency: str,
) -> SeriesTraits:
    if traits is not None:
        return traits
    if values is not None:
        return compute_series_traits(
            values, dates, frequency=frequency, value_kind=value_kind
        )
    return SeriesTraits(
        n_points=n_points,
        frequency=periods_per_year(frequency),
        is_pct=value_kind in _PCT_KINDS,
    )


def plan_chart_views(
    analysis_type: str,
    has_comparison: bool,
    n_points: int,
    *,
    value_kind: str = "level",
    frequency: str = "mensual",
    meta: SeriesMeta | None = None,
    audience_level: str = "estudiante",
    traits: SeriesTraits | None = None,
    values: Sequence[float | None] | None = None,
    dates: Sequence[str] | None = None,
    seed: str = "",
    relation: PairRelation | None = None,
) -> list[ChartViewPlan]:
    """
    Devuelve las vistas del informe (KPI primero, luego por puntaje).

    La cantidad depende de la audiencia (ciudadano 4, estudiante 5,
    profesional 6) y los tipos dependen de los rasgos de la serie. Si no se
    pasan `traits` ni `values`, se usan rasgos neutros con `n_points`.

    Con `relation` (par serie principal / comparada) las comparaciones suman
    vistas relacionales elegidas por los datos: brecha o base 100 / doble eje
    según unidades y magnitudes, y regresión, rezagos y correlación móvil
    según la cantidad de observaciones comunes.
    """
    if n_points <= 0:
        return _default_plans()

    audience = normalize_audience(audience_level)
    t = _resolve_traits(
        traits, values=values, dates=dates, n_points=n_points,
        value_kind=value_kind, frequency=frequency,
    )
    if t.n_points <= 0:
        t = replace(t, n_points=n_points)
    profile = detect_indicator_profile(meta) if meta else "default"

    rel = relation if has_comparison and analysis_type != "point" else None
    if analysis_type == "point":
        pool = _pool_point(t)
    elif has_comparison:
        pool = _pool_comparison(t, rel)
    elif analysis_type == "variation":
        pool = _pool_variation(t, native_pct=value_kind in _PCT_KINDS)
    else:
        pool = _pool_evolution(t)

    if rel is not None and audience == "ciudadano":
        pool = [c for c in pool if c.chart_type not in ADVANCED_RELATION_TYPES]

    scored = _score_pool(pool, t, audience=audience, profile=profile, seed=seed, rel=rel)
    kpi = next((c for c in scored if c.chart_type == "kpi"), None)
    others = [c for c in scored if c.chart_type != "kpi"]

    count = max(_MIN_VIEWS, min(_MAX_VIEWS, _AUDIENCE_COUNT[audience]))
    required = _required_relational(others, rel, audience)
    chosen = _select_diverse(others, count - (1 if kpi else 0), required)
    chosen = _fill_to_minimum(chosen, kpi, count)
    featured_n = min(_FEATURED_COUNT[audience], max(0, len(chosen) - 1))
    return _finalize(kpi, chosen, featured_n)


def plan_overview_view(
    traits: SeriesTraits,
    *,
    audience_level: str = "estudiante",
    meta: SeriesMeta | None = None,
    seed: str = "",
    used_types: set[str] | None = None,
) -> ChartViewPlan:
    """Vista única por indicador en paneles multi-serie (rasgos + audiencia)."""
    audience = normalize_audience(audience_level)
    profile = detect_indicator_profile(meta) if meta else "default"
    pool = [c for c in _pool_evolution(traits) if c.chart_type != "kpi"]
    scored = _score_pool(pool, traits, audience=audience, profile=profile, seed=seed)
    used = used_types or set()
    best = max(
        scored,
        key=lambda c: (c.score - (3.0 if c.chart_type in used else 0.0), c.chart_type),
    )
    if best.chart_type in ("hbar", "waterfall", "bar_level") and not best.recent_months:
        best = replace(best, recent_months=12)
    return best


def _fill_to_minimum(
    chosen: list[ChartViewPlan],
    kpi: ChartViewPlan | None,
    count: int,
) -> list[ChartViewPlan]:
    """Completa con vistas por defecto si el pool no alcanza el mínimo."""
    minimum = min(_MIN_VIEWS, count) - (1 if kpi else 0)
    if len(chosen) >= minimum:
        return chosen
    result = list(chosen)
    keys = {_view_key(p) for p in result}
    for extra in _default_plans():
        if extra.chart_type == "kpi" or _view_key(extra) in keys:
            continue
        result.append(replace(extra, score=0.0))
        keys.add(_view_key(extra))
        if len(result) >= minimum:
            break
    return result


def _default_plans() -> list[ChartViewPlan]:
    return [
        ChartViewPlan(
            "kpi", "point", "Indicador actual", "Último valor",
            section_order=1, section_title="Resumen",
        ),
        ChartViewPlan(
            "line", "evolution", "Serie temporal", "Evolución en el período",
            section_order=2, section_title="Panorama",
        ),
        ChartViewPlan(
            "bar_signed", "variation", "Variación", "Cambio porcentual",
            section_order=3, section_title="Variación",
        ),
    ]
