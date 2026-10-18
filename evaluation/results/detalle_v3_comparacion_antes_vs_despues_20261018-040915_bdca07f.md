# Nivel de detalle — comparación «antes» vs «despues»

- A: `detalle_v3_antes_20261018-020123_ed5da81.json` (commit medido `ed5da81adf17c1d50fb76d8a73cdcf2c3fbdc50c`, instrumento 2)
- B: `detalle_v3_despues_20261018-033620_bdca07f.json` (commit medido `bdca07fb350c6cf8d28056dd1ef9280a279e6a28`, instrumento 2)
- Pares (misma pregunta): 90. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 90 | 74 | 64 | 13 | 3 | 0.021 | 0.170 |
| Acierto de serie | 90 | 55 | 48 | 12 | 5 | 0.143 | 0.574 |
| Acierto de serie principal | 90 | 46 | 40 | 11 | 5 | 0.210 | 0.630 |
| Cobertura multi-serie (todos los conceptos) | 15 | 6 | 4 | 2 | 0 | 0.500 | 1.000 |
| Series suficientes (>= n_series_min) | 30 | 6 | 5 | 2 | 1 | 1.000 | 1.000 |
| Periodo correcto | 26 | 18 | 12 | 6 | 0 | 0.031 | 0.188 |
| Tipo de análisis correcto | 75 | 53 | 45 | 11 | 3 | 0.057 | 0.287 |
| Vistas 3–6 sin error | 90 | 74 | 64 | 13 | 3 | 0.021 | 0.170 |
| Vistas relacionales cuando hay >= 2 series | 14 | 14 | 14 | 0 | 0 | — | — |
| Sin cifras incorrectas (gráficos + descripciones) | 61 | 61 | 61 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 11→9/15 (p=0.688) | 6→4/15 (p=0.688) | 4→2/15 (p=0.625) | n/a | 0→1/15 (p=1.000) | 1→0/2 (p=1.000) | n/a | 11→9/15 (p=0.688) | 2→2/2 (p=—) | 7→7/7 (p=—) |
| N2 | 11→12/15 (p=1.000) | 9→10/15 (p=1.000) | 7→8/15 (p=1.000) | n/a | n/a | n/a | 9→11/15 (p=0.500) | 11→12/15 (p=1.000) | 1→1/1 (p=—) | 11→11/11 (p=—) |
| N3 | 12→10/15 (p=0.500) | 8→7/15 (p=1.000) | 8→7/15 (p=1.000) | n/a | n/a | 11→10/15 (p=1.000) | 10→9/15 (p=1.000) | 12→10/15 (p=0.500) | 1→1/1 (p=—) | 10→10/10 (p=—) |
| N4 | 11→9/15 (p=0.500) | 9→7/15 (p=0.500) | 9→7/15 (p=0.500) | n/a | n/a | 2→0/2 (p=0.500) | 10→8/15 (p=0.500) | 11→9/15 (p=0.500) | 1→1/1 (p=—) | 9→9/9 (p=—) |
| N5 | 14→12/15 (p=0.500) | 10→10/15 (p=1.000) | 8→8/15 (p=1.000) | n/a | n/a | 3→2/3 (p=1.000) | 13→9/15 (p=0.125) | 14→12/15 (p=0.500) | 1→1/1 (p=—) | 12→12/12 (p=—) |
| N6 | 15→12/15 (p=0.250) | 13→10/15 (p=0.250) | 10→8/15 (p=0.625) | 6→4/15 (p=0.500) | 6→4/15 (p=0.500) | 1→0/4 (p=1.000) | 11→8/15 (p=0.250) | 15→12/15 (p=0.250) | 8→8/8 (p=—) | 12→12/12 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/11200 · 0.0 % [0.0–0.0] | 0/14718 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/1606 · 0.0 % [0.0–0.0] | 1/1375 · 0.1 % [0.0–0.2] |
| Latencia p50 / p95 (s) | 0.6 / 1.2 | 0.6 / 2.0 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora h1_01, h1_09, h2_02; empeora h1_06, h1_11, h1_14, h1_15, h3_13, h3_14, h4_14, h4_15, h5_14, h5_15, h6_11, h6_14, h6_15
- Acierto de serie: mejora h1_09, h1_13, h2_02, h3_15, h5_02; empeora h1_06, h1_11, h1_14, h1_15, h3_13, h3_14, h4_14, h4_15, h5_14, h6_11, h6_14, h6_15
- Acierto de serie principal: mejora h1_13, h2_02, h3_15, h5_02, h6_01; empeora h1_11, h1_14, h1_15, h3_13, h3_14, h4_14, h4_15, h5_14, h6_11, h6_14, h6_15
- Cobertura multi-serie (todos los conceptos): mejora —; empeora h6_11, h6_15
- Series suficientes (>= n_series_min): mejora h1_09; empeora h6_11, h6_15
- Periodo correcto: mejora —; empeora h1_14, h3_13, h4_14, h4_15, h5_14, h6_15
- Tipo de análisis correcto: mejora h2_02, h2_05, h3_09; empeora h3_13, h3_14, h4_14, h4_15, h5_01, h5_13, h5_14, h5_15, h6_01, h6_11, h6_15
- Vistas 3–6 sin error: mejora h1_01, h1_09, h2_02; empeora h1_06, h1_11, h1_14, h1_15, h3_13, h3_14, h4_14, h4_15, h5_14, h5_15, h6_11, h6_14, h6_15

## Subgrupo: el periodo depende de conocimiento del mundo (14 pares)

Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta acertó el periodo.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 14 | 13 | 2 | 11 | 0 | 0.001 | — / h1_14, h1_15, h3_13, h3_14, h4_14, h4_15, h5_14, h5_15, h6_11, h6_14, h6_15 |
| Terminó en aclaración | 14 | 1 | 12 | 0 | 11 | 0.001 | h1_14, h1_15, h3_13, h3_14, h4_14, h4_15, h5_14, h5_15, h6_11, h6_14, h6_15 / — |
| Aclaración que pide el periodo | 14 | 0 | 12 | 0 | 12 | 0.000 | h1_14, h1_15, h3_12, h3_13, h3_14, h4_14, h4_15, h5_14, h5_15, h6_11, h6_14, h6_15 / — |
| Periodo correcto (ítems con periodo etiquetado) | 12 | 6 | 0 | 6 | 0 | 0.031 | — / h1_14, h3_13, h4_14, h4_15, h5_14, h6_15 |
