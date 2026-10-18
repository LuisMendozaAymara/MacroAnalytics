# Nivel de detalle — comparación «antes» vs «despues»

- A: `detalle_v1_antes_20261017-232537_02d9fcf.json` (commit `02d9fcf6ca2922fcf01ace936c1e109b084ccaf3`)
- B: `detalle_v1_despues_20261018-001840_eb051b5.json` (commit `eb051b5c88fe07f6445b2814325d7f1aeec839b1`)
- Pares (misma pregunta): 60. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 60 | 56 | 44 | 13 | 1 | 0.002 | 0.016 |
| Acierto de serie | 60 | 30 | 35 | 7 | 12 | 0.359 | 1.000 |
| Acierto de serie principal | 60 | 28 | 34 | 6 | 12 | 0.238 | 1.000 |
| Cobertura multi-serie (todos los conceptos) | 10 | 3 | 5 | 1 | 3 | 0.625 | 1.000 |
| Series suficientes (>= n_series_min) | 19 | 6 | 7 | 2 | 3 | 1.000 | 1.000 |
| Periodo correcto | 18 | 14 | 12 | 2 | 0 | 0.500 | 1.000 |
| Tipo de análisis correcto | 53 | 41 | 43 | 4 | 6 | 0.754 | 1.000 |
| Vistas 3–6 sin error | 60 | 56 | 44 | 13 | 1 | 0.002 | 0.016 |
| Vistas relacionales cuando hay >= 2 series | 7 | 5 | 5 | 0 | 0 | — | — |
| Sin cifras incorrectas (gráficos + descripciones) | 43 | 38 | 38 | 2 | 2 | 1.000 | 1.000 |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 8→3/10 (p=0.062) | 3→3/10 (p=—) | 3→2/10 (p=1.000) | n/a | 3→2/9 (p=1.000) | n/a | 2→2/3 (p=—) | 8→3/10 (p=0.062) | 1→1/3 (p=—) | 0→1/3 (p=1.000) |
| N2 | 10→10/10 (p=—) | 7→9/10 (p=0.500) | 7→9/10 (p=0.500) | n/a | n/a | n/a | 9→10/10 (p=1.000) | 10→10/10 (p=—) | n/a | 9→9/10 (p=—) |
| N3 | 9→6/10 (p=0.250) | 7→5/10 (p=0.625) | 5→5/10 (p=1.000) | n/a | n/a | 6→4/10 (p=0.500) | 6→6/10 (p=1.000) | 9→6/10 (p=0.250) | n/a | 6→6/6 (p=—) |
| N4 | 10→8/10 (p=0.500) | 1→5/10 (p=0.125) | 1→5/10 (p=0.125) | n/a | n/a | 2→2/2 (p=—) | 9→8/10 (p=1.000) | 10→8/10 (p=0.500) | n/a | 8→7/8 (p=1.000) |
| N5 | 10→10/10 (p=—) | 6→7/10 (p=1.000) | 6→7/10 (p=1.000) | n/a | n/a | 3→3/3 (p=—) | 10→10/10 (p=—) | 10→10/10 (p=—) | n/a | 9→9/10 (p=1.000) |
| N6 | 9→7/10 (p=0.625) | 6→6/10 (p=1.000) | 6→6/10 (p=1.000) | 3→5/10 (p=0.625) | 3→5/10 (p=0.625) | 3→3/3 (p=—) | 5→7/10 (p=0.688) | 9→7/10 (p=0.625) | 4→4/4 (p=—) | 6→6/6 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/10464 · 0.0 % [0.0–0.0] | 20/8450 · 0.2 % [0.0–0.8] |
| Ranuras de descripción incorrectas | 12/1309 · 0.9 % [0.2–1.7] | 19/1012 · 1.9 % [0.3–4.3] |
| Latencia p50 / p95 (s) | 0.6 / 3.6 | 0.6 / 1.0 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora d6_09; empeora d1_04, d1_05, d1_06, d1_08, d1_09, d3_01, d3_03, d3_04, d4_03, d4_10, d6_02, d6_03, d6_04
- Acierto de serie: mejora d2_04, d2_07, d3_05, d4_01, d4_05, d4_07, d4_08, d5_04, d5_10, d6_06, d6_07, d6_09; empeora d3_01, d3_03, d3_09, d5_05, d6_01, d6_02, d6_04
- Acierto de serie principal: mejora d2_04, d2_07, d3_05, d4_01, d4_05, d4_07, d4_08, d5_04, d5_10, d6_06, d6_07, d6_09; empeora d1_03, d3_03, d5_05, d6_01, d6_02, d6_04
- Cobertura multi-serie (todos los conceptos): mejora d6_05, d6_06, d6_09; empeora d6_02
- Series suficientes (>= n_series_min): mejora d6_05, d6_06, d6_09; empeora d1_03, d6_02
- Periodo correcto: mejora —; empeora d3_01, d3_03
- Tipo de análisis correcto: mejora d2_03, d3_09, d6_01, d6_05, d6_06, d6_09; empeora d3_03, d4_10, d6_02, d6_03
- Vistas 3–6 sin error: mejora d6_09; empeora d1_04, d1_05, d1_06, d1_08, d1_09, d3_01, d3_03, d3_04, d4_03, d4_10, d6_02, d6_03, d6_04
- Sin cifras incorrectas (gráficos + descripciones): mejora d1_03, d5_10; empeora d4_01, d5_04
