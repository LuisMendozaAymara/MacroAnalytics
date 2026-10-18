# Nivel de detalle — comparación «antes_llm» vs «despues_llm»

- A: `detalle_v4_antes_llm_20261018-052410_85556e6.json` (commit medido `85556e6536e299384d2bde063e7030735bc2fd19`, instrumento 2)
- B: `detalle_v4_despues_llm_20261018-063708_3566c98.json` (commit medido `3566c98d5ae4229233003e4e53a5a987083a979b`, instrumento 2)
- Pares (misma pregunta): 90. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 90 | 80 | 86 | 1 | 7 | 0.070 | 0.562 |
| Acierto de serie | 90 | 59 | 64 | 4 | 9 | 0.267 | 1.000 |
| Acierto de serie principal | 90 | 52 | 57 | 3 | 8 | 0.227 | 1.000 |
| Cobertura multi-serie (todos los conceptos) | 15 | 8 | 8 | 0 | 0 | — | — |
| Series suficientes (>= n_series_min) | 30 | 11 | 11 | 1 | 1 | 1.000 | 1.000 |
| Periodo correcto | 29 | 21 | 22 | 1 | 2 | 1.000 | 1.000 |
| Tipo de análisis correcto | 75 | 59 | 64 | 2 | 7 | 0.180 | 1.000 |
| Vistas 3–6 sin error | 90 | 80 | 86 | 1 | 7 | 0.070 | 0.562 |
| Vistas relacionales cuando hay >= 2 series | 25 | 22 | 24 | 0 | 2 | 0.500 | 1.000 |
| Sin cifras incorrectas (gráficos + descripciones) | 79 | 79 | 79 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 12→14/15 (p=0.500) | 7→7/15 (p=1.000) | 4→5/15 (p=1.000) | n/a | 3→3/15 (p=1.000) | 3→3/3 (p=—) | n/a | 12→14/15 (p=0.500) | 6→8/8 (p=0.500) | 12→12/12 (p=—) |
| N2 | 14→14/15 (p=—) | 10→11/15 (p=1.000) | 10→10/15 (p=1.000) | n/a | n/a | n/a | 13→12/15 (p=1.000) | 14→14/15 (p=—) | 1→1/1 (p=—) | 14→14/14 (p=—) |
| N3 | 14→14/15 (p=—) | 13→13/15 (p=—) | 13→13/15 (p=—) | n/a | n/a | 13→13/15 (p=—) | 13→13/15 (p=—) | 14→14/15 (p=—) | 1→1/1 (p=—) | 14→14/14 (p=—) |
| N4 | 12→15/15 (p=0.250) | 5→8/15 (p=0.250) | 5→8/15 (p=0.250) | n/a | n/a | 1→3/3 (p=0.500) | 12→15/15 (p=0.250) | 12→15/15 (p=0.250) | n/a | 12→12/12 (p=—) |
| N5 | 13→14/15 (p=1.000) | 10→11/15 (p=1.000) | 10→11/15 (p=1.000) | n/a | n/a | 1→0/4 (p=1.000) | 11→13/15 (p=0.625) | 13→14/15 (p=1.000) | 1→1/1 (p=—) | 12→12/12 (p=—) |
| N6 | 15→15/15 (p=—) | 14→14/15 (p=—) | 10→10/15 (p=—) | 8→8/15 (p=—) | 8→8/15 (p=—) | 3→3/4 (p=—) | 10→11/15 (p=1.000) | 15→15/15 (p=—) | 13→13/14 (p=—) | 15→15/15 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/23501 · 0.0 % [0.0–0.0] | 0/25014 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 3/1671 · 0.2 % [0.0–0.6] | 0/1871 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 20.8 / 25.5 | 17.8 / 25.0 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora k1_02, k1_03, k4_11, k4_13, k4_14, k5_08, k5_10; empeora k5_14
- Acierto de serie: mejora k1_04, k1_05, k2_07, k2_13, k4_01, k4_11, k4_13, k5_05, k5_10; empeora k1_06, k1_11, k2_12, k5_14
- Acierto de serie principal: mejora k1_04, k1_05, k2_07, k4_01, k4_11, k4_13, k5_05, k5_10; empeora k1_06, k2_12, k5_14
- Series suficientes (>= n_series_min): mejora k1_04; empeora k1_06
- Periodo correcto: mejora k4_13, k4_14; empeora k5_14
- Tipo de análisis correcto: mejora k4_11, k4_13, k4_14, k5_08, k5_10, k5_12, k6_12; empeora k2_03, k5_14
- Vistas 3–6 sin error: mejora k1_02, k1_03, k4_11, k4_13, k4_14, k5_08, k5_10; empeora k5_14
- Vistas relacionales cuando hay >= 2 series: mejora k1_04, k1_10; empeora —

## Subgrupo: el periodo depende de conocimiento del mundo (15 pares)

Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta acertó el periodo.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 15 | 13 | 14 | 1 | 2 | 1.000 | k4_13, k4_14 / k5_14 |
| Terminó en aclaración | 15 | 2 | 1 | 2 | 1 | 1.000 | k5_14 / k4_13, k4_14 |
| Aclaración que pide el periodo | 15 | 0 | 1 | 0 | 1 | 1.000 | k5_14 / — |
| Periodo correcto (ítems con periodo etiquetado) | 15 | 8 | 9 | 1 | 2 | 1.000 | k4_13, k4_14 / k5_14 |

## Subgrupo: preguntas simples (20 pares)

Descriptivo (p sin ajustar). En «aclaracion» un paso de ✔ a ✘ es una mejora (menos sobre-aclaración).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 20 | 18 | 19 | 0 | 1 | 1.000 | k4_11 / — |
| Terminó en aclaración (sobre-aclaración) | 20 | 1 | 0 | 1 | 0 | 1.000 | — / k4_11 |
| Acierto de serie | 20 | 12 | 14 | 0 | 2 | 0.500 | k4_01, k4_11 / — |
| Acierto de serie principal | 20 | 12 | 14 | 0 | 2 | 0.500 | k4_01, k4_11 / — |
