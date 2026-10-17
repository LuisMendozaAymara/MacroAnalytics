
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
import unicodedata
from typing import Optional

from app.core.models import EMBED_DIM

_PRODUCTION_HINTS = (
    "produccion", "producción", "extraccion", "extracción", "tonelada",
    "toneladas", "volumen", "tm.f", "tm ", "output", "extraccion minera",
)
_REGIONAL_HINTS = (
    "region", "regiones", "regionez", "regioon", "departamento", "departamentos",
    "por region", "por regiones", "por departamento", "regional",
    "entre regiones", "entre departamentos", "desagregado", "desagregacion",
)
_COMMODITY_ALIASES: dict[str, str] = {
    "zin": "zinc",
    "zinc": "zinc",
    "cobre": "cobre",
    "oro": "oro",
    "plata": "plata",
    "plomo": "plomo",
    "hierro": "hierro",
    "molibdeno": "molibdeno",
    "estano": "estano",
    "estaño": "estano",
    "bismuto": "bismuto",
    "antimonio": "antimonio",
    "tungsteno": "tungsteno",
}
_QUOTE_HINTS = (
    "cotizacion", "cotización", "precio", "lme", "internacional", "mercado",
    "quote", "valor de mercado",
)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return text.lower().strip()


def query_wants_production_volume(query: str) -> bool:
    q = _norm(query)
    return any(h in q for h in _PRODUCTION_HINTS)


def query_wants_regional_breakdown(query: str) -> bool:
    q = _norm(query)
    return any(h in q for h in _REGIONAL_HINTS)


def extract_commodity_from_query(query: str) -> str | None:
    """Detecta mineral/producto minero mencionado (p. ej. zinc, cobre)."""
    try:
        from app.nlq.geography import normalize_query_tokens

        q = normalize_query_tokens(query)
    except Exception:
        q = _norm(query)
    for alias, canonical in sorted(_COMMODITY_ALIASES.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{re.escape(alias)}\b", q):
            return canonical
    return None


def query_wants_regional_mineral_overview(query: str) -> bool:
    """Consulta que debe resolverse a producción minera departamental (no LME)."""
    if not extract_commodity_from_query(query):
        return False
    if query_wants_quotes(query) and not query_wants_production_volume(query):
        return False
    # Un solo departamento explícito («cobre en Puno») → serie puntual, no panorama regional.
    try:
        from app.nlq.geography import detect_departments

        depts = detect_departments(query)
        if len(depts) == 1 and not query_wants_regional_breakdown(query):
            return False
    except Exception:
        pass
    return (
        query_wants_regional_breakdown(query)
        or query_suggests_regional_commodity(query)
        or (query_wants_production_volume(query) and " por " in _norm(query))
    )


def list_regional_mineral_products() -> dict[str, int]:
    """Productos mineros con desglose departamental en el catálogo (conteo de deptos)."""
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    counts: dict[str, int] = {}
    seen: dict[str, set[str]] = {}
    for meta in cat._by_code.values():  # noqa: SLF001
        if not meta.code.upper().endswith("DM"):
            continue
        name = meta.name_short or meta.name
        if not series_looks_departmental(name):
            continue
        if not _is_mineral_production_group(meta.group or "", meta.category_label or ""):
            continue
        prod = _departmental_product(name)
        dept = name.split(" - ", 1)[1].split("(")[0].strip()
        if not prod or _norm(dept) in ("total", "nacional"):
            continue
        key = prod.strip()
        seen.setdefault(key, set()).add(_norm(dept))
    for prod, depts in seen.items():
        counts[prod] = len(depts)
    return counts


def query_suggests_regional_commodity(query: str) -> bool:
    """
    Consultas del tipo «zinc por región» sin decir explícitamente «producción».
    """
    if not extract_commodity_from_query(query):
        return False
    q = _norm(query)
    if query_wants_regional_breakdown(query):
        return True
    return bool(re.search(r"\bpor\b", q) and re.search(r"\b(region|departamento)", q))


def query_wants_quotes(query: str) -> bool:
    q = _norm(query)
    return any(h in q for h in _QUOTE_HINTS)


def series_looks_like_lme_quote(name: str, group: str = "", category: str = "") -> bool:
    blob = _norm(f"{name} {group} {category}")
    return any(x in blob for x in ("lme", "cotizacion internacional", "precio internacional", "lbma"))


def series_looks_departmental(name: str) -> bool:
    if " - " not in (name or ""):
        return False
    suffix = name.split(" - ", 1)[1].lower()
    if any(x in suffix for x in ("lme", "lbma", "total")):
        return False
    return True


def _departmental_product(name: str) -> str | None:
    if " - " not in name:
        return None
    return name.split(" - ", 1)[0].strip()


def expand_query_for_rag(query: str) -> str:
    """Añade contexto semántico a la consulta de embedding (sin mapeos fijos)."""
    parts = [query.strip()]
    if query_wants_production_volume(query):
        parts.append(
            "producción minera volumen toneladas extracción por departamento región"
        )
    if query_wants_regional_breakdown(query):
        parts.append("desagregación departamental regional comparación entre regiones")
    if query_suggests_regional_commodity(query):
        parts.append("producción minera por departamento región Cusco Arequipa Cajamarca")
    if query_wants_quotes(query) and not query_wants_production_volume(query):
        parts.append("cotización internacional LME precio commodity")
    return " ".join(parts)


def _rerank_series_hits(
    query: str, hits: list[dict], *, base_key: str | None = None
) -> list[dict]:
    """Reordena con bonificaciones heurísticas (producción, regional, cotización).

    ``base_key``: campo con el puntaje base (p. ej. el puntaje híbrido RRF normalizado);
    por defecto se usa ``1 - rag_distance``.
    """
    wants_prod = query_wants_production_volume(query)
    wants_reg = query_wants_regional_breakdown(query)
    wants_quote = query_wants_quotes(query) and not wants_prod

    scored: list[tuple[float, dict]] = []
    for h in hits:
        if base_key is not None:
            score = float(h.get(base_key) or 0.0)
        else:
            dist = h.get("rag_distance")
            score = 1.0 - float(1.0 if dist is None else dist)
        name = h.get("name_short") or h.get("name", "")
        group = h.get("group") or h.get("category_label") or ""
        blob = _norm(f"{name} {group}")

        if wants_prod and series_looks_like_lme_quote(name, group):
            score -= 0.45
        if wants_prod and series_looks_departmental(name):
            score += 0.30
        if wants_reg and series_looks_departmental(name):
            score += 0.28
        if wants_quote and series_looks_like_lme_quote(name, group):
            score += 0.20
        if wants_prod and any(k in blob for k in ("produccion minera", "tonelada", "tm.f")):
            score += 0.15

        scored.append((score, h))

    scored.sort(key=lambda x: x[0], reverse=True)
    out: list[dict] = []
    for score, h in scored:
        row = dict(h)
        row["rag_score"] = round(score, 4)
        out.append(row)
    return out


def expand_regional_candidates(
    query: str,
    hits: list[dict],
    *,
    limit: int = 35,
) -> list[dict]:
    """
    Si la consulta pide desagregación regional, añade series hermanas del catálogo
    (mismo producto, distinto departamento) detectadas desde los hits RAG.
    """
    if not query_wants_regional_breakdown(query) and not query_suggests_regional_commodity(
        query
    ) and not (query_wants_production_volume(query) and " por " in _norm(query)):
        return hits

    from app.catalog.metadata_catalog import get_catalog

    products: set[str] = set()
    for h in hits[:8]:
        name = h.get("name_short") or h.get("name", "")
        prod = _departmental_product(name)
        if prod:
            products.add(_norm(prod))

    commodity = extract_commodity_from_query(query)
    if commodity:
        products.add(commodity)
    if not products:
        q = _norm(query)
        for token in re.findall(r"[a-záéíóúñ]{4,}", q):
            products.add(_norm(token))

    cat = get_catalog()
    extra: list[dict] = []
    seen = {h["code"] for h in hits if h.get("code")}

    for meta in cat._by_code.values():  # noqa: SLF001
        name = meta.name_short or meta.name
        if not series_looks_departmental(name):
            continue
        prod = _departmental_product(name)
        if not prod or _norm(prod) not in products:
            continue
        if meta.code in seen:
            continue
        if query_wants_production_volume(query) and series_looks_like_lme_quote(
            name, meta.group or "", meta.category_label or ""
        ):
            continue
        seen.add(meta.code)
        extra.append(meta.to_api_dict())

    combined = list(hits)
    for row in extra:
        if len(combined) >= limit:
            break
        combined.append(row)
    return combined[:limit]


def _is_mineral_production_group(group: str, category: str = "") -> bool:
    blob = _norm(f"{group} {category}")
    return any(
        k in blob
        for k in (
            "produccion minera",
            "produccion de productos mineros",
            "productos mineros segun departamentos",
            "informacion estadistica regional",
        )
    )


def find_departmental_production_codes(
    query: str,
    *,
    max_regions: int = 6,
) -> list[str]:
    """
    Busca en el catálogo series «Producto - Departamento» de producción minera,
    excluyendo LME/Total. Prioriza frecuencia mensual (código RD*DM).
    Si la consulta nombra departamento(s), limita el resultado a esos.
    """
    commodity = extract_commodity_from_query(query)
    if not commodity:
        return []

    dept_filter: set[str] = set()
    try:
        from app.nlq.geography import detect_departments

        dept_filter = set(detect_departments(query))
    except Exception:
        pass

    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    by_dept: dict[str, str] = {}

    for meta in cat._by_code.values():  # noqa: SLF001
        name = meta.name_short or meta.name
        if not series_looks_departmental(name):
            continue
        if series_looks_like_lme_quote(name, meta.group or "", meta.category_label or ""):
            continue
        prod = _departmental_product(name)
        if not prod or _norm(prod) != commodity:
            continue
        if not _is_mineral_production_group(meta.group or "", meta.category_label or ""):
            continue
        dept_part = name.split(" - ", 1)[1].split("(")[0].strip()
        if _norm(dept_part) in ("total", "nacional"):
            continue
        dept_key = _norm(dept_part)
        if dept_filter:
            if dept_key not in dept_filter:
                continue
        code = meta.code.upper()
        is_monthly = code.endswith("DM")
        existing = by_dept.get(dept_key)
        if existing is None:
            by_dept[dept_key] = code
        elif is_monthly and not existing.endswith("DM"):
            by_dept[dept_key] = code

    return sorted(by_dept.values())[:max_regions]


def should_force_regional_overview(query: str, series: list[str]) -> bool:
    """True si la consulta pide desglose regional pero el plan devolvió LME o una sola serie."""
    from app.catalog.metadata_catalog import get_catalog

    wants = query_wants_regional_mineral_overview(query)
    if not wants:
        return False

    try:
        from app.nlq.geography import detect_departments

        depts = detect_departments(query)
        if len(depts) == 1:
            return False
    except Exception:
        pass

    cat = get_catalog()
    dept_count = 0
    for code in series:
        meta = cat.get(code)
        if meta and series_looks_departmental(meta.name_short or meta.name):
            if not series_looks_like_lme_quote(
                meta.name_short or meta.name, meta.group or "", meta.category_label or ""
            ):
                dept_count += 1
    if dept_count >= 2:
        return False

    if len(series) == 1:
        meta = cat.get(series[0])
        if meta and series_looks_like_lme_quote(
            meta.name_short or meta.name, meta.group or "", meta.category_label or ""
        ):
            return True
        if wants and dept_count < 2:
            return True
    elif wants and dept_count < 2:
        return True
    return False


def apply_regional_overview_if_needed(query: str, outcome: object) -> object:
    """Red de seguridad: sustituye LME/serie única por overview departamental del catálogo."""
    from app.catalog.series_catalog import validate_codes

    if not should_force_regional_overview(query, outcome.series):
        return outcome

    codes = find_departmental_production_codes(query)
    valid, _ = validate_codes(codes)
    if len(valid) < 2:
        return outcome

    commodity = extract_commodity_from_query(query) or "indicador"
    outcome.series = valid
    outcome.analysis_type = "overview"
    outcome.explanation = (
        f"Producción de {commodity} por departamento ({len(valid)} regiones), "
        "series regionales del BCRP (no cotización internacional LME)."
    )
    return outcome


_EMBED_MODEL = os.getenv("EMBED_MODEL", "text-embedding-3-small")

# Tipos de documento pequeños: se buscan sin índice aproximado (ver retrieve).
_SMALL_DOC_TYPES = ("glossary", "methodology")
_EMBED_BATCH = 256
_EMBED_CACHE_TTL = int(os.getenv("RAG_EMBED_CACHE_TTL", "300"))
_EMBED_CACHE_MAX = int(os.getenv("RAG_EMBED_CACHE_MAX", "256"))
_embed_cache: dict[str, tuple[list[float], float]] = {}


def _embed_cache_key(text: str) -> str:
    return hashlib.sha256(text.strip().lower().encode("utf-8")).hexdigest()


def _prune_embed_cache() -> None:
    if len(_embed_cache) <= _EMBED_CACHE_MAX:
        return
    now = time.time()
    expired = [k for k, (_, ts) in _embed_cache.items() if now - ts > _EMBED_CACHE_TTL]
    for k in expired:
        _embed_cache.pop(k, None)
    while len(_embed_cache) > _EMBED_CACHE_MAX:
        _embed_cache.pop(next(iter(_embed_cache)))


def format_rag_context_for_prompt(
    docs: list[dict],
    *,
    max_series: int = 4,
    max_chars: int = 2200,
) -> str:
    """Formatea documentos RAG para inyectar en prompts del planificador LLM."""
    if not docs:
        return ""

    glossary = [d for d in docs if d.get("doc_type") in ("glossary", "methodology")]
    series = [d for d in docs if d.get("doc_type") == "series"]

    lines = ["Contexto semántico recuperado (RAG):"]
    if glossary:
        lines.append("Conceptos y metodología:")
        for d in glossary[:4]:
            title = d.get("title") or d.get("ref_id") or "Término"
            snippet = str(d.get("content", ""))[:240]
            lines.append(f"- {title}: {snippet}")

    if series:
        lines.append("Series BCRP relevantes:")
        for d in series[:max_series]:
            code = d.get("ref_id") or "?"
            title = d.get("title") or ""
            sim = d.get("similarity")
            sim_txt = f" (sim={sim:.2f})" if isinstance(sim, (int, float)) else ""
            lines.append(f"- {code}: {title}{sim_txt}")

    text = "\n".join(lines).strip()
    return text[:max_chars] + ("\n\n" if text else "")


async def fetch_rag_context_for_planner(query: str) -> tuple[str, list[dict], dict]:
    """Recupera contexto RAG unificado para el planificador (glosario + series).

    Devuelve (contexto_formateado, documentos, métricas {embed_ms, search_ms}); las
    métricas se reutilizan al registrar la traza para no guardarlas como 0.
    """
    if not is_rag_available():
        return "", [], {}

    docs, metrics = await retrieve(
        query,
        k=8,
        doc_types=["glossary", "methodology", "series"],
        max_distance=0.76,
        return_metrics=True,
    )
    return format_rag_context_for_prompt(docs), docs, metrics


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_rag_available() -> bool:
    """RAG operativo si hay BD y OpenAI configurados."""
    from app.core.db import is_db_available
    from app.nlq.llm_orchestrator import is_openai_available
    return is_db_available() and is_openai_available()


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Genera embeddings (dimensión reducida EMBED_DIM) por lotes."""
    from app.nlq.llm_orchestrator import get_openai_client
    client = get_openai_client()
    out: list[list[float]] = []
    for i in range(0, len(texts), _EMBED_BATCH):
        batch = texts[i:i + _EMBED_BATCH]
        resp = await client.embeddings.create(
            model=_EMBED_MODEL,
            input=batch,
            dimensions=EMBED_DIM,
        )
        out.extend([d.embedding for d in resp.data])
    return out


async def embed_query(text: str) -> list[float]:
    key = _embed_cache_key(text)
    now = time.time()
    cached = _embed_cache.get(key)
    if cached and now - cached[1] <= _EMBED_CACHE_TTL:
        return cached[0]
    result = await embed_texts([text])
    vec = result[0]
    _embed_cache[key] = (vec, now)
    _prune_embed_cache()
    return vec



def series_document(meta) -> dict:
    """Documento RAG («ficha») de una serie del catálogo: nombre, grupo, unidad, frecuencia y cobertura."""
    name = meta.name_short or meta.name
    blob = _norm(f"{name} {meta.group} {meta.category_label} {meta.unit}")
    tags: list[str] = []

    if series_looks_departmental(name):
        dept = name.split(" - ", 1)[1].split("(")[0].strip()
        product = _departmental_product(name) or ""
        tags.append(
            f"Desagregación departamental/regional: {product} en {dept}. "
            "Comparar producción o actividad entre regiones del Perú."
        )
    if series_looks_like_lme_quote(name, meta.group or "", meta.category_label or ""):
        tags.append(
            "Cotización internacional LME/precio de commodity. "
            "NO es producción ni volumen minero departamental."
        )
    if any(k in blob for k in ("produccion minera", "produccion", "tonelada", "tm.f", "extraccion")):
        tags.append("Producción minera o volumen físico (toneladas/unidades recuperables).")
    if any(k in blob for k in ("canon", "regalia", "regalía", "regalías")):
        tags.append("Ingresos fiscales mineros: canon minero y regalías.")

    tag_text = " ".join(tags)
    content = (
        f"Serie {meta.code}: {meta.name}. "
        f"Categoría: {meta.category_label}. Grupo: {meta.group}. "
        f"Unidad: {meta.unit}. Frecuencia: {meta.frequency}. "
        f"Disponible desde {meta.date_start} hasta {meta.date_end}. Fuente: BCRP. "
        f"{tag_text}"
    )
    return {
        "doc_type": "series",
        "ref_id": meta.code,
        "title": meta.name_short,
        "category": meta.category_label,
        "content": content,
    }


def series_documents(limit: Optional[int] = None) -> list[dict]:
    """Documentos RAG a partir de los metadatos de las series del catálogo BCRP."""
    from app.catalog.metadata_catalog import get_catalog
    cat = get_catalog()
    docs: list[dict] = []
    for meta in cat._by_code.values():  # noqa: SLF001
        docs.append(series_document(meta))
        if limit and len(docs) >= limit:
            break
    return docs


async def series_documents_by_code(codes: list[str]) -> list[dict]:
    """Fichas de las series indicadas, recuperadas POR CÓDIGO (no por similitud).

    Primero se leen del índice (``rag_documents``, el mismo corpus del RAG); las que no
    estén indexadas (o si la BD no responde) se construyen desde el catálogo con la misma
    plantilla. Conserva el orden de ``codes`` y omite códigos desconocidos.
    """
    from app.catalog.metadata_catalog import get_catalog

    wanted = [c.strip().upper() for c in dict.fromkeys(codes or []) if c and c.strip()]
    if not wanted:
        return []
    found: dict[str, dict] = {}
    try:
        from sqlalchemy import select
        from app.core.db import get_session, is_db_available
        from app.core.models import RagDocument

        if is_db_available():
            async with get_session() as session:
                rows = await session.execute(
                    select(RagDocument).where(
                        RagDocument.doc_type == "series",
                        RagDocument.ref_id.in_(wanted),
                    )
                )
                for doc in rows.scalars().all():
                    found[doc.ref_id.upper()] = {
                        "doc_type": doc.doc_type,
                        "ref_id": doc.ref_id,
                        "title": doc.title,
                        "content": doc.content,
                        "category": doc.category,
                    }
    except Exception as exc:  # la ficha del catálogo es equivalente; no se interrumpe el informe
        print(f"[RAG] Fichas de series desde el índice no disponibles: {type(exc).__name__}")

    cat = get_catalog()
    out: list[dict] = []
    for code in wanted:
        doc = found.get(code)
        if doc is None:
            meta = cat.get(code)
            if meta is None:
                continue
            doc = series_document(meta)
        # Recuperación exacta por código: sin distancia de similitud.
        out.append({**doc, "distance": None, "similarity": None, "match": "code"})
    return out


def build_corpus(include_series: bool, series_limit: Optional[int]) -> list[dict]:
    from app.analysis.rag_corpus import glossary_documents, methodology_documents
    docs = glossary_documents() + methodology_documents()
    if include_series:
        docs += series_documents(limit=series_limit)
    return docs



async def index_documents(docs: list[dict], *, force: bool = False) -> dict:
    """
    Inserta/actualiza documentos y sus embeddings. Solo (re)embebe los que cambiaron.
    Devuelve estadísticas.
    """
    from sqlalchemy import select
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from app.core.db import get_session
    from app.core.models import RagDocument

    for d in docs:
        d["content_hash"] = _content_hash(d["content"])

    # Hashes existentes para saltar los no modificados
    existing: dict[tuple[str, str], str] = {}
    async with get_session() as session:
        rows = await session.execute(
            select(RagDocument.doc_type, RagDocument.ref_id, RagDocument.content_hash)
        )
        for doc_type, ref_id, h in rows.all():
            existing[(doc_type, ref_id)] = h

    to_embed = [
        d for d in docs
        if force or existing.get((d["doc_type"], d["ref_id"])) != d["content_hash"]
    ]
    if not to_embed:
        return {"total": len(docs), "embedded": 0, "skipped": len(docs)}

    embeddings = await embed_texts([d["content"] for d in to_embed])

    rows = [
        {
            "doc_type": d["doc_type"],
            "ref_id": d["ref_id"],
            "title": d["title"],
            "content": d["content"],
            "category": d.get("category"),
            "content_hash": d["content_hash"],
            "embedding": emb,
        }
        for d, emb in zip(to_embed, embeddings)
    ]

    chunk = 500
    async with get_session() as session:
        for i in range(0, len(rows), chunk):
            batch = rows[i:i + chunk]
            ins = pg_insert(RagDocument).values(batch)
            upsert = ins.on_conflict_do_update(
                constraint="uq_rag_type_ref",
                set_={
                    "title": ins.excluded.title,
                    "content": ins.excluded.content,
                    "category": ins.excluded.category,
                    "content_hash": ins.excluded.content_hash,
                    "embedding": ins.excluded.embedding,
                },
            )
            await session.execute(upsert)

    return {"total": len(docs), "embedded": len(to_embed), "skipped": len(docs) - len(to_embed)}


async def reindex_all(
    *, include_series: bool = True, series_limit: Optional[int] = None, force: bool = False
) -> dict:
    if not is_rag_available():
        reason = "RAG no disponible (BD u OpenAI no configurados)."
        print(f"[RAG] {reason}")
        return {"ok": False, "reason": reason}
    docs = build_corpus(include_series=include_series, series_limit=series_limit)
    stats = await index_documents(docs, force=force)
    stats["ok"] = True
    print(f"[RAG] Indexado: {stats}")
    return stats



async def retrieve(
    query: str,
    *,
    k: int = 5,
    doc_types: Optional[list[str]] = None,
    max_distance: float = 0.75,
    return_metrics: bool = False,
) -> list[dict] | tuple[list[dict], dict]:
    """Devuelve los k documentos más cercanos por distancia coseno."""
    import time

    empty_metrics = {"embed_ms": 0, "search_ms": 0}
    if not is_rag_available():
        return ([], empty_metrics) if return_metrics else []

    from sqlalchemy import select, text
    from app.core.db import get_session
    from app.core.models import RagDocument

    t_embed = time.monotonic()
    qvec = await embed_query(query)
    embed_ms = int((time.monotonic() - t_embed) * 1000)

    t_search = time.monotonic()
    # Glosario y metodología son ~30 documentos frente a ~17 000 series. El índice
    # HNSW es aproximado y, en un grafo dominado por series, puede saltarse esos
    # pocos documentos aunque sean los más cercanos (medido en la evaluación OE3).
    # Por eso los tipos pequeños se buscan de forma EXACTA (sin índice) y las
    # series siguen usando HNSW; luego se combinan por distancia.
    wanted = list(doc_types) if doc_types else ["series", *_SMALL_DOC_TYPES]
    small_types = [t for t in wanted if t in _SMALL_DOC_TYPES]
    indexed_types = [t for t in wanted if t not in _SMALL_DOC_TYPES]

    async with get_session() as session:
        distance = RagDocument.embedding.cosine_distance(qvec).label("distance")
        candidates: list[tuple[RagDocument, float | None]] = []
        if indexed_types:
            stmt = (
                select(RagDocument, distance)
                .where(RagDocument.doc_type.in_(indexed_types))
                .order_by(distance)
                .limit(k)
            )
            candidates.extend((await session.execute(stmt)).all())
        if small_types:
            # SET LOCAL: solo afecta a esta transacción (compatible con pgBouncer).
            await session.execute(text("SET LOCAL enable_indexscan = off"))
            stmt = (
                select(RagDocument, distance)
                .where(RagDocument.doc_type.in_(small_types))
                .order_by(distance)
                .limit(k)
            )
            candidates.extend((await session.execute(stmt)).all())
        candidates.sort(key=lambda row: float("inf") if row[1] is None else row[1])

        results: list[dict] = []
        for doc, dist in candidates[:k]:
            if dist is not None and dist > max_distance:
                continue
            d_val = float(dist) if dist is not None else None
            results.append({
                "doc_type": doc.doc_type,
                "ref_id": doc.ref_id,
                "title": doc.title,
                "content": doc.content,
                "category": doc.category,
                "distance": d_val,
                "similarity": round(1 - d_val, 4) if d_val is not None else None,
            })
    search_ms = int((time.monotonic() - t_search) * 1000)

    if return_metrics:
        return results, {"embed_ms": embed_ms, "search_ms": search_ms}
    return results


# ---------------------------------------------------------------------------
# Recuperación híbrida de series: BM25 (léxico) + denso (pgvector), fusión RRF
# ---------------------------------------------------------------------------
# Evidencia (OE1): BM25 supera al denso en consultas canónicas y de comparación, y el
# denso es mejor ante errores de tipeo. La fusión por Reciprocal Rank Fusion (Cormack
# et al., 2009) combina ambos rankings sin calibrar escalas de puntaje.
# Los valores por defecto se calibraron con evaluation/calibrar_hibrido.py (golden set v1
# como desarrollo): sobre la lista fusionada, expand_query_for_rag empeora el ranking
# denso y no mejora el BM25, y _rerank_series_hits no aporta una mejora consistente, así
# que ambos quedan desactivados (configuración más simple entre las de mejor desempeño).
# expand_regional_candidates se conserva: solo completa la lista cuando la fusión
# devuelve pocas series.
_HYBRID_DEPTH = int(os.getenv("RAG_HYBRID_DEPTH", "50"))
_RRF_K = int(os.getenv("RAG_RRF_K", "60"))
_HYBRID_EXPAND_DENSE = False
_HYBRID_EXPAND_BM25 = False
_HYBRID_RERANK = False
_HYBRID_REGIONAL = True
_BM25_TOKEN_RE = re.compile(r"[a-z0-9]+")

_bm25_lock = threading.Lock()
_bm25_index: Optional["_SeriesBM25Index"] = None


def bm25_tokenize(text: str) -> list[str]:
    """Minúsculas -> NFKD sin diacríticos -> tokens ``[a-z0-9]+`` (igual que el arnés OE1)."""
    t = unicodedata.normalize("NFKD", (text or "").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return _BM25_TOKEN_RE.findall(t)


class _SeriesBM25Index:
    """Índice BM25 en memoria sobre el texto de los documentos ``series`` del RAG."""

    def __init__(self, docs: list[dict]):
        from rank_bm25 import BM25Okapi

        t0 = time.monotonic()
        # Orden por código: desempates deterministas en el ranking.
        docs = sorted(docs, key=lambda d: str(d["ref_id"]).strip().upper())
        self.codes = [str(d["ref_id"]).strip().upper() for d in docs]
        self.bm25 = BM25Okapi([bm25_tokenize(d["content"]) for d in docs])
        self.build_ms = int((time.monotonic() - t0) * 1000)

    def rank(self, text: str, depth: int) -> list[tuple[str, float]]:
        """Top ``depth`` (código, puntaje) con puntaje > 0, orden desc. y desempate por código."""
        import numpy as np

        tokens = bm25_tokenize(text)
        if not tokens or not self.codes:
            return []
        scores = self.bm25.get_scores(tokens)
        # argsort estable sobre -puntaje: a igual puntaje se conserva el orden por código.
        order = np.argsort(-scores, kind="stable")[:depth]
        return [(self.codes[i], float(scores[i])) for i in order if scores[i] > 0]


def get_series_bm25_index() -> _SeriesBM25Index:
    """Construye (una sola vez, de forma perezosa) el índice BM25 de las series.

    El texto es el mismo que se embebe en ``rag_documents`` (``series_documents()``), pero
    se reconstruye desde el catálogo en memoria: no requiere leer ~17 000 filas de la BD.
    """
    global _bm25_index
    if _bm25_index is None:
        with _bm25_lock:
            if _bm25_index is None:
                _bm25_index = _SeriesBM25Index(series_documents())
                print(
                    f"[RAG] Índice BM25 de series: {len(_bm25_index.codes)} documentos "
                    f"en {_bm25_index.build_ms} ms"
                )
    return _bm25_index


def reset_series_bm25_index() -> None:
    """Descarta el índice BM25 (p. ej. tras recargar el catálogo)."""
    global _bm25_index
    with _bm25_lock:
        _bm25_index = None


async def warm_series_bm25_index() -> None:
    """Precalienta el índice BM25 en un hilo (opcional, p. ej. al arrancar la API) para que
    la primera consulta no pague los ~4 s de construcción."""
    import asyncio

    await asyncio.to_thread(get_series_bm25_index)


async def bm25_rank_series(text: str, depth: int = _HYBRID_DEPTH) -> list[tuple[str, float]]:
    """Ranking BM25 de series; el trabajo de CPU se hace fuera del bucle de eventos."""
    import asyncio

    def _run() -> list[tuple[str, float]]:
        return get_series_bm25_index().rank(text, depth)

    return await asyncio.to_thread(_run)


def reciprocal_rank_fusion(
    rankings: list[list[str]], *, k: int = _RRF_K
) -> list[tuple[str, float]]:
    """RRF: puntaje(d) = suma de 1 / (k + rango_i(d)), con rangos desde 1.

    Ignora duplicados dentro de un mismo ranking. Desempate: mejor rango en cualquier
    lista y, después, orden de las listas (la primera manda), para que sea determinista.
    """
    scores: dict[str, float] = {}
    best: dict[str, tuple[int, int]] = {}
    for li, ranking in enumerate(rankings):
        seen: set[str] = set()
        rank = 0
        for code in ranking:
            if code in seen:
                continue
            seen.add(code)
            rank += 1
            scores[code] = scores.get(code, 0.0) + 1.0 / (k + rank)
            prev = best.get(code)
            if prev is None or (rank, li) < prev:
                best[code] = (rank, li)
    return sorted(scores.items(), key=lambda kv: (-kv[1], best[kv[0]]))


def fuse_series_candidates(
    query: str,
    dense_docs: list[dict],
    bm25_hits: list[tuple[str, float]],
    *,
    k: int = 10,
    max_distance: float = 0.65,
    rrf_k: int = _RRF_K,
    rerank: bool = _HYBRID_RERANK,
    regional: bool = _HYBRID_REGIONAL,
) -> list[dict]:
    """Fusiona el ranking denso y el BM25 y devuelve filas de candidato del catálogo.

    - ``dense_docs``: salida de ``retrieve`` (orden por distancia). Solo entran a la fusión
      los que cumplen ``distancia <= max_distance``.
    - Si ningún documento denso cumple el umbral se devuelve ``[]``: se conserva la
      semántica previa de «sin series cercanas» (la usan los guardas de dominio y los
      planificadores para caer a reglas); BM25 solo reordena/complementa.
    - Cada fila lleva ``rag_score`` (puntaje RRF normalizado a [0, 1], que define el
      orden), ``rag_distance`` si la serie apareció en el ranking denso y ``rag_origen``.
    """
    from app.catalog.metadata_catalog import get_catalog

    distances: dict[str, float] = {}
    dense_codes: list[str] = []
    for doc in dense_docs:
        code = str(doc.get("ref_id", "")).strip().upper()
        dist = doc.get("distance")
        if not code or code in distances or dist is None:
            continue
        distances[code] = float(dist)
        if float(dist) <= max_distance:
            dense_codes.append(code)
    if not dense_codes:
        return []

    bm25_codes = [c for c, _ in bm25_hits]
    fused = reciprocal_rank_fusion([dense_codes, bm25_codes], k=rrf_k)
    max_score = 2.0 / (rrf_k + 1)  # primer lugar en ambas listas
    dense_set, bm25_set = set(dense_codes), set(bm25_codes)

    cat = get_catalog()
    out: list[dict] = []
    for code, score in fused:
        meta = cat.get(code)
        if not meta:
            continue
        row = meta.to_api_dict()
        if code in distances:
            row["rag_distance"] = round(distances[code], 4)
        row["rag_score"] = round(score / max_score, 4)
        row["rag_origen"] = (
            "ambos" if code in dense_set and code in bm25_set
            else "denso" if code in dense_set else "bm25"
        )
        out.append(row)

    if rerank:
        out = _rerank_series_hits(query, out, base_key="rag_score")
    if regional:
        out = expand_regional_candidates(query, out, limit=max(k * 2, 20))
        for row in out:
            row.setdefault("rag_origen", "expansion_regional")
    return out[:k]


async def series_candidates_for_query(
    query: str,
    *,
    k: int = 10,
    max_distance: float = 0.65,
) -> list[dict]:
    """
    Recupera series BCRP relevantes con búsqueda híbrida (BM25 + embeddings, fusión RRF)
    y las devuelve en formato de candidato (compatible con gather_catalog_candidates /
    format_candidates_for_prompt). Si BM25 falla se usa solo el ranking denso.
    """
    if not is_rag_available():
        return []

    dense_text = expand_query_for_rag(query) if _HYBRID_EXPAND_DENSE else query
    bm25_text = expand_query_for_rag(query) if _HYBRID_EXPAND_BM25 else query

    # Primero el ranking denso: si OpenAI/pgvector fallan, el error se propaga como antes
    # (los llamadores ya lo manejan) sin gastar CPU en BM25. BM25 añade ~60-140 ms frente a
    # ~3,4 s de pgvector (medido en evaluation/calibrar_hibrido.py).
    dense_docs = await retrieve(
        dense_text, k=_HYBRID_DEPTH, doc_types=["series"], max_distance=1.0
    )
    if not dense_docs:
        return []
    try:
        bm25_hits = await bm25_rank_series(bm25_text, _HYBRID_DEPTH)
    except Exception as exc:  # p. ej. rank_bm25 no instalado: se degrada a solo denso
        print(f"[RAG] BM25 no disponible ({type(exc).__name__}): {exc}")
        bm25_hits = []
    return fuse_series_candidates(
        query,
        dense_docs,
        bm25_hits,
        k=k,
        max_distance=max_distance,
        rrf_k=_RRF_K,
        rerank=_HYBRID_RERANK,
        regional=_HYBRID_REGIONAL,
    )


async def rag_stats() -> dict:
    """Conteo de documentos indexados por tipo."""
    from app.core.db import is_db_available, get_session
    if not is_db_available():
        return {"available": False, "counts": {}}
    from sqlalchemy import select, func
    from app.core.models import RagDocument
    async with get_session() as session:
        rows = await session.execute(
            select(RagDocument.doc_type, func.count()).group_by(RagDocument.doc_type)
        )
        counts = {doc_type: int(n) for doc_type, n in rows.all()}
    return {"available": True, "counts": counts, "total": sum(counts.values())}
