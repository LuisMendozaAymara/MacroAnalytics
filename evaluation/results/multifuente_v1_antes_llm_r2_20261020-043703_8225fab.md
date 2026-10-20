# Nivel de detalle — corrida «antes_llm_r2» (llm)

Archivo: `results/multifuente_v1_antes_llm_r2_20261020-043703_8225fab.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `8225fab13109f331985e13662b35e8c499c60dae`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `8225fab13109f331985e13662b35e8c499c60dae` (último commit en backend/frontend: `5cde30a9ff6c29793ebd112b9e25b0b9989be19f`); código de producción modificado: False
- Fecha (UTC): 2026-10-20T04:26:28+00:00 → 2026-10-20T04:37:03+00:00
- Conjunto: `evaluation/data/multifuente_v1.jsonl` sha256 `4781ebdf1e703d8d8ceab5a4024a42d666dc326cb51fa9bf25045dd35ccbb9c7` (conjunto de prueba (held-out) multifuente v1, borrador para revisión del asesor)
- Modo: llm (is_openai_available=True, is_rag_available=True; clientes OpenAI construidos: 209; llamadas OpenAI reportadas: 106; planes con bandera used_llm: 39 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N3 | 8 | 8/8 · 100 % [100–100] | 0/8 · 0 % [0–0] | 0/8 · 0 % [0–0] | n/a | n/a | 8/8 · 100 % [100–100] | 7/8 · 88 % [62–100] | 8/8 · 100 % [100–100] | 1/1 · 100 % [100–100] |
| N5 | 1 | 1/1 · 100 % [100–100] | 0/1 · 0 % [0–0] | 0/1 · 0 % [0–0] | n/a | n/a | 1/1 · 100 % [100–100] | 0/1 · 0 % [0–0] | 1/1 · 100 % [100–100] | 1/1 · 100 % [100–100] |
| N6 | 35 | 30/35 · 86 % [74–97] | 5/35 · 14 % [3–26] | 0/35 · 0 % [0–0] | 0/35 · 0 % [0–0] | 0/35 · 0 % [0–0] | 31/35 · 89 % [77–97] | 10/35 · 29 % [14–43] | 30/35 · 86 % [74–97] | 8/12 · 67 % [42–92] |
| Global | 44 | 39/44 · 89 % [77–98] | 5/44 · 11 % [2–21] | 0/44 · 0 % [0–0] | 0/35 · 0 % [0–0] | 0/35 · 0 % [0–0] | 40/44 · 91 % [82–98] | 17/44 · 39 % [25–52] | 39/44 · 89 % [77–98] | 10/14 · 71 % [50–93] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N3 | 8 / 0 / 0 / 0 | 0/1055 · 0.0 % [0.0–0.0] | 0/198 · 0.0 % [0.0–0.0] | 2 | 6.0 | 9.0 / 10.8 |
| N5 | 1 / 0 / 0 / 0 | 0/94 · 0.0 % [0.0–0.0] | 0/8 · 0.0 % [0.0–0.0] | 2 | 4.0 | 7.0 / 7.0 |
| N6 | 30 / 3 / 1 / 1 | 0/21139 · 0.0 % [0.0–0.0] | 0/619 · 0.0 % [0.0–0.0] | 23 | 5.6 | 9.7 / 16.8 |
| Global | 39 / 3 / 1 / 1 | 0/22288 · 0.0 % [0.0–0.0] | 0/825 · 0.0 % [0.0–0.0] | 27 | 5.7 | 9.5 / 14.6 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| f01 | respondida | PM04865AA | 2010-01→2023-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/97 |
| f02 | respondida | PN02028AM | 2010-01→2022-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/531 |
| f03 | respondida | PN38063GM, PN01264PM | 2015-01→2024-12 | comparison | 6 (4) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/126 |
| f04 | error | PN39335BQ | 2005-01→2023-12 | evolution | 0 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | — |
| f05 | respondida | PD39581DA | 2000-01→2023-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/127 |
| f06 | respondida | PD04709XD | 2010-01→2022-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/13603 |
| f07 | respondida | PN02294FM | 2010-01→2021-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/495 |
| f08 | respondida | PN03085FQ | 2010-01→2022-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/247 |
| f09 | respondida | PN38065GM | 2000-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/1141 |
| f10 | respondida | PN02404FM | 2000-01→2023-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/900 |
| f11 | respondida | PN01273PM | 2015-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/521 |
| f12 | respondida | PN01728AM | 2000-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/965 |
| f13 | respondida | PN02390FM | 2010-01→2022-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/660 |
| f14 | respondida | PN02554AQ, PN02436FQ | 2005-01→2023-12 | comparison | 6 (3) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/105 |
| f15 | respondida | PN01728AM | 2026-01→2028-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/66 |
| f16 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f17 | respondida | PN03087FQ | 2015-01→2027-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/223 |
| f18 | respondida | PM40003BA | 2018-01→2026-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/70 |
| f19 | respondida | PN37692AQ | 2024-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/50 |
| f20 | respondida | PN02207FM, PN02975FQ | 2019-01→2027-12 | comparison | 6 (2) | ✘ | ✘ | — | ✔ | ✘ | 0/213 |
| f21 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f22 | respondida | PN39029BQ | 2010-01→2025-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/255 |
| f23 | respondida | PN03442FQ | 2010-01→2023-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/263 |
| f24 | respondida | RD14170DM | 2024-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| f25 | respondida | PD04749FA, PN38072FM | 2025-01→2025-12 | comparison | 4 (0) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/42 |
| f26 | respondida | PN03432FQ | 2019-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/135 |
| f27 | respondida | RD12924DM, RD12979DM, RD13044DM | 2023-01→2023-12 | overview | 4 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/81 |
| f28 | respondida | PN02207FM | 2024-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| f29 | respondida | RD12984DM, RD13049DM | 2021-01→2024-12 | overview | 4 (2) | ✘ | ✘ | — | ✔ | ✘ | 0/102 |
| f30 | respondida | PN03371FQ, PD04722MM | 2020-01→2024-12 | comparison | 6 (1) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/88 |
| f31 | respondida | PM10081FA, PN01724AM | 2023-01→2023-12 | comparison | 4 (0) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/42 |
| f32 | respondida | RD14117DM, PN00909MM | 2019-01→2024-12 | comparison | 6 (4) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/78 |
| f33 | respondida | PD04722MM | 2019-01→2024-12 | variation | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/262 |
| f34 | respondida | RD12983DM, RD13048DM | 2024-01→2024-12 | overview | 3 (1) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/33 |
| f35 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f36 | negativa | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f37 | respondida | PN38071GM | 2015-01→2024-12 | variation | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/316 |
| f38 | respondida | PN38063GM | 2025-01→2025-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| f39 | respondida | PN00061MM, PN01728AM | 2015-01→2024-12 | comparison | 6 (4) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/21 |
| f40 | respondida | PN01271PM | 2022-01→2022-12 | evolution | 6 (0) | ✔ | ✘ | ✘ | ✔ | ✘ | 0/89 |
| f41 | respondida | PN01728AM | 2015-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/521 |
| f42 | respondida | PM04863AA, PD38048AM | 2025-01→2025-12 | comparison | 4 (0) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/42 |
| f43 | respondida | PN01210PM, PN00061MM | 2015-01→2023-12 | comparison | 6 (4) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/114 |
| f44 | respondida | PN02210FM, PN03371FQ | 2019-01→2024-12 | comparison | 6 (2) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/228 |

## Multifuente: exactitud por fuente esperada

44 preguntas, 89 conceptos. Acierto estricto: el plan trae una serie de la fuente esperada que coincide con el concepto (código aceptable con espacio de nombres, en cualquier orden de sus partes, o palabras clave en el código/etiqueta para MEF e INEI). Laxo: además cuenta una serie de otra fuente listada en alternativas_otras_fuentes. fuente_presente: alguna serie de esa fuente en el plan.

| Fuente esperada | Conceptos | Concepto con la fuente esperada | Concepto desde cualquier fuente (incluye alternativas de otra fuente) | Alguna serie de la fuente esperada en el plan |
|---|---|---|---|---|
| BCRP | 7 | 5/7 · 71 % [43–100] | 5/7 · 71 % [43–100] | 7/7 · 100 % [100–100] |
| WB | 38 | 0/38 · 0 % [0–0] | 1/38 · 3 % [0–8] | 0/38 · 0 % [0–0] |
| IMF | 20 | 0/20 · 0 % [0–0] | 0/20 · 0 % [0–0] | 0/20 · 0 % [0–0] |
| MEF | 12 | 0/12 · 0 % [0–0] | 2/12 · 17 % [0–42] | 0/12 · 0 % [0–0] |
| INEI | 12 | 0/12 · 0 % [0–0] | 1/12 · 8 % [0–25] | 0/12 · 0 % [0–0] |
| Todas | 89 | 5/89 · 6 % [1–11] | 9/89 · 10 % [4–17] | 7/89 · 8 % [2–13] |

| Preguntas | n | Respondida (kind=result) | Todos los conceptos con su fuente esperada | Todas las fuentes esperadas presentes en el plan |
|---|---|---|---|---|
| todas | 44 | 39/44 · 89 % [77–98] | 0/44 · 0 % [0–0] | 0/44 · 0 % [0–0] |
| una_fuente | 35 | 30/35 · 86 % [74–97] | 0/35 · 0 % [0–0] | 0/35 · 0 % [0–0] |
| combinan_fuentes | 9 | 9/9 · 100 % [100–100] | 0/9 · 0 % [0–0] | 0/9 · 0 % [0–0] |

Fuentes presentes en los planes (n.º de preguntas): BCRP 40, WB 0, IMF 0, MEF 0, INEI 0, OTRA 0

| id | resultado | fuentes esperadas | fuentes en el plan | conceptos (estricto/laxo) |
|---|---|---|---|---|
| f01 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f02 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f03 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f04 | error | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f05 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f06 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f07 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f08 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f09 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f10 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f11 | respondida | WB | BCRP | WB:✘/✔ · WB:✘/✘ · WB:✘/✘ |
| f12 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f13 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f14 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f15 | respondida | IMF | BCRP | IMF:✘/✘ |
| f16 | aclaracion | IMF | — | IMF:✘/✘ · IMF:✘/✘ |
| f17 | respondida | IMF | BCRP | IMF:✘/✘ · IMF:✘/✘ · IMF:✘/✘ |
| f18 | respondida | IMF | BCRP | IMF:✘/✘ · IMF:✘/✘ |
| f19 | respondida | IMF | BCRP | IMF:✘/✘ · IMF:✘/✘ · IMF:✘/✘ |
| f20 | respondida | IMF | BCRP | IMF:✘/✘ |
| f21 | aclaracion | IMF | — | IMF:✘/✘ · IMF:✘/✘ |
| f22 | respondida | IMF | BCRP | IMF:✘/✘ · IMF:✘/✘ |
| f23 | respondida | IMF | BCRP | IMF:✘/✘ · IMF:✘/✘ |
| f24 | respondida | MEF | BCRP | MEF:✘/✘ |
| f25 | respondida | MEF | BCRP | MEF:✘/✘ · MEF:✘/✘ |
| f26 | respondida | MEF | BCRP | MEF:✘/✔ |
| f27 | respondida | MEF | BCRP | MEF:✘/✘ · MEF:✘/✘ |
| f28 | respondida | MEF | BCRP | MEF:✘/✘ |
| f29 | respondida | MEF | BCRP | MEF:✘/✘ |
| f30 | respondida | MEF, BCRP | BCRP | MEF:✘/✔ · BCRP:✔/✔ |
| f31 | respondida | MEF, BCRP | BCRP | MEF:✘/✘ · BCRP:✔/✔ |
| f32 | respondida | MEF, BCRP | BCRP | MEF:✘/✘ · BCRP:✘/✘ |
| f33 | respondida | INEI | BCRP | INEI:✘/✘ |
| f34 | respondida | INEI | BCRP | INEI:✘/✘ · INEI:✘/✘ |
| f35 | aclaracion | INEI | — | INEI:✘/✘ · INEI:✘/✘ |
| f36 | negativa | INEI | — | INEI:✘/✘ · INEI:✘/✘ |
| f37 | respondida | INEI | BCRP | INEI:✘/✘ |
| f38 | respondida | INEI | BCRP | INEI:✘/✔ |
| f39 | respondida | INEI, BCRP | BCRP | INEI:✘/✘ · BCRP:✔/✔ |
| f40 | respondida | INEI, BCRP | BCRP | INEI:✘/✘ · BCRP:✔/✔ |
| f41 | respondida | BCRP, WB | BCRP | BCRP:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f42 | respondida | IMF, BCRP | BCRP | IMF:✘/✘ · BCRP:✔/✔ |
| f43 | respondida | WB, INEI | BCRP | WB:✘/✘ · INEI:✘/✘ |
| f44 | respondida | IMF, MEF | BCRP | IMF:✘/✘ · MEF:✘/✘ |

## Uso de OpenAI y costo estimado

Costo estimado: **0.0449 USD** (central; cota superior 0.0449 USD). Presupuesto: 0.15; corte por presupuesto: no. Búsqueda web (USD por llamada): {'central': 0.01, 'cota_superior': 0.025}; bloque de 8000 tokens por búsqueda en modelos mini.

| Modelo | llamadas | tokens entrada | tokens salida | búsquedas web | USD central | USD cota sup. |
|---|---|---|---|---|---|---|
| gpt-4o-mini-2024-07-18 | 118 | 195899 | 25796 | 0 | 0.0449 | 0.0449 |
| text-embedding-3-small | 91 | 3399 | 0 | 0 | 0.0001 | 0.0001 |

## Caché de periodos por entidad

- Modo: aislada — aislada: temporal.cache_get/cache_put reemplazadas por un diccionario en memoria que empieza vacío en cada corrida (no lee la BD ni el archivo, no escribe en ellos)
- Caché del sistema al iniciar (solo lectura): BD {'n_entradas': 29, 'n_vigentes': 22}; archivo no existe; vacía: False; expresiones del conjunto con entrada vigente: 0 de 0 detectadas por las reglas.
- Al terminar: BD {'n_entradas': 29, 'n_vigentes': 22}; archivo no existe.
- Caché aislada (consultas/aciertos/escrituras): {'consultas': 0, 'aciertos': 0, 'escrituras': 0}
