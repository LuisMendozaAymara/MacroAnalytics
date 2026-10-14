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
