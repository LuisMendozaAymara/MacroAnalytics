# Nivel de detalle — comparación «antes_llm_r2» vs «despues_llm»

- A: `multifuente_v1_antes_llm_r2_20261020-043703_8225fab.json` (commit medido `8225fab13109f331985e13662b35e8c499c60dae`, instrumento 2)
- B: `multifuente_v1_despues_llm_20261020-045701_03ad1d1.json` (commit medido `03ad1d1b4cb67d01a46d8382769b1cc52d901c8f`, instrumento 2)
- Pares (misma pregunta): 44. McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las 10 métricas binarias del nivel Global; por nivel, p sin ajustar.

## Global

| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |
|---|---|---|---|---|---|---|---|
| Respondida (kind=result) | 44 | 39 | 41 | 2 | 4 | 0.688 | 1.000 |
| Acierto de serie | 44 | 5 | 21 | 1 | 17 | 0.000 | 0.001 |
| Acierto de serie principal | 44 | 0 | 16 | 0 | 16 | 0.000 | 0.000 |
| Cobertura multi-serie (todos los conceptos) | 35 | 0 | 13 | 0 | 13 | 0.000 | 0.002 |
| Series suficientes (>= n_series_min) | 35 | 0 | 13 | 0 | 13 | 0.000 | 0.002 |
| Periodo correcto | 44 | 40 | 38 | 3 | 1 | 0.625 | 1.000 |
| Tipo de análisis correcto | 44 | 17 | 24 | 3 | 10 | 0.092 | 0.461 |
| Vistas 3–6 sin error | 44 | 39 | 41 | 2 | 4 | 0.688 | 1.000 |
| Vistas relacionales cuando hay >= 2 series | 10 | 8 | 8 | 1 | 1 | 1.000 | 1.000 |
| Sin cifras incorrectas (gráficos + descripciones) | 20 | 20 | 20 | 0 | 0 | — | — |

## Por nivel (A → B, aciertos/pares; p sin ajustar)

| Nivel | Respondida (kind=result) | Acierto de serie | Acierto de serie principal | Cobertura multi-serie (todos los conceptos) | Series suficientes (>= n_series_min) | Periodo correcto | Tipo de análisis correcto | Vistas 3–6 sin error | Vistas relacionales cuando hay >= 2 series | Sin cifras incorrectas (gráficos + descripciones) |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N2 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N3 | 8→8/8 (p=—) | 0→1/8 (p=1.000) | 0→1/8 (p=1.000) | n/a | n/a | 8→8/8 (p=—) | 7→8/8 (p=1.000) | 8→8/8 (p=—) | n/a | 7→7/7 (p=—) |
| N4 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| N5 | 1→1/1 (p=—) | 0→0/1 (p=—) | 0→0/1 (p=—) | n/a | n/a | 1→1/1 (p=—) | 0→0/1 (p=—) | 1→1/1 (p=—) | 1→1/1 (p=—) | 1→1/1 (p=—) |
| N6 | 30→32/35 (p=0.688) | 5→20/35 (p=0.000) | 0→15/35 (p=0.000) | 0→13/35 (p=0.000) | 0→13/35 (p=0.000) | 31→29/35 (p=0.625) | 10→16/35 (p=0.146) | 30→32/35 (p=0.688) | 7→7/9 (p=1.000) | 12→12/12 (p=—) |

## Exactitud numérica y latencia (descriptivo)

| | A | B |
|---|---|---|
| Cifras graficadas incorrectas | 0/22288 · 0.0 % [0.0–0.0] | 0/2648 · 0.0 % [0.0–0.0] |
| Ranuras de descripción incorrectas | 0/825 · 0.0 % [0.0–0.0] | 0/445 · 0.0 % [0.0–0.0] |
| Latencia p50 / p95 (s) | 9.5 / 14.6 | 11.5 / 37.6 |

## Preguntas que cambian (Global)

- Respondida (kind=result): mejora f04, f16, f21, f35; empeora f06, f19
- Acierto de serie: mejora f02, f04, f08, f10, f11, f12, f13, f14, f15, f16, f17, f18, f21, f22, f41, f43, f44; empeora f39
- Acierto de serie principal: mejora f02, f04, f08, f10, f11, f12, f13, f14, f15, f16, f17, f18, f21, f22, f42, f43; empeora —
- Cobertura multi-serie (todos los conceptos): mejora f02, f04, f08, f10, f11, f12, f13, f14, f16, f17, f18, f21, f22; empeora —
- Series suficientes (>= n_series_min): mejora f02, f04, f08, f10, f11, f12, f13, f14, f16, f17, f18, f21, f22; empeora —
- Periodo correcto: mejora f35; empeora f06, f19, f42
- Tipo de análisis correcto: mejora f04, f08, f10, f12, f13, f16, f18, f20, f21, f22; empeora f03, f42, f43
- Vistas 3–6 sin error: mejora f04, f16, f21, f35; empeora f06, f19
- Vistas relacionales cuando hay >= 2 series: mejora f31; empeora f03

## Multifuente (44 pares)

Descriptivo (p sin ajustar); por fuente, pares de conceptos.

| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar |
|---|---|---|---|---|---|---|
| Respondida (kind=result) | 44 | 39 | 41 | 2 | 4 | 0.688 |
| Todos los conceptos con su fuente esperada | 44 | 0 | 14 | 0 | 14 | 0.000 |
| Todas las fuentes esperadas presentes en el plan | 44 | 0 | 16 | 0 | 16 | 0.000 |
| BCRP: Concepto con la fuente esperada | 7 | 5 | 3 | 2 | 0 | 0.500 |
| BCRP: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 7 | 5 | 3 | 2 | 0 | 0.500 |
| BCRP: Alguna serie de la fuente esperada en el plan | 7 | 7 | 6 | 1 | 0 | 1.000 |
| WB: Concepto con la fuente esperada | 38 | 0 | 21 | 0 | 21 | 0.000 |
| WB: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 38 | 1 | 25 | 0 | 24 | 0.000 |
| WB: Alguna serie de la fuente esperada en el plan | 38 | 0 | 24 | 0 | 24 | 0.000 |
| IMF: Concepto con la fuente esperada | 20 | 0 | 13 | 0 | 13 | 0.000 |
| IMF: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 20 | 0 | 13 | 0 | 13 | 0.000 |
| IMF: Alguna serie de la fuente esperada en el plan | 20 | 0 | 13 | 0 | 13 | 0.000 |
| MEF: Concepto con la fuente esperada | 12 | 0 | 1 | 0 | 1 | 1.000 |
| MEF: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 12 | 2 | 3 | 0 | 1 | 1.000 |
| MEF: Alguna serie de la fuente esperada en el plan | 12 | 0 | 1 | 0 | 1 | 1.000 |
| INEI: Concepto con la fuente esperada | 12 | 0 | 0 | 0 | 0 | — |
| INEI: Concepto desde cualquier fuente (incluye alternativas de otra fuente) | 12 | 1 | 2 | 0 | 1 | 1.000 |
| INEI: Alguna serie de la fuente esperada en el plan | 12 | 0 | 0 | 0 | 0 | — |
