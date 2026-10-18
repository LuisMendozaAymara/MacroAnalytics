"""Política de aclaración: ¿preguntar al usuario o ejecutar directamente?

Antes, toda aclaración se auto-ejecutaba (se graficaban todas las opciones a la vez),
de modo que una consulta genuinamente ambigua como «tasas de interés» nunca recibía
una pregunta. Ahora se devuelve la aclaración al usuario solo si se cumplen DOS
condiciones:

1. El planificador LLM la pide explícitamente (``action="clarify"`` con ≥ 2 opciones).
2. La consulta es un término genérico breve, sin calificadores que ya la desambigüen:
   sin año ni periodo relativo, sin comparación, sin departamento y sin un indicador
   canónico con lectura dominante (p. ej. «dólar» → tipo de cambio).

En cualquier otro caso se mantiene la ejecución directa (no se penalizan las
consultas canónicas).

Recalibración con el golden set v1 completo (todo desarrollo,
``evaluation/calibrar_planificador.py``):
- Lectura dominante → responder, sin preguntar: panorama general («¿Cómo está la
  economía?») y términos canónicos sueltos («reservas» → reservas internacionales
  netas, «dólar» → tipo de cambio). Se resuelven antes del LLM.
- Sin lectura dominante → preguntar de forma determinista: un mineral suelto
  («cobre»: cotización internacional vs. producción) y un indicador que el BCRP no
  publica por departamento («Inflación en Arequipa»: solo existe el IPC de Lima).

Calibración (tesis): ``MAX_CONTENT_WORDS`` y los calificadores se fijaron SOLO con
las instancias ``split="dev"`` del golden set (``evaluation/calibrar_dominio.py``):
de las 18 consultas dev en dominio solo pasan el filtro 2 las dos ambiguas
(«tasas de interés», «¿Cómo vamos con los precios?») y una conceptual corta; ninguna
canónica, regional, de comparación ni con typo. La decisión final queda en el LLM.
"""
from __future__ import annotations

import re

from app.nlq.query_planner import normalize_text

# Máximo de palabras con contenido para considerar la consulta un «término genérico».
MAX_CONTENT_WORDS = 4

_STOPWORDS = frozenset(
    """
    a al como con cual cuales cuanto cuantos de del el en es esta estan esto la las lo los
    me mi mis muestrame dame ver para por que quiero se sobre su sus un una uno unos vamos
    va van y o hay peru peruano peruana del nos
    """.split()
)
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
_PERIOD_HINTS = (
    "ultimo", "ultimos", "ultima", "ultimas", "hoy", "actual", "mes", "meses", "ano",
    "anos", "trimestre", "semana", "desde", "hasta", "entre", "durante", "pandemia", "covid",
)


def content_words(query: str) -> list[str]:
    q = normalize_text(query)
    return [t for t in re.findall(r"[a-z0-9]+", q) if t not in _STOPWORDS]


def is_short_unqualified_query(query: str) -> bool:
    """Término breve sin año, periodo, comparación ni departamento."""
    q = normalize_text(query)
    words = content_words(query)
    if not words or len(words) > MAX_CONTENT_WORDS:
        return False
    if _YEAR_RE.search(q) or any(w in _PERIOD_HINTS for w in words):
        return False

    from app.nlq.comparison_resolver import wants_comparison
    from app.nlq.geography import detect_departments

    if wants_comparison(query):
        return False
    if detect_departments(query):
        return False
    return True


def is_generic_short_query(query: str) -> bool:
    """True si la consulta es un término breve sin calificadores que la desambigüen."""
    if not is_short_unqualified_query(query):
        return False

    from app.nlq.indicators import detect_indicators
    from app.nlq.query_planner import is_overview_query

    # Indicador canónico con lectura dominante («dólar», «inflación», «reservas»…).
    if detect_indicators(query):
        return False
    # Panorama general («¿Cómo está la economía?»): la lectura dominante es el panorama.
    if is_overview_query(query):
        return False
    return True


_COMMODITY_FILLER = frozenset({"mineral", "metal", "minero", "pais", "producto"})


def commodity_labels() -> dict[str, str]:
    """Productos cuyo nombre suelto admite dos lecturas con series distintas en el
    catálogo: cotización internacional y producción. Se derivan del catálogo
    (``series_ranker.dual_reading_products``), no de una lista de minerales."""
    from app.catalog.series_ranker import dual_reading_products

    return {root: label.lower() for root, label in dual_reading_products().items()}


def ambiguous_commodity(query: str) -> str | None:
    """Producto nombrado sin calificador («cobre»): devuelve su raíz normalizada.

    Con cualquier calificador («precio del cobre», «producción de cobre», «cobre por
    regiones», «cobre en 2024») hay lectura dominante y se devuelve None.
    """
    from app.catalog.series_ranker import stem

    if not is_short_unqualified_query(query):
        return None
    products = commodity_labels()
    words = [stem(w) for w in content_words(query)]
    found = [w for w in words if w in products]
    rest = [w for w in words if w not in products and w not in _COMMODITY_FILLER]
    if len(found) == 1 and not rest:
        return found[0]
    return None


def should_ask_user(query: str, *, planner_action: str, n_options: int) -> bool:
    return planner_action == "clarify" and n_options >= 2 and is_generic_short_query(query)
