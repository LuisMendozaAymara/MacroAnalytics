"""Pruebas de las correcciones del instrumento de OE4 (funciones puras de run_oe4)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run_oe4 import _rango_vista, frecuencia_codigo, periodo_api_frecuencia, rango_graficado  # noqa: E402


def test_periodo_api_por_frecuencia():
    assert periodo_api_frecuencia("2024-12", "M", True) == "2024-12"
    assert periodo_api_frecuencia("2024-01", "A", False) == "2024"
    assert periodo_api_frecuencia("2024-04", "Q", False) == "2024-2"
    assert periodo_api_frecuencia("2024-12", "Q", True) == "2024-4"
    assert periodo_api_frecuencia("2021-10", "D", False) == "2021-10-1"
    assert periodo_api_frecuencia("2024-02", "D", True) == "2024-2-29"


def test_frecuencia_codigo():
    assert frecuencia_codigo("PN39195BQ", "Trimestral") == "Q"
    assert frecuencia_codigo("PD04650MD", None) == "D"
    assert frecuencia_codigo("PM04865AA", "anual") == "A"
    assert frecuencia_codigo("PN01273PM", "mensual") == "M"


def _resp(tipo):
    return {"metadata": {"analysis_type": tipo, "date_from": "2024-12", "date_to": "2024-12"},
            "charts": [
                {"chart_type": "kpi", "metadata": {"series_codes": ["X"]},
                 "series": [{"dates": ["2024-11", "2024-12"], "values": [1, 2]}]},
                {"chart_type": "line", "metadata": {"series_codes": ["X"]},
                 "series": [{"dates": ["2021-12", "2024-12"], "values": [1, 2]}]},
                {"chart_type": "histogram", "metadata": {"series_codes": ["X"]},
                 "series": [{"dates": ["Δ1"], "values": [1]}]},
                {"chart_type": "line", "metadata": {"series_codes": ["Y"]},
                 "series": [{"dates": ["2010-01"], "values": [1]}]},
            ]}


def test_rango_graficado_en_dato_puntual():
    assert rango_graficado(_resp("point"), "X") == ("2021-12", "2024-12")
    assert _rango_vista(_resp("point"), "X", "2015-01", "2024-12") == ("2021-12", "2024-12")
    # Fuera de dato puntual se mantiene el rango de la consulta.
    assert _rango_vista(_resp("evolution"), "X", "2015-01", "2024-12") == ("2024-12", "2024-12")


# --- Correcciones 5 y 6 (instrumento 2 de run_detalle), con valores calculados A MANO ---------

from run_oe4 import Verdad, celdas_heatmap, en_rango_mes, verificar_graficos  # noqa: E402


class VerdadFija(Verdad):
    """Verdad sin red: niveles fijos por código y tipo de valor declarado."""

    def __init__(self, niveles: dict, kinds: dict):
        super().__init__(cat=None)
        self._niv, self._kinds = niveles, kinds

    def niveles(self, code, desde, hasta):
        return dict(self._niv[code])

    def value_kind(self, code):
        return self._kinds[code]


def test_en_rango_mes_claves_diarias():
    assert en_rango_mes("2025-03-14", "2025-03", "2025-03", True) is True
    assert en_rango_mes("2025-03-14", "2025-03", "2025-03", False) is False   # el error del instrumento 1
    assert en_rango_mes("2025-02-28", "2025-03", "2025-03", True) is False
    assert en_rango_mes("2025-03", "2025-03", "2025-03", False) is True


def test_celdas_heatmap_orden_cronologico():
    hm = {"y": ["2021", "2022"], "z": [[None] * 10 + [1, 2], [3] + [None] * 11]}
    assert celdas_heatmap(hm) == ["2021-11", "2021-12", "2022-01"]


def _resp_heatmap():
    # Celdas mostradas: 2021-10..2021-12 = 5, 6, 7 → primero 5, último 7, Δ +2, máx 7, mín 5, prom 6.
    return {"metadata": {"date_from": "2021-10", "date_to": "2021-12", "analysis_type": "evolution"},
            "charts": [{"chart_type": "heatmap", "metadata": {"series_codes": ["X"], "view_analysis": "evolution"},
                        "heatmap": {"y": ["2021"], "z": [[None] * 9 + [5.0, 6.0, 7.0]]},
                        "description": "Entre 2021-10 y 2021-12, X incrementó de 5.00 a 7.00 % (Δ +2.00). "
                                       "Máximo 7.00, mínimo 5.00, promedio 6.00."}]}


def test_heatmap_descripcion_sobre_celdas_mostradas():
    # API: ene–sep = 1, oct–dic = 5, 6, 7 (variación % mensual: se compara sin transformar).
    niv = {f"2021-{m:02d}": 1.0 for m in range(1, 10)}
    niv.update({"2021-10": 5.0, "2021-11": 6.0, "2021-12": 7.0})
    verdad = VerdadFija({"X": niv}, {"X": "monthly_pct"})
    g1, d1 = verificar_graficos(_resp_heatmap(), verdad, 0.005, instrumento=1)
    g2, d2 = verificar_graficos(_resp_heatmap(), verdad, 0.005, instrumento=2)
    assert all(g["correcta"] for g in g1) and all(g["correcta"] for g in g2)   # celdas = API
    # Instrumento 1: año completo → primero 1.00 y promedio (9·1+5+6+7)/12 = 2.25 (falsos errores).
    malas1 = {d["ranura"]: d["api_recalculado"] for d in d1 if not d["correcta"]}
    assert malas1["first"] == 1.0 and malas1["avg"] == 2.25
    assert all(d["correcta"] for d in d2) and len(d2) == 6


def _resp_histograma_diario():
    return {"metadata": {"date_from": "2025-03-03", "date_to": "2025-03-06", "analysis_type": "evolution"},
            "charts": [{"chart_type": "histogram", "metadata": {"series_codes": ["D"], "view_analysis": "variation"},
                        "series": [{"dates": ["Δ1", "Δ2", "Δ3"], "values": [10.0, -10.0, 1.0]}]}]}


def test_histograma_serie_diaria_verificable():
    # Niveles 95 (28-feb), 100, 110, 99, 99.99 → variaciones 5,263…; 10; −10; 1 (la primera del
    # rango no se grafica: no tiene previo dentro del rango en el backend).
    niv = {"2025-02-28": 95.0, "2025-03-03": 100.0, "2025-03-04": 110.0, "2025-03-05": 99.0,
           "2025-03-06": 99.99}
    verdad = VerdadFija({"D": niv}, {"D": "level"})
    g1, _ = verificar_graficos(_resp_histograma_diario(), verdad, 0.005, instrumento=1)
    g2, _ = verificar_graficos(_resp_histograma_diario(), verdad, 0.005, instrumento=2)
    assert [g["api"] for g in g1] == [None, None, None]                 # sin verdad en el instrumento 1
    assert [round(g["api"], 6) for g in g2] == [10.0, -10.0, 1.0]
    assert all(g["correcta"] for g in g2)
