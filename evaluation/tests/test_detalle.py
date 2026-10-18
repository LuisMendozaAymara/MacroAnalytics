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


# --- Subgrupo «periodo depende de conocimiento» (detalle_v3) ----------------------------------

import json  # noqa: E402

import validar_detalle as vd  # noqa: E402
from run_detalle import (agregar_conocimiento, aclaracion_pide_fechas, banderas_conocimiento,  # noqa: E402
                         comparar_conocimiento, markdown_comparacion, markdown_resumen)

RESULTADOS = Path(__file__).resolve().parents[1] / "results"


def test_aclaracion_pide_fechas_texto_y_opciones():
    assert aclaracion_pide_fechas({"resultado": "respondida"}) is None
    por_texto = {"resultado": "aclaracion", "aclaracion": {"pregunta": "¿Qué periodo te interesa?"}}
    assert aclaracion_pide_fechas(por_texto) == {"pide": True, "criterio": "texto"}
    # Mismas series, dos rangos de fechas distintos → pide el periodo aunque el texto no lo diga.
    por_opciones = {"resultado": "aclaracion", "aclaracion": {"pregunta": "¿Cuál prefieres?"},
                    "planificador": {"opciones": [
                        {"series": ["A1"], "date_from": "2018-03", "date_to": "2020-11"},
                        {"series": ["A1"], "date_from": "2016-07", "date_to": "2018-03"}]}}
    assert aclaracion_pide_fechas(por_opciones) == {"pide": True, "criterio": "opciones_por_periodo"}
    # Elegir entre series distintas no es pedir fechas.
    por_series = {"resultado": "aclaracion", "aclaracion": {"pregunta": "¿Cuál indicador?"},
                  "planificador": {"opciones": [
                      {"series": ["A1"], "date_from": "2021-01", "date_to": "2025-12"},
                      {"series": ["B1"], "date_from": "2020-01", "date_to": "2025-12"}]}}
    assert aclaracion_pide_fechas(por_series) == {"pide": False, "criterio": None}


def _item_c(**kw):
    base = {"id": "k1", "nivel": "N3", "relevantes": ["A1"], "principal_aceptable": ["A1"],
            "periodo_esperado": {"desde": "2018-03", "hasta": "2020-11", "tolerancia_meses": 1,
                                 "granularidad": "mes"},
            "tipo_esperado": None, "n_series_min": 1, "periodo_depende_de_conocimiento": True}
    base.update(kw)
    return base


def test_banderas_conocimiento_solo_items_marcados():
    rec = {"resultado": "respondida", "plan_ejecutado": {"series": ["A1"], "date_from": "2018-04",
                                                         "date_to": "2020-11"}, "n_vistas": 3}
    it = _item_c()
    rec["banderas"] = evaluar_item(it, rec)
    c = banderas_conocimiento(it, rec)
    assert c["respondida"] is True and c["aclaracion"] is False and c["aclaracion_pide_fechas"] is False
    assert c["periodo_correcto"] is True and c["periodo_etiquetado"] is True
    assert c["periodo_plan"] == "2018-04→2020-11"
    sin_marca = {k: v for k, v in it.items() if k != "periodo_depende_de_conocimiento"}
    assert banderas_conocimiento(sin_marca, rec) is None


def test_agregar_conocimiento_a_mano():
    def reg(i, res, per_ok, etiq, pide=False, nivel="N3"):
        return {"id": i, "nivel": nivel, "resultado": res, "banderas": {"periodo_correcto": per_ok},
                "conocimiento": {"respondida": res == "respondida", "aclaracion": res == "aclaracion",
                                 "aclaracion_pide_fechas": pide, "criterio_aclaracion": None,
                                 "periodo_correcto": per_ok, "periodo_etiquetado": etiq, "periodo_plan": None}}
    regs = [reg("k1", "respondida", True, True), reg("k2", "respondida", False, True),
            reg("k3", "aclaracion", False, True, pide=True), reg("k4", "respondida", None, False, nivel="N6"),
            {"id": "r1", "nivel": "N3", "resultado": "respondida", "banderas": {"periodo_correcto": True}},
            {"id": "r2", "nivel": "N2", "resultado": "respondida", "banderas": {"periodo_correcto": None}}]
    ag = agregar_conocimiento(regs, reps=200, seed=1)
    assert ag["n"] == 4 and ag["por_nivel"]["N3"] == 3 and ag["por_nivel"]["N6"] == 1
    assert (ag["respondida"]["aciertos"], ag["respondida"]["n_aplicable"]) == (3, 4)
    assert (ag["aclaracion_pide_fechas"]["aciertos"], ag["aclaracion_pide_fechas"]["n_aplicable"]) == (1, 4)
    assert (ag["periodo_correcto"]["aciertos"], ag["periodo_correcto"]["n_aplicable"]) == (1, 3)  # k4 sin periodo
    assert ag["sin_periodo_etiquetado"]["ids"] == ["k4"]
    assert (ag["control_resto_periodo_correcto"]["aciertos"],
            ag["control_resto_periodo_correcto"]["n_aplicable"]) == (1, 1)
    assert agregar_conocimiento([r for r in regs if "conocimiento" not in r], reps=10, seed=1) is None
    # Comparación pareada del subgrupo: k2 mejora el periodo en B.
    rb = {r["id"]: json.loads(json.dumps(r)) for r in regs}
    rb["k2"]["conocimiento"]["periodo_correcto"] = True
    cmp_ = comparar_conocimiento({r["id"]: r for r in regs}, rb, sorted(rb))
    assert cmp_["n"] == 4 and cmp_["binarias"]["periodo_correcto"]["ids_mejora"] == ["k2"]
    assert cmp_["binarias"]["periodo_correcto"]["mejora"] == 1


def test_corridas_v1_v2_guardadas_se_reproducen_sin_subgrupo():
    """Las corridas guardadas de detalle_v1/v2 no tienen el subgrupo y su markdown se regenera igual."""
    nombres = ["detalle_v2_despues_20261018-012026_06e0f2a", "detalle_v2_antes_20261018-004247_2357779",
               "detalle_v1_despues_reverificado_20261018-002839_e32dda0"]
    for n in nombres:
        p = RESULTADOS / f"{n}.json"
        doc = json.loads(p.read_text(encoding="utf-8"))
        assert "subgrupo_conocimiento" not in doc["resultados"]
        assert agregar_conocimiento(doc["resultados"]["registros"], reps=10, seed=1) is None
        assert markdown_resumen(doc, p.name) == p.with_suffix(".md").read_text(encoding="utf-8")
    p = RESULTADOS / "detalle_v2_comparacion_antes_vs_despues_20261018-012036_06e0f2a.json"
    data = json.loads(p.read_text(encoding="utf-8"))["resultados"]
    assert markdown_comparacion(data) == p.with_suffix(".md").read_text(encoding="utf-8")


def test_detalle_v3_congelado_y_subgrupo_valido():
    set_path, manifest = vd.rutas_conjunto("detalle_v3")
    m = vd.verificar_congelado(set_path, manifest)
    items = vd.cargar_conjunto(set_path)
    assert m["n_items"] == len(items) == 90
    conoc = [i for i in items if i.get("periodo_depende_de_conocimiento") is True]
    assert len(conoc) >= 8 and all(str(i.get("fuente_periodo") or "").strip() for i in conoc)
    assert {i["nivel"] for i in conoc} >= {"N1", "N3", "N4", "N5", "N6"}


def test_validador_exige_fuente_periodo_en_subgrupo():
    it = {"id": "x9", "nivel": "N3", "pregunta": "Inflación de prueba xq durante el mandato ficticio zz",
          "relevantes": ["PN01273PM"], "principal_aceptable": ["PN01273PM"],
          "periodo_esperado": {"desde": "2018-03", "hasta": "2020-11", "tolerancia_meses": 1,
                               "granularidad": "mes", "relativo": False},
          "tipo_esperado": "evolution", "n_series_min": 1, "nota": "", "periodo_depende_de_conocimiento": True}
    errores = vd.validar([it], "detalle_v1")["errores"]
    assert any("fuente_periodo" in e for e in errores)
    ok = dict(it, fuente_periodo="fuente de prueba")
    assert not any("fuente_periodo" in e for e in vd.validar([ok], "detalle_v1")["errores"])
    malo = dict(ok, periodo_depende_de_conocimiento="si")
    assert any("debe ser true" in e for e in vd.validar([malo], "detalle_v1")["errores"])
