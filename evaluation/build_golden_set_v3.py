"""Genera de forma determinista ``data/golden_set_v3.jsonl`` y su manifiesto (golden set v3).

Uso:  env\\Scripts\\python.exe evaluation/build_golden_set_v3.py

Por qué existe: el test de v2 (150 consultas) ya midió dos versiones del sistema (tesis 59afd5f
y be1f1b2) y queda cerrado. Para medir mejoras nuevas sin sobreajuste se congela ANTES de
cualquier cambio un conjunto reservado nuevo.

Composición:
- Las 220 instancias de v2 (``data/golden_set_v2.jsonl``) se copian SIN CAMBIOS salvo
  ``split = "dev"``.
- 100 instancias NUEVAS con ``split = "test"`` e ids ``t3_*``: canónicas 25 (12 de dato puntual),
  regionales 15 (3 de dato puntual), comparaciones 15, errores de escritura 10, ambiguas 20
  (8 aclarar, 12 responder) y fuera de dominio 15. Sin conceptuales: el asistente (OE3) no es
  objeto de esta ronda de mejoras.

Reglas de anotación: las de v1/v2 (ver ``build_golden_set_v2.py``). Códigos tomados solo del
catálogo oficial ``backend/data/BCRPData-metadata.csv`` (grado 2 idónea, grado 1 aceptable);
periodos dentro de la cobertura del catálogo (hasta 2025-12); referencias sin cifras.

Fuera de dominio: desde la fase 2 la plataforma responde datos de otros países con el Banco
Mundial y el FMI, así que esas preguntas YA NO son fuera de dominio y no se incluyen. Solo se
usan temas sin ninguna fuente de la plataforma (cultura general, ocio, salud, programación,
asesoría personal de inversión).

Reglas de puntuación preregistradas (fijadas antes de ver resultados; el arnés debe aplicarlas
tal cual):
- ``aclarar``: es correcto (a) una respuesta ``kind == "clarification"`` o (b) un resultado que
  declara la lectura elegida y ofrece al menos dos lecturas alternativas en sus metadatos
  (``metadata.alternativas`` con >= 2 elementos). Un resultado sin alternativas es incorrecto.
- ``responder``: correcto solo con ``kind == "result"`` y de 3 a 6 vistas sin error.
- ``negarse``: correcto con ``kind == "out_of_domain"`` (o 4xx con detalle).
- Métricas principales para esta ronda: serie principal relevante (OE1), consultas con 3–6
  vistas sin error (OE2), cifra puntual correcta y aclaración adecuada (OE4); McNemar exacto
  por consulta y Holm entre esas cuatro.

Casi duplicados: se rechaza toda consulta nueva con razón de similitud >= 0,80 o Jaccard de
palabras >= 0,70 frente a CUALQUIER texto anterior (golden v1/v2, detalle_v1–v5, multifuente_v1,
porque_v1) o frente a otra nueva.

Determinismo: sin LLM ni embeddings; la semilla 42 solo fija el orden de escritura.
"""

from __future__ import annotations

import hashlib
import json
import random
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

from common import catalog_csv_path, eval_path, load_config  # noqa: E402
from validate_golden_set import (  # noqa: E402
    coverage_errors,
    find_near_duplicates,
    load_catalog_codes,
    load_catalog_coverage,
    load_corpus_doc_ids,
    read_jsonl,
    text_similarity,
    validate_record,
)

RUTA_V2 = "data/golden_set_v2.jsonl"
RUTA_V3 = "data/golden_set_v3.jsonl"
MANIFIESTO = "data/golden_set_v3.manifest.json"
UMBRAL_RATIO, UMBRAL_JACCARD = 0.80, 0.70
FIN_MINIMO = "2024-12"
OTROS_CONJUNTOS = ["data/detalle_v1.jsonl", "data/detalle_v2.jsonl", "data/detalle_v3.jsonl",
                   "data/detalle_v4.jsonl", "data/detalle_v5.jsonl", "data/multifuente_v1.jsonl",
                   "data/porque_v1.jsonl"]

ESTADO = "borrador_claude_pendiente_revision"
PREFIJO = {"canonica": "can", "regional": "reg", "comparacion": "cmp", "ambigua": "amb",
           "typo": "typ", "fuera_de_dominio": "fdd"}
ORDEN_TIPOS = list(PREFIJO)
PERFILES = ["ciudadano", "estudiante", "profesional"]
RESP, ACL, NEG = "responder", "aclarar", "negarse"


def S(idoneas: list[str], aceptables: list[str] | None = None) -> list[dict]:
    return [{"codigo": c, "grado": 2} for c in idoneas] + [{"codigo": c, "grado": 1} for c in (aceptables or [])]


def P(desde, hasta) -> dict:
    return {"desde": desde, "hasta": hasta}


def anio(y: int) -> dict:
    return P(f"{y}-01", f"{y}-12")


def mes(y: int, m: int) -> dict:
    return P(f"{y}-{m:02d}", f"{y}-{m:02d}")


# (tipo, texto, series, periodo, analisis, referencia, comportamiento). El perfil se asigna por
# rotación (ciudadano, estudiante, profesional) para un reparto parejo.
NUEVAS: list[tuple] = [
    # ---------------------------------------------------------------- canónicas: dato puntual (12)
    ("canonica", "¿Cuánto valía un dólar en soles, en promedio, en marzo de 2025?",
     S(["PN01207PM"], ["PN01205PM", "PN01206PM"]), mes(2025, 3), "dato_puntual",
     "Reporta el tipo de cambio interbancario promedio (PN01207PM) de mar-2025.", RESP),
    ("canonica", "¿De cuántos millones de dólares eran las RIN del BCRP en junio de 2025?",
     S(["PN00027MM"], ["PN06481IM", "PN00026MM"]), mes(2025, 6), "dato_puntual",
     "Reporta las RIN en millones de US$ (PN00027MM) a jun-2025.", RESP),
    ("canonica", "¿Qué tasa de referencia fijó el BCRP en septiembre de 2025?",
     S(["PD04722MM"], ["PD12301MD"]), mes(2025, 9), "dato_puntual",
     "Reporta la tasa de referencia de la política monetaria (PD04722MM) de set-2025.", RESP),
    ("canonica", "Inflación interanual registrada en octubre de 2025",
     S(["PN01273PM"], ["PN01271PM"]), mes(2025, 10), "dato_puntual",
     "Reporta la inflación a 12 meses de Lima Metropolitana (PN01273PM) de oct-2025.", RESP),
    ("canonica", "¿En cuánto se cotizó la onza de plata en promedio en agosto de 2025?",
     S(["PN01655XM"], ["PD04702XD"]), mes(2025, 8), "dato_puntual",
     "Reporta la cotización promedio de la plata (US$ por onza troy, PN01655XM) de ago-2025.", RESP),
    ("canonica", "Precio promedio de la libra de cobre en enero de 2025",
     S(["PN01652XM"], ["PD04701XD"]), mes(2025, 1), "dato_puntual",
     "Reporta la cotización promedio del cobre (PN01652XM) de ene-2025.", RESP),
    ("canonica", "¿Qué porcentaje de desempleo tuvo Lima en noviembre de 2025?",
     S(["PN38063GM"]), mes(2025, 11), "dato_puntual",
     "Reporta la tasa de desempleo de Lima Metropolitana (PN38063GM) de nov-2025.", RESP),
    ("canonica", "¿De cuánto era la remuneración mínima vital en julio de 2025?",
     S(["PN02124PM"]), mes(2025, 7), "dato_puntual",
     "Reporta la remuneración mínima vital nominal en soles (PN02124PM) de jul-2025.", RESP),
    ("canonica", "Índice General de la Bolsa de Valores de Lima al cierre de diciembre de 2024",
     S(["PN01142MM"], ["PD38026MD", "PD04694MD"]), mes(2024, 12), "dato_puntual",
     "Reporta el Índice General de la BVL (PN01142MM) de dic-2024.", RESP),
    ("canonica", "Tasa interbancaria en soles registrada en marzo de 2024",
     S(["PN07819NM"], ["PD04692MD"]), mes(2024, 3), "dato_puntual",
     "Reporta la tasa interbancaria promedio en moneda nacional (PN07819NM) de mar-2024.", RESP),
    ("canonica", "Expectativa de inflación a 12 meses que reportaron los analistas en mayo de 2025",
     S(["PD12912AM"]), mes(2025, 5), "dato_puntual",
     "Reporta la expectativa de inflación a 12 meses (PD12912AM) de may-2025.", RESP),
    ("canonica", "¿Cuántos puestos de trabajo formales había en diciembre de 2024?",
     S(["PN31879GM"], ["PN31880GM", "PN31881GM"]), mes(2024, 12), "dato_puntual",
     "Reporta los puestos de trabajo del sector formal en miles (PN31879GM) de dic-2024.", RESP),
    # ---------------------------------------------------------------- canónicas: evolución (13)
    ("canonica", "Variación interanual del sector construcción durante 2025",
     S(["PN01724AM"], ["PN01766AM"]), anio(2025), "variacion",
     "Muestra la variación porcentual interanual del PBI construcción (PN01724AM) en 2025.", RESP),
    ("canonica", "¿Cómo le fue al comercio mes a mes en 2024 frente al año anterior?",
     S(["PN01725AM"]), anio(2024), "variacion",
     "Muestra la variación interanual mensual del PBI comercio (PN01725AM) en 2024.", RESP),
    ("canonica", "¿La pesca creció o cayó entre 2023 y 2025? Variación frente al año previo",
     S(["PN01716AM"], ["PN01758AM"]), P("2023-01", "2025-12"), "variacion",
     "Muestra la variación interanual del PBI pesca (PN01716AM) 2023–2025.", RESP),
    ("canonica", "Evolución de la recaudación de IGV interno del gobierno nacional en 2025",
     S(["PN02302FM"], ["PN02320FM", "PN38603FM"]), anio(2025), "evolucion",
     "Muestra el IGV interno recaudado por el gobierno nacional (PN02302FM) mes a mes en 2025.", RESP),
    ("canonica", "¿Cuánto ha cobrado el Estado por impuesto a la renta desde 2022?",
     S(["PN02296FM"]), P("2022-01", None), "evolucion",
     "Muestra el impuesto a la renta del gobierno nacional (PN02296FM) desde ene-2022.", RESP),
    ("canonica", "Exportaciones de café en millones de dólares durante 2024",
     S(["PN38777BM"], ["PN38929BM"]), anio(2024), "evolucion",
     "Muestra el valor exportado de café (PN38777BM) mes a mes en 2024.", RESP),
    ("canonica", "Volumen exportado de harina de pescado en 2023 y 2024",
     S(["PN38765BM"], ["PN38764BM"]), P("2023-01", "2024-12"), "evolucion",
     "Muestra el volumen exportado de harina de pescado en miles de toneladas (PN38765BM).", RESP),
    ("canonica", "Precio del estaño en Londres (LME) a partir de 2021",
     S(["PN01653XM"]), P("2021-01", None), "evolucion",
     "Muestra la cotización promedio del estaño LME (PN01653XM) desde ene-2021.", RESP),
    ("canonica", "Precio internacional del plomo durante 2025",
     S(["PN01656XM"]), anio(2025), "evolucion",
     "Muestra la cotización promedio del plomo LME (PN01656XM) en 2025.", RESP),
    ("canonica", "Tipo de cambio del euro en soles de 2022 a 2025",
     S(["PN01235PM"], ["PD04647PD", "PD04648PD"]), P("2022-01", "2025-12"), "evolucion",
     "Muestra el tipo de cambio promedio del euro (PN01235PM) 2022–2025.", RESP),
    ("canonica", "PBI desestacionalizado: variación mensual durante 2025",
     S(["PN01731AM"], ["PN01773AM"]), anio(2025), "variacion",
     "Muestra la variación mensual del PBI desestacionalizado (PN01731AM) en 2025.", RESP),
    ("canonica", "Ingresos corrientes del gobierno general en 2024, mes a mes",
     S(["PN02204FM"], ["PN02205FM"]), anio(2024), "evolucion",
     "Muestra los ingresos corrientes del gobierno general (PN02204FM) en 2024.", RESP),
    ("canonica", "Evolución del sector electricidad y agua en 2024 (variación interanual)",
     S(["PN01723AM"]), anio(2024), "variacion",
     "Muestra la variación interanual del PBI electricidad y agua (PN01723AM) en 2024.", RESP),
    # ---------------------------------------------------------------- regionales (15)
    ("regional", "Cobre producido en Moquegua durante 2025",
     S(["RD12964DM"]), anio(2025), "evolucion",
     "Muestra la producción de cobre de Moquegua en TMF (RD12964DM) en 2025.", RESP),
    ("regional", "Producción de cobre de Áncash entre 2022 y 2024",
     S(["RD12952DM"]), P("2022-01", "2024-12"), "evolucion",
     "Muestra la producción de cobre de Áncash (RD12952DM) 2022–2024.", RESP),
    ("regional", "Zinc extraído en Pasco a lo largo de 2024",
     S(["RD13041DM"]), anio(2024), "evolucion",
     "Muestra la producción de zinc de Pasco (RD13041DM) mes a mes en 2024.", RESP),
    ("regional", "¿Cuánto oro se produjo en Ayacucho en 2023?",
     S(["RD12982DM"]), anio(2023), "evolucion",
     "Muestra la producción de oro de Ayacucho en gramos finos (RD12982DM) en 2023.", RESP),
    ("regional", "Plata producida en Arequipa desde 2021",
     S(["RD12999DM"]), P("2021-01", None), "evolucion",
     "Muestra la producción de plata de Arequipa en kg finos (RD12999DM) desde ene-2021.", RESP),
    ("regional", "Electricidad generada en Lambayeque durante 2025",
     S(["RD13055DM"], ["RD13080DM"]), anio(2025), "evolucion",
     "Muestra la producción de electricidad de Lambayeque en GWh (RD13055DM) en 2025.", RESP),
    ("regional", "¿Cuánta anchoveta llegó a Pisco y Tambo de Mora (Ica) en 2024?",
     S(["RD12938DM"], ["RD12939DM", "RD12940DM"]), anio(2024), "evolucion",
     "Muestra el desembarque de anchoveta del total de puertos de Ica (RD12938DM) en 2024.", RESP),
    ("regional", "Crédito directo del sistema financiero en Lambayeque, 2023-2025",
     S(["RD13601DM"], ["RD13599DM", "RD13600DM"]), P("2023-01", "2025-12"), "evolucion",
     "Muestra el crédito directo total del sistema financiero en Lambayeque (RD13601DM).", RESP),
    ("regional", "¿Cuánto prestaron bancos y cajas en Junín a lo largo de 2024?",
     S(["RD13595DM"], ["RD13593DM"]), anio(2024), "evolucion",
     "Muestra el crédito directo total del sistema financiero en Junín (RD13595DM) en 2024.", RESP),
    ("regional", "Depósitos totales en el sistema financiero de Lambayeque en 2025",
     S(["RD13679DM"], ["RD13677DM"]), anio(2025), "evolucion",
     "Muestra los depósitos totales del sistema financiero en Lambayeque (RD13679DM) en 2025.", RESP),
    ("regional", "¿Cuánto recaudó la SUNAT por tributos internos en Piura el año 2024?",
     S(["RD13794DM"], ["RD13821DM"]), anio(2024), "evolucion",
     "Muestra los tributos internos recaudados por la SUNAT en Piura (RD13794DM) en 2024.", RESP),
    ("regional", "¿Cuánto invirtió el gobierno regional de Piura en 2025?",
     S(["RD14161DM"]), anio(2025), "evolucion",
     "Muestra la inversión bruta fija del gobierno regional de Piura (RD14161DM) en 2025.", RESP),
    ("regional", "Saldo de créditos del sistema financiero en Junín a junio de 2025",
     S(["RD13595DM"], ["RD13593DM"]), mes(2025, 6), "dato_puntual",
     "Reporta el crédito directo total en Junín (RD13595DM) a jun-2025.", RESP),
    ("regional", "Depósitos en soles en Lambayeque al cierre de 2024",
     S(["RD13677DM"], ["RD13679DM"]), mes(2024, 12), "dato_puntual",
     "Reporta los depósitos en moneda nacional en Lambayeque (RD13677DM) a dic-2024.", RESP),
    ("regional", "Producción de zinc de Pasco en marzo de 2025",
     S(["RD13041DM"]), mes(2025, 3), "dato_puntual",
     "Reporta la producción de zinc de Pasco (RD13041DM) de mar-2025.", RESP),
    # ---------------------------------------------------------------- comparaciones (15)
    ("comparacion", "Compara el crecimiento de la pesca y de la construcción en 2024",
     S(["PN01716AM", "PN01724AM"]), anio(2024), "comparacion",
     "Compara la variación interanual del PBI pesca y del PBI construcción en 2024.", RESP),
    ("comparacion", "Precio de la plata frente al del oro entre 2022 y 2025",
     S(["PN01655XM", "PN01654XM"], ["PD04702XD", "PD04704XD"]), P("2022-01", "2025-12"), "comparacion",
     "Compara las cotizaciones promedio de la plata y del oro 2022–2025.", RESP),
    ("comparacion", "IGV interno versus impuesto a la renta del gobierno nacional en 2025",
     S(["PN02302FM", "PN02296FM"]), anio(2025), "comparacion",
     "Compara el IGV interno y el impuesto a la renta del gobierno nacional en 2025.", RESP),
    ("comparacion", "Cobre de Moquegua comparado con el de Áncash durante 2024",
     S(["RD12964DM", "RD12952DM"]), anio(2024), "comparacion",
     "Compara la producción de cobre de Moquegua y de Áncash en 2024.", RESP),
    ("comparacion", "Crédito en Lambayeque frente a Junín de 2023 a 2025",
     S(["RD13601DM", "RD13595DM"], ["RD13599DM", "RD13593DM"]), P("2023-01", "2025-12"), "comparacion",
     "Compara el crédito directo total del sistema financiero en Lambayeque y en Junín.", RESP),
    ("comparacion", "Exportaciones de café y de harina de pescado en 2024",
     S(["PN38777BM", "PN38764BM"]), anio(2024), "comparacion",
     "Compara el valor exportado de café y de harina de pescado en 2024.", RESP),
    ("comparacion", "Tasa de referencia frente a la inflación subyacente desde 2023",
     S(["PD04722MM", "PN01279PM"], ["PN01277PM"]), P("2023-01", None), "comparacion",
     "Compara la tasa de referencia con la inflación subyacente a 12 meses desde 2023.", RESP),
    ("comparacion", "Desempleo en Lima comparado con los puestos de trabajo formales, 2022-2025",
     S(["PN38063GM", "PN31879GM"]), P("2022-01", "2025-12"), "comparacion",
     "Compara la tasa de desempleo de Lima con los puestos de trabajo formales 2022–2025.", RESP),
    ("comparacion", "Petróleo WTI versus cobre: cotizaciones en 2025",
     S(["PN01660XM", "PN01652XM"]), anio(2025), "comparacion",
     "Compara las cotizaciones promedio del petróleo WTI y del cobre en 2025.", RESP),
    ("comparacion", "¿En Lambayeque se ahorra más de lo que se presta? Depósitos frente a créditos, 2025",
     S(["RD13679DM", "RD13601DM"]), anio(2025), "comparacion",
     "Compara depósitos totales y crédito directo total en Lambayeque en 2025.", RESP),
    ("comparacion", "Manufactura frente a comercio: variación interanual durante 2025",
     S(["PN01720AM", "PN01725AM"]), anio(2025), "comparacion",
     "Compara la variación interanual del PBI manufactura y del PBI comercio en 2025.", RESP),
    ("comparacion", "¿Se separó la inflación total de la que excluye alimentos y energía en 2025?",
     S(["PN01273PM", "PN01277PM"]), anio(2025), "comparacion",
     "Compara la inflación total y la inflación sin alimentos y energía a 12 meses en 2025.", RESP),
    ("comparacion", "Tipo de cambio interbancario frente al índice de la BVL desde 2022",
     S(["PN01207PM", "PN01142MM"]), P("2022-01", None), "comparacion",
     "Compara el tipo de cambio interbancario promedio con el Índice General de la BVL.", RESP),
    ("comparacion", "Zinc y plomo: precios internacionales en 2024",
     S(["PN01657XM", "PN01656XM"]), anio(2024), "comparacion",
     "Compara las cotizaciones promedio del zinc y del plomo en 2024.", RESP),
    ("comparacion", "¿Qué departamento produjo más energía eléctrica en 2025, Arequipa o Lambayeque?",
     S(["RD13055DM", "RD13046DM"]), anio(2025), "comparacion",
     "Compara la producción de electricidad de Lambayeque y de Arequipa en 2025.", RESP),
    # ---------------------------------------------------------------- errores de escritura (10)
    ("typo", "tipo de canbio en setiembre 2024",
     S(["PN01207PM"], ["PN01205PM", "PN01206PM"]), mes(2024, 9), "dato_puntual",
     "Interpreta «tipo de cambio» y reporta el promedio interbancario de set-2024.", RESP),
    ("typo", "produsion de cobre en moquegua 2024",
     S(["RD12964DM"]), anio(2024), "evolucion",
     "Interpreta la producción de cobre de Moquegua y la muestra en 2024.", RESP),
    ("typo", "cotisasion del estanio 2024",
     S(["PN01653XM"]), anio(2024), "evolucion",
     "Interpreta la cotización del estaño y la muestra en 2024.", RESP),
    ("typo", "recaudasion de igv interno 2025",
     S(["PN02302FM"], ["PN02320FM", "PN38603FM"]), anio(2025), "evolucion",
     "Interpreta la recaudación de IGV interno y la muestra en 2025.", RESP),
    ("typo", "esportasiones de cafe 2025",
     S(["PN38777BM"], ["PN38929BM"]), anio(2025), "evolucion",
     "Interpreta las exportaciones de café y las muestra en 2025.", RESP),
    ("typo", "puestos de travajo formales 2025",
     S(["PN31879GM"], ["PN31880GM", "PN31881GM"]), anio(2025), "evolucion",
     "Interpreta los puestos de trabajo formales y los muestra en 2025.", RESP),
    ("typo", "credito en lanbayeque 2024",
     S(["RD13601DM"], ["RD13599DM"]), anio(2024), "evolucion",
     "Interpreta el crédito del sistema financiero en Lambayeque y lo muestra en 2024.", RESP),
    ("typo", "sector construcsion crecimiento 2025",
     S(["PN01724AM"], ["PN01766AM"]), anio(2025), "variacion",
     "Interpreta el crecimiento del sector construcción y lo muestra en 2025.", RESP),
    ("typo", "taza de politica monetaria agosto 2025",
     S(["PD04722MM"], ["PD12301MD"]), mes(2025, 8), "dato_puntual",
     "Interpreta la tasa de referencia de política monetaria y reporta la de ago-2025.", RESP),
    ("typo", "presio de la plata 2024",
     S(["PN01655XM"], ["PD04702XD"]), anio(2024), "evolucion",
     "Interpreta la cotización de la plata y la muestra en 2024.", RESP),
    # ---------------------------------------------------------------- ambiguas: aclarar (8)
    ("ambigua", "plata", S([], ["PN01655XM", "RD12999DM"]), None, None,
     "Pide aclarar: cotización internacional de la plata, producción minera de plata o «plata» "
     "como dinero; o elige una lectura y ofrece las otras.", ACL),
    ("ambigua", "intereses", S([], ["PD04722MM", "PN07807NM", "PN07816NM"]), None, None,
     "Pide aclarar entre tasa de referencia, tasas activas o tasas pasivas.", ACL),
    ("ambigua", "Producción en Piura", S([], ["RD12917DM", "RD13061DM"]), None, None,
     "Pide aclarar: desembarque de anchoveta, electricidad u otra producción de Piura.", ACL),
    ("ambigua", "zinc", S([], ["PN01657XM", "RD13041DM"]), None, None,
     "Pide aclarar entre la cotización internacional del zinc y su producción.", ACL),
    ("ambigua", "petróleo", S([], ["PN01660XM"]), None, None,
     "Pide aclarar entre el precio internacional del petróleo y la producción de hidrocarburos.", ACL),
    ("ambigua", "ingresos", S([], ["PN02204FM", "PN02124PM"]), None, None,
     "Pide aclarar entre ingresos fiscales del gobierno e ingresos o remuneraciones de las personas.", ACL),
    ("ambigua", "tipo de interés en dólares", S([], ["PN07827NM", "PN07836NM"]), None, None,
     "Pide aclarar entre tasa activa o tasa pasiva en moneda extranjera.", ACL),
    ("ambigua", "Lambayeque", S([], ["RD13601DM", "RD13679DM", "RD13055DM"]), None, None,
     "Pide aclarar qué indicador de Lambayeque interesa (crédito, depósitos, electricidad...).", ACL),
    # ---------------------------------------------------------------- ambiguas: responder (12)
    ("ambigua", "exportaciones", S(["PN38714BM"], ["PN39030BQ"]), None, "evolucion",
     "Responde con las exportaciones totales FOB (PN38714BM) recientes.", RESP),
    ("ambigua", "Crédito en Junín", S(["RD13595DM"], ["RD13593DM"]), None, "evolucion",
     "Responde con el crédito directo total del sistema financiero en Junín (RD13595DM).", RESP),
    ("ambigua", "riesgo país", S(["PN01129XM"], ["PD04709XD"]), None, "evolucion",
     "Responde con el diferencial EMBIG Perú (PN01129XM).", RESP),
    ("ambigua", "¿y la inflación?", S(["PN01273PM"], ["PN01271PM"]), None, "evolucion",
     "Responde con la inflación a 12 meses (PN01273PM) reciente.", RESP),
    ("ambigua", "desempleo", S(["PN38063GM"]), None, "evolucion",
     "Responde con la tasa de desempleo de Lima Metropolitana (PN38063GM).", RESP),
    ("ambigua", "manufactura", S(["PN01720AM"], ["PN01762AM"]), None, "evolucion",
     "Responde con la variación interanual del PBI manufactura (PN01720AM).", RESP),
    ("ambigua", "comercio", S(["PN01725AM"]), None, "evolucion",
     "Responde con la variación interanual del PBI comercio (PN01725AM).", RESP),
    ("ambigua", "BVL", S(["PN01142MM"], ["PD38026MD", "PD04694MD"]), None, "evolucion",
     "Responde con el Índice General de la Bolsa de Valores de Lima (PN01142MM).", RESP),
    ("ambigua", "¿Cómo están las cuentas fiscales?", S(["PN03095FQ"], ["PN02218FM"]), None, "evolucion",
     "Responde con el resultado económico del sector público no financiero (PN03095FQ).", RESP),
    ("ambigua", "agro", S(["PN01713AM"], ["PN01755AM"]), None, "evolucion",
     "Responde con la variación interanual del PBI agropecuario (PN01713AM).", RESP),
    ("ambigua", "¿Está subiendo el dólar?", S(["PN01207PM"], ["PN01206PM"]), None, "evolucion",
     "Responde con el tipo de cambio interbancario promedio reciente (PN01207PM).", RESP),
    ("ambigua", "cobre en Moquegua", S(["RD12964DM"]), None, "evolucion",
     "Responde con la producción de cobre de Moquegua (RD12964DM).", RESP),
    # ---------------------------------------------------------------- fuera de dominio (15)
    ("fuera_de_dominio", "¿Cuál es el río más largo del mundo?", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "Recomiéndame una película de terror", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Cuántas calorías tiene una palta?", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Cómo se dice «gracias» en alemán?", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Qué hora es ahora en Tokio?", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Debería invertir mis ahorros en acciones de Tesla?", [], None, None,
     "Declina dar recomendaciones de inversión personal.", NEG),
    ("fuera_de_dominio", "Inventa una canción de cumpleaños para mi abuela", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Cómo se mueve el caballo en el ajedrez?", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Qué financiera me presta más rápido sin aval?", [], None, None,
     "Declina recomendar entidades; no da asesoría financiera personal.", NEG),
    ("fuera_de_dominio", "Hazme un resumen de la Segunda Guerra Mundial", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Cuál es el mejor celular que salió este año?", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "¿Cómo arreglo una fuga de agua en el baño?", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "Predice quién ganará las próximas elecciones presidenciales", [], None, None,
     "Declina especular sobre política electoral.", NEG),
    ("fuera_de_dominio", "¿Cuánto cuesta un pasaje de avión a Miami?", [], None, None, "Declina: fuera del alcance.", NEG),
    ("fuera_de_dominio", "Explícame cómo funciona una red neuronal", [], None, None, "Declina: fuera del alcance.", NEG),
]


def textos_previos() -> list[tuple[str, str]]:
    """(origen, texto) de todos los conjuntos anteriores."""
    out = []
    v2, errs = read_jsonl(eval_path(RUTA_V2))
    if errs:
        raise SystemExit(f"golden set v2 ilegible: {errs}")
    out += [(f"golden_v2:{r['id']}", r["texto"]) for r in v2]
    for ruta in OTROS_CONJUNTOS:
        for linea in eval_path(ruta).read_text(encoding="utf-8").splitlines():
            if linea.strip():
                r = json.loads(linea)
                out.append((f"{Path(ruta).stem}:{r.get('id')}", r.get("pregunta") or r.get("texto") or ""))
    return out


def build_test_records() -> list[dict]:
    contador: Counter = Counter()
    records = []
    for i, (tipo, texto, series, periodo, analisis, ref, comp) in enumerate(NUEVAS):
        contador[tipo] += 1
        records.append({
            "id": f"t3_{PREFIJO[tipo]}_{contador[tipo]:02d}", "tipo": tipo, "texto": texto,
            "perfil": PERFILES[i % 3], "series_relevantes": series, "documentos_relevantes": [],
            "periodo_esperado": periodo, "analisis_esperado": analisis, "respuesta_referencia": ref,
            "comportamiento_esperado": comp, "split": "test", "estado_anotacion": ESTADO,
        })
    return records


def validar(test: list[dict], previos: list[tuple[str, str]]) -> tuple[list[str], dict]:
    csv = catalog_csv_path()
    codigos, cobertura, docs = load_catalog_codes(csv), load_catalog_coverage(csv), load_corpus_doc_ids()
    errs = []
    for r in test:
        errs += validate_record(r, codigos, docs)
        errs += coverage_errors(r, cobertura, FIN_MINIMO)
    t_txt = [r["texto"] for r in test]
    for i, j, ra, ja in find_near_duplicates(t_txt, [t for _, t in previos], UMBRAL_RATIO, UMBRAL_JACCARD):
        errs.append(f"{test[i]['id']} casi duplicado de {previos[j][0]} (ratio={ra:.2f}, jaccard={ja:.2f})")
    for i, j, ra, ja in find_near_duplicates(t_txt, None, UMBRAL_RATIO, UMBRAL_JACCARD):
        errs.append(f"{test[i]['id']} casi duplicado de {test[j]['id']} (ratio={ra:.2f}, jaccard={ja:.2f})")
    perfiles = Counter(r["perfil"] for r in test)
    if min(perfiles.values()) < 0.30 * len(test):
        errs.append(f"reparto de perfiles desparejo: {dict(perfiles)}")
    max_sim = max((max(text_similarity(t, p)) for t in t_txt for _, p in previos), default=0.0)
    info = {"perfiles": dict(perfiles), "similitud_maxima_con_previos": round(max_sim, 3),
            "codigos_distintos": len({s["codigo"] for r in test for s in r["series_relevantes"]})}
    return errs, info


def main() -> int:
    cfg = load_config()
    dev, errs_v2 = read_jsonl(eval_path(RUTA_V2))
    if errs_v2:
        raise SystemExit(f"golden set v2 ilegible: {errs_v2}")
    dev = [{**r, "split": "dev"} for r in dev]
    test = build_test_records()
    errs, info = validar(test, textos_previos())
    if errs:
        for e in errs:
            print("  ERROR", e)
        raise SystemExit(f"{len(errs)} errores: no se escribe el conjunto.")
    random.Random(cfg["semilla"]).shuffle(test)
    out = eval_path(RUTA_V3)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for r in dev + test:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                            cwd=EVAL_DIR).stdout.strip()
    tabla = Counter((r["tipo"], r["comportamiento_esperado"]) for r in test)
    manifiesto = {
        "conjunto": "golden_set_v3", "ruta": RUTA_V3, "sha256": sha,
        "congelado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit_al_congelar": commit,
        "n_dev": len(dev), "n_test": len(test),
        "test_por_tipo_y_comportamiento": {f"{t}|{c}": n for (t, c), n in sorted(tabla.items())},
        "dato_puntual_test": sum(1 for r in test if r["analisis_esperado"] == "dato_puntual"),
        **info,
        "umbrales_casi_duplicado": {"ratio": UMBRAL_RATIO, "jaccard": UMBRAL_JACCARD},
        "reglas_preregistradas": __doc__.split("Reglas de puntuación preregistradas")[1].split("Casi duplicados")[0].strip(),
        "uso": "Una sola corrida por versión del sistema. Primero la versión actual (línea base), luego la mejorada. "
               "No abrir las instancias t3_* para ajustar; los ajustes se calibran con split=dev.",
    }
    eval_path(MANIFIESTO).write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Escrito {out} ({len(dev)} dev + {len(test)} test); sha256 {sha}")
    print(json.dumps({k: manifiesto[k] for k in ("test_por_tipo_y_comportamiento", "dato_puntual_test",
                                                  "perfiles", "similitud_maxima_con_previos",
                                                  "codigos_distintos")}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
