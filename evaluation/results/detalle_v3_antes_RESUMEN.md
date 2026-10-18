# detalle_v3 (prueba held-out) — línea base «antes», modo sin LLM

Resumen de lectura de `results/detalle_v3_antes_20261018-020123_ed5da81.json` (tablas copiadas de su
`.md`, generado por `run_detalle.py`; ninguna cifra se escribió a mano).

## Procedencia

- Conjunto: `data/detalle_v3.jsonl`, 90 preguntas (15 por nivel), sha256 (forma LF)
  `262daf6aad3a2e7103bcbca407e6c9579ba08d586b687f8d742c203f356eb537`; **conjunto de prueba (held-out) v3,
  borrador para revisión del asesor**. Congelado y confirmado en `6548a76` antes de cualquier ejecución
  del sistema (manifiesto: `commit_al_congelar` = `cc8c621`).
- Código medido: backend/frontend de `cc8c621` (rama `mejora-rag`, «último commit en backend/frontend»
  de la procedencia); el arnés se ejecutó en `ed5da81` (solo cambios en `evaluation/`; código de
  producción modificado: False). La reestructuración de la plataforma (otra rama, no integrada) no se midió.
- Modo sin LLM: `is_openai_available` = False, `is_rag_available` = False, 0 clientes OpenAI construidos,
  0 llamadas reportadas. Contexto web apagado, audiencia profesional.
- Catálogo: en esta corrida Supabase respondió (`catalogo_fuente` = «Supabase · series_metadata», BD
  disponible, 16 922 series); no hizo falta el respaldo del CSV local (mismo contenido de catálogo).
- Verdad numérica: API BCRPData con caché `detalle_bcrp_crudo_20261018`, instrumento versión 2.
- Fecha (UTC): 2026-10-18T01:56:35 → 2026-10-18T02:01:22.

## Plan y vistas por nivel

| Nivel | n | Respondidas | Acierto serie | Acierto principal | Cobertura multi-serie | Series suficientes | Periodo correcto | Tipo correcto | Vistas 3–6 | Relacionales si ≥2 series |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 15 | 11/15 · 73 % [53–93] | 6/15 · 40 % [13–67] | 4/15 · 27 % [7–53] | n/a | 0/15 · 0 % [0–0] | 1/2 · 50 % [0–100] | n/a | 11/15 · 73 % [53–93] | 5/5 · 100 % [100–100] |
| N2 | 15 | 11/15 · 73 % [53–93] | 9/15 · 60 % [33–87] | 7/15 · 47 % [20–73] | n/a | n/a | n/a | 9/15 · 60 % [33–80] | 11/15 · 73 % [53–93] | 2/2 · 100 % [100–100] |
| N3 | 15 | 12/15 · 80 % [60–100] | 8/15 · 53 % [27–80] | 8/15 · 53 % [27–80] | n/a | n/a | 11/15 · 73 % [47–93] | 10/15 · 67 % [40–87] | 12/15 · 80 % [60–100] | 1/1 · 100 % [100–100] |
| N4 | 15 | 11/15 · 73 % [53–93] | 9/15 · 60 % [33–87] | 9/15 · 60 % [33–87] | n/a | n/a | 2/2 · 100 % [100–100] | 10/15 · 67 % [40–87] | 11/15 · 73 % [53–93] | 1/1 · 100 % [100–100] |
| N5 | 15 | 14/15 · 93 % [80–100] | 10/15 · 67 % [40–87] | 8/15 · 53 % [27–80] | n/a | n/a | 3/3 · 100 % [100–100] | 13/15 · 87 % [67–100] | 14/15 · 93 % [80–100] | 1/1 · 100 % [100–100] |
| N6 | 15 | 15/15 · 100 % [100–100] | 13/15 · 87 % [67–100] | 10/15 · 67 % [40–87] | 6/15 · 40 % [20–67] | 6/15 · 40 % [20–67] | 1/4 · 25 % [0–75] | 11/15 · 73 % [53–93] | 15/15 · 100 % [100–100] | 11/11 · 100 % [100–100] |
| Global | 90 | 74/90 · 82 % [74–90] | 55/90 · 61 % [51–71] | 46/90 · 51 % [41–61] | 6/15 · 40 % [20–67] | 6/30 · 20 % [7–33] | 18/26 · 69 % [50–85] | 53/75 · 71 % [60–80] | 74/90 · 82 % [74–90] | 21/21 · 100 % [100–100] |

## Resultado, exactitud numérica y latencia por nivel

| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | Latencia p50 / p95 (s) |
|---|---|---|---|---|---|---|
| N1 | 11 / 4 / 0 / 0 | 0/2156 · 0.0 % [0.0–0.0] | 0/224 · 0.0 % [0.0–0.0] | 11 | 5.6 | 0.7 / 1.5 |
| N2 | 11 / 3 / 1 / 0 | 0/2044 · 0.0 % [0.0–0.0] | 0/266 · 0.0 % [0.0–0.0] | 5 | 5.9 | 0.3 / 1.0 |
| N3 | 12 / 3 / 0 / 0 | 0/833 · 0.0 % [0.0–0.0] | 0/298 · 0.0 % [0.0–0.0] | 1 | 5.6 | 0.7 / 0.9 |
| N4 | 11 / 3 / 1 / 0 | 0/1939 · 0.0 % [0.0–0.0] | 0/280 · 0.0 % [0.0–0.0] | 1 | 5.8 | 0.6 / 0.9 |
| N5 | 14 / 0 / 1 / 0 | 0/2634 · 0.0 % [0.0–0.0] | 0/359 · 0.0 % [0.0–0.0] | 2 | 5.9 | 0.6 / 0.8 |
| N6 | 15 / 0 / 0 / 0 | 0/1594 · 0.0 % [0.0–0.0] | 0/179 · 0.0 % [0.0–0.0] | 41 | 6.0 | 0.7 / 1.1 |
| Global | 74 / 13 / 3 / 0 | 0/11200 · 0.0 % [0.0–0.0] | 0/1606 · 0.0 % [0.0–0.0] | 61 | 5.8 | 0.6 / 1.2 |

## Subgrupo: el periodo depende de conocimiento del mundo

14 preguntas (N1: 2, N3: 3, N4: 2, N5: 2, N6: 5); 2 sin periodo etiquetado (h5_15, h6_14). aclaracion_pide_fechas: ver RE_PIDE_FECHAS y el criterio de opciones en run_detalle.py; periodo_correcto solo aplica a ítems con periodo etiquetado. control_resto_periodo_correcto: misma métrica en los ítems con periodo explícito del mismo conjunto.

| Métrica | Subgrupo | Sin periodo etiquetado |
|---|---|---|
| Respondida (kind=result) | 13/14 · 93 % [79–100] | 2/2 · 100 % [100–100] |
| Terminó en aclaración | 1/14 · 7 % [0–21] | 0/2 · 0 % [0–0] |
| Aclaración que pide el periodo | 0/14 · 0 % [0–0] | 0/2 · 0 % [0–0] |
| Periodo correcto (ítems con periodo etiquetado) | 6/12 · 50 % [25–75] | n/a |
| Control: periodo correcto en el resto de ítems con periodo | 12/14 · 86 % [64–100] | |

| id | nivel | periodo esperado | periodo del plan | resultado | aclaración pide periodo | periodo correcto |
|---|---|---|---|---|---|---|
| h1_14 | N1 | 2016-07→2018-03 | 2016-07→2018-03 | respondida | — | ✔ |
| h1_15 | N1 | 2020-03→2020-06 | 2021-10→2026-10 | respondida | — | ✘ |
| h3_12 | N3 | 2018-03→2020-11 | — | aclaracion | ✘ | ✘ |
| h3_13 | N3 | 2021-07→2022-12 | 2021-07→2022-12 | respondida | — | ✔ |
| h3_14 | N3 | 2022-02→2026-10 | 2021-10→2026-10 | respondida | — | ✘ |
| h4_14 | N4 | 2020-11→2021-07 | 2020-11→2021-07 | respondida | — | ✔ |
| h4_15 | N4 | 2022-12→2025-10 | 2022-12→2025-10 | respondida | — | ✔ |
| h5_14 | N5 | 2011-07→2016-07 | 2011-07→2016-07 | respondida | — | ✔ |
| h5_15 | N5 | null | 2021-10→2026-10 | respondida | — | — |
| h6_11 | N6 | 2022-02→2026-10 | 2021-10→2026-10 | respondida | — | ✘ |
| h6_12 | N6 | 2021-08→2023-01 | 2021-10→2026-10 | respondida | — | ✘ |
| h6_13 | N6 | 2017-01→2017-04 | 2017-01→2017-12 | respondida | — | ✘ |
| h6_14 | N6 | null | 2021-10→2026-10 | respondida | — | — |
| h6_15 | N6 | 2001-07→2006-07 | 2001-07→2006-07 | respondida | — | ✔ |

## Lectura (descriptiva; todo sale del archivo de resultados)

- Resultado: 74 respondidas, 13 aclaraciones y 3 negativas («sin vocabulario económico»: h2_04 empleo
  formal, h4_03 exportaciones textiles, h5_09 Yape); ningún error.
- Exactitud numérica: 0 cifras graficadas incorrectas de 11 200 verificables y 0 ranuras de descripción
  incorrectas de 1 606; 61 vistas relacionales quedan fuera del instrumento.
- Subgrupo de conocimiento: 13/14 respondidas; periodo correcto en 6/12 ítems con periodo etiquetado frente a
  12/14 en el resto de ítems con periodo explícito (control). Aciertos: gobiernos de Kuczynski, Castillo,
  Sagasti, Boluarte, Humala y Toledo. Fallos: h1_15 (cuarentena), h3_14 y h6_11 («desde que Rusia invadió /
  comenzó la guerra en Ucrania») y h6_12 (ciclo de alzas) usan la ventana por defecto 2021-10→2026-10;
  h6_13 (El Niño costero 2017) toma todo 2017; h3_12 (Vizcarra) termina en aclaración sobre el indicador
  aunque las opciones ya llevan 2018-03→2020-11. Ninguna aclaración pidió el periodo.
- Sin periodo etiquetado (h5_15, h6_14, «desde que asumió el actual presidente»): ambos se respondieron con la
  ventana por defecto 2021-10→2026-10; no se puntúa el periodo.

## Próximos pasos (comandos)

```bash
# «después», mismo modo (sin LLM)
PYTHONIOENCODING=utf-8 env/Scripts/python.exe evaluation/run_detalle.py ejecutar --etiqueta despues --conjunto detalle_v3
# con LLM (exige clave OpenAI válida); para compararlo pareado hace falta también una base «antes_llm»
PYTHONIOENCODING=utf-8 env/Scripts/python.exe evaluation/run_detalle.py ejecutar --etiqueta despues_llm --modo llm --conjunto detalle_v3
# comparación pareada (McNemar + Holm; incluye la sección del subgrupo)
PYTHONIOENCODING=utf-8 env/Scripts/python.exe evaluation/run_detalle.py comparar results/detalle_v3_antes_20261018-020123_ed5da81.json results/detalle_v3_despues_<ts>_<commit>.json
```
