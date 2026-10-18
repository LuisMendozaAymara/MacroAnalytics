# Análisis de errores del planificador y mejoras (desarrollo)

Rama `mejora-plan` (worktree del agente, sobre `mejora-rag` `ea072d3`). Todos los conjuntos
usados aquí son de **desarrollo**: `detalle_v1` … `detalle_v4` (v4 fue held-out hasta
`3566c98` y desde esta rama pasa a desarrollo). El conjunto en construcción `detalle_v5`
no se abrió ni se usó.

## 1. Fuentes y método

| Modo | v1 | v2 | v3 | v4 |
|---|---|---|---|---|
| LLM | `detalle_v1_perf_llm_20261018-083450_fbe97c8` | `detalle_v2_dev_llm_r3_20261018-032834_0657d03` | `detalle_v3_dev_s1_llm_20261018-055514_9c6f787` | `detalle_v4_despues_llm_20261018-063708_3566c98` |
| sin LLM | `detalle_v1_base_sinllm_20261018-113805_ea072d3` | `detalle_v2_base_sinllm_20261018-113916_ea072d3` | `detalle_v3_base_sinllm_20261018-114051_ea072d3` | `detalle_v4_base_sinllm_20261018-113653_ea072d3` |

Las corridas LLM son las últimas disponibles por conjunto (de otros worktrees de agentes;
v1–v3 con código algo anterior a `ea072d3`). Las corridas sin LLM se repitieron con el
código de partida (`ea072d3`, `--cache-periodos aislada`, sin verificación numérica).

Cada pregunta no del todo correcta se clasificó automáticamente (script en el scratchpad
del agente; regla por pregunta, una pregunta puede sumar en varias categorías) con los
metadatos del catálogo (grupo/cuadro, categoría, nombre sin unidad) y el marco del
planificador guardado en la respuesta cruda (`metadata.planner.marco`):

- **A. Variante/hermana equivocada**: la serie principal no es aceptable pero está en el
  mismo cuadro, tiene el mismo nombre (otra frecuencia/moneda/unidad) o la misma
  categoría que una relevante.
- **B. Orden de la principal**: una principal aceptable está en el plan, pero no primero.
- **C. Concepto equivocado**: la principal no tiene relación de metadatos con lo pedido.
- **D. Multi-serie** (N6): un concepto pedido sin serie relevante — «con hermana» si el
  plan trae una serie del mismo cuadro/nombre, «ausente» si no.
- **E. Tema** (N1): principal fuera o menos de dos series relevantes.
- **F. Periodo**, **G. Tipo** (2 series marcadas como panorama; un indicador ampliado a
  panorama; otros), **H. No respondida** (aclaración por periodo de entidad, aclaración por
  concepto, negativa/error).

## 2. Taxonomía (conteos)

### Con LLM

| Categoría | v1 (n=60) | v2 (n=60) | v3 (n=90) | v4 (n=90) | Total |
|---|---:|---:|---:|---:|---:|
| A. Variante/hermana equivocada | 2 | 8 | 9 | 8 | 27 |
| B. Orden de la principal | 1 | 2 | 3 | 4 | 10 |
| C. Concepto equivocado | 2 | 4 | 4 | 9 | 19 |
| D. Multi-serie: concepto con hermana | 1 | 1 | 2 | 4 | 8 |
| D. Multi-serie: concepto ausente | 1 | 3 | 5 | 4 | 13 |
| E. Tema N1: principal fuera | 5 | 6 | 9 | 9 | 29 |
| E. Tema N1: series relevantes < 2 | 4 | 9 | 11 | 11 | 35 |
| F. Periodo | 0 | 0 | 0 | 6 | 6 |
| G. Tipo: 2 series como panorama | 1 | 2 | 4 | 5 | 12 |
| G. Tipo: indicador ampliado a panorama | 0 | 2 | 1 | 3 | 6 |
| G. Tipo: otros | 1 | 1 | 2 | 1 | 5 |
| H. Aclaración por periodo de entidad | 0 | 0 | 4 | 1 | 5 |
| H. Aclaración por concepto | 0 | 4 | 1 | 1 | 6 |
| H. Negativa / error | 0 | 0 | 0 | 2 | 2 |

### Sin LLM

| Categoría | v1 (n=60) | v2 (n=60) | v3 (n=90) | v4 (n=90) | Total |
|---|---:|---:|---:|---:|---:|
| A. Variante/hermana equivocada | 1 | 13 | 9 | 9 | 32 |
| B. Orden de la principal | 0 | 1 | 4 | 2 | 7 |
| C. Concepto equivocado | 3 | 5 | 4 | 6 | 18 |
| D. Multi-serie: concepto con hermana | 0 | 1 | 2 | 4 | 7 |
| D. Multi-serie: concepto ausente | 0 | 4 | 7 | 7 | 18 |
| E. Tema N1: principal fuera | 3 | 4 | 8 | 5 | 20 |
| E. Tema N1: series relevantes < 2 | 3 | 7 | 9 | 5 | 24 |
| F. Periodo | 0 | 0 | 1 | 4 | 5 |
| G. Tipo: 2 series como panorama | 0 | 0 | 3 | 2 | 5 |
| G. Tipo: indicador ampliado a panorama | 0 | 3 | 3 | 4 | 10 |
| G. Tipo: otros | 0 | 2 | 3 | 4 | 9 |
| H. Aclaración por periodo de entidad | 0 | 0 | 13 | 10 | 23 |
| H. Aclaración por concepto | 1 | 4 | 9 | 13 | 27 |
| H. Negativa / error | 0 | 1 | 1 | 5 | 7 |

(v1 está muy afinado: fue el primer conjunto de desarrollo.)

## 3. Causas raíz (depuradas pregunta por pregunta, con LLM)

Las categorías más grandes, excluido el tema N1, tienen pocas causas comunes:

1. **Sub-ítem en vez del total del desglose (A, D-hermana).** «Cheques rechazados en
   soles» → «… - Monto - BCI Perú» en vez de «… - Monto - Total»; «cheques frente a
   transferencias inmediatas» → el banco «BCI Perú». Causa: el ranker suma un bono al
   **país propio** cuando el nombre contiene «Perú»; aquí «Perú» es parte del nombre de
   un banco miembro de un desglose que publica su «Total».
2. **Total por departamentos en vez de la serie nacional (A, C).** «¿Cuántos GWh de
   electricidad genera el Perú?» → «Total (gwh)» del cuadro *Producción de electricidad
   por departamento* (Geografía RE) en vez de «Electricidad (GWH)» (PE). El total de una
   familia regional estaba exento de la penalización regional y ganaba por el texto del
   grupo.
3. **Concepto que pierde su serie en la validación (D-ausente).** «Consumo privado e
   importaciones de bienes de consumo»: la serie anual elegida para el consumo terminaba
   en 2021; `enforce_coverage` la **quitaba** (otra serie sí cubría el periodo) y el
   concepto quedaba sin serie. «Inflación esperada, observada y tasa de referencia»: dos
   conceptos eligieron el IPC; la deduplicación dejó uno sin serie.
4. **Lectura «cotización» sin las dos lecturas en el catálogo (A, B, D).** «¿Se mueven
   juntos los precios del café y del azúcar?»: el café no es un producto con cotización
   *y* producción en el catálogo, así que no se resolvía por la lectura; la mención
   «precios del café» llevaba al precio de exportación.
5. **El LLM amplía un indicador a panorama (G).** «Consumo interno de cemento» → cuatro
   conceptos (consumo, producción, importaciones, exportaciones) con la MISMA mención;
   «¿Cómo se comportó el subsector agrícola?» → producción y exportaciones que la pregunta
   no nombra; «deuda pública como % del PBI» → «deuda» + «PBI».
6. **Dos series marcadas como panorama (G).** El LLM pone `panorama_general` y la
   validación devolvía `overview` aunque el plan tuviera dos indicadores nombrados.
7. **Vocabulario del catálogo distinto (C).** «inflación esperada» (catálogo:
   «Expectativa de inflación»), «efectivo en circulación» («Circulante»), «tasa de la
   Reserva Federal» («fondos federales»). La recuperación densa sobre las fichas tampoco
   los encuentra (probado con la búsqueda híbrida); es la categoría que más depende de la
   reformulación del LLM y que la caché de planes puede corregir con el uso.
8. **Sin LLM**: la guardia rechazaba temas del catálogo que no están en sus listas
   («¿Cómo les va a los fondos mutuos?»); «¿de qué **manera**…?» se «corregía» a
   «minera»; «¿cómo le va a la economía de Loreto?» terminaba en «no se publica por
   departamento»; «actividad constructora» no casaba con «construcción».

El orden de la principal (B) casi nunca es un problema de orden: en 9 de 10 casos el
primer concepto recibe una hermana equivocada (causas 1, 2, 4) y la principal correcta es
la del segundo concepto.

## 4. Correcciones (generales, por metadatos; sin códigos ni listas del mundo)

| # | Corrección | Categorías | Dónde |
|---|---|---|---|
| 1 | El bono del país propio no se da a un miembro de un desglose que publica «Total» en el mismo cuadro (derivado de los nombres «X - miembro» / «X - Total») | A, D | `series_ranker._breakdown_members` |
| 2 | El «Total» de un cuadro por departamentos (RE) cede ante la serie nacional (PE) equivalente | A, C | `series_ranker.score_series` |
| 3 | Lectura «cotización» sin dos lecturas: la candidata de un cuadro de cotizaciones (grupo/categoría) que nombra el producto | A, B, D | `retrieval_plan._quote_candidate` |
| 4 | Marco del LLM consolidado: en preguntas no generales se descartan conceptos no nombrados y una mención ampliada se reduce al concepto que la nombra; «% del PBI» es tipo de valor; conceptos repetidos fuera | G, A | `frame.consolidate_concepts` |
| 5 | Series 1:1 con los conceptos: una serie sin datos se cambia por otra candidata del MISMO concepto y la misma lectura; una serie repetida la conserva el concepto que mejor la describe y el otro toma su siguiente candidata con confianza; un concepto sin serie se avisa al usuario (`period_note`) y queda en la traza | D, B | `validation.assign_concept_series` |
| 6 | Dos indicadores nombrados se comparan aunque el LLM marque panorama (un tema o desglose sí es panorama) | G | `validation.decide_analysis` |
| 7 | Sin LLM: foco formado solo por pares de palabras de etiquetas de categorías y grupos → en dominio; «manera» no es typo; pregunta general sobre un departamento → sus indicadores; adjetivos agentes («constructora», «exportadora») ≈ sustantivo de acción | H, E | `domain_guard`, `retrieval_plan._geography`, `series_ranker._expand` |

## 5. Caché semántica de planes (RAG sobre planes validados)

`app/nlq/plan_cache.py`. Guarda, **solo** para respuestas validadas (las series
ejecutadas con datos son exactamente las planificadas; nunca la respuesta a una
aclaración), el embedding de la pregunta, los conceptos del marco con sus calificadores,
las series elegidas POR CONCEPTO y el periodo. En una consulta nueva:

1. se recuperan los 3 planes más parecidos (coseno ≥ `PLAN_CACHE_MIN_SIM` = 0,90; sin
   embeddings, Jaccard ≥ 0,8) — la búsqueda corre dentro de la recuperación especulativa,
   en paralelo con la comprensión;
2. cada concepto actual se empareja con un concepto previo con los **mismos
   calificadores** (moneda, departamentos, frecuencia, tipo de valor, lectura, desglose,
   tema) y texto parecido (Jaccard ≥ 0,5);
3. las series previas deben existir en el catálogo y tener datos en el periodo actual;
4. entran como candidatas (origen «cache», al frente) y el prompt de selección las
   muestra como «plan validado de una consulta parecida… úsalo solo si mide lo pedido».
   Solo una consulta casi idéntica (≥ 0,97) o un concepto sin lectura en el ranker las
   adopta como recomendación; con un plan similar distinto de la elección del ranker la
   selección por LLM no se omite.

Almacenes: tabla pgvector `plan_cache` (se crea al primer uso; única por
`(namespace, consulta normalizada)`), archivo JSON o memoria. Variables:
`PLAN_CACHE` (`1` por defecto en la aplicación; `0` apagada; `escritura` guarda sin leer),
`PLAN_CACHE_BACKEND`, `PLAN_CACHE_FILE`, `PLAN_CACHE_NAMESPACE`, `PLAN_CACHE_MIN_SIM`,
`PLAN_CACHE_SAME_SIM`, `PLAN_CACHE_TTL_DAYS` (30).

**Evaluación honesta:** las corridas de evaluación deben usar `PLAN_CACHE=0` (o
`escritura`, que no lee). La corrida «después» de v4 se hizo con `PLAN_CACHE=escritura`
y un archivo propio (`PLAN_CACHE_BACKEND=archivo`, espacio `eval-dev`): mide sin memoria
y deja la caché para una segunda pasada, que se informa aparte (§7).

## 6. Latencia del plan

- **Recuperación especulativa** (`retrieval_plan.speculate`): mientras el LLM construye
  el marco se piden los embeddings y las búsquedas de la pregunta cruda y de las
  menciones que extraen las reglas, el contexto (glosario/metodología) y la caché de
  planes. En la etapa 2 se reutiliza: un concepto cuya mención ya se buscó toma esos
  códigos; con un solo concepto se reutilizan los densos de la pregunta y solo se
  recalcula BM25 (local) con el texto reformulado. `SPECULATIVE_RETRIEVAL=0` la apaga.
- **Selección omitida con margen** (`selection.decisive_reason`): un solo concepto de
  indicador concreto (sin tema, geografía, desglose, componente ni ambigüedad), la
  elección del ranker es la primera candidata, cubre el concepto (≥ 0,9) y aventaja en
  ≥ `SELECTION_SKIP_MARGIN` (0,05) a la mejor serie de OTRA lectura. Calibración en modo
  sombra (`SELECTION_SKIP=sombra`, v4, 73 preguntas): 22 casos con margen ≥ 0 y el LLM
  eligió lo mismo que el ranker en los 22 (100 %). `SELECTION_SKIP=nunca` la desactiva.

## 7. Resultados de desarrollo

Corridas oficiales con `evaluation/run_detalle.py` desde la raíz del worktree,
`--cache-periodos aislada`, caché de planes sin lectura (`PLAN_CACHE=0` sin LLM;
`PLAN_CACHE=escritura` con LLM). Archivos en `evaluation/results/` (no versionados).

### detalle_v4 con LLM (`despues_llm_…3566c98` → `mejora_plan_llm_20261018-131151_7dc5009`)

| Métrica | Antes | Después | empeoran / mejoran |
|---|---:|---:|---|
| Respondidas | 86/90 | 86/90 | 0 / 0 |
| Acierto de serie | 64/90 | **68/90** | 1 / 5 |
| Acierto de serie principal | 57/90 | **62/90** | 1 / 6 |
| Cobertura multi-serie (N6) | 8/15 | **10/15** | 0 / 2 |
| Series suficientes | 11/30 | **14/30** | 0 / 3 |
| Periodo correcto | 22/29 | 22/29 | 0 / 0 |
| Tipo correcto | 64/75 | **68/75** | 1 / 5 |
| Cifras incorrectas | 0 | 0 | — |
| Latencia de la respuesta p50 / p95 (informe síncrono) | 17,8 / 25,0 s | **9,5 / 16,8 s** | |
| Costo OpenAI de la corrida | — | 0,323 USD | |

Comparación pareada: `detalle_v4_comparacion_despues_llm_vs_mejora_plan_llm_20261018-131230_7dc5009`
(ningún cambio individual es significativo con Holm; todos van en la misma dirección).
La «antes» es de `3566c98`: la diferencia de latencia incluye también la rama de
rendimiento (pool de BD, cachés) que ya estaba en `ea072d3`; la de la planificación se
mide aparte abajo. La corrida oficial es de `7dc5009`; el commit siguiente (`842c41d`,
selección omitida también con 2–3 conceptos decisivos y salida breve) se comprobó solo
con el planificador sobre v4 (86 preguntas): principal 59 frente a 58 de la corrida
oficial en las mismas preguntas, serie 63 frente a 64, tipo 63 frente a 64, multi-serie 8
frente a 8; las tres preguntas multi-concepto en que se omitió la selección dieron el
mismo plan que el LLM.

### Sin LLM (`base_sinllm_…ea072d3` → `mejora_plan_sinllm_…7dc5009`)

| Conjunto | Respondidas | Serie | Principal | Multi-serie | Suficientes | Periodo | Tipo |
|---|---|---|---|---|---|---|---|
| v4 | 62 → **63** | 43 → **48** | 41 → **45** | 3 → 3 /15 | 4 → **5** /30 | 12 → 12 /29 | 47 → 46 /75 |
| v4, solo N1 | 6 → **7** /15 | 1 → **3** | 1 → **3** | — | 1 → **2** | — | — |
| v3 | 67 → 67 | 51 → 51 | 42 → 41 | 4 → **5** /15 | 6 → **7** /30 | 12 → 12 /26 | 47 → **48** /75 |
| v2 | sin cambios (35 serie, 32 principal) | | | | | | |
| v1 | sin cambios (53 serie, 52 principal) | | | | | | |

Comparaciones: `detalle_v4_comparacion_base_sinllm_vs_mejora_plan_sinllm_20261018-131232_7dc5009`,
`detalle_v3_comparacion_base_sinllm_vs_mejora_plan_sinllm_20261018-132805_842c41d`.
En v3 la principal de «consumo privado e importaciones de bienes de consumo» pasa a ser
«Demanda interna - Consumo privado» en millones (relevante, no la principal aceptada),
a cambio de que el concepto ya no se pierda (multi-serie y suficientes mejoran).

### Latencia de la planificación (con LLM, mediana por consulta nueva, misma máquina)

| Etapa | Antes (`ea072d3`, solo planificador, 55 preg.) | Oficial `7dc5009` (86 preg.) | `842c41d` (solo planificador, 83 preg.) |
|---|---:|---:|---:|
| Comprensión (LLM) | 1 687 ms | 2 030 ms | 1 922 ms |
| Recuperación | 1 483 ms | **148 ms** | **140 ms** |
| Selección (LLM) | 1 828 ms | 1 836 ms (18 omitidas) | **1 343 ms** (23 omitidas) |
| Total del plan | 5 078 ms | 4 390 ms | **3 344 ms** |
| Planes < 4 s | 0 % | 44 % | 66 % |

La recuperación especulativa elimina casi toda la etapa 2 (el p90, ~1,8 s, son preguntas
con varios conceptos cuya mención no coincide con la de las reglas). El resto del tiempo
es la llamada de comprensión (~2 s) y, cuando hace falta, la de selección.

### Caché de planes: segunda pasada (rotulada; NO es una medición comparable)

La corrida oficial de v4 dejó 85 planes validados en un archivo propio (espacio
`eval-dev`). Segunda pasada sobre las mismas preguntas, **solo el planificador**,
`PLAN_CACHE=1` leyendo ese archivo (`842c41d`):

| | Primera pasada (oficial) | Segunda pasada con caché |
|---|---:|---:|
| Respondidas | 86 | 87 |
| Acierto de serie | 68 | 69 |
| Principal | 62 | 63 |
| Multi-serie | 10/15 | 10/15 |
| Tipo | 68/75 | 69/75 |
| Con pistas de la caché | — | 79/87 |
| Selección por LLM omitida | 18 | 49 |
| Mediana de la selección / del plan | 1 836 / 4 390 ms | **0 / 3 406 ms** |

Como las preguntas son las mismas, la similitud es ~1: mide el efecto de la caché ante
consultas repetidas (latencia y estabilidad del plan), no su capacidad de generalizar.

### Gasto de OpenAI de esta rama

≈ 0,92 USD en total: corrida oficial v4 con LLM 0,323; corridas del planificador y
depuración ≈ 0,60 (la mayor parte, búsquedas web de periodos por entidad antes de aislar
la caché de periodos del script de desarrollo).

## 8. Riesgos

- La consolidación del marco usa la forma de pregunta general de las reglas: una pregunta
  temática que no tenga esa forma («¿están entrando o saliendo capitales?») conserva la
  descomposición del LLM solo si ningún concepto nombra la mención; si uno la nombra, se
  reduce a él.
- El margen de omisión se calibró en v4 (desarrollo); hay que confirmarlo en held-out.
- La caché de planes puede perpetuar una elección errónea validada técnicamente (datos
  OK) pero semánticamente mala: por eso nunca se copia sin pasar por los calificadores,
  el periodo y (salvo consultas casi idénticas) el LLM de selección; caduca en 30 días.
- La guardia por pares de etiquetas amplía el dominio sin LLM; se exige que TODO el foco
  esté formado por esos pares.
