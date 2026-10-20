# Rendimiento de `POST /query` (modo LLM)

Rama `mejora-rendimiento`, sobre `mejora-rag` (`acd4731`). Objetivo: bajar la latencia de
extremo a extremo sin cambiar el plan, los datos, los gráficos ni el informe.

## 1. Cómo se midió

- **Perfil por etapa** (`backend/scripts/perf_perfil.py`): 12 preguntas FIJAS de los conjuntos
  de desarrollo (`detalle_v1` y `detalle_v2`, dos por nivel N1–N6: `d1_01 p1_05 d2_02 p2_04
  d3_03 p3_06 d4_01 p4_08 d5_04 p5_01 d6_01 p6_04`), ejecutadas en serie con
  `main.nl_query` (la misma función del endpoint), modo LLM, contexto web apagado y caché de
  periodos aislada (igual que `evaluation/run_detalle.py`).
- La instrumentación es **externa**: el script envuelve funciones del backend (conexión
  `asyncpg`, `AsyncSession.execute`, sesiones, llamadas a OpenAI por endpoint, peticiones a
  BCRPData, etapas del planificador, gráficos, informe…), así que el mismo script mide el
  código sin modificar y el optimizado. Por etapa se informa la **unión** de sus intervalos
  (tiempo de pared cubierto; llamadas concurrentes no se suman dos veces).
- **Trazas a la BD** (`register_query`, `log_event`, `save_rag_log`): en vez de escribir se
  ejecuta una sonda de la misma latencia (sesión + `SELECT 1`), para ver si están en el
  camino crítico sin ensuciar las tablas. El arnés de evaluación las anula (no-op), por eso
  su latencia no incluía este costo, que sí paga la API real.
- La red (OpenAI, pooler de Supabase, BCRPData) varió mucho durante la jornada: dos
  mediciones del código sin modificar dieron p50 17,7 s y 20,9 s con la misma muestra. Las
  comparaciones se hicieron con corridas consecutivas y sin otras cargas en la máquina.

## 2. Perfil ANTES (código `acd4731`, 12 preguntas, informe síncrono)

| Etapa | Llamadas | Mediana por consulta (ms) | % del tiempo de respuesta |
|---|---:|---:|---:|
| Sesiones de BD (total, incluye conexión) | 98 | 12 251 | 57,2 % |
| · conexión nueva (asyncpg, TLS al pooler) | 98 | 5 069 | 22,0 % |
| · búsquedas pgvector | 42 | 6 281 | 35,5 % |
| Planificación (marco + recuperación + selección) | 12 | 7 571 | 46,2 % |
| · LLM marco | 12 | 1 835 | 11,5 % |
| · recuperación por concepto (embeddings + pgvector + BM25) | 12 | 3 675 | 23,6 % |
| · LLM selección | 12 | 1 855 | 11,1 % |
| Enriquecimiento RAG (traza a la BD esperada) | 12 | 1 783 | 10,1 % |
| BCRPData (una petición por serie, en paralelo) | 19 | 297 | 2,0 % |
| Gráficos (plan, construcción, relaciones, etiquetas) | — | < 5 | 0,0 % |
| Informe del analista | 12 | 7 621 | 41,6 % |
| · documentos del informe (fichas + glosario, en serie) | 12 | 5 708 | 30,2 % |
| · LLM informe | 12 | 2 031 | 11,5 % |
| Todas las llamadas chat a OpenAI | 36 | 5 790 | 33,4 % |
| Embeddings | 22 | 770 | 4,3 % |
| Serialización JSON de la respuesta (13,6 KB mediana) | 12 | 0,3 | 0,0 % |

**Respuesta de `nl_query`: p50 17,7 s · p95 20,6 s** (coincide con lo medido en detalle_v4).

Diagnóstico:

1. **La BD era el cuello de botella (57 %)**: `NullPool` abría una conexión TLS nueva al
   pooler en CADA acceso (~1 s cada una, ~8 por consulta). Cada búsqueda vectorial costaba
   ~3,2 s: conexión + 4 idas y vueltas (BEGIN, preparar, ejecutar, COMMIT; ~170 ms cada
   una) + traer la columna `embedding` (1 024 valores en texto por fila, ~0,35 s extra) +
   una sentencia `SET LOCAL` adicional (2 idas y vueltas) para la búsqueda exacta.
2. **El informe** (42 %) era sobre todo BD: fichas por código y glosario se pedían en serie.
3. El enriquecimiento RAG **esperaba la escritura de su traza** (1,8 s en la API real).
4. Las tres llamadas al LLM suman ~6 s (inevitables sin cambiar modelo o prompts).
5. BCRPData (~0,3 s), los gráficos (< 5 ms) y el JSON (< 1 ms) no son cuellos de botella.

## 3. Cambios

a. **Pool de conexiones compatible con el pooler de transacciones** (`app/core/db.py`):
   `QueuePool` pequeño (5 + 5) en lugar de `NullPool`, LIFO, reciclaje a los 30 min;
   sentencias preparadas con nombre único y SIN caché (ni la de asyncpg ni la del adaptador
   de SQLAlchemy, que con conexiones persistentes reutilizaría sentencias que pgBouncer ya
   asignó a otra conexión de servidor); las conexiones inactivas > 30 s se validan con un
   ping de una sola ida y vuelta; se descartan conexiones creadas en otro bucle de eventos;
   `run_with_retry` repite las lecturas idempotentes con otra conexión si la actual se cayó
   (pgvector, fichas por código, caché de periodos). El pool se precalienta al arrancar
   (4 conexiones). `DB_POOL=null` vuelve a `NullPool`. Se conserva la carga paginada del
   catálogo y el respaldo CSV. Verificado contra Supabase (`backend/scripts/perf_bd.py`).
   Búsqueda vectorial: solo las columnas devueltas y orden por «distancia + 0» para la
   búsqueda exacta de glosario/metodología: **resultados idénticos** (27/27 comparaciones
   con vectores reales: mismos documentos, mismo orden, mismas distancias).
b. **Informe diferido** (opt-in): `POST /query` con `report_mode: "deferred"` responde con
   plan, datos y gráficos en cuanto están; el informe (contexto web + RAG + LLM) se genera
   en segundo plano y se recoge con `GET /query/{query_id}/report?wait=20` (sondeo largo,
   solo el mismo usuario, caduca a los 15 min, tiempo máximo 90 s). Sin `report_mode` el
   comportamiento es el de siempre (lo usa el arnés de evaluación). El frontend pide el modo
   diferido, pinta los gráficos al instante, muestra «Generando informe…» y luego el informe
   con sus fuentes [n]; si falla o tarda, lo dice sin invalidar los gráficos.
c. **BCRPData**: caché en memoria por URL (código + periodo en el formato BCRP de su
   frecuencia + idioma), 6 h (respuestas «sin datos»: 15 min; errores de red: no se
   guardan), copias independientes; cliente HTTP compartido con keep-alive y concurrencia
   acotada (4); se mantiene una petición por código.
d. **LLM y embeddings**: caché LRU con caducidad del marco del LLM por texto normalizado
   (la clave incluye fecha, modelo y categorías del prompt; un acierto no cuenta tokens);
   embeddings 6 h con LRU (antes 5 min); cliente OpenAI con keep-alive de 90 s (el valor por
   defecto de httpx, 5 s, cerraba la conexión entre etapas); documentos del informe en
   paralelo entre sí y con el contexto web. Se mantienen el cortocircuito y los tiempos de
   espera (15 s, 1 reintento).
e. **Otros**: trazas y eventos (`save_rag_log` del enriquecimiento, `log_event`) en segundo
   plano con referencia fuerte (`app/core/background.py`); `/ratings` y las sparklines de
   `/popular` en paralelo.

## 4. Perfil DESPUÉS (mismas 12 preguntas)

Medianas por consulta (ms), informe síncrono; «antes» = primera medición (la más favorable
al código original):

| Etapa | Antes | Después | Llamadas antes → después |
|---|---:|---:|---|
| Sesiones de BD (total) | 12 251 | 2 982 | 98 → 99 |
| · conexiones nuevas | 5 069 | 0 (1 en toda la muestra) | 98 → 1 |
| · búsquedas pgvector | 6 281 | 1 724 | 42 → 43 |
| Planificación | 7 571 | 4 875 | 12 → 12 |
| · recuperación por concepto | 3 675 | 1 472 | |
| · LLM marco / selección | 1 835 / 1 855 | 1 595 / 1 768 | 12 / 12 |
| Enriquecimiento RAG | 1 783 | 0 | traza en segundo plano |
| BCRPData | 297 | 205 | 19 → 18 |
| Informe del analista (documentos + LLM) | 7 621 | ~2 820 | |
| · documentos del informe | 5 708 | 1 077 (en paralelo con el contexto web) | |
| · LLM informe | 2 031 | 1 713 | |

| Medición (12 preguntas) | Respuesta p50 | Respuesta p95 | Informe listo p50 / p95 |
|---|---:|---:|---:|
| Antes, informe síncrono (1.ª medición) | 17,7 s | 20,6 s | — |
| Antes, informe síncrono (2.ª medición, red más lenta) | 20,9 s | 33,9 s | — |
| Después, informe síncrono | **8,0 s** | 14,0 s | — |
| Después, informe diferido: tiempo hasta los gráficos | **5,1 s** | 12,7 s | 8,3 s / 15,3 s |
| Después, diferido, misma muestra repetida (cachés calientes) | 3,2 s | 6,4 s | 6,1 s / 9,2 s |

En modo diferido la respuesta es casi solo planificación (dos llamadas al LLM + una
búsqueda en paralelo); el p95 lo fija la primera consulta del proceso (panorama `d1_01`,
17 s, con varios conceptos). Con la muestra repetida el marco y los datos salen de caché y
solo queda la llamada de selección. Costo OpenAI de los perfiles: 0,011 USD por pasada
(sin cambio de tokens: las cachés solo evitan llamadas repetidas).

## 5. Calidad y latencia en la evaluación de desarrollo (detalle_v1, LLM)

Comando (desde la raíz; caché de periodos aislada, presupuesto 0,35 USD por corrida):
`run_detalle.py ejecutar --etiqueta <e> --modo llm --conjunto detalle_v1 --cache-periodos aislada`.
La base se ejecutó con una copia sin modificar de `acd4731` (backend + evaluation extraídos con
`git archive`), por eso su archivo lleva el sufijo del HEAD de la rama; las dos corridas
comparadas se hicieron una tras otra, sin otras cargas. El arnés usa el modo síncrono.

| | Base `perf_base_llm` | Optimizado `perf_llm` |
|---|---|---|
| Archivo (`evaluation/results/`, no versionado) | `detalle_v1_perf_base_llm_20261018-082206_fbe97c8` | `detalle_v1_perf_llm_20261018-083450_fbe97c8` |
| Respondidas | 60/60 | 60/60 |
| Acierto de serie | 55/60 | 56/60 |
| Acierto de serie principal | 51/60 | 50/60 |
| Cobertura multi-serie | 10/10 | 9/10 |
| Series suficientes | 14/19 | 14/19 |
| Periodo correcto | 18/18 | 18/18 |
| Tipo correcto | 51/53 | 51/53 |
| Vistas 3–6 | 60/60 | 60/60 |
| Relacionales si ≥ 2 series | 20/20 | 19/20 |
| Cifras incorrectas (gráficos / descripciones) | 0/9 897 · 0/1 242 | 0/12 888 · 0/1 272 |
| **Latencia p50 / p95** | **17,1 s / 20,2 s** | **10,0 s / 14,2 s** |
| Costo OpenAI estimado | 0,068 USD | 0,068 USD |

Comparación pareada (`detalle_v1_comparacion_perf_base_llm_vs_perf_llm_20261018-083514`):
ninguna métrica cambia de forma significativa (McNemar con Holm, p = 1,0 en todas); 4 pares
discordantes en total: mejoran `d1_05` (serie) y `d1_03` (series suficientes); empeora
`d6_10` («PBI, inflación y tasa de referencia en los últimos cinco años»: 4 banderas).

Es ruido del LLM de selección, no efecto de los cambios:

- Entre dos corridas del MISMO código base (`…074605_acd4731`, preguntas con LLM operativo,
  y `…082206`) cambian 7 planes y 5 preguntas en alguna bandera, incluidas `d1_03` y `d1_05`
  en sentido contrario.
- `d6_10` repetida con ambos códigos (mismo marco, mismos tres conceptos): base 6 de 13 veces
  el plan esperado (`PN01728AM, PN01273PM, PD04722MM`) y el resto PBI en USD e IPC anual
  (`PM40026BA, PM05217PA, …`); optimizado 2 de 11. Al registrar el prompt EXACTO de la
  selección en 3 + 3 repeticiones, los mismos prompts (mismo hash) aparecen en ambas
  versiones y producen la misma elección en ambas: la variación nace aguas arriba (marco y
  embeddings de OpenAI no son deterministas) y la etapa de selección recibe entradas idénticas
  con uno u otro código. La diferencia de proporciones no es significativa (Fisher, p ≈ 0,2). Las
  búsquedas vectoriales nuevas devuelven exactamente los mismos documentos que las antiguas.

La latencia del arnés (10,0 s) es algo mayor que la del perfil síncrono (8,0 s) porque el
arnés usa la audiencia «profesional» (informes más largos) y la sesión arranca sin precalentar
el pool. La primera corrida base del día (`…074605_acd4731`) se descartó para la comparación:
la red estuvo degradada (latencias de hasta 55 s) y en las últimas 6 preguntas OpenAI no
respondió (cortocircuito abierto: planificación e informe locales).

## 6. Riesgos y límites

- Los informes diferidos viven en memoria del proceso: con varios procesos de uvicorn el
  `GET` debe llegar al mismo proceso (afinidad de sesión) o habría que moverlos a la BD.
  Un reinicio pierde los informes pendientes (el cliente muestra el aviso).
- Las cachés (marco, embeddings, BCRP) son por proceso y con caducidad; una revisión de
  datos del BCRP puede tardar hasta 6 h en verse (`BCRP_CACHE_TTL_S` lo ajusta; 0 la apaga).
  `FRAME_CACHE_TTL_S=0` apaga la caché de marcos.
- El pool mantiene hasta 10 conexiones al pooler de Supabase; si el pooler las corta, el
  ping (inactivas) y `run_with_retry` (lecturas) las reemplazan; una escritura de traza que
  falle se pierde como antes (es en segundo plano y nunca afecta la respuesta).
- Scripts que llaman varias veces a `asyncio.run` registran avisos al descartar conexiones
  del bucle anterior (inofensivos).
- La consulta estructurada (`POST /report`) sigue siendo síncrona.

## 7. Variables de entorno nuevas (todas opcionales)

| Variable | Defecto | Uso |
|---|---|---|
| `DB_POOL` | — | `null` restablece NullPool |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | 5 / 5 | tamaño del pool |
| `DB_POOL_RECYCLE_S` | 1800 | edad máxima de una conexión |
| `DB_POOL_PRE_PING` | `idle` | `idle`, `always` o `off` |
| `DB_POOL_PING_IDLE_S` | 30 | inactividad que dispara el ping |
| `DB_POOL_WARM` | 4 | conexiones abiertas al arrancar |
| `BCRP_CACHE_TTL_S` / `BCRP_CACHE_NODATA_TTL_S` | 21600 / 900 | caché de BCRPData |
| `BCRP_MAX_CONCURRENCY` | 4 | peticiones simultáneas a BCRPData |
| `FRAME_CACHE_TTL_S` / `FRAME_CACHE_MAX` | 3600 / 256 | caché del marco del LLM |
| `RAG_EMBED_CACHE_TTL` / `RAG_EMBED_CACHE_MAX` | 21600 / 1024 | caché de embeddings |
| `OPENAI_KEEPALIVE_S` | 90 | keep-alive del cliente OpenAI |
| `REPORT_JOB_TIMEOUT_S` / `REPORT_JOB_TTL_S` | 90 / 900 | informe diferido |

## 8. Reconstrucción del índice HNSW de `rag_documents` (2026-10-20)

Rama `mejora-rag-fuentes`, commit `e7b695a` (fuentes documentales oficiales). Se cita aquí
para la reproducibilidad de cualquier medición de recuperación densa de series que cruce
esta fecha.

- **Qué cambió**: `ix_rag_documents_embedding_hnsw` (pgvector 0.8.2, `vector_cosine_ops`)
  se reconstruyó con `m = 16, ef_construction = 200`. Antes tenía `m = 16,
  ef_construction = 64`. Las filas y el esquema de `rag_documents` quedaron igual que
  antes (glossary 22, methodology 7, series 16 922). `hnsw.ef_search` sigue en 40 (el
  valor por defecto).
- **Cuándo**: 2026-10-20, entre las 03:41 y las 04:35 UTC aprox. En esa ventana:
  1. se insertaron 2 261 fragmentos del INEI en `rag_documents` (03:41–03:59);
  2. se movieron a la tabla nueva `rag_fuentes` y se borraron de `rag_documents`,
     seguido de `VACUUM (ANALYZE) rag_documents`;
  3. un `REINDEX` con los mismos parámetros (64) y, después, la reconstrucción con 200.
- **Por qué**: con los fragmentos dentro del grafo, la búsqueda filtrada por
  `doc_type = 'series'` (el HNSW filtra después de recorrer el grafo, con `ef_search` 40)
  devolvía 0 series en 3 de 30 consultas de prueba. Tras sacarlos, el grafo reparado por
  el VACUUM y uno reconstruido de cero con `ef_construction = 64` tenían peor recall que el
  original: el índice nuevo con 64 daba recall@10 = 0,71 (consultas como «inflación» o
  «liquidez en soles» recibían 0 de los 10 vecinos exactos). Con 200, el grafo queda bien
  conectado. `app/core/db.py` usa ahora 200 para instalaciones nuevas.
- **Control de recall** (30 consultas de prueba de una palabra o frase del dominio;
  recall@10 de `retrieve(doc_types=["series"], k=50)` frente a la búsqueda exacta
  `ORDER BY distancia + 0`, mismo embedding):

  | Estado del índice | recall@10 |
  |---|---:|
  | Original (antes del 2026-10-20) | 0,93 |
  | Con los 2 261 fragmentos del INEI dentro | 3 consultas con 0 series |
  | Reconstruido con `ef_construction = 64` | 0,71 |
  | **Reconstruido con `ef_construction = 200` (actual)** | **0,96** |

  Los rankings individuales cambiaron frente al original: hay mejoras («precio del oro»
  4 → 9 de 10, «demanda interna» 6 → 10) y empeoramientos («importaciones de bienes de
  capital» 8 → 2, «pesca» 10 → 6). Las mediciones de recuperación de series anteriores y
  posteriores a esta ventana no son directamente comparables.
- **Desde entonces**, los fragmentos de documentos oficiales viven SOLO en `rag_fuentes`
  (búsqueda exacta y sin índice vectorial; ver `app.core.models.RagFuente`), así que la
  ingesta de documentos ya no toca el grafo de las series.
