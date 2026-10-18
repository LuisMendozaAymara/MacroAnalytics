# Nivel de detalle — comparación «antes_llm» vs «despues_llm»

- A: `detalle_v3_antes_llm_20261018-023902_c5f74ce.json` (commit medido `c5f74ce211e2244adfa9cb069de76809ff0bd40e`, instrumento 2)
- B: `detalle_v3_despues_llm_20261018-040901_bdca07f.json` (commit medido `bdca07fb350c6cf8d28056dd1ef9280a279e6a28`, instrumento 2)
- Pares (misma pregunta): 90. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 90 | 86 | 78 | 11 | 3 | 0.057 | 0.516 |
| Acierto de serie | 90 | 67 | 64 | 13 | 10 | 0.678 | 1.000 |
| Acierto de serie principal | 90 | 48 | 54 | 8 | 14 | 0.286 | 1.000 |
| Cobertura multi-serie (todos los conceptos) | 15 | 7 | 7 | 3 | 3 | 1.000 | 1.000 |
| Series suficientes (>= n_series_min) | 30 | 11 | 10 | 6 | 5 | 1.000 | 1.000 |
| Periodo correcto | 26 | 21 | 19 | 5 | 3 | 0.727 | 1.000 |
| Tipo de análisis correcto | 75 | 55 | 57 | 8 | 10 | 0.815 | 1.000 |
| Vistas 3–6 sin error | 90 | 86 | 78 | 11 | 3 | 0.057 | 0.516 |
| Vistas relacionales cuando hay >= 2 series | 21 | 18 | 20 | 1 | 3 | 0.625 | 1.000 |
| Sin cifras incorrectas (gráficos + descripciones) | 75 | 75 | 75 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 13→12/15 (p=1.000) | 7→8/15 (p=1.000) | 3→5/15 (p=0.500) | n/a | 4→3/15 (p=1.000) | 1→2/2 (p=1.000) | n/a | 13→12/15 (p=1.000) | 7→6/7 (p=1.000) | 11→11/11 (p=—) |
| N2 | 14→13/15 (p=1.000) | 12→9/15 (p=0.250) | 12→8/15 (p=0.125) | n/a | n/a | n/a | 13→13/15 (p=1.000) | 14→13/15 (p=1.000) | n/a | 12→12/12 (p=—) |
| N3 | 15→12/15 (p=0.250) | 12→11/15 (p=1.000) | 9→11/15 (p=0.625) | n/a | n/a | 14→11/15 (p=0.375) | 13→10/15 (p=0.375) | 15→12/15 (p=0.250) | n/a | 12→12/12 (p=—) |
| N4 | 14→13/15 (p=1.000) | 13→10/15 (p=0.375) | 10→9/15 (p=1.000) | n/a | n/a | 2→1/2 (p=1.000) | 12→12/15 (p=1.000) | 14→13/15 (p=1.000) | 0→1/1 (p=1.000) | 12→12/12 (p=—) |
| N5 | 15→13/15 (p=0.500) | 10→12/15 (p=0.688) | 7→11/15 (p=0.219) | n/a | n/a | 3→3/3 (p=—) | 13→13/15 (p=1.000) | 15→13/15 (p=0.500) | n/a | 13→13/13 (p=—) |
| N6 | 15→15/15 (p=—) | 13→14/15 (p=1.000) | 7→10/15 (p=0.375) | 7→7/15 (p=1.000) | 7→7/15 (p=1.000) | 1→2/4 (p=1.000) | 4→9/15 (p=0.062) | 15→15/15 (p=—) | 11→13/13 (p=0.500) | 15→15/15 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/21064 · 0.0 % [0.0–0.0] | 0/18032 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/1544 · 0.0 % [0.0–0.0] | 0/1645 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 20.3 / 25.4 | 20.5 / 27.8 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora h1_09, h2_07, h4_03; empeora h1_07, h1_12, h2_05, h2_14, h3_01, h3_04, h3_10, h4_07, h4_10, h5_04, h5_09
- Acierto de serie: mejora h1_01, h1_05, h1_13, h3_15, h4_03, h5_01, h5_02, h5_13, h5_15, h6_03; empeora h1_06, h1_07, h2_05, h2_13, h2_14, h3_01, h3_10, h4_07, h4_10, h4_11, h4_15, h5_09, h5_12
- Acierto de serie principal: mejora h1_01, h1_13, h3_06, h3_13, h3_15, h5_01, h5_02, h5_03, h5_13, h5_15, h6_02, h6_03, h6_07, h6_14; empeora h2_05, h2_13, h2_14, h2_15, h3_10, h4_07, h5_09, h6_06
- Cobertura multi-serie (todos los conceptos): mejora h6_02, h6_03, h6_11; empeora h6_06, h6_09, h6_12
- Series suficientes (>= n_series_min): mejora h1_01, h1_14, h6_02, h6_03, h6_11; empeora h1_03, h1_04, h1_07, h6_06, h6_09, h6_12
- Periodo correcto: mejora h1_15, h3_14, h6_11; empeora h3_01, h3_04, h3_10, h3_13, h4_15
- Tipo de análisis correcto: mejora h2_07, h3_09, h4_03, h5_03, h5_12, h6_03, h6_04, h6_06, h6_10, h6_12; empeora h2_05, h3_04, h3_07, h3_10, h3_14, h4_07, h5_04, h5_09
- Vistas 3–6 sin error: mejora h1_09, h2_07, h4_03; empeora h1_07, h1_12, h2_05, h2_14, h3_01, h3_04, h3_10, h4_07, h4_10, h5_04, h5_09
- Vistas relacionales cuando hay >= 2 series: mejora h4_11, h6_09, h6_13; empeora h1_14

## Subgrupo: el periodo depende de conocimiento del mundo (14 pares)

Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta acertó el periodo.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 14 | 14 | 14 | 0 | 0 | — | — / — |
| Terminó en aclaración | 14 | 0 | 0 | 0 | 0 | — | — / — |
| Aclaración que pide el periodo | 14 | 0 | 0 | 0 | 0 | — | — / — |
| Periodo correcto (ítems con periodo etiquetado) | 12 | 7 | 8 | 2 | 3 | 1.000 | h1_15, h3_14, h6_11 / h3_13, h4_15 |
