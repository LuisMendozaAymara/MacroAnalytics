"""INEI — plataforma MICRODATOS (proyectos.inei.gob.pe/microdatos).

Piezas:

- ``config``: puntos de entrada, reglas y rutas (``data/inei_microdatos.json``) y topes por
  corrida (variables de entorno).
- ``cliente``: HTTP cortés y secuencial (robots.txt, pausa ≥ 2 s, agente de usuario del
  proyecto, detección de bloqueos sin evadirlos, tope de MB por corrida).
- ``catalogo``: descubrimiento de TODAS las encuestas, años, periodos, módulos y documentos
  con los formularios AJAX de la página (incremental, con tope de peticiones).
- ``descargas``: caché de ZIP (``data/fuentes/inei_microdatos/``) con manifiesto (url,
  sha256, tamaño, año); solo se baja lo nuevo o lo cambiado.
- ``recetas``: motor de cálculo dirigido por recetas JSON (``data/inei_recetas/``): módulos,
  variables por año, pesos, filtros, fórmulas, desgloses y referencias de validación.
- ``validacion``: compuerta (referencia externa ± tolerancia y comprobaciones internas).
- ``proceso``: corrida completa (catálogo → descargas → recetas → validación → series).

Los resultados validados se publican como indicadores del proveedor «INEI»
(``app.sources.inei``) con códigos ``INEI:<INDICADOR>.<GEOGRAFÍA>:PER``.
"""
