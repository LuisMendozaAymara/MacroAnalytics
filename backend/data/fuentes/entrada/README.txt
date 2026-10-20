CARPETA DE ENTRADA DE DOCUMENTOS OFICIALES (MacroAnalytics)
============================================================

Deje aquí los PDF oficiales que el sistema no puede descargar solo, por ejemplo:
  - BCRP: Reporte de Inflación (trimestral) y notas informativas del Programa
    Monetario (mensuales). El sitio del BCRP bloquea la descarga automática, así que
    se descargan a mano con el navegador desde www.bcrp.gob.pe.
  - Cualquier otro informe oficial en PDF (INEI, MEF...) que quiera citar en los informes.

Qué pasa después (automático):
  - En la próxima ingesta (semanal, o con «Actualizar ahora» en el panel de
    administración, o con  python -m scripts.ingestar_fuentes) cada PDF se valida,
    se clasifica por su TEXTO (no por el nombre del archivo), se fragmenta y se indexa.
  - Si todo sale bien, el PDF pasa a  procesados/ .
  - Si hay un problema (no es PDF, está dañado o protegido, es un escaneo sin texto,
    supera el tamaño máximo), pasa a  rechazados/  junto con un archivo .error.txt que
    explica el motivo. Corrija y vuelva a dejarlo aquí.
  - Si se agotó el presupuesto de embeddings de esa ejecución, el PDF se queda aquí y
    se procesa en la siguiente.
  - Un PDF idéntico a otro ya indexado (aunque tenga otro nombre) no se vuelve a procesar.

Metadatos opcionales: junto a «informe.pdf» puede dejar «informe.pdf.json» (o
«informe.json») para fijar lo que la detección no acierte, por ejemplo:

  {
    "tipo": "reporte_inflacion",
    "titulo": "Reporte de Inflación junio 2026",
    "periodo": "2026-03/2026-06",
    "publicado": "2026-06-20",
    "url_oficial": "https://www.bcrp.gob.pe/docs/Publicaciones/Reporte-Inflacion/2026/junio/reporte-de-inflacion-junio-2026.pdf"
  }

  tipo: reporte_inflacion | programa_monetario | glosario | inei_tecnico | otro
  periodo: mes analizado «AAAA-MM» o rango «AAAA-MM/AAAA-MM»
  url_oficial: solo https de bcrp.gob.pe, inei.gob.pe o gob.pe (se muestra como enlace
  en las fuentes del informe; sin ella se muestran título, fecha y página sin enlace).

Este archivo (README.txt) no se procesa. Los PDF de esta carpeta no se suben a git.
