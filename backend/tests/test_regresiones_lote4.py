"""Regresiones del cuarto lote (errores hallados en la evaluación final de la tesis).

Sin OpenAI ni BD ni red: la API de BCRPData se sustituye por respuestas sintéticas.
"""

import pytest

from app.bcrp import bcrp_client
from app.catalog.date_utils import parse_catalog_date


# ---------------------------------------------------------------------------
# Septiembre en series diarias ("15.Set.25")
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("etiqueta", "esperado"),
    [
        ("15.Set.25", "2025-09-15"),
        ("01.Set.2024", "2024-09-01"),
        ("30.Sep.25", "2025-09-30"),
        ("02.Sept.25", "2025-09-02"),
        ("31.Dic.24", "2024-12-31"),
        ("Set.2025", "2025-09"),
        ("Sep.2025", "2025-09"),
        ("Dic.2024", "2024-12"),
    ],
)
def test_etiquetas_de_septiembre_y_diciembre_se_parsean(etiqueta, esperado):
    assert bcrp_client.parse_bcrp_period(etiqueta) == esperado


def test_respuesta_diaria_conserva_las_observaciones_de_septiembre():
    payload = {
        "config": {"series": [{"name": "Tipo de cambio sintético"}]},
        "periods": [
            {"name": "29.Ago.25", "values": ["3.55"]},
            {"name": "15.Set.25", "values": ["3.52"]},
            {"name": "16.Set.25", "values": ["n.d."]},
            {"name": "01.Oct.25", "values": ["3.48"]},
        ],
    }
    obs, _ = bcrp_client._parse_response(payload, ["PD99999DD"])
    fechas = [o["date"] for o in obs["PD99999DD"]]
    assert fechas == ["2025-08-29", "2025-09-15", "2025-09-16", "2025-10-01"]
    assert obs["PD99999DD"][1]["value"] == pytest.approx(3.52)


def test_fecha_de_catalogo_con_setiembre():
    assert parse_catalog_date("Set-2025") == "2025-09"
    assert parse_catalog_date("Sep-2025") == "2025-09"
