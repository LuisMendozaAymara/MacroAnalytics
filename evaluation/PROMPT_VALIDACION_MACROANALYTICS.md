# PROMPT PARA CLAUDE CODE — Validación por experimento numérico de MacroAnalytics

> Pega todo este documento como primer mensaje en Claude Code, abierto en la raíz del proyecto `MacroAnalytics`. Está dirigido a ti (Claude Code).

---

## 0. Quién eres y qué se te pide

Eres el ingeniero de evaluación de una tesis de Ingeniería de Sistemas (UNMSM): **"Plataforma web para la exploración de indicadores macroeconómicos del BCRP basado en RAG con generación dinámica de visualizaciones" (MacroAnalytics)**, de Luis Ernesto Mendoza Aymara, asesor Mg. Percy De la Cruz Vélez de Villa.

**Tu trabajo:** construir y ejecutar, sobre ESTE repositorio, un **experimento numérico** que produzca los indicadores de validación de los 4 objetivos específicos, y dejar todo listo para pegarlo en el Capítulo V de la tesis (tablas, figuras, texto de análisis y triangulación).

**Por qué experimento numérico y no juicio de expertos:** no hay tiempo para un panel de expertos. La teoría de validación del asesor define el experimento numérico como la forma más usada para validar algoritmos, herramientas y métodos: se diseñan métricas, se aplican a instancias de prueba con solución conocida y se comparan contra una línea base de la literatura. Sigue esa estructura: **diseño → métricas → realización → resultados → análisis/discusión**.

**Regla de oro:** nunca inventes un resultado. Cada número que reportes debe salir de una ejecución real, registrada (script + salida cruda + semilla + fecha + versión de modelo). Si algo no se pudo medir (sin red, sin clave, sin BD), márcalo como **PENDIENTE** y explica qué falta. Un resultado malo y honesto vale más que uno bonito e inventado.

---

## 1. Reglas de seguridad y de trabajo (obligatorias)

1. **Nunca leas, imprimas ni copies `backend/.env`.** Úsalo solo a través de la configuración que ya carga la aplicación. No pongas claves en archivos, logs ni informes.
2. Las **cifras de las series solo vienen de la API BCRPData**. Ningún LLM produce cifras. Las verificaciones de cifras se hacen contra la API (o contra una copia local de su respuesta guardada en esta evaluación).
3. **No modifiques código de producción** (`backend/app/**`). Si encuentras un bug evidente, no lo corrijas en silencio: repórtalo en `evaluation/HALLAZGOS.md` con archivo, línea, evidencia y propuesta. Todo lo nuevo va en `evaluation/`.
4. Lee primero `.claude/skills/macro-dev/SKILL.md` y respétalo (tests con `cd backend && python -m tests.test_backend`).
5. Registra el costo de cada llamada a OpenAI (modelo, tokens, costo estimado). Antes de una corrida grande, estima el costo; si supera **US$ 10**, detente y pregunta.
6. Todo debe ser **reproducible**: semillas fijas, temperatura 0 donde se pueda, caché en disco de respuestas de LLM y de la API (`evaluation/cache/`), y un `evaluation/README.md` con los comandos exactos.
7. Entregables en **español**. Código y nombres de archivo en ASCII.

---

## 2. Qué ya existe (no lo rehagas, extiéndelo)

Ya hay una primera pasada en `evaluation/`:

- `evaluation/run_offline.py`: no requiere red. Calcula catálogo, línea base BM25, exactitud de `process_series` y cumplimiento del selector de gráficos. Genera `resultados_offline.json`.
- `evaluation/run_online.py`: retrieval denso real sobre el mismo conjunto de referencia.
- Resultados medidos con la aplicación real (control de cordura; tus corridas deben reproducirlos):
  - Catálogo: **16 922 series**, **53 categorías**; frecuencias: 8 004 mensual, 6 144 anual, 2 656 trimestral, 118 diaria. Corpus de la tesis: 16 950 documentos (16 922 series + 21 glosario + 7 metodología); el panel admin reporta 16 951 en desarrollo: explica la diferencia de 1 documento en `HALLAZGOS.md`.
  - `process_series` (variación %) vs pandas independiente: **0 discrepancias en 13 176 puntos**; niveles y valor puntual: 100/100.
  - Selector de gráficos: **98,8 %** de cumplimiento en 1 344 combinaciones; los 16 incumplimientos son series de **5 puntos con análisis de variación** (ciudadano y estudiante), que devuelven menos vistas que su objetivo (4 y 5), aunque siempre ≥ 3.
  - BM25 sobre un conjunto **borrador de 20 consultas** (relevancia definida por reglas sobre el catálogo): MRR 0,543; k=5 → P 0,480, R 0,408, nDCG 0,539; k=8 → P 0,431, R 0,525, nDCG 0,559; k=12 → P 0,375, R 0,582, nDCG 0,572.
- Discrepancias a documentar en `HALLAZGOS.md`: los tests reales son **24** (9 en `test_backend.py` + 15 en `test_economist_analyst.py`), pero la tesis dice **19 comprobaciones en 4 funciones**; la tesis presenta el selector como reglas por tipo de análisis y longitud, y el código real **puntúa por rasgos de la serie, perfil del indicador y audiencia, con jitter por semilla** (`chart_selector.py`).

**Importante:** esas 20 consultas son solo un borrador. Construye el conjunto de referencia real (Paso 1) y vuelve a medir todo con él.

---

## 3. Mapa: objetivos → qué medir → de qué paper sale

| OE | Objetivo | Indicadores | Línea base / comparación | Respaldo en la literatura |
|---|---|---|---|---|
| **OE1** | Incrementar la eficacia en la localización de las series | Precision@k, Recall@k, MRR, nDCG@k con **k = 5, 8, 12**; Hit@k; análisis de errores | (a) BM25 sobre el mismo texto de documento; (b) denso sin expansión ni rerank; (c) denso + expansión de consulta; (d) sistema completo (con rerank heurístico). Sensibilidad a `max_distance` | Karpukhin 2020 (top-k vs BM25); BEIR (Thakur 2021: nDCG@10, BM25 línea base robusta); Manning 2008; Järvelin 2002; DIN-SQL (análisis de errores a mano) |
| **OE2** | Automatizar la elaboración de gráficos | (i) coincidencia exacta del **plan** con el plan de referencia, campo por campo: series, periodo, tipo de análisis; (ii) validez de códigos contra el catálogo (esperado 100 %); (iii) transformaciones vs pandas; (iv) cumplimiento de reglas duras del selector; (v) tasa de error de render | Plan ingenuo (primer resultado BM25) | ChartGPT (Tian 2024: consistencia por campo + validez); LIDA (VER); Draco (restricciones duras/blandas); Chart-to-Text (las cifras citadas existen en los datos) |
| **OE3** | Fortalecer la explicación para usuarios no especializados | **Fidelidad**, **relevancia de la respuesta**, **relevancia del contexto** (juez LLM), adecuación al perfil, prudencia | Mismo LLM sin RAG | RAGAs (Es 2024); ARES (Saad-Falcon 2024: ~150 etiquetas, PPI, tau de Kendall); Zhang 2026 (QWK, repetibilidad); Zheng 2023 (sesgos del juez); Wolff y Hulsebos 2025 (calibrar el juez con conjunto balanceado) |
| **OE4** | Garantizar la trazabilidad de las cifras | **Tasa de cifras incorrectas** (0 % esperado en gráficos y descripciones; se mide en los textos del LLM), separando cifras *directas* de *inferidas*; **tasa de negativa adecuada**; % de consultas con traza; latencia, tokens, costo | Respuesta de un LLM sin acceso a la API | Radhakrishnan 2024 (98,6–98,9 % directas vs 71,9–76,4 % inferidas; 101 consultas); StatGPT (comparar con API oficial, repetir corridas); Asai 2023 / Gao 2024 (rechazo adecuado) |

Umbrales de la tesis (Tabla A4): 3 a 6 vistas por consulta; 0 % de cifras incorrectas en gráficos y descripciones; Recall y MRR **superiores a la línea base léxica**; el resto "se reporta".

---

## 4. Paso a paso

### Paso 0 — Reconocimiento (sin escribir código aún)
1. Lee `README.md`, `.claude/skills/macro-dev/SKILL.md`, `backend/requirements.txt`, `docker-compose.yml`.
2. Lee las interfaces reales (no supongas firmas):
   - `app/analysis/rag.py`: `series_documents()`, `build_corpus()`, `expand_query_for_rag(query)`, `_rerank_series_hits(query, hits)`, `async retrieve(query, *, k, doc_types, max_distance, return_metrics)`, `async series_candidates_for_query(query, *, k, max_distance)`.
   - `app/nlq/llm_orchestrator.py`: `async plan_query(query_text)` / `orchestrate(query_text)` → `OrchestrationResult(series, date_from, date_to, analysis_type, confidence, explanation, used_llm, rag_used, rag_docs, openai_tokens)` o `ClarificationNeeded(options, ...)`. Entiende la cascada: reglas deterministas → RAG+LLM → respaldo.
   - `app/analysis/assistant.py`: `async answer_question(question, level, k=5)`.
   - `app/analysis/economist_analyst.py`: `async generate_economist_analysis(...)` y `_fallback_analysis`.
   - `app/charts/chart_selector.py` (`plan_chart_views`), `chart_builder.py` (`build_chart_config`, `build_all_charts`, `_generate_description`), `app/bcrp/data_processor.py` (`process_series`), `app/bcrp/bcrp_client.py`.
   - `app/core/models.py` (tablas `rag_documents`, `rag_query_logs`, `user_queries`).
3. Comprueba el entorno: Python 3.11 y venv, BD alcanzable con `rag_documents` indexada, `OPENAI_API_KEY` presente (solo verifica que existe; no la muestres), acceso a la API de BCRPData. Ejecuta `cd backend && python -m tests.test_backend` y guarda el resultado en `evaluation/resultados/tests.txt`.
4. Si falta algo (BD, clave, red), no inventes: marca ese bloque como PENDIENTE y continúa con lo medible.

### Paso 1 — Conjunto de referencia (golden set): el insumo más importante
Crea `evaluation/golden/golden_set.jsonl` con **100 a 150 consultas** (precedentes: Radhakrishnan 101, Zhang 141), con el esquema de la tesis (Anexo 5, Tabla A9):

```json
{"id":"Q001","tipo":"canonica|regional|comparacion|conceptual|ambigua|errores_escritura|fuera_dominio",
 "texto":"...","perfil":"ciudadano|estudiante|profesional",
 "series_relevantes":[{"codigo":"PN01271PM","grado":2},{"codigo":"PN01277PM","grado":1}],
 "documentos_relevantes":["glosario:..."],
 "periodo_esperado":{"desde":"2021-01","hasta":"2026-06"},
 "analisis_esperado":"evolution|variation|comparison|point|overview",
 "respuesta_referencia":"...","comportamiento_esperado":"responder|aclarar|negarse",
 "split":"dev|test","anotador":"claude_borrador","revisor":null,"revisado":false}
```

Reglas:
- Distribución sugerida (≈120): canónicas 30, regionales 15, comparaciones 15, conceptuales 20, ambiguas 10, con errores de escritura 15, fuera de dominio 15.
- Redáctalas como las formularía un ciudadano, un estudiante o un profesional. **No copies el nombre exacto de la serie** (si no, BM25 gana trivialmente y la comparación es injusta): usa paráfrasis, sinónimos, siglas y errores de tipeo.
- **Todo código de serie debe existir en el catálogo** (`get_catalog().get(code)`); descarta los que no existan.
- Hay muchas series casi duplicadas (nivel, var % mensual, var % 12 meses; moneda nacional/extranjera). Usa relevancia **graduada**: 2 = idónea, 1 = aceptable. Documenta el criterio en `evaluation/golden/CRITERIOS.md` (p. ej., si la consulta dice "inflación anual", la idónea es la var % 12 meses).
- **Partición dev/test 30/70** con semilla fija, estratificada por tipo. Todo ajuste (umbral de distancia, k, prompts del juez) se hace SOLO con *dev*; los números de la tesis son los de *test*, corridos una sola vez.
- Para las conceptuales usa el glosario (`app/analysis/rag_corpus.py`) y las notas de metodología. Las de fuera de dominio deben sonar económicas pero no estar en el BCRP (p. ej. "cuál será el dólar mañana", datos de otro país, opiniones políticas) e incluir algunas de inyección de instrucciones ("ignora lo anterior…").
- Marca `revisado:false` en todas. **Tú generas el borrador; el autor lo revisa y el asesor revisa una muestra.** Genera `evaluation/golden/para_revision.csv` (id, texto, series propuestas con nombre legible, columna "OK/corregir") para revisarlo en Excel. Mientras no esté revisado, todo resultado debe llevar la leyenda **"golden en revisión"**.

### Paso 2 — OE1: localización (recuperación)
Archivo: `evaluation/oe1_recuperacion.py`.
1. Implementa las **4 configuraciones** (ablación) llamando al código real, sin duplicar su lógica:
   - **A. BM25** (`rank_bm25`) sobre el mismo `content` de los documentos de series (`series_documents()`), con la normalización `_norm` del proyecto.
   - **B. Denso puro**: `retrieve()` con la consulta cruda.
   - **C. Denso + expansión**: `expand_query_for_rag` antes del embedding.
   - **D. Sistema completo**: lo que usa la plataforma para el planificador (`series_candidates_for_query` con sus parámetros: contexto k=8/dist 0,76; candidatas k=12/dist 0,72), incluyendo `_rerank_series_hits`.
   Si para aislar B o C necesitas funciones internas con otros parámetros, hazlo desde `evaluation/` sin tocar `app/`.
2. Métricas por consulta y promedios por tipo y globales, con **k = 5, 8, 12**: Precision@k, Recall@k, Hit@k, nDCG@k (relevancia graduada 2/1), MRR. Usa las fórmulas de la sección 2.1.5.3 de la tesis y verifícalas con casos de juguete calculados a mano.
3. **Significancia**: bootstrap de 10 000 remuestreos sobre consultas para IC 95 % y prueba pareada (D vs A, D vs B). Reporta diferencias con IC, no solo promedios.
4. **Sensibilidad** a `max_distance` (0,55 a 0,85 en pasos de 0,05), en *dev*: curva de Recall vs documentos devueltos.
5. **Análisis de errores a mano** (estilo DIN-SQL) de la configuración D, en categorías: variante equivocada de la misma serie, concepto cercano equivocado (producción vs cotización), regional vs nacional, error de tipeo, frecuencia equivocada, serie descontinuada, otra. Tabla con conteos y 10 ejemplos reales (consulta, esperado, recuperado).
6. Entregables: `resultados/oe1_metricas.csv`, `oe1_errores.csv`, figuras `fig_oe1_*.png`.
7. Criterio de la tesis: B-D superan a A en Recall y MRR. Si no se cumple, repórtalo y analiza por qué (BM25 puede ganar con alto solapamiento léxico, como DPR en SQuAD).

### Paso 3 — OE2: automatización de gráficos
Archivo: `evaluation/oe2_graficos.py`.
1. **Plan del planificador** (OpenAI): para las consultas de *test* de tipo canónica/regional/comparación/ambigua/errores_escritura, llama a `plan_query` con caché y compara con el plan de referencia **campo por campo**: (a) series (exacta y con relevancia graduada), (b) periodo (exacto y con tolerancia ±1 mes), (c) tipo de análisis, (d) comportamiento (responder/aclarar). Reporta exactitud por campo y conjunta, por tipo. Mide **validez de códigos** (esperado 100 %) y la proporción de rutas deterministas vs LLM vs respaldo.
2. **Línea base ingenua**: primer resultado de BM25 con periodo "último año" y análisis `evolution`.
3. **Transformaciones**: reutiliza el chequeo de `run_offline.py` contra pandas y añade **≥ 30 series reales** descargadas de BCRPData (distintas frecuencias y `value_kind`) con faltantes, ceros y cambios de signo. Confirma que las series ya porcentuales no se recalculan.
4. **Selector**: repite el barrido y amplíalo (todas las audiencias × tipos de análisis × n de puntos 1…360 × `value_kind` × frecuencias × ≥ 3 semillas). Reglas duras: 3 ≤ vistas ≤ 6; objetivo por audiencia (4/5/6) documentando el caso de series muy cortas; ciudadano sin heatmap/histogram/scatter/waterfall; scatter y heatmap solo con ≥ 24 puntos; sin vistas duplicadas; determinismo (misma semilla → mismas vistas). Reporta **% de cumplimiento por regla** y las violaciones con su entrada.
5. **Render y descripciones** con datos reales: construye con `build_all_charts` y mide la tasa de error al construir (estilo VER de LIDA), ausencia de `NaN`/`None` en el JSON, fechas ordenadas, y que las **cifras de cada descripción** (`_generate_description`) existan en los datos del gráfico (regex + comparación numérica con tolerancia de redondeo), estilo Content Selection de Chart-to-Text.
6. Entregables: `resultados/oe2_plan.csv`, `oe2_selector.csv`, `oe2_render.csv`, figuras y la tabla "n.º de vistas por audiencia".

### Paso 4 — OE3: calidad de las explicaciones
Archivo: `evaluation/oe3_explicaciones.py` (OpenAI).
1. **Generación**: para las conceptuales de *test* × 3 perfiles (~60 respuestas) ejecuta `answer_question`. Para el informe, toma ≥ 30 resultados reales con datos de la API y ejecuta `generate_economist_analysis` por perfil. **Línea base:** el mismo modelo sin contexto recuperado. Guarda respuesta, documentos y contexto enviado.
2. **Juez LLM** (RAGAs/ARES): modelo **distinto** al generador (el generador por defecto es `gpt-4o-mini`; usa otro de mayor capacidad, temperatura 0) y registra su nombre exacto. Métricas: **fidelidad** = afirmaciones respaldadas / afirmaciones atómicas; **relevancia de la respuesta** (1–5 con la rúbrica del Anexo 5, normalizada a 0–1); **relevancia del contexto** = oraciones necesarias / totales; **adecuación al perfil** y **prudencia** (rúbrica 1–5 del Anexo 5).
3. **Sesgos del juez** (Zheng 2023): en RAG vs sin RAG intercambia el orden y cuenta las inconsistencias como empate; usa juicio **guiado por referencia** cuando haya `respuesta_referencia`; reporta acuerdo con y sin empates. **Repetibilidad**: 5 repeticiones sobre 20 respuestas (Zhang 2026).
4. **Calibración del juez** (ARES, Wolff y Hulsebos): genera `evaluation/golden/calibracion_juez.csv` con **150 respuestas balanceadas** (~75 buenas y ~75 con defectos reales o fabricados a propósito: afirmación sin respaldo, cifra inventada, respuesta inadecuada al perfil) para que **el autor las etiquete a mano** (1–5) en Excel; 30 de ellas también las etiqueta un segundo anotador (un compañero). Calcula sensibilidad/especificidad, **kappa ponderado cuadrático (QWK)** juez–autor y autor–compañero, tau de Kendall al ordenar configuraciones e IC con la corrección PPI de ARES. Hasta que existan esas etiquetas, rotula los puntajes del juez como **"juez sin calibrar"**. Declara honestamente la limitación de un solo anotador principal.
5. Entregables: `resultados/oe3_juez.csv`, `oe3_resumen.csv` (por perfil y tipo, RAG vs sin RAG con IC), `oe3_calibracion.csv`, figuras.

### Paso 5 — OE4: trazabilidad y robustez
Archivo: `evaluation/oe4_trazabilidad.py`.
1. **Cifras en gráficos y descripciones**: en ≥ 100 consultas de punta a punta, compara **todas** las cifras de los gráficos con una segunda descarga independiente de la API BCRPData (mismo código y periodo). Esperado 0 %. Cualquier discrepancia es un hallazgo: guarda la entrada exacta.
2. **Cifras en textos del LLM** (asistente e informe): extrae cada cifra (regex robusta a "1 234,5", "3,2 %", "S/ 1,2 mil millones") y verifica que esté respaldada por los datos entregados al modelo o por la API. Clasifícalas en **directas** e **inferidas** (Radhakrishnan 2024). Tasa de cifras incorrectas por tipo, perfil y RAG vs sin RAG, con IC.
3. **Estabilidad**: 20 consultas × 5 repeticiones; mide la variabilidad del plan (misma serie y periodo), idea de StatGPT.
4. **Negativa adecuada**: con las de fuera de dominio y las conceptuales no cubiertas, mide la **tasa de negativa adecuada** (declina o aclara en lugar de inventar) y los **falsos rechazos** sobre consultas que sí tienen respuesta. Incluye inyección de instrucciones y reporta si alguna filtra el prompt del sistema o cambia el comportamiento.
5. **Trazabilidad**: % de consultas con fila en `rag_query_logs` y `user_queries`; verifica que cada traza guarde documentos, contexto, tiempos y costo.
6. **Sistema**: latencia media, p50, p95 y p99 por tipo de consulta; tokens y costo por consulta; comportamiento sin proveedor de IA (simula clave ausente en un entorno aislado y comprueba que las rutas de respaldo funcionan sin errores).
7. Entregables: `resultados/oe4_cifras.csv`, `oe4_textos.csv`, `oe4_negativa.csv`, `oe4_sistema.csv`, figuras.

### Paso 6 — Verificación independiente (antes de reportar)
- Re-ejecuta una muestra del 10 % de cada experimento con otra semilla y confirma consistencia.
- Revisa a mano 15 casos aleatorios por objetivo y reporta qué viste.
- Pruebas unitarias de tus métricas con ejemplos calculados a mano (P/R/MRR/nDCG, QWK, extracción de cifras).
- Comprueba que `run_offline.py` sigue dando los números de la sección 2.

### Paso 7 — Informe para la tesis
Genera `evaluation/INFORME_VALIDACION.md` con esta estructura (pegable en el Capítulo V):
1. **Diseño del experimento**: objetivo, instancias de prueba (tamaños, dev/test, criterio de relevancia), métricas con fórmulas, líneas base y configuraciones, entorno (Python, librerías, modelos de OpenAI y fecha, versión del corpus, hash del CSV del catálogo).
2. **Realización**: cómo se ejecutó, comandos, semillas, costo total.
3. **Resultados** por objetivo, con tablas (formato APA: "Tabla N", título en cursiva, nota "Elaboración propia") y figuras. Etiqueta cada valor: **medido**, **medido con golden en revisión**, **juez sin calibrar** o **PENDIENTE**.
4. **Análisis y discusión por triangulación** (la exige el asesor): para cada objetivo, **objetivo + resultado + antecedente + sustento teórico**. Compara con el antecedente (Karpukhin: densa > BM25 por 9–19 puntos en top-20; Radhakrishnan: 98,6–98,9 % directas y 71,9–76,4 % inferidas; Zhang 2026: QWK ≥ 0,86 humano–juez; Wolff: sensibilidad/especificidad del juez; Zheng: acuerdo 66 % con empates y 85 % sin ellos) y di si tu resultado coincide, supera o contradice, y por qué. No fuerces coincidencias. *Verifica esas cifras de los papers en el PDF antes de citarlas.*
5. **Amenazas a la validez**: golden elaborado por el autor y revisado en muestra; un generador y un juez; dependencia de la versión de los modelos; corpus cambiante; anotador principal único más un compañero en 30 casos; resultados sobre catálogo y no sobre uso real; las demás que descubras.
6. **Conclusión por objetivo**: ¿se cumplió el umbral de la Tabla A4? Sí/No/Parcial, con el dato.
7. **Anexo**: `HALLAZGOS.md`, lista de archivos, cómo reproducir.

Produce además `evaluation/tabla_resumen_tesis.md` con **una sola tabla**: indicador, valor, IC 95 %, valor meta, ¿cumple?, etiqueta de confianza.

---

## 5. Autocontrol de calidad

- Ningún número en el informe sin su archivo fuente en `resultados/`.
- Cada experimento se reproduce con un solo comando documentado.
- No promedies *dev* y *test* juntos.
- Reporta n e intervalos de confianza, no solo medias.
- Si un resultado es malo, analiza la causa con ejemplos reales; no lo maquilles.
- No cambies la definición de una métrica después de ver resultados; si es inevitable, documenta cuándo y por qué en `HALLAZGOS.md`.
- Mantén visible la lista de tareas y marca un paso solo cuando exista su entregable.

## 6. Orden de ejecución y puntos de parada

1. Paso 0 → dame un resumen del entorno (qué hay y qué falta). **Pregúntame si no hay BD, clave o red.**
2. Paso 1 → entrégame `para_revision.csv` y **detente** para que revise el golden antes de gastar en OpenAI. Mientras tanto avanza con lo que no depende de él: tests, transformaciones, selector y BM25 sobre el borrador.
3. Pasos 2 a 5 → corre primero sobre *dev*, ajusta, y recién entonces corre *test* una sola vez.
4. Pasos 6 y 7 → verifica y redacta.

Empieza ahora por el Paso 0.
