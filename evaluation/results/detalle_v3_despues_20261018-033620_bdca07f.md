# Nivel de detalle — corrida «despues» (sin_llm)

Archivo: `results/detalle_v3_despues_20261018-033620_bdca07f.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `bdca07fb350c6cf8d28056dd1ef9280a279e6a28`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `bdca07fb350c6cf8d28056dd1ef9280a279e6a28` (último commit en backend/frontend: `0657d03e2a0b37b8c7f3c851410747b0bb5f88e6`); código de producción modificado: False
- Fecha (UTC): 2026-10-18T03:32:36+00:00 → 2026-10-18T03:36:20+00:00
- Conjunto: `evaluation/data/detalle_v3.jsonl` sha256 `262daf6aad3a2e7103bcbca407e6c9579ba08d586b687f8d742c203f356eb537` (conjunto de prueba (held-out) v3, borrador para revisión del asesor)
- Modo: sin_llm (is_openai_available=False, is_rag_available=False; clientes OpenAI construidos: 0; llamadas OpenAI reportadas: 0; planes con bandera used_llm: 0 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 15 | 9/15 · 60 % [33–80] | 4/15 · 27 % [7–47] | 2/15 · 13 % [0–33] | n/a | 1/15 · 7 % [0–20] | 0/2 · 0 % [0–0] | n/a | 9/15 · 60 % [33–80] | 4/6 · 67 % [33–100] |
| N2 | 15 | 12/15 · 80 % [60–100] | 10/15 · 67 % [40–87] | 8/15 · 53 % [27–80] | n/a | n/a | n/a | 11/15 · 73 % [47–93] | 12/15 · 80 % [60–100] | 1/1 · 100 % [100–100] |
| N3 | 15 | 10/15 · 67 % [40–87] | 7/15 · 47 % [20–73] | 7/15 · 47 % [20–73] | n/a | n/a | 10/15 · 67 % [40–87] | 9/15 · 60 % [33–87] | 10/15 · 67 % [40–87] | 1/1 · 100 % [100–100] |
| N4 | 15 | 9/15 · 60 % [33–87] | 7/15 · 47 % [20–73] | 7/15 · 47 % [20–73] | n/a | n/a | 0/2 · 0 % [0–0] | 8/15 · 53 % [27–80] | 9/15 · 60 % [33–87] | 1/1 · 100 % [100–100] |
| N5 | 15 | 12/15 · 80 % [60–100] | 10/15 · 67 % [40–87] | 8/15 · 53 % [27–80] | n/a | n/a | 2/3 · 67 % [0–100] | 9/15 · 60 % [33–87] | 12/15 · 80 % [60–100] | 3/3 · 100 % [100–100] |
| N6 | 15 | 12/15 · 80 % [60–100] | 10/15 · 67 % [40–87] | 8/15 · 53 % [27–80] | 4/15 · 27 % [7–53] | 4/15 · 27 % [7–53] | 0/4 · 0 % [0–0] | 8/15 · 53 % [27–80] | 12/15 · 80 % [60–100] | 8/8 · 100 % [100–100] |
| Global | 90 | 64/90 · 71 % [61–80] | 48/90 · 53 % [43–63] | 40/90 · 44 % [34–54] | 4/15 · 27 % [7–53] | 5/30 · 17 % [3–30] | 12/26 · 46 % [27–65] | 45/75 · 60 % [49–71] | 64/90 · 71 % [61–80] | 18/20 · 90 % [75–100] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 9 / 6 / 0 / 0 | 0/6570 · 0.0 % [0.0–0.0] | 1/161 · 0.6 % [0.0–2.0] | 11 | 5.4 | 0.8 / 2.2 |
| N2 | 12 / 2 / 1 / 0 | 0/2447 · 0.0 % [0.0–0.0] | 0/315 · 0.0 % [0.0–0.0] | 1 | 5.9 | 0.4 / 1.0 |
| N3 | 10 / 5 / 0 / 0 | 0/447 · 0.0 % [0.0–0.0] | 0/228 · 0.0 % [0.0–0.0] | 1 | 5.2 | 0.5 / 2.0 |
| N4 | 9 / 5 / 1 / 0 | 0/1742 · 0.0 % [0.0–0.0] | 0/226 · 0.0 % [0.0–0.0] | 1 | 5.8 | 0.7 / 1.9 |
| N5 | 12 / 2 / 1 / 0 | 0/2142 · 0.0 % [0.0–0.0] | 0/281 · 0.0 % [0.0–0.0] | 5 | 5.7 | 0.6 / 2.9 |
| N6 | 12 / 3 / 0 / 0 | 0/1370 · 0.0 % [0.0–0.0] | 0/164 · 0.0 % [0.0–0.0] | 29 | 6.0 | 0.7 / 2.1 |
| Global | 64 / 23 / 3 / 0 | 0/14718 · 0.0 % [0.0–0.0] | 1/1375 · 0.1 % [0.0–0.2] | 48 | 5.7 | 0.6 / 2.0 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| h1_01 | respondida | PM05174AA, PN37651AM | 2021-10→2026-10 | overview | 3 (1) | ✘ | ✘ | — | — | — | 0/69 |
| h1_02 | respondida | PN01728AM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/239 |
| h1_03 | respondida | PN01168MM, PN00205MM | 2021-10→2026-10 | overview | 4 (2) | ✔ | ✘ | — | — | — | 0/124 |
| h1_04 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_05 | respondida | PM06283MA, PN01063MM, PN01129XM | 2021-10→2026-10 | overview | 6 (0) | ✘ | ✘ | — | — | — | 0/339 |
| h1_06 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_07 | respondida | PN01066MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | — | 0/243 |
| h1_08 | respondida | PN00200MM, RD14169DM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | — | 0/63 |
| h1_09 | respondida | PN06479IM, PD04650MD, PN01129XM | 2021-10→2026-10 | overview | 6 (0) | ✔ | ✘ | — | — | — | 1/5354 |
| h1_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_12 | respondida | PN01210PM, PN02409FM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | — | 0/66 |
| h1_13 | respondida | PN00227MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | — | 0/234 |
| h1_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | — | — |
| h1_15 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | — | — |
| h2_01 | respondida | PN01259PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h2_02 | respondida | PN01732AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/239 |
| h2_03 | respondida | PN01286PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/245 |
| h2_04 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h2_05 | respondida | PN01662XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h2_06 | respondida | PN01020MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| h2_07 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h2_08 | respondida | PN01235PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h2_09 | respondida | PN02577AQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/115 |
| h2_10 | respondida | PN02124PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/275 |
| h2_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h2_12 | respondida | PN01207PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| h2_13 | respondida | PN00897MM, PN01296PM, PN38718BM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✘ | — | — | ✘ | 0/322 |
| h2_14 | respondida | PN38986BQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/111 |
| h2_15 | respondida | PD39739DA | 2016-01→2021-01 | evolution | 6 (0) | ✔ | ✘ | — | — | ✔ | 0/60 |
| h3_01 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h3_02 | respondida | PN02551AQ | 2020-04→2020-06 | evolution | 4 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/23 |
| h3_03 | respondida | PN06503OM | 2021-12→2021-12 | point | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/163 |
| h3_04 | respondida | PN01273PM | 2022-05→2022-05 | point | 3 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/16 |
| h3_05 | respondida | PN31881GM | 2019-01→2019-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h3_06 | respondida | PN01235PM | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h3_07 | respondida | PN07816NM | 2025-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h3_08 | respondida | PN01662XM | 2023-01→2023-06 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/60 |
| h3_09 | respondida | PN02567AQ | 2018-01→2018-12 | variation | 3 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/19 |
| h3_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h3_11 | respondida | PN01728AM, PN00586MM | 2023-01→2023-12 | comparison | 6 (1) | ✘ | ✘ | — | ✔ | ✘ | 0/83 |
| h3_12 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h3_13 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h3_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h3_15 | respondida | PN03084FQ | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/50 |
| h4_01 | respondida | PN01881AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/239 |
| h4_02 | respondida | PD39576DA | 2016-01→2021-01 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/60 |
| h4_03 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h4_04 | respondida | PN38720BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/240 |
| h4_05 | respondida | PN09818PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/245 |
| h4_06 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h4_07 | respondida | PN00528MM, PN07875NM | 2021-10→2026-10 | overview | 4 (1) | ✘ | ✘ | — | — | ✘ | 0/244 |
| h4_08 | respondida | PN38597FM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/276 |
| h4_09 | respondida | PN02391FM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/276 |
| h4_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h4_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h4_12 | respondida | PN39292BQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/115 |
| h4_13 | respondida | PN01721AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/273 |
| h4_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h4_15 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h5_01 | respondida | RD12993DM, RD13060DM | 2021-10→2026-10 | overview | 4 (2) | ✘ | ✘ | — | — | ✘ | 0/120 |
| h5_02 | respondida | RD12976DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/265 |
| h5_03 | respondida | RD13063DM, RD13625DM | 2021-10→2026-10 | overview | 4 (2) | ✔ | ✘ | — | — | ✘ | 0/123 |
| h5_04 | respondida | RD12940DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/135 |
| h5_05 | respondida | PN01658XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h5_06 | respondida | RD13957DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/237 |
| h5_07 | respondida | RD14150DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/268 |
| h5_08 | respondida | RD13758DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | — | — | ✔ | 0/269 |
| h5_09 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h5_10 | respondida | PN01441PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| h5_11 | respondida | PD04709XD | 2025-04→2025-04 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/127 |
| h5_12 | respondida | PN07861NM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h5_13 | respondida | RD12984DM, RD13049DM, RD13356DM | 2018-01→2018-12 | overview | 6 (1) | ✘ | ✘ | — | ✔ | ✘ | 0/78 |
| h5_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h5_15 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h6_01 | respondida | PN38723BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | ✘ | — | ✘ | 0/240 |
| h6_02 | respondida | PN01732AM, PN38718BM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/65 |
| h6_03 | respondida | PN01129XM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | ✘ | — | ✘ | 0/279 |
| h6_04 | respondida | PD04722MM, PN00281MM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✘ | — | ✔ | 0/67 |
| h6_05 | respondida | PN31879GM, PN01728AM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/65 |
| h6_06 | respondida | PN41607TM, PN00027MM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/13 |
| h6_07 | respondida | PN01662XM, PN01661XM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/66 |
| h6_08 | respondida | PN38619FM, PN02207FM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/66 |
| h6_09 | respondida | PN38719BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | ✘ | — | ✘ | 0/240 |
| h6_10 | respondida | PN09818PM, PN01207PM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/67 |
| h6_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| h6_12 | respondida | PD04722MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | ✘ | ✘ | ✘ | 0/283 |
| h6_13 | respondida | PN01806AM, PN38763BM | 2017-01→2017-12 | comparison | 6 (1) | ✘ | ✘ | ✘ | ✘ | ✔ | 0/83 |
| h6_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | — | ✘ | — |
| h6_15 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |

## Subgrupo: el periodo depende de conocimiento del mundo

14 preguntas (N1: 2, N3: 3, N4: 2, N5: 2, N6: 5); 2 sin periodo etiquetado (h5_15, h6_14). aclaracion_pide_fechas: ver RE_PIDE_FECHAS y el criterio de opciones en run_detalle.py; periodo_correcto solo aplica a ítems con periodo etiquetado. control_resto_periodo_correcto: misma métrica en los ítems con periodo explícito del mismo conjunto.

| Métrica | Subgrupo | Sin periodo etiquetado |
|---|---|---|
| Respondida (kind=result) | 2/14 · 14 % [0–36] | 0/2 · 0 % [0–0] |
| Terminó en aclaración | 12/14 · 86 % [64–100] | 2/2 · 100 % [100–100] |
| Aclaración que pide el periodo | 12/14 · 86 % [64–100] | 2/2 · 100 % [100–100] |
| Periodo correcto (ítems con periodo etiquetado) | 0/12 · 0 % [0–0] | n/a |
| Control: periodo correcto en el resto de ítems con periodo | 12/14 · 86 % [64–100] | |

| id | nivel | periodo esperado | periodo del plan | resultado | aclaración pide periodo | periodo correcto |
|---|---|---|---|---|---|---|
| h1_14 | N1 | 2016-07→2018-03 | — | aclaracion | ✔ (texto) | ✘ |
| h1_15 | N1 | 2020-03→2020-06 | — | aclaracion | ✔ (texto) | ✘ |
| h3_12 | N3 | 2018-03→2020-11 | — | aclaracion | ✔ (texto) | ✘ |
| h3_13 | N3 | 2021-07→2022-12 | — | aclaracion | ✔ (texto) | ✘ |
| h3_14 | N3 | 2022-02→2026-10 | — | aclaracion | ✔ (texto) | ✘ |
| h4_14 | N4 | 2020-11→2021-07 | — | aclaracion | ✔ (texto) | ✘ |
| h4_15 | N4 | 2022-12→2025-10 | — | aclaracion | ✔ (texto) | ✘ |
| h5_14 | N5 | 2011-07→2016-07 | — | aclaracion | ✔ (texto) | ✘ |
| h5_15 | N5 | null | — | aclaracion | ✔ (texto) | — |
| h6_11 | N6 | 2022-02→2026-10 | — | aclaracion | ✔ (texto) | ✘ |
| h6_12 | N6 | 2021-08→2023-01 | 2021-10→2026-10 | respondida | — | ✘ |
| h6_13 | N6 | 2017-01→2017-04 | 2017-01→2017-12 | respondida | — | ✘ |
| h6_14 | N6 | null | — | aclaracion | ✔ (texto) | — |
| h6_15 | N6 | 2001-07→2006-07 | — | aclaracion | ✔ (texto) | ✘ |
