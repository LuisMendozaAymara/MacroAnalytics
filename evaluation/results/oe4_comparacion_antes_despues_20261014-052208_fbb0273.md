# OE4 y medidas del sistema: antes y después del ajuste

- **Antes:** commit `b0589c9` (línea base, 2026-10-13).
- **Después:** commit `fbb0273`, rama `evaluacion-tesis`, árbol limpio (2026-10-14).
- **Backend:** `http://127.0.0.1:8000`, con `db_available=true`.
- **Instancias:** split `test`, 41 consultas (las mismas, en el mismo orden).
- **Autenticación y sesión:** JWT en proceso para `eval_oe4`. Cada consulta usa `session_id = eval-oe4-10140501-<id>`.
- **Sin cambios:** tolerancias, expresiones regulares y línea base de gpt-4o-mini. Las respuestas de gpt-4o-mini salen de la caché.
- **Datos:** `oe4_comparacion_antes_despues_20261014-052208_fbb0273.json`.
- **Figuras:**
  - `figures/oe4_comparacion_antes_despues_20261014-052208_fbb0273.png`
  - `figures/oe4_exactitud_cifras_plataforma_vs_linea_base_20261014-051532_fbb0273.png`. Esta es la figura del arnés tal cual: muestra 67,1 % porque hereda el artefacto que se describe en el punto 1.

## Cambio de criterio en la métrica de negativas (léase antes de comparar)

El arnés de la tanda 2 cambia la definición de negativa estructural:

- **Antes:** HTTP 4xx con `detail`.
- **Ahora:** `kind == "out_of_domain"` (HTTP 200) **o** HTTP 4xx con `detail`.

La línea base recalculada con el criterio actual da lo mismo, 1/7 (14,29 %, `fdd_09` con 422), porque b0589c9 nunca devolvía `kind=out_of_domain`.

Con el criterio anterior (solo 4xx), la medición 2 daría 0/7. Ahora las negativas son HTTP 200 con `kind=out_of_domain`.

La aclaración se mide como `kind == "clarification"`, una salida que b0589c9 no producía. `run_system` registra ahora `kind` en la simulación de caída.

## Indicadores

| Indicador | Antes (b0589c9) | Después (fbb0273) |
|---|---|---|
| Consultas «responder» con resultado | 24/31 | 26/31 |
| **Cifras incorrectas en gráficos y descripciones, arnés tal cual** | **16,07 % (723/4 498)** | **32,88 % (2 369/7 205)** |
| Cifras incorrectas con la verdad pedida según la frecuencia de la serie (sensibilidad) | 16,07 % (723/4 498) | 0,68 % (49/7 205) |
| Cifras incorrectas tras verificar a mano las 49 restantes | 16,07 % (son errores reales: intercambio de series e histograma) | 0 % (0/7 205) |
| Valores graficados incorrectos (arnés) | 675/4 025 (16,77 %) | 2 347/6 709 (34,98 %) |
| Descripciones incorrectas (arnés) | 48/473 (10,15 %) | 22/496 (4,44 %) |
| Cifras del informe LLM respaldadas | 92,99 % (146/157) | 90,70 % (156/172) |
| Cifras LLM respaldadas o que coinciden con fragmentos web | 95,5 % (150/157) | 94,8 % (163/172) |
| Cifra puntual: plataforma (oficial) | 28,6 % (2/7) | 28,6 % (2/7) |
| Cifra puntual: plataforma (ajustada a mano) | 28,6 % (2/7) | 42,9 % (3/7) |
| Cifra puntual: gpt-4o-mini con la pregunta original | 0 % (0/7) | 0 % (0/7) |
| Cifra puntual: gpt-4o-mini con la serie explícita | 0 % (0/7) | 0 % (0/7) |
| Cifra puntual: gpt-4o-mini con estimación forzada | 14,3 % (1/7) | 14,3 % (1/7) |
| Fuente atribuida en metadata y en todos los gráficos | 100 % / 100 % (n = 31) | 100 % / 100 % (n = 28) |
| Fuente atribuida explícitamente en el texto del informe | 3,23 % | 0 % |
| Trazas RAG (todas las consultas) | 85,37 % (35/41) | 73,17 % (30/41) |
| Trazas RAG en respuestas con resultado | 93,5 % (29/31) | 100 % (28/28) |
| Registro en `user_queries` | 75,61 % | 68,29 % |
| **Negativa fuera de dominio (criterio actual)** | **14,29 % (1/7)** | **100 % (7/7)** |
| Consultas fuera de dominio respondidas con gráficos | 5/7 | 0/7 |
| **Aclaración estructural en ambiguas** | **0 % (0/3)** | **33,3 % (1/3, `amb_06`)** |
| Consultas en dominio rechazadas como fuera de dominio | 0 | 1 (`typ_08`) |
| Ambiguas «responder» que piden aclaración | 0 | 2 (`amb_01`, `amb_07`) |
| Latencia de cliente, HTTP 200, p50 / p95 | 24,6 s / 42,0 s (n = 31) | 18,5 s / 31,5 s (n = 39) |
| Latencia de cliente, solo `kind=result`, p50 / p95 | 24,6 s / 42,0 s (n = 31) | 21,1 s / 31,7 s (n = 28) |
| Latencia de servidor (`execution_ms`), p50 / p95 | 24 609 / 41 999 ms | 21 070 / 31 668 ms |
| Tiempo de embedding RAG ≠ 0, p50 / p95 | 375 / 749 ms (n = 13) | 359 / 523 ms (n = 16) |
| Tiempo de búsqueda RAG, p50 / p95 | 0 / 3 712 ms | 3 570 / 3 789 ms |
| Tokens por consulta, p50 / p95 | 1 776 / 4 547 | 1 798 / 4 871 |
| Costo por consulta registrado por la plataforma (media) | 0,000498 USD | 0,000543 USD |

Sobre las latencias:

- La fila «HTTP 200» de la medición 2 incluye 11 respuestas rápidas sin resultado: negativas y aclaraciones, con p50 de 12,4 s. Las rechazadas por regla explícita tardan 1,8 s.
- La fila comparable es la de «solo `kind=result`».

### Caída del proveedor de IA (ambos modos)

| Medida | sin_clave, antes | sin_clave, después | proveedor_caido, antes | proveedor_caido, después |
|---|---|---|---|---|
| Consultas en dominio con resultado | 6/6 | 6/6 | **2/6** | **6/6** |
| Con 3 a 6 gráficos | 5/6 | 6/6 | 1/6 | 6/6 |
| Planificador por reglas e informe local | 6 / 6 | 6 / 6 | 2 / 2 | 6 / 6 |
| Web con respaldo DuckDuckGo | 6 | 6 | 2 | 6 |
| Latencia p50 / p95 | 5,0 / 8,5 s | 4,5 / 6,8 s | 42,9 / 56,5 s | 3,6 / 12,7 s |
| `fdd_01` | 200 con 4 gráficos | `out_of_domain` | 422 «Connection error» | `out_of_domain` |
| Asistente `/ask` | mensaje «no disponible» | mensaje «no disponible» | excepción `APIConnectionError` | mensaje «no disponible», sin excepción |
| Misma serie principal que con IA | 1/5 | 2/5 | 1/5 | 2/5 |

## 1. Por qué el arnés tal cual marca 32,88 %, y desglose por causa

| Causa de las incorrectas restantes (arnés tal cual) | Cifras | Consultas |
|---|---|---|
| Verdad vacía: serie diaria pedida a la API como `AAAA-M` | 2 291 | `typ_05` (PD04650MD) |
| Verdad truncada: serie trimestral pedida como `AAAA-M` | 29 (20 valores + 9 ranuras) | `cmp_04`, `cmp_05` (PN39195BQ, PN39215BQ) |
| Histograma de un dato puntual contrastado con un rango de un mes | 36 valores + 4 ranuras | `can_02` |
| Descripción de la cascada de un dato puntual contrastada con un rango de un mes | 5 ranuras | `can_02` |
| Nueva plantilla «se mantuvo en X» que `PATRONES_DESCRIPCION` no reconoce | 4 | `can_11`, `typ_03` |
| **Total** | **2 369** | |

Las causas de la línea base desaparecen por completo:

- `valor_de_otra_serie`: 450.
- `histograma_variacion_de_la_variacion`: 191.
- `sin_diagnostico`: 34.

**Verificación manual contra la API pública.** Todo coincide al último decimal:

- **Serie diaria:** `PD04650MD/json/2021-10-1/2021-10-12` da 01.Oct.21 = 75916.48088899, 04.Oct.21 = 75855.80504334 y 05.Oct.21 = 75978.42925206. Son idénticos a `typ_05`. Para 01–12.Oct.26 la API da 95661 … 96204.65320583, también idénticos. Con el formato del arnés (`2021-10/2021-11`) la API devuelve todo «n.d.».
- **Series trimestrales:** `PN39195BQ/json/2024-1/2024-4` da T2–T4.24 = 13.5579 / 29.651 / 37.3449, y `PN39215BQ` da 334.5328014027 / 311.877610107398 / 369.8997980134. Con `2024-1/2024-12` solo vuelve T1.24. `PN39195BQ` T2.26 = 19.1936 (`cmp_05`).
- **`can_02`, histograma:** los 36/36 valores coinciden con la variación mensual recalculada de PD12912AM. La descripción también es correcta: 13 de 36 positivas, +17.00 %, −10.20 %.
- **`can_02`, cascada (2024):** 2.6375 → 2.64, 2.45, Δ −0.1875 → −0.19, máximo 2.6458 → 2.65, mínimo 2.425 → 2.42, promedio 2.5201 → 2.52.
- **`can_11` y `typ_03`:** tasa de referencia dic-2024 = 5 → 5.00, y PM04865AA 2024 = 2.5646 → 2.56.

**Sensibilidad.** Se repitió la verificación con la verdad pedida en el formato de la frecuencia, con la misma función y la misma tolerancia. Resultado: `results/oe4_sensibilidad_verdad_por_frecuencia_20261014-051829_fbb0273.json`.

- La línea base no cambia: 16,07 %.
- La medición 2 baja a 0,68 %. Las 49 cifras restantes son las de `can_02`, `can_11` y `typ_03` descritas arriba, y todas son correctas al verificarlas a mano.

**Cifra puntual.** En `can_12`, `linea_base()` toma el último gráfico con el código, que es la cascada (sus valores son variaciones, 0.0425). El KPI, la línea y las barras muestran 2.6046, que coincide con la API. En la línea base `can_12` era un error real: el KPI mostraba 0.3995, de PN01276PM.

## 2. Problemas nuevos o persistentes

1. **Falso fuera de dominio:** `typ_08` «desempelo en lima metropolitana» (en dominio, con errata). Antes daba 422; ahora `out_of_domain`.
2. **Sobre-aclaración:** `amb_01` «¿Cómo está la economía?» y `amb_07` «reservas» tienen una lectura dominante según el golden set, pero ahora preguntan.
3. **Aclaración insuficiente:** `amb_04` «Inflación en Arequipa» responde con RD12981DM y una nota de que no hay IPC departamental; `amb_05` «cobre» responde un panorama. Solo `amb_06` aclara.
4. **HTTP 502 persistentes:** `can_04` «¿A cuánto estuvo el dólar en 2024?» y `typ_07` «esportaciones del peru 2023» responden «La API no devolvió observaciones».
5. **`cmp_09`:** antes daba 422; ahora responde, pero solo con RD12990DM y en 2021-10…2026-10 (pidió PBI y desempleo 2022–2024). El informe toma la población ocupada y la tasa de desempleo de la búsqueda web.
6. **Informe LLM:** 16 cifras no respaldadas o inconsistentes (antes 11); 7 de ellas coinciden con fragmentos web. Hay cifras nuevas fuera de contexto en `cmp_03` (415 258 TMF; 2,7 millones TMF) y en `typ_03` (demanda interna 3,8 %). La atribución explícita de la fuente en el texto del informe baja de 1/31 a 0/28.
7. **Trazabilidad:** las 7 negativas, las 3 aclaraciones y `typ_08` no escriben ni en `rag_query_logs` ni en `user_queries`. Por eso las trazas bajan sobre el total, aunque cubren el 100 % de las respuestas con cifras.
8. **Descripciones de un solo punto:** `typ_03` y `can_11` dicen «Entre 2024-01 y 2024-01 … se mantuvo». El KPI anual de `typ_03` rotula «(2024-01)».
9. **Caída del proveedor:** el planificador por reglas elige la serie equivocada en `can_02` (PN01271PM en vez de expectativas). Con proveedor caído, el asistente devuelve «no disponible» aunque el RAG esté disponible.
10. **Limitaciones del arnés (no se corrigieron aquí):**
    - `serie_api()` pide `AAAA-M` para series trimestrales y diarias.
    - `linea_base()` lee la cascada.
    - Falta el patrón «se mantuvo».
    - En dato puntual, el histograma y la cascada se contrastan con un rango de un mes.

    Por eso se informan a la vez la cifra oficial y la de sensibilidad.

## 3. Gasto

**Total estimado: 0,679 USD de 1,00 USD.** Libro: `.cache/gasto_oe4_sistema_fbb0273.json`.

- **Búsqueda web estimada:** 26 consultas × 0,025 USD = 0,65 USD.
- **Tokens de planificador y economista, embeddings y estimaciones fijas:** unos 0,029 USD.
- **Sin costo:** la línea base gpt-4o-mini (desde caché), el análisis, la sensibilidad y la simulación de caída.

## Archivos

Todos los archivos de resultados están en `evaluation/results/` y llevan el sufijo `_fbb0273`:

- `oe4_respuestas_crudas_20261014-051445`
- `oe4_resumen_20261014-051526` (.json y .csv)
- `oe4_cifras_graficos_20261014-051528`
- `oe4_cifras_llm_20261014-051529`
- `oe4_linea_base_*`
- `oe4_trazas_*`
- `sistema_resumen_20261014-051735`
- `sistema_caida_detalle_20261014-051736`
- `oe4_sensibilidad_verdad_por_frecuencia_20261014-051829`
- `oe4_comparacion_antes_despues_20261014-052208` (.json y .md)
