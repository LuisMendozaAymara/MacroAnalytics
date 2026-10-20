"""ChartConfig de las vistas relacionales (2+ series) con textos desde los datos.

Cada gráfico lleva `metadata.relations` con las estadísticas del par (r de
Pearson, R², n, pendiente, mejor rezago…) y una descripción generada desde
los datos, sin LLM. Como los nombres de series se humanizan después de
construir los gráficos, `refresh_relation_texts` vuelve a redactar nombres,
título y descripción con las etiquetas finales.
"""
from __future__ import annotations

import re
from typing import Callable, Optional, Sequence

from app.bcrp.data_processor import process_series
from app.catalog.metadata_catalog import SeriesMeta
from app.charts.chart_selector import ChartViewPlan
from app.charts.relations import (
    MAX_LAG,
    RELATION_TYPES,
    ROLLING_WINDOW,
    PairRelation,
    align_series,
    compute_pair_relation,
    is_unknown_unit,
    lag_sentence,
    period_word,
    rebase_100,
    spread,
    strength_word,
    unit_key,
)
from app.charts.series_traits import periods_per_year

COLORS = ["#3d8fd4", "#e57373", "#66bb6a", "#ffb74d", "#a78bfa", "#38bdf8"]
SOURCE = "Banco Central de Reserva del Perú"


def _sources(codes) -> str:
    """Fuentes de las series de la vista («BCRP; Banco Mundial (WDI)»)."""
    from app.sources import sources_text

    return sources_text(codes)


INDEX_UNIT = "Índice (base 100)"
CORR_UNIT = "r"

# Tipos que dibujan dos series emparejadas por fecha (nombres = las series).
_PAIRED = ("difference", "index100", "dual_axis", "scatter_regression")


def is_relation_chart(chart_type: str) -> bool:
    return chart_type in RELATION_TYPES


_PAREN_UNIT = re.compile(r"\(([^()]{1,40})\)\s*$")


def display_unit(meta: SeriesMeta) -> str:
    """Unidad legible: la del catálogo o, si falta («—»), la del paréntesis final del nombre."""
    if not is_unknown_unit(meta.unit):
        return meta.unit.strip()
    m = _PAREN_UNIT.search(meta.name_short or meta.name or "")
    return m.group(1).strip() if m else ""


def effective_unit(meta: SeriesMeta) -> str:
    """Unidad para decidir si dos series se miden igual; sin unidad, el grupo del catálogo."""
    unit = display_unit(meta)
    if unit:
        return unit
    return f"grupo {meta.group}" if meta.group else ""


# ── Datos del par ────────────────────────────────────────────────────────────

def _evolution(raw: Sequence[dict], meta: SeriesMeta, date_from: str, date_to: str) -> list[dict]:
    return process_series(
        observations=list(raw),
        date_from=date_from,
        date_to=date_to,
        analysis_type="evolution",
        value_kind=meta.value_kind,
    )


def pair_relation_from_raw(
    *,
    main_code: str,
    serie_meta: SeriesMeta,
    compare_code: str,
    compare_meta: SeriesMeta,
    raw_by_code: dict[str, list[dict]],
    date_from: str,
    date_to: str,
) -> PairRelation:
    """Relación entre las series en niveles (evolución) del período consultado."""
    main = _evolution(raw_by_code.get(main_code, []), serie_meta, date_from, date_to)
    other = _evolution(raw_by_code.get(compare_code, []), compare_meta, date_from, date_to)
    return relation_from_points(main, serie_meta, other, compare_meta)


def relation_from_points(
    main: Sequence[dict], main_meta: SeriesMeta, other: Sequence[dict], other_meta: SeriesMeta
) -> PairRelation:
    ppy_a = periods_per_year(main_meta.frequency)
    ppy_b = periods_per_year(other_meta.frequency)
    return compute_pair_relation(
        main,
        other,
        main_unit=effective_unit(main_meta),
        compare_unit=effective_unit(other_meta),
        main_kind=main_meta.value_kind,
        compare_kind=other_meta.value_kind,
        ppy=min(ppy_a, ppy_b),
    )


# ── Construcción ─────────────────────────────────────────────────────────────

def _gap_unit(unit: str, kind: str) -> str:
    return "pp" if unit_key(unit, kind) == "%" else unit


def _num(v: float, signed: bool = False) -> str:
    """Número legible: miles con separador y decimales según la magnitud."""
    a = abs(v)
    digits = 0 if a >= 1000 else 1 if a >= 100 else 2 if a >= 0.1 or a == 0 else 4
    return f"{v:{'+' if signed else ''},.{digits}f}"


def _u(unit: str) -> str:
    return f" {unit}" if unit else ""


def _series(name: str, dates: list[str], values: list, color: str) -> dict:
    return {"name": name, "dates": dates, "values": values, "color": color}


def build_relation_payload(
    chart_type: str,
    rel: PairRelation,
    *,
    labels: tuple[str, str],
    metas: tuple[SeriesMeta, SeriesMeta],
) -> dict | None:
    """series / unit / y_label / metadata.relations de una vista del par."""
    al = rel.aligned
    if not rel.eligible(chart_type) or al.n < 3:
        return None
    a_lbl, b_lbl = labels
    ma, mb = metas
    ua, ub = display_unit(ma), display_unit(mb)
    stats = rel.as_metadata()
    stats.update({
        "labels": [a_lbl, b_lbl],
        "units": [ua, ub],
        "value_kinds": [ma.value_kind, mb.value_kind],
        "ppy": rel.ppy,
    })
    unit, y_label = ua or ma.unit, a_lbl

    if chart_type in ("difference", "dual_axis", "scatter_regression"):
        series = [
            _series(a_lbl, al.dates, list(al.xs), COLORS[0]),
            _series(b_lbl, al.dates, list(al.ys), COLORS[1]),
        ]
        if chart_type == "scatter_regression":
            unit, y_label = ub or mb.unit, b_lbl
        if chart_type == "dual_axis":
            y_label = ua or a_lbl
    elif chart_type == "index100":
        stats["index_base_date"] = al.dates[0]
        series = [
            _series(a_lbl, al.dates, rebase_100(al.xs, al.xs[0]), COLORS[0]),
            _series(b_lbl, al.dates, rebase_100(al.ys, al.ys[0]), COLORS[1]),
        ]
        unit = y_label = INDEX_UNIT
    elif chart_type == "spread":
        unit = _gap_unit(ua, ma.value_kind)
        y_label = f"Diferencial ({unit})" if unit else "Diferencial"
        series = [_series(f"{a_lbl} − {b_lbl}", al.dates, spread(al.xs, al.ys), COLORS[0])]
    elif chart_type == "lag_correlation":
        stats["lags"] = [
            {"lag": c.lag, "r": None if c.r is None else round(c.r, 4), "n": c.n} for c in rel.lags
        ]
        stats["max_lag"] = MAX_LAG
        series = [_series(
            "Correlación (r)",
            [str(c.lag) for c in rel.lags],
            [None if c.r is None else round(c.r, 4) for c in rel.lags],
            COLORS[0],
        )]
        unit = y_label = CORR_UNIT
    elif chart_type == "rolling_correlation":
        stats["window"] = ROLLING_WINDOW
        series = [_series(
            f"Correlación móvil {ROLLING_WINDOW} períodos",
            al.dates,
            [None if r is None else round(r, 4) for r in rel.rolling],
            COLORS[0],
        )]
        unit = y_label = CORR_UNIT
    else:
        return None

    return {"series": series, "unit": unit, "y_label": y_label, "relations": stats}


def build_relation_chart(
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
    """ChartConfig de una vista relacional del par principal/comparada."""
    if not compare_code or not compare_meta or compare_code not in raw_by_code:
        return None
    rel = relation or pair_relation_from_raw(
        main_code=main_code, serie_meta=serie_meta,
        compare_code=compare_code, compare_meta=compare_meta,
        raw_by_code=raw_by_code, date_from=date_from, date_to=date_to,
    )
    labels = (
        api_names.get(main_code) or serie_meta.name_short,
        api_names.get(compare_code) or compare_meta.name_short,
    )
    payload = build_relation_payload(
        plan.chart_type, rel, labels=labels, metas=(serie_meta, compare_meta)
    )
    if not payload:
        return None
    payload["relations"]["title_suffix"] = plan.title_suffix
    dates = rel.aligned.dates
    cfg = {
        "chart_type": plan.chart_type,
        "title": "",
        "x_label": "Rezago (meses)" if plan.chart_type == "lag_correlation" else (
            labels[0] if plan.chart_type == "scatter_regression" else "Período"
        ),
        "y_label": payload["y_label"],
        "unit": payload["unit"],
        "series": payload["series"],
        "description": "",
        "metadata": {
            "series_code": main_code,
            "series_codes": [main_code, compare_code],
            "api_name": labels[0],
            "category": serie_meta.category,
            "category_label": serie_meta.category_label,
            "source": _sources([main_code, compare_code]),
            "frequency": serie_meta.frequency,
            "n_points": rel.n,
            "chart_reason": plan.reason,
            "view_analysis": plan.view_analysis,
            "section_order": plan.section_order,
            "section_title": plan.section_title,
            "featured": plan.featured,
            "score": round(float(plan.score), 2),
            "relations": {**payload["relations"], "period": [dates[0], dates[-1]]},
        },
    }
    refresh_relation_texts([cfg])
    return cfg


# ── Panorama (overview) ──────────────────────────────────────────────────────

def build_overview_combined(
    chart_type: str,
    items: Sequence[tuple[str, SeriesMeta, list[dict], str]],
    *,
    palette: Sequence[str],
    date_from: str,
    date_to: str,
) -> dict | None:
    """Gráfico conjunto del panorama: líneas, brecha, base 100 o doble eje.

    `items` = [(código, meta, puntos {date, value}, etiqueta), …].
    """
    items = [it for it in items if sum(p["value"] is not None for p in it[2]) >= 2][:6]
    if len(items) < 2:
        return None
    rel = None
    if len(items) == 2:
        rel = relation_from_points(items[0][2], items[0][1], items[1][2], items[1][1])
    series: list[dict] = []
    relations: dict = {}
    unit = items[0][1].unit
    y_label = "Valor"

    if chart_type in ("difference", "dual_axis") and rel is not None and rel.eligible(chart_type):
        payload = build_relation_payload(
            chart_type, rel, labels=(items[0][3], items[1][3]), metas=(items[0][1], items[1][1])
        )
        if payload:
            series, unit, y_label = payload["series"], payload["unit"], payload["y_label"]
            relations = payload["relations"]
    elif chart_type == "index100":
        common = _common_base_date(items)
        if common:
            for j, (_c, _m, pts, label) in enumerate(items):
                valid = [p for p in pts if p["value"] is not None and p["date"] >= common]
                base = next(p["value"] for p in valid if p["date"] == common)
                series.append(_series(
                    label, [p["date"] for p in valid],
                    rebase_100([p["value"] for p in valid], base), palette[j % len(palette)],
                ))
            unit = y_label = INDEX_UNIT
            relations = {"index_base_date": common, "labels": [it[3] for it in items],
                         "units": [display_unit(it[1]) for it in items]}
            if rel is not None:
                relations = {**rel.as_metadata(), **relations}

    if not series:
        chart_type = "line"
        for j, (_c, _m, pts, label) in enumerate(items):
            valid = [p for p in pts if p["value"] is not None]
            series.append(_series(
                label, [p["date"] for p in valid], [p["value"] for p in valid],
                palette[j % len(palette)],
            ))
    else:
        for j, s in enumerate(series):
            s["color"] = palette[j % len(palette)]

    meta0 = items[0][1]
    cfg = {
        "chart_type": chart_type,
        "title": f"Comparación conjunta ({date_from} – {date_to})",
        "x_label": "Período",
        "y_label": y_label,
        "unit": unit,
        "series": series,
        "description": (
            "Evolución comparada de las series solicitadas en un mismo panel. "
            "Revisa unidades distintas antes de interpretar magnitudes absolutas."
        ),
        "metadata": {
            "series_code": items[0][0],
            "series_codes": [it[0] for it in items],
            "api_name": "Comparación",
            "category": meta0.category,
            "category_label": meta0.category_label,
            "source": _sources([it[0] for it in items]),
            "frequency": meta0.frequency,
            "n_points": max(len(s["values"]) for s in series),
            "chart_reason": _OVERVIEW_REASON.get(chart_type, "Comparación entre indicadores del panel"),
            "view_analysis": "comparison",
            "section_title": "Comparación",
        },
    }
    if relations:
        relations["title_suffix"] = "Comparación conjunta"
        relations["period"] = [series[0]["dates"][0], series[0]["dates"][-1]]
        cfg["metadata"]["relations"] = relations
        refresh_relation_texts([cfg])
    return cfg


_OVERVIEW_REASON = {
    "difference": "Misma unidad y magnitud: brecha entre ambas series",
    "index100": "Unidades o magnitudes distintas: series rebasadas a 100 en la fecha común inicial",
    "dual_axis": "Unidades distintas: cada serie con su propio eje",
}


def _common_base_date(items: Sequence[tuple[str, SeriesMeta, list[dict], str]]) -> str | None:
    sets = [
        {p["date"] for p in pts if p["value"] is not None and p["value"] > 0}
        for _c, _m, pts, _l in items
    ]
    common = set.intersection(*sets) if sets else set()
    return min(common) if common else None


def build_overview_pair_chart(
    chart_type: str,
    rel: PairRelation,
    items: Sequence[tuple[str, SeriesMeta, list[dict], str]],
    *,
    section_order: int,
) -> dict | None:
    """Vista analítica (regresión o rezagos) del primer par de un panorama."""
    (code_a, meta_a, _pa, label_a), (code_b, meta_b, _pb, label_b) = items[:2]
    payload = build_relation_payload(
        chart_type, rel, labels=(label_a, label_b), metas=(meta_a, meta_b)
    )
    if not payload:
        return None
    titles = {"lag_correlation": "Adelantos y rezagos", "scatter_regression": "Correlación y regresión"}
    payload["relations"]["title_suffix"] = titles.get(chart_type, "Relación")
    dates = rel.aligned.dates
    cfg = {
        "chart_type": chart_type,
        "title": "",
        "x_label": "Rezago (meses)" if chart_type == "lag_correlation" else label_a,
        "y_label": payload["y_label"],
        "unit": payload["unit"],
        "series": payload["series"],
        "description": "",
        "metadata": {
            "series_code": code_a,
            "series_codes": [code_a, code_b],
            "api_name": label_a,
            "category": meta_a.category,
            "category_label": meta_a.category_label,
            "source": _sources([code_a, code_b]),
            "frequency": meta_a.frequency,
            "n_points": rel.n,
            "chart_reason": "Relación estadística entre los dos primeros indicadores del panel",
            "view_analysis": "comparison",
            "section_order": section_order,
            "section_title": "Relación",
            "relations": {**payload["relations"], "period": [dates[0], dates[-1]]},
        },
    }
    refresh_relation_texts([cfg])
    return cfg


# ── Textos ───────────────────────────────────────────────────────────────────

def _valid(values: Sequence) -> list[float]:
    return [float(v) for v in values if v is not None]


def _fmt(v: float, digits: int = 2) -> str:
    return f"{v:.{digits}f}"


def relation_description(cfg: dict) -> str:
    """Descripción desde los datos del gráfico y `metadata.relations`."""
    ctype = cfg.get("chart_type")
    rel = (cfg.get("metadata") or {}).get("relations") or {}
    labels = rel.get("labels") or [s.get("name", "") for s in cfg.get("series", [])]
    a = labels[0] if labels else "la serie principal"
    b = labels[1] if len(labels) > 1 else "la serie comparada"
    series = cfg.get("series") or []
    r, n = rel.get("pearson_r"), rel.get("n")
    ppy = int(rel.get("ppy") or 12)
    basis = rel.get("lag_basis") or "variaciones"
    units = rel.get("units") or [cfg.get("unit", ""), ""]
    kinds = rel.get("value_kinds") or ["level", "level"]
    corr_txt = (
        f" Correlación de niveles r = {_fmt(r)} ({strength_word(r)}, n = {n})." if r is not None else ""
    )

    if ctype == "difference" and len(series) >= 2:
        xs, ys, dates = series[0]["values"], series[1]["values"], series[0]["dates"]
        gaps = [(d, x - y) for d, x, y in zip(dates, xs, ys) if x is not None and y is not None]
        if not gaps:
            return ""
        gu = _u(_gap_unit(units[0], kinds[0]))
        above = sum(1 for _, g in gaps if g > 0)
        mean = sum(g for _, g in gaps) / len(gaps)
        last_d, last_g = gaps[-1]
        return (
            f"{a} estuvo por encima de {b} en {above} de {len(gaps)} períodos. "
            f"Brecha promedio {_num(mean, True)}{gu}; brecha más reciente "
            f"{_num(last_g, True)}{gu} ({last_d})." + corr_txt
        )
    if ctype == "spread" and series:
        pts = [(d, v) for d, v in zip(series[0]["dates"], series[0]["values"]) if v is not None]
        if not pts:
            return ""
        unit = _u(_gap_unit(units[0], kinds[0]))
        vals = [v for _, v in pts]
        dmin = min(pts, key=lambda p: p[1])
        dmax = max(pts, key=lambda p: p[1])
        return (
            f"Diferencial {a} − {b}: {_num(pts[-1][1], True)}{unit} en {pts[-1][0]} "
            f"(promedio {_num(sum(vals) / len(vals), True)}; mínimo {_num(dmin[1], True)} en "
            f"{dmin[0]}, máximo {_num(dmax[1], True)} en {dmax[0]})."
        )
    if ctype == "index100" and len(series) >= 2:
        parts = []
        growth = []
        for s in series:
            vals = _valid(s["values"])
            if vals:
                g = vals[-1] - 100.0
                growth.append((g, s["name"]))
                parts.append(f"{s['name']} {g:+.1f} %")
        if not growth:
            return ""
        top = max(growth)[1]
        return (
            f"Base 100 = {rel.get('index_base_date', series[0]['dates'][0])}. "
            f"Variación acumulada hasta {series[0]['dates'][-1]}: {'; '.join(parts)}. "
            f"{top} creció más en términos relativos."
        )
    if ctype == "dual_axis":
        ua = f", {units[0]}" if units[0] else ""
        ub = f", {units[1]}" if len(units) > 1 and units[1] else ""
        return (
            f"{a} (eje izquierdo{ua}) y {b} (eje derecho{ub}) se miden en escalas "
            f"distintas; compara su dirección, no su nivel." + corr_txt
        )
    if ctype == "scatter_regression":
        if r is None:
            return ""
        direction = "positiva" if r > 0 else "negativa"
        slope = rel.get("slope")
        ub = units[1] if len(units) > 1 else ""
        slope_txt = (
            f" En promedio, cada unidad adicional de {a} se asocia con {_num(slope, True)}"
            f"{_u(ub)} en {b}." if slope is not None else ""
        )
        return (
            f"r = {_fmt(r)}, R² = {_fmt(rel.get('r2') or 0)}, n = {n}: relación {direction} "
            f"{strength_word(r)}.{slope_txt} Correlación no implica causalidad."
        )
    if ctype == "lag_correlation":
        from app.charts.relations import LagCorrelation

        best = (
            LagCorrelation(rel["best_lag"], rel.get("best_lag_r"), 0)
            if rel.get("best_lag") is not None else None
        )
        return (
            lag_sentence(a, b, best, ppy)
            + f" Correlación cruzada sobre {basis}, rezagos −{rel.get('max_lag', MAX_LAG)} a "
            f"+{rel.get('max_lag', MAX_LAG)} {period_word(ppy, 2)}; "
            f"rezago positivo = {a} se adelanta."
        )
    if ctype == "rolling_correlation" and series:
        pts = [(d, v) for d, v in zip(series[0]["dates"], series[0]["values"]) if v is not None]
        if not pts:
            return ""
        vals = [v for _, v in pts]
        return (
            f"Correlación móvil de {rel.get('window', ROLLING_WINDOW)} {period_word(ppy, 2)} "
            f"entre {a} y {b} (sobre {basis}): última r = {_fmt(pts[-1][1])} ({pts[-1][0]}); "
            f"osciló entre {_fmt(min(vals))} y {_fmt(max(vals))} "
            f"(promedio {_fmt(sum(vals) / len(vals))})."
        )
    return ""


def _title(cfg: dict) -> str:
    rel = cfg["metadata"]["relations"]
    labels = rel.get("labels") or []
    suffix = rel.get("title_suffix") or "Relación"
    period = rel.get("period") or ["", ""]
    span = period[0] if period[0] == period[-1] else f"{period[0]} – {period[-1]}"
    if len(labels) > 2:
        return f"{suffix} ({span})"
    joiner = " − " if cfg["chart_type"] == "spread" else " vs "
    return f"{suffix}: {joiner.join(labels)} ({span})"


def _distinguish(labels: list[str]) -> list[str]:
    """Último tramo tras « - » de cada etiqueta, si así quedan todas distintas."""
    tails = [lbl.rsplit(" - ", 1)[-1].strip() for lbl in labels]
    if all(tails) and len(set(tails)) == len(tails) and tails != labels:
        return tails
    return labels


def refresh_relation_texts(
    charts: list[dict],
    label_for: Callable[[str], str | None] | None = None,
) -> None:
    """(Re)escribe nombres, título y descripción de las vistas relacionales.

    `label_for(code)` devuelve la etiqueta final (humanizada) de una serie;
    sin ella se conservan las etiquetas con que se construyó el gráfico.
    """
    for cfg in charts:
        rel = (cfg.get("metadata") or {}).get("relations")
        if not rel:
            continue
        codes = cfg["metadata"].get("series_codes") or []
        labels = list(rel.get("labels") or [])
        if label_for:
            new_labels = [
                label_for(code) or labels[i] for i, code in enumerate(codes[: len(labels)])
            ] + labels[len(codes):]
            # Si la humanización deja dos series con el mismo nombre («tipo de
            # cambio vs tipo de cambio») se usan las etiquetas originales, sin el
            # prefijo común si lo tienen («… - Chile» / «… - Colombia»).
            labels = new_labels if len(set(new_labels)) == len(new_labels) else _distinguish(labels)
            rel["labels"] = labels
        ctype = cfg.get("chart_type")
        series = cfg.get("series") or []
        if ctype in _PAIRED or (ctype == "line" and len(series) == len(labels)):
            for s, lbl in zip(series, labels):
                s["name"] = lbl
        elif ctype == "spread" and series and len(labels) >= 2:
            series[0]["name"] = f"{labels[0]} − {labels[1]}"
        if ctype == "scatter_regression" and len(labels) >= 2:
            cfg["x_label"], cfg["y_label"] = labels[0], labels[1]
        if ctype in RELATION_TYPES:
            cfg["title"] = _title(cfg)
            desc = relation_description(cfg)
            if desc:
                cfg["description"] = desc
