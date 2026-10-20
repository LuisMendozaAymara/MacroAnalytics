# Preguntas «por qué» — A (DOC_SOURCES=0) vs. B (DOC_SOURCES=1)

- Archivos: `porque_v1_A_20261020-052150_f7841fd.json` (commit f7841fd) y `porque_v1_B_20261020-051250_f7841fd.json` (commit f7841fd).
- Wilcoxon de rangos con signo (bilateral) e IC 95 % bootstrap (10 000 réplicas, semilla 42) de la diferencia pareada B - A; Holm entre los 4 criterios.
- McNemar exacto (binarias) o Wilcoxon + IC bootstrap (continuas) sobre informes presentes en ambas condiciones; Holm entre las métricas de chequeo.
- Entradas idénticas entre condiciones: series 42/42, periodo 42/42, tipo de respuesta 42/42.

## Juez (n = 42 pares)

| Criterio | A | B | B − A | IC 95 % | Wilcoxon p | p Holm | gana B / empate / gana A |
|---|---|---|---|---|---|---|---|
| fidelidad | 3.21 | 3.43 | 0.21 | [-0.02, 0.45] | 0.090 | 0.269 | 9 / 30 / 3 |
| relevancia | 3.48 | 3.50 | 0.02 | [-0.12, 0.17] | 0.739 | 0.739 | 3 / 36 / 3 |
| adecuacion_perfil | 4.52 | 4.60 | 0.07 | [-0.02, 0.17] | 0.180 | 0.359 | 4 / 37 / 1 |
| prudencia | 3.76 | 3.95 | 0.19 | [0.02, 0.38] | 0.057 | 0.228 | 7 / 33 / 2 |
| promedio_4 | 3.74 | 3.87 | 0.12 | [-0.01, 0.26] | 0.072 | — | 10 / 28 / 4 |

## Chequeos deterministas (n = 42 pares)

| Métrica | A | B | Diferencia / discordantes | p | p Holm |
|---|---|---|---|---|---|
| Informe con citas válidas | 16/42 | 21/42 | mejora 5 · empeora 0 | 0.062 | 0.188 |
| Citas verificadas contra los fragmentos (tasa por informe) | 0.65 | 0.66 | 0.01 [-0.12, 0.15] (n=16) | 0.705 | 0.705 |
| Fuentes fechadas que se solapan con el periodo (prop. por informe) | — | — | — [—, —] (n=0) | — | — |
| N.º de fuentes fechadas que se solapan con el periodo | 0.00 | 0.31 | 0.31 [0.07, 0.60] (n=42) | 0.034 | 0.136 |
| Cifras no respaldadas por el material (n.º por informe) | 0.05 | 0.07 | 0.02 [0.00, 0.07] (n=42) | 0.317 | 0.635 |
