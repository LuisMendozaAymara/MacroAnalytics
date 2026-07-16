
from __future__ import annotations

from dataclasses import dataclass

from app.catalog.metadata_catalog import SeriesMeta
from app.charts.indicator_profile import detect_indicator_profile

_SCATTER_MIN_POINTS = 24
_MIN_VIEWS = 3
_TARGET_VIEWS = 6
_MAX_VIEWS = 6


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


@dataclass(frozen=True)
class SeriesChartProfile:
    """Perfil analítico para elegir visualizaciones."""

    analysis_type: str
    has_comparison: bool
    n_points: int
    value_kind: str
    frequency: str


def select_chart_type(
    analysis_type: str,
    has_comparison: bool,
    n_points: int,
) -> str:
    """Compatibilidad v1 — gráfico principal para POST /visualize."""
    plans = plan_chart_views(
        analysis_type, has_comparison, n_points, value_kind="level"
    )
    return plans[0].chart_type if plans else "line"


def _build_profile(
    analysis_type: str,
    has_comparison: bool,
    n_points: int,
    value_kind: str,
    frequency: str,
) -> SeriesChartProfile:
    return SeriesChartProfile(
        analysis_type=analysis_type,
        has_comparison=has_comparison,
        n_points=n_points,
        value_kind=value_kind,
        frequency=frequency or "mensual",
    )


def plan_chart_views(
    analysis_type: str,
    has_comparison: bool,
    n_points: int,
    *,
    value_kind: str = "level",
    frequency: str = "mensual",
    meta: SeriesMeta | None = None,
) -> list[ChartViewPlan]:
    """
    Analiza el contexto del indicador y devuelve hasta 6 vistas ordenadas
    como secciones de informe (resumen → panorama → detalle).
    """
    if n_points <= 0:
        return _default_plans()

    profile = detect_indicator_profile(meta) if meta else "default"
    prof = _build_profile(
        analysis_type, has_comparison, n_points, value_kind, frequency
    )

    if analysis_type == "point":
        plans = _plans_point(prof)
    elif has_comparison and n_points >= _SCATTER_MIN_POINTS:
        plans = _plans_comparison_full(prof)
    elif has_comparison:
        plans = _plans_comparison_short(prof)
    elif analysis_type == "variation":
        plans = _plans_variation(prof)
    else:
        plans = _plans_evolution(prof, profile=profile, frequency=frequency)

    unique = _dedupe_plans(plans)
    unique = _fill_to_minimum(unique, profile=profile)
    return unique[:_MAX_VIEWS]


def _plans_evolution(
    p: SeriesChartProfile,
    *,
    profile: str = "default",
    frequency: str = "mensual",
) -> list[ChartViewPlan]:
    primary_line = "step" if profile in ("exchange", "policy") else "line"
    plans: list[ChartViewPlan] = [
        ChartViewPlan(
            "kpi", "point", "Indicador actual",
            "Último dato oficial — lectura rápida del indicador",
            section_order=1, section_title="Resumen",
        ),
        ChartViewPlan(
            primary_line, "evolution", "Evolución completa",
            "Trayectoria histórica en todo el período consultado",
            section_order=2, section_title="Panorama",
        ),
        ChartViewPlan(
            "area", "evolution", "Tendencia acumulada",
            "Área bajo la curva para visualizar magnitud y dirección",
            section_order=3, section_title="Tendencia",
        ),
    ]

    if p.n_points >= 12:
        recent = 24 if p.n_points >= 36 else 12
        recent_type = "hbar" if profile in ("volume", "structural") else "line"
        plans.append(
            ChartViewPlan(
                recent_type, "evolution", f"Últimos {recent} meses",
                "Ventana reciente para lectura operativa",
                section_order=4,
                section_title="Ventana reciente",
                recent_months=recent,
            )
        )

    if p.value_kind not in ("monthly_pct", "annual_pct", "cumulative_pct"):
        plans.append(
            ChartViewPlan(
                "bar_signed", "variation", "Variación período a período",
                "Cambios porcentuales respecto al período anterior",
                section_order=5, section_title="Variación",
            )
        )

    if p.n_points >= 8:
        tail_type = _tail_chart_for_profile(profile, p)
        plans.append(
            ChartViewPlan(
                tail_type, "evolution" if tail_type not in ("histogram", "waterfall") else "variation",
                _title_for_tail(tail_type),
                _reason_for_tail(tail_type),
                section_order=6, section_title="Detalle",
            )
        )

    return plans


def _tail_chart_for_profile(profile: str, p: SeriesChartProfile) -> str:
    if profile == "exchange" and p.n_points >= 8:
        return "step"
    if profile == "rate" and p.n_points >= 6:
        return "waterfall"
    if profile == "volume":
        return "hbar"
    if profile == "index" and p.n_points >= 24:
        return "heatmap"
    if profile in ("employment", "price") and p.n_points >= 10:
        return "histogram"
    return "bar_level"


def _title_for_tail(chart_type: str) -> str:
    return {
        "step": "Escalones de ajuste",
        "waterfall": "Descomposición del cambio",
        "hbar": "Períodos recientes",
        "heatmap": "Estacionalidad",
        "histogram": "Distribución de cambios",
        "bar_level": "Niveles por período",
    }.get(chart_type, "Detalle")


def _reason_for_tail(chart_type: str) -> str:
    return {
        "step": "Saltos típicos en tipo de cambio o tasas",
        "waterfall": "Contribución acumulada período a período",
        "hbar": "Comparación visual de los últimos tramos",
        "heatmap": "Patrones mes × año",
        "histogram": "Frecuencia de variaciones",
        "bar_level": "Comparación visual de magnitudes en barras",
    }.get(chart_type, "Vista complementaria")


def _plans_variation(p: SeriesChartProfile) -> list[ChartViewPlan]:
    is_native_pct = p.value_kind in ("monthly_pct", "annual_pct", "cumulative_pct")

    plans: list[ChartViewPlan] = [
        ChartViewPlan(
            "kpi", "point", "Última variación",
            "Dato más reciente publicado por el BCRP",
            section_order=1, section_title="Resumen",
        ),
        ChartViewPlan(
            "bar_signed", "variation", "Variación con signo",
            "Serie en % nativa del BCRP" if is_native_pct else "Variación calculada desde niveles",
            section_order=2, section_title="Variación",
        ),
        ChartViewPlan(
            "line", "evolution", "Trayectoria de la variación",
            "Evolución de la variación en el tiempo",
            section_order=3, section_title="Tendencia",
        ),
    ]

    if not is_native_pct:
        plans.append(
            ChartViewPlan(
                "line", "evolution", "Niveles subyacentes",
                "Serie en niveles que origina la variación",
                section_order=4, section_title="Niveles",
            )
        )

    if p.n_points >= 12:
        plans.append(
            ChartViewPlan(
                "area", "variation", "Acumulado reciente",
                "Enfoque en los últimos 12 meses de variación",
                section_order=5,
                section_title="Ventana reciente",
                recent_months=12,
            )
        )

    if p.n_points >= 6:
        plans.append(
            ChartViewPlan(
                "bar_level", "variation", "Barras de variación",
                "Magnitud de cada variación en barras",
                section_order=6, section_title="Detalle",
            )
        )

    return plans


def _plans_comparison_full(p: SeriesChartProfile) -> list[ChartViewPlan]:
    return [
        ChartViewPlan(
            "line", "evolution", "Evolución comparada",
            "Trayectoria temporal de ambas series",
            section_order=1, section_title="Panorama",
        ),
        ChartViewPlan(
            "kpi", "point", "Valor reciente principal",
            "Último dato de la serie principal",
            section_order=2, section_title="Resumen",
        ),
        ChartViewPlan(
            "bar_grouped", "comparison", "Comparación por período",
            "Niveles lado a lado en cada fecha",
            section_order=3, section_title="Comparación",
        ),
        ChartViewPlan(
            "scatter", "comparison", "Correlación",
            "Relación estadística entre ambas variables (≥24 obs.)",
            section_order=4, section_title="Correlación",
        ),
        ChartViewPlan(
            "bar_signed", "variation", "Variación serie principal",
            "Cambios mes a mes de la serie principal",
            section_order=5, section_title="Variación",
        ),
        ChartViewPlan(
            "line", "evolution", "Últimos 12 meses",
            "Zoom reciente de ambas series",
            section_order=6, section_title="Ventana reciente",
            recent_months=12,
        ),
    ]


def _plans_comparison_short(p: SeriesChartProfile) -> list[ChartViewPlan]:
    return [
        ChartViewPlan(
            "line", "evolution", "Evolución comparada",
            "Comportamiento conjunto en el tiempo",
            section_order=1, section_title="Panorama",
        ),
        ChartViewPlan(
            "kpi", "point", "Indicador actual",
            "Último valor de la serie principal",
            section_order=2, section_title="Resumen",
        ),
        ChartViewPlan(
            "bar_grouped", "comparison", "Comparación por período",
            "Diferencias directas entre series",
            section_order=3, section_title="Comparación",
        ),
        ChartViewPlan(
            "bar_signed", "variation", "Variación principal",
            "Cambios porcentuales de la serie principal",
            section_order=4, section_title="Variación",
        ),
        ChartViewPlan(
            "area", "evolution", "Tendencia comparada",
            "Área bajo la curva de la serie principal",
            section_order=5, section_title="Tendencia",
        ),
        ChartViewPlan(
            "bar_level", "evolution", "Magnitudes recientes",
            "Barras de los últimos períodos",
            section_order=6, section_title="Detalle",
            recent_months=min(12, p.n_points),
        ),
    ]


def _plans_point(p: SeriesChartProfile) -> list[ChartViewPlan]:
    return [
        ChartViewPlan(
            "kpi", "point", "Indicador puntual",
            "Valor del último período disponible",
            section_order=1, section_title="Resumen",
        ),
        ChartViewPlan(
            "line", "evolution", "Contexto histórico",
            "Evolución completa para situar el dato actual",
            section_order=2, section_title="Panorama",
        ),
        ChartViewPlan(
            "line", "evolution", "Últimos 12 meses",
            "Ventana reciente",
            section_order=3, section_title="Ventana reciente",
            recent_months=12,
        ),
        ChartViewPlan(
            "bar_signed", "variation", "Variaciones recientes",
            "Cambios porcentuales mes a mes",
            section_order=4, section_title="Variación",
            recent_months=12,
        ),
        ChartViewPlan(
            "area", "evolution", "Tendencia reciente",
            "Dirección del indicador en el corto plazo",
            section_order=5, section_title="Tendencia",
            recent_months=24 if p.n_points >= 24 else None,
        ),
        ChartViewPlan(
            "bar_level", "evolution", "Niveles recientes",
            "Magnitud en los últimos períodos",
            section_order=6, section_title="Detalle",
            recent_months=min(12, p.n_points),
        ),
    ]


def _dedupe_plans(plans: list[ChartViewPlan]) -> list[ChartViewPlan]:
    seen: set[tuple[str, str, int | None]] = set()
    unique: list[ChartViewPlan] = []
    for plan in sorted(plans, key=lambda p: p.section_order):
        key = (plan.chart_type, plan.view_analysis, plan.recent_months)
        if key in seen:
            continue
        seen.add(key)
        unique.append(plan)
    return unique


def _fill_to_minimum(plans: list[ChartViewPlan], profile: str = "default") -> list[ChartViewPlan]:
    seen = {(p.chart_type, p.view_analysis, p.recent_months) for p in plans}
    result = list(plans)
    order = max((p.section_order for p in result), default=0) + 1
    for extra in _default_plans():
        key = (extra.chart_type, extra.view_analysis, extra.recent_months)
        if key not in seen:
            seen.add(key)
            result.append(
                ChartViewPlan(
                    extra.chart_type,
                    extra.view_analysis,
                    extra.title_suffix,
                    extra.reason,
                    section_order=order,
                    section_title=extra.section_title,
                    recent_months=extra.recent_months,
                )
            )
            order += 1
        if len(result) >= _MIN_VIEWS:
            break
    return sorted(result, key=lambda p: p.section_order)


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
