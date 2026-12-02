# Golden set v3 (test reservado, 100 consultas): línea base frente a versión mejorada

- Línea base: commit `1253ca4`; mejorada: commit `98b3f7e`. Conjunto sha256 `1c2a28d91b99`; una corrida por versión.

## Métricas principales (preregistradas; Holm entre las cuatro)

| Métrica | n | Línea base | Mejorada | Mejora / empeora o diferencia [IC 95 %] | p | p Holm |
|---|---|---|---|---|---|---|
| OE1 serie principal relevante | 85 | 68/85 | 68/85 | +1 / −1 | 1,000 | 1,000 |
| OE2 consultas con 3–6 vistas sin error | 77 | 74/77 | 75/77 | +1 / −0 | 1,000 | 1,000 |
| OE4 cifra puntual correcta | 28 | 20/28 | 21/28 | +1 / −0 | 1,000 | 1,000 |
| OE4 aclaración adecuada (regla preregistrada) | 8 | 1/8 | 6/8 | +5 / −0 | 0,062 | 0,250 |

## Secundarias y exploratorias (Holm aparte)

| Métrica | n | Línea base | Mejorada | Mejora / empeora o diferencia [IC 95 %] | p | p Holm |
|---|---|---|---|---|---|---|
| OE1 MRR@12 (recuperación) | 85 | 0,283 | 0,283 | 0,000 [0,000; 0,000] | — | — |
| OE1 alguna serie relevante | 85 | 69/85 | 70/85 | +2 / −1 | 1,000 | 1,000 |
| OE1 periodo exacto | 65 | 62/65 | 62/65 | +0 / −0 | — | — |
| OE1 tipo de análisis | 77 | 66/77 | 65/77 | +0 / −1 | 1,000 | 1,000 |
| Comportamiento esperado (responder/aclarar/negarse) | 100 | 89/100 | 89/100 | +0 / −0 | — | — |
| OE4 negativa fuera de dominio | 15 | 13/15 | 13/15 | +0 / −0 | — | — |
| OE4 cifra puntual (variante --puntual-tasas) | 28 | 23/28 | 24/28 | +1 / −0 | 1,000 | 1,000 |

## Descriptivo

- Latencia OE2 p50 / p95: base 13,3 / 19,4 s; mejorada 13,3 / 19,3 s.
- Cifras erróneas en gráficos (OE4, instrumento 2): base 20 de 7192; mejorada 0 de 7403.

## Cautelas

- Las mejoras se calibraron con split=dev. El diagnóstico de la línea base mostró fallos del test (p. ej. «Lambayeque»); la regla de departamentos solos también estuvo motivada por ese fallo: declarado.
- La variante --puntual-tasas se decidió después del preregistro (con dev) y se aplica igual a ambas versiones; la fila principal usa el instrumento preregistrado.
- La verdad de BCRPData se descargó el día de cada corrida; el LLM no es determinista.
