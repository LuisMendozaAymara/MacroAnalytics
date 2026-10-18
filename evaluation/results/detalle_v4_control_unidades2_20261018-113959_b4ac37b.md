# Nivel de detalle — corrida «control_unidades2» (sin_llm)

Archivo: `results/detalle_v4_control_unidades2_20261018-113959_b4ac37b.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `b4ac37b70f0e1580604e5dcf9d9465c47a40e29a`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `b4ac37b70f0e1580604e5dcf9d9465c47a40e29a` (último commit en backend/frontend: `b4ac37b70f0e1580604e5dcf9d9465c47a40e29a`); código de producción modificado: False
- Fecha (UTC): 2026-10-18T11:37:25+00:00 → 2026-10-18T11:39:59+00:00
- Conjunto: `evaluation/data/detalle_v4.jsonl` sha256 `24c0e1e02406d0ee715e9fc8c72505ecb31955c004a915a6536afdc107c933d3` (conjunto de prueba (held-out) v4, borrador para revisión del asesor)
- Modo: sin_llm (is_openai_available=False, is_rag_available=False; clientes OpenAI construidos: 0; llamadas OpenAI reportadas: 0; planes con bandera used_llm: 0 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 15 | 6/15 · 40 % [13–67] | 1/15 · 7 % [0–20] | 1/15 · 7 % [0–20] | n/a | 1/15 · 7 % [0–20] | 1/3 · 33 % [0–100] | n/a | 6/15 · 40 % [13–67] | 4/4 · 100 % [100–100] |
| N2 | 15 | 12/15 · 80 % [60–100] | 8/15 · 53 % [27–80] | 8/15 · 53 % [27–80] | n/a | n/a | n/a | 10/15 · 67 % [40–87] | 12/15 · 80 % [60–100] | 2/2 · 100 % [100–100] |
| N3 | 15 | 10/15 · 67 % [40–87] | 10/15 · 67 % [40–87] | 10/15 · 67 % [40–87] | n/a | n/a | 10/15 · 67 % [40–87] | 9/15 · 60 % [33–87] | 10/15 · 67 % [40–87] | 1/1 · 100 % [100–100] |
| N4 | 15 | 10/15 · 67 % [40–87] | 5/15 · 33 % [13–60] | 5/15 · 33 % [13–60] | n/a | n/a | 0/3 · 0 % [0–0] | 10/15 · 67 % [40–87] | 10/15 · 67 % [40–87] | n/a |
| N5 | 15 | 12/15 · 80 % [60–100] | 9/15 · 60 % [33–87] | 9/15 · 60 % [33–87] | n/a | n/a | 0/4 · 0 % [0–0] | 9/15 · 60 % [33–87] | 12/15 · 80 % [60–100] | 3/3 · 100 % [100–100] |
| N6 | 15 | 12/15 · 80 % [60–100] | 10/15 · 67 % [40–87] | 8/15 · 53 % [27–80] | 3/15 · 20 % [0–40] | 3/15 · 20 % [0–40] | 1/4 · 25 % [0–75] | 9/15 · 60 % [33–87] | 12/15 · 80 % [60–100] | 10/11 · 91 % [73–100] |
| Global | 90 | 62/90 · 69 % [59–78] | 43/90 · 48 % [38–58] | 41/90 · 46 % [36–56] | 3/15 · 20 % [0–40] | 4/30 · 13 % [3–27] | 12/29 · 41 % [24–59] | 47/75 · 63 % [52–73] | 62/90 · 69 % [59–78] | 20/21 · 95 % [86–100] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 6 / 6 / 3 / 0 | 0/1155 · 0.0 % [0.0–0.0] | 0/99 · 0.0 % [0.0–0.0] | 8 | 5.3 | 0.5 / 1.2 |
| N2 | 12 / 2 / 1 / 0 | 0/2298 · 0.0 % [0.0–0.0] | 0/274 · 0.0 % [0.0–0.0] | 8 | 6.0 | 0.2 / 0.5 |
| N3 | 10 / 4 / 0 / 1 | 0/448 · 0.0 % [0.0–0.0] | 0/242 · 0.0 % [0.0–0.0] | 4 | 5.7 | 0.3 / 1.5 |
| N4 | 10 / 5 / 0 / 0 | 0/1938 · 0.0 % [0.0–0.0] | 0/268 · 0.0 % [0.0–0.0] | 0 | 6.0 | 0.3 / 0.9 |
| N5 | 12 / 3 / 0 / 0 | 0/10441 · 0.0 % [0.0–0.0] | 0/277 · 0.0 % [0.0–0.0] | 5 | 5.6 | 0.4 / 0.8 |
| N6 | 12 / 3 / 0 / 0 | 0/1706 · 0.0 % [0.0–0.0] | 0/180 · 0.0 % [0.0–0.0] | 22 | 5.8 | 0.4 / 0.8 |
| Global | 62 / 23 / 4 / 1 | 0/17986 · 0.0 % [0.0–0.0] | 0/1340 · 0.0 % [0.0–0.0] | 47 | 5.8 | 0.3 / 1.2 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| k1_01 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| k1_02 | respondida | PN38781BM, PN09831MM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | — | 0/65 |
| k1_03 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| k1_04 | respondida | PM04860AA | 1950-01→1959-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | — | 0/80 |
| k1_05 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| k1_06 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| k1_07 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| k1_08 | respondida | PN01713AM, PN01716AM, PN38944BM | 2021-10→2026-10 | overview | 6 (1) | ✘ | ✘ | — | — | — | 0/435 |
| k1_09 | respondida | PN01313PM, PN01366PM | 2021-10→2026-10 | overview | 4 (2) | ✘ | ✘ | — | — | — | 0/128 |
| k1_10 | respondida | PN07372NM | 2021-10→2026-10 | evolution | 5 (0) | ✘ | ✘ | — | — | — | 0/179 |
| k1_11 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| k1_12 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| k1_13 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | — | — |
| k1_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | — | — |
| k1_15 | respondida | PN01443PM, PN01446PM, RD13092DM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | — | — | — | 0/367 |
| k2_01 | respondida | PN01651XM, PN01129XM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | — | — | ✘ | 0/66 |
| k2_02 | respondida | PN07839NM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| k2_03 | respondida | PD37967GM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/239 |
| k2_04 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| k2_05 | respondida | PN38915BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/275 |
| k2_06 | respondida | PN02574AQ | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/115 |
| k2_07 | respondida | PN00877MM, PN02238FM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | — | — | ✘ | 0/65 |
| k2_08 | respondida | PN01142MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| k2_09 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| k2_10 | respondida | PD37982GM | 2021-10→2026-10 | variation | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/220 |
| k2_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| k2_12 | respondida | PN08517EM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/243 |
| k2_13 | respondida | PN01207PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| k2_14 | respondida | PN00494MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/240 |
| k2_15 | respondida | PN31885GM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/272 |
| k3_01 | respondida | PN01650XM | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| k3_02 | respondida | PD37967GM | 2025-01→2025-04 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/51 |
| k3_03 | respondida | PN39524FM | 2020-01→2020-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/90 |
| k3_04 | error | PN39318BQ | 2023-12→2023-12 | point | 0 (0) | ✔ | ✔ | — | ✔ | ✔ | — |
| k3_05 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k3_06 | respondida | RD13067DM | 2024-07→2024-09 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/45 |
| k3_07 | respondida | PN38919BM | 2022-01→2022-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| k3_08 | respondida | PD37982GM | 2019-01→2019-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/89 |
| k3_09 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k3_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k3_11 | respondida | PD38038MM | 2020-12→2020-12 | point | 3 (0) | ✔ | ✔ | — | ✘ | ✘ | 0/16 |
| k3_12 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k3_13 | respondida | PN01664XM | 2022-01→2022-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| k3_14 | respondida | PN01444PM, PN38690FM | 2015-01→2020-12 | comparison | 6 (4) | ✔ | ✔ | — | ✔ | ✘ | 0/78 |
| k3_15 | respondida | PN31883GM | 2025-01→2025-06 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/60 |
| k4_01 | respondida | PN02327FM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| k4_02 | respondida | PD39654DA | 2016-01→2021-01 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/60 |
| k4_03 | respondida | PN38748BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/240 |
| k4_04 | respondida | PN39211BQ | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/108 |
| k4_05 | respondida | PN02237FM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/276 |
| k4_06 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| k4_07 | respondida | PN41663EM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/183 |
| k4_08 | respondida | PN09433SM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/271 |
| k4_09 | respondida | PN01199MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/275 |
| k4_10 | respondida | PD38037MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/271 |
| k4_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| k4_12 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k4_13 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k4_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k4_15 | respondida | PN07866NM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| k5_01 | respondida | PN01649XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| k5_02 | respondida | RD12953DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/232 |
| k5_03 | respondida | RD12994DM, RD13062DM | 2021-10→2026-10 | overview | 4 (2) | ✘ | ✘ | — | — | ✘ | 0/123 |
| k5_04 | respondida | RD13066DM, RD13634DM | 2021-10→2026-10 | overview | 4 (2) | ✘ | ✘ | — | — | ✘ | 0/123 |
| k5_05 | respondida | RD13050DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/234 |
| k5_06 | respondida | PN42766EM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/167 |
| k5_07 | respondida | PD38073DD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/3702 |
| k5_08 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k5_09 | respondida | PN01131XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| k5_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| k5_11 | respondida | PN01153MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| k5_12 | respondida | PM06002FA | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/50 |
| k5_13 | respondida | PD04637PD | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/4942 |
| k5_14 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| k5_15 | respondida | RD12924DM, RD12979DM, RD13044DM | 2021-10→2026-10 | overview | 5 (1) | ✘ | ✘ | — | ✘ | ✘ | 0/344 |
| k6_01 | respondida | PN38779BM, PN01650XM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✘ | ✘ | — | ✔ | 0/65 |
| k6_02 | respondida | PN03372FQ, PN01063MM | 2021-10→2026-10 | comparison | 6 (1) | ✘ | ✘ | ✘ | — | ✔ | 0/83 |
| k6_03 | respondida | PN07839NM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | ✘ | — | ✘ | 0/279 |
| k6_04 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | — | ✘ | — |
| k6_05 | respondida | PN38915BM, PN38718BM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✘ | — | ✔ | 0/65 |
| k6_06 | respondida | PN08539EM, PN42629EM, PN00200MM | 2021-10→2026-10 | overview | 4 (0) | ✘ | ✘ | ✘ | — | ✘ | 0/173 |
| k6_07 | respondida | PN01058MM, PN03371FQ | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✘ | ✘ | — | ✔ | 0/215 |
| k6_08 | respondida | PD39738DA, PN07819NM | 2005-01→2020-12 | comparison | 6 (1) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/81 |
| k6_09 | respondida | PD37982GM, PN38783BM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✘ | — | ✔ | 0/64 |
| k6_10 | respondida | PD38038MM, PN00533MM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/64 |
| k6_11 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| k6_12 | respondida | PN01652XM, PM40060BA | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✔ | ✘ | ✘ | ✔ | 0/213 |
| k6_13 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| k6_14 | respondida | PN31883GM, PN01271PM, PN00043MM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | ✔ | — | ✘ | 0/371 |
| k6_15 | respondida | PN01129XM, PN02998FQ | 2021-10→2026-10 | comparison | 6 (1) | ✔ | ✔ | ✘ | — | ✔ | 0/213 |

## Subgrupo: el periodo depende de conocimiento del mundo

15 preguntas (N1: 2, N3: 4, N4: 3, N5: 3, N6: 3); 0 sin periodo etiquetado (—). aclaracion_pide_fechas: ver RE_PIDE_FECHAS y el criterio de opciones en run_detalle.py; periodo_correcto solo aplica a ítems con periodo etiquetado. control_resto_periodo_correcto: misma métrica en los ítems con periodo explícito del mismo conjunto.

| Métrica | Subgrupo | Sin periodo etiquetado |
|---|---|---|
| Respondida (kind=result) | 4/15 · 27 % [7–53] | n/a |
| Terminó en aclaración | 11/15 · 73 % [47–93] | n/a |
| Aclaración que pide el periodo | 10/15 · 67 % [40–87] | n/a |
| Periodo correcto (ítems con periodo etiquetado) | 0/15 · 0 % [0–0] | n/a |
| Control: periodo correcto en el resto de ítems con periodo | 12/14 · 86 % [64–100] | |

| id | nivel | periodo esperado | periodo del plan | resultado | aclaración pide periodo | periodo correcto |
|---|---|---|---|---|---|---|
| k1_13 | N1 | 2006-07→2011-07 | — | aclaracion | ✔ (texto) | ✘ |
| k1_14 | N1 | 1985-07→1990-07 | — | aclaracion | ✔ (texto) | ✘ |
| k3_09 | N3 | 1990-07→2000-11 | — | aclaracion | ✔ (texto) | ✘ |
| k3_10 | N3 | 2000-11→2001-07 | — | aclaracion | ✔ (texto) | ✘ |
| k3_11 | N3 | 2020-03→2020-12 | 2020-12→2020-12 | respondida | — | ✘ |
| k3_12 | N3 | 2020-04→2021-07 | — | aclaracion | ✘ | ✘ |
| k4_12 | N4 | 2006-07→2011-07 | — | aclaracion | ✔ (texto) | ✘ |
| k4_13 | N4 | 2020-04→2026-10 | — | aclaracion | ✔ (texto) | ✘ |
| k4_14 | N4 | 2021-07→2022-12 | — | aclaracion | ✔ (texto) | ✘ |
| k5_13 | N5 | 2020-11→2020-11 | 2021-10→2026-10 | respondida | — | ✘ |
| k5_14 | N5 | 1939-01→1945-12 | — | aclaracion | ✔ (texto) | ✘ |
| k5_15 | N5 | 2006-07→2011-07 | 2021-10→2026-10 | respondida | — | ✘ |
| k6_11 | N6 | 1990-07→2000-11 | — | aclaracion | ✔ (texto) | ✘ |
| k6_12 | N6 | 2008-09→2009-09 | 2021-10→2026-10 | respondida | — | ✘ |
| k6_13 | N6 | 2011-07→2016-07 | — | aclaracion | ✔ (texto) | ✘ |

## Subgrupo: preguntas simples de un solo indicador (sobre-aclaración)

20 preguntas (N2: 5, N3: 5, N4: 5, N5: 5). Preguntas de un solo indicador claro (marca pregunta_simple del conjunto): «aclaracion» mide la sobre-aclaración. Control: los demás ítems N2–N5 del mismo conjunto.

| Métrica | Subgrupo | Control: resto N2–N5 (n=40) |
|---|---|---|
| Respondida (kind=result) | 17/20 · 85 % [70–100] | 27/40 · 68 % [52–82] |
| Terminó en aclaración (sobre-aclaración) | 2/20 · 10 % [0–25] | 12/40 · 30 % [18–45] |
| Acierto de serie | 13/20 · 65 % [45–85] | 19/40 · 48 % [32–62] |
| Acierto de serie principal | 13/20 · 65 % [45–85] | 19/40 · 48 % [32–62] |

## Uso de OpenAI y costo estimado

Costo estimado: **0.0000 USD** (central; cota superior 0.0000 USD). Presupuesto: None; corte por presupuesto: no. Búsqueda web (USD por llamada): {'central': 0.01, 'cota_superior': 0.025}; bloque de 8000 tokens por búsqueda en modelos mini.

| Modelo | llamadas | tokens entrada | tokens salida | búsquedas web | USD central | USD cota sup. |
|---|---|---|---|---|---|---|

## Caché de periodos por entidad

- Modo: aislada — aislada: temporal.cache_get/cache_put reemplazadas por un diccionario en memoria que empieza vacío en cada corrida (no lee la BD ni el archivo, no escribe en ellos)
- Caché del sistema al iniciar (solo lectura): BD {'n_entradas': 27, 'n_vigentes': 27}; archivo no existe; vacía: False; expresiones del conjunto con entrada vigente: 3 de 11 detectadas por las reglas.
- Al terminar: BD {'n_entradas': 27, 'n_vigentes': 27}; archivo no existe.
- Caché aislada (consultas/aciertos/escrituras): {'consultas': 1, 'aciertos': 0, 'escrituras': 0}

| id | expresión | resuelto | desde → hasta | método |
|---|---|---|---|---|
| k1_13 | durante el segundo gobierno de alan garcia | False | None → None | None |
| k1_14 | durante el primer gobierno de alan garcia | False | None → None | None |
| k3_09 | durante la presidencia de alberto fujimori | False | None → None | None |
| k3_10 | durante el gobierno de transicion de valentin paniagua | False | None → None | None |
| k3_11 | desde que se declaro el estado de emergencia por la covid-19 hasta fines de 2020 | False | None → None | None |
| k4_12 | durante el segundo gobierno de alan garcia | False | None → None | None |
| k4_13 | desde que empezo reactiva peru | False | None → None | None |
| k4_14 | durante la presidencia de pedro castillo | False | None → None | None |
| k5_14 | durante la segunda guerra mundial | False | None → None | None |
| k6_11 | durante el gobierno de alberto fujimori | False | None → None | None |
| k6_13 | durante el gobierno de ollanta humala | False | None → None | None |
