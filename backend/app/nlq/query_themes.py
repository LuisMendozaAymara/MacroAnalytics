"""Resolución temática (commodities y panoramas sectoriales) desde el catálogo.

Antes había tablas escritas a mano: cotización LME y producción de cada mineral con su
código y tres «panoramas sectoriales» con códigos fijos (uno de ellos mal etiquetado).
Ahora:

- los productos con lectura de precio y de producción salen del propio catálogo
  (``series_ranker.dual_reading_products``: nombres «Producto - …» en los grupos de
  cotizaciones y de producción);
- la serie de cada lectura la elige el ranker del catálogo;
- un panorama sectorial («¿cómo está el sector pesquero?») toma las mejores series del
  tema, una por grupo del catálogo, en lugar de una lista fija.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.catalog import series_ranker as sr
from app.nlq.query_planner import normalize_text

_QUOTE_HINTS = (
    "cotizacion", "cotizaciones", "precio internacional", "precios internacionales",
    "precio del", "precio de", "precios del", "precios de", "cotiza", "lme", "lbma",
)
_PRODUCTION_HINTS = (
    "produccion", "volumen", "toneladas", "extraccion", "producido", "produjo", "produjeron",
    "produce", "producen",
)
_REGIONAL_HINTS = ("region", "regiones", "regionez", "departamento", "departamentos", "regional")
# Pedidos de varios gráficos de un tema («panorama», «indicadores del sector»…).
# «sector» a secas no basta: «crédito al sector privado» es una serie concreta.
_SECTOR_VIEW_RE = re.compile(
    r"\b(panorama|indicadores|dashboard|graficos|paneles|conjunto de)\b"
    r"|\b(como (esta|va|anda|le fue a)|situacion( de)?|evolucion( de)?)\s+(el |la |del )?sector\b"
)
_COMPARISON_HINTS = (
    "comparar", "compara", "comparacion", " vs ", " versus ", "frente a", " contra ",
)


def _word_in(text: str, word: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text))


def detect_commodities(q: str) -> list[str]:
    """Productos con cotización y producción mencionados (raíces, en orden)."""
    products = sr.dual_reading_products()
    found: list[tuple[int, str]] = []
    for raw in re.findall(r"[a-z]+", q):
        root = sr.stem(raw)
        if root in products and root not in [f for _, f in found]:
            found.append((q.find(raw), root))
    return [r for _, r in sorted(found)]


def commodity_label(root: str) -> str:
    return sr.dual_reading_products().get(root, root).lower()


# Palabras de la lectura «precio» de un producto («precio diario del oro»).
_QUOTE_WORDS = frozenset({"precio", "cotizacion", "cotiza", "lme", "lbma", "internacional"})
# Palabras de la lectura «producción» («toneladas de cobre que produjo…»).
_PRODUCTION_WORDS = frozenset({
    "produccion", "volumen", "tonelada", "extraccion", "producido", "nacional", "minera",
    "minero", "mineria",
})


def _wants_quotes(q: str) -> bool:
    return any(h in q for h in _QUOTE_HINTS) or bool(
        {sr.stem(w) for w in re.findall(r"[a-z]+", q)} & {"precio", "cotizacion"}
    )


def _wants_production(q: str) -> bool:
    return any(h in q for h in _PRODUCTION_HINTS)


def _wants_regional(q: str) -> bool:
    return any(_word_in(q, h) for h in _REGIONAL_HINTS)


def _wants_sector_view(q: str) -> bool:
    return bool(_SECTOR_VIEW_RE.search(q))


def _wants_comparison(q: str) -> bool:
    return any(k in f" {q} " for k in _COMPARISON_HINTS)


def quote_series(root: str, frequency: str | None = None) -> str | None:
    """Cotización internacional de un producto (serie de referencia del catálogo).

    ``frequency``: frecuencia pedida en la consulta («precio diario del oro»); si el
    catálogo la tiene, manda sobre la preferencia por la mensual.
    """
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
    # Mensual primero (gráficos de varios años); dentro de cada frecuencia, el ranking.
    best = min(matches, key=lambda m: (sr._FREQ_ORDER.get(m[1].frequency, 4), -m[0].score))
    return best[0].code


def production_series(root: str) -> str | None:
    """Producción nacional de un producto (serie de referencia del catálogo)."""
    label = commodity_label(root)
    for r in sr.rank(f"produccion {label}", limit=15):
        f = sr.get_index().features.get(r.code)
        if f and "produccion" in f.group_toks and root in f.name_toks and not f.departments:
            return r.code
    return None


def commodity_series_for(text: str) -> str | None:
    """Serie de un producto cuando el texto pide explícitamente su cotización («el
    precio del cobre») o su producción nacional; None en otro caso. Sirve para resolver
    cada concepto de una consulta con varios («precio del cobre y tipo de cambio»)."""
    q = normalize_text(text)
    commodities = detect_commodities(q)
    if len(commodities) != 1:
        return None
    if _wants_quotes(q):
        return quote_series(commodities[0])
    if _wants_production(q) and not _wants_regional(q):
        return production_series(commodities[0])
    return None


def extract_focus_terms(query: str) -> list[str]:
    """Conceptos con contenido de la consulta (sin palabras genéricas ni fechas)."""
    return [g.text for g in sr.parse_query(query).groups][:10]


def has_clear_thematic_intent(query: str) -> bool:
    """True si la consulta pide un commodity con calificador o un panorama de un tema."""
    q = normalize_text(query)
    commodities = detect_commodities(q)
    if commodities and (
        _wants_quotes(q) or _wants_production(q) or _wants_sector_view(q) or _wants_comparison(q)
    ):
        return True
    if len(commodities) >= 2:
        return True
    return bool(_sector_focus(q))


def _sector_focus(q: str) -> str:
    """Tema de un pedido de panorama («sector pesquero» → «pesquero»), o ''."""
    if not _wants_sector_view(q):
        return ""
    text = re.sub(r"\b(sector(es)?|panorama|indicadores|dashboard|graficos|paneles|varios|"
                  r"conjunto|del|de|la|el|los|las)\b", " ", q)
    intent = sr.parse_query(text)
    return " ".join(g.text for g in intent.groups)


@dataclass
class ThematicPlan:
    codes: list[str]
    labels: list[str]
    analysis_type: str
    interpretation: str
    theme_key: str


def _label(code: str) -> str:
    from app.catalog.metadata_catalog import get_catalog

    meta = get_catalog().get(code)
    return meta.name_short if meta else code


def thematic_candidates(query: str, limit: int = 8) -> list[dict]:
    """Candidatos temáticos para el prompt del LLM."""
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    plan = plan_thematic(query)
    codes = plan.codes if plan else [r.code for r in sr.rank(query, limit=limit)]
    return [cat.get(c).to_api_dict() for c in codes[:limit] if cat.get(c)]


def plan_theme_overview(query: str) -> ThematicPlan | None:
    """Panorama de un tema general («¿qué pasa con el comercio exterior?», «resumen del
    sistema financiero»): las series de referencia de sus categorías del catálogo
    (``temas`` en ``data/nlq_vocabulario.json``; sin códigos)."""
    theme = sr.detect_theme(query)
    if theme is None:
        return None
    codes = sr.theme_series(theme)
    if len(codes) < 2:
        return None
    labels = [_label(c) for c in codes]
    return ThematicPlan(
        codes=codes[:6],
        labels=labels[:6],
        analysis_type="overview",
        interpretation=(
            f"Panorama de {theme.name} con sus indicadores de referencia del BCRP: "
            + ", ".join(labels[:6]) + "."
        ),
        theme_key=f"tema_{theme.name.replace(' ', '_')}",
    )


def _other_concepts(query: str, commodities: list[str]) -> list[str]:
    """Conceptos del catálogo de la consulta que no son los productos nombrados ni
    palabras de comparación («exportaciones» en «exportaciones de cobre»)."""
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


def plan_thematic(query: str) -> ThematicPlan | None:
    """Plan determinista por tema (commodities, panoramas sectoriales) o None."""
    q = normalize_text(query)
    try:
        from app.analysis.rag import query_wants_regional_mineral_overview

        if query_wants_regional_mineral_overview(query):
            return None
    except Exception:
        pass

    commodities = detect_commodities(q)
    frequency = sr.parse_query(query).frequency

    # --- Cotizaciones internacionales (por defecto si no se pide producción ni otro
    # indicador: «exportaciones de cobre» no es la cotización del cobre) ---
    by_default = (
        not _wants_production(q) and not _wants_regional(q)
        and not _other_concepts(query, commodities)
    )
    if commodities and (_wants_quotes(q) or by_default):
        codes = [c for c in (quote_series(r, frequency) for r in commodities) if c]
        if codes:
            names = [commodity_label(r) for r in commodities]
            if len(codes) >= 2:
                if _wants_comparison(q) and not _wants_sector_view(q):
                    atype = "comparison"
                    interp = f"Comparación de cotizaciones internacionales: {', '.join(names)}."
                else:
                    atype = "overview"
                    interp = f"Cotizaciones internacionales ({', '.join(names)}) publicadas por el BCRP."
            else:
                atype = "evolution"
                interp = f"Evolución de la cotización internacional del {names[0]} (BCRP)."
            return ThematicPlan(
                codes=codes[:6], labels=[_label(c) for c in codes[:6]], analysis_type=atype,
                interpretation=interp, theme_key=f"quotes_{'_'.join(commodities[:3])}",
            )

    # --- Producción nacional («volumen exportado de oro» no es producción) ---
    if commodities and _wants_production(q) and not _other_concepts(query, commodities):
        codes = [c for c in (production_series(r) for r in commodities) if c]
        if codes:
            names = [commodity_label(r) for r in commodities]
            atype = "overview" if len(codes) >= 2 or _wants_sector_view(q) else "evolution"
            return ThematicPlan(
                codes=codes[:6], labels=[_label(c) for c in codes[:6]], analysis_type=atype,
                interpretation=f"Producción nacional: {', '.join(names)}.",
                theme_key=f"production_{'_'.join(commodities[:3])}",
            )

    # --- Panorama de un tema: mejores series del tema, una por grupo del catálogo ---
    focus = _sector_focus(q)
    if focus:
        picks = sr.diversified(sr.rank(focus, limit=80), limit=4)
        if picks:
            codes = [p.code for p in picks]
            labels = [_label(c) for c in codes]
            return ThematicPlan(
                codes=codes,
                labels=labels,
                analysis_type="overview" if len(codes) >= 2 else "evolution",
                interpretation=(
                    f"Indicadores del catálogo BCRP sobre «{focus}»: "
                    + ", ".join(labels[:4]) + "."
                ),
                theme_key=f"sector_{focus.replace(' ', '_')}",
            )
    return None
