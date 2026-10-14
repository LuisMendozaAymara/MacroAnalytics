"""Regresiones del cuarto lote (errores hallados en la evaluación final de la tesis).

Sin OpenAI ni BD ni red: la API de BCRPData se sustituye por respuestas sintéticas.
"""

import pytest

from app.bcrp import bcrp_client
from app.catalog import metadata_catalog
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


# ---------------------------------------------------------------------------
# Series en puntos básicos (spreads): nivel con unidad «pbs», no porcentaje
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("nombre", "grupo"),
    [
        ("Spread - Bono soberano X (pbs)", "Tasas de interés: Spread (variación en pbs)"),
        ("Diferencial de rendimiento en puntos básicos", "Indicadores de riesgo"),
        ("Prima de riesgo país (pb)", "Indicadores de riesgo"),
    ],
)
def test_series_en_puntos_basicos_son_nivel_en_pbs(nombre, grupo):
    assert metadata_catalog._infer_value_kind(nombre, grupo) == "level"
    assert metadata_catalog._infer_unit(nombre, grupo, "") == "pbs"
    # Metadatos guardados por la versión anterior (en BD) se corrigen al leerlos.
    assert metadata_catalog.refine_unit_and_kind(nombre, grupo, "%", "monthly_pct") == ("pbs", "level")
    assert metadata_catalog.refine_unit_and_kind(nombre, grupo, "—", "monthly_pct") == ("pbs", "level")


def test_variaciones_porcentuales_no_se_confunden_con_pbs():
    assert metadata_catalog._infer_value_kind("Índice de precios (var% 12 meses)", "Inflación") == "annual_pct"
    assert metadata_catalog._infer_value_kind("Producto bruto interno (variación porcentual)", "PBI") == "monthly_pct"
    assert metadata_catalog._infer_unit("PBI (var%)", "Producción", "") == "%"


def test_spreads_embig_del_catalogo_son_nivel_en_pbs():
    cat = metadata_catalog.get_catalog()
    spreads = [m for m in cat._by_code.values() if "(pbs)" in m.name]
    if not spreads:
        pytest.skip("El catálogo cargado no contiene spreads en pbs")
    assert all(m.value_kind == "level" and m.unit == "pbs" for m in spreads)
