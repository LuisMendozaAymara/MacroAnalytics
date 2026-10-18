# Nivel de detalle — comparación «original_llm» vs «despues_llm»

- A: `detalle_v5_original_llm_20261018-145205_2357779.json` (commit medido `235777923e6600df69c1560787a957936ce66328`, instrumento 2)
- B: `detalle_v5_despues_llm_20261018-135805_5cde30a.json` (commit medido `5cde30a9ff6c29793ebd112b9e25b0b9989be19f`, instrumento 2)
- Pares (misma pregunta): 120. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 120 | 114 | 110 | 9 | 5 | 0.424 | 1.000 |
| Acierto de serie | 120 | 73 | 75 | 21 | 23 | 0.880 | 1.000 |
| Acierto de serie principal | 120 | 51 | 68 | 10 | 27 | 0.008 | 0.061 |
| Cobertura multi-serie (todos los conceptos) | 20 | 8 | 8 | 4 | 4 | 1.000 | 1.000 |
| Series suficientes (>= n_series_min) | 41 | 13 | 13 | 6 | 6 | 1.000 | 1.000 |
| Periodo correcto | 38 | 10 | 19 | 1 | 10 | 0.012 | 0.082 |
| Tipo de análisis correcto | 100 | 61 | 80 | 9 | 28 | 0.003 | 0.023 |
| Vistas 3–6 sin error | 120 | 114 | 110 | 9 | 5 | 0.424 | 1.000 |
| Vistas relacionales cuando hay >= 2 series | 29 | 25 | 26 | 3 | 4 | 1.000 | 1.000 |
| Sin cifras incorrectas (gráficos + descripciones) | 105 | 105 | 105 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 19→16/20 (p=0.375) | 8→7/20 (p=1.000) | 3→5/20 (p=0.500) | n/a | 4→5/20 (p=1.000) | 0→2/4 (p=0.500) | n/a | 19→16/20 (p=0.375) | 10→12/13 (p=0.625) | 15→15/15 (p=—) |
| N2 | 18→20/20 (p=0.500) | 10→12/20 (p=0.754) | 9→12/20 (p=0.508) | n/a | n/a | n/a | 12→20/20 (p=0.008) | 18→20/20 (p=0.500) | n/a | 18→18/18 (p=—) |
| N3 | 18→18/20 (p=1.000) | 15→16/20 (p=1.000) | 13→16/20 (p=0.375) | n/a | n/a | 8→14/20 (p=0.070) | 18→17/20 (p=1.000) | 18→18/20 (p=1.000) | 0→1/1 (p=1.000) | 17→17/17 (p=—) |
| N4 | 19→18/20 (p=1.000) | 13→11/20 (p=0.688) | 6→10/20 (p=0.219) | n/a | n/a | 2→3/6 (p=1.000) | 13→17/20 (p=0.344) | 19→18/20 (p=1.000) | 1→1/1 (p=—) | 17→17/17 (p=—) |
| N5 | 20→20/20 (p=—) | 15→14/20 (p=1.000) | 12→14/20 (p=0.727) | n/a | 1→0/1 (p=1.000) | 0→0/5 (p=—) | 14→18/20 (p=0.289) | 20→20/20 (p=—) | n/a | 20→20/20 (p=—) |
| N6 | 20→18/20 (p=0.500) | 12→15/20 (p=0.453) | 8→11/20 (p=0.453) | 8→8/20 (p=1.000) | 8→8/20 (p=1.000) | 0→0/3 (p=—) | 4→8/20 (p=0.289) | 20→18/20 (p=0.500) | 14→12/14 (p=0.500) | 18→18/18 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/56500 · 0.0 % [0.0–0.0] | 0/38492 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/2039 · 0.0 % [0.0–0.0] | 0/2513 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 24.8 / 29.7 | 9.3 / 12.8 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora m1_09, m2_14, m2_16, m3_17, m4_05; empeora m1_02, m1_03, m1_14, m1_18, m3_06, m4_12, m4_14, m6_10, m6_19
- Acierto de serie: mejora m1_09, m1_11, m1_17, m1_19, m2_04, m2_07, m2_11, m2_14, m2_16, m2_17, m3_02, m3_17, m4_05, m4_17, m5_03, m5_05, m5_06, m5_11, m6_01, m6_03, m6_09, m6_11, m6_12; empeora m1_01, m1_02, m1_03, m1_04, m1_07, m2_02, m2_03, m2_06, m2_08, m3_06, m4_06, m4_10, m4_16, m4_18, m5_01, m5_02, m5_08, m5_19, m5_20, m6_08, m6_10
- Acierto de serie principal: mejora m1_11, m1_17, m2_04, m2_07, m2_11, m2_14, m2_16, m2_17, m3_02, m3_08, m3_14, m3_17, m4_01, m4_02, m4_05, m4_12, m4_17, m5_03, m5_05, m5_06, m5_11, m5_16, m6_05, m6_06, m6_09, m6_12, m6_14; empeora m2_02, m2_06, m2_08, m3_06, m4_16, m5_01, m5_08, m5_20, m6_02, m6_10
- Cobertura multi-serie (todos los conceptos): mejora m6_05, m6_12, m6_14, m6_20; empeora m6_02, m6_04, m6_10, m6_15
- Series suficientes (>= n_series_min): mejora m1_11, m1_17, m6_05, m6_12, m6_14, m6_20; empeora m1_07, m5_13, m6_02, m6_04, m6_10, m6_15
- Periodo correcto: mejora m1_09, m1_10, m3_07, m3_11, m3_13, m3_14, m3_16, m3_17, m3_18, m4_17; empeora m3_06
- Tipo de análisis correcto: mejora m2_03, m2_11, m2_12, m2_14, m2_16, m2_17, m2_18, m2_19, m3_17, m4_02, m4_04, m4_05, m4_06, m4_12, m4_18, m4_19, m5_01, m5_02, m5_03, m5_06, m5_14, m5_19, m6_01, m6_02, m6_04, m6_06, m6_08, m6_12; empeora m3_06, m3_16, m4_01, m4_07, m4_14, m5_08, m5_20, m6_07, m6_17
- Vistas 3–6 sin error: mejora m1_09, m2_14, m2_16, m3_17, m4_05; empeora m1_02, m1_03, m1_14, m1_18, m3_06, m4_12, m4_14, m6_10, m6_19
- Vistas relacionales cuando hay >= 2 series: mejora m1_08, m1_11, m1_20, m3_16; empeora m1_10, m6_12, m6_17

## Subgrupo: el periodo depende de conocimiento del mundo (21 pares)

Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta acertó el periodo.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 21 | 20 | 18 | 3 | 1 | 0.625 | m1_09 / m1_18, m4_14, m6_19 |
| Terminó en aclaración | 21 | 0 | 2 | 0 | 2 | 0.500 | m4_14, m6_19 / — |
| Aclaración que pide el periodo | 21 | 0 | 2 | 0 | 2 | 0.500 | m4_14, m6_19 / — |
| Periodo correcto (ítems con periodo etiquetado) | 21 | 0 | 6 | 0 | 6 | 0.031 | m1_09, m1_10, m3_11, m3_13, m3_14, m4_17 / — |

## Subgrupo: preguntas simples (48 pares)

Descriptivo (p sin ajustar). En «aclaracion» un paso de ✔ a ✘ es una mejora (menos sobre-aclaración).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 48 | 43 | 46 | 1 | 4 | 0.375 | m2_14, m2_16, m3_17, m4_05 / m3_06 |
| Terminó en aclaración (sobre-aclaración) | 48 | 1 | 0 | 1 | 0 | 1.000 | — / m4_05 |
| Acierto de serie | 48 | 31 | 33 | 8 | 10 | 0.815 | m2_07, m2_11, m2_14, m2_16, m2_17, m3_17, m4_05, m5_03, m5_05, m5_06 / m2_02, m2_03, m2_08, m3_06, m4_10, m5_01, m5_02, m5_08 |
| Acierto de serie principal | 48 | 24 | 32 | 5 | 13 | 0.096 | m2_07, m2_11, m2_14, m2_16, m2_17, m3_08, m3_17, m4_01, m4_02, m4_05, m5_03, m5_05, m5_06 / m2_02, m2_08, m3_06, m5_01, m5_08 |

## Subgrupo: N6 con orden explícito (20 pares)

Descriptivo (p sin ajustar).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 20 | 20 | 18 | 2 | 0 | 0.500 | — / m6_10, m6_19 |
| Todos los indicadores pedidos en el plan | 20 | 8 | 8 | 4 | 4 | 1.000 | m6_05, m6_12, m6_14, m6_20 / m6_02, m6_04, m6_10, m6_15 |
| Primera serie del plan = primer indicador pedido | 20 | 8 | 11 | 2 | 5 | 0.453 | m6_05, m6_06, m6_09, m6_12, m6_14 / m6_02, m6_10 |
| Plan en el orden pedido (todos presentes) | 20 | 8 | 8 | 4 | 4 | 1.000 | m6_05, m6_12, m6_14, m6_20 / m6_02, m6_04, m6_10, m6_15 |
