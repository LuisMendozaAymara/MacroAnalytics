# Evaluaciones

Resultados de la evaluación final de MacroAnalytics y el cuaderno que los visualiza. Todo lo que hay aquí es copia exacta
de los archivos que produjo el arnés de evaluación (`evaluation/`) en la corrida final del **28 de noviembre de 2026**
(versión del código `98b3f7e`, semilla 42). Son las mismas cifras de la tesis (capítulo V) y del artículo.

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/LuisMendozaAymara/MacroAnalytics/blob/main/evaluaciones/MacroAnalytics_resultados.ipynb)

## El cuaderno

[`MacroAnalytics_resultados.ipynb`](MacroAnalytics_resultados.ipynb) lee las respuestas registradas consulta por consulta y
recalcula las tablas y figuras de la tesis: no tiene ninguna cifra escrita a mano. Al final compara 40 valores recalculados
con los publicados en la tesis, y los 40 coinciden.

- **En GitHub** se ve ya ejecutado, con tablas y gráficos.
- **En Google Colab**, *Entorno de ejecución → Ejecutar todas*. La primera celda descarga esta carpeta del repositorio; si el
  repositorio no es accesible, pide subir el `.zip` (de esta carpeta o del repositorio completo).
- **En local**, con Python 3.10 o superior y `pandas`, `numpy`, `scipy`, `scikit-learn`, `matplotlib` y `jupyter`, se abre
  desde esta carpeta.

No necesita claves de API ni la base de datos.

## Contenido

| Carpeta | Qué contiene | Tablas de la tesis |
|---|---|---|
| `00_conjunto_de_prueba/` | Golden set v3 (320 consultas: 220 de desarrollo y 100 de prueba) y su manifiesto con la huella SHA-256 `1c2a28d9…` fijada antes de las mejoras; golden set v2, del que salen las 30 preguntas conceptuales del OE3 | 26 |
| `01_oe1_localizacion_de_series/` | `oe1_recuperacion`: rankings de BM25, densa, densa con expansión e híbrida por consulta, con sus métricas; `oe1_planificador`: el plan de cada consulta (series, periodo, tipo de análisis, latencia) | 30, 31, 32 · Fig. 18 |
| `02_oe2_automatizacion_de_graficos/` | Una fila por consulta con las vistas generadas, su número y la latencia; conformidad de las reglas R1–R12 en respuestas reales y en 10 368 planes sintéticos; exactitud de las transformaciones | 33 · Fig. 19 |
| `03_oe3_explicacion_con_rag/` | Respuestas con y sin RAG, contexto recuperado, juicios del juez gpt-4o y del segundo juez gemini-3.6-flash, y la rúbrica | 34, 35 · Fig. 20 |
| `04_oe4_trazabilidad_de_cifras/` | `oe4_respuestas_crudas`: las respuestas completas de la plataforma a las 100 consultas; `oe4_cifras_graficos`: las 7 403 cifras cotejadas con la API; `oe4_linea_base`: gpt-4o-mini sin la plataforma; `oe4_cifras_llm`: cifras del informe del analista | 36, 37 |
| `05_contribucion_de_componentes/` | Plataforma con y sin los componentes de desambiguación y control del dominio; prueba multifuente (Banco Mundial, FMI, MEF, INEI) | 38 |
| `figuras/` | Figuras generadas por el arnés en la misma corrida | 18–20 |

Los nombres de archivo llevan la fecha de la corrida y la versión del código (`_AAAAMMDD-HHMMSS_<commit>`), y cada JSON
guarda en `procedencia` los modelos, la semilla, la versión y la huella del conjunto de consultas. La relación entre cada
resultado y su archivo es la del Anexo 5 de la tesis.

## Resultados principales

| Objetivo | Métrica | Resultado | Línea base o meta |
|---|---|---|---|
| OE1 | Serie principal pertinente | 80,0 % (68 de 85) | BM25: 17,6 % (McNemar p < ,001) |
| OE1 | Periodo exacto / códigos validados | 95,4 % (62 de 65) / 100 % (119 de 119) | Se reporta |
| OE2 | Consultas con 3 a 6 vistas sin error | 97,4 % (75 de 77) | Meta 100 % |
| OE2 | Reglas del selector y transformaciones | 100 % | Meta 100 % |
| OE3 | Fidelidad / prudencia con RAG | 4,63 / 4,80 | Sin RAG: 4,00 / 4,17 (Holm < ,05) |
| OE4 | Cifras incorrectas en gráficos y descripciones | 0 de 7 403 | Meta 0 % |
| OE4 | Cifra puntual correcta | 75,0 % (21 de 28) | gpt-4o-mini sin la plataforma: 3,6 % |
| OE4 | Fuente atribuida | 100 % (84 de 84) | Meta 100 % |

## Cómo se generaron

Los scripts del arnés están en [`../evaluation/`](../evaluation/) (`run_oe1.py`, `run_oe2.py`, `run_oe3.py`, `run_oe4.py`,
`juez_alternativo.py`, `comparar_v3test.py`), con la configuración en `evaluation/config.yaml`. Volver a ejecutarlos
requiere el backend en marcha, la base de datos y una clave de OpenAI; este cuaderno, en cambio, solo lee los resultados ya
registrados.
