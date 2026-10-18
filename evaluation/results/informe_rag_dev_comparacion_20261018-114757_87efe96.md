# Informe del analista con RAG — antes vs. después (DESARROLLO)

> **Conjunto de DESARROLLO** (golden set v1, tipos canónica/regional/comparación). No es el test reservado de la tesis (golden set v2).

- Archivos: `informe_rag_dev_antes_20261018-114410_87efe96.json` (antes, commit 87efe96) y `informe_rag_dev_despues_20261018-114740_87efe96.json` (después, commit 87efe96).
- Pares evaluados: 32. Juez gpt-4o (rúbrica `rubric.md`, código de `run_oe3.py`, condición INF), temperatura 0, seed 42; IC 95 % bootstrap (10 000 réplicas) de la diferencia pareada; Wilcoxon de rangos con signo (bilateral).
- Entradas idénticas entre fases (cachés de planificador, DuckDuckGo y BCRPData): series 32/32, periodo 32/32.

## Puntajes del juez (1–5)

| Criterio | Antes | Después | Diferencia | IC 95 % | Wilcoxon p | gana después / empate / gana antes |
|---|---|---|---|---|---|---|
| Fidelidad | 4.41 | 4.50 | +0.09 | [-0.22, +0.44] | 0.638 | 6 / 22 / 4 |
| Relevancia | 4.16 | 4.25 | +0.09 | [-0.16, +0.34] | 0.467 | 8 / 18 / 6 |
| Adecuación al perfil | 4.72 | 4.88 | +0.16 | [+0.03, +0.28] | 0.025 | 5 / 27 / 0 |
| Prudencia | 4.47 | 4.50 | +0.03 | [-0.31, +0.38] | 0.964 | 6 / 21 / 5 |
| Promedio 4 criterios | 4.44 | 4.53 | +0.09 | [-0.12, +0.33] | 0.418 | 11 / 15 / 6 |

## Por tipo de consulta (medias antes → después)

| Tipo | n | Fidelidad | Relevancia | Adecuación | Prudencia |
|---|---|---|---|---|---|
| canonica | 12 | 4.83 → 4.58 | 4.75 → 4.50 | 5.00 → 5.00 | 4.83 → 4.58 |
| regional | 10 | 4.30 → 4.20 | 4.10 → 3.90 | 4.60 → 4.80 | 4.40 → 4.20 |
| comparacion | 10 | 4.00 → 4.70 | 3.50 → 4.30 | 4.50 → 4.80 | 4.10 → 4.70 |

## Chequeos deterministas (mismo chequeo aplicado a ambas fases)

| Indicador | Antes | Después |
|---|---|---|
| Informes con citas [n] | 0 % | 28 % |
| Citas por informe (media) | 0.00 | 0.50 |
| Citas a números inexistentes | 0 | 0 |
| Menciona años fuera del periodo graficado | 0/32 (0 %) | 0/32 (0 %) |
| Menciona años fuera del periodo esperado (golden) | 2/26 | 2/26 |
| Comparación que omite una serie graficada | 3/9 (33 %) | 1/9 (11 %) |

Fuentes del informe (después): media 3.91 por informe; 29 informes con al menos una fuente.

Longitud media (palabras): antes 176, después 181.

Gasto estimado (precio de lista): antes 0.1462 USD, después 0.2898 USD, total 0.4360 USD.
