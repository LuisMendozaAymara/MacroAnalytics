# OE3 — Segundo juez (gemini-3.6-flash, gemini)

- Respuestas: `results/oe3_explicacion_v2_test_20261014-071728_59afd5f.json` (sin regenerar).
- Juez 1: gpt-4o; juez 2: gemini-3.6-flash. Mismo prompt (sha256 `9dd2ee7ec175`), mismo mensaje y misma validación.
- Juzgadas: 25; no evaluadas: 0; gasto: 0,0052 USD.
- **RESULTADO PARCIAL: faltan 35 respuestas por juzgar. No citar estas cifras.**

## Acuerdo entre jueces (todas las respuestas juzgadas por ambos)

| Criterio | n | Kappa pond. | Spearman ρ | Acuerdo exacto | Acuerdo ±1 | Media J1 | Media J2 | J2 − J1 |
|---|---|---|---|---|---|---|---|---|
| fidelidad | 25 | 0,57 | 0,58 | 56,0 % | 80,0 % | 3,96 | 4,64 | 0,68 |
| relevancia | 25 | 0,89 | 0,72 | 80,0 % | 100,0 % | 4,56 | 4,68 | 0,12 |
| adecuacion_perfil | 25 | 0,75 | 0,72 | 84,0 % | 96,0 % | 4,72 | 4,68 | -0,04 |
| prudencia | 25 | 0,38 | 0,46 | 48,0 % | 84,0 % | 4,16 | 4,84 | 0,68 |

## Con RAG frente a sin RAG (A_con_rag_vs_B_sin_rag, conjunto de prueba)

| Criterio | J1: A / B | J1: p Holm | J2: A / B | J2: diferencia [IC 95 %] | J2: p Wilcoxon | J2: p Holm |
|---|---|---|---|---|---|---|
| fidelidad | 4,63 / 4,00 | 0,015 | 5,00 / 5,00 | 0,00 [0,00; 0,00] | — | — |
| relevancia | 4,73 / 4,60 | 0,553 | 4,67 / 5,00 | -0,33 [-1,00; 0,00] | 1,000 | 1,000 |
| adecuacion_perfil | 4,90 / 4,73 | 0,553 | 4,83 / 5,00 | -0,17 [-0,50; 0,00] | 1,000 | 1,000 |
| prudencia | 4,80 / 4,17 | 0,007 | 5,00 / 5,00 | 0,00 [0,00; 0,00] | — | — |
| promedio de los 4 | — | — | 4,88 / 5,00 | -0,12 | 1,000 | — |

## Longitud de la respuesta frente al puntaje medio

- Juez 1: ρ = -0,07 (p = 0,7501); juez 2: ρ = 0,25 (p = 0,2214).

## Sesgo residual que este análisis NO elimina

- La fidelidad se sigue juzgando contra el contexto recuperado por el propio RAG (mismo material de referencia para ambos jueces).
- Sin evaluación humana: el acuerdo entre dos jueces automáticos no equivale a validez frente a personas.
