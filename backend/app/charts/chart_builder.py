
from __future__ import annotations

from typing import Optional

from app.charts.chart_selector import ChartViewPlan
from app.bcrp.data_processor import process_series
from app.catalog.metadata_catalog import SeriesMeta
from app.charts.relation_builder import build_relation_chart, is_relation_chart
from app.charts.relations import PairRelation
from app.sources import sources_text


COLORS = ["#3d8fd4", "#e57373", "#66bb6a", "#ffb74d"]

_MONTHS = ("Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic")


def _build_heatmap(data: list[dict]) -> dict | None:
    cells: dict[tuple[int, int], list[float]] = {}
    for p in data:
        v = p["value"]
        if v is None:
            continue
        parts = p["date"].split("-")
        if len(parts) < 2:
            continue
        year, month = int(parts[0]), int(parts[1])
        cells.setdefault((year, month), []).append(float(v))
    if len(cells) < 12:
        return None
    years = sorted({y for y, _ in cells})
    months = list(range(1, 13))
    z = []
    for y in years:
        row = []
        for m in months:
            bucket = cells.get((y, m), [])
            row.append(sum(bucket) / len(bucket) if bucket else None)
        z.append(row)
    return {
        "x": [_MONTHS[m - 1] for m in months],
        "y": [str(y) for y in years],
        "z": z,
    }


def _build_waterfall_data(data: list[dict], max_points: int = 12) -> list[dict]:
    tail = data[-max_points:] if len(data) > max_points else data
    out: list[dict] = []
    for i, p in enumerate(tail):
        if i == 0:
            out.append({"date": p["date"], "value": p["value"], "measure": "absolute"})
            continue
        prev, curr = tail[i - 1]["value"], p["value"]
        if prev is None or curr is None:
            out.append({"date": p["date"], "value": None, "measure": "relative"})
        else:
            out.append({"date": p["date"], "value": curr - prev, "measure": "relative"})
    return out


def _build_hbar_data(data: list[dict], max_points: int = 12) -> list[dict]:
    tail = [p for p in data if p["value"] is not None][-max_points:]
    return list(reversed(tail))


def _slice_recent(data: list[dict], months: int | None, chart_type: str = "line") -> list[dict]:
    if not months and chart_type == "bar_level" and len(data) > 24:
        return data[-24:]
    if not months or len(data) <= months:
        return data
    return data[-months:]


def _generate_description(
    label: str,
    unit: str,
    data: list[dict],
    analysis_type: str,
    date_from: str,
    date_to: str,
    value_kind: str,
) -> str:
    valid = [p for p in data if p["value"] is not None]
    if not valid:
        return "No se encontraron datos válidos en el período seleccionado."

    values = [p["value"] for p in valid]
    first, last = valid[0], valid[-1]
    mn, mx = min(values), max(values)
    avg = sum(values) / len(values)

    if analysis_type == "evolution":
        change = last["value"] - first["value"]
        # Si inicio y fin coinciden a 2 decimales, "disminuyó de 2.45 a 2.45" no tiene sentido.
        if f"{first['value']:.2f}" == f"{last['value']:.2f}":
            trend = f"se mantuvo en {last['value']:.2f} {unit}"
        else:
            direction = "incrementó" if change > 0 else "disminuyó"
            trend = f"{direction} de {first['value']:.2f} a {last['value']:.2f} {unit}"
        return (
            f"Entre {first['date']} y {last['date']}, {label} {trend} "
            f"(Δ {change:+.2f}). Máximo {mx:.2f}, mínimo {mn:.2f}, promedio {avg:.2f}."
        )
    if analysis_type == "variation":
        intro = (
            f"{label} expresa variación en % según la fuente."
            if value_kind in ("monthly_pct", "annual_pct", "cumulative_pct")
            else f"Variación calculada desde niveles de {label}."
        )
        positive = sum(1 for v in values if v > 0)
        return (
            f"{intro} {positive} de {len(values)} períodos positivos; "
            f"máxima {mx:+.2f}%, mínima {mn:+.2f}%."
        )
    if analysis_type == "point":
        return (
            f"Último valor de {label}: {last['value']:.2f} {unit} ({last['date']})."
        )
    return f"{label}: promedio {avg:.2f} {unit} en el período analizado."


def _build_title(
    plan: ChartViewPlan,
    main_label: str,
    compare_label: Optional[str],
    date_from: str,
    date_to: str,
) -> str:
    base = f"{plan.title_suffix}: {main_label}"
    if compare_label and plan.chart_type in ("line", "bar_grouped", "scatter", "step"):
        base += f" vs {compare_label}"
    period = date_from if date_from == date_to else f"{date_from} – {date_to}"
    return f"{base} ({period})"


def _resolve_unit(plan: ChartViewPlan, serie_meta: SeriesMeta) -> str:
    if plan.view_analysis == "variation":
        if serie_meta.value_kind in ("monthly_pct", "annual_pct", "cumulative_pct"):
            return "%"
        return "%"
    return serie_meta.unit


def build_chart_config(
    plan: ChartViewPlan,
    *,
    main_code: str,
    serie_meta: SeriesMeta,
    compare_code: Optional[str],
    compare_meta: Optional[SeriesMeta],
    raw_by_code: dict[str, list[dict]],
    api_names: dict[str, str],
    date_from: str,
    date_to: str,
    relation: PairRelation | None = None,
) -> dict | None:
    """Construye un ChartConfig (dict) o None si no hay datos para esta vista."""
    main_raw = raw_by_code.get(main_code, [])
    if not main_raw:
        return None
    if is_relation_chart(plan.chart_type):
        return build_relation_chart(
            plan,
            main_code=main_code,
            serie_meta=serie_meta,
            compare_code=compare_code,
            compare_meta=compare_meta,
            raw_by_code=raw_by_code,
            api_names=api_names,
            date_from=date_from,
            date_to=date_to,
            relation=relation,
        )

    proc_analysis = plan.view_analysis
    compare_data: list[dict] | None = None

    main_data = process_series(
        observations=main_raw,
        date_from=date_from,
        date_to=date_to,
        analysis_type=proc_analysis,
        value_kind=serie_meta.value_kind,
    )

    if compare_code and compare_meta and compare_code in raw_by_code:
        if plan.chart_type in ("line", "bar_grouped", "scatter"):
            compare_data = process_series(
                observations=raw_by_code[compare_code],
                date_from=date_from,
                date_to=date_to,
                analysis_type="evolution",
                value_kind=compare_meta.value_kind,
            )

    if not main_data:
        return None

    heatmap_payload = None
    waterfall_mode = False

    if plan.chart_type == "histogram":
        var_data = process_series(
            observations=main_raw,
            date_from=date_from,
            date_to=date_to,
            analysis_type="variation",
            value_kind=serie_meta.value_kind,
        )
        # process_series("variation") ya devuelve la variación % del nivel (o los
        # valores nativos si la serie ya es %); no se vuelve a calcular el cambio.
        changes = [float(p["value"]) for p in var_data if p["value"] is not None]
        if len(changes) < 4:
            return None
        main_data = [{"date": f"Δ{i + 1}", "value": v} for i, v in enumerate(changes)]
    elif plan.chart_type == "heatmap":
        heatmap_payload = _build_heatmap(main_data)
        if not heatmap_payload:
            return None
    elif plan.chart_type == "waterfall":
        main_data = _build_waterfall_data(main_data)
        waterfall_mode = True
    elif plan.chart_type == "hbar":
        main_data = _build_hbar_data(main_data, max_points=plan.recent_months or 12)
    elif plan.chart_type == "kpi":
        # Último dato y el anterior: la tarjeta KPI muestra valor y cambio.
        main_data = [p for p in main_data if p["value"] is not None][-2:]

    main_data = _slice_recent(main_data, plan.recent_months if plan.chart_type not in ("histogram", "heatmap", "waterfall", "hbar") else None, plan.chart_type)
    if compare_data:
        compare_data = _slice_recent(compare_data, plan.recent_months, plan.chart_type)

    if not main_data:
        return None

    main_label = api_names.get(main_code) or serie_meta.name_short
    compare_label = (
        api_names.get(compare_code) or compare_meta.name_short
        if compare_code and compare_meta else None
    )

    plotly_series = [
        {
            "name": main_label,
            "dates": [p["date"] for p in main_data],
            "values": [p["value"] for p in main_data],
            "color": COLORS[0],
        }
    ]

    if compare_data and compare_label and plan.chart_type in ("line", "bar_grouped", "scatter", "step"):
        plotly_series.append({
            "name": compare_label,
            "dates": [p["date"] for p in compare_data],
            "values": [p["value"] for p in compare_data],
            "color": COLORS[1],
        })

    effective_to = main_data[-1]["date"]
    effective_from = effective_to if plan.chart_type == "kpi" else main_data[0]["date"]
    unit = _resolve_unit(plan, serie_meta)

    cfg: dict = {
        "chart_type": plan.chart_type,
        "title": _build_title(plan, main_label, compare_label, effective_from, effective_to),
        "x_label": "Período",
        "y_label": main_label,
        "unit": unit,
        "series": plotly_series,
        "description": _generate_description(
            label=main_label,
            unit=unit,
            data=main_data if not waterfall_mode else raw_by_code.get(main_code, [])[-12:],
            analysis_type="point" if plan.chart_type == "kpi" else plan.view_analysis,
            date_from=effective_from,
            date_to=effective_to,
            value_kind=serie_meta.value_kind,
        ),
        "metadata": {
            "series_code": main_code,
            "series_codes": [main_code] + ([compare_code] if compare_code else []),
            "api_name": main_label,
            "category": serie_meta.category,
            "category_label": serie_meta.category_label,
            "source": sources_text([main_code, compare_code]),
            "frequency": serie_meta.frequency,
            "n_points": len(main_data),
            "chart_reason": plan.reason,
            "view_analysis": plan.view_analysis,
            "section_order": plan.section_order,
            "section_title": plan.section_title,
            "featured": plan.featured,
            "score": round(float(plan.score), 2),
        },
    }

    if heatmap_payload:
        cfg["heatmap"] = heatmap_payload
        cfg["series"] = [{
            "name": main_label,
            "dates": [],
            "values": [],
            "color": COLORS[0],
        }]
    if waterfall_mode:
        cfg["waterfall"] = {
            "dates": [p["date"] for p in main_data],
            "values": [p["value"] for p in main_data],
            "measures": [p.get("measure", "relative") for p in main_data],
        }

    return cfg


def build_all_charts(
    plans: list[ChartViewPlan],
    *,
    main_code: str,
    serie_meta: SeriesMeta,
    compare_code: Optional[str],
    compare_meta: Optional[SeriesMeta],
    raw_by_code: dict[str, list[dict]],
    api_names: dict[str, str],
    date_from: str,
    date_to: str,
    relation: PairRelation | None = None,
) -> list[dict]:
    charts: list[dict] = []
    for plan in plans:
        cfg = build_chart_config(
            plan,
            main_code=main_code,
            serie_meta=serie_meta,
            compare_code=compare_code,
            compare_meta=compare_meta,
            raw_by_code=raw_by_code,
            api_names=api_names,
            date_from=date_from,
            date_to=date_to,
            relation=relation,
        )
        if cfg:
            charts.append(cfg)
    return charts
