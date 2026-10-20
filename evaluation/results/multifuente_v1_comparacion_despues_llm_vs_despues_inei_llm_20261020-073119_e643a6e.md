# Nivel de detalle — comparación «despues_llm» vs «despues_inei_llm»

- A: `multifuente_v1_despues_llm_20261020-045701_03ad1d1.json` (commit medido `03ad1d1b4cb67d01a46d8382769b1cc52d901c8f`, instrumento 2)
- B: `multifuente_v1_despues_inei_llm_20261020-073108_e643a6e.json` (commit medido `e643a6eaab2fed4505b89e43ac4e79f482e0625c`, instrumento 2)
- Pares (misma pregunta): 44. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 44 | 41 | 40 | 1 | 0 | 1.000 | 1.000 |
| Acierto de serie | 44 | 21 | 25 | 0 | 4 | 0.125 | 1.000 |
| Acierto de serie principal | 44 | 16 | 20 | 0 | 4 | 0.125 | 1.000 |
| Cobertura multi-serie (todos los conceptos) | 35 | 13 | 15 | 0 | 2 | 0.500 | 1.000 |
| Series suficientes (>= n_series_min) | 35 | 13 | 15 | 0 | 2 | 0.500 | 1.000 |
| Periodo correcto | 44 | 38 | 37 | 1 | 0 | 1.000 | 1.000 |
| Tipo de análisis correcto | 44 | 24 | 25 | 0 | 1 | 1.000 | 1.000 |
| Vistas 3–6 sin error | 44 | 41 | 40 | 1 | 0 | 1.000 | 1.000 |
| Vistas relacionales cuando hay >= 2 series | 22 | 16 | 16 | 0 | 0 | — | — |
| Sin cifras incorrectas (gráficos + descripciones) | 17 | 17 | 17 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N2 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N3 | 8→8/8 (p=—) | 1→4/8 (p=0.250) | 1→4/8 (p=0.250) | n/a | n/a | 8→8/8 (p=—) | 8→8/8 (p=—) | 8→8/8 (p=—) | n/a | 4→4/4 (p=—) |
| N4 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N5 | 1→1/1 (p=—) | 0→0/1 (p=—) | 0→0/1 (p=—) | n/a | n/a | 1→1/1 (p=—) | 0→0/1 (p=—) | 1→1/1 (p=—) | 1→1/1 (p=—) | 1→1/1 (p=—) |
| N6 | 32→31/35 (p=1.000) | 20→21/35 (p=1.000) | 15→16/35 (p=1.000) | 13→15/35 (p=0.500) | 13→15/35 (p=0.500) | 29→28/35 (p=1.000) | 16→17/35 (p=1.000) | 32→31/35 (p=1.000) | 15→15/21 (p=—) | 12→12/12 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/2648 · 0.0 % [0.0–0.0] | 0/2009 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/445 · 0.0 % [0.0–0.0] | 0/349 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 11.5 / 37.6 | 10.8 / 15.1 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora —; empeora f35
- Acierto de serie: mejora f33, f37, f38, f39; empeora —
- Acierto de serie principal: mejora f33, f37, f38, f39; empeora —
- Cobertura multi-serie (todos los conceptos): mejora f39, f43; empeora —
- Series suficientes (>= n_series_min): mejora f39, f43; empeora —
- Periodo correcto: mejora —; empeora f35
- Tipo de análisis correcto: mejora f43; empeora —
- Vistas 3–6 sin error: mejora —; empeora f35

## Multifuente (44 pares)

Descriptivo (p sin ajustar); por fuente, pares de conceptos.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar |
|---|---|---|---|---|---|---|
| Respondida (kind=result) | 44 | 41 | 40 | 1 | 0 | 1.000 |
| Todos los conceptos con su fuente esperada | 44 | 14 | 19 | 0 | 5 | 0.062 |
| Todas las fuentes esperadas presentes en el plan | 44 | 16 | 21 | 0 | 5 | 0.062 |
| BCRP: Concepto con la fuente esperada | 7 | 3 | 4 | 0 | 1 | 1.000 |
| BCRP: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 7 | 3 | 4 | 0 | 1 | 1.000 |
| BCRP: Alguna serie de la fuente esperada en el plan | 7 | 6 | 6 | 0 | 0 | — |
| WB: Concepto con la fuente esperada | 38 | 21 | 21 | 0 | 0 | — |
| WB: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 38 | 25 | 25 | 0 | 0 | — |
| WB: Alguna serie de la fuente esperada en el plan | 38 | 24 | 24 | 0 | 0 | — |
| IMF: Concepto con la fuente esperada | 20 | 13 | 13 | 0 | 0 | — |
| IMF: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 20 | 13 | 13 | 0 | 0 | — |
| IMF: Alguna serie de la fuente esperada en el plan | 20 | 13 | 13 | 0 | 0 | — |
| MEF: Concepto con la fuente esperada | 12 | 1 | 1 | 0 | 0 | — |
| MEF: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 12 | 3 | 3 | 0 | 0 | — |
| MEF: Alguna serie de la fuente esperada en el plan | 12 | 1 | 1 | 0 | 0 | — |
| INEI: Concepto con la fuente esperada | 12 | 0 | 5 | 0 | 5 | 0.062 |
| INEI: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 12 | 2 | 5 | 0 | 3 | 0.250 |
| INEI: Alguna serie de la fuente esperada en el plan | 12 | 0 | 5 | 0 | 5 | 0.062 |
