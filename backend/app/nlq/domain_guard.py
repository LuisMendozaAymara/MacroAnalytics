"""Guardia de dominio: detecta consultas que no corresponden a estadísticas del BCRP.

El planificador siempre intentaba elegir series, incluso para «tradúceme 'buenos
días' al japonés», y devolvía gráficos sin relación. Esta guardia combina tres
señales, de mayor a menor precisión:

1. Temas explícitamente fuera de alcance (criptoactivos, consejo de inversión
   personal, asesoría bancaria personal, especulación sobre cargos, tareas de
   asistente general) → se rechaza siempre.
2. Vocabulario económico propio del BCRP (inflación, PBI, tipo de cambio, crédito,
   producción minera, turismo…) → la consulta está en dominio, SALVO que haya una
   señal de duda (economía de otro país, o un tema ajeno como deportes, literatura,
   programación o salud con alguna palabra económica incidental): entonces se
   respeta el juicio «fuera_de_dominio» del planificador LLM.
3. Sin vocabulario fuerte: decide el juicio del planificador LLM
   (``action="fuera_de_dominio"``) o, sin LLM, la ausencia de todo vocabulario
   económico; con RAG, además, la distancia de la mejor serie recuperada.

Calibración (tesis): las listas y el umbral se ajustaron SOLO con los ítems
``split="dev"`` de ``evaluation/data/golden_set.jsonl`` (ver
``evaluation/calibrar_dominio.py``); los ítems ``test`` no se consultaron. Las
señales de duda (países extranjeros y temas ajenos) se añadieron después de la
evaluación final como corrección de errores, con frases de prueba propias y sin
consultar el conjunto de test held-out (golden set v2).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from app.nlq.query_planner import normalize_text

# Umbral de distancia coseno RAG (mejor serie recuperada). Calibrado SOLO en dev
# (evaluation/calibrar_dominio.py, 2026-10-14): la mayor distancia de una consulta dev
# en dominio fue 0.653 («¿Por qué no hay datos del mes actual?») y la de la consulta
# dev fuera de dominio sin vocabulario fue 0.672; se fija justo por encima del máximo
# en dominio para no rechazar ninguna consulta dev legítima. Solo se usa cuando la
# consulta carece de vocabulario económico fuerte.
OOD_RAG_DISTANCE = 0.66

# --- 1. Temas fuera de alcance (alta precisión) --------------------------------
_OUT_OF_SCOPE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "criptoactivos",
        re.compile(
            r"\b(bitcoin|btc|ethereum|ether|cripto\w*|blockchain|nft|dogecoin|binance|"
            r"tether|usdt|altcoin\w*)\b"
        ),
    ),
    (
        "consejo de inversión personal",
        re.compile(
            r"\b(debo|deberia|me conviene|conviene|recomiendas?|recomendarias?|aconsejas?)\b"
            r".{0,40}\b(invertir|comprar|vender|apostar)\b"
            r"|\bque (acciones|fondos|empresas|criptos?) (debo |me conviene |puedo )?"
            r"(comprar|invertir)\b"
            r"|\ben que (acciones|fondos|empresas) (debo |me conviene )?invertir\b"
        ),
    ),
    (
        "asesoría financiera personal",
        re.compile(
            # Elegir producto o entidad para uno mismo: «¿qué banco me conviene?».
            r"\b(que|cual|cuales) (banco|bancos|caja|cajas|financiera|financieras|tarjeta|"
            r"tarjetas|cuenta|cuentas|prestamo|prestamos|credito|creditos|seguro|seguros|"
            r"afp)\b.{0,30}\b(me conviene|me convienen|me recomiendas|recomiendas|"
            r"me aconsejas|es (el |la )?mejor|son (los |las )?mejores|me da|me dan|"
            r"me cobra|me cobran|paga mas|pagan mas)\b"
            # Trámites personales: «¿cómo saco una tarjeta de crédito?».
            r"|\bcomo (abro|abrir|saco|sacar|pido|pedir|solicito|solicitar|obtengo|"
            r"obtener|consigo|conseguir|tramito|tramitar|refinancio|refinanciar|cancelo|"
            r"cancelar|bloqueo|bloquear) (un |una |mi |mis )?(cuenta|tarjeta|prestamo|"
            r"credito|hipoteca)\w*"
            # Pedir consejo sobre un producto bancario propio.
            r"|\b(me conviene|me recomiendas|me aconsejas|deberia (sacar|pedir|tomar|"
            r"abrir|cancelar|refinanciar)|debo (sacar|pedir|tomar|abrir|cancelar|"
            r"refinanciar))\b.{0,40}\b(prestamo|credito|tarjeta|hipoteca|cuenta|"
            r"deposito a plazo|cts|afp)\w*"
        ),
    ),
    (
        "especulación sobre cargos o personas",
        re.compile(
            r"\b(proximo|proxima|futuro|futura|siguiente) (presidente|presidenta|ministro|"
            r"ministra|gerente|director|directora|jefe|jefa)\b"
            r"|\bquien (sera|seria|es|reemplazara|sucedera a) (el |la )?(proximo |proxima "
            r"|nuevo |nueva )?(presidente|presidenta|ministro|ministra|gerente|director|"
            r"directora)\b"
            r"|\b(por quien|a quien) (votar|voto|votaria)\b"
        ),
    ),
    (
        "tarea ajena a la economía",
        re.compile(
            r"\b(traduc\w*|poema|chiste|receta|horoscopo|cancion|"
            r"escribe(me)? un (cuento|ensayo|poema))\b"
        ),
    ),
)

# --- 1b. Temas ajenos que pueden traer una palabra económica incidental -----------
# («¿cuánto gana un futbolista?», «libro de economía para leer»). Sin vocabulario
# económico fuerte se rechazan como los anteriores; con él, solo se respeta el juicio
# «fuera_de_dominio» del LLM (no se fuerza un plan con series peruanas).
_UNRELATED_TOPIC_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "deportes",
        re.compile(
            r"\b(futbol\w*|goles?|goleador\w*|campeonato\w*|champions|olimpiad\w*|"
            r"olimpic\w*|tenis\w*|basquet\w*|baloncesto|voley\w*|voleibol|ciclismo|"
            r"atletismo|boxeo|formula 1|deportes?|deportiv\w*|deportista\w*|"
            r"copa (america|libertadores|sudamericana|del mundo)|"
            r"mundial de (futbol|voley|atletismo|clubes)|seleccion (peruana|nacional) de)\b"
        ),
    ),
    (
        "literatura y entretenimiento",
        re.compile(
            r"\b(novela\w*|poesia\w*|poeta\w*|escritor\w*|escritora\w*|literatura|"
            r"literari\w*|libros?|quien escribio|pelicula\w*|cine|actor|actriz|"
            r"cantante\w*|musica\w*|album\w*|videojuego\w*|netflix|telenovela\w*|"
            r"anime|comic\w*)\b"
        ),
    ),
    (
        "programación",
        re.compile(
            r"\b(python|javascript|typescript|java|html|css|sql|php|kotlin|golang|"
            r"programar|programacion (en|de) (python|java|c)|compilar|compilador|"
            r"depurar|debuggear|algoritmo\w*|github|stack overflow|regex|"
            r"expresion regular|funcion recursiva|codigo fuente)\b"
        ),
    ),
    (
        "salud y medicina",
        re.compile(
            r"\b(sintoma\w*|enfermedad\w*|medicament\w*|medicina|medic[oa]s?|"
            r"diagnostic\w*|vacuna\w*|gripe|resfrio|diabetes|cancer|pastilla\w*|"
            r"antibiotico\w*|dolor de|me duele|presion arterial|bajar de peso|"
            r"dieta\w*|nutricion\w*|embarazo)\b"
        ),
    ),
)

# --- 1c. Economía de otro país -----------------------------------------------------
# «PBI de Argentina», «inflación en España»: hay vocabulario fuerte, pero el BCRP no
# publica esos indicadores. Se detecta el país o gentilicio y se excluyen los temas
# internacionales que el BCRP SÍ publica (ver catálogo): EMBIG/spreads por país,
# tipos de cambio de otras monedas, cotizaciones de commodities, comercio del Perú
# con sus socios, inflación de socios comerciales e indicadores de EE. UU. y de
# mercados desarrollados (bonos, tasas, bolsas).
_USA = "estados unidos"
_DEVELOPED_MARKETS = frozenset({_USA, "alemania", "reino unido", "japon"})
_FOREIGN_PLACES: tuple[tuple[str, str], ...] = (
    # (patrón, país canónico)
    (r"argentin[ao]s?", "argentina"),
    (r"bolivia|bolivian[ao]s?", "bolivia"),
    (r"brasil|brasilen[ao]s?", "brasil"),
    (r"chile|chilen[ao]s?", "chile"),
    (r"colombia|colombian[ao]s?", "colombia"),
    (r"ecuador|ecuatorian[ao]s?", "ecuador"),
    (r"venezuela|venezolan[ao]s?", "venezuela"),
    (r"uruguay|uruguay[ao]s?", "uruguay"),
    (r"paraguay|paraguay[ao]s?", "paraguay"),
    (r"mexico|mexican[ao]s?", "mexico"),
    (r"cuba|cuban[ao]s?", "cuba"),
    (r"panama|panamen[ao]s?", "panama"),
    (r"costa rica|guatemala|honduras|nicaragua|el salvador|republica dominicana|"
     r"puerto rico|haiti", "centroamerica y caribe"),
    # Sin «usa»: en minúsculas es el verbo («¿qué índice se usa…?»).
    (r"estados unidos|eeuu|ee\.? ?uu\.?|eua|estadounidenses?|norteamerican[ao]s?",
     _USA),
    (r"canada|canadienses?", "canada"),
    (r"espana", "espana"),
    (r"francia", "francia"),
    (r"alemania|alemanas?", "alemania"),
    (r"italia|italian[ao]s?", "italia"),
    (r"portugal", "portugal"),
    (r"reino unido|inglaterra|britanic[ao]s?", "reino unido"),
    (r"grecia|suiza|suecia|noruega|holanda|paises bajos|belgica|irlanda|polonia|"
     r"austria|dinamarca|finlandia", "europa"),
    (r"rusia|rus[ao]s|ucrania", "rusia y ucrania"),
    (r"europa|europe[ao]s?|union europea|zona euro", "europa"),
    (r"china|chin[ao]s", "china"),
    (r"japon|japones[ae]s?", "japon"),
    (r"india|corea( del sur)?|coreanos?|taiwan|indonesia|vietnam|tailandia|filipinas|"
     r"singapur|malasia", "asia"),
    (r"turquia|israel|iran|irak|arabia saudita|emiratos arabes|qatar|egipto|"
     r"medio oriente", "medio oriente"),
    (r"sudafrica|nigeria|marruecos|kenia|africa|african[ao]s?", "africa"),
    (r"australia|nueva zelanda", "oceania"),
    (r"latinoamerica|america latina|sudamerica|asia|asiatic[ao]s?", "otra región"),
)
_FOREIGN_RE: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"\b({pat})\b"), country) for pat, country in _FOREIGN_PLACES
)
# La consulta es (también) sobre el Perú: «exportaciones del Perú a China».
_PERU_RE = re.compile(r"\b(peru|peruan[ao]s?|bcrp|banco central de reserva|lima)\b")
# Temas internacionales que el BCRP publica para cualquier país o región.
_BCRP_FOREIGN_TOPICS_RE = re.compile(
    r"\b(embig?|spreads?|riesgo pais|diferencial de rendimientos?|"
    # «zona euro» es una región (su inflación no se publica), no la moneda.
    r"tipos? de cambio|divisas?|monedas?|(?<!zona )euros?|yen|yenes|yuan|libra esterlina|"
    r"real brasileno|peso (argentino|chileno|mexicano|colombiano)|franco suizo|"
    r"dolar canadiense|cotizac\w*|lme|wti|brent|commodit\w*|materias primas|"
    r"precios? internacional\w*|export\w*|import\w*|comercio (exterior|con)|"
    r"intercambio comercial|balanza comercial|socios? comerciales?|"
    r"tratado de libre comercio|tlc|aranceles?|inflacion (externa|multilateral)|"
    r"libor|reserva federal|fed|fondos federales)\b"
)
# Commodities: el precio internacional sí se publica (no la producción de otro país).
# Los productos salen del catálogo (grupos de cotizaciones), no de una lista.
@lru_cache(maxsize=1)
def _commodity_price_re() -> re.Pattern[str]:
    try:
        from app.catalog.series_ranker import norm, quote_products

        names = {norm(label) for label in quote_products().values()} | set(quote_products())
    except Exception:
        names = set()
    names = {n for n in names if len(n) >= 3}
    if not names:
        return re.compile(r"(?!x)x")  # nada que exceptuar
    alt = "|".join(sorted((re.escape(n) for n in names), key=len, reverse=True))
    # «precio», «cotización» o un verbo de costo («¿cuánto cuesta la tonelada de maíz…?»).
    price = r"(?:precios?|cuesta|cuestan|costo|costaba|vale|valen)"
    return re.compile(
        rf"\b{price}\b.{{0,30}}\b({alt})\b|\b({alt})\b.{{0,30}}\b{price}\b"
        rf"|\bcotizac\w*\b.{{0,30}}\b({alt})\b"
    )


# EE. UU.: PBI, inflación, desempleo, tasas y bonos del Tesoro, bolsas.
_USA_PUBLISHED_RE = re.compile(
    r"\b(pbi|pib|producto bruto|inflac\w*|ipc|desemple\w*|tasas?|bonos?|tesoro|"
    r"rendimiento\w*|bolsas?|dow jones|s&p|nasdaq|vix)\b"
)
# Alemania, Reino Unido, Japón: bonos soberanos a 10 años y bolsas.
_MARKETS_PUBLISHED_RE = re.compile(
    r"\b(bonos?|rendimiento\w*|bolsas?|bursatil\w*|dax|ftse|nikkei)\b"
)

# --- 2. Vocabulario económico ---------------------------------------------------
# Fuerte: indicadores/temas que el BCRP publica. Se comparan por prefijo de palabra
# (p. ej. «export» cubre exportación/exportaciones) o como frase completa.
_STRONG_STEMS: tuple[str, ...] = (
    "inflac", "ipc", "pbi", "pib", "deflac", "dolar", "soles", "tasa", "interes",
    "credit", "deposit", "reserva", "export", "import", "balanza", "deuda", "fiscal",
    "recaud", "impuest", "tribut", "sunat", "emple", "desemple", "desocup", "salari",
    "remunerac", "sueldo", "miner", "cobre", "zinc", "plata", "plomo", "estano",
    "molibdeno", "hierro", "petrol", "pesca", "pesquer", "anchoveta", "agric",
    "agropecuar", "agro", "construcc", "cemento", "manufactur", "electric", "energ", "turis",
    "hospedaj", "arribo", "bcrp", "encaje", "liquidez", "emision", "circulante",
    "embi", "bono", "canon", "regalia", "afp", "pension", "morosidad", "econom",
    "macroecon", "crecimiento", "consumo", "devaluac", "deprecia", "monetari",
    "bancari", "financier", "cotizac", "commodit", "remesa", "arancel", "presupuest",
    "pobreza", "precios", "produccion", "comercio", "expectativa",
    "recesion", "cambiari",
    # Temas generales que antes aportaba la lista de temas del vocabulario (eliminada):
    # «finanzas públicas», «mercado laboral», «sectores productivos», «divisas».
    "finanz", "laboral", "productiv", "divisa", "inmobiliari", "bursatil",
    # Metodología estadística de las series del BCRP (con_05 se rechazaba).
    "desestacional",
    # Costo de vida dicho coloquialmente («¿todo está más caro?») — t2_amb_10 (dev).
    "encarec", "abarat",
    # Crédito dicho como préstamos o colocaciones — t2_reg_14 (dev) se rechazaba.
    "prestamo", "colocac",
)
# «euro» (tipo de cambio euro/sol) y «bvl» — t2_amb_09 y t2_amb_08 (dev) se rechazaban.
_STRONG_WORDS: frozenset[str] = frozenset({"oro", "gas", "pbi", "ipc", "tc", "rin", "euro",
                                           "euros", "bvl"})
_STRONG_PHRASES: tuple[str, ...] = (
    "la bolsa", "bolsa de valores", "bolsa de lima", "moneda nacional", "moneda extranjera",
    "mas caro", "mas cara", "mas caros", "mas caras",
    "tipo de cambio", "banco central", "producto bruto", "costo de vida",
    "canasta basica", "terminos de intercambio", "riesgo pais", "cuenta corriente",
    "balanza de pagos", "politica monetaria", "sistema financiero", "materias primas",
    "gasto publico", "inversion publica", "inversion privada", "demanda interna",
)
# Débil: palabras económicas genéricas que también aparecen fuera de dominio
# («precio de Bitcoin», «invertir mis ahorros»). No bastan para aceptar si el LLM
# juzga la consulta fuera de dominio.
_WEAK_STEMS: tuple[str, ...] = (
    "precio", "invers", "invert", "ahorr", "banco", "mercado", "cambio", "costo",
    "gasto", "ingreso", "valor", "indice", "variac", "evoluc", "dinero",
    # Preguntas sobre los propios datos de la plataforma («¿por qué no hay datos…?»).
    "dato", "estadistic", "indicador", "cifra", "serie",
)
# Palabras comunes que comparten prefijo con el vocabulario pero no son económicas.
_FALSE_FRIENDS: frozenset[str] = frozenset({
    "importa", "importan", "importante", "importantes", "importancia",
    "interesa", "interesan", "interesante", "interesantes",
    "experto", "expertos", "experta", "tension",
    # A una edición de «precios»: «datos previos» no es una consulta de precios.
    "previo", "previos", "previa", "previas",
    # A una edición de «dolar»: «dolor de cabeza» no es una consulta cambiaria.
    "dolor", "dolores",
    # A una edición de «minera»: «¿de qué manera…?» es una construcción del idioma.
    "manera", "maneras",
})

_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class DomainAssessment:
    """Resultado de la guardia (antes de consultar al LLM)."""
    out_of_scope_topic: str | None  # tema explícito fuera de alcance
    strong_vocab: bool
    weak_vocab: bool
    # Tema ajeno con posible palabra económica incidental (deportes, literatura…).
    unrelated_topic: str | None = None
    # País o región extranjera de la que el BCRP no publica ese indicador.
    foreign_subject: str | None = None

    @property
    def any_vocab(self) -> bool:
        return self.strong_vocab or self.weak_vocab

    @property
    def doubt_reason(self) -> str | None:
        """Motivo para respetar el «fuera_de_dominio» del LLM pese al vocabulario fuerte."""
        if self.foreign_subject:
            return "economía de otro país"
        return self.unrelated_topic


def _osa_distance(a: str, b: str) -> int:
    """Distancia de edición con transposiciones adyacentes (Damerau restringida).

    «desempelo» → «desemple…» es UNA transposición; con Levenshtein simple eran dos y la
    consulta se rechazaba como fuera de dominio.
    """
    la, lb = len(a), len(b)
    prev2: list[int] = []
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[lb]


# Tolerancia a typos (calibrada con el golden set v1, todo desarrollo): raíces de ≥ 5
# letras admiten 1 edición y las de ≥ 8 letras, 2; la primera letra debe coincidir
# (los typos rara vez la cambian y así no entran palabras ajenas como «previos»).
_TYPO_MIN_STEM = 5
_TYPO_LONG_STEM = 8


def _typo_match(token: str, stem: str) -> bool:
    n = len(stem)
    # El token debe ser al menos tan largo como la raíz: «precio» no es un typo de la
    # raíz fuerte «precios» (es la palabra débil, deliberadamente separada).
    if n < _TYPO_MIN_STEM or len(token) < n or token[0] != stem[0]:
        return False
    max_edits = 2 if n >= _TYPO_LONG_STEM else 1
    # Se compara el prefijo del token con la raíz, admitiendo que el typo agregue o
    # quite una letra («esportaciones», «desempelo», «reserbas»).
    return any(
        _osa_distance(token[:size], stem) <= max_edits
        for size in (n - 1, n, n + 1)
        if size <= len(token)
    )


def _token_matches(token: str, stems: tuple[str, ...]) -> bool:
    if token in _FALSE_FRIENDS:
        return False
    for stem in stems:
        if token.startswith(stem) or _typo_match(token, stem):
            return True
    return False


def _first_match(q: str, patterns: tuple[tuple[str, re.Pattern[str]], ...]) -> str | None:
    for label, pattern in patterns:
        if pattern.search(q):
            return label
    return None


def foreign_subject(q: str) -> str | None:
    """País o región extranjera sobre la que trata la consulta (texto normalizado).

    Devuelve ``None`` si no se nombra ninguno, si la consulta también trata del Perú
    o si pide un indicador internacional que el BCRP publica.
    """
    places = {country for pattern, country in _FOREIGN_RE if pattern.search(q)}
    if not places or _PERU_RE.search(q):
        return None
    if _BCRP_FOREIGN_TOPICS_RE.search(q) or _commodity_price_re().search(q):
        return None
    if places == {_USA} and _USA_PUBLISHED_RE.search(q):
        return None
    if places <= _DEVELOPED_MARKETS and _MARKETS_PUBLISHED_RE.search(q):
        return None
    if _external_answerable(q):
        # Rama de fuentes múltiples: el indicador está en el Banco Mundial o el FMI para ese
        # país (comparaciones internacionales). Cambia la conducta «fuera de dominio» de
        # OE4 en esta rama: ver docs/fuentes_de_datos.md.
        return None
    return sorted(places)[0]


def bcrp_publishes_foreign_topic(query: str) -> bool:
    """La pregunta nombra otro país pero pide un tema internacional que el BCRP publica
    (tipos de cambio, cotizaciones, EMBIG, comercio con socios, inflación/tasas de EE. UU.):
    el planificador la sigue respondiendo con el BCRP, no con el Banco Mundial ni el FMI."""
    q = normalize_text(query or "")
    places = {country for pattern, country in _FOREIGN_RE if pattern.search(q)}
    if not places:
        return False
    if _BCRP_FOREIGN_TOPICS_RE.search(q) or _commodity_price_re().search(q):
        return True
    if places == {_USA} and _USA_PUBLISHED_RE.search(q):
        return True
    return places <= _DEVELOPED_MARKETS and bool(_MARKETS_PUBLISHED_RE.search(q))


def _external_answerable(q: str) -> bool:
    try:
        from app.sources.planning import external_answerable

        return external_answerable(q)
    except Exception:
        return False


_LABEL_STOPWORDS = frozenset({"de", "del", "la", "las", "el", "los", "y", "e", "a", "en", "por"})


@lru_cache(maxsize=1)
def _catalog_theme_phrases() -> tuple[re.Pattern[str], ...]:
    """Frases de tema derivadas de los datos (no de listas en el código): etiquetas de
    «Categoría de serie» del catálogo con ≥ 2 palabras de contenido («Sistema
    financiero», «Resultado económico», «Mercado de capitales», «Mercado inmobiliario»).
    Los temas generales («mercado laboral», «finanzas públicas») ya no se listan: con LLM
    los interpreta la etapa de comprensión; sin LLM bastan las palabras débiles.
    """
    phrases: set[str] = set()
    try:
        from app.catalog.metadata_catalog import get_catalog

        for row in get_catalog().list_categories():
            label = normalize_text(str(row.get("label") or row.get("category_label") or ""))
            words = [w for w in _TOKEN_RE.findall(label) if w not in _LABEL_STOPWORDS]
            if len(words) >= 2 and not any(w.isdigit() for w in words):
                phrases.add(" ".join(_TOKEN_RE.findall(label)))
    except Exception:
        pass
    return tuple(
        re.compile(rf"\b{re.escape(p)}\b") for p in sorted(phrases, key=len, reverse=True)
    )


# Palabras de etiqueta demasiado genéricas para que un par de ellas nombre un tema.
_LABEL_GENERIC = frozenset({
    "total", "totales", "otros", "otras", "indice", "variacion", "porcentual", "millones",
    "miles", "soles", "dolares", "promedio", "periodo", "nacional", "segun", "valores",
    "anual", "mensual", "trimestral", "nominal", "real", "precios", "general",
})


@lru_cache(maxsize=1)
def _catalog_label_pairs() -> frozenset[tuple[str, str]]:
    """Pares de palabras contiguas (sin vacías) de las etiquetas de categoría y del tema de
    los grupos (antes de « - » o «(»): «fondos mutuos», «sistemas pagos». Derivado del
    catálogo: un par así nombra un tema que el BCRP publica."""
    pairs: set[tuple[str, str]] = set()
    try:
        from app.catalog.metadata_catalog import get_catalog

        labels: set[str] = set()
        for meta in get_catalog().iter_series():
            labels.add(meta.category_label or "")
            labels.add(re.split(r" - |\(|:", meta.group or "", maxsplit=1)[0])
        for label in labels:
            words = [w for w in _TOKEN_RE.findall(normalize_text(label)) if w not in _LABEL_STOPWORDS]
            for a, b in zip(words, words[1:]):
                if (len(a) >= 4 and len(b) >= 4 and not (a.isdigit() or b.isdigit())
                        and a not in _LABEL_GENERIC and b not in _LABEL_GENERIC):
                    pairs.add((a, b))
    except Exception:
        pass
    return frozenset(pairs)


def _names_catalog_label_pair(query: str) -> bool:
    """El foco de la pregunta (sin el relleno del idioma: «¿cómo les va a…?», «en el
    Perú») está formado SOLO por pares de palabras de etiquetas del catálogo: «¿cómo les
    va a los fondos mutuos?» sí; «horario del banco de la nación» no («horario» sobra)."""
    try:
        from app.nlq.frame import general_focus

        focus = general_focus(query)
    except Exception:
        return False
    words = [w for w in _TOKEN_RE.findall(normalize_text(focus)) if w not in _LABEL_STOPWORDS]
    if len(words) < 2:
        return False
    pairs = _catalog_label_pairs()
    covered: set[int] = set()
    for i, (a, b) in enumerate(zip(words, words[1:])):
        if (a, b) in pairs:
            covered.update((i, i + 1))
    return len(covered) == len(words)


_ACRONYM_RE = re.compile(r"\b[A-ZÁÉÍÓÚÑ]{3,7}\b")


def _catalog_acronym(query: str) -> bool:
    """Sigla escrita en mayúsculas que el catálogo usa en sus nombres («TAMN»,
    «EMBIG», «TIPMN»): nombra un indicador del BCRP aunque no esté en las listas."""
    acronyms = _ACRONYM_RE.findall(query or "")
    if not acronyms:
        return False
    try:
        from app.catalog.series_ranker import get_index, stem
    except Exception:
        return False
    postings = get_index().postings
    return any(stem(normalize_text(a)) in postings for a in acronyms)


# Una serie del catálogo «se llama» como la consulta: su nombre contiene ≥ 2 de los
# conceptos pedidos y cubre al menos la mitad de la consulta («Transferencias hechas con
# Yape» → «Transferencias intrabancarias - Yape»; «puestos de trabajo formales»). Señal
# derivada del catálogo para temas que las listas de vocabulario no nombran (sistema de
# pagos, empleo formal…); con frases propias, «horario del banco de la nación» (0,46) o
# «pastel de chocolate» (1 concepto) no llegan.
CATALOG_MATCH_COVERAGE = 0.5
CATALOG_MATCH_NAME_HITS = 2


@lru_cache(maxsize=2048)
def catalog_names_query(query: str) -> bool:
    try:
        from app.catalog import series_ranker as sr

        top = sr.rank(query, limit=1)
    except Exception:
        return False
    if not top:
        return False
    r = top[0]
    return r.coverage >= CATALOG_MATCH_COVERAGE and r.name_hits >= CATALOG_MATCH_NAME_HITS


def has_strong_words(query: str) -> bool:
    """Vocabulario económico fuerte de las listas (sin consultar catálogos)."""
    q = normalize_text(query or "")
    tokens = _TOKEN_RE.findall(q)
    return (any(p in q for p in _STRONG_PHRASES) or any(t in _STRONG_WORDS for t in tokens)
            or any(_token_matches(t, _STRONG_STEMS) for t in tokens if len(t) >= 3))


@lru_cache(maxsize=2048)
def external_names_query(query: str) -> bool:
    """Un indicador del Banco Mundial, el FMI o el MEF se llama como la consulta
    («esperanza de vida», «tasa de pobreza»): tema de desarrollo económico en dominio."""
    try:
        from app.sources.catalog import get_external_catalog
        from app.sources.planning import EXT_STRONG_COVERAGE, strip_places

        cat = get_external_catalog()
        text = strip_places(query)
        hits = cat.search(text, k=1)
        # Como ``catalog_names_query``: ≥ 2 palabras del nombre («esperanza de vida»); una
        # sola palabra casual («capital» de Australia) no basta.
        return (bool(hits) and hits[0].coverage >= EXT_STRONG_COVERAGE
                and cat.name_hits(text, hits[0].key) >= CATALOG_MATCH_NAME_HITS)
    except Exception:
        return False


def _only_departments(query: str) -> bool:
    """La consulta solo nombra departamentos del Perú («Piura», «Cusco y Puno»): el BCRP
    publica indicadores departamentales, así que se responde o se pregunta cuál, no se
    rechaza. Con cualquier otra palabra («¿lloverá en Cusco?») decide el resto de señales."""
    from app.nlq.clarification_policy import content_words
    from app.nlq.geography import detect_departments

    depts = detect_departments(query)
    if not depts:
        return False
    rest = [w for w in content_words(query) if w not in {"y", "e"}]
    dept_tokens = {t for d in depts for t in normalize_text(d).split()}
    return bool(rest) and all(w in dept_tokens or w in {"region", "departamento"} for w in rest)


def assess_domain(query: str) -> DomainAssessment:
    q = normalize_text(query or "")
    topic = _first_match(q, _OUT_OF_SCOPE_PATTERNS)
    tokens = _TOKEN_RE.findall(q)
    q_words = " ".join(tokens)
    strong = (
        any(p in q for p in _STRONG_PHRASES)
        or any(t in _STRONG_WORDS for t in tokens)
        or any(_token_matches(t, _STRONG_STEMS) for t in tokens if len(t) >= 3)
        or any(p.search(q_words) for p in _catalog_theme_phrases())
        or _catalog_acronym(query or "")
        # Precio de un producto con cotización en el catálogo («maíz», «trigo»…).
        or bool(_commodity_price_re().search(q))
    )
    if not strong and not topic:
        strong = (catalog_names_query(query or "") or _names_catalog_label_pair(query or "")
                  or external_names_query(query or "") or _only_departments(query or ""))
    weak = any(_token_matches(t, _WEAK_STEMS) for t in tokens if len(t) >= 4)
    return DomainAssessment(
        out_of_scope_topic=topic,
        strong_vocab=strong,
        weak_vocab=weak,
        unrelated_topic=_first_match(q, _UNRELATED_TOPIC_PATTERNS),
        foreign_subject=foreign_subject(q),
    )


@dataclass
class OutOfDomain:
    """La consulta no corresponde a estadísticas del BCRP: se rechaza con amabilidad."""
    original_query: str
    message: str
    reason: str
    suggestions: list[str]
    used_llm: bool = False
    # Tokens del planificador LLM que emitió el juicio (para la traza de costos).
    openai_tokens: dict[str, int] | None = None


_SUGGESTIONS = [
    "Inflación en Lima en los últimos 12 meses",
    "Evolución del tipo de cambio en 2024",
    "Producción de cobre por departamento",
]


def out_of_domain(query: str, reason: str, *, used_llm: bool = False) -> OutOfDomain:
    topic_txt = {
        "criptoactivos": "El BCRP no publica estadísticas de criptoactivos como Bitcoin. ",
        "consejo de inversión personal": "No puedo dar recomendaciones de inversión personal. ",
        "asesoría financiera personal": (
            "No puedo asesorarte sobre productos o entidades financieras para tu caso "
            "personal. "
        ),
        "economía de otro país": (
            "Ese indicador no está para ese país en los catálogos del BCRP, el Banco Mundial "
            "ni el FMI. "
        ),
    }.get(reason, "")
    message = (
        f"{topic_txt}Tu consulta está fuera del alcance de MacroAnalytics: respondo consultas "
        "sobre indicadores económicos del Perú (BCRP, MEF) y comparaciones internacionales "
        "con datos del Banco Mundial y del FMI. "
        "Prueba, por ejemplo, con inflación, tipo de cambio, PBI o producción minera."
    )
    return OutOfDomain(
        original_query=query,
        message=message,
        reason=reason,
        suggestions=list(_SUGGESTIONS),
        used_llm=used_llm,
    )


def pre_planning_refusal(query: str, *, llm_available: bool) -> OutOfDomain | None:
    """Rechazo previo a planificar (sin coste de LLM).

    - Tema explícito fuera de alcance → rechazo.
    - Tema ajeno (deportes, literatura, programación, salud) sin vocabulario
      económico fuerte → rechazo.
    - Sin LLM: economía de otro país, o ningún vocabulario económico → rechazo (no
      hay quien desambigüe).
    Con LLM, sin vocabulario fuerte o con una señal de duda, decide el planificador.
    """
    a = assess_domain(query)
    if a.out_of_scope_topic:
        return out_of_domain(query, a.out_of_scope_topic)
    if a.unrelated_topic and not a.strong_vocab:
        return out_of_domain(query, a.unrelated_topic)
    if not llm_available and a.foreign_subject:
        return out_of_domain(query, "economía de otro país")
    if not llm_available and not a.any_vocab:
        return out_of_domain(query, "sin vocabulario económico")
    return None


def best_rag_distance(candidates: list[dict]) -> float | None:
    dists = [float(c["rag_distance"]) for c in candidates if c.get("rag_distance") is not None]
    return min(dists) if dists else None


def post_planning_refusal(
    query: str,
    *,
    planner_says_ood: bool,
    rag_distance: float | None,
) -> OutOfDomain | None:
    """Rechazo tras el planificador LLM.

    Con vocabulario económico fuerte solo se acepta la negativa del LLM si hay una
    señal de duda (otro país o tema ajeno); si la consulta es claramente peruana, el
    llamador la sustituye por un plan determinista.
    """
    a = assess_domain(query)
    if planner_says_ood and a.doubt_reason:
        return out_of_domain(query, a.doubt_reason, used_llm=True)
    if a.strong_vocab:
        return None
    far = rag_distance is None or rag_distance > OOD_RAG_DISTANCE
    # Con vocabulario débil («datos», «precio»…) la negativa del LLM necesita además
    # que ninguna serie del catálogo esté cerca (evita rechazar preguntas legítimas).
    if planner_says_ood and (not a.weak_vocab or far):
        return out_of_domain(query, "juicio del planificador", used_llm=True)
    if not a.weak_vocab and far:
        return out_of_domain(query, "sin vocabulario económico ni series cercanas", used_llm=True)
    return None
