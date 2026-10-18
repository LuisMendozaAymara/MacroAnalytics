# Nivel de detalle — corrida «despues» (sin_llm)

Archivo: `results/detalle_v1_despues_reverificado_20261018-002839_e32dda0.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `e32dda0e5847318142ee067fc5ec69397c981304`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».
- REVERIFICADO sin volver a ejecutar el sistema: respuestas de `detalle_v1_despues_20261018-001840_eb051b5_crudo.json.gz` (corrida original `detalle_v1_despues_20261018-001840_eb051b5.json`), verdad de la caché `detalle_bcrp_crudo_20261018`; control instrumento 1 = original en 44/44 preguntas; descargas nuevas a la API: 0.

- Commit medido: `eb051b5c88fe07f6445b2814325d7f1aeec839b1` (último commit en backend/frontend: `eb051b5c88fe07f6445b2814325d7f1aeec839b1`); código de producción modificado: False
- Fecha (UTC): 2026-10-18T00:15:32+00:00 → 2026-10-18T00:18:40+00:00
- Conjunto: `evaluation/data/detalle_v1.jsonl` sha256 `f3229d0710860d131ce48d8b8e5cdc91a5058bd0a856d02101f9c30d85d391ba` (borrador para revisión del asesor)
- Modo: sin_llm (is_openai_available=False, is_rag_available=False; clientes OpenAI construidos: 0; llamadas OpenAI reportadas: 0; planes con bandera used_llm: 1 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 10 | 3/10 · 30 % [0–60] | 3/10 · 30 % [0–60] | 2/10 · 20 % [0–50] | n/a | 2/9 · 22 % [0–56] | n/a | 2/3 · 67 % [0–100] | 3/10 · 30 % [0–60] | 1/3 · 33 % [0–100] |
| N2 | 10 | 10/10 · 100 % [100–100] | 9/10 · 90 % [70–100] | 9/10 · 90 % [70–100] | n/a | n/a | n/a | 10/10 · 100 % [100–100] | 10/10 · 100 % [100–100] | n/a |
| N3 | 10 | 6/10 · 60 % [30–90] | 5/10 · 50 % [20–80] | 5/10 · 50 % [20–80] | n/a | n/a | 4/10 · 40 % [10–70] | 6/10 · 60 % [30–90] | 6/10 · 60 % [30–90] | n/a |
| N4 | 10 | 8/10 · 80 % [50–100] | 5/10 · 50 % [20–80] | 5/10 · 50 % [20–80] | n/a | n/a | 2/2 · 100 % [100–100] | 8/10 · 80 % [50–100] | 8/10 · 80 % [50–100] | n/a |
| N5 | 10 | 10/10 · 100 % [100–100] | 7/10 · 70 % [40–100] | 7/10 · 70 % [40–100] | n/a | n/a | 3/3 · 100 % [100–100] | 10/10 · 100 % [100–100] | 10/10 · 100 % [100–100] | n/a |
| N6 | 10 | 7/10 · 70 % [40–100] | 6/10 · 60 % [30–90] | 6/10 · 60 % [30–90] | 5/10 · 50 % [20–80] | 5/10 · 50 % [20–80] | 3/3 · 100 % [100–100] | 7/10 · 70 % [40–100] | 7/10 · 70 % [40–100] | 7/7 · 100 % [100–100] |
| Global | 60 | 44/60 · 73 % [62–83] | 35/60 · 58 % [47–70] | 34/60 · 57 % [45–68] | 5/10 · 50 % [20–80] | 7/19 · 37 % [16–58] | 12/18 · 67 % [44–89] | 43/53 · 81 % [70–91] | 44/60 · 73 % [62–83] | 8/10 · 80 % [50–100] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 3 / 5 / 2 / 0 | 0/1765 · 0.0 % [0.0–0.0] | 0/66 · 0.0 % [0.0–0.0] | 1 | 6.0 | 0.3 / 1.1 |
| N2 | 10 / 0 / 0 / 0 | 0/2331 · 0.0 % [0.0–0.0] | 0/268 · 0.0 % [0.0–0.0] | 0 | 6.0 | 0.5 / 0.7 |
| N3 | 6 / 3 / 0 / 1 | 0/442 · 0.0 % [0.0–0.0] | 0/142 · 0.0 % [0.0–0.0] | 0 | 5.3 | 0.6 / 0.9 |
| N4 | 8 / 2 / 0 / 0 | 0/1550 · 0.0 % [0.0–0.0] | 0/216 · 0.0 % [0.0–0.0] | 0 | 6.0 | 0.7 / 0.8 |
| N5 | 10 / 0 / 0 / 0 | 0/1691 · 0.0 % [0.0–0.0] | 0/264 · 0.0 % [0.0–0.0] | 0 | 5.8 | 0.6 / 0.8 |
| N6 | 7 / 3 / 0 / 0 | 0/671 · 0.0 % [0.0–0.0] | 0/56 · 0.0 % [0.0–0.0] | 23 | 5.9 | 0.7 / 1.1 |
| Global | 44 / 13 / 2 / 1 | 0/8450 · 0.0 % [0.0–0.0] | 0/1012 · 0.0 % [0.0–0.0] | 24 | 5.8 | 0.6 / 1.0 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| d1_01 | respondida | PN01273PM, PN01728AM, PN01207PM | 2021-10→2026-10 | overview | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/679 |
| d1_02 | respondida | PN01273PM, PN01728AM, PN01207PM | 2021-10→2026-10 | overview | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/679 |
| d1_03 | respondida | PN38781BM, PN38944BM, PN01872AM | 2021-10→2026-10 | overview | 6 (1) | ✔ | ✘ | — | — | — | 0/473 |
| d1_04 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| d1_05 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| d1_06 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| d1_07 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| d1_08 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| d1_09 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| d1_10 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| d2_01 | respondida | PN01271PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/245 |
| d2_02 | respondida | PN01207PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| d2_03 | respondida | PD04722MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/283 |
| d2_04 | respondida | PN00027MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| d2_05 | respondida | PN01728AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/239 |
| d2_06 | respondida | PN38063GM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/272 |
| d2_07 | respondida | PN38714BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/240 |
| d2_08 | respondida | PN01652XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| d2_09 | respondida | PN00552MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/240 |
| d2_10 | respondida | PN01129XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| d3_01 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| d3_02 | respondida | PN01207PM | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| d3_03 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| d3_04 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | ✘ | ✘ | — |
| d3_05 | respondida | PN00027MM | 2025-06→2025-06 | evolution | 4 (0) | ✔ | ✔ | — | ✔ | ✘ | 0/23 |
| d3_06 | respondida | PN01207PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/279 |
| d3_07 | respondida | PN01652XM | 2022-01→2022-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| d3_08 | respondida | PN38063GM | 2025-06→2025-06 | evolution | 4 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/23 |
| d3_09 | respondida | PN00554MM | 2023-01→2023-12 | variation | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/85 |
| d3_10 | error | CD12057DA | 2024-01→2024-12 | evolution | 0 (0) | ✘ | ✘ | — | ✘ | ✔ | — |
| d4_01 | respondida | PN01278PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/281 |
| d4_02 | respondida | PN01276PM | 2025-01→2025-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/89 |
| d4_03 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| d4_04 | respondida | PN00552MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/240 |
| d4_05 | respondida | PN01724AM | 2024-01→2024-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/89 |
| d4_06 | respondida | PN38759BM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/240 |
| d4_07 | respondida | PN07807NM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| d4_08 | respondida | PN38924BM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/277 |
| d4_09 | respondida | PN02028AM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/271 |
| d4_10 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| d5_01 | respondida | RD12988DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/234 |
| d5_02 | respondida | RD13649DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/237 |
| d5_03 | respondida | PN01657XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| d5_04 | respondida | PD04637PD | 2025-03→2025-03 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/123 |
| d5_05 | respondida | RD12981DM | 2024-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| d5_06 | respondida | RD13583DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/234 |
| d5_07 | respondida | RD12924DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/220 |
| d5_08 | respondida | PN01654XM | 2025-09→2025-09 | evolution | 4 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/23 |
| d5_09 | respondida | PN01652XM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| d5_10 | respondida | PN38065GM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/275 |
| d6_01 | respondida | RD12951DM, PN01254PM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | ✘ | — | ✔ | 0/63 |
| d6_02 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | — | ✘ | — |
| d6_03 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | — | ✘ | — |
| d6_04 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | — | ✘ | — |
| d6_05 | respondida | PN01278PM, PN01271PM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/67 |
| d6_06 | respondida | PN38924BM, PN00027MM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/66 |
| d6_07 | respondida | PN00552MM, PN00528MM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✘ | — | ✔ | 0/21 |
| d6_08 | respondida | PN01654XM, PN01652XM | 2020-01→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/87 |
| d6_09 | respondida | PN38714BM, PN38718BM | 2024-01→2024-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/51 |
| d6_10 | respondida | PN01728AM, PN01271PM, PD04722MM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/372 |
