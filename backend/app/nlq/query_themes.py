"""Resolvedor temático universal de consultas NLQ.

Complementa los indicadores macro canónicos con temas sectoriales y de
commodities (cotizaciones internacionales, producción minera, agricultura,
etc.). Cada pregunta distinta debe mapear a series distintas y relevantes,
no a un menú genérico repetido.

Se ejecuta antes del LLM para consultas claras y mejora los candidatos que
recibe el planificador cuando la consulta es más ambigua.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.nlq.query_planner import normalize_text

_STOP_WORDS = frozenset(
    """
    dashboard dame muestrame muestra grafico graficos evolucion historico tendencia
    ultimos ultimo ultima anos ano anio meses mes consulta analiza analisis
    del de la las el los en un una con por para y o e ni que como esta estan
    peru peruano peruana nacional nacion ultimos ultimas ver verme quiero
    """.split()
)

_COMMODITY_QUOTES: dict[str, tuple[str, str]] = {
    "cobre": ("PN01652XM", "Cotización internacional del cobre (LME)"),
    "oro": ("PN01654XM", "Cotización internacional del oro (LME)"),
    "zinc": ("PN01657XM", "Cotización internacional del zinc (LME)"),
    "plomo": ("PN01656XM", "Cotización internacional del plomo (LME)"),
    "estano": ("PN01653XM", "Cotización internacional del estaño (LME)"),
    "niquel": ("PN01658XM", "Cotización internacional del níquel (LME)"),
}

_COMMODITY_PRODUCTION: dict[str, tuple[str, str]] = {
    "cobre": ("PN01873AM", "Producción minera de cobre (miles de toneladas)"),
    "oro": ("PN01876AM", "Producción minera de oro (kilogramos)"),
}

_SECTOR_OVERVIEWS: dict[str, dict] = {
    "agricultura": {
        "label": "Sector agrícola",
        "aliases": ("agricultura", "agricola", "agropecuario", "sector agricola", "campo", "agro"),
        "codes": ("PN01714AM", "PN38740BM", "PN01713AM"),
        "labels": (
            "PBI agrícola (variación interanual)",
            "Exportaciones agrícolas (FOB, millones US$)",
            "PBI agropecuario (variación interanual)",
        ),
    },
    "mineria": {
        "label": "Sector minero",
        "aliases": ("mineria", "minero", "sector minero", "sector mineria"),
        "codes": ("PN01873AM", "PN01876AM", "PN38756BM"),
        "labels": (
            "Producción minera de cobre",
            "Producción minera de oro",
            "Exportaciones (estructura)",
        ),
    },
    "pesca": {
        "label": "Sector pesquero",
        "aliases": ("pesca", "pesquero", "sector pesquero", "pescador"),
        "codes": ("PN01716AM", "PN38757BM"),
        "labels": (
            "PBI pesca (variación interanual)",
            "Exportaciones pesqueras",
        ),
    },
    "construccion": {
        "label": "Sector construcción",
        "aliases": ("construccion", "constructor", "sector construccion", "edificacion"),
        "codes": ("PN01719AM",),
        "labels": ("PBI construcción (variación interanual)",),
    },
    "exportaciones": {
        "label": "Comercio exterior",
        "aliases": ("exportaciones", "exportacion", "comercio exterior", "balanza comercial"),
        "codes": ("PN38740BM", "PN38756BM", "PN39868FQ"),
        "labels": (
            "Exportaciones agrícolas (FOB)",
            "Exportaciones por grupo",
            "Balanza en cuenta corriente",
        ),
    },
}

_QUOTE_HINTS = (
    "cotizacion",
    "cotizaciones",
    "precio internacional",
    "precios internacionales",
    "precio del",
    "precio de",
    "cotiza",
    "lme",
    "lbma",
)

_PRODUCTION_HINTS = ("produccion", "produccion minera", "volumen", "toneladas", "extraccion")

_DASHBOARD_HINTS = (
    "dashboard",
    "graficos",
    "grafico",
    "paneles",
    "varios indicadores",
    "multiples",
    "conjunto de",
    "panorama del sector",
    "panorama sectorial",
    "panorama de las cotizaciones",
    "panorama de cotizaciones",
    "como esta el sector",
    "como va el sector",
    "evolucion del sector",
    "indicadores del sector",
    "indicadores de la",
    "ultimos 5 anos",
    "ultimos cinco anos",
    "ultimos 3 anos",
    "ultimos tres anos",
    "muestrame",
    "dame",
    "visualiza",
    "visualizar",
)


def _word_in(text: str, word: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text))


def _detect_commodities(q: str) -> list[str]:
    found: list[str] = []
    for name in _COMMODITY_QUOTES:
        if _word_in(q, name):
            found.append(name)
    return found


def _detect_sector(q: str) -> str | None:
    if "canon" in q or "regalia" in q:
        return None
    for key, cfg in _SECTOR_OVERVIEWS.items():
        if any(_word_in(q, alias) for alias in cfg["aliases"]):
            return key
    return None


def _wants_quotes(q: str) -> bool:
    return any(h in q for h in _QUOTE_HINTS)


def _wants_production(q: str) -> bool:
    return any(h in q for h in _PRODUCTION_HINTS)


def _wants_regional(q: str) -> bool:
    return any(
        h in q
        for h in (
            "region",
            "regiones",
            "regionez",
            "departamento",
            "departamentos",
            "por region",
            "por regiones",
            "regional",
        )
    )


def _wants_dashboard(q: str) -> bool:
    return any(h in q for h in _DASHBOARD_HINTS)


def _wants_comparison(q: str) -> bool:
    return any(
        k in q
        for k in (
            "comparar",
            "compara",
            "comparacion",
            " vs ",
            " versus ",
            "frente a",
            " contra ",
            " y el ",
            " y la ",
        )
    )


def extract_focus_terms(query: str) -> list[str]:
    """
    Términos útiles para buscar en catálogo, sin ruido de stop-words.
    Incluye commodities, sectores y bigrams temáticos.
    """
    q = normalize_text(query)
    terms: list[str] = []
    seen: set[str] = set()

    def add(term: str) -> None:
        term = term.strip()
        if term and term not in seen and term not in _STOP_WORDS:
            seen.add(term)
            terms.append(term)

    for name in _detect_commodities(q):
        add(name)
        if _wants_quotes(q):
            add(f"cotizacion {name}")
            add(f"{name} lme")
        elif _wants_production(q) or _wants_regional(q):
            add(f"produccion {name}")
            add(f"{name} departamento")

    sector = _detect_sector(q)
    if sector:
        cfg = _SECTOR_OVERVIEWS[sector]
        add(cfg["label"].lower())
        for alias in cfg["aliases"][:2]:
            add(alias)

    if _wants_quotes(q) and not _detect_commodities(q):
        add("cotizaciones internacionales")

    # Tokens sueltos con significado (>3 chars, no stop-word)
    for token in re.split(r"\W+", q):
        if len(token) >= 4 and token not in _STOP_WORDS:
            add(token)

    return terms[:10]


def has_clear_thematic_intent(query: str) -> bool:
    """True si la consulta tiene tema sectorial/commodity identificable."""
    q = normalize_text(query)
    commodities = _detect_commodities(q)
    sector = _detect_sector(q)
    if commodities and (_wants_quotes(q) or _wants_production(q) or _wants_dashboard(q) or _wants_comparison(q)):
        return True
    if sector and (_wants_dashboard(q) or "evolucion" in q or "indicadores" in q or len(q.split()) >= 5):
        return True
    if len(commodities) >= 2:
        return True
    return False


def thematic_candidates(query: str, limit: int = 8) -> list[dict]:
    """Candidatos temáticos para inyectar al prompt del LLM."""
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    plan = plan_thematic(query)
    out: list[dict] = []
    seen: set[str] = set()

    if plan:
        for code in plan.codes:
            meta = cat.get(code)
            if meta and code not in seen:
                seen.add(code)
                out.append(meta.to_api_dict())
        if out:
            return out[:limit]

    for term in extract_focus_terms(query):
        for meta in cat.search(query=term, limit=4):
            if meta.code not in seen and meta.frequency == "mensual":
                seen.add(meta.code)
                out.append(meta.to_api_dict())
            if len(out) >= limit:
                return out
    return out[:limit]


@dataclass
class ThematicPlan:
    codes: list[str]
    labels: list[str]
    analysis_type: str
    interpretation: str
    theme_key: str


def _resolve_codes(code_label_pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    out: list[tuple[str, str]] = []
    for code, label in code_label_pairs:
        if cat.get(code):
            out.append((code, label))
    return out


def plan_thematic(query: str) -> ThematicPlan | None:
    """
    Plan determinista por tema (commodities, sectores).
    Devuelve None si no hay intención temática clara.
    """
    q = normalize_text(query)
    try:
        from app.analysis.rag import query_wants_regional_mineral_overview

        if query_wants_regional_mineral_overview(query):
            return None
    except Exception:
        pass

    commodities = _detect_commodities(q)
    sector = _detect_sector(q)

    # --- Commodities: cotizaciones internacionales ---
    if commodities and (_wants_quotes(q) or (not _wants_production(q) and not _wants_regional(q))):
        pairs: list[tuple[str, str]] = []
        for name in commodities:
            code, label = _COMMODITY_QUOTES[name]
            pairs.append((code, label))
        resolved = _resolve_codes(pairs)
        if not resolved:
            return None

        codes = [c for c, _ in resolved]
        labels = [l for _, l in resolved]

        if len(codes) >= 2:
            if _wants_comparison(q) and not _wants_dashboard(q):
                atype = "comparison"
                interp = f"Comparación de cotizaciones internacionales: {', '.join(labels)}."
            else:
                atype = "overview"
                interp = (
                    f"Dashboard de cotizaciones internacionales ({', '.join(commodities)}). "
                    "Series LME publicadas por el BCRP."
                )
        else:
            atype = "evolution"
            interp = f"Evolución de {labels[0]} (serie mensual BCRP)."

        return ThematicPlan(
            codes=codes[:6],
            labels=labels[:6],
            analysis_type=atype,
            interpretation=interp,
            theme_key=f"quotes_{'_'.join(commodities[:3])}",
        )

    # --- Commodities: producción minera nacional ---
    if commodities and _wants_production(q):
        pairs = [_COMMODITY_PRODUCTION[n] for n in commodities if n in _COMMODITY_PRODUCTION]
        resolved = _resolve_codes(pairs)
        if resolved:
            codes = [c for c, _ in resolved]
            labels = [l for _, l in resolved]
            atype = "overview" if len(codes) >= 2 or _wants_dashboard(q) else "evolution"
            return ThematicPlan(
                codes=codes[:6],
                labels=labels[:6],
                analysis_type=atype,
                interpretation=f"Producción minera nacional: {', '.join(commodities)}.",
                theme_key=f"production_{'_'.join(commodities[:3])}",
            )

    # --- Dos o más commodities sin calificador → cotizaciones por defecto ---
    if len(commodities) >= 2:
        pairs = [_COMMODITY_QUOTES[n] for n in commodities if n in _COMMODITY_QUOTES]
        resolved = _resolve_codes(pairs)
        if len(resolved) >= 2:
            codes = [c for c, _ in resolved]
            labels = [l for _, l in resolved]
            atype = "overview" if _wants_dashboard(q) else "comparison"
            return ThematicPlan(
                codes=codes[:6],
                labels=labels[:6],
                analysis_type=atype,
                interpretation=f"Cotizaciones de {', '.join(commodities)} (LME, BCRP).",
                theme_key=f"quotes_{'_'.join(commodities[:3])}",
            )

    # --- Panorama sectorial (agricultura, minería, pesca, etc.) ---
    if sector:
        wants_sector_view = (
            _wants_dashboard(q)
            or "evolucion" in q
            or "indicadores" in q
            or "graficos" in q
            or "como esta" in q
            or "como va" in q
            or "panorama" in q
            or "situacion" in q
        )
        if wants_sector_view:
            cfg = _SECTOR_OVERVIEWS[sector]
            pairs = list(zip(cfg["codes"], cfg["labels"]))
            resolved = _resolve_codes(pairs)
            if len(resolved) >= 1:
                codes = [c for c, _ in resolved]
                labels = [l for _, l in resolved]
                atype = "overview" if len(codes) >= 2 or _wants_dashboard(q) else "evolution"
                return ThematicPlan(
                    codes=codes[:6],
                    labels=labels[:6],
                    analysis_type=atype,
                    interpretation=(
                        f"Indicadores del {cfg['label'].lower()}: "
                        + ", ".join(labels[:4])
                        + ("…" if len(labels) > 4 else ".")
                    ),
                    theme_key=f"sector_{sector}",
                )

    return None
