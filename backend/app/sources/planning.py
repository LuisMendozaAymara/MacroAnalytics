"""Planificación con varias fuentes: países, fuente preferida y elección por concepto.

Se aplica DESPUÉS de la recuperación del BCRP (``retrieval_plan.retrieve_candidates``), sin
cambiar la del BCRP: un concepto pasa a una fuente externa solo si

1. la pregunta pide esa fuente («según el Banco Mundial», «proyección del FMI»), o
2. nombra otro país (comparación internacional), o
3. el catálogo del BCRP no tiene una serie para el concepto y un indicador externo lo
   nombra con claridad (cobertura alta del concepto por el nombre: «esperanza de vida»).

Comparaciones entre países: se elige UN indicador (el LLM de selección o el ranker) y se
expande a una serie por país (``WB:NY.GDP.PCAP.KD:PER``, ``…:CHL``).

Los países salen de la tabla de países de las APIs (nombres en español del Banco Mundial)
y de los alias de ``data/fuentes_config.json``; no hay listas de series.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

from app.sources.base import EXTERNAL_PROVIDERS, HOME_COUNTRY, load_config, make_code, norm, split_code
from app.sources.catalog import PROVIDER_SHORT, ExternalHit, get_external_catalog

# Cobertura mínima del concepto por el nombre del indicador para usarlo cuando la pregunta
# pide la fuente o nombra otro país; y para sustituir a un concepto sin serie del BCRP.
EXT_MIN_COVERAGE = 0.5
EXT_STRONG_COVERAGE = 0.75
# Una serie del BCRP elegida con esta cobertura o más no se sustituye sin señal explícita.
BCRP_KEEP_COVERAGE = 0.5


@dataclass
class SourceIntent:
    countries: list[str] = field(default_factory=list)  # ISO3 en orden de mención
    source_pref: str = ""  # "" | BCRP | WB | IMF | MEF | INEI
    projection: bool = False
    # Tema internacional que el BCRP publica (tipo de cambio del real, EMBIG, inflación de
    # EE. UU.…): nombrar el país no basta para cambiar de fuente.
    bcrp_topic: bool = False

    @property
    def foreign(self) -> bool:
        if self.bcrp_topic and self.source_pref not in EXTERNAL_PROVIDERS:
            return False
        return any(c != HOME_COUNTRY for c in self.countries)

    def to_trace(self) -> dict:
        return {"paises": self.countries, "fuente_preferida": self.source_pref,
                "proyeccion": self.projection}


# ---------------------------------------------------------------------------
# Países y fuentes en el texto
# ---------------------------------------------------------------------------


def _country_variants(name: str) -> list[str]:
    n = norm(name)
    out = {n}
    base = re.split(r",|\(", name, maxsplit=1)[0]
    out.add(norm(base))
    return [v for v in out if len(v) >= 4]


@lru_cache(maxsize=4)
def _gazetteer(catalog_id: int) -> tuple[tuple[re.Pattern[str], str], ...]:
    cat = get_external_catalog()
    names: dict[str, str] = {}
    for iso, name in cat.countries.items():
        for v in _country_variants(name):
            names.setdefault(v, iso)
    for alias, iso in (load_config().get("alias_paises") or {}).items():
        names[norm(alias)] = str(iso).upper()
    ordered = sorted(names.items(), key=lambda kv: len(kv[0]), reverse=True)
    return tuple((re.compile(rf"\b{re.escape(n)}\b"), iso) for n, iso in ordered)


def detect_countries(text: str) -> list[str]:
    """Países (ISO3) nombrados en el texto, en orden de aparición (sin repetir)."""
    q = norm(text).replace(".", " ")  # «EE.UU.» → «ee uu»
    q = re.sub(r"\s+", " ", q).strip()
    if not q:
        return []
    taken: list[tuple[int, int]] = []
    found: list[tuple[int, str]] = []
    for pat, iso in _gazetteer(id(get_external_catalog())):
        for m in pat.finditer(q):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((m.start(), iso))
    out: list[str] = []
    for _pos, iso in sorted(found):
        if iso not in out:
            out.append(iso)
    return out


@lru_cache(maxsize=1)
def _source_patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    return tuple((k, re.compile(v)) for k, v in (load_config().get("frases_fuente") or {}).items())


def detect_source(text: str) -> str:
    q = norm(text)
    hits = [k for k, pat in _source_patterns() if pat.search(q)]
    return hits[0] if len(hits) == 1 else ""


def wants_projection(text: str) -> bool:
    pat = load_config().get("frases_proyeccion") or r"proyecc\w*|pronostic\w*"
    return bool(re.search(pat, norm(text)))


def source_intent(query: str) -> SourceIntent:
    countries = detect_countries(query)
    bcrp_topic = False
    if any(c != HOME_COUNTRY for c in countries):
        from app.nlq.domain_guard import bcrp_publishes_foreign_topic

        bcrp_topic = bcrp_publishes_foreign_topic(query)
    return SourceIntent(countries=countries, source_pref=detect_source(query),
                        projection=wants_projection(query), bcrp_topic=bcrp_topic)


_SOURCE_WORDS_RE = re.compile(
    r"\b(segun|de acuerdo (con|a)|datos|cifras|del|de la|de los|de las|de|en|el|la|los|las|y|e|"
    r"vs|versus|frente a|comparad[oa]s?|compara\w*|con)\b"
)


def strip_places(text: str) -> str:
    """Texto del concepto sin países ni nombres de fuentes (para buscar el indicador)."""
    q = re.sub(r"\s+", " ", norm(text).replace(".", " "))
    for pat, _iso in _gazetteer(id(get_external_catalog())):
        q = pat.sub(" ", q)
    for _k, pat in _source_patterns():
        q = pat.sub(" ", q)
    q = re.sub(r"\b(proyecc\w*|pronostic\w*|perspectivas)\b", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def external_answerable(query: str) -> bool:
    """La pregunta nombra otro país y algún indicador de las fuentes externas la responde
    (guardia de dominio: ya no se rechaza «PBI de Chile»)."""
    countries = detect_countries(query)
    if not any(c != HOME_COUNTRY for c in countries):
        return False
    text = strip_places(query)
    hits = get_external_catalog().search(text, k=3, providers=("WB", "IMF"))
    return any(max(h.coverage, 0.9 * h.coverage_full) >= EXT_MIN_COVERAGE for h in hits)


# ---------------------------------------------------------------------------
# Elección por concepto
# ---------------------------------------------------------------------------


def _merge_country_concepts(concepts: list, frame, query_countries: list[str]) -> list:
    """«PBI per cápita de Perú» y «PBI per cápita de Chile» son UN concepto con dos países."""
    out: list = []
    seen: dict[str, object] = {}
    for cc in concepts:
        c = cc.concept
        key = strip_places(c.search_text())
        # Países que el USUARIO nombró en este concepto (no los de la reformulación del LLM:
        # «divisa estadounidense» no es una pregunta sobre EE. UU.).
        own = [x for x in detect_countries(c.mention or c.text) if x in query_countries]
        if key and own and key in seen:
            first = seen[key]
            first.countries_hint = list(dict.fromkeys(first.countries_hint + own))  # type: ignore[attr-defined]
            continue
        cc.countries_hint = own
        if key:
            seen[key] = cc
        out.append(cc)
    return out


async def _dense_keys(texts: list[str]) -> list[list[str]]:
    """Ranking denso de indicadores externos (``series_ext``) si hay índice; si no, vacío."""
    try:
        from app.analysis import rag

        if not rag.is_rag_available():
            return [[] for _ in texts]
        vecs = await rag.embed_queries(texts)
        out = []
        for v in vecs:
            docs, _ms = await rag.retrieve_by_vector(v, k=20, doc_types=["series_ext"], max_distance=0.75)
            out.append([str(d["ref_id"]).upper() for d in docs])
        return out
    except Exception:
        return [[] for _ in texts]


def _hits_for(texts: list[str], providers, countries: list[str], dense: list[str]) -> list[ExternalHit]:
    cat = get_external_catalog()
    best: dict[str, ExternalHit] = {}
    for t in texts:
        if not t:
            continue
        for h in cat.search(t, providers=providers, k=12, dense_rank=dense):
            ind = cat.indicators[h.key]
            if not all(ind.supports(c) for c in countries):
                continue
            if h.key not in best or h.score > best[h.key].score:
                best[h.key] = h
    return sorted(best.values(), key=lambda h: (-h.score, -h.coverage, h.key))


async def route_concepts(frame, concepts: list) -> tuple[list, dict]:
    """Decide, por concepto, si lo responde una fuente externa. Devuelve los conceptos
    (los que solo difieren en el país se unen) y la traza de la decisión."""
    from app.nlq.retrieval_plan import Candidate

    intent = source_intent(frame.query)
    frame.countries = list(intent.countries)
    frame.source_pref = intent.source_pref
    trace: dict = {**intent.to_trace(), "conceptos": []}
    cat = get_external_catalog()
    if cat.size == 0 or not concepts:
        return concepts, trace
    if intent.source_pref == "BCRP" and not intent.foreign:
        return concepts, trace
    concepts = _merge_country_concepts(concepts, frame, intent.countries if intent.foreign else [])
    pref = intent.source_pref if intent.source_pref in EXTERNAL_PROVIDERS else ""
    texts_all = [[strip_places(cc.concept.search_text()), strip_places(cc.concept.mention or "")]
                 for cc in concepts]
    need_dense = pref or intent.foreign or any(not cc.pick for cc in concepts)
    dense = await _dense_keys([t[0] for t in texts_all]) if need_dense else [[] for _ in concepts]
    routed = 0
    for cc, texts, dense_keys in zip(concepts, texts_all, dense):
        c = cc.concept
        own = getattr(cc, "countries_hint", []) or []
        countries = own if own else list(intent.countries)
        if not intent.foreign and not pref:
            countries = [HOME_COUNTRY]  # tema internacional del BCRP o solo el Perú
        foreign = intent.foreign and any(x != HOME_COUNTRY for x in countries)
        if foreign and len(countries) == 1 and frame.relation == "comparar" and HOME_COUNTRY not in countries:
            countries = [HOME_COUNTRY] + countries  # «¿cómo se compara la inflación de Chile?»
        countries = countries or [HOME_COUNTRY]
        entry = {"concepto": c.text, "paises": countries, "decision": "bcrp"}
        if (c.departments or c.regional_breakdown) and not foreign:
            trace["conceptos"].append(entry)
            continue
        if (c.reading or c.ambiguous or cc.status in ("ambiguous", "unsupported")) and not foreign and not pref:
            # Lecturas de productos, términos ambiguos y temas sin desglose regional: los
            # resuelve el BCRP (o se pregunta), salvo que se pida otra fuente u otro país.
            trace["conceptos"].append(entry)
            continue
        providers = (pref,) if pref else (("WB", "IMF") if foreign else None)
        hits: list[ExternalHit] = []
        projection = intent.projection and not pref
        if projection:
            # Proyecciones: solo el FMI (WEO/Fiscal Monitor) las publica.
            hits = _hits_for(texts, ("IMF",), countries, dense_keys)
            if not (hits and hits[0].coverage >= EXT_MIN_COVERAGE):
                hits, projection = [], False
        if not hits:
            hits = _hits_for(texts, providers, countries, dense_keys)
        best = hits[0] if hits and hits[0].coverage >= EXT_MIN_COVERAGE else None
        bcrp_cov = 0.0
        bcrp_special = False
        if cc.pick:
            cand0 = next((cand for cand in cc.candidates if cand.code == cc.pick[0]), None)
            bcrp_cov = cand0.coverage if cand0 else 0.0
            # Elección del BCRP por jerarquía, geografía, lectura o caché: no se compara por
            # cobertura (esas candidatas no la calculan).
            bcrp_special = cand0 is None or cand0.origin not in ("ranker", "hibrido")
        if best is None:
            use = False
        elif pref or foreign or projection:
            use = True
        elif c.is_theme:
            use = False
        elif not cc.pick or cc.status == "none":
            use = best.coverage >= EXT_STRONG_COVERAGE
        else:
            use = best.coverage >= 0.9 and bcrp_cov < BCRP_KEEP_COVERAGE and not bcrp_special
        if not use:
            if foreign and HOME_COUNTRY not in countries:
                # Otro país sin indicador externo: no se responde con una serie peruana.
                cc.pick, cc.candidates, cc.status = [], [], "none"
                cc.options = []
                cc.note = (f"No encontré «{c.mention or c.text}» para "
                           f"{', '.join(cat.country_name(x) for x in countries)} en el Banco Mundial ni en el FMI.")
                entry["decision"] = "sin_datos_extranjeros"
            trace["conceptos"].append(entry)
            continue
        routed += 1
        first_country = countries[0]
        cands = []
        for h in hits[:8]:
            ind = cat.indicators[h.key]
            cands.append(Candidate(make_code(ind.provider, ind.id, first_country), h.score, h.coverage,
                                   "fuente_externa"))
        ind = cat.indicators[best.key]
        cc.candidates = cands
        cc.pick = [cands[0].code]
        cc.status = "ok"
        cc.options, cc.question = [], ""
        cc.max_pick = 1
        cc.countries = list(countries)
        cc.margin = round(hits[0].score - hits[1].score, 4) if len(hits) > 1 else 1.0
        cc.cache_hint = None
        names = ", ".join(cat.country_name(x) for x in countries)
        cc.note = f"«{ind.name}» ({ind.source_label}) para {names}."
        if len(countries) >= 3:
            cc.analysis = "overview"
        elif len(countries) == 2:
            cc.analysis = "comparison"
        entry.update(decision=ind.provider, indicador=best.key, cobertura=best.coverage,
                     cobertura_bcrp=bcrp_cov)
        trace["conceptos"].append(entry)
    trace["externos"] = routed
    trace["sin_datos_extranjeros"] = bool(intent.foreign) and routed == 0
    return concepts, trace


def expand_countries(code: str, countries: list[str]) -> list[str]:
    """``WB:X:PER`` + [PER, CHL] → [``WB:X:PER``, ``WB:X:CHL``] (solo países con el indicador)."""
    provider, ind_id, _c = split_code(code)
    if provider == "BCRP" or not countries:
        return [code]
    cat = get_external_catalog()
    ind = cat.indicator(code)
    out = []
    for c in countries:
        if ind is None or ind.supports(c):
            out.append(make_code(provider, ind.id if ind else ind_id, c))
    return out or [code]


# ---------------------------------------------------------------------------
# Periodo
# ---------------------------------------------------------------------------

ANNUAL_DEFAULT_YEARS = 15


def adjust_period(frame, outcome) -> None:
    """Periodo para series anuales y proyecciones.

    - Sin periodo fijado y todas las series anuales: últimos ``ANNUAL_DEFAULT_YEARS`` años
      (con cinco años, una serie anual con rezago de publicación quedaba con 3 puntos).
    - Proyecciones pedidas (FMI): el fin del periodo llega al último año proyectado.
    """
    from datetime import date

    from app.catalog.metadata_catalog import get_catalog

    if not outcome.series:
        return
    cat = get_catalog()
    metas = [cat.get(c) for c in outcome.series]
    if not any(m is not None and ":" in m.code for m in metas):
        return
    if not outcome.period_explicit and all(m is not None and m.frequency == "anual" for m in metas):
        outcome.date_from = f"{date.today().year - ANNUAL_DEFAULT_YEARS}-01"
    if wants_projection(frame.query):
        from app.sources import allows_future, max_month

        if allows_future(outcome.series):
            end = max_month(outcome.series)
            if end > outcome.date_to:
                outcome.date_to = end
                outcome.period_explicit = True
    elif not outcome.period_explicit:
        # Las series anuales se publican con rezago: el rango llega hasta el año en curso.
        pass


def describe_sources(codes: list[str]) -> Optional[str]:
    """«Fuentes: BCRP (…); Banco Mundial (…)» si el plan mezcla proveedores."""
    provs = []
    for c in codes:
        p = split_code(c)[0]
        if p not in provs:
            provs.append(p)
    if len(provs) <= 1:
        return None
    return "Fuentes combinadas: " + ", ".join(PROVIDER_SHORT.get(p, p) for p in provs) + "."
