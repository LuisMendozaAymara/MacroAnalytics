"""Pruebas de evaluation/metrics.py con valores calculados A MANO.

Cada valor esperado se deriva en el comentario correspondiente; las pruebas solo
confirman que el código reproduce esa aritmética.
"""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from metrics import (  # noqa: E402
    aggregate,
    aggregate_by,
    dcg_at_k,
    ideal_dcg_at_k,
    mean_ignoring_none,
    mrr,
    ndcg_at_k,
    p50,
    p95,
    percentile,
    precision_at_k,
    rate,
    recall_at_k,
    reciprocal_rank,
    retrieval_metrics,
    spearman,
    weighted_kappa_quadratic,
)

RANKED = ["A", "B", "C", "D", "E"]


# ---------------------------------------------------------------- MRR

def test_rr_unico_acierto_en_posicion_2():
    # El único relevante (B) está en la posición 2 -> RR = 1/2.
    assert reciprocal_rank(RANKED, {"B"}) == 0.5


def test_rr_acierto_en_primera_posicion():
    assert reciprocal_rank(RANKED, {"A", "E"}) == 1.0


def test_rr_sin_acierto_es_cero():
    assert reciprocal_rank(RANKED, {"Z"}) == 0.0


def test_rr_con_corte_k():
    # D está en la posición 4: sin corte RR = 1/4; con k=3 no aparece -> 0.
    assert reciprocal_rank(RANKED, {"D"}) == 0.25
    assert reciprocal_rank(RANKED, {"D"}, k=3) == 0.0


def test_mrr_promedio_de_tres_consultas():
    # RR = 1/2, 1/1 y 0 -> MRR = (0.5 + 1 + 0) / 3 = 0.5
    rankings = [RANKED, RANKED, RANKED]
    relevants = [{"B"}, {"A"}, {"Z"}]
    assert mrr(rankings, relevants) == pytest.approx(0.5)


def test_mrr_omite_consultas_sin_relevantes():
    # La segunda consulta no tiene relevantes: se omite -> MRR = 1/3 (posición 3).
    assert mrr([RANKED, RANKED], [{"C"}, set()]) == pytest.approx(1 / 3)


def test_duplicados_no_cuentan_dos_veces():
    # ["A","A","B"] se deduplica a ["A","B"]: B queda en la posición 2.
    assert reciprocal_rank(["A", "A", "B"], {"B"}) == 0.5
    # Con k=2 solo A y B -> 1 acierto de 2.
    assert precision_at_k(["B", "B", "C"], {"B", "C"}, 2) == 1.0


# ---------------------------------------------------------------- Precision / Recall

def test_p5_r5_sin_relevantes():
    # Ningún relevante: P@5 = 0/5 = 0; R@5 indefinido (None).
    assert precision_at_k(RANKED, set(), 5) == 0.0
    assert recall_at_k(RANKED, set(), 5) is None


def test_p5_r5_todos_relevantes():
    # Los 5 recuperados son relevantes y no hay otros: P@5 = 5/5, R@5 = 5/5.
    assert precision_at_k(RANKED, set(RANKED), 5) == 1.0
    assert recall_at_k(RANKED, set(RANKED), 5) == 1.0


def test_k_mayor_que_la_lista():
    # Solo 3 resultados, 2 relevantes recuperados (A, C) de 4 relevantes (A, C, X, Y).
    # P@5 = 2/5 = 0.4 (denominador k); R@5 = 2/4 = 0.5.
    ranked = ["A", "B", "C"]
    rel = {"A", "C", "X", "Y"}
    assert precision_at_k(ranked, rel, 5) == pytest.approx(0.4)
    assert recall_at_k(ranked, rel, 5) == pytest.approx(0.5)


def test_precision_recall_caso_mixto():
    # Relevantes {B, D, F}; top-5 = A B C D E -> aciertos B y D.
    # P@5 = 2/5 = 0.4; R@5 = 2/3; P@2 = 1/2; R@2 = 1/3.
    rel = {"B", "D", "F"}
    assert precision_at_k(RANKED, rel, 5) == pytest.approx(0.4)
    assert recall_at_k(RANKED, rel, 5) == pytest.approx(2 / 3)
    assert precision_at_k(RANKED, rel, 2) == pytest.approx(0.5)
    assert recall_at_k(RANKED, rel, 2) == pytest.approx(1 / 3)


def test_lista_vacia():
    assert precision_at_k([], {"A"}, 5) == 0.0
    assert recall_at_k([], {"A"}, 5) == 0.0
    assert reciprocal_rank([], {"A"}) == 0.0


def test_grado_cero_no_es_relevante():
    # Un diccionario con grado 0 equivale a no relevante.
    assert precision_at_k(RANKED, {"A": 0, "B": 1}, 2) == 0.5


def test_k_invalido():
    with pytest.raises(ValueError):
        precision_at_k(RANKED, {"A"}, 0)


# ---------------------------------------------------------------- nDCG

def test_ndcg_ejemplo_resuelto_a_mano():
    # Grados: B=2, D=1, F=2 (F no se recuperó). Ranking A B C D E, k=5.
    # DCG  = (2^2-1)/log2(2+1) + (2^1-1)/log2(4+1)
    #      = 3/1.5849625 + 1/2.3219281 = 1.8927893 + 0.4306766 = 2.3234659
    # IDCG = orden ideal [2, 2, 1]:
    #      = 3/log2(2) + 3/log2(3) + 1/log2(4) = 3 + 1.8927893 + 0.5 = 5.3927893
    # nDCG@5 = 2.3234659 / 5.3927893 = 0.4308468
    grades = {"B": 2, "D": 1, "F": 2}
    assert dcg_at_k(RANKED, grades, 5) == pytest.approx(2.3234659, abs=1e-6)
    assert ideal_dcg_at_k(grades, 5) == pytest.approx(5.3927893, abs=1e-6)
    assert ndcg_at_k(RANKED, grades, 5) == pytest.approx(0.4308468, abs=1e-6)


def test_ndcg_ordenamiento_ideal_es_uno():
    grades = {"A": 2, "B": 1}
    assert ndcg_at_k(["A", "B", "C"], grades, 3) == pytest.approx(1.0)


def test_ndcg_orden_invertido():
    # Ranking [B(1), A(2)], k=2: DCG = 1/log2(2) + 3/log2(3) = 1 + 1.8927893 = 2.8927893
    # IDCG = 3/1 + 1/log2(3) = 3 + 0.6309298 = 3.6309298 -> nDCG = 0.7967075
    assert ndcg_at_k(["B", "A"], {"A": 2, "B": 1}, 2) == pytest.approx(0.7967075, abs=1e-6)


def test_ndcg_con_k_1_y_unico_relevante_en_posicion_2():
    # k=1: el primero (A) no es relevante -> DCG = 0; IDCG = 3 -> nDCG = 0.
    assert ndcg_at_k(RANKED, {"B": 2}, 1) == 0.0


def test_ndcg_sin_relevantes_es_none():
    assert ndcg_at_k(RANKED, {}, 5) is None


def test_ndcg_binario_con_conjunto():
    # Conjunto = grado 1: ganancia 2^1-1 = 1. Relevante solo B (pos. 2):
    # DCG = 1/log2(3) = 0.6309298; IDCG = 1 -> nDCG = 0.6309298
    assert ndcg_at_k(RANKED, {"B"}, 5) == pytest.approx(1 / math.log2(3))


def test_retrieval_metrics_resume_todo():
    m = retrieval_metrics(RANKED, {"B": 2}, [5, 8])
    assert m["rr"] == 0.5
    assert m["p@5"] == pytest.approx(0.2)
    assert m["p@8"] == pytest.approx(1 / 8)
    assert m["r@5"] == 1.0
    assert m["ndcg@5"] == pytest.approx(1 / math.log2(3))


# ---------------------------------------------------------------- Agregación

def test_mean_ignoring_none():
    assert mean_ignoring_none([1.0, None, 0.0]) == 0.5
    assert mean_ignoring_none([None, None]) is None


def test_aggregate_y_aggregate_by():
    recs = [
        {"tipo": "a", "rr": 1.0, "r@5": None},
        {"tipo": "a", "rr": 0.5, "r@5": 1.0},
        {"tipo": "b", "rr": 0.0, "r@5": 0.0},
    ]
    g = aggregate(recs, ["rr", "r@5"])
    assert g["n"] == 3
    assert g["rr"] == pytest.approx(0.5)  # (1 + 0.5 + 0) / 3
    assert g["r@5"] == pytest.approx(0.5)  # (1 + 0) / 2, un None omitido
    assert g["r@5__omitidos"] == 1
    by = aggregate_by(recs, "tipo", ["rr"])
    assert by["a"]["rr"] == pytest.approx(0.75)
    assert by["b"]["rr"] == 0.0


def test_rate():
    assert rate([True, False, True, None]) == pytest.approx(2 / 3)
    assert rate([]) is None


# ---------------------------------------------------------------- Percentiles

def test_percentiles_interpolacion_lineal():
    vals = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    # p50: posición (10-1)*0.5 = 4.5 -> 5 + 0.5*(6-5) = 5.5
    assert p50(vals) == pytest.approx(5.5)
    # p95: posición 9*0.95 = 8.55 -> 9 + 0.55*(10-9) = 9.55
    assert p95(vals) == pytest.approx(9.55)
    assert percentile([7], 95) == 7
    assert percentile([], 50) is None


def test_percentiles_coinciden_con_numpy():
    import numpy as np

    vals = [120, 340, 90, 1500, 610, 75, 230]
    assert p95(vals) == pytest.approx(float(np.percentile(vals, 95)))
    assert p50(vals) == pytest.approx(float(np.percentile(vals, 50)))


# ---------------------------------------------------------------- Acuerdo

def test_kappa_acuerdo_perfecto():
    assert weighted_kappa_quadratic([1, 3, 5, 2], [1, 3, 5, 2]) == pytest.approx(1.0)


def test_kappa_cuadratico_a_mano():
    # Escala de 2 categorías (labels 1 y 2): a = [1, 1, 2, 2], b = [1, 2, 2, 2].
    # Pesos cuadráticos con 2 categorías: w = 0 en la diagonal, 1 fuera de ella.
    # Observado (proporciones): (1,1)=1/4, (1,2)=1/4, (2,2)=2/4 -> desacuerdo ponderado = 1/4.
    # Marginales: a = (1/2, 1/2); b = (1/4, 3/4).
    # Esperado fuera de diagonal: 1/2*3/4 + 1/2*1/4 = 1/2.
    # kappa = 1 - (1/4)/(1/2) = 0.5
    assert weighted_kappa_quadratic([1, 1, 2, 2], [1, 2, 2, 2], labels=[1, 2]) == pytest.approx(0.5)


def test_spearman_monotonica():
    r = spearman([1, 2, 3, 4], [10, 20, 30, 40])
    assert r["rho"] == pytest.approx(1.0)
    r = spearman([1, 2, 3, 4], [4, 3, 2, 1])
    assert r["rho"] == pytest.approx(-1.0)
    assert spearman([1], [1])["rho"] is None
