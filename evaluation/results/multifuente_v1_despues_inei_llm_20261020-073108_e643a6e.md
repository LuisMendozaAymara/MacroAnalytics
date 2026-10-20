# Nivel de detalle — corrida «despues_inei_llm» (llm)

Archivo: `results/multifuente_v1_despues_inei_llm_20261020-073108_e643a6e.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `e643a6eaab2fed4505b89e43ac4e79f482e0625c`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `e643a6eaab2fed4505b89e43ac4e79f482e0625c` (último commit en backend/frontend: `e643a6eaab2fed4505b89e43ac4e79f482e0625c`); código de producción modificado: False
- Fecha (UTC): 2026-10-20T07:22:03+00:00 → 2026-10-20T07:31:08+00:00
- Conjunto: `evaluation/data/multifuente_v1.jsonl` sha256 `4781ebdf1e703d8d8ceab5a4024a42d666dc326cb51fa9bf25045dd35ccbb9c7` (conjunto de prueba (held-out) multifuente v1, borrador para revisión del asesor)
- Modo: llm (is_openai_available=True, is_rag_available=True; clientes OpenAI construidos: 268; llamadas OpenAI reportadas: 97; planes con bandera used_llm: 40 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N3 | 8 | 8/8 · 100 % [100–100] | 4/8 · 50 % [12–88] | 4/8 · 50 % [12–88] | n/a | n/a | 8/8 · 100 % [100–100] | 8/8 · 100 % [100–100] | 8/8 · 100 % [100–100] | n/a |
| N5 | 1 | 1/1 · 100 % [100–100] | 0/1 · 0 % [0–0] | 0/1 · 0 % [0–0] | n/a | n/a | 1/1 · 100 % [100–100] | 0/1 · 0 % [0–0] | 1/1 · 100 % [100–100] | 1/1 · 100 % [100–100] |
| N6 | 35 | 31/35 · 89 % [77–97] | 21/35 · 60 % [43–77] | 16/35 · 46 % [29–63] | 15/35 · 43 % [26–60] | 15/35 · 43 % [26–60] | 28/35 · 80 % [66–91] | 17/35 · 49 % [31–66] | 31/35 · 89 % [77–97] | 17/23 · 74 % [57–91] |
| Global | 44 | 40/44 · 91 % [82–98] | 25/44 · 57 % [43–70] | 20/44 · 45 % [32–61] | 15/35 · 43 % [26–60] | 15/35 · 43 % [26–60] | 37/44 · 84 % [73–93] | 25/44 · 57 % [41–70] | 40/44 · 91 % [82–98] | 18/24 · 75 % [58–92] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N3 | 8 / 0 / 0 / 0 | 0/530 · 0.0 % [0.0–0.0] | 0/104 · 0.0 % [0.0–0.0] | 20 | 5.5 | 10.1 / 11.0 |
| N5 | 1 / 0 / 0 / 0 | 0/94 · 0.0 % [0.0–0.0] | 0/8 · 0.0 % [0.0–0.0] | 2 | 4.0 | 9.3 / 9.3 |
| N6 | 31 / 1 / 3 / 0 | 0/1385 · 0.0 % [0.0–0.0] | 0/237 · 0.0 % [0.0–0.0] | 112 | 5.4 | 10.9 / 15.4 |
| Global | 40 / 1 / 3 / 0 | 0/2009 · 0.0 % [0.0–0.0] | 0/349 · 0.0 % [0.0–0.0] | 134 | 5.4 | 10.8 / 15.1 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| f01 | respondida | PM04865AA | 2010-01→2023-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/97 |
| f02 | respondida | WB:SI.POV.GINI:PER, WB:SI.POV.GINI:COL, WB:SI.POV.GINI:MEX | 2010-01→2022-12 | overview | 4 (0) | ✔ | ✔ | ✔ | ✔ | ✘ | 0/0 |
| f03 | respondida | IMF:LUR:PER, IMF:LUR:CHL, IMF:LUR:COL | 2015-01→2024-12 | overview | 5 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/0 |
| f04 | respondida | WB:BX.KLT.DINV.WD.GD.ZS:PER, WB:BX.KLT.DINV.WD.GD.ZS:CHL | 2005-01→2023-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f05 | respondida | PD39581DA | 2000-01→2023-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/127 |
| f06 | negativa | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f07 | respondida | PN02294FM | 2010-01→2021-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/495 |
| f08 | respondida | WB:SE.XPD.TOTL.GD.ZS:PER, WB:SE.XPD.TOTL.GD.ZS:CHL | 2010-01→2022-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f09 | respondida | WB:SL.TLF.ACTI.FE.ZS:PER, WB:SL.TLF.ACTI.FE.ZS:CHL, WB:SL.TLF.ACTI.FE.ZS:MEX | 2000-01→2024-12 | overview | 5 (1) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/0 |
| f10 | respondida | WB:NE.GDI.TOTL.ZS:PER, WB:NE.GDI.TOTL.ZS:LCN | 2000-01→2023-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f11 | respondida | WB:FP.CPI.TOTL.ZG:PER, WB:FP.CPI.TOTL.ZG:COL, WB:FP.CPI.TOTL.ZG:CHL | 2015-01→2024-12 | overview | 4 (0) | ✔ | ✔ | ✔ | ✔ | ✘ | 0/0 |
| f12 | respondida | WB:NY.GDP.MKTP.KD.ZG:PER, WB:NY.GDP.MKTP.KD.ZG:MEX | 2000-01→2024-12 | comparison | 6 (3) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f13 | respondida | WB:SH.XPD.CHEX.GD.ZS:PER, WB:SH.XPD.CHEX.GD.ZS:COL | 2010-01→2022-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f14 | respondida | WB:NY.GDS.TOTL.ZS:PER, WB:NY.GDS.TOTL.ZS:CHL | 2005-01→2023-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f15 | respondida | IMF:NGDP_RPCH:PER | 2026-01→2028-12 | variation | 3 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/0 |
| f16 | respondida | IMF:PCPIPCH:PER, IMF:PCPIPCH:CHL | 2026-01→2026-12 | comparison | 4 (0) | ✔ | ✔ | ✔ | ✘ | ✔ | 0/0 |
| f17 | respondida | IMF:GGXWDG_NGDP:PER, IMF:GGXWDG_NGDP:COL, IMF:GGXWDG_NGDP:CHL | 2015-01→2027-12 | overview | 4 (0) | ✔ | ✔ | ✔ | ✔ | ✘ | 0/0 |
| f18 | respondida | IMF:BCA_NGDPD:PER, IMF:BCA_NGDPD:CHL | 2018-01→2026-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f19 | negativa | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f20 | respondida | PN02207FM | 2019-01→2027-12 | variation | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/325 |
| f21 | respondida | IMF:LUR:COL, IMF:LUR:PER | 2026-01→2026-12 | comparison | 4 (0) | ✔ | ✔ | ✔ | ✘ | ✔ | 0/0 |
| f22 | respondida | IMF:NGDPD:PER, IMF:NGDPD:CHL | 2010-01→2025-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f23 | respondida | PN03442FQ | 2010-01→2023-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/263 |
| f24 | respondida | RD14170DM | 2024-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| f25 | respondida | PN38072FM, PN02207FM | 2025-01→2025-12 | comparison | 6 (2) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/51 |
| f26 | respondida | PN03432FQ | 2019-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/135 |
| f27 | respondida | RD12924DM, RD12979DM, RD13044DM | 2023-01→2023-12 | overview | 4 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/81 |
| f28 | respondida | PN02207FM | 2024-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| f29 | respondida | RD12984DM, RD13049DM | 2021-01→2024-12 | overview | 4 (2) | ✘ | ✘ | — | ✔ | ✘ | 0/102 |
| f30 | respondida | PN03371FQ, PD04722MM | 2020-01→2024-12 | comparison | 6 (1) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/88 |
| f31 | respondida | RD14117DM, PN01724AM | 2023-01→2023-12 | comparison | 6 (1) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/69 |
| f32 | respondida | PM10075FA, PN00909MM | 2019-01→2024-12 | comparison | 6 (2) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/108 |
| f33 | respondida | INEI:POBREZA_TOTAL.NACIONAL:PER | 2019-01→2024-12 | variation | 5 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/0 |
| f34 | respondida | RD12983DM, RD12985DM | 2024-01→2024-12 | overview | 3 (1) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/30 |
| f35 | aclaracion | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f36 | negativa | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f37 | respondida | INEI:EMPLEO_INFORMAL.NACIONAL:PER | 2015-01→2024-12 | variation | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/0 |
| f38 | respondida | INEI:EPEN_DESEMPLEO.LIMA_METROPOLITANA:PER | 2025-01→2025-12 | variation | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/0 |
| f39 | respondida | INEI:POBREZA_TOTAL.NACIONAL:PER, PM04863AA | 2015-01→2024-12 | comparison | 6 (1) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f40 | respondida | PN01271PM | 2022-01→2022-12 | evolution | 6 (0) | ✔ | ✘ | ✘ | ✔ | ✘ | 0/89 |
| f41 | respondida | PN01728AM, WB:NY.GDP.MKTP.KD.ZG:CHL, WB:NY.GDP.MKTP.KD.ZG:COL | 2015-01→2024-12 | overview | 4 (0) | ✔ | ✘ | ✘ | ✔ | ✘ | 0/124 |
| f42 | respondida | IMF:NGDP_RPCH:PER | 2025-01→2031-12 | evolution | 6 (0) | ✔ | ✔ | ✘ | ✘ | ✘ | 0/0 |
| f43 | respondida | WB:SI.POV.NAHC:PER, INEI:POBREZA_TOTAL.NACIONAL:PER | 2015-01→2023-12 | comparison | 6 (2) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/0 |
| f44 | respondida | PN02210FM, MEF:DATA_DGTP_ADEUDADO.TOTAL:PER | 2019-01→2024-12 | comparison | 6 (4) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/0 |

## Multifuente: exactitud por fuente esperada

44 preguntas, 89 conceptos. Acierto estricto: el plan trae una serie de la fuente esperada que coincide con el concepto (código aceptable con espacio de nombres, en cualquier orden de sus partes, o palabras clave en el código/etiqueta para MEF e INEI). Laxo: además cuenta una serie de otra fuente listada en alternativas_otras_fuentes. fuente_presente: alguna serie de esa fuente en el plan.

| Fuente esperada | Conceptos | Concepto con la fuente esperada | Concepto desde cualquier fuente (incluye alternativas de otra fuente) | Alguna serie de la fuente esperada en el plan |
|---|---|---|---|---|
| BCRP | 7 | 4/7 · 57 % [14–86] | 4/7 · 57 % [14–86] | 6/7 · 86 % [57–100] |
| WB | 38 | 21/38 · 55 % [39–71] | 25/38 · 66 % [50–79] | 24/38 · 63 % [47–79] |
| IMF | 20 | 13/20 · 65 % [45–85] | 13/20 · 65 % [45–85] | 13/20 · 65 % [45–85] |
| MEF | 12 | 1/12 · 8 % [0–25] | 3/12 · 25 % [0–50] | 1/12 · 8 % [0–25] |
| INEI | 12 | 5/12 · 42 % [17–67] | 5/12 · 42 % [17–67] | 5/12 · 42 % [17–67] |
| Todas | 89 | 44/89 · 49 % [39–60] | 50/89 · 56 % [46–66] | 49/89 · 55 % [45–65] |

| Preguntas | n | Respondida (kind=result) | Todos los conceptos con su fuente esperada | Todas las fuentes esperadas presentes en el plan |
|---|---|---|---|---|
| todas | 44 | 40/44 · 91 % [82–98] | 19/44 · 43 % [30–59] | 21/44 · 48 % [34–61] |
| una_fuente | 35 | 31/35 · 89 % [77–97] | 17/35 · 49 % [31–66] | 18/35 · 51 % [34–69] |
| combinan_fuentes | 9 | 9/9 · 100 % [100–100] | 2/9 · 22 % [0–56] | 3/9 · 33 % [11–67] |

Fuentes presentes en los planes (n.º de preguntas): BCRP 19, WB 11, IMF 8, MEF 1, INEI 5, OTRA 0

| id | resultado | fuentes esperadas | fuentes en el plan | conceptos (estricto/laxo) |
|---|---|---|---|---|
| f01 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f02 | respondida | WB | WB | WB:✔/✔ · WB:✔/✔ · WB:✔/✔ |
| f03 | respondida | WB | IMF | WB:✘/✔ · WB:✘/✔ · WB:✘/✔ · WB:✘/✔ |
| f04 | respondida | WB | WB | WB:✔/✔ · WB:✔/✔ |
| f05 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ |
| f06 | negativa | WB | — | WB:✘/✘ · WB:✘/✘ |
| f07 | respondida | WB | BCRP | WB:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f08 | respondida | WB | WB | WB:✔/✔ · WB:✔/✔ |
| f09 | respondida | WB | WB | WB:✘/✘ · WB:✘/✘ · WB:✘/✘ |
| f10 | respondida | WB | WB | WB:✔/✔ · WB:✔/✔ |
| f11 | respondida | WB | WB | WB:✔/✔ · WB:✔/✔ · WB:✔/✔ |
| f12 | respondida | WB | WB | WB:✔/✔ · WB:✔/✔ |
| f13 | respondida | WB | WB | WB:✔/✔ · WB:✔/✔ |
| f14 | respondida | WB | WB | WB:✔/✔ · WB:✔/✔ |
| f15 | respondida | IMF | IMF | IMF:✔/✔ |
| f16 | respondida | IMF | IMF | IMF:✔/✔ · IMF:✔/✔ |
| f17 | respondida | IMF | IMF | IMF:✔/✔ · IMF:✔/✔ · IMF:✔/✔ |
| f18 | respondida | IMF | IMF | IMF:✔/✔ · IMF:✔/✔ |
| f19 | negativa | IMF | — | IMF:✘/✘ · IMF:✘/✘ · IMF:✘/✘ |
| f20 | respondida | IMF | BCRP | IMF:✘/✘ |
| f21 | respondida | IMF | IMF | IMF:✔/✔ · IMF:✔/✔ |
| f22 | respondida | IMF | IMF | IMF:✔/✔ · IMF:✔/✔ |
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
| f33 | respondida | INEI | INEI | INEI:✔/✔ |
| f34 | respondida | INEI | BCRP | INEI:✘/✘ · INEI:✘/✘ |
| f35 | aclaracion | INEI | — | INEI:✘/✘ · INEI:✘/✘ |
| f36 | negativa | INEI | — | INEI:✘/✘ · INEI:✘/✘ |
| f37 | respondida | INEI | INEI | INEI:✔/✔ |
| f38 | respondida | INEI | INEI | INEI:✔/✔ |
| f39 | respondida | INEI, BCRP | INEI, BCRP | INEI:✔/✔ · BCRP:✔/✔ |
| f40 | respondida | INEI, BCRP | BCRP | INEI:✘/✘ · BCRP:✔/✔ |
| f41 | respondida | BCRP, WB | BCRP, WB | BCRP:✘/✘ · WB:✔/✔ · WB:✔/✔ |
| f42 | respondida | IMF, BCRP | IMF | IMF:✔/✔ · BCRP:✘/✘ |
| f43 | respondida | WB, INEI | WB, INEI | WB:✔/✔ · INEI:✔/✔ |
| f44 | respondida | IMF, MEF | BCRP, MEF | IMF:✘/✘ · MEF:✔/✔ |

## Uso de OpenAI y costo estimado

Costo estimado: **0.0505 USD** (central; cota superior 0.0505 USD). Presupuesto: 0.1; corte por presupuesto: no. Búsqueda web (USD por llamada): {'central': 0.01, 'cota_superior': 0.025}; bloque de 8000 tokens por búsqueda en modelos mini.

| Modelo | llamadas | tokens entrada | tokens salida | búsquedas web | USD central | USD cota sup. |
|---|---|---|---|---|---|---|
| gpt-4o-mini-2024-07-18 | 117 | 229697 | 26513 | 0 | 0.0504 | 0.0504 |
| text-embedding-3-small | 151 | 5324 | 0 | 0 | 0.0001 | 0.0001 |

## Caché de periodos por entidad

- Modo: aislada — aislada: temporal.cache_get/cache_put reemplazadas por un diccionario en memoria que empieza vacío en cada corrida (no lee la BD ni el archivo, no escribe en ellos)
- Caché del sistema al iniciar (solo lectura): BD {'n_entradas': 29, 'n_vigentes': 22}; archivo no existe; vacía: False; expresiones del conjunto con entrada vigente: 0 de 0 detectadas por las reglas.
- Al terminar: BD {'n_entradas': 29, 'n_vigentes': 22}; archivo no existe.
- Caché aislada (consultas/aciertos/escrituras): {'consultas': 0, 'aciertos': 0, 'escrituras': 0}
