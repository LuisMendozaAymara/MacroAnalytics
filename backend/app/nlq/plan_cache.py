"""Caché semántica de planes validados: RAG sobre consultas anteriores.

Cada respuesta que terminó bien (plan del planificador, datos de BCRPData para TODAS las
series planificadas, sin cambios de serie por falta de datos) se guarda con el embedding
de la pregunta, su ``QueryFrame`` (conceptos y calificadores), las series elegidas POR
CONCEPTO y el periodo. Ante una consulta nueva se recuperan los planes más parecidos y se
usan como una señal más de la recuperación, nunca como copia ciega:

- solo planes con similitud ≥ ``PLAN_CACHE_MIN_SIM`` (coseno de embeddings; sin
  embeddings, Jaccard de palabras);
- cada concepto de la consulta actual se empareja con un concepto del plan previo con
  los MISMOS calificadores (moneda, departamentos, frecuencia, tipo de valor, lectura,
  desglose regional, tema) y un texto parecido;
- las series previas deben existir en el catálogo y tener datos en el periodo actual;
- la serie previa entra como candidata (origen «cache») y se señala al LLM de selección;
  solo una consulta casi idéntica (≥ ``PLAN_CACHE_SAME_SIM``) o un concepto sin lectura en
  el ranker la adoptan como recomendación del ranker.

Variables de entorno:

- ``PLAN_CACHE``: ``1`` (defecto en la aplicación) lee y escribe; ``0`` la apaga (lo que
  deben usar las corridas de evaluación para medir sin memoria de corridas previas);
  ``escritura`` solo guarda (una corrida medida sin lecturas que deja la caché lista para
  una segunda pasada).
- ``PLAN_CACHE_BACKEND``: ``bd`` (tabla pgvector ``plan_cache``), ``archivo`` (JSON en
  ``PLAN_CACHE_FILE``) o ``memoria``; por defecto ``bd`` si hay base de datos y si no
  ``archivo``.
- ``PLAN_CACHE_NAMESPACE`` (defecto ``app``): separa, por ejemplo, la evaluación de la
  aplicación.
- ``PLAN_CACHE_MIN_SIM`` (0,90), ``PLAN_CACHE_SAME_SIM`` (0,97), ``PLAN_CACHE_TTL_DAYS``
  (30: las revisiones del catálogo invalidan planes viejos).
"""
from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from app.core.runtime_log import debug

_OFF = {"0", "off", "no", "false", "apagado", "apagada"}
_WRITE_ONLY = {"escritura", "write", "solo_escritura", "w"}


def mode() -> str:
    """«off», «escritura» o «lectura_escritura» según ``PLAN_CACHE``."""
    raw = os.getenv("PLAN_CACHE", "1").strip().lower()
    if raw in _OFF:
        return "off"
    if raw in _WRITE_ONLY:
        return "escritura"
    return "lectura_escritura"


def read_enabled() -> bool:
    return mode() == "lectura_escritura"


def write_enabled() -> bool:
    return mode() != "off"


def namespace() -> str:
    return (os.getenv("PLAN_CACHE_NAMESPACE") or "app").strip()[:64] or "app"


_JACCARD_MIN = 0.8


def min_similarity() -> float:
    return float(os.getenv("PLAN_CACHE_MIN_SIM", "0.90"))


def same_similarity() -> float:
    return float(os.getenv("PLAN_CACHE_SAME_SIM", "0.97"))


def _ttl_days() -> float:
    return float(os.getenv("PLAN_CACHE_TTL_DAYS", "30"))


# ---------------------------------------------------------------------------
# Entradas y similitud
# ---------------------------------------------------------------------------

QUALIFIERS = ("currency", "departments", "frequency", "value_kind", "reading",
              "regional_breakdown", "is_theme")


@dataclass
class PlanEntry:
    query: str
    concepts: list[dict]  # texto, mención, calificadores y «codes» (series elegidas)
    date_from: str
    date_to: str
    period_explicit: bool = False
    period_expression: str = ""
    analysis_type: str = ""
    vector: Optional[list[float]] = None
    created_at: str = ""
    namespace: str = "app"

    def to_dict(self) -> dict:
        return {
            "query": self.query, "concepts": self.concepts, "date_from": self.date_from,
            "date_to": self.date_to, "period_explicit": self.period_explicit,
            "period_expression": self.period_expression, "analysis_type": self.analysis_type,
            "created_at": self.created_at, "namespace": self.namespace,
        }

    @classmethod
    def from_dict(cls, d: dict, vector: Optional[list[float]] = None) -> "PlanEntry":
        return cls(
            query=str(d.get("query") or ""), concepts=list(d.get("concepts") or []),
            date_from=str(d.get("date_from") or ""), date_to=str(d.get("date_to") or ""),
            period_explicit=bool(d.get("period_explicit")),
            period_expression=str(d.get("period_expression") or ""),
            analysis_type=str(d.get("analysis_type") or ""), vector=vector,
            created_at=str(d.get("created_at") or ""), namespace=str(d.get("namespace") or "app"),
        )


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _words(text: str) -> set[str]:
    from app.catalog import series_ranker as sr

    return {t for t in sr.tokens(text or "") if len(t) > 2 and not t.isdigit()}


def jaccard(a: str, b: str) -> float:
    wa, wb = _words(a), _words(b)
    return len(wa & wb) / len(wa | wb) if wa and wb else 0.0


def similarity(query: str, vector: Optional[list[float]], entry: PlanEntry) -> float:
    if vector and entry.vector:
        return cosine(vector, entry.vector)
    return jaccard(query, entry.query)


def _expired(entry: PlanEntry) -> bool:
    if not entry.created_at:
        return False
    try:
        created = datetime.fromisoformat(entry.created_at)
    except ValueError:
        return False
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - created > timedelta(days=_ttl_days())


def concept_record(concept, codes: list[str]) -> dict:
    """Concepto del marco + series elegidas (lo que se guarda por concepto)."""
    return {
        "text": concept.text, "mention": concept.mention,
        "currency": concept.currency, "departments": sorted(concept.departments),
        "frequency": concept.frequency, "value_kind": concept.value_kind,
        "reading": concept.reading, "regional_breakdown": bool(concept.regional_breakdown),
        "is_theme": bool(concept.is_theme), "codes": list(codes),
    }


def compatible(concept, cached: dict) -> bool:
    """Mismos calificadores y un texto parecido (reformulación o mención)."""
    current = concept_record(concept, [])
    for q in QUALIFIERS:
        if q == "departments":
            if sorted(cached.get(q) or []) != current[q]:
                return False
        elif (cached.get(q) or ("" if q not in ("regional_breakdown", "is_theme") else False)) != current[q]:
            return False
    return max(
        jaccard(concept.text, cached.get("text", "")),
        jaccard(concept.mention or concept.text, cached.get("mention") or cached.get("text", "")),
    ) >= 0.5


# ---------------------------------------------------------------------------
# Almacenes
# ---------------------------------------------------------------------------


class MemoryStore:
    def __init__(self) -> None:
        self.entries: list[PlanEntry] = []

    async def search(self, query: str, vector: Optional[list[float]], ns: str, k: int = 3
                     ) -> list[tuple[float, PlanEntry]]:
        scored = [
            (similarity(query, vector, e), e) for e in self.entries
            if e.namespace == ns and not _expired(e)
        ]
        scored.sort(key=lambda t: -t[0])
        return scored[:k]

    async def add(self, entry: PlanEntry) -> None:
        key = (entry.namespace, _norm_query(entry.query))
        self.entries = [e for e in self.entries if (e.namespace, _norm_query(e.query)) != key]
        self.entries.append(entry)
        self._after_add()

    def _after_add(self) -> None:
        if len(self.entries) > 5000:
            self.entries = self.entries[-5000:]


class FileStore(MemoryStore):
    """JSON local (sin BD): útil en desarrollo y para la segunda pasada de evaluación."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
            self.entries = [PlanEntry.from_dict(d, d.get("vector")) for d in raw]
        except Exception as exc:
            debug(f"Caché de planes (archivo) ilegible: {type(exc).__name__}")
            self.entries = []

    def _after_add(self) -> None:
        super()._after_add()
        rows = []
        for e in self.entries:
            d = e.to_dict()
            d["vector"] = [round(x, 5) for x in e.vector] if e.vector else None
            rows.append(d)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)


class DbStore:
    """Tabla ``plan_cache`` con pgvector (se crea al primer uso)."""

    _ready = False

    async def _ensure(self, session) -> None:
        if DbStore._ready:
            return
        from sqlalchemy import text

        from app.core.models import EMBED_DIM

        await session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS plan_cache (
                id BIGSERIAL PRIMARY KEY,
                namespace VARCHAR(64) NOT NULL,
                query_norm TEXT NOT NULL,
                embedding vector({EMBED_DIM}) NOT NULL,
                payload TEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT now(),
                UNIQUE (namespace, query_norm)
            )"""))
        DbStore._ready = True

    async def search(self, query: str, vector: Optional[list[float]], ns: str, k: int = 3
                     ) -> list[tuple[float, PlanEntry]]:
        if not vector:
            return []
        from sqlalchemy import text

        from app.core.db import get_session

        vec = "[" + ",".join(f"{x:.6f}" for x in vector) + "]"
        async with get_session() as session:
            await self._ensure(session)
            rows = (await session.execute(text(
                "SELECT payload, 1 - (embedding <=> CAST(:v AS vector)) AS sim FROM plan_cache "
                "WHERE namespace = :ns AND created_at > now() - make_interval(days => :days) "
                "ORDER BY embedding <=> CAST(:v AS vector) LIMIT :k"
            ), {"v": vec, "ns": ns, "days": int(_ttl_days()), "k": k})).all()
        return [(float(sim), PlanEntry.from_dict(json.loads(payload))) for payload, sim in rows]

    async def add(self, entry: PlanEntry) -> None:
        if not entry.vector:
            return
        from sqlalchemy import text

        from app.core.db import get_session

        vec = "[" + ",".join(f"{x:.6f}" for x in entry.vector) + "]"
        async with get_session() as session:
            await self._ensure(session)
            await session.execute(text(
                "INSERT INTO plan_cache (namespace, query_norm, embedding, payload, created_at) "
                "VALUES (:ns, :q, CAST(:v AS vector), :p, now()) "
                "ON CONFLICT (namespace, query_norm) DO UPDATE SET embedding = EXCLUDED.embedding, "
                "payload = EXCLUDED.payload, created_at = now()"
            ), {"ns": entry.namespace, "q": _norm_query(entry.query), "v": vec,
                "p": json.dumps(entry.to_dict(), ensure_ascii=False)})


_store: Any = None
_store_key: Optional[tuple] = None
_store_fixed = False  # almacén fijado con ``set_store`` (pruebas)


def _norm_query(q: str) -> str:
    from app.nlq.frame import normalize_query_key

    return normalize_query_key(q)


def get_store():
    """Almacén según ``PLAN_CACHE_BACKEND`` (se reconstruye si cambia la configuración)."""
    global _store, _store_key
    if _store_fixed and _store is not None:
        return _store
    backend = (os.getenv("PLAN_CACHE_BACKEND") or "").strip().lower()
    if not backend:
        from app.core.db import is_db_available

        backend = "bd" if is_db_available() else "archivo"
    path = os.getenv("PLAN_CACHE_FILE") or ""
    key = (backend, path)
    if _store is None or _store_key != key:
        if backend == "memoria":
            _store = MemoryStore()
        elif backend == "bd":
            _store = DbStore()
        else:
            from app.paths import DATA_DIR

            _store = FileStore(Path(path) if path else DATA_DIR / "cache" / "planes.json")
        _store_key = key
    return _store


def set_store(store) -> None:
    """Pruebas: reemplaza el almacén (p. ej. ``MemoryStore`` con entradas falsas)."""
    global _store, _store_key, _store_fixed
    _store, _store_key, _store_fixed = store, None, True


# ---------------------------------------------------------------------------
# Lectura: pistas por concepto
# ---------------------------------------------------------------------------


@dataclass
class CacheHint:
    concept: int
    codes: list[str]
    similarity: float
    query: str


@dataclass
class CacheLookup:
    entries: list[tuple[float, PlanEntry]] = field(default_factory=list)
    hints: list[CacheHint] = field(default_factory=list)
    ms: int = 0
    error: str = ""

    def trace(self) -> dict:
        return {
            "planes_similares": [{"similitud": round(s, 3), "consulta": e.query[:120]}
                                 for s, e in self.entries],
            "pistas": [{"concepto": h.concept, "series": h.codes, "similitud": round(h.similarity, 3),
                        "consulta": h.query[:120]} for h in self.hints],
            "ms": self.ms, **({"error": self.error} if self.error else {}),
        }


async def query_vector(query: str) -> Optional[list[float]]:
    """Embedding de la pregunta (sale de la caché de embeddings si la recuperación
    especulativa ya lo pidió); None sin OpenAI."""
    try:
        from app.analysis import rag
        from app.nlq.llm_orchestrator import is_openai_available

        if not is_openai_available():
            return None
        vec = (await rag.embed_queries([query]))[0]
        return vec or None
    except Exception:
        return None


async def search(query: str, vector: Optional[list[float]] = None, k: int = 3) -> CacheLookup:
    """Planes previos con similitud suficiente (solo si la lectura está habilitada)."""
    out = CacheLookup()
    if not read_enabled():
        return out
    t0 = time.monotonic()
    try:
        if vector is None:
            vector = await query_vector(query)
        found = await get_store().search(query, vector, namespace(), k)
        # El umbral depende de cómo se comparó cada plan: coseno si ambos tienen
        # vector; Jaccard si al plan guardado le falta (p. ej. guardado sin OpenAI).
        out.entries = [
            (s, e) for s, e in found
            if s >= (min_similarity() if vector and e.vector else _JACCARD_MIN)
        ]
    except Exception as exc:  # la caché nunca rompe la consulta
        out.error = type(exc).__name__
        debug(f"Caché de planes no disponible: {type(exc).__name__}: {exc}")
    out.ms = int((time.monotonic() - t0) * 1000)
    return out


def hints_for(frame, lookup: CacheLookup) -> list[CacheHint]:
    """Series previas por concepto actual: calificadores iguales, texto parecido, códigos
    vigentes en el catálogo y con datos en el periodo actual."""
    from app.catalog.series_catalog import validate_codes
    from app.nlq.coverage import covers_period

    hints: list[CacheHint] = []
    if not lookup.entries:
        return hints
    p = frame.period
    for i, concept in enumerate(frame.concepts):
        for sim, entry in lookup.entries:
            # Primero el concepto en la misma posición; luego cualquiera compatible.
            order = ([entry.concepts[i]] if i < len(entry.concepts) else []) + entry.concepts
            match = next((c for c in order if compatible(concept, c)), None)
            if match is None:
                continue
            valid, _ = validate_codes([str(c).upper() for c in match.get("codes") or []])
            codes = [c for c in valid if covers_period(c, p.date_from, p.date_to) is not False]
            if codes:
                hints.append(CacheHint(i, codes, sim, entry.query))
                break
    lookup.hints = hints
    return hints


def apply_hints(concepts, hints: list[CacheHint]) -> None:
    """Las series previas entran como candidatas (al frente, origen «cache»). Con una
    consulta casi idéntica, o si el ranker no tiene lectura, pasan a ser la recomendada."""
    from app.nlq.retrieval_plan import Candidate

    for h in hints:
        if h.concept >= len(concepts):
            continue
        cc = concepts[h.concept]
        if getattr(cc, "countries", None):
            continue  # comparación entre países: el indicador y los países ya están decididos
        existing = {c.code: c for c in cc.candidates}
        front = []
        for code in h.codes:
            cand = existing.pop(code, None) or Candidate(code)
            cand.origin = "cache"
            front.append(cand)
        cc.candidates = front + [c for c in cc.candidates if c.code in existing]
        cc.cache_hint = {"series": list(h.codes), "similitud": round(h.similarity, 3),
                         "consulta": h.query[:160]}
        if h.similarity >= same_similarity() or not cc.pick:
            cc.pick = list(h.codes[: max(1, cc.max_pick)])
            if cc.status in ("none", "ambiguous"):
                cc.status = "ok"


# ---------------------------------------------------------------------------
# Escritura
# ---------------------------------------------------------------------------


async def remember(query: str, result, executed_series: list[str]) -> bool:
    """Guarda el plan si la respuesta se validó: plan del planificador (con series por
    concepto en la traza) y las series ejecutadas son exactamente las planificadas."""
    if not write_enabled():
        return False
    trace = getattr(result, "trace", None) or {}
    per_concept = trace.get("series_por_concepto")
    frame = trace.get("marco") or {}
    if not per_concept or not frame.get("concepts") or trace.get("cache_planes_omitir"):
        return False
    planned = list(dict.fromkeys(result.series))
    if not planned or list(dict.fromkeys(executed_series)) != planned:
        return False
    try:
        from app.nlq.frame import Concept

        concepts = []
        for raw, codes in zip(frame["concepts"], per_concept):
            c = Concept(**{k: raw.get(k) for k in Concept.__dataclass_fields__ if k in raw})
            concepts.append(concept_record(c, [x for x in codes if x in planned]))
        period = frame.get("period") or {}
        entry = PlanEntry(
            query=query.strip(), concepts=concepts, date_from=result.date_from,
            date_to=result.date_to, period_explicit=bool(result.period_explicit),
            period_expression=str(period.get("expression") or ""),
            analysis_type=result.analysis_type, vector=await query_vector(query),
            created_at=datetime.now(timezone.utc).isoformat(), namespace=namespace(),
        )
        await get_store().add(entry)
        return True
    except Exception as exc:
        debug(f"Caché de planes no escrita: {type(exc).__name__}: {exc}")
        return False


def reset() -> None:
    global _store, _store_key, _store_fixed
    _store, _store_key, _store_fixed = None, None, False
    DbStore._ready = False
