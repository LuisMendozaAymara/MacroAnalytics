"""Candidatas del catálogo para el planificador y utilidades de la consulta.

Las candidatas salen del ranker del catálogo (``app.catalog.series_ranker``) y de la
recuperación híbrida del RAG; ya no hay listas de sectores, códigos de panorama ni
series «destacadas» de relleno escritas en el código. Los periodos presidenciales se
leen de ``data/gobiernos_peru.json`` (el gobierno en curso queda abierto hasta hoy).
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from functools import lru_cache

from app.catalog.metadata_catalog import get_catalog
from app.paths import DATA_DIR

GOBIERNOS_PATH = DATA_DIR / "gobiernos_peru.json"


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return text.lower().strip()


# ---------------------------------------------------------------------------
# Periodos presidenciales (datos)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _governments() -> tuple[tuple[tuple[str, ...], str, str | None, str], ...]:
    """(claves normalizadas, desde, hasta|None, nombre) en orden cronológico."""
    try:
        raw = json.loads(GOBIERNOS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    out = []
    for g in raw.get("gobiernos") or []:
        keys = tuple(normalize_text(k) for k in g.get("claves") or [])
        keys += (normalize_text(g.get("nombre", "")),)
        out.append((keys, g["desde"], g.get("hasta"), g.get("nombre", "")))
    return tuple(out)


def _current_month() -> str:
    t = date.today()
    return f"{t.year}-{t.month:02d}"


def presidential_periods() -> list[tuple[str, str, str]]:
    """[(desde, hasta, nombre)], con el gobierno en curso abierto hasta el mes actual."""
    return [(start, end or _current_month(), name) for _k, start, end, name in _governments()]


def detect_presidential_period(query: str) -> tuple[str, str, str] | None:
    q = normalize_text(query)
    for keys, start, end, label in _governments():
        if any(k and re.search(rf"\b{re.escape(k)}\b", q) for k in keys):
            return start, end or _current_month(), label
    return None


def presidential_periods_for_prompt() -> str:
    """Líneas para el prompt del LLM (misma fuente que el parser por reglas)."""
    lines = []
    for start, end, name in presidential_periods():
        open_end = any(n == name and e is None for _k, _s, e, n in _governments())
        lines.append(f"- {name}: {start} a {'hoy (' + end + ')' if open_end else end}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Conceptos de la consulta
# ---------------------------------------------------------------------------


def extract_sector_terms(query: str) -> list[str]:
    """Conceptos con contenido de la consulta (para explicar al usuario el tema)."""
    from app.catalog.series_ranker import parse_query

    return [g.text for g in parse_query(query).groups][:6]


def _ranked_metas(query: str, limit: int) -> list:
    from app.catalog.series_ranker import rank

    cat = get_catalog()
    out = []
    for r in rank(query, limit=limit):
        meta = cat.get(r.code)
        if meta:
            out.append(meta)
    return out


def gather_catalog_candidates(query: str, limit: int = 30) -> list[dict]:
    """Candidatas del catálogo: lecturas dominantes, series regionales y ranking general."""
    seen: set[str] = set()
    prepend: list[dict] = []
    for source in (_canonical, _geographic):
        try:
            for c in source(query):
                if c["code"] not in seen:
                    seen.add(c["code"])
                    prepend.append(c)
        except Exception:
            pass
    rest = [m.to_api_dict() for m in _ranked_metas(query, limit) if m.code not in seen]
    return (prepend + rest)[:limit]


def _canonical(query: str) -> list[dict]:
    from app.nlq.indicators import canonical_candidates

    return canonical_candidates(query, limit=4)


def _geographic(query: str) -> list[dict]:
    from app.nlq.geography import geographic_candidates

    return geographic_candidates(query, limit=10)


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
    """Candidatas del catálogo enriquecidas con la recuperación híbrida (RAG)."""
    return await gather_planner_candidates(query, limit=limit)


def _gather_catalog_text_only(query: str, limit: int = 30) -> list[dict]:
    """Ranking del catálogo (léxico por campos + metadatos), sin tablas temáticas."""
    return [m.to_api_dict() for m in _ranked_metas(query, limit)]


async def gather_planner_candidates(query: str, limit: int = 35) -> list[dict]:
    """
    Candidatas para el planificador LLM: recuperación híbrida (BM25 + denso si hay
    OpenAI), series de referencia con lectura dominante y ranking del catálogo.
    La búsqueda usa la consulta con los typos de vocabulario económico corregidos.
    """
    from app.nlq.typos import correct_query_typos

    query = correct_query_typos(query)
    regional_first: list[dict] = []
    try:
        from app.analysis.rag import find_departmental_production_codes, query_wants_regional_mineral_overview
        from app.catalog.series_catalog import validate_codes

        if query_wants_regional_mineral_overview(query):
            codes, _ = validate_codes(find_departmental_production_codes(query))
            cat = get_catalog()
            regional_first = [cat.get(c).to_api_dict() for c in codes if cat.get(c)]
    except Exception:
        pass

    rag_hits: list[dict] = []
    try:
        from app.analysis.rag import is_series_retrieval_available, series_candidates_for_query

        if is_series_retrieval_available():
            rag_hits = await series_candidates_for_query(
                query, k=min(22, limit), max_distance=0.72
            )
    except Exception as exc:
        print(f"[RAG] Candidatos planificador no disponibles ({type(exc).__name__}): {exc}")

    # Series de referencia de los conceptos con lectura dominante («dólar» → tipo de
    # cambio). Sin ellas, «¿A cuánto estuvo el dólar en 2024?» solo ofrecía al LLM
    # cotizaciones históricas (1950–1957) y este terminaba declarando la consulta ajena.
    canonical: list[dict] = []
    try:
        canonical = _canonical(query)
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


# Preguntas muy amplias sobre la economía en conjunto → panorama multi-indicador.
# (Patrones lingüísticos de la pregunta; los indicadores del panorama salen del
# catálogo según los temas de ``panorama`` en data/nlq_vocabulario.json.)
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


def is_overview_query(query: str) -> bool:
    """True si la pregunta es un panorama general de la economía (no un indicador concreto)."""
    q = normalize_text(query)
    if not any(p in q for p in _OVERVIEW_PATTERNS):
        return False
    try:
        from app.nlq.query_themes import detect_commodities

        # «¿cómo está la economía del cobre?» es un tema concreto, no el panorama.
        if detect_commodities(q):
            return False
    except Exception:
        pass
    return True


def resolve_overview_series(max_series: int = 6) -> list[str]:
    """Serie de referencia de cada tema del panorama (resuelta desde el catálogo)."""
    from app.catalog.series_ranker import panorama_series

    return panorama_series(limit=max_series)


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
        "que paso",
        "evolucion del sector",
        "situacion del",
        " durante ",
        "gobierno de",
        "mandato",
    )
    return any(p in q for p in complex_patterns)


def format_candidates_for_prompt(candidates: list[dict]) -> str:
    lines = ["CODIGO|nombre|categoría|unidad|frecuencia|desde|hasta|geo"]
    for c in candidates:
        lines.append(
            f"{c['code']}|{c.get('name_short') or c.get('name', '')}|"
            f"{c.get('category_label') or c.get('category', '')}|"
            f"{c.get('unit', '')}|{c.get('frequency', '')}|"
            f"{c.get('date_start', '')}|{c.get('date_end', '')}|{c.get('geography', '')}"
        )
    return "\n".join(lines)
