"""Perfil analítico del indicador para elegir visualizaciones, desde los metadatos.

Antes se decidía con una cadena de palabras clave sobre el NOMBRE de la serie («tipo de
cambio», «lme», «tonelada»…; «sunat» llegaba a clasificarse como tipo de cambio). Ahora
se usa lo que el catálogo dice de la serie, en este orden:

1. ``value_kind`` (variación porcentual → ``rate``);
2. la UNIDAD, leída de los paréntesis del nombre/grupo del CSV (la columna «Unidad de
   medida» viene vacía): moneda por moneda → ``exchange``; moneda por unidad física →
   ``price``; unidad física → ``volume``; índice base → ``index``; porcentaje o pbs →
   tasa (``policy``) o empleo (``employment``) según la categoría;
3. la CATEGORÍA del catálogo cuando la unidad no basta (p. ej. «Tasas de interés»).

Perfiles: rate · index · exchange · policy · volume · price · structural · employment ·
default (ver ``_PROFILE_BONUS`` en chart_selector).
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from app.catalog.metadata_catalog import SeriesMeta

_PCT_KINDS = ("monthly_pct", "annual_pct", "cumulative_pct")
_CURRENCY = r"(?:s/\.?|us\$|¢\s*us\$|cus\$|ctvs\.?|um|euros?|soles|dolares)"
_PHYSICAL = (
    r"(?:libras?|onzas?(?: troy)?|toneladas?|tm|kg|kilos?|kilogramos?|barril(?:es)?|galon(?:es)?|"
    r"quintal(?:es)?|bolsas?)"
)
_EXCHANGE_RE = re.compile(rf"{_CURRENCY}\s*(?:/|por)\s*(?:us\$|canasta|unidad monetaria|{_CURRENCY})")
_PRICE_RE = re.compile(rf"{_CURRENCY}\s*(?:/|por)\s*{_PHYSICAL}")
_VOLUME_RE = re.compile(
    r"\b(?:tm\.?f?|toneladas|kilogramos|grs\.?f?|kg\.?f?|gwh|mwh|barriles|miles de barriles|"
    r"miles de unidades|unidades recuperables|numero|n°|m3|metros cubicos|miles de personas)\b"
)
_INDEX_RE = re.compile(r"\bindices?\b|=\s*100|\bbase\s*(19|20)\d\d")
_PCT_LEVEL_RE = re.compile(r"%|porcentaje|\bpbs\b|puntos basicos")
_MONEY_RE = re.compile(r"millones|miles de millones|mill\.|valores fob|s/|us\$")
_PAREN_RE = re.compile(r"\(([^)]*)\)")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return text.lower().strip()


def _unit_text(meta: SeriesMeta) -> str:
    """Unidad declarada (columna) + paréntesis del nombre y del grupo del catálogo."""
    parts = [meta.unit or ""]
    for text in (meta.name_short, meta.name, meta.group):
        parts.extend(_PAREN_RE.findall(text or ""))
    return _norm(" ".join(parts))


@lru_cache(maxsize=1)
def _category_words() -> dict[str, str]:
    """Raíz de la categoría del catálogo → perfil, para cuando la unidad no basta."""
    from app.catalog.series_ranker import stem

    words = {
        "interes": "policy",
        "cambio": "exchange",
        "cotizaciones": "price",
        "empleo": "employment",
        "remuneraciones": "employment",
        "produccion": "volume",
        "pbi": "structural",
    }
    return {stem(w): profile for w, profile in words.items()}


def _profile_from_category(meta: SeriesMeta) -> str | None:
    from app.catalog.series_ranker import token_set

    toks = token_set(meta.category_label or "")
    for word, profile in _category_words().items():
        if word in toks:
            return profile
    return None


def detect_indicator_profile(meta: SeriesMeta) -> str:
    """Clasifica el indicador para priorizar tipos de gráfico (ver docstring del módulo)."""
    if meta.value_kind in _PCT_KINDS:
        return "rate"
    unit = _unit_text(meta)
    if _EXCHANGE_RE.search(unit):
        return "exchange"
    if _PRICE_RE.search(unit):
        return "price"
    if _VOLUME_RE.search(unit):
        return "volume"
    if _INDEX_RE.search(unit) or _norm(meta.unit) == "indice":
        return "index"
    by_category = _profile_from_category(meta)
    if _PCT_LEVEL_RE.search(unit):
        return "employment" if by_category == "employment" else "policy"
    if by_category:
        return by_category
    if _MONEY_RE.search(unit):
        return "structural"
    return "default"
