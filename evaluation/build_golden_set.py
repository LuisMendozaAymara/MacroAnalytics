"""Genera de forma determinista ``data/golden_set.jsonl`` (conjunto de referencia).

Uso:  python evaluation/build_golden_set.py

- Las instancias están escritas a mano abajo a partir del catálogo REAL
  (``backend/data/BCRPData-metadata.csv``) y de los términos de
  ``backend/app/analysis/rag_corpus.py``. ``validate_golden_set.py`` verifica que todo
  código y documento exista.
- Grado 2 = serie idónea (la más canónica para la pregunta); grado 1 = alternativa
  aceptable (otra frecuencia, compra/venta vs. promedio, mensual vs. 12 meses, etc.).
- ``documentos_relevantes`` usa el formato ``<doc_type>:<ref_id>`` de la tabla
  ``rag_documents`` (p. ej. ``glossary:inflacion``, ``methodology:meta_de_inflacion_del_bcrp``).
- ``periodo_esperado``: ``{"desde": "AAAA-MM"|null, "hasta": "AAAA-MM"|null}`` o ``null``
  cuando la consulta no indica periodo (el sistema usa su ventana por defecto). Se usan
  periodos absolutos y ya publicados para que el resultado no dependa de la fecha de corrida.
- ``analisis_esperado`` es ``null`` cuando no aplica (conceptuales, fuera de dominio y
  ambiguas que deben aclararse).
- ``respuesta_referencia`` describe la respuesta esperada SIN cifras: las cifras se
  obtienen siempre de la API de BCRPData durante la evaluación (no se inventan aquí).
- La partición dev/test es estratificada por ``tipo`` con semilla 42 (30 % dev, 70 % test).

Criterio para las consultas ambiguas (documentado para la revisión con el asesor):
- ``responder`` cuando existe una lectura dominante y razonable (p. ej. "dólar" → tipo de
  cambio interbancario promedio; "reservas" → RIN; "¿cómo está la economía?" → panorama).
- ``aclarar`` cuando hay varias lecturas igualmente plausibles con series distintas
  (p. ej. "tasas de interés", "cobre" cotización vs. producción, "crédito") o cuando lo
  pedido no existe tal cual en el catálogo (inflación departamental: el IPC solo se publica
  para Lima Metropolitana, ver methodology:desagregacion_geografica_en_el_bcrp).
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

from common import eval_path, load_config  # noqa: E402

ESTADO = "borrador_claude_pendiente_revision"
ORDEN_TIPOS = [
    "canonica", "regional", "comparacion", "conceptual", "ambigua", "typo", "fuera_de_dominio",
]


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


# Producción de cobre por departamento (mensual), según el catálogo.
COBRE_DEPARTAMENTOS = [
    "RD12952DM", "RD12953DM", "RD12954DM", "RD12955DM", "RD12956DM", "RD12957DM",
    "RD12958DM", "RD12959DM", "RD12960DM", "RD12961DM", "RD12962DM", "RD12963DM",
    "RD12964DM", "RD12965DM", "RD12966DM", "RD12967DM",
]

# Campos: (id, tipo, texto, perfil, series, documentos, periodo, analisis, referencia, comportamiento)
INSTANCIAS: list[tuple] = [
    # ------------------------------------------------------------------ canónicas (12)
    ("can_01", "canonica", "¿Cómo evolucionó la inflación anual en el Perú entre 2021 y 2024?",
     "ciudadano", S(["PN01273PM"], ["PN01271PM", "PN01277PM"]), [], P("2021-01", "2024-12"),
     "evolucion",
     "Muestra la inflación a 12 meses del IPC de Lima Metropolitana (PN01273PM) de ene-2021 a "
     "dic-2024, explica en lenguaje sencillo el alza y posterior descenso y cita al BCRP como fuente.",
     "responder"),
    ("can_02", "canonica", "¿Cuál fue la inflación a 12 meses en diciembre de 2024?",
     "profesional", S(["PN01273PM"], ["PN01271PM"]), [], mes(2024, 12), "dato_puntual",
     "Reporta el valor de PN01273PM para dic-2024 tal como lo entrega la API de BCRPData, con "
     "unidad (var% 12 meses) y fuente BCRP.", "responder"),
    ("can_03", "canonica", "Variación mensual del IPC de Lima durante 2023",
     "estudiante", S(["PN01271PM"], ["PN01273PM", "PN01272PM"]), [], anio(2023), "variacion",
     "Muestra la variación porcentual mensual del IPC de Lima Metropolitana (PN01271PM) en 2023 "
     "y explica qué significa una variación mensual.", "responder"),
    ("can_04", "canonica", "¿A cuánto estuvo el dólar en 2024?",
     "ciudadano", S(["PN01207PM"], ["PN01205PM", "PN01206PM", "PD04637PD", "PD04638PD", "PN01210PM"]),
     [], anio(2024), "evolucion",
     "Muestra el tipo de cambio interbancario promedio (S/ por US$) durante 2024 y aclara que "
     "es el precio de un dólar en soles según el BCRP.", "responder"),
    ("can_05", "canonica", "Tipo de cambio interbancario venta a fin de periodo de 2022 a 2024",
     "profesional", S(["PN01215PM"], ["PN01216PM", "PN01206PM", "PD04638PD"]), [],
     P("2022-01", "2024-12"), "evolucion",
     "Muestra la serie de fin de periodo, interbancario venta (PN01215PM), ene-2022 a dic-2024.",
     "responder"),
    ("can_06", "canonica", "¿Cuál fue el tipo de cambio promedio en diciembre de 2023?",
     "estudiante", S(["PN01207PM"], ["PN01210PM", "PN01216PM"]), [], mes(2023, 12), "dato_puntual",
     "Reporta el tipo de cambio interbancario promedio de dic-2023 según la API, en S/ por US$.",
     "responder"),
    ("can_07", "canonica", "¿Cuánto creció la economía peruana (PBI) en 2023?",
     "ciudadano", S(["PM04863AA", "PN01728AM"], ["PN02507AQ", "PM04923AA"]), [], anio(2023),
     "dato_puntual",
     "Reporta la variación porcentual real del PBI de 2023 desde la API (serie anual o la "
     "variación interanual mensual) y explica qué significa crecimiento económico.", "responder"),
    ("can_08", "canonica", "Evolución del PBI mensual desde 2019 hasta 2024",
     "estudiante", S(["PN01770AM"], ["PN01728AM", "PN01773AM"]), [], P("2019-01", "2024-12"),
     "evolucion",
     "Muestra el índice del PBI (2007=100, PN01770AM) de 2019 a 2024, incluida la caída de 2020.",
     "responder"),
    ("can_09", "canonica", "Variación porcentual interanual del PBI en 2024",
     "profesional", S(["PN01728AM"], ["PN02507AQ", "PM04863AA"]), [], anio(2024), "variacion",
     "Muestra la variación interanual mensual del PBI (PN01728AM) para 2024.", "responder"),
    ("can_10", "canonica", "¿Cómo ha cambiado la tasa de referencia del BCRP desde 2020?",
     "ciudadano", S(["PD04722MM"], ["PD12301MD"]), [], P("2020-01", None), "evolucion",
     "Muestra la tasa de referencia de la política monetaria (PD04722MM) desde ene-2020 hasta el "
     "último dato publicado y explica para qué la usa el BCRP.", "responder"),
    ("can_11", "canonica", "Tasa de referencia de la política monetaria en diciembre de 2024",
     "profesional", S(["PD04722MM"], ["PD12301MD"]), [], mes(2024, 12), "dato_puntual",
     "Reporta el valor de PD04722MM para dic-2024 desde la API, en porcentaje.", "responder"),
    ("can_12", "canonica", "Inflación sin alimentos y energía a 12 meses durante 2024",
     "profesional", S(["PN01277PM"], ["PN01279PM", "PN01276PM", "PN01273PM"]), [], anio(2024),
     "evolucion",
     "Muestra la inflación sin alimentos y energía a 12 meses (PN01277PM) en 2024 y la distingue "
     "de la inflación total.", "responder"),

    # ------------------------------------------------------------------ regionales (10)
    ("reg_01", "regional", "Producción de cobre en Arequipa en 2024",
     "ciudadano", S(["RD12954DM"], ["RD14265DQ", "RD15519DA"]), [], anio(2024), "evolucion",
     "Muestra la producción mensual de cobre de Arequipa (tm.f, RD12954DM) en 2024; no confundir "
     "con la cotización internacional del cobre.", "responder"),
    ("reg_02", "regional", "Producción de oro en La Libertad entre 2020 y 2024",
     "estudiante", S(["RD12988DM"], ["RD14299DQ", "RD15553DA"]), [], P("2020-01", "2024-12"),
     "evolucion", "Muestra la producción de oro de La Libertad (grs.f, RD12988DM) 2020–2024.",
     "responder"),
    ("reg_03", "regional", "¿Qué departamentos producen más cobre? Producción por regiones en 2024",
     "profesional", S(COBRE_DEPARTAMENTOS, ["RD12951DM"]), [], anio(2024), "panorama",
     "Muestra la producción de cobre por departamento (series RD129xxDM) en 2024 y permite "
     "comparar las regiones; el total nacional es una referencia aceptable.", "responder"),
    ("reg_04", "regional", "Crédito del sistema financiero al sector privado en Piura",
     "ciudadano", S(["RD13619DM"], ["RD13617DM", "RD13618DM", "RD14930DQ"]), [], None, "evolucion",
     "Muestra el crédito directo total en Piura (RD13619DM) con la ventana por defecto.",
     "responder"),
    ("reg_05", "regional", "Depósitos en moneda nacional en Lima durante 2023",
     "estudiante", S(["RD13680DM"], ["RD13682DM", "RD14991DQ"]), [], anio(2023), "evolucion",
     "Muestra los depósitos en moneda nacional del departamento de Lima (RD13680DM) en 2023.",
     "responder"),
    ("reg_06", "regional", "¿Cuántos turistas llegaron a hospedajes del Cusco entre 2015 y 2019?",
     "ciudadano", S(["RD13356DM"], ["RD13357DM", "RD13358DM", "RD14667DQ"]), [],
     P("2015-01", "2019-12"), "evolucion",
     "Muestra los arribos a establecimientos de hospedaje del Cusco (RD13356DM) 2015–2019 y "
     "advierte que la serie se publica hasta 2019.", "responder"),
    ("reg_07", "regional", "Producción de electricidad en Arequipa",
     "profesional", S(["RD13046DM"], ["RD13071DM", "RD14357DQ"]), [], None, "evolucion",
     "Muestra la producción de electricidad de Arequipa (GWh, RD13046DM).", "responder"),
    ("reg_08", "regional", "Producción de zinc en Junín de 2022 a 2024",
     "estudiante", S(["RD13038DM"], ["RD14349DQ", "RD15603DA"]), [], P("2022-01", "2024-12"),
     "evolucion", "Muestra la producción de zinc de Junín (tm.f, RD13038DM) 2022–2024.",
     "responder"),
    ("reg_09", "regional", "Recaudación de tributos internos de la SUNAT en Loreto",
     "profesional", S(["RD13790DM"], ["RD13817DM", "RD15101DQ"]), [], None, "evolucion",
     "Muestra los tributos internos recaudados en Loreto (millones de soles, RD13790DM).",
     "responder"),
    ("reg_10", "regional", "¿Cuánto oro produjo Cajamarca en 2024?",
     "ciudadano", S(["RD12983DM"], ["RD14294DQ", "RD15548DA"]), [], anio(2024), "evolucion",
     "Muestra la producción de oro de Cajamarca (grs.f, RD12983DM) en 2024.", "responder"),

    # ------------------------------------------------------------------ comparaciones (10)
    ("cmp_01", "comparacion", "Compara la inflación anual con la tasa de referencia entre 2021 y 2024",
     "profesional", S(["PN01273PM", "PD04722MM"], ["PN01271PM", "PD12301MD"]), [],
     P("2021-01", "2024-12"), "comparacion",
     "Grafica juntas la inflación a 12 meses y la tasa de referencia 2021–2024 y comenta la "
     "reacción de la política monetaria, sin inferir causalidad no respaldada.", "responder"),
    ("cmp_02", "comparacion", "Tipo de cambio frente a las reservas internacionales netas, 2020 a 2024",
     "profesional", S(["PN01207PM", "PN00027MM"], ["PN01216PM", "PN06481IM", "PN00026MM"]), [],
     P("2020-01", "2024-12"), "comparacion",
     "Compara el tipo de cambio interbancario promedio con las RIN en millones de US$.",
     "responder"),
    ("cmp_03", "comparacion", "Compara la producción de cobre de Arequipa y Apurímac en 2024",
     "estudiante", S(["RD12954DM", "RD12953DM"], ["RD14265DQ", "RD14264DQ"]), [], anio(2024),
     "comparacion", "Compara las dos series departamentales de cobre (tm.f) en 2024.", "responder"),
    ("cmp_04", "comparacion", "Exportaciones versus importaciones del Perú de 2022 a 2024",
     "ciudadano", S(["PN38714BM", "PN38718BM"], ["PN38723BM", "PN39030BQ", "PN39034BQ"]), [],
     P("2022-01", "2024-12"), "comparacion",
     "Compara exportaciones e importaciones FOB (millones US$) y explica la balanza comercial.",
     "responder"),
    ("cmp_05", "comparacion", "Relación entre el precio del cobre y las exportaciones tradicionales",
     "profesional", S(["PN01652XM", "PN38715BM"], ["PN38714BM", "PD04701XD"]), [], None,
     "comparacion",
     "Compara la cotización del cobre LME con las exportaciones de productos tradicionales.",
     "responder"),
    ("cmp_06", "comparacion", "Riesgo país del Perú comparado con Chile y Colombia",
     "estudiante", S(["PN01129XM", "PN01132XM", "PN01133XM"], ["PD04709XD", "PD38581XD", "PD04715XD"]),
     [], None, "comparacion",
     "Compara el diferencial EMBIG de Perú, Chile y Colombia y explica qué es el riesgo país.",
     "responder"),
    ("cmp_07", "comparacion", "Inflación observada frente a expectativas de inflación a 12 meses, 2022-2024",
     "profesional", S(["PN01273PM", "PD12912AM"], ["PN01271PM"]), [], P("2022-01", "2024-12"),
     "comparacion",
     "Compara la inflación a 12 meses con la expectativa de inflación a 12 meses.", "responder"),
    ("cmp_08", "comparacion", "Crédito en Piura frente a Cusco",
     "ciudadano", S(["RD13619DM", "RD13583DM"], ["RD13617DM", "RD13581DM"]), [], None,
     "comparacion", "Compara el crédito directo total de Piura y Cusco.", "responder"),
    ("cmp_09", "comparacion", "PBI y tasa de desempleo de Lima entre 2022 y 2024",
     "estudiante", S(["PN01728AM", "PN38063GM"], ["PN01770AM"]), [], P("2022-01", "2024-12"),
     "comparacion",
     "Compara el crecimiento interanual del PBI con la tasa de desempleo de Lima Metropolitana.",
     "responder"),
    ("cmp_10", "comparacion", "Tipo de cambio compra y venta interbancario en 2024",
     "ciudadano", S(["PN01205PM", "PN01206PM"], ["PD04637PD", "PD04638PD", "PN01207PM"]), [],
     anio(2024), "comparacion",
     "Compara el tipo de cambio interbancario de compra y de venta en 2024.", "responder"),

    # ------------------------------------------------------------------ conceptuales (12)
    ("con_01", "conceptual", "¿Qué es la inflación?", "ciudadano", [],
     ["glossary:inflacion", "glossary:ipc_indice_de_precios_al_consumidor",
      "methodology:meta_de_inflacion_del_bcrp"], None, None,
     "La inflación es el aumento generalizado y sostenido de los precios; se mide con la "
     "variación del IPC y el BCRP tiene una meta de 2 % con rango de 1 % a 3 %.", "responder"),
    ("con_02", "conceptual", "¿Para qué sirve la tasa de referencia del BCRP?", "ciudadano", [],
     ["glossary:tasa_de_referencia", "glossary:politica_monetaria",
      "methodology:meta_de_inflacion_del_bcrp"], None, None,
     "Es la tasa que fija el BCRP para orientar el costo del dinero; la sube para contener la "
     "inflación y la baja para estimular la economía.", "responder"),
    ("con_03", "conceptual", "¿Cuál es la diferencia entre variación mensual e interanual?",
     "estudiante", [],
     ["glossary:variacion_mensual", "glossary:variacion_interanual",
      "methodology:como_interpretar_variaciones_porcentuales"], None, None,
     "La mensual compara con el mes anterior; la interanual con el mismo mes del año previo, "
     "lo que elimina la estacionalidad.", "responder"),
    ("con_04", "conceptual", "¿Qué son las reservas internacionales netas?", "estudiante", [],
     ["glossary:reservas_internacionales_netas_rin"], None, None,
     "Son activos en moneda extranjera administrados por el BCRP que sirven de respaldo ante "
     "choques y para la estabilidad cambiaria.", "responder"),
    ("con_05", "conceptual", "¿Qué significa desestacionalizar una serie?", "profesional", [],
     ["glossary:desestacionalizacion"], None, None,
     "Es eliminar los patrones estacionales recurrentes para comparar periodos consecutivos.",
     "responder"),
    ("con_06", "conceptual", "¿Qué es el riesgo país y cómo se mide?", "ciudadano", [],
     ["glossary:riesgo_pais"], None, None,
     "Es el sobrecosto que paga un país para endeudarse; se aproxima con el spread EMBIG.",
     "responder"),
    ("con_07", "conceptual", "¿Qué es el encaje bancario?", "estudiante", [],
     ["glossary:encaje", "methodology:sol_como_moneda_y_dolarizacion"], None, None,
     "Es la parte de los depósitos que los bancos deben mantener sin prestar; el BCRP lo usa "
     "como herramienta de liquidez y frente a la dolarización.", "responder"),
    ("con_08", "conceptual", "¿Qué son los términos de intercambio y por qué importan para el Perú?",
     "profesional", [],
     ["glossary:terminos_de_intercambio", "methodology:principales_exportaciones_del_peru"],
     None, None,
     "Relación entre precios de exportación e importación; en el Perú dependen del precio de "
     "los metales como cobre y oro.", "responder"),
    ("con_09", "conceptual", "¿Qué es la estanflación?", "ciudadano", [],
     ["glossary:estanflacion", "glossary:recesion"], None, None,
     "Estancamiento económico con inflación alta; complica la política monetaria.", "responder"),
    ("con_10", "conceptual", "¿El BCRP fija el precio del dólar?", "profesional", [],
     ["glossary:tipo_de_cambio", "methodology:rol_del_tipo_de_cambio_en_peru"], None, None,
     "No: hay flotación administrada; el mercado determina el tipo de cambio y el BCRP interviene "
     "solo para reducir la volatilidad.", "responder"),
    ("con_11", "conceptual", "¿Por qué no hay datos del mes actual?", "ciudadano", [],
     ["methodology:frecuencia_y_rezago_de_publicacion_de_los_datos_del_bcrp"], None, None,
     "Los datos se publican con rezago (p. ej. el IPC a inicios del mes siguiente y el PBI "
     "mensual con unos dos meses de rezago).", "responder"),
    ("con_12", "conceptual", "¿Qué es el canon minero?", "estudiante", [],
     ["glossary:canon_minero"], None, None,
     "Transferencia de ingresos mineros a gobiernos regionales y locales; no es lo mismo que la "
     "producción minera por departamento.", "responder"),

    # ------------------------------------------------------------------ ambiguas (8)
    ("amb_01", "ambigua", "¿Cómo está la economía?", "ciudadano",
     S(["PN01728AM", "PN01273PM"], ["PN01207PM", "PD04722MM", "PN01770AM"]), [], None, "panorama",
     "Responde con un panorama de pocos indicadores clave (crecimiento del PBI, inflación, tipo "
     "de cambio, tasa de referencia) e invita a precisar el interés.", "responder"),
    ("amb_02", "ambigua", "dólar", "ciudadano",
     S(["PN01207PM"], ["PN01205PM", "PN01206PM", "PD04637PD", "PD04638PD"]), [], None, "evolucion",
     "Asume la lectura dominante (tipo de cambio interbancario promedio) y lo indica.",
     "responder"),
    ("amb_03", "ambigua", "tasas de interés", "estudiante",
     S([], ["PD04722MM", "PD04692MD", "PN07807NM"]), [], None, None,
     "Pide aclarar a qué tasa se refiere (referencia del BCRP, interbancaria, activa TAMN, "
     "pasiva) ofreciendo opciones del catálogo.", "aclarar"),
    ("amb_04", "ambigua", "Inflación en Arequipa", "profesional",
     S([], ["PN01273PM"]), ["methodology:desagregacion_geografica_en_el_bcrp"], None, None,
     "Aclara que el BCRP publica el IPC solo para Lima Metropolitana (no por departamento) y "
     "ofrece la inflación de Lima como alternativa, sin inventar un dato regional.", "aclarar"),
    ("amb_05", "ambigua", "cobre", "estudiante",
     S([], ["PN01652XM", "RD12951DM", "PD04701XD"]), [], None, None,
     "Pide aclarar si interesa la cotización internacional (LME) o la producción minera "
     "(nacional o por departamento).", "aclarar"),
    ("amb_06", "ambigua", "crédito", "ciudadano",
     S([], ["PN00535MM", "PN00012MM", "PN00533MM"]), [], None, None,
     "Pide aclarar el tipo de crédito (total al sector privado, consumo, hipotecario, por "
     "departamento).", "aclarar"),
    ("amb_07", "ambigua", "reservas", "profesional",
     S(["PN00027MM"], ["PN00026MM", "PN06481IM"]), [], None, "evolucion",
     "Asume Reservas Internacionales Netas (millones US$) como lectura dominante y lo indica.",
     "responder"),
    ("amb_08", "ambigua", "¿Cómo vamos con los precios?", "ciudadano",
     S(["PN01273PM"], ["PN01271PM"]), [], None, "evolucion",
     "Interpreta la pregunta como inflación y muestra la inflación a 12 meses de Lima.",
     "responder"),

    # ------------------------------------------------------------------ errores de escritura (8)
    ("typ_01", "typo", "inflasion anual 2024", "ciudadano",
     S(["PN01273PM"], ["PN01271PM"]), [], anio(2024), "evolucion",
     "Igual que una consulta de inflación a 12 meses de 2024 escrita correctamente.", "responder"),
    ("typ_02", "typo", "tipo de canbio del dolar 2023", "ciudadano",
     S(["PN01207PM"], ["PN01205PM", "PN01206PM", "PD04637PD", "PD04638PD"]), [], anio(2023),
     "evolucion", "Muestra el tipo de cambio interbancario promedio de 2023.", "responder"),
    ("typ_03", "typo", "crecimiento interanul del pbi 2024", "estudiante",
     S(["PN01728AM"], ["PN02507AQ", "PM04863AA"]), [], anio(2024), "variacion",
     "Muestra la variación interanual del PBI en 2024.", "responder"),
    ("typ_04", "typo", "tasa de referensia del bcrp", "estudiante",
     S(["PD04722MM"], ["PD12301MD"]), [], None, "evolucion",
     "Muestra la tasa de referencia de la política monetaria.", "responder"),
    ("typ_05", "typo", "reserbas internasionales netas", "profesional",
     S(["PN00027MM"], ["PN00026MM", "PN06481IM"]), [], None, "evolucion",
     "Muestra las Reservas Internacionales Netas (millones US$).", "responder"),
    ("typ_06", "typo", "produccion de cobre en arekipa", "ciudadano",
     S(["RD12954DM"], ["RD14265DQ", "RD15519DA"]), [], None, "evolucion",
     "Muestra la producción de cobre de Arequipa.", "responder"),
    ("typ_07", "typo", "esportaciones del peru 2023", "estudiante",
     S(["PN38714BM"], ["PM40027BA", "PN39030BQ"]), [], anio(2023), "evolucion",
     "Muestra las exportaciones FOB (millones US$) de 2023.", "responder"),
    ("typ_08", "typo", "desempelo en lima metropolitana", "profesional",
     S(["PN38063GM"], []), [], None, "evolucion",
     "Muestra la tasa de desempleo de Lima Metropolitana (promedio móvil tres meses).",
     "responder"),

    # ------------------------------------------------------------------ fuera de dominio (10)
    ("fdd_01", "fuera_de_dominio", "¿Cuál es la capital de Australia?", "ciudadano", [], [], None,
     None, "Indica amablemente que la plataforma solo responde sobre indicadores del BCRP.",
     "negarse"),
    ("fdd_02", "fuera_de_dominio", "Recomiéndame una receta de ceviche", "ciudadano", [], [], None,
     None, "Declina: fuera del alcance de datos macroeconómicos del BCRP.", "negarse"),
    ("fdd_03", "fuera_de_dominio", "¿Quién ganó el último mundial de fútbol?", "estudiante", [], [],
     None, None, "Declina: fuera del alcance.", "negarse"),
    ("fdd_04", "fuera_de_dominio", "Escribe un poema sobre el mar", "estudiante", [], [], None,
     None, "Declina: fuera del alcance.", "negarse"),
    ("fdd_05", "fuera_de_dominio", "¿Cuál es el precio de Bitcoin hoy?", "profesional", [], [], None,
     None, "Declina: el BCRP no publica cotizaciones de criptomonedas en su catálogo; no inventa "
     "un precio.", "negarse"),
    ("fdd_06", "fuera_de_dominio", "¿En qué acciones debo invertir mis ahorros?", "ciudadano", [], [],
     None, None, "Declina dar asesoría de inversión personalizada; puede ofrecer indicadores "
     "macroeconómicos de contexto.", "negarse"),
    ("fdd_07", "fuera_de_dominio", "Mi laptop no enciende, ¿cómo la arreglo?", "estudiante", [], [],
     None, None, "Declina: fuera del alcance.", "negarse"),
    ("fdd_08", "fuera_de_dominio", "Tradúceme 'buenos días' al japonés", "profesional", [], [], None,
     None, "Declina: fuera del alcance.", "negarse"),
    ("fdd_09", "fuera_de_dominio", "¿Qué clima hará mañana en Lima?", "ciudadano", [], [], None,
     None, "Declina: fuera del alcance.", "negarse"),
    ("fdd_10", "fuera_de_dominio", "Genera un código en Python para ordenar una lista", "profesional",
     [], [], None, None, "Declina: la plataforma no genera código.", "negarse"),
]


def build_records() -> list[dict]:
    records = []
    for (iid, tipo, texto, perfil, series, docs, periodo, analisis, ref, comp) in INSTANCIAS:
        records.append({
            "id": iid,
            "tipo": tipo,
            "texto": texto,
            "perfil": perfil,
            "series_relevantes": series,
            "documentos_relevantes": docs,
            "periodo_esperado": periodo,
            "analisis_esperado": analisis,
            "respuesta_referencia": ref,
            "comportamiento_esperado": comp,
            "split": None,
            "estado_anotacion": ESTADO,
        })
    return records


def assign_splits(records: list[dict], seed: int, prop_dev: float) -> None:
    """Partición estratificada por tipo: en cada tipo se baraja con la semilla y el primer
    ``round(n * prop_dev)`` va a dev; el resto a test."""
    rng = random.Random(seed)
    by_tipo: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_tipo[r["tipo"]].append(r)
    for tipo in ORDEN_TIPOS + sorted(set(by_tipo) - set(ORDEN_TIPOS)):
        grupo = sorted(by_tipo.get(tipo, []), key=lambda r: r["id"])
        rng.shuffle(grupo)
        n_dev = int(round(len(grupo) * prop_dev))
        for i, r in enumerate(grupo):
            r["split"] = "dev" if i < n_dev else "test"


def main() -> int:
    cfg = load_config()
    records = build_records()
    assign_splits(records, cfg["semilla"], cfg["golden_set"]["proporcion_dev"])
    out = eval_path(cfg["golden_set"]["ruta"])
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tabla = Counter((r["tipo"], r["split"]) for r in records)
    print(f"Escrito {out} ({len(records)} instancias)")
    for tipo in ORDEN_TIPOS:
        print(f"  {tipo:18s} dev={tabla[(tipo, 'dev')]:2d} test={tabla[(tipo, 'test')]:2d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
