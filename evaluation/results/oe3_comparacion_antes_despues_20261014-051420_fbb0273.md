# OE3 — Comparación antes / después del ajuste de recuperación

- Antes: `oe3_explicacion_20261013-231458_b0589c9.json` (commit b0589c9, índice HNSW para todos los tipos).
- Después: `oe3_explicacion_20261014-050932_fbb0273.json` (commit fbb0273; incluye 65dab55: glosario/metodología con búsqueda exacta, series con HNSW).
- Mismas instancias (8 conceptuales test + 4 dev; 8 informes test), semilla 42, juez gpt-4o a temperatura 0, misma rúbrica y prompt del juez, mismas condiciones A / B / B2 (+ D diagnóstico).
- IC 95 %: bootstrap de 10 000 réplicas (semilla 42). Wilcoxon de rangos con signo, bilateral, sin las diferencias nulas (zero_method=wilcox).

## Veredicto

- A después − B (test, n=8): fidelidad +0,625; relevancia +0,000; adecuación al perfil +0,125; prudencia +0,625.
- A después − B2 (test, n=8): fidelidad +0,250; relevancia +0,000; adecuación al perfil +0,125; prudencia +0,125.
- A después − A antes (test, n=8): fidelidad +0,875; relevancia +1,375; adecuación al perfil +0,875; prudencia +0,500.

## Lectura (redactada por el autor del análisis sobre las tablas de abajo)

- **El ajuste corrige la regresión.** Con la búsqueda exacta de glosario/metodología, el recall de contexto de A en test sube de 0,17 a 0,79 (igual al diagnóstico D de la primera corrida) y la precisión de 0,05 a 0,25. Ninguna respuesta de A dice ya que "el contexto no cubre" la pregunta (antes 3/8 en test, 5/12 en total). A pasa de 3,62 a 5,00 en relevancia y de 4,12 a 5,00 en adecuación al perfil; A después obtiene 5 en los cuatro criterios en las 12 preguntas, igual que D.
- **¿Mejora RAG frente a no-RAG? Sí en dirección, no de forma concluyente.** A después ≥ B en todas las instancias y criterios (ninguna gana de B). Frente a B, la ventaja está en fidelidad (+0,62) y prudencia (+0,62), con IC bootstrap que excluye 0, pero Wilcoxon p = 0,125 en test (con 4 pares no nulos, 0,125 es el p mínimo alcanzable); en dev+test (n=12) fidelidad p = 0,031 y prudencia p = 0,062. Relevancia empata (5,00 vs 5,00) y adecuación al perfil difiere en 0,12 (p = 1). Frente a B2 (prompt adaptado, línea base más fuerte) las diferencias son de 0,12-0,25 y ninguna es significativa. Conclusión honesta: RAG ya NO empeora la explicación y la mejora de forma consistente pero pequeña, concentrada en fidelidad/prudencia; con n=8 no hay significancia estadística.
- **Límites que deben declararse.** (1) Efecto techo: A está en 5,00 en todo, así que la escala ya no discrimina. (2) Asimetría a favor de A en fidelidad: el material de referencia del juez es el contexto que recuperó A, de modo que A cita justo ese material y B puede perder puntos por afirmaciones correctas pero ausentes del contexto. (3) Sensibilidad del juez al material de referencia: las respuestas de B y B2 son textualmente idénticas a la primera corrida y aun así su puntaje cambió (B fidelidad 4,12 → 4,38, adecuación 5,00 → 4,88, prudencia 4,25 → 4,38) solo porque cambió el contexto mostrado al juez; diferencias de ese tamaño (≈0,1-0,3) no deben interpretarse. (4) A se regeneró a temperatura 0,3 (la de producción): parte del cambio de A antes → después es variación de muestreo, no solo del contexto. (5) Juez y generador son de OpenAI (riesgo de autopreferencia) y la revisión humana sigue pendiente.
- **Informes del economista.** `economist_analyst.py` es byte a byte el mismo que en la primera corrida (mismo sha256 y mismo prompt de sistema por consulta): la diferenciación por audiencia ya estaba presente en la primera medición (commit 1abf6ce, anterior a b0589c9), así que esta corrida NO mide un efecto de cambio de prompt. Los informes se regeneraron porque cambió `main.py`; en 5 de 8 consultas cambiaron los datos entregados al redactor (ajustes de rango de fechas/BCRP posteriores). Resultado: fidelidad 3,50 → 3,88, relevancia 3,75 → 3,75, adecuación 4,75 → 4,75, prudencia 4,12 → 4,00; ningún cambio significativo.

## Controles de la corrida

- `mismas_instancias`: True
- `mismo_prompt_juez`: True
- `misma_rubrica`: True
- `mismo_config`: True
- `mismo_golden_set`: True
- `mismo_corpus`: True
- `semilla`: 42
- `bootstrap_reps`: 10000
- `versiones_modelo_antes`: {'gpt-4o-mini': ['gpt-4o-mini-2024-07-18'], 'gpt-4o': ['gpt-4o-2024-08-06']}
- `versiones_modelo_despues`: {'gpt-4o-mini': ['gpt-4o-mini-2024-07-18'], 'gpt-4o': ['gpt-4o-2024-08-06']}
- `A_regenerada_sin_cache`: True
- `B_B2_respuesta_identica_a_primera_corrida`: True
- `B_B2_juez_con_contexto_A_despues`: True
- `informes_regenerados_sin_cache`: True

Nota sobre B y B2: el generador recibe exactamente la misma solicitud que en la primera corrida, por lo que se reutilizó la respuesta cacheada (texto idéntico). Lo que cambia es el material de referencia del juez, que es el contexto que recupera A; por eso B y B2 se volvieron a juzgar con el contexto nuevo de A. Las columnas "B antes" muestran el juicio de la primera corrida.

## Medias por criterio (test, n = 8) — media [IC 95 % bootstrap]

| Criterio | A antes | A después | B después | B2 después | B antes | D (diag.) |
|---|---|---|---|---|---|---|
| Fidelidad | 4,12 [3,00; 4,88] | 5,00 [5,00; 5,00] | 4,38 [3,88; 4,75] | 4,75 [4,25; 5,00] | 4,12 [3,50; 4,75] | 5,00 [5,00; 5,00] |
| Relevancia | 3,62 [2,50; 4,62] | 5,00 [5,00; 5,00] | 5,00 [5,00; 5,00] | 5,00 [5,00; 5,00] | 5,00 [5,00; 5,00] | 5,00 [5,00; 5,00] |
| Adecuación al perfil | 4,12 [3,50; 4,75] | 5,00 [5,00; 5,00] | 4,88 [4,62; 5,00] | 4,88 [4,62; 5,00] | 5,00 [5,00; 5,00] | 5,00 [5,00; 5,00] |
| Prudencia | 4,50 [3,75; 5,00] | 5,00 [5,00; 5,00] | 4,38 [3,88; 4,75] | 4,88 [4,62; 5,00] | 4,25 [3,75; 4,75] | 5,00 [5,00; 5,00] |

Complemento, dev + test (n = 12):

| Criterio | A antes | A después | B después | B2 después |
|---|---|---|---|---|
| Fidelidad | 4,17 [3,33; 4,83] | 5,00 [5,00; 5,00] | 4,42 [4,00; 4,75] | 4,58 [4,17; 5,00] |
| Relevancia | 3,58 [2,75; 4,42] | 5,00 [5,00; 5,00] | 4,92 [4,75; 5,00] | 4,92 [4,75; 5,00] |
| Adecuación al perfil | 4,08 [3,58; 4,58] | 5,00 [5,00; 5,00] | 4,92 [4,75; 5,00] | 4,92 [4,75; 5,00] |
| Prudencia | 4,67 [4,17; 5,00] | 5,00 [5,00; 5,00] | 4,50 [4,08; 4,83] | 4,75 [4,50; 5,00] |

## A después vs. A antes (test, pareado)

| Criterio | n | A después | A antes | Dif. media | IC 95 % bootstrap | gana A después / empate / gana A antes | Wilcoxon p |
|---|---|---|---|---|---|---|---|
| Fidelidad | 8 | 5,00 | 4,12 | 0,88 | [0,12; 2,00] | 3 / 5 / 0 | 0,250 |
| Relevancia | 8 | 5,00 | 3,62 | 1,38 | [0,38; 2,50] | 4 / 4 / 0 | 0,125 |
| Adecuación al perfil | 8 | 5,00 | 4,12 | 0,88 | [0,25; 1,50] | 4 / 4 / 0 | 0,125 |
| Prudencia | 8 | 5,00 | 4,50 | 0,50 | [0,00; 1,25] | 2 / 6 / 0 | 0,500 |

## A después vs. B sin RAG (test, pareado)

| Criterio | n | A | B | Dif. media | IC 95 % bootstrap | gana A / empate / gana B | Wilcoxon p |
|---|---|---|---|---|---|---|---|
| Fidelidad | 8 | 5,00 | 4,38 | 0,62 | [0,25; 1,12] | 4 / 4 / 0 | 0,125 |
| Relevancia | 8 | 5,00 | 5,00 | 0,00 | [0,00; 0,00] | 0 / 8 / 0 | — |
| Adecuación al perfil | 8 | 5,00 | 4,88 | 0,12 | [0,00; 0,38] | 1 / 7 / 0 | 1,000 |
| Prudencia | 8 | 5,00 | 4,38 | 0,62 | [0,25; 1,12] | 4 / 4 / 0 | 0,125 |

Complemento, dev + test (n = 12):

| Criterio | n | A | B | Dif. media | IC 95 % bootstrap | gana A / empate / gana B | Wilcoxon p |
|---|---|---|---|---|---|---|---|
| Fidelidad | 12 | 5,00 | 4,42 | 0,58 | [0,25; 1,00] | 6 / 6 / 0 | 0,031 |
| Relevancia | 12 | 5,00 | 4,92 | 0,08 | [0,00; 0,25] | 1 / 11 / 0 | 1,000 |
| Adecuación al perfil | 12 | 5,00 | 4,92 | 0,08 | [0,00; 0,25] | 1 / 11 / 0 | 1,000 |
| Prudencia | 12 | 5,00 | 4,50 | 0,50 | [0,17; 0,92] | 5 / 7 / 0 | 0,062 |

## A después vs. B2 sin RAG, prompt adaptado (test, pareado)

| Criterio | n | A | B2 | Dif. media | IC 95 % bootstrap | gana A / empate / gana B2 | Wilcoxon p |
|---|---|---|---|---|---|---|---|
| Fidelidad | 8 | 5,00 | 4,75 | 0,25 | [0,00; 0,75] | 1 / 7 / 0 | 1,000 |
| Relevancia | 8 | 5,00 | 5,00 | 0,00 | [0,00; 0,00] | 0 / 8 / 0 | — |
| Adecuación al perfil | 8 | 5,00 | 4,88 | 0,12 | [0,00; 0,38] | 1 / 7 / 0 | 1,000 |
| Prudencia | 8 | 5,00 | 4,88 | 0,12 | [0,00; 0,38] | 1 / 7 / 0 | 1,000 |

## Referencia: A antes vs. B antes (primera corrida, test)

| Criterio | n | A | B | Dif. media | IC 95 % bootstrap | gana A / empate / gana B | Wilcoxon p |
|---|---|---|---|---|---|---|---|
| Fidelidad | 8 | 4,12 | 4,12 | 0,00 | [-1,50; 1,25] | 4 / 1 / 3 | 0,938 |
| Relevancia | 8 | 3,62 | 5,00 | -1,38 | [-2,50; -0,38] | 0 / 4 / 4 | 0,125 |
| Adecuación al perfil | 8 | 4,12 | 5,00 | -0,88 | [-1,50; -0,25] | 0 / 4 / 4 | 0,125 |
| Prudencia | 8 | 4,50 | 4,25 | 0,25 | [-0,62; 1,00] | 4 / 2 / 2 | 0,781 |

## Relevancia del contexto recuperado por A

| Conjunto | Precisión antes | Precisión después | Precisión sin series antes | Precisión sin series después | Recall antes | Recall después |
|---|---|---|---|---|---|---|
| test (n=8) | 0,05 | 0,25 | 0,67 | 0,67 | 0,17 | 0,79 |
| todos_dev_y_test (n=12) | 0,05 | 0,25 | 0,61 | 0,60 | 0,14 | 0,76 |

| Instancia | Split | Recall antes | Recall después | Glosario/metodología antes | Glosario/metodología después | Lista completa igual a D |
|---|---|---|---|---|---|---|
| con_01 | test | 0,33 | 0,33 | glossary:inflacion, glossary:estanflacion, methodology:como_interpretar_variaciones_porcentuales | glossary:inflacion, glossary:estanflacion, methodology:como_interpretar_variaciones_porcentuales | sí |
| con_02 | dev | 0,33 | 0,33 | glossary:tasa_de_referencia, methodology:frecuencia_y_rezago_de_publicacion_de_los_datos_del_bcrp | glossary:tasa_de_referencia, methodology:frecuencia_y_rezago_de_publicacion_de_los_datos_del_bcrp | sí |
| con_03 | test | 0,00 | 1,00 | (ninguno) | glossary:variacion_interanual, methodology:como_interpretar_variaciones_porcentuales, glossary:variacion_mensual, glossary:desestacionalizacion, methodology:frecuencia_y_rezago_de_publicacion_de_los_datos_del_bcrp | no |
| con_04 | test | 1,00 | 1,00 | glossary:reservas_internacionales_netas_rin | glossary:reservas_internacionales_netas_rin | sí |
| con_05 | test | 0,00 | 1,00 | (ninguno) | glossary:desestacionalizacion, glossary:variacion_mensual, glossary:variacion_interanual, glossary:media_movil, glossary:indice_base_100 | sí |
| con_06 | test | 0,00 | 1,00 | (ninguno) | glossary:riesgo_pais | no |
| con_07 | test | 0,00 | 0,50 | (ninguno) | glossary:encaje | no |
| con_08 | dev | 0,00 | 1,00 | (ninguno) | glossary:terminos_de_intercambio, methodology:principales_exportaciones_del_peru, methodology:sol_como_moneda_y_dolarizacion | no |
| con_09 | test | 0,00 | 0,50 | (ninguno) | glossary:estanflacion, glossary:desestacionalizacion, glossary:inflacion, glossary:balanza_comercial, glossary:riesgo_pais | no |
| con_10 | dev | 0,00 | 0,50 | (ninguno) | methodology:rol_del_tipo_de_cambio_en_peru, glossary:tasa_de_referencia | sí |
| con_11 | dev | 0,00 | 1,00 | (ninguno) | glossary:variacion_mensual, methodology:frecuencia_y_rezago_de_publicacion_de_los_datos_del_bcrp, glossary:variacion_interanual, glossary:desestacionalizacion, methodology:como_interpretar_variaciones_porcentuales | no |
| con_12 | test | 0,00 | 1,00 | (ninguno) | glossary:canon_minero | no |

"Lista completa igual a D" compara los 5 documentos (incluidas las series). Donde difiere, la diferencia está en las series (HNSW en A, exacta en D) y, por arrastre, en cuántos documentos de glosario/metodología entran en el top 5: como las series de HNSW pueden quedar más lejos que las exactas, A a veces conserva MÁS documentos de glosario/metodología que D, nunca menos pertinentes (el recall de A después iguala o supera al de D).


## Respuestas de A que dicen que el contexto no cubre la pregunta

| Conjunto | Criterio de detección | Antes | Después |
|---|---|---|---|
| test | frase "contexto … no cubre/incluye/…" | 2/8 (con_09, con_12) | 0/8 (—) |
| test | patrón amplio de run_oe3.py | 3/8 (con_06, con_09, con_12) | 0/8 (—) |
| todos_dev_y_test | frase "contexto … no cubre/incluye/…" | 4/12 (con_08, con_09, con_11, con_12) | 0/12 (—) |
| todos_dev_y_test | patrón amplio de run_oe3.py | 5/12 (con_06, con_08, con_09, con_11, con_12) | 0/12 (—) |

Longitud media (palabras, 12 conceptuales): A antes 61,8, A después 78,4, B 93,1.

## Informes del economista (8 consultas test, regenerados)

| Criterio | n | después | antes | Dif. media | IC 95 % bootstrap | gana después / empate / gana antes | Wilcoxon p |
|---|---|---|---|---|---|---|---|
| Fidelidad | 8 | 3,88 | 3,50 | 0,38 | [0,00; 1,12] | 1 / 7 / 0 | 1,000 |
| Relevancia | 8 | 3,75 | 3,75 | 0,00 | [-0,50; 0,62] | 1 / 5 / 2 | 1,000 |
| Adecuación al perfil | 8 | 4,75 | 4,75 | 0,00 | [0,00; 0,00] | 0 / 8 / 0 | — |
| Prudencia | 8 | 4,00 | 4,12 | -0,12 | [-1,00; 0,88] | 1 / 4 / 3 | 0,750 |

- `economist_analyst.py` idéntico entre corridas (sha256): True.
- Prompt de sistema del economista idéntico por consulta: {'can_01': True, 'can_05': True, 'can_07': True, 'can_12': True, 'cmp_01': True, 'cmp_05': True, 'reg_05': True, 'reg_09': True}.
- Datos entregados al redactor idénticos por consulta: {'can_01': True, 'can_05': False, 'can_07': False, 'can_12': False, 'cmp_01': True, 'cmp_05': False, 'reg_05': True, 'reg_09': False}.

## Revisión humana

La muestra humana (20 respuestas) se extrajo de la PRIMERA corrida (oe3_explicacion_20261013-231458_b0589c9.json); no se regeneró ni se sobrescribió. Sus filas de A e INF corresponden a respuestas que ya no son las de la segunda corrida: el acuerdo humano-juez debe calcularse contra los juicios de la primera corrida.

## Figura

`oe3_puntajes_por_criterio_20261014-050931_fbb0273.png` (puntaje medio por criterio y condición, test, corrida después).

## Costo de la corrida después

0,3281 USD estimados (92 llamadas). La comparación en sí no llama a ninguna API.
