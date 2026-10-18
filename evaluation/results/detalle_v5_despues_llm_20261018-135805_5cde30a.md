# Nivel de detalle — corrida «despues_llm» (llm)

Archivo: `results/detalle_v5_despues_llm_20261018-135805_5cde30a.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `5cde30a9ff6c29793ebd112b9e25b0b9989be19f`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `5cde30a9ff6c29793ebd112b9e25b0b9989be19f` (último commit en backend/frontend: `5cde30a9ff6c29793ebd112b9e25b0b9989be19f`); código de producción modificado: False
- Fecha (UTC): 2026-10-18T13:36:29+00:00 → 2026-10-18T13:58:04+00:00
- Conjunto: `evaluation/data/detalle_v5.jsonl` sha256 `b43b4e7def68ac161e7588369f2d536e9380fae5d602a31dbb80924d5efd930f` (conjunto de prueba (held-out) v5, borrador para revisión del asesor)
- Modo: llm (is_openai_available=True, is_rag_available=True; clientes OpenAI construidos: 567; llamadas OpenAI reportadas: 281; planes con bandera used_llm: 102 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 20 | 16/20 · 80 % [60–95] | 7/20 · 35 % [15–55] | 5/20 · 25 % [10–45] | n/a | 5/20 · 25 % [10–45] | 2/4 · 50 % [0–100] | n/a | 16/20 · 80 % [60–95] | 12/14 · 86 % [64–100] |
| N2 | 20 | 20/20 · 100 % [100–100] | 12/20 · 60 % [40–80] | 12/20 · 60 % [40–80] | n/a | n/a | n/a | 20/20 · 100 % [100–100] | 20/20 · 100 % [100–100] | n/a |
| N3 | 20 | 18/20 · 90 % [75–100] | 16/20 · 80 % [60–95] | 16/20 · 80 % [60–95] | n/a | n/a | 14/20 · 70 % [50–90] | 17/20 · 85 % [70–100] | 18/20 · 90 % [75–100] | 1/1 · 100 % [100–100] |
| N4 | 20 | 18/20 · 90 % [75–100] | 11/20 · 55 % [35–75] | 10/20 · 50 % [30–70] | n/a | n/a | 3/6 · 50 % [17–83] | 17/20 · 85 % [70–100] | 18/20 · 90 % [75–100] | 2/2 · 100 % [100–100] |
| N5 | 20 | 20/20 · 100 % [100–100] | 14/20 · 70 % [50–90] | 14/20 · 70 % [50–90] | n/a | 0/1 · 0 % [0–0] | 0/5 · 0 % [0–0] | 18/20 · 90 % [75–100] | 20/20 · 100 % [100–100] | 2/2 · 100 % [100–100] |
| N6 | 20 | 18/20 · 90 % [75–100] | 15/20 · 75 % [55–95] | 11/20 · 55 % [35–75] | 8/20 · 40 % [20–60] | 8/20 · 40 % [20–60] | 0/3 · 0 % [0–0] | 8/20 · 40 % [20–60] | 18/20 · 90 % [75–100] | 12/15 · 80 % [60–100] |
| Global | 120 | 110/120 · 92 % [87–97] | 75/120 · 62 % [54–71] | 68/120 · 57 % [48–65] | 8/20 · 40 % [20–60] | 13/41 · 32 % [17–46] | 19/38 · 50 % [34–66] | 80/100 · 80 % [72–88] | 110/120 · 92 % [87–97] | 29/34 · 85 % [74–97] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 16 / 3 / 1 / 0 | 0/2486 · 0.0 % [0.0–0.0] | 0/252 · 0.0 % [0.0–0.0] | 26 | 5.6 | 11.0 / 17.2 |
| N2 | 20 / 0 / 0 / 0 | 0/16033 · 0.0 % [0.0–0.0] | 0/548 · 0.0 % [0.0–0.0] | 0 | 6.0 | 8.6 / 10.3 |
| N3 | 18 / 0 / 2 / 0 | 0/1495 · 0.0 % [0.0–0.0] | 0/464 · 0.0 % [0.0–0.0] | 1 | 5.8 | 8.7 / 12.1 |
| N4 | 18 / 1 / 0 / 1 | 0/4103 · 0.0 % [0.0–0.0] | 0/465 · 0.0 % [0.0–0.0] | 3 | 5.9 | 8.8 / 12.8 |
| N5 | 20 / 0 / 0 / 0 | 0/10486 · 0.0 % [0.0–0.0] | 0/499 · 0.0 % [0.0–0.0] | 5 | 5.9 | 8.8 / 10.7 |
| N6 | 18 / 1 / 1 / 0 | 0/3889 · 0.0 % [0.0–0.0] | 0/285 · 0.0 % [0.0–0.0] | 26 | 5.6 | 10.8 / 12.6 |
| Global | 110 / 5 / 4 / 1 | 0/38492 · 0.0 % [0.0–0.0] | 0/2513 · 0.0 % [0.0–0.0] | 61 | 5.8 | 9.3 / 12.8 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| m1_01 | respondida | PN39255BQ, PN37696PM | 2021-10→2026-10 | comparison | 6 (1) | ✘ | ✘ | — | — | — | 0/83 |
| m1_02 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_03 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_04 | respondida | RD38153BM, RD38170BM, RD38187BM | 2021-10→2026-10 | overview | 6 (1) | ✘ | ✘ | — | — | — | 0/93 |
| m1_05 | respondida | PN00227MM, PN01728AM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | — | 0/21 |
| m1_06 | respondida | PN00389MM, RD14117DM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | — | 0/21 |
| m1_07 | respondida | PN02295FM, PN38072FM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | — | 0/66 |
| m1_08 | respondida | PN01728AM, PN01273PM, PN02124PM | 2021-10→2026-10 | overview | 6 (1) | ✘ | ✘ | — | ✘ | — | 0/486 |
| m1_09 | respondida | PN37692AQ, PN01271PM, PD39730DA | 1980-07→1985-07 | overview | 4 (0) | ✔ | ✘ | — | ✔ | — | 0/158 |
| m1_10 | respondida | PM40026BA, PN01271PM, PD39730DA | 1956-07→1962-07 | overview | 5 (0) | ✘ | ✘ | — | ✔ | — | 0/201 |
| m1_11 | respondida | PM04861AA, PM04864AA | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✔ | — | — | — | 0/44 |
| m1_12 | respondida | RD14092DM, RD14093DM, RD14094DM | 2021-10→2026-10 | overview | 6 (2) | ✔ | ✔ | — | — | — | 0/201 |
| m1_13 | respondida | PN01254PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/279 |
| m1_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_15 | respondida | PN01799AM, PN01804AM, PN01802AM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | — | — | — | 0/358 |
| m1_16 | respondida | PN02124PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/275 |
| m1_17 | respondida | RD12982DM, RD13047DM | 2021-10→2026-10 | overview | 4 (2) | ✔ | ✔ | — | — | — | 0/120 |
| m1_18 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | — | — |
| m1_19 | respondida | PN01254PM, PN01250PM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | — | — | — | 0/66 |
| m1_20 | respondida | PN38061GM, PN38062GM, PN38071GM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | — | — | — | 0/266 |
| m2_01 | respondida | PD38031DD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/7467 |
| m2_02 | respondida | PN38051GM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/243 |
| m2_03 | respondida | PN37651AM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/237 |
| m2_04 | respondida | PN01258PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/324 |
| m2_05 | respondida | PN02216FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/276 |
| m2_06 | respondida | PD39530DA | 2016-01→2021-01 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/60 |
| m2_07 | respondida | PN39029BQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/115 |
| m2_08 | respondida | PD39739DA | 2016-01→2021-01 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/60 |
| m2_09 | respondida | PD39732DA | 2016-01→2021-01 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/60 |
| m2_10 | respondida | PN07818NM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| m2_11 | respondida | PN01665XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| m2_12 | respondida | PN01142MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| m2_13 | respondida | PN00215MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/233 |
| m2_14 | respondida | PN01802AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/268 |
| m2_15 | respondida | PD39734DA | 2016-01→2021-01 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/60 |
| m2_16 | respondida | PN38051GM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| m2_17 | respondida | PN01254PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| m2_18 | respondida | PD38032DD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/5293 |
| m2_19 | respondida | PN00021MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/243 |
| m2_20 | respondida | PD04724MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/283 |
| m3_01 | respondida | PN37679AM | 2019-01→2019-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| m3_02 | respondida | PN09830PM | 2022-06→2022-06 | point | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/151 |
| m3_03 | respondida | PN02218FM | 2021-01→2021-12 | evolution | 6 (0) | ✘ | ✘ | — | ✘ | ✔ | 0/87 |
| m3_04 | respondida | PD37940PQ | 2015-01→2019-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/119 |
| m3_05 | respondida | PN39029BQ | 2022-01→2022-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/50 |
| m3_06 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m3_07 | respondida | PN01802AM | 2024-01→2024-08 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/70 |
| m3_08 | respondida | PN03500MQ | 2015-01→2015-12 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/50 |
| m3_09 | respondida | PN07818NM | 2023-01→2023-12 | variation | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/84 |
| m3_10 | respondida | PN01271PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/281 |
| m3_11 | respondida | PN01652XM | 2017-01→2021-01 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/235 |
| m3_12 | respondida | PN01271PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/281 |
| m3_13 | respondida | PM40060BA | 2010-03→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/95 |
| m3_14 | respondida | PN01259PM | 2016-07→2018-03 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/123 |
| m3_15 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m3_16 | respondida | PN01666XM, PN38784BM | 2024-01→2024-03 | comparison | 6 (1) | ✔ | ✔ | — | ✔ | ✘ | 0/39 |
| m3_17 | respondida | PN38051GM | 2019-12→2019-12 | point | 3 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/16 |
| m3_18 | respondida | PD37973BM | 2025-10→2026-10 | variation | 5 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/57 |
| m3_19 | respondida | PD31896MM | 2021-01→2021-12 | variation | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/84 |
| m3_20 | respondida | PN02439FQ | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/50 |
| m4_01 | respondida | PN37640AM, PN37644AM, PN37647AM | 2021-10→2026-10 | overview | 5 (2) | ✔ | ✔ | — | — | ✘ | 0/186 |
| m4_02 | respondida | PN02438FQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/115 |
| m4_03 | respondida | PN09550TM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| m4_04 | respondida | PN39234BQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | — | — | ✔ | 0/115 |
| m4_05 | respondida | PN01800AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/268 |
| m4_06 | respondida | PD37946PQ | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/111 |
| m4_07 | respondida | PM10081FA, PN01728AM | 2021-10→2026-10 | comparison | 6 (1) | ✘ | ✘ | — | — | ✘ | 0/98 |
| m4_08 | respondida | PN38837BM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/240 |
| m4_09 | respondida | PN02240FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/243 |
| m4_10 | respondida | PM04918AA | 1930-01→1980-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/245 |
| m4_11 | respondida | PN40410PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/281 |
| m4_12 | error | PN39314BQ | 2021-10→2026-10 | evolution | 0 (0) | ✔ | ✔ | — | — | ✔ | — |
| m4_13 | respondida | PN01804AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/237 |
| m4_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m4_15 | respondida | PD37972BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/264 |
| m4_16 | respondida | PM05145AA | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | ✘ | ✔ | 0/51 |
| m4_17 | respondida | PN01278PM | 2002-01→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/1229 |
| m4_18 | respondida | PN02209FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/276 |
| m4_19 | respondida | PN07150NM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/243 |
| m4_20 | respondida | CD11508DA | 1960-01→1980-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/123 |
| m5_01 | respondida | PD37941PQ | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/105 |
| m5_02 | respondida | PD17462PQ | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/111 |
| m5_03 | respondida | PN01265PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| m5_04 | respondida | PD39797PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/256 |
| m5_05 | respondida | RD13454DM | 2014-12→2019-12 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/280 |
| m5_06 | respondida | PN07884NM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/205 |
| m5_07 | respondida | RD38101BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/99 |
| m5_08 | respondida | RD12917DM, RD13061DM | 2021-10→2026-10 | overview | 4 (2) | ✘ | ✘ | — | — | ✘ | 0/104 |
| m5_09 | respondida | PN37638AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/237 |
| m5_10 | respondida | PN38933BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/222 |
| m5_11 | respondida | RD13891DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/237 |
| m5_12 | respondida | RD14148DM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/268 |
| m5_13 | respondida | PN01696PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| m5_14 | respondida | PD38590DD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/5293 |
| m5_15 | respondida | PD04638PD | 2021-01→2021-12 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/1029 |
| m5_16 | respondida | RD13379DM | 2019-01→2019-12 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/87 |
| m5_17 | respondida | RD12991DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/234 |
| m5_18 | respondida | RD13010DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/234 |
| m5_19 | respondida | PN00222MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/231 |
| m5_20 | respondida | PD31893DD, PD04719XD | 2021-10→2026-10 | comparison | 6 (3) | ✘ | ✘ | — | ✘ | ✘ | 0/1195 |
| m6_01 | respondida | PN37626AM, PN02028AM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/64 |
| m6_02 | respondida | PN01250PM, PN01271PM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/66 |
| m6_03 | respondida | PN01142MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | ✘ | — | ✘ | 0/279 |
| m6_04 | respondida | PN02436FQ, PN02554AQ | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✔ | ✘ | — | ✔ | 0/90 |
| m6_05 | respondida | PN01665XM, PN01666XM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/66 |
| m6_06 | respondida | PN07861NM, PN07879NM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/66 |
| m6_07 | respondida | RD13582DM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | ✘ | — | ✘ | 0/234 |
| m6_08 | respondida | PD37941PQ, PD37944PQ | 2021-10→2026-10 | comparison | 6 (2) | ✘ | ✘ | ✘ | — | ✔ | 0/63 |
| m6_09 | respondida | PN09544TM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | ✘ | — | ✘ | 0/243 |
| m6_10 | negativa | — | — | — | 0 (0) | ✘ | ✘ | ✘ | — | ✘ | — |
| m6_11 | respondida | PN00215MM, PN03500MQ | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✘ | ✘ | — | ✔ | 0/222 |
| m6_12 | respondida | PD04719XD, PN01129XM | 2022-01→2022-12 | comparison | 6 (0) | ✔ | ✔ | ✔ | ✘ | ✔ | 0/872 |
| m6_13 | respondida | PN01802AM, PN01800AM, PN01804AM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | ✔ | — | ✘ | 0/360 |
| m6_14 | respondida | PN39029BQ, PM04861AA, PM04862AA | 2021-10→2026-10 | overview | 4 (0) | ✔ | ✔ | ✔ | — | ✘ | 0/69 |
| m6_15 | respondida | PN01133XM, PN01264PM, PN01267PM | 2021-10→2026-10 | overview | 6 (2) | ✔ | ✔ | ✘ | — | ✘ | 0/258 |
| m6_16 | respondida | PN01263PM, PN01262PM, PN01264PM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | ✔ | — | ✘ | 0/372 |
| m6_17 | respondida | PN02438FQ, PN02437FQ, PN02439FQ | 2021-10→2026-10 | overview | 4 (0) | ✔ | ✔ | ✔ | — | ✘ | 0/126 |
| m6_18 | respondida | PN01728AM, PN01273PM, PN38714BM | 2021-10→2026-10 | overview | 5 (1) | ✘ | ✘ | ✘ | ✘ | ✘ | 0/370 |
| m6_19 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| m6_20 | respondida | PD37974BM, PD37976BM, PD37978BM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | ✔ | — | ✘ | 0/354 |

## Subgrupo: el periodo depende de conocimiento del mundo

21 preguntas (N1: 4, N3: 5, N4: 4, N5: 5, N6: 3); 0 sin periodo etiquetado (—). aclaracion_pide_fechas: ver RE_PIDE_FECHAS y el criterio de opciones en run_detalle.py; periodo_correcto solo aplica a ítems con periodo etiquetado. control_resto_periodo_correcto: misma métrica en los ítems con periodo explícito del mismo conjunto.

| Métrica | Subgrupo | Sin periodo etiquetado |
|---|---|---|
| Respondida (kind=result) | 18/21 · 86 % [71–100] | n/a |
| Terminó en aclaración | 2/21 · 10 % [0–24] | n/a |
| Aclaración que pide el periodo | 2/21 · 10 % [0–24] | n/a |
| Periodo correcto (ítems con periodo etiquetado) | 6/21 · 29 % [10–48] | n/a |
| Control: periodo correcto en el resto de ítems con periodo | 13/17 · 76 % [53–94] | |

| id | nivel | periodo esperado | periodo del plan | resultado | aclaración pide periodo | periodo correcto |
|---|---|---|---|---|---|---|
| m1_08 | N1 | 1948-01→1956-12 | 2021-10→2026-10 | respondida | — | ✘ |
| m1_09 | N1 | 1980-01→1985-12 | 1980-07→1985-07 | respondida | — | ✔ |
| m1_10 | N1 | 1956-01→1962-12 | 1956-07→1962-07 | respondida | — | ✔ |
| m1_18 | N1 | 2009-01→2017-01 | — | negativa | — | ✘ |
| m3_10 | N3 | 1990-08→1990-08 | 2021-10→2026-10 | respondida | — | ✘ |
| m3_11 | N3 | 2017-01→2021-01 | 2017-01→2021-01 | respondida | — | ✔ |
| m3_12 | N3 | 1975-08→1980-07 | 2021-10→2026-10 | respondida | — | ✘ |
| m3_13 | N3 | 2010-03→2026-10 | 2010-03→2026-10 | respondida | — | ✔ |
| m3_14 | N3 | 2016-07→2018-03 | 2016-07→2018-03 | respondida | — | ✔ |
| m4_14 | N4 | 2018-03→2020-11 | — | aclaracion | ✔ (texto) | ✘ |
| m4_15 | N4 | 2009-02→2026-10 | 2021-10→2026-10 | respondida | — | ✘ |
| m4_16 | N4 | 2016-07→2018-03 | 2021-10→2026-10 | respondida | — | ✘ |
| m4_17 | N4 | 2002-01→2026-10 | 2002-01→2026-10 | respondida | — | ✔ |
| m5_15 | N5 | 2021-06→2021-06 | 2021-01→2021-12 | respondida | — | ✘ |
| m5_16 | N5 | 2019-07→2019-08 | 2019-01→2019-12 | respondida | — | ✘ |
| m5_17 | N5 | 2016-07→2018-03 | 2021-10→2026-10 | respondida | — | ✘ |
| m5_18 | N5 | 2001-07→2006-07 | 2021-10→2026-10 | respondida | — | ✘ |
| m5_20 | N5 | 2016-06→2016-06 | 2021-10→2026-10 | respondida | — | ✘ |
| m6_12 | N6 | 2022-03→2023-07 | 2022-01→2022-12 | respondida | — | ✘ |
| m6_18 | N6 | 1968-01→1975-12 | 2021-10→2026-10 | respondida | — | ✘ |
| m6_19 | N6 | 1963-01→1968-12 | — | aclaracion | ✔ (texto) | ✘ |

## Subgrupo: preguntas simples de un solo indicador (sobre-aclaración)

48 preguntas (N2: 17, N3: 13, N4: 10, N5: 8). Preguntas de un solo indicador claro (marca pregunta_simple del conjunto): «aclaracion» mide la sobre-aclaración. Control: los demás ítems N2–N5 del mismo conjunto.

| Métrica | Subgrupo | Control: resto N2–N5 (n=32) |
|---|---|---|
| Respondida (kind=result) | 46/48 · 96 % [90–100] | 30/32 · 94 % [84–100] |
| Terminó en aclaración (sobre-aclaración) | 0/48 · 0 % [0–0] | 1/32 · 3 % [0–9] |
| Acierto de serie | 33/48 · 69 % [56–81] | 20/32 · 62 % [47–78] |
| Acierto de serie principal | 32/48 · 67 % [54–79] | 20/32 · 62 % [47–78] |

## Subgrupo: N6 con indicadores en orden explícito

20 preguntas. N6 con orden explícito (marca orden_explicito): relevantes son los grupos en el orden pedido. orden_correcto exige todos los grupos en el plan con primeras apariciones en orden creciente; primera_es_primero mira si la primera serie del plan pertenece al primer grupo; acierto_principal (principal_aceptable ⊆ primer grupo) es la métrica general.

| Métrica | Todas | 2 indicadores (n=12) | 3 indicadores (n=8) |
|---|---|---|---|
| Respondida (kind=result) | 18/20 · 90 % [75–100] | 11/12 · 92 % [75–100] | 7/8 · 88 % [62–100] |
| Todos los indicadores pedidos en el plan | 8/20 · 40 % [20–60] | 3/12 · 25 % [0–50] | 5/8 · 62 % [25–88] |
| Primera serie del plan = primer indicador pedido | 11/20 · 55 % [35–75] | 5/12 · 42 % [17–67] | 6/8 · 75 % [38–100] |
| Plan en el orden pedido (todos presentes) | 8/20 · 40 % [20–60] | 3/12 · 25 % [0–50] | 5/8 · 62 % [25–88] |
| Acierto de serie principal | 11/20 · 55 % [35–75] | — | — |

| id | resultado | posiciones de los grupos en el plan | orden correcto |
|---|---|---|---|
| m6_01 | respondida | [None, 1] | ✘ |
| m6_02 | respondida | [None, 1] | ✘ |
| m6_03 | respondida | [None, 0] | ✘ |
| m6_04 | respondida | [0, None] | ✘ |
| m6_05 | respondida | [0, 1] | ✔ |
| m6_06 | respondida | [0, 1] | ✔ |
| m6_07 | respondida | [None, None] | ✘ |
| m6_08 | respondida | [None, None] | ✘ |
| m6_09 | respondida | [0, None] | ✘ |
| m6_10 | negativa | [None, None] | ✘ |
| m6_11 | respondida | [None, 1] | ✘ |
| m6_12 | respondida | [0, 1] | ✔ |
| m6_13 | respondida | [0, 1, 2] | ✔ |
| m6_14 | respondida | [0, 1, 2] | ✔ |
| m6_15 | respondida | [0, None, None] | ✘ |
| m6_16 | respondida | [0, 1, 2] | ✔ |
| m6_17 | respondida | [0, 1, 2] | ✔ |
| m6_18 | respondida | [None, None, None] | ✘ |
| m6_19 | aclaracion | [None, None, None] | ✘ |
| m6_20 | respondida | [0, 1, 2] | ✔ |

## Uso de OpenAI y costo estimado

Costo estimado: **0.2953 USD** (central; cota superior 0.5053 USD). Presupuesto: 0.55; corte por presupuesto: no. Búsqueda web (USD por llamada): {'central': 0.01, 'cota_superior': 0.025}; bloque de 8000 tokens por búsqueda en modelos mini.

| Modelo | llamadas | tokens entrada | tokens salida | búsquedas web | USD central | USD cota sup. |
|---|---|---|---|---|---|---|
| gpt-4o-mini-2024-07-18 | 329 | 638962 | 70910 | 14 | 0.2952 | 0.5052 |
| text-embedding-3-small | 238 | 6088 | 0 | 0 | 0.0001 | 0.0001 |

## Caché de periodos por entidad

- Modo: aislada — aislada: temporal.cache_get/cache_put reemplazadas por un diccionario en memoria que empieza vacío en cada corrida (no lee la BD ni el archivo, no escribe en ellos)
- Caché del sistema al iniciar (solo lectura): BD {'n_entradas': 28, 'n_vigentes': 28}; archivo no existe; vacía: False; expresiones del conjunto con entrada vigente: 1 de 9 detectadas por las reglas.
- Al terminar: BD {'n_entradas': 29, 'n_vigentes': 29}; archivo no existe.
- Caché aislada (consultas/aciertos/escrituras): {'consultas': 0, 'aciertos': 0, 'escrituras': 6}

| id | expresión | resuelto | desde → hasta | método |
|---|---|---|---|---|
| m1_09 | en el segundo mandato de fernando belaunde terry | True | 1980-07 → 1985-07 | web |
| m1_10 | en el segundo gobierno de manuel prado ugarteche | True | 1956-07 → 1962-07 | web |
| m3_11 | durante el primer mandato de donald trump | True | 2017-01 → 2021-01 | web |
| m3_13 | desde que entro en vigor el tratado de libre comercio con china | True | 2010-03 → 2026-10 | web |
| m3_14 | en el gobierno de pedro pablo kuczynski | True | 2016-07 → 2018-03 | web |
| m4_14 | durante la presidencia de martin vizcarra | False | None → None | None |
| m4_17 | desde que el bcrp adopto el esquema de metas explicitas de inflacion | True | 2002-01 → 2026-10 | web |
| m6_19 | durante el primer gobierno de fernando belaunde: exportaciones | False | None → None | None |
