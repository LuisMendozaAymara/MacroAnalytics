# Nivel de detalle — corrida «antes_llm» (llm)

Archivo: `results/detalle_v3_antes_llm_20261018-023902_c5f74ce.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `c5f74ce211e2244adfa9cb069de76809ff0bd40e`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `c5f74ce211e2244adfa9cb069de76809ff0bd40e` (último commit en backend/frontend: `cc8c6211f63d7be3b575ebc0fe59b6828ac3f9c8`); código de producción modificado: False
- Fecha (UTC): 2026-10-18T02:06:46+00:00 → 2026-10-18T02:39:01+00:00
- Conjunto: `evaluation/data/detalle_v3.jsonl` sha256 `262daf6aad3a2e7103bcbca407e6c9579ba08d586b687f8d742c203f356eb537` (conjunto de prueba (held-out) v3, borrador para revisión del asesor)
- Modo: llm (is_openai_available=True, is_rag_available=True; clientes OpenAI construidos: 312; llamadas OpenAI reportadas: 134; planes con bandera used_llm: 63 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 15 | 13/15 · 87 % [67–100] | 7/15 · 47 % [20–73] | 3/15 · 20 % [0–40] | n/a | 4/15 · 27 % [7–47] | 1/2 · 50 % [0–100] | n/a | 13/15 · 87 % [67–100] | 11/11 · 100 % [100–100] |
| N2 | 15 | 14/15 · 93 % [80–100] | 12/15 · 80 % [60–100] | 12/15 · 80 % [60–100] | n/a | n/a | n/a | 13/15 · 87 % [67–100] | 14/15 · 93 % [80–100] | 6/7 · 86 % [57–100] |
| N3 | 15 | 15/15 · 100 % [100–100] | 12/15 · 80 % [60–100] | 9/15 · 60 % [33–87] | n/a | n/a | 14/15 · 93 % [80–100] | 13/15 · 87 % [67–100] | 15/15 · 100 % [100–100] | 7/10 · 70 % [40–100] |
| N4 | 15 | 14/15 · 93 % [80–100] | 13/15 · 87 % [67–100] | 10/15 · 67 % [40–87] | n/a | n/a | 2/2 · 100 % [100–100] | 12/15 · 80 % [60–100] | 14/15 · 93 % [80–100] | 5/7 · 71 % [43–100] |
| N5 | 15 | 15/15 · 100 % [100–100] | 10/15 · 67 % [40–87] | 7/15 · 47 % [20–73] | n/a | n/a | 3/3 · 100 % [100–100] | 13/15 · 87 % [67–100] | 15/15 · 100 % [100–100] | 3/3 · 100 % [100–100] |
| N6 | 15 | 15/15 · 100 % [100–100] | 13/15 · 87 % [67–100] | 7/15 · 47 % [20–73] | 7/15 · 47 % [20–73] | 7/15 · 47 % [20–73] | 1/4 · 25 % [0–75] | 4/15 · 27 % [7–53] | 15/15 · 100 % [100–100] | 11/14 · 79 % [57–100] |
| Global | 90 | 86/90 · 96 % [91–99] | 67/90 · 74 % [66–83] | 48/90 · 53 % [43–63] | 7/15 · 47 % [20–73] | 11/30 · 37 % [20–53] | 21/26 · 81 % [65–96] | 55/75 · 73 % [63–83] | 86/90 · 96 % [91–99] | 43/52 · 83 % [71–92] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 13 / 2 / 0 / 0 | 0/2070 · 0.0 % [0.0–0.0] | 0/165 · 0.0 % [0.0–0.0] | 29 | 5.6 | 21.9 / 26.4 |
| N2 | 14 / 1 / 0 / 0 | 0/8312 · 0.0 % [0.0–0.0] | 0/250 · 0.0 % [0.0–0.0] | 20 | 5.9 | 21.4 / 23.9 |
| N3 | 15 / 0 / 0 / 0 | 0/1233 · 0.0 % [0.0–0.0] | 0/295 · 0.0 % [0.0–0.0] | 11 | 5.3 | 20.7 / 23.9 |
| N4 | 14 / 0 / 1 / 0 | 0/1522 · 0.0 % [0.0–0.0] | 0/260 · 0.0 % [0.0–0.0] | 18 | 5.8 | 17.1 / 25.4 |
| N5 | 15 / 0 / 0 / 0 | 0/3036 · 0.0 % [0.0–0.0] | 0/367 · 0.0 % [0.0–0.0] | 5 | 5.9 | 16.4 / 21.5 |
| N6 | 15 / 0 / 0 / 0 | 0/4891 · 0.0 % [0.0–0.0] | 0/207 · 0.0 % [0.0–0.0] | 31 | 5.7 | 19.7 / 23.1 |
| Global | 86 / 3 / 1 / 0 | 0/21064 · 0.0 % [0.0–0.0] | 0/1544 · 0.0 % [0.0–0.0] | 114 | 5.7 | 20.3 / 25.4 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| h1_01 | respondida | PN37674AM, PN37676AM, PD41414AM | 2021-10→2026-10 | evolution | 6 (4) | ✘ | ✘ | — | — | — | 0/64 |
| h1_02 | respondida | PN09831MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/277 |
| h1_03 | respondida | PN01169MM, PN01171MM, PN01170MM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✘ | — | — | — | 0/65 |
| h1_04 | respondida | PN09401SM, PN09404SM, PN09447SM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✘ | — | — | — | 0/52 |
| h1_05 | respondida | PN01129XM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/279 |
| h1_06 | respondida | PN01207PM, PN01260PM, PN00027MM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✘ | — | — | — | 0/328 |
| h1_07 | respondida | PN01076MM, PN01078MM, PN01070MM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✘ | — | — | — | 0/65 |
| h1_08 | respondida | RD14091DM, RD14090DM, RD14144DM | 2021-10→2026-10 | overview | 5 (1) | ✘ | ✘ | — | — | — | 0/359 |
| h1_09 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| h1_11 | respondida | PN39255BQ, PN00844MM | 2021-10→2026-10 | overview | 3 (1) | ✔ | ✔ | — | — | — | 0/87 |
| h1_12 | respondida | PN09488TM, PN02409FM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | — | 0/66 |
| h1_13 | respondida | PN00518MM, PN00215MM, PN00521MM | 2021-10→2026-10 | overview | 6 (1) | ✘ | ✘ | — | — | — | 0/430 |
| h1_14 | respondida | PN01728AM, PN02238FM, PN38684FM | 2016-07→2018-03 | evolution | 6 (1) | ✔ | ✔ | — | ✔ | — | 0/98 |
| h1_15 | respondida | PN01728AM, PN37626AM, PN01770AM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | ✘ | — | 0/65 |
| h2_01 | respondida | PN01259PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h2_02 | respondida | PN01732AM, PN01774AM, PN14204AM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | — | ✔ | 0/65 |
| h2_03 | respondida | PN01286PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/245 |
| h2_04 | respondida | PN31879GM, PN31881GM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | — | ✔ | 0/65 |
| h2_05 | respondida | PN01662XM, PM05578XA | 2021-10→2026-10 | evolution | 6 (1) | ✔ | ✔ | — | — | ✔ | 0/224 |
| h2_06 | respondida | PN06502OM, PN06507TM, PN06510TM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | — | ✔ | 0/66 |
| h2_07 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h2_08 | respondida | PD04647PD, PD04648PD | 2021-10→2026-10 | evolution | 6 (3) | ✔ | ✔ | — | — | ✔ | 0/1218 |
| h2_09 | respondida | PN02577AQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/115 |
| h2_10 | respondida | PN02124PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/275 |
| h2_11 | respondida | PN38072FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/276 |
| h2_12 | respondida | PN01207PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| h2_13 | respondida | PN38718BM, PN38719BM, PN38721BM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | — | ✔ | 0/65 |
| h2_14 | respondida | PN39013BQ, PN38986BQ, PM40010BA | 2021-10→2026-10 | overview | 5 (0) | ✔ | ✔ | — | — | ✘ | 0/113 |
| h2_15 | respondida | PD04719XD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/5277 |
| h3_01 | respondida | PN38714BM, PN38718BM, PN38723BM | 2019-01→2019-12 | overview | 4 (1) | ✔ | ✘ | — | ✔ | ✘ | 0/45 |
| h3_02 | respondida | PN02552AQ, PN02553AQ, PN02554AQ | 2020-04→2020-06 | evolution | 4 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/24 |
| h3_03 | respondida | PN06503OM, PN06504OM | 2021-12→2021-12 | point | 3 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/17 |
| h3_04 | respondida | PM05226PA | 2022-05→2022-05 | point | 3 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/16 |
| h3_05 | respondida | PN31882GM, PN31881GM | 2019-01→2019-12 | evolution | 6 (1) | ✔ | ✔ | — | ✔ | ✔ | 0/69 |
| h3_06 | respondida | PD04647PD, PD04648PD | 2023-01→2023-12 | evolution | 6 (3) | ✔ | ✘ | — | ✔ | ✔ | 0/493 |
| h3_07 | respondida | PN07816NM | 2025-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h3_08 | respondida | PN01662XM, PM05578XA | 2023-01→2023-06 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/61 |
| h3_09 | respondida | PN02567AQ, PN02577AQ, PM04913AA | 2018-01→2018-12 | evolution | 6 (1) | ✔ | ✔ | — | ✔ | ✘ | 0/45 |
| h3_10 | respondida | PD31895MM | 2024-12→2024-12 | point | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/163 |
| h3_11 | respondida | PD38048AM | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| h3_12 | respondida | PN01271PM, PN01273PM, PN01272PM | 2018-03→2020-11 | evolution | 6 (2) | ✔ | ✔ | — | ✔ | ✔ | 0/116 |
| h3_13 | respondida | PN01210PM, PN01205PM, PN01206PM | 2021-07→2022-12 | evolution | 6 (2) | ✔ | ✘ | — | ✔ | ✔ | 0/63 |
| h3_14 | respondida | PM05577XA, PN01661XM | 2021-10→2026-10 | evolution | 6 (1) | ✔ | ✔ | — | ✘ | ✔ | 0/155 |
| h3_15 | respondida | PN02409FM | 2023-01→2023-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| h4_01 | respondida | PN01881AM, PN01882AM, PN01883AM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | — | ✔ | 0/65 |
| h4_02 | respondida | PD39576DA | 2016-01→2021-01 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/60 |
| h4_03 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| h4_04 | respondida | PN38720BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/240 |
| h4_05 | respondida | PN09818PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/245 |
| h4_06 | respondida | PN01301PM, PN01302PM, PN01305PM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | — | ✔ | 0/67 |
| h4_07 | respondida | PN00538MM, PN00551MM, PN00548MM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | — | ✔ | 0/65 |
| h4_08 | respondida | PN38597FM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/276 |
| h4_09 | respondida | PN02391FM, PN02392FM, PN02394FM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | — | — | ✔ | 0/66 |
| h4_10 | respondida | PN39243BQ, PM40265BA | 2021-10→2026-10 | overview | 3 (0) | ✔ | ✘ | — | — | ✘ | 0/55 |
| h4_11 | respondida | PM40285BA, PN39263BQ | 2021-10→2026-10 | comparison | 6 (0) | ✔ | ✘ | — | — | ✘ | 0/83 |
| h4_12 | respondida | PN39292BQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/115 |
| h4_13 | respondida | PN01721AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/273 |
| h4_14 | respondida | PN38719BM | 2020-11→2021-07 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/75 |
| h4_15 | respondida | PN00408MM, PN00462MM, PN00300MM | 2022-12→2025-10 | evolution | 6 (2) | ✔ | ✘ | — | ✔ | ✔ | 0/97 |
| h5_01 | respondida | RD12993DM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/234 |
| h5_02 | respondida | RD12992DM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/232 |
| h5_03 | respondida | RD13063DM, RD13625DM | 2021-10→2026-10 | overview | 4 (2) | ✔ | ✘ | — | — | ✘ | 0/123 |
| h5_04 | respondida | PN01848AM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/235 |
| h5_05 | respondida | PN01658XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| h5_06 | respondida | RD13957DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/237 |
| h5_07 | respondida | RD14150DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/268 |
| h5_08 | respondida | RD13758DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | — | — | ✔ | 0/269 |
| h5_09 | respondida | PN42662EM, PN42672EM | 2021-10→2026-10 | evolution | 6 (2) | ✔ | ✔ | — | — | ✔ | 0/91 |
| h5_10 | respondida | PN01441PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| h5_11 | respondida | PD04709XD | 2025-04→2025-04 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/127 |
| h5_12 | respondida | PN07870NM, PN07871NM, PN07861NM | 2021-10→2026-10 | overview | 6 (1) | ✔ | ✘ | — | — | ✘ | 0/498 |
| h5_13 | respondida | RD12984DM | 2018-01→2018-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| h5_14 | respondida | RD12983DM | 2011-07→2016-07 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/246 |
| h5_15 | respondida | RD12981DM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/234 |
| h6_01 | respondida | PN01252PM, PN38723BM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/67 |
| h6_02 | respondida | PN02551AQ, PN38718BM | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✘ | ✘ | — | ✔ | 0/90 |
| h6_03 | respondida | PN01129XM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | ✘ | — | ✘ | 0/279 |
| h6_04 | respondida | PD04722MM, PD04724MM, PN00281MM | 2021-10→2026-10 | overview | 6 (2) | ✔ | ✔ | ✘ | — | ✘ | 0/261 |
| h6_05 | respondida | PN31879GM, PN01728AM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/65 |
| h6_06 | respondida | PD04659MD, PD04650MD, PN06481IM | 2021-10→2026-10 | evolution | 6 (3) | ✔ | ✔ | ✔ | — | ✘ | 0/229 |
| h6_07 | respondida | PN01689PM, PN01693PM, PN01662XM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✔ | — | ✔ | 0/66 |
| h6_08 | respondida | PN02310FM, PN37894FM, PN37901FM | 2021-10→2026-10 | overview | 6 (2) | ✔ | ✘ | ✘ | — | ✘ | 0/198 |
| h6_09 | respondida | PN02541AQ, PM04915AA, PN38719BM | 2021-10→2026-10 | overview | 4 (0) | ✔ | ✘ | ✔ | — | ✘ | 0/133 |
| h6_10 | respondida | PN09821PM, PN09818PM, PN01207PM | 2021-10→2026-10 | overview | 6 (1) | ✔ | ✔ | ✔ | — | ✘ | 0/500 |
| h6_11 | respondida | PN01660XM, PN01309PM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | ✘ | ✘ | ✘ | 0/66 |
| h6_12 | respondida | PD04722MM, PN00496MM, PN00522MM | 2021-10→2026-10 | evolution | 6 (4) | ✔ | ✔ | ✔ | ✘ | ✘ | 0/67 |
| h6_13 | respondida | PN01855AM, PN01846AM, PN01857AM | 2017-01→2017-12 | overview | 6 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | 0/139 |
| h6_14 | respondida | PN01234PM, PD04709XD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✘ | ✘ | — | ✘ | 0/2806 |
| h6_15 | respondida | PN38714BM, PN01728AM | 2001-07→2006-07 | overview | 4 (2) | ✔ | ✔ | ✔ | ✔ | ✘ | 0/132 |

## Subgrupo: el periodo depende de conocimiento del mundo

14 preguntas (N1: 2, N3: 3, N4: 2, N5: 2, N6: 5); 2 sin periodo etiquetado (h5_15, h6_14). aclaracion_pide_fechas: ver RE_PIDE_FECHAS y el criterio de opciones en run_detalle.py; periodo_correcto solo aplica a ítems con periodo etiquetado. control_resto_periodo_correcto: misma métrica en los ítems con periodo explícito del mismo conjunto.

| Métrica | Subgrupo | Sin periodo etiquetado |
|---|---|---|
| Respondida (kind=result) | 14/14 · 100 % [100–100] | 2/2 · 100 % [100–100] |
| Terminó en aclaración | 0/14 · 0 % [0–0] | 0/2 · 0 % [0–0] |
| Aclaración que pide el periodo | 0/14 · 0 % [0–0] | 0/2 · 0 % [0–0] |
| Periodo correcto (ítems con periodo etiquetado) | 7/12 · 58 % [33–83] | n/a |
| Control: periodo correcto en el resto de ítems con periodo | 14/14 · 100 % [100–100] | |

| id | nivel | periodo esperado | periodo del plan | resultado | aclaración pide periodo | periodo correcto |
|---|---|---|---|---|---|---|
| h1_14 | N1 | 2016-07→2018-03 | 2016-07→2018-03 | respondida | — | ✔ |
| h1_15 | N1 | 2020-03→2020-06 | 2021-10→2026-10 | respondida | — | ✘ |
| h3_12 | N3 | 2018-03→2020-11 | 2018-03→2020-11 | respondida | — | ✔ |
| h3_13 | N3 | 2021-07→2022-12 | 2021-07→2022-12 | respondida | — | ✔ |
| h3_14 | N3 | 2022-02→2026-10 | 2021-10→2026-10 | respondida | — | ✘ |
| h4_14 | N4 | 2020-11→2021-07 | 2020-11→2021-07 | respondida | — | ✔ |
| h4_15 | N4 | 2022-12→2025-10 | 2022-12→2025-10 | respondida | — | ✔ |
| h5_14 | N5 | 2011-07→2016-07 | 2011-07→2016-07 | respondida | — | ✔ |
| h5_15 | N5 | null | 2021-10→2026-10 | respondida | — | — |
| h6_11 | N6 | 2022-02→2026-10 | 2021-10→2026-10 | respondida | — | ✘ |
| h6_12 | N6 | 2021-08→2023-01 | 2021-10→2026-10 | respondida | — | ✘ |
| h6_13 | N6 | 2017-01→2017-04 | 2017-01→2017-12 | respondida | — | ✘ |
| h6_14 | N6 | null | 2021-10→2026-10 | respondida | — | — |
| h6_15 | N6 | 2001-07→2006-07 | 2001-07→2006-07 | respondida | — | ✔ |
