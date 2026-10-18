"""Utilidades de la consulta compartidas por las etapas del planificador.

Ya no hay aquí candidatas armadas a mano para un prompt ni periodos presidenciales: las
candidatas salen de la recuperación por concepto (``app.nlq.retrieval_plan``) y los
periodos que dependen de una entidad los resuelve la API (``app.nlq.temporal``).
"""
from __future__ import annotations

from app.nlq.temporal import normalize_text

__all__ = ["normalize_text", "is_overview_query", "resolve_overview_series"]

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
        from app.nlq.commodities import detect_commodities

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
