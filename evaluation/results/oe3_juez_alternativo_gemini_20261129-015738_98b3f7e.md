# OE3 — Segundo juez (gemini-3.6-flash, gemini)

- Respuestas: `results/oe3_explicacion_v2_test_20261014-071728_59afd5f.json` (sin regenerar).
- Juez 1: gpt-4o; juez 2: gemini-3.6-flash. Mismo prompt (sha256 `9dd2ee7ec175`), mismo mensaje y misma validación.
- Juzgadas: 60; no evaluadas: 0; gasto: 0,0465 USD.

## Acuerdo entre jueces (todas las respuestas juzgadas por ambos)

| Criterio | n | Kappa pond. | Spearman ρ | Acuerdo exacto | Acuerdo ±1 | Media J1 | Media J2 | J2 − J1 |
|---|---|---|---|---|---|---|---|---|
| fidelidad | 60 | 0,54 | 0,50 | 70,0 % | 83,3 % | 4,32 | 4,80 | 0,48 |
| relevancia | 60 | 0,86 | 0,69 | 83,3 % | 100,0 % | 4,67 | 4,77 | 0,10 |
| adecuacion_perfil | 60 | 0,57 | 0,47 | 86,7 % | 95,0 % | 4,82 | 4,83 | 0,02 |
| prudencia | 60 | 0,49 | 0,43 | 68,3 % | 91,7 % | 4,48 | 4,88 | 0,40 |

## Con RAG frente a sin RAG (A_con_rag_vs_B_sin_rag, conjunto de prueba)

| Criterio | J1: A / B | J1: p Holm | J2: A / B | J2: diferencia [IC 95 %] | J2: p Wilcoxon | J2: p Holm |
|---|---|---|---|---|---|---|
| fidelidad | 4,63 / 4,00 | 0,015 | 5,00 / 4,60 | 0,40 [0,10; 0,80] | 0,046 | 0,182 |
| relevancia | 4,73 / 4,60 | 0,553 | 4,80 / 4,73 | 0,07 [-0,27; 0,47] | 0,684 | 1,000 |
| adecuacion_perfil | 4,90 / 4,73 | 0,553 | 4,83 / 4,83 | 0,00 [-0,30; 0,30] | 0,891 | 1,000 |
| prudencia | 4,80 / 4,17 | 0,007 | 5,00 / 4,77 | 0,23 [0,00; 0,53] | 0,102 | 0,307 |
| promedio de los 4 | — | — | 4,91 / 4,73 | 0,17 | 0,176 | — |

## Longitud de la respuesta frente al puntaje medio

- Juez 1: ρ = -0,33 (p = 0,0090); juez 2: ρ = 0,07 (p = 0,6000).

## Sesgo residual que este análisis NO elimina

- La fidelidad se sigue juzgando contra el contexto recuperado por el propio RAG (mismo material de referencia para ambos jueces).
- Sin evaluación humana: el acuerdo entre dos jueces automáticos no equivale a validez frente a personas.
