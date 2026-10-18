# Nivel de detalle — comparación «control_unidades» vs «control_unidades2»

- A: `detalle_v4_control_unidades_20261018-085859_c681b5f.json` (commit medido `c681b5f1902ed8c13f10254979bf7e968474e62a`, instrumento 2)
- B: `detalle_v4_control_unidades2_20261018-113959_b4ac37b.json` (commit medido `b4ac37b70f0e1580604e5dcf9d9465c47a40e29a`, instrumento 2)
- Pares (misma pregunta): 90. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 90 | 62 | 62 | 0 | 0 | — | — |
| Acierto de serie | 90 | 43 | 43 | 0 | 0 | — | — |
| Acierto de serie principal | 90 | 41 | 41 | 0 | 0 | — | — |
| Cobertura multi-serie (todos los conceptos) | 15 | 3 | 3 | 0 | 0 | — | — |
| Series suficientes (>= n_series_min) | 30 | 4 | 4 | 0 | 0 | — | — |
| Periodo correcto | 29 | 12 | 12 | 0 | 0 | — | — |
| Tipo de análisis correcto | 75 | 47 | 47 | 0 | 0 | — | — |
| Vistas 3–6 sin error | 90 | 62 | 62 | 0 | 0 | — | — |
| Vistas relacionales cuando hay >= 2 series | 21 | 20 | 20 | 0 | 0 | — | — |
| Sin cifras incorrectas (gráficos + descripciones) | 62 | 62 | 62 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 6→6/15 (p=—) | 1→1/15 (p=—) | 1→1/15 (p=—) | n/a | 1→1/15 (p=—) | 1→1/3 (p=—) | n/a | 6→6/15 (p=—) | 4→4/4 (p=—) | 6→6/6 (p=—) |
| N2 | 12→12/15 (p=—) | 8→8/15 (p=—) | 8→8/15 (p=—) | n/a | n/a | n/a | 10→10/15 (p=—) | 12→12/15 (p=—) | 2→2/2 (p=—) | 12→12/12 (p=—) |
| N3 | 10→10/15 (p=—) | 10→10/15 (p=—) | 10→10/15 (p=—) | n/a | n/a | 10→10/15 (p=—) | 9→9/15 (p=—) | 10→10/15 (p=—) | 1→1/1 (p=—) | 10→10/10 (p=—) |
| N4 | 10→10/15 (p=—) | 5→5/15 (p=—) | 5→5/15 (p=—) | n/a | n/a | 0→0/3 (p=—) | 10→10/15 (p=—) | 10→10/15 (p=—) | n/a | 10→10/10 (p=—) |
| N5 | 12→12/15 (p=—) | 9→9/15 (p=—) | 9→9/15 (p=—) | n/a | n/a | 0→0/4 (p=—) | 9→9/15 (p=—) | 12→12/15 (p=—) | 3→3/3 (p=—) | 12→12/12 (p=—) |
| N6 | 12→12/15 (p=—) | 10→10/15 (p=—) | 8→8/15 (p=—) | 3→3/15 (p=—) | 3→3/15 (p=—) | 1→1/4 (p=—) | 9→9/15 (p=—) | 12→12/15 (p=—) | 10→10/11 (p=—) | 12→12/12 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/17986 · 0.0 % [0.0–0.0] | 0/17986 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/1340 · 0.0 % [0.0–0.0] | 0/1340 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 0.5 / 1.9 | 0.3 / 1.2 |

## Preguntas que cambian (Global)


## Subgrupo: el periodo depende de conocimiento del mundo (15 pares)

Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta acertó el periodo.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 15 | 4 | 4 | 0 | 0 | — | — / — |
| Terminó en aclaración | 15 | 11 | 11 | 0 | 0 | — | — / — |
| Aclaración que pide el periodo | 15 | 10 | 10 | 0 | 0 | — | — / — |
| Periodo correcto (ítems con periodo etiquetado) | 15 | 0 | 0 | 0 | 0 | — | — / — |

## Subgrupo: preguntas simples (20 pares)

Descriptivo (p sin ajustar). En «aclaracion» un paso de ✔ a ✘ es una mejora (menos sobre-aclaración).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 20 | 17 | 17 | 0 | 0 | — | — / — |
| Terminó en aclaración (sobre-aclaración) | 20 | 2 | 2 | 0 | 0 | — | — / — |
| Acierto de serie | 20 | 13 | 13 | 0 | 0 | — | — / — |
| Acierto de serie principal | 20 | 13 | 13 | 0 | 0 | — | — / — |
