"""Ranker de «series de referencia» guiado por el catálogo BCRP (sin códigos fijos).

Sustituye las tablas escritas a mano (indicadores canónicos, cotizaciones y producción
de commodities, panoramas sectoriales, conceptos fiscales, series destacadas…) por una
resolución que se calcula a partir de los metadatos de las ~17 000 series:

1. **Texto de la consulta → grupos de conceptos.** Cada palabra con contenido (tras
   quitar fechas, palabras genéricas y vacías) forma un grupo; los sinónimos de
   ``data/nlq_vocabulario.json`` (p. ej. «dólar» → «tipo de cambio») son alternativas
   dentro del mismo grupo. Las palabras de frecuencia («mensual», «trimestral»), de tipo
   de valor («variación», «12 meses», «índice») y los departamentos no son contenido:
   se convierten en preferencias.
2. **Candidatas.** Índice invertido por raíz de palabra (nombre, grupo y categoría de
   cada serie) + las que aporte la recuperación híbrida del RAG (BM25/denso) si el
   llamador la pasa.
3. **Puntaje = cobertura léxica por campo × idf + priores del catálogo:**
   frecuencia (mensual si no se pide otra), vigencia relativa al corte del catálogo,
   longitud de la cobertura, serie descontinuada, agregado frente a sub-ítem (una serie
   «X» con hermanas «X - …» en su grupo es el agregado), especificidad (palabras del
   nombre que la consulta no pidió), tipo de valor (variación vs. índice base),
   geografía (columna «Geografía» RE/PE del CSV y departamentos del nombre) y, si la
   hay, la popularidad real (tabla ``series_popularity``).
4. **Confianza.** Si la mejor serie no cubre la mayor parte de los conceptos de la
   consulta, el llamador debe aclarar con opciones del catálogo en vez de adivinar.

Complejidad: el índice se construye una vez por catálogo (O(N) sobre N≈17 000 series,
~1 s) y se reutiliza; cada consulta recorre solo las listas invertidas de sus palabras
(normalmente cientos o pocos miles de series), sin barrer el catálogo completo.
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import unicodedata
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from typing import Iterable, Optional

from app.paths import DATA_DIR

VOCAB_PATH = DATA_DIR / "nlq_vocabulario.json"

# ---------------------------------------------------------------------------
# Normalización y vocabulario lingüístico (constantes legítimas del idioma)
# ---------------------------------------------------------------------------

_STOPWORDS = frozenset(
    """
    a al ante con contra de del desde el en entre es la las lo los para por que se sin
    sobre su sus un una uno unos unas y o u e ni mi mis me te tu nos le les este esta
    esto estos estas ese esa eso cual cuales cuando donde quien muy mas menos ya tambien
    segun hacia tras mediante the of and
    """.split()
)

_MONTHS = frozenset(
    "enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre "
    "noviembre diciembre ene feb mar abr may jun jul ago sep set oct nov dic".split()
)

# Palabras de frecuencia → etiqueta del catálogo.
_FREQ_WORDS: dict[str, str] = {
    "diario": "diaria", "diaria": "diaria", "diarios": "diaria", "diarias": "diaria",
    "mensual": "mensual", "mensuales": "mensual", "mensualmente": "mensual",
    "trimestral": "trimestral", "trimestrales": "trimestral", "trimestre": "trimestral",
    "anual": "anual", "anuales": "anual", "anualmente": "anual",
    "semestral": "semestral",
}
# Pistas de tipo de valor.
_PCT_WORDS = frozenset(
    {"variacion", "variaciones", "var", "porcentual", "crecimiento", "crecio", "crece",
     "creciendo", "tasa de crecimiento"}
)
_ANNUAL_PCT_PATTERNS = (
    r"\b12 meses\b", r"\bdoce meses\b", r"\binteranual\b", r"\banual\b", r"\banualizada\b",
)
_INDEX_WORDS = frozenset({"indice", "indices"})

_FREQ_ORDER = {"mensual": 0, "trimestral": 1, "anual": 2, "semestral": 2, "diaria": 3}

_TOKEN_RE = re.compile(r"[a-z0-9%]+")
_PAREN_RE = re.compile(r"\(([^)]*)\)")


_WS_RE = re.compile(r"\s+")


@lru_cache(maxsize=65536)
def norm(text: str) -> str:
    """Minúsculas, sin tildes, espacios simples."""
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return _WS_RE.sub(" ", t.lower()).strip()


@lru_cache(maxsize=65536)
def stem(token: str) -> str:
    """Raíz muy ligera (plural español): «exportaciones»→«exportacion», «tasas»→«tasa»."""
    if len(token) > 4 and token.endswith("es") and token[-3] in "lnrdzj":
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokens(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN_RE.findall(norm(text)) if t not in _STOPWORDS]


@lru_cache(maxsize=8192)
def token_set(text: str) -> frozenset[str]:
    """Raíces de un texto repetido (grupos, categorías, descripciones): se calcula una vez."""
    return frozenset(tokens(text))


@dataclass(frozen=True)
class Theme:
    """Tema general del vocabulario («comercio exterior»): frases que lo nombran,
    categorías del catálogo donde viven sus series y conceptos de su panorama."""

    name: str
    phrases: tuple[str, ...]
    categories: tuple[str, ...]
    concepts: tuple[str, ...]


@dataclass(frozen=True)
class Vocabulary:
    equivalences: tuple[tuple[re.Pattern[str], str], ...]
    synonyms: dict[str, tuple[str, ...]]
    generic: frozenset[str]
    generic_phrases: tuple[str, ...]
    aggregate_markers: frozenset[str]
    panorama: tuple[str, ...]
    home_country: str = ""
    themes: tuple[Theme, ...] = ()


@lru_cache(maxsize=1)
def vocabulary() -> Vocabulary:
    """Vocabulario de ``data/nlq_vocabulario.json`` (si falta, vocabulario vacío)."""
    try:
        raw = json.loads(VOCAB_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    synonyms = {
        norm(k): tuple(norm(v) for v in vals)
        for k, vals in (raw.get("sinonimos") or {}).items()
    }
    generic_all = [norm(g) for g in raw.get("palabras_genericas") or []]
    equivalences = tuple(
        (re.compile(rf"\b{re.escape(norm(k))}\b"), norm(v))
        for k, v in sorted(
            (raw.get("equivalencias") or {}).items(), key=lambda kv: len(kv[0]), reverse=True
        )
    )
    return Vocabulary(
        equivalences=equivalences,
        synonyms=synonyms,
        generic=frozenset(stem(g) for g in generic_all if " " not in g)
        | frozenset(g for g in generic_all if " " not in g),
        generic_phrases=tuple(sorted((g for g in generic_all if " " in g), key=len, reverse=True)),
        aggregate_markers=frozenset(stem(norm(m)) for m in raw.get("marcadores_agregado") or []),
        panorama=tuple(raw.get("panorama") or ()),
        home_country=stem(norm(raw.get("pais_propio") or "")),
        themes=tuple(
            Theme(
                name=norm(name),
                phrases=tuple(sorted({norm(p) for p in spec.get("frases") or []} | {norm(name)},
                                     key=len, reverse=True)),
                categories=tuple(spec.get("categorias") or ()),
                concepts=tuple(spec.get("conceptos") or ()),
            )
            for name, spec in (raw.get("temas") or {}).items()
            if isinstance(spec, dict)
        ),
    )


# ---------------------------------------------------------------------------
# Fechas del catálogo
# ---------------------------------------------------------------------------

_MONTH_NUM = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8,
    "sep": 9, "set": 9, "sept": 9, "seti": 9, "oct": 10, "nov": 11, "dic": 12,
}


def _month_index(raw: str, *, end: bool) -> int:
    """Fecha del catálogo → índice de mes (año*12+mes-1); 0 si no se reconoce.

    Para fechas anuales («2025») el fin se interpreta como diciembre y el inicio como
    enero; para trimestres («T4-2025») el último mes del trimestre.
    """
    text = (raw or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})(?:-\d{2})?", text)
    if m:
        return int(m.group(1)) * 12 + int(m.group(2)) - 1
    m = re.fullmatch(r"[Tt]([1-4])[-.](\d{4})", text)
    if m:
        return int(m.group(2)) * 12 + int(m.group(1)) * 3 - 1
    m = re.fullmatch(r"([A-Za-z]{3,4})[-.](\d{4})", text)
    if m and m.group(1).lower() in _MONTH_NUM:
        return int(m.group(2)) * 12 + _MONTH_NUM[m.group(1).lower()] - 1
    m = re.fullmatch(r"(\d{4})", text)
    if m:
        return int(m.group(1)) * 12 + (11 if end else 0)
    m = re.fullmatch(r"(\d{2})\.([A-Za-z]{3,4})\.(\d{2,4})", text)  # diarias: 02.Ene.24
    if m and m.group(2).lower() in _MONTH_NUM:
        year = int(m.group(3))
        year += 2000 if year < 100 and year < 70 else (1900 if year < 100 else 0)
        return year * 12 + _MONTH_NUM[m.group(2).lower()] - 1
    return 0


def ym_to_index(ym: str) -> int:
    """«AAAA-MM» → índice de mes."""
    return _month_index(ym[:7], end=False) if ym else 0


# ---------------------------------------------------------------------------
# Índice del catálogo
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SeriesFeatures:
    code: str
    raw_name: str
    head: str  # parte del nombre antes del primer « - » (producto / familia)
    name_toks: frozenset[str]  # nombre sin paréntesis
    paren_toks: frozenset[str]  # paréntesis del nombre (unidad, tipo de valor)
    group_toks: frozenset[str]
    group_head_toks: frozenset[str]  # grupo antes de « - » o «(»: su tema principal
    cat_toks: frozenset[str]
    desc_toks: frozenset[str]
    frequency: str
    start: int
    end: int
    discontinued: bool
    regional: bool
    departments: frozenset[str]
    value_kind: str
    is_base_index: bool
    children: int
    order: int  # posición del código dentro de su grupo (orden de publicación)
    # El nombre excluye algo («IPC sin alimentos y energía»): es otra lectura que la
    # serie del componente («IPC alimentos y energía») salvo que la consulta diga «sin».
    excludes: bool = False
    # Moneda de denominación del nombre o grupo («… en MN», «ME - …»): "MN", "ME" o "".
    currency: str = ""
    # Estructura porcentual o participación (reparto de un total, no el indicador).
    share: bool = False
    # Medida de las variantes «valor / precio / volumen» de un mismo producto.
    measure: str = ""


@dataclass
class RankerIndex:
    features: dict[str, SeriesFeatures]
    postings: dict[str, set[str]]  # raíz → códigos
    prefix: dict[str, set[str]]  # prefijo de 5 letras → raíces del vocabulario
    df: Counter
    n: int
    latest_end: int
    by_group: dict[str, list[str]]
    families: dict[tuple[str, str, str], dict[str, str]]  # familia regional → depto → código
    family_of: dict[str, tuple[str, str, str]]
    regional_by_dept: dict[str, list[str]]
    bigrams: frozenset[tuple[str, str]] = frozenset()  # pares contiguos del catálogo
    # Variante «de consenso»: cuántas veces el catálogo publica un mismo nombre con cada
    # unidad/paréntesis (RIN en «millones US$» en 4 tablas, en «millones S/» en 2).
    variant_share: dict[str, float] = field(default_factory=dict)
    # Palabras comunes a la mayoría de nombres de un grupo («Diferencial de rendimientos
    # … (EMBIG) - <país>»): son el nombre de la familia, no un sub-ítem.
    group_common: dict[str, frozenset[str]] = field(default_factory=dict)
    popularity: dict[str, int] = field(default_factory=dict)

    def idf(self, tok: str) -> float:
        return math.log(1.0 + self.n / (1.0 + self.df.get(tok, 0)))


def _department_aliases() -> list[tuple[str, re.Pattern[str]]]:
    from app.nlq.geography import department_alias_patterns

    return department_alias_patterns()


def _split_raw_name(meta) -> str:
    """Nombre original del CSV (``meta.name`` es «grupo — nombre»)."""
    name = meta.name or ""
    if meta.group and " — " in name and name.startswith(meta.group):
        return name.split(" — ", 1)[1]
    return meta.name_short or name


def _strip_departments(text: str, depts: Iterable[str], alias_pats) -> str:
    out = norm(text)
    wanted = set(depts)
    for canon, pat in alias_pats:
        if canon in wanted:
            out = pat.sub(" ", out)
    return re.sub(r"\s+", " ", out).strip(" -")


_MN_RE = re.compile(r"\bmn\b|moneda nacional")
_ME_RE = re.compile(r"\bme\b|moneda extranjera")
_SHARE_RE = re.compile(r"estructura porcentual|composicion porcentual|\bparticipacion\b")
_SHARE_QUERY_RE = re.compile(r"\b(estructura|participacion|composicion|porcentaje|peso)\b")


_MEASURE_RES = (
    ("volumen", re.compile(r"\bvolumen(es)?\b")),
    ("precio", re.compile(r"\bprecios?\b")),
    ("valor", re.compile(r"\bvalor(es)?\b")),
)


def _measure_of(text: str) -> str:
    return next((m for m, pat in _MEASURE_RES if pat.search(text)), "")


def _currency_of(text: str) -> str:
    mn, me = bool(_MN_RE.search(text)), bool(_ME_RE.search(text))
    return "MN" if mn and not me else "ME" if me and not mn else ""


# Moneda pedida en la consulta («en dólares», «en moneda nacional»). Se extrae antes de
# las equivalencias: «en dólares» no es el concepto «tipo de cambio».
_QUERY_ME_RE = re.compile(r"\b(en|de)\s+(dolares|moneda extranjera|me)\b|\bmoneda extranjera\b")
_QUERY_MN_RE = re.compile(r"\b(en|de)\s+(soles|moneda nacional|mn)\b|\bmoneda nacional\b")


_EXCLUDES_RE = re.compile(r"\b(sin|excluye|excluido|excluyendo)\b")
_BASE_INDEX_RE = re.compile(r"=\s*100|\bbase\s*(19|20)\d\d")


@lru_cache(maxsize=8192)
def _is_base_index(text: str) -> bool:
    """«(índice 2007 = 100)», «(Índice Dic.2021=100)», «(base 2009 = 100)»."""
    return bool(_BASE_INDEX_RE.search(text))


def _build_index(catalog) -> RankerIndex:
    alias_pats = _department_aliases()
    features: dict[str, SeriesFeatures] = {}
    postings: dict[str, set[str]] = defaultdict(set)
    df: Counter = Counter()
    by_group: dict[str, list[str]] = defaultdict(list)
    names_by_group: dict[tuple[str, str], list[str]] = defaultdict(list)
    raw: dict[str, tuple] = {}

    for meta in catalog.iter_series():
        raw_name = _split_raw_name(meta)
        group_key = norm(meta.group)
        by_group[group_key].append(meta.code)
        names_by_group[(group_key, meta.frequency)].append(norm(raw_name))
        raw[meta.code] = (meta, raw_name, group_key)

    order: dict[str, int] = {}
    for codes in by_group.values():
        codes.sort()
        for i, c in enumerate(codes):
            order[c] = i
    for names in names_by_group.values():
        names.sort()

    @lru_cache(maxsize=4096)
    def _depts_in(text: str) -> frozenset[str]:
        return frozenset(c for c, pat in alias_pats if pat.search(text))

    latest_end = 0
    for code, (meta, raw_name, group_key) in raw.items():
        name_n = norm(raw_name)
        parens = " ".join(_PAREN_RE.findall(name_n))
        bare = _PAREN_RE.sub(" ", name_n)
        depts = (_depts_in(name_n) | _depts_in(group_key)) if meta.is_regional else frozenset()
        siblings = names_by_group[(group_key, meta.frequency)]
        prefix = name_n + " -"
        i = bisect_left(siblings, prefix)
        children = 0
        while i < len(siblings) and siblings[i].startswith(prefix):
            children += 1
            i += 1
        end = _month_index(meta.date_end, end=True)
        latest_end = max(latest_end, end)
        f = SeriesFeatures(
            code=code,
            raw_name=raw_name,
            head=bare.split(" - ", 1)[0].strip(),
            name_toks=token_set(bare),
            paren_toks=token_set(parens),
            group_toks=token_set(meta.group),
            group_head_toks=token_set(re.split(r" - |\(|:", group_key, maxsplit=1)[0]),
            cat_toks=token_set(meta.category_label),
            desc_toks=token_set(meta.description) if meta.description else frozenset(),
            frequency=meta.frequency,
            start=_month_index(meta.date_start, end=False),
            end=end,
            discontinued="descontinuad" in name_n or "descontinuad" in group_key,
            regional=meta.is_regional,
            departments=depts,
            value_kind=meta.value_kind,
            is_base_index=_is_base_index(name_n) or _is_base_index(group_key),
            children=children,
            order=order[code],
            excludes=bool(_EXCLUDES_RE.search(bare)),
            currency=_currency_of(f"{name_n} {group_key}"),
            share=bool(_SHARE_RE.search(f"{name_n} {group_key}")),
            measure=_measure_of(f"{name_n} {group_key}"),
        )
        features[code] = f
        all_toks = f.name_toks | f.paren_toks | f.group_toks | f.cat_toks
        for tok in all_toks:
            postings[tok].add(code)
        df.update(all_toks)

    prefix_map: dict[str, set[str]] = defaultdict(set)
    for tok in postings:
        if len(tok) >= 5:
            prefix_map[tok[:5]].add(tok)

    group_common: dict[str, frozenset[str]] = {}
    for group_key, codes in by_group.items():
        if len(codes) < 3:
            continue
        counts: Counter = Counter()
        for c in codes:
            counts.update(features[c].name_toks)
        need = max(4, 0.8 * len(codes))
        common = frozenset(t for t, n in counts.items() if n >= need)
        if common:
            group_common[group_key] = common

    by_name: Counter = Counter()
    by_variant: Counter = Counter()
    unit_of: dict[str, frozenset[str]] = {}
    for code, f in features.items():
        group_parens = token_set(" ".join(_PAREN_RE.findall(raw[code][2])))
        unit_of[code] = f.paren_toks | group_parens
        by_name[f.name_toks] += 1
        by_variant[(f.name_toks, unit_of[code])] += 1
    variant_share = {
        code: by_variant[(f.name_toks, unit_of[code])] / by_name[f.name_toks]
        for code, f in features.items()
        if unit_of[code] and by_name[f.name_toks] >= 2
    }

    # Frases del catálogo: pares de palabras contiguas (sin vacías) en nombres y grupos.
    # Permiten tratar «reservas internacionales netas» como UN concepto sin listarlo.
    bigrams: set[tuple[str, str]] = set()
    seen_texts: set[str] = set()
    for meta, raw_name, group_key in raw.values():
        for text in (raw_name, meta.group):
            if text in seen_texts:
                continue
            seen_texts.add(text)
            for chunk in re.split(r"[-(),:/]", norm(text)):
                toks = tokens(chunk)
                bigrams.update(zip(toks, toks[1:]))

    # Familias regionales: mismas series en distintos departamentos (columna Geografía=RE).
    families: dict[tuple[str, str, str], dict[str, str]] = defaultdict(dict)
    family_of: dict[str, tuple[str, str, str]] = {}
    regional_by_dept: dict[str, list[str]] = defaultdict(list)
    for code, f in features.items():
        if not f.regional:
            continue
        meta = raw[code][0]
        name_key = _strip_departments(f.raw_name, f.departments, alias_pats)
        if not f.departments:
            # «Cobre - Total (tm.f)» es el agregado de la familia «Cobre - <Depto>».
            name_key = re.sub(r"\s+", " ", re.sub(r"\btotal(es)?\b", " ", name_key)).strip(" -")
            name_key = re.sub(r"\s*-\s*(?=\()", " - ", name_key)
        key = (
            _strip_departments(meta.group, f.departments, alias_pats),
            name_key,
            f.frequency,
        )
        family_of[code] = key
        if len(f.departments) == 1:
            dept = next(iter(f.departments))
            families[key].setdefault(dept, code)
            regional_by_dept[dept].append(code)
        elif not f.departments:
            families[key].setdefault("", code)  # «Total» u otro agregado de la familia

    return RankerIndex(
        features=features,
        postings=dict(postings),
        prefix=dict(prefix_map),
        df=df,
        n=len(features),
        latest_end=latest_end,
        by_group=dict(by_group),
        families=dict(families),
        family_of=family_of,
        regional_by_dept=dict(regional_by_dept),
        bigrams=frozenset(bigrams),
        variant_share=variant_share,
        group_common={
            code: group_common[raw[code][2]] for code in features if raw[code][2] in group_common
        },
    )


_index_lock = threading.Lock()
_index_cache: dict[int, RankerIndex] = {}
_popularity: dict[str, int] = {}


def get_index(catalog=None) -> RankerIndex:
    """Índice del catálogo vigente (se construye una vez por instancia de catálogo)."""
    if catalog is None:
        from app.catalog.metadata_catalog import get_catalog

        catalog = get_catalog()
    key = id(catalog)
    idx = _index_cache.get(key)
    if idx is None:
        with _index_lock:
            idx = _index_cache.get(key)
            if idx is None:
                _index_cache.clear()
                idx = _build_index(catalog)
                idx.popularity = dict(_popularity)
                _index_cache[key] = idx
    return idx


def set_popularity(counts: dict[str, int]) -> None:
    """Popularidad real (consultas por serie) para desempatar; vacía = sin efecto."""
    global _popularity
    _popularity = {str(k).upper(): int(v) for k, v in (counts or {}).items() if v}
    for idx in _index_cache.values():
        idx.popularity = dict(_popularity)


def popularity_enabled() -> bool:
    return os.getenv("NLQ_POPULARITY_PRIOR", "1").lower() not in ("0", "false", "no")


# ---------------------------------------------------------------------------
# Intención de la consulta
# ---------------------------------------------------------------------------


@dataclass
class ConceptGroup:
    text: str  # forma original (normalizada)
    alternatives: list[tuple[str, ...]]  # cada alternativa: raíces que deben aparecer juntas
    weight: float = 1.0


@dataclass
class QueryIntent:
    text: str
    groups: list[ConceptGroup]
    frequency: Optional[str] = None
    wants_pct: bool = False
    wants_annual_pct: bool = False
    wants_index: bool = False
    departments: list[str] = field(default_factory=list)
    wants_regional_breakdown: bool = False
    period: Optional[tuple[str, str]] = None
    foreign: bool = False  # la consulta nombra otro país
    excludes: bool = False  # la consulta pide una serie «sin …»
    currency: str = ""  # "MN" / "ME" si la consulta fija la moneda
    wants_share: bool = False  # pide estructura/participación
    measure: str = ""  # «valor» o «volumen» pedidos explícitamente

    @property
    def content(self) -> list[str]:
        return [g.text for g in self.groups]


_REGIONAL_BREAKDOWN_RE = re.compile(
    r"\b(por|entre|segun|cada)\s+(los\s+|las\s+)?(departamentos?|regiones?|regionez|"
    r"regioon|region)\b|\bregional(es)?\b|\bdepartamental(es)?\b|\bdesagregad"
)


# «primer trimestre», «segundo semestre», «1er trimestre», «III trimestre»: es un periodo
# (lo resuelve el detector de fechas), no una preferencia de frecuencia ni un concepto
# («primer» casaba con la categoría «Primera centuria independiente»).
_ORDINAL_PERIOD_RE = re.compile(
    r"\b(primer|primero|primera|segundo|segunda|tercer|tercero|tercera|cuarto|cuarta|"
    r"1er|1ro|2do|3er|3ro|4to|[1-4]|i{1,3}|iv)\s+(trimestre|semestre|mitad)\b"
)


# «a fines de 2023», «al cierre de», «a inicios del año»: marcas de momento del periodo.
_PERIOD_POINT_RE = re.compile(
    # Sin «fin» a secas: «a fin de periodo» es la variante de la serie, no un momento.
    r"\b(a|al|hacia|para|desde|hasta)\s+(fines|finales|cierre|inicios|comienzos|"
    r"principios|mediados)\b(\s+del?)?"
)


def _remove_dates(q: str) -> str:
    q = _ORDINAL_PERIOD_RE.sub(" ", q)
    q = _PERIOD_POINT_RE.sub(" ", q)
    # «la última semana», «este mes», «lo que va del año»: periodo relativo.
    q = re.sub(
        r"\b(ultim[oa]s?|est[ea]|pasad[oa])\s+(semanas?|mes|ano|trimestre|semestre)\b"
        r"|\blo que va del?\s+(ano|mes)\b", " ", q,
    )
    q = re.sub(r"\b(19|20)\d{2}\b", " ", q)
    return re.sub(r"\bultim[oa]s?\s+(\d+|[a-z]+)\s*(anos?|meses?|dias?|trimestres?)\b", " ", q)


def _names_foreign_country(q: str) -> bool:
    """True si la consulta nombra otro país o región (vocabulario de la guardia)."""
    try:
        from app.nlq.domain_guard import _FOREIGN_RE

        return any(p.search(q) for p, _country in _FOREIGN_RE)
    except Exception:
        return False


def _remove_government(q: str) -> str:
    """Quita la referencia a un gobierno («durante el gobierno de Humala»): es un
    periodo (lo resuelve el detector de fechas), no un concepto del catálogo."""
    try:
        from app.nlq.query_planner import _governments
    except Exception:
        return q
    for keys, _start, _end, _name in _governments():
        for k in keys:
            if k:
                q = re.sub(rf"\b{re.escape(k)}\b", " ", q)
    return re.sub(r"\b(gobierno|mandato|presidencia|gestion|administracion)\s+(de|del)?\b", " ", q)


def parse_query(query: str, *, period: Optional[tuple[str, str]] = None) -> QueryIntent:
    """Descompone la consulta en grupos de conceptos y preferencias (O(longitud))."""
    voc = vocabulary()
    try:
        from app.nlq.typos import correct_query_typos

        corrected = correct_query_typos(query)
    except Exception:
        corrected = query
    q = norm(corrected)
    q0 = q
    q = re.sub(r"[¿?¡!.,;:()\"'«»]", " ", q)

    wants_annual_pct = any(re.search(p, q) for p in _ANNUAL_PCT_PATTERNS)
    try:
        from app.nlq.geography import detect_departments

        depts = detect_departments(query)
    except Exception:
        depts = []
    regional = bool(_REGIONAL_BREAKDOWN_RE.search(q))
    q = _REGIONAL_BREAKDOWN_RE.sub(" ", q)
    q = re.sub(r"\b(12|doce) meses\b|\binteranual\b|\banualizada\b", " ", q)
    q = _remove_dates(q)
    q = _remove_government(q)
    currency = "ME" if _QUERY_ME_RE.search(q) else "MN" if _QUERY_MN_RE.search(q) else ""
    q = _QUERY_MN_RE.sub(" ", _QUERY_ME_RE.sub(" ", q))
    for phrase in voc.generic_phrases:
        q = re.sub(rf"\b{re.escape(phrase)}\b", " ", q)
    targets: list[str] = []
    for pattern, target in voc.equivalences:
        if pattern.search(q):
            q = pattern.sub(f" {target} ", q)
            if " " in target:
                targets.append(target)

    groups: list[ConceptGroup] = []
    frequency: Optional[str] = None
    wants_pct = False
    wants_index = False

    # 1) Frases (con sinónimo o destino de una equivalencia), las más largas primero:
    #    un solo concepto cada una («tipo de cambio», no «tipo» + «cambio»).
    phrases = {p for p in voc.synonyms if " " in p} | set(targets)
    for phrase in sorted(phrases, key=len, reverse=True):
        if re.search(rf"\b{re.escape(phrase)}\b", q):
            alts = [tuple(tokens(phrase))] + [tuple(tokens(s)) for s in voc.synonyms.get(phrase, ())]
            groups.append(ConceptGroup(text=phrase, alternatives=[a for a in alts if a]))
            q = re.sub(rf"\b{re.escape(phrase)}\b", " ", q)

    # 2) Palabras sueltas.
    singles: list[tuple[str, str]] = []
    for raw_tok in _TOKEN_RE.findall(q):
        if raw_tok in _STOPWORDS or raw_tok in _MONTHS or raw_tok.isdigit():
            continue
        if raw_tok in _FREQ_WORDS:
            frequency = frequency or _FREQ_WORDS[raw_tok]
            continue
        if raw_tok in _PCT_WORDS:
            wants_pct = True
            continue
        if raw_tok in _INDEX_WORDS and not groups:
            # «índice» como palabra suelta al inicio («índice de precios» ya es frase).
            wants_index = True
        tok = stem(raw_tok)
        if raw_tok in voc.generic or tok in voc.generic:
            continue
        if depts and _is_department_word(raw_tok, depts):
            continue
        if any(s[1] == tok for s in singles) or any(g.alternatives[0] == (tok,) for g in groups):
            continue
        singles.append((raw_tok, tok))

    # 3) Palabras contiguas que el catálogo usa como frase → un solo concepto
    #    («reservas internacionales netas», «tasa de referencia»). Las que tienen
    #    sinónimos se dejan sueltas para no perder sus alternativas.
    bigrams = get_index().bigrams
    i = 0
    while i < len(singles):
        j = i
        while (
            j + 1 < len(singles)
            and (singles[j][1], singles[j + 1][1]) in bigrams
            and singles[j][0] not in voc.synonyms
            and singles[j + 1][0] not in voc.synonyms
        ):
            j += 1
        if j > i:
            run = singles[i : j + 1]
            groups.append(ConceptGroup(
                text=" ".join(r[0] for r in run),
                alternatives=[tuple(r[1] for r in run)],
            ))
        else:
            raw_tok, tok = singles[i]
            alts = [(tok,)] + [tuple(tokens(s)) for s in voc.synonyms.get(raw_tok, ())]
            groups.append(ConceptGroup(text=raw_tok, alternatives=[a for a in alts if a]))
        i = j + 1

    if frequency == "anual" and wants_annual_pct:
        # «inflación anual»: variación a 12 meses, no necesariamente frecuencia anual.
        frequency = None
    if frequency == "mensual" and not wants_annual_pct:
        wants_pct = wants_pct or False
    # «nivel del índice de precios»: el nivel (índice base), no la variación.
    if not (wants_pct or wants_annual_pct) and re.search(r"\bnivel(es)?\b", q0):
        wants_index = True
    return QueryIntent(
        text=query,
        groups=groups,
        frequency=frequency,
        wants_pct=wants_pct or wants_annual_pct,
        wants_annual_pct=wants_annual_pct,
        wants_index=wants_index,
        departments=list(depts),
        wants_regional_breakdown=regional,
        foreign=_names_foreign_country(q0),
        excludes=bool(_EXCLUDES_RE.search(q0)),
        currency=currency,
        wants_share=bool(_SHARE_QUERY_RE.search(q0)),
        measure=next((m for m, pat in _MEASURE_RES if m != "precio" and pat.search(q0)), ""),
        period=period,
    )


def _is_department_word(tok: str, depts: list[str]) -> bool:
    try:
        from app.nlq.geography import department_alias_words

        return tok in department_alias_words(depts)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Puntaje
# ---------------------------------------------------------------------------

# Pesos por campo donde aparece un concepto. El BCRP suele poner el concepto en el
# GRUPO («Tipo de cambio - promedio del periodo») y la variante en el NOMBRE
# («Interbancario - Promedio»): por eso el grupo pesa casi como el nombre y, además, se
# premia que el concepto aparezca en varios campos a la vez («saliencia»).
_W_NAME, _W_PAREN, _W_GROUP, _W_CAT, _W_DESC = 1.0, 0.6, 0.8, 0.6, 0.2
_MAX_SALIENCE = 1.4
_RATE_CATEGORY = token_set("Tasas de interés")
_STALE_YEARS = 15
CONFIDENT_COVERAGE = 0.6


@dataclass
class RankedSeries:
    code: str
    score: float
    coverage: float
    name_hits: int
    explain: dict = field(default_factory=dict)

    def as_candidate(self) -> dict:
        from app.catalog.metadata_catalog import get_catalog

        meta = get_catalog().get(self.code)
        row = meta.to_api_dict() if meta else {"code": self.code}
        row["ranker_score"] = round(self.score, 4)
        row["ranker_coverage"] = round(self.coverage, 3)
        return row


def _expand(idx: RankerIndex, tok: str) -> set[str]:
    """Raíces del vocabulario equivalentes a ``tok`` (igual o prefijo común casi total:
    «minero»≈«mineria», «credito»≈«crediticio»; no «producto»≈«produccion»)."""
    out = {tok} if tok in idx.postings else set()
    if len(tok) >= 5:
        for cand in idx.prefix.get(tok[:5], ()):
            if cand == tok:
                continue
            if abs(len(tok) - len(cand)) > 2:
                continue
            common = len(os_commonprefix(tok, cand))
            if common >= 5 and common >= min(len(tok), len(cand)) - 1:
                out.add(cand)
    if not out and len(tok) >= 7:
        # Typo de una palabra del catálogo («internasionales» → «internacionales»):
        # misma raíz inicial y a 1-2 ediciones (solo palabras largas).
        from app.nlq.domain_guard import _osa_distance

        max_edits = 2 if len(tok) >= 10 else 1
        for cand in idx.prefix.get(tok[:5], ()):
            if abs(len(cand) - len(tok)) <= max_edits and _osa_distance(tok, cand) <= max_edits:
                out.add(cand)
    return out


def os_commonprefix(a: str, b: str) -> str:
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return a[:i]


@dataclass
class _GroupMatcher:
    group: ConceptGroup
    alts: list[list[set[str]]]  # alternativa → por raíz, conjunto de raíces equivalentes
    weight: float


def _matchers(idx: RankerIndex, intent: QueryIntent) -> list[_GroupMatcher]:
    out: list[_GroupMatcher] = []
    for g in intent.groups:
        alts = [[_expand(idx, t) | {t} for t in alt] for alt in g.alternatives]
        known = [t for alt in alts for s in alt for t in s if t in idx.postings]
        # idf del grupo: el término más informativo conocido; si nada del grupo existe en
        # el catálogo, idf alto (lo pedido no está → baja la cobertura de todas).
        weight = max((idx.idf(t) for t in known), default=math.log(1.0 + idx.n))
        out.append(_GroupMatcher(group=g, alts=alts, weight=weight * g.weight))
    return out


_FIELD_WEIGHTS = (_W_NAME, _W_PAREN, _W_GROUP, _W_CAT, _W_DESC)


_PARTIAL_PHRASE = 0.5


def _alt_cov(alt: list[set[str]], fields: tuple[frozenset[str], ...]) -> tuple[float, set[str]]:
    """(cobertura, palabras del nombre explicadas) de una alternativa: cada raíz aporta
    el peso del mejor campo donde aparece (promedio). Si falta alguna raíz de una frase,
    la alternativa vale solo una fracción (``_PARTIAL_PHRASE``) de lo encontrado."""
    cov = 0.0
    used: set[str] = set()
    missing = 0
    for opts in alt:
        best = 0.0
        for fw, fld in zip(_FIELD_WEIGHTS, fields):
            if fw > best and opts & fld:
                best = fw
        if best == 0.0:
            missing += 1
            continue
        cov += best
        used |= opts & fields[0]
    n = max(1, len(alt))
    if missing:
        if missing == n or n == 1:
            return 0.0, set()
        return _PARTIAL_PHRASE * cov / n, used
    return cov / n, used


def _alt_in(alt: list[set[str]], fld: frozenset[str]) -> bool:
    return all(opts & fld for opts in alt)


def _alt_equals(alt: list[set[str]], fld: frozenset[str]) -> bool:
    """La alternativa ES el campo (mismas palabras): la serie se llama así."""
    return bool(fld) and len(fld) <= len(alt) and _alt_in(alt, fld)


def score_series(
    idx: RankerIndex,
    f: SeriesFeatures,
    intent: QueryIntent,
    matchers: list[_GroupMatcher],
    *,
    retrieval_rank: Optional[int] = None,
) -> RankedSeries:
    voc = vocabulary()
    fields = (f.name_toks, f.paren_toks, f.group_toks, f.cat_toks, f.desc_toks)
    total_w = sum(m.weight for m in matchers) or 1.0
    got_cov = 0.0
    got_sal = 0.0
    name_hits = 0
    used_name: set[str] = set()
    head_toks = token_set(f.head)
    bare_name = f.name_toks - voc.aggregate_markers
    group_head = f.group_head_toks
    exact = 0.0
    for m in matchers:
        best_cov = 0.0
        sal = 0.0
        hit_fields = [False] * len(fields)
        g_exact = 0.0
        for alt in m.alts:
            c, used = _alt_cov(alt, fields)
            if c <= 0:
                continue
            best_cov = max(best_cov, c)
            used_name |= used
            for i, fld in enumerate(fields):
                if not hit_fields[i] and _alt_in(alt, fld):
                    hit_fields[i] = True
            # Exactitud: la serie (o su grupo/categoría) se LLAMA como el concepto.
            if _alt_equals(alt, bare_name):
                g_exact = max(g_exact, 0.14)
            elif _alt_equals(alt, head_toks):
                g_exact = max(g_exact, 0.1)
            if _alt_equals(alt, group_head):
                g_exact = max(g_exact, 0.06)
            elif _alt_equals(alt, f.cat_toks):
                g_exact = max(g_exact, 0.04)
        sal = sum(w for w, hit in zip(_FIELD_WEIGHTS, hit_fields) if hit) or best_cov
        got_cov += best_cov * m.weight
        got_sal += min(_MAX_SALIENCE, sal) * m.weight
        exact += g_exact * m.weight
        if best_cov >= _W_NAME - 1e-9:
            name_hits += 1
    coverage = got_cov / total_w
    salience = got_sal / total_w
    exact /= total_w
    explain: dict = {
        "coverage": round(coverage, 3), "salience": round(salience, 3), "exact": round(exact, 3),
    }

    score = 0.6 * coverage + 0.3 * salience + exact
    # Especificidad: palabras del nombre que la consulta no pidió (sub-ítems).
    family_words = idx.group_common.get(f.code, frozenset())
    extra = [
        t for t in f.name_toks
        if t not in used_name and t not in voc.aggregate_markers and t not in voc.generic
        and t not in family_words and not t.isdigit() and len(t) > 2
    ]
    if f.departments:
        # El departamento de una serie regional no es un sub-ítem.
        dept_words = _dept_tokens(tuple(sorted(f.departments)))
        extra = [t for t in extra if t not in dept_words]
    score -= min(0.32, 0.045 * len(extra))
    # Lo mismo, más leve, para el tema del grupo («Exportaciones de productos
    # tradicionales (precios)» no responde a «precio del cobre» tanto como una cotización).
    query_toks = {t for m in matchers for alt in m.alts for opts in alt for t in opts}
    extra_group = [
        t for t in f.group_head_toks - query_toks
        if t not in voc.aggregate_markers and len(t) > 2 and not t.isdigit()
    ]
    score -= min(0.04, 0.012 * len(extra_group))
    # Agregado con sub-ítems («Tasa de desempleo» frente a «… - Hombre»).
    if f.children:
        score += min(0.08, 0.03 * math.log1p(f.children))
    if (f.name_toks | f.paren_toks) & voc.aggregate_markers:
        score += 0.02
    if "total" in f.group_toks:  # «Expectativas empresariales totales»
        score += 0.02
    # «sin …» en el nombre y no en la consulta (o al revés): otra lectura del concepto.
    if f.excludes != intent.excludes:
        score -= 0.06
    # Moneda: la pedida suma; la otra resta. Sin moneda pedida, una serie de una sola
    # moneda es un sub-ítem del total («crédito al sector privado» → el total).
    if intent.currency:
        if f.currency == intent.currency:
            score += 0.12
        elif f.currency:
            score -= 0.2
        else:
            score -= 0.05
    elif f.currency:
        score -= 0.07
    if f.share and not intent.wants_share:
        score -= 0.08
    # Variantes de tratamiento o de medida que la consulta no pidió: serie
    # desestacionalizada; tasa de interés de un producto («crédito hipotecario» pide el
    # saldo, no su tasa: la categoría «Tasas de interés» es otra lectura).
    if "desestacionalizad" in f"{f.raw_name} {' '.join(f.group_toks)}".lower() and not (
        "desestacionaliz" in intent.text.lower()
    ):
        score -= 0.15
    if f.cat_toks == _RATE_CATEGORY and not (query_toks & _RATE_CATEGORY):
        score -= 0.1
    # «valor de las exportaciones de cobre»: la variante en valores, no precio/volumen.
    if intent.measure and f.measure:
        score += 0.04 if f.measure == intent.measure else -0.05

    # Frecuencia.
    if intent.frequency:
        score += 0.12 if f.frequency == intent.frequency else -0.12
    else:
        score -= {0: 0.0, 1: 0.1, 2: 0.2, 3: 0.2}.get(_FREQ_ORDER.get(f.frequency, 4), 0.2)

    # Vigencia relativa al corte del catálogo y cobertura del periodo pedido.
    if intent.period:
        p0, p1 = ym_to_index(intent.period[0]), ym_to_index(intent.period[1])
        # Los metadatos tienen un corte: una serie vigente a esa fecha cubre también un
        # periodo posterior («últimos seis meses»); no se prefiere por ello una diaria.
        p0 = min(p0, idx.latest_end - 12) if p0 else p0
        if f.end and p0 and f.end < p0 or f.start and p1 and f.start > p1:
            score -= 0.6
    lag_years = max(0, idx.latest_end - f.end) / 12 if f.end else 30
    score -= min(0.35, 0.025 * lag_years)
    if lag_years > _STALE_YEARS and not intent.period:
        # Serie histórica (terminó hace décadas: «Ingresos fiscales, 1883-1888») ante una
        # consulta sin periodo: no es la referencia de un concepto vigente.
        score -= 0.4
    if f.discontinued:
        score -= 0.15
    if f.start and f.end and f.end > f.start:
        score += 0.015 * math.log1p((f.end - f.start) / 12)

    # Tipo de valor.
    is_pct = f.value_kind in ("monthly_pct", "annual_pct", "cumulative_pct")
    if intent.wants_annual_pct:
        score += 0.16 if f.value_kind == "annual_pct" else (0.0 if is_pct else -0.06)
    elif intent.wants_pct:
        score += 0.1 if is_pct else -0.05
    elif intent.wants_index:
        score += 0.08 if f.is_base_index else (-0.06 if is_pct else 0.0)
    else:
        if f.is_base_index:
            score -= 0.05
        if f.value_kind == "cumulative_pct":
            score -= 0.04
        elif f.value_kind == "annual_pct":
            score -= 0.01

    # Geografía (columna «Geografía» del CSV + departamentos del nombre).
    if intent.departments:
        wanted = set(intent.departments)
        if f.departments & wanted:
            score += 0.3
        elif f.regional and f.departments:
            score -= 0.6
    elif f.regional:
        if intent.wants_regional_breakdown:
            score += 0.15
        elif not _is_family_total(idx, f):
            # Serie regional ante una consulta sin geografía: se prefiere la nacional.
            # Solo el agregado («Total») de una familia con varios departamentos vale
            # como dato nacional.
            score -= 0.18

    # País propio: entre variantes por país («EMBIG - Perú», «… - Argentina»), la del
    # Perú responde a una consulta que no nombra otro país (catálogo del BCRP).
    if voc.home_country and voc.home_country in f.name_toks and not intent.foreign:
        score += 0.08
    # Variante de consenso (unidad/moneda con que el catálogo publica más ese nombre).
    score += 0.03 * idx.variant_share.get(f.code, 0.0)
    if retrieval_rank is not None:
        score += 0.04 / (1.0 + retrieval_rank / 5.0)
    if idx.popularity and popularity_enabled():
        top = max(idx.popularity.values())
        score += 0.03 * math.log1p(idx.popularity.get(f.code, 0)) / math.log1p(top)
    # Desempate determinista: orden de publicación dentro del grupo.
    score -= 0.0005 * min(f.order, 200)
    explain["extra"] = len(extra)
    return RankedSeries(code=f.code, score=score, coverage=coverage, name_hits=name_hits, explain=explain)


def _is_family_total(idx: RankerIndex, f: SeriesFeatures) -> bool:
    if f.departments:
        return False
    key = idx.family_of.get(f.code)
    members = idx.families.get(key, {}) if key else {}
    return members.get("") == f.code and len([d for d in members if d]) >= 2


@lru_cache(maxsize=256)
def _dept_tokens(depts: tuple[str, ...]) -> frozenset[str]:
    out: set[str] = set()
    for d in depts:
        out.update(tokens(d))
    return frozenset(out)


def _group_codes(idx: RankerIndex, m: _GroupMatcher) -> set[str]:
    """Series que contienen el concepto (alguna alternativa completa), vía listas invertidas."""
    out: set[str] = set()
    for alt in m.alts:
        acc: Optional[set[str]] = None
        for opts in alt:
            hit: set[str] = set()
            for t in opts:
                hit |= idx.postings.get(t, set())
            acc = hit if acc is None else acc & hit
            if not acc:
                break
        if acc:
            out |= acc
    return out


# Margen de la poda previa: se puntúan en detalle solo las candidatas cuya cobertura
# aproximada (por listas invertidas) está a menos de este margen de la mejor.
_PRUNE_MARGIN = 0.4


def _candidate_codes(idx: RankerIndex, matchers: list[_GroupMatcher]) -> set[str]:
    total = sum(m.weight for m in matchers) or 1.0
    quick: Counter = Counter()
    for m in matchers:
        for code in _group_codes(idx, m):
            quick[code] += m.weight / total
    if not quick:
        return set()
    best = max(quick.values())
    return {c for c, v in quick.items() if v >= best - _PRUNE_MARGIN}


def rank(
    query: str,
    *,
    limit: int = 10,
    retrieval: Optional[list[str]] = None,
    intent: Optional[QueryIntent] = None,
    period: Optional[tuple[str, str]] = None,
    restrict: Optional[Iterable[str]] = None,
) -> list[RankedSeries]:
    """Series del catálogo ordenadas por pertinencia para ``query``.

    ``retrieval``: códigos de la recuperación híbrida (BM25/denso) en orden; suman un
    bono pequeño y amplían las candidatas. ``restrict``: limita a esos códigos.
    """
    idx = get_index()
    intent = intent or parse_query(query, period=period)
    if not intent.groups:
        return []
    matchers = _matchers(idx, intent)
    pos = {c.upper(): i for i, c in enumerate(retrieval or [])}
    candidates = _candidate_codes(idx, matchers) | set(pos)
    if restrict is not None:
        candidates &= {c.upper() for c in restrict}
    out = []
    for code in candidates:
        f = idx.features.get(code)
        if f is None:
            continue
        out.append(score_series(idx, f, intent, matchers, retrieval_rank=pos.get(code)))
    if intent.frequency and out:
        _align_with_reference_variant(idx, intent, matchers, out, pos)
    out.sort(key=lambda r: (-r.score, r.code))
    return out[:limit]


def _align_with_reference_variant(
    idx: RankerIndex, intent: QueryIntent, matchers: list[_GroupMatcher],
    out: list[RankedSeries], pos: dict[str, int],
) -> None:
    """Con una frecuencia pedida («tipo de cambio diario»), la serie de esa frecuencia
    debe ser la MISMA variante que la referencia sin frecuencia («Interbancario»), no
    otra variante del concepto («TC 11:00 AM»): se premian las que comparten las
    palabras propias de la referencia."""
    from dataclasses import replace

    base_intent = replace(intent, frequency=None)
    base = max(
        (score_series(idx, idx.features[r.code], base_intent, matchers, retrieval_rank=pos.get(r.code))
         for r in out),
        key=lambda r: (r.score, r.code),
    )
    fb = idx.features[base.code]
    if fb.frequency == intent.frequency:
        return
    qt = {t for m in matchers for alt in m.alts for opts in alt for t in opts}
    words = _residual(fb, qt)
    if not words:
        return
    for r in out:
        if _residual(idx.features[r.code], qt) & words:
            r.score += 0.05


def is_confident(r: Optional[RankedSeries]) -> bool:
    return r is not None and r.coverage >= CONFIDENT_COVERAGE and r.score > 0.2


def _residual(f: SeriesFeatures, query_toks: set[str]) -> frozenset[str]:
    """Palabras del nombre que la consulta no explica (qué variante concreta es)."""
    voc = vocabulary()
    dept_words = _dept_tokens(tuple(sorted(f.departments))) if f.departments else frozenset()
    return frozenset(
        t for t in f.name_toks
        if t not in query_toks and t not in voc.aggregate_markers and t not in dept_words
        and len(t) > 2 and not t.isdigit()
    )


def query_tokens(idx: RankerIndex, intent: QueryIntent) -> set[str]:
    """Todas las raíces (con equivalentes) que la consulta explica."""
    return {t for m in _matchers(idx, intent) for alt in m.alts for opts in alt for t in opts}


def _same_reading(idx: RankerIndex, a: str, b: str, query_toks: set[str] | None = None) -> bool:
    """Dos series son la MISMA lectura de la consulta si son variantes de un indicador
    de la misma categoría: una de las dos es la versión genérica (su nombre no añade
    nada a lo pedido: «IPC» frente a «IPC Subyacente», «Exportaciones» frente a «Total
    Exportaciones») o ambas añaden lo mismo (otra frecuencia, moneda o tipo de valor).
    «Tasa de interés legal» frente a «Tasa interbancaria» son lecturas distintas."""
    fa, fb = idx.features.get(a), idx.features.get(b)
    if fa is None or fb is None:
        return False
    if fa.cat_toks != fb.cat_toks:
        return False
    qt = query_toks or set()
    ra, rb = _residual(fa, qt), _residual(fb, qt)
    return not ra or not rb or ra == rb


# Margen mínimo entre la mejor serie y la mejor de OTRA lectura para considerar que la
# consulta tiene una lectura dominante (si no, conviene preguntar o dejar decidir al LLM).
DOMINANCE_MARGIN = 0.08
# Exactitud mínima (nombre, sujeto del nombre o tema del grupo iguales a lo pedido).
EXACT_DOMINANT = 0.05


def dominant_reading(query: str, **kw) -> Optional[RankedSeries]:
    """Serie de referencia si la consulta tiene UNA lectura clara en el catálogo.

    «dólar» → tipo de cambio (sus variantes compra/venta/fin de periodo son la misma
    lectura); «tasas de interés» → None (referencia, activas, pasivas… compiten).
    """
    idx = get_index()
    intent = kw.pop("intent", None) or parse_query(query, period=kw.get("period"))
    ranked = rank(query, limit=40, intent=intent, **kw)
    if not ranked or not is_confident(ranked[0]):
        return None
    qt = query_tokens(idx, intent)
    top = ranked[0]
    # Hay una serie (o un grupo del catálogo) que SE LLAMA como lo pedido: «PBI»,
    # «Exportaciones», «Tipo de cambio - …». Es la lectura dominante.
    if top.explain.get("exact", 0.0) >= EXACT_DOMINANT:
        return top
    rival = next((r for r in ranked[1:] if not _same_reading(idx, top.code, r.code, qt)), None)
    if rival is not None and top.score - rival.score < DOMINANCE_MARGIN:
        return None
    return top


def reference_series(query: str, **kw) -> Optional[RankedSeries]:
    """La serie de referencia para ``query`` o None si ninguna la cubre con confianza."""
    ranked = rank(query, limit=1, **kw)
    top = ranked[0] if ranked else None
    return top if is_confident(top) else None


# ---------------------------------------------------------------------------
# Varios conceptos en una consulta («PBI y tasa de desempleo»)
# ---------------------------------------------------------------------------

_SPLIT_RE = re.compile(
    r"\s*(?:,|;|\by\b|\be\b|\bvs\.?\b|\bversus\b|\bfrente a(?:l)?\b|\bcontra\b|"
    r"\bcon (?:el|la|los|las)\b|\bcomparad[oa] con\b|\bante\b|\brespecto (?:a|al|de|del)\b|"
    r"\ben relacion (?:a|al|con)\b)\s*"
)


def resolve_concepts(
    query: str,
    *,
    period: Optional[tuple[str, str]] = None,
    max_concepts: int = 6,
    retrieval: Optional[list[str]] = None,
) -> list[RankedSeries]:
    """Una serie de referencia por concepto nombrado.

    Primero se intenta la consulta completa: si una sola serie la cubre casi entera
    («inflación sin alimentos y energía») es UN concepto. Si no, se separa por
    conjunciones/comparaciones y cada tramo debe resolverse con confianza.
    """
    whole_intent = parse_query(query, period=period)
    whole = rank(query, limit=1, intent=whole_intent, retrieval=retrieval)
    top = whole[0] if whole else None
    if top is not None and top.coverage >= 0.9 and is_confident(top):
        return [_tag(top, query)]
    fallback = [_tag(top, query)] if is_confident(top) else []
    idx = get_index()
    parts = [p.strip() for p in _SPLIT_RE.split(norm(query)) if p and p.strip()]
    if len(parts) >= 2:
        picked: list[RankedSeries] = []
        for part in parts:
            intent = parse_query(part, period=period)
            if not any(_in_catalog(idx, g) for g in intent.groups):
                continue  # tramo sin conceptos del catálogo («… frente al mismo mes»)
            ref = rank(part, limit=1, intent=intent)
            found = [_tag(ref[0], part)] if ref and is_confident(ref[0]) else (
                named_concepts(part, intent=intent)
            )
            if not found:
                # El corte partió una frase («alimentos y energía»): se analiza entera.
                picked = []
                break
            for r in found:
                if all(r.code != p.code for p in picked):
                    picked.append(r)
        if len(picked) >= 2:
            return picked[:max_concepts]
    named = named_concepts(query, intent=whole_intent)
    if named and (not fallback or (len(named) >= 2 and not _covers_all(top, named))):
        return named[:max_concepts]
    return fallback


def _tag(r: Optional[RankedSeries], text: str) -> Optional[RankedSeries]:
    """Anota en la serie el texto del concepto al que responde (para etiquetas)."""
    if r is not None:
        r.explain.setdefault("concepto", text.strip())
    return r


# ---------------------------------------------------------------------------
# Indicadores nombrados dentro de una pregunta («¿con qué rezago responde la
# inflación a la tasa de referencia?»)
# ---------------------------------------------------------------------------

# Una palabra del catálogo que aparece en pocas series (≤ este número) y nunca junto a
# los indicadores nombrados es ajena a ellos («cerró» → «Cerro de Pasco», «ritmo»).
_RARE_DF = 50
# Una palabra presente en más series que esto («moneda», «tasa») solo NOMBRA un
# indicador si alguna serie se llama exactamente así («crédito», «exportaciones»).
_BROAD_DF = 500


def _sub_intent(intent: QueryIntent, groups: list[ConceptGroup], text: str) -> QueryIntent:
    """Misma consulta (preferencias de frecuencia, tipo de valor, periodo, geografía)
    restringida a algunos de sus conceptos."""
    return QueryIntent(
        text=text, groups=groups, frequency=intent.frequency, wants_pct=intent.wants_pct,
        wants_annual_pct=intent.wants_annual_pct, wants_index=intent.wants_index,
        departments=list(intent.departments), period=intent.period, foreign=intent.foreign,
        excludes=intent.excludes, currency=intent.currency, wants_share=intent.wants_share,
        measure=intent.measure,
    )


def _in_catalog(idx: RankerIndex, g: ConceptGroup) -> bool:
    """Alguna alternativa del concepto usa palabras que el catálogo contiene tal cual
    (no solo por parecido: «variado» ≈ «varias» no cuenta)."""
    return any(all(t in idx.postings for t in alt) for alt in g.alternatives if alt)


def _is_marker(g: ConceptGroup) -> bool:
    """Concepto formado solo por marcadores de agregado («visión general», «en total»):
    califica la pregunta, no nombra un indicador («general» no es «Gobierno General»)."""
    markers = vocabulary().aggregate_markers
    return bool(g.alternatives) and all(t in markers for t in g.alternatives[0])


def _covers_all(r: Optional[RankedSeries], named: list[RankedSeries]) -> bool:
    """La serie ``r`` ya contiene (en nombre, grupo o categoría) todos los indicadores
    nombrados: es UNA serie que los cruza, no dos lecturas distintas."""
    if r is None:
        return False
    f = get_index().features.get(r.code)
    if f is None:
        return False
    fields = (f.name_toks, f.paren_toks, f.group_toks, f.cat_toks)
    return all(
        n.code == r.code
        or any(_alt_in(alt, fld) for alt in n.explain.get("alts", ()) for fld in fields)
        for n in named
    )


def _features_contain(idx: RankerIndex, code: str, matchers: list[_GroupMatcher]) -> bool:
    """La serie ``code`` contiene (nombre, paréntesis o grupo) todos los conceptos."""
    f = idx.features.get(code)
    if f is None:
        return False
    fields = (f.name_toks, f.paren_toks, f.group_toks)
    return all(any(_alt_in(alt, fld) for alt in m.alts for fld in fields) for m in matchers)


_GENITIVE_RE = re.compile(r"^\s*(de|del)(\s+(la|las|los|el))?\s*$")


def _modifies(query: str, groups: list[ConceptGroup]) -> bool:
    """Dos indicadores nombrados seguidos y unidos solo por «de/del» («importaciones de
    petróleo», «PBI de la minería»): el segundo especifica al primero."""
    q = re.sub(r"[^a-z0-9 ]", " ", norm(query))
    words = q.split()
    spans: list[tuple[int, int]] = []
    for g in groups:
        first, last = g.text.split()[0], g.text.split()[-1]
        try:
            i = words.index(first)
            j = words.index(last, i)
        except ValueError:
            return False
        spans.append((i, j))
    spans.sort()
    return any(
        _GENITIVE_RE.match(" ".join(words[a_end + 1:b_start]))
        for (_a0, a_end), (b_start, _b1) in zip(spans, spans[1:])
    )


def named_concepts(
    query: str, *, intent: Optional[QueryIntent] = None, period: Optional[tuple[str, str]] = None
) -> list[RankedSeries]:
    """Indicadores que la consulta NOMBRA aunque el resto de la frase no esté en el
    catálogo («¿cómo se movió la tasa de referencia…?», «¿con qué rezago responde la
    inflación a la tasa de referencia?»).

    Cada concepto de la consulta se clasifica:

    - **nombrado**: por sí solo tiene una lectura dominante en el catálogo («inflación»,
      «tasa de referencia», «PBI», «TAMN»);
    - **ruido**: no existe en el catálogo (verbos y muletillas: «movió», «rezago»,
      «juntos») o es una palabra rara del catálogo que nunca aparece junto a los
      indicadores nombrados («cerró» ≈ «Cerro de Pasco»);
    - **calificador**: el resto. Debe quedar explicado por la serie elegida; si pesa
      demasiado sin estarlo, la consulta no se adivina (devuelve []).

    Si una sola serie cubre todos los conceptos útiles («componente de alimentos y
    energía del IPC» → «IPC Alimentos y Energía») se devuelve esa. Si no, una serie por
    indicador nombrado, en orden de aparición. ``[]`` si no hay indicador nombrado.
    """
    idx = get_index()
    intent = intent or parse_query(query, period=period)
    if len(intent.groups) < 2:
        return []
    matchers = _matchers(idx, intent)
    named: list[tuple[ConceptGroup, _GroupMatcher, RankedSeries]] = []
    others: list[tuple[ConceptGroup, _GroupMatcher, set[str]]] = []
    for g, m in zip(intent.groups, matchers):
        codes = _group_codes(idx, m)
        if not codes or not _in_catalog(idx, g) or _is_marker(g):
            continue  # ruido: el catálogo no usa esa palabra (o solo califica)
        sub = _sub_intent(intent, [g], g.text)
        ref = dominant_reading(g.text, intent=sub)
        if ref is not None and (
            ref.explain.get("exact", 0.0) >= EXACT_DOMINANT or len(codes) <= _BROAD_DF
        ):
            named.append((g, m, ref))
        else:
            others.append((g, m, codes))
    if not named:
        return []
    named_codes: set[str] = set()
    for _g, m, _r in named:
        named_codes |= _group_codes(idx, m)
    named_fields = [
        (f.name_toks, f.paren_toks, f.group_toks)
        for f in (idx.features.get(r.code) for _g, _m, r in named) if f is not None
    ]
    useful = [g for g, _m, _r in named]
    blocking = 0.0
    for g, m, codes in others:
        if len(codes) <= _RARE_DF and not (codes & named_codes):
            continue  # palabra rara ajena a los indicadores nombrados
        useful.append(g)
        if any(_alt_in(alt, fld) for alt in m.alts for flds in named_fields for fld in flds):
            continue  # la serie nombrada ya lo cumple («reservas internacionales»)
        blocking += m.weight
    useful.sort(key=lambda g: intent.groups.index(g))

    # ¿Una sola serie cubre todo lo útil? Con varios indicadores nombrados, solo si uno
    # de ellos ya contiene a los demás («alimentos y energía» del «IPC» es la serie «IPC
    # Alimentos y Energía»); «PBI» y «términos de intercambio» son dos indicadores
    # aunque exista una serie de cuentas nacionales que mencione ambos.
    one_reading = len(named) == 1 or any(
        _features_contain(idx, r.code, [m for _g, m, _r in named]) for _g, _m, r in named
    )
    joint_intent = _sub_intent(intent, useful, " ".join(g.text for g in useful))
    joint = rank(joint_intent.text, limit=1, intent=joint_intent) if one_reading else []
    if joint and joint[0].coverage >= 0.9 and is_confident(joint[0]):
        return [_tag(joint[0], query)]
    named_weight = sum(m.weight for _g, m, _r in named)
    if named_weight / (named_weight + blocking) < CONFIDENT_COVERAGE:
        return []  # calificadores importantes sin serie que los cubra: no se adivina
    if len(named) >= 2 and _modifies(intent.text, [g for g, _m, _r in named]):
        # «importaciones de petróleo»: un indicador modifica al otro (UN concepto
        # compuesto), no dos indicadores que comparar.
        return []
    out: list[RankedSeries] = []
    qt = query_tokens(idx, intent)
    for g, m, ref in named:
        if any(ref.code == r.code or _same_reading(idx, ref.code, r.code, qt) for r in out):
            continue
        ref.explain["alts"] = m.alts
        out.append(_tag(ref, g.text))
    return out


# ---------------------------------------------------------------------------
# Panorama, destacadas y sectores
# ---------------------------------------------------------------------------


def panorama_series(limit: int = 6) -> list[str]:
    """Panorama macro: serie de referencia de cada tema de ``panorama`` (datos)."""
    codes: list[str] = []
    for concept in vocabulary().panorama:
        ref = reference_series(concept)
        if ref and ref.code not in codes:
            codes.append(ref.code)
        if len(codes) >= limit:
            break
    return codes


# ---------------------------------------------------------------------------
# Temas generales («¿cómo anda el mercado laboral?»)
# ---------------------------------------------------------------------------

# Una palabra que aparece en al menos esta fracción de las series del tema lo recorre
# entero («BCRP» en política monetaria): califica al tema, no pide un indicador.
_THEME_WIDE = 0.25


@lru_cache(maxsize=32)
def _theme_codes_cached(index_id: int, categories: tuple[str, ...]) -> frozenset[str]:
    from app.catalog.metadata_catalog import get_catalog

    wanted = {norm(c) for c in categories}
    idx = get_index()
    return frozenset(
        m.code for m in get_catalog().iter_series()
        if norm(m.category_label) in wanted and m.code in idx.features
        and not idx.features[m.code].regional
    )


def theme_codes(theme: Theme) -> frozenset[str]:
    """Series nacionales de las categorías del catálogo asociadas al tema."""
    return _theme_codes_cached(id(get_index()), tuple(theme.categories))


def _theme_text(query: str) -> str:
    """Consulta normalizada con las equivalencias del vocabulario aplicadas («tasa de
    política monetaria» → «tasa de referencia»: ya no nombra el tema)."""
    try:
        from app.nlq.typos import correct_query_typos

        query = correct_query_typos(query)
    except Exception:
        pass
    q = re.sub(r"[¿?¡!.,;:()\"'«»]", " ", norm(query))
    for pattern, target in vocabulary().equivalences:
        q = pattern.sub(f" {target} ", q)
    return _WS_RE.sub(" ", q).strip()


def detect_theme(query: str) -> Optional[Theme]:
    """Tema general sobre el que pregunta la consulta, o None.

    Solo cuenta si la pregunta es GENERAL: aparte de la frase del tema, las demás
    palabras no están en el catálogo («¿qué está pasando con…?»), son raras y ajenas
    al tema, o lo recorren entero («del BCRP»). «Precios del cobre», «tasa de
    referencia de la política monetaria» o «depósitos del sistema financiero en Tacna»
    piden un indicador concreto y no son un tema.
    """
    voc = vocabulary()
    if not voc.themes:
        return None
    q = _theme_text(query)
    found: Optional[tuple[Theme, str]] = None
    for theme in voc.themes:
        for phrase in theme.phrases:
            if re.search(rf"\b{re.escape(phrase)}\b", q) and (
                found is None or len(phrase) > len(found[1])
            ):
                found = (theme, phrase)
    if found is None:
        return None
    theme, phrase = found
    codes = theme_codes(theme)
    rest = re.sub(rf"\b{re.escape(phrase)}\b", " ", q)
    intent = parse_query(rest)
    if intent.departments or intent.foreign or intent.wants_regional_breakdown:
        return None
    idx = get_index()
    for g, m in zip(intent.groups, _matchers(idx, intent)):
        gc = _group_codes(idx, m)
        if not gc or not _in_catalog(idx, g) or _is_marker(g):
            continue  # fuera del catálogo (verbo o muletilla) o «en general»
        if len(gc) <= _RARE_DF and not (gc & codes):
            continue  # palabra rara ajena al tema («resumen»)
        if (
            codes and len(gc & codes) >= _THEME_WIDE * len(codes)
            and dominant_reading(g.text, intent=_sub_intent(intent, [g], g.text)) is None
        ):
            continue  # recorre el tema entero sin ser un indicador («del BCRP»)
        return None  # pide algo concreto dentro (o fuera) del tema («crédito»)
    return theme


def theme_series(theme: Theme, *, limit: int = 6, period: Optional[tuple[str, str]] = None) -> list[str]:
    """Series de referencia del panorama de un tema: una por concepto, buscada primero
    en las categorías del tema y, si ahí no hay una con confianza, en todo el catálogo."""
    codes = theme_codes(theme)
    out: list[str] = []
    for concept in theme.concepts:
        intent = parse_query(concept, period=period)
        ranked = rank(concept, limit=1, intent=intent, restrict=codes) if codes else []
        if not ranked or not is_confident(ranked[0]):
            ranked = rank(concept, limit=1, intent=intent)
        if ranked and is_confident(ranked[0]) and ranked[0].code not in out:
            out.append(ranked[0].code)
        if len(out) >= limit:
            break
    if not out and codes:
        # Tema sin conceptos en el vocabulario: las mejores series de sus categorías,
        # una por grupo del catálogo.
        out = [r.code for r in diversified(rank(theme.name, limit=80, restrict=codes), limit=4)]
    return out


def featured_series(catalog, limit: int = 6) -> list:
    """Destacadas: las más consultadas (si hay uso real) completadas con el panorama."""
    idx = get_index(catalog)
    codes: list[str] = []
    if idx.popularity and popularity_enabled():
        codes = [c for c, _ in sorted(idx.popularity.items(), key=lambda kv: -kv[1])]
    for code in panorama_series(limit=limit):
        if code not in codes:
            codes.append(code)
    out = []
    for code in codes:
        meta = catalog.get(code)
        if meta:
            out.append(meta)
        if len(out) >= limit:
            break
    return out


def diversified(
    ranked: list[RankedSeries], *, limit: int = 4, min_coverage: float = CONFIDENT_COVERAGE
) -> list[RankedSeries]:
    """Una serie por grupo del catálogo (para panoramas sectoriales sin repetir variantes)."""
    idx = get_index()
    seen_groups: set[str] = set()
    seen_heads: set[str] = set()
    out: list[RankedSeries] = []
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    for r in ranked:
        if r.coverage < min_coverage:
            continue
        meta = cat.get(r.code)
        f = idx.features.get(r.code)
        if meta is None or f is None:
            continue
        g = norm(meta.group)
        if g in seen_groups or f.head in seen_heads:
            continue
        seen_groups.add(g)
        seen_heads.add(f.head)
        out.append(r)
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------------------
# Familias regionales (columna Geografía = RE)
# ---------------------------------------------------------------------------


def regional_family_for(query: str, *, period: Optional[tuple[str, str]] = None):
    """Familia regional (mismo indicador en varios departamentos) que mejor cubre la
    consulta, o None. Devuelve (clave, {depto: código}, RankedSeries de referencia)."""
    idx = get_index()
    intent = parse_query(query, period=period)
    if not intent.groups:
        return None
    regional_codes = [c for c in idx.family_of]
    intent.wants_regional_breakdown = True
    ranked = rank(query, limit=40, intent=intent, restrict=regional_codes)
    for r in ranked:
        if r.coverage < CONFIDENT_COVERAGE:
            break
        key = idx.family_of.get(r.code)
        members = idx.families.get(key or ("", "", ""), {})
        if len([d for d in members if d]) >= 2:
            return key, members, r
    return None


def regional_codes_for(
    query: str,
    *,
    departments: Optional[list[str]] = None,
    max_regions: int = 6,
    period: Optional[tuple[str, str]] = None,
) -> list[str]:
    """Códigos de la familia regional pertinente, uno por departamento (los pedidos o,
    si no se nombra ninguno, los de mayor cobertura temporal), mensual si existe."""
    found = regional_family_for(query, period=period)
    if not found:
        return []
    key, members, _ref = found
    idx = get_index()
    # Preferir la variante mensual de la misma familia.
    if key[2] != "mensual":
        monthly = idx.families.get((key[0], key[1], "mensual"))
        if monthly and len([d for d in monthly if d]) >= 2:
            members = monthly
    depts = [d for d in members if d]
    if departments:
        depts = [d for d in depts if d in set(departments)]
    else:
        depts.sort(key=lambda d: (-(idx.features[members[d]].end - idx.features[members[d]].start), d))
    return [members[d] for d in depts[:max_regions]]


@lru_cache(maxsize=4)
def _heads_cache(index_id: int) -> tuple[dict[str, str], frozenset[str]]:
    idx = get_index()
    quote_heads: dict[str, str] = {}
    production_heads: set[str] = set()
    for f in idx.features.values():
        head = tokens(f.head)
        if len(head) != 1:
            continue
        h = head[0]
        if "cotizacion" in f.group_toks or "cotizacion" in f.cat_toks:
            quote_heads.setdefault(h, f.raw_name.split(" - ", 1)[0].split("(")[0].strip())
        if "produccion" in f.group_toks:
            production_heads.add(h)
    return quote_heads, frozenset(production_heads)


def quote_products() -> dict[str, str]:
    """Productos con cotización internacional en el catálogo («Cobre - LME», «Níquel
    - LME», «Petróleo - WTI»…): raíz → nombre del catálogo."""
    return dict(_heads_cache(id(get_index()))[0])


@lru_cache(maxsize=4)
def _products_cache(index_id: int) -> dict[str, str]:
    quote_heads, production_heads = _heads_cache(index_id)
    return {h: quote_heads[h] for h in quote_heads if h in production_heads}


def dual_reading_products() -> dict[str, str]:
    """Productos con DOS lecturas en el catálogo: cotización internacional y producción
    (raíz → nombre como aparece en el catálogo, p. ej. «estano» → «Estaño»).

    Se deriva de los nombres «Producto - …» de los grupos de cotizaciones y de
    producción; reemplaza las listas de minerales escritas a mano.
    """
    return _products_cache(id(get_index()))


@lru_cache(maxsize=4)
def _regional_products_cache(index_id: int) -> dict[str, str]:
    idx = get_index()
    out: dict[str, str] = {}
    for key, members in idx.families.items():
        if len([d for d in members if d]) < 2:
            continue
        name = key[1]
        if " - " not in name:
            continue
        head = name.split(" - ", 1)[0].split("(")[0].strip()
        toks = tokens(head)
        if len(toks) == 1:
            code = next(iter(members.values()))
            raw = idx.features[code].raw_name.split(" - ", 1)[0].strip()
            out.setdefault(toks[0], raw)
    return out


def regional_products() -> dict[str, str]:
    """Productos con desagregación departamental en el catálogo («Producto - Depto»):
    raíz → nombre del catálogo (p. ej. «zinc» → «Zinc»). Derivado de las familias
    regionales (columna Geografía = RE); reemplaza las listas fijas de minerales."""
    return _regional_products_cache(id(get_index()))


def department_series(dept: str) -> list[str]:
    """Series regionales publicadas para un departamento (índice precalculado)."""
    return list(get_index().regional_by_dept.get(dept, []))


def reset_index() -> None:
    with _index_lock:
        _index_cache.clear()


def today_ym() -> str:
    t = date.today()
    return f"{t.year}-{t.month:02d}"
