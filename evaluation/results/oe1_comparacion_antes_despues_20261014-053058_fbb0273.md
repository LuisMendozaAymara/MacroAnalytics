# OE1 — Comparación antes (b0589c9) vs después (fbb0273), split test (n = 34)

- Antes: `oe1_recuperacion_20261013-232831_b0589c9.json`
- Después: `oe1_recuperacion_20261014-053027_fbb0273.json`
- Registro de la corrida: `oe1_corrida_20261014-000238_fbb0273.log`
- Corpus antes/después: e50a1614f683 / e50a1614f683; golden set idéntico; config idéntica.
- Delta = después − antes. Las cifras de la tesis son las de test.

## 1. Recuperación global (test)

### (a) BM25 léxico

| Métrica | Antes | Después | Δ |
|---|---:|---:|---:|
| mrr@12 | 0.397 | 0.397 | +0.000 |
| p@5 | 0.200 | 0.200 | +0.000 |
| r@5 | 0.350 | 0.350 | +0.000 |
| ndcg@5 | 0.320 | 0.320 | +0.000 |
| p@8 | 0.140 | 0.140 | +0.000 |
| r@8 | 0.392 | 0.392 | +0.000 |
| ndcg@8 | 0.341 | 0.341 | +0.000 |
| p@12 | 0.103 | 0.103 | +0.000 |
| r@12 | 0.426 | 0.426 | +0.000 |
| ndcg@12 | 0.350 | 0.350 | +0.000 |

### (b) Denso

| Métrica | Antes | Después | Δ |
|---|---:|---:|---:|
| mrr@12 | 0.376 | 0.376 | +0.000 |
| p@5 | 0.182 | 0.182 | +0.000 |
| r@5 | 0.326 | 0.326 | +0.000 |
| ndcg@5 | 0.286 | 0.286 | +0.000 |
| p@8 | 0.132 | 0.132 | +0.000 |
| r@8 | 0.377 | 0.377 | +0.000 |
| ndcg@8 | 0.316 | 0.316 | +0.000 |
| p@12 | 0.088 | 0.088 | +0.000 |
| r@12 | 0.377 | 0.377 | +0.000 |
| ndcg@12 | 0.316 | 0.316 | +0.000 |

### (c) Denso + expansión

| Métrica | Antes | Después | Δ |
|---|---:|---:|---:|
| mrr@12 | 0.357 | 0.357 | +0.000 |
| p@5 | 0.182 | 0.182 | +0.000 |
| r@5 | 0.326 | 0.326 | +0.000 |
| ndcg@5 | 0.275 | 0.275 | +0.000 |
| p@8 | 0.132 | 0.132 | +0.000 |
| r@8 | 0.377 | 0.377 | +0.000 |
| ndcg@8 | 0.304 | 0.304 | +0.000 |
| p@12 | 0.088 | 0.088 | +0.000 |
| r@12 | 0.377 | 0.377 | +0.000 |
| ndcg@12 | 0.304 | 0.304 | +0.000 |

### (d) Plataforma completa

| Métrica | Antes | Después | Δ |
|---|---:|---:|---:|
| mrr@12 | 0.330 | 0.330 | +0.000 |
| p@5 | 0.165 | 0.165 | +0.000 |
| r@5 | 0.297 | 0.297 | +0.000 |
| ndcg@5 | 0.253 | 0.253 | +0.000 |
| p@8 | 0.121 | 0.121 | +0.000 |
| r@8 | 0.348 | 0.348 | +0.000 |
| ndcg@8 | 0.282 | 0.282 | +0.000 |
| p@12 | 0.088 | 0.088 | +0.000 |
| r@12 | 0.377 | 0.377 | +0.000 |
| ndcg@12 | 0.292 | 0.292 | +0.000 |

Consultas test cuyo top-12 cambió entre corridas: bm25 0/34, denso 0/34, denso_exp 0/34, plataforma 0/34.

## 2. Por tipo (test): MRR@12, R@8 y nDCG@8

| Config | Tipo | n | MRR@12 antes | MRR@12 después | R@8 antes | R@8 después | nDCG@8 antes | nDCG@8 después |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| bm25 | ambigua | 6 | 0.019 | 0.019 | 0.000 | 0.000 | 0.000 | 0.000 |
| bm25 | canonica | 8 | 0.516 | 0.516 | 0.469 | 0.469 | 0.458 | 0.458 |
| bm25 | comparacion | 7 | 0.381 | 0.381 | 0.274 | 0.274 | 0.261 | 0.261 |
| bm25 | regional | 7 | 0.762 | 0.762 | 0.905 | 0.905 | 0.715 | 0.715 |
| bm25 | typo | 6 | 0.210 | 0.210 | 0.222 | 0.222 | 0.181 | 0.181 |
| denso | ambigua | 6 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| denso | canonica | 8 | 0.214 | 0.214 | 0.250 | 0.250 | 0.234 | 0.234 |
| denso | comparacion | 7 | 0.214 | 0.214 | 0.190 | 0.190 | 0.165 | 0.165 |
| denso | regional | 7 | 0.750 | 0.750 | 0.810 | 0.810 | 0.626 | 0.626 |
| denso | typo | 6 | 0.722 | 0.722 | 0.639 | 0.639 | 0.553 | 0.553 |
| denso_exp | ambigua | 6 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| denso_exp | canonica | 8 | 0.214 | 0.214 | 0.250 | 0.250 | 0.234 | 0.234 |
| denso_exp | comparacion | 7 | 0.214 | 0.214 | 0.190 | 0.190 | 0.166 | 0.166 |
| denso_exp | regional | 7 | 0.655 | 0.655 | 0.810 | 0.810 | 0.569 | 0.569 |
| denso_exp | typo | 6 | 0.722 | 0.722 | 0.639 | 0.639 | 0.553 | 0.553 |
| plataforma | ambigua | 6 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| plataforma | canonica | 8 | 0.214 | 0.214 | 0.250 | 0.250 | 0.234 | 0.234 |
| plataforma | comparacion | 7 | 0.214 | 0.214 | 0.190 | 0.190 | 0.167 | 0.167 |
| plataforma | regional | 7 | 0.526 | 0.526 | 0.667 | 0.667 | 0.461 | 0.461 |
| plataforma | typo | 6 | 0.722 | 0.722 | 0.639 | 0.639 | 0.553 | 0.553 |

(El JSON trae P@k/R@k/nDCG@k para k = 5, 8, 12 por tipo.)

## 3. Plataforma vs BM25 (test): IC 95 % bootstrap pareado (10 000 remuestreos, semilla 42) y Wilcoxon

| Métrica | Corrida | Media plataforma | Media BM25 | Diferencia | IC 95 % | Wilcoxon p | gana plat./BM25/empates |
|---|---|---:|---:|---:|---|---:|---|
| mrr@12 | antes | 0.330 | 0.397 | -0.067 | [-0.213, +0.081] | 0.396 | 4/10/20 |
| mrr@12 | despues | 0.330 | 0.397 | -0.067 | [-0.213, +0.081] | 0.396 | 4/10/20 |
| r@8 | antes | 0.348 | 0.392 | -0.044 | [-0.169, +0.078] | 0.454 | 5/7/22 |
| r@8 | despues | 0.348 | 0.392 | -0.044 | [-0.169, +0.078] | 0.454 | 5/7/22 |
| ndcg@8 | antes | 0.282 | 0.341 | -0.058 | [-0.173, +0.057] | 0.248 | 6/12/16 |
| ndcg@8 | despues | 0.282 | 0.341 | -0.058 | [-0.173, +0.057] | 0.248 | 6/12/16 |

Plataforma después vs antes (pareado por consulta):

| Métrica | Diferencia | IC 95 % | Wilcoxon p | mejora/empeora/igual |
|---|---:|---|---:|---|
| mrr@12 | +0.000 | [+0.000, +0.000] | — | 0/0/34 |
| r@8 | +0.000 | [+0.000, +0.000] | — | 0/0/34 |
| ndcg@8 | +0.000 | [+0.000, +0.000] | — | 0/0/34 |

## 4. Planificador de extremo a extremo (test)

**Antes (b0589c9): no disponible** — el paso del planificador quedó detenido más de 90 min y nunca terminó; el JSON de b0589c9 se guardó sin métricas de planificador. No hay comparación antes/después posible para estas métricas.

| Indicador (después) | Valor |
|---|---:|
| Instancias | 34 |
| Plan normal | 31 |
| Fuera de dominio (OutOfDomain) | 1 |
| Aclaración pedida al usuario (ask_user) | 2 |
| Timeouts (> límite) | 0 |
| Errores | 0 |
| % códigos del plan validados en catálogo | 100.0 % (71 códigos) |
| % planes con 100 % de códigos válidos | 97.1 % |
| % códigos escritos por el LLM que existen | 100.0 % (43 códigos) |
| Acierto top-1 (relevante) | 44.1 % (n = 34) |
| Top-1 idóneo (grado 2) | 38.2 % |
| Alguna relevante en el plan | 55.9 % |
| Periodo exacto | 80.0 % (n = 20) |
| Periodo cubre | 90.0 % |
| Tipo de análisis correcto | 77.4 % (n = 31) |
| % planes con LLM | 73.5 % |
| Latencia p50 / p95 (s) | 9.930 / 15.313 |

Por tipo (después, test):

| Tipo | n | top-1 | periodo exacto | periodo cubre | análisis | fuera dominio | aclaración | timeout |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ambigua | 6 | 0.0 % | — | — | 66.7 % | 0 | 2 | 0 |
| canonica | 8 | 62.5 % | 100.0 % | 100.0 % | 75.0 % | 0 | 0 | 0 |
| comparacion | 7 | 28.6 % | 60.0 % | 80.0 % | 85.7 % | 0 | 0 | 0 |
| regional | 7 | 100.0 % | 60.0 % | 80.0 % | 100.0 % | 0 | 0 | 0 |
| typo | 6 | 16.7 % | 100.0 % | 100.0 % | 50.0 % | 1 | 0 | 0 |

- fuera_de_dominio: typ_08
- aclaracion: amb_06, amb_07

## 5. Lectura

- El código de recuperación para búsquedas solo de series (`retrieve` con `doc_types=['series']`, `series_candidates_for_query`, `_rerank_series_hits`) no cambió entre ambos commits; el cambio de `retrieve` solo afecta a glosario/metodología. Se volvió a consultar pgvector (la caché de rankings ahora incluye el commit), por lo que cualquier diferencia en recuperación proviene del índice HNSW aproximado, no del código.
- Las métricas del planificador solo existen para la corrida posterior; los cambios del sistema entre commits (guardia de dominio, política de aclaración, correcciones del lote 2) afectan a este paso, no a la recuperación pura.
- Arnés: se añadió un tiempo límite por consulta del planificador (asyncio.wait_for, 90 s), registro de progreso y conteo separado de fuera_de_dominio / aclaración / timeout (evaluation/run_oe1.py; sin cambios en código de producción).
- Gasto estimado de la corrida posterior: 0.015558 USD en 39 llamadas (presupuesto 0.3 USD).

## 6. Observaciones adicionales

- **Corrida colgada:** La caché del planificador (evaluation/.cache/planificador_oe1.sqlite) solo contiene 15 planes de la corrida que se colgó y sus claves corresponden al commit 372e3ef (no a b0589c9): 13 de dev y 2 de test (amb_01, amb_02). La corrida se detuvo en la instancia 16 (test amb_04); en fbb0273 amb_04 respondió en 2,0 s. Una de esas 15 (dev typ_02) tardó 520,9 s. Es una referencia parcial intermedia, no una línea base b0589c9.
- Referencia parcial 372e3ef vs fbb0273 (mismas 15 consultas): mismo plan en can_06, cmp_02, cmp_06, cmp_10 (mismo conjunto, otro orden), reg_03, reg_04, reg_06, amb_02 (test); plan distinto en amb_03 (ahora aclaración), amb_08, can_08, can_09, typ_01, typ_02, amb_01 (test). Latencia mediana 18,4 s → 10,5 s.
- typ_08 «desempelo en lima metropolitana» (relevante PN38063GM) se rechazó como fuera de dominio: falso rechazo de la guardia de dominio ante una errata de «desempleo».
- can_04 «¿A cuánto estuvo el dólar en 2024?»: el LLM la declaró fuera de dominio, el backend lo invalidó (consulta económica) y degradó a plan local con series CD111xx; top-1 no relevante (esperado PN01207PM).
- amb_06 «crédito» y amb_07 «reservas» devuelven aclaración (ask_user=True), comportamiento esperado para consultas ambiguas; en OE1 se ejecutaron sus opciones.
- Planes con códigos duplicados: amb_02 (PN01234PM x3), amb_05 (PN38945BM x2), typ_07 (RD38153BM x2); inflan el conteo de códigos validados (71).
- Sin timeouts ni errores: las 48 consultas terminaron (latencia máx. 19,6 s).
