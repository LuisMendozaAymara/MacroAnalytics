"""Métricas del arnés de evaluación (funciones puras, sin E/S ni dependencias del backend).

Convenciones (todas verificadas en tests/test_metrics.py con valores calculados a mano):

- ``ranked``: lista ordenada de identificadores devueltos por el sistema (posición 1 = primero).
  Los duplicados se ignoran conservando la primera aparición (un mismo código no puede
  "acertar" dos veces).
- ``relevant``: conjunto de identificadores relevantes, o diccionario ``{id: grado}`` con
  relevancia graduada (2 = idónea, 1 = aceptable, 0 = no relevante). Para Precision, Recall
  y MRR cualquier grado > 0 cuenta como relevante (relevancia binaria).
- Precision@k usa SIEMPRE ``k`` como denominador (convención TREC), incluso si el sistema
  devolvió menos de k documentos: devolver menos resultados no se premia.
- Recall@k es ``None`` (indefinido) si no hay documentos relevantes; nDCG@k también.
  Las funciones de agregación ignoran los ``None`` y reportan cuántos se omitieron.
- nDCG@k: ganancia ``2^rel - 1`` y descuento ``log2(posición + 1)``; el DCG ideal se calcula
  ordenando TODOS los grados relevantes de mayor a menor (no solo los recuperados).
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Callable, Iterable, Mapping, Optional, Sequence, Union

Relevancia = Union[Mapping[str, float], Iterable[str]]


# ---------------------------------------------------------------------------
# Utilidades internas
# ---------------------------------------------------------------------------

def _grades(relevant: Relevancia) -> dict[str, float]:
    """Normaliza la relevancia a ``{id: grado}``; un conjunto se interpreta como grado 1."""
    if isinstance(relevant, Mapping):
        return {str(k): float(v) for k, v in relevant.items() if float(v) > 0}
    return {str(k): 1.0 for k in relevant}


def _dedupe(ranked: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in ranked:
        key = str(item)
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def _check_k(k: int) -> None:
    if not isinstance(k, int) or k <= 0:
        raise ValueError(f"k debe ser un entero positivo (recibido: {k!r})")


# ---------------------------------------------------------------------------
# Métricas de recuperación
# ---------------------------------------------------------------------------

def hits_at_k(ranked: Sequence[str], relevant: Relevancia, k: int) -> int:
    """Número de documentos relevantes entre los k primeros."""
    _check_k(k)
    rel = _grades(relevant)
    return sum(1 for item in _dedupe(ranked)[:k] if item in rel)


def precision_at_k(ranked: Sequence[str], relevant: Relevancia, k: int) -> float:
    """Proporción de los k primeros puestos ocupados por documentos relevantes (denominador k)."""
    return hits_at_k(ranked, relevant, k) / k


def recall_at_k(ranked: Sequence[str], relevant: Relevancia, k: int) -> Optional[float]:
    """Proporción de los relevantes recuperados en los k primeros; ``None`` si no hay relevantes."""
    rel = _grades(relevant)
    if not rel:
        _check_k(k)
        return None
    return hits_at_k(ranked, rel, k) / len(rel)


def reciprocal_rank(
    ranked: Sequence[str], relevant: Relevancia, k: Optional[int] = None
) -> float:
    """1 / posición del primer relevante (0 si no aparece; con ``k`` se corta la lista)."""
    rel = _grades(relevant)
    items = _dedupe(ranked)
    if k is not None:
        _check_k(k)
        items = items[:k]
    for pos, item in enumerate(items, start=1):
        if item in rel:
            return 1.0 / pos
    return 0.0


def mrr(
    rankings: Sequence[Sequence[str]],
    relevants: Sequence[Relevancia],
    k: Optional[int] = None,
) -> Optional[float]:
    """Mean Reciprocal Rank sobre varias consultas (omite las consultas sin relevantes)."""
    if len(rankings) != len(relevants):
        raise ValueError("rankings y relevants deben tener la misma longitud")
    values = [
        reciprocal_rank(r, rel, k) for r, rel in zip(rankings, relevants) if _grades(rel)
    ]
    return sum(values) / len(values) if values else None


def dcg_at_k(ranked: Sequence[str], relevant: Relevancia, k: int) -> float:
    """DCG@k con ganancia 2^rel - 1 y descuento log2(pos + 1)."""
    _check_k(k)
    rel = _grades(relevant)
    total = 0.0
    for pos, item in enumerate(_dedupe(ranked)[:k], start=1):
        g = rel.get(item, 0.0)
        if g > 0:
            total += (2.0 ** g - 1.0) / math.log2(pos + 1)
    return total


def ideal_dcg_at_k(relevant: Relevancia, k: int) -> float:
    """DCG del ordenamiento ideal (todos los relevantes ordenados por grado descendente)."""
    _check_k(k)
    grades = sorted(_grades(relevant).values(), reverse=True)[:k]
    return sum((2.0 ** g - 1.0) / math.log2(pos + 1) for pos, g in enumerate(grades, start=1))


def ndcg_at_k(ranked: Sequence[str], relevant: Relevancia, k: int) -> Optional[float]:
    """nDCG@k con relevancia graduada; ``None`` si no hay relevantes."""
    idcg = ideal_dcg_at_k(relevant, k)
    if idcg == 0:
        return None
    return dcg_at_k(ranked, relevant, k) / idcg


def retrieval_metrics(
    ranked: Sequence[str], relevant: Relevancia, ks: Iterable[int]
) -> dict[str, Optional[float]]:
    """Todas las métricas de una consulta para cada k: P@k, R@k, nDCG@k y RR (sin corte)."""
    out: dict[str, Optional[float]] = {"rr": reciprocal_rank(ranked, relevant)}
    for k in ks:
        out[f"p@{k}"] = precision_at_k(ranked, relevant, k)
        out[f"r@{k}"] = recall_at_k(ranked, relevant, k)
        out[f"ndcg@{k}"] = ndcg_at_k(ranked, relevant, k)
    return out


# ---------------------------------------------------------------------------
# Agregación
# ---------------------------------------------------------------------------

def mean_ignoring_none(values: Iterable[Optional[float]]) -> Optional[float]:
    """Promedio aritmético que ignora ``None`` y NaN; ``None`` si no queda ningún valor."""
    vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    return sum(vals) / len(vals) if vals else None


def aggregate(records: Sequence[Mapping[str, Any]], metric_keys: Iterable[str]) -> dict[str, Any]:
    """Promedia cada métrica sobre los registros e informa n y cuántos valores fueron ``None``."""
    keys = list(metric_keys)
    out: dict[str, Any] = {"n": len(records)}
    for key in keys:
        vals = [r.get(key) for r in records]
        out[key] = mean_ignoring_none(vals)
        omitted = sum(1 for v in vals if v is None)
        if omitted:
            out[f"{key}__omitidos"] = omitted
    return out


def aggregate_by(
    records: Sequence[Mapping[str, Any]],
    group_key: Union[str, Callable[[Mapping[str, Any]], str]],
    metric_keys: Iterable[str],
) -> dict[str, dict[str, Any]]:
    """Agrega por grupo (p. ej. por ``tipo`` de consulta). Devuelve ``{grupo: agregado}``."""
    keys = list(metric_keys)
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in records:
        g = group_key(r) if callable(group_key) else r.get(group_key)
        groups[str(g)].append(r)
    return {g: aggregate(rs, keys) for g, rs in sorted(groups.items())}


def rate(flags: Iterable[Optional[bool]]) -> Optional[float]:
    """Proporción de ``True`` entre los valores no ``None``."""
    vals = [bool(f) for f in flags if f is not None]
    return sum(vals) / len(vals) if vals else None


# ---------------------------------------------------------------------------
# Percentiles (latencias)
# ---------------------------------------------------------------------------

def percentile(values: Iterable[float], q: float) -> Optional[float]:
    """Percentil q (0–100) con interpolación lineal (equivalente a numpy 'linear')."""
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return None
    if not 0 <= q <= 100:
        raise ValueError("q debe estar entre 0 y 100")
    if len(vals) == 1:
        return vals[0]
    pos = (len(vals) - 1) * q / 100.0
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return vals[lo]
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def p50(values: Iterable[float]) -> Optional[float]:
    return percentile(values, 50)


def p95(values: Iterable[float]) -> Optional[float]:
    return percentile(values, 95)


# ---------------------------------------------------------------------------
# Acuerdo humano–juez
# ---------------------------------------------------------------------------

def weighted_kappa_quadratic(
    rater_a: Sequence[int], rater_b: Sequence[int], labels: Sequence[int] = (1, 2, 3, 4, 5)
) -> Optional[float]:
    """Kappa de Cohen ponderado cuadrático (envoltorio de sklearn) sobre una escala ordinal."""
    if len(rater_a) != len(rater_b):
        raise ValueError("Las dos calificaciones deben tener la misma longitud")
    if not rater_a:
        return None
    from sklearn.metrics import cohen_kappa_score

    return float(
        cohen_kappa_score(list(rater_a), list(rater_b), labels=list(labels), weights="quadratic")
    )


def spearman(x: Sequence[float], y: Sequence[float]) -> dict[str, Optional[float]]:
    """Correlación de Spearman (envoltorio de scipy): ``{"rho": ..., "p_valor": ...}``."""
    if len(x) != len(y):
        raise ValueError("Las dos series deben tener la misma longitud")
    if len(x) < 2:
        return {"rho": None, "p_valor": None}
    from scipy.stats import spearmanr

    res = spearmanr(list(x), list(y))
    rho = float(res.statistic) if hasattr(res, "statistic") else float(res[0])
    pval = float(res.pvalue) if hasattr(res, "pvalue") else float(res[1])
    return {
        "rho": None if math.isnan(rho) else rho,
        "p_valor": None if math.isnan(pval) else pval,
    }
