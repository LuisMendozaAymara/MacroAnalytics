"""Variación contextual de planes gráficos (orden y tipos según la consulta)."""
from __future__ import annotations

import hashlib

from app.catalog.metadata_catalog import SeriesMeta
from app.charts.chart_selector import ChartViewPlan
from app.charts.indicator_profile import PROFILE_CHART_PRIORITY, detect_indicator_profile


def plan_seed(*parts: str) -> str:
    return "|".join(p.strip() for p in parts if p and p.strip())


def _hash_int(seed: str) -> int:
    return int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16)


def seed_hash(seed: str) -> int:
    return _hash_int(seed)


def apply_plan_variation(
    plans: list[ChartViewPlan],
    *,
    seed: str,
    is_commodity_quote: bool = False,
    is_comparison: bool = False,
    meta: SeriesMeta | None = None,
) -> list[ChartViewPlan]:
    """
    Reordena y ajusta vistas para que consultas distintas no produzcan
    siempre la misma secuencia monótona.
    """
    if not plans:
        return plans

    h = _hash_int(seed)
    out = list(plans)

    if meta:
        out = _remix_chart_types(out, meta, h)

    if is_commodity_quote:
        # Precios internacionales: más step/área, menos variación % artificial.
        out = [p for p in out if p.chart_type not in ("bar_signed",) or (h % 3 == 0)]

    if is_comparison:
        # Rotar qué vista comparada aparece primero (sin perder KPI).
        comparables = [i for i, p in enumerate(out) if p.section_order > 1]
        if len(comparables) >= 2:
            shift = h % len(comparables)
            if shift:
                idx = comparables[0]
                block = out[idx : idx + 1]
                rest = out[:idx] + out[idx + 1 :]
                insert_at = comparables[shift % len(comparables)]
                rest.insert(min(insert_at, len(rest)), block[0])
                out = rest

    # Rotación circular parcial de secciones (mantiene KPI/resumen primero).
    tail = [p for p in out if p.section_order > 1]
    head = [p for p in out if p.section_order <= 1]
    if len(tail) >= 3:
        rot = (h // 7) % len(tail)
        tail = tail[rot:] + tail[:rot]
    out = head + tail

    # Renumerar section_order
    renumbered: list[ChartViewPlan] = []
    for i, p in enumerate(out, start=1):
        renumbered.append(
            ChartViewPlan(
                chart_type=p.chart_type,
                view_analysis=p.view_analysis,
                title_suffix=p.title_suffix,
                reason=p.reason,
                section_order=i,
                section_title=p.section_title,
                recent_months=p.recent_months,
            )
        )
    return renumbered


def _remix_chart_types(
    plans: list[ChartViewPlan],
    meta: SeriesMeta,
    seed: int,
) -> list[ChartViewPlan]:
    """Sustituye tipos repetidos por alternativas según el perfil del indicador."""
    profile = detect_indicator_profile(meta)
    pool = PROFILE_CHART_PRIORITY.get(profile, PROFILE_CHART_PRIORITY["default"])
    used_types: set[str] = set()
    remixed: list[ChartViewPlan] = []

    for i, plan in enumerate(plans):
        ctype = plan.chart_type
        if i > 0 and ctype in used_types:
            for offset in range(len(pool)):
                candidate = pool[(seed + i + offset) % len(pool)]
                if candidate not in used_types or candidate == "kpi":
                    ctype = candidate
                    break
        used_types.add(ctype)
        if ctype == plan.chart_type:
            remixed.append(plan)
        else:
            remixed.append(
                ChartViewPlan(
                    chart_type=ctype,
                    view_analysis=plan.view_analysis,
                    title_suffix=_title_for_type(ctype, plan.title_suffix),
                    reason=_reason_for_type(ctype, plan.reason),
                    section_order=plan.section_order,
                    section_title=plan.section_title,
                    recent_months=plan.recent_months,
                )
            )
    return remixed


def _title_for_type(chart_type: str, fallback: str) -> str:
    labels = {
        "step": "Evolución escalonada",
        "histogram": "Distribución de cambios",
        "heatmap": "Mapa estacional",
        "waterfall": "Descomposición del cambio",
        "hbar": "Períodos recientes",
        "scatter": "Correlación",
        "pie": "Composición",
    }
    return labels.get(chart_type, fallback)


def _reason_for_type(chart_type: str, fallback: str) -> str:
    reasons = {
        "step": "Ideal para series con saltos (tipo de cambio, tasas)",
        "histogram": "Frecuencia de variaciones en el período",
        "heatmap": "Patrones por mes y año",
        "waterfall": "Contribución acumulada período a período",
        "hbar": "Comparación visual de los últimos tramos",
    }
    return reasons.get(chart_type, fallback)
