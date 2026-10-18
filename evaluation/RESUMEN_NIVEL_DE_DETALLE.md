# Nivel de detalle: evolución de la plataforma (rama `mejora-rag`)

Todas las cifras salen de archivos en `results/` con su procedencia (commit medido, commit del
instrumento, sha256 del conjunto). Los conjuntos `detalle_v*` son **borradores para revisión del
asesor**. Cada conjunto se congeló en git antes de su primera corrida. Tras usarse para medir un
ciclo pasó a ser de **desarrollo**, y la medición del ciclo siguiente se hizo con un conjunto nuevo.

## Efecto neto: código original vs. código final (conjunto de prueba `detalle_v5`, con LLM)

`detalle_v5`: 120 preguntas, 20 por nivel (N1 tema general … N6 combinada). Ningún ciclo de ajuste
lo usó.

- Código original: `2357779`, anterior al refactor, con tablas de códigos fijas.
- Código final: `5cde30a`.
- Mismo instrumento, mismo modelo (gpt-4o-mini), caché de periodos aislada y `PLAN_CACHE=0`.
- Archivo: `results/detalle_v5_comparacion_original_llm_vs_despues_llm_20261018-145223_ac2b730.md`.

| Métrica (120 pares) | Original | Final | mejora / empeora | p McNemar | p Holm |
|---|---|---|---|---|---|
| Respondida | 114 | 110 | 5 / 9 | 0,424 | 1,000 |
| Acierto de serie | 73 | 75 | 23 / 21 | 0,880 | 1,000 |
| Acierto de serie principal | 51 | 68 | 27 / 10 | 0,008 | 0,061 |
| Periodo correcto (n = 38) | 10 | 19 | 10 / 1 | 0,012 | 0,082 |
| Tipo de análisis correcto (n = 100) | 61 | 80 | 28 / 9 | 0,003 | **0,023** |
| Cobertura multi-serie (n = 20) | 8 | 8 | 4 / 4 | 1,000 | 1,000 |
| Sin cifras incorrectas | 105/105 | 105/105 | — | — | — |

| | Original | Final |
|---|---|---|
| Cifras graficadas incorrectas | 0 / 56 500 | 0 / 38 492 |
| Latencia p50 / p95 | 24,8 / 29,7 s | 9,3 / 12,8 s |
| Periodo correcto en preguntas que dependen de conocimiento del mundo (n = 21) | 0 | 6 |
| Preguntas simples: serie principal correcta (n = 48) | 24 | 32 |

**Lectura.**
- El tipo de análisis mejora de forma significativa tras Holm.
- La serie principal (+17) y el periodo (+9) mejoran con p < 0,05 sin corregir, pero no alcanzan
  significancia tras Holm.
- La serie correcta, la cobertura multi-serie y las respondidas no cambian de forma significativa.
- La exactitud numérica se mantiene en 0 cifras incorrectas.
- La latencia baja a menos de la mitad.

## Ciclos (cada uno medido en un conjunto nuevo, con LLM)

| Ciclo | Conjunto de prueba | Serie principal antes → después | Respondidas | Conclusión |
|---|---|---|---|---|
| Plan en 4 etapas + periodos por API | `detalle_v3` (90) | 48 → 54 | 86 → 78 | Más aclaraciones de las debidas; se corrigió en el ciclo siguiente |
| Sin aclaraciones de más + periodos verificados | `detalle_v4` (90) | 52 → 57 | 80 → 86 | Mejora consistente en todas las métricas, no significativa tras Holm |
| Un concepto por serie + caché de planes | `detalle_v5` (120) | 67 → 68 | 112 → 110 | Sin efecto en prueba: las ganancias de desarrollo no se trasladaron |

**Lección metodológica.** Varios ajustes mejoraban mucho en desarrollo y poco o nada en prueba. Por
eso, en la tesis conviene reportar solo las cifras de los conjuntos de prueba. Las cifras de
desarrollo deben presentarse como lo que son.

## Informe del analista: RAG vs. sin RAG (desarrollo)

- Conjunto: golden set v1, 32 consultas.
- Ablación: `ECONOMIST_REPORT_RAG=0` en el mismo commit.
- Juez: gpt-4o.
- Archivo: `results/informe_rag_dev_comparacion_20261018-114757_87efe96.md`.

Resultados:
- **Fidelidad:** 4,41 → 4,50 (p = 0,64).
- **Relevancia:** 4,16 → 4,25 (p = 0,47).
- **Adecuación al perfil:** 4,72 → 4,88 (p = 0,025).
- **Prudencia:** 4,47 → 4,50 (p = 0,96).
- **Comparaciones:** son las que más ganan (fidelidad 4,0 → 4,7).
- **Citas:** solo el 28 % de los informes cita sus fuentes.

## Limitaciones

- Los conjuntos y sus etiquetas son borradores sin revisión del asesor. Varias «fallas» de serie
  pueden ser variantes aceptables (p. ej. series anual/mensual del mismo indicador).
- Con 90–120 preguntas, las diferencias de unos pocos puntos no alcanzan significancia.
- El modo sin LLM perdió respuestas al eliminar las tablas fijas: en `detalle_v3` pasó de 74 a 64
  respondidas, 11 de ellas porque ahora pide las fechas de eventos y gobiernos. En `detalle_v5`
  no se midió el código original sin LLM.
- El periodo de entidades recientes (p. ej. «el actual presidente») depende de la búsqueda web y
  puede terminar en una aclaración.
