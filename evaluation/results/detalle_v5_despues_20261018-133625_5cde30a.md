# Nivel de detalle — corrida «despues» (sin_llm)

Archivo: `results/detalle_v5_despues_20261018-133625_5cde30a.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `5cde30a9ff6c29793ebd112b9e25b0b9989be19f`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `5cde30a9ff6c29793ebd112b9e25b0b9989be19f` (último commit en backend/frontend: `5cde30a9ff6c29793ebd112b9e25b0b9989be19f`); código de producción modificado: False
- Fecha (UTC): 2026-10-18T13:32:43+00:00 → 2026-10-18T13:36:25+00:00
- Conjunto: `evaluation/data/detalle_v5.jsonl` sha256 `b43b4e7def68ac161e7588369f2d536e9380fae5d602a31dbb80924d5efd930f` (conjunto de prueba (held-out) v5, borrador para revisión del asesor)
- Modo: sin_llm (is_openai_available=False, is_rag_available=False; clientes OpenAI construidos: 0; llamadas OpenAI reportadas: 0; planes con bandera used_llm: 0 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 20 | 8/20 · 40 % [20–60] | 3/20 · 15 % [0–30] | 3/20 · 15 % [0–30] | n/a | 2/20 · 10 % [0–25] | 0/4 · 0 % [0–0] | n/a | 8/20 · 40 % [20–60] | 4/5 · 80 % [40–100] |
| N2 | 20 | 17/20 · 85 % [70–100] | 9/20 · 45 % [25–65] | 8/20 · 40 % [20–60] | n/a | n/a | n/a | 16/20 · 80 % [60–95] | 17/20 · 85 % [70–100] | 1/1 · 100 % [100–100] |
| N3 | 20 | 14/20 · 70 % [50–90] | 9/20 · 45 % [25–65] | 9/20 · 45 % [25–65] | n/a | n/a | 10/20 · 50 % [30–70] | 11/20 · 55 % [35–75] | 14/20 · 70 % [50–90] | 3/3 · 100 % [100–100] |
| N4 | 20 | 11/20 · 55 % [35–75] | 5/20 · 25 % [10–45] | 5/20 · 25 % [10–45] | n/a | n/a | 1/6 · 17 % [0–50] | 9/20 · 45 % [25–65] | 11/20 · 55 % [35–75] | 3/3 · 100 % [100–100] |
| N5 | 20 | 17/20 · 85 % [70–100] | 11/20 · 55 % [35–75] | 10/20 · 50 % [30–70] | n/a | 0/1 · 0 % [0–0] | 0/5 · 0 % [0–0] | 12/20 · 60 % [40–80] | 17/20 · 85 % [70–100] | 5/5 · 100 % [100–100] |
| N6 | 20 | 15/20 · 75 % [55–90] | 13/20 · 65 % [45–85] | 6/20 · 30 % [10–50] | 2/20 · 10 % [0–25] | 2/20 · 10 % [0–25] | 0/3 · 0 % [0–0] | 8/20 · 40 % [20–60] | 15/20 · 75 % [55–90] | 14/14 · 100 % [100–100] |
| Global | 120 | 82/120 · 68 % [60–77] | 50/120 · 42 % [33–51] | 41/120 · 34 % [26–42] | 2/20 · 10 % [0–25] | 4/41 · 10 % [2–20] | 11/38 · 29 % [16–45] | 56/100 · 56 % [46–66] | 82/120 · 68 % [60–77] | 30/31 · 97 % [90–100] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 8 / 8 / 4 / 0 | 0/2304 · 0.0 % [0.0–0.0] | 0/166 · 0.0 % [0.0–0.0] | 8 | 5.9 | 0.7 / 1.6 |
| N2 | 17 / 1 / 2 / 0 | 0/14888 · 0.0 % [0.0–0.0] | 0/458 · 0.0 % [0.0–0.0] | 1 | 5.9 | 0.3 / 0.6 |
| N3 | 14 / 3 / 3 / 0 | 0/1293 · 0.0 % [0.0–0.0] | 0/364 · 0.0 % [0.0–0.0] | 3 | 6.0 | 0.4 / 1.2 |
| N4 | 11 / 6 / 2 / 1 | 0/1506 · 0.0 % [0.0–0.0] | 0/233 · 0.0 % [0.0–0.0] | 12 | 6.0 | 0.3 / 0.9 |
| N5 | 17 / 2 / 1 / 0 | 0/9635 · 0.0 % [0.0–0.0] | 0/360 · 0.0 % [0.0–0.0] | 13 | 5.6 | 0.4 / 0.6 |
| N6 | 15 / 4 / 1 / 0 | 0/2306 · 0.0 % [0.0–0.0] | 0/231 · 0.0 % [0.0–0.0] | 30 | 5.7 | 0.5 / 2.5 |
| Global | 82 / 24 / 13 / 1 | 0/31932 · 0.0 % [0.0–0.0] | 0/1812 · 0.0 % [0.0–0.0] | 67 | 5.8 | 0.4 / 1.2 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| m1_01 | respondida | PN01296PM, RD13741DM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | — | 0/67 |
| m1_02 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_03 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_04 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_05 | respondida | PN01728AM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/273 |
| m1_06 | respondida | PN00389MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/243 |
| m1_07 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_08 | respondida | PN01273PM, PN01728AM, PN01207PM | 2021-10→2026-10 | overview | 6 (1) | ✘ | ✘ | — | ✘ | — | 0/617 |
| m1_09 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | — | — |
| m1_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | — | — |
| m1_11 | respondida | PM04861AA | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | — | 0/50 |
| m1_12 | respondida | RD14092DM, RD14093DM, RD14094DM | 2021-10→2026-10 | overview | 6 (2) | ✔ | ✔ | — | — | — | 0/201 |
| m1_13 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_15 | respondida | PN01799AM, PN39230BQ, PN01804AM | 2021-10→2026-10 | overview | 5 (0) | ✔ | ✔ | — | — | — | 0/402 |
| m1_16 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_17 | respondida | PN01273PM, PN01728AM, PN01207PM | 2021-10→2026-10 | overview | 6 (1) | ✘ | ✘ | — | — | — | 0/617 |
| m1_18 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | — | — |
| m1_19 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m1_20 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| m2_01 | respondida | PD38031DD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/7467 |
| m2_02 | respondida | PN38071GM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/75 |
| m2_03 | respondida | PN37651AM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/237 |
| m2_04 | respondida | PN01250PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | — | — | ✔ | 0/279 |
| m2_05 | respondida | PN02216FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/276 |
| m2_06 | respondida | PD39530DA | 2016-01→2021-01 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/60 |
| m2_07 | respondida | PN01728AM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/273 |
| m2_08 | respondida | PD39739DA | 2016-01→2021-01 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/60 |
| m2_09 | respondida | PD39732DA | 2016-01→2021-01 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/60 |
| m2_10 | respondida | PN07818NM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| m2_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m2_12 | respondida | PN01142MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| m2_13 | respondida | PN00215MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/233 |
| m2_14 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m2_15 | respondida | PD39734DA | 2016-01→2021-01 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/60 |
| m2_16 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m2_17 | respondida | PM05298PA | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/50 |
| m2_18 | respondida | PD38032DD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/5293 |
| m2_19 | respondida | PM06094MA, PN01106MM, PD09865MA | 2021-10→2026-10 | overview | 4 (1) | ✘ | ✘ | — | — | ✘ | 0/82 |
| m2_20 | respondida | PD04724MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/283 |
| m3_01 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m3_02 | respondida | PN09830PM | 2022-06→2022-06 | point | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/151 |
| m3_03 | respondida | PN02218FM, PN02551AQ | 2021-01→2021-12 | comparison | 6 (1) | ✘ | ✘ | — | ✘ | ✘ | 0/73 |
| m3_04 | respondida | PD37940PQ | 2015-01→2019-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/119 |
| m3_05 | respondida | PN01728AM | 2022-01→2022-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/89 |
| m3_06 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m3_07 | respondida | PN01802AM | 2024-01→2024-08 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/70 |
| m3_08 | respondida | PN00528MM, PN01728AM | 2015-01→2015-12 | comparison | 6 (1) | ✘ | ✘ | — | ✘ | ✘ | 0/69 |
| m3_09 | respondida | PN07818NM | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| m3_10 | respondida | PN01271PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/281 |
| m3_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m3_12 | respondida | PN01271PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/281 |
| m3_13 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m3_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m3_15 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m3_16 | respondida | PN01666XM | 2024-01→2024-03 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/45 |
| m3_17 | respondida | PN38051GM | 2019-12→2019-12 | point | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/160 |
| m3_18 | respondida | PD37973BM | 2025-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/76 |
| m3_19 | respondida | PD31895MM | 2021-01→2021-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| m3_20 | respondida | PN00002MM, PN02551AQ | 2023-01→2023-12 | comparison | 6 (1) | ✘ | ✘ | — | ✔ | ✘ | 0/69 |
| m4_01 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m4_02 | respondida | PN00389MM, PN01063MM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | ✘ | 0/21 |
| m4_03 | respondida | PN09511TM, PN00877MM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | ✘ | 0/66 |
| m4_04 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m4_05 | respondida | PN01800AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/268 |
| m4_06 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m4_07 | respondida | PM10081FA | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/50 |
| m4_08 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m4_09 | respondida | PN02240FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/243 |
| m4_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m4_11 | respondida | PN40410PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/281 |
| m4_12 | error | PN39314BQ | 2021-10→2026-10 | evolution | 0 (0) | ✔ | ✔ | — | — | ✔ | — |
| m4_13 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m4_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m4_15 | respondida | PD37972BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/264 |
| m4_16 | respondida | PN38781BM, PN01728AM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | ✘ | ✘ | 0/65 |
| m4_17 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m4_18 | respondida | PN03105FQ | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/115 |
| m4_19 | respondida | PN00281MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/243 |
| m4_20 | respondida | CD11508DA | 1960-01→1980-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/123 |
| m5_01 | respondida | PD37957PQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/111 |
| m5_02 | respondida | PD17462PQ | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/111 |
| m5_03 | respondida | PN01265PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| m5_04 | respondida | PD39797PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/256 |
| m5_05 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m5_06 | respondida | PN07884NM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/205 |
| m5_07 | respondida | RD12991DM, RD13058DM | 2021-10→2026-10 | overview | 4 (2) | ✘ | ✘ | — | — | ✘ | 0/120 |
| m5_08 | respondida | RD38114BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/132 |
| m5_09 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| m5_10 | respondida | PN38933BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/222 |
| m5_11 | respondida | RD13783DM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/237 |
| m5_12 | respondida | RD14096DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/268 |
| m5_13 | respondida | PN01689PM, PN01696PM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | — | — | ✘ | 0/66 |
| m5_14 | respondida | PD38590DD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/5293 |
| m5_15 | respondida | PD04637PD | 2021-01→2021-12 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/1029 |
| m5_16 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| m5_17 | respondida | RD12991DM, RD13058DM | 2021-10→2026-10 | overview | 4 (2) | ✔ | ✔ | — | ✘ | ✘ | 0/120 |
| m5_18 | respondida | RD12993DM, RD13060DM | 2021-10→2026-10 | overview | 4 (2) | ✘ | ✘ | — | ✘ | ✘ | 0/120 |
| m5_19 | respondida | PN00222MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/231 |
| m5_20 | respondida | PD31893DD, PD04719XD | 2021-10→2026-10 | comparison | 6 (3) | ✘ | ✘ | — | ✘ | ✘ | 0/1195 |
| m6_01 | respondida | PN37626AM, PN02028AM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/64 |
| m6_02 | respondida | PD38043AM, PN01271PM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/66 |
| m6_03 | respondida | PN01142MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | ✘ | — | ✘ | 0/279 |
| m6_04 | respondida | PN00389MM, PD37982GM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | ✘ | — | ✔ | 0/65 |
| m6_05 | respondida | PM05061AA, PN01666XM | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✘ | ✘ | — | ✔ | 0/100 |
| m6_06 | respondida | PN07861NM, PN09431SM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✘ | — | ✔ | 0/66 |
| m6_07 | respondida | RD12984DM, RD13049DM | 2021-10→2026-10 | overview | 4 (2) | ✘ | ✘ | ✘ | — | ✘ | 0/120 |
| m6_08 | respondida | PD37941PQ, PD17468PQ | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✘ | ✘ | — | ✔ | 0/87 |
| m6_09 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | — | ✘ | — |
| m6_10 | negativa | — | — | — | 0 (0) | ✘ | ✘ | ✘ | — | ✘ | — |
| m6_11 | respondida | PN03497MQ, PN00552MM | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✔ | ✘ | — | ✔ | 0/90 |
| m6_12 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| m6_13 | respondida | PN01802AM, PN01800AM, PN01804AM | 2021-10→2026-10 | overview | 6 (2) | ✔ | ✔ | ✔ | — | ✘ | 0/249 |
| m6_14 | respondida | PN01728AM, PM04861AA | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✘ | ✘ | — | ✔ | 0/213 |
| m6_15 | respondida | PN01133XM, PN01264PM, PN01267PM | 2021-10→2026-10 | overview | 6 (2) | ✔ | ✔ | ✘ | — | ✘ | 0/258 |
| m6_16 | respondida | PN01263PM, PN01262PM, PN01264PM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | ✔ | — | ✘ | 0/372 |
| m6_17 | respondida | PN00389MM, PN00443MM, PN02439FQ | 2021-10→2026-10 | overview | 6 (1) | ✔ | ✘ | ✘ | — | ✘ | 0/367 |
| m6_18 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| m6_19 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| m6_20 | respondida | PD37974BM, PD37976BM, PN39214BQ | 2021-10→2026-10 | overview | 5 (2) | ✔ | ✔ | ✘ | — | ✘ | 0/141 |

## Subgrupo: el periodo depende de conocimiento del mundo

21 preguntas (N1: 4, N3: 5, N4: 4, N5: 5, N6: 3); 0 sin periodo etiquetado (—). aclaracion_pide_fechas: ver RE_PIDE_FECHAS y el criterio de opciones en run_detalle.py; periodo_correcto solo aplica a ítems con periodo etiquetado. control_resto_periodo_correcto: misma métrica en los ítems con periodo explícito del mismo conjunto.

| Métrica | Subgrupo | Sin periodo etiquetado |
|---|---|---|
| Respondida (kind=result) | 9/21 · 43 % [24–62] | n/a |
| Terminó en aclaración | 11/21 · 52 % [33–71] | n/a |
| Aclaración que pide el periodo | 8/21 · 38 % [19–57] | n/a |
| Periodo correcto (ítems con periodo etiquetado) | 0/21 · 0 % [0–0] | n/a |
| Control: periodo correcto en el resto de ítems con periodo | 11/17 · 65 % [41–88] | |

| id | nivel | periodo esperado | periodo del plan | resultado | aclaración pide periodo | periodo correcto |
|---|---|---|---|---|---|---|
| m1_08 | N1 | 1948-01→1956-12 | 2021-10→2026-10 | respondida | — | ✘ |
| m1_09 | N1 | 1980-01→1985-12 | — | aclaracion | ✔ (texto) | ✘ |
| m1_10 | N1 | 1956-01→1962-12 | — | aclaracion | ✔ (texto) | ✘ |
| m1_18 | N1 | 2009-01→2017-01 | — | negativa | — | ✘ |
| m3_10 | N3 | 1990-08→1990-08 | 2021-10→2026-10 | respondida | — | ✘ |
| m3_11 | N3 | 2017-01→2021-01 | — | aclaracion | ✔ (texto) | ✘ |
| m3_12 | N3 | 1975-08→1980-07 | 2021-10→2026-10 | respondida | — | ✘ |
| m3_13 | N3 | 2010-03→2026-10 | — | aclaracion | ✔ (texto) | ✘ |
| m3_14 | N3 | 2016-07→2018-03 | — | aclaracion | ✔ (texto) | ✘ |
| m4_14 | N4 | 2018-03→2020-11 | — | aclaracion | ✔ (texto) | ✘ |
| m4_15 | N4 | 2009-02→2026-10 | 2021-10→2026-10 | respondida | — | ✘ |
| m4_16 | N4 | 2016-07→2018-03 | 2021-10→2026-10 | respondida | — | ✘ |
| m4_17 | N4 | 2002-01→2026-10 | — | aclaracion | ✔ (texto) | ✘ |
| m5_15 | N5 | 2021-06→2021-06 | 2021-01→2021-12 | respondida | — | ✘ |
| m5_16 | N5 | 2019-07→2019-08 | — | aclaracion | ✘ | ✘ |
| m5_17 | N5 | 2016-07→2018-03 | 2021-10→2026-10 | respondida | — | ✘ |
| m5_18 | N5 | 2001-07→2006-07 | 2021-10→2026-10 | respondida | — | ✘ |
| m5_20 | N5 | 2016-06→2016-06 | 2021-10→2026-10 | respondida | — | ✘ |
| m6_12 | N6 | 2022-03→2023-07 | — | aclaracion | ✘ | ✘ |
| m6_18 | N6 | 1968-01→1975-12 | — | aclaracion | ✘ | ✘ |
| m6_19 | N6 | 1963-01→1968-12 | — | aclaracion | ✔ (texto) | ✘ |

## Subgrupo: preguntas simples de un solo indicador (sobre-aclaración)

48 preguntas (N2: 17, N3: 13, N4: 10, N5: 8). Preguntas de un solo indicador claro (marca pregunta_simple del conjunto): «aclaracion» mide la sobre-aclaración. Control: los demás ítems N2–N5 del mismo conjunto.

| Métrica | Subgrupo | Control: resto N2–N5 (n=32) |
|---|---|---|
| Respondida (kind=result) | 35/48 · 73 % [60–85] | 24/32 · 75 % [59–91] |
| Terminó en aclaración (sobre-aclaración) | 5/48 · 10 % [2–19] | 7/32 · 22 % [9–38] |
| Acierto de serie | 21/48 · 44 % [29–58] | 13/32 · 41 % [25–56] |
| Acierto de serie principal | 21/48 · 44 % [29–58] | 11/32 · 34 % [19–50] |

## Subgrupo: N6 con indicadores en orden explícito

20 preguntas. N6 con orden explícito (marca orden_explicito): relevantes son los grupos en el orden pedido. orden_correcto exige todos los grupos en el plan con primeras apariciones en orden creciente; primera_es_primero mira si la primera serie del plan pertenece al primer grupo; acierto_principal (principal_aceptable ⊆ primer grupo) es la métrica general.

| Métrica | Todas | 2 indicadores (n=12) | 3 indicadores (n=8) |
|---|---|---|---|
| Respondida (kind=result) | 15/20 · 75 % [55–90] | 9/12 · 75 % [50–100] | 6/8 · 75 % [38–100] |
| Todos los indicadores pedidos en el plan | 2/20 · 10 % [0–25] | 0/12 · 0 % [0–0] | 2/8 · 25 % [0–50] |
| Primera serie del plan = primer indicador pedido | 6/20 · 30 % [10–50] | 2/12 · 17 % [0–42] | 4/8 · 50 % [12–88] |
| Plan en el orden pedido (todos presentes) | 2/20 · 10 % [0–25] | 0/12 · 0 % [0–0] | 2/8 · 25 % [0–50] |
| Acierto de serie principal | 6/20 · 30 % [10–50] | — | — |

| id | resultado | posiciones de los grupos en el plan | orden correcto |
|---|---|---|---|
| m6_01 | respondida | [None, 1] | ✘ |
| m6_02 | respondida | [None, 1] | ✘ |
| m6_03 | respondida | [None, 0] | ✘ |
| m6_04 | respondida | [None, None] | ✘ |
| m6_05 | respondida | [None, 1] | ✘ |
| m6_06 | respondida | [0, None] | ✘ |
| m6_07 | respondida | [None, None] | ✘ |
| m6_08 | respondida | [None, 1] | ✘ |
| m6_09 | aclaracion | [None, None] | ✘ |
| m6_10 | negativa | [None, None] | ✘ |
| m6_11 | respondida | [0, None] | ✘ |
| m6_12 | aclaracion | [None, None] | ✘ |
| m6_13 | respondida | [0, 1, 2] | ✔ |
| m6_14 | respondida | [None, 1, None] | ✘ |
| m6_15 | respondida | [0, None, None] | ✘ |
| m6_16 | respondida | [0, 1, 2] | ✔ |
| m6_17 | respondida | [None, None, 2] | ✘ |
| m6_18 | aclaracion | [None, None, None] | ✘ |
| m6_19 | aclaracion | [None, None, None] | ✘ |
| m6_20 | respondida | [0, 1, None] | ✘ |

## Uso de OpenAI y costo estimado

Costo estimado: **0.0000 USD** (central; cota superior 0.0000 USD). Presupuesto: None; corte por presupuesto: no. Búsqueda web (USD por llamada): {'central': 0.01, 'cota_superior': 0.025}; bloque de 8000 tokens por búsqueda en modelos mini.

| Modelo | llamadas | tokens entrada | tokens salida | búsquedas web | USD central | USD cota sup. |
|---|---|---|---|---|---|---|

## Caché de periodos por entidad

- Modo: aislada — aislada: temporal.cache_get/cache_put reemplazadas por un diccionario en memoria que empieza vacío en cada corrida (no lee la BD ni el archivo, no escribe en ellos)
- Caché del sistema al iniciar (solo lectura): BD {'n_entradas': 28, 'n_vigentes': 28}; archivo no existe; vacía: False; expresiones del conjunto con entrada vigente: 1 de 9 detectadas por las reglas.
- Al terminar: BD {'n_entradas': 28, 'n_vigentes': 28}; archivo no existe.
- Caché aislada (consultas/aciertos/escrituras): {'consultas': 0, 'aciertos': 0, 'escrituras': 0}

| id | expresión | resuelto | desde → hasta | método |
|---|---|---|---|---|
| m1_09 | en el segundo mandato de fernando belaunde terry | False | None → None | None |
| m1_10 | en el segundo gobierno de manuel prado ugarteche | False | None → None | None |
| m3_11 | durante el primer mandato de donald trump | False | None → None | None |
| m3_13 | desde que entro en vigor el tratado de libre comercio con china | False | None → None | None |
| m3_14 | en el gobierno de pedro pablo kuczynski | False | None → None | None |
| m4_14 | durante la presidencia de martin vizcarra | False | None → None | None |
| m4_17 | desde que el bcrp adopto el esquema de metas explicitas de inflacion | False | None → None | None |
| m6_19 | durante el primer gobierno de fernando belaunde: exportaciones | False | None → None | None |
