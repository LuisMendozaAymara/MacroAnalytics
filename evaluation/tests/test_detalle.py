"""Pruebas de las funciones puras de run_detalle.py con valores calculados A MANO."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run_detalle import evaluar_item, holm, mcnemar_exacto, periodo_correcto  # noqa: E402


def test_periodo_mensual_exacto_y_tolerancia():
    per = {"desde": "2023-01", "hasta": "2023-12", "tolerancia_meses": 0, "granularidad": "mes"}
    assert periodo_correcto(per, "2023-01", "2023-12") is True
    assert periodo_correcto(per, "2023-01-01", "2023-12-31") is True      # solo cuenta AAAA-MM
    assert periodo_correcto(per, "2023-02", "2023-12") is False
    per1 = dict(per, tolerancia_meses=1)
    assert periodo_correcto(per1, "2022-12", "2024-01") is True           # ±1 mes en cada extremo
    assert periodo_correcto(per1, "2022-11", "2023-12") is False
    assert periodo_correcto(per, None, "2023-12") is False
    assert periodo_correcto(None, "2023-01", "2023-12") is None


def test_periodo_granularidad_anual():
    per = {"desde": "2022-01", "hasta": "2022-12", "tolerancia_meses": 0, "granularidad": "anio"}
    assert periodo_correcto(per, "2022-01", "2022-01") is True
    assert periodo_correcto(per, "2021-12", "2022-12") is False


def _item(**kw):
    base = {"id": "x", "nivel": "N6", "relevantes": [["A1", "A2"], ["B1"]],
            "principal_aceptable": ["A1", "B1"], "periodo_esperado": None,
            "tipo_esperado": "comparison", "n_series_min": 2}
    base.update(kw)
    return base


def test_evaluar_item_n6_cobertura_y_principal():
    rec = {"resultado": "respondida", "plan_ejecutado": {"series": ["A2", "B1", "Z9"], "analysis_type": "comparison"},
           "n_vistas": 5, "respuesta_meta": {"series_codes": ["A2", "B1"]}, "n_vistas_relacionales": 2}
    f = evaluar_item(_item(), rec)
    assert f["acierto_serie"] is True
    assert f["acierto_principal"] is False          # A2 es relevante pero no principal
    assert f["cobertura_multiserie"] is True         # A2 cubre el grupo 1 y B1 el grupo 2
    assert f["n_relevantes_en_plan"] == 2 and f["series_suficientes"] is True
    assert f["tipo_correcto"] is True and f["vistas_3_6"] is True
    assert f["relacionales_si_2_series"] is True
    assert f["periodo_correcto"] is None


def test_evaluar_item_aclaracion_cuenta_como_fallo():
    rec = {"resultado": "aclaracion", "plan_ejecutado": None, "n_vistas": 0, "respuesta_meta": {}}
    f = evaluar_item(_item(nivel="N2", relevantes=["A1"], principal_aceptable=["A1"], n_series_min=1,
                           tipo_esperado=["evolution", "variation"]), rec)
    assert f["acierto_serie"] is False and f["acierto_principal"] is False
    assert f["cobertura_multiserie"] is None and f["series_suficientes"] is None
    assert f["tipo_correcto"] is False and f["vistas_3_6"] is False
    assert f["relacionales_si_2_series"] is None


def test_mcnemar_exacto_a_mano():
    # b=0, c=5: p = 2 * 0,5^5 = 0,0625
    assert mcnemar_exacto(0, 5) == pytest.approx(0.0625)
    # b=1, c=1: p = 1
    assert mcnemar_exacto(1, 1) == pytest.approx(1.0)
    assert mcnemar_exacto(0, 0) is None


def test_holm_a_mano():
    # p ordenados 0,01 (×3=0,03), 0,02 (×2=0,04), 0,04 (×1=0,04, monótono)
    adj = holm({"a": 0.04, "b": 0.01, "c": 0.02, "d": None})
    assert adj["b"] == pytest.approx(0.03)
    assert adj["c"] == pytest.approx(0.04)
    assert adj["a"] == pytest.approx(0.04)
    assert adj["d"] is None


# --- Instrumento 2: «no verificable» ----------------------------------------------------------

from run_detalle import clasificar_cifras  # noqa: E402


def _g(correcta, api):
    return {"correcta": correcta, "api": api, "chart_type": "line", "codigo": "X", "fecha": "2024-01",
            "origen": "valor_graficado", "mostrado": 1.0, "causa_probable": None}


def _d(correcta, api, ranura="first"):
    return {"correcta": correcta, "api_recalculado": api, "ranura": ranura, "chart_type": "line",
            "codigo": "X", "plantilla": "evolucion", "mostrado": "1.00"}


def test_sin_verdad_es_no_verificable_en_instrumento_2():
    graf = [_g(True, 1.0), _g(False, 2.0), _g(False, None), _g(False, None)]
    descs = [_d(True, 1.0), _d(False, None), _d(False, None, "no_reconocida")]
    v1 = clasificar_cifras(graf, descs, instrumento=1)
    assert v1["cifras_graficadas"] == {"n": 4, "incorrectas": 3}
    assert v1["ranuras_descripcion"] == {"n": 3, "incorrectas": 2, "no_reconocidas": 1}
    v2 = clasificar_cifras(graf, descs, instrumento=2)
    assert v2["cifras_graficadas"] == {"n": 2, "incorrectas": 1, "no_verificables": 2, "n_mostradas": 4}
    assert v2["ranuras_descripcion"] == {"n": 1, "incorrectas": 0, "no_verificables": 2,
                                         "no_reconocidas": 1, "n_mostradas": 3}
    motivos = [e["motivo"] for e in v2["ejemplos_no_verificables"]]
    assert motivos == ["sin_dato_api", "sin_dato_api", "sin_verdad_api", "plantilla_no_reconocida"]


def test_solo_no_verificables_no_aplica():
    rec = {"resultado": "respondida", "plan_ejecutado": {"series": ["A1"]}, "n_vistas": 3,
           "respuesta_meta": {"series_codes": ["A1"]},
           "verificacion": {"estado": "ok", **clasificar_cifras([_g(False, None)], [], instrumento=2)}}
    f = evaluar_item(_item(nivel="N5", relevantes=["A1"], principal_aceptable=["A1"], n_series_min=1,
                           tipo_esperado=None), rec)
    assert f["sin_errores_numericos"] is None     # 0 verificables: ni acierto ni error
