"""Series departamentales con el mismo producto (ej. Zinc - Cajamarca, Zinc - Cusco)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.catalog.metadata_catalog import SeriesMeta, get_catalog
from app.nlq.geography import _DEPT_THEMES, _detect_theme, _norm, detect_departments


@dataclass
class RegionalGroupPlan:
    codes: list[str]
    labels: list[str]
    product: str
    theme_label: str
    analysis_type: str
    interpretation: str


def _product_from_query(q: str, theme: dict) -> str | None:
    subitems: list[str] = theme.get("subitems") or []
    for s in subitems:
        if re.search(rf"\b{re.escape(s)}\b", q):
            return s
    return None


def _series_matches_product(meta: SeriesMeta, product: str, group_key: str) -> bool:
    if group_key not in _norm(meta.group or ""):
        return False
    name = _norm(meta.name_short or meta.name)
    if re.search(rf"\b{re.escape(product)}\b", name) is None:
        return False
    # Formato típico: «Zinc - Cajamarca (tm.f)»
    if " - " not in name:
        return False
    if "total" in name and "nacional" not in name:
        return False
    return True


def _dept_from_series_name(meta: SeriesMeta) -> str:
    name = meta.name_short or meta.name
    if " - " in name:
        part = name.split(" - ", 1)[1]
        return part.split("(")[0].strip()
    return name


def find_regional_group(query: str, *, max_regions: int = 5) -> RegionalGroupPlan | None:
    """
    Si la consulta menciona un mineral/producto sin departamento, agrupa series
    regionales homónimas para comparar entre regiones.
    """
    q = _norm(query)
    if detect_departments(query):
        return None
    if any(k in q for k in ("canon", "regalia", "regalía")):
        return None

    theme = _detect_theme(query)
    if not theme or not theme.get("subitems"):
        return None

    product = _product_from_query(q, theme)
    if not product:
        hints = ("produccion", "producción", "extraccion", "extracción", "tonelada", "tm.f", "tm ")
        if not any(h in q for h in hints) and product is None:
            # «zinc en el peru» / «evolucion del zinc»
            for s in theme["subitems"]:
                if re.search(rf"\b{re.escape(s)}\b", q):
                    product = s
                    break
        if not product:
            return None

    cat = get_catalog()
    group_key = _norm(theme["group"])
    matches: list[SeriesMeta] = []
    for meta in cat._by_code.values():  # noqa: SLF001
        if _series_matches_product(meta, product, group_key):
            matches.append(meta)

    if len(matches) < 2:
        return None

    # Preferir series con más datos recientes (frecuencia mensual)
    matches.sort(key=lambda m: (0 if m.frequency == "mensual" else 1, m.name_short or m.name))

    # Diversificar departamentos (un código por región)
    by_dept: dict[str, SeriesMeta] = {}
    for m in matches:
        dept = _dept_from_series_name(m).lower()
        if dept not in by_dept:
            by_dept[dept] = m

    picked = list(by_dept.values())[:max_regions]
    if len(picked) < 2:
        return None

    labels = [m.name_short or m.name for m in picked]
    codes = [m.code for m in picked]
    product_display = product.title()

    return RegionalGroupPlan(
        codes=codes,
        labels=labels,
        product=product,
        theme_label=theme["label"],
        analysis_type="overview" if len(codes) >= 3 else "comparison",
        interpretation=(
            f"Comparación de {theme['label'].lower()} de {product_display} entre "
            f"{len(codes)} regiones del Perú (series BCRP por departamento)."
        ),
    )
