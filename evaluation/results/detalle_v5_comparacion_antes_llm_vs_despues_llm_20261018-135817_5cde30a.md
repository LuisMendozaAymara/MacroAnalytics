# Nivel de detalle — comparación «antes_llm» vs «despues_llm»

- A: `detalle_v5_antes_llm_20261018-122817_15860b7.json` (commit medido `15860b772c08dee16f4f2df0488e9e2c18d22df9`, instrumento 2)
- B: `detalle_v5_despues_llm_20261018-135805_5cde30a.json` (commit medido `5cde30a9ff6c29793ebd112b9e25b0b9989be19f`, instrumento 2)
- Pares (misma pregunta): 120. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 120 | 112 | 110 | 2 | 0 | 0.500 | 1.000 |
| Acierto de serie | 120 | 76 | 75 | 3 | 2 | 1.000 | 1.000 |
| Acierto de serie principal | 120 | 67 | 68 | 2 | 3 | 1.000 | 1.000 |
| Cobertura multi-serie (todos los conceptos) | 20 | 9 | 8 | 3 | 2 | 1.000 | 1.000 |
| Series suficientes (>= n_series_min) | 41 | 15 | 13 | 3 | 1 | 0.625 | 1.000 |
| Periodo correcto | 38 | 20 | 19 | 1 | 0 | 1.000 | 1.000 |
| Tipo de análisis correcto | 100 | 83 | 80 | 4 | 1 | 0.375 | 1.000 |
| Vistas 3–6 sin error | 120 | 112 | 110 | 2 | 0 | 0.500 | 1.000 |
| Vistas relacionales cuando hay >= 2 series | 32 | 28 | 27 | 2 | 1 | 1.000 | 1.000 |
| Sin cifras incorrectas (gráficos + descripciones) | 110 | 110 | 110 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 17→16/20 (p=1.000) | 6→7/20 (p=1.000) | 5→5/20 (p=—) | n/a | 5→5/20 (p=—) | 2→2/4 (p=—) | n/a | 17→16/20 (p=1.000) | 13→12/14 (p=1.000) | 16→16/16 (p=—) |
| N2 | 20→20/20 (p=—) | 12→12/20 (p=—) | 11→12/20 (p=1.000) | n/a | n/a | n/a | 19→20/20 (p=1.000) | 20→20/20 (p=—) | n/a | 20→20/20 (p=—) |
| N3 | 18→18/20 (p=—) | 15→16/20 (p=1.000) | 15→16/20 (p=1.000) | n/a | n/a | 14→14/20 (p=—) | 17→17/20 (p=—) | 18→18/20 (p=—) | 1→1/1 (p=—) | 18→18/18 (p=—) |
| N4 | 18→18/20 (p=—) | 12→11/20 (p=1.000) | 10→10/20 (p=1.000) | n/a | n/a | 3→3/6 (p=—) | 18→17/20 (p=1.000) | 18→18/20 (p=—) | 1→1/1 (p=—) | 18→18/18 (p=—) |
| N5 | 20→20/20 (p=—) | 14→14/20 (p=—) | 14→14/20 (p=—) | n/a | 0→0/1 (p=—) | 0→0/5 (p=—) | 19→18/20 (p=1.000) | 20→20/20 (p=—) | 1→1/1 (p=—) | 20→20/20 (p=—) |
| N6 | 19→18/20 (p=1.000) | 17→15/20 (p=0.500) | 12→11/20 (p=1.000) | 9→8/20 (p=1.000) | 10→8/20 (p=0.625) | 1→0/3 (p=1.000) | 10→8/20 (p=0.500) | 19→18/20 (p=1.000) | 12→12/15 (p=—) | 18→18/18 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/42799 · 0.0 % [0.0–0.0] | 0/38492 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/2473 · 0.0 % [0.0–0.0] | 0/2513 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 10.6 / 15.6 | 9.3 / 12.8 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora —; empeora m1_03, m6_19
- Acierto de serie: mejora m1_09, m3_01; empeora m4_16, m6_07, m6_19
- Acierto de serie principal: mejora m2_04, m3_01, m4_01; empeora m4_16, m6_07
- Cobertura multi-serie (todos los conceptos): mejora m6_14, m6_17; empeora m6_04, m6_07, m6_09
- Series suficientes (>= n_series_min): mejora m6_17; empeora m6_04, m6_07, m6_09
- Periodo correcto: mejora —; empeora m6_19
- Tipo de análisis correcto: mejora m2_06; empeora m4_07, m5_08, m6_07, m6_09
- Vistas 3–6 sin error: mejora —; empeora m1_03, m6_19
- Vistas relacionales cuando hay >= 2 series: mejora m1_20; empeora m1_09, m1_10

## Subgrupo: el periodo depende de conocimiento del mundo (21 pares)

Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta acertó el periodo.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 21 | 19 | 18 | 1 | 0 | 1.000 | — / m6_19 |
| Terminó en aclaración | 21 | 1 | 2 | 0 | 1 | 1.000 | m6_19 / — |
| Aclaración que pide el periodo | 21 | 1 | 2 | 0 | 1 | 1.000 | m6_19 / — |
| Periodo correcto (ítems con periodo etiquetado) | 21 | 7 | 6 | 1 | 0 | 1.000 | — / m6_19 |

## Subgrupo: preguntas simples (48 pares)

Descriptivo (p sin ajustar). En «aclaracion» un paso de ✔ a ✘ es una mejora (menos sobre-aclaración).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 48 | 46 | 46 | 0 | 0 | — | — / — |
| Terminó en aclaración (sobre-aclaración) | 48 | 0 | 0 | 0 | 0 | — | — / — |
| Acierto de serie | 48 | 32 | 33 | 0 | 1 | 1.000 | m3_01 / — |
| Acierto de serie principal | 48 | 30 | 32 | 0 | 2 | 0.500 | m3_01, m4_01 / — |

## Subgrupo: N6 con orden explícito (20 pares)

Descriptivo (p sin ajustar).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 20 | 19 | 18 | 1 | 0 | 1.000 | — / m6_19 |
| Todos los indicadores pedidos en el plan | 20 | 9 | 8 | 3 | 2 | 1.000 | m6_14, m6_17 / m6_04, m6_07, m6_09 |
| Primera serie del plan = primer indicador pedido | 20 | 12 | 11 | 1 | 0 | 1.000 | — / m6_07 |
| Plan en el orden pedido (todos presentes) | 20 | 9 | 8 | 3 | 2 | 1.000 | m6_14, m6_17 / m6_04, m6_07, m6_09 |
