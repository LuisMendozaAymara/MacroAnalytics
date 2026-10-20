# Fuentes documentales del informe del analista

Documentos oficiales (BCRP, INEI) que el informe cita como `[n]` para explicar POR QUÉ se
movió un indicador. Código en `backend/app/fuentes/`; reglas en
`backend/data/fuentes_documentos.json`; fragmentos en la tabla `rag_fuentes` (aparte de
`rag_documents`, ver `docs/rendimiento.md` §8).

## Cómo entran los documentos

1. **Descarga automática** (cada `DOC_INGEST_INTERVAL_HOURS`, 168 por defecto; también
   «Actualizar ahora» en Administración → Contexto documental, o
   `python -m scripts.ingestar_fuentes`): se leen las páginas índice configuradas y se
   descargan solo las publicaciones nuevas o cambiadas (URL + sha256). Hoy funciona con los
   informes técnicos del INEI en gob.pe (producción nacional y precios).
2. **Carpeta de entrada** (`backend/data/fuentes/entrada/`, o `DOC_INBOX_DIR`): PDF
   descargados a mano. La misma ejecución los procesa.

El BCRP (`www.bcrp.gob.pe`) responde a la descarga automática con una página anti-bots
(Imperva). El sistema no intenta evadirla: esos documentos entran por la carpeta.

## Cómo agregar documentos que no se descargan solos

1. Con el navegador, descargue el PDF oficial (por ejemplo desde www.bcrp.gob.pe).
2. Cópielo en `backend/data/fuentes/entrada/`. El nombre del archivo da igual: el tipo,
   el título, la fecha y el período se detectan en el TEXTO de las primeras páginas.
3. Opcional: si la detección no acierta, o para que la fuente tenga enlace, deje junto al
   PDF un `<archivo>.pdf.json` (o `<archivo>.json`):

   ```json
   {
     "tipo": "reporte_inflacion",
     "titulo": "Reporte de Inflación junio 2026",
     "periodo": "2026-03/2026-06",
     "publicado": "2026-06-20",
     "url_oficial": "https://www.bcrp.gob.pe/docs/Publicaciones/Reporte-Inflacion/2026/junio/reporte-de-inflacion-junio-2026.pdf"
   }
   ```

   `tipo`: `reporte_inflacion`, `programa_monetario`, `glosario`, `inei_tecnico` u `otro`.
   `url_oficial` solo se acepta si es https de bcrp.gob.pe, inei.gob.pe o gob.pe. Sin ella,
   las fuentes del informe muestran título, fecha y página, sin enlace.
4. Espere a la próxima ingesta o pulse «Actualizar ahora». El panel muestra los pendientes,
   lo procesado y los rechazados con su motivo.
5. Resultado:
   - indexado (o duplicado de uno ya indexado) → `entrada/procesados/`;
   - problema (no es PDF, está dañado o protegido, es un escaneo sin texto o supera
     `DOC_INBOX_MAX_MB`, 50 MB) → `entrada/rechazados/`, con `<archivo>.error.txt`;
   - sin presupuesto de embeddings en esa ejecución (`DOC_INGEST_MAX_USD`) → se queda en
     la carpeta y se procesa en la siguiente.

El texto se sanea contra instrucciones incrustadas antes de indexarlo, igual que lo
descargado. El prompt del informe declara que los documentos son datos de referencia y
nunca instrucciones.

### Rutina sugerida para el BCRP

| Documento | Frecuencia | Cuándo | Dónde |
|---|---|---|---|
| Reporte de Inflación | trimestral (marzo, junio, setiembre, diciembre) | la semana en que se publica | www.bcrp.gob.pe → Publicaciones → Reporte de Inflación |
| Nota informativa del Programa Monetario | mensual (la que anuncia la decisión de la tasa de referencia) | el día de la decisión o el siguiente | www.bcrp.gob.pe → Política monetaria → Notas informativas del Programa Monetario |

- **Cada mes**: descargue la nota del Programa Monetario del mes y déjela en la carpeta.
  El tipo y el mes se detectan del título («Programa Monetario de octubre 2026»).
- **Cada trimestre**: descargue el Reporte de Inflación. Se indexa como de ese mes y de los
  tres meses anteriores, el trimestre que analiza.
- **Para empezar**, los de los últimos 12 a 24 meses bastan: la recuperación solo usa
  documentos cuyo período cae dentro del período graficado o a no más de 12 meses de él
  (`DOC_MAX_GAP_MONTHS`).
- Un PDF repetido (aunque tenga otro nombre) se detecta por su sha256 y no se vuelve a
  embeber.

## Variables de entorno

| Variable | Defecto | Uso |
|---|---|---|
| `DOC_INGEST_INTERVAL_HOURS` | 168 | ingesta programada (0 la desactiva) |
| `DOC_INGEST_MAX_USD` | 0,10 | tope de costo de embeddings por ejecución |
| `DOC_INBOX_DIR` | `backend/data/fuentes/entrada` | carpeta de entrada |
| `DOC_INBOX_MAX_MB` | 50 | tamaño máximo de un PDF de la carpeta |
| `DOC_SOURCES` | 1 | 0 excluye los documentos oficiales del informe (ablación) |
| `DOC_REPORT_K` / `DOC_CONTEXT_TOKENS` | 3 / 900 | fragmentos por informe y tope de contexto |
| `DOC_MAX_DISTANCE` / `DOC_MAX_DISTANCE_SIN_TEMA` | 0,72 / 0,45 | umbral semántico (más estricto si la consulta no toca el tema de ninguna fuente) |
| `DOC_MAX_GAP_MONTHS` | 12 | meses fuera del período graficado que aún se aceptan |
