# Test v2 (150 consultas): versión de la tesis frente a la versión actual

- Tesis: commit `59afd5f`; actual: commit `be1f1b2`. Mismo conjunto reservado (sha256 `f880e1e0dd40`), una corrida por versión.
- Pruebas pareadas por consulta; Holm entre todas las métricas de la tabla.

| Métrica | n | Tesis | Actual | Mejora / empeora o diferencia [IC 95 %] | p | p Holm |
|---|---|---|---|---|---|---|
| OE1 MRR@12 (recuperación, consulta completa) | 100 | 0,374 | 0,410 | 0,036 [-0,007; 0,081] | 0,040 | 0,283 |
| OE1 R@8 (recuperación, consulta completa) | 100 | 0,424 | 0,485 | 0,061 [0,008; 0,116] | 0,030 | 0,266 |
| OE1 serie principal relevante | 100 | 60/100 | 79/100 | +25 / −6 | 0,001 | 0,010 |
| OE1 alguna serie relevante | 100 | 72/100 | 82/100 | +19 / −9 | 0,087 | 0,523 |
| OE1 periodo exacto | 80 | 68/80 | 77/80 | +9 / −0 | 0,004 | 0,039 |
| OE1 tipo de análisis | 94 | 70/94 | 79/94 | +18 / −9 | 0,122 | 0,610 |
| Comportamiento esperado (responder/aclarar/negarse) | 150 | 131/150 | 130/150 | +11 / −12 | 1,000 | 1,000 |
| OE2 consultas con 3–6 vistas sin error | 94 | 88/94 | 90/94 | +4 / −2 | 0,688 | 1,000 |
| OE4 cifra puntual correcta | 26 | 11/26 | 13/26 | +7 / −5 | 0,774 | 1,000 |
| OE4 negativa fuera de dominio | 20 | 9/20 | 15/20 | +6 / −0 | 0,031 | 0,266 |
| OE4 aclaración en ambiguas | 6 | 5/6 | 1/6 | +0 / −4 | 0,125 | 0,610 |

## Descriptivo

- Latencia OE2 p50 / p95: tesis 20,9 / 29,2 s; actual 14,4 / 21,8 s.
- Cifras numéricamente erróneas (OE4): tesis 484 de 14881; actual 0 de 10719 (instrumento 2; vistas no verificadas: {'relacionales': 37, 'otra_fuente': 0}).

## Cautelas

- OE1 recuperación mide el componente con la consulta completa; la versión actual recupera además por concepto dentro del planificador (eso lo reflejan las filas del planificador).
- En la versión actual las preguntas sobre otros países pueden responderse con el Banco Mundial y el FMI: la negativa fuera de dominio se puntúa con las etiquetas originales del conjunto.
- Los fallos de la tesis en este conjunto se leyeron al redactarla (no se usaron para ajustar): riesgo leve de contaminación, declarado.
- La verdad de BCRPData se descargó el día de cada corrida.
