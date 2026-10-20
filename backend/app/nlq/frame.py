"""Etapa 1 — Comprensión de la consulta: ``QueryFrame`` tipado.

El marco describe QUÉ pide el usuario sin elegir series (los códigos los decide la etapa
de selección, siempre entre candidatas recuperadas del catálogo):

- conceptos: mención libre de cada indicador o tema + calificadores (moneda,
  departamentos, desglose regional, frecuencia, tipo de valor, componente, lectura de un
  producto: cotización o producción);
- relación pedida entre conceptos (comparar, correlacionar, rezago);
- tipo de análisis sugerido, periodo (fechas o expresión que depende de una entidad) y
  audiencia.

Dos constructores producen el MISMO tipo:

- ``build_llm_frame``: una llamada a gpt-4o-mini con salida estructurada estricta (JSON
  Schema), la fecha de hoy inyectada, sin códigos de series ni listas de entidades en el
  prompt;
- ``build_rule_frame``: los extractores por reglas (idioma + metadatos del catálogo) para
  el modo sin LLM.
"""
from __future__ import annotations

import copy
import json
import os
import re
import time
import unicodedata
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Optional

from app.nlq import temporal

ANALYSIS_TYPES = ("evolution", "variation", "comparison", "point", "overview")
VALUE_KINDS = ("nivel", "var_mensual", "var_12_meses", "indice", "acumulado", "porcentaje_pbi")
FREQUENCIES = ("diaria", "mensual", "trimestral", "anual")
RELATIONS = ("comparar", "correlacionar", "rezago")


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------


@dataclass
class Concept:
    """Un indicador (o tema) pedido, con sus calificadores."""

    text: str  # indicador en palabras del usuario o reformulado (sin códigos)
    mention: str = ""  # fragmento literal de la consulta
    is_theme: bool = False  # pregunta general sobre un tema/sector («¿cómo le va a la pesca?»)
    currency: str = ""  # MN | ME
    departments: list[str] = field(default_factory=list)  # canónicos (sin tildes)
    regional_breakdown: bool = False  # «por regiones», «entre departamentos»
    frequency: str = ""  # diaria | mensual | trimestral | anual
    value_kind: str = ""  # ver VALUE_KINDS
    component: str = ""  # sector o componente que precisa el indicador
    reading: str = ""  # cotizacion | produccion (productos con dos lecturas)
    ambiguous: bool = False  # término suelto sin lectura dominante (se pregunta)

    def search_text(self) -> str:
        parts = [self.text]
        if self.component and self.component.lower() not in self.text.lower():
            parts.append(self.component)
        return " ".join(p for p in parts if p).strip()


@dataclass
class PeriodSpec:
    date_from: str
    date_to: str
    explicit: bool = False  # el usuario fijó el periodo (fechas, relativo o entidad)
    expression: str = ""  # expresión que depende de una entidad o evento
    resolved: Optional[temporal.ResolvedPeriod] = None
    source: str = "defecto"  # reglas | llm | api | cache | defecto
    # Año(s) que el usuario escribió DENTRO de la expresión del evento («El Niño costero
    # de 2017»): acotan la resolución y, si no se puede verificar, son el periodo.
    fallback: Optional[tuple[str, str]] = None
    unresolved_reason: str = ""  # por qué no se pudo verificar la expresión

    @property
    def needs_resolution(self) -> bool:
        return bool(self.expression) and self.resolved is None and self.source != "reglas"


@dataclass
class QueryFrame:
    query: str
    concepts: list[Concept]
    period: PeriodSpec
    relation: str = ""  # "" | comparar | correlacionar | rezago
    analysis_type: str = ""  # sugerido (la validación lo ajusta al número de series)
    overview: bool = False  # panorama macroeconómico general
    audience: str = ""
    in_domain: bool = True
    interpretation: str = ""
    source: str = "reglas"  # reglas | llm
    usage: dict = field(default_factory=dict)
    # Ajustes deterministas aplicados a los conceptos del LLM (para la traza).
    adjustments: list[str] = field(default_factory=list)
    # Fuentes de datos (app/sources/planning.py): países nombrados (ISO3) y fuente pedida
    # («según el Banco Mundial» → WB). Se detectan por reglas, con o sin LLM.
    countries: list[str] = field(default_factory=list)
    source_pref: str = ""

    def to_trace(self) -> dict:
        """Versión serializable para metadatos y trazas (sin objetos internos)."""
        d = asdict(self)
        d.pop("usage", None)
        if self.period.resolved is not None:
            d["period"]["resolved"] = {
                "label": self.period.resolved.label,
                "method": self.period.resolved.method,
                "sources": self.period.resolved.sources,
            }
        return d


# ---------------------------------------------------------------------------
# Señales del idioma (constantes lingüísticas, no conocimiento del mundo)
# ---------------------------------------------------------------------------

_COMPARE_RE = re.compile(
    r"\b(compar\w*|vs\.?|versus|frente a(l)?|contra|diferencia entre|en comparacion)\b"
)
_CORRELATE_RE = re.compile(
    r"\b(relacion|relaciona\w*|correlaci\w*|se mueven juntos|se mueven juntas|van juntos|"
    r"influye\w*|influencia|afecta\w*|impacta\w*|reacciona\w*|responde\w*|depende\w*|"
    r"asociad[oa]s?|vincul\w*|alinead[oa]s?|acompana\w*)\b"
)
_LAG_RE = re.compile(r"\b(rezago\w*|retardo\w*|con que retraso|demora|transmite|transmision)\b")

_POINT_RE = re.compile(
    r"\b(ultimo valor|valor actual|cuanto esta|a cuanto esta|dato actual|a cuanto llego|"
    r"en cuanto cerro|cuanto fue|cual fue el valor)\b"
)
_VARIATION_RE = re.compile(
    r"\b(variacion\w*|var%|cuanto (subio|bajo|crecio|cayo|aumento|disminuyo)|"
    r"(variacion|crecimiento|cambio) (mes a mes|mensual))\b"
)
# Preguntas generales sobre un tema («¿cómo le va a la pesca?», «situación del sector
# minero», «resumen del sistema financiero»).
_GENERAL_FORM_RE = re.compile(
    # «¿cómo evoluciona X?» pide la evolución de un indicador, no un panorama.
    r"\bcomo\s+(?:le\s+|les\s+)?(?:va|van|esta|estan|anda|andan|marcha|marchan|le esta yendo|"
    r"les esta yendo|se encuentra|se encuentran|se comporta|se comportan|"
    r"se esta comportando|se estan comportando|le fue|les fue|le ha ido|les ha ido)\b"
    r"|\bque\s+tal\b"
    r"|\bque\s+(?:esta|ha estado)\s+pasando\s+con\b"
    r"|\bque\s+(?:esta|estan)\s+haciendo\b"
    r"|\bque\s+tan\s+\w+\s+(?:esta|estan)\b"
    r"|\b(?:situacion|panorama|resumen|vision general|estado|salud|radiografia|balance)\s+"
    r"(?:actual\s+)?(?:de|del|de la|de los|de las)\b"
    r"|\bindicadores\s+(?:de|del|de la|de los|de las)\b"
    r"|\bcon\s+que\s+animo\b"
)
# Palabras de la forma general que no son el tema.
_GENERAL_FILLER_RE = re.compile(
    r"\b(como|le|les|va|van|esta|estan|anda|andan|marcha|marchan|yendo|se|encuentra|"
    r"encuentran|comporta|comportan|comportando|evoluciona|evolucionan|ha|han|ido|viene|"
    r"vienen|que|tan|pasando|con|situacion|panorama|resumen|vision|general|estado|salud|"
    r"radiografia|balance|indicadores|actual|actualmente|hoy|hazme|dame|muestrame|quiero|cual|es|son|"
    r"entender|saber|ver|un|una|el|la|los|las|de|del|a|al|en|y|e|distintos|distintas|"
    r"diferentes|varios|varias|principales|nuestro|nuestra|nuestros|nuestras|pais|peru|"
    r"peruano|peruana|peruanos|peruanas|economia peruana|animo|sano|sana|"
    r"solido|solida|bien|mal|sanos|sanas|fue|tal|hablame|cuentame|sobre|haciendo|incluido|"
    r"incluida|incluidos|incluidas|incluyendo|especialmente|todo)\b"
)

# Frecuencia en expresiones («día a día», «mes a mes»): preferencia, no análisis.
_FREQ_PHRASES = (
    (re.compile(r"\b(dia a dia|dia por dia|diariamente|cada dia|por dia)\b"), "diaria"),
    (re.compile(r"\b(mes a mes|mes por mes|cada mes|mensualmente)\b"), "mensual"),
    (re.compile(r"\b(trimestre a trimestre|cada trimestre|trimestralmente)\b"), "trimestral"),
)


def detect_relation(text: str) -> str:
    q = temporal.normalize_text(text)
    if _LAG_RE.search(q):
        return "rezago"
    if _CORRELATE_RE.search(q):
        return "correlacionar"
    if _COMPARE_RE.search(q):
        return "comparar"
    return ""


def phrase_frequency(text: str) -> str:
    q = temporal.normalize_text(text)
    for pat, freq in _FREQ_PHRASES:
        if pat.search(q):
            return freq
    return ""


def analysis_hint(text: str) -> str:
    """Tipo de análisis que pide el texto para UN indicador (vacío = evolución)."""
    q = temporal.normalize_text(text)
    if _POINT_RE.search(q):
        return "point"
    if _VARIATION_RE.search(q):
        return "variation"
    return ""


def is_general_form(text: str) -> bool:
    return bool(_GENERAL_FORM_RE.search(temporal.normalize_text(text)))


def general_focus(text: str) -> str:
    """Tema de una pregunta general («¿cómo le va a la pesca?» → «pesca»)."""
    q = temporal.normalize_text(text)
    q = re.sub(r"[¿?¡!.,;:()\"'«»]", " ", q)
    q = _GENERAL_FILLER_RE.sub(" ", q)
    words = q.split()
    # «sector(es)» se conserva solo si forma frase en el catálogo («sectores
    # productivos» → «PBI por sectores productivos»); «sector minero» → «minero».
    from app.catalog import series_ranker as sr

    bigrams = sr.get_index().bigrams
    kept = [
        w for i, w in enumerate(words)
        if w not in ("sector", "sectores")
        or (i + 1 < len(words) and (sr.stem(w), sr.stem(words[i + 1])) in bigrams)
    ]
    return " ".join(kept).strip()


# ---------------------------------------------------------------------------
# Puente con el ranker del catálogo
# ---------------------------------------------------------------------------


def concept_from_intent(text: str, intent, *, mention: str = "") -> Concept:
    """Concepto con los calificadores que el parser del catálogo extrajo del texto."""
    if intent.wants_annual_pct:
        kind = "var_12_meses"
    elif intent.wants_pct:
        kind = "variacion"
    elif intent.wants_index:
        kind = "indice"
    else:
        kind = ""
    return Concept(
        text=text.strip(),
        mention=(mention or text).strip(),
        currency=intent.currency or "",
        departments=list(intent.departments or []),
        regional_breakdown=bool(intent.wants_regional_breakdown),
        frequency=intent.frequency or "",
        value_kind=kind,
    )


def concept_intent(concept: Concept, period: Optional[tuple[str, str]] = None):
    """``QueryIntent`` del ranker para un concepto: grupos del texto + calificadores."""
    from app.catalog import series_ranker as sr

    intent = sr.parse_query(concept.search_text(), period=period)
    if concept.currency in ("MN", "ME"):
        intent.currency = concept.currency
    if concept.frequency in FREQUENCIES:
        intent.frequency = concept.frequency
    if concept.departments:
        intent.departments = list(concept.departments)
    if concept.regional_breakdown:
        intent.wants_regional_breakdown = True
    kind = concept.value_kind
    if kind == "var_12_meses":
        intent.wants_pct = intent.wants_annual_pct = True
        intent.wants_index = False
    elif kind == "var_mensual":
        intent.wants_pct, intent.wants_annual_pct, intent.wants_index = True, False, False
    elif kind == "variacion":  # variación sin precisar (solo desde reglas)
        intent.wants_pct, intent.wants_index = True, False
    elif kind == "indice":
        intent.wants_index, intent.wants_pct = True, False
    elif kind == "acumulado":
        intent.wants_pct = True
    elif kind == "nivel":
        intent.wants_pct = intent.wants_annual_pct = False
    if kind in ("acumulado", "porcentaje_pbi"):
        intent.value_kind = kind
    return intent


# ---------------------------------------------------------------------------
# Constructor por reglas (sin LLM)
# ---------------------------------------------------------------------------


def _period_from_rules(text: str) -> tuple[PeriodSpec, str]:
    """(periodo, texto sin la expresión de entidad)."""
    explicit = temporal.detect_explicit_dates(text)
    expression = temporal.find_entity_period_expression(text)
    bounds = temporal.year_inside_expression(text, expression)
    if bounds is not None:
        return (
            PeriodSpec(bounds[0], bounds[1], explicit=True, expression=expression,
                       source="pendiente", fallback=bounds),
            temporal.strip_entity_expression(text),
        )
    if explicit is not None:
        return PeriodSpec(explicit[0], explicit[1], explicit=True, source="reglas"), text
    df, dt = temporal.default_range()
    if expression:
        return (
            PeriodSpec(df, dt, explicit=True, expression=expression, source="pendiente"),
            temporal.strip_entity_expression(text),
        )
    return PeriodSpec(df, dt), text


def _theme_concept(text: str, period: Optional[tuple[str, str]]) -> Optional[Concept]:
    """Concepto de TEMA si la consulta es una pregunta general sobre un sector o tema
    cuyo foco no es un indicador concreto del catálogo (ver ``_is_indicator_focus``)."""
    from app.catalog import series_ranker as sr

    if not is_general_form(text):
        return None
    focus = general_focus(text)
    if not focus:
        return None
    from app.nlq import commodities as cm

    if cm.detect_commodities(focus):
        return None  # un producto («¿cómo está el zinc?») se resuelve por su lectura
    intent = sr.parse_query(focus, period=period)
    if intent.departments and set(intent.departments) == {"lima"}:
        intent.departments = []  # «Bolsa de Lima», «limeño»: ámbito, no departamento
    if not intent.groups or intent.departments or intent.foreign:
        return None
    idx = sr.get_index()
    known = [
        g for g, m in zip(intent.groups, sr._matchers(idx, intent))
        if sr._group_codes(idx, m) and not sr._is_marker(g)
    ]
    if not known:
        return None
    intent.groups = known
    if _is_indicator_focus(intent, period):
        return None
    concept = concept_from_intent(" ".join(g.text for g in known), intent, mention=focus)
    concept.is_theme = True
    if not _theme_has_tables(concept, text, period):
        # Ningún cuadro del catálogo trata ese tema («comercio de servicios con el
        # exterior, incluido el turismo»): sus conceptos se resuelven uno a uno.
        return None
    return concept


def _theme_has_tables(concept: Concept, text: str, period) -> bool:
    """El tema tiene ≥ 2 cuadros de referencia en la jerarquía del catálogo."""
    from app.nlq.retrieval_plan import theme_series

    df, dt = period or temporal.default_range()
    probe = QueryFrame(query=text, concepts=[concept],
                       period=PeriodSpec(df, dt, explicit=period is not None))
    try:
        picks, _cands = theme_series(concept, probe)
    except Exception:
        return True  # ante la duda, el comportamiento de antes (tema)
    return len(picks) >= 2


def _is_indicator_focus(intent, period) -> bool:
    """¿El foco de una pregunta general es UN indicador o un tema?

    Reglas sobre la jerarquía del catálogo (sin listas de temas):

    1. Si una serie (o el tema de su cuadro) se LLAMA como el foco y el foco también
       nombra su cuadro o su categoría, es un indicador («inflación» → IPC en la
       categoría Inflación; «tipo de cambio» → cuadro «Tipo de cambio - …»).
    2. Si el foco es la etiqueta de una categoría del catálogo («Sistema financiero»,
       «Mercado inmobiliario»), es un tema.
    3. Si la lectura dominante está en un cuadro que trata del foco (el grupo o la
       categoría lo contienen: «tipo de cambio»), es un indicador.
    4. En otro caso (el foco es un rubro dentro de cuadros de otra cosa: «Pesca» en el
       PBI por sectores; o no hay lectura dominante) es un tema.
    """
    from app.catalog import series_ranker as sr

    idx = sr.get_index()
    matchers = sr._matchers(idx, intent)
    focus_text = " ".join(g.text for g in intent.groups)
    ref = sr.dominant_reading(focus_text, intent=intent, period=period)
    f = idx.features.get(ref.code) if ref is not None else None
    alts = [alt for m in matchers for alt in m.alts]

    def touches(fields) -> bool:
        return any(opts & fld for alt in alts for opts in alt for fld in fields)

    if f is not None and ref.explain.get("exact", 0.0) >= sr.EXACT_DOMINANT and touches((f.group_toks, f.cat_toks)):
        return True
    if _names_category(matchers):
        return False
    if f is not None and all(
        any(sr._alt_in(alt, fld) for alt in m.alts for fld in (f.group_toks, f.cat_toks))
        for m in matchers
    ):
        return True
    return False


def _names_category(matchers) -> bool:
    """El foco (todas sus palabras) es la etiqueta de una categoría del catálogo con
    ≥ 2 palabras («Mercado inmobiliario», «Sistema financiero», «Mercado de capitales»)."""
    from app.catalog import series_ranker as sr

    for label in _category_token_sets():
        if len(label) < 2:
            continue
        # Cada concepto del foco está dentro de la etiqueta…
        if not all(any(sr._alt_in(alt, label) for alt in m.alts) for m in matchers):
            continue
        # …y la etiqueta no tiene palabras que el foco no nombre.
        covered: set[str] = set()
        for m in matchers:
            for alt in m.alts:
                for opts in alt:
                    covered |= opts & label
        if covered >= label:
            return True
    return False


_CATEGORY_TOKENS: Optional[tuple[frozenset, ...]] = None


def _category_token_sets() -> tuple[frozenset, ...]:
    global _CATEGORY_TOKENS
    if _CATEGORY_TOKENS is None:
        from app.catalog import series_ranker as sr
        from app.catalog.metadata_catalog import get_catalog

        labels = {m.category_label for m in get_catalog().iter_series()}
        _CATEGORY_TOKENS = tuple(sr.token_set(lbl) for lbl in sorted(labels) if lbl)
    return _CATEGORY_TOKENS


def _commodity_concepts(text: str, period) -> Optional[list[Concept]]:
    """Productos con dos lecturas en el catálogo (cotización y producción) cuando son
    lo único que se pide: «precio del cobre», «oro y zinc», «producción de plata»."""
    from app.catalog import series_ranker as sr
    from app.nlq import commodities as cm

    q = temporal.normalize_text(text)
    found = cm.detect_commodities(q)
    if not found:
        return None
    if cm.other_concepts(text, found):
        # Con otros conceptos solo vale si se pide explícitamente la cotización y no hay
        # otros indicadores nombrados («cotización del zinc en la Bolsa de Metales de
        # Londres» sí; «precio del cobre y tipo de cambio» son dos conceptos).
        if not cm.wants_quotes(q) or len(sr.resolve_concepts(text, period=period)) >= 2:
            return None
    if cm.wants_regional(q) or cm.wants_breakdown_production(text):
        return None
    reading = "produccion" if cm.wants_production(q) else "cotizacion"
    intent = sr.parse_query(text, period=period)
    out = []
    for root in found:
        c = Concept(
            text=cm.commodity_label(root), mention=cm.commodity_label(root),
            reading=reading, frequency=intent.frequency or "",
        )
        out.append(c)
    return out


def _segment_concepts(text: str, period) -> list[Concept]:
    """Conceptos de la consulta con los extractores del catálogo (orden de aparición)."""
    from app.catalog import series_ranker as sr
    from app.nlq import commodities as cm

    concepts = sr.resolve_concepts(text, period=period)
    if not concepts:
        return []
    out: list[Concept] = []
    parts = [p.strip() for p in sr._SPLIT_RE.split(sr.norm(text)) if p and p.strip()]
    for r in concepts:
        ctext = str(r.explain.get("concepto") or text).strip()
        # Calificadores: los del tramo de la consulta donde aparece el concepto (o los de
        # la consulta entera si el concepto se nombró dentro de una frase).
        nc = sr.norm(ctext)
        source_text = next((p for p in parts if nc and nc in p), text) if len(parts) >= 2 else text
        intent = sr.parse_query(source_text, period=period)
        c = concept_from_intent(ctext, intent)
        c.departments = []  # la geografía la decide el marco completo
        if len(concepts) >= 2:
            reading = cm.explicit_reading(ctext)
            if reading:
                c.reading = reading
        out.append(c)
    return out


def build_rule_frame(query: str) -> QueryFrame:
    """Marco de la consulta con reglas del idioma y metadatos del catálogo (sin LLM)."""
    from app.catalog import series_ranker as sr
    from app.nlq import commodities as cm
    from app.nlq.geography import detect_departments, is_lima_macro_reference
    from app.nlq.query_planner import is_overview_query
    from app.nlq.typos import correct_query_typos

    text = correct_query_typos(query)
    period, concept_text = _period_from_rules(text)
    pin = (period.date_from, period.date_to) if period.explicit and not period.expression else None
    relation = detect_relation(text)
    frame = QueryFrame(query=query, concepts=[], period=period, relation=relation)

    if is_overview_query(concept_text):
        frame.overview = True
        frame.analysis_type = "overview"
        return frame

    freq_phrase = phrase_frequency(concept_text)

    # Geografía: un departamento (o varios) acota la consulta entera.
    depts = detect_departments(concept_text)
    if depts and not is_lima_macro_reference(depts, _regional_family_probe(concept_text, depts)):
        intent = sr.parse_query(concept_text, period=pin)
        c = concept_from_intent(concept_text, intent)
        c.departments = depts
        c.frequency = c.frequency or freq_phrase
        frame.concepts = [c]
        frame.analysis_type = analysis_hint(concept_text)
        return frame

    # Desglose regional de un producto («zinc por regiones», «producción de cobre por
    # departamento»): familia regional del catálogo.
    if cm.wants_regional_overview(concept_text):
        intent = sr.parse_query(concept_text, period=pin)
        c = concept_from_intent(concept_text, intent)
        c.regional_breakdown = True
        c.reading = "produccion"
        frame.concepts = [c]
        frame.analysis_type = "overview"
        return frame

    theme = _theme_concept(concept_text, pin)
    if theme is not None:
        theme.frequency = theme.frequency or freq_phrase
        frame.concepts = [theme]
        frame.analysis_type = "overview"
        return frame

    commodity = _commodity_concepts(concept_text, pin)
    if commodity:
        for c in commodity:
            c.frequency = c.frequency or freq_phrase
        ambiguous = cm.ambiguous_commodity(concept_text)
        if ambiguous and len(commodity) == 1:
            commodity[0].reading = ""
            commodity[0].ambiguous = True
        frame.concepts = commodity
        frame.analysis_type = analysis_hint(concept_text)
        return frame

    concepts = _segment_concepts(concept_text, pin)
    if not concepts:
        intent = sr.parse_query(concept_text, period=pin)
        c = concept_from_intent(concept_text, intent)
        c.ambiguous = True
        concepts = [c]
    for c in concepts:
        c.frequency = c.frequency or freq_phrase
    frame.concepts = concepts
    frame.analysis_type = analysis_hint(concept_text)
    return frame


def _regional_family_probe(text: str, depts: list[str]):
    from app.nlq.geography import detect_regional_family

    return detect_regional_family(text, depts)


# ---------------------------------------------------------------------------
# Constructor con LLM (una llamada, salida estructurada estricta)
# ---------------------------------------------------------------------------

_STR = {"type": "string"}
_CONCEPT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "mencion": {**_STR, "description": "Fragmento literal de la consulta."},
        "indicador": {
            **_STR,
            "description": "El indicador reformulado con vocabulario estadístico estándar "
                           "en español (p. ej. «cartera atrasada de las empresas bancarias», "
                           "«producción de electricidad»). Sin códigos.",
        },
        "es_tema": {"type": "boolean"},
        "moneda": {"type": "string", "enum": ["", "MN", "ME"]},
        "departamentos": {"type": "array", "items": _STR},
        "desglose_regional": {"type": "boolean"},
        "frecuencia": {"type": "string", "enum": ["", *FREQUENCIES]},
        "tipo_valor": {"type": "string", "enum": ["", *VALUE_KINDS]},
        "componente": _STR,
        "lectura": {"type": "string", "enum": ["", "cotizacion", "produccion"]},
    },
    "required": [
        "mencion", "indicador", "es_tema", "moneda", "departamentos", "desglose_regional",
        "frecuencia", "tipo_valor", "componente", "lectura",
    ],
}
FRAME_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "en_dominio": {"type": "boolean"},
        "panorama_general": {"type": "boolean"},
        "conceptos": {"type": "array", "items": _CONCEPT_SCHEMA},
        "relacion": {"type": "string", "enum": ["", *RELATIONS]},
        "tipo_analisis": {"type": "string", "enum": ["", *ANALYSIS_TYPES]},
        "periodo": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "desde": {**_STR, "description": "AAAA-MM o vacío"},
                "hasta": {**_STR, "description": "AAAA-MM o vacío"},
                "expresion_entidad": _STR,
            },
            "required": ["desde", "hasta", "expresion_entidad"],
        },
        "audiencia": {"type": "string", "enum": ["", "ciudadano", "estudiante", "profesional"]},
        "interpretacion": _STR,
    },
    "required": [
        "en_dominio", "panorama_general", "conceptos", "relacion", "tipo_analisis", "periodo",
        "audiencia", "interpretacion",
    ],
}

FRAME_SYSTEM = """\
Analizas preguntas sobre estadísticas económicas del Perú que publica el BCRP (Banco \
Central de Reserva del Perú) y devuelves su estructura. NO eliges series ni códigos: otra \
etapa los busca en el catálogo con tus conceptos.

Reglas:
- en_dominio=false solo si la pregunta no trata de economía o estadísticas económicas \
(criptomonedas, consejos de inversión personal, deportes, cultura general…). Si trata de un \
tema de las categorías del catálogo que se listan con la pregunta, está en dominio aunque el \
dato sea internacional o de un medio de pago. Los indicadores de otros países y las \
comparaciones internacionales también están en dominio (se responden con datos del Banco \
Mundial y del FMI), igual que las finanzas públicas del MEF.
- conceptos: uno por indicador pedido, en el orden de la pregunta. En «indicador» reescribe \
la mención con el vocabulario estadístico estándar que usaría un banco central (por ejemplo, \
«morosidad de los bancos» → «cartera atrasada sobre colocaciones de las empresas \
bancarias»; «lo que gana la gente» → «remuneraciones»). Conserva la entidad o el ámbito \
que nombre la pregunta (empresas bancarias, sistema financiero, gobierno general, \
gobiernos locales, una empresa concreta…). Pon en los demás campos lo que el usuario \
precisa (vacío si no lo dice): moneda (MN soles, ME dólares), departamentos del Perú (nombre del departamento, \
aunque nombre una ciudad), desglose_regional si pide comparar regiones o departamentos, \
frecuencia (diaria si pide «día a día»), tipo_valor (var_12_meses para «anual», \
«interanual», «a doce meses»; var_mensual; indice; nivel; acumulado; porcentaje_pbi), \
componente o sector, y lectura para materias primas (cotizacion = precio internacional; \
produccion = volumen producido).
- Un indicador concreto («la inflación», «el PBI», «el tipo de cambio», «la tasa de \
referencia») es UN concepto con es_tema=false, aunque la pregunta sea «¿cómo evolucionó…?».
- Si la pregunta es general sobre un sector o un tema («¿cómo le va a la pesca?», «situación \
del sistema financiero», «¿cómo está la economía?»), pon panorama_general=true y descompónla \
en 2 a 5 conceptos con los indicadores que mejor lo describen (por ejemplo, para un sector: \
su PBI sectorial, su producción y sus exportaciones), con es_tema=false. Usa es_tema=true \
solo si no puedes nombrar indicadores concretos de ese tema.
- relacion: comparar, correlacionar (¿se mueven juntos?, ¿influye?) o rezago (¿con qué \
retraso?). Vacío si no relaciona conceptos.
- periodo: desde/hasta en AAAA-MM solo si la pregunta da fechas o un periodo relativo a \
hoy. Si el periodo depende de una persona, gobierno o evento («durante el gobierno de …», \
«desde que asumió…», «durante la pandemia»), NO calcules fechas: copia esa expresión \
literal en expresion_entidad y deja desde/hasta vacíos (otra etapa la verifica con \
búsqueda web).
- audiencia: solo si la pregunta lo indica (p. ej. «explícamelo fácil» → ciudadano).
- interpretacion: una frase con lo que entendiste.
"""


def _clean_dept(name: str) -> Optional[str]:
    from app.nlq.geography import canonical_department

    return canonical_department(name)


# La moneda la fija el usuario con palabras del idioma («en soles», «en dólares», «moneda
# nacional»); el LLM a veces la añade sin que la pregunta la nombre («remesas» → MN) y
# eso desvía la recuperación hacia series en soles de otro tema.
_CURRENCY_WORDS_RE = re.compile(
    r"\b(soles|sol|dolares|dolar|moneda nacional|moneda extranjera|euros?)\b|s/|us\$|\ben (mn|me)\b"
)


def mentions_currency(query: str) -> bool:
    return bool(_CURRENCY_WORDS_RE.search(temporal.normalize_text(query)))


def catalog_categories_line() -> str:
    """Categorías del catálogo (derivadas al arrancar) para el prompt de comprensión: el
    LLM sabe así qué temas publica el BCRP (también los internacionales o de pagos)."""
    global _CATEGORIES_LINE
    if _CATEGORIES_LINE is None:
        try:
            from collections import Counter

            from app.catalog.metadata_catalog import get_catalog

            counts = Counter(m.category_label for m in get_catalog().iter_series() if m.category_label)
            _CATEGORIES_LINE = "; ".join(label for label, _n in counts.most_common())
        except Exception:
            _CATEGORIES_LINE = ""
    return _CATEGORIES_LINE


_CATEGORIES_LINE: Optional[str] = None


# «como porcentaje del PBI», «en % del producto»: calificador del tipo de valor, no un
# concepto aparte (constante del idioma).
_PCT_GDP_RE = re.compile(
    r"\b(?:como\s+)?(?:porcentaje|proporcion|ratio|%)\s+(?:del|de\s+la|sobre\s+el)\s+"
    r"(pbi|producto(?:\s+bruto\s+interno)?|economia)\b"
)


def _content_prefixes(text: str) -> list[str]:
    """Palabras de contenido de un texto (raíz de 5 letras), para comparar menciones."""
    from app.catalog import series_ranker as sr

    return [t[:5] for t in sr.tokens(text) if len(t) > 2 and not t.isdigit()]


def _mention_in_query(mention: str, query_prefixes: set[str]) -> bool:
    """La mención es (casi) literal: más de la mitad de sus palabras están en la consulta."""
    words = _content_prefixes(mention)
    if not words:
        return True
    return sum(1 for w in words if w in query_prefixes) / len(words) > 0.5


def _text_covers_mention(text: str, mention: str) -> float:
    words = set(_content_prefixes(mention))
    if not words:
        return 0.0
    return len(words & set(_content_prefixes(text))) / len(words)


def consolidate_concepts(query: str, concepts: list[Concept]) -> tuple[list[Concept], list[str]]:
    """Ajustes deterministas a los conceptos del LLM (devuelve conceptos y notas).

    1. «X como porcentaje del PBI»: el PBI es el tipo de valor de X, no un concepto.
    2. Si la pregunta NO es general (forma «¿cómo le va a…?», «situación de…»), el LLM
       no debe ampliar un indicador nombrado a un panorama:
       a) se descartan los conceptos cuya mención no está en la pregunta, si alguno sí
          lo está («¿cómo se comportó el subsector agrícola?» no pide exportaciones);
       b) varios conceptos con la MISMA mención se reducen al que la nombra
          («Consumo interno de cemento» → solo el consumo interno de cemento).
    3. Conceptos repetidos (mismo texto y calificadores) se quitan.
    """
    notes: list[str] = []
    out = list(concepts)
    qn = temporal.normalize_text(query)
    m = _PCT_GDP_RE.search(qn)
    if m and len(out) >= 2:
        span = set(_content_prefixes(m.group(1)))
        kept = [c for c in out
                if not (set(_content_prefixes(c.mention or c.text)) or {""}) <= span]
        if kept and len(kept) < len(out):
            for c in kept:
                if not c.value_kind:
                    c.value_kind = "porcentaje_pbi"
            notes.append("porcentaje del PBI como tipo de valor")
            out = kept
    if len(out) >= 2 and not is_general_form(query):
        qp = set(_content_prefixes(query))
        literal = [c for c in out if _mention_in_query(c.mention or c.text, qp)]
        if literal and len(literal) < len(out):
            notes.append(f"descartados {len(out) - len(literal)} conceptos no nombrados")
            out = literal
        by_mention: dict[str, list[Concept]] = {}
        for c in out:
            by_mention.setdefault(" ".join(_content_prefixes(c.mention or c.text)), []).append(c)
        reduced: list[Concept] = []
        for c in out:
            group = by_mention[" ".join(_content_prefixes(c.mention or c.text))]
            if len(group) < 2:
                reduced.append(c)
                continue
            best = max(group, key=lambda x: (_text_covers_mention(x.text, x.mention), -group.index(x)))
            if _text_covers_mention(best.text, best.mention) < 0.6:
                reduced.append(c)  # ninguno es el indicador nombrado: se respeta el LLM
            elif c is best:
                reduced.append(c)
        if len(reduced) < len(out):
            notes.append(f"una mención ampliada a {len(out)} conceptos se redujo a {len(reduced)}")
            out = reduced
    seen: set[tuple] = set()
    unique: list[Concept] = []
    for c in out:
        key = (temporal.normalize_text(c.text), c.currency, tuple(c.departments), c.frequency,
               c.value_kind, temporal.normalize_text(c.component), c.reading, c.regional_breakdown)
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    if len(unique) < len(out):
        notes.append("conceptos repetidos")
    return unique, notes


def frame_from_llm_data(query: str, data: dict) -> QueryFrame:
    """Valida la salida del LLM y la convierte en ``QueryFrame`` (descarta valores
    fuera de los dominios permitidos)."""
    concepts: list[Concept] = []
    currency_ok = mentions_currency(query)
    for raw in (data.get("conceptos") or [])[:8]:
        if not isinstance(raw, dict):
            continue
        text = str(raw.get("indicador") or raw.get("mencion") or "").strip()
        if not text:
            continue
        depts = [d for d in (_clean_dept(str(x)) for x in raw.get("departamentos") or []) if d]
        kind = str(raw.get("tipo_valor") or "")
        concepts.append(Concept(
            text=text[:200],
            mention=str(raw.get("mencion") or text)[:200],
            is_theme=bool(raw.get("es_tema")),
            currency=raw.get("moneda") if currency_ok and raw.get("moneda") in ("MN", "ME") else "",
            departments=list(dict.fromkeys(depts)),
            regional_breakdown=bool(raw.get("desglose_regional")),
            frequency=raw.get("frecuencia") if raw.get("frecuencia") in FREQUENCIES else "",
            value_kind=kind if kind in VALUE_KINDS else "",
            component=str(raw.get("componente") or "")[:120],
            reading=raw.get("lectura") if raw.get("lectura") in ("cotizacion", "produccion") else "",
        ))
    concepts, adjustments = consolidate_concepts(query, concepts)
    p = data.get("periodo") or {}
    rule_dates = temporal.detect_explicit_dates(query)
    # La expresión de entidad se acepta solo si el idioma confirma que la pregunta tiene
    # una (preposición + sustantivo de periodo o evento); el LLM a veces marca «del país».
    rule_expr = temporal.find_entity_period_expression(query)
    expression = rule_expr or ""
    bounds = temporal.year_inside_expression(query, expression)
    if bounds is not None:
        # El año está dentro de la expresión del evento: se resuelve el evento, acotado
        # por ese año.
        period = PeriodSpec(bounds[0], bounds[1], explicit=True, expression=expression[:120],
                            source="pendiente", fallback=bounds)
    elif rule_dates is not None:
        # Las fechas que fija el idioma son deterministas y mandan sobre el LLM.
        period = PeriodSpec(rule_dates[0], rule_dates[1], explicit=True, source="reglas")
    elif expression:
        df, dt = temporal.default_range()
        period = PeriodSpec(df, dt, explicit=True, expression=expression[:120], source="pendiente")
    elif (temporal.normalize_ym(p.get("desde")) or temporal.normalize_ym(p.get("hasta"))) and (
        temporal.has_explicit_year(query) or re.search(
            rf"\b({'|'.join(temporal.MONTHS_ES)})\b", temporal.normalize_text(query))
    ):
        # Fechas del LLM solo si el texto nombra un año o un mes que las reglas no
        # supieron leer; sin eso, un rango propuesto por el modelo sería una invención.
        df, dt = temporal.parse_dates(p.get("desde"), p.get("hasta"))
        period = PeriodSpec(df, dt, explicit=True, source="llm")
    else:
        df, dt = temporal.default_range()
        period = PeriodSpec(df, dt)
    analysis = str(data.get("tipo_analisis") or "")
    relation = str(data.get("relacion") or "")
    # Un único indicador concreto no es un panorama aunque el LLM lo marque.
    overview = bool(data.get("panorama_general")) and not (
        len(concepts) == 1 and not concepts[0].is_theme
    )
    return QueryFrame(
        query=query,
        concepts=concepts,
        period=period,
        relation=relation if relation in RELATIONS else "",
        analysis_type=analysis if analysis in ANALYSIS_TYPES else "",
        overview=overview,
        audience=str(data.get("audiencia") or ""),
        in_domain=bool(data.get("en_dominio", True)),
        interpretation=str(data.get("interpretacion") or "")[:600],
        source="llm",
        adjustments=adjustments,
    )


# Caché de marcos del LLM por texto normalizado de la pregunta (LRU con caducidad). La
# misma pregunta repetida (otro usuario, recarga, aclaración que vuelve al original) no
# paga otra llamada de ~2 s. La clave incluye la fecha de hoy (va en el prompt), el
# modelo y las categorías del catálogo: si cambia algo del prompt, no hay acierto.
_FRAME_CACHE_TTL_S = float(os.getenv("FRAME_CACHE_TTL_S", "3600"))
_FRAME_CACHE_MAX = int(os.getenv("FRAME_CACHE_MAX", "256"))
_frame_cache: "OrderedDict[tuple, tuple[float, dict]]" = OrderedDict()


def normalize_query_key(query: str) -> str:
    """Texto de la pregunta para claves de caché: NFC, espacios colapsados, minúsculas."""
    return " ".join(unicodedata.normalize("NFC", query or "").split()).lower()


def clear_frame_cache() -> None:
    _frame_cache.clear()


def _frame_cache_get(key: tuple) -> Optional[dict]:
    entry = _frame_cache.get(key)
    if entry is None:
        return None
    if time.monotonic() >= entry[0]:
        _frame_cache.pop(key, None)
        return None
    _frame_cache.move_to_end(key)
    return copy.deepcopy(entry[1])


def _frame_cache_put(key: tuple, data: dict) -> None:
    if _FRAME_CACHE_TTL_S <= 0 or _FRAME_CACHE_MAX <= 0:
        return
    _frame_cache[key] = (time.monotonic() + _FRAME_CACHE_TTL_S, copy.deepcopy(data))
    _frame_cache.move_to_end(key)
    while len(_frame_cache) > _FRAME_CACHE_MAX:
        _frame_cache.popitem(last=False)


async def build_llm_frame(query: str) -> QueryFrame:
    """Una llamada a gpt-4o-mini con JSON Schema estricto (structured outputs).

    Si la misma pregunta (normalizada) ya se interpretó hoy con el mismo modelo, se
    reutiliza la salida validada del LLM (sin tokens: ``usage`` vacío)."""
    from app.nlq.llm_orchestrator import get_openai_client, openai_model, usage_from_response

    today = date.today().isoformat()
    cats = catalog_categories_line()
    key = (normalize_query_key(query), openai_model(), today, cats)
    cached = _frame_cache_get(key)
    if cached is not None:
        frame = frame_from_llm_data(query, cached)
        frame.usage = {}
        return frame

    client = get_openai_client()
    response = await client.chat.completions.create(
        model=openai_model(),
        temperature=0,
        max_tokens=900,
        messages=[
            {"role": "system", "content": FRAME_SYSTEM},
            {"role": "user", "content": (
                f"Fecha de hoy: {today}\n"
                + (f"Categorías del catálogo del BCRP: {cats}\n" if cats else "")
                + f"Pregunta: {query.strip()}"
            )},
        ],
        response_format={"type": "json_schema", "json_schema": {
            "name": "marco_consulta", "schema": FRAME_SCHEMA, "strict": True,
        }},
    )
    raw = response.choices[0].message.content or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"El LLM devolvió un marco inválido: {raw[:200]}") from exc
    snapshot = copy.deepcopy(data)  # salida cruda del LLM, antes de cualquier validación
    frame = frame_from_llm_data(query, data)
    frame.usage = usage_from_response(response)
    _frame_cache_put(key, snapshot)
    return frame
