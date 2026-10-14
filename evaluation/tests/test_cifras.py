"""Pruebas de la extracción/contraste de cifras de OE4 (valores calculados a mano)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cifras import (  # noqa: E402
    clasificar, coincide, extraer_cifras, interpretar_numero, parsear_descripcion,
)


def _vals(texto):
    return [[l.valor for l in c.lecturas] for c in extraer_cifras(texto)]


def test_formatos_es_pe():
    assert [l.valor for l in interpretar_numero("3,75")] == [3.75]
    assert [l.valor for l in interpretar_numero("3.75")] == [3.75]
    assert [l.valor for l in interpretar_numero("1.234,5")] == [1234.5]
    assert [l.valor for l in interpretar_numero("1,234.5")] == [1234.5]
    assert [l.valor for l in interpretar_numero("−0,4")] == [-0.4]
    # Ambiguo: miles o decimal
    assert sorted(l.valor for l in interpretar_numero("3,750")) == [3.75, 3750.0]


def test_exclusiones_fechas_y_duraciones():
    t = ("En diciembre de 2024 la inflación a 12 meses fue 1,97 %, el 15 de marzo de 2023 "
         "subió 0,5 pp; periodo 2021-2024 y dato 2024-12. Serie PN01273PM, base 2021=100.")
    assert _vals(t) == [[1.97], [0.5]]
    cs = extraer_cifras(t)
    assert cs[0].unidad == "%" and cs[1].unidad.lower() == "pp"


def test_escala_millones():
    c = extraer_cifras("reservas por 78 mil millones de dólares")[0]
    assert c.escala == "mil millones"
    r = clasificar(c, [("ultimo", 78000.0)], 0.005)
    assert r["clase"] == "respaldada"


def test_regla_tolerancia():
    # 3,8 mostrado (d=1) vs 3.76 → |0.04| <= max(0.0188, 0.05) → coincide
    assert coincide(3.8, 3.76, 1, 0.005)
    # 3,9 vs 3.76 → 0.14 > 0.05 → no coincide
    assert not coincide(3.9, 3.76, 1, 0.005)


def test_clasificacion_tres_clases():
    refs = [("ultimo", 3.76), ("promedio", 120.0)]
    c_ok, c_inc, c_no = extraer_cifras("3,8 % y 125 y 47")
    assert clasificar(c_ok, refs, 0.005)["clase"] == "respaldada"
    assert clasificar(c_inc, refs, 0.005)["clase"] == "inconsistente"   # 4,2 % de error
    assert clasificar(c_no, refs, 0.005)["clase"] == "no_respaldada"


def test_parsear_descripciones():
    d = ("Entre 2024-01 y 2024-12, Tipo de cambio incrementó de 3.75 a 3.77 S/ por US$ "
         "(Δ +0.02). Máximo 3.80, mínimo 3.70, promedio 3.75.")
    tipo, s = parsear_descripcion(d)
    assert tipo == "evolucion" and s["first"] == "3.75" and s["change"] == "+0.02"
    tipo, s = parsear_descripcion("X expresa variación en % según BCRP. 7 de 12 períodos "
                                  "positivos; máxima +0.86%, mínima -0.30%.")
    assert tipo == "variacion" and s["pos"] == "7" and s["minpct"] == "-0.30"
    tipo, s = parsear_descripcion("Último valor de Tasa (2.5 %): 5.00 % (2024-12).")
    assert tipo == "puntual" and s["last"] == "5.00"


def test_plantilla_se_mantuvo():
    d = ("Entre 2024-12 y 2024-12, Tasas de interés del Banco Central de Reserva - Tasa de "
         "Referencia de la Política Monetaria se mantuvo en 5.00 — (Δ +0.00). Máximo 5.00, "
         "mínimo 5.00, promedio 5.00.")
    tipo, r = parsear_descripcion(d)
    assert tipo == "se_mantuvo"
    assert r == {"first": "5.00", "last": "5.00", "change": "+0.00", "max": "5.00",
                 "min": "5.00", "avg": "5.00"}
    d2 = ("Entre 2024-01 y 2024-01, PBI per cápita (variación porcentual) se mantuvo en 2.56 % "
          "(Δ +0.00). Máximo 2.56, mínimo 2.56, promedio 2.56.")
    assert parsear_descripcion(d2)[1]["first"] == "2.56"
