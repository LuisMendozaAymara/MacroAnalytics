# Nivel de detalle — comparación «antes» vs «despues»

- A: `detalle_v4_antes_20261018-045057_85556e6.json` (commit medido `85556e6536e299384d2bde063e7030735bc2fd19`, instrumento 2)
- B: `detalle_v4_despues_20261018-060701_3566c98.json` (commit medido `3566c98d5ae4229233003e4e53a5a987083a979b`, instrumento 2)
- Pares (misma pregunta): 90. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 90 | 61 | 62 | 0 | 1 | 1.000 | 1.000 |
| Acierto de serie | 90 | 42 | 43 | 0 | 1 | 1.000 | 1.000 |
| Acierto de serie principal | 90 | 40 | 41 | 0 | 1 | 1.000 | 1.000 |
| Cobertura multi-serie (todos los conceptos) | 15 | 3 | 3 | 0 | 0 | — | — |
| Series suficientes (>= n_series_min) | 30 | 4 | 4 | 0 | 0 | — | — |
| Periodo correcto | 29 | 12 | 12 | 0 | 0 | — | — |
| Tipo de análisis correcto | 75 | 46 | 47 | 0 | 1 | 1.000 | 1.000 |
| Vistas 3–6 sin error | 90 | 61 | 62 | 0 | 1 | 1.000 | 1.000 |
| Vistas relacionales cuando hay >= 2 series | 21 | 20 | 20 | 0 | 0 | — | — |
| Sin cifras incorrectas (gráficos + descripciones) | 61 | 61 | 61 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 6→6/15 (p=—) | 1→1/15 (p=—) | 1→1/15 (p=—) | n/a | 1→1/15 (p=—) | 1→1/3 (p=—) | n/a | 6→6/15 (p=—) | 4→4/4 (p=—) | 6→6/6 (p=—) |
| N2 | 12→12/15 (p=—) | 8→8/15 (p=—) | 8→8/15 (p=—) | n/a | n/a | n/a | 10→10/15 (p=—) | 12→12/15 (p=—) | 2→2/2 (p=—) | 12→12/12 (p=—) |
| N3 | 10→10/15 (p=—) | 10→10/15 (p=—) | 10→10/15 (p=—) | n/a | n/a | 10→10/15 (p=—) | 9→9/15 (p=—) | 10→10/15 (p=—) | 1→1/1 (p=—) | 10→10/10 (p=—) |
| N4 | 9→10/15 (p=1.000) | 4→5/15 (p=1.000) | 4→5/15 (p=1.000) | n/a | n/a | 0→0/3 (p=—) | 9→10/15 (p=1.000) | 9→10/15 (p=1.000) | n/a | 9→9/9 (p=—) |
| N5 | 12→12/15 (p=—) | 9→9/15 (p=—) | 9→9/15 (p=—) | n/a | n/a | 0→0/4 (p=—) | 9→9/15 (p=—) | 12→12/15 (p=—) | 3→3/3 (p=—) | 12→12/12 (p=—) |
| N6 | 12→12/15 (p=—) | 10→10/15 (p=—) | 8→8/15 (p=—) | 3→3/15 (p=—) | 3→3/15 (p=—) | 1→1/4 (p=—) | 9→9/15 (p=—) | 12→12/15 (p=—) | 10→10/11 (p=—) | 12→12/12 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/17742 · 0.0 % [0.0–0.0] | 0/18119 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/1313 · 0.0 % [0.0–0.0] | 0/1354 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 0.4 / 0.9 | 0.5 / 2.1 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora k4_08; empeora —
- Acierto de serie: mejora k4_08; empeora —
- Acierto de serie principal: mejora k4_08; empeora —
- Tipo de análisis correcto: mejora k4_08; empeora —
- Vistas 3–6 sin error: mejora k4_08; empeora —

## Subgrupo: el periodo depende de conocimiento del mundo (15 pares)

Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta acertó el periodo.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 15 | 4 | 4 | 0 | 0 | — | — / — |
| Terminó en aclaración | 15 | 11 | 11 | 0 | 0 | — | — / — |
| Aclaración que pide el periodo | 15 | 9 | 10 | 0 | 1 | 1.000 | k4_14 / — |
| Periodo correcto (ítems con periodo etiquetado) | 15 | 0 | 0 | 0 | 0 | — | — / — |

## Subgrupo: preguntas simples (20 pares)

Descriptivo (p sin ajustar). En «aclaracion» un paso de ✔ a ✘ es una mejora (menos sobre-aclaración).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 20 | 17 | 17 | 0 | 0 | — | — / — |
| Terminó en aclaración (sobre-aclaración) | 20 | 2 | 2 | 0 | 0 | — | — / — |
| Acierto de serie | 20 | 13 | 13 | 0 | 0 | — | — / — |
| Acierto de serie principal | 20 | 13 | 13 | 0 | 0 | — | — / — |
