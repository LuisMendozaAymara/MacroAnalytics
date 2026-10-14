# OE4: comparación con el instrumento corregido

Las cifras oficiales de OE4 salen ahora del arnés corregido. Las dos corridas se volvieron a puntuar con el mismo instrumento:

- **Antes:** respuestas de `b0589c9`.
- **Después:** respuestas de `fbb0273`.

La re-puntuación se hizo sin conexión, a partir de las respuestas crudas guardadas:

- `oe4_respuestas_crudas_20261013-230817_b0589c9.json`
- `oe4_respuestas_crudas_20261013-232834_b0589c9.json`
- `oe4_respuestas_crudas_20261014-051445_fbb0273.json`

No hubo consultas nuevas al backend ni llamadas al LLM. Durante la re-puntuación, `OPENAI_API_KEY` estaba vacía. Las respuestas de gpt-4o-mini salen de la caché, sin ningún fallo de caché. **Gasto: 0 USD.**

Datos de esta comparación: `oe4_comparacion_instrumento_corregido_20261014-052930_fbb0273.json`.

## Correcciones del instrumento

El código está en `evaluation/run_oe4.py` y `evaluation/cifras.py`. Cada corrección está documentada en el README y en `procedencia.correccion_instrumento`.

1. **Verdad pedida según la frecuencia de la serie.** El rango se pide a la API en el formato propio de cada frecuencia:
   - anual: `AAAA`
   - trimestral: `AAAA-t`
   - diaria: `AAAA-M-D`
   - mensual: `AAAA-M`

   Antes se pedía `AAAA-M` a todas las series no anuales. Con eso, la API truncaba la ventana de las trimestrales y devolvía «n.d.» en las diarias.
2. **Plantilla «se mantuvo en X».** Ahora se reconoce. Antes esas descripciones caían en «no_reconocida» y se contaban como incorrectas.
3. **Rango graficado en consultas de dato puntual.** El histograma y la descripción de la cascada se recalculan sobre el rango que la respuesta grafica, no sobre el mes único de la consulta.
4. **Cifra puntual desde el KPI.** `linea_base()` toma la cifra de la plataforma de la vista KPI y nunca de la cascada.

Pruebas añadidas:

- `tests/test_cifras.py::test_plantilla_se_mantuvo`
- `tests/test_instrumento_oe4.py`

Resultado: 55/55 pruebas del arnés en verde.

## Resultados oficiales con el instrumento corregido

| Indicador | Antes (b0589c9) | Después (fbb0273) |
|---|---|---|
| **Cifras incorrectas en gráficos y descripciones** | **16,07 % (723/4 498)** | **0,00 % (0/7 225)** |
| Valores graficados incorrectos | 16,77 % (675/4 025) | 0 % (0/6 709) |
| Descripciones incorrectas | 10,15 % (48/473) | 0 % (0/516) |
| Por causa: valor de otra serie (intercambio de series) | 450 (`amb_01`, `can_12`, `typ_05`) | 0 |
| Por causa: histograma con variación de la variación | 191 (`can_05`, `cmp_05`, `reg_07`, `reg_09`) | 0 |
| Por causa: sin diagnóstico | 34 (`can_12`, `typ_05`) | 0 |
| Incorrectas por origen | histograma 203, valor graficado 444, cascada 24, KPI 4 | ninguna |
| Cifras del informe LLM respaldadas | 92,99 % (146/157) | 90,70 % (156/172) |
| Cifras LLM no respaldadas o inconsistentes | 11 (4 coinciden con la web) | 16 (7 coinciden con la web) |
| Cifras LLM frente a la API (respaldadas / inconsistentes / no respaldadas) | 137 / 7 / 13 | 156 / 4 / 12 |
| Cifra puntual: plataforma | 28,6 % (2/7) | **42,9 % (3/7)** |
| Cifra puntual: gpt-4o-mini con la pregunta original | 0 % (0/7) | 0 % (0/7) |
| Cifra puntual: gpt-4o-mini con la serie explícita | 0 % (0/7) | 0 % (0/7) |
| Cifra puntual: gpt-4o-mini con estimación forzada | 14,3 % (1/7) | 14,3 % (1/7) |

Sobre la cifra puntual:

- En ambas corridas la plataforma no muestra la cifra objetivo en 4 de las 7 instancias: `can_01`, `can_02`, `can_04` y `can_07`.
- En la línea base, `can_12` sigue contando como incorrecta, y con razón: el KPI mostraba 0.3995, que es el valor de PN01276PM.

### Lo que confirma que las correcciones no ocultan errores

- La línea base queda **igual** que con el instrumento anterior: 723/4 498, con las mismas causas y las mismas consultas afectadas.
- El 0 % de fbb0273 coincide con la verificación manual previa contra la API de las 49 cifras residuales.

## Transparencia: cifras con el instrumento ANTERIOR

| Indicador | Antes (b0589c9) | Después (fbb0273) |
|---|---|---|
| Cifras incorrectas en gráficos y descripciones | 16,07 % (723/4 498) | 32,88 % (2 369/7 205) |
| Cifras LLM respaldadas | 92,99 % | 90,70 % |
| Cifra puntual: plataforma vs. gpt-4o-mini con estimación forzada | 28,6 % vs. 14,3 % | 28,6 % vs. 14,3 % |

Con el instrumento anterior, las 2 369 cifras se reparten así:

| Causa | Cifras |
|---|---|
| Serie diaria sin verdad | 2 291 |
| Series trimestrales con verdad truncada | 29 |
| Rango de un mes en dato puntual | 45 |
| Plantilla «se mantuvo» no reconocida | 4 |

Las 2 369 eran artefactos del instrumento.

## Otros indicadores (sin cambios; ya medidos en `oe4_comparacion_antes_despues_20261014-052208_fbb0273`)

| Indicador | Antes | Después |
|---|---|---|
| Consultas «responder» con resultado | 24/31 | 26/31 |
| Fuente en metadata y en todos los gráficos | 100 % / 100 % | 100 % / 100 % |
| Fuente explícita en el texto del informe | 3,23 % | 0 % |
| Trazas RAG (todas / con resultado) | 85,4 % / 93,5 % | 73,2 % / 100 % |
| Negativa fuera de dominio (criterio actual) | 1/7 | 7/7 |
| Aclaración en ambiguas | 0/3 | 1/3 |
| Latencia de cliente, solo resultados, p50 / p95 | 24,6 s / 42,0 s | 21,1 s / 31,7 s |
| Caída `sin_clave` / `proveedor_caido`: consultas con resultado | 6/6 / 2/6 | 6/6 / 6/6 |

## Archivos

Resúmenes re-puntuados en `results/` (con sus CSV de cifras, informe LLM, línea base y trazas):

- `oe4_resumen_instrumento_corregido_respb0589c9_20261014-052813_fbb0273.json`
- `oe4_resumen_instrumento_corregido_respfbb0273_20261014-052838_fbb0273.json`

Figuras en `figures/`:

- `oe4_exactitud_cifras_instrumento_corregido_respfbb0273_20261014-052842_fbb0273.png`
- `oe4_exactitud_cifras_instrumento_corregido_respb0589c9_20261014-052818_fbb0273.png`
