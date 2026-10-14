"""Guardia de dominio: detecta consultas que no corresponden a estadísticas del BCRP.

El planificador siempre intentaba elegir series, incluso para «tradúceme 'buenos
días' al japonés», y devolvía gráficos sin relación. Esta guardia combina tres
señales, de mayor a menor precisión:

1. Temas explícitamente fuera de alcance (criptoactivos, consejo de inversión
   personal, tareas de asistente general) → se rechaza siempre.
2. Vocabulario económico propio del BCRP (inflación, PBI, tipo de cambio, crédito,
   producción minera, turismo…) → la consulta está en dominio.
3. Sin vocabulario fuerte: decide el juicio del planificador LLM
   (``action="fuera_de_dominio"``) o, sin LLM, la ausencia de todo vocabulario
   económico; con RAG, además, la distancia de la mejor serie recuperada.

Calibración (tesis): las listas y el umbral se ajustaron SOLO con los ítems
``split="dev"`` de ``evaluation/data/golden_set.jsonl`` (ver
``evaluation/calibrar_dominio.py``); los ítems ``test`` no se consultaron.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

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
        "tarea ajena a la economía",
        re.compile(
            r"\b(traduc\w*|poema|chiste|receta|horoscopo|cancion|"
            r"escribe(me)? un (cuento|ensayo|poema))\b"
        ),
    ),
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
    "agropecuar", "construcc", "cemento", "manufactur", "electric", "energia", "turis",
    "hospedaj", "arribo", "bcrp", "encaje", "liquidez", "emision", "circulante",
    "embi", "bono", "canon", "regalia", "afp", "pension", "morosidad", "econom",
    "macroecon", "crecimiento", "consumo", "devaluac", "deprecia", "monetari",
    "bancari", "financier", "cotizac", "commodit", "remesa", "arancel", "presupuest",
    "pobreza", "precios", "produccion", "comercio", "expectativa",
    "recesion", "cambiari",
    # Metodología estadística de las series del BCRP (con_05 se rechazaba).
    "desestacional",
)
_STRONG_WORDS: frozenset[str] = frozenset({"oro", "gas", "pbi", "ipc", "tc", "rin"})
_STRONG_PHRASES: tuple[str, ...] = (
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
})

_TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class DomainAssessment:
    """Resultado de la guardia (antes de consultar al LLM)."""
    out_of_scope_topic: str | None  # tema explícito fuera de alcance
    strong_vocab: bool
    weak_vocab: bool

    @property
    def any_vocab(self) -> bool:
        return self.strong_vocab or self.weak_vocab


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


def assess_domain(query: str) -> DomainAssessment:
    q = normalize_text(query or "")
    topic = None
    for label, pattern in _OUT_OF_SCOPE_PATTERNS:
        if pattern.search(q):
            topic = label
            break
    tokens = _TOKEN_RE.findall(q)
    strong = (
        any(p in q for p in _STRONG_PHRASES)
        or any(t in _STRONG_WORDS for t in tokens)
        or any(_token_matches(t, _STRONG_STEMS) for t in tokens if len(t) >= 3)
    )
    weak = any(_token_matches(t, _WEAK_STEMS) for t in tokens if len(t) >= 4)
    return DomainAssessment(out_of_scope_topic=topic, strong_vocab=strong, weak_vocab=weak)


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
    }.get(reason, "")
    message = (
        f"{topic_txt}Tu consulta está fuera del alcance de MacroAnalytics: solo respondo "
        "consultas sobre indicadores económicos del Perú publicados por el BCRP. "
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
    - Sin LLM y sin ningún vocabulario económico → rechazo (no hay quien desambigüe).
    Con LLM y sin vocabulario fuerte se deja decidir al planificador.
    """
    a = assess_domain(query)
    if a.out_of_scope_topic:
        return out_of_domain(query, a.out_of_scope_topic)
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
    """Rechazo tras el planificador LLM, solo si no hay vocabulario económico fuerte."""
    a = assess_domain(query)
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
