# Dependencias estáticas del planificador (auditoría)

Inventario de las listas, diccionarios y archivos de datos escritos a mano que quedan en
`backend/app`, `backend/data` y `frontend/src` tras la reestructuración del planificador
por etapas (rama `mejora-rag`, worktree del agente). Cada elemento se clasifica en:

1. **Conocimiento del mundo** (quién gobierna, fechas de eventos, qué ciudad pertenece a
   qué departamento…) → **eliminado** y delegado al LLM (con búsqueda web cuando el hecho
   puede ser reciente) o al catálogo.
2. **Derivable del catálogo BCRP** (16 922 series con categoría → grupo → serie, columna
   Geografía RE/PE, unidad, frecuencia, cobertura) → **se calcula al arrancar**.
3. **Constantes del idioma** (meses, ordinales, números en palabras, palabras vacías,
   pistas lingüísticas) → **se mantienen**: describen el español, no el mundo.
4. **Configuración calibrada o decisión de producto** (guardia de dominio, umbrales,
   textos de interfaz) → **se mantiene** (o se deriva parcialmente), con su motivo.

## Flujo resultante

```
pregunta → guardia de dominio → [1] QueryFrame (LLM con JSON Schema estricto | reglas)
         → periodo: reglas del idioma | entidad → LLM + búsqueda web → caché con caducidad
         → [2] recuperación por concepto (BM25 + denso, RRF; filtros de metadatos;
               tema → categoría → grupo → serie; familias RE por departamento)
         → [3] selección (LLM restringido a las candidatas | ranker de metadatos)
         → [4] validación (códigos, cobertura, tipo de análisis) → gráficos e informe
```

Módulos: `app/nlq/frame.py`, `temporal.py`, `retrieval_plan.py`, `selection.py`,
`validation.py`, `commodities.py`; `llm_orchestrator.py` queda como cliente OpenAI +
orquestación de las etapas.

## 1. Conocimiento del mundo — eliminado

| Elemento (antes) | Qué contenía | Ahora |
|---|---|---|
| `backend/data/gobiernos_peru.json` | 12 gobiernos con fechas; «José Jerí, en curso» | **Eliminado.** `temporal.find_entity_period_expression` reconoce la *forma* («durante el gobierno de …», «desde que asumió …», «durante la pandemia») y `temporal.resolve_entity_period` pide las fechas al LLM con la herramienta `web_search` (obligatoria), exige fuentes y guarda el resultado en caché (tabla `entity_period_cache` o `data/cache/periodos_entidades.json`, 30 días; 3 días si el periodo sigue en curso). Sin LLM ni caché se pregunta el rango. |
| `query_planner.detect_presidential_period`, `presidential_periods_for_prompt`; bloque `<<GOBIERNOS>>` del prompt | Tabla de gobiernos para reglas y prompt | **Eliminados.** El prompt de comprensión (`frame.FRAME_SYSTEM`) no lleva entidades ni códigos; pide copiar la expresión literal. |
| Prompt del planificador: «pandemia → 2020-03 a 2021-12», «pospandemia → 2022–2023» | Fechas de eventos | **Eliminado** (se resuelven por la API con fuentes). |
| `web_context`: nombres de presidentes en `broad_topics`, `_TOPIC_QUERIES` | Señales y consultas web fijas | **Eliminados**; la búsqueda usa la expresión de periodo detectada. |
| `geography._DEPARTMENTS` (alias de capitales: Huancayo→Junín, Trujillo→La Libertad, Chimbote, Iquitos, Tarapoto…) | Geografía administrativa | **Eliminado.** Departamentos derivados del catálogo (ver §2). Una ciudad ya no se convierte en departamento por regla (p. ej. «IPC de Huancayo» ya no busca series de Junín); con LLM, la comprensión devuelve el departamento y se valida contra el catálogo. |
| `geography._QUERY_TYPO_FIXES` (cbre→cobre, zin→zinc…) | Typos fijos | **Eliminado** (corrección genérica contra el vocabulario del catálogo en `typos.py`; el LLM normaliza el resto). |
| `nlq_vocabulario.json` → `temas` (9 temas con frases, categorías y conceptos) | Qué series forman el panorama de «mercado laboral», «finanzas públicas», etc. | **Eliminado.** Un tema se resuelve por la jerarquía del catálogo (`retrieval_plan.theme_series`: categoría/grupo → serie de referencia del cuadro) y, con LLM, la comprensión marca `es_tema` y reformula el tema. |
| `query_themes.py`, `indicators.py`, `comparison_resolver.py`, `regional_groups.py` y la cadena de planificadores especiales de `llm_orchestrator.py` | Atajos por caso | **Eliminados**; sus casos se expresan como calificadores del concepto (lectura cotización/producción, desglose regional, departamento, tema). |
| Prompt antiguo con ejemplos de series («la variación del IPC de Lima para inflación», «tipo de cambio interbancario para el dólar») | Preferencias escritas a mano | **Eliminado**: la selección recibe candidatas con metadatos y una regla general («serie agregada de referencia, nacional, mensual, vigente»). |

## 2. Derivable del catálogo — calculado al arrancar

| Elemento | Derivación |
|---|---|
| Departamentos del Perú (`geography._departments`) | Tramos «… - Lugar» de nombres de series RE presentes en ≥ 10 grupos regionales y que además nombran un grupo regional («… de Arequipa»). Da 25 (24 departamentos + Callao) con la grafía del catálogo. |
| Productos con cotización y producción (`series_ranker.dual_reading_products`), productos con familia regional (`regional_products`) | Nombres «Producto - …» en grupos de cotizaciones / producción / familias RE (ya existía). |
| Productos con precio internacional en la guardia (`domain_guard._commodity_price_re`) | Antes lista fija de 15 productos; ahora `quote_products()` del catálogo. |
| Frases de tema de la guardia (`domain_guard._catalog_theme_phrases`) | Etiquetas de «Categoría de serie» con ≥ 2 palabras (ya existía; se quitó la parte que venía de la lista de temas). |
| Frases del catálogo (`series_ranker` bigramas) | Pares contiguos en nombres, grupos y ahora también categorías («mercado inmobiliario»). |
| Cuadros de referencia de un tema (`retrieval_plan._headline_heads`) | Grupo de la serie de referencia de cada concepto del panorama: un tema se muestra primero por esos cuadros (p. ej. el PBI por sectores para un sector). |
| Serie cabecera de un cuadro (`retrieval_plan._group_headline`, `_group_items`) | Serie con sub-ítems o la primera publicada; rubros de primer nivel del cuadro. |

## 3. Constantes del idioma — se mantienen

| Elemento | Motivo |
|---|---|
| `temporal`: `MONTHS_ES`, `ORDINALS`, `NUMBER_WORDS`, `DECADE_WORDS`; pistas de entidad `_POLITICAL`, `_EVENTS`, `_PREP` | Meses, ordinales, números y décadas en palabras; sustantivos que marcan un periodo («gobierno», «pandemia», «fenómeno») sin fechas ni nombres. |
| `series_ranker`: `_STOPWORDS`, `_MONTHS`, `_FREQ_WORDS`, `_FREQ_PHRASES` («día a día», «mes a mes»), `_PCT_WORDS`, regex de moneda, `_PCT_GDP_RE`, `_PARTICIPLE_RE` (participio → sustantivo en «-ción») | Morfología y léxico del español. |
| `frame`: relación (comparar/correlacionar/rezago), forma de pregunta general, relleno | Construcciones del idioma. |
| `commodities`: pistas de lectura («precio», «cotización», «producción», «por regiones») | Cómo pide el usuario una u otra lectura. |
| `clarification_policy`, `query_planner._OVERVIEW_PATTERNS`, `validation._GENERIC_WORDS`, `geography._ARTICLES`, mapas de meses de `bcrp_client`/`date_utils`, léxicos de `feedback_sentiment` | Idioma / formato de fechas de BCRPData. |
| `nlq_vocabulario.json`: `equivalencias`, `sinonimos`, `palabras_genericas`, `marcadores_agregado` | Vocabulario coloquial → palabras del catálogo para el modo **sin LLM** (con LLM la comprensión reformula). Añadidos en esta rama (informados por los conjuntos de desarrollo, documentado como riesgo de sobreajuste): `laboral`, `energetico`, `banco(s)`, participios («extraído», «generada»), «ha estado». |

| Rama `mejora-plan` (ver `docs/analisis_errores_plan.md`): `frame._PCT_GDP_RE` («como % del PBI» es tipo de valor), `series_ranker._AGENT_RE` (adjetivo agente «constructora» ≈ «construcción»), `domain_guard._FALSE_FRIENDS` + «manera», `domain_guard._LABEL_GENERIC` (palabras de etiqueta demasiado genéricas para nombrar un tema) | Morfología y construcciones del español. Lo derivado del catálogo en esa rama (miembros de un desglose con «Total», pares de palabras de etiquetas de categorías y grupos, cuadros de cotizaciones) se calcula al arrancar. |

## 4. Configuración calibrada o de producto — se mantiene

| Elemento | Motivo |
|---|---|
| `domain_guard`: temas fuera de alcance, temas ajenos, países extranjeros, raíces fuertes/débiles, `OOD_RAG_DISTANCE` | Guardia de seguridad calibrada con el golden set (dev). Los países son una lista cerrada de seguridad, no datos que el plan use. En esta rama se añadieron raíces (`finanz`, `laboral`, `productiv`, `divisa`, `inmobiliari`, `bursatil`, `agro`, `energ`) que antes cubría la lista de temas eliminada. |
| `nlq_vocabulario.json` → `panorama` (6 conceptos) y `pais_propio` | Decisión de producto: qué muestra el panorama macro **sin LLM**. Con LLM la comprensión lista los indicadores. |
| `rag_corpus.GLOSSARY`, `METHODOLOGY` | Corpus documental curado que el RAG recupera (contenido, no reglas de enrutamiento). Incluye hechos institucionales estables (meta de inflación 2 %); candidato a moverse a la BD como documentos editables. |
| `display_labels._MACRO_HINTS`, `economist_analyst.AUDIENCE_SPECS`, constantes de gráficos | Textos pedagógicos e interfaz por perfil. |
| `web_context._PUBLISHER_NAMES` | Nombre legible de medios por dominio (cosmético). Candidato a eliminar: mostrar el dominio. |
| `metadata_catalog.HEADER_FIELD_HINTS` | Formato de columnas del CSV del BCRP. |
| Pesos del ranker (`series_ranker`), `CONFIDENT_COVERAGE`, `DOMINANCE_MARGIN` | Calibración del ranker de metadatos (modo sin LLM y orden de candidatas). |

## Frontend (`frontend/src`)

Solo constantes de interfaz (colores, tamaños, pestañas, ejemplos de preguntas del
asistente). El glosario (`lib/glossary.ts`) y las etiquetas legibles
(`lib/friendlyLabels.ts`) ya vienen del backend. No hay conocimiento del mundo.

## Datos generados por la API (no estáticos)

- `entity_period_cache` (BD) / `backend/data/cache/periodos_entidades.json` (ignorado por
  git): periodos resueltos por el LLM con búsqueda web, con fuentes y fecha de caducidad.
  Desde la versión 2 del resolvedor (`temporal.RESOLVER_VERSION`, parte de la clave) se
  hacen dos consultas web independientes en paralelo y se acepta el periodo solo si las
  fuentes citadas coinciden (± 1 mes, por mayoría), la búsqueda consultó ≥ 2 dominios
  distintos y ambas consultas coinciden; «desde que…» y «el actual…» tienen el fin
  abierto (hoy) y un «actual» ya terminado se rechaza. Lo no verificado se recuerda 12 h
  sin fechas y termina en una pregunta por el rango. Las entradas de la versión anterior
  no se borran: dejan de leerse y caducan solas.
