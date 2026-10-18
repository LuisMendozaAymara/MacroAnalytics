# detalle_v5 (prueba held-out) — líneas base «antes», sin LLM y con LLM

**Conjunto de prueba (held-out) v5, borrador para revisión del asesor.** Todas las cifras de este documento
salen de los dos archivos de resultados indicados abajo (secciones `agregados`, `subgrupo_conocimiento`,
`subgrupo_simple`, `subgrupo_orden`, `medidor_openai`, `cache_periodos` y `registros`), extraídas con un script;
no hay cifras calculadas a mano.

## Procedencia

| | Sin LLM | Con LLM |
|---|---|---|
| Archivo | `detalle_v5_antes_20261018-115729_15860b7.json` | `detalle_v5_antes_llm_20261018-122817_15860b7.json` |
| Comando | `ejecutar --etiqueta antes --conjunto detalle_v5 --cache-periodos aislada` | `ejecutar --etiqueta antes_llm --modo llm --conjunto detalle_v5 --cache-periodos aislada --presupuesto-usd 0.55` |
| Ventana (UTC) | 2026-10-18 11:51:54 → 11:57:29 | 2026-10-18 12:03:21 → 12:28:17 |
| is_openai_available / solicitudes del cliente OpenAI | False / 0 | True / 576 (353 gpt-4o-mini + 223 embeddings; cliente reutilizado) |

- Conjunto: `evaluation/data/detalle_v5.jsonl`, sha256 `b43b4e7def68ac161e7588369f2d536e9380fae5d602a31dbb80924d5efd930f`,
  congelado y confirmado en git en `d0aba88` **antes** de cualquier ejecución del sistema sobre él.
- Código medido: rama `mejora-rag`, HEAD `15860b7` en ambas corridas (`d0aba88` y `15860b7` solo tocan
  `evaluation/`). Último commit que toca `backend/`/`frontend/`: **`b4ac37b`** (no `ea072d3`: entre la
  instantánea de la tarea y estas corridas se confirmaron en la rama `b4ac37b` —consulta frecuente con nombre,
  unidad y categoría del catálogo; tasas en %; regex de unidades—, `87efe96` y `4789813`). Código de producción
  modificado: False. Para una comparación «después» contra `ea072d3` estricto habría que repetir «antes» en un
  worktree de `ea072d3` con `--commit-instrumento`.
- **Caché semántica de planes (`PLAN_CACHE`)**: no existe en el código medido. La procedencia de ambas corridas
  registra `plan_cache` = {PLAN_CACHE en el entorno: no definida; referenciada en `backend/`: False}. Las corridas
  «después» deben fijar `PLAN_CACHE=0` para que sean comparables con estas.
- Instrumento numérico: versión 2 (arnés `15860b7`, que añade el subgrupo «orden explícito» y el registro de
  `PLAN_CACHE`; las métricas existentes no cambian).

### Caché de periodos por entidad

- Ambas corridas usaron `--cache-periodos aislada` (diccionario en memoria vacío por corrida; no lee ni escribe
  la BD). La corrida con LLM hizo 7 escrituras en esa caché en memoria y 0 consultas acertadas.
- La caché del sistema (`entity_period_cache`, solo SELECT) tenía 27 entradas vigentes al iniciar ambas corridas
  y 28 al terminar la corrida con LLM (la escribió otro proceso; la caché aislada no escribe). Ninguna de las 9
  expresiones de v5 que detectan las reglas tenía entrada vigente.

### Gasto OpenAI (corrida con LLM)

Uso devuelto por la API: gpt-4o-mini 353 llamadas, 684 970 tokens de entrada y 80 206 de salida, 16 búsquedas
web; embeddings 223 llamadas, 6 102 tokens. **Costo estimado 0,3302 USD (central; cota superior 0,5702 USD)**,
sin corte por presupuesto (tope 0,55 USD sobre el costo central). Supuestos: precios de `config.yaml`; búsqueda
web 0,010 USD (central) o 0,025 USD (cota) por llamada más un bloque de 8 000 tokens de entrada. Sin LLM: 0 USD.

## Resultados por nivel — sin LLM (`detalle_v5_antes_20261018-115729_15860b7.json`)

| Nivel | n | resp/acl/neg/err | Respondida | Serie | Principal | Multi | Periodo | Tipo | Vistas 3–6 | Sin cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 20 | 8/8/4/0 | 8/20 (40 %) | 3/20 (15 %) | 3/20 (15 %) | n/a | 0/4 (0 %) | n/a | 8/20 (40 %) | 8/8 (100 %) |
| N2 | 20 | 17/1/2/0 | 17/20 (85 %) | 9/20 (45 %) | 8/20 (40 %) | n/a | n/a | 16/20 (80 %) | 17/20 (85 %) | 17/17 (100 %) |
| N3 | 20 | 14/3/3/0 | 14/20 (70 %) | 9/20 (45 %) | 9/20 (45 %) | n/a | 10/20 (50 %) | 11/20 (55 %) | 14/20 (70 %) | 14/14 (100 %) |
| N4 | 20 | 11/6/2/1 | 11/20 (55 %) | 5/20 (25 %) | 5/20 (25 %) | n/a | 1/6 (17 %) | 9/20 (45 %) | 11/20 (55 %) | 11/11 (100 %) |
| N5 | 20 | 17/2/1/0 | 17/20 (85 %) | 11/20 (55 %) | 10/20 (50 %) | n/a | 0/5 (0 %) | 12/20 (60 %) | 17/20 (85 %) | 17/17 (100 %) |
| N6 | 20 | 15/4/1/0 | 15/20 (75 %) | 13/20 (65 %) | 6/20 (30 %) | 2/20 (10 %) | 0/3 (0 %) | 8/20 (40 %) | 15/20 (75 %) | 15/15 (100 %) |
| **Global** | 120 | 82/24/13/1 | 82/120 (68 %) | 50/120 (42 %) | 41/120 (34 %) | 2/20 (10 %) | 11/38 (29 %) | 56/100 (56 %) | 82/120 (68 %) | 82/82 (100 %) |

Cifras: 0/35 648 graficadas y 0/1 792 ranuras incorrectas (0 no verificables). Latencia p50/p95 global 0,3/1,3 s.

## Resultados por nivel — con LLM (`detalle_v5_antes_llm_20261018-122817_15860b7.json`)

| Nivel | n | resp/acl/neg/err | Respondida | Serie | Principal | Multi | Periodo | Tipo | Vistas 3–6 | Sin cifras mal |
|---|---|---|---|---|---|---|---|---|---|---|
| N1 | 20 | 17/2/1/0 | 17/20 (85 %) | 6/20 (30 %) | 5/20 (25 %) | n/a | 2/4 (50 %) | n/a | 17/20 (85 %) | 17/17 (100 %) |
| N2 | 20 | 20/0/0/0 | 20/20 (100 %) | 12/20 (60 %) | 11/20 (55 %) | n/a | n/a | 19/20 (95 %) | 20/20 (100 %) | 20/20 (100 %) |
| N3 | 20 | 18/0/2/0 | 18/20 (90 %) | 15/20 (75 %) | 15/20 (75 %) | n/a | 14/20 (70 %) | 17/20 (85 %) | 18/20 (90 %) | 18/18 (100 %) |
| N4 | 20 | 18/1/0/1 | 18/20 (90 %) | 12/20 (60 %) | 10/20 (50 %) | n/a | 3/6 (50 %) | 18/20 (90 %) | 18/20 (90 %) | 18/18 (100 %) |
| N5 | 20 | 20/0/0/0 | 20/20 (100 %) | 14/20 (70 %) | 14/20 (70 %) | n/a | 0/5 (0 %) | 19/20 (95 %) | 20/20 (100 %) | 20/20 (100 %) |
| N6 | 20 | 19/0/1/0 | 19/20 (95 %) | 17/20 (85 %) | 12/20 (60 %) | 9/20 (45 %) | 1/3 (33 %) | 10/20 (50 %) | 19/20 (95 %) | 19/19 (100 %) |
| **Global** | 120 | 112/3/4/1 | 112/120 (93 %) | 76/120 (63 %) | 67/120 (56 %) | 9/20 (45 %) | 20/38 (53 %) | 83/100 (83 %) | 112/120 (93 %) | 112/112 (100 %) |

Cifras: 0/42 799 graficadas y 0/2 473 ranuras incorrectas (0 no verificables). Latencia p50/p95 global 10,6/15,6 s.

## Subgrupo «el periodo depende de conocimiento» (21 ítems, todos con periodo etiquetado)

| Métrica | Sin LLM | Con LLM |
|---|---|---|
| Respondida | 9/21 (43 %) | 19/21 (90 %) |
| Terminó en aclaración | 11/21 (52 %) | 1/21 (5 %) |
| Aclaración que pide el periodo | 8/21 (38 %) | 1/21 (5 %) |
| Periodo correcto | 0/21 (0 %) | 7/21 (33 %) |
| Control: periodo correcto en el resto de ítems con periodo | 11/17 (65 %) | 13/17 (76 %) |

Con LLM aciertan m1_09, m1_10, m3_11, m3_13, m3_14, m4_17 y m6_19 (Belaúnde II, Prado II, primer mandato de
Trump, TLC con China, Kuczynski, metas explícitas de inflación, Belaúnde I), todos resueltos por búsqueda web
(`periodo_entidad`). Fallan:
- Expresiones que no llegan al resolvedor (sin `periodo_entidad`) y quedan con el periodo por defecto
  2021-10→2026-10: m1_08 (Odría), m3_10 («Fujishock»), m3_12 (Morales Bermúdez), m4_15 (TLC con EE. UU.), m4_16 y
  m5_17 (Kuczynski formulado como «mientras gobernó/fue presidente»), m5_18 (Toledo), m5_20 (Brexit) y m6_18
  (Velasco); además m5_15 (segunda vuelta de 2021 → 2021-01→2021-12), m5_16 (Juegos Panamericanos → 2019-01→2019-12)
  y m6_12 (ciclo de alzas de la Fed → 2022-01→2022-12) toman solo el año.
- m4_14 (presidencia de Vizcarra): el resolvedor web no lo resolvió y terminó en aclaración; m1_18 (Obama): negativa.
Sin LLM ningún ítem acierta el periodo: 11 terminan en aclaración (8 piden el periodo) y el resto usa el periodo
por defecto.

## Subgrupo «pregunta simple» (48 ítems N2–N5 de un solo indicador claro)

| Métrica | Sin LLM | Con LLM |
|---|---|---|
| Respondida | 35/48 (73 %) | 46/48 (96 %) |
| Terminó en aclaración (sobre-aclaración) | 5/48 (10 %) — m2_11, m4_04, m4_08, m4_10, m5_05 | 0/48 (0 %) |
| Acierto de serie | 21/48 (44 %) | 32/48 (67 %) |
| Acierto de serie principal | 21/48 (44 %) | 30/48 (62 %) |
| Control (resto N2–N5, n=32): respondida / aclaración / serie / principal | 24/32 (75 %) / 7/32 (22 %) / 13/32 (41 %) / 11/32 (34 %) | 30/32 (94 %) / 1/32 (3 %) / 21/32 (66 %) / 20/32 (62 %) |

## Subgrupo «N6 con orden explícito» (20 ítems: 12 con dos indicadores, 8 con tres)

| Métrica | Sin LLM | Con LLM |
|---|---|---|
| Respondida | 15/20 (75 %) | 19/20 (95 %) |
| Todos los indicadores pedidos en el plan | 2/20 (10 %) | 9/20 (45 %) |
| Primera serie del plan = primer indicador pedido | 6/20 (30 %) | 12/20 (60 %) |
| Plan en el orden pedido | 2/20 (10 %) | 9/20 (45 %) |
| Acierto de serie principal | 6/20 (30 %) | 12/20 (60 %) |
| Dos indicadores (n=12): orden correcto / cobertura | 0/12 (0 %) / 0/12 (0 %) | 6/12 (50 %) / 6/12 (50 %) |
| Tres indicadores (n=8): orden correcto / cobertura | 2/8 (25 %) / 2/8 (25 %) | 3/8 (38 %) / 3/8 (38 %) |

En ambas corridas, cuando el plan contiene todos los indicadores pedidos, los contiene en el orden pedido
(orden correcto = cobertura en cada fila); el problema es la cobertura, no el orden.

## Lectura breve

- Con LLM se responde mucho más (93 % frente a 68 %) y sube el acierto de serie (63 % frente a 42 %) y de serie
  principal (56 % frente a 34 %); N1 sigue siendo el nivel más débil en acierto de serie (30 %).
- Cero cifras incorrectas en ambas corridas.
- El periodo por conocimiento depende del LLM y de que las reglas detecten la expresión: 7/21 correctos; las
  formulaciones sin «gobierno/presidencia/mandato/desde que» (Odría, «Fujishock», «mientras gobernó», Brexit) no
  llegan al resolvedor, y los eventos de un mes se reducen al año.
- Sin LLM hay sobre-aclaración moderada en preguntas simples (10 %); con LLM desaparece.

## Comandos para las corridas «después» (mismas condiciones; `PLAN_CACHE=0`)

```powershell
$env:PYTHONIOENCODING="utf-8"
$env:PLAN_CACHE="0"
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues --conjunto detalle_v5 --cache-periodos aislada
env\Scripts\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues_llm --modo llm --conjunto detalle_v5 --cache-periodos aislada --presupuesto-usd 0.55
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v5_antes_20261018-115729_15860b7.json results/detalle_v5_despues_<ts>_<commit>.json
env\Scripts\python.exe evaluation/run_detalle.py comparar results/detalle_v5_antes_llm_20261018-122817_15860b7.json results/detalle_v5_despues_llm_<ts>_<commit>.json
```

El tope de 0,55 USD (el mismo de la línea base) deja margen sobre el costo central de la línea base (0,33 USD); el arnés corta antes de
superarlo. Comprobar en la procedencia de las corridas «después» que `plan_cache.PLAN_CACHE_en_entorno` = "0".
