"""Productos con dos lecturas en el catálogo: cotización internacional y producción.

Los productos NO están listados en el código: se derivan del catálogo
(``series_ranker.dual_reading_products``: nombres «Producto - …» en los grupos de
cotizaciones y de producción; ``regional_products``: familias «Producto - Departamento»
con Geografía = RE). Aquí solo viven las pistas del idioma con que el usuario pide una
u otra lectura («precio», «cotización», «producción», «toneladas», «por regiones»).
"""
from __future__ import annotations

import re
from typing import Optional

from app.catalog import series_ranker as sr
from app.nlq.temporal import normalize_text

# Pistas lingüísticas de la lectura pedida.
_QUOTE_HINTS = (
    "cotizacion", "cotizaciones", "precio internacional", "precios internacionales",
    "precio del", "precio de", "precios del", "precios de", "cotiza", "lme", "lbma",
    "mercados internacionales", "mercado internacional", "bolsa de metales",
    "mercado mundial", "mercados mundiales", "cuesta", "cuestan", "costo del", "costo de",
)
_PRODUCTION_HINTS = (
    "produccion", "volumen", "toneladas", "extraccion", "producido", "produjo", "produjeron",
    "produce", "producen", "extraido", "extraida", "extrajo",
)
_REGIONAL_RE = re.compile(
    r"\b(region|regiones|regionez|regioon|departamento|departamentos|regional|regionales|"
    r"departamental|departamentales|desagregad\w*)\b"
)
_QUOTE_WORDS = frozenset({
    "precio", "cotizacion", "cotiza", "lme", "lbma", "internacional", "mercado", "mundial",
    "cuesta", "cuestan", "costo", "vale", "valen",
})
_PRODUCTION_WORDS = frozenset({
    "produccion", "volumen", "tonelada", "extraccion", "producido", "nacional", "minera",
    "minero", "mineria", "extraido",
})
_FILLER = frozenset({"mineral", "metal", "minero", "pais", "producto"})


def detect_commodities(q: str) -> list[str]:
    """Raíces de los productos con cotización y producción mencionados (en orden)."""
    products = sr.dual_reading_products()
    found: list[tuple[int, str]] = []
    for raw in re.findall(r"[a-z]+", q):
        root = sr.stem(raw)
        if root in products and root not in [f for _, f in found]:
            found.append((q.find(raw), root))
    return [r for _, r in sorted(found)]


def commodity_label(root: str) -> str:
    return sr.dual_reading_products().get(root, root).lower()


def wants_quotes(q: str) -> bool:
    return any(h in q for h in _QUOTE_HINTS) or bool(
        {sr.stem(w) for w in re.findall(r"[a-z]+", q)} & {"precio", "cotizacion"}
    )


def wants_production(q: str) -> bool:
    return any(h in q for h in _PRODUCTION_HINTS)


def wants_regional(q: str) -> bool:
    return bool(_REGIONAL_RE.search(q))


def other_concepts(query: str, commodities: list[str]) -> list[str]:
    """Conceptos del catálogo de la consulta que no son los productos ni pistas de
    lectura («exportaciones» en «exportaciones de cobre»)."""
    idx = sr.get_index()
    out = []
    for g in sr.parse_query(query).groups:
        toks = {t for alt in g.alternatives for t in alt}
        if (
            toks & (set(commodities) | _QUOTE_WORDS | _PRODUCTION_WORDS)
            or not sr._in_catalog(idx, g) or sr._is_marker(g)
        ):
            continue
        out.append(g.text)
    return out


def explicit_reading(text: str) -> str:
    """Lectura que el texto pide para UN producto («el precio del cobre» → cotización)."""
    q = normalize_text(text)
    found = detect_commodities(q)
    if len(found) != 1:
        return ""
    if wants_quotes(q):
        return "cotizacion"
    if wants_production(q) and not wants_regional(q):
        return "produccion"
    return ""


def regional_product(query: str) -> Optional[str]:
    """Producto con desagregación departamental mencionado (raíz), o None."""
    q = normalize_text(query)
    products = sr.regional_products()
    for word in re.findall(r"[a-z]+", q):
        root = sr.stem(word)
        if root in products:
            return root
    return None


def wants_breakdown_production(query: str) -> bool:
    q = normalize_text(query)
    return wants_production(q) and bool(re.search(r"\bpor\b", q))


def wants_regional_overview(query: str) -> bool:
    """Producción de un producto por departamentos («zinc por regiones», «producción
    de cobre por departamento»); no si nombra un solo departamento."""
    from app.nlq.geography import detect_departments

    if not regional_product(query):
        return False
    q = normalize_text(query)
    if wants_quotes(q) and not wants_production(q):
        return False
    if len(detect_departments(query)) == 1 and not wants_regional(q):
        return False
    return wants_regional(q) or wants_breakdown_production(query)


def ambiguous_commodity(query: str) -> Optional[str]:
    """Producto nombrado sin calificador («cobre»): su raíz; None si hay calificador."""
    from app.nlq.clarification_policy import content_words, is_short_unqualified_query

    if not is_short_unqualified_query(query):
        return None
    products = sr.dual_reading_products()
    words = [sr.stem(w) for w in content_words(query)]
    found = [w for w in words if w in products]
    rest = [w for w in words if w not in products and w not in _FILLER]
    return found[0] if len(found) == 1 and not rest else None


def quote_series(root: str, frequency: Optional[str] = None) -> Optional[str]:
    """Cotización internacional de un producto (serie de referencia del catálogo)."""
    label = commodity_label(root)
    idx = sr.get_index()
    matches = [
        (r, idx.features[r.code]) for r in sr.rank(f"cotizacion {label}", limit=25)
        if r.code in idx.features
        and ("cotizacion" in idx.features[r.code].group_toks or "cotizacion" in idx.features[r.code].cat_toks)
        and root in idx.features[r.code].name_toks
    ]
    if not matches:
        return None
    if frequency and any(f.frequency == frequency for _r, f in matches):
        matches = [m for m in matches if m[1].frequency == frequency]
    best = min(matches, key=lambda m: (sr._FREQ_ORDER.get(m[1].frequency, 4), -m[0].score))
    return best[0].code


def production_series(root: str) -> Optional[str]:
    """Producción nacional de un producto (serie de referencia del catálogo)."""
    label = commodity_label(root)
    found: list = []
    for r in sr.rank(f"produccion {label}", limit=40):
        f = sr.get_index().features.get(r.code)
        if f and "produccion" in f.group_toks and root in f.name_toks and not f.departments:
            found.append(f)
    # Primero la serie nacional (Geografía PE); el «Total» de un cuadro por departamentos
    # (Geografía RE) solo si no hay otra.
    best = next((f for f in found if not f.regional), found[0] if found else None)
    return best.code if best else None


def reading_series(text: str, reading: str, frequency: Optional[str] = None) -> Optional[str]:
    """Serie de la lectura pedida de un producto del texto, o None."""
    found = detect_commodities(normalize_text(text))
    if len(found) != 1:
        return None
    if reading == "cotizacion":
        return quote_series(found[0], frequency)
    if reading == "produccion":
        return production_series(found[0])
    return None


def departmental_codes(query: str, *, departments: Optional[list[str]] = None,
                       max_regions: int = 6) -> list[str]:
    """Series «Producto - Departamento» del producto nombrado (una por departamento,
    mensual si existe), desde las familias regionales del catálogo."""
    root = regional_product(query)
    if not root:
        return []
    label = sr.regional_products().get(root, root)
    text = query if normalize_text(label) in normalize_text(query) else f"{query} {label}"
    return sorted(sr.regional_codes_for(
        f"produccion {text}", departments=departments or None, max_regions=max_regions
    ))
