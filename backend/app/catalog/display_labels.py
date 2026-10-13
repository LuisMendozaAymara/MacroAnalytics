"""Nombres legibles de series BCRP según perfil de audiencia."""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from app.catalog.metadata_catalog import SeriesMeta

VALID_LEVELS = frozenset({"ciudadano", "estudiante", "profesional"})

_COMMODITIES = (
    "oro", "cobre", "plata", "zinc", "plomo", "estaño", "molibdeno",
    "petroleo", "gas natural", "niquel", "aluminio",
)

_MACRO_HINTS: list[tuple[tuple[str, ...], dict[str, str]]] = [
    (("tipo de cambio", "tc venta", "tc compra", "tc interbancario"), {
        "ciudadano": "tipo de cambio",
        "estudiante": "tipo de cambio (S/ por US$)",
        "profesional": "tipo de cambio",
    }),
    # Antes que «inflación»: si no, la regla general la tapa (gana el primer match).
    (("expectativas de inflacion", "expectativas inflacion"), {
        "ciudadano": "expectativas de inflación",
        "estudiante": "expectativas de inflación",
        "profesional": "expectativas de inflación",
    }),
    (("inflacion", "ipc ", "variacion de precios", "indice de precios"), {
        "ciudadano": "inflación",
        "estudiante": "inflación (IPC)",
        "profesional": "inflación (IPC)",
    }),
    (("tasa de referencia", "tasa referencia"), {
        "ciudadano": "tasa de interés de referencia",
        "estudiante": "tasa de referencia del BCRP",
        "profesional": "tasa de referencia del BCRP",
    }),
    (("pbi", "producto bruto interno", "producto bruto"), {
        "ciudadano": "producto bruto (PBI)",
        "estudiante": "PBI — actividad económica",
        "profesional": "producto bruto interno (PBI)",
    }),
    (("desempleo", "tasa de desempleo"), {
        "ciudadano": "desempleo",
        "estudiante": "tasa de desempleo",
        "profesional": "tasa de desempleo",
    }),
]

_UNIT_PARENS = re.compile(
    r"\s*\([^)]*(?:US\$|S/\.|miles|millones|toneladas|onzas|barriles|kilogramos|índice|indice|var\.|promedio)[^)]*\)",
    re.IGNORECASE,
)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", text.lower().strip())


def _level(level: str) -> str:
    return level if level in VALID_LEVELS else "ciudadano"


def _extract_lme_commodity(text: str) -> Optional[str]:
    """Solo cotizaciones LME/LBMA, no producción departamental «Zinc - Cusco»."""
    blob = _norm(text)
    # «promedio del periodo» también aparece en el tipo de cambio: no es un metal.
    if "tipo de cambio" in blob:
        return None
    if not any(
        x in blob
        for x in ("lme", "lbma", "cotizacion internacional", "promedio del periodo")
    ):
        return None
    m = re.search(
        r"-\s*([A-Za-zÁÉÍÓÚáéíóúñÑ\s]+?)\s*-\s*(?:LME|LBMA|promedio)",
        text,
        re.IGNORECASE,
    )
    # Solo se acepta si lo capturado es un producto conocido (no «Interbancario»).
    if m and _norm(m.group(1).strip()) in {_norm(c) for c in _COMMODITIES}:
        return m.group(1).strip().lower()
    for c in _COMMODITIES:
        if re.search(rf"(?<![a-z]){re.escape(c)}(?![a-z])", blob):
            return c
    return None


def _is_regional_mineral_production(meta: Optional[SeriesMeta], text: str) -> bool:
    name = (meta.name_short if meta else None) or text or ""
    if " - " not in name:
        return False
    suffix = name.split(" - ", 1)[1].lower()
    if any(x in suffix for x in ("lme", "lbma", "total", "nacional")):
        return False
    group_blob = _norm(f"{name} {(meta.group if meta else '')} {(meta.category_label if meta else '')}")
    return any(
        k in group_blob
        for k in (
            "productos mineros segun departamentos",
            "produccion de productos mineros",
            "tm.f",
            "informacion estadistica regional",
        )
    )


def _departmental_label(name: str, level: str) -> str:
    product, rest = name.split(" - ", 1)
    dept = rest.split("(")[0].strip()
    prod = product.strip()
    if level == "ciudadano":
        return f"Producción de {prod.lower()} en {dept}"
    if level == "estudiante":
        return f"{prod} en {dept} (producción minera)"
    return f"{prod} - {dept}"


def _strip_technical_noise(text: str) -> str:
    text = re.sub(r"(?i)cotizaciones de productos\s*\(promedio del periodo\)\s*-?\s*", "", text)
    text = _UNIT_PARENS.sub("", text)
    text = re.sub(r"\s*-\s*LME\s*", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" -–—")
    return text


def _macro_label(blob: str, level: str) -> Optional[str]:
    for keys, labels in _MACRO_HINTS:
        if any(k in blob for k in keys):
            return labels[level]
    return None


def display_label(
    raw: str,
    *,
    level: str = "ciudadano",
    meta: Optional[SeriesMeta] = None,
    query_text: str = "",
) -> str:
    """
    Convierte el nombre técnico BCRP en una etiqueta natural según audiencia.
    - ciudadano: lenguaje cotidiano, sin unidades entre paréntesis
    - estudiante: términos correctos pero breves
    - profesional: name_short del catálogo o nombre técnico recortado
    """
    level = _level(level)
    text = (raw or "").strip()
    if not text and meta:
        text = (meta.name_short or meta.name or "").strip()
    if not text:
        return "este indicador"

    blob = _norm(f"{text} {query_text}")

    name_for_dept = (meta.name_short if meta else None) or text
    if _is_regional_mineral_production(meta, name_for_dept):
        return _departmental_label(name_for_dept, level)

    commodity = _extract_lme_commodity(text)
    if commodity:
        if level == "ciudadano":
            return f"precio del {commodity}"
        if level == "estudiante":
            return f"precio internacional del {commodity}"
        return f"cotización del {commodity} (LME)"

    macro = _macro_label(blob, level)
    if macro:
        return macro

    if level == "profesional":
        if meta and meta.name_short and len(meta.name_short) <= 90:
            return meta.name_short
        cleaned = _strip_technical_noise(text)
        if " — " in cleaned:
            cleaned = cleaned.split(" — ", 1)[-1].strip()
        return cleaned[:90] if cleaned else text[:90]

    if " — " in text:
        text = text.split(" — ", 1)[-1].strip()

    if level == "estudiante":
        cleaned = _strip_technical_noise(text)
        if len(cleaned) > 72 and " - " in cleaned:
            parts = [p.strip() for p in cleaned.split(" - ") if p.strip()]
            if parts:
                cleaned = parts[-1]
        return cleaned[:80] if cleaned else text[:80]

    # ciudadano
    cleaned = _strip_technical_noise(text)
    if len(cleaned) > 40 and " - " in cleaned:
        parts = [p.strip() for p in cleaned.split(" - ") if p.strip()]
        cleaned = parts[-1] if parts else cleaned
    cleaned = cleaned.lower()
    if cleaned.startswith("produccion "):
        cleaned = cleaned.replace("produccion ", "producción de ", 1)
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned[:56] if cleaned else "este indicador"


def humanize_chart_dict(
    chart: dict,
    *,
    level: str,
    cat,
    query_text: str = "",
) -> None:
    """Reemplaza nombres técnicos en un ChartConfig dict (in-place)."""
    meta_code = chart.get("metadata", {}).get("series_code")
    meta = cat.get(meta_code) if meta_code and cat else None
    raw_api = chart.get("metadata", {}).get("api_name") or chart.get("y_label") or ""
    friendly = display_label(raw_api, level=level, meta=meta, query_text=query_text)

    chart.setdefault("metadata", {})
    if raw_api and raw_api != friendly:
        chart["metadata"]["technical_name"] = raw_api
    chart["metadata"]["api_name"] = friendly

    if chart.get("y_label") in (raw_api, meta.name_short if meta else None):
        chart["y_label"] = friendly

    section = chart["metadata"].get("section_title")
    if section and (section == raw_api or section == (meta.name_short if meta else None)):
        chart["metadata"]["section_title"] = friendly

    title = chart.get("title") or ""
    if raw_api and raw_api in title:
        chart["title"] = title.replace(raw_api, friendly)
    elif meta and meta.name_short and meta.name_short in title:
        chart["title"] = title.replace(meta.name_short, friendly)

    series_codes = chart.get("metadata", {}).get("series_codes") or []
    for s in chart.get("series") or []:
        if not s.get("name"):
            continue
        series_meta = meta
        if len(series_codes) > 1:
            for code in series_codes:
                m = cat.get(code) if cat else None
                if m and (m.name_short in s["name"] or s["name"] in (m.name_short, m.name)):
                    series_meta = m
                    break
        s["name"] = display_label(
            s["name"], level=level, meta=series_meta, query_text=query_text
        )
        if s.get("labels") and level == "ciudadano":
            s["labels"] = [
                display_label(lbl, level=level, query_text=query_text)[:48]
                for lbl in s["labels"]
            ]


def humanize_charts(
    charts: list[dict],
    *,
    level: str,
    cat,
    query_text: str = "",
) -> None:
    for chart in charts:
        humanize_chart_dict(chart, level=level, cat=cat, query_text=query_text)
