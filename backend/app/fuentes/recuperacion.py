"""Recuperación de fragmentos de documentos oficiales para el informe del analista.

Diseño (todo determinista salvo el embedding de la consulta):
1. **Híbrida**: ranking denso (pgvector, búsqueda EXACTA en ``rag_fuentes``, una sola
   ida y vuelta) + BM25 en memoria sobre los mismos fragmentos, fusionados con
   RRF (como la recuperación de series).
2. **Temporal**: los fragmentos cuyo período analizado se superpone con el período
   graficado van primero (y, dentro de ellos, los más cercanos al final del período);
   si no hay, se cae a los más cercanos, como mucho ``DOC_MAX_GAP_MONTHS`` meses fuera.
3. **Temática**: cada fuente declara sus ``temas`` en ``data/fuentes_documentos.json``;
   las fuentes cuyo tema aparece en la consulta, las series o su categoría pesan más.
4. **Diversidad**: MMR (similitud léxica) con como mucho 2 fragmentos por documento.
5. **Tope de contexto**: de cada fragmento se entrega el pasaje más pertinente (ventana
   de oraciones), con un total de ``DOC_CONTEXT_TOKENS`` tokens aproximados.
No se usa un reordenamiento con LLM: añadiría una llamada por informe sin evidencia de
mejora en este corpus pequeño.
"""
from __future__ import annotations

import asyncio
import math
import os
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from typing import Optional

from app.core.runtime_log import debug, warn
from app.fuentes import DOC_TYPES_EXTERNOS
from app.fuentes.texto import dividir_oraciones, meses_entre

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOP = {
    "de", "la", "el", "en", "y", "a", "los", "las", "del", "que", "por", "con", "se", "un",
    "una", "su", "al", "lo", "como", "mas", "para", "es", "o", "sus", "le", "ha", "fue",
    "entre", "respecto", "segun", "sobre", "este", "esta", "mes", "ano", "periodo",
}
# Palabras que suelen introducir una explicación (el «por qué»).
_CAUSAL = (
    "debido", "explicad", "sustentad", "impulsad", "influenciad", "determinad", "por el",
    "por la", "por los", "por las", "por menor", "por mayor", "atribu", "como consecuencia",
    "resultado de", "factores", "contrarrest", "incidencia", "a causa",
)


def is_doc_sources_enabled() -> bool:
    """Interruptor ``DOC_SOURCES`` (activo por defecto; 0 excluye SOLO los documentos
    oficiales nuevos y deja el glosario, la metodología y las fichas de siempre)."""
    return os.getenv("DOC_SOURCES", "1").strip().lower() not in ("0", "false", "no", "off")


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def tokenizar(text: str) -> list[str]:
    t = unicodedata.normalize("NFKD", (text or "").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return [w for w in _TOKEN_RE.findall(t) if w not in _STOP]


def _norm(text: str) -> str:
    return " ".join(tokenizar(text))


# ---------------------------------------------------------------------------
# Índice en memoria
# ---------------------------------------------------------------------------

@dataclass
class FragmentoIndexado:
    ref_id: str
    doc_id: str
    doc_type: str
    title: str
    content: str
    category: str  # nombre de la serie documental (p. ej. «Informe Técnico Producción Nacional»)
    source: str
    url: str
    published: Optional[str]
    period_start: Optional[str]
    period_end: Optional[str]
    pages: Optional[str]


class IndiceFuentes:
    """BM25 sobre los fragmentos oficiales (mismo texto que se embebió, sin vectores)."""

    def __init__(self, frags: list[FragmentoIndexado]):
        from rank_bm25 import BM25Okapi

        self.frags = sorted(frags, key=lambda f: f.ref_id)
        self.by_ref = {f.ref_id: f for f in self.frags}
        self.tokens = [
            tokenizar(f"{f.category} {f.period_end or ''} {f.title} {f.content}") for f in self.frags
        ]
        self.tok_by_ref = {f.ref_id: set(t) for f, t in zip(self.frags, self.tokens)}
        self.bm25 = BM25Okapi(self.tokens) if self.frags else None
        self.built = time.time()

    def rank(self, text: str, depth: int) -> list[tuple[str, float]]:
        import numpy as np

        q = tokenizar(text)
        if not q or self.bm25 is None:
            return []
        scores = self.bm25.get_scores(q)
        order = np.argsort(-scores, kind="stable")[:depth]
        return [(self.frags[i].ref_id, float(scores[i])) for i in order if scores[i] > 0]


_indice: Optional[IndiceFuentes] = None
_indice_lock = threading.Lock()


def invalidar_indice() -> None:
    """Tras una ingesta: el próximo informe recarga los fragmentos."""
    global _indice
    with _indice_lock:
        _indice = None


async def _leer_fragmentos() -> list[FragmentoIndexado]:
    from sqlalchemy import select

    from app.core.db import run_with_retry
    from app.core.models import RagFuente as R

    async def _read(session) -> list[FragmentoIndexado]:
        rows = await session.execute(
            select(R.ref_id, R.doc_id, R.doc_type, R.title, R.content, R.category, R.source,
                   R.url, R.published, R.period_start, R.period_end, R.pages)
            .where(R.doc_type.in_(DOC_TYPES_EXTERNOS))
        )
        return [FragmentoIndexado(*[("" if v is None and i < 8 else v) for i, v in enumerate(r)])
                for r in rows.all()]

    return await run_with_retry(_read)


async def obtener_indice() -> Optional[IndiceFuentes]:
    """Índice en memoria (se construye una vez y se renueva cada ``DOC_INDEX_TTL_S``,
    para ver ingestas hechas por otro proceso, p. ej. el CLI)."""
    global _indice
    ttl = _int_env("DOC_INDEX_TTL_S", 3600)
    cur = _indice
    if cur is not None and time.time() - cur.built <= ttl:
        return cur
    frags = await _leer_fragmentos()
    idx = await asyncio.to_thread(IndiceFuentes, frags)
    with _indice_lock:
        _indice = idx
    debug(f"[Fuentes] Índice de documentos oficiales: {len(frags)} fragmentos")
    return idx


async def calentar_indice() -> None:
    """Precarga opcional al arrancar la API (nunca impide arrancar)."""
    try:
        from app.analysis.rag import is_rag_available

        if is_rag_available() and is_doc_sources_enabled():
            await obtener_indice()
    except Exception as exc:
        warn(f"Fuentes: índice de documentos no precargado ({type(exc).__name__}): {exc}")


async def _ranking_denso(qvec: list[float], depth: int) -> dict[str, float]:
    """``{ref_id: distancia coseno}`` de los ``depth`` fragmentos más cercanos (exacto)."""
    from sqlalchemy import select

    from app.core.db import run_with_retry
    from app.core.models import RagFuente as R

    async def _search(session) -> dict[str, float]:
        dist = R.embedding.cosine_distance(qvec)
        # ``rag_fuentes`` no tiene índice vectorial: búsqueda EXACTA sobre unos miles de filas.
        rows = await session.execute(
            select(R.ref_id, dist.label("d")).where(R.doc_type.in_(DOC_TYPES_EXTERNOS))
            .order_by(dist).limit(depth)
        )
        return {ref: float(d) for ref, d in rows.all() if d is not None}

    return await run_with_retry(_search)


# ---------------------------------------------------------------------------
# Puntajes (funciones puras)
# ---------------------------------------------------------------------------

def ym(date: Optional[str], *, fin: bool = False) -> Optional[str]:
    """``2021``, ``2021-03``, ``2021-03-15`` → ``YYYY-MM`` (año suelto: enero o diciembre)."""
    m = re.match(r"^\s*(\d{4})(?:[-/](\d{1,2}))?", str(date or ""))
    if not m:
        return None
    mes = int(m.group(2)) if m.group(2) else (12 if fin else 1)
    return f"{int(m.group(1)):04d}-{max(1, min(12, mes)):02d}"


def desfase_meses(ps: Optional[str], pe: Optional[str], desde: str, hasta: str) -> Optional[int]:
    """0 si [ps, pe] se superpone con [desde, hasta]; si no, meses hasta el borde más
    cercano. ``None`` si el fragmento no tiene período (p. ej. un glosario)."""
    if not pe:
        return None
    ps = ps or pe
    if ps <= hasta and pe >= desde:
        return 0
    return meses_entre(pe, desde) if pe < desde else meses_entre(hasta, ps)


def factor_temporal(ps: Optional[str], pe: Optional[str], desde: str, hasta: str) -> float:
    """1,0 si cubre el final del período graficado; decrece hacia el inicio del período
    (hasta 0,75) y cae a la mitad cada 6 meses fuera de él. Sin período: 0,8."""
    gap = desfase_meses(ps, pe, desde, hasta)
    if gap is None:
        return 0.8
    if gap == 0:
        lejania = max(0, meses_entre(pe, hasta)) if pe else 0
        return 1.0 - 0.25 * min(1.0, lejania / 24)
    return 0.5 * 0.5 ** (gap / 6)


def temas_por_serie(config: dict) -> dict[str, list[str]]:
    """``{nombre de la serie documental: [temas normalizados]}`` desde la configuración
    (fuentes descargadas y tipos de la carpeta de entrada; un tipo sin ``temas`` hereda
    los de la fuente con su mismo nombre)."""
    out = {
        f.get("nombre", ""): [_norm(t) for t in f.get("temas", []) if _norm(t)]
        for f in config.get("fuentes", [])
    }
    entrada = config.get("entrada") or {}
    for t in [*entrada.get("tipos", []), *([entrada["otro"]] if entrada.get("otro") else [])]:
        name = t.get("nombre", "")
        if "temas" in t:
            out[name] = [_norm(x) for x in t["temas"] if _norm(x)]
        else:
            out.setdefault(name, [])
    return out


def factores_tematicos(texto_tema: str, temas: dict[str, list[str]]) -> dict[str, float]:
    """1,0 para las series documentales con algún tema presente en ``texto_tema``; 0,6 para
    las demás. Si ninguna coincide, todas valen 1,0 (no se castiga a nadie)."""
    blob = f" {_norm(texto_tema)} "
    hits = {name for name, ts in temas.items() if any(f" {t} " in blob for t in ts)}
    if not hits:
        return {name: 1.0 for name in temas}
    return {name: (1.0 if name in hits else 0.6) for name in temas}


def rrf(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for r, ref in enumerate(dict.fromkeys(ranking), start=1):
            scores[ref] = scores.get(ref, 0.0) + 1.0 / (k + r)
    return scores


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def mmr(
    candidatos: list[tuple[str, float]],
    tokens: dict[str, set[str]],
    doc_de: dict[str, str],
    *,
    k: int,
    lam: float = 0.7,
    max_por_doc: int = 2,
) -> list[str]:
    """Maximal Marginal Relevance con similitud léxica (Jaccard) entre fragmentos.

    ``candidatos``: (ref_id, relevancia) en orden; ``doc_de``: documento de cada fragmento
    (como mucho ``max_por_doc`` fragmentos por documento).
    """
    if not candidatos:
        return []
    top = max(s for _, s in candidatos) or 1.0
    rel = {r: s / top for r, s in candidatos}
    elegidos: list[str] = []
    por_doc: dict[str, int] = {}
    restantes = [r for r, _ in candidatos]
    while restantes and len(elegidos) < k:
        best, best_val = None, -math.inf
        for r in restantes:
            if por_doc.get(doc_de.get(r, r), 0) >= max_por_doc:
                continue
            sim = max((_jaccard(tokens.get(r, set()), tokens.get(e, set())) for e in elegidos), default=0.0)
            val = lam * rel[r] - (1 - lam) * sim
            if val > best_val:
                best, best_val = r, val
        if best is None:
            break
        elegidos.append(best)
        por_doc[doc_de.get(best, best)] = por_doc.get(doc_de.get(best, best), 0) + 1
        restantes.remove(best)
    return elegidos


def seleccionar_pasaje(texto: str, consulta: set[str], max_chars: int) -> str:
    """Ventana de oraciones consecutivas (≤ ``max_chars``) con más términos de la consulta
    y señales causales; el fragmento entero si ya cabe."""
    texto = re.sub(r"\s+", " ", texto or "").strip()
    if len(texto) <= max_chars:
        return texto
    sents = dividir_oraciones(texto) or [texto]

    def score(s: str) -> float:
        toks = set(tokenizar(s))
        low = _norm(s)
        return len(toks & consulta) + (1.5 if any(c in f" {low}" for c in _CAUSAL) else 0.0)

    scores = [score(s) for s in sents]
    best, best_val = (0, 1), -1.0
    for i in range(len(sents)):
        total, length, j = 0.0, 0, i
        while j < len(sents) and length + len(sents[j]) + 1 <= max_chars:
            total += scores[j]
            length += len(sents[j]) + 1
            j += 1
        if j == i:  # una oración más larga que el tope
            j, total = i + 1, scores[i]
        if total > best_val:
            best, best_val = (i, j), total
    i, j = best
    out = " ".join(sents[i:j])
    if len(out) > max_chars:
        out = out[:max_chars].rsplit(" ", 1)[0] + "…"
    return ("… " if i > 0 else "") + out + (" …" if j < len(sents) and not out.endswith("…") else "")


# ---------------------------------------------------------------------------
# Recuperación para el informe
# ---------------------------------------------------------------------------

def _temas_config() -> dict[str, list[str]]:
    try:
        from app.fuentes.descubrimiento import cargar_config

        return temas_por_serie(cargar_config())
    except Exception:
        return {}


def ordenar_candidatos(
    idx: IndiceFuentes,
    dense: dict[str, float],
    bm25: list[tuple[str, float]],
    *,
    desde: str,
    hasta: str,
    texto_tema: str,
    temas: dict[str, list[str]],
    max_distance: float,
    max_gap: int,
    max_distance_sin_tema: float = 0.45,
) -> list[tuple[str, float]]:
    """Candidatos elegibles con su puntaje final = RRF normalizado × temporal × temático.

    Si el tema de la consulta no coincide con ninguna fuente (p. ej. «tipo de cambio» con
    solo informes del INEI de producción y precios), se exige más parecido semántico
    (``max_distance_sin_tema``): así no entran fragmentos tangenciales.
    """
    # Solo cuentan los temas de fuentes que tienen fragmentos indexados (una fuente
    # bloqueada no debe «cubrir» el tema de la consulta).
    presentes = {f.category for f in idx.frags}
    temas = {k: v for k, v in temas.items() if k in presentes}
    tema = factores_tematicos(texto_tema, temas)
    if temas and set(tema.values()) == {1.0} and not any(
        f" {t} " in f" {_norm(texto_tema)} " for ts in temas.values() for t in ts
    ):
        max_distance = min(max_distance, max_distance_sin_tema)
    dense_ok = bool(dense)
    elegibles: dict[str, float] = {}
    for ref in set(dense) | {r for r, _ in bm25}:
        f = idx.by_ref.get(ref)
        if f is None:
            continue
        if dense_ok and dense.get(ref, 9.0) > max_distance:
            continue  # sin parecido semántico suficiente (un acierto léxico casual)
        gap = desfase_meses(f.period_start, f.period_end, desde, hasta)
        if gap is not None and gap > max_gap:
            continue
        elegibles[ref] = factor_temporal(f.period_start, f.period_end, desde, hasta)
    if not elegibles:
        return []
    d_rank = [r for r, _ in sorted(dense.items(), key=lambda kv: kv[1]) if r in elegibles]
    b_rank = [r for r, _ in bm25 if r in elegibles]
    fused = rrf([d_rank, b_rank] if dense_ok else [b_rank])
    max_rrf = (2 if dense_ok else 1) / 61
    out = []
    for ref, s in fused.items():
        f = idx.by_ref[ref]
        out.append((ref, s / max_rrf * elegibles[ref] * tema.get(f.category, 1.0)))
    out.sort(key=lambda kv: (-kv[1], kv[0]))
    return out


async def recuperar_fragmentos(
    query: str,
    *,
    labels: list[str] | tuple[str, ...] = (),
    categoria: str = "",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    k: Optional[int] = None,
) -> list[dict]:
    """Fragmentos oficiales para el CONTEXTO DOCUMENTAL del informe (best-effort: [] si
    no hay RAG, índice vacío o ``DOC_SOURCES=0``)."""
    if not is_doc_sources_enabled():
        return []
    from app.analysis.rag import embed_query, is_rag_available

    if not is_rag_available():
        return []
    k = k or _int_env("DOC_REPORT_K", 3)
    idx = await obtener_indice()
    if idx is None or not idx.frags:
        return []
    hasta = ym(date_to, fin=True) or time.strftime("%Y-%m")
    desde = ym(date_from) or hasta
    texto = " ".join([query, *[l for l in labels if l]]).strip()
    texto_tema = f"{texto} {categoria}"

    qvec = await embed_query(texto)
    dense, bm25 = await asyncio.gather(
        _ranking_denso(qvec, _int_env("DOC_DENSE_DEPTH", 300)),
        asyncio.to_thread(idx.rank, f"{texto} {categoria}", 300),
    )
    ordenados = ordenar_candidatos(
        idx, dense, bm25, desde=desde, hasta=hasta, texto_tema=texto_tema,
        temas=_temas_config(), max_distance=float(os.getenv("DOC_MAX_DISTANCE", "0.72")),
        max_gap=_int_env("DOC_MAX_GAP_MONTHS", 12),
        max_distance_sin_tema=float(os.getenv("DOC_MAX_DISTANCE_SIN_TEMA", "0.45")),
    )[:20]
    tokens = {r: idx.tok_by_ref.get(r, set()) for r, _ in ordenados}
    elegidos = mmr(ordenados, tokens, {r: idx.by_ref[r].doc_id for r, _ in ordenados}, k=k)

    presupuesto = _int_env("DOC_CONTEXT_TOKENS", 900)
    max_chars = max(300, presupuesto * 4 // max(1, len(elegidos)))
    consulta = set(tokenizar(texto))
    score = dict(ordenados)
    out: list[dict] = []
    for ref in elegidos:
        f = idx.by_ref[ref]
        first_page = (f.pages or "").split("-")[0]
        d = dense.get(ref)
        out.append({
            "doc_type": f.doc_type,
            "ref_id": f.ref_id,
            "doc_id": f.doc_id,
            "title": f.title,
            "category": f.category,
            "content": seleccionar_pasaje(f.content, consulta, max_chars),
            "source": f.source,
            "url": f"{f.url}#page={first_page}" if f.url and first_page.isdigit() else f.url,
            "published": f.published,
            "period_start": f.period_start,
            "period_end": f.period_end,
            "pages": f.pages,
            "distance": d,
            "similarity": round(1 - d, 4) if d is not None else None,
            "score": round(score.get(ref, 0.0), 4),
            "match": "fuentes",
        })
    return out
