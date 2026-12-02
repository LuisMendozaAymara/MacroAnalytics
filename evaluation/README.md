# Arnés de evaluación de MacroAnalytics

Scripts que producen los resultados del capítulo V de la tesis (objetivos OE1 a OE4). Cada
corrida guarda en `results/` un JSON y un CSV con su procedencia (fecha UTC, versión del código,
modelos, semilla y huellas del catálogo, de la configuración y del conjunto de consultas), y sus
figuras en `figures/`. Los archivos llevan el sufijo `_<AAAAmmdd-HHMMSS>_<commit>`.

En el repositorio se conservan los resultados de la corrida final (versión `98b3f7e`) y los que
cita la tesis. Las copias ordenadas por objetivo, con un cuaderno que recalcula las tablas, están
en [`../evaluaciones/`](../evaluaciones/).

## Requisitos

- Python 3.11 con `backend/requirements.txt` y `pytest`, `rank_bm25`, `pandas`, `numpy`,
  `matplotlib`, `scipy`, `scikit-learn`, `pyyaml` y `python-dotenv`.
- Catálogo `backend/data/BCRPData-metadata.csv` (16 922 series; no se versiona, su sha256 queda en
  la procedencia).
- Para OE1 (búsqueda densa y planificador), OE3 y OE4: PostgreSQL con pgvector y el corpus
  indexado, una clave de OpenAI y acceso a la API de BCRPData. OE4 necesita además el backend en
  marcha en `http://127.0.0.1:8000` (o en `MACRO_EVAL_BACKEND`).

Las variables (`DATABASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `EMBED_MODEL`, `AUTH_SECRET`) se
leen de `backend/.env`; el segundo juez del OE3 usa `GEMINI_API_KEY`.

## Estructura

```
evaluation/
  config.yaml              semilla, modelos, precios, k, umbrales, tolerancias y presupuestos
  common.py                configuración, procedencia, cachés, guardado y control de gasto
  metrics.py               P@k, R@k, MRR, nDCG@k, percentiles, kappa y Spearman
  cifras.py                extracción de cifras de las descripciones y del informe
  build_golden_set_v3.py   genera el conjunto de consultas de referencia v3 (semilla 42)
  validate_golden_set.py   valida la estructura de los conjuntos
  rubric.md                rúbrica de 1 a 5 del juez
  run_oe1.py               localización de series: BM25, densa, densa con expansión, híbrida y planificador
  run_oe2.py               vistas generadas, reglas del selector y transformaciones frente a pandas
  run_oe3.py               asistente con y sin RAG calificado por el juez gpt-4o
  juez_alternativo.py      segundo juez del OE3 (Gemini o una API compatible)
  run_oe4.py               cifras frente a la API, línea base sin la plataforma, atribución y trazas
  run_system.py            latencia, costo y comportamiento ante la caída del proveedor
  comparar_v3test.py       plataforma con y sin los componentes de desambiguación y dominio
  run_detalle.py           conjuntos complementarios (nivel de detalle, multifuente)
  data/                    conjuntos de consultas y sus manifiestos con la huella SHA-256
  tests/                   pruebas de las métricas, del extractor de cifras y del instrumento
  results/, figures/       resultados y figuras
  .cache/                  caché de la API, de embeddings y de llamadas al modelo (no se versiona)
```

## Conjuntos de consultas

- `data/golden_set_v3.jsonl`: 320 consultas (220 de desarrollo y 100 de prueba). La partición de
  prueba se congeló antes de las mejoras; su huella está en `golden_set_v3.manifest.json` y en la
  procedencia de cada resultado. Es el conjunto de OE1, OE2 y OE4.
- `data/golden_set_v2.jsonl`: de él salen las 30 preguntas conceptuales reservadas del OE3.
- `data/multifuente_v1.jsonl`: consultas que piden fuentes distintas del BCRP.

El campo `estado_anotacion` conserva el valor con el que se congelaron las instancias; cambiarlo
alteraría la huella SHA-256 que cita la tesis.

## Corrida final

Desde la raíz del repositorio:

```powershell
env\Scripts\python.exe -m pytest evaluation/tests -q
env\Scripts\python.exe evaluation/run_oe1.py --golden data/golden_set_v3.jsonl
env\Scripts\python.exe evaluation/run_oe2.py --golden data/golden_set_v3.jsonl
env\Scripts\python.exe evaluation/run_oe3.py --golden data/golden_set_v2.jsonl --solo-test --sin-diagnostico --muestra-informes 10 --nombre oe3_explicacion_final_test
env\Scripts\python.exe evaluation/juez_alternativo.py --pausa 6
env\Scripts\python.exe evaluation/run_oe4.py todo --golden data/golden_set_v3.jsonl
env\Scripts\python.exe evaluation/run_system.py
env\Scripts\python.exe evaluation/comparar_v3test.py --base 1253ca4 --mejora 98b3f7e
```

Cada script acepta `--help` con todas sus opciones. Las cachés de `.cache/` hacen que repetir una
corrida no vuelva a pagar las llamadas ya hechas.

## Métodos

- **OE1**: serie principal pertinente frente a BM25 con McNemar exacto; MRR@12, Recall@12 y
  nDCG@12 con IC 95 % por bootstrap (10 000 remuestreos, semilla 42) y Wilcoxon.
- **OE2**: consultas con 3 a 6 vistas sin error; reglas R1–R12 en respuestas reales y en planes
  sintéticos; variaciones recalculadas con una implementación independiente en pandas.
- **OE3**: condición A (con RAG) frente a B (mismo prompt sin contexto) y B2 (prompt adaptado).
  Juez gpt-4o con temperatura 0, orden aleatorio y sin etiqueta de condición; Wilcoxon con
  corrección de Holm. El segundo juez califica las mismas 60 respuestas con la misma rúbrica.
- **OE4**: cada cifra de los gráficos y descripciones se compara con la API oficial con la
  tolerancia de `config.yaml`; la línea base es gpt-4o-mini sin la plataforma.

## Costos

Los precios por millón de tokens están en `config.yaml`. `common.CostTracker` suma el gasto con los
tokens que reporta la API y detiene la corrida si supera el presupuesto indicado.
