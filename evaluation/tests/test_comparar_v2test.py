"""comparar_v2test.py: comparar la tesis consigo misma reproduce las cifras publicadas y no
muestra cambios (control del instrumento de comparación; no llama a ninguna API)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import common  # noqa: E402
import comparar_v2test as cv  # noqa: E402

pytestmark = pytest.mark.skipif(
    not list(common.results_dir().glob("oe4_resumen_v2test_2*_59afd5f.json")),
    reason="faltan los resultados de la medición final de la tesis")


@pytest.fixture(scope="module")
def tesis():
    return cv.cargar("59afd5f", "oe2_v2test", "_v2test")


def test_reproduce_cifras_publicadas(tesis):
    filas = {f["metrica"]: f for f in cv.comparar(tesis, tesis, 42)["filas"]}
    assert filas["OE1 MRR@12 (recuperación, consulta completa)"]["tesis"] == pytest.approx(0.374, abs=5e-4)
    assert filas["OE1 R@8 (recuperación, consulta completa)"]["tesis"] == pytest.approx(0.424, abs=5e-4)
    assert (filas["OE1 serie principal relevante"]["tesis"], filas["OE1 serie principal relevante"]["n"]) == (60, 100)
    assert (filas["OE1 periodo exacto"]["tesis"], filas["OE1 periodo exacto"]["n"]) == (68, 80)  # 85 %
    assert (filas["OE1 tipo de análisis"]["tesis"], filas["OE1 tipo de análisis"]["n"]) == (70, 94)  # 74,5 %
    assert filas["Comportamiento esperado (responder/aclarar/negarse)"]["tesis"] == 131  # 87,3 % de 150
    assert (filas["OE2 consultas con 3–6 vistas sin error"]["tesis"], filas["OE2 consultas con 3–6 vistas sin error"]["n"]) == (88, 94)
    assert (filas["OE4 cifra puntual correcta"]["tesis"], filas["OE4 cifra puntual correcta"]["n"]) == (11, 26)
    assert (filas["OE4 negativa fuera de dominio"]["tesis"], filas["OE4 negativa fuera de dominio"]["n"]) == (9, 20)
    assert (filas["OE4 aclaración en ambiguas"]["tesis"], filas["OE4 aclaración en ambiguas"]["n"]) == (5, 6)


def test_identidad_sin_cambios(tesis):
    res = cv.comparar(tesis, tesis, 42)
    for f in res["filas"]:
        if f["tipo"] == "binaria":
            assert f["mejora"] == f["empeora"] == 0 and f["p"] is None
        else:
            assert f["diferencia"] == 0
    assert res["latencia_oe2"]["tesis"]["p50_s"] == pytest.approx(20.93, abs=0.01)


def test_binaria_cuenta_pares_discordantes():
    a = {"q1": True, "q2": False, "q3": False, "q4": True, "q5": None}
    b = {"q1": True, "q2": True, "q3": True, "q4": False, "q5": True}
    f = cv.binaria(a, b, "x")
    assert (f["n"], f["tesis"], f["actual"], f["mejora"], f["empeora"]) == (4, 2, 3, 2, 1)
    assert f["ids_mejora"] == ["q2", "q3"] and f["ids_empeora"] == ["q4"]
    assert f["p"] == pytest.approx(1.0)
