# Nivel de detalle — comparación «antes» vs «despues»

- A: `detalle_v2_antes_20261018-004247_2357779.json` (commit medido `235777923e6600df69c1560787a957936ce66328`, instrumento 2)
- B: `detalle_v2_despues_20261018-012026_06e0f2a.json` (commit medido `06e0f2a0ea8478d40b21c0dacff6d697afb22c08`, instrumento 2)
- Pares (misma pregunta): 60. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 60 | 49 | 52 | 4 | 7 | 0.549 | 1.000 |
| Acierto de serie | 60 | 22 | 24 | 7 | 9 | 0.804 | 1.000 |
| Acierto de serie principal | 60 | 17 | 23 | 4 | 10 | 0.180 | 1.000 |
| Cobertura multi-serie (todos los conceptos) | 10 | 0 | 5 | 0 | 5 | 0.062 | 0.562 |
| Series suficientes (>= n_series_min) | 20 | 2 | 5 | 2 | 5 | 0.453 | 1.000 |
| Periodo correcto | 19 | 14 | 16 | 1 | 3 | 0.625 | 1.000 |
| Tipo de análisis correcto | 50 | 27 | 37 | 5 | 15 | 0.041 | 0.414 |
| Vistas 3–6 sin error | 60 | 49 | 52 | 4 | 7 | 0.549 | 1.000 |
| Vistas relacionales cuando hay >= 2 series | 5 | 4 | 5 | 0 | 1 | 1.000 | 1.000 |
| Sin cifras incorrectas (gráficos + descripciones) | 45 | 45 | 44 | 1 | 0 | 1.000 | 1.000 |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 7→5/10 (p=0.500) | 2→0/10 (p=0.500) | 2→0/10 (p=0.500) | n/a | 1→0/10 (p=1.000) | n/a | n/a | 7→5/10 (p=0.500) | 2→2/2 (p=—) | 5→5/5 (p=—) |
| N2 | 10→9/10 (p=1.000) | 4→3/10 (p=1.000) | 2→3/10 (p=1.000) | n/a | n/a | n/a | 7→9/10 (p=0.625) | 10→9/10 (p=1.000) | n/a | 9→9/9 (p=—) |
| N3 | 6→9/10 (p=0.250) | 4→7/10 (p=0.250) | 3→6/10 (p=0.250) | n/a | n/a | 6→8/10 (p=0.625) | 4→7/10 (p=0.250) | 6→9/10 (p=0.250) | 0→1/1 (p=1.000) | 6→6/6 (p=—) |
| N4 | 10→10/10 (p=—) | 1→4/10 (p=0.250) | 1→4/10 (p=0.250) | n/a | n/a | 1→1/1 (p=—) | 7→9/10 (p=0.625) | 10→10/10 (p=—) | n/a | 10→10/10 (p=—) |
| N5 | 7→10/10 (p=0.250) | 4→4/10 (p=1.000) | 4→4/10 (p=1.000) | n/a | n/a | 4→4/5 (p=—) | 7→6/10 (p=1.000) | 7→10/10 (p=0.250) | n/a | 7→7/7 (p=—) |
| N6 | 9→9/10 (p=1.000) | 7→6/10 (p=1.000) | 5→6/10 (p=1.000) | 0→5/10 (p=0.062) | 1→5/10 (p=0.219) | 3→3/3 (p=—) | 2→6/10 (p=0.219) | 9→9/10 (p=1.000) | 2→2/2 (p=—) | 8→7/8 (p=1.000) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/9583 · 0.0 % [0.0–0.0] | 0/7334 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/1214 · 0.0 % [0.0–0.0] | 2/1144 · 0.2 % [0.0–0.6] |
| Latencia p50 / p95 (s) | 1.1 / 2.3 | 0.4 / 1.2 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora p3_02, p3_03, p3_07, p5_06, p5_07, p5_10, p6_02; empeora p1_06, p1_07, p2_07, p6_05
- Acierto de serie: mejora p2_09, p3_02, p3_08, p3_10, p4_01, p4_02, p4_04, p5_09, p6_02; empeora p1_09, p1_10, p2_02, p2_06, p5_02, p6_04, p6_08
- Acierto de serie principal: mejora p2_09, p3_02, p3_08, p3_10, p4_01, p4_02, p4_04, p5_09, p6_02, p6_09; empeora p1_09, p1_10, p5_02, p6_08
- Cobertura multi-serie (todos los conceptos): mejora p6_01, p6_02, p6_03, p6_06, p6_09; empeora —
- Series suficientes (>= n_series_min): mejora p6_01, p6_02, p6_03, p6_06, p6_09; empeora p1_09, p6_10
- Periodo correcto: mejora p3_02, p3_06, p3_07; empeora p3_01
- Tipo de análisis correcto: mejora p2_02, p2_03, p2_04, p3_03, p3_07, p3_10, p4_05, p4_07, p4_10, p5_10, p6_01, p6_02, p6_03, p6_06, p6_09; empeora p2_07, p4_03, p5_03, p5_04, p6_04
- Vistas 3–6 sin error: mejora p3_02, p3_03, p3_07, p5_06, p5_07, p5_10, p6_02; empeora p1_06, p1_07, p2_07, p6_05
- Vistas relacionales cuando hay >= 2 series: mejora p3_04; empeora —
- Sin cifras incorrectas (gráficos + descripciones): mejora —; empeora p6_07
