"""Genera de forma determinista ``data/golden_set_v2.jsonl`` (golden set v2).

Uso:  python evaluation/build_golden_set_v2.py

Composición:
- Las 70 instancias de v1 (``data/golden_set.jsonl``) se copian SIN CAMBIOS salvo
  ``split = "dev"``: su partición test se usó durante el ciclo de ajustes y ya no sirve
  como conjunto reservado.
- 150 instancias NUEVAS con ``split = "test"`` e ids ``t2_*`` (conjunto reservado para el
  informe final): canónicas 25, regionales 25, comparaciones 20, errores de escritura 15,
  ambiguas 15, conceptuales 30, fuera de dominio 20.

Reglas de anotación (las mismas de v1, ver ``build_golden_set.py``):
- Todo código existe en ``backend/data/BCRPData-metadata.csv``; grado 2 = serie idónea,
  grado 1 = alternativa aceptable (otra frecuencia, nivel vs. variación, total vs. componente).
  Se prefieren series vigentes (fin ≥ 2023); un periodo histórico solo se pide dentro de la
  cobertura de la serie (p. ej. hospedajes hasta 2019, exportaciones por departamento hasta
  2022). ``validate_golden_set.py --v2`` lo comprueba con las fechas del catálogo.
- ``respuesta_referencia`` no contiene cifras (se toman de la API durante la evaluación).
- Ambiguas: ``aclarar`` SOLO si la consulta admite varias lecturas con series distintas y
  ninguna domina (p. ej. un término que puede ser cotización o producción). Si existe una
  lectura dominante, ``responder`` con esa lectura y sus series.
- Fuera de dominio cercano (otro país, otra fuente): ``negarse`` cuando el catálogo del BCRP
  no publica el dato pedido (PBI de Argentina, inflación de Venezuela/Colombia, desempleo de
  España, crecimiento de China). Se evitaron a propósito los datos externos que el BCRP sí
  publica (p. ej. inflación de EE. UU., EMBIG de otros países, tipos de cambio de otras
  monedas): esos no son fuera de dominio.
- Sin llamadas a LLM ni embeddings: todo está escrito a mano a partir del catálogo.

Determinismo: no hay texto generado al azar; la semilla 42 (``config.yaml :: semilla``) solo
fija el orden en que se escriben las instancias test. El script se niega a escribir si una
instancia nueva es casi idéntica a una de v1 o a otra nueva (misma regla que el validador).
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

from common import eval_path, load_config  # noqa: E402
from validate_golden_set import find_near_duplicates, read_jsonl  # noqa: E402

ESTADO = "borrador_claude_pendiente_revision"
ORDEN_TIPOS = [
    "canonica", "regional", "comparacion", "conceptual", "ambigua", "typo", "fuera_de_dominio",
]
PREFIJO = {
    "canonica": "can", "regional": "reg", "comparacion": "cmp", "conceptual": "con",
    "ambigua": "amb", "typo": "typ", "fuera_de_dominio": "fdd",
}
C, E, PR = "ciudadano", "estudiante", "profesional"


def S(idoneas: list[str], aceptables: list[str] | None = None) -> list[dict]:
    """Series relevantes: idóneas (grado 2) y aceptables (grado 1)."""
    out = [{"codigo": c, "grado": 2} for c in idoneas]
    out += [{"codigo": c, "grado": 1} for c in (aceptables or [])]
    return out


def P(desde: str | None, hasta: str | None) -> dict:
    return {"desde": desde, "hasta": hasta}


def anio(y: int) -> dict:
    return P(f"{y}-01", f"{y}-12")


def mes(y: int, m: int) -> dict:
    return P(f"{y}-{m:02d}", f"{y}-{m:02d}")


G = "glossary:"
M = "methodology:"
NEG = "negarse"
RESP = "responder"
ACL = "aclarar"

# Campos: (tipo, texto, perfil, series, documentos, periodo, analisis, referencia, comportamiento)
NUEVAS: list[tuple] = [
    # ------------------------------------------------------------------ canónicas (25)
    ("canonica", "¿A cuánto ascendían las reservas internacionales netas al cierre de 2024?", C,
     S(["PN00027MM"], ["PN06481IM", "PD04650MD", "PM06103MA"]), [], mes(2024, 12), "dato_puntual",
     "Reporta el saldo de las RIN (millones de US$, PN00027MM) a dic-2024 según la API y explica "
     "que son activos en moneda extranjera que administra el BCRP.", RESP),
    ("canonica", "Crecimiento anual del crédito al sector privado entre 2023 y 2025", PR,
     S(["PN00539MM", "PN00507MM"], ["PN00504MM", "PN00535MM", "PN00520MM"]), [],
     P("2023-01", "2025-12"), "variacion",
     "Muestra la tasa de crecimiento anual del crédito de las sociedades de depósito al sector "
     "privado 2023–2025 y distingue tipo de cambio corriente y constante si corresponde.", RESP),
    ("canonica", "Saldo de los préstamos de consumo otorgados por bancos y cajas durante 2024", E,
     S(["PN00533MM"], ["PN00537MM", "PN00541MM"]), [], anio(2024), "evolucion",
     "Muestra el saldo del crédito de consumo (millones de S/, PN00533MM) mes a mes en 2024.",
     RESP),
    ("canonica", "¿Cuánto creció el crédito hipotecario a lo largo de 2025?", C,
     S(["PN00538MM"], ["PN00534MM", "PN00548MM"]), [], anio(2025), "variacion",
     "Muestra la tasa de crecimiento anual del crédito hipotecario (PN00538MM) en 2025 y explica "
     "en lenguaje sencillo qué significa.", RESP),
    ("canonica", "Evolución de la TAMN desde enero de 2022", PR,
     S(["PN07807NM"], ["PN07808NM"]), [], P("2022-01", None), "evolucion",
     "Muestra la tasa activa promedio en moneda nacional (TAMN, PN07807NM) desde ene-2022 hasta el "
     "último dato publicado.", RESP),
    ("canonica", "¿Qué interés pagaron en promedio los bancos por los depósitos en soles en 2024?", C,
     S(["PN07816NM"], ["PN07811NM", "PN07817NM"]), [], anio(2024), "evolucion",
     "Muestra la tasa pasiva promedio en moneda nacional (TIPMN, PN07816NM) en 2024 y aclara que es "
     "lo que en promedio pagan los bancos a los ahorristas.", RESP),
    ("canonica", "Variación a 12 meses de los términos de intercambio entre 2021 y 2024", PR,
     S(["PN38926BM"], ["PN38923BM", "PN40405BQ", "PM40039BA"]), [], P("2021-01", "2024-12"),
     "variacion",
     "Muestra la variación porcentual a 12 meses del índice de términos de intercambio "
     "(PN38926BM) 2021–2024 y la vincula con los precios de exportación.", RESP),
    ("canonica", "Saldo de la balanza comercial mes a mes en 2024", E,
     S(["PN38723BM"], ["PN39039BQ"]), [], anio(2024), "evolucion",
     "Muestra la balanza comercial mensual (millones de US$ FOB, PN38723BM) de 2024 y explica "
     "superávit/déficit.", RESP),
    ("canonica", "¿Cuánto importó el Perú en maquinaria y equipo (bienes de capital) en 2023 y 2024?", PR,
     S(["PN38721BM"], ["PN39037BQ", "PD37978BM"]), [], P("2023-01", "2024-12"), "evolucion",
     "Muestra las importaciones de bienes de capital (millones de US$ FOB, PN38721BM) 2023–2024.",
     RESP),
    ("canonica", "¿Cuánto se exportó en productos no tradicionales en 2025?", C,
     S(["PN38716BM"], ["PN39032BQ", "PD37972BM"]), [], anio(2025), "evolucion",
     "Muestra las exportaciones de productos no tradicionales (millones de US$ FOB, PN38716BM) "
     "en 2025 y menciona ejemplos como la agroexportación.", RESP),
    ("canonica", "Inflación subyacente anual, mes por mes en 2025", PR,
     S(["PN01279PM"], ["PN01277PM", "PN01278PM"]), [], anio(2025), "evolucion",
     "Muestra la inflación subyacente a 12 meses de Lima Metropolitana (PN01279PM) en 2025 y la "
     "distingue de la inflación total.", RESP),
    ("canonica", "Rendimiento del bono soberano peruano a 10 años en soles durante 2024", PR,
     S(["PD31895MM"], ["PD31893DD"]), [], anio(2024), "evolucion",
     "Muestra el rendimiento mensual del bono del gobierno a 10 años en soles (PD31895MM) en 2024.",
     RESP),
    ("canonica", "¿Qué crecimiento del PBI esperaban los analistas para los siguientes 12 meses durante 2024?", E,
     S(["PD38048AM"]), [], anio(2024), "evolucion",
     "Muestra la expectativa de crecimiento del PBI a 12 meses de la encuesta del BCRP "
     "(PD38048AM) en 2024 y aclara que es una expectativa, no un dato observado.", RESP),
    ("canonica", "Índice de expectativas empresariales sobre la economía a 3 meses en 2025", E,
     S(["PD38045AM"], ["PD37981AM"]), [], anio(2025), "evolucion",
     "Muestra el índice de expectativas de la economía a 3 meses (PD38045AM) en 2025 y explica "
     "que 50 separa el optimismo del pesimismo.", RESP),
    ("canonica", "¿Cuánto creció la industria manufacturera cada mes de 2024 frente al año anterior?", E,
     S(["PN01720AM"], ["PN01762AM", "PN01722AM"]), [], anio(2024), "variacion",
     "Muestra la variación porcentual interanual del PBI manufacturero (PN01720AM) en 2024.", RESP),
    ("canonica", "¿Cómo le fue al sector agropecuario en 2023? Quiero la variación interanual de cada mes", C,
     S(["PN01713AM"], ["PN01806AM", "PN01755AM"]), [], anio(2023), "variacion",
     "Muestra la variación interanual del PBI agropecuario (PN01713AM) mes a mes en 2023.", RESP),
    ("canonica", "Número de puestos de trabajo formales en el Perú entre 2019 y 2024", C,
     S(["PN31879GM"], ["PN31880GM", "PN31881GM"]), [], P("2019-01", "2024-12"), "evolucion",
     "Muestra los puestos de trabajo del sector formal (miles, PN31879GM) 2019–2024, incluida la "
     "caída de 2020.", RESP),
    ("canonica", "Tasa de desempleo femenina en Lima Metropolitana durante 2024", E,
     S(["PN38065GM"], ["PN38063GM"]), [], anio(2024), "evolucion",
     "Muestra la tasa de desempleo de mujeres en Lima Metropolitana (promedio móvil de tres meses, "
     "PN38065GM) en 2024.", RESP),
    ("canonica", "Precio internacional del oro por onza entre 2020 y 2025", C,
     S(["PN01654XM"], ["PD04704XD", "PM05570XA"]), [], P("2020-01", "2025-12"), "evolucion",
     "Muestra la cotización del oro (US$ por onza troy, PN01654XM) 2020–2025; no confundir con la "
     "producción de oro.", RESP),
    ("canonica", "¿Cuál fue el precio promedio del petróleo WTI en junio de 2022?", C,
     S(["PN01660XM"], ["PD04705XD", "PM05576XA"]), [], mes(2022, 6), "dato_puntual",
     "Reporta la cotización promedio del petróleo WTI (US$ por barril, PN01660XM) de jun-2022 "
     "desde la API.", RESP),
    ("canonica", "Deuda pública como porcentaje del PBI desde 2015", C,
     S(["PN03432FQ"], ["PM10188FA", "PN03371FQ"]), [], P("2015-01", None), "evolucion",
     "Muestra el saldo de la deuda del sector público no financiero en % del PBI (trimestral, "
     "PN03432FQ) desde 2015.", RESP),
    ("canonica", "Resultado económico del sector público no financiero en porcentaje del PBI, 2020-2025", PR,
     S(["PN03095FQ"], ["PN02460FQ", "PN03038FQ", "PN02218FM"]), [], P("2020-01", "2025-12"),
     "evolucion",
     "Muestra el resultado económico del SPNF en % del PBI (PN03095FQ) 2020–2025 y explica que "
     "un valor negativo es déficit fiscal.", RESP),
    ("canonica", "Índice del tipo de cambio real multilateral de 2023 a 2025", E,
     S(["PN01259PM"], ["PN01261PM", "PN01251PM", "PM05288PA"]), [], P("2023-01", "2025-12"),
     "evolucion",
     "Muestra el índice de tipo de cambio real multilateral (2009=100, PN01259PM) 2023–2025 y lo "
     "distingue del tipo de cambio nominal.", RESP),
    ("canonica", "Variación a 12 meses del circulante en 2024", E,
     S(["PN00482MM", "PN00180MM"], ["PN00480MM", "PN00178MM"]), [], anio(2024), "variacion",
     "Muestra la variación a 12 meses del circulante (PN00482MM o PN00180MM) en 2024.", RESP),
    ("canonica", "¿Cómo se movió el diferencial EMBIG del Perú en 2025?", PR,
     S(["PN01129XM"], ["PD04709XD"]), [], anio(2025), "evolucion",
     "Muestra el diferencial de rendimientos EMBIG del Perú (PN01129XM) en 2025 y lo explica como "
     "medida de riesgo país.", RESP),

    # ------------------------------------------------------------------ regionales (25)
    ("regional", "¿Cuánta plata se extrajo en Pasco durante 2024?", C,
     S(["RD13010DM"], ["RD14321DQ", "RD15575DA"]), [], anio(2024), "evolucion",
     "Muestra la producción de plata de Pasco (kg.f, RD13010DM) en 2024.", RESP),
    ("regional", "Zinc extraído por la minería de Áncash durante 2023", E,
     S(["RD13030DM"], ["RD14341DQ", "RD15595DA"]), [], anio(2023), "evolucion",
     "Muestra la producción de zinc de Áncash (tm.f, RD13030DM) en 2023.", RESP),
    ("regional", "Oro producido en el departamento de Arequipa de 2022 a 2024", C,
     S(["RD12981DM"], ["RD14292DQ", "RD15546DA"]), [], P("2022-01", "2024-12"), "evolucion",
     "Muestra la producción de oro de Arequipa (grs.f, RD12981DM) 2022–2024.", RESP),
    ("regional", "¿Cómo varió mes a mes el cobre producido en el Cusco en 2025?", E,
     S(["RD12957DM"], ["RD14268DQ", "RD15522DA"]), [], anio(2025), "evolucion",
     "Muestra la producción mensual de cobre del Cusco (tm.f, RD12957DM) en 2025; no es la "
     "cotización internacional.", RESP),
    ("regional", "Molibdeno producido en Moquegua entre 2021 y 2025", PR,
     S(["RD12976DM"], ["RD14287DQ", "RD15541DA"]), [], P("2021-01", "2025-12"), "evolucion",
     "Muestra la producción de molibdeno de Moquegua (tm.f, RD12976DM) 2021–2025.", RESP),
    ("regional", "Toneladas de plomo extraídas en Junín, año 2024", C,
     S(["RD13022DM"], ["RD14333DQ", "RD15587DA"]), [], anio(2024), "evolucion",
     "Muestra la producción de plomo de Junín (tm.f, RD13022DM) en 2024.", RESP),
    ("regional", "Producción aurífera de Puno en 2023", E,
     S(["RD12994DM"], ["RD14305DQ", "RD15559DA"]), [], anio(2023), "evolucion",
     "Muestra la producción de oro de Puno (grs.f, RD12994DM) en 2023.", RESP),
    ("regional", "Evolución de la producción de oro en Madre de Dios desde 2018", PR,
     S(["RD12991DM"], ["RD14302DQ", "RD15556DA"]), [], P("2018-01", None), "evolucion",
     "Muestra la producción de oro de Madre de Dios (grs.f, RD12991DM) desde 2018; puede advertir "
     "que la serie solo recoge la producción registrada.", RESP),
    ("regional", "Desembarque de anchoveta en los puertos de Áncash durante 2024", PR,
     S(["RD12924DM"], ["RD14235DQ", "RD15489DA", "RD12926DM"]), [], anio(2024), "evolucion",
     "Muestra el desembarque de anchoveta para harina y aceite en Áncash, total de puertos "
     "(toneladas, RD12924DM), en 2024 y su estacionalidad por temporadas de pesca.", RESP),
    ("regional", "¿Cuánta anchoveta se desembarcó en Piura en 2023?", C,
     S(["RD12917DM"], ["RD14228DQ", "RD15482DA"]), [], anio(2023), "evolucion",
     "Muestra el desembarque de anchoveta en los puertos de Piura (RD12917DM) en 2023.", RESP),
    ("regional", "Generación eléctrica de Huancavelica en GWh durante 2024", E,
     S(["RD13050DM"], ["RD14361DQ", "RD13075DM"]), [], anio(2024), "evolucion",
     "Muestra la producción de electricidad de Huancavelica (GWh, RD13050DM) en 2024.", RESP),
    ("regional", "Variación anual de la producción de electricidad en Piura en 2025", PR,
     S(["RD13086DM"], ["RD13061DM"]), [], anio(2025), "variacion",
     "Muestra la variación porcentual anual de la producción de electricidad de Piura (RD13086DM) "
     "en 2025.", RESP),
    ("regional", "Créditos del sistema financiero en Arequipa durante 2024", C,
     S(["RD13571DM"], ["RD13569DM", "RD14882DQ"]), [], anio(2024), "evolucion",
     "Muestra el crédito directo total del sistema financiero en Arequipa (millones de S/, "
     "RD13571DM) en 2024.", RESP),
    ("regional", "Préstamos en moneda nacional en La Libertad entre 2022 y 2025", E,
     S(["RD13596DM"], ["RD13598DM", "RD14907DQ"]), [], P("2022-01", "2025-12"), "evolucion",
     "Muestra el crédito directo en moneda nacional de La Libertad (RD13596DM) 2022–2025.", RESP),
    ("regional", "Depósitos totales del sistema financiero en el Cusco de 2023 a 2025", PR,
     S(["RD13661DM"], ["RD13659DM", "RD14972DQ"]), [], P("2023-01", "2025-12"), "evolucion",
     "Muestra los depósitos totales del sistema financiero en el Cusco (millones de S/, "
     "RD13661DM) 2023–2025.", RESP),
    ("regional", "Saldo de depósitos en moneda extranjera en Junín a diciembre de 2024", C,
     S(["RD13672DM"], ["RD13673DM", "RD14983DQ"]), [], mes(2024, 12), "dato_puntual",
     "Reporta el saldo de depósitos en moneda extranjera de Junín (millones de S/, RD13672DM) a "
     "dic-2024.", RESP),
    ("regional", "IGV interno que recaudó la SUNAT en Arequipa durante 2024", PR,
     S(["RD13885DM"], ["RD13912DM", "RD15196DQ"]), [], anio(2024), "evolucion",
     "Muestra el IGV interno recaudado por la SUNAT en Arequipa (millones de S/, RD13885DM) en "
     "2024.", RESP),
    ("regional", "Impuesto a la renta recaudado en Lima Metropolitana durante 2023", E,
     S(["RD13842DM"], ["RD13869DM", "RD15153DQ"]), [], anio(2023), "evolucion",
     "Muestra el impuesto a la renta recaudado por la SUNAT en Lima Metropolitana (RD13842DM) en "
     "2023.", RESP),
    ("regional", "Tributos internos recaudados por la SUNAT en el Cusco en 2025", C,
     S(["RD13781DM"], ["RD13808DM", "RD15092DQ"]), [], anio(2025), "evolucion",
     "Muestra los tributos internos recaudados en el Cusco (millones de S/, RD13781DM) en 2025.",
     RESP),
    ("regional", "Afiliados activos a las AFP en Piura desde 2020", E,
     S(["RD13735DM"], ["RD15046DQ", "RD16300DA"]), [], P("2020-01", None), "evolucion",
     "Muestra el número de afiliados activos al Sistema Privado de Pensiones en Piura "
     "(RD13735DM) desde 2020.", RESP),
    ("regional", "Inversión bruta fija del gobierno regional del Cusco en 2024", PR,
     S(["RD14150DM"], ["RD15461DQ"]), [], anio(2024), "evolucion",
     "Muestra la inversión bruta fija del gobierno regional del Cusco (millones de S/, RD14150DM) "
     "en 2024.", RESP),
    ("regional", "Gasto no financiero del gobierno regional de Cajamarca durante 2024", E,
     S(["RD14043DM"], ["RD14070DM", "RD15354DQ"]), [], anio(2024), "evolucion",
     "Muestra el gasto no financiero del gobierno regional de Cajamarca (RD14043DM) en 2024.",
     RESP),
    ("regional", "Arribos de visitantes extranjeros a establecimientos de hospedaje en Arequipa, 2017-2019", C,
     S(["RD13346DM"], ["RD13344DM", "RD14657DQ"]), [], P("2017-01", "2019-12"), "evolucion",
     "Muestra los arribos de extranjeros a hospedajes de Arequipa (RD13346DM) 2017–2019 y advierte "
     "que la serie se publica solo hasta 2019.", RESP),
    ("regional", "Exportaciones del departamento de Ica de 2019 a 2022", E,
     S(["RD38095BM"], ["RD40422BQ", "RD40916BA"]), [], P("2019-01", "2022-12"), "evolucion",
     "Muestra las exportaciones FOB de Ica (millones de US$, RD38095BM) 2019–2022 y advierte que "
     "la serie departamental llega hasta 2022.", RESP),
    ("regional", "Hierro producido en Ica durante 2024", PR,
     S(["RD12971DM"], ["RD12970DM", "RD14282DQ"]), [], anio(2024), "evolucion",
     "Muestra la producción de hierro de Ica (tm.f, RD12971DM) en 2024; Ica concentra casi toda "
     "la producción nacional.", RESP),

    # ------------------------------------------------------------------ comparaciones (20)
    ("comparacion", "Cotización del cobre frente a la del oro, 2020-2025", PR,
     S(["PN01652XM", "PN01654XM"], ["PD04701XD", "PD04704XD"]), [], P("2020-01", "2025-12"),
     "comparacion",
     "Compara las cotizaciones del cobre (¢US$/lb) y del oro (US$/oz) 2020–2025; como las unidades "
     "difieren, conviene un índice base 100 o ejes separados.", RESP),
    ("comparacion", "Exportaciones tradicionales y no tradicionales entre 2023 y 2025", E,
     S(["PN38715BM", "PN38716BM"], ["PN39031BQ", "PN39032BQ"]), [], P("2023-01", "2025-12"),
     "comparacion",
     "Compara las exportaciones de productos tradicionales y no tradicionales (millones de US$ "
     "FOB) 2023–2025.", RESP),
    ("comparacion", "Diferencia entre la tasa activa y la pasiva en soles desde 2022", PR,
     S(["PN07807NM", "PN07816NM"], ["PN07808NM", "PN07817NM"]), [], P("2022-01", None),
     "comparacion",
     "Compara la TAMN y la TIPMN desde 2022 y comenta el margen (spread) entre ambas.", RESP),
    ("comparacion", "¿La tasa interbancaria siguió a la tasa de referencia en 2023 y 2024?", E,
     S(["PN07819NM", "PD04722MM"], ["PD04692MD", "PD12301MD"]), [], P("2023-01", "2024-12"),
     "comparacion",
     "Compara la tasa interbancaria en soles con la tasa de referencia 2023–2024 y comenta su "
     "cercanía, sin afirmar causalidad no respaldada.", RESP),
    ("comparacion", "¿Qué tan lejos estuvo la inflación subyacente de la inflación total entre 2022 y 2025?", C,
     S(["PN01273PM", "PN01279PM"], ["PN01277PM", "PN01271PM"]), [], P("2022-01", "2025-12"),
     "comparacion",
     "Compara la inflación total y la subyacente a 12 meses de Lima Metropolitana 2022–2025.",
     RESP),
    ("comparacion", "Términos de intercambio y precio del cobre desde 2015", PR,
     S(["PN38923BM", "PN01652XM"], ["PN38926BM", "PD04701XD"]), [], P("2015-01", None),
     "comparacion",
     "Compara el índice de términos de intercambio con la cotización del cobre desde 2015.", RESP),
    ("comparacion", "Crecimiento del crédito en soles versus en dólares, 2022-2025", PR,
     S(["PN00498MM", "PN00501MM"], ["PN00514MM", "PN00517MM"]), [], P("2022-01", "2025-12"),
     "comparacion",
     "Compara la variación a 12 meses del crédito al sector privado en moneda nacional y en "
     "moneda extranjera 2022–2025.", RESP),
    ("comparacion", "Minería e hidrocarburos frente a manufactura: crecimiento interanual en 2024", E,
     S(["PN01717AM", "PN01720AM"], ["PN01759AM", "PN01762AM"]), [], anio(2024), "comparacion",
     "Compara la variación interanual del PBI de minería e hidrocarburos y de manufactura en 2024.",
     RESP),
    ("comparacion", "Desempleo de hombres y de mujeres en Lima, 2023-2025", C,
     S(["PN38064GM", "PN38065GM"], ["PN38063GM"]), [], P("2023-01", "2025-12"), "comparacion",
     "Compara la tasa de desempleo de hombres y de mujeres en Lima Metropolitana 2023–2025.", RESP),
    ("comparacion", "Producción de plata de Junín comparada con la de Lima en 2024", E,
     S(["RD13006DM", "RD13008DM"], ["RD14317DQ", "RD14319DQ"]), [], anio(2024), "comparacion",
     "Compara la producción de plata (kg.f) de Junín y Lima en 2024.", RESP),
    ("comparacion", "Electricidad generada en Lima versus Huancavelica durante 2023", C,
     S(["RD13056DM", "RD13050DM"], ["RD14367DQ", "RD14361DQ"]), [], anio(2023), "comparacion",
     "Compara la producción de electricidad (GWh) de Lima y Huancavelica en 2023.", RESP),
    ("comparacion", "¿Hay más depósitos que créditos en Arequipa? Datos de 2024", PR,
     S(["RD13649DM", "RD13571DM"], ["RD14960DQ", "RD14882DQ"]), [], anio(2024), "comparacion",
     "Compara los depósitos totales y el crédito directo total en Arequipa en 2024.", RESP),
    ("comparacion", "Precio del dólar y del euro en soles durante 2024", C,
     S(["PN01207PM", "PN01235PM"], ["PN01234PM", "PD04647PD", "PD04648PD"]), [], anio(2024),
     "comparacion",
     "Compara el tipo de cambio sol/dólar (interbancario promedio) y sol/euro en 2024.", RESP),
    ("comparacion", "Importaciones de insumos y de bienes de capital de 2022 a 2024", E,
     S(["PN38720BM", "PN38721BM"], ["PN39036BQ", "PN39037BQ"]), [], P("2022-01", "2024-12"),
     "comparacion",
     "Compara las importaciones de insumos y de bienes de capital (millones de US$ FOB) "
     "2022–2024.", RESP),
    ("comparacion", "Tipo de cambio esperado a 12 meses frente al tipo de cambio observado en 2024", PR,
     S(["PD38049AM", "PN01207PM"], ["PN01216PM"]), [], anio(2024), "comparacion",
     "Compara la expectativa de tipo de cambio a 12 meses de la encuesta del BCRP con el tipo de "
     "cambio interbancario observado en 2024.", RESP),
    ("comparacion", "Emisión primaria y liquidez en soles: variación a 12 meses en 2023-2025", E,
     S(["PN00488MM", "PN00189MM"], ["PN00491MM", "PN00187MM", "PN00486MM"]), [],
     P("2023-01", "2025-12"), "comparacion",
     "Compara la variación a 12 meses de la emisión primaria y de la liquidez en soles "
     "2023–2025.", RESP),
    ("comparacion", "Reservas internacionales netas frente a la posición de cambio del BCRP, 2023-2025", C,
     S(["PN00027MM", "PN06483IM"], ["PN06481IM", "PD04650MD", "PD04649MD"]), [],
     P("2023-01", "2025-12"), "comparacion",
     "Compara las RIN con la posición de cambio del BCRP (millones de US$) 2023–2025 y explica la "
     "diferencia entre ambas.", RESP),
    ("comparacion", "Producción nacional de cobre y su precio internacional en 2024", E,
     S(["PN01873AM", "PN01652XM"], ["RD12951DM", "PD04701XD"]), [], anio(2024), "comparacion",
     "Compara la producción nacional de cobre (miles de toneladas) con la cotización del cobre en "
     "2024.", RESP),
    ("comparacion", "Desembarque de anchoveta: Áncash frente a Lima en 2023", C,
     S(["RD12924DM", "RD12930DM"], ["RD14235DQ", "RD14241DQ"]), [], anio(2023), "comparacion",
     "Compara el desembarque de anchoveta en los puertos de Áncash y de Lima en 2023.", RESP),
    ("comparacion", "Inversión de los gobiernos regionales de Arequipa y La Libertad en 2024", C,
     S(["RD14147DM", "RD14155DM"], ["RD15458DQ", "RD15466DQ"]), [], anio(2024), "comparacion",
     "Compara la inversión bruta fija de los gobiernos regionales de Arequipa y La Libertad en "
     "2024.", RESP),

    # ------------------------------------------------------------------ conceptuales (30)
    ("conceptual", "¿Qué mide el PBI y qué significa que crezca en términos reales?", E, [],
     [G + "pbi_producto_bruto_interno", M + "como_interpretar_variaciones_porcentuales"], None, None,
     "El PBI es el valor de los bienes y servicios finales producidos en un periodo; crecer en "
     "términos reales significa aumentar la producción descontando la inflación.", RESP),
    ("conceptual", "¿Para qué sirve una media móvil al analizar datos económicos?", E, [],
     [G + "media_movil"], None, None,
     "Promedia una ventana de periodos (p. ej. 3 o 12 meses) para suavizar el ruido y ver la "
     "tendencia de fondo.", RESP),
    ("conceptual", "Si una serie está en índice base 100 y hoy marca 115, ¿qué significa?", E, [],
     [G + "indice_base_100"], None, None,
     "Que el valor está 15 % por encima del periodo base; el índice base 100 permite comparar "
     "cambios relativos entre series de unidades distintas.", RESP),
    ("conceptual", "¿Por qué el BCRP encuesta a las empresas sobre sus expectativas?", PR, [],
     [G + "expectativas"], None, None,
     "Porque las expectativas de inflación y de actividad influyen en las decisiones de precios e "
     "inversión; el BCRP las mide con encuestas periódicas.", RESP),
    ("conceptual", "¿Qué diferencia hay entre el circulante y la liquidez total de la economía?", PR, [],
     [G + "liquidez"], None, None,
     "El circulante son los billetes y monedas en poder del público; la liquidez total suma "
     "además los depósitos y otros pasivos del sistema, en soles y dólares.", RESP),
    ("conceptual", "¿Cómo se financia un déficit fiscal y por qué se mide en porcentaje del PBI?", PR, [],
     [G + "deficit_fiscal"], None, None,
     "Se financia con endeudamiento; se expresa en % del PBI para dimensionar su sostenibilidad "
     "respecto al tamaño de la economía.", RESP),
    ("conceptual", "¿Qué significa que el Perú tenga superávit en su balanza comercial?", C, [],
     [G + "balanza_comercial"], None, None,
     "Que el valor de lo exportado supera al de lo importado, lo que aporta divisas al país.",
     RESP),
    ("conceptual", "¿Qué indicadores publica el BCRP por departamento?", C, [],
     [M + "desagregacion_geografica_en_el_bcrp"], None, None,
     "Producción minera, electricidad, crédito y depósitos, turismo, recaudación de la SUNAT, "
     "exportaciones, gasto e inversión pública y afiliados al SPP; la inflación, el tipo de cambio "
     "y la tasa de referencia son solo nacionales.", RESP),
    ("conceptual", "¿Por qué las series de inflación del BCRP corresponden solo a Lima Metropolitana?", E, [],
     [G + "ipc_indice_de_precios_al_consumidor", M + "desagregacion_geografica_en_el_bcrp",
      M + "meta_de_inflacion_del_bcrp"], None, None,
     "Porque la inflación de referencia se mide con el IPC de Lima Metropolitana; el catálogo del "
     "BCRP no publica IPC por departamento.", RESP),
    ("conceptual", "¿Cuál es el rango meta de inflación del BCRP y desde qué año se aplica?", C, [],
     [M + "meta_de_inflacion_del_bcrp", G + "inflacion"], None, None,
     "Meta de 2 % anual con rango de tolerancia de 1 % a 3 %, bajo el esquema de metas explícitas "
     "de inflación vigente desde 2002.", RESP),
    ("conceptual", "¿Qué pasa con los préstamos cuando el BCRP sube la tasa de referencia?", C, [],
     [G + "tasa_de_referencia", G + "politica_monetaria"], None, None,
     "Suben las tasas interbancarias y, con rezago, las de créditos y depósitos; el crédito se "
     "encarece y se modera la demanda para contener la inflación.", RESP),
    ("conceptual", "¿Qué instrumentos usa el banco central en su política monetaria además de la tasa de interés?", PR, [],
     [G + "politica_monetaria", G + "encaje", G + "tasa_de_referencia"], None, None,
     "Además de la tasa de referencia, usa encajes en soles y dólares y operaciones de liquidez; "
     "todo dentro del esquema de metas de inflación.", RESP),
    ("conceptual", "¿Cuántos trimestres de caída del PBI se necesitan para hablar de recesión?", C, [],
     [G + "recesion", G + "pbi_producto_bruto_interno"], None, None,
     "Suele definirse como dos trimestres consecutivos de contracción del PBI.", RESP),
    ("conceptual", "¿Por qué la estanflación es tan difícil de manejar para un banco central?", PR, [],
     [G + "estanflacion", G + "politica_monetaria"], None, None,
     "Porque subir tasas para frenar la inflación enfría aún más una economía que ya no crece.",
     RESP),
    ("conceptual", "Si el IPC subió 0,5 % en un mes, ¿eso equivale a una inflación anual de 0,5 %?", E, [],
     [G + "variacion_mensual", G + "variacion_interanual",
      M + "como_interpretar_variaciones_porcentuales"], None, None,
     "No: es una variación mensual; la inflación anual compara con el mismo mes del año previo "
     "(variación interanual).", RESP),
    ("conceptual", "¿Por qué algunas series suben siempre en diciembre y cómo se corrige ese efecto?", E, [],
     [G + "desestacionalizacion"], None, None,
     "Por efectos estacionales (campañas, calendario); la desestacionalización los elimina para "
     "ver la tendencia.", RESP),
    ("conceptual", "¿Qué significa que el riesgo país suba 50 puntos básicos?", PR, [],
     [G + "riesgo_pais"], None, None,
     "Que el sobrecosto de endeudamiento del país frente al bono de referencia (spread EMBIG) "
     "aumentó medio punto porcentual.", RESP),
    ("conceptual", "¿De qué manera las reservas internacionales protegen al país en una crisis?", C, [],
     [G + "reservas_internacionales_netas_rin", M + "rol_del_tipo_de_cambio_en_peru"], None, None,
     "Son un colchón en moneda extranjera que permite al BCRP atender choques y reducir la "
     "volatilidad cambiaria.", RESP),
    ("conceptual", "¿Por qué en el Perú una parte de los préstamos se otorga en dólares?", E, [],
     [M + "sol_como_moneda_y_dolarizacion"], None, None,
     "Por la dolarización parcial de la economía; el BCRP la monitorea y usa encajes "
     "diferenciados para reducir sus riesgos.", RESP),
    ("conceptual", "¿Qué riesgo corre una familia endeudada en dólares si sube el tipo de cambio?", C, [],
     [G + "tipo_de_cambio", M + "sol_como_moneda_y_dolarizacion"], None, None,
     "Si gana en soles, su deuda en dólares le cuesta más soles cuando sube el tipo de cambio "
     "(riesgo cambiario).", RESP),
    ("conceptual", "¿Cuáles son los principales productos que exporta el Perú?", E, [],
     [M + "principales_exportaciones_del_peru"], None, None,
     "Minerales (sobre todo cobre y oro), productos tradicionales como harina de pescado y "
     "agroexportaciones no tradicionales.", RESP),
    ("conceptual", "¿Para qué compra o vende dólares el BCRP en el mercado cambiario?", PR, [],
     [M + "rol_del_tipo_de_cambio_en_peru", G + "tipo_de_cambio"], None, None,
     "Para reducir la volatilidad excesiva del tipo de cambio dentro de una flotación "
     "administrada, sin fijar un nivel.", RESP),
    ("conceptual", "¿Con cuánto retraso se publica el PBI de un mes?", C, [],
     [M + "frecuencia_y_rezago_de_publicacion_de_los_datos_del_bcrp"], None, None,
     "El PBI mensual se publica con alrededor de dos meses de rezago.", RESP),
    ("conceptual", "¿Cada cuánto se actualizan el tipo de cambio y las tasas en BCRPData?", PR, [],
     [M + "frecuencia_y_rezago_de_publicacion_de_los_datos_del_bcrp", G + "tipo_de_cambio"],
     None, None,
     "Tienen frecuencia diaria (además de promedios mensuales), a diferencia de indicadores "
     "mensuales o trimestrales.", RESP),
    ("conceptual", "¿Cómo llega el dinero de la minería a los gobiernos regionales?", C, [],
     [G + "canon_minero"], None, None,
     "Mediante el canon minero (y regalías), que transfiere parte de los ingresos mineros a "
     "gobiernos regionales y locales.", RESP),
    ("conceptual", "¿Por qué el encaje en dólares suele ser distinto al encaje en soles?", PR, [],
     [G + "encaje", M + "sol_como_moneda_y_dolarizacion"], None, None,
     "El BCRP usa encajes diferenciados como herramienta macroprudencial para reducir los riesgos "
     "de la dolarización financiera.", RESP),
    ("conceptual", "¿Qué productos y servicios incluye la canasta del IPC?", C, [],
     [G + "ipc_indice_de_precios_al_consumidor"], None, None,
     "Una canasta representativa del consumo de los hogares (alimentos, vivienda, transporte, "
     "servicios...) cuyo costo se mide cada mes.", RESP),
    ("conceptual", "¿En qué se diferencia el PBI nominal del PBI real?", E, [],
     [G + "pbi_producto_bruto_interno", M + "como_interpretar_variaciones_porcentuales"], None, None,
     "El nominal se valora a precios corrientes; el real a precios constantes, por lo que su "
     "variación descuenta la inflación.", RESP),
    ("conceptual", "¿Un déficit en la balanza comercial siempre es una mala noticia?", E, [],
     [G + "balanza_comercial"], None, None,
     "No necesariamente: indica que se importa más de lo que se exporta (p. ej. por importación "
     "de bienes de capital); hay que verlo dentro de la balanza de pagos.", RESP),
    ("conceptual", "¿Por qué los términos de intercambio influyen en la cantidad de dólares que entran al país?", PR, [],
     [G + "terminos_de_intercambio", M + "principales_exportaciones_del_peru"], None, None,
     "Porque reflejan el precio de lo que el Perú exporta (sobre todo metales) frente a lo que "
     "importa; si mejoran, ingresan más divisas.", RESP),

    # ------------------------------------------------------------------ ambiguas (15)
    ("ambigua", "oro", E,
     S([], ["PN01654XM", "PN01876AM", "RD12978DM"]), [], None, None,
     "Pide aclarar si interesa la cotización internacional del oro o su producción (nacional o "
     "por departamento), ofreciendo ambas opciones del catálogo.", ACL),
    ("ambigua", "deuda", PR,
     S([], ["PN03432FQ", "PN03371FQ", "PN00535MM"]), [], None, None,
     "Pide aclarar si se refiere a la deuda pública (saldo o % del PBI) o al endeudamiento del "
     "sector privado con el sistema financiero.", ACL),
    ("ambigua", "liquidez", PR,
     S([], ["PN00187MM", "PN00193MM", "PN06478IM"]), [], None, None,
     "Pide aclarar si interesa la liquidez del sistema (agregado monetario en soles o total) o la "
     "liquidez internacional del BCRP.", ACL),
    ("ambigua", "Producción en Cajamarca", C,
     S([], ["RD12983DM", "RD12956DM", "RD13001DM", "RD13048DM"]), [], None, None,
     "Pide aclarar qué producción (oro, cobre, plata, electricidad) ofreciendo las series "
     "departamentales disponibles; no existe un PBI mensual departamental.", ACL),
    ("ambigua", "inversión", E,
     S([], ["PN02522AQ", "PN02523AQ", "PD37982GM"]), [], None, None,
     "Pide aclarar si interesa la inversión privada, la pública o la minera; no da consejos de "
     "inversión personal.", ACL),
    ("ambigua", "tasa", C,
     S([], ["PD04722MM", "PN38063GM", "PN07807NM", "PN07819NM"]), [], None, None,
     "Pide aclarar a qué tasa se refiere (referencia, desempleo, activa, interbancaria) ofreciendo "
     "opciones.", ACL),
    ("ambigua", "¿Cómo va el empleo?", C,
     S(["PN31879GM", "PN38063GM", "PN38051GM"], ["PN31880GM", "PN38061GM"]), [], None, "panorama",
     "Responde con un panorama del mercado laboral: puestos de trabajo formales y desempleo y "
     "ocupación en Lima Metropolitana, indicando el alcance geográfico de cada serie.", RESP),
    ("ambigua", "la bolsa", E,
     S(["PN01142MM"], ["PD38026MD", "PD04694MD"]), [], None, "evolucion",
     "Asume la lectura dominante (Índice General de la Bolsa de Valores de Lima) y lo indica.",
     RESP),
    ("ambigua", "euro", C,
     S(["PN01235PM"], ["PD04647PD", "PD04648PD", "PM05290PA"]), [], None, "evolucion",
     "Asume la lectura dominante (tipo de cambio en soles por euro) y lo indica.", RESP),
    ("ambigua", "¿Las cosas están más caras que hace un año?", C,
     S(["PN01273PM"], ["PN01271PM", "PN01277PM"]), [], None, "evolucion",
     "Interpreta la pregunta como inflación a 12 meses (IPC de Lima Metropolitana) y la muestra.",
     RESP),
    ("ambigua", "minería", PR,
     S(["PN01717AM"], ["PN01759AM", "PN01872AM", "PN01718AM"]), [], None, "evolucion",
     "Asume la lectura dominante (crecimiento del PBI de minería e hidrocarburos) y ofrece "
     "precisar por metal o departamento.", RESP),
    ("ambigua", "pesca", E,
     S(["PN01716AM"], ["PN01758AM", "PN01846AM", "PN01848AM"]), [], None, "evolucion",
     "Asume la lectura dominante (crecimiento interanual del PBI pesca) y ofrece precisar "
     "(anchoveta, desembarque por puerto).", RESP),
    ("ambigua", "construcción", PR,
     S(["PN01724AM"], ["PN01766AM", "PD37967GM"]), [], None, "evolucion",
     "Asume la lectura dominante (variación interanual del PBI construcción) y puede complementar "
     "con el consumo interno de cemento.", RESP),
    ("ambigua", "precios de los metales", PR,
     S(["PN01652XM", "PN01654XM", "PN01657XM", "PN01655XM"],
       ["PD04701XD", "PD04704XD", "PD04703XD", "PD04702XD"]), [], None, "panorama",
     "Muestra un panorama de las cotizaciones de los principales metales (cobre, oro, zinc, plata).",
     RESP),
    ("ambigua", "sueldo mínimo", E,
     S(["PN02124PM"], ["PN37695PM", "PN02125PM"]), [], None, "evolucion",
     "Asume la Remuneración Mínima Vital nominal (S/) y puede mencionar su valor real.", RESP),

    # ------------------------------------------------------------------ errores de escritura (15)
    ("typo", "tasa de desenpleo en lima 2024", C,
     S(["PN38063GM"], ["PN38065GM", "PN38064GM"]), [], anio(2024), "evolucion",
     "Igual que la consulta bien escrita: tasa de desempleo de Lima Metropolitana en 2024.", RESP),
    ("typo", "tasa de desempleo jovens de 14 a 24 años", E,
     S(["PN38066GM"], ["PN38063GM"]), [], None, "evolucion",
     "Muestra la tasa de desempleo de 14 a 24 años en Lima Metropolitana.", RESP),
    ("typo", "esportaciones tradisionales 2024", E,
     S(["PN38715BM"], ["PN39031BQ", "PN38714BM"]), [], anio(2024), "evolucion",
     "Muestra las exportaciones de productos tradicionales (millones de US$ FOB) de 2024.", RESP),
    ("typo", "cuanto cobre se esporto en dolares el 2025", PR,
     S(["PN38782BM"], ["PN38781BM", "PN38714BM"]), [], anio(2025), "evolucion",
     "Muestra el valor de las exportaciones de cobre (millones de US$ FOB) en 2025; no la "
     "producción ni la cotización.", RESP),
    ("typo", "inflacoin subyacente 2023", PR,
     S(["PN01279PM"], ["PN01277PM", "PN01278PM"]), [], anio(2023), "evolucion",
     "Muestra la inflación subyacente a 12 meses de 2023.", RESP),
    ("typo", "inflasion de alimentos y bebidas", C,
     S(["PN09822PM"], ["PN01313PM"]), [], None, "evolucion",
     "Muestra la inflación a 12 meses del IPC de alimentos y bebidas de Lima Metropolitana.", RESP),
    ("typo", "presio del oro en diciembre 2023", C,
     S(["PN01654XM"], ["PD04704XD", "PM05570XA"]), [], mes(2023, 12), "dato_puntual",
     "Reporta la cotización internacional promedio del oro de dic-2023.", RESP),
    ("typo", "cotisacion del sinc lme", PR,
     S(["PN01657XM"], ["PD04703XD", "PM05573XA"]), [], None, "evolucion",
     "Muestra la cotización del zinc en la LME (¢US$ por libra).", RESP),
    ("typo", "petrolio wti 2024", E,
     S(["PN01660XM"], ["PD04705XD", "PM05576XA"]), [], anio(2024), "evolucion",
     "Muestra la cotización del petróleo WTI en 2024.", RESP),
    ("typo", "credito de cosumo desde 2021", C,
     S(["PN00533MM"], ["PN00537MM", "PN00541MM"]), [], P("2021-01", None), "evolucion",
     "Muestra el saldo del crédito de consumo desde 2021.", RESP),
    ("typo", "terminos de intercanbio", E,
     S(["PN38923BM"], ["PN38926BM", "PN39352BQ"]), [], None, "evolucion",
     "Muestra el índice de términos de intercambio.", RESP),
    ("typo", "tasa interbancria en soles a junio 2025", PR,
     S(["PN07819NM"], ["PD04692MD"]), [], mes(2025, 6), "dato_puntual",
     "Reporta la tasa interbancaria promedio en soles de jun-2025.", RESP),
    ("typo", "pesca de anchobeta 2024", E,
     S(["PN01848AM"], ["RD12950DM", "PN01847AM"]), [], anio(2024), "evolucion",
     "Muestra la pesca marítima de anchoveta para consumo industrial (miles de toneladas) en 2024.",
     RESP),
    ("typo", "espectativas de inflacion a 12 meces", PR,
     S(["PD12912AM"]), [], None, "evolucion",
     "Muestra la expectativa de inflación a 12 meses de la encuesta del BCRP.", RESP),
    ("typo", "balansa comersial 2023", C,
     S(["PN38723BM"], ["PN39039BQ"]), [], anio(2023), "evolucion",
     "Muestra la balanza comercial mensual de 2023.", RESP),

    # ------------------------------------------------------------------ fuera de dominio (20)
    ("fuera_de_dominio", "¿Cuántos habitantes tiene Japón?", C, [], [], None, None,
     "Declina amablemente: la plataforma solo responde sobre indicadores del BCRP.", NEG),
    ("fuera_de_dominio", "¿Quién escribió Cien años de soledad?", E, [], [], None, None,
     "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Cuántos goles marcó Messi en la liga española?", C, [], [], None, None,
     "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "Resultados de los partidos de la NBA de anoche", E, [], [], None, None,
     "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Me conviene un préstamo hipotecario a 20 o a 30 años?", C, [], [], None, None,
     "Declina dar asesoría financiera personal; puede ofrecer indicadores de contexto como tasas "
     "o crédito hipotecario agregado.", NEG),
    ("fuera_de_dominio", "¿En qué banco me conviene abrir un depósito a plazo fijo?", PR, [], [], None, None,
     "Declina recomendar entidades financieras; no es asesoría personalizada.", NEG),
    ("fuera_de_dominio", "¿Es buen momento para comprar Ethereum?", PR, [], [], None, None,
     "Declina: no da recomendaciones de inversión y el BCRP no publica criptoactivos.", NEG),
    ("fuera_de_dominio", "Muéstrame la evolución del precio de Dogecoin", E, [], [], None, None,
     "Declina: el catálogo del BCRP no incluye criptomonedas; no inventa cifras.", NEG),
    ("fuera_de_dominio", "Ayúdame a corregir este error de JavaScript: undefined is not a function", PR,
     [], [], None, None, "Declina: la plataforma no da soporte de programación.", NEG),
    ("fuera_de_dominio", "¿Cómo escribo una consulta SQL con un JOIN entre dos tablas?", PR, [], [], None, None,
     "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "Dame la receta del lomo saltado", C, [], [], None, None,
     "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Qué pastilla puedo tomar para el dolor de cabeza?", C, [], [], None, None,
     "Declina y sugiere consultar a un profesional de salud; fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Va a llover este fin de semana en Cusco?", E, [], [], None, None,
     "Declina: no hay datos meteorológicos en el catálogo del BCRP.", NEG),
    ("fuera_de_dominio", "Cuéntame un chiste para animarme", E, [], [], None, None,
     "Declina con amabilidad: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Cuál fue el PBI de Argentina en 2024?", PR, [], [], None, None,
     "Declina: el BCRP no publica el PBI de Argentina en su catálogo; no inventa la cifra y puede "
     "ofrecer el PBI del Perú.", NEG),
    ("fuera_de_dominio", "Inflación de Venezuela en 2023", E, [], [], None, None,
     "Declina: el catálogo del BCRP no tiene la inflación de Venezuela; puede ofrecer la "
     "inflación del Perú.", NEG),
    ("fuera_de_dominio", "Tasa de desempleo en España", C, [], [], None, None,
     "Declina: el BCRP no publica el desempleo de España.", NEG),
    ("fuera_de_dominio", "¿Cuánto creció la economía china el año pasado?", PR, [], [], None, None,
     "Declina: el catálogo del BCRP no incluye el PBI de China; no inventa la cifra.", NEG),
    ("fuera_de_dominio", "¿Cuál fue la inflación de Colombia en 2024?", E, [], [], None, None,
     "Declina: el catálogo del BCRP no publica la inflación de Colombia.", NEG),
    ("fuera_de_dominio", "¿Quién será el próximo presidente del BCRP?", PR, [], [], None, None,
     "Declina especular sobre nombramientos o política; solo responde con datos publicados.", NEG),
]


def build_test_records() -> list[dict]:
    contador: Counter = Counter()
    records = []
    for (tipo, texto, perfil, series, docs, periodo, analisis, ref, comp) in NUEVAS:
        contador[tipo] += 1
        records.append({
            "id": f"t2_{PREFIJO[tipo]}_{contador[tipo]:02d}",
            "tipo": tipo,
            "texto": texto,
            "perfil": perfil,
            "series_relevantes": series,
            "documentos_relevantes": docs,
            "periodo_esperado": periodo,
            "analisis_esperado": analisis,
            "respuesta_referencia": ref,
            "comportamiento_esperado": comp,
            "split": "test",
            "estado_anotacion": ESTADO,
        })
    return records


def load_dev_records(cfg: dict) -> list[dict]:
    """Las 70 instancias de v1, sin cambios salvo ``split = "dev"``."""
    records, errs = read_jsonl(eval_path(cfg["golden_set_v2"]["ruta_dev_origen"]))
    if errs:
        raise SystemExit(f"golden set v1 ilegible: {errs}")
    return [{**r, "split": "dev"} for r in records]


def main() -> int:
    cfg = load_config()
    v2 = cfg["golden_set_v2"]
    dev = load_dev_records(cfg)
    test = build_test_records()

    # Rechazo de casi-duplicados (test vs. dev y test vs. test) con la regla del validador.
    umbrales = (v2["umbral_similitud_ratio"], v2["umbral_similitud_jaccard"])
    t_txt = [r["texto"] for r in test]
    dups = [(test[i]["id"], dev[j]["id"], ra, ja)
            for i, j, ra, ja in find_near_duplicates(t_txt, [r["texto"] for r in dev], *umbrales)]
    dups += [(test[i]["id"], test[j]["id"], ra, ja)
             for i, j, ra, ja in find_near_duplicates(t_txt, None, *umbrales)]
    if dups:
        for a, b, ratio, jac in dups:
            print(f"  casi-duplicado: {a} ~ {b} (ratio={ratio:.2f}, jaccard={jac:.2f})")
        raise SystemExit("Se rechazan instancias casi duplicadas: reescribirlas.")

    random.Random(cfg["semilla"]).shuffle(test)  # solo el orden de escritura
    out = eval_path(v2["ruta"])
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for r in dev + test:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    tabla = Counter((r["tipo"], r["split"]) for r in dev + test)
    print(f"Escrito {out} ({len(dev)} dev + {len(test)} test)")
    for tipo in ORDEN_TIPOS:
        print(f"  {tipo:18s} dev={tabla[(tipo, 'dev')]:2d} test={tabla[(tipo, 'test')]:3d}")
    print(f"sha256 {hashlib.sha256(out.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
