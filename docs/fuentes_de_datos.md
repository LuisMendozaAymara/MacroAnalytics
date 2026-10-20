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
| INEI | catálogo nacional | 0 (ver «Lo que se omitió») | `INEI:<tabla>.<columna>:PER` |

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

## Lo que se omitió y por qué

- **INEI (sin series propias).** `www.inei.gob.pe`, `m.inei.gob.pe` e `inei.gob.pe` no
  responden desde fuera (la conexión se corta antes de HTTP) y el INEI no tiene una API para
  sus cuadros. En el catálogo nacional publica 131 paquetes, todos microdatos (ENAHO, ENDES,
  EPEN, ENA, censos, registros, estadísticas vitales): calcular pobreza o empleo desde ellos
  exige el diseño muestral y los factores de expansión, y las cifras no serían las que publica
  la fuente. **Alternativas:** los indicadores de origen INEI ya están vía Banco Mundial
  (`SI.POV.NAHC` pobreza monetaria nacional, población, empleo); si el INEI publica cuadros
  en CSV en el catálogo nacional, el descubrimiento automático los incorporará; o pedir al
  INEI acceso a su servicio de series (SIRTOD) desde una red autorizada.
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
