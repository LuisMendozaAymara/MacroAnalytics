# Nivel de detalle — corrida «antes» (sin_llm)

Archivo: `results/detalle_v1_antes_20261017-232537_02d9fcf.json` · generado por `run_detalle.py` (no editar a mano).

- Commit medido: `02d9fcf6ca2922fcf01ace936c1e109b084ccaf3` (último commit en backend/frontend: `235777923e6600df69c1560787a957936ce66328`); código de producción modificado: False
- Fecha (UTC): 2026-10-17T23:21:26+00:00 → 2026-10-17T23:25:37+00:00
- Conjunto: `evaluation/data/detalle_v1.jsonl` sha256 `f3229d0710860d131ce48d8b8e5cdc91a5058bd0a856d02101f9c30d85d391ba` (borrador para revisión del asesor)
- Modo: sin_llm (is_openai_available=False, is_rag_available=False; clientes OpenAI construidos: 0; llamadas OpenAI reportadas: 0; planes con bandera used_llm: 7 — ver nota_used_llm); audiencia: profesional; contexto web: False; BD: True; catálogo: Supabase · series_metadata
- IC 95 %: bootstrap percentil (10000 réplicas, semilla 42) sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 10 | 8/10 · 80 % [50–100] | 3/10 · 30 % [0–60] | 3/10 · 30 % [0–60] | n/a | 3/9 · 33 % [0–67] | n/a | 2/3 · 67 % [0–100] | 8/10 · 80 % [50–100] | 1/5 · 20 % [0–60] |
| N2 | 10 | 10/10 · 100 % [100–100] | 7/10 · 70 % [40–100] | 7/10 · 70 % [40–100] | n/a | n/a | n/a | 9/10 · 90 % [70–100] | 10/10 · 100 % [100–100] | 1/2 · 50 % [0–100] |
| N3 | 10 | 9/10 · 90 % [70–100] | 7/10 · 70 % [40–100] | 5/10 · 50 % [20–80] | n/a | n/a | 6/10 · 60 % [30–90] | 6/10 · 60 % [30–90] | 9/10 · 90 % [70–100] | 1/3 · 33 % [0–100] |
| N4 | 10 | 10/10 · 100 % [100–100] | 1/10 · 10 % [0–30] | 1/10 · 10 % [0–30] | n/a | n/a | 2/2 · 100 % [100–100] | 9/10 · 90 % [70–100] | 10/10 · 100 % [100–100] | 1/1 · 100 % [100–100] |
| N5 | 10 | 10/10 · 100 % [100–100] | 6/10 · 60 % [30–90] | 6/10 · 60 % [30–90] | n/a | n/a | 3/3 · 100 % [100–100] | 10/10 · 100 % [100–100] | 10/10 · 100 % [100–100] | n/a |
| N6 | 10 | 9/10 · 90 % [70–100] | 6/10 · 60 % [30–90] | 6/10 · 60 % [30–90] | 3/10 · 30 % [0–60] | 3/10 · 30 % [0–60] | 3/3 · 100 % [100–100] | 5/10 · 50 % [20–80] | 9/10 · 90 % [70–100] | 6/6 · 100 % [100–100] |
| Global | 60 | 56/60 · 93 % [87–98] | 30/60 · 50 % [37–63] | 28/60 · 47 % [33–60] | 3/10 · 30 % [0–60] | 6/19 · 32 % [11–53] | 14/18 · 78 % [56–94] | 41/53 · 77 % [66–89] | 56/60 · 93 % [87–98] | 10/17 · 59 % [35–82] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 8 / 0 / 2 / 0 | 0/2627 · 0.0 % [0.0–0.0] | 7/193 · 3.6 % [0.9–8.1] | 2 | 5.9 | 1.5 / 5.1 |
| N2 | 10 / 0 / 0 / 0 | 0/2521 · 0.0 % [0.0–0.0] | 2/258 · 0.8 % [0.0–2.4] | 1 | 6.0 | 0.4 / 2.8 |
| N3 | 9 / 0 / 0 / 1 | 0/706 · 0.0 % [0.0–0.0] | 1/210 · 0.5 % [0.0–1.4] | 1 | 5.3 | 0.3 / 2.8 |
| N4 | 10 / 0 / 0 / 0 | 0/1641 · 0.0 % [0.0–0.0] | 0/249 · 0.0 % [0.0–0.0] | 1 | 5.7 | 2.2 / 15.9 |
| N5 | 10 / 0 / 0 / 0 | 0/1631 · 0.0 % [0.0–0.0] | 2/254 · 0.8 % [0.0–2.4] | 0 | 5.6 | 0.5 / 0.9 |
| N6 | 9 / 0 / 0 / 1 | 0/1338 · 0.0 % [0.0–0.0] | 0/145 · 0.0 % [0.0–0.0] | 16 | 5.9 | 0.4 / 2.7 |
| Global | 56 / 0 / 2 / 2 | 0/10464 · 0.0 % [0.0–0.0] | 12/1309 · 0.9 % [0.2–1.7] | 21 | 5.7 | 0.6 / 3.6 |

## Detalle por pregunta

| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | multi | periodo | tipo | cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| d1_01 | respondida | PN01273PM, PN01728AM, PN01207PM | 2021-10→2026-10 | overview | 6 (0) | ✔ | ✔ | — | — | ✔ | 2/679 |
| d1_02 | respondida | PN01273PM, PN01728AM, PN01207PM | 2021-10→2026-10 | overview | 6 (0) | ✔ | ✔ | — | — | ✔ | 2/679 |
| d1_03 | respondida | PN01873AM, PN01876AM, PN38756BM | 2021-10→2026-10 | overview | 5 (2) | ✔ | ✔ | — | — | — | 3/187 |
| d1_04 | respondida | PN01270PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/45 |
| d1_05 | respondida | PN00220MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/82 |
| d1_06 | respondida | PN01250PM, PN01258PM, PN01296PM | 2021-10→2026-10 | overview | 6 (0) | ✘ | ✘ | — | — | — | 0/618 |
| d1_07 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | — | — |
| d1_08 | respondida | PN01270PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | — | 0/45 |
| d1_09 | respondida | PN09495TM, PN09496TM, PN09497TM | 2021-10→2026-10 | overview | 6 (0) | ✘ | ✘ | — | — | — | 0/485 |
| d1_10 | negativa | — | — | — | 0 (0) | ✘ | ✘ | — | — | ✘ | — |
| d2_01 | respondida | PN01271PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/245 |
| d2_02 | respondida | PN01207PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| d2_03 | respondida | PD04722MM, PD04723MM, PD04724MM | 2021-10→2026-10 | overview | 6 (0) | ✔ | ✔ | — | — | ✘ | 0/628 |
| d2_04 | respondida | PD09978MA, PD09983MA | 2021-10→2026-10 | evolution | 6 (1) | ✘ | ✘ | — | — | ✔ | 0/43 |
| d2_05 | respondida | PN01728AM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/239 |
| d2_06 | respondida | PN38063GM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 2/272 |
| d2_07 | respondida | PN38738BM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/275 |
| d2_08 | respondida | PN01652XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| d2_09 | respondida | PN00532MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/240 |
| d2_10 | respondida | PN01129XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/279 |
| d3_01 | respondida | PN01271PM | 2024-12→2024-12 | evolution | 4 (0) | ✔ | ✘ | — | ✔ | ✘ | 0/23 |
| d3_02 | respondida | PN01207PM | 2023-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| d3_03 | respondida | PD04722MM | 2021-01→2023-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 1/183 |
| d3_04 | respondida | PN00270MM, PN00288MM | 2025-01→2025-12 | comparison | 6 (1) | ✘ | ✘ | — | ✘ | ✘ | 0/69 |
| d3_05 | respondida | PD09978MA, PD09983MA | 2025-06→2025-06 | evolution | 4 (0) | ✘ | ✘ | — | ✔ | ✘ | 0/24 |
| d3_06 | respondida | PN01207PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/279 |
| d3_07 | respondida | PN01652XM | 2022-01→2022-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| d3_08 | respondida | PN38063GM | 2025-06→2025-06 | evolution | 4 (0) | ✔ | ✔ | — | ✘ | ✔ | 0/23 |
| d3_09 | respondida | PN00536MM, PN00537MM, PN00538MM | 2023-01→2023-12 | overview | 6 (0) | ✔ | ✘ | — | ✔ | ✘ | 0/141 |
| d3_10 | error | PN01270PM | 2024-01→2024-12 | evolution | 0 (0) | ✘ | ✘ | — | ✘ | ✔ | — |
| d4_01 | respondida | PN01271PM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/245 |
| d4_02 | respondida | PN01276PM | 2025-01→2025-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/89 |
| d4_03 | respondida | PN01271PM, PN01270PM | 2021-10→2026-10 | overview | 3 (1) | ✘ | ✘ | — | — | ✘ | 0/73 |
| d4_04 | respondida | PN00552MM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/275 |
| d4_05 | respondida | PN02204FM | 2024-01→2024-12 | evolution | 6 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/87 |
| d4_06 | respondida | PN38763BM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/275 |
| d4_07 | respondida | PN03501MQ | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/117 |
| d4_08 | respondida | PN38915BM | 2021-10→2026-10 | variation | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/223 |
| d4_09 | respondida | PN01941AM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/239 |
| d4_10 | respondida | RD13568DM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/267 |
| d5_01 | respondida | RD12988DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/234 |
| d5_02 | respondida | RD13649DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/267 |
| d5_03 | respondida | PN01657XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/243 |
| d5_04 | respondida | PN01207PM | 2025-03→2025-03 | evolution | 4 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/23 |
| d5_05 | respondida | RD12954DM | 2024-01→2024-12 | evolution | 6 (0) | ✔ | ✔ | — | ✔ | ✔ | 0/87 |
| d5_06 | respondida | RD13583DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/234 |
| d5_07 | respondida | RD12924DM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | — | — | ✔ | 0/220 |
| d5_08 | respondida | PN01654XM | 2025-09→2025-09 | evolution | 4 (0) | ✘ | ✘ | — | ✔ | ✔ | 0/23 |
| d5_09 | respondida | PN01652XM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 0/279 |
| d5_10 | respondida | PN38063GM | 2021-10→2026-10 | evolution | 6 (0) | ✘ | ✘ | — | — | ✔ | 2/275 |
| d6_01 | respondida | PN01652XM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | ✘ | — | ✘ | 0/279 |
| d6_02 | respondida | PN01271PM, PD04722MM | 2021-10→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | — | ✔ | 0/67 |
| d6_03 | respondida | PD39552DA, PD39553DA | 2016-01→2021-01 | comparison | 6 (2) | ✘ | ✘ | ✘ | — | ✔ | 0/42 |
| d6_04 | respondida | PD04722MM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | ✘ | — | ✘ | 0/283 |
| d6_05 | respondida | PN01271PM | 2021-10→2026-10 | evolution | 6 (0) | ✔ | ✔ | ✘ | — | ✘ | 0/245 |
| d6_06 | respondida | PD09978MA, PD09983MA | 2021-10→2026-10 | evolution | 6 (1) | ✘ | ✘ | ✘ | — | ✘ | 0/43 |
| d6_07 | respondida | PN00584MM, PN00585MM | 2021-10→2026-10 | comparison | 6 (4) | ✘ | ✘ | ✘ | — | ✔ | 0/65 |
| d6_08 | respondida | PN01652XM, PN01654XM | 2020-01→2026-10 | comparison | 6 (4) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/87 |
| d6_09 | error | PN01270PM | 2024-01→2024-12 | evolution | 0 (0) | ✘ | ✘ | ✘ | ✔ | ✘ | — |
| d6_10 | respondida | PN01728AM, PN01271PM, PD04722MM | 2021-10→2026-10 | overview | 5 (1) | ✔ | ✔ | ✔ | ✔ | ✔ | 0/372 |

## Lectura (línea base «antes», modo sin LLM)

Todas las cifras de esta sección salen de las tablas de arriba (archivo
`detalle_v1_antes_20261017-232537_02d9fcf.json`); los nombres de series, del catálogo.

1. **La plataforma casi siempre responde, pero el detalle se pierde en el plan, no en los datos.**
   56/60 preguntas terminan con resultado y las 56 traen entre 3 y 6 vistas; ninguna cifra
   graficada difiere de la API de BCRPData (0/10 464). En cambio, solo 30/60 planes contienen
   alguna serie relevante y 28/60 aciertan la serie principal.
2. **El escalón crítico es N4 (componentes): 1/10.** El planificador por reglas devuelve una serie
   hermana, agregada o ajena: «inflación subyacente» → IPC var% mensual general (d4_01); «crédito en
   dólares» → crédito bancario en soles (d4_04); «PBI construcción» → ingresos corrientes del
   gobierno (d4_05); «TAMN» → liquidez MN trimestral (d4_07); «términos de intercambio» → índice de
   precios de exportación (d4_08); «manufactura no primaria» → subrama tocador y limpieza (d4_09);
   «créditos de consumo» → crédito de Apurímac (d4_10). Solo el IPC sin alimentos y energía (d4_02)
   sale bien.
3. **N5 (granular): 6/10.** Cuando el departamento o el commodity están explícitos la serie regional
   correcta aparece (oro La Libertad, depósitos Arequipa, cobre Arequipa, crédito Cusco, anchoveta
   Áncash, zinc LME). Se pierde la **frecuencia diaria** (d5_04 tipo de cambio diario → mensual
   PN01207PM; d5_08 oro diario → mensual PN01654XM) y la **desagregación por sexo** (d5_10 →
   desempleo total) y se confunde valor exportado con cotización (d5_09 → cobre LME).
4. **N3 (periodo/medida): periodo 6/10, principal 5/10.** Fallan las frases relativas o de rango
   parcial: «últimos seis meses» → ventana por defecto 2021-10→2026-10 (d3_06); «de enero a junio de
   2025» → solo 2025-06 (d3_08). La medida precisa se pierde en d3_01 (interanual → var% mensual
   PN01271PM y tipo evolución en vez de punto).
5. **N6 (relacional): serie 6/10 pero cobertura de todos los conceptos solo 3/10.** En d6_01, d6_04 y
   d6_05 el plan conserva una sola serie y no hay vista relacional; cuando la respuesta trae dos o más series
   (aunque no sean las del par pedido), las vistas relacionales aparecen (N6: 6/6 aplicables). En los panoramas N1 con varias
   series casi no hay vistas relacionales (1/5).
6. **N1 (tema general): 3/10.** Los panoramas explícitos funcionan (d1_01, d1_02, d1_03), pero
   «finanzas públicas» (d1_07) y «sectores productivos» (d1_10) se **rechazan como fuera de dominio**
   («sin vocabulario económico»), y comercio exterior / mercado laboral caen en el IPC base 2009
   (PN01270PM, descontinuado en 2021), que es también la causa de los **2 errores 404** (d3_10 y d6_09:
   «exportaciones … 2024» → PN01270PM sin datos en 2024).
7. **Latencia** p50 0,6 s / p95 3,6 s en proceso y sin LLM (no comparable con corridas HTTP o con LLM).

### Advertencias del instrumento

- **Descripciones: 12/1 309 ranuras marcadas, todas en la plantilla «variación» del heatmap**
  (conteos n/positivos y máximo %). El instrumento OE4 recalcula ese texto sobre los años
  calendario completos del heatmap, mientras la plataforma parece usar la ventana consultada: es
  probable que sean diferencias de ventana y no errores de la plataforma. Revisar a mano antes de
  citarlas como errores.
- 21 vistas relacionales (brecha, base 100, doble eje, regresión, rezagos, correlación móvil) quedan
  fuera de la verificación numérica: transforman los valores y el instrumento OE4 no las cubre.
- La bandera `used_llm` del plan vale True en 7 planes aunque no hubo LLM (0 clientes OpenAI
  construidos, 0 llamadas reportadas): `_auto_execute_from_options` la fija constante. El modo
  queda garantizado por `is_openai_available() = False`.
- **Etiquetas (borrador para el asesor):** dos series que el planificador eligió podrían ser
  aceptables y no están etiquetadas: PD09978MA («Reservas Internacionales Netas», anual, en el cuadro
  de activos externos netos del sistema bancario) y PD39552DA («PBI (Var.%)», anual, termina en 2021).
  Si el asesor las aceptara, el acierto de serie global pasaría de 30/60 a 34/60 (d2_04, d3_05, d6_03,
  d6_06). El conjunto congelado no se modificó; un cambio de etiquetas exige `detalle_v2`.
- Muestra pequeña (10 por nivel): los IC 95 % son anchos; las diferencias entre niveles son
  descriptivas.
