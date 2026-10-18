# Nivel de detalle — comparación «antes» vs «despues»

- A: `detalle_v5_antes_20261018-115729_15860b7.json` (commit medido `15860b772c08dee16f4f2df0488e9e2c18d22df9`, instrumento 2)
- B: `detalle_v5_despues_20261018-133625_5cde30a.json` (commit medido `5cde30a9ff6c29793ebd112b9e25b0b9989be19f`, instrumento 2)
- Pares (misma pregunta): 120. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 120 | 82 | 82 | 0 | 0 | — | — |
| Acierto de serie | 120 | 50 | 50 | 0 | 0 | — | — |
| Acierto de serie principal | 120 | 41 | 41 | 0 | 0 | — | — |
| Cobertura multi-serie (todos los conceptos) | 20 | 2 | 2 | 0 | 0 | — | — |
| Series suficientes (>= n_series_min) | 41 | 4 | 4 | 0 | 0 | — | — |
| Periodo correcto | 38 | 11 | 11 | 0 | 0 | — | — |
| Tipo de análisis correcto | 100 | 56 | 56 | 0 | 0 | — | — |
| Vistas 3–6 sin error | 120 | 82 | 82 | 0 | 0 | — | — |
| Vistas relacionales cuando hay >= 2 series | 31 | 30 | 30 | 0 | 0 | — | — |
| Sin cifras incorrectas (gráficos + descripciones) | 82 | 82 | 82 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 8→8/20 (p=—) | 3→3/20 (p=—) | 3→3/20 (p=—) | n/a | 2→2/20 (p=—) | 0→0/4 (p=—) | n/a | 8→8/20 (p=—) | 4→4/5 (p=—) | 8→8/8 (p=—) |
| N2 | 17→17/20 (p=—) | 9→9/20 (p=—) | 8→8/20 (p=—) | n/a | n/a | n/a | 16→16/20 (p=—) | 17→17/20 (p=—) | 1→1/1 (p=—) | 17→17/17 (p=—) |
| N3 | 14→14/20 (p=—) | 9→9/20 (p=—) | 9→9/20 (p=—) | n/a | n/a | 10→10/20 (p=—) | 11→11/20 (p=—) | 14→14/20 (p=—) | 3→3/3 (p=—) | 14→14/14 (p=—) |
| N4 | 11→11/20 (p=—) | 5→5/20 (p=—) | 5→5/20 (p=—) | n/a | n/a | 1→1/6 (p=—) | 9→9/20 (p=—) | 11→11/20 (p=—) | 3→3/3 (p=—) | 11→11/11 (p=—) |
| N5 | 17→17/20 (p=—) | 11→11/20 (p=—) | 10→10/20 (p=—) | n/a | 0→0/1 (p=—) | 0→0/5 (p=—) | 12→12/20 (p=—) | 17→17/20 (p=—) | 5→5/5 (p=—) | 17→17/17 (p=—) |
| N6 | 15→15/20 (p=—) | 13→13/20 (p=—) | 6→6/20 (p=—) | 2→2/20 (p=—) | 2→2/20 (p=—) | 0→0/3 (p=—) | 8→8/20 (p=—) | 15→15/20 (p=—) | 14→14/14 (p=—) | 15→15/15 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/35648 · 0.0 % [0.0–0.0] | 0/31932 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/1792 · 0.0 % [0.0–0.0] | 0/1812 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 0.3 / 1.3 | 0.4 / 1.2 |

## Preguntas que cambian (Global)


## Subgrupo: el periodo depende de conocimiento del mundo (21 pares)

Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta acertó el periodo.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 21 | 9 | 9 | 0 | 0 | — | — / — |
| Terminó en aclaración | 21 | 11 | 11 | 0 | 0 | — | — / — |
| Aclaración que pide el periodo | 21 | 8 | 8 | 0 | 0 | — | — / — |
| Periodo correcto (ítems con periodo etiquetado) | 21 | 0 | 0 | 0 | 0 | — | — / — |

## Subgrupo: preguntas simples (48 pares)

Descriptivo (p sin ajustar). En «aclaracion» un paso de ✔ a ✘ es una mejora (menos sobre-aclaración).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 48 | 35 | 35 | 0 | 0 | — | — / — |
| Terminó en aclaración (sobre-aclaración) | 48 | 5 | 5 | 0 | 0 | — | — / — |
| Acierto de serie | 48 | 21 | 21 | 0 | 0 | — | — / — |
| Acierto de serie principal | 48 | 21 | 21 | 0 | 0 | — | — / — |

## Subgrupo: N6 con orden explícito (20 pares)

Descriptivo (p sin ajustar).

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 20 | 15 | 15 | 0 | 0 | — | — / — |
| Todos los indicadores pedidos en el plan | 20 | 2 | 2 | 0 | 0 | — | — / — |
| Primera serie del plan = primer indicador pedido | 20 | 6 | 6 | 0 | 0 | — | — / — |
| Plan en el orden pedido (todos presentes) | 20 | 2 | 2 | 0 | 0 | — | — / — |
