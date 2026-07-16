"""Análisis de palabras clave y agregaciones del catálogo BCRP (CSV de metadatos)."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any

from app.catalog.metadata_catalog import SeriesMeta, get_catalog

_STOPWORDS = frozenset({
    "de", "la", "el", "en", "y", "a", "los", "las", "del", "por", "para", "con",
    "que", "como", "ultimos", "ultimo", "anos", "ano", "mes", "meses", "peru",
    "serie", "series", "datos", "valor", "valores", "total", "tipo", "tipos",
    "indice", "indices", "promedio", "nivel", "niveles", "variacion", "variaciones",
    "mensual", "anual", "trimestral", "diaria", "semestral", "desestacionalizada",
    "desestacionalizado", "acumulado", "acumulada", "respecto", "mismo", "periodo",
    "anterior", "base", "sin", "mas", "menos", "sobre", "entre", "desde", "hasta",
    "otros", "otras", "general", "nacional", "region", "regional", "sector",
    "sectores", "componente", "componentes", "sub", "grupo", "grupos", "categoria",
    "usd", "us", "soles", "sol", "millones", "miles", "unidades", "porcentaje",
    "precio", "precios", "tasa", "tasas", "numero", "cantidad", "importe",
})

_FREQ_ORDER = ("mensual", "trimestral", "semestral", "anual", "diaria", "desconocida")


def _normalize_token(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return text.lower().strip()


def _tokenize(text: str) -> list[str]:
    if not text:
        return []
    norm = _normalize_token(text)
    tokens = re.findall(r"[a-z0-9]{3,}", norm)
    return [t for t in tokens if t not in _STOPWORDS and not t.isdigit()]


def _collect_text_tokens(meta: SeriesMeta) -> list[str]:
    parts = [meta.name_short, meta.group, meta.category_label]
    tokens: list[str] = []
    for part in parts:
        tokens.extend(_tokenize(part))
    return tokens


def analyze_metadata_catalog() -> dict[str, Any]:
    """Resume el inventario del CSV y extrae palabras clave para visualización."""
    cat = get_catalog()
    series = list(cat._by_code.values())  # noqa: SLF001

    keyword_counter: Counter[str] = Counter()
    by_category: Counter[str] = Counter()
    by_frequency: Counter[str] = Counter()
    by_unit: Counter[str] = Counter()
    by_group: Counter[str] = Counter()

    for meta in series:
        by_category[meta.category_label or "Sin categoría"] += 1
        by_frequency[meta.frequency or "desconocida"] += 1
        unit = (meta.unit or "—").strip() or "—"
        by_unit[unit] += 1
        group = (meta.group or "Sin grupo").strip() or "Sin grupo"
        by_group[group] += 1

        for token in _collect_text_tokens(meta):
            keyword_counter[token] += 1

    keywords = [
        {"term": term, "count": count}
        for term, count in keyword_counter.most_common(120)
    ]

    term_bubbles = {
        "id": "terminos",
        "children": [
            {"id": term, "value": count}
            for term, count in keyword_counter.most_common(55)
            if count >= 2
        ],
    }

    return {
        "ok": True,
        "source": cat.source_label,
        "summary": {
            "total_series": len(series),
            "categories": len(by_category),
            "groups": len(by_group),
            "distinct_keywords": len(keyword_counter),
            "columns_detected": list(cat.columns.keys()),
        },
        "distributions": {
            "categories": [
                {"label": label, "count": count}
                for label, count in by_category.most_common(15)
            ],
            "frequencies": [
                {"label": f, "count": by_frequency.get(f, 0)}
                for f in _FREQ_ORDER
                if by_frequency.get(f, 0) > 0
            ],
            "units": [
                {"label": label, "count": count}
                for label, count in by_unit.most_common(10)
            ],
        },
        "keywords": keywords[:80],
        "term_bubbles": term_bubbles,
    }
