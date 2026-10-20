# Arnés de evaluación de MacroAnalytics (capítulo V de la tesis)

Experimento numérico reproducible que produce los indicadores de OE1–OE4. Todo número del
informe debe salir de una ejecución guardada en `results/` con su procedencia (fecha UTC,
commit, rama, modelos, huella del corpus, hash del catálogo, del golden set y de esta
configuración).

> Estado: **fundación construida** (configuración, métricas probadas, golden set en borrador,
> validador, rúbrica, plantillas). Los scripts `run_oe1.py` … `run_oe4.py`, `run_all.py` y
> `report.md` están pendientes.

## Requisitos

- Python 3.11 con el entorno del proyecto (`env\Scripts\python.exe`): `pytest`, `rank_bm25`,
  `pandas`, `numpy`, `matplotlib`, `scipy`, `scikit-learn`, `pyyaml`, `python-dotenv` y las
  dependencias de `backend/requirements.txt`.
- Catálogo `backend/data/BCRPData-metadata.csv` (16 922 series). **Está en `.gitignore` del
  repositorio**: su sha256 se registra en la procedencia de cada resultado para poder
  comprobar que se usó el mismo archivo.
- Para OE1 denso/planificador, OE3 y OE4: PostgreSQL con pgvector y el corpus indexado
  (`rag_documents`), clave de OpenAI y acceso a la API pública de BCRPData.

## Variables de entorno (en `backend/.env`; nunca se imprimen ni se copian)

| Variable | Uso |
|---|---|
| `DATABASE_URL` | PostgreSQL/pgvector con `rag_documents` y `rag_query_logs` |
| `OPENAI_API_KEY` | embeddings de consulta, generador (línea base) y juez |
| `OPENAI_MODEL` | modelo generador de la plataforma (por defecto `gpt-4o-mini`) |
| `EMBED_MODEL` | modelo de embeddings (por defecto `text-embedding-3-small`) |
| `DB_SSL`, `DB_SSL_ROOT_CERT`, `DB_SSL_INSECURE`, `DB_DISABLE_STATEMENT_CACHE` | opciones de conexión (opcionales) |

`common.init_backend()` carga el `.env` con python-dotenv dentro del proceso, igual que
`backend/main.py`. Con `db=True` solo ejecuta `SELECT 1` (no crea tablas ni escribe eventos);
`full_init_db=True` replica `init_db()` del arranque de FastAPI.

## Estructura

```
evaluation/
  config.yaml             semilla, modelos, precios, k, umbrales, barrido, tolerancias, split
  common.py               configuración, procedencia, cachés, guardado, costos, init del backend
  metrics.py              P@k, R@k, MRR, nDCG@k graduado, agregación, percentiles, kappa, Spearman
  build_golden_set.py     genera data/golden_set.jsonl de forma determinista (semilla 42)
  build_golden_set_v2.py  genera data/golden_set_v2.jsonl (v1 como dev + 150 test nuevas)
  validate_golden_set.py  valida el golden set (v1 por defecto; --v2 para v2)
  rubric.md               rúbrica 1–5 del juez, esquema JSON y mitigación de sesgos
  data/golden_set.jsonl   70 instancias v1 (BORRADOR pendiente de revisión con el asesor)
  data/golden_set_v2.jsonl  220 instancias v2: 70 dev (= v1) + 150 test reservadas (BORRADOR)
  data/tiempos_manual.csv plantilla para cronometrar el proceso manual en BCRPData
  data/revision_humana.csv  (la generará run_oe3.py: muestra de 20 respuestas, semilla fija)
  tests/                  pruebas de métricas (valores a mano) y del validador
  results/                JSON/CSV crudos: <nombre>_<AAAAmmdd-HHMMSS>_<commit>.json|csv
  figures/                gráficos PNG
  .cache/                 caché SQLite de la API de BCRPData y de embeddings (ignorado por git)
```

Nota: durante la construcción del arnés se generó un prototipo exploratorio
(`run_offline.py`, `run_online.py`, `resultados_offline.json`) sin procedencia ni golden
set validado. Se eliminó para que ninguna de sus cifras llegue a la tesis.

## Cómo correr cada paso (desde la raíz del repositorio)

```powershell
# 1) Pruebas del arnés (métricas calculadas a mano + validador)
env\Scripts\python.exe -m pytest evaluation/tests -q

# 2) Regenerar el golden set (determinista) y validarlo
env\Scripts\python.exe evaluation/build_golden_set.py
env\Scripts\python.exe evaluation/validate_golden_set.py

# 3) Pruebas existentes del backend (no deben romperse)
cd backend; ..\env\Scripts\python.exe -m pytest tests -q
```

Pendiente (fases siguientes): `run_oe1.py` (BM25 vs. denso vs. denso+expansión vs.
plataforma completa; barrido de umbral; planificador extremo a extremo), `run_oe2.py`
(vistas 3–6, reglas del selector, transformaciones vs. pandas, latencias), `run_oe4.py` (cifras vs. API, informe del economista, línea base sin
plataforma, atribución de fuente, trazas, negativas/aclaraciones), `run_all.py`, `report.md`.

## OE3 — `run_oe3.py` (explicación con/sin RAG + LLM juez)

```powershell
env\Scripts\python.exe evaluation/run_oe3.py   # usa cachés: repetir no vuelve a pagar
```

- Instancias: 12 conceptuales (se reporta test = 8; dev+test como complemento) y 8 consultas
  con informe (canónica/regional/comparación, split test, semilla 42).
- Condiciones: **A** `assistant.answer_question` tal cual (k=5, dist ≤ 0,75, temperatura 0,3
  de producción); **B** mismo modelo/temperatura/max_tokens/prompt de sistema y plantilla
  copiados de la llamada real de A, con CONTEXTO vacío; **B2** (sensibilidad) prompt sin las
  cláusulas que remiten al contexto; **D** (solo diagnóstico, fuera del veredicto) A con
  búsqueda vectorial exacta en lugar de HNSW. Informe del economista: una sola condición
  (descriptiva), porque `generate_economist_analysis` no usa `_rag_context` (solo el panorama).
- Juez `gpt-4o` (temperatura 0, seed 42, JSON validado + 1 reintento), una respuesta por
  llamada, orden aleatorio con semilla, sin etiqueta de condición, instrucción de neutralidad
  de longitud. Material de referencia del juez: contexto que recuperó A + respuesta de
  referencia (en D, su propio contexto exacto: asimetría declarada).
- Interceptor de OpenAI: todo token pasa por `CostTracker` (tope `oe3.presupuesto_usd` =
  1,50 USD); la API Responses (búsqueda web) se bloquea y `WEB_CONTEXT_ENABLED=false`.
- No escribe en la BD de producción: `save_rag_log`, `log_event` y `register_query` se anulan
  dentro del proceso.
- Salidas: `results/oe3_explicacion_<fecha>_<commit>.json|csv` (respuestas, contextos,
  solicitudes exactas, JSON y razonamiento del juez, estadísticos, procedencia),
  `figures/oe3_puntajes_por_criterio.png`, `data/revision_humana.csv` (20 respuestas, semilla
  42; solo se crea si no existe y nunca se sobrescribe; cuando el autor complete los 4
  puntajes de todas las filas, volver a correr calcula kappa ponderado cuadrático y Spearman).
- Gasto real de la primera ejecución completa: 0,347 USD + 0,091 USD al añadir D = 0,438 USD.

## OE4 — `run_oe4.py` (trazabilidad de cifras) y PASO 6 — `run_system.py`

```powershell
env\Scripts\python.exe evaluation/run_oe4.py ejecutar   # POST /query al backend en marcha (cuesta)
env\Scripts\python.exe evaluation/run_oe4.py analizar   # métricas (reutiliza respuestas crudas)
cd backend; ..\env\Scripts\python.exe ..\evaluation\run_system.py   # latencia, costo, caída IA
```

- Requiere el backend en `http://127.0.0.1:8000` (o `MACRO_EVAL_BACKEND`). Autentica con un JWT
  firmado en proceso para el usuario técnico `eval_oe4` (usa `AUTH_SECRET` de `.env` sin
  imprimirlo; no usa contraseñas). Cada consulta lleva `session_id = eval-oe4-<corrida>-<id>`,
  con el que se buscan sus trazas en `rag_query_logs` y `user_queries` (lectura READ ONLY).
- Split `test`, todas las instancias salvo las conceptuales (41). `ejecutar` no repite las
  consultas ya ejecutadas en corridas previas; `analizar` combina las corridas crudas.
- Verdad: descarga propia de la API de BCRPData por código (parser independiente del
  backend, caché `.cache/oe4_bcrp_crudo`); variaciones recalculadas aparte. Regla de
  tolerancia de `config.yaml`; extracción de cifras en texto documentada en `cifras.py`
  (pruebas en `tests/test_cifras.py`).
- Presupuesto propio de 1,00 USD con libro de gasto `.cache/gasto_oe4_sistema.json`; la
  búsqueda web de OpenAI que hace la plataforma se estima en 0,025 USD por consulta enriquecida
  (no la registra la plataforma).
- Caída del proveedor: subprocesos con `OPENAI_API_KEY` vacía (`sin_clave`) o con
  `OPENAI_BASE_URL` a un puerto cerrado (`proveedor_caido`); no se toca `.env` ni el servidor y
  se anulan las escrituras de trazas durante la simulación.
- Salidas: `results/oe4_*`, `results/sistema_*`,
  `figures/oe4_exactitud_cifras_plataforma_vs_linea_base.png`.

### OE4 — correcciones del instrumento (2026-10-14)

Al medir el commit `fbb0273` se detectó que varias cifras correctas se contaban como
incorrectas por limitaciones del propio arnés. Se corrigió el instrumento y se volvieron a
puntuar **ambas** corridas (b0589c9 y fbb0273) con el mismo instrumento, sin nuevas consultas
ni llamadas al LLM (solo descargas de verdad de la API pública, con caché). Cada análisis
registra la lista en `procedencia.correccion_instrumento` y en `resultados.correccion_instrumento`
(constante `CORRECCION_INSTRUMENTO` de `run_oe4.py`).

1. **Verdad por frecuencia** (`serie_api`, `periodo_api_frecuencia`, `frecuencia_codigo`): el
   rango se pide en el formato de la frecuencia de la serie (anual `AAAA`, trimestral `AAAA-t`,
   diaria `AAAA-M-D`, mensual `AAAA-M`). Antes se pedía `AAAA-M` a toda serie no anual: la API
   truncaba trimestrales (PN39195BQ `2024-1/2024-12` → solo T1.24) y devolvía `n.d.` en diarias
   (PD04650MD). La frecuencia sale del catálogo (o de la última letra del código); el parser de
   la respuesta sigue siendo propio del arnés. Mensual y anual piden el mismo URL que antes.
2. **Plantilla «se mantuvo en X»** (`cifras.PATRONES_DESCRIPCION`): la descripción que el backend
   usa cuando inicio y fin coinciden a 2 decimales; antes caía en `no_reconocida` (incorrecta).
3. **Rango graficado en dato puntual** (`rango_graficado`, `_rango_vista`): con
   `analysis_type='point'` el histograma y la descripción de la cascada se recalculan sobre el
   rango que la respuesta grafica para la serie, no sobre el mes único de la consulta.
4. **Cifra puntual desde el KPI** (`linea_base`): la cifra de la plataforma se toma de la vista
   KPI (o, en su defecto, de vistas de nivel); nunca de la cascada (variaciones), el histograma
   ni el heatmap. Antes se tomaba el último gráfico que coincidía.

Pruebas: `tests/test_cifras.py::test_plantilla_se_mantuvo` y `tests/test_instrumento_oe4.py`.
Comparación: `results/oe4_comparacion_instrumento_corregido_<fecha>_<commit>.json|md`.

## Golden set

- Esquema por línea: `id, tipo, texto, perfil, series_relevantes [{codigo, grado 2|1}],
  documentos_relevantes, periodo_esperado, analisis_esperado, respuesta_referencia,
  comportamiento_esperado, split, estado_anotacion`.
- `documentos_relevantes` usa `<doc_type>:<ref_id>` tal como en `rag_documents`
  (p. ej. `glossary:inflacion`, `methodology:desagregacion_geografica_en_el_bcrp`).
- `periodo_esperado` es `{"desde","hasta"}` en `AAAA-MM` (o `null` si la consulta no fija
  periodo); se usan periodos ya publicados para que el resultado no dependa de la fecha.
- `analisis_esperado` es `null` cuando no aplica (conceptuales, fuera de dominio, ambiguas a
  aclarar). Correspondencia con el planificador: ver `mapa_analisis` en `config.yaml`
  (`panorama` no tiene `analysis_type` propio: se acierta si el plan trae ≥ 3 series).
- `respuesta_referencia` describe la respuesta esperada **sin cifras** (las cifras se toman
  de la API durante la evaluación).
- Criterio en ambiguas: `responder` si hay una lectura dominante (dólar, reservas, precios,
  panorama); `aclarar` si hay varias lecturas con series distintas (tasas de interés, cobre,
  crédito) o si lo pedido no existe (inflación por departamento).
- Partición estratificada por tipo, semilla 42: dev 21 / test 49. **Los umbrales y
  parámetros solo se ajustan con `dev`; se reporta `test`.**

| tipo | total | dev | test |
|---|---|---|---|
| canonica | 12 | 4 | 8 |
| regional | 10 | 3 | 7 |
| comparacion | 10 | 3 | 7 |
| conceptual | 12 | 4 | 8 |
| ambigua | 8 | 2 | 6 |
| typo | 8 | 2 | 6 |
| fuera_de_dominio | 10 | 3 | 7 |
| **total** | **70** | **21** | **49** |

Todas las instancias tienen `estado_anotacion = "borrador_claude_pendiente_revision"`: el
autor debe revisarlas con su asesor y cambiar el estado a `revisado_autor` /
`revisado_asesor` (el validador acepta esos valores).

## Golden set v2 (conjunto activo para el informe final)

**Por qué existe.** La partición test de v1 (49 instancias) se consultó durante el ciclo de
ajustes de OE1–OE4 (diagnóstico de fallos, regresiones y segunda medición), así que ya no es
un conjunto reservado. En v2 **las 70 instancias de v1 pasan a ser solo `dev`** (copiadas sin
ningún otro cambio) y se añaden **150 instancias nuevas `test`** (ids `t2_*`) que no se han
usado para ajustar nada: son el conjunto reservado del informe final.

```powershell
env\Scripts\python.exe evaluation/build_golden_set_v2.py          # determinista (sin LLM ni embeddings)
env\Scripts\python.exe evaluation/validate_golden_set.py --v2     # sale con código 1 ante cualquier error
```

- Configuración: `config.yaml :: golden_set_activo` apunta a `data/golden_set_v2.jsonl`;
  `golden_set.ruta` conserva v1 y `golden_set_v2` guarda los parámetros de validación.
  `common.load_golden_set()` todavía lee `golden_set.ruta` (v1): cada script de OE debe
  migrarse explícitamente a v2 antes de la corrida final.
- **Regla de uso**: umbrales, prompts y reglas solo se ajustan con `dev`; las instancias
  `test` de v2 se ejecutan una sola vez para el informe final. No copiar sus textos a otros
  archivos, issues ni prompts (este README solo publica conteos).
- Mismo esquema, enumeraciones y convenciones que v1. Series de grado 2/1 verificadas contra el
  catálogo; se prefieren series vigentes (fin ≥ 2023) y los periodos históricos solo se piden
  dentro de la cobertura de la serie.
- **Ambiguas**: `aclarar` solo cuando la consulta admite varias lecturas con series distintas
  y ninguna domina (p. ej. un término que puede ser cotización o producción, o una palabra
  que nombra varios indicadores distintos del catálogo). Si hay una lectura
  dominante, `responder` con esa lectura (grado 2) y las alternativas como grado 1.
- **Fuera de dominio cercano** (otro país u otra fuente): `negarse` cuando el catálogo del
  BCRP no publica el dato (p. ej. PBI o inflación de otros países). Se evitaron a propósito
  los datos externos que el BCRP sí publica (inflación de EE. UU., EMBIG de otros países,
  tipos de cambio de otras monedas): esos son consultas del dominio.
- El validador `--v2` comprueba, además de las reglas de v1: dev idéntico a v1 salvo `split`;
  prefijo `t2_` en test; **ningún texto test casi duplicado** de un texto dev ni de otro test
  (texto normalizado sin tildes ni puntuación; casi duplicado si ratio de `difflib` ≥ 0,80 o
  Jaccard de palabras ≥ 0,70; el máximo observado es 0,73 frente a dev); mínimos test por tipo;
  perfiles equilibrados (diferencia ≤ 1 dentro de cada tipo); ambiguas con ambos
  comportamientos; ≥ 200 códigos de serie distintos; los 29 documentos del glosario y la
  metodología citados al menos una vez; `periodo_esperado` dentro de la cobertura (fechas de
  inicio/fin del catálogo) de cada serie de grado 2.

| tipo | dev (= v1) | test v2 (nuevas) |
|---|---|---|
| canonica | 12 | 25 |
| regional | 10 | 25 |
| comparacion | 10 | 20 |
| conceptual | 12 | 30 |
| ambigua | 8 | 15 (6 aclarar, 9 responder) |
| typo | 8 | 15 |
| fuera_de_dominio | 10 | 20 |
| **total** | **70** | **150** |

- Perfiles test: ciudadano 50, estudiante 51, profesional 49.
- Cobertura test: 241 códigos de serie distintos (90 de grado 2) de 21 categorías del
  catálogo (v1 completo: 95 códigos, 14 categorías); 214 códigos no aparecen en v1.
  Incluye reservas, crédito por tipo y moneda, tasas activas/pasivas/interbancaria, términos
  de intercambio, balanza comercial, IPC subyacente, expectativas, PBI sectorial, empleo
  formal, minería/pesca/electricidad/finanzas/recaudación por departamento, cotizaciones,
  deuda pública, resultado fiscal, tipo de cambio real y agregados monetarios.
- `analisis_esperado` test: evolución 60, comparación 20, variación 7, dato puntual 5,
  panorama 2, `null` 56 (conceptuales, fuera de dominio y ambiguas a aclarar).
- sha256 de `data/golden_set_v2.jsonl`:
  `f880e1e0dd406665ab95563376659d23bb6a4687ffee2209d7dc8e1203ffcb4f`.

## Nivel de detalle — `run_detalle.py` (conjunto `detalle_v1`)

Mide hasta qué nivel de detalle llega la plataforma de extremo a extremo: consulta en lenguaje
natural → plan (series, periodo, tipo de análisis) → datos de BCRPData → vistas → descripciones.

**Conjunto** `data/detalle_v1.jsonl` (60 preguntas, 10 por nivel; **borrador para revisión del
asesor**): N1 tema general · N2 indicador sin periodo · N3 indicador + periodo/medida precisa ·
N4 componente/desagregación · N5 granular (departamento, commodity, serie diaria, subgrupo) ·
N6 combinada/relacional (2–3 conceptos). Campos: `relevantes` (en N6, lista de grupos, uno por
concepto), `principal_aceptable`, `periodo_esperado` {desde, hasta, tolerancia_meses,
granularidad, relativo} o null, `tipo_esperado` (uno o varios de evolution/variation/point/
comparison/overview) o null, `n_series_min`, `nota`.

**Protocolo (anti-circularidad).** Preguntas redactadas para este conjunto (similitud con el golden
set v1 por debajo de los umbrales de `config.yaml`; v2 no se abrió). Etiquetas tomadas solo del
catálogo `backend/data/BCRPData-metadata.csv` y de la nomenclatura del BCRP. En N4/N5 la serie
agregada **no** cuenta como relevante (se mide justamente si se pierde el detalle). Frases
relativas resueltas contra 2026-10-17. `validar_detalle.py` verifica esquema, existencia de cada
código, cobertura temporal según el catálogo y casi duplicados; `--congelar` escribe
`data/detalle_v1.manifest.json` con el sha256 (canónico, fin de línea LF). El conjunto se congeló
y se confirmó en git (commit `6908557`) **antes** de ejecutar el sistema por primera vez;
`run_detalle.py` se niega a correr si el sha256 no coincide. Cambiar etiquetas = crear `detalle_v2`.

**Modo sin LLM.** Por defecto (`--modo sin_llm`) el arnés fija `OPENAI_API_KEY=""` en el entorno de
su propio proceso antes de cargar `backend/.env` (dotenv no sobrescribe; el archivo no se lee ni se
toca), igual que el escenario «sin_clave» de `run_system.py`: `is_openai_available()` y
`is_rag_available()` quedan en False y el planificador usa reglas + catálogo + BM25. El arnés aborta
si la condición no se cumple y registra en la procedencia los clientes OpenAI construidos (0) y las
llamadas reportadas. `--modo llm` corre el mismo conjunto con LLM sin cambiar código (exige
`is_openai_available()` = True). Contexto web apagado salvo `--web`; trazas a BD anuladas.

```powershell
env\Scripts\python.exe evaluation/validar_detalle.py                       # validar (sin escribir)
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta antes    # línea base (hecha)
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues  # tras el refactor
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v1_antes_20261017-232537_02d9fcf.json results/detalle_v1_despues_<ts>_<commit>.json
env\Scripts\python.exe evaluation/run_detalle.py resumen results/<archivo>.json  # regenera el .md
```

Opciones: `--audiencia` (profesional por defecto), `--pausa` (1 s entre preguntas, cortesía con
BCRPData), `--solo d1_01,d2_03`, `--sin-verificacion`. Salidas en `results/`:
`detalle_v1_<etiqueta>_<ts>_<commit>.json` (procedencia + registros + agregados), `.md` (tablas) y
`_crudo.json.gz` (respuestas completas). `comparar` empareja por pregunta, aplica McNemar exacto por
métrica binaria y Holm entre métricas, y escribe `detalle_v1_comparacion_<A>_vs_<B>_<ts>.md|json`.

Métricas: acierto de serie / principal, cobertura multi-serie (N6), series suficientes
(`n_series_min` ≥ 2), periodo correcto (|Δ| ≤ tolerancia en ambos extremos, AAAA-MM; o solo el año
si la granularidad es anual), tipo correcto, vistas 3–6, vistas relacionales cuando hay ≥ 2 series,
exactitud numérica con el instrumento OE4 (vistas relacionales excluidas) y latencia p50/p95; IC 95 %
bootstrap (10 000 réplicas, semilla 42). Línea base y lectura:
`results/detalle_v1_antes_RESUMEN.md`.

**Instrumento numérico, versión 2** (`VERSION_INSTRUMENTO` en `run_detalle.py`; las corridas
originales usaron la versión 1). (a) Una cifra graficada con `api` nula o una ranura de descripción
con `api_recalculado` nulo (incluida una plantilla no reconocida) es **no verificable**: se informa
aparte y no entra al denominador ni a las incorrectas. (b) Heatmap: la descripción se recalcula sobre
las celdas mostradas (periodo de la consulta), no sobre los años calendario completos — en d4_01
(PN01278PM) el backend describe 2021-10→2026-09 («de 0.42 a 0.14») y la versión 1 comparaba con
enero de 2021 (0.149): error del instrumento, no de la plataforma. (c) Series diarias: el rango del
histograma y de la cascada compara AAAA-MM; antes las claves AAAA-MM-DD quedaban fuera y la verdad
salía vacía (d5_04, PD04637PD). La verdad diaria ya se descargaba con el formato de periodo diario
`AAAA-M-D` (corrección 1 de OE4). `run_oe4.verificar_graficos(..., instrumento=1)` sigue siendo el
de OE4.

`reverificar` vuelve a puntuar una corrida guardada desde su `_crudo.json.gz`, sin ejecutar el
sistema, con la misma caché de la verdad de la corrida; como control recalcula con la versión 1 y
exige que reproduzca la verificación guardada. Escribe `detalle_v1_<etiqueta>_reverificado_*` (nunca
sobrescribe los originales):

```powershell
env\Scripts\python.exe evaluation/run_detalle.py reverificar results/detalle_v1_antes_20261017-232537_02d9fcf.json
env\Scripts\python.exe evaluation/run_detalle.py reverificar results/detalle_v1_despues_20261018-001840_eb051b5.json
```

## Nivel de detalle — conjunto de prueba `detalle_v2` (held-out)

`data/detalle_v2.jsonl`: 60 preguntas nuevas (10 por nivel, mismas definiciones y esquema que v1),
con redacción y temas distintos de v1. **Conjunto de prueba (held-out), borrador para revisión del
asesor.** Mismo protocolo de etiquetado (solo catálogo CSV + nomenclatura BCRP; en N1 se etiquetan
en sentido amplio las series de referencia principales del tema), validado con
`validar_detalle.py --conjunto detalle_v2` (que además exige no ser casi duplicado de detalle_v1) y
congelado en `data/detalle_v2.manifest.json` y en git **antes** de cualquier ejecución del sistema.
No se comparte con quien modifica la plataforma. Corridas: `ejecutar --conjunto detalle_v2`; los
archivos salen como `results/detalle_v2_<etiqueta>_*`. La línea base «antes» se midió con el código
de `2357779` (antes del refactor) en un worktree temporal con el arnés actual
(`--commit-instrumento` registra el commit del instrumento):
`results/detalle_v2_antes_20261018-004247_2357779.json` (instrumento `14ed3d5`, sha256 del conjunto
`3b05b420…676b`). Tras integrar las correcciones de la plataforma:

```powershell
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues --conjunto detalle_v2
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v2_antes_20261018-004247_2357779.json results/detalle_v2_despues_<ts>_<commit>.json
```

Tras las corridas «después», detalle_v1 y detalle_v2 pasaron a ser conjuntos de **desarrollo**; el
conjunto de prueba vigente es detalle_v3.

## Nivel de detalle — conjunto de prueba `detalle_v3` (held-out)

`data/detalle_v3.jsonl`: 90 preguntas nuevas (15 por nivel, mismo esquema y definiciones que v1/v2),
con redacción y temas distintos de ambos (manufactura, demanda interna, AFP, medios de pago, bonos
soberanos y corporativos, intervención cambiaria, finanzas subnacionales, entorno internacional,
historia 1896–1930, servicios, hogares; departamentos, puertos, commodities y frecuencias no usados).
**Conjunto de prueba (held-out) v3, borrador para revisión del asesor.** Mismo protocolo de
etiquetado (solo catálogo CSV + nomenclatura BCRP; N1 en sentido amplio). `validar_detalle.py
--conjunto detalle_v3` exige además similitud < 0,70 (difflib y Jaccard) frente a detalle_v1,
detalle_v2 y el golden set v1 (máximos: 0,69 / 0,571); el golden set v2 no se abrió. Congelado en
`data/detalle_v3.manifest.json` (sha256 `262daf6a…7eb537`) y confirmado en git (`6548a76`) **antes**
de cualquier ejecución del sistema. No se comparte con quien modifica la plataforma.

**Subgrupo `periodo_depende_de_conocimiento`** (14 ítems, N1/N3/N4/N5/N6): el periodo se deduce de
conocimiento del mundo (gobiernos de Kuczynski, Vizcarra, Castillo, Sagasti, Boluarte, Humala y
Toledo; cuarentena 2020; El Niño costero 2017; guerra en Ucrania; ciclo de alzas del BCRP). Cada ítem
lleva `fuente_periodo`; en los dos ítems «desde que asumió el actual presidente» las fechas (2025–2026)
son inciertas y `periodo_esperado` = null (no se adivina). El arnés registra por pregunta
`conocimiento` (respondida / aclaración / aclaración que pide el periodo / periodo correcto / periodo
del plan) y agrega `subgrupo_conocimiento` con un control (periodo correcto en el resto de ítems con
periodo); `comparar` añade la tabla pareada del subgrupo. Las métricas existentes no cambian y las
corridas de v1/v2 se regeneran byte a byte (prueba en `tests/test_detalle.py`).

Línea base «antes» (sin LLM, backend de `cc8c621`, arnés `ed5da81`):
`results/detalle_v3_antes_20261018-020123_ed5da81.json`; lectura en `results/detalle_v3_antes_RESUMEN.md`.

```powershell
$env:PYTHONIOENCODING="utf-8"
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues --conjunto detalle_v3
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues_llm --modo llm --conjunto detalle_v3
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v3_antes_20261018-020123_ed5da81.json results/detalle_v3_despues_<ts>_<commit>.json
```

Tras las corridas «después», detalle_v3 pasó a ser conjunto de **desarrollo**; el conjunto de prueba vigente es
detalle_v4.

## Nivel de detalle — conjunto de prueba `detalle_v4` (held-out)

`data/detalle_v4.jsonl`: 90 preguntas nuevas (15 por nivel, ids `k*`, mismo esquema que v3), con temas y
redacción distintos de v1–v3 (deuda externa, operaciones de reporte, sistemas de pagos LBTR/CCE, historia
1950–1959 y colonial, cuenta financiera, Loreto, salarios, construcción, alimentos importados, empresas
estatales, fondos mutuos, tarifas; otros commodities, departamentos y periodos). **Conjunto de prueba (held-out)
v4, borrador para revisión del asesor.** Mismo protocolo de etiquetado (solo catálogo CSV + nomenclatura BCRP).
`validar_detalle.py --conjunto detalle_v4` exige similitud < 0,70 (difflib y Jaccard) frente a detalle_v1, v2,
v3 y el golden set v1 (máximos ratio/Jaccard: golden v1 0,691/0,444; v1 0,684/0,400; v2 0,690/0,556;
v3 0,691/0,538); el golden set v2 no se abrió. Congelado en `data/detalle_v4.manifest.json` (sha256
`24c0e1e0…c933d3`) y confirmado en git (`ed1ed07`) **antes** de cualquier ejecución del sistema.

- Subgrupo `periodo_depende_de_conocimiento`: 15 ítems (N1 2, N3 4, N4 3, N5 3, N6 3), todos con periodo
  etiquetado y `fuente_periodo`; solo hechos anteriores a 2025 de fecha cierta (García I y II, Fujimori,
  Paniagua, Merino, Humala, Castillo; estado de emergencia por la COVID-19; Reactiva Perú; quiebra de Lehman;
  Segunda Guerra Mundial) o fechados con la propia serie (tasa de referencia en su mínimo de 0,25 %). Sin ítems
  «actual presidente».
- Subgrupo nuevo `pregunta_simple` (20 ítems, 5 por nivel N2–N5): un solo indicador claro, para medir la
  sobre-aclaración; el arnés agrega `subgrupo_simple` (con control: resto N2–N5) y `comparar` su tabla pareada.
- Arnés: `--cache-periodos aislada` reemplaza la caché persistente de periodos por entidad
  (`entity_period_cache`) por una en memoria vacía por corrida y registra cada resolución en `periodo_entidad`;
  la caché del sistema se inspecciona en solo lectura al iniciar y al terminar. El cliente OpenAI del backend
  se envuelve para medir tokens por modelo y búsquedas web (`medidor_openai`, costo central y cota superior);
  `--presupuesto-usd` corta la corrida antes de exceder el tope.

Líneas base «antes» (backend idéntico a `bdca07f`, arnés `85556e6`, caché aislada):
`results/detalle_v4_antes_20261018-045057_85556e6.json` (sin LLM) y
`results/detalle_v4_antes_llm_20261018-052410_85556e6.json` (con LLM, costo estimado 0,201 USD central);
lectura en `results/detalle_v4_antes_RESUMEN.md`.

```powershell
$env:PYTHONIOENCODING="utf-8"
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues --conjunto detalle_v4 --cache-periodos aislada
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues_llm --modo llm --conjunto detalle_v4 --cache-periodos aislada --presupuesto-usd 0.45
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v4_antes_20261018-045057_85556e6.json results/detalle_v4_despues_<ts>_<commit>.json
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v4_antes_llm_20261018-052410_85556e6.json results/detalle_v4_despues_llm_<ts>_<commit>.json
```

Tras esas corridas, detalle_v1 a detalle_v4 son conjuntos de **desarrollo**; el conjunto de prueba vigente es
detalle_v5.

## Nivel de detalle — conjunto de prueba `detalle_v5` (held-out)

`data/detalle_v5.jsonl`: 120 preguntas nuevas (20 por nivel, ids `m*`, mismo esquema que v4), con temas y
redacción distintos de v1–v4 (turismo y hospedaje, derivados cambiarios, Banco de la Nación, exportaciones por
departamento, profundización financiera, ahorro-inversión, finanzas públicas del siglo XIX y guano, población,
inversión pública por departamento, monedas y bolsas del mundo, pecuario, salarios 1895–1930, Ayacucho, economía de
EE. UU., competitividad cambiaria, calidad del empleo, capacidad instalada, franja de precios, precios de
departamentos por distrito, aduanas, cajas municipales y rurales). **Conjunto de prueba (held-out) v5, borrador para
revisión del asesor.** Etiquetas solo del catálogo CSV + nomenclatura BCRP (búsquedas por grupo/nombre con scripts
propios; nunca con la salida del sistema). `validar_detalle.py --conjunto detalle_v5`: 0 errores; similitud < 0,70
(difflib y Jaccard) frente a detalle_v1–v4 y al golden set v1 (máximos ratio/Jaccard: golden v1 0,679/0,389;
v1 0,692/0,600; v2 0,688/0,455; v3 0,699/0,571; v4 0,658/0,455); el golden set v2 no se abrió. Congelado en
`data/detalle_v5.manifest.json` (sha256 `b43b4e7d…efd930f`) y confirmado en git **antes** de cualquier ejecución del
sistema. Frases relativas resueltas contra 2026-10-18.

- Subgrupo `periodo_depende_de_conocimiento`: 21 ítems (N1 4, N3 5, N4 4, N5 5, N6 3), todos con periodo y
  `fuente_periodo`; solo hechos anteriores a 2025 de fecha cierta (Odría, Prado II, Belaúnde I y II, Velasco,
  Morales Bermúdez, Toledo, Kuczynski, Vizcarra; Obama y primer mandato de Trump; «Fujishock»; TLC con EE. UU. y con
  China; metas explícitas de inflación desde 2002; ciclo de alzas de la Fed 2022–2023; segunda vuelta de 2021;
  Juegos Panamericanos Lima 2019; referéndum del Brexit). Con series anuales se usa granularidad «anio» o
  tolerancia de 12 meses (Obama).
- Subgrupo `pregunta_simple`: 48 ítems (N2 17, N3 13, N4 10, N5 8).
- N6 con **orden explícito** (`orden_explicito: true`, 20 ítems: 12 con dos indicadores y 8 con tres): la
  pregunta nombra los indicadores en un orden; `relevantes` son los grupos en ese orden (sin códigos compartidos) y
  `principal_aceptable` ⊆ primer grupo, de modo que `acierto_principal` exige que la primera serie del plan sea el
  primer indicador pedido. El arnés agrega `subgrupo_orden` (cobertura, primera serie = primer indicador, orden
  correcto; total y por n.º de indicadores) y `comparar` su tabla pareada. Las métricas existentes no cambian y
  v1–v4 no llevan la marca.
- La procedencia registra `plan_cache` (valor de `PLAN_CACHE` en el entorno y si `backend/` la referencia). En las
  líneas base no existía esa caché de planes en el código medido.

Líneas base «antes» (HEAD `15860b7`; último commit en `backend/`/`frontend/`: `b4ac37b`; caché aislada):
`results/detalle_v5_antes_20261018-115729_15860b7.json` (sin LLM) y
`results/detalle_v5_antes_llm_20261018-122817_15860b7.json` (con LLM, costo estimado 0,330 USD central);
lectura en `results/detalle_v5_antes_RESUMEN.md`. Corridas «después» con `PLAN_CACHE=0`:

```powershell
$env:PYTHONIOENCODING="utf-8"
$env:PLAN_CACHE="0"
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues --conjunto detalle_v5 --cache-periodos aislada
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues_llm --modo llm --conjunto detalle_v5 --cache-periodos aislada --presupuesto-usd 0.55
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v5_antes_20261018-115729_15860b7.json results/detalle_v5_despues_<ts>_<commit>.json
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v5_antes_llm_20261018-122817_15860b7.json results/detalle_v5_despues_llm_<ts>_<commit>.json
```

## Preguntas «por qué» — `run_porque.py` (conjunto `porque_v1`, held-out)

Mide el efecto de las nuevas fuentes documentales del informe (Reportes de Inflación, notas de Programa Monetario,
glosario oficial del BCRP, informes técnicos del INEI) en preguntas que piden explicar una dinámica con periodo claro.

**Conjunto** `data/porque_v1.jsonl` (42 preguntas, ids `p*`): inflación 7, tasa de referencia 6, PBI 5, PBI sectorial 7,
tipo de cambio 4, términos de intercambio 4, crédito y dinero 6, fiscal 3; periodos 2020–2025; perfiles 14/14/14. Campos:
`id, tema, perfil, pregunta, periodo {desde, hasta}, series_esperadas` (códigos del catálogo CSV),
`respuesta_referencia` (factores explicativos de conocimiento público, **sin cifras**: el validador rechaza cualquier
número que no sea un año) y `nota`. `validar` exige además similitud < 0,70 frente al golden set v1 y detalle_v1–v5 y
cobertura temporal de al menos una serie por pregunta. Congelado en `data/porque_v1.manifest.json` (sha256
`dc41926e…066528`) y confirmado en git (`99126cf`) **antes** de cualquier ejecución. No se comparte con quien modifica
la plataforma.

**Condiciones** (ablación en el mismo commit): A = `DOC_SOURCES=0` (corpus actual), B = `DOC_SOURCES=1` (documentos
nuevos). `PLAN_CACHE=0` siempre; `ECONOMIST_REPORT_RAG` se registra. Todo lo que no es el informe se repite idéntico con
las cachés de `informe_rag_dev.py` (prefijo `porque_`: chat por solicitud exacta, DuckDuckGo y BCRPData). Juez: el de
`run_oe3.py` (condición INF, `rubric.md`, gpt-4o, temperatura 0, seed 42). Chequeos deterministas (funciones puras en
`tests/test_porque.py`): % de informes con citas válidas, citas verificadas contra el fragmento citado (soporte léxico
≥ 0,30 y cifras de la oración presentes en el fragmento o en los datos), fuentes con fecha que se solapan con el periodo
(margen 6 meses tras el fin) y cifras del informe no respaldadas por el material. `comparar`: Wilcoxon + IC bootstrap de
B − A y Holm entre los 4 criterios del juez; McNemar/Wilcoxon y Holm entre los chequeos.

```powershell
$env:PYTHONIOENCODING="utf-8"
env\Scripts\python.exe evaluation/run_porque.py validar
env\Scripts\python.exe evaluation/run_porque.py generar --condicion A --presupuesto 0.60   # tras unir el código de DOC_SOURCES
env\Scripts\python.exe evaluation/run_porque.py generar --condicion B --presupuesto 0.60
env\Scripts\python.exe evaluation/run_porque.py comparar results/porque_v1_A_<ts>_<commit>.json results/porque_v1_B_<ts>_<commit>.json
env\Scripts\python.exe evaluation/run_porque.py chequear results/porque_v1_A_<ts>_<commit>.json   # sin LLM
```

`generar` se niega a correr (código 3) si `backend/` no referencia `DOC_SOURCES`, salvo `--solo-generar` (sin juez) o
`--forzar-sin-soporte`. `--presupuesto` es el tope de gasto (aborta al superarlo y omite el juez si su proyección no
cabe). Ensayo del script con el código actual (sin soporte de la bandera): `--condicion A --solo p01,p02 --solo-generar`
→ `results/porque_v1_A_borrador_20261020-032506_99126cf.json` (0,0015 USD; no es una medición).

## Multifuente — `multifuente_v1` (held-out) con `run_detalle.py`

Preguntas de datos que necesitan los proveedores nuevos (Banco Mundial WDI, FMI DataMapper, MEF y INEI datos abiertos)
o los combinan con BCRPData. **Conjunto** `data/multifuente_v1.jsonl` (44 preguntas, ids `f*`; 89 conceptos: WB 38,
FMI 20, MEF 12, INEI 12, BCRP 7; 9 preguntas combinan fuentes). Mismo esquema que detalle_v* más `conceptos` (uno por
grupo de `relevantes`): `concepto_esperado`, `fuente_esperada`, `codigos_aceptables` (WB/FMI con espacio de nombres
`FUENTE:INDICADOR:PAIS`, p. ej. `WB:NY.GDP.PCAP.KD:PER`), `palabras_clave` (MEF/INEI, cuyos códigos aún no existen: cada
grupo debe aparecer en el código o la etiqueta de la serie) y `alternativas_otras_fuentes` (concepto correcto desde otra
fuente). Indicadores WB/FMI verificados contra los metadatos públicos (solo lectura; instantánea sin valores en
`data/multifuente_v1_indicadores.json`). Congelado en `data/multifuente_v1.manifest.json` (sha256 `4781ebdf…bb9c7`) y
confirmado en git (`a7eea3f`) antes de correr el sistema.

Puntuación (solo ítems con `conceptos`; v1–v5 se regeneran igual, prueba
`tests/test_detalle.py::test_corridas_guardadas_v1_v5_se_regeneran_identicas`): un código acierta un concepto si es de
la fuente esperada y coincide con un código aceptable (mismas partes en cualquier orden; `BCRP:X` = `X`) o con sus
palabras clave. Las métricas de siempre usan esa coincidencia; además `subgrupo_multifuente` da por fuente esperada el
acierto estricto (fuente + concepto), laxo (incluye alternativas de otra fuente) y fuente presente, y por pregunta
«todos los conceptos» y «todas las fuentes». Las vistas con códigos de otra fuente no se verifican contra BCRPData
(`vistas_otra_fuente_no_verificadas`). `comparar` añade la tabla pareada multifuente.

Línea base «antes» (código actual sin proveedores, con LLM, `PLAN_CACHE=0`, caché de periodos aislada):
`results/multifuente_v1_antes_llm_20261020-035205_73fee0b.json` (costo estimado 0,041 USD central). Ninguna serie WB,
FMI, MEF ni INEI en los planes (40 de 44 planes solo con BCRP); acierto estricto por fuente: BCRP 5/7, WB 0/38, FMI 0/20,
MEF 0/12, INEI 0/12; ninguna pregunta con todos sus conceptos.

```powershell
$env:PYTHONIOENCODING="utf-8"; $env:PLAN_CACHE="0"
env\Scripts\python.exe evaluation/validar_detalle.py --conjunto multifuente_v1
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues_llm --modo llm --conjunto multifuente_v1 --cache-periodos aislada --presupuesto-usd 0.15
env\Scripts\python.exe evaluation/run_detalle.py comparar results/multifuente_v1_antes_llm_<ts>_<commit>.json results/multifuente_v1_despues_llm_<ts>_<commit>.json
```

## Costos

- Precios por 1M de tokens en `config.yaml` (gpt-4o-mini 0,15/0,60; gpt-4o 2,50/10,00;
  text-embedding-3-small 0,02 USD). Verificarlos antes de una corrida grande.
- `common.CostTracker` estima el gasto con los tokens reportados por la API y **aborta**
  (`PresupuestoExcedido`) si el acumulado supera `presupuesto.usd_maximo` (5 USD).
- Los embeddings de consulta y las respuestas de BCRPData se cachean en `.cache/`: repetir
  una corrida no vuelve a pagar.
- Esta fase (fundación) **no hizo ninguna llamada a LLM ni a embeddings** (costo 0 USD).

## Procedencia registrada en cada resultado

`fecha_utc`, `git` (commit, rama, si hay cambios sin confirmar en `backend/`/`frontend/`),
`modelos` (generador, juez, embeddings, dimensión), `corpus` (fuente, n.º de documentos por
tipo y hash sha256 de las líneas `doc_type|ref_id|content_hash` ordenadas), sha256 del CSV del
catálogo, de `config.yaml` y del golden set, semilla, versión de Python y plataforma.

## Discrepancias y hallazgos del reconocimiento (commit b0589c9, rama `evaluacion-tesis`)

1. **Pruebas existentes: 24, no 19.** `cd backend && python -m pytest tests -q` → 24 pasan
   (9 en `tests/test_backend.py` + 15 en `tests/test_economist_analyst.py`). La tesis
   menciona 19 en `test_backend.py`; actualizar el texto.
2. **Corpus: 16 951 documentos, no 16 950.** BD (`rag_documents`) = 16 922 series + 22 términos
   de glosario + 7 notas metodológicas = 16 951, igual que el corpus reconstruido desde el CSV.
3. **El índice de la BD está desactualizado respecto al código actual en 785 documentos de
   series.** La huella de la BD (`5b4f9e23…`) difiere de la reconstruida desde el CSV
   (`e50a1614…`): los mismos 16 951 ids, pero 785 documentos `series` tienen otro contenido
   (p. ej. `PN01725AM`: la BD dice `Unidad: —` y el código actual genera `Unidad: %`; cambió la
   inferencia de unidades después de indexar). Consecuencia para OE1: la línea base BM25 debe
   construirse sobre el **texto almacenado en `rag_documents`** (el que realmente se embebió),
   no sobre el reconstruido, para comparar en igualdad de condiciones. No se reindexó (costaría
   embeddings y modificaría la BD de producción); queda a decisión del autor.
4. **Nombres de módulos confirmados**: `app/analysis/rag.py` (`retrieve`,
   `series_candidates_for_query`, `fetch_rag_context_for_planner`, `expand_query_for_rag`,
   `_rerank_series_hits`, `expand_regional_candidates`), `app/nlq/llm_orchestrator.py`,
   `app/nlq/query_planner.py`, `app/charts/chart_selector.py` (`plan_chart_views`),
   `app/bcrp/data_processor.py` (`process_series`), `app/analysis/assistant.py`,
   `app/analysis/economist_analyst.py`, tabla `rag_query_logs` (`app/core/models.py`).
   Nota: `series_candidates_for_query` tiene por defecto `k=10, max_distance=0.65`, pero el
   planificador la invoca con `k=12, max_distance=0.72` (`llm_orchestrator.py`), que son los
   valores que se evalúan.
5. **Selector de gráficos**: se evalúa la rama actual (selección por puntaje + audiencia); la
   Tabla 23 de la tesis debe actualizarse para reflejarla.
6. **Catálogo**: el IPC solo existe para Lima Metropolitana (no hay inflación departamental;
   la instancia `amb_04` lo prueba); las series de arribos a hospedajes terminan en 2019;
   algunos nombres del CSV van sin tilde (p. ej. "Apurimac"). El CSV está en latin-1 con `;`.
7. Sin `backend/.env`, importar `app.core.db` emite el aviso "DATABASE_URL no está definido";
   es inocuo para las pruebas offline.

## Lo que debe hacer el autor a mano

1. Revisar `data/golden_set.jsonl` con el asesor (series idóneas/aceptables, comportamiento en
   ambiguas) y actualizar `estado_anotacion`; volver a correr el validador.
2. Cronometrar el proceso manual en BCRPData y completar `data/tiempos_manual.csv`
   (`inicio`/`fin` en ISO 8601 o `segundos`).
3. Calificar la muestra de `data/revision_humana.csv` (cuando exista) con `rubric.md`.
