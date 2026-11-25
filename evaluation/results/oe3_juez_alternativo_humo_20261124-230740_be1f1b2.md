# OE3 — Segundo juez (gemini-3.6-flash, gemini)

- Respuestas: `results/oe3_explicacion_v2_test_20261014-071728_59afd5f.json` (sin regenerar).
- Juez 1: gpt-4o; juez 2: gemini-3.6-flash. Mismo prompt (sha256 `9dd2ee7ec175`), mismo mensaje y misma validación.
- Juzgadas: 2; no evaluadas: 0; gasto: 0,0100 USD.

## Acuerdo entre jueces (todas las respuestas juzgadas por ambos)

| Criterio | n | Kappa pond. | Spearman ρ | Acuerdo exacto | Acuerdo ±1 | Media J1 | Media J2 | J2 − J1 |
|---|---|---|---|---|---|---|---|---|
| fidelidad | 2 | 0,00 | — | 50,0 % | 50,0 % | 4,00 | 5,00 | 1,00 |
| relevancia | 2 | — | — | 100,0 % | 100,0 % | 5,00 | 5,00 | 0,00 |
| adecuacion_perfil | 2 | — | — | 100,0 % | 100,0 % | 5,00 | 5,00 | 0,00 |
| prudencia | 2 | 0,00 | — | 50,0 % | 50,0 % | 4,00 | 5,00 | 1,00 |

## Con RAG frente a sin RAG (A_con_rag_vs_B_sin_rag, conjunto de prueba)

| Criterio | J1: A / B | J1: p Holm | J2: A / B | J2: diferencia [IC 95 %] | J2: p Wilcoxon | J2: p Holm |
|---|---|---|---|---|---|---|
| fidelidad | 4,63 / 4,00 | 0,015 | — / — | — [—; —] | — | — |
| relevancia | 4,73 / 4,60 | 0,553 | — / — | — [—; —] | — | — |
| adecuacion_perfil | 4,90 / 4,73 | 0,553 | — / — | — [—; —] | — | — |
| prudencia | 4,80 / 4,17 | 0,007 | — / — | — [—; —] | — | — |
| promedio de los 4 | — | — | — / — | — | — | — |

## Longitud de la respuesta frente al puntaje medio

- Juez 1: ρ = -1,00 (p = —); juez 2: ρ = — (p = —).

## Sesgo residual que este análisis NO elimina

- La fidelidad se sigue juzgando contra el contexto recuperado por el propio RAG (mismo material de referencia para ambos jueces).
- Sin evaluación humana: el acuerdo entre dos jueces automáticos no equivale a validez frente a personas.
