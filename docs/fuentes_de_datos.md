# Fuentes de datos adicionales al BCRP

Rama de fuentes múltiples (sobre `mejora-rag`). MacroAnalytics responde ahora con series de
cinco proveedores. El BCRP sigue siendo la fuente principal y su conducta no cambia; las
otras fuentes se usan cuando la pregunta las pide, nombra otro país o el catálogo del BCRP no
tiene una serie para el concepto.

| Proveedor | Acceso | Indicadores (2026-10-20) | Series |
|---|---|---|---|
| BCRP | BCRPData (sin cambios) | ~17 000 series | códigos sin prefijo (`PN01271PM`) |
| Banco Mundial (WDI) | World Bank Indicators API v2 | 953 | `WB:<indicador>:<ISO3>` (cualquier país) |
| FMI (WEO y Fiscal Monitor) | IMF DataMapper API v1 | 23 | `IMF:<indicador>:<ISO3>` |
| MEF (datos abiertos) | portal MEF + catálogo nacional | 5 | `MEF:<tabla>.<serie>:PER` |
| INEI | MICRODATOS (proyectos.inei.gob.pe) + catálogo nacional | 199 (calculados y validados desde microdatos) | `INEI:<INDICADOR>.<GEOGRAFÍA>:PER` |

Países: 249 (nombres en español del Banco Mundial; los del FMI que el Banco Mundial no lista,
en inglés) más los agregados permitidos (América Latina y el Caribe, Mundo, Unión Europea,
OCDE).

## Código

- `backend/app/sources/` — un módulo por proveedor con la misma interfaz
  (`base.Provider`): `discover()` arma el catálogo con los endpoints de **listado** de cada API
  y `fetch(códigos, desde, hasta)` devuelve observaciones con la MISMA forma que BCRPData
  (`{"observations": {código: [{date, value}]}, "api_names": {…}}`).
  `bcrp.py` envuelve el cliente existente; `__init__.fetch_series_async` reparte los códigos
  por proveedor (el `main.py` lo usa con el mismo nombre y firma de antes).
- `catalog.py` — catálogo externo en memoria (nivel indicador; las series por país se
  derivan), búsqueda BM25 + cobertura del concepto ponderada por IDF, fichas para el índice
  denso. `MetadataCatalog.get()` resuelve también los códigos con prefijo, así que la
  validación, la cobertura, los gráficos y las etiquetas los tratan como series del catálogo;
  `iter_series()` sigue devolviendo solo el BCRP (el ranker, los temas y el vocabulario del
  BCRP no cambian).
- `planning.py` — países y fuente pedida en la pregunta, elección de fuente por concepto,
  expansión por país y periodo de las series anuales y proyecciones.
- `align.py` — alineación de frecuencias entre fuentes.
- `refresh.py` — actualización automática (programador, candado, incremental, estado).
- `backend/data/fuentes_config.json` — criterios de selección (temas, conjuntos, reglas de
  tabla, alias de países, equivalencias de búsqueda). **No hay listas de series.**
- `backend/data/catalogos/*.json` — catálogos semilla versionados (wb.json ~1 MB; el resto
  < 25 KB). Las actualizaciones automáticas escriben en `backend/data/cache/catalogos/` (no
  versionado); se carga el más reciente de los dos.

## Criterios de selección (por API, sin listas a mano)

**Banco Mundial.** `/v2/es/topic/{id}/indicator` de los temas 3 (Economía y crecimiento),
4 (Educación), 7 (Sector financiero), 8 (Salud), 10 (Protección social y trabajo),
11 (Pobreza), 13 (Sector público) y 21 (Comercio); solo la fuente 2 (Indicadores del
desarrollo mundial, WDI); se exige que el Perú tenga datos (`/v2/country/PER/indicator/a;b;…`
por lotes de 50) y que el último dato no tenga más de 15 años. Nombre, nota y unidad en
español vienen de la API; la categoría es el tema más específico del indicador.

**FMI.** `/indicators` (lista completa) filtrada por `dataset` ∈ {WEO, FM}; se exige dato del
Perú. Las etiquetas vienen en inglés: se traducen al español UNA vez con gpt-4o-mini (tope
`SOURCES_LLM_MAX_USD`, se guardan en el catálogo con la etiqueta original y solo se vuelven a
traducir si cambian; costo de la traducción inicial: 0,0006 USD). Sin OpenAI quedan en inglés.
El año de la edición («October 2026») marca desde cuándo los valores son estimaciones o
proyecciones.

**MEF.** El portal datosabiertos.mef.gob.pe ya NO es CKAN: es una aplicación con un servicio
REST propio. Se listan los conjuntos de las categorías configuradas
(`POST /Rest/PortalWebCategoriaDetalle/v1.0/getRecursos`), se obtienen sus recursos con
`package_show` del catálogo nacional (www.datosabiertos.gob.pe, compatible con CKAN) y se
descargan los CSV de hasta 5 MB. Una tabla entra si cumple una regla de la configuración
(columnas `ANIO`, `MES` y UNA columna `VALOR_*`, sin columnas de cortes proyectados). Hoy la
cumple *Servicio de deuda – Saldo adeudado* (deuda pública): total nacional y por dimensión
(deuda externa/interna, bonos/créditos), mensual desde 2001-09 (trimestral al inicio).

**INEI.** Paquetes del INEI en el catálogo nacional (`package_list` + `package_show`;
`package_search` no está disponible en ese DKAN), sin los de microdatos (por el título) y solo
CSV con una fila por año. Resultado actual: 0 tablas (ver abajo).

## INEI — MICRODATOS (encuestas, recetas y validación)

Plataforma: <https://proyectos.inei.gob.pe/microdatos/> («Consulta por Encuestas» →
encuesta, año, periodo → ZIP por módulo en SPSS, STATA o CSV). Condiciones de uso: «el INEI
autoriza el uso de la información de este Website siempre que se cite la fuente»; se prohíbe
comercializar el acceso. Uso aquí: académico, no comercial; cada serie, ficha e indicador
cita al INEI y a la plataforma. Código: `backend/app/sources/inei_micro/`.

### Acceso cortés

- `robots.txt` se consulta al inicio de cada corrida (2026-10-20: **HTTP 404, sin
  restricciones declaradas**); si prohibiera una ruta, la corrida se detiene con el motivo.
- Un solo cliente secuencial (`cliente.py`): una petición a la vez, pausa mínima de 2 s
  (`pausa_s` = 2,5), agente de usuario `MacroAnalytics/1.0 (prototipo de tesis UNMSM; uso
  academico no comercial; …)`, solo `proyectos.inei.gob.pe`. Un 403/429/503 o una página
  anti-bots/captcha detiene la corrida (`bloqueado`); nunca se evade ni se inicia sesión.
- Tope de descarga por corrida: `INEI_MICRODATOS_MAX_MB_INICIAL` (1500 MB, carga inicial) y
  `INEI_MICRODATOS_MAX_MB` (300 MB, corridas siguientes); tope por archivo 400 MB; tope de
  peticiones al selector `INEI_MICRODATOS_MAX_PETICIONES` (600). Lo que no cabe queda
  `pendiente_presupuesto` para la siguiente corrida.

### Descubrimiento (sin listas por año)

`data/inei_microdatos.json` guarda SOLO los puntos de entrada y las reglas de lectura. La
página carga el selector por AJAX y el catálogo se recorre con los mismos formularios:

| Paso | Petición | Devuelve |
|---|---|---|
| encuestas | `GET Consulta_por_Encuesta.asp?CU=19558` | combo `cmbEncuesta0` (+ combos de grupo: ENAHO anterior/actualizada, EPEN) |
| años | `POST CambiaEnc.asp` (`_cmbEncuesta`, `_cmbEncuesta0`) | `<option>` de años |
| periodos | `POST CambiaAnio.asp` (+ `_cmbAnno`) | `<option>` de periodos (anual, trimestres, trimestres móviles, departamentos) |
| módulos | `POST cambiaPeriodo.asp` (+ `_cmbTrimestre`) | grilla: código de encuesta, código y nombre de módulo, enlaces `/iinei/srienaho/descarga/{SPSS,STATA,CSV}/<CE>-ModuloNN.zip` |
| documentación | `POST CambiaPeriodoDoc.asp` | grilla de documentos (`DocumentosZIP/…`) |
| ficha técnica | `HEAD VerificaFicha.asp?CE=…&MO=…` | redirección 302 a la ficha PDF estática |

Los valores se envían en cp1252 (como la página: «EPEN – CIUDADES» lleva raya larga). El
catálogo (`data/catalogos/inei_microdatos.json`, semilla; `data/cache/…`, corridas) es
incremental: cada corrida pide la lista de encuestas y sus años; los periodos y módulos solo
de años nuevos o recientes (2 últimos) y de combinaciones aún no vistas; con tope de
peticiones, las encuestas con receta y los productos van primero y el resto queda en
`pendientes`. Formatos: se prefiere CSV (lectura sin herramientas propietarias); si un año
no lo ofrece (ENAHO 2004–2011), STATA con `pandas.read_stata` (dependencia añadida:
`pandas`). SPSS no se usa.

Cada encuesta genera una ficha para el índice denso (`doc_type="series_ext"`,
`ref_id="INEI_ENCUESTA:<slug>"`: nombre, años, periodos, módulos del último año, temas y
cita del portal). El asistente las consulta solo si la pregunta habla de encuestas,
microdatos o el INEI («¿qué encuestas del INEI hay sobre empleo?»).

### Descargas y manifiesto

ZIP en `backend/data/fuentes/inei_microdatos/zip/<FORMATO>/<CE>-ModuloNN.zip` (no
versionado). Manifiesto versionado `backend/data/inei_microdatos_manifest.json`: url,
sha256, bytes, ETag, Last-Modified, receta, tabla, año, periodo, códigos de encuesta y
módulo, fechas de descarga y verificación. Antes de bajar se pide `HEAD`: mismo ETag,
tamaño y fecha + sha256 local intacto → no se baja. El INEI reemplaza ediciones (la Sumaria
2024 se reeditó en mayo de 2026): un ETag distinto vuelve a bajar el archivo y, si cambia
su sha256, se recalculan los indicadores de ese periodo (los resultados se guardan por
huella de insumos + receta).

### Recetas (cómo añadir una encuesta)

Una receta es un JSON en `backend/data/inei_recetas/` (sin código). Campos:

- `encuesta`: clave del catálogo (`"<grupo>|<valor del combo>"`, p. ej.
  `"2|Condiciones de Vida y Pobreza - ENAHO"`); `periodo_regex` (sobre el nombre del
  periodo sin tildes: `"^anual"`, `"trimestre movil"`); `anio_minimo`; `frecuencia`
  (`anual` | `mensual`); `fecha` (`{"tipo": "anio"}` → «AAAA-01», o `{"tipo": "datos",
  "tabla", "anio", "mes"}` → último mes con datos, para trimestres móviles).
- `tablas.<nombre>`: `modulo` (código del catálogo), `archivo` (regex del archivo dentro del
  ZIP, CSV o DTA), `variables` (canónica → candidatos, sin distinguir mayúsculas;
  `"re:<regex>"` para nombres que cambian, como el factor `fa_ond25` de la EPEN),
  `variables_mismo_nombre`, `por_anio` (`{"2004-2011": {"fac500a": ["FAC500A7"]}}`),
  `opcionales` (si faltan, solo fallan los indicadores que las usan), `cero_si_falta` y
  `rellenar_cero` (como el `recode (.=0)` del INEI), `derivadas` y `derivadas_tras_union`
  (expresiones), `uniones` (tablas auxiliares, p. ej. deflactores dentro de un ZIP interno,
  `"de": "ultima_edicion"`) y `peso`.
- `geografias`: `NACIONAL`, y desgloses con `variable` y `codigos` (valor → código, nombre).
- `indicadores`: `tipo` `proporcion` (100·Σw·[condición]/Σw), `media` (Σw·valor/Σw) o
  `total` (Σw·[condición]/escala); `universo`, `condicion`/`valor`, `peso` propio
  opcional, `desgloses`, `unidad`, `decimales`, `descripcion`, `referencia` (código de otra
  fuente, `tolerancia` en pp o `tolerancia_relativa`, `obligatoria`) y `ancla`.
- `comprobaciones`: `particion` (las categorías suman 100 y no hay códigos inválidos),
  `orden` (a ≤ b en cada geografía), `identidad` (igualdad contable por registro), `rango`.
  La de agregación (nacional = promedio ponderado de cada desglose; suma en totales) se
  aplica sola a todo indicador con desgloses.

Expresiones: variables, números, `+ - * / // %`, comparaciones, `& | ~` y `si(c, a, b)`,
`en(x, [..])`, `ent(x)`, `redondear(x)`, `nvl(x, v)`; se evalúan con un intérprete sobre
`ast` (no hay `eval`). Una variable obligatoria ausente detiene la tabla con un error que
nombra la variable y sus candidatos; nada se publica de ese periodo.

### Metodología implementada (receta `enaho.json`, ENAHO metodología actualizada, periodo anual)

| Indicador | Fórmula | Variables (módulo) | Peso |
|---|---|---|---|
| Pobreza monetaria total | 100·Σw·[POBREZA∈{1,2}] / Σw·[POBREZA∈{1,2,3}] | POBREZA (34, Sumaria) | w = FACTOR07 × MIEPERHO |
| Pobreza extrema | 100·Σw·[POBREZA=1] / Σw | POBREZA (34) | ídem |
| Gasto real per cápita mensual | Σw·g/Σw, g = Σₖ(gasto del grupo k / iₖ) / (12·MIEPERHO·ld) | GRU*, G05HD*, SG*, SIG* (34); deflactores i01–i08 (año × departamento, Callao→Lima) y ld (dominio) del ZIP «ConstVarGasto» de la última edición | round(FACTOR07 × MIEPERHO) |
| Ingreso real per cápita mensual | Σw·INGHOG1D/(12·MIEPERHO·ld·i00)/Σw | INGHOG1D (34) | ídem |
| Tasa de desempleo | 100·Σw·[OCU500=2] / Σw·[OCU500∈{1,2}] | OCU500, P204–P206 (residente habitual), P208A ≥ 14 (500) | FAC500A |
| PEA ocupada (miles) | Σw·[OCU500=1]/1000 | ídem | FAC500A |
| Empleo informal | 100·Σw·[OCUPINF=1] / Σw·[OCU500=1] | OCUPINF (500, opcional) | FAC500A |

Área: urbana si ESTRATO ≤ 5 o DOMINIO = 8 (Lima Metropolitana), rural si no. Departamento:
dos primeros dígitos de UBIGEO (Callao = 07 aparte; Lima = 15 incluye Lima Metropolitana y
provincias). Gasto e ingreso reproducen `gpgru0` e `ipcr_0` del do-file oficial
«ConstrVarGastoIngreso» que el INEI distribuye con la Sumaria; se comprobó que la suma de
componentes del gasto es igual a GASHOG2D (diferencia máxima 0,02 soles por hogar en 2024)
y la del ingreso a INGHOG1D. Base: precios de Lima Metropolitana del año de la última
edición; al llegar un año nuevo cambia la base y TODA la serie se recalcula (los insumos de
la unión forman parte de la huella).

Receta `epen_lima.json` (EPEN – Lima Metropolitana y Callao, cada trimestre móvil, fechado
en su último mes): residentes habituales (`RESIDENT = 1`); desempleo =
100·Σfa·[OCUP300=2]/Σfa·[OCUP300∈{1,2}]; PEA ocupada = Σfa·[OCUP300=1]/1000; ingreso
promedio = Σfa·INGTOTP/Σfa entre ocupados con INGTOTP > 0; `fa` = la columna `fa_<mmm><aa>`
del trimestre.

### Compuerta de validación (nada se publica sin pasarla)

1. Error de cálculo (variable o archivo faltante) → retenido.
2. Comprobación interna fallida que nombra al indicador → retenido.
3. Referencia externa en la misma fecha: pobreza total nacional vs `WB:SI.POV.NAHC:PER`
   (cifra oficial del INEI reproducida por el Banco Mundial, ±0,3 pp); desempleo ENAHO vs
   `WB:SL.UEM.TOTL.NE.ZS:PER` (estimación nacional, ±0,3 pp); EPEN vs BCRP `PN38063GM`
   (desempleo, ±0,1 pp), `PN38051GM` (PEA ocupada, ±0,5 %) y `PN38070GM` (ingreso, ±0,5 %),
   series que el BCRP toma del INEI. Sin referencia (obligatoria) o fuera de tolerancia →
   retenido.
4. Ancla: si la referencia de la tabla falla, se retienen TODOS los indicadores de esa
   tabla y periodo (departamentos, extrema, gasto, ingreso).
5. Celdas con menos de 30 observaciones → retenidas.

Metadatos: la geografía comparada lleva «validado con referencia externa en el agregado
comparado: …»; el resto (departamentos, área, extrema, gasto, ingreso, PEA) «cálculo propio,
validado internamente». Cada corrida deja su informe en
`data/fuentes/inei_microdatos/validacion/` y el resumen en el estado de administración. Si
una referencia no se pudo consultar (red), no se sustituye lo publicado.

### Publicación e integración

Series validadas: `data/catalogos/inei_series.json` (semilla) y `data/cache/catalogos/`.
El proveedor INEI (`app/sources/inei.py`) las expone como indicadores con código
`INEI:<INDICADOR>.<GEOGRAFÍA>:PER` (p. ej. `INEI:POBREZA_TOTAL.NACIONAL:PER`,
`INEI:POBREZA_TOTAL.DEP_15:PER`, `INEI:EPEN_DESEMPLEO.LIMA_METROPOLITANA:PER`): el último
segmento es el país, como en todos los proveedores, para que validación, cobertura,
gráficos y expansión por país funcionen sin cambios. Fuente: «INEI – ENAHO (microdatos),
cálculo propio con metodología oficial». Entran al BM25 externo y al índice denso por el
mecanismo existente (`series_ext`, solo fichas nuevas o cambiadas, tope de costo).

### Automatización

- La corrida (`proceso.run`) se ejecuta dentro de la actualización programada de catálogos
  (`discover` del proveedor INEI, cada `SOURCES_CATALOG_INTERVAL_HOURS`); no se repite si la
  anterior terminó hace menos de `INEI_MICRODATOS_MIN_HORAS` (24). Detecta años y periodos
  nuevos en el catálogo, baja solo lo nuevo o cambiado y recalcula solo lo afectado.
- Candado de proceso y de archivo (`.corrida.lock`); `INEI_MICRODATOS=0` la desactiva.
- Script: `python -m scripts.inei_microdatos [--semilla] [--solo-calculo]
  [--max-peticiones N]` (mismo código y candado).
- Fichas técnicas: fuente `inei_microdatos_fichas` de `data/fuentes_documentos.json`; la
  ingesta documental existente (`app/fuentes`, `rag_fuentes`, tope `DOC_INGEST_MAX_USD`)
  indexa SOLO la ficha técnica PDF de la última edición de cada encuesta con receta y de cada
  producto agregado (nunca censos).
- `GET /admin/fuentes-datos/estado` → `inei_microdatos`: encuestas catalogadas y pendientes,
  periodos disponibles/procesados/publicados por receta, validación (calculado, referencia,
  diferencia, estado y motivo), productos inspeccionados, última corrida (descargas, MB,
  peticiones, errores, bloqueo) y manifiesto.

### Resultados de la carga inicial (2026-10-20)

- Acceso: robots.txt HTTP 404 (sin restricciones); ningún bloqueo; 758 + 214 peticiones al
  selector y cabeceras, 92 ZIP descargados (651 MB: ENAHO 2004–2025 módulos 34 y 05, CSV
  desde 2012 y STATA antes; EPEN Lima 48 trimestres móviles). Segunda y tercera corrida:
  0 MB (ETag sin cambios).
- Catálogo: 67 encuestas (con las de los grupos ENAHO anterior/actualizada y EPEN), 963
  combinaciones año-periodo, 6372 módulos; documentación del último periodo de cada una.
- Embeddings: 266 fichas `series_ext` (199 indicadores + 67 encuestas) 0,00103 USD; 4
  fichas técnicas en `rag_fuentes` 0,0065 USD (dos pasadas). Sin LLM.

Validación de la pobreza monetaria total nacional (ancla de la Sumaria) contra
`WB:SI.POV.NAHC:PER` (cifra oficial del INEI), tolerancia ±0,3 pp:

| Año | Calculado | Oficial | Dif. (pp) | Año | Calculado | Oficial | Dif. (pp) |
|---|---|---|---|---|---|---|---|
| 2004 | 58,70 | 58,7 | −0,00 | 2015 | 21,77 | 21,8 | −0,03 |
| 2005 | 55,58 | 55,6 | −0,02 | 2016 | 20,74 | 20,7 | +0,04 |
| 2006 | 49,15 | 49,2 | −0,05 | 2017 | 21,70 | 21,7 | −0,00 |
| 2007 | 42,43 | 42,4 | +0,03 | 2018 | 20,49 | 20,5 | −0,01 |
| 2008 | 37,31 | 37,3 | +0,01 | 2019 | 20,19 | 20,2 | −0,01 |
| 2009 | 33,50 | 33,5 | −0,00 | 2020 | 30,13 | 30,1 | +0,03 |
| 2010 | 30,77 | 30,8 | −0,03 | 2021 | 25,87 | 25,9 | −0,03 |
| 2011 | 27,82 | 27,8 | +0,02 | 2022 | 27,52 | 27,5 | +0,02 |
| 2012 | 25,81 | 25,8 | +0,01 | 2023 | 29,05 | 29,0 | +0,05 |
| 2013 | 23,91 | 23,9 | +0,01 | 2024 | 27,58 | 27,6 | −0,02 |
| 2014 | 22,73 | 22,7 | +0,03 | 2025 | 25,67 | 25,7 | −0,03 |

Los 22 años pasan (diferencia máxima 0,05 pp, que es el redondeo de la cifra oficial).
EPEN Lima: desempleo, PEA ocupada e ingreso coinciden con las series del BCRP (que toma
las del INEI) hasta el cuarto decimal en los 47 trimestres móviles 2022-10…2026-08; el de
2026-09 queda retenido hasta que el BCRP publique su referencia.

Publicado (199 series): pobreza total y extrema, gasto e ingreso reales, desempleo y PEA
ocupada (ENAHO, 2004–2025) para el total nacional, área urbana/rural y 25 departamentos;
empleo informal 2007–2023 (los años en que el módulo 500 trae OCUPINF; retenido 2004–2006
y 2024–2025 por «variable faltante: ocupinf»); EPEN Lima (3 series mensuales). Valores
2025: pobreza 25,7 %, extrema 4,7 %, gasto real 920 soles y ingreso real 1 252 soles por
mes (precios de Lima 2025), desempleo 4,7 %, PEA ocupada 18,15 millones.

Desempleo ENAHO: `WB:SL.UEM.TOTL.NE.ZS` es una estimación armonizada (OIT) que no
reproduce la definición del INEI (2019: Banco Mundial 3,38; cálculo y cifra publicada del
INEI 3,9), así que la comparación es **solo informativa** (queda en el informe) y el
indicador se publica como «cálculo propio, validado internamente».

### Productos agregados (inspeccionados sin descargarlos: directorio central del ZIP por lecturas parciales)

| Producto | Contenido | ¿Tabla lista? |
|---|---|---|
| MAPA DE POBREZA (2013, 2018; un periodo por departamento) | RAR con variables censales y de la encuesta, variables candidatas del modelo y resultados de la simulación (~114–130 MB por departamento) | No: insumos y simulaciones del modelo de áreas pequeñas; sin ficha técnica (VerificaFicha no redirige) |
| POBREZA MULTIDIMENSIONAL (2023–2025) | Bases de ENAHO, ENAPRES, EPEN, ENDES y ENLA en CSV (microdatos, 15–250 MB por archivo) | No: microdatos para construir el índice (candidato a receta futura) |
| VULNERABILIDAD ECONÓMICA A LA POBREZA MONETARIA (2018) | Paneles y cortes transversales Stata (66 MB a >4 GB) y variables del modelo | No: microdatos e insumos de modelo |

Ninguno se ingiere como serie; quedan en el catálogo con su motivo (`productos` en el estado).

### Encuestas catalogadas

| Encuesta | Años | Periodos | Módulos | Estado |
|---|---|---|---|---|
| ENAHO Metodología ACTUALIZADA — Condiciones de Vida y Pobreza - ENAHO | 2004–2026 | 84 | 1126 | receta enaho |
| ENCUESTA PERMANENTE DE EMPLEO NACIONAL - EPEN — EPEN – LIMA METROPOLITANA Y CALLAO | 2022–2026 | 48 | 48 | receta epen_lima |
| MAPA DE POBREZA | 2013–2018 | 50 | 174 | producto inspeccionado |
| POBREZA MULTIDIMENSIONAL | 2023–2025 | 3 | 15 | producto inspeccionado |
| VULNERABILIDAD ECONÓMICA A LA POBREZA MONETARIA | 2018–2018 | 1 | 3 | producto inspeccionado |
| ENAHO Metodología ANTERIOR — Condiciones de vida y pobreza - ENAHO PANEL | 2002–2010 | 3 | 15 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Condiciones de Vida y Pobreza - ENAHO | 1997–2012 | 71 | 812 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Educacion, Salud, Aspectos Demograficos, Empleo e Ingresos - ENAHO | 1998–1998 | 1 | 22 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Educación, Salud, programas Sociales, Empleo e Ingresos - ENAHO | 1999–2000 | 2 | 41 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Empleo e Ingreso - ENAHO | 1997–1997 | 1 | 11 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Empleo e Ingreso Urbano - ENAHO | 1997–1997 | 1 | 7 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Empleo e Ingreso, Programa Social y Victimizacion - ENAHO | 1999–1999 | 1 | 18 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Encuesta de Hogares sobre Victimizacion - ENAHO | 1998–1998 | 1 | 11 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Encuesta Especializada de Niveles de Empleo - ENAHO | 1997–2001 | 5 | 49 | disponible para receta futura |
| ENAHO Metodología ANTERIOR — Vivienda, Empleo e Ingreso - ENAHO | 2000–2000 | 1 | 12 | disponible para receta futura |
| ENAHO Metodología ACTUALIZADA — Condiciones de vida y pobreza - ENAHO PANEL | 2011–2025 | 12 | 70 | disponible para receta futura |
| ENCUESTA PERMANENTE DE EMPLEO NACIONAL - EPEN — EPE – LIMA METROPOLITANA Y CALLAO | 2001–2022 | 263 | 263 | disponible para receta futura |
| ENCUESTA PERMANENTE DE EMPLEO NACIONAL - EPEN — EPEN – CIUDADES | 2022–2026 | 44 | 606 | disponible para receta futura |
| ENCUESTA PERMANENTE DE EMPLEO NACIONAL - EPEN — EPEN – DEPARTAMENTOS | 2022–2025 | 100 | 100 | disponible para receta futura |
| CENSO DE INFRAESTRUCTURA EDUCATIVA | 2013–2013 | 1 | 10 | disponible para receta futura |
| CENSO NACIONAL AGROPECUARIO - CENAGRO | 2012–2012 | 25 | 275 | disponible para receta futura |
| CENSO NACIONAL AGROPECUARIO - CENAGRO - HOJAS DE INFORMACIÓN COMPLEMENTARIA | 2012–2012 | 1 | 16 | disponible para receta futura |
| CENSO NACIONAL DE COMISARIAS | 2012–2017 | 6 | 40 | disponible para receta futura |
| CENSO NACIONAL DE MERCADOS DE ABASTOS - CENAMA | 2016–2016 | 26 | 130 | disponible para receta futura |
| CENSO NACIONAL DE POBLACIÓN PENITENCIARIA - 2016 | 2016–2016 | 1 | 5 | disponible para receta futura |
| DIRECTORIO NACIONAL DE MUNICIPALIDADES DE CENTROS POBLADOS - RENAMU | 2004–2025 | 22 | 70 | disponible para receta futura |
| ENAPROM- ENCUESTA NACIONAL DE INGRESOS Y GASTOS | 1994–1994 | 4 | 16 | disponible para receta futura |
| ENCUESTA - HABILIDADES AL TRABAJO EN EL PERÚ | 2017–2017 | 1 | 11 | disponible para receta futura |
| ENCUESTA A ESTABLECIMIENTOS DE SALUD CON FUNCIONES OBSTÉTRICAS Y NEONATALES | 2009–2015 | 20 | 268 | disponible para receta futura |
| ENCUESTA A ESTABLECIMIENTOS DE SALUD EN CONTROL DE CRECIMIENTO EN MENORES DE 36 MESES (ENCRED II-1) | 2013–2013 | 1 | 9 | disponible para receta futura |
| ENCUESTA A ESTABLECIMIENTOS DE SALUD EN CONTROL DE CRECIMIENTO EN MENORES DE 36 MESES (ENCRED II-2) | 2014–2014 | 1 | 18 | disponible para receta futura |
| ENCUESTA A ESTABLECIMIENTOS DE SALUD EN EL CONTROL DE CRECIMIENTO EN MENORES DE UN AÑO (ENCRED I-1) | 2013–2013 | 1 | 6 | disponible para receta futura |
| ENCUESTA A ESTABLECIMIENTOS DE SALUD EN EL CONTROL DE CRECIMIENTO EN MENORES DE UN AÑO (ENCRED I-2) | 2014–2014 | 1 | 9 | disponible para receta futura |
| ENCUESTA A ESTABLECIMIENTOS DE SALUD EN EL CONTROL DE CRECIMIENTO EN MENORES DE UN AÑO (ENCRED I-3) | 2015–2015 | 1 | 13 | disponible para receta futura |
| ENCUESTA DE MICRO Y PEQUEÑA EMPRESA - EMYPE | 2010–2013 | 4 | 8 | disponible para receta futura |
| ENCUESTA DE OPINIÓN SOBRE EL IMPACTO DEL COVID-19 EN LAS EMPRESAS | 2020–2020 | 1 | 1 | disponible para receta futura |
| ENCUESTA DE PREVALENCIA Y RIESGO DE TRANSMISIÓN DE TUBERCULOSIS (TBC) | 2011–2012 | 2 | 3 | disponible para receta futura |
| ENCUESTA DEMOGRÁFICA Y DE SALUD FAMILIAR - ENDES | 1996–2025 | 24 | 277 | disponible para receta futura |
| ENCUESTA DIRIGIDA A LA POBLACIÓN VENEZOLANA QUE RESIDE EN EL PAÍS - ENPOVE | 2018–2022 | 2 | 22 | disponible para receta futura |
| ENCUESTA ECONÓMICA ANUAL - EEA | 2001–2025 | 25 | 633 | disponible para receta futura |
| ENCUESTA NACIONAL A EGRESADOS UNIVERSITARIOS Y UNIVERSIDADES | 2014–2014 | 1 | 11 | disponible para receta futura |
| ENCUESTA NACIONAL A INSTITUCIONES EDUCATIVAS | 2009–2021 | 12 | 293 | disponible para receta futura |
| ENCUESTA NACIONAL AGROPECUARIA | 2014–2025 | 11 | 241 | disponible para receta futura |
| ENCUESTA NACIONAL CONTINUA - ENCO | 2006–2006 | 1 | 4 | disponible para receta futura |
| ENCUESTA NACIONAL DE EMPRESAS | 2015–2015 | 1 | 9 | disponible para receta futura |
| ENCUESTA NACIONAL DE HOGARES - MODULO MEDICIONES ANTROPOMÉTRICAS (CENAN) | 2008–2011 | 3 | 3 | disponible para receta futura |
| ENCUESTA NACIONAL DE HOGARES DIRIGIDA A LA POBLACIÓN VENEZOLANA | 2024–2024 | 1 | 23 | disponible para receta futura |
| ENCUESTA NACIONAL DE INNOVACIÓN EN LA INDUSTRIA MANUFACTURERA | 2012–2018 | 3 | 4 | disponible para receta futura |
| ENCUESTA NACIONAL DE LECTURA - ENL | 2022–2022 | 1 | 4 | disponible para receta futura |
| ENCUESTA NACIONAL DE PRESUPUESTOS FAMILIARES 2008 - 2009 (ENAPREF) | 2009–2009 | 1 | 17 | disponible para receta futura |
| ENCUESTA NACIONAL DE PRESUPUESTOS FAMILIARES 2019 - 2020 (ENAPREF) | 2020–2020 | 1 | 16 | disponible para receta futura |
| ENCUESTA NACIONAL DE PROGRAMAS PRESUPUESTALES - ENAPRES | 2010–2025 | 16 | 214 | disponible para receta futura |
| ENCUESTA NACIONAL DE SATISFACCIÓN DE USUARIOS EN SALUD – ENSUSALUD | 2014–2015 | 2 | 24 | disponible para receta futura |
| ENCUESTA NACIONAL DE USO DEL TIEMPO - ENUT | 2010–2024 | 3 | 16 | disponible para receta futura |
| ENCUESTA NACIONAL ESPECIALIZADA DE TRABAJO INFANTIL- ETI | 2015–2015 | 1 | 3 | disponible para receta futura |
| ENCUESTA NACIONAL ESPECIALIZADA SOBRE DISCAPACIDAD - ENEDIS | 2012–2012 | 1 | 10 | disponible para receta futura |
| ENCUESTA NACIONAL ESPECIALIZADA SOBRE VICTIMIZACIÓN | 2017–2017 | 1 | 22 | disponible para receta futura |
| ENCUESTA NACIONAL ESPECIALIZADA SOBRE VICTIMIZACIÓN A EMPRESAS | 2018–2018 | 1 | 3 | disponible para receta futura |
| ENCUESTA NACIONAL SOBRE RELACIONES SOCIALES - ENARES | 2013–2024 | 4 | 77 | disponible para receta futura |
| ENCUESTA PARA MEDIR LA COMPOSICIÓN NUTRICIONAL DE LOS PRINCIPALES ALIMENTOS CONSUMIDOS | 2013–2013 | 1 | 6 | disponible para receta futura |
| ENCUESTA PROVINCIAL A HOGARES RURALES | 2014–2014 | 1 | 26 | disponible para receta futura |
| ESTADÍSTICAS VITALES - NACIMIENTOS | 1999–2000 | 2 | 2 | disponible para receta futura |
| II CENSO NACIONAL UNIVERSITARIO | 2010–2010 | 1 | 6 | disponible para receta futura |
| PRIMERA ENCUESTA VIRTUAL PARA PERSONAS LGBTI EN EL PERÚ | 2017–2017 | 1 | 1 | disponible para receta futura |
| REGISTRO NACIONAL DE DENUNCIAS DE DELITOS Y FALTAS | 2011–2017 | 6 | 17 | disponible para receta futura |
| REGISTRO NACIONAL DE MUNICIPALIDADES - RENAMU | 2004–2026 | 23 | 76 | disponible para receta futura |
| V CENSO NACIONAL ECONÓMICO - VCENEC | 2022–2022 | 1 | 1 | disponible para receta futura |

## Lo que se omitió y por qué

- **INEI – sitio institucional y catálogo nacional.** `www.inei.gob.pe` no responde desde
  fuera y el catálogo nacional solo tiene microdatos; los indicadores INEI se calculan ahora
  desde MICRODATOS (sección anterior). Encuestas catalogadas sin receta (censos, registros,
  ENDES, ENAPRES, ENAHO anterior, EPE, etc.) quedan «disponibles para receta futura».
- **MEF – ejecución del gasto/presupuesto.** Los CSV anuales de *Presupuesto y ejecución de
  gasto* (varios GB, una fila por unidad ejecutora) superan el tope de descarga y los de 2024
  en adelante devuelven 404; 30 conjuntos de las categorías de presupuesto e inversión no
  tienen ficha en el catálogo nacional (404); *Estado situacional de inversiones* pesa 212 MB.
  Quedan descartados con su motivo en el estado de cada corrida. **Alternativa:** Consulta
  Amigable del MEF (no es una API) o una tabla agregada que el MEF publique en el portal.
- **MEF – servicio atendido/proyectado.** Tienen varios cortes (`FECHA_CORTE`) por mes y años
  proyectados: no cumplen la regla de tabla (se evitan dobles conteos).
- **FMI – otros conjuntos** (GDD, AFRREO, CF…): fuera de los conjuntos configurados.
- **Unidad del saldo adeudado (MEF).** El diccionario de datos del recurso devuelve 404; la
  unidad «millones de US$» se declara en la configuración (magnitud coherente con la deuda
  pública externa del Perú, ~US$ 49 mil millones a 2025).
- **Acceso al FMI.** El CDN del FMI responde 403 a agentes de usuario desconocidos
  («MacroAnalytics/2.0»). Se usa el agente veraz del cliente HTTP real
  (`python-httpx/<versión> (MacroAnalytics; …)`); no se imita a ningún navegador ni se evade
  otra protección.

## Exactitud numérica

Los valores son los que devuelve cada API, sin transformar. Transformaciones documentadas:

1. Fecha de un dato anual: «AAAA-01» (misma convención que BCRPData). El informe lo aclara.
2. MEF: suma de `VALOR_SDP` por año y mes (total nacional o por dimensión), redondeada a 2
   decimales (los valores de origen tienen 2).
3. Comparar series de distinta frecuencia: la de mayor frecuencia se agrega a la común más
   baja con el **promedio** de los periodos completos (12 meses, 4 trimestres, 3 meses; los
   años incompletos se omiten). La respuesta lo avisa en `period_note`. Solo se aplica si
   alguna serie es de otra fuente (las comparaciones del BCRP no cambian).

Pruebas: `tests/test_fuentes_datos.py` compara, valor por valor, las observaciones con las
respuestas grabadas de cada API.

## Planificador

- `QueryFrame` lleva `countries` (ISO3) y `source_pref` (BCRP, WB, IMF, MEF, INEI), detectados
  por reglas con los nombres de países de la API y la configuración (con o sin LLM).
- La recuperación del BCRP no cambia. Después, por concepto (`planning.route_concepts`):
  1. fuente pedida («según el Banco Mundial», «según el MEF») → esa fuente;
  2. otro país (salvo temas internacionales que publica el BCRP: tipos de cambio,
     cotizaciones, EMBIG, inflación/tasas de EE. UU.) → Banco Mundial o FMI;
  3. proyecciones pedidas → FMI;
  4. sin serie del BCRP (o una sin datos en 15 años) y un indicador externo que nombra el
     concepto con claridad (cobertura ≥ 0,75; ≥ 0,9 si el BCRP eligió algo) → fuente externa.
  Las lecturas de productos (cobre, oro), los términos ambiguos y la geografía departamental
  siguen en el BCRP.
- Comparaciones entre países: un indicador (el LLM de selección elige entre candidatas
  externas o, sin LLM, el ranker) expandido a una serie por país; entre países se evitan las
  unidades en moneda nacional (UMN). Dos países → `comparison`, tres o más → `overview`.
- Limpieza de conceptos cuando hay países o fuente en la pregunta (sobre todo sin LLM): se
  descartan trozos del nombre de la fuente («banco»), un trozo que es solo un país aporta ese
  país, trozos contiguos que juntos nombran un indicador se unen («PBI» + «per cápita») y
  conceptos que solo difieren en el país se unen.
- Periodo: series anuales sin periodo fijado → últimos 15 años; proyecciones → hasta el
  último año proyectado del FMI (se admite un periodo futuro solo para esas series).
- Validación: cobertura por proveedor con el rango de cada indicador; los conceptos sin serie
  dejan aviso.

### Cambio en la conducta «fuera de dominio» (OE4)

En esta rama la economía de otro país **ya no se rechaza** si el indicador está en el Banco
Mundial o el FMI («PBI de Chile», «desempleo en Francia»). Se sigue rechazando si no está
(«precio de la vivienda en España») y todo lo no económico. También entran en dominio los
indicadores de desarrollo que nombran un indicador externo con ≥ 2 palabras («esperanza de
vida»). Las pruebas `test_regresiones_lote4` y `test_temas_y_conceptos` se actualizaron;
las cifras de OE4 de la tesis corresponden a la rama principal, no a esta.

## Gráficos, informe y frontend

- Cada gráfico lleva `metadata.source` («Banco Central de Reserva del Perú; Banco Mundial
  (WDI)») y `metadata.sources` (por código); si una vista mezcla proveedores, la leyenda añade
  la institución a cada serie («… (Banco Mundial)»). Las etiquetas de series externas llevan el
  país («PIB per cápita (Chile)»).
- El informe recibe la fuente de cada serie y la instrucción de nombrar la institución al
  comparar y de decir cuándo hay proyecciones (solo si alguna serie no es del BCRP: el prompt
  de las consultas del BCRP no cambia).
- Frontend: la cabecera muestra la fuente de la respuesta, cada tarjeta de gráfico su fuente,
  y el panel de administración una pestaña «Fuentes de datos» (`FuentesDatosPanel.tsx`).

## Automatización

- **Programador** dentro del backend (`lifespan`): cada `SOURCES_CATALOG_INTERVAL_HOURS`
  (defecto 168; 0 lo desactiva), con espera inicial `SOURCES_CATALOG_STARTUP_DELAY_S`. La
  próxima corrida se calcula desde la última (o desde la fecha de la semilla).
- **Sin solapes:** candado en el proceso y candado de archivo entre procesos (API y script);
  una corrida concurrente se omite con su motivo. No bloquea: corre como tarea y sustituye el
  catálogo en memoria de una vez al terminar.
- **Incremental:** huella por indicador; el índice denso (`rag_documents`,
  `doc_type="series_ext"`, búsqueda exacta) solo embebe fichas nuevas o cambiadas y borra las
  eliminadas, con tope `SOURCES_EMBED_MAX_USD` por corrida (lo que no cabe queda para la
  siguiente). El BM25 externo se reconstruye en memoria (ms) solo si algo cambió. Si un
  proveedor falla por completo se conserva su catálogo anterior.
- **Frescura:** las respuestas de datos se guardan en caché `SOURCES_DATA_TTL_S` (6 h); al
  vencer se vuelven a pedir, así los datos nuevos aparecen sin intervención.
- **Administración:** `POST /admin/fuentes-datos/actualizar` (lanza ya; opcional
  `{"proveedores": ["WB"]}`) y `GET /admin/fuentes-datos/estado` (última corrida, conteos por
  proveedor, nuevos/cambiados/eliminados, errores y descartes con motivo, costo, historial y
  próxima corrida). Cada corrida queda en el registro de eventos (`fuentes_datos`).
- **Script:** `python -m scripts.actualizar_catalogos_fuentes [--proveedores WB IMF]
  [--semilla] [--sin-denso]` ejecuta el MISMO trabajo (comparte el candado).

Costo medido: primera indexación densa de los 981 indicadores 0,0028 USD; corridas siguientes
sin cambios, 0 USD.

## Riesgos

- La API del Banco Mundial a veces tarda (5–10 s por petición): la primera consulta de un
  indicador puede ser lenta; luego sale de la caché.
- La detección de países usa nombres y alias: un país homónimo de otra palabra puede
  confundirse (se exige palabra completa).
- La elección del indicador sin LLM es léxica: entre variantes cercanas (US$ corrientes,
  constantes, PPA) puede no ser la que el usuario esperaba; con LLM se elige entre candidatas.
- El MEF cambió su portal y muchos recursos dan 404; el descubrimiento lo registra pero la
  oferta del MEF es pequeña (deuda pública).
- MICRODATOS: el selector es HTML de formularios ASP; si el INEI cambia la maquetación, el
  catálogo falla a viva voz («el selector no devolvió opciones») y se conserva lo publicado.
  El INEI ya cambió el formato del CSV (2025: «;» y coma decimal), lo que se detecta.
- Gasto e ingreso reales cambian de base cada año (deflactores de la última edición): toda
  la serie se recalcula al llegar una edición nueva; no tienen referencia externa
  (validados internamente: identidad contable del gasto, agregación, rango).
- Departamentos, área, extrema, PEA y desempleo ENAHO son «cálculo propio, validado
  internamente»: el INEI publica los departamentos como grupos con intervalos de confianza,
  no como puntos; Lima (15) incluye Lima Metropolitana y provincias; Callao (07) va aparte.
- El catálogo completo pide ~1400 peticiones la primera vez (≈ 1 h a 2,5 s); después,
  ~70–200 por corrida.
