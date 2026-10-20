# Nivel de detalle — corrida «despues_llm» (llm)

Archivo: `results/multifuente_v1_despues_llm_20261020-045701_03ad1d1.json` · generado por `run_detalle.py` (no editar a mano).

- Instrumento de exactitud numérica: versión 2 (commit del instrumento `03ad1d1b4cb67d01a46d8382769b1cc52d901c8f`); celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)».

- Commit medido: `03ad1d1b4cb67d01a46d8382769b1cc52d901c8f` (último commit en backend/frontend: `03ad1d1b4cb67d01a46d8382769b1cc52d901c8f`); código de producción modificado: False
- Fecha (UTC): 2026-10-20T04:44:24+00:00 → 2026-10-20T04:57:01+00:00
- Conjunto: `evaluation/data/multifuente_v1.jsonl` sha256 `4781ebdf1e703d8d8ceab5a4024a42d666dc326cb51fa9bf25045dd35ccbb9c7` (conjunto de prueba (held-out) multifuente v1, borrador para revisión del asesor)
- Modo: llm (is_openai_available=True, is_rag_available=True; clientes OpenAI construidos: 272; llamadas OpenAI reportadas: 99; planes con bandera used_llm: 41 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N3 | 8 | 8/8 · 100 % [100–100] | 1/8 · 12 % [0–38] | 1/8 · 12 % [0–38] | n/a | n/a | 8/8 · 100 % [100–100] | 8/8 · 100 % [100–100] | 8/8 · 100 % [100–100] | n/a |
| N5 | 1 | 1/1 · 100 % [100–100] | 0/1 · 0 % [0–0] | 0/1 · 0 % [0–0] | n/a | n/a | 1/1 · 100 % [100–100] | 0/1 · 0 % [0–0] | 1/1 · 100 % [100–100] | 1/1 · 100 % [100–100] |
| N6 | 35 | 32/35 · 91 % [80–100] | 20/35 · 57 % [40–74] | 15/35 · 43 % [26–60] | 13/35 · 37 % [23–54] | 13/35 · 37 % [23–54] | 29/35 · 83 % [69–94] | 16/35 · 46 % [29–63] | 32/35 · 91 % [80–100] | 15/21 · 71 % [52–90] |
| Global | 44 | 41/44 · 93 % [84–100] | 21/44 · 48 % [34–64] | 16/44 · 36 % [23–50] | 13/35 · 37 % [23–54] | 13/35 · 37 % [23–54] | 38/44 · 86 % [75–95] | 24/44 · 55 % [39–68] | 41/44 · 93 % [84–100] | 16/22 · 73 % [55–91] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N3 | 8 / 0 / 0 / 0 | 0/1121 · 0.0 % [0.0–0.0] | 0/175 · 0.0 % [0.0–0.0] | 3 | 5.6 | 10.2 / 11.7 |
| N5 | 1 / 0 / 0 / 0 | 0/94 · 0.0 % [0.0–0.0] | 0/8 · 0.0 % [0.0–0.0] | 2 | 4.0 | 8.3 / 8.3 |
| N6 | 32 / 0 / 3 / 0 | 0/1433 · 0.0 % [0.0–0.0] | 0/262 · 0.0 % [0.0–0.0] | 112 | 5.4 | 12.2 / 44.1 |
| Global | 41 / 0 / 3 / 0 | 0/2648 · 0.0 % [0.0–0.0] | 0/445 · 0.0 % [0.0–0.0] | 117 | 5.4 | 11.5 / 37.6 |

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
| f25 | respondida | PN38072FM | 2025-01→2025-12 | evolution | 6 (0) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/87 |
| f26 | respondida | PN03432FQ | 2019-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/135 |
| f27 | respondida | RD12924DM, RD12979DM, RD13044DM | 2023-01→2023-12 | overview | 4 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/81 |
| f28 | respondida | PN02207FM | 2024-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| f29 | respondida | RD12984DM, RD13049DM | 2021-01→2024-12 | overview | 4 (2) | ✘ | ✘ | — | ✔ | ✘ | 0/102 |
| f30 | respondida | PN03371FQ, PD04722MM | 2020-01→2024-12 | comparison | 6 (1) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/88 |
| f31 | respondida | RD14117DM, PN01724AM | 2023-01→2023-12 | comparison | 6 (1) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/69 |
| f32 | respondida | RD14117DM, PN00909MM | 2019-01→2024-12 | comparison | 6 (4) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/78 |
| f33 | respondida | PD04722MM | 2019-01→2024-12 | variation | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/262 |
| f34 | respondida | RD12983DM, RD13048DM | 2024-01→2024-12 | overview | 3 (1) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/33 |
| f35 | respondida | RD12941DM | 2023-01→2023-12 | evolution | 5 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | 0/64 |
| f36 | negativa | — | — | — | 0 (0) | ✘ | ✘ | ✘ | ✘ | ✘ | — |
| f37 | respondida | PN38071GM | 2015-01→2024-12 | variation | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/316 |
| f38 | respondida | PN38063GM | 2025-01→2025-12 | variation | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/84 |
| f39 | respondida | WB:SI.POV.NAHC:PER, PM04983AA | 2015-01→2024-12 | comparison | 6 (1) | ✘ | ✘ | ✘ | ✔ | ✔ | 0/0 |
| f40 | respondida | PN01271PM | 2022-01→2022-12 | evolution | 6 (0) | ✔ | ✘ | ✘ | ✔ | ✘ | 0/89 |
| f41 | respondida | PN01728AM, WB:NY.GDP.MKTP.KD.ZG:CHL, WB:NY.GDP.MKTP.KD.ZG:COL | 2015-01→2024-12 | overview | 4 (0) | ✔ | ✘ | ✘ | ✔ | ✘ | 0/124 |
| f42 | respondida | IMF:NGDP_RPCH:PER | 2025-01→2031-12 | evolution | 6 (0) | ✔ | ✔ | ✘ | ✘ | ✘ | 0/0 |
| f43 | respondida | WB:SI.POV.NAHC:PER | 2015-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | ✘ | ✔ | ✘ | 0/0 |
| f44 | respondida | PN02210FM, MEF:DATA_DGTP_ADEUDADO.TOTAL:PER | 2019-01→2024-12 | comparison | 6 (4) | ✔ | ✘ | ✘ | ✔ | ✔ | 0/0 |

## Multifuente: exactitud por fuente esperada

44 preguntas, 89 conceptos. Acierto estricto: el plan trae una serie de la fuente esperada que coincide con el concepto (código aceptable con espacio de nombres, en cualquier orden de sus partes, o palabras clave en el código/etiqueta para MEF e INEI). Laxo: además cuenta una serie de otra fuente listada en alternativas_otras_fuentes. fuente_presente: alguna serie de esa fuente en el plan.

| Fuente esperada | Conceptos | Concepto con la fuente esperada | Concepto desde cualquier fuente (incluye alternativas de otra fuente) | Alguna serie de la fuente esperada en el plan |
|---|---|---|---|---|
| BCRP | 7 | 3/7 · 43 % [14–86] | 3/7 · 43 % [14–86] | 6/7 · 86 % [57–100] |
| WB | 38 | 21/38 · 55 % [39–71] | 25/38 · 66 % [50–79] | 24/38 · 63 % [47–79] |
| IMF | 20 | 13/20 · 65 % [45–85] | 13/20 · 65 % [45–85] | 13/20 · 65 % [45–85] |
| MEF | 12 | 1/12 · 8 % [0–25] | 3/12 · 25 % [0–50] | 1/12 · 8 % [0–25] |
| INEI | 12 | 0/12 · 0 % [0–0] | 2/12 · 17 % [0–42] | 0/12 · 0 % [0–0] |
| Todas | 89 | 38/89 · 43 % [33–53] | 46/89 · 52 % [42–62] | 44/89 · 49 % [39–60] |

| Preguntas | n | Respondida (kind=result) | Todos los conceptos con su fuente esperada | Todas las fuentes esperadas presentes en el plan |
|---|---|---|---|---|
| todas | 44 | 41/44 · 93 % [84–100] | 14/44 · 32 % [18–45] | 16/44 · 36 % [23–50] |
| una_fuente | 35 | 32/35 · 91 % [80–100] | 14/35 · 40 % [23–57] | 15/35 · 43 % [26–60] |
| combinan_fuentes | 9 | 9/9 · 100 % [100–100] | 0/9 · 0 % [0–0] | 1/9 · 11 % [0–33] |

Fuentes presentes en los planes (n.º de preguntas): BCRP 23, WB 12, IMF 8, MEF 1, INEI 0, OTRA 0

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
| f33 | respondida | INEI | BCRP | INEI:✘/✘ |
| f34 | respondida | INEI | BCRP | INEI:✘/✘ · INEI:✘/✘ |
| f35 | respondida | INEI | BCRP | INEI:✘/✘ · INEI:✘/✘ |
| f36 | negativa | INEI | — | INEI:✘/✘ · INEI:✘/✘ |
| f37 | respondida | INEI | BCRP | INEI:✘/✘ |
| f38 | respondida | INEI | BCRP | INEI:✘/✔ |
| f39 | respondida | INEI, BCRP | WB, BCRP | INEI:✘/✔ · BCRP:✘/✘ |
| f40 | respondida | INEI, BCRP | BCRP | INEI:✘/✘ · BCRP:✔/✔ |
| f41 | respondida | BCRP, WB | BCRP, WB | BCRP:✘/✘ · WB:✔/✔ · WB:✔/✔ |
| f42 | respondida | IMF, BCRP | IMF | IMF:✔/✔ · BCRP:✘/✘ |
| f43 | respondida | WB, INEI | WB | WB:✔/✔ · INEI:✘/✘ |
| f44 | respondida | IMF, MEF | BCRP, MEF | IMF:✘/✘ · MEF:✔/✔ |

## Uso de OpenAI y costo estimado

Costo estimado: **0.0504 USD** (central; cota superior 0.0504 USD). Presupuesto: 0.15; corte por presupuesto: no. Búsqueda web (USD por llamada): {'central': 0.01, 'cota_superior': 0.025}; bloque de 8000 tokens por búsqueda en modelos mini.

| Modelo | llamadas | tokens entrada | tokens salida | búsquedas web | USD central | USD cota sup. |
|---|---|---|---|---|---|---|
| gpt-4o-mini-2024-07-18 | 118 | 227282 | 27014 | 0 | 0.0503 | 0.0503 |
| text-embedding-3-small | 154 | 5320 | 0 | 0 | 0.0001 | 0.0001 |

## Caché de periodos por entidad

- Modo: aislada — aislada: temporal.cache_get/cache_put reemplazadas por un diccionario en memoria que empieza vacío en cada corrida (no lee la BD ni el archivo, no escribe en ellos)
- Caché del sistema al iniciar (solo lectura): BD {'n_entradas': 29, 'n_vigentes': 22}; archivo no existe; vacía: False; expresiones del conjunto con entrada vigente: 0 de 0 detectadas por las reglas.
- Al terminar: BD {'n_entradas': 29, 'n_vigentes': 22}; archivo no existe.
- Caché aislada (consultas/aciertos/escrituras): {'consultas': 0, 'aciertos': 0, 'escrituras': 0}
