# Nivel de detalle — corrida «despues_llm» (llm)

Archivo: `results/detalle_v3_despues_llm_20261018-040901_bdca07f.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `bdca07fb350c6cf8d28056dd1ef9280a279e6a28`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `bdca07fb350c6cf8d28056dd1ef9280a279e6a28` (último commit en backend/frontend: `0657d03e2a0b37b8c7f3c851410747b0bb5f88e6`); código de producción modificado: False
- Fecha (UTC): 2026-10-18T03:36:28+00:00 → 2026-10-18T04:09:00+00:00
- Conjunto: `evaluation/data/detalle_v3.jsonl` sha256 `262daf6aad3a2e7103bcbca407e6c9579ba08d586b687f8d742c203f356eb537` (conjunto de prueba (held-out) v3, borrador para revisión del asesor)
- Modo: llm (is_openai_available=True, is_rag_available=True; clientes OpenAI construidos: 410; llamadas OpenAI reportadas: 206; planes con bandera used_llm: 75 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 15 | 12/15 · 80 % [60–100] | 8/15 · 53 % [27–80] | 5/15 · 33 % [13–60] | n/a | 3/15 · 20 % [0–40] | 2/2 · 100 % [100–100] | n/a | 12/15 · 80 % [60–100] | 7/10 · 70 % [40–100] |
| N2 | 15 | 13/15 · 87 % [67–100] | 9/15 · 60 % [33–80] | 8/15 · 53 % [27–80] | n/a | n/a | n/a | 13/15 · 87 % [67–100] | 13/15 · 87 % [67–100] | n/a |
| N3 | 15 | 12/15 · 80 % [60–100] | 11/15 · 73 % [47–93] | 11/15 · 73 % [47–93] | n/a | n/a | 11/15 · 73 % [53–93] | 10/15 · 67 % [40–87] | 12/15 · 80 % [60–100] | n/a |
| N4 | 15 | 13/15 · 87 % [67–100] | 10/15 · 67 % [40–87] | 9/15 · 60 % [33–87] | n/a | n/a | 1/2 · 50 % [0–100] | 12/15 · 80 % [60–100] | 13/15 · 87 % [67–100] | 1/1 · 100 % [100–100] |
| N5 | 15 | 13/15 · 87 % [67–100] | 12/15 · 80 % [60–100] | 11/15 · 73 % [53–93] | n/a | n/a | 3/3 · 100 % [100–100] | 13/15 · 87 % [67–100] | 13/15 · 87 % [67–100] | n/a |
| N6 | 15 | 15/15 · 100 % [100–100] | 14/15 · 93 % [80–100] | 10/15 · 67 % [40–87] | 7/15 · 47 % [20–73] | 7/15 · 47 % [20–73] | 2/4 · 50 % [0–100] | 9/15 · 60 % [33–87] | 15/15 · 100 % [100–100] | 13/14 · 93 % [79–100] |
| Global | 90 | 78/90 · 87 % [79–93] | 64/90 · 71 % [61–80] | 54/90 · 60 % [50–70] | 7/15 · 47 % [20–73] | 10/30 · 33 % [17–50] | 19/26 · 73 % [54–88] | 57/75 · 76 % [65–85] | 78/90 · 87 % [79–93] | 21/25 · 84 % [68–96] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 12 / 3 / 0 / 0 | 0/5114 · 0.0 % [0.0–0.0] | 0/202 · 0.0 % [0.0–0.0] | 9 | 4.9 | 21.3 / 28.1 |
| N2 | 13 / 1 / 1 / 0 | 0/2772 · 0.0 % [0.0–0.0] | 0/349 · 0.0 % [0.0–0.0] | 0 | 6.0 | 20.5 / 22.7 |
| N3 | 12 / 3 / 0 / 0 | 0/750 · 0.0 % [0.0–0.0] | 0/271 · 0.0 % [0.0–0.0] | 0 | 5.2 | 20.5 / 27.7 |
| N4 | 13 / 2 / 0 / 0 | 0/2604 · 0.0 % [0.0–0.0] | 0/332 · 0.0 % [0.0–0.0] | 2 | 5.9 | 19.6 / 27.9 |
| N5 | 13 / 1 / 1 / 0 | 0/2478 · 0.0 % [0.0–0.0] | 0/353 · 0.0 % [0.0–0.0] | 0 | 6.0 | 18.3 / 25.6 |
| N6 | 15 / 0 / 0 / 0 | 0/4314 · 0.0 % [0.0–0.0] | 0/138 · 0.0 % [0.0–0.0] | 38 | 5.2 | 23.0 / 27.6 |
| Global | 78 / 10 / 2 / 0 | 0/18032 · 0.0 % [0.0–0.0] | 0/1645 · 0.0 % [0.0–0.0] | 49 | 5.6 | 20.5 / 27.8 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| h1_01 | respondida | PN01720AM, PN02028AM, PN38714BM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | — | — | — | 0/363 |
| h1_02 | respondida | PN02541AQ, PM05978FA, PN38072FM | 2021-10→2026-10 | overview | 4 (0) | ✘ | ✘ | — | — | — | 0/178 |
| h1_03 | respondida | PN01169MM, PN00207MM, PN01174MM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✘ | — | — | — | 0/364 |
| h1_04 | respondida | PN09434SM, PN08521EM, PN39940SM | 2021-10→2026-10 | overview | 5 (2) | ✔ | ✘ | — | — | — | 0/175 |
| h1_05 | respondida | PN01129XM, PD31895MM | 2021-10→2026-10 | overview | 4 (2) | ✔ | ✘ | — | — | — | 0/132 |
| h1_06 | respondida | PN01063MM, PN01178MM, PD41940PQ | 2021-10→2026-10 | overview | 6 (1) | ✘ | ✘ | — | — | — | 0/401 |
| h1_07 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_08 | respondida | RD14011DM, PN38617FM, RD14169DM | 2021-10→2026-10 | overview | 5 (1) | ✘ | ✘ | — | — | — | 0/360 |
| h1_09 | respondida | PD38580XD, PM40182BA, PM40229BA | 2021-10→2026-10 | overview | 6 (0) | ✘ | ✘ | — | — | — | 0/2847 |
| h1_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_11 | respondida | PN39255BQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | — | 0/108 |
| h1_12 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_13 | respondida | PN00223MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | — | 0/231 |
| h1_14 | respondida | PN01728AM, PN01273PM, PN38063GM | 2016-07→2018-03 | overview | 4 (0) | ✔ | ✔ | — | ✔ | — | 0/139 |
| h1_15 | respondida | PN01728AM, PN38063GM | 2020-03→2020-06 | overview | 3 (1) | ✔ | ✔ | — | ✔ | — | 0/18 |
| h2_01 | respondida | PN01259PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h2_02 | respondida | PN01732AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/239 |
| h2_03 | respondida | PN01286PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/245 |
| h2_04 | respondida | PN31879GM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/272 |
| h2_05 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h2_06 | respondida | PN06507TM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h2_07 | respondida | PD04724MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/283 |
| h2_08 | respondida | PN01235PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h2_09 | respondida | PN02577AQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/115 |
| h2_10 | respondida | PN02124PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/275 |
| h2_11 | respondida | PN38072FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/276 |
| h2_12 | respondida | PN01207PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| h2_13 | respondida | PN38719BM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/240 |
| h2_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h2_15 | respondida | PD39739DA | 2016-01→2021-01 | evolution | 6 (0) | ✔ | ✘ | — | — | ✔ | 0/60 |
| h3_01 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h3_02 | respondida | PN02551AQ | 2020-04→2020-06 | variation | 3 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/7 |
| h3_03 | respondida | PN06504OM | 2021-12→2021-12 | point | 3 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/16 |
| h3_04 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h3_05 | respondida | PN31881GM | 2019-01→2019-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h3_06 | respondida | PN01235PM | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h3_07 | respondida | PN07816NM | 2025-10→2026-10 | variation | 6 (0) | ✔ | ✔ | — | ✔ | ✘ | 0/84 |
| h3_08 | respondida | PN01662XM | 2023-01→2023-06 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/60 |
| h3_09 | respondida | PN02567AQ | 2018-01→2018-12 | variation | 3 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/19 |
| h3_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| h3_11 | respondida | PD38048AM | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h3_12 | respondida | PN01271PM | 2018-03→2020-11 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/173 |
| h3_13 | respondida | PN01207PM | 2021-07→2022-07 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/91 |
| h3_14 | respondida | PN01661XM | 2022-02→2026-10 | variation | 6 (0) | ✔ | ✔ | — | ✔ | ✘ | 0/260 |
| h3_15 | respondida | PN03084FQ | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/50 |
| h4_01 | respondida | PN01881AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/239 |
| h4_02 | respondida | PN38072FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/276 |
| h4_03 | respondida | PN38844BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | — | — | ✔ | 0/240 |
| h4_04 | respondida | PN38720BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/240 |
| h4_05 | respondida | PN09818PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/245 |
| h4_06 | respondida | PN01301PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/281 |
| h4_07 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h4_08 | respondida | PN38597FM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/276 |
| h4_09 | respondida | PN02391FM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/276 |
| h4_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h4_11 | respondida | PN07782EM, PN02403FM, PN01190MM | 2021-10→2026-10 | overview | 5 (2) | ✘ | ✘ | — | — | ✘ | 0/187 |
| h4_12 | respondida | PN39292BQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/115 |
| h4_13 | respondida | PN01721AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/273 |
| h4_14 | respondida | PN38719BM | 2020-11→2021-07 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/75 |
| h4_15 | respondida | PN00300MM | 2022-07→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | ✘ | ✔ | 0/213 |
| h5_01 | respondida | RD13041DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/234 |
| h5_02 | respondida | RD12976DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/265 |
| h5_03 | respondida | RD13625DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/237 |
| h5_04 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h5_05 | respondida | PN01658XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h5_06 | respondida | RD13957DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/237 |
| h5_07 | respondida | RD14150DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/268 |
| h5_08 | respondida | RD13758DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | — | — | ✔ | 0/269 |
| h5_09 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h5_10 | respondida | PN01441PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| h5_11 | respondida | PD04709XD | 2025-04→2025-04 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/127 |
| h5_12 | respondida | PN07870NM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| h5_13 | respondida | RD13358DM | 2018-01→2018-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h5_14 | respondida | RD12983DM | 2011-07→2016-07 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/246 |
| h5_15 | respondida | RD13831DM | 2026-02→2026-07 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/60 |
| h6_01 | respondida | PN01252PM, PN38723BM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/67 |
| h6_02 | respondida | PN01732AM, PN38718BM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/65 |
| h6_03 | respondida | PD31896MM, PD04719XD | 2021-10→2026-10 | comparison | 6 (0) | ✔ | ✔ | ✔ | — | ✔ | 0/2876 |
| h6_04 | respondida | PD04722MM, PD04724MM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✘ | — | ✔ | 0/67 |
| h6_05 | respondida | PN31879GM, PN01728AM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/65 |
| h6_06 | respondida | PD04661MD, PD04650MD | 2021-10→2026-10 | comparison | 5 (1) | ✔ | ✘ | ✘ | — | ✔ | 0/17 |
| h6_07 | respondida | PN01662XM, PN01661XM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/66 |
| h6_08 | respondida | PN38619FM, PN02409FM | 2021-10→2026-10 | overview | 4 (2) | ✔ | ✘ | ✘ | — | ✘ | 0/126 |
| h6_09 | respondida | PN00541MM, PN38719BM | 2021-10→2026-10 | overview | 4 (2) | ✔ | ✘ | ✘ | — | ✘ | 0/127 |
| h6_10 | respondida | PN09818PM, PN01207PM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/67 |
| h6_11 | respondida | PN01660XM, PN01271PM | 2022-02→2026-10 | overview | 4 (2) | ✔ | ✔ | ✔ | ✔ | ✘ | 0/119 |
| h6_12 | respondida | PD04722MM, PN00540MM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✘ | ✘ | ✔ | 0/67 |
| h6_13 | respondida | PN01806AM, PN01846AM | 2017-01→2017-12 | overview | 3 (1) | ✘ | ✘ | ✘ | ✘ | ✘ | 0/32 |
| h6_14 | respondida | PD04709XD | 2026-02→2026-07 | evolution | 6 (0) | ✔ | ✔ | ✘ | — | ✘ | 0/559 |
| h6_15 | respondida | PN38714BM, PN01728AM | 2001-07→2006-07 | overview | 4 (2) | ✔ | ✔ | ✔ | ✔ | ✘ | 0/132 |

## Subgrupo: el periodo depende de conocimiento del mundo

14 preguntas (N1: 2, N3: 3, N4: 2, N5: 2, N6: 5); 2 sin periodo etiquetado (h5_15, h6_14). aclaracion_pide_fechas: ver RE_PIDE_FECHAS y el criterio de opciones en run_detalle.py; periodo_correcto solo aplica a ítems con periodo etiquetado. control_resto_periodo_correcto: misma métrica en los ítems con periodo explícito del mismo conjunto.

| Métrica | Subgrupo | Sin periodo etiquetado |
|---|---|---|
| Respondida (kind=result) | 14/14 · 100 % [100–100] | 2/2 · 100 % [100–100] |
| Terminó en aclaración | 0/14 · 0 % [0–0] | 0/2 · 0 % [0–0] |
| Aclaración que pide el periodo | 0/14 · 0 % [0–0] | 0/2 · 0 % [0–0] |
| Periodo correcto (ítems con periodo etiquetado) | 8/12 · 67 % [42–92] | n/a |
| Control: periodo correcto en el resto de ítems con periodo | 11/14 · 79 % [57–100] | |

| id | nivel | periodo esperado | periodo del plan | resultado | aclaración pide periodo | periodo correcto |
|---|---|---|---|---|---|---|
| h1_14 | N1 | 2016-07→2018-03 | 2016-07→2018-03 | respondida | — | ✔ |
| h1_15 | N1 | 2020-03→2020-06 | 2020-03→2020-06 | respondida | — | ✔ |
| h3_12 | N3 | 2018-03→2020-11 | 2018-03→2020-11 | respondida | — | ✔ |
| h3_13 | N3 | 2021-07→2022-12 | 2021-07→2022-07 | respondida | — | ✘ |
| h3_14 | N3 | 2022-02→2026-10 | 2022-02→2026-10 | respondida | — | ✔ |
| h4_14 | N4 | 2020-11→2021-07 | 2020-11→2021-07 | respondida | — | ✔ |
| h4_15 | N4 | 2022-12→2025-10 | 2022-07→2026-10 | respondida | — | ✘ |
| h5_14 | N5 | 2011-07→2016-07 | 2011-07→2016-07 | respondida | — | ✔ |
| h5_15 | N5 | null | 2026-02→2026-07 | respondida | — | — |
| h6_11 | N6 | 2022-02→2026-10 | 2022-02→2026-10 | respondida | — | ✔ |
| h6_12 | N6 | 2021-08→2023-01 | 2021-10→2026-10 | respondida | — | ✘ |
| h6_13 | N6 | 2017-01→2017-04 | 2017-01→2017-12 | respondida | — | ✘ |
| h6_14 | N6 | null | 2026-02→2026-07 | respondida | — | — |
| h6_15 | N6 | 2001-07→2006-07 | 2001-07→2006-07 | respondida | — | ✔ |
