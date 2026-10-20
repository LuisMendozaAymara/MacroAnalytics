"""Nombres legibles de series BCRP según perfil de audiencia."""
from __future__ import annotations

import re
import unicodedata
from typing import Optional

from app.catalog.metadata_catalog import SeriesMeta

VALID_LEVELS = frozenset({"ciudadano", "estudiante", "profesional"})

def _commodities() -> tuple[str, ...]:
    """Productos con cotización o con producción por departamento, derivados del
    catálogo (antes: lista fija de minerales)."""
    try:
        from app.catalog.series_ranker import quote_products, regional_products

        names = {_norm(v) for v in quote_products().values()}
        names |= {_norm(v) for v in regional_products().values()}
        return tuple(sorted(n for n in names if n))
    except Exception:
        return ()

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
    # Solo se acepta si lo capturado es un producto del catálogo (no «Interbancario»).
    commodities = _commodities()
    if m and _norm(m.group(1).strip()) in set(commodities):
        return m.group(1).strip().lower()
    for c in commodities:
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
    if meta is None:
        return False
    # «Producto - Departamento» de una serie regional (columna Geografía = RE) cuyo
    # producto tiene desagregación departamental en el catálogo.
    try:
        from app.catalog.series_ranker import get_index, regional_products, stem

        f = get_index().features.get(meta.code)
        head = _norm(name.split(" - ", 1)[0])
        return bool(f and f.regional and f.departments and stem(head) in regional_products())
    except Exception:
        return False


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
    if meta is not None and ":" in (meta.code or "") and _names_meta(text, meta):
        return _external_label(meta, level)

    # Solo el nombre de la serie decide su etiqueta: si se mezclara la pregunta del
    # usuario, una consulta que menciona «tipo de cambio» etiquetaría así también
    # a las series de inflación del mismo gráfico. (`query_text` se mantiene por
    # compatibilidad.)
    blob = _norm(text)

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


def _names_meta(text: str, meta: SeriesMeta) -> bool:
    """El texto es el nombre de esa serie (y no, p. ej., «Brecha» de una vista derivada)."""
    short = meta.name_short or ""
    base = short.rpartition(" - ")[0] or short
    return text in (short, meta.name) or bool(base) and text.startswith(base)


def _external_label(meta: SeriesMeta, level: str) -> str:
    """Etiqueta de una serie del Banco Mundial, el FMI, el MEF o el INEI: el nombre de la
    fuente (sin la unidad entre paréntesis salvo para el perfil profesional) y el país,
    que distingue las series de una comparación internacional. Las reglas de etiquetas del
    BCRP («PBI» → «actividad económica») no se aplican: son de otras series."""
    name = (meta.name_short or meta.name or meta.code).strip()
    base, _sep, country = name.rpartition(" - ")
    if not base:
        base, country = name, ""
    if level == "profesional":
        return name[:120]
    clean = re.sub(r"\s*\([^()]*\)", "", base).strip() or base
    limit = 80 if level == "estudiante" else 64
    if len(clean) > limit:
        clean = clean[: limit - 1].rstrip() + "…"
    return f"{clean} ({country})" if country else clean


def _distinctive_part(original: str, meta: Optional[SeriesMeta]) -> str:
    """Parte específica de un nombre BCRP: «… — Interbancario - Venta» → «Interbancario - Venta»."""
    name = (meta.name_short if meta and meta.name_short else original) or ""
    if " — " in name:
        name = name.split(" — ", 1)[-1]
    return _strip_technical_noise(name).strip() or name.strip()


def _disambiguate_series_names(
    series: list[dict],
    originals: list[str],
    metas: list[Optional[SeriesMeta]],
    *,
    level: str,
) -> None:
    """
    Las etiquetas amigables pueden colapsar series distintas en el mismo nombre
    (dos series de inflación → «inflación»). Dentro de un gráfico cada serie debe
    distinguirse: a las repetidas se les agrega su parte específica.
    """
    counts: dict[str, int] = {}
    for s in series:
        counts[s["name"]] = counts.get(s["name"], 0) + 1
    for s, original, m in zip(series, originals, metas):
        if counts[s["name"]] > 1:
            part = _distinctive_part(original, m)
            if not part or _norm(part) in _norm(s["name"]):
                continue
            limit = 90 if level == "profesional" else 72
            core = _norm(re.sub(r"\s*\(.*?\)", "", s["name"]))
            if core and core in _norm(part):
                # La parte específica ya nombra el indicador: basta con ella.
                s["name"] = (part.lower() if level == "ciudadano" else part)[:limit]
            else:
                s["name"] = f"{s['name']} · {part}"[:limit]
    # Último recurso si aún hay choque (mismo nombre técnico): numerar.
    seen: dict[str, int] = {}
    for s in series:
        n = seen.get(s["name"], 0)
        seen[s["name"]] = n + 1
        if n:
            s["name"] = f"{s['name']} ({n + 1})"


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
    # Etiqueta legible para CADA perfil: el cliente la usa al cambiar de perfil sin
    # repetir la consulta (antes mantenía una copia a mano de estas reglas).
    if raw_api:
        chart["metadata"]["display_labels"] = {
            lvl: display_label(raw_api, level=lvl, meta=meta, query_text=query_text)
            for lvl in sorted(VALID_LEVELS)
        }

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
    named = [s for s in chart.get("series") or [] if s.get("name")]
    originals = [s["name"] for s in named]
    metas = []
    for s in named:
        series_meta = meta
        if len(series_codes) > 1:
            candidates = [m for m in (cat.get(code) for code in series_codes) if m] if cat else []
            exact = [m for m in candidates if s["name"] in (m.name_short, m.name)]
            # Sin coincidencia exacta, el name_short más largo contenido en el nombre:
            # «…Bienes» no debe ganarle a «…Bienes - Alimentos y Bebidas».
            partial = sorted(
                (m for m in candidates if m.name_short and m.name_short in s["name"]),
                key=lambda m: len(m.name_short),
                reverse=True,
            )
            if exact or partial:
                series_meta = (exact or partial)[0]
        metas.append(series_meta)
        s["name"] = display_label(
            s["name"], level=level, meta=series_meta, query_text=query_text
        )
    _disambiguate_series_names(named, originals, metas, level=level)
    for s in named:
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
