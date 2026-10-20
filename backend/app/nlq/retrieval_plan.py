"""Etapa 2 — Recuperación por concepto (RAG híbrido + metadatos del catálogo).

Para CADA concepto del ``QueryFrame``:

1. recuperación híbrida sobre las fichas de las series: BM25 en memoria (siempre) y
   denso con pgvector si hay OpenAI y BD; los embeddings de todos los conceptos salen en
   UNA petición (``rag.embed_queries``, con caché) y ambos rankings se fusionan por RRF;
2. el ranker del catálogo puntúa las candidatas con los calificadores del concepto como
   filtros y bonificaciones de metadatos (moneda, Geografía RE/PE y departamento,
   frecuencia, tipo de valor, cobertura del periodo, series descontinuadas);
3. según el concepto se usa la jerarquía del catálogo: un TEMA se recupera a nivel de
   categoría → grupo y se expande a la serie de referencia de cada grupo; un desglose
   regional, a la familia de series por departamento; un departamento, a sus series RE.

El resultado son candidatas con sus metadatos (para el LLM de selección) y la elección
del ranker de metadatos (para el modo sin LLM).
"""
from __future__ import annotations

import asyncio
import math
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

from app.catalog import series_ranker as sr
from app.core.runtime_log import debug, warn
from app.nlq.frame import Concept, QueryFrame, concept_intent

MAX_CANDIDATES = 12
MAX_THEME_SERIES = 5


@dataclass
class Candidate:
    code: str
    score: float = 0.0
    coverage: float = 0.0
    origin: str = "ranker"  # ranker | hibrido | tema | familia | geografia | lectura

    def row(self) -> dict:
        """Metadatos de la candidata (para el prompt de selección y las opciones)."""
        from app.catalog.metadata_catalog import get_catalog

        meta = get_catalog().get(self.code)
        if meta is None:
            return {"code": self.code}
        if meta.is_regional:
            geo = "RE"
        elif ":" in meta.code and meta.geography:
            geo = meta.geography  # ISO3 de una serie de otra fuente (Banco Mundial, FMI…)
        else:
            geo = "PE"
        return {
            "code": self.code,
            "name": meta.name_short,
            "group": meta.group,
            "category": meta.category_label,
            "unit": meta.unit,
            "frequency": meta.frequency,
            "start": meta.date_start,
            "end": meta.date_end,
            "geo": geo,
        }


@dataclass
class ConceptCandidates:
    concept: Concept
    candidates: list[Candidate] = field(default_factory=list)
    pick: list[str] = field(default_factory=list)  # elección del ranker de metadatos
    max_pick: int = 1  # cuántas series puede aportar el concepto
    status: str = "ok"  # ok | ambiguous | unsupported | none
    analysis: str = ""  # tipo de análisis sugerido para las series del concepto
    note: str = ""  # interpretación para el usuario
    question: str = ""  # pregunta si hay que aclarar
    options: list[dict] = field(default_factory=list)  # opciones de aclaración
    # Ventaja de la elección del ranker sobre la mejor candidata de OTRA lectura
    # (puntaje); None si no se calculó. Decide si la selección por LLM es necesaria.
    margin: Optional[float] = None
    cache_hint: Optional[dict] = None  # serie de un plan validado similar (caché de planes)
    # Países (ISO3) de una serie de fuente externa: el indicador elegido se expande a una
    # serie por país (comparaciones internacionales). Vacío para el BCRP.
    countries: list[str] = field(default_factory=list)
    countries_hint: list[str] = field(default_factory=list)

    @property
    def codes(self) -> list[str]:
        return [c.code for c in self.candidates]


@dataclass
class RetrievalResult:
    concepts: list[ConceptCandidates]
    rag_docs: list[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    best_dense_distance: Optional[float] = None
    context: str = ""  # glosario/metodología recuperados para el LLM de selección


# ---------------------------------------------------------------------------
# Recuperación híbrida (BM25 + denso) por concepto
# ---------------------------------------------------------------------------


async def hybrid_codes(
    texts: list[str], *, depth: int = 30, context_query: str = "",
    dense_override: Optional[dict[int, list[dict]]] = None,
    per_text_dense: Optional[list] = None,
) -> tuple[list[list[str]], dict, list[dict], list[dict]]:
    """Por cada texto, códigos fusionados (RRF) de BM25 y del ranking denso.

    Devuelve (códigos por texto, métricas, documentos densos aplanados, documentos de
    contexto). Con ``context_query`` (consulta completa) se recuperan además glosario y
    metodología con el MISMO lote de embeddings. Sin OpenAI/BD el denso se omite; si BM25
    falla, se sigue sin él.

    ``dense_override``: documentos densos ya recuperados para el texto ``i`` (recuperación
    especulativa): ese texto no se embebe ni se busca de nuevo, solo BM25 + fusión.
    ``per_text_dense``: si se pasa una lista, se llena con los documentos densos de cada
    texto (para reutilizarlos).
    """
    from app.analysis import rag

    metrics: dict = {"embed_ms": 0, "search_ms": 0, "bm25_ms": 0}
    context_docs: list[dict] = []
    override = dense_override or {}
    if not texts and not context_query:
        return [], metrics, [], context_docs
    t0 = time.monotonic()
    bm25: list[list[tuple[str, float]]] = [[] for _ in texts]
    if rag.is_lexical_rag_available():
        try:
            bm25 = list(await asyncio.gather(*(rag.bm25_rank_series(t, depth) for t in texts)))
        except Exception as exc:
            warn(f"BM25 por concepto no disponible ({type(exc).__name__}): {exc}")
    metrics["bm25_ms"] = int((time.monotonic() - t0) * 1000)

    dense: list[list[dict]] = [list(override.get(i, [])) for i in range(len(texts))]
    flat_docs: list[dict] = []
    todo = [i for i in range(len(texts)) if i not in override]
    if rag.is_rag_available() and (todo or context_query):
        try:
            t1 = time.monotonic()
            batch = [texts[i] for i in todo] + ([context_query] if context_query else [])
            vectors = await rag.embed_queries(batch)  # UNA petición para todos los conceptos
            metrics["embed_ms"] = int((time.monotonic() - t1) * 1000)
            t2 = time.monotonic()
            # Series de cada concepto y contexto (glosario/metodología) en paralelo: cada
            # búsqueda abre su conexión a la BD (~3 s con el pooler remoto); en serie, el
            # contexto sumaba esa espera a la latencia de la consulta.
            searches = [
                rag.retrieve_by_vector(v, k=depth, doc_types=["series"], max_distance=1.0)
                for v in vectors[: len(todo)]
            ]
            if context_query:
                searches.append(rag.retrieve_by_vector(
                    vectors[-1], k=4, doc_types=["glossary", "methodology"], max_distance=0.76
                ))
            results = await asyncio.gather(*searches)
            for j, i in enumerate(todo):
                dense[i] = results[j][0]
            if context_query:
                context_docs = results[-1][0]
            metrics["search_ms"] = int((time.monotonic() - t2) * 1000)
        except Exception as exc:
            warn(f"Ranking denso por concepto no disponible ({type(exc).__name__}): {exc}")
    for docs in dense:
        flat_docs.extend(docs)
    if per_text_dense is not None:
        per_text_dense.extend(dense)
    out: list[list[str]] = []
    for text, d_docs, b_hits in zip(texts, dense, bm25):
        rows = rag.fuse_series_candidates(
            text, d_docs, b_hits, k=depth, max_distance=0.72, regional=False
        )
        out.append([str(r["code"]).upper() for r in rows])
    return out, metrics, flat_docs, context_docs


# ---------------------------------------------------------------------------
# Recuperación especulativa (en paralelo con la comprensión del LLM)
# ---------------------------------------------------------------------------


@dataclass
class SpeculativeRetrieval:
    """Recuperación híbrida hecha con la pregunta cruda (y las menciones que extraen las
    reglas) MIENTRAS el LLM construye el marco. Se reutiliza si los conceptos coinciden."""

    query: str
    texts: list[str] = field(default_factory=list)
    codes: dict[str, list[str]] = field(default_factory=dict)  # texto normalizado → códigos
    dense: dict[str, list[dict]] = field(default_factory=dict)  # texto normalizado → densos
    context_docs: list[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    plan_lookup: object = None  # app.nlq.plan_cache.CacheLookup
    ms: int = 0

    def key(self, text: str) -> str:
        return sr.norm(text).strip(" ¿?¡!.,;:")


def _rule_mentions(query: str, limit: int = 3) -> list[str]:
    """Menciones de conceptos que extraen las reglas (rápido, sin LLM)."""
    try:
        from app.nlq.frame import build_rule_frame

        frame = build_rule_frame(query)
        out = []
        for c in frame.concepts:
            for t in (c.mention, c.text):
                if t and t not in out and sr.norm(t) != sr.norm(query):
                    out.append(t)
        return out[:limit]
    except Exception:
        return []


async def speculate(query_text: str, *, with_plan_cache: bool = True) -> SpeculativeRetrieval:
    """Embeddings + búsquedas (series de la pregunta y de sus menciones, glosario y
    metodología) y consulta a la caché de planes, en paralelo con la etapa 1."""
    t0 = time.monotonic()
    spec = SpeculativeRetrieval(query=query_text)
    mentions = await asyncio.to_thread(_rule_mentions, query_text)
    texts = [query_text] + [m for m in mentions if spec.key(m) != spec.key(query_text)]
    spec.texts = texts

    async def _plan_cache():
        if not with_plan_cache:
            return None
        from app.nlq import plan_cache

        if not plan_cache.read_enabled():
            return None
        return await plan_cache.search(query_text)

    per_text: list[list[dict]] = []
    (codes, metrics, _flat, ctx), lookup = await asyncio.gather(
        hybrid_codes(texts, context_query=query_text, per_text_dense=per_text), _plan_cache(),
    )
    for t, c, d in zip(texts, codes, per_text or [[] for _ in texts]):
        spec.codes[spec.key(t)] = c
        spec.dense[spec.key(t)] = d
    spec.context_docs = ctx
    spec.metrics = metrics
    spec.plan_lookup = lookup
    spec.ms = int((time.monotonic() - t0) * 1000)
    return spec


# ---------------------------------------------------------------------------
# Indicador concreto
# ---------------------------------------------------------------------------


def _period_tuple(frame: QueryFrame) -> Optional[tuple[str, str]]:
    p = frame.period
    if p.explicit and not p.needs_resolution:
        return p.date_from, p.date_to
    return None


def _coverage_order(codes: list[str], frame: QueryFrame) -> list[str]:
    """Con periodo fijado, primero las series con datos en él (el ranker ya penaliza
    las que no lo cubren y, sin periodo, las históricas)."""
    from app.nlq.coverage import rank_codes

    p = frame.period
    if codes and p.explicit and not p.needs_resolution:
        return rank_codes(codes, p.date_from, p.date_to)
    return codes


def _search_texts(c: Concept) -> list[str]:
    """Textos de búsqueda del concepto: la reformulación (LLM) y la mención literal del
    usuario. La mención conserva las palabras con que el catálogo suele nombrar la serie
    («tipo de cambio»); la reformulación aporta vocabulario técnico cuando el usuario no
    lo usa («morosidad» → «cartera atrasada»)."""
    texts = [c.search_text()]
    mention = (c.mention or "").strip()
    if mention and sr.norm(mention) != sr.norm(c.text) and sr.parse_query(mention).groups:
        texts.append(mention)
    return texts


def _indicator(cc: ConceptCandidates, frame: QueryFrame, retrieval: list[str]) -> None:
    from dataclasses import replace

    from app.analysis.rag import reciprocal_rank_fusion

    c = cc.concept
    period = _period_tuple(frame)
    # 1) Metadatos solos: si el concepto tiene lectura dominante en el catálogo, esa es
    #    la referencia (la señal léxica de BM25 no debe llevarla a un sub-ítem). Con
    #    mención y reformulación, manda la lectura dominante de la mención.
    # 2) Si no, la recuperación híbrida suma como señal y amplía las candidatas.
    by_code: dict[str, sr.RankedSeries] = {}
    rankings: list[list[str]] = []
    dominants: list[sr.RankedSeries] = []
    confident: list[sr.RankedSeries] = []
    views: list[tuple[object, list[sr.RankedSeries]]] = []  # (intención, ranking) por texto
    for text in reversed(_search_texts(c)):  # la mención (si la hay) primero
        intent = concept_intent(replace(c, text=text, component=c.component if text == c.search_text() else ""), period)
        plain = sr.rank(text, limit=MAX_CANDIDATES * 2, intent=intent)
        ranked = sr.rank(text, limit=MAX_CANDIDATES * 2, intent=intent, retrieval=retrieval)
        views.append((intent, ranked))
        for r in plain + ranked:
            by_code.setdefault(r.code, r)
        rankings.extend([[r.code for r in plain[:3]] + [r.code for r in ranked]])
        if plain:
            dom = sr.dominant_reading(text, intent=intent, period=period)
            if dom is not None:
                dominants.append(dom)
        if ranked and sr.is_confident(ranked[0]):
            confident.append(ranked[0])
    fused = [code for code, _s in reciprocal_rank_fusion(rankings)] if len(rankings) > 1 else (
        list(dict.fromkeys(rankings[0])) if rankings else []
    )
    head = [d.code for d in dominants] + [r.code for r in confident]
    order = _coverage_order(list(dict.fromkeys(head + fused)), frame)
    cc.candidates = [
        Candidate(code, by_code[code].score, by_code[code].coverage,
                  "hibrido" if code in retrieval[:10] else "ranker")
        for code in order[:MAX_CANDIDATES] if code in by_code
    ]
    for ref in dominants:
        if ref.code in order[:4]:
            cc.pick = [ref.code]
            cc.margin = _reading_margin(ref.code, views)
            return
    for ref in confident:
        if ref.code in order[:4]:
            cc.pick = [ref.code]
            cc.margin = _reading_margin(ref.code, views)
            return
    cc.status = "none"


def _reading_margin(code: str, views: list[tuple[object, list[sr.RankedSeries]]]) -> float:
    """Ventaja (puntaje) de ``code`` sobre la mejor serie de OTRA lectura del concepto en
    cada texto de búsqueda (mención y reformulación); se toma la menor. Las variantes de
    la misma lectura (otra frecuencia, compra/venta…) no cuentan como rivales."""
    idx = sr.get_index()
    margins: list[float] = []
    for intent, ranked in views:
        own = next((r for r in ranked if r.code == code), None)
        if own is None:
            margins.append(0.0)
            continue
        qt = sr.query_tokens(idx, intent)
        rival = next((r for r in ranked if r.code != code and not sr._same_reading(idx, code, r.code, qt)), None)
        margins.append(own.score - rival.score if rival is not None else 1.0)
    return round(min(margins), 4) if margins else 0.0


def _reading(cc: ConceptCandidates, frame: QueryFrame, retrieval: list[str]) -> None:
    """Producto con dos lecturas: la cotización o la producción pedida."""
    from app.nlq import commodities as cm

    c = cc.concept
    _indicator(cc, frame, retrieval)
    code = cm.reading_series(c.search_text(), c.reading, c.frequency or None)
    if not code and c.reading == "cotizacion":
        # Producto sin las dos lecturas en el catálogo (p. ej. con precio de exportación y
        # cotización internacional): la cotización es la candidata de un cuadro de
        # cotizaciones (metadatos del grupo o la categoría), no el precio de exportación.
        quote = _quote_candidate(cc)
        if quote is not None:
            if quote != (cc.pick[0] if cc.pick else None):
                cc.candidates = ([cand for cand in cc.candidates if cand.code == quote]
                                 + [cand for cand in cc.candidates if cand.code != quote])
            cc.pick, cc.status = [quote], "ok"
        return
    if code:
        cc.pick = [code]
        cc.status = "ok"
        if code not in cc.codes:
            cc.candidates.insert(0, Candidate(code, origin="lectura"))
        label = cm.commodity_label(cm.detect_commodities(sr.norm(c.search_text()))[0])
        cc.note = (
            f"Cotización internacional del {label} (BCRP)." if c.reading == "cotizacion"
            else f"Producción nacional de {label}."
        )


def _quote_candidate(cc: ConceptCandidates) -> Optional[str]:
    """Primera candidata (en orden de pertinencia) de un cuadro de cotizaciones que
    nombra el producto del concepto; prefiere la mensual."""
    idx = sr.get_index()
    words = set(sr.tokens(cc.concept.search_text())) | set(sr.tokens(cc.concept.mention))
    quotes = []
    for cand in cc.candidates:
        f = idx.features.get(cand.code)
        if f is None or not ("cotizacion" in f.group_toks or "cotizacion" in f.cat_toks):
            continue
        if not (f.name_toks & words):
            continue
        quotes.append(f)
    if not quotes:
        return None
    want = cc.concept.frequency
    best = min(quotes, key=lambda f: (
        0 if (f.frequency == want if want else f.frequency == "mensual") else 1,
        [q.code for q in quotes].index(f.code),
    ))
    return best.code


def _ambiguous_commodity(cc: ConceptCandidates, frame: QueryFrame) -> None:
    """«cobre» a secas: cotización internacional vs. producción (nacional o por región)."""
    from app.nlq import commodities as cm

    root = cm.detect_commodities(sr.norm(cc.concept.search_text()))
    if not root:
        cc.status = "none"
        return
    label = cm.commodity_label(root[0])
    options: list[dict] = []
    quote = cm.quote_series(root[0])
    if quote:
        options.append({"id": "cotizacion", "label": f"Precio internacional del {label}",
                        "description": "Cotización internacional mensual (US$), referencia de mercado.",
                        "series": [quote], "analysis_type": "evolution"})
    national = cm.production_series(root[0])
    if national:
        options.append({"id": "produccion", "label": f"Producción nacional de {label}",
                        "description": "Volumen producido en el Perú (serie mensual del BCRP).",
                        "series": [national], "analysis_type": "evolution"})
    regional = cm.departmental_codes(f"producción de {label} por departamento")
    if len(regional) >= 2:
        options.append({"id": "regiones", "label": f"Producción de {label} por departamento",
                        "description": "Comparación de la producción entre las principales regiones.",
                        "series": regional[:6], "analysis_type": "overview"})
    cc.candidates = [Candidate(o["series"][0], origin="lectura") for o in options]
    if len(options) < 2:
        cc.pick = options[0]["series"] if options else []
        cc.status = "ok" if options else "none"
        return
    cc.status = "ambiguous"
    cc.options = options
    cc.pick = options[0]["series"]
    cc.note = (
        f"«{frame.query.strip()}» puede referirse al precio internacional del {label} "
        "o a su producción en el Perú: son series distintas."
    )
    cc.question = f"¿Qué quieres ver del {label}?"


def _generic_options(cc: ConceptCandidates, frame: QueryFrame, *, ambiguous: bool) -> None:
    """Opciones del catálogo cuando el término abarca varias lecturas (o ninguna encaja)."""
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    text = cc.concept.search_text()
    min_cov = sr.CONFIDENT_COVERAGE if ambiguous else 0.25
    picks = [r.code for r in sr.diversified(sr.rank(text, limit=60), limit=4, min_coverage=min_cov)]
    from_panorama = not picks
    if from_panorama:
        picks = sr.panorama_series(limit=4)
    options = []
    for i, code in enumerate(picks):
        meta = cat.get(code)
        if meta is None:
            continue
        desc = (f"{meta.group} · {meta.frequency}" if ambiguous else
                f"{meta.category_label} · {meta.frequency} · {meta.date_start}–{meta.date_end}")
        options.append({"id": f"cat{i + 1}", "label": meta.name_short[:100],
                        "description": desc[:280], "series": [code], "analysis_type": "evolution"})
    cc.options = options
    if ambiguous:
        cc.note = f"«{frame.query.strip()}» abarca varios indicadores distintos del catálogo del BCRP."
        cc.question = "¿Cuál de estos indicadores quieres ver?"
    else:
        cc.note = (f"No encontré en el catálogo del BCRP una serie que responda con claridad a "
                   f"«{frame.query.strip()}».")
        cc.question = ("¿Te sirve alguno de estos indicadores principales?" if from_panorama
                       else "¿Te refieres a alguno de estos indicadores?")


# ---------------------------------------------------------------------------
# Geografía (series RE por departamento) y familias regionales
# ---------------------------------------------------------------------------


def _geography(cc: ConceptCandidates, frame: QueryFrame) -> None:
    from app.catalog.metadata_catalog import get_catalog
    from app.nlq.geography import analyze_geography

    c = cc.concept
    geo = analyze_geography(c.search_text(), c.departments)
    if geo.status != "specific":
        for text in _search_texts(c)[1:]:  # la mención literal del usuario
            alt = analyze_geography(text, c.departments)
            if alt.status == "specific":
                geo = alt
    if geo.status != "specific" and set(c.departments) == {"lima"}:
        # «Lima Metropolitana» es el ámbito del IPC y del empleo que publica el BCRP:
        # no se pregunta por un dato departamental, se usa la serie de referencia.
        cc.concept.departments = []
        _indicator(cc, frame, [])
        return
    cat = get_catalog()
    if geo.status == "unsupported" and _regional_indicator(cc, frame):
        return
    if geo.status == "unsupported" and geo.options and _general_question(frame.query):
        # «¿Cómo le va a la economía de Loreto?»: una pregunta general sobre la región se
        # responde con los indicadores que el BCRP publica para ese departamento.
        geo.status = "clarify"
    if geo.status == "clarify" and _named_regional_series(cc, frame):
        return
    if geo.status == "specific" and geo.primary_series:
        cc.pick = list(geo.primary_series[:6])
        cc.max_pick = max(1, len(cc.pick))
        cc.analysis = geo.analysis_type
        cc.note = geo.interpretation or "Indicador departamental del BCRP."
        cc.candidates = [Candidate(code, origin="geografia") for code in cc.pick]
        # Otras series del departamento como alternativas para el LLM y la cobertura.
        for opt in geo.options:
            if opt.code not in cc.pick:
                cc.candidates.append(Candidate(opt.code, origin="geografia"))
        return
    options: list[dict] = []
    if geo.status == "unsupported" and geo.national_codes:
        options.append({"id": "nacional", "label": f"Ver {geo.theme_label} a nivel nacional",
                        "description": "El BCRP publica este indicador solo a nivel nacional / Lima.",
                        "series": geo.national_codes[:1], "analysis_type": "evolution"})
    for opt in geo.options[:6]:
        if cat.get(opt.code):
            options.append({"id": opt.code, "label": opt.label[:120],
                            "description": opt.description[:280], "series": [opt.code],
                            "analysis_type": opt.analysis_type})
    cc.candidates = [Candidate(o["series"][0], origin="geografia") for o in options]
    if not options:
        cc.status = "none"
        return
    if geo.status == "unsupported" and len(options) >= 2:
        # Lo pedido no existe por departamento («inflación en Arequipa»): se pregunta.
        cc.status = "unsupported"
        cc.options = options
        cc.note = geo.note or geo.interpretation
        cc.question = (f"El BCRP no publica «{geo.theme_label}» por departamento. "
                       "¿Quieres ver el dato nacional o un indicador disponible para la región?")
        cc.pick = options[0]["series"]
        return
    # «clarify»: departamento con tema genérico → los indicadores disponibles.
    cc.pick = [o["series"][0] for o in options][:6]
    cc.max_pick = len(cc.pick)
    cc.analysis = "overview" if len(cc.pick) >= 3 else ("comparison" if len(cc.pick) == 2 else "")
    cc.note = geo.interpretation or geo.note or "Indicadores geográficos relacionados."


def _general_question(query: str) -> bool:
    from app.nlq.frame import is_general_form

    return is_general_form(query)


def _regional_indicator(cc: ConceptCandidates, frame: QueryFrame) -> bool:
    """Serie RE del departamento que el ranker de metadatos reconoce con confianza en
    las palabras del usuario (p. ej. el puerto o la ciudad que nombra la serie: «… -
    Pisco»), cuando el análisis por temas regionales no encontró una serie específica.
    Así una ciudad que el LLM convirtió en su departamento no termina en «no se publica
    por departamento»."""
    from dataclasses import replace

    c = cc.concept
    idx = sr.get_index()
    depts = set(c.departments)
    for text in reversed(_search_texts(c)):  # la mención literal primero
        probe = ConceptCandidates(concept=replace(c, text=text, component=""))
        _indicator(probe, frame, [])
        # La elección del ranker o, sin lectura dominante, su primera candidata (un
        # indicador nacional en cabeza —«IPC» ante «inflación en Arequipa»— no cuenta:
        # ese caso sigue en «no se publica por departamento»).
        top = probe.pick[0] if probe.pick else (probe.codes[0] if probe.codes else None)
        f = idx.features.get(top) if top else None
        # El nombre de la serie debe nombrar algo de la consulta además del departamento
        # («Ica - Puerto de Pisco» sí; «San Martín (millones de soles)» de un cuadro de
        # gasto regional ante «la región San Martín», no).
        dept_toks = sr._dept_tokens(tuple(sorted(depts)))
        if f is None or not ((f.name_toks - dept_toks) & (set(sr.tokens(text)) - dept_toks)):
            continue
        if f.regional and (not depts or f.departments & depts):
            cc.candidates, cc.pick, cc.status = probe.candidates, [top], "ok"
            cc.note = "Indicador departamental del BCRP."
            return True
    return False


# Cobertura mínima de la consulta por la serie RE para preferirla a la lista genérica
# de indicadores del departamento («IGV recaudado por la SUNAT en Piura» → cuadro de
# ingresos tributarios por departamento; «¿cómo está la economía de Piura?» no llega).
REGIONAL_NAMED_COVERAGE = 0.5


def _named_regional_series(cc: ConceptCandidates, frame: QueryFrame) -> bool:
    """El departamento vino con un indicador que los temas regionales no reconocen, pero
    el ranker de metadatos encuentra series RE de ese departamento que lo nombran."""
    from dataclasses import replace

    c = cc.concept
    idx = sr.get_index()
    depts = set(c.departments)
    period = _period_tuple(frame)
    for text in reversed(_search_texts(c)):
        intent = concept_intent(replace(c, text=text, component=""), period)
        ranked = [
            r for r in sr.rank(text, limit=60, intent=intent)
            if (f := idx.features.get(r.code)) is not None and f.regional and f.departments & depts
        ]
        if ranked and ranked[0].coverage >= REGIONAL_NAMED_COVERAGE:
            cc.candidates = [Candidate(r.code, r.score, r.coverage, "geografia") for r in ranked[:MAX_CANDIDATES]]
            cc.pick, cc.status = [ranked[0].code], "ok"
            cc.note = "Indicador departamental del BCRP."
            return True
    return False


def _regional_family(cc: ConceptCandidates, frame: QueryFrame) -> None:
    from app.nlq import commodities as cm

    c = cc.concept
    period = _period_tuple(frame)
    codes = cm.departmental_codes(c.search_text()) or sr.regional_codes_for(
        c.search_text(), period=period
    )
    if len(codes) < 2:
        cc.concept.regional_breakdown = False
        _indicator(cc, frame, [])
        return
    cc.pick = codes[:6]
    cc.max_pick = len(cc.pick)
    cc.analysis = "overview"
    cc.candidates = [Candidate(code, origin="familia") for code in codes]
    head = Candidate(codes[0]).row().get("name", "").split(" - ")[0]
    cc.note = (f"Comparación regional de {head or c.text} entre {len(cc.pick)} departamentos "
               "(series BCRP por departamento).")


# ---------------------------------------------------------------------------
# Temas: jerarquía categoría → grupo → serie
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Group:
    key: tuple[str, str]  # (categoría, grupo)
    codes: tuple[str, ...]
    cat_toks: frozenset[str]
    group_toks: frozenset[str]
    current: bool  # alguna serie vigente (no histórica)
    regional: bool  # mayoría de series RE
    summary: bool  # cuadro de «Indicadores …» (resumen de un tema)
    monthly: bool


@lru_cache(maxsize=2)
def _groups(index_id: int) -> tuple[_Group, ...]:
    from app.catalog.metadata_catalog import get_catalog

    idx = sr.get_index()
    members: dict[tuple[str, str], list[str]] = defaultdict(list)
    for meta in get_catalog().iter_series():
        if meta.code in idx.features:
            members[(meta.category_label, meta.group)].append(meta.code)
    out = []
    horizon = idx.latest_end - 12 * 3
    for key, codes in members.items():
        feats = [idx.features[c] for c in codes]
        out.append(_Group(
            key=key,
            codes=tuple(sorted(codes)),
            cat_toks=sr.token_set(key[0]),
            group_toks=sr.token_set(key[1]),
            current=any(f.end >= horizon for f in feats),
            regional=sum(f.regional for f in feats) * 2 > len(feats),
            summary=sr.norm(key[1]).startswith("indicadores"),
            monthly=any(f.frequency == "mensual" for f in feats),
        ))
    return tuple(out)


@lru_cache(maxsize=4)
def _headline_heads(index_id: int) -> frozenset[str]:
    """Temas principales de los cuadros de referencia del panorama (configuración):
    el grupo de la serie de referencia de cada concepto del panorama («Producto bruto
    interno…», «Índice de precios…»). Un tema se muestra primero por esos cuadros."""
    heads: set[str] = set()
    idx = sr.get_index()
    for code in sr.panorama_series(limit=8):
        f = idx.features.get(code)
        if f is not None:
            heads.add(" ".join(sorted(f.group_head_toks)))
    return frozenset(heads)


def _label_cov(matchers, toks: frozenset[str]) -> float:
    total = sum(m.weight for m in matchers) or 1.0
    got = 0.0
    for m in matchers:
        best = 0.0
        for alt in m.alts:
            if not alt:
                continue
            hit = sum(1 for opts in alt if opts & toks) / len(alt)
            best = max(best, hit)
        got += best * m.weight
    return got / total


def theme_series(concept: Concept, frame: QueryFrame, *, limit: int = MAX_THEME_SERIES) -> tuple[list[str], list[str]]:
    """(series de referencia del tema, candidatas) por la jerarquía del catálogo.

    1. Grupos (cuadros) del catálogo puntuados por: el tema en la etiqueta de la
       categoría o del grupo, la mejor serie del grupo para el tema (ranker), cuadro de
       resumen («Indicadores …»), cuadro de referencia del panorama y vigencia;
       se excluyen cuadros históricos y regionales (salvo desglose pedido).
    2. Se eligen los mejores grupos (máximo dos por categoría) y de cada uno su serie de
       referencia para el tema.
    """
    idx = sr.get_index()
    period = _period_tuple(frame)
    intent = concept_intent(concept, period)
    known = [g for g in intent.groups if sr._in_catalog(idx, g) and not sr._is_marker(g)]
    if not known:
        return [], []
    intent.groups = known
    matchers = sr._matchers(idx, intent)
    ranked = sr.rank(concept.search_text(), limit=400, intent=intent)
    best_by_code = {r.code: r for r in ranked}
    group_of: dict[str, tuple[str, str]] = {}
    groups = _groups(id(idx))
    for g in groups:
        for code in g.codes:
            group_of[code] = g.key
    best_in_group: dict[tuple[str, str], sr.RankedSeries] = {}
    for r in ranked:
        key = group_of.get(r.code)
        if key and key not in best_in_group:
            best_in_group[key] = r
    main = max(matchers, key=lambda m: m.weight)
    headline = _headline_heads(id(idx))
    top_series = ranked[0].score if ranked else 1.0
    scored: list[tuple[float, _Group, Optional[sr.RankedSeries]]] = []
    for g in groups:
        if not g.current or (g.regional and not concept.regional_breakdown):
            continue
        label = max(_label_cov(matchers, g.cat_toks), _label_cov(matchers, g.group_toks))
        best = best_in_group.get(g.key)
        series_cov = best.coverage if best else 0.0
        if series_cov < sr.CONFIDENT_COVERAGE and (
            label < 0.5 or not _covers_main(main, g)
        ):
            continue  # la etiqueta debe nombrar la palabra más informativa del tema
        rel = (best.score / top_series) if best and top_series > 0 else 0.0
        score = 0.45 * label + 0.35 * series_cov + 0.2 * max(0.0, rel)
        if g.summary:
            score += 0.08
        head = " ".join(sorted(sr.token_set(re.split(r" - |\(|:", sr.norm(g.key[1]), maxsplit=1)[0])))
        if head in headline:
            score += 0.12
        if g.monthly:
            score += 0.03
        score += 0.01 * math.log1p(len(g.codes))
        scored.append((score, g, best))
    scored.sort(key=lambda t: (-t[0], t[1].key))
    if scored:
        top_score, top_group, top_best = scored[0]
        if _group_label_is_focus(matchers, top_group) and (top_best is None or top_best.name_hits == 0):
            # El tema ES el cuadro («sectores productivos» → «PBI por sectores
            # productivos»): se muestran sus rubros principales.
            items = _group_items(top_group, limit=limit, monthly=not concept.frequency)
            if len(items) >= 2:
                return items, items + [g.codes[0] for _s, g, _b in scored[1:10]]
    picks: list[str] = []
    candidates: list[str] = []
    per_cat: dict[str, int] = defaultdict(int)
    seen_heads: set[str] = set()
    references = set(sr.panorama_series(limit=8))
    for score, g, best in scored:
        if best is not None and best.name_hits >= 1 and best.coverage >= 0.5:
            code = best.code  # el tema nombra una serie del cuadro («Pesca»)
        else:
            # El tema nombra el cuadro o su categoría: su serie de referencia.
            code = next((c for c in g.codes if c in references), None) or _group_headline(g)
        if code is None:
            continue
        candidates.append(code)
        f = idx.features.get(code)
        head = f.head if f else code
        if len(picks) < limit and per_cat[g.key[0]] < 2 and (g.key[0], head, f.frequency if f else "") not in seen_heads:
            picks.append(code)
            per_cat[g.key[0]] += 1
            seen_heads.add((g.key[0], head, f.frequency if f else ""))
        if len(candidates) >= 15:
            break
    return picks, candidates


def _covers_main(main, g: "_Group") -> bool:
    return any(sr._alt_in(alt, g.cat_toks) or sr._alt_in(alt, g.group_toks) for alt in main.alts)


def _group_label_is_focus(matchers, g: "_Group") -> bool:
    return _label_cov(matchers, g.group_toks) >= 0.99


def _group_items(g: "_Group", *, limit: int, monthly: bool) -> list[str]:
    """Rubros de primer nivel de un cuadro (sin sub-ítems «X - Y» ni el total), en el
    orden de publicación; en su versión mensual si existe."""
    from app.nlq.validation import prefer_monthly

    idx = sr.get_index()
    feats = [idx.features[c] for c in g.codes if c in idx.features]
    feats.sort(key=lambda f: f.order)
    voc = sr.vocabulary()
    totals = {f.code for f in feats if f.children and f.children >= len(feats) // 2}
    out: list[str] = []
    for f in feats:
        if " - " in f.raw_name or f.code in totals or (f.name_toks & voc.aggregate_markers):
            continue
        code = prefer_monthly(f.code) if monthly else f.code
        if code not in out:
            out.append(code)
        if len(out) >= limit:
            break
    return out


def _group_headline(g: _Group) -> Optional[str]:
    """Serie «cabecera» de un cuadro: agregada (con sub-ítems) y vigente."""
    idx = sr.get_index()
    feats = [idx.features[c] for c in g.codes if c in idx.features]
    if not feats:
        return None
    # Total del cuadro: el que tiene sub-ítems; si no, el primero publicado (los cuadros
    # del BCRP abren con el agregado).
    feats.sort(key=lambda f: (f.end < idx.latest_end - 24, -min(f.children, 1), f.order))
    return feats[0].code


def _theme(cc: ConceptCandidates, frame: QueryFrame) -> None:
    picks, candidates = theme_series(cc.concept, frame)
    if len(picks) < 2:
        # Sin cuadros que respondan al tema: se trata como un indicador concreto.
        cc.concept.is_theme = False
        _indicator(cc, frame, [])
        return
    cc.pick = picks
    cc.max_pick = MAX_THEME_SERIES
    cc.analysis = "overview"
    cc.candidates = [Candidate(code, origin="tema") for code in dict.fromkeys(picks + candidates)]
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    labels = [cat.get(c).name_short for c in picks if cat.get(c)]
    cc.note = (f"Panorama de «{cc.concept.text}» con indicadores del catálogo BCRP: "
               + ", ".join(labels[:5]) + ".")


# ---------------------------------------------------------------------------
# Orquestación de la etapa
# ---------------------------------------------------------------------------


def overview_concepts() -> list[Concept]:
    """Conceptos del panorama macroeconómico general (configuración del modo sin LLM)."""
    return [Concept(text=t, mention=t) for t in sr.vocabulary().panorama]


async def _concept_retrieval(
    concepts: list[Concept], plain: list[int], frame: QueryFrame, with_context: bool,
    speculative: Optional[SpeculativeRetrieval],
) -> tuple[dict[int, list[str]], dict, list[dict], list[dict]]:
    """Códigos híbridos por concepto, reutilizando la recuperación especulativa:

    - un concepto cuyo texto (o mención) ya se buscó especulativamente reutiliza esos
      códigos;
    - si la pregunta tiene UN solo concepto, se reutilizan los documentos densos de la
      pregunta cruda y solo se recalcula BM25 con el texto del concepto (local, ms);
    - el resto se busca como siempre (en un solo lote de embeddings).
    El contexto (glosario/metodología) de la pregunta también se reutiliza.
    """
    texts = [concepts[i].search_text() for i in plain]
    if speculative is None:
        retrieval, metrics, dense_docs, context_docs = await hybrid_codes(
            texts, context_query=frame.query if with_context else "",
        )
        return {i: retrieval[j] for j, i in enumerate(plain)}, metrics, dense_docs, context_docs
    by_concept: dict[int, list[str]] = {}
    reused: list[str] = []
    pending: list[int] = []
    for j, i in enumerate(plain):
        c = concepts[i]
        hit = next((speculative.key(t) for t in (texts[j], c.mention)
                    if t and speculative.key(t) in speculative.codes), None)
        if hit is not None:
            by_concept[i] = speculative.codes[hit]
            reused.append(texts[j])
        else:
            pending.append(j)
    override: dict[int, list[dict]] = {}
    if len(plain) == 1 and pending:
        override = {0: speculative.dense.get(speculative.key(speculative.query), [])}
    need_context = with_context and speculative.key(frame.query) != speculative.key(speculative.query)
    pend_texts = [texts[j] for j in pending]
    metrics: dict = {"embed_ms": 0, "search_ms": 0, "bm25_ms": 0}
    dense_docs: list[dict] = []
    context_docs = list(speculative.context_docs) if with_context and not need_context else []
    if pend_texts or need_context:
        codes, metrics, dense_docs, ctx = await hybrid_codes(
            pend_texts, context_query=frame.query if need_context else "", dense_override=override,
        )
        for k, j in enumerate(pending):
            by_concept[plain[j]] = codes[k]
        if need_context:
            context_docs = ctx
    metrics["especulativa"] = {
        "reutilizados": len(reused), "densos_de_la_pregunta": bool(override),
        "nuevos": len(pending) - (1 if override else 0), "ms": speculative.ms,
    }
    for docs in speculative.dense.values():
        dense_docs.extend(docs)
    return by_concept, metrics, dense_docs, context_docs


async def retrieve_candidates(
    frame: QueryFrame, *, with_context: bool = False,
    speculative: Optional[SpeculativeRetrieval] = None,
) -> RetrievalResult:
    """Candidatas por concepto, con la elección del ranker de metadatos.

    ``with_context``: recupera también glosario y metodología para el LLM de selección.
    ``speculative``: recuperación hecha en paralelo con la etapa 1 (se reutiliza).
    """
    t0 = time.monotonic()
    concepts = frame.concepts or (overview_concepts() if frame.overview else [])
    plain = [
        i for i, c in enumerate(concepts)
        if not (c.is_theme or c.departments or c.regional_breakdown or c.ambiguous)
    ]
    by_concept, metrics, dense_docs, context_docs = await _concept_retrieval(
        concepts, plain, frame, with_context, speculative,
    )
    out: list[ConceptCandidates] = []
    for i, c in enumerate(concepts):
        cc = ConceptCandidates(concept=c)
        try:
            if c.is_theme:
                _theme(cc, frame)
            elif c.departments:
                _geography(cc, frame)
            elif c.regional_breakdown:
                _regional_family(cc, frame)
            elif c.ambiguous and c.reading == "" and _is_commodity(c) and _bare_commodity(frame):
                _ambiguous_commodity(cc, frame)
            elif c.ambiguous:
                _ambiguous_generic(cc, frame)
            elif c.reading:
                _reading(cc, frame, by_concept.get(i, []))
            else:
                _indicator(cc, frame, by_concept.get(i, []))
        except Exception as exc:  # una etapa defectuosa no debe tumbar la consulta
            warn(f"Recuperación del concepto «{c.text}» falló ({type(exc).__name__}): {exc}")
            cc.status = "none"
        out.append(cc)
    try:
        from app.sources.planning import route_concepts

        merged, source_trace = await route_concepts(frame, out)
        if len(merged) != len(out):
            # Conceptos que solo difieren en el país se unieron en uno (con varios países).
            frame.concepts = [cc.concept for cc in merged]
        out = merged
        metrics["fuentes"] = source_trace
    except Exception as exc:  # las fuentes externas nunca deben tumbar la consulta
        warn(f"Elección de fuentes externas no disponible ({type(exc).__name__}): {exc}")
    metrics["retrieval_ms"] = int((time.monotonic() - t0) * 1000)
    best = min((float(d["distance"]) for d in dense_docs if d.get("distance") is not None), default=None)
    debug(f"Recuperación por concepto: {[(c.concept.text, c.pick, c.status) for c in out]}")
    context = ""
    if context_docs:
        from app.analysis.rag import format_rag_context_for_prompt

        context = format_rag_context_for_prompt(context_docs)
    dense_docs.sort(key=lambda d: d.get("distance") if d.get("distance") is not None else 9.0)
    return RetrievalResult(concepts=out, rag_docs=(context_docs + dense_docs)[:12], metrics=metrics,
                           best_dense_distance=best, context=context)


def _bare_commodity(frame: QueryFrame) -> bool:
    """La consulta es solo el nombre de un producto («cobre»), sin calificador."""
    from app.nlq import commodities as cm

    return bool(cm.ambiguous_commodity(frame.query))


def _is_commodity(c: Concept) -> bool:
    from app.nlq import commodities as cm

    return bool(cm.detect_commodities(sr.norm(c.search_text())))


def _ambiguous_generic(cc: ConceptCandidates, frame: QueryFrame) -> None:
    """Sin concepto confiable: término genérico (se pregunta) o sin lectura (opciones)."""
    from app.nlq.clarification_policy import is_generic_short_query

    intent = sr.parse_query(cc.concept.search_text())
    if (len(intent.groups) == 1 and not intent.wants_regional_breakdown
            and is_generic_short_query(frame.query)):
        _generic_options(cc, frame, ambiguous=True)
        if len(cc.options) >= 3:
            cc.status = "ambiguous"
            cc.pick = cc.options[0]["series"]
            cc.candidates = [Candidate(o["series"][0]) for o in cc.options]
            return
    # Sin opción dominante: se intenta como indicador; si nada cubre, se pregunta.
    _indicator(cc, frame, [])
    if cc.status == "none":
        _generic_options(cc, frame, ambiguous=False)
        cc.candidates = cc.candidates or [Candidate(o["series"][0]) for o in cc.options]
        if len(cc.options) == 1 and cc.options[0]["series"] != sr.panorama_series(limit=1):
            # Una sola serie del catálogo cubre lo pedido: no hay entre qué elegir.
            cc.pick = list(cc.options[0]["series"])
            cc.status = "ok"
