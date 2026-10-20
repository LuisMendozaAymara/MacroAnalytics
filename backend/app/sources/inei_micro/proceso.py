"""Corrida completa de MICRODATOS del INEI (la llama la actualización programada).

catálogo (incremental) → fichas técnicas y productos agregados → descargas (solo lo nuevo o
cambiado, con tope de MB) → recetas (se recalcula solo si cambian los insumos) →
referencias externas → compuerta de validación → series publicadas e informe.

- Candado de proceso y de archivo (``data/fuentes/inei_microdatos/.corrida.lock``): nunca
  dos corridas a la vez (API, programador y script).
- Si una referencia externa no se pudo consultar (red), NO se sustituye lo publicado.
- Si el sitio bloquea o robots.txt lo prohíbe, la corrida se detiene y deja el motivo.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

from app.core.runtime_log import debug, warn
from app.sources.base import norm
from app.sources.inei_micro import catalogo as K
from app.sources.inei_micro import config as C
from app.sources.inei_micro import descargas as D
from app.sources.inei_micro import recetas as R
from app.sources.inei_micro import validacion as V
from app.sources.inei_micro.cliente import AccesoBloqueado, ClienteInei

RESULTS_PATH = C.RAW_DIR / "resultados.json"
_LOCK_STALE_S = 8 * 3600
_lock = asyncio.Lock()


# ---------------------------------------------------------------------------
# Candado y estado
# ---------------------------------------------------------------------------


def _acquire() -> bool:
    C.RAW_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if C.LOCK_PATH.exists() and time.time() - C.LOCK_PATH.stat().st_mtime > _LOCK_STALE_S:
            C.LOCK_PATH.unlink()  # candado abandonado
        fd = os.open(str(C.LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, OSError):
        return False
    with os.fdopen(fd, "w") as fh:
        fh.write(f"{os.getpid()} {K.utcnow()}\n")
    return True


def _release() -> None:
    try:
        C.LOCK_PATH.unlink()
    except OSError:
        pass


def is_running() -> bool:
    return _lock.locked()


def due(now: Optional[float] = None) -> bool:
    """¿Toca correr? Una corrida terminada hace menos de ``INEI_MICRODATOS_MIN_HORAS``
    (defecto 24) no se repite (p. ej. el script y luego la actualización de catálogos)."""
    from datetime import datetime

    try:
        hours = float(os.getenv("INEI_MICRODATOS_MIN_HORAS", "24"))
    except ValueError:
        hours = 24.0
    last = ((C.read_json(C.STATE_PATH) or {}).get("ultima") or {})
    if hours <= 0 or not last.get("fin") or not last.get("ok"):
        return True
    try:
        age = (now or time.time()) - datetime.fromisoformat(last["fin"]).timestamp()
    except ValueError:
        return True
    return age >= hours * 3600


def load_catalog() -> dict:
    return C.newest(C.CATALOG_FILE) or {}


_series_memo: dict[str, Any] = {"firma": None, "datos": {}}


def load_series(*, seed_only: bool = False) -> dict:
    """Series publicadas (la más reciente entre caché y semilla); se relee solo si cambió."""
    paths = [C.SEED_DIR / C.SERIES_FILE] if seed_only else [C.CACHE_DIR / C.SERIES_FILE, C.SEED_DIR / C.SERIES_FILE]
    firma = (seed_only, tuple(p.stat().st_mtime if p.exists() else 0 for p in paths))
    if _series_memo["firma"] != firma:
        _series_memo.update(firma=firma, datos=C.newest(C.SERIES_FILE, seed_only=seed_only) or {})
    return _series_memo["datos"]


def status() -> dict:
    """Estado para ``GET /admin/fuentes-datos/estado`` (sección «inei_microdatos»)."""
    state = C.read_json(C.STATE_PATH) or {}
    series = load_series()
    catalog = load_catalog()
    recipes = {}
    for rid, info in (series.get("recetas") or {}).items():
        recipes[rid] = {k: info.get(k) for k in ("nombre", "periodos_disponibles", "periodos_procesados",
                                                  "periodos_publicados", "indicadores_publicados", "retenidos")}
    return {
        "habilitado": C.enabled(),
        "en_curso": is_running(),
        "catalogo": {"encuestas": len(catalog.get("encuestas") or {}), "completo": catalog.get("completo"),
                     "pendientes": len(catalog.get("pendientes") or []), "generado": catalog.get("generado")},
        "recetas": recipes,
        "series_publicadas": len(series.get("series") or {}),
        "validacion": series.get("validacion_resumen") or [],
        "productos": (catalog.get("productos") or {}),
        "ultima_corrida": state.get("ultima"),
        "manifiesto": {"archivos": len(D.load_manifest()["archivos"]),
                       "mb": round(sum(int(a.get("bytes") or 0) for a in D.load_manifest()["archivos"].values()) / 1e6, 1)},
    }


# ---------------------------------------------------------------------------
# Corrida
# ---------------------------------------------------------------------------


def _recipe_hash(recipe: dict) -> str:
    return hashlib.sha256(json.dumps(recipe, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


async def run(*, trigger: str = "programado", transport: Any = None, seed: bool = False,
              recipes: Optional[list[dict]] = None, references: Optional[dict] = None,
              max_requests: Optional[int] = None, sleep: Any = None,
              compute_only: bool = False) -> dict:
    """Ejecuta una corrida. ``references`` (pruebas) evita consultar las referencias reales;
    ``compute_only`` recalcula con lo ya descargado, sin red."""
    if _lock.locked():
        return {"ok": False, "omitida": True, "motivo": "ya hay una corrida de MICRODATOS en curso"}
    async with _lock:
        if not _acquire():
            return {"ok": False, "omitida": True, "motivo": "otra corrida de MICRODATOS (otro proceso) está en curso"}
        t0 = time.monotonic()
        summary: dict[str, Any] = {"inicio": K.utcnow(), "disparador": trigger, "errores": [], "ok": True}
        try:
            await _run(summary, transport=transport, seed=seed, recipes=recipes, references=references,
                       max_requests=max_requests, sleep=sleep, compute_only=compute_only)
        except AccesoBloqueado as exc:
            summary.update(ok=False, bloqueado=str(exc))
            summary["errores"].append(f"acceso detenido: {exc} (no se intenta evadir)")
            warn(f"INEI MICRODATOS: acceso detenido ({exc}).")
        except Exception as exc:
            summary["ok"] = False
            summary["errores"].append(f"{type(exc).__name__}: {exc}"[:400])
            warn(f"INEI MICRODATOS: la corrida falló ({type(exc).__name__}): {exc}")
        finally:
            summary["fin"] = K.utcnow()
            summary["segundos"] = round(time.monotonic() - t0, 1)
            state = C.read_json(C.STATE_PATH) or {}
            hist = [{k: summary.get(k) for k in ("inicio", "fin", "disparador", "ok", "mb_descargados", "peticiones")}]
            state.update(ultima=summary, historial=hist + list(state.get("historial") or [])[:19])
            C.write_json(C.STATE_PATH, state)
            _release()
        return summary


async def _run(summary: dict, *, transport, seed, recipes, references, max_requests, sleep, compute_only) -> None:
    cfg = C.load()
    recipes = recipes if recipes is not None else R.load_recipes()
    results_cache = C.read_json(RESULTS_PATH) or {}
    initial = not any(results_cache.get(r["id"]) for r in recipes)
    lim = C.limits(initial=initial)
    summary.update(carga_inicial=initial, tope_mb=lim["mb"])
    catalog = load_catalog()
    manifest = D.load_manifest()
    files_by_recipe: dict[str, dict[tuple[int, str], dict[str, Path]]] = {}

    if not compute_only:
        async with ClienteInei(cfg, transport=transport, max_bytes=lim["mb"] * 1e6, sleep=sleep) as cli:
            summary["robots"] = getattr(cli, "robots_estado", "")
            priority = [r["encuesta"] for r in recipes] + [
                k for k, e in (catalog.get("encuestas") or {}).items()
                if e.get("valor", "").strip() in _product_names(cfg)]
            new_catalog = await K.crawl(cli, cfg, catalog, max_requests=max_requests or lim["peticiones"],
                                        recent_years=lim["anios_recientes"], priority=priority, doc_surveys="*")
            new_catalog["productos"] = catalog.get("productos") or {}
            new_catalog["fichas"] = catalog.get("fichas") or {}
            catalog = new_catalog
            summary["catalogo"] = {"encuestas": len(catalog["encuestas"]), "completo": catalog["completo"],
                                   "pendientes": len(catalog["pendientes"]), "peticiones": catalog["peticiones"],
                                   "errores": catalog["errores"][:10]}
            _save_catalog(catalog, seed)
            try:
                await _fichas(cli, cfg, catalog, recipes)
                await _products(cli, cfg, catalog)
            except AccesoBloqueado:
                raise
            except Exception as exc:
                summary["errores"].append(f"fichas/productos: {type(exc).__name__}: {exc}"[:300])
            _save_catalog(catalog, seed)
            downloads: list[dict] = []
            for recipe in recipes:
                files_by_recipe[recipe["id"]] = await _download_recipe(cli, cfg, catalog, manifest, recipe, lim, downloads)
                D.save_manifest(manifest)
            summary["descargas"] = {
                "descargados": sum(1 for d in downloads if d["accion"] == "descargado"),
                "sin_cambios": sum(1 for d in downloads if d["accion"] == "sin_cambios"),
                "pendientes_presupuesto": sum(1 for d in downloads if d["accion"] == "pendiente_presupuesto"),
                "detalle": [{k: d.get(k) for k in ("url", "anio", "periodo", "accion", "motivo", "bytes")}
                            for d in downloads if d["accion"] != "sin_cambios"][:60],
            }
            summary["mb_descargados"] = round(cli.bytes_descargados / 1e6, 1)
            summary["peticiones"] = cli.peticiones
    else:
        for recipe in recipes:
            files_by_recipe[recipe["id"]] = _local_files(cfg, catalog, manifest, recipe)

    # Cálculo (solo periodos con insumos nuevos o cambiados) y compuerta.
    published_prev = load_series()
    series_out: dict[str, Any] = {"generado": K.utcnow(), "recetas": {}, "series": {}, "validacion": []}
    keep_previous = False
    for recipe in recipes:
        rid = recipe["id"]
        periods = files_by_recipe.get(rid) or {}
        cache = results_cache.setdefault(rid, {})
        join_zip = _latest_join_source(recipe, periods)
        rhash = _recipe_hash(recipe)
        computed: dict[str, dict] = {}
        for (year, period), files in sorted(periods.items()):
            key = f"{year}|{period}"
            inputs = rhash + "|" + "|".join(f"{t}:{D.file_sha256(p)}" for t, p in sorted(files.items())) + \
                f"|j:{D.file_sha256(join_zip) if join_zip else ''}"
            if cache.get(key, {}).get("entrada") == inputs:
                computed[key] = cache[key]["resultado"]
                continue
            res = await asyncio.to_thread(R.compute_period, recipe, files, year, period,
                                          {t: join_zip for t in files} if join_zip else None)
            computed[key] = asdict(res)
            cache[key] = {"entrada": inputs, "resultado": computed[key], "calculado": K.utcnow()}
        for stale in [k for k in cache if k not in computed]:
            cache.pop(stale, None)
        C.write_json(RESULTS_PATH, results_cache)
        dates = sorted(r["fecha"] for r in computed.values() if r.get("fecha"))
        if references is not None:
            refs, ref_errors = references, []
        elif dates:
            refs, ref_errors = await V.fetch_references(V.reference_codes(recipe), dates[0], dates[-1])
        else:
            refs, ref_errors = {}, []
        if ref_errors:
            keep_previous = True
            summary["errores"].extend(f"referencia {e}" for e in ref_errors)
        gated = [V.gate(recipe, r, refs) for r in computed.values() if r.get("fecha")]
        _publish(recipe, cfg, catalog, computed, gated, series_out)
    if keep_previous and published_prev.get("series"):
        summary["publicacion"] = "se conservan las series publicadas antes (falló una referencia externa)"
    else:
        _save_series(series_out, seed)
        summary["publicacion"] = {"series": len(series_out["series"]),
                                  "periodos_validados": sum(1 for v in series_out["validacion"] if v["estado"] != "retenido")}
    report_path = C.REPORT_DIR / f"validacion_{summary['inicio'].replace(':', '').replace('+0000', '')}.json"
    C.write_json(report_path, {"corrida": summary["inicio"], "validacion": series_out["validacion"]})
    summary["informe_validacion"] = str(report_path.relative_to(C.RAW_DIR.parent.parent)).replace("\\", "/")
    summary["validacion_resumen"] = series_out.get("validacion_resumen")
    debug(f"INEI MICRODATOS: {len(series_out['series'])} series publicadas.")


def _product_names(cfg: dict) -> set[str]:
    return {p.strip() for p in (cfg.get("productos_agregados") or {}).get("encuestas") or []}


def _save_catalog(catalog: dict, seed: bool) -> None:
    C.write_json(C.CACHE_DIR / C.CATALOG_FILE, catalog, compact=True)  # varios MB: sin sangría
    if seed:
        C.write_json(C.SEED_DIR / C.CATALOG_FILE, catalog, compact=True)


def _save_series(series: dict, seed: bool) -> None:
    C.write_json(C.CACHE_DIR / C.SERIES_FILE, series)
    if seed:
        C.write_json(C.SEED_DIR / C.SERIES_FILE, series)


# ---------------------------------------------------------------------------
# Fichas técnicas y productos agregados
# ---------------------------------------------------------------------------


def _latest_period(entry: dict) -> Optional[tuple[str, str, dict]]:
    years = K.survey_years(entry)
    if not years:
        return None
    y = str(years[-1])
    periods = (entry["anios"].get(y) or {}).get("periodos") or {}
    if not periods:
        return None
    code = next((c for c, p in periods.items() if norm(p.get("nombre", "")).startswith("anual")), sorted(periods)[-1])
    return y, code, periods[code]


async def _fichas(cli, cfg: dict, catalog: dict, recipes: list[dict]) -> None:
    """URL estática de la ficha técnica (redirección de VerificaFicha) del último año de cada
    encuesta con receta y de cada producto agregado."""
    by_recipe = {r["encuesta"]: r for r in recipes}
    keys = list(by_recipe) + [k for k, e in (catalog.get("encuestas") or {}).items()
                              if e.get("valor", "").strip() in _product_names(cfg)]
    fichas = catalog.setdefault("fichas", {})
    for key in keys:
        entry = (catalog.get("encuestas") or {}).get(key)
        if key in by_recipe:  # la última edición que procesa la receta (ENAHO: último año anual)
            rows = _recipe_periods(catalog, by_recipe[key])
            latest = (str(rows[-1]["anio"]), rows[-1]["periodo"], rows[-1]) if rows else None
        else:
            latest = _latest_period(entry) if entry else None
        if not latest:
            continue
        year, _code, period = latest
        ce = period.get("codigo_encuesta")
        mods = period.get("modulos") or []
        if not ce or not mods or (fichas.get(key) or {}).get("codigo_encuesta") == ce:
            continue
        url = cfg["entradas"]["ficha"].format(ce=ce, mo=mods[0].get("codigo", ""))
        head = await cli.head(url)
        location = head.get("location") or ""
        if head["status"] in (301, 302, 303, 307) and location.lower().endswith(".pdf"):
            absolute = location if location.startswith("http") else cfg["sitio"].rstrip("/") + location
            fichas[key] = {"anio": year, "codigo_encuesta": ce, "url": absolute, "encuesta": entry.get("nombre")}
        else:
            fichas[key] = {"anio": year, "codigo_encuesta": ce, "url": None,
                           "motivo": f"sin ficha (HTTP {head['status']})", "encuesta": entry.get("nombre")}


async def _products(cli, cfg: dict, catalog: dict) -> None:
    """Inspecciona (sin descargarlos) los módulos de los productos agregados: lista el
    contenido de cada ZIP y decide si trae una tabla lista de indicadores."""
    spec = cfg.get("productos_agregados") or {}
    exts = tuple(e.lower() for e in spec.get("extensiones_tabla") or [".csv", ".xlsx"])
    max_mb = float(spec.get("tamano_maximo_tabla_mb", 20))
    products = catalog.setdefault("productos", {})
    for key, entry in (catalog.get("encuestas") or {}).items():
        if entry.get("valor", "").strip() not in _product_names(cfg):
            continue
        latest = _latest_period(entry)
        if not latest:
            continue
        year, code, period = latest
        signature = f"{year}|{code}|{period.get('codigo_encuesta')}|{len(period.get('modulos') or [])}"
        if (products.get(key) or {}).get("firma") == signature:
            continue
        modules = []
        for m in period.get("modulos") or []:
            fmt_url = K.module_url(cfg, m, ["CSV", "STATA", "SPSS"] + list(m.get("formatos") or []))
            if not fmt_url:
                continue
            try:
                members = await cli.zip_members(fmt_url[1])
            except AccesoBloqueado:
                raise
            except Exception as exc:
                modules.append({"modulo": m.get("nombre"), "url": fmt_url[1], "error": str(exc)[:160]})
                continue
            tables = [n for n, size in members if n.lower().endswith(exts) and size <= max_mb * 1e6
                      and re.search(r"(?i)(indicador|resultado|cuadro|tabla|distrit|provinc|departament)", n)]
            modules.append({"modulo": m.get("nombre"), "url": fmt_url[1],
                            "archivos": [{"nombre": n, "mb": round(s / 1e6, 1)} for n, s in members[:20]],
                            "tabla_lista": bool(tables)})
        ready = any(m.get("tabla_lista") for m in modules)
        products[key] = {
            "encuesta": entry.get("nombre"), "anio": year, "periodo": period.get("nombre"), "firma": signature,
            "modulos": modules, "ingerido": False,
            "motivo": ("contiene tablas candidatas: revisar y escribir una receta de tabla" if ready else
                       "solo microdatos, insumos de modelos o simulaciones (sin tabla lista de indicadores)"),
        }


# ---------------------------------------------------------------------------
# Descargas por receta
# ---------------------------------------------------------------------------


def _recipe_periods(catalog: dict, recipe: dict) -> list[dict]:
    rows = K.find_periods(catalog, recipe["encuesta"], recipe.get("periodo_regex", "."))
    return [r for r in rows if r["anio"] >= int(recipe.get("anio_minimo", 0))]


def _module_for(period: dict, code: str) -> Optional[dict]:
    want = str(int(code)) if str(code).isdigit() else str(code)
    for m in period.get("modulos") or []:
        c = str(m.get("codigo", ""))
        if (str(int(c)) if c.isdigit() else c) == want:
            return m
    return None


async def _download_recipe(cli, cfg: dict, catalog: dict, manifest: dict, recipe: dict, lim: dict,
                           log: list[dict]) -> dict[tuple[int, str], dict[str, Path]]:
    formats = cfg.get("formatos_preferidos") or ["CSV", "STATA"]
    out: dict[tuple[int, str], dict[str, Path]] = {}
    for p in sorted(_recipe_periods(catalog, recipe), key=lambda r: (-r["anio"], r["periodo"])):
        files: dict[str, Path] = {}
        for tname, mod_code in R.tables_needed(recipe).items():
            m = _module_for(p, mod_code)
            target = K.module_url(cfg, m, formats) if m else None
            if not target:
                log.append({"url": "", "anio": p["anio"], "periodo": p["nombre"], "accion": "sin_formato",
                            "motivo": f"módulo {mod_code} ausente o sin formato legible ({', '.join(formats)})"})
                continue
            fmt, url = target
            meta = {"receta": recipe["id"], "tabla": tname, "anio": p["anio"], "periodo": p["nombre"],
                    "codigo_periodo": p["periodo"], "codigo_encuesta": p["codigo_encuesta"], "modulo": mod_code,
                    "formato": fmt}
            entry = await D.ensure(cli, manifest, url, meta, max_file_mb=lim["mb_archivo"])
            log.append(entry)
            if entry["accion"] in ("descargado", "sin_cambios"):
                files[tname] = D.local_path(url)
        if files:  # una tabla ausente se informa en el cálculo (errores del periodo)
            out[(p["anio"], p["periodo"])] = files
    return out


def _local_files(cfg: dict, catalog: dict, manifest: dict, recipe: dict) -> dict[tuple[int, str], dict[str, Path]]:
    """Insumos ya descargados (sin red) según el manifiesto."""
    out: dict[tuple[int, str], dict[str, Path]] = {}
    for a in manifest["archivos"].values():
        if a.get("receta") != recipe["id"] or not a.get("url"):
            continue
        path = D.local_path(a["url"])
        if path.exists():
            out.setdefault((int(a["anio"]), str(a["codigo_periodo"])), {})[a["tabla"]] = path
    return out


def _latest_join_source(recipe: dict, periods: dict) -> Optional[Path]:
    """ZIP de la última edición para las uniones «ultima_edicion» (deflactores)."""
    for tname, table in (recipe.get("tablas") or {}).items():
        if any(j.get("de") == "ultima_edicion" for j in table.get("uniones") or []):
            candidates = [(y, f[tname]) for (y, _p), f in periods.items() if tname in f]
            if candidates:
                return max(candidates)[1]
    return None


# ---------------------------------------------------------------------------
# Publicación
# ---------------------------------------------------------------------------


def series_code(ind_id: str, geo: str) -> str:
    return f"INEI:{ind_id}.{geo}:PER".upper()


def _publish(recipe: dict, cfg: dict, catalog: dict, computed: dict, gated: list[dict], out: dict) -> None:
    geo_names: dict[str, str] = {}
    geo_alias = recipe.get("codigo_geografia") or {}
    for gname, g in (recipe.get("geografias") or {}).items():
        if g.get("codigos"):
            for code, name in g["codigos"].values():
                geo_names[code] = name
        else:
            geo_names[gname] = g.get("nombre", gname)
    entry = (catalog.get("encuestas") or {}).get(recipe["encuesta"]) or {}
    available = len(_recipe_periods(catalog, recipe))
    per_ind: dict[str, dict[str, list]] = {}
    status_cells: dict[str, dict[str, str]] = {}
    retained = 0
    for g in sorted(gated, key=lambda x: x["fecha"]):
        for iid, row in g["indicadores"].items():
            out["validacion"].append({
                "receta": recipe["id"], "indicador": iid, "fecha": g["fecha"], "estado": row["estado"],
                "motivo": row.get("motivo") or "", "calculado": row.get("calculado"),
                "referencia": row.get("referencia"), "referencia_codigo": row.get("referencia_codigo"),
                "diferencia": row.get("diferencia"), "celdas_publicadas": len(row.get("celdas") or {}),
                "celdas_retenidas": row.get("celdas_retenidas") or [],
            })
            if row["estado"] == "retenido":
                retained += 1
            for geo, cell in (row.get("celdas") or {}).items():
                # Una fecha por serie: si dos periodos caen en el mismo mes, manda el último.
                per_ind.setdefault(iid, {}).setdefault(geo, {})[g["fecha"]] = cell["valor"]
                status_cells.setdefault(f"{iid}|{geo}", {})[g["fecha"]] = cell["estado"]
    published = 0
    for ind in recipe.get("indicadores") or []:
        for geo, obs in (per_ind.get(ind["id"]) or {}).items():
            pub_geo = geo_alias.get(geo, geo)
            code = series_code(ind["id"], pub_geo)
            states = status_cells.get(f"{ind['id']}|{geo}") or {}
            external = any(s == V.EXTERNAL for s in states.values())
            dec = int(ind.get("decimales", 2))
            ref = ind.get("referencia") or {}
            tol = (f"±{100 * ref['tolerancia_relativa']:.1f} %" if ref.get("tolerancia_relativa") is not None
                   else f"±{ref.get('tolerancia', 0.3)} pp")
            validation = (f"{V.EXTERNAL} en el agregado comparado: {ref.get('etiqueta', ref.get('codigo'))}, "
                          f"tolerancia {tol}" if external else V.INTERNAL)
            out["series"][code] = {
                "receta": recipe["id"], "indicador": ind["id"], "geografia": pub_geo,
                "geografia_nombre": geo_names.get(geo, geo), "nombre": ind["nombre"], "unidad": ind.get("unidad", ""),
                "frecuencia": recipe.get("frecuencia", "anual"), "temas": ind.get("temas") or [],
                "descripcion": ind.get("descripcion", ""), "validacion": validation,
                "fuente": recipe.get("etiqueta_fuente", "INEI – MICRODATOS"),
                "encuesta": entry.get("nombre", ""),
                "observaciones": [[d, round(v, dec + 2)] for d, v in sorted(obs.items())],
            }
            published += 1
    processed = sum(1 for r in computed.values() if r.get("fecha"))
    pub_periods = {g["fecha"] for g in gated if any(r["estado"] != "retenido" for r in g["indicadores"].values())}
    out["recetas"][recipe["id"]] = {
        "nombre": recipe.get("nombre"), "encuesta": recipe["encuesta"], "periodos_disponibles": available,
        "periodos_procesados": processed, "periodos_publicados": len(pub_periods),
        "indicadores_publicados": published, "retenidos": retained,
    }
    anchors = [i["id"] for i in recipe.get("indicadores") or [] if i.get("referencia")]
    out.setdefault("validacion_resumen", []).extend(
        {k: v.get(k) for k in ("receta", "indicador", "fecha", "calculado", "referencia", "diferencia", "estado", "motivo")}
        for v in out["validacion"] if v["receta"] == recipe["id"] and v["indicador"] in anchors)


def ficha_candidates() -> list[dict]:
    """Fichas técnicas para la ingesta documental (``app.fuentes``): URL estática del PDF."""
    if not C.enabled():
        return []
    out = []
    for key, f in (load_catalog().get("fichas") or {}).items():
        if f.get("url"):
            out.append({"url": f["url"], "titulo": f"Ficha técnica — {f.get('encuesta') or key} {f.get('anio', '')}".strip(),
                        "anio": f.get("anio")})
    return out
