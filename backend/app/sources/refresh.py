"""Actualización automática de los catálogos de fuentes externas (trabajo en segundo plano).

- Programada dentro del backend cada ``SOURCES_CATALOG_INTERVAL_HOURS`` horas (defecto 168;
  0 la desactiva). También la ejecutan ``POST /admin/fuentes-datos/actualizar`` y el script
  ``scripts/actualizar_catalogos_fuentes.py`` (mismo código).
- Nunca se solapan dos corridas: candado en el proceso (asyncio) y candado de archivo entre
  procesos (API y script). Si hay una en curso, la nueva se omite con ese motivo.
- No bloquea: la API la lanza como tarea; las consultas siguen usando el catálogo anterior
  hasta que la corrida termina y lo sustituye de una vez.
- Incremental: cada indicador tiene una huella de su ficha; solo los nuevos o cambiados se
  reindexan en el índice denso (``rag_documents``, ``doc_type="series_ext"``), con el costo
  de embeddings acotado por corrida (``SOURCES_EMBED_MAX_USD``); lo que no cabe queda para la
  siguiente. El índice BM25 externo se reconstruye en memoria (milisegundos) solo si algo
  cambió. Si un proveedor falla por completo se conserva su catálogo anterior.
- Cada corrida queda en ``data/cache/catalogos/estado.json`` y en el registro de eventos.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from app.core.runtime_log import debug, warn
from app.sources.base import EXTERNAL_PROVIDERS, ExternalIndicator, content_hash, load_config
from app.sources.catalog import (
    CACHE_DIR,
    PROVIDER_FILES,
    get_external_catalog,
    load_external_catalog,
    set_external_catalog,
    utcnow_iso,
    write_provider_file,
)

STATE_FILE = CACHE_DIR / "estado.json"
LOCK_FILE = CACHE_DIR / ".actualizacion.lock"
_LOCK_STALE_S = 6 * 3600
# text-embedding-3-small: 0,02 USD por millón de tokens (~4 caracteres por token).
EMBED_USD_PER_MTOK = float(os.getenv("EMBED_USD_PER_MTOK", "0.02"))
_CFG_KEYS = {"WB": "worldbank", "IMF": "imf", "MEF": "mef", "INEI": "inei"}

_run_lock = asyncio.Lock()
_running: dict[str, Any] = {"desde": None, "disparador": None}


def interval_hours() -> float:
    try:
        return float(os.getenv("SOURCES_CATALOG_INTERVAL_HOURS", "168"))
    except ValueError:
        return 168.0


def embed_max_usd() -> float:
    try:
        return float(os.getenv("SOURCES_EMBED_MAX_USD", "0.05"))
    except ValueError:
        return 0.05


def enabled_providers() -> list[str]:
    cfg = load_config()
    return [p for p in EXTERNAL_PROVIDERS if (cfg.get(_CFG_KEYS[p]) or {}).get("habilitado", True)]


# ---------------------------------------------------------------------------
# Estado y candado
# ---------------------------------------------------------------------------


def read_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_state(state: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE_FILE)


def _acquire_file_lock() -> bool:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            age = time.time() - LOCK_FILE.stat().st_mtime
        except OSError:
            age = 0
        if age < _LOCK_STALE_S:
            return False
        try:  # candado abandonado (proceso caído): se recupera
            LOCK_FILE.unlink()
            fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except OSError:
            return False
    with os.fdopen(fd, "w") as fh:
        fh.write(json.dumps({"pid": os.getpid(), "desde": utcnow_iso()}))
    return True


def _release_file_lock() -> None:
    try:
        LOCK_FILE.unlink()
    except OSError:
        pass


def is_running() -> bool:
    return _run_lock.locked()


def next_run_iso(state: Optional[dict] = None) -> Optional[str]:
    hours = interval_hours()
    if hours <= 0:
        return None
    state = state if state is not None else read_state()
    last = (state.get("ultima_corrida") or {}).get("fin")
    if not last:
        gens = [g for g in get_external_catalog().generated.values() if g]
        last = min(gens) if gens else None
    if not last:
        return utcnow_iso()
    try:
        dt = datetime.fromisoformat(last)
    except ValueError:
        return utcnow_iso()
    return (dt + timedelta(hours=hours)).replace(microsecond=0).isoformat()


# ---------------------------------------------------------------------------
# Índice denso incremental
# ---------------------------------------------------------------------------


def within_budget(docs: list[dict], max_usd: float) -> tuple[list[dict], float]:
    """Fichas que caben en el tope de costo de embeddings (en orden) y sus tokens estimados
    (~4 caracteres por token). Lo que no cabe queda pendiente para la siguiente corrida."""
    budget_tokens = max(0.0, max_usd) / EMBED_USD_PER_MTOK * 1e6
    chosen: list[dict] = []
    tokens = 0.0
    for d in docs:
        t = len(d["content"]) / 4 + 8
        if tokens + t > budget_tokens:
            break
        chosen.append(d)
        tokens += t
    return chosen, tokens


async def _dense_index(docs: list[dict], max_usd: float) -> dict:
    """Embebe solo las fichas nuevas o cambiadas (por hash) hasta ``max_usd``; borra las
    de indicadores que ya no existen. Devuelve estadísticas y el costo estimado."""
    from app.analysis import rag

    out = {"disponible": False, "embebidos": 0, "pendientes": 0, "eliminados": 0, "costo_usd": 0.0}
    if os.getenv("SOURCES_DENSE_INDEX", "1").strip().lower() in ("0", "no", "false", "off"):
        out["motivo"] = "desactivado (SOURCES_DENSE_INDEX=0)"
        return out
    if not rag.is_rag_available():
        out["motivo"] = "sin BD u OpenAI"
        return out
    from sqlalchemy import delete, select

    from app.core.db import get_session
    from app.core.models import RagDocument

    out["disponible"] = True
    async with get_session() as session:
        rows = await session.execute(
            select(RagDocument.ref_id, RagDocument.content_hash).where(RagDocument.doc_type == "series_ext"))
        existing = {ref: h for ref, h in rows.all()}
    current = {d["ref_id"] for d in docs}
    removed = [ref for ref in existing if ref not in current]
    if removed:
        async with get_session() as session:
            await session.execute(delete(RagDocument).where(
                RagDocument.doc_type == "series_ext", RagDocument.ref_id.in_(removed)))
        out["eliminados"] = len(removed)
    changed = [d for d in docs if existing.get(d["ref_id"]) != rag._content_hash(d["content"])]
    chosen, tokens = within_budget(changed, max_usd)
    out["pendientes"] = len(changed) - len(chosen)
    if chosen:
        stats = await rag.index_documents([dict(d) for d in chosen])
        out["embebidos"] = int(stats.get("embedded", 0))
        out["costo_usd"] = round(tokens / 1e6 * EMBED_USD_PER_MTOK, 5)
    return out


# ---------------------------------------------------------------------------
# Corrida
# ---------------------------------------------------------------------------


def _diff(prev: dict[str, ExternalIndicator], new: list[ExternalIndicator]) -> dict:
    new_map = {i.key: i for i in new}
    added = [k for k in new_map if k not in prev]
    changed = [k for k in new_map if k in prev and prev[k].fingerprint() != new_map[k].fingerprint()]
    removed = [k for k in prev if k not in new_map]
    return {"nuevos": len(added), "cambiados": len(changed), "eliminados": len(removed),
            "ejemplos_nuevos": added[:5]}


async def _discover_one(key: str, previous: dict[str, ExternalIndicator]):
    from app.sources import get_provider

    t0 = time.monotonic()
    try:
        res = await get_provider(key).discover(previous)
    except Exception as exc:
        return None, {"ok": False, "errores": [f"{type(exc).__name__}: {exc}"[:300]],
                      "ms": int((time.monotonic() - t0) * 1000)}
    return res, {"ms": int((time.monotonic() - t0) * 1000)}


async def run_refresh(
    providers: Optional[list[str]] = None,
    *,
    trigger: str = "programado",
    seed: bool = False,
    dense: bool = True,
    username: Optional[str] = None,
) -> dict:
    """Ejecuta una actualización completa (o de los proveedores indicados).

    ``seed=True`` escribe en ``data/catalogos/`` (la semilla versionada) en lugar de la caché.
    Devuelve el resumen de la corrida (el mismo que queda en ``estado.json``)."""
    if _run_lock.locked():
        return {"ok": False, "omitida": True, "motivo": "ya hay una actualización en curso",
                "en_curso_desde": _running.get("desde")}
    async with _run_lock:
        if not _acquire_file_lock():
            return {"ok": False, "omitida": True,
                    "motivo": "otra actualización (otro proceso) está en curso"}
        _running.update(desde=utcnow_iso(), disparador=trigger)
        try:
            summary = await _run(providers or enabled_providers(), trigger=trigger, seed=seed, dense=dense)
        finally:
            _release_file_lock()
            _running.update(desde=None, disparador=None)
    try:
        from app.admin.event_log import log_event

        level = "info" if summary.get("ok") else "warning"
        await log_event(
            level=level, category="fuentes_datos",
            message=(f"Actualización de catálogos de fuentes ({trigger}): "
                     + ", ".join(f"{k}={v.get('incluidos', 0)}" for k, v in summary["proveedores"].items())),
            detail={k: v for k, v in summary.items() if k != "proveedores"} | {
                "proveedores": {k: {kk: vv for kk, vv in v.items() if kk != "stats"}
                                for k, v in summary["proveedores"].items()}},
            username=username,
        )
    except Exception as exc:
        warn(f"No se pudo registrar el evento de la actualización de fuentes: {exc}")
    return summary


async def _run(providers: list[str], *, trigger: str, seed: bool, dense: bool) -> dict:
    started = utcnow_iso()
    t0 = time.monotonic()
    current = get_external_catalog()
    summary: dict[str, Any] = {"inicio": started, "disparador": trigger, "proveedores": {},
                               "errores": [], "costo_usd": {"embeddings": 0.0, "llm": 0.0}}
    countries: dict[str, str] = dict(current.countries)
    any_change = False
    for key in providers:
        previous = {k: v for k, v in current.indicators.items() if v.provider == key}
        res, info = await _discover_one(key, previous)
        entry: dict[str, Any] = {"previos": len(previous), **info}
        if res is None or (not res.indicators and previous and res.errors):
            # Falla total del proveedor: se conserva su catálogo anterior.
            entry.update(ok=False, incluidos=len(previous), conservado=True,
                         errores=(entry.get("errores") or []) + (res.errors if res else []))
            summary["proveedores"][key] = entry
            summary["errores"].extend(f"{key}: {e}" for e in entry["errores"][:5])
            continue
        diff = _diff(previous, res.indicators)
        entry.update(ok=not res.errors, incluidos=len(res.indicators), errores=res.errors[:20],
                     stats=res.stats, **diff)
        summary["costo_usd"]["llm"] += round(res.llm_usd, 5)
        if key == "WB" and res.countries:
            countries.update(res.countries)  # nombres en español: mandan
        elif res.countries:
            for iso, name in res.countries.items():
                countries.setdefault(iso, name)
        if diff["nuevos"] or diff["cambiados"] or diff["eliminados"] or seed or not previous:
            any_change = any_change or bool(diff["nuevos"] or diff["cambiados"] or diff["eliminados"])
            write_provider_file(key, {
                "proveedor": key, "generado": utcnow_iso(),
                "indicadores": [i.to_dict() for i in sorted(res.indicators, key=lambda i: i.key)],
                "stats": res.stats,
            }, seed=seed)
        summary["proveedores"][key] = entry
        summary["errores"].extend(f"{key}: {e}" for e in res.errors[:5])
    if countries != current.countries or seed:
        write_provider_file("PAISES", {"generado": utcnow_iso(), "paises": dict(sorted(countries.items()))},
                            seed=seed)
        any_change = True
    if any_change or seed:
        set_external_catalog(load_external_catalog())  # BM25 externo se reconstruye solo
    catalog = get_external_catalog()
    summary["indicadores_totales"] = catalog.size
    summary["por_proveedor"] = catalog.counts()
    summary["paises"] = len(catalog.countries)
    if dense:
        try:
            dstats = await _dense_index(catalog.documents() + extra_documents(), embed_max_usd())
        except Exception as exc:
            dstats = {"disponible": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
            summary["errores"].append(f"índice denso: {type(exc).__name__}")
        summary["indice_denso"] = dstats
        summary["costo_usd"]["embeddings"] = dstats.get("costo_usd", 0.0)
    summary["costo_usd"]["total"] = round(summary["costo_usd"]["embeddings"] + summary["costo_usd"]["llm"], 5)
    summary["fin"] = utcnow_iso()
    summary["ms"] = int((time.monotonic() - t0) * 1000)
    summary["ok"] = all(v.get("ok", False) for v in summary["proveedores"].values())
    state = read_state()
    history = [summary_brief(summary)] + list(state.get("historial") or [])[:19]
    state.update(ultima_corrida=summary, historial=history)
    state["proxima_corrida"] = next_run_iso(state)
    _write_state(state)
    debug(f"Catálogos de fuentes actualizados: {summary['por_proveedor']} en {summary['ms']} ms")
    return summary


def extra_documents() -> list[dict]:
    """Fichas del índice denso que no son indicadores: una por encuesta del catálogo de
    MICRODATOS del INEI (``ref_id`` ``INEI_ENCUESTA:…``), para responder qué encuestas hay
    sobre un tema y citar la plataforma."""
    try:
        from app.sources.inei_micro import config as micro_config
        from app.sources.inei_micro.catalogo import survey_documents
        from app.sources.inei_micro.proceso import load_catalog

        if not micro_config.enabled():
            return []
        return survey_documents(load_catalog(), micro_config.load())
    except Exception as exc:
        warn(f"Catálogo de encuestas del INEI no indexado ({type(exc).__name__}): {exc}")
        return []


def summary_brief(summary: dict) -> dict:
    return {k: summary.get(k) for k in ("inicio", "fin", "disparador", "ok", "por_proveedor", "costo_usd", "ms")}


def status() -> dict:
    """Estado para ``GET /admin/fuentes-datos/estado``."""
    state = read_state()
    catalog = get_external_catalog()
    return {
        "en_curso": is_running(),
        "en_curso_desde": _running.get("desde"),
        "intervalo_horas": interval_hours(),
        "programada": interval_hours() > 0,
        "proxima_corrida": next_run_iso(state),
        "tope_embeddings_usd": embed_max_usd(),
        "catalogo": {
            "indicadores": catalog.size,
            "por_proveedor": catalog.counts(),
            "paises": len(catalog.countries),
            "generado": catalog.generated,
        },
        "ultima_corrida": state.get("ultima_corrida"),
        "historial": state.get("historial") or [],
        "inei_microdatos": _micro_status(),
    }


def _micro_status() -> dict:
    try:
        from app.sources.inei_micro.proceso import status as micro_status

        return micro_status()
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"[:300]}


# ---------------------------------------------------------------------------
# Programador en segundo plano
# ---------------------------------------------------------------------------

_scheduler: dict[str, Optional[asyncio.Task]] = {"task": None}


async def _scheduler_loop() -> None:
    startup_delay = float(os.getenv("SOURCES_CATALOG_STARTUP_DELAY_S", "120"))
    await asyncio.sleep(max(0.0, startup_delay))
    while interval_hours() > 0:
        nxt = next_run_iso()
        wait_s = 0.0
        if nxt:
            try:
                wait_s = (datetime.fromisoformat(nxt) - datetime.now(timezone.utc)).total_seconds()
            except ValueError:
                wait_s = 0.0
        if wait_s > 0:
            await asyncio.sleep(min(wait_s, 3600))  # se reevalúa cada hora (cambios de estado)
            continue
        try:
            await run_refresh(trigger="programado")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            warn(f"Actualización programada de fuentes falló ({type(exc).__name__}): {exc}")
            await asyncio.sleep(3600)


def start_scheduler() -> Optional[asyncio.Task]:
    """Lanza el programador si ``SOURCES_CATALOG_INTERVAL_HOURS`` > 0 (desde ``lifespan``)."""
    if interval_hours() <= 0:
        debug("Actualización programada de catálogos de fuentes desactivada (intervalo 0).")
        return None
    task = _scheduler.get("task")
    if task is not None and not task.done():
        return task
    task = asyncio.create_task(_scheduler_loop())
    _scheduler["task"] = task
    return task


async def stop_scheduler() -> None:
    task = _scheduler.get("task")
    _scheduler["task"] = None
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
