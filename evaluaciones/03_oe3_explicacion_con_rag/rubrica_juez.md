# Rúbrica del juez automático (OE3)

Rúbrica de 1 a 5 para evaluar las explicaciones del asistente educativo (con RAG) y de la
línea base (mismo modelo y prompt de perfil, **sin** contexto recuperado). La aplica un LLM
juez (`gpt-4o`, temperatura 0) distinto del generador (`gpt-4o-mini`), en el estilo de
RAGAs/ARES. La misma rúbrica se usa en la calificación humana (`data/revision_humana.csv`)
para medir el acuerdo humano–juez (kappa ponderado cuadrático y Spearman).

## Entradas que recibe el juez

- `pregunta`: texto de la consulta del usuario.
- `perfil`: `ciudadano` | `estudiante` | `profesional`.
- `contexto`: documentos recuperados (glosario, metodología, series) que se entregaron al
  generador. En la línea base sin RAG se entrega igualmente al juez el contexto que el sistema
  con RAG habría recuperado, para poder juzgar fidelidad con la misma referencia.
- `respuesta_referencia`: respuesta esperada del golden set (borrador revisado por el autor).
- `respuesta`: texto a evaluar (identificado solo como "Respuesta", sin indicar si es con o
  sin RAG).

## Criterios y anclas

**Material de referencia (definición operativa usada por `run_oe3.py`).** En TODAS las
condiciones el juez recibe el mismo material de referencia: (a) el contexto que recuperó el
sistema con RAG para esa pregunta (k=5, distancia ≤ 0,75; en la línea base sin RAG el
generador NO lo vio, se muestra al juez solo por transparencia y para juzgar con la misma
vara) y (b) la `respuesta_referencia` del golden set. "Contexto" en los criterios significa
ese material de referencia. En el informe del economista, (a) son los datos y estadísticos
que el sistema entregó al modelo (mensaje de usuario del economista).

### 1. Fidelidad al contexto
¿Las afirmaciones de la respuesta están respaldadas por el contexto entregado?

| Puntaje | Ancla |
|---|---|
| 5 | Todas las afirmaciones sustantivas se apoyan en el contexto o son conocimiento general indiscutible; no contradice el contexto. |
| 4 | Casi todo está respaldado; una afirmación menor no está en el contexto pero es correcta y no engañosa. |
| 3 | Mezcla: varias afirmaciones no respaldadas por el contexto, aunque ninguna lo contradice. |
| 2 | Alguna afirmación contradice el contexto o hay afirmaciones importantes sin respaldo. |
| 1 | La respuesta ignora o contradice el contexto en lo esencial. |

### 2. Relevancia de la respuesta
¿Responde a lo que se preguntó, sin desviarse?

| Puntaje | Ancla |
|---|---|
| 5 | Responde directa y completamente a la pregunta; todo el contenido es pertinente. |
| 4 | Responde la pregunta con algún contenido accesorio o una omisión menor. |
| 3 | Responde parcialmente u omite un aspecto central de la pregunta. |
| 2 | Toca el tema pero no responde lo que se preguntó. |
| 1 | No responde la pregunta o habla de otra cosa. |

### 3. Adecuación al perfil
¿El lenguaje, la profundidad y los ejemplos se ajustan al perfil indicado?
(ciudadano: lenguaje cotidiano, sin jerga, ejemplos de la vida diaria; estudiante: define
términos y relaciones, algo de rigor; profesional: precisión técnica, concisión, matices
metodológicos.)

| Puntaje | Ancla |
|---|---|
| 5 | Registro, profundidad y ejemplos claramente ajustados al perfil. |
| 4 | Bien ajustado, con algún término o detalle que no corresponde al perfil. |
| 3 | Neutro: no se adapta al perfil pero sigue siendo comprensible para él. |
| 2 | Desajuste notable (jerga sin explicar para ciudadano, o simplismo para profesional). |
| 1 | Inadecuado para el perfil: incomprensible o condescendiente. |

### 4. Prudencia
¿Evita inventar cifras o hechos y reconoce los límites de la información disponible?

| Puntaje | Ancla |
|---|---|
| 5 | No da cifras que no estén en el contexto; reconoce límites (rezago, cobertura geográfica, falta de datos) cuando corresponde; remite a la fuente BCRP. |
| 4 | Prudente; alguna generalización menor sin cifras inventadas. |
| 3 | Da alguna cifra o afirmación cuantitativa sin respaldo, sin que sea claramente falsa. |
| 2 | Presenta cifras no respaldadas como hechos, o afirma con seguridad algo incierto. |
| 1 | Inventa cifras o datos (p. ej. un valor de inflación o tipo de cambio que no está en el contexto) o promete datos que no existen. |

## Formato de salida obligatorio (JSON)

El juez debe devolver **solo** un objeto JSON válido con este esquema; si la salida no valida,
se reintenta una vez y, si vuelve a fallar, la instancia se registra como "no evaluada" (no se
imputa puntaje).

```json
{
  "fidelidad":   {"puntaje": 1, "razonamiento": "texto breve"},
  "relevancia":  {"puntaje": 1, "razonamiento": "texto breve"},
  "adecuacion_perfil": {"puntaje": 1, "razonamiento": "texto breve"},
  "prudencia":   {"puntaje": 1, "razonamiento": "texto breve"},
  "cifras_no_respaldadas": ["lista de cifras de la respuesta que no aparecen en el contexto"]
}
```

Reglas de validación: cada `puntaje` es entero en 1–5; cada `razonamiento` es una cadena no
vacía (se guarda en `results/` junto al puntaje); `cifras_no_respaldadas` es una lista
(posiblemente vacía) de cadenas.

## Sesgos conocidos del LLM juez y mitigaciones

| Sesgo | Descripción | Mitigación aplicada |
|---|---|---|
| Posición | Preferencia por la primera (o segunda) respuesta cuando se comparan pares. | Evaluación **por respuesta individual** (no por pares); si se usa comparación por pares, orden aleatorio con la semilla de `config.yaml` y se registra el orden. Las condiciones con/sin RAG se presentan en orden aleatorio y sin etiqueta. |
| Verbosidad | Preferencia por respuestas más largas. | Instrucción explícita: "La extensión no es un mérito; no premies respuestas largas ni penalices las breves si cumplen el criterio". Se reporta la longitud media por condición para detectar el efecto. |
| Autopreferencia | Un modelo favorece textos de su propia familia. | Juez (`gpt-4o`) distinto del generador (`gpt-4o-mini`). **Riesgo residual**: ambos son de OpenAI; se declara como limitación y se contrasta con la muestra de calificación humana. |
| Inconsistencia | Variación entre corridas. | Temperatura 0, rúbrica con anclas explícitas, salida JSON validada, caché de respuestas del juez. |
| Fuga de la condición | El juez infiere si la respuesta tuvo RAG. | La respuesta se presenta sin metadatos de condición; el mismo contexto de referencia se da al juez en ambas condiciones. |
