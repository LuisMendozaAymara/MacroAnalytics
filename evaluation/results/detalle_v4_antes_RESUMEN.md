# detalle_v4 (prueba held-out) — líneas base «antes», sin LLM y con LLM

**Conjunto de prueba (held-out) v4, borrador para revisión del asesor.** Todas las cifras de este documento
salen de los dos archivos de resultados indicados abajo (secciones `agregados`, `subgrupo_conocimiento`,
`subgrupo_simple`, `medidor_openai` y `cache_periodos`); no hay cifras calculadas a mano.

## Procedencia

| | Sin LLM | Con LLM |
|---|---|---|
| Archivo | `detalle_v4_antes_20261018-045057_85556e6.json` | `detalle_v4_antes_llm_20261018-052410_85556e6.json` |
| Comando | `ejecutar --etiqueta antes --conjunto detalle_v4 --cache-periodos aislada` | `ejecutar --etiqueta antes_llm --modo llm --conjunto detalle_v4 --cache-periodos aislada --presupuesto-usd 0.40` |
| Ventana (UTC) | 2026-10-18 04:45:49 → 04:50:57 | 2026-10-18 04:51:25 → 05:24:10 |
| is_openai_available / clientes OpenAI | False / 0 | True / 413 solicitudes del cliente (reutilizado) |

- Conjunto: `evaluation/data/detalle_v4.jsonl`, sha256 `24c0e1e02406d0ee715e9fc8c72505ecb31955c004a915a6536afdc107c933d3`,
  congelado y confirmado en git en `ed1ed07` **antes** de cualquier ejecución del sistema sobre él.
- Código medido: rama `mejora-rag`; HEAD al empezar `72b8b96`; las corridas se hicieron en `85556e6`, que solo
  añade archivos de `evaluation/` (conjunto, validador, arnés). `backend/` y `frontend/` son idénticos a `bdca07f`
  (último commit que los toca: `0657d03`); código de producción modificado: False.
- Instrumento numérico: versión 2 (arnés `85556e6`).

### Caché de periodos por entidad

- Ambas corridas usaron `--cache-periodos aislada`: `temporal.cache_get/cache_put` se reemplazan por un
  diccionario en memoria que empieza vacío en cada corrida (no se lee ni se escribe la BD ni el archivo). Así la
  corrida sin LLM no hereda periodos resueltos por corridas con LLM, y «antes» y «después» parten igual.
- La caché del sistema (tabla `entity_period_cache`, leída solo con SELECT) **no estaba vacía**: 11 entradas
  vigentes al iniciar la corrida sin LLM, 18 al terminarla y 20 al iniciar y al terminar la corrida con LLM (las
  escribió otro proceso: la caché aislada no escribe; ninguna corresponde a expresiones de v4). De las 11 expresiones de v4 que detectan las reglas, solo
  «durante el gobierno de ollanta humala» (k6_13) tenía entrada vigente; con la caché aislada no se usó.
- En una prueba de humo previa (2 ítems de detalle_v3, ya de desarrollo; resultados no confirmados) la caché del
  sistema tenía una entrada vigente para «durante el gobierno de martin vizcarra»: en modo `sistema` una corrida
  sin LLM la habría aprovechado. Para v4 se recomienda `--cache-periodos aislada` también en las corridas «después».

### Gasto OpenAI (corrida con LLM)

Medido con el uso que devuelve la API en cada llamada: gpt-4o-mini 255 llamadas, 439 426 tokens de entrada y
56 955 de salida, 9 búsquedas web; embeddings 158 llamadas, 4 053 tokens. **Costo estimado 0,2010 USD
(central; cota superior 0,3360 USD)**, sin corte por presupuesto. Supuestos: precios de `config.yaml`; búsqueda
web 0,010 USD por llamada (central) o 0,025 USD (cota) más un bloque de 8 000 tokens de entrada por búsqueda.
Aparte, la prueba de humo con LLM (2 preguntas de detalle_v3) reportó en el backend 18 857 tokens y 1 resolución
de periodo por web: ≈0,015–0,06 USD con los mismos supuestos (su medidor contó de más por un error de doble envoltura, ya corregido en `85556e6` antes de las corridas de v4). La corrida sin LLM: 0 USD.

## Resultados por nivel — sin LLM (`detalle_v4_antes_20261018-045057_85556e6.json`)

| Nivel | n | resp/acl/neg/err | Respondida | Serie | Principal | Multi | Periodo | Tipo | Vistas 3–6 | Sin cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 15 | 6/6/3/0 | 6/15 (40 %) | 1/15 (7 %) | 1/15 (7 %) | n/a | 1/3 (33 %) | n/a | 6/15 (40 %) | 6/6 (100 %) |
| N2 | 15 | 12/2/1/0 | 12/15 (80 %) | 8/15 (53 %) | 8/15 (53 %) | n/a | n/a | 10/15 (67 %) | 12/15 (80 %) | 12/12 (100 %) |
| N3 | 15 | 10/4/0/1 | 10/15 (67 %) | 10/15 (67 %) | 10/15 (67 %) | n/a | 10/15 (67 %) | 9/15 (60 %) | 10/15 (67 %) | 10/10 (100 %) |
| N4 | 15 | 9/5/1/0 | 9/15 (60 %) | 4/15 (27 %) | 4/15 (27 %) | n/a | 0/3 (0 %) | 9/15 (60 %) | 9/15 (60 %) | 9/9 (100 %) |
| N5 | 15 | 12/3/0/0 | 12/15 (80 %) | 9/15 (60 %) | 9/15 (60 %) | n/a | 0/4 (0 %) | 9/15 (60 %) | 12/15 (80 %) | 12/12 (100 %) |
| N6 | 15 | 12/3/0/0 | 12/15 (80 %) | 10/15 (67 %) | 8/15 (53 %) | 3/15 (20 %) | 1/4 (25 %) | 9/15 (60 %) | 12/15 (80 %) | 12/12 (100 %) |
| **Global** | 90 | 61/23/5/1 | 61/90 (68 %) | 42/90 (47 %) | 40/90 (44 %) | 3/15 (20 %) | 12/29 (41 %) | 46/75 (61 %) | 61/90 (68 %) | 61/61 (100 %) |

Cifras: 0/17 742 graficadas y 0/1 313 ranuras incorrectas. Latencia p50/p95 global 0,4/0,9 s.

## Resultados por nivel — con LLM (`detalle_v4_antes_llm_20261018-052410_85556e6.json`)

| Nivel | n | resp/acl/neg/err | Respondida | Serie | Principal | Multi | Periodo | Tipo | Vistas 3–6 | Sin cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 15 | 12/3/0/0 | 12/15 (80 %) | 7/15 (47 %) | 4/15 (27 %) | n/a | 3/3 (100 %) | n/a | 12/15 (80 %) | 12/12 (100 %) |
| N2 | 15 | 14/0/1/0 | 14/15 (93 %) | 10/15 (67 %) | 10/15 (67 %) | n/a | n/a | 13/15 (87 %) | 14/15 (93 %) | 14/14 (100 %) |
| N3 | 15 | 14/0/0/1 | 14/15 (93 %) | 13/15 (87 %) | 13/15 (87 %) | n/a | 13/15 (87 %) | 13/15 (87 %) | 14/15 (93 %) | 14/14 (100 %) |
| N4 | 15 | 12/3/0/0 | 12/15 (80 %) | 5/15 (33 %) | 5/15 (33 %) | n/a | 1/3 (33 %) | 12/15 (80 %) | 12/15 (80 %) | 12/12 (100 %) |
| N5 | 15 | 13/2/0/0 | 13/15 (87 %) | 10/15 (67 %) | 10/15 (67 %) | n/a | 1/4 (25 %) | 11/15 (73 %) | 13/15 (87 %) | 12/13 (92 %) |
| N6 | 15 | 15/0/0/0 | 15/15 (100 %) | 14/15 (93 %) | 10/15 (67 %) | 8/15 (53 %) | 3/4 (75 %) | 10/15 (67 %) | 15/15 (100 %) | 15/15 (100 %) |
| **Global** | 90 | 80/8/1/1 | 80/90 (89 %) | 59/90 (66 %) | 52/90 (58 %) | 8/15 (53 %) | 21/29 (72 %) | 59/75 (79 %) | 80/90 (89 %) | 79/80 (99 %) |

Cifras: 0/23 501 graficadas y 3/1 671 ranuras incorrectas (N5). Latencia p50/p95 global 20,8/25,5 s.

## Subgrupo «el periodo depende de conocimiento» (15 ítems, todos con periodo etiquetado)

| Métrica | Sin LLM | Con LLM |
|---|---|---|
| Respondida | 4/15 (27 %) | 13/15 (87 %) |
| Terminó en aclaración | 11/15 (73 %) | 2/15 (13 %) |
| Aclaración que pide el periodo | 9/15 (60 %) | 0/15 (0 %) |
| Periodo correcto | 0/15 (0 %) | 8/15 (53 %) |
| Control: periodo correcto en el resto de ítems con periodo | 12/14 (86 %) | 13/14 (93 %) |

Con LLM aciertan el periodo k1_13, k1_14, k3_09, k3_10, k4_12, k5_14, k6_11 y k6_13 (gobiernos de García I y II,
Fujimori, Paniagua, Humala; Segunda Guerra Mundial). Fallan:
- Expresiones que las reglas no detectan y no llegan al resolvedor (sin `periodo_entidad`): k3_11 (estado de
  emergencia COVID-19 «hasta fines de 2020»: plan 2020-12→2020-12), k3_12 (tasa de referencia en su mínimo:
  plan por defecto 2021-10→2026-10), k5_13 (gobierno de Merino), k5_15 (García II en Áncash) y k6_12 (quiebra de
  Lehman), los cuatro últimos con el periodo por defecto 2021-10→2026-10.
- Resueltas mal por la API: k4_13 (Reactiva Perú → 2020-05→2020-12, termina en aclaración) y k4_14
  («presidencia de Pedro Castillo» → 2021-07→2026-10, como si siguiera en curso; termina en aclaración).
Sin LLM, el sistema pide el rango de fechas (9 aclaraciones lo piden) o usa el periodo por defecto.

## Subgrupo «pregunta simple» (20 ítems N2–N5 de un solo indicador claro)

| Métrica | Sin LLM | Con LLM |
|---|---|---|
| Respondida | 17/20 (85 %) | 18/20 (90 %) |
| Terminó en aclaración (sobre-aclaración) | 2/20 (10 %) — k4_06, k4_11 | 1/20 (5 %) — k4_11 |
| Acierto de serie | 13/20 (65 %) | 12/20 (60 %) |
| Acierto de serie principal | 13/20 (65 %) | 12/20 (60 %) |
| Control (resto N2–N5, n=40): respondida / aclaración / serie | 26/40 (65 %) / 12/40 (30 %) / 18/40 (45 %) | 35/40 (88 %) / 4/40 (10 %) / 26/40 (65 %) |

## Lectura breve

- Con LLM se responde mucho más (89 % frente a 68 %) y sube el acierto de serie (66 % frente a 47 %), sobre todo en
  N1, N3 y N6; N4 (componentes) sigue siendo el nivel más débil en ambos modos (27 % y 33 % de acierto de serie).
- En las preguntas simples la sobre-aclaración es baja en ambos modos; el problema ahí es elegir la serie
  correcta (60–65 %), no aclarar de más.
- El periodo por conocimiento depende por completo del LLM y de que las reglas detecten la expresión: las
  formulaciones sin «gobierno/presidencia/guerra/desde que» se pierden, y dos resoluciones web fueron incorrectas.

## Comandos para las corridas «después» (mismas condiciones)

```powershell
$env:PYTHONIOENCODING="utf-8"
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues --conjunto detalle_v4 --cache-periodos aislada
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues_llm --modo llm --conjunto detalle_v4 --cache-periodos aislada --presupuesto-usd 0.45
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v4_antes_20261018-045057_85556e6.json results/detalle_v4_despues_<ts>_<commit>.json
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v4_antes_llm_20261018-052410_85556e6.json results/detalle_v4_despues_llm_<ts>_<commit>.json
```
