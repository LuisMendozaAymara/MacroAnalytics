"""Perfil analítico del indicador para elegir visualizaciones adecuadas."""
from __future__ import annotations

import unicodedata

from app.catalog.metadata_catalog import SeriesMeta


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return text.lower().strip()


def detect_indicator_profile(meta: SeriesMeta) -> str:
    """
    Clasifica el indicador para priorizar tipos de gráfico.

    rate      — variaciones en % (IPC, PBI sectorial var%)
    index     — índices de precios/niveles base
    exchange  — tipo de cambio, paridades
    policy    — tasas de referencia, interbancaria
    volume    — producción, toneladas, volúmenes físicos
    price     — cotizaciones LME, commodities
    structural— PBI por componente, composición sectorial
    employment— empleo, desocupación
    """
    blob = _norm(
        f"{meta.name} {meta.name_short} {meta.group} {meta.category_label} {meta.unit}"
    )

    if meta.value_kind in ("monthly_pct", "annual_pct", "cumulative_pct"):
        return "rate"

    if any(k in blob for k in ("tipo de cambio", "paridad", "cambio nominal", "sunat")):
        return "exchange"
    if any(k in blob for k in ("tasa de interes", "tasa interbancaria", "tasa referencia", "tasa activa", "tasa pasiva")):
        return "policy"
    if any(k in blob for k in ("cotizacion", "lme", "lbma", "precio internacional")):
        return "price"
    if any(k in blob for k in ("produccion", "tonelada", "kilogramo", "volumen", "extraccion")):
        return "volume"
    if any(k in blob for k in ("desocupacion", "empleo", "ocupacion", "poblacion economicamente")):
        return "employment"
    if any(k in blob for k in ("pbi", "producto bruto", "estructura", "composicion", "demanda interna")):
        return "structural"
    if "indice" in blob or meta.unit.strip().lower() in ("indice", "índice"):
        return "index"

    return "default"
