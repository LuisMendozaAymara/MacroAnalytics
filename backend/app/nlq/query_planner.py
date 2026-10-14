
from __future__ import annotations

import unicodedata
from app.catalog.metadata_catalog import get_catalog

_SECTOR_HINTS: dict[str, list[str]] = {
    "mineria": ["mineria", "minero", "minería", "minero"],
    "agricultura": ["agricultura", "agropecuario", "agro"],
    "construccion": ["construccion", "construcción", "edificación"],
    "pesca": ["pesca", "pesquero", "acuicultura"],
    "comercio": ["comercio", "ventas", "retail"],
    "turismo": ["turismo", "hotel", "restaurante"],
    "energia": ["energia", "energía", "electricidad", "petroleo", "petróleo", "gas"],
    "exportacion": ["exportacion", "exportación", "exportaciones"],
    "inflacion": ["inflacion", "inflación", "ipc", "precios"],
    "empleo": ["empleo", "desempleo", "tasa de desocupación", "ocupación"],
    "pib": ["pbi", "pib", "producto bruto", "actividad economica", "actividad económica"],
}

_PRESIDENTIAL_PERIODS: dict[str, tuple[str, str, str]] = {
    "humala": ("2011-07", "2016-07", "Ollanta Humala"),
    "ollanta": ("2011-07", "2016-07", "Ollanta Humala"),
    "kuczynski": ("2016-07", "2018-03", "Pedro Pablo Kuczynski"),
    "ppk": ("2016-07", "2018-03", "Pedro Pablo Kuczynski"),
    "vizcarra": ("2018-03", "2020-11", "Martín Vizcarra"),
    "sagasti": ("2020-11", "2021-07", "Francisco Sagasti"),
    "castillo": ("2021-07", "2022-12", "Pedro Castillo"),
    "boluarte": ("2022-12", "2026-07", "Dina Boluarte"),
    "garcia": ("2006-07", "2011-07", "Alan García"),
    "toledo": ("2001-07", "2006-07", "Alejandro Toledo"),
    "fujimori": ("1990-07", "2000-11", "Alberto Fujimori"),
}


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return text.lower().strip()


def detect_presidential_period(query: str) -> tuple[str, str, str] | None:
    q = normalize_text(query)
    for key, (start, end, label) in _PRESIDENTIAL_PERIODS.items():
        if key in q or normalize_text(label) in q:
            return start, end, label
    if "gobierno de" in q or "presidencia de" in q or "mandato de" in q:
        for key, (start, end, label) in _PRESIDENTIAL_PERIODS.items():
            if key in q:
                return start, end, label
    return None


def extract_sector_terms(query: str) -> list[str]:
    q = normalize_text(query)
    terms: list[str] = []
    for key, hints in _SECTOR_HINTS.items():
        if key in q or any(h in q for h in hints):
            terms.extend(hints[:3])
    return list(dict.fromkeys(terms))[:6]


def _matches_sector(query: str, meta) -> bool:
    q = normalize_text(query)
    blob = normalize_text(f"{meta.name} {meta.category} {meta.group} {meta.category_label}")
    if any(k in q for k in ("mineria", "minero")):
        return "miner" in blob
    if "agricultura" in q or "agro" in q:
        return "agric" in blob or "agro" in blob
    if "pesca" in q:
        return "pesc" in blob
    if "exportacion" in q or "export" in q:
        return "export" in blob
    return True


def gather_catalog_candidates(query: str, limit: int = 30) -> list[dict]:
    """Reúne candidatos del catálogo usando búsquedas temáticas priorizadas."""
    cat = get_catalog()
    seen: set[str] = set()
    results: list = []
    sector_terms = extract_sector_terms(query)
    q_norm = normalize_text(query)

    # Candidatos prioritarios: canónicos → temáticos → geográficos.
    geo_prepend: list[dict] = []
    try:
        from app.nlq.indicators import canonical_candidates
        for c in canonical_candidates(query, limit=4):
            if c["code"] not in seen:
                seen.add(c["code"])
                geo_prepend.append(c)
    except Exception:
        pass
    try:
        from app.nlq.query_themes import thematic_candidates
        for c in thematic_candidates(query, limit=8):
            if c["code"] not in seen:
                seen.add(c["code"])
                geo_prepend.append(c)
    except Exception:
        pass
    try:
        from app.nlq.geography import geographic_candidates
        for c in geographic_candidates(query, limit=10):
            if c["code"] not in seen:
                seen.add(c["code"])
                geo_prepend.append(c)
    except Exception:
        pass

    def add_from_search(q: str, n: int) -> None:
        for meta in cat.search(query=q, limit=n):
            if meta.code not in seen:
                seen.add(meta.code)
                results.append(meta)

    # Términos focalizados (commodities, sectores) — evita buscar la frase completa.
    try:
        from app.nlq.query_themes import extract_focus_terms
        focus_terms = extract_focus_terms(query)
    except Exception:
        focus_terms = []

    for term in focus_terms:
        add_from_search(term, 8)

    for term in sector_terms:
        add_from_search(term, 12)

    for sector_key, hints in _SECTOR_HINTS.items():
        if sector_key in q_norm or any(h in q_norm for h in hints):
            add_from_search(hints[0], 15)

    # Solo buscar frase completa si no hay candidatos temáticos suficientes.
    if len(results) < 4 and not focus_terms:
        add_from_search(query, 10)

    if sector_terms:
        filtered = [m for m in results if _matches_sector(query, m)]
        if len(filtered) >= 2:
            results = filtered

    monthly = [m for m in results if m.frequency == "mensual"]
    if len(monthly) >= 3:
        results = monthly + [m for m in results if m.frequency != "mensual"]

    if len(results) < 8 and not focus_terms:
        for featured in cat.list_featured():
            if featured.code not in seen:
                seen.add(featured.code)
                results.append(featured)

    combined = geo_prepend + [m.to_api_dict() for m in results]
    return combined[:limit]


def merge_candidate_lists(*lists: list[dict], limit: int = 30) -> list[dict]:
    """Fusiona listas de candidatos sin duplicar por código (prioriza el primero)."""
    out: list[dict] = []
    seen: set[str] = set()
    for lst in lists:
        for c in lst:
            code = str(c.get("code", "")).strip().upper()
            if not code or code in seen:
                continue
            seen.add(code)
            out.append(c)
            if len(out) >= limit:
                return out
    return out


async def gather_catalog_candidates_enriched(query: str, limit: int = 30) -> list[dict]:
    """
    Candidatos del catálogo enriquecidos con búsqueda semántica RAG (series indexadas).
    El RAG se antepone porque suele ser más preciso en consultas ambiguas o largas.
    """
    return await gather_planner_candidates(query, limit=limit)


def _gather_catalog_text_only(query: str, limit: int = 30) -> list[dict]:
    """Búsqueda textual en catálogo sin inyectar constantes temáticas/canónicas."""
    cat = get_catalog()
    seen: set[str] = set()
    results: list = []
    sector_terms = extract_sector_terms(query)
    q_norm = normalize_text(query)

    def add_from_search(q: str, n: int) -> None:
        for meta in cat.search(query=q, limit=n):
            if meta.code not in seen:
                seen.add(meta.code)
                results.append(meta)

    for term in sector_terms:
        add_from_search(term, 12)

    for sector_key, hints in _SECTOR_HINTS.items():
        if sector_key in q_norm or any(h in q_norm for h in hints):
            add_from_search(hints[0], 15)

    if len(results) < 6:
        add_from_search(query, 12)

    if sector_terms:
        filtered = [m for m in results if _matches_sector(query, m)]
        if len(filtered) >= 2:
            results = filtered

    monthly = [m for m in results if m.frequency == "mensual"]
    if len(monthly) >= 3:
        results = monthly + [m for m in results if m.frequency != "mensual"]

    return [m.to_api_dict() for m in results[:limit]]


async def gather_planner_candidates(query: str, limit: int = 35) -> list[dict]:
    """
    Candidatos para el planificador GPT: RAG semántico primero, búsqueda textual de respaldo.
    La búsqueda usa la consulta con los typos de vocabulario económico corregidos.
    """
    from app.nlq.typos import correct_query_typos

    query = correct_query_typos(query)
    regional_first: list[dict] = []
    try:
        from app.analysis.rag import (
            find_departmental_production_codes,
            query_wants_regional_mineral_overview,
        )
        from app.catalog.series_catalog import validate_codes

        if query_wants_regional_mineral_overview(query):
            codes, _ = validate_codes(find_departmental_production_codes(query))
            cat = get_catalog()
            for code in codes:
                meta = cat.get(code)
                if meta:
                    regional_first.append(meta.to_api_dict())
    except Exception:
        pass

    rag_hits: list[dict] = []
    try:
        from app.analysis.rag import is_rag_available, series_candidates_for_query

        if is_rag_available():
            rag_hits = await series_candidates_for_query(
                query, k=min(22, limit), max_distance=0.72
            )
    except Exception as exc:
        print(f"[RAG] Candidatos planificador no disponibles ({type(exc).__name__}): {exc}")

    # Series de referencia de los indicadores canónicos nombrados («dólar» → tipo de cambio
    # interbancario). Sin ellas, «¿A cuánto estuvo el dólar en 2024?» solo ofrecía al LLM
    # cotizaciones históricas (1950–1957) y este terminaba declarando la consulta ajena.
    canonical: list[dict] = []
    try:
        from app.nlq.indicators import canonical_candidates

        canonical = canonical_candidates(query, limit=4)
    except Exception:
        pass

    base = _gather_catalog_text_only(query, limit=limit)
    merged = merge_candidate_lists(rag_hits, canonical, base, limit=limit)
    if regional_first:
        return merge_candidate_lists(regional_first, merged, limit=limit)
    return merged


def format_rag_hint(candidates: list[dict]) -> str:
    """Bloque opcional para el prompt del LLM con series sugeridas por RAG."""
    rag_rows = [c for c in candidates if c.get("rag_distance") is not None or c.get("rag_score")]
    if not rag_rows:
        return ""
    rag_rows.sort(
        key=lambda c: float(c.get("rag_score") or (1.0 - float(c.get("rag_distance", 1.0)))),
        reverse=True,
    )
    lines = ["Series sugeridas por búsqueda semántica (RAG), por relevancia:"]
    for c in rag_rows[:12]:
        dist = c.get("rag_distance")
        score = c.get("rag_score")
        name = c.get("name_short") or c.get("name", "")
        if score is not None:
            lines.append(f"- {c['code']}|{name}|score≈{float(score):.2f}")
        elif dist is not None:
            lines.append(f"- {c['code']}|{name}|similitud≈{1 - float(dist):.2f}")
        else:
            lines.append(f"- {c['code']}|{name}")
    return "\n".join(lines) + "\n\n"


# Preguntas muy amplias sobre la economía en conjunto → panorama multi-indicador
_OVERVIEW_PATTERNS = (
    "como esta la economia",
    "como va la economia",
    "como anda la economia",
    "como esta la economia peruana",
    "como esta la economia del peru",
    "estado de la economia",
    "situacion economica",
    "situacion de la economia",
    "panorama economico",
    "panorama de la economia",
    "panorama macro",
    "panorama macroeconomico",
    "salud de la economia",
    "resumen economico",
    "vision general de la economia",
    "como esta el peru economicamente",
    "como va el peru",
    "indicadores economicos del peru",
    "como esta la macroeconomia",
)

# Temas del panorama: (etiqueta, código preferido, términos de respaldo para búsqueda)
# Selección de indicadores macro clave y actualizados (frecuencia mensual).
_OVERVIEW_THEMES: list[tuple[str, str, list[str]]] = [
    # Inflación a 12 meses: la cifra de referencia de la meta del BCRP (no la mensual).
    ("Inflación (12 meses)", "PN01273PM", ["inflacion 12 meses", "ipc variacion", "precios"]),
    ("Actividad económica (PBI)", "PN01728AM", ["producto bruto interno", "pbi", "actividad economica"]),
    ("Tipo de cambio", "PN01207PM", ["tipo de cambio interbancario", "tipo de cambio"]),
    ("Tasa de referencia", "PD04722MM", ["tasa de referencia", "tasa de interes de referencia"]),
    ("Empleo (tasa de desempleo)", "PN38063GM", ["tasa de desempleo", "desempleo"]),
    ("Expectativas", "PD39793AM", ["expectativas"]),
]


def is_overview_query(query: str) -> bool:
    """True si la pregunta es un panorama general de la economía (no un indicador concreto)."""
    q = normalize_text(query)
    try:
        from app.nlq.query_themes import has_clear_thematic_intent
        if has_clear_thematic_intent(query):
            return False
    except Exception:
        pass
    return any(p in q for p in _OVERVIEW_PATTERNS)


def resolve_overview_series(max_series: int = 6) -> list[str]:
    """Devuelve códigos válidos de indicadores clave para armar el panorama macro."""
    cat = get_catalog()
    codes: list[str] = []
    seen: set[str] = set()

    for _label, preferred, hints in _OVERVIEW_THEMES:
        chosen: str | None = None
        if cat.get(preferred):
            chosen = preferred
        else:
            for hint in hints:
                matches = [m for m in cat.search(query=hint, limit=6) if m.frequency == "mensual"]
                if matches:
                    chosen = matches[0].code
                    break
        if chosen and chosen not in seen:
            seen.add(chosen)
            codes.append(chosen)
        if len(codes) >= max_series:
            break

    return codes


def is_complex_query(query: str) -> bool:
    q = normalize_text(query)
    try:
        from app.nlq.query_themes import has_clear_thematic_intent
        if has_clear_thematic_intent(query):
            return False
    except Exception:
        pass
    try:
        from app.nlq.indicators import plan as canonical_plan
        if canonical_plan(query) is not None:
            return False
    except Exception:
        pass
    if len(q.split()) >= 8:
        return True
    if detect_presidential_period(query):
        return True
    complex_patterns = (
        "como le fue",
        "como estuvo",
        "desempeno",
        "desempeño",
        "que paso",
        "qué pasó",
        "evolucion del sector",
        "situacion del",
        "situación del",
        " durante ",
        "gobierno de",
        "mandato",
    )
    return any(p in q for p in complex_patterns)


def format_candidates_for_prompt(candidates: list[dict]) -> str:
    lines = ["CODIGO|nombre|categoría|unidad|frecuencia|desde|hasta"]
    for c in candidates:
        lines.append(
            f"{c['code']}|{c.get('name_short') or c.get('name', '')}|"
            f"{c.get('category_label') or c.get('category', '')}|"
            f"{c.get('unit', '')}|{c.get('frequency', '')}|"
            f"{c.get('date_start', '')}|{c.get('date_end', '')}"
        )
    return "\n".join(lines)
