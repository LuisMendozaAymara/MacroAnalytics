"""Fuentes documentales oficiales (BCRP, INEI) para el informe del analista.

- ``texto``: PDF/HTML → texto limpio, saneamiento contra instrucciones incrustadas,
  fragmentación con páginas y período cubierto (funciones puras).
- ``descubrimiento``: lectura de las páginas índice configuradas en
  ``data/fuentes_documentos.json`` y cliente HTTP respetuoso (dominios permitidos,
  pausa entre peticiones, detección de bloqueos anti-bots sin intentar evadirlos).
- ``ingesta``: tarea incremental e idempotente (URL + sha256) que descarga, fragmenta,
  embebe (con tope de costo) e indexa en ``rag_fuentes``; programador en segundo plano.
- ``recuperacion``: recuperación híbrida (denso + BM25, RRF) con filtro temporal,
  afinidad temática y MMR para el CONTEXTO DOCUMENTAL del informe.
"""

# Tipos de documento de las fuentes oficiales en ``rag_fuentes`` (DOC_SOURCES=0 los
# excluye del informe; el glosario y las notas propias siguen siendo glossary/methodology).
# «otro»: documento de la carpeta de entrada que no coincide con ningún tipo conocido.
DOC_TYPES_EXTERNOS = ("reporte_inflacion", "programa_monetario", "glosario", "inei_tecnico", "otro")
