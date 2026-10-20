# Nivel de detalle — comparación «antes_llm» vs «antes_llm_r2»

- A: `multifuente_v1_antes_llm_20261020-035205_73fee0b.json` (commit medido `73fee0b41ef0f462331340005f15db5a95ebd682`, instrumento 2)
- B: `multifuente_v1_antes_llm_r2_20261020-043703_8225fab.json` (commit medido `8225fab13109f331985e13662b35e8c499c60dae`, instrumento 2)
- Pares (misma pregunta): 44. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 44 | 39 | 39 | 0 | 0 | — | — |
| Acierto de serie | 44 | 5 | 5 | 0 | 0 | — | — |
| Acierto de serie principal | 44 | 0 | 0 | 0 | 0 | — | — |
| Cobertura multi-serie (todos los conceptos) | 35 | 0 | 0 | 0 | 0 | — | — |
| Series suficientes (>= n_series_min) | 35 | 0 | 0 | 0 | 0 | — | — |
| Periodo correcto | 44 | 39 | 40 | 0 | 1 | 1.000 | 1.000 |
| Tipo de análisis correcto | 44 | 16 | 17 | 1 | 2 | 1.000 | 1.000 |
| Vistas 3–6 sin error | 44 | 39 | 39 | 0 | 0 | — | — |
| Vistas relacionales cuando hay >= 2 series | 12 | 8 | 8 | 0 | 0 | — | — |
| Sin cifras incorrectas (gráficos + descripciones) | 39 | 39 | 39 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N2 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N3 | 8→8/8 (p=—) | 0→0/8 (p=—) | 0→0/8 (p=—) | n/a | n/a | 8→8/8 (p=—) | 7→7/8 (p=1.000) | 8→8/8 (p=—) | n/a | 8→8/8 (p=—) |
| N4 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N5 | 1→1/1 (p=—) | 0→0/1 (p=—) | 0→0/1 (p=—) | n/a | n/a | 1→1/1 (p=—) | 0→0/1 (p=—) | 1→1/1 (p=—) | 1→1/1 (p=—) | 1→1/1 (p=—) |
| N6 | 30→30/35 (p=—) | 5→5/35 (p=—) | 0→0/35 (p=—) | 0→0/35 (p=—) | 0→0/35 (p=—) | 30→31/35 (p=1.000) | 9→10/35 (p=1.000) | 30→30/35 (p=—) | 7→7/11 (p=—) | 30→30/30 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/22656 · 0.0 % [0.0–0.0] | 0/22288 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/828 · 0.0 % [0.0–0.0] | 0/825 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 10.6 / 17.6 | 9.5 / 14.6 |

## Preguntas que cambian (Global)

- Periodo correcto: mejora f17; empeora —
- Tipo de análisis correcto: mejora f14, f15; empeora f20

## Multifuente (44 pares)

Descriptivo (p sin ajustar); por fuente, pares de conceptos.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar |
|---|---|---|---|---|---|---|
| Respondida (kind=result) | 44 | 39 | 39 | 0 | 0 | — |
| Todos los conceptos con su fuente esperada | 44 | 0 | 0 | 0 | 0 | — |
| Todas las fuentes esperadas presentes en el plan | 44 | 0 | 0 | 0 | 0 | — |
| BCRP: Concepto con la fuente esperada | 7 | 5 | 5 | 0 | 0 | — |
| BCRP: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 7 | 5 | 5 | 0 | 0 | — |
| BCRP: Alguna serie de la fuente esperada en el plan | 7 | 7 | 7 | 0 | 0 | — |
| WB: Concepto con la fuente esperada | 38 | 0 | 0 | 0 | 0 | — |
| WB: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 38 | 1 | 1 | 0 | 0 | — |
| WB: Alguna serie de la fuente esperada en el plan | 38 | 0 | 0 | 0 | 0 | — |
| IMF: Concepto con la fuente esperada | 20 | 0 | 0 | 0 | 0 | — |
| IMF: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 20 | 0 | 0 | 0 | 0 | — |
| IMF: Alguna serie de la fuente esperada en el plan | 20 | 0 | 0 | 0 | 0 | — |
| MEF: Concepto con la fuente esperada | 12 | 0 | 0 | 0 | 0 | — |
| MEF: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 12 | 2 | 2 | 0 | 0 | — |
| MEF: Alguna serie de la fuente esperada en el plan | 12 | 0 | 0 | 0 | 0 | — |
| INEI: Concepto con la fuente esperada | 12 | 0 | 0 | 0 | 0 | — |
| INEI: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 12 | 1 | 1 | 0 | 0 | — |
| INEI: Alguna serie de la fuente esperada en el plan | 12 | 0 | 0 | 0 | 0 | — |
