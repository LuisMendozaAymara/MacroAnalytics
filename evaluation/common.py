"""Utilidades compartidas del arnés de evaluación.

Contiene:
- carga de ``config.yaml``;
- procedencia (provenance) que se adjunta a TODO resultado guardado;
- cachés en disco (SQLite en ``evaluation/.cache``, ignorado por git) para respuestas de la
  API de BCRPData y embeddings de consulta;
- guardado de resultados en ``results/<nombre>_<AAAAmmdd-HHMMSS>_<commit>.json|csv``;
- rastreador de costos que ABORTA si el gasto estimado supera el presupuesto;
- inicialización del backend (catálogo y BD) como lo hace ``backend/main.py``.

Seguridad: las variables de entorno se cargan con python-dotenv dentro del proceso; este
módulo nunca imprime, registra ni guarda valores de ``backend/.env``.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import platform
import sqlite3
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

EVAL_DIR = Path(__file__).resolve().parent
REPO_DIR = EVAL_DIR.parent
BACKEND_DIR = REPO_DIR / "backend"
CONFIG_PATH = EVAL_DIR / "config.yaml"


# ---------------------------------------------------------------------------
# Configuración y rutas
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def load_config(path: Optional[str] = None) -> dict:
    """Lee ``config.yaml`` (una sola vez por proceso)."""
    import yaml

    cfg_path = Path(path) if path else CONFIG_PATH
    with cfg_path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def eval_path(*parts: str) -> Path:
    """Ruta absoluta dentro de ``evaluation/``."""
    return EVAL_DIR.joinpath(*parts)


def catalog_csv_path() -> Path:
    return (EVAL_DIR / load_config()["rutas"]["catalogo_csv"]).resolve()


def add_backend_to_path() -> None:
    """Permite ``import app...`` del backend sin instalarlo."""
    p = str(BACKEND_DIR)
    if p not in sys.path:
        sys.path.insert(0, p)


def file_sha256(path: Path) -> Optional[str]:
    if not Path(path).is_file():
        return None
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_async(coro):
    """Ejecuta una corrutina desde código síncrono."""
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# Inicialización del backend
# ---------------------------------------------------------------------------

_backend_state: dict[str, Any] = {}


def load_backend_env() -> bool:
    """Carga ``backend/.env`` en ``os.environ`` (sin sobrescribir ni imprimir nada)."""
    from dotenv import load_dotenv

    # EVAL_BACKEND_ENV: ruta a otro backend/.env (p. ej. al medir un commit antiguo desde un
    # worktree temporal, que no tiene .env propio). El archivo se carga igual, sin leerlo ni mostrarlo.
    env_file = Path(os.environ["EVAL_BACKEND_ENV"]) if os.environ.get("EVAL_BACKEND_ENV") else BACKEND_DIR / ".env"
    if env_file.is_file():
        load_dotenv(env_file, override=False)
        return True
    return False


def init_backend(*, db: bool = True, full_init_db: bool = False) -> dict:
    """Prepara el backend igual que ``backend/main.py``: .env, catálogo y (opcional) BD.

    - ``db=True`` prueba la conexión con ``SELECT 1`` y marca la BD como disponible
      (``app.core.db._db_available``) SIN crear tablas ni escribir eventos.
    - ``full_init_db=True`` llama a ``app.core.db.init_db()`` tal cual lo hace el lifespan de
      FastAPI (crea/migra tablas, siembra admin y registra un evento): úsese solo si se necesita.

    Devuelve un estado sin secretos: ``{env_cargado, catalogo_series, bd, openai}``.
    """
    if _backend_state.get("listo") and (not db or _backend_state.get("bd") is not None):
        return dict(_backend_state)

    env_loaded = load_backend_env()
    add_backend_to_path()

    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    state: dict[str, Any] = {
        "listo": True,
        "env_cargado": env_loaded,
        "catalogo_series": cat.size,
        "bd": None,
        "openai": None,
    }

    try:
        from app.nlq.llm_orchestrator import is_openai_available

        state["openai"] = bool(is_openai_available())
    except Exception as exc:  # pragma: no cover - depende del entorno
        state["openai"] = False
        state["openai_error"] = type(exc).__name__

    if db:
        state["bd"] = _connect_db(full_init_db)

    _backend_state.update(state)
    return dict(_backend_state)


def _connect_db(full_init_db: bool) -> bool:
    import app.core.db as dbmod

    if full_init_db:
        run_async(dbmod.init_db())
        return bool(dbmod.is_db_available())

    async def _ping() -> bool:
        from sqlalchemy import text

        async with dbmod.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True

    try:
        ok = run_async(_ping())
    except Exception:
        ok = False
    dbmod._db_available = ok  # noqa: SLF001 - mismo efecto que init_db() sin escrituras
    return ok


# ---------------------------------------------------------------------------
# Huella del corpus RAG
# ---------------------------------------------------------------------------

def _hash_rows(rows: list[tuple[str, str, str]]) -> str:
    """sha256 de las líneas ``doc_type|ref_id|content_hash`` ordenadas."""
    h = hashlib.sha256()
    for doc_type, ref_id, content_hash in sorted(rows):
        h.update(f"{doc_type}|{ref_id}|{content_hash}\n".encode("utf-8"))
    return h.hexdigest()


def corpus_fingerprint_local() -> dict:
    """Huella del corpus reconstruido desde el CSV + ``rag_corpus.py`` (sin BD ni red).

    Usa la misma fórmula de ``content_hash`` que ``app.analysis.rag.index_documents``, por lo
    que coincide con la huella de la BD si el índice está sincronizado con el CSV.
    """
    add_backend_to_path()
    from app.analysis.rag import _content_hash, build_corpus

    docs = build_corpus(include_series=True, series_limit=None)
    rows = [(d["doc_type"], d["ref_id"], _content_hash(d["content"])) for d in docs]
    por_tipo: dict[str, int] = {}
    for t, _, _ in rows:
        por_tipo[t] = por_tipo.get(t, 0) + 1
    return {"fuente": "csv+rag_corpus", "n_documentos": len(rows), "por_tipo": por_tipo,
            "hash": _hash_rows(rows)}


def corpus_fingerprint_db() -> Optional[dict]:
    """Huella del corpus indexado en ``rag_documents`` (requiere ``init_backend(db=True)``)."""
    add_backend_to_path()
    import app.core.db as dbmod

    if not dbmod.is_db_available():
        return None

    async def _fetch():
        from sqlalchemy import select
        from app.core.models import RagDocument

        async with dbmod.get_session() as session:
            res = await session.execute(
                select(RagDocument.doc_type, RagDocument.ref_id, RagDocument.content_hash)
            )
            return [(a, b, c) for a, b, c in res.all()]

    try:
        rows = run_async(_fetch())
    except Exception:
        return None
    por_tipo: dict[str, int] = {}
    for t, _, _ in rows:
        por_tipo[t] = por_tipo.get(t, 0) + 1
    return {"fuente": "bd:rag_documents", "n_documentos": len(rows), "por_tipo": por_tipo,
            "hash": _hash_rows(rows)}


def corpus_fingerprint(prefer_db: bool = True) -> dict:
    """Huella de la BD si está disponible; si no, la reconstruida desde el CSV."""
    if prefer_db:
        fp = corpus_fingerprint_db()
        if fp is not None:
            return fp
    return corpus_fingerprint_local()


# ---------------------------------------------------------------------------
# Procedencia
# ---------------------------------------------------------------------------

def _git(*args: str) -> Optional[str]:
    try:
        out = subprocess.run(
            ["git", *args], cwd=REPO_DIR, capture_output=True, text=True, timeout=15
        )
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:
        return None


@lru_cache(maxsize=1)
def git_info() -> dict:
    status = _git("status", "--porcelain", "--", "backend", "frontend")
    return {
        "commit": _git("rev-parse", "HEAD"),
        "commit_corto": _git("rev-parse", "--short", "HEAD"),
        "rama": _git("rev-parse", "--abbrev-ref", "HEAD"),
        # Solo cambios en código de producción (evaluation/ puede estar sin confirmar).
        "codigo_produccion_modificado": bool(status) if status is not None else None,
    }


def provenance(corpus: Optional[dict] = None, extra: Optional[dict] = None) -> dict:
    """Diccionario de procedencia que se adjunta a cada resultado.

    ``corpus``: huella ya calculada (evita recalcularla); si es ``None`` se calcula con
    ``corpus_fingerprint()`` (BD si está inicializada, si no CSV).
    """
    cfg = load_config()
    models = cfg["modelos"]
    prov = {
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git": git_info(),
        "modelos": {
            "generador": models["generador"],
            "juez": models["juez"],
            "embeddings": models["embeddings"],
            "dimension_embeddings": models["dimension_embeddings"],
        },
        "corpus": corpus if corpus is not None else corpus_fingerprint(),
        "catalogo_csv_sha256": file_sha256(catalog_csv_path()),
        "config_sha256": file_sha256(CONFIG_PATH),
        "golden_set_sha256": file_sha256(eval_path(cfg["golden_set"]["ruta"])),
        "semilla": cfg["semilla"],
        "python": sys.version.split()[0],
        "plataforma": platform.platform(),
    }
    if extra:
        prov.update(extra)
    return prov


# ---------------------------------------------------------------------------
# Guardado de resultados
# ---------------------------------------------------------------------------

def results_dir() -> Path:
    d = eval_path(load_config()["rutas"]["resultados"])
    d.mkdir(parents=True, exist_ok=True)
    return d


def result_stem(name: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    commit = git_info().get("commit_corto") or "sincommit"
    return f"{name}_{ts}_{commit}"


def save_results(
    name: str,
    data: Any,
    *,
    prov: Optional[dict] = None,
    rows: Optional[list[dict]] = None,
) -> dict[str, Path]:
    """Guarda ``{"procedencia": ..., "resultados": data}`` en JSON y, si hay ``rows``, un CSV
    con el mismo nombre base. Devuelve las rutas escritas."""
    stem = result_stem(name)
    out: dict[str, Path] = {}
    payload = {"procedencia": prov if prov is not None else provenance(), "resultados": data}
    jpath = results_dir() / f"{stem}.json"
    jpath.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    out["json"] = jpath
    if rows is not None:
        import pandas as pd

        cpath = results_dir() / f"{stem}.csv"
        pd.DataFrame(rows).to_csv(cpath, index=False, encoding="utf-8")
        out["csv"] = cpath
    return out


# ---------------------------------------------------------------------------
# Caché en disco (SQLite)
# ---------------------------------------------------------------------------

class DiskCache:
    """Caché clave→JSON en un archivo SQLite dentro de ``evaluation/.cache``."""

    def __init__(self, name: str, directory: Optional[Path] = None):
        base = directory or eval_path(load_config()["rutas"]["cache"])
        base.mkdir(parents=True, exist_ok=True)
        self.path = base / f"{name}.sqlite"
        self._lock = threading.Lock()
        with self._conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS cache (clave TEXT PRIMARY KEY, valor TEXT NOT NULL,"
                " creado REAL NOT NULL)"
            )

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    @staticmethod
    def make_key(*parts: Any) -> str:
        raw = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Any:
        with self._lock, self._conn() as c:
            row = c.execute("SELECT valor FROM cache WHERE clave = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set(self, key: str, value: Any) -> None:
        with self._lock, self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO cache (clave, valor, creado) VALUES (?, ?, ?)",
                (key, json.dumps(value, ensure_ascii=False), time.time()),
            )

    def __contains__(self, key: str) -> bool:
        return self.get(key) is not None

    def __len__(self) -> int:
        with self._lock, self._conn() as c:
            return int(c.execute("SELECT COUNT(*) FROM cache").fetchone()[0])


def fetch_series_cached(codes: list[str], date_from: str, date_to: str) -> dict:
    """``app.bcrp.bcrp_client.fetch_series`` con caché en disco.

    La primera llamada consulta la API pública de BCRPData; las siguientes reutilizan la
    respuesta guardada (reproducibilidad y no saturar la API). Los errores no se cachean.
    """
    add_backend_to_path()
    from app.bcrp.bcrp_client import fetch_series

    cache = _cache("bcrp_api")
    key = DiskCache.make_key("fetch_series", sorted(codes), list(codes), date_from, date_to)
    hit = cache.get(key)
    if hit is not None:
        return hit
    result = fetch_series(list(codes), date_from, date_to)
    cache.set(key, result)
    return result


async def embed_query_cached(text: str, tracker: Optional["CostTracker"] = None) -> list[float]:
    """Embedding de una consulta con caché en disco (modelo y dimensión de config.yaml).

    Usa el mismo cliente OpenAI que el backend (``get_openai_client``). Solo se paga la
    primera vez que se ve un texto exacto; el costo se registra en ``tracker``.
    """
    cfg = load_config()["modelos"]
    model, dims = cfg["embeddings"], int(cfg["dimension_embeddings"])
    cache = _cache("embeddings_consulta")
    key = DiskCache.make_key("emb", model, dims, text)
    hit = cache.get(key)
    if hit is not None:
        return hit

    add_backend_to_path()
    from app.nlq.llm_orchestrator import get_openai_client

    if tracker is not None:
        # Estimación previa conservadora (~1 token cada 3 caracteres) para no pasarse.
        tracker.ensure_can_spend(model, max(1, len(text) // 3), 0)
    client = get_openai_client()
    resp = await client.embeddings.create(model=model, input=[text], dimensions=dims)
    vec = list(resp.data[0].embedding)
    if tracker is not None:
        usage = getattr(resp, "usage", None)
        tokens = int(getattr(usage, "total_tokens", 0) or 0) or max(1, len(text) // 3)
        tracker.register(model, tokens, 0, etiqueta="embedding_consulta")
    cache.set(key, vec)
    return vec


_caches: dict[str, DiskCache] = {}


def _cache(name: str) -> DiskCache:
    if name not in _caches:
        _caches[name] = DiskCache(name)
    return _caches[name]


# ---------------------------------------------------------------------------
# Rastreador de costos
# ---------------------------------------------------------------------------

class PresupuestoExcedido(RuntimeError):
    """Se lanza cuando el gasto estimado acumulado superaría el presupuesto."""


@dataclass
class CostTracker:
    """Acumula tokens × precio publicado (config.yaml) y aborta al superar el presupuesto.

    ``ensure_can_spend`` se llama ANTES de una llamada con una estimación; ``register`` se
    llama DESPUÉS con el uso real devuelto por la API. Si el acumulado real supera el
    presupuesto, ``register`` también lanza ``PresupuestoExcedido`` para detener la corrida.
    """

    budget_usd: float
    prices: dict[str, dict[str, float]]
    total_usd: float = 0.0
    por_modelo: dict[str, dict[str, float]] = field(default_factory=dict)
    llamadas: int = 0

    @classmethod
    def from_config(cls) -> "CostTracker":
        cfg = load_config()
        return cls(
            budget_usd=float(cfg["presupuesto"]["usd_maximo"]),
            prices=cfg["precios_usd_por_millon"],
        )

    def cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        if model not in self.prices:
            raise KeyError(
                f"Sin precio para el modelo {model!r} en config.yaml (precios_usd_por_millon)"
            )
        p = self.prices[model]
        return (input_tokens * float(p["entrada"]) + output_tokens * float(p["salida"])) / 1e6

    def ensure_can_spend(self, model: str, input_tokens: int, output_tokens: int) -> None:
        est = self.cost(model, input_tokens, output_tokens)
        if self.total_usd + est > self.budget_usd:
            raise PresupuestoExcedido(
                f"La llamada estimada ({est:.4f} USD) llevaría el gasto a "
                f"{self.total_usd + est:.4f} USD > presupuesto {self.budget_usd:.2f} USD"
            )

    def register(
        self, model: str, input_tokens: int, output_tokens: int, etiqueta: str = ""
    ) -> float:
        c = self.cost(model, input_tokens, output_tokens)
        self.total_usd += c
        self.llamadas += 1
        m = self.por_modelo.setdefault(
            model, {"tokens_entrada": 0, "tokens_salida": 0, "usd": 0.0, "llamadas": 0}
        )
        m["tokens_entrada"] += int(input_tokens)
        m["tokens_salida"] += int(output_tokens)
        m["usd"] += c
        m["llamadas"] += 1
        if self.total_usd > self.budget_usd:
            raise PresupuestoExcedido(
                f"Gasto estimado acumulado {self.total_usd:.4f} USD supera el presupuesto "
                f"{self.budget_usd:.2f} USD (última llamada: {etiqueta or model})"
            )
        return c

    def summary(self) -> dict:
        return {
            "presupuesto_usd": self.budget_usd,
            "gasto_estimado_usd": round(self.total_usd, 6),
            "llamadas": self.llamadas,
            "por_modelo": {
                k: {**v, "usd": round(v["usd"], 6)} for k, v in self.por_modelo.items()
            },
            "nota": "Estimación = tokens reportados por la API × precios de config.yaml.",
        }


# ---------------------------------------------------------------------------
# Golden set
# ---------------------------------------------------------------------------

def load_golden_set(split: Optional[str] = None, tipos: Optional[list[str]] = None,
                    path: Optional[Path] = None) -> list[dict]:
    """Lee ``data/golden_set.jsonl`` (o ``path``, p. ej. el golden set v2) filtrando
    opcionalmente por ``split`` y ``tipo``."""
    path = Path(path) if path is not None else eval_path(load_config()["golden_set"]["ruta"])
    items = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if split:
        items = [i for i in items if i["split"] == split]
    if tipos:
        items = [i for i in items if i["tipo"] in tipos]
    return items


def relevance_map(item: dict) -> dict[str, int]:
    """``{codigo: grado}`` de las series relevantes de una instancia."""
    return {s["codigo"]: int(s["grado"]) for s in item.get("series_relevantes", [])}
