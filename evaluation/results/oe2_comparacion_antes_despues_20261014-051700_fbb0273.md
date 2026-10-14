# OE2 · Comparación antes / después del ajuste

- Antes: commit `b0589c9` (corrida 20261013-233709).
- Después: commit `fbb0273`, rama `evaluacion-tesis`, código de producción sin modificar (`codigo_produccion_modificado=False`), corrida 20261014-051633.
- Modo: en proceso `main.nl_query`, `WEB_CONTEXT_PROVIDER=ddg`, mismas 44 instancias (31 de test), misma malla sintética, misma verificación de transformaciones.

## 1. Consultas con 3–6 vistas sin error

| Conjunto | Antes | Después | p50 antes | p50 después | p95 antes | p95 después |
|---|---|---|---|---|---|---|
| test (n=31) | 24/31 (77.4 %) | 26/31 (83.9 %) | 22.2 s | 20.6 s | 28.7 s | 28.3 s |
| todas (n=44) | 32/44 (72.7 %) | 38/44 (86.4 %) | 22.2 s | 20.1 s | 29.8 s | 27.0 s |

Sensibilidad: si se cuenta el reintento aislado de `can_01` (fallo transitorio de la API), test = 87.1 % (no reemplaza la cifra principal).

### Por tipo (split test)

| Tipo | n | Antes | Después | p50 antes | p50 después | p95 antes | p95 después |
|---|---|---|---|---|---|---|---|
| ambigua | 3 | 2 (66.7 %) | 2 (66.7 %) | 19.6 s | 14.9 s | 22.2 s | 23.1 s |
| canonica | 8 | 7 (87.5 %) | 6 (75.0 %) | 25.6 s | 22.8 s | 31.2 s | 30.7 s |
| comparacion | 7 | 6 (85.7 %) | 7 (100.0 %) | 23.8 s | 20.6 s | 25.7 s | 22.6 s |
| regional | 7 | 7 (100.0 %) | 7 (100.0 %) | 14.9 s | 14.8 s | 17.0 s | 16.4 s |
| typo | 6 | 2 (33.3 %) | 4 (66.7 %) | 18.4 s | 19.0 s | 24.8 s | 26.1 s |

## 2. Conformidad con las reglas del selector

R9b es la formulación anterior de la Tabla 23 (no es regla del código actual); se informa solo para documentar la discrepancia.

| Regla | Sintética antes | Sintética después | Real (todas) antes | Real (todas) después | Real (test) antes | Real (test) después |
|---|---|---|---|---|---|---|
| R1 | 10371/10371 | 10371/10371 | 94/96 | 108/108 | 72/73 | 74/74 |
| R2 | 10368/10368 | 10368/10368 | 31/31 | 35/35 | 24/24 | 24/24 |
| R3 | 10368/10368 | 10368/10368 | 31/31 | 35/35 | 24/24 | 24/24 |
| R4 | 705/705 | 705/705 | 4/4 | 7/7 | 2/2 | 4/4 |
| R5 | 395/395 | 395/395 | – | – | – | – |
| R6 | 1838/1838 | 1838/1838 | 7/7 | 8/8 | 7/7 | 7/7 |
| R7 | 3041/3041 | 3041/3041 | 12/12 | 12/12 | 10/10 | 11/11 |
| R8 | 2906/2906 | 2906/2906 | 27/27 | 33/33 | 22/22 | 24/24 |
| R9 | 2595/2595 | 2595/2595 | 8/8 | 8/8 | 6/6 | 5/5 |
| R10 | 2578/2578 | 2578/2578 | 14/14 | 13/13 | 9/9 | 8/8 |
| R11 | 10368/10368 | 10368/10368 | – | – | – | – |
| R12 | 10368/10368 | 10368/10368 | 31/31 | 35/35 | 24/24 | 24/24 |
| R9b | 332/5185 | 332/5185 | 20/28 | 24/32 | 16/22 | 17/22 |

Incumplimientos reales después (excluida R9b): 0. Incumplimientos sintéticos después (excluida R9b): 0.

## 3. Transformaciones (18 series reales, recálculo independiente con pandas)

| Verificación | Antes | Después | Error abs. máx. después |
|---|---|---|---|
| T1_variacion_vs_pandas_redondeo4 | 501/501 | 501/501 | 0 |
| T1_variacion_vs_pandas_sin_redondeo | 9/501 | 9/501 | 5e-05 |
| T2_pct_no_recalculada | 501/501 | 501/501 | 0 |
| T3_filtrado_fechas | 18/18 | 18/18 | 0 |
| T3_valores_en_rango | 516/516 | 516/516 | 0 |
| T4_valor_puntual | 18/18 | 18/18 | 0 |
| T5_grafico_bar_signed | 1002/1002 | 1002/1002 | 0 |
| T5_grafico_cascada | 204/204 | 204/204 | 0 |
| T5_grafico_histograma_n | 9/18 | 18/18 | 0 |
| T5_grafico_histograma_valores | 501/984 | 993/993 | 0 |

El histograma ya no aplica dos veces la variación (7a183fd): `T5_grafico_histograma_n` y `T5_grafico_histograma_valores` pasan al 100 %. `T1_variacion_vs_pandas_sin_redondeo` sigue baja por diseño (el backend redondea a 4 decimales; contra el redondeo a 4 es 100 %). Series anuales: el cliente del backend ya las obtiene (antes 8 fallos, después 0).

Gráficos reales (después): nivel_sin_transformar: 2696/2696 exactos, 696/2696 vs redondeo 4; pct_nativa_no_recalculada: 372/372 exactos, 3/372 vs redondeo 4; variacion_recalculada: 100/1127 exactos, 1127/1127 vs redondeo 4.

## 4. Fallos por instancia

Corregidos: 7 · Persisten: 5 · Nuevos: 1

| id | split | tipo | Categoría | Antes | Después | Nota |
|---|---|---|---|---|---|---|
| amb_07 | test | ambigua | persiste | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | aclaracion 200: [clarification] ¿Te refieres a reservas internacionales netas o a otro | Cambia el modo de fallo: antes 502 sin datos; ahora pide aclaración ('¿reservas internacionales netas u otro tipo?'). El golden set espera 'responder' (no 'aclarar'), por eso cuenta como fallo; es una conducta defendible ante 'reservas'. |
| can_04 | test | canonica | persiste | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | Persiste: el planificador elige series históricas CD111xxDA (compendio 1950-1957) para 'dólar en 2024'; la API no tiene datos en ese rango. Selección de serie. |
| reg_06 | dev | regional | persiste | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | Persiste: RD13356DM (Cusco) con rango por defecto 2021-10..2026-10 en lugar de 2015-2019; la API no devuelve datos (y con 2015-2019 responde no JSON). |
| typ_07 | test | typo | persiste | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | Persiste: 'esportaciones' → RD38153BM (exportaciones de Amazonas) sin datos en 2023. Selección de serie. |
| typ_08 | test | typo | persiste | error 422: No se pudo interpretar la consulta: name 'get_catalog' is not defined | fuera_de_dominio 200: [out_of_domain] Tu consulta está fuera del alcance de MacroAnalytics:  | Cambia el modo de fallo: antes 422 (get_catalog no definido); ahora la guarda de dominio la rechaza ('sin vocabulario económico': no reconoce la errata 'desempelo'). Falso negativo de dominio. |
| can_01 | test | canonica | nuevo_fallo | ok, 4 vistas | error 502: Respuesta inválida desde la fuente de datos. | Fallo transitorio de la API BCRP (respuesta no JSON → 'Respuesta inválida'). Mismas series y rango que antes (PN01271PM, PN01276PM, 2021-01..2024-12). Reintento aislado en proceso tras la corrida: ok, 4 vistas. No es regresión del código. |
| can_03 | dev | canonica | corregido | error 422: No se pudo interpretar la consulta: name 'get_catalog' is not defined | ok, 5 vistas | Cuenta como corregido para la métrica OE2 (5 vistas sin error), pero el contenido es incorrecto: responde con RD12990DM (Oro en Lima, producción minera) y rango por defecto 2021-10..2026-10 en lugar del IPC de Lima 2023. Error de selección de serie (OE1/planificador), no de graficación. |
| can_09 | dev | canonica | corregido | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | ok, 4 vistas | Ahora responde (PM04863AA vs PN01728AM, 2024) con 4 vistas; antes fallaba por rango de serie anual (corregido por el envío de rangos según frecuencia, 156256f). |
| cmp_09 | test | comparacion | corregido | error 422: No se pudo interpretar la consulta: name 'get_catalog' is not defined | ok, 5 vistas | Igual que can_03: 5 vistas sin error pero con RD12990DM (Oro en Lima) y rango por defecto; no compara PBI y desempleo. Corregido solo en el sentido estricto de OE2. |
| cmp_10 | dev | comparacion | corregido | error 502: Sin datos parseables para la serie PD04637PD. | ok, 4 vistas | Ahora responde con series diarias PD04637PD/PD04638PD (af08f4c: fechas diarias). |
| reg_03 | dev | regional | corregido | ok, 7 vistas | ok, 6 vistas | Panorama regional: 7 → 6 vistas (48942c3 limita el panorama a 6). |
| typ_03 | test | typo | corregido | error 502: La API no devolvió observaciones para el rango solicitado. Verifique q | ok, 4 vistas | Ahora responde (PM04865AA vs PN01728AM, 2024) con 4 vistas; misma causa que can_09. |
| typ_06 | test | typo | corregido | ok, 7 vistas | ok, 6 vistas | Panorama regional: 7 → 6 vistas (48942c3). |

## 5. Notas metodológicas

- Misma configuración que la línea base: en proceso main.nl_query(NLQueryRequest, username='eval_oe2'); WEB_CONTEXT_PROVIDER=ddg (declarado en procedencia); mismas 44 instancias (31 test); misma malla sintética; misma rutina de transformaciones.
- Adaptación mínima de run_oe2.py: nl_query puede devolver kind=out_of_domain o kind=clarification (HTTP 200, sin gráficos). Se registran como estado 'fuera_de_dominio'/'aclaracion' con 0 vistas y cuentan como fallo de la métrica 3–6 (todas las instancias evaluadas esperan 'responder'; las de 'aclarar' ya estaban excluidas). Esas respuestas no traen openai_usage: su gasto LLM (≤2 llamadas) no entra en el estimado.
- Reglas re-derivadas: app/charts/chart_selector.py no cambió entre b0589c9 y fbb0273 (git diff vacío), por lo que R1–R12 se mantienen. series_traits.py cambió 'diaria' de 12 a 252 períodos/año (afecta solo a R5 con series diarias: ya no son elegibles para mapa de calor). R9b sigue siendo una NO-regla (formulación anterior de la Tabla 23); el código mantiene bar_signed con la tasa nativa, conforme a R9.
- Conformidad real: las verificaciones dependen de qué consultas responden; los denominadores difieren entre corridas.
- Transformaciones: misma rutina y semilla. El conjunto de series anuales cambió (RD15519DA y RD15603DA reemplazan a RD15548DA y PM40027BA) porque ahora el cliente del backend sí obtiene series anuales (156256f) y el estrato se llena en otro orden; ya no hizo falta el rodeo por rango AAAA. Son 18 series en ambas corridas.
- El criterio OE2 (3–6 vistas sin error) no evalúa si la serie elegida es la pedida: can_03 y cmp_09 pasan a 'ok' con una serie equivocada (RD12990DM).
- Latencias de reloj con API BCRP en vivo y OpenAI: varianza entre corridas esperable. Además, durante esta corrida se ejecutaron en paralelo otras evaluaciones (OE3/OE4/sistema, archivos 20261014-0509..0518), que comparten la API BCRP y OpenAI; la latencia puede estar levemente inflada.

## 6. Costo

- Corrida principal: 0.0216 USD (38 respuestas con uso LLM informado).
- Reintento de can_01: 0.0008 USD.
- Total estimado: 0.0224 USD (presupuesto 0,50 USD). No incluye el uso de las 2 respuestas sin gráficos (amb_07, typ_08), que no lo informan.

## 7. Archivos

- resumen: `evaluation\results\oe2_resumen_20261014-051633_fbb0273.json`
- reglas: `evaluation\results\oe2_reglas_20261014-051634_fbb0273.json`
- trans: `evaluation\results\oe2_transformaciones_20261014-051636_fbb0273.json`
- crudo: `evaluation\results\oe2_crudo_20261014-051633_fbb0273.json`
- figuras: `evaluation/figures/oe2_vistas_por_perfil_20261014-051633_fbb0273.png`, `evaluation/figures/oe2_latencia_por_tipo_20261014-051633_fbb0273.png`
