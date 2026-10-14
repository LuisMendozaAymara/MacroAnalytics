"""OE2 — Automatización de la elaboración de gráficos.

Mide, sobre la rama actual (selector por puntaje + audiencia):

1. Flujo completo de extremo a extremo para cada instancia del golden set con
   ``analisis_esperado`` (excluye conceptuales, fuera de dominio y ambiguas a aclarar):
   estado, n.º de vistas, tipos, error y latencia de reloj. Métrica: % de consultas con
   3–6 vistas sin error (meta 100 %) y latencia p50/p95 global y por tipo.
2. Conformidad con las reglas del selector (derivadas del código actual,
   ``app/charts/chart_selector.py`` + ``series_traits.py``):
   (a) sobre las respuestas reales (metadatos de cada gráfico + rasgos/planes capturados);
   (b) casos sintéticos controlados llamando a ``plan_chart_views`` con rasgos fabricados,
       con control positivo (condición verdadera → la vista es posible/aparece) y negativo
       (condición falsa → la vista nunca aparece).
3. Corrección de transformaciones: recálculo independiente con pandas desde la serie cruda
   de la API (cliente del backend + caché) frente a ``process_series`` y ``build_chart_config``.
4. Comparación con el proceso manual AS-IS: solo si ``data/tiempos_manual.csv`` está completo.

Cómo se ejecuta la consulta completa: el endpoint HTTP ``POST /query`` exige un token
Bearer (``require_auth``) y el arnés no inicia sesión con credenciales; por eso se invoca
en proceso la MISMA función del endpoint, ``main.nl_query(NLQueryRequest, username)``,
con un usuario de evaluación (``eval_oe2``). Se instrumentan (envolturas, sin modificar
código de producción) ``main.plan_chart_views`` y ``main.fetch_series_async`` para capturar
rasgos, planes y datos crudos.

Presupuesto: el contexto web con proveedor ``openai`` (herramienta web_search) se reemplaza
por ``ddg`` (DuckDuckGo, gratuito) mediante la variable de entorno ``WEB_CONTEXT_PROVIDER``
para no superar el presupuesto de esta corrida; se declara en la procedencia.

Golden set (adaptación v2): por defecto se lee ``golden_set_activo`` de config.yaml
(``data/golden_set_v2.jsonl``) y se filtra por ``--split`` (por defecto ``test``: las 150
consultas held-out); la ruta y su sha256 quedan en la procedencia. Las series de la
verificación de transformaciones se toman de las instancias de ese split (y de las series
efectivamente usadas en sus respuestas); solo si un estrato queda vacío se completa con el
catálogo (se declara el origen de cada serie en el resumen).

Gasto: además del uso que reporta ``metadata.openai_usage`` (orquestador + economista),
se cuentan TODAS las llamadas al SDK de OpenAI (chat, embeddings, responses) envolviendo
los métodos ``create`` de las clases asíncronas del SDK en este proceso (sin tocar código
de producción); el máximo de ambos conteos se usa para el tope de presupuesto.

Uso (desde la raíz del repositorio):
    env\\Scripts\\python.exe evaluation/run_oe2.py [--limite N] [--presupuesto 0.50]
        [--golden data/golden_set_v2.jsonl] [--split test] [--prefijo oe2_v2test]
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import dataclasses
import itertools
import json
import math
import os
import random
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
import metrics  # noqa: E402

PCT_KINDS = ("monthly_pct", "annual_pct", "cumulative_pct")
AUD_COUNT = {"ciudadano": 4, "estudiante": 5, "profesional": 6}
EVAL_USER = "eval_oe2"
# Desenlaces HTTP 200 sin gráficos (kind de la respuesta de nl_query) → estado del registro.
KIND_ESTADO = {"out_of_domain": "fuera_de_dominio", "clarification": "aclaracion"}
CHART_TYPES_ALL = (
    "kpi", "line", "step", "area", "bar_signed", "bar_level", "hbar", "bar_grouped",
    "scatter", "histogram", "heatmap", "waterfall",
)

# Reglas verificadas (derivadas del código actual; ver informe).
REGLAS = {
    "R1": "Número de vistas: entre 3 y 6 siempre; igual a la cuota de la audiencia "
          "(ciudadano 4, estudiante 5, profesional 6; perfil desconocido → estudiante) "
          "cuando el pool de candidatas alcanza; si no, tantas como el pool permita (≥3).",
    "R2": "El KPI va siempre primero (section_order 1).",
    "R3": "No se repite un tipo de gráfico mientras existan tipos alternativos en el pool.",
    "R4": "Dispersión (scatter) solo en comparaciones con serie comparada y ≥24 puntos.",
    "R5": "Mapa de calor solo con frecuencia mensual, ≥24 puntos y estacionalidad ≥0,3.",
    "R6": "Histograma de cambios solo con ≥12 puntos.",
    "R7": "Cascada (waterfall) y barras horizontales (hbar) solo con ≥6 puntos.",
    "R8": "Ventana reciente: barras de niveles en evolución con ventana solo si n≥12 "
          "(ventana 12; 24 si n≥36); área de variación reciente solo si n≥12; ninguna "
          "ventana de 24 períodos con n<24; una vista con ventana nunca muestra más puntos "
          "que su ventana.",
    "R9": "Series ya porcentuales (value_kind monthly/annual/cumulative_pct): la variación "
          "NO se recalcula (bar_signed muestra la tasa nativa con el rótulo 'Valores con "
          "signo'/'Serie en % nativa') y en análisis de variación se omiten las vistas de "
          "niveles subyacentes.",
    "R9b": "[Formulación de la Tabla 23 anterior] bar_signed se OMITE si la serie ya es %. "
           "Se verifica para documentar si el código actual la cumple.",
    "R10": "Barras agrupadas (bar_grouped) solo cuando hay serie comparada.",
    "R11": "Determinismo: misma consulta/serie/audiencia → mismo plan.",
    "R12": "Destacadas: min(cuota de la audiencia [ciudadano 2, estudiante 3, profesional 3], "
           "vistas no KPI − 1): siempre queda al menos una vista no destacada; el KPI nunca "
           "es destacado.",
}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _isnum(v) -> bool:
    return v is not None and isinstance(v, (int, float)) and math.isfinite(float(v))


def pct_change_pandas(dates: list[str], values: list) -> dict[str, float | None]:
    """Implementación independiente: (x_t − x_{t−1}) / |x_{t−1}| × 100 con pandas."""
    import numpy as np
    import pandas as pd

    s = pd.Series([float(v) if _isnum(v) else np.nan for v in values], index=dates,
                  dtype="float64")
    prev = s.shift(1)
    out = (s - prev) / prev.abs() * 100.0
    out[(prev == 0) | prev.isna() | s.isna()] = np.nan
    return {d: (None if pd.isna(v) else float(v)) for d, v in out.items()}


# ---------------------------------------------------------------------------
# 0) Conteo de gasto a nivel del SDK de OpenAI (todas las llamadas del proceso)
# ---------------------------------------------------------------------------

_sdk_usage: dict = {"por_modelo": {}, "llamadas": 0, "usd": 0.0, "sin_precio": []}


def _install_sdk_counter(prices: dict) -> None:
    from openai.resources.chat.completions import AsyncCompletions
    from openai.resources.embeddings import AsyncEmbeddings
    from openai.resources.responses import AsyncResponses

    keys = sorted(prices, key=len, reverse=True)

    def _account(resp, kind: str) -> None:
        usage = getattr(resp, "usage", None)
        model = str(getattr(resp, "model", "") or "")
        if usage is None:
            return
        pt = int(getattr(usage, "prompt_tokens", None) or getattr(usage, "input_tokens", 0) or 0)
        ct = int(getattr(usage, "completion_tokens", None)
                 or getattr(usage, "output_tokens", 0) or 0)
        key = next((k for k in keys if model.startswith(k)), None)
        m = _sdk_usage["por_modelo"].setdefault(model or "?", {
            "tipo": kind, "clave_precio": key, "tokens_entrada": 0, "tokens_salida": 0,
            "usd": 0.0, "llamadas": 0})
        m["tokens_entrada"] += pt
        m["tokens_salida"] += ct
        m["llamadas"] += 1
        _sdk_usage["llamadas"] += 1
        if key is None:
            _sdk_usage["sin_precio"].append(model)
            return
        c = (pt * float(prices[key]["entrada"]) + ct * float(prices[key]["salida"])) / 1e6
        m["usd"] += c
        _sdk_usage["usd"] += c

    for cls, kind in ((AsyncCompletions, "chat"), (AsyncEmbeddings, "embeddings"),
                      (AsyncResponses, "responses")):
        orig = cls.create

        def make(orig=orig, kind=kind):
            async def create(self, *a, **kw):
                resp = await orig(self, *a, **kw)
                try:
                    _account(resp, kind)
                except Exception:  # noqa: BLE001 — el conteo nunca debe romper la consulta
                    pass
                return resp
            return create

        cls.create = make()


# ---------------------------------------------------------------------------
# 1) Flujo completo (en proceso)
# ---------------------------------------------------------------------------

_capture: dict = {}


def _install_wrappers(main_mod) -> None:
    orig_plan = main_mod.plan_chart_views
    orig_fetch = main_mod.fetch_series_async

    def plan_wrapper(*args, **kwargs):
        plans = orig_plan(*args, **kwargs)
        t = kwargs.get("traits")
        _capture.setdefault("planes", []).append({
            "analysis_type": args[0] if args else kwargs.get("analysis_type"),
            "has_comparison": args[1] if len(args) > 1 else kwargs.get("has_comparison"),
            "n_points_arg": args[2] if len(args) > 2 else kwargs.get("n_points"),
            "value_kind": kwargs.get("value_kind"),
            "frequency": kwargs.get("frequency"),
            "audience_level": kwargs.get("audience_level"),
            "traits": dataclasses.asdict(t) if t is not None else None,
            "plans": [dataclasses.asdict(p) for p in plans],
        })
        return plans

    async def fetch_wrapper(codes, date_from, date_to, *a, **kw):
        entry = {"codes": list(codes), "date_from": date_from, "date_to": date_to,
                 "observations": {}, "error": None}
        _capture.setdefault("fetches", []).append(entry)
        try:
            res = await orig_fetch(codes, date_from, date_to, *a, **kw)
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"[:300]
            raise
        entry["observations"] = res.get("observations", {})
        return res

    main_mod.plan_chart_views = plan_wrapper
    main_mod.fetch_series_async = fetch_wrapper


async def _ping_db() -> bool:
    import app.core.db as dbmod
    from sqlalchemy import text

    try:
        async with dbmod.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        dbmod._db_available = True  # noqa: SLF001 — mismo efecto que init_db() sin escrituras
    except Exception:
        dbmod._db_available = False  # noqa: SLF001
    return bool(dbmod._db_available)  # noqa: SLF001


async def run_pipeline(items: list[dict], tracker: common.CostTracker, budget_stop: float):
    import app.core.db as dbmod
    from app.catalog.catalog_store import bootstrap_metadata_catalog
    from fastapi import HTTPException

    import main as main_mod

    estado = {"bd": await _ping_db()}
    cat = await bootstrap_metadata_catalog()
    estado["catalogo_series"] = cat.size
    estado["catalogo_fuente"] = getattr(cat, "source_label", None)
    _install_wrappers(main_mod)

    price = tracker.prices.get(os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    registros: list[dict] = []
    abortado = None
    for i, it in enumerate(items, 1):
        gasto = max(tracker.total_usd, _sdk_usage["usd"])
        if gasto >= budget_stop:
            abortado = (f"Se detuvo antes de {it['id']}: gasto estimado "
                        f"{gasto:.4f} USD ≥ umbral {budget_stop:.2f} USD")
            break
        sdk0 = _sdk_usage["usd"]
        _capture.clear()
        req = main_mod.NLQueryRequest(query_text=it["texto"], session_id="eval_oe2",
                                      audience_level=it["perfil"])
        rec = {"id": it["id"], "tipo": it["tipo"], "split": it["split"],
               "perfil": it["perfil"], "analisis_esperado": it["analisis_esperado"],
               "texto": it["texto"]}
        t0 = time.perf_counter()
        try:
            payload = await main_mod.nl_query(req, username=EVAL_USER)
            rec["latencia_s"] = time.perf_counter() - t0
            rec["estado"] = "ok"
            rec["http_status"] = 200
            # Adaptación (desde 0eb6dcc/ea6e24a): nl_query puede responder HTTP 200 sin
            # gráficos con kind="out_of_domain" (negativa) o kind="clarification"
            # (pregunta al usuario). En OE2 solo hay instancias con analisis_esperado y
            # sin comportamiento "aclarar", así que ambos desenlaces cuentan como fallo
            # (0 vistas) con un estado propio; no se responde la aclaración.
            kind = payload.get("kind", "result")
            rec["kind"] = kind
            if kind != "result":
                rec["estado"] = KIND_ESTADO.get(kind, kind)
                rec["error"] = (f"[{kind}] " + str(payload.get("message")
                                                   or payload.get("question") or ""))[:500]
                rec["respuesta_no_grafica"] = {k: payload.get(k) for k in (
                    "reason", "suggestions", "interpretation", "question", "options")}
                payload = {"charts": [], "metadata": {}}
            charts = payload.get("charts", [])
            md = payload.get("metadata", {})
            rec["n_vistas"] = len(charts)
            rec["tipos"] = [c["chart_type"] for c in charts]
            rec["analysis_type"] = md.get("analysis_type")
            rec["overview"] = bool(md.get("overview"))
            rec["series_codes"] = md.get("series_codes")
            rec["date_from"], rec["date_to"] = md.get("date_from"), md.get("date_to")
            rec["frequency"] = md.get("frequency")
            rec["economist_len"] = len(payload.get("economist_analysis") or "")
            rec["charts"] = [{
                "chart_type": c["chart_type"],
                "title": c.get("title"),
                "unit": c.get("unit"),
                "n_points": c["metadata"].get("n_points"),
                "view_analysis": c["metadata"].get("view_analysis"),
                "section_order": c["metadata"].get("section_order"),
                "series_code": c["metadata"].get("series_code"),
                "series_codes": c["metadata"].get("series_codes"),
                "featured": c["metadata"].get("featured"),
                "chart_reason": c["metadata"].get("chart_reason"),
                "series": [{"name": s.get("name"), "dates": s.get("dates"),
                            "values": s.get("values")} for s in c.get("series", [])],
                "has_heatmap": bool(c.get("heatmap")),
                "waterfall": c.get("waterfall"),
            } for c in charts]
            usage = md.get("openai_usage") or {}
            pt = ct = 0
            for part in ("orchestrator", "economist"):
                u = usage.get(part) or {}
                pt += int(u.get("prompt_tokens", 0) or 0)
                ct += int(u.get("completion_tokens", 0) or 0)
            rec["tokens_entrada"], rec["tokens_salida"] = pt, ct
            rec["llamadas_llm"] = usage.get("total_calls")
            rec["orquestador_uso_llm"] = md.get("orchestrator_used_llm")
            rec["economista_uso_llm"] = md.get("economist_used_llm")
            if price and (pt or ct):
                tracker.register(os.getenv("OPENAI_MODEL", "gpt-4o-mini"), pt, ct,
                                 etiqueta=it["id"])
        except HTTPException as exc:
            rec["latencia_s"] = time.perf_counter() - t0
            rec["estado"] = "error"
            rec["http_status"] = exc.status_code
            rec["error"] = str(exc.detail)[:500]
            rec["n_vistas"] = 0
            rec["tipos"] = []
        except common.PresupuestoExcedido as exc:
            rec["estado"] = "abortado_presupuesto"
            rec["error"] = str(exc)
            registros.append(rec)
            abortado = str(exc)
            break
        except Exception as exc:  # error no controlado = hallazgo
            rec["latencia_s"] = time.perf_counter() - t0
            rec["estado"] = "error"
            rec["http_status"] = 500
            rec["error"] = f"{type(exc).__name__}: {exc}"[:500]
            rec["traceback"] = traceback.format_exc()[-1500:]
            rec["n_vistas"] = 0
            rec["tipos"] = []
        rec["gasto_sdk_usd"] = _sdk_usage["usd"] - sdk0
        rec["planes_capturados"] = list(_capture.get("planes", []))
        rec["fetches"] = list(_capture.get("fetches", []))
        registros.append(rec)
        print(f"[{i}/{len(items)}] {it['id']:<8} {rec['estado']:<6} "
              f"vistas={rec.get('n_vistas')} t={rec.get('latencia_s', 0):.1f}s "
              f"gasto≈{tracker.total_usd:.4f}/{_sdk_usage['usd']:.4f} USD "
              f"{(rec.get('error') or '')[:80]}", flush=True)

    # Dejar terminar las tareas de registro (register_query) creadas con create_task.
    pend = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    if pend:
        await asyncio.wait(pend, timeout=30)
    await dbmod.engine.dispose()
    return registros, estado, abortado


# ---------------------------------------------------------------------------
# 2a) Reglas sobre respuestas reales
# ---------------------------------------------------------------------------

def _pool_for(traits_dict: dict, analysis_type: str, has_comparison: bool, value_kind: str):
    from app.charts import chart_selector as cs
    from app.charts.series_traits import SeriesTraits

    t = SeriesTraits(**traits_dict)
    if analysis_type == "point":
        return cs._pool_point(t)  # noqa: SLF001
    if has_comparison:
        return cs._pool_comparison(t)  # noqa: SLF001
    if analysis_type == "variation":
        return cs._pool_variation(t, native_pct=value_kind in PCT_KINDS)  # noqa: SLF001
    return cs._pool_evolution(t)  # noqa: SLF001


def _raw_index(rec: dict) -> dict[str, list[dict]]:
    """Observaciones crudas capturadas por código (la captura de mayor rango)."""
    out: dict[str, list[dict]] = {}
    for f in rec.get("fetches", []):
        for code, obs in (f.get("observations") or {}).items():
            if code not in out or len(obs) > len(out[code]):
                out[code] = obs
    return out


def check_real_rules(registros: list[dict], cat) -> tuple[list[dict], list[dict]]:
    """Devuelve (filas por verificación, filas de transformación sobre gráficos reales)."""
    filas: list[dict] = []
    trans: list[dict] = []

    def add(rec, regla, ok, detalle="", chart=None):
        filas.append({"id": rec["id"], "tipo": rec["tipo"], "split": rec["split"],
                      "perfil": rec["perfil"], "regla": regla, "cumple": bool(ok),
                      "grafico": chart, "detalle": detalle})

    for rec in registros:
        if rec.get("estado") != "ok":
            continue
        charts = rec["charts"]
        n = len(charts)
        add(rec, "R1", 3 <= n <= 6, f"{n} vistas")
        if rec.get("overview"):
            continue  # el panorama no pasa por plan_chart_views
        planes = rec.get("planes_capturados") or []
        if not planes:
            continue
        pc = planes[-1]
        tr = pc["traits"] or {}
        tn = tr.get("n_points", pc.get("n_points_arg") or 0)
        aud = pc["audience_level"]
        plans = pc["plans"]
        vk = pc.get("value_kind") or "level"
        has_cmp = bool(pc["has_comparison"])
        pool = _pool_for(tr, pc["analysis_type"], has_cmp, vk)
        pool_types = {p.chart_type for p in pool if p.chart_type != "kpi"}
        esperado = min(AUD_COUNT.get(aud, 5), 1 + len({(p.chart_type, p.view_analysis,
                                                         p.recent_months) for p in pool
                                                        if p.chart_type != "kpi"}))
        add(rec, "R1", len(plans) == max(3, esperado),
            f"plan={len(plans)} esperado={max(3, esperado)} (aud={aud})", "plan")
        add(rec, "R1", n == len(plans),
            f"vistas entregadas={n} vs planificadas={len(plans)}", "constructor")
        add(rec, "R2", bool(charts) and charts[0]["chart_type"] == "kpi"
            and charts[0]["section_order"] == 1, charts[0]["chart_type"] if charts else "")
        others = [p["chart_type"] for p in plans if p["chart_type"] != "kpi"]
        dup = [t for t, c in Counter(others).items() if c > 1]
        add(rec, "R3", not dup or len(set(others)) == len(pool_types),
            f"duplicados={dup} tipos_pool={len(pool_types)}")
        plan_by_order = {p["section_order"]: p for p in plans}
        for c in charts:
            ct = c["chart_type"]
            p = plan_by_order.get(c["section_order"], {})
            rm = p.get("recent_months")
            if ct == "scatter":
                add(rec, "R4", has_cmp and tn >= 24 and (c["n_points"] or 0) >= 24,
                    f"cmp={has_cmp} n_rasgos={tn} n_graf={c['n_points']}", ct)
            if ct == "heatmap":
                add(rec, "R5", tr.get("frequency") == 12 and tn >= 24
                    and tr.get("seasonality", 0) >= 0.3,
                    f"ppy={tr.get('frequency')} n={tn} estac={tr.get('seasonality'):.3f}", ct)
            if ct == "histogram":
                add(rec, "R6", tn >= 12, f"n={tn}", ct)
            if ct in ("waterfall", "hbar"):
                add(rec, "R7", tn >= 6, f"n={tn}", ct)
            if ct == "bar_grouped":
                add(rec, "R10", has_cmp, f"cmp={has_cmp}", ct)
            if rm:
                cond = (c["n_points"] or 0) <= rm
                if ct == "bar_level" and p.get("view_analysis") == "evolution" \
                        and pc["analysis_type"] not in ("point",) and not has_cmp:
                    cond = cond and tn >= 12 and (rm != 24 or tn >= 36)
                if rm == 24:
                    cond = cond and tn >= 24
                add(rec, "R8", cond, f"ventana={rm} n_graf={c['n_points']} n={tn}", ct)
            if ct == "bar_signed" and vk in PCT_KINDS:
                add(rec, "R9", "con signo" in (p.get("title_suffix") or "").lower()
                    or "nativa" in (p.get("reason") or "").lower()
                    or pc["analysis_type"] in ("point",) or has_cmp,
                    f"título={p.get('title_suffix')!r}", ct)
            if ct == "bar_signed":
                add(rec, "R9b", vk not in PCT_KINDS, f"value_kind={vk}", ct)
        if pc["analysis_type"] == "variation" and vk in PCT_KINDS:
            niveles = [p for p in plans if p["section_title"] == "Niveles"]
            add(rec, "R9", not niveles, f"vistas de niveles={len(niveles)}")
        # Destacadas
        featured_n = min({"ciudadano": 2, "estudiante": 3, "profesional": 3}.get(aud, 3),
                         max(0, len(plans) - 2))
        add(rec, "R12", sum(1 for p in plans if p["featured"]) == featured_n
            and not plans[0]["featured"], f"destacadas={sum(p['featured'] for p in plans)}")

        # --- Transformaciones sobre los gráficos reales (vistas de variación/kpi) ---
        raw = _raw_index(rec)
        main_code = charts[0]["series_code"]
        obs = raw.get(main_code) or []
        meta = cat.get(main_code)
        vk_meta = meta.value_kind if meta else vk
        if not obs:
            continue
        raw_map = {o["date"]: o["value"] for o in obs}
        dates = [o["date"] for o in obs]
        pct = pct_change_pandas(dates, [o["value"] for o in obs])
        for c in charts:
            ct, va = c["chart_type"], c["view_analysis"]
            if ct in ("heatmap", "histogram", "waterfall", "scatter") or not c["series"]:
                continue
            s0 = c["series"][0]
            for d, v in zip(s0["dates"], s0["values"]):
                if v is None or d not in raw_map:
                    continue
                if va == "variation" and vk_meta not in PCT_KINDS:
                    exp = pct.get(d)
                    if exp is None:
                        # primer punto del rango: process_series no tiene x_{t-1}
                        continue
                    modo = "variacion_recalculada"
                else:
                    exp = raw_map[d]
                    modo = ("pct_nativa_no_recalculada" if va == "variation"
                            else "nivel_sin_transformar")
                if exp is None:
                    continue
                err = abs(float(v) - float(exp))
                trans.append({"id": rec["id"], "serie": main_code, "grafico": ct,
                              "modo": modo, "fecha": d, "valor_grafico": v,
                              "esperado": exp, "error_abs": err,
                              "error_abs_vs_redondeo4": abs(float(v) - round(float(exp), 4))})
    return filas, trans


# ---------------------------------------------------------------------------
# 2b) Casos sintéticos controlados
# ---------------------------------------------------------------------------

def run_synthetic() -> list[dict]:
    from app.charts import chart_selector as cs
    from app.charts.series_traits import SeriesTraits

    out: list[dict] = []

    def add(regla, caso, ok, tipo_control, detalle=""):
        out.append({"regla": regla, "caso": caso, "control": tipo_control,
                    "cumple": bool(ok), "detalle": detalle})

    audiences = ["ciudadano", "estudiante", "profesional"]
    analyses = [("evolution", False), ("variation", False), ("point", False),
                ("comparison", True)]
    ns = [1, 3, 5, 6, 11, 12, 23, 24, 35, 36, 48, 120]
    kinds = ["level", "monthly_pct"]
    freqs = [("mensual", 12), ("trimestral", 4), ("anual", 1)]
    seasons = [0.0, 0.29, 0.3, 0.9]
    seeds = ["", "s1", "consulta|PN01273PM|evolution"]

    def mk(n, ppy, vk, seas, vol=0.5, trend=0.5, flat=0.0, cross=False):
        return SeriesTraits(n_points=n, frequency=ppy, volatility=vol, sign_changes=0.3,
                            trend_strength=trend, seasonality=seas, near_zero=cross,
                            crosses_zero=cross, is_pct=vk in PCT_KINDS, recent_break=0.0,
                            flat_share=flat)

    # Malla exhaustiva: invariantes sobre todas las combinaciones (control negativo/general)
    for (an, cmp), aud, n, vk, (fl, ppy), seas, seed in itertools.product(
            analyses, audiences, ns, kinds, freqs, seasons, seeds):
        t = mk(n, ppy, vk, seas)
        plans = cs.plan_chart_views(an, cmp, n, value_kind=vk, frequency=fl,
                                    audience_level=aud, traits=t, seed=seed)
        caso = f"{an}|cmp={cmp}|{aud}|n={n}|{vk}|{fl}|estac={seas}|seed={seed!r}"
        types = [p.chart_type for p in plans]
        pool = _pool_for(dataclasses.asdict(t), an, cmp, vk)
        pool_keys = {(p.chart_type, p.view_analysis, p.recent_months) for p in pool
                     if p.chart_type != "kpi"}
        pool_types = {p.chart_type for p in pool if p.chart_type != "kpi"}
        exp_count = max(3, min(AUD_COUNT[aud], 1 + len(pool_keys)))
        add("R1", caso, 3 <= len(plans) <= 6 and len(plans) == exp_count, "malla",
            f"{len(plans)} vs {exp_count}")
        add("R2", caso, types[0] == "kpi" and plans[0].section_order == 1, "malla")
        others = types[1:]
        dup = [x for x, c in Counter(others).items() if c > 1]
        add("R3", caso, not dup or len(set(others)) == len(pool_types), "malla", str(dup))
        if "scatter" in types:
            add("R4", caso, cmp and n >= 24, "malla_negativo", f"n={n}")
        elif cmp and n >= 24 and aud == "profesional":
            add("R4", caso, False, "malla_positivo", "scatter no elegido con condición")
        if "heatmap" in types:
            add("R5", caso, ppy == 12 and n >= 24 and seas >= 0.3, "malla_negativo")
        if "histogram" in types:
            add("R6", caso, n >= 12, "malla_negativo")
        for p in plans:
            if p.chart_type in ("waterfall", "hbar"):
                add("R7", caso, n >= 6, "malla_negativo", p.chart_type)
            if p.recent_months == 24:
                add("R8", caso, n >= 24, "malla_negativo", f"{p.chart_type} ventana 24")
            if p.chart_type == "bar_level" and an == "evolution" and not cmp and p.recent_months:
                add("R8", caso, n >= 12 and (p.recent_months != 24 or n >= 36),
                    "malla_negativo", f"bar_level ventana {p.recent_months}")
            if p.chart_type == "area" and p.view_analysis == "variation" and p.recent_months:
                add("R8", caso, n >= 12, "malla_negativo", "área variación reciente")
            if p.chart_type == "bar_grouped":
                add("R10", caso, cmp, "malla_negativo")
        if an == "variation" and not cmp and vk in PCT_KINDS:
            add("R9", caso, not any(p.section_title == "Niveles" for p in plans)
                and all(("nativa" in p.reason) for p in plans if p.chart_type == "bar_signed"),
                "malla", "sin niveles; bar_signed nativo")
        if an == "evolution" and not cmp and vk in PCT_KINDS:
            add("R9", caso, all(p.title_suffix == "Valores con signo"
                                for p in plans if p.chart_type == "bar_signed"), "malla")
        if vk in PCT_KINDS:
            add("R9b", caso, "bar_signed" not in types, "malla",
                "bar_signed presente" if "bar_signed" in types else "")
        again = cs.plan_chart_views(an, cmp, n, value_kind=vk, frequency=fl,
                                    audience_level=aud, traits=t, seed=seed)
        add("R11", caso, again == plans, "malla")
        fn = min({"ciudadano": 2, "estudiante": 3, "profesional": 3}[aud], max(0, len(plans) - 2))
        add("R12", caso, sum(p.featured for p in plans) == fn and not plans[0].featured,
            "malla")

    # Controles positivos dirigidos (la condición se cumple → la vista aparece)
    def plan(an, cmp, n, vk="level", fl="mensual", aud="profesional", **kw):
        t = mk(n, {"mensual": 12, "trimestral": 4, "anual": 1}[fl], vk, **kw)
        return cs.plan_chart_views(an, cmp, n, value_kind=vk, frequency=fl,
                                   audience_level=aud, traits=t, seed="pos")

    tp = [p.chart_type for p in plan("comparison", True, 48, seas=0.0)]
    add("R4", "comparación n=48 profesional", "scatter" in tp, "positivo", str(tp))
    tp = [p.chart_type for p in plan("comparison", True, 23, seas=0.0)]
    add("R4", "comparación n=23 (umbral−1)", "scatter" not in tp, "negativo", str(tp))
    tp = [p.chart_type for p in plan("evolution", False, 48, seas=0.0)]
    add("R4", "evolución sin comparación n=48", "scatter" not in tp, "negativo", str(tp))
    tp = [p.chart_type for p in plan("evolution", False, 48, seas=0.9)]
    add("R5", "mensual n=48 estac=0.9 profesional", "heatmap" in tp, "positivo", str(tp))
    tp = [p.chart_type for p in plan("evolution", False, 24, seas=0.3)]
    add("R5", "mensual n=24 estac=0.30 (frontera)", "heatmap" in tp, "positivo", str(tp))
    for desc, kw in [("estac=0.29", dict(n=48, seas=0.29)), ("n=23", dict(n=23, seas=0.9)),
                     ("trimestral", dict(n=48, seas=0.9, fl="trimestral"))]:
        n_ = kw.pop("n")
        tp = [p.chart_type for p in plan("evolution", False, n_, **kw)]
        add("R5", f"mensual {desc}", "heatmap" not in tp, "negativo", str(tp))
    tp = [p.chart_type for p in cs._pool_evolution(mk(12, 12, "level", 0.0))]  # noqa: SLF001
    add("R6", "pool evolución n=12", "histogram" in tp, "positivo", str(tp))
    tp = [p.chart_type for p in cs._pool_evolution(mk(11, 12, "level", 0.0))]  # noqa: SLF001
    add("R6", "pool evolución n=11", "histogram" not in tp, "negativo", str(tp))
    tp = [p.chart_type for p in cs._pool_evolution(mk(6, 12, "level", 0.0))]  # noqa: SLF001
    add("R7", "pool evolución n=6", {"waterfall", "hbar"} <= set(tp), "positivo", str(tp))
    tp = [p.chart_type for p in cs._pool_evolution(mk(5, 12, "level", 0.0))]  # noqa: SLF001
    add("R7", "pool evolución n=5", not ({"waterfall", "hbar"} & set(tp)), "negativo", str(tp))
    for n_, exp in [(11, None), (12, 12), (35, 12), (36, 24)]:
        bl = [p for p in cs._pool_evolution(mk(n_, 12, "level", 0.0))  # noqa: SLF001
              if p.chart_type == "bar_level"]
        add("R8", f"bar_level evolución n={n_}", bl and bl[0].recent_months == exp,
            "positivo" if exp else "negativo", f"ventana={bl[0].recent_months if bl else '-'}")
    for n_, exp in [(11, False), (12, True)]:
        av = [p for p in cs._pool_variation(mk(n_, 12, "level", 0.0), native_pct=False)  # noqa: SLF001
              if p.chart_type == "area" and p.view_analysis == "variation"]
        add("R8", f"área variación reciente n={n_}", bool(av) == exp,
            "positivo" if exp else "negativo")
    pv = cs._pool_variation(mk(24, 12, "monthly_pct", 0.0), native_pct=True)  # noqa: SLF001
    add("R9", "variación % nativa: sin vistas de niveles",
        not any(p.section_title == "Niveles" for p in pv), "positivo")
    pv = cs._pool_variation(mk(24, 12, "level", 0.0), native_pct=False)  # noqa: SLF001
    add("R9", "variación desde niveles: sí hay vistas de niveles (control)",
        any(p.section_title == "Niveles" for p in pv), "negativo")
    pe = cs._pool_evolution(mk(24, 12, "annual_pct", 0.0))  # noqa: SLF001
    bs = [p for p in pe if p.chart_type == "bar_signed"]
    add("R9", "evolución % anual: bar_signed rotulado 'Valores con signo'",
        bs and bs[0].title_suffix == "Valores con signo", "positivo")
    add("R9b", "evolución % anual: ¿bar_signed omitido?", not bs, "positivo",
        "bar_signed sigue en el pool" if bs else "")
    pl = cs.plan_chart_views("evolution", False, 0)
    add("R1", "n_points=0 → plan por defecto", len(pl) == 3, "frontera", str(len(pl)))
    pl = cs.plan_chart_views("evolution", False, 24, audience_level="desconocido",
                             traits=mk(24, 12, "level", 0.0))
    add("R1", "audiencia desconocida → estudiante (5)", len(pl) == 5, "frontera", str(len(pl)))
    pl = cs.plan_chart_views("variation", False, 3, value_kind="monthly_pct",
                             audience_level="profesional", traits=mk(3, 12, "monthly_pct", 0.0))
    add("R1", "variación % nativa n=3 profesional (pool corto)", len(pl) == 3, "frontera",
        f"{len(pl)} vistas: {[p.chart_type for p in pl]}")
    return out


# ---------------------------------------------------------------------------
# 3) Transformaciones (series reales, recálculo independiente)
# ---------------------------------------------------------------------------

def pick_transform_series(cat, golden: list[dict], seed: int,
                          extra_codes: list[str] | None = None,
                          completar_azar: bool = True, cupo: int = 6) -> list[str]:
    """Estratos frecuencia × (nivel | %): prioriza series del golden set y completa al azar."""
    strata: dict[tuple[str, str], list[str]] = defaultdict(list)
    gold_codes = []
    for it in golden:
        for s in it.get("series_relevantes", []):
            if s["codigo"] not in gold_codes:
                gold_codes.append(s["codigo"])
    for code in extra_codes or []:
        if code not in gold_codes:
            gold_codes.append(code)
    if not completar_azar:
        random.Random(seed).shuffle(gold_codes)  # muestra aleatoria (semilla) del split
    for code in gold_codes:
        m = cat.get(code)
        if m:
            strata[(m.frequency, "pct" if m.value_kind in PCT_KINDS else "nivel")].append(code)
    vacios = {k for k in itertools.product(("mensual", "trimestral", "anual"), ("nivel", "pct"))
              if not strata[k]}
    rng = random.Random(seed)
    all_codes = sorted(cat._by_code)  # noqa: SLF001
    rng.shuffle(all_codes)
    for code in all_codes:
        m = cat.get(code)
        if not m or m.frequency not in ("mensual", "trimestral", "anual"):
            continue
        key = (m.frequency, "pct" if m.value_kind in PCT_KINDS else "nivel")
        if not completar_azar and key not in vacios:
            continue
        if len(strata[key]) < 6:
            strata[key].append(code)
    elegidos = []
    for fl in ("mensual", "trimestral", "anual"):
        for k in ("nivel", "pct"):
            elegidos.extend(strata[(fl, k)][:cupo])
    return elegidos


def _fetch_annual_cached(code: str, y0: int, y1: int):
    import httpx
    from app.bcrp.bcrp_client import BCRP_API_BASE, _parse_response

    cache = common._cache("bcrp_api")  # noqa: SLF001
    key = common.DiskCache.make_key("fetch_annual", code, y0, y1)
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        r = httpx.get(f"{BCRP_API_BASE}/{code}/json/{y0}/{y1}/esp", timeout=45)
        obs, names = _parse_response(r.json(), [code])
    except Exception:  # noqa: BLE001
        return None
    res = {"observations": obs, "api_names": names}
    cache.set(key, res)
    return res


def run_transforms(cat, golden: list[dict], seed: int, tol: float,
                   extra_codes: list[str] | None = None, por_estrato: int = 3,
                   completar_azar: bool = True) -> tuple[list[dict], dict]:
    from app.bcrp.bcrp_client import BcrpApiError
    from app.bcrp.data_processor import process_series
    from app.charts.chart_builder import build_chart_config
    from app.charts.chart_selector import ChartViewPlan

    candidates = pick_transform_series(cat, golden, seed, extra_codes, completar_azar,
                                       cupo=6 if completar_azar else 10_000)
    origen_split = {s["codigo"] for it in golden for s in it.get("series_relevantes", [])}
    origen_split |= set(extra_codes or [])
    filas: list[dict] = []
    series_ok: list[dict] = []
    fallos_anual: list[dict] = []
    per_stratum: Counter = Counter()
    for code in candidates:
        m = cat.get(code)
        key = (m.frequency, "pct" if m.value_kind in PCT_KINDS else "nivel")
        if per_stratum[key] >= por_estrato:
            continue
        via = "cliente_backend(AAAA-MM)"
        try:
            res = common.fetch_series_cached([code], "2015-01", "2024-12")
        except (BcrpApiError, Exception) as exc:  # noqa: BLE001
            if m.frequency != "anual":
                series_ok.append({"serie": code, "usada": False, "motivo": str(exc)[:120]})
                continue
            # Hallazgo: el cliente del backend envía AAAA-M también para series anuales y la
            # API devuelve 'periods' vacío. Para poder verificar process_series con datos
            # anuales se pide el rango en formato AAAA y se parsea con el MISMO parser.
            res = _fetch_annual_cached(code, 2015, 2024)
            via = "rango_AAAA + bcrp_client._parse_response (el cliente no soporta anuales)"
            fallos_anual.append({"serie": code, "error_cliente": str(exc)[:160],
                                 "recuperada_con_rango_AAAA": res is not None})
            if res is None:
                series_ok.append({"serie": code, "usada": False, "motivo": "sin datos anuales"})
                continue
        obs = res["observations"].get(code) or []
        valid = [o for o in obs if _isnum(o["value"])]
        if len(valid) < 4:
            series_ok.append({"serie": code, "usada": False, "motivo": "<4 valores"})
            continue
        per_stratum[key] += 1
        series_ok.append({"serie": code, "usada": True,
                          "origen": ("instancias del split / respuestas" if code in origen_split
                                     else "catálogo al azar (estrato sin series del split)"), "frecuencia": m.frequency,
                          "value_kind": m.value_kind, "n_obs": len(obs),
                          "n_validos": len(valid), "nombre": m.name_short[:80],
                          "obtencion": via})
        dates = [o["date"] for o in obs]
        vals = [o["value"] for o in obs]

        def add(check, fecha, got, exp, ok=None, extra=""):
            if got is None or exp is None:
                err = 0.0 if got is None and exp is None else float("inf")
            else:
                err = abs(float(got) - float(exp))
            filas.append({"serie": code, "frecuencia": m.frequency, "value_kind": m.value_kind,
                          "verificacion": check, "fecha": fecha, "backend": got,
                          "independiente": exp, "error_abs": err,
                          "cumple": (err <= tol) if ok is None else ok, "nota": extra})

        # T1 variación desde niveles (o T2 % no recalculado) sobre todo el rango
        lo, hi = dates[0], dates[-1]
        back = process_series(obs, lo, hi, "variation", value_kind=m.value_kind)
        if m.value_kind in PCT_KINDS:
            for p, o in zip(back, obs):
                add("T2_pct_no_recalculada", p["date"], p["value"], o["value"])
        else:
            ind = pct_change_pandas(dates, vals)
            for p in back:
                add("T1_variacion_vs_pandas_sin_redondeo", p["date"], p["value"],
                    ind.get(p["date"]))
                e = ind.get(p["date"])
                add("T1_variacion_vs_pandas_redondeo4", p["date"], p["value"],
                    None if e is None else round(e, 4))
            # T2 control: forzar value_kind % sobre la serie de niveles → no debe recalcular
        # T3 filtrado por rango (sub-rango interior)
        import pandas as pd

        k1, k2 = len(dates) // 4, (3 * len(dates)) // 4
        f, t = dates[k1], dates[k2]
        sub = process_series(obs, f, t, "evolution", value_kind=m.value_kind)
        df = pd.DataFrame(obs)
        mask = (df["date"] >= f) & (df["date"] <= t)
        exp_sub = df[mask]
        same_dates = [p["date"] for p in sub] == list(exp_sub["date"])
        add("T3_filtrado_fechas", f"{f}..{t}", len(sub), len(exp_sub),
            ok=same_dates, extra="mismas fechas y orden" if same_dates else "fechas difieren")
        for p, (_, r) in zip(sub, exp_sub.iterrows()):
            ev = None if pd.isna(r["value"]) else float(r["value"])
            add("T3_valores_en_rango", p["date"], p["value"], ev)
        # T4 valor puntual: último dato válido del rango
        pt = process_series(obs, f, t, "point", value_kind=m.value_kind)
        last = exp_sub.dropna(subset=["value"]).iloc[-1]
        add("T4_valor_puntual", str(last["date"]), pt[0]["value"] if pt else None,
            float(last["value"]),
            ok=bool(pt) and pt[0]["date"] == last["date"]
            and abs(pt[0]["value"] - float(last["value"])) <= tol)

        # T5 gráficos: bar_signed (variación), histograma y cascada desde build_chart_config
        common_kw = dict(main_code=code, serie_meta=m, compare_code=None, compare_meta=None,
                         raw_by_code={code: obs}, api_names={code: m.name_short},
                         date_from=lo, date_to=hi)
        bs = build_chart_config(ChartViewPlan("bar_signed", "variation", "x", "x", 1, "x"),
                                **common_kw)
        if bs:
            ind = pct_change_pandas(dates, vals)
            raw_map = dict(zip(dates, vals))
            for d, v in zip(bs["series"][0]["dates"], bs["series"][0]["values"]):
                exp = raw_map[d] if m.value_kind in PCT_KINDS else ind.get(d)
                if m.value_kind not in PCT_KINDS and exp is not None:
                    exp = round(exp, 4)
                add("T5_grafico_bar_signed", d, v, exp)
        hg = build_chart_config(ChartViewPlan("histogram", "variation", "x", "x", 1, "x"),
                                **common_kw)
        if hg:
            got = hg["series"][0]["values"]
            if m.value_kind in PCT_KINDS:
                exp = [float(v) for v in vals if _isnum(v)]
            else:
                exp = [round(v, 4) for v in pct_change_pandas(dates, vals).values()
                       if v is not None]
            same_len = len(got) == len(exp)
            add("T5_grafico_histograma_n", "-", len(got), len(exp), ok=same_len,
                extra="histograma debe contener las variaciones % del período")
            for i, (g, e) in enumerate(zip(got, exp)):
                add("T5_grafico_histograma_valores", f"Δ{i + 1}", g, e)
        wf = build_chart_config(ChartViewPlan("waterfall", "evolution", "x", "x", 1, "x",
                                              recent_months=12), **common_kw)
        if wf:
            tail = obs[-12:]
            exp = [tail[0]["value"]] + [
                (b["value"] - a["value"]) if _isnum(a["value"]) and _isnum(b["value"]) else None
                for a, b in zip(tail, tail[1:])]
            for d, g, e in zip(wf["waterfall"]["dates"], wf["waterfall"]["values"], exp):
                add("T5_grafico_cascada", d, g, e)

    import pandas as pd

    df = pd.DataFrame(filas)
    resumen: dict = {"series": series_ok, "tolerancia_abs": tol, "por_verificacion": {},
                     "cliente_backend_series_anuales": fallos_anual}
    if not df.empty:
        for chk, g in df.groupby("verificacion"):
            finite = g["error_abs"].replace(float("inf"), float("nan"))
            resumen["por_verificacion"][chk] = {
                "valores": int(len(g)),
                "series": int(g["serie"].nunique()),
                "cumplen": int(g["cumple"].sum()),
                "tasa": round(float(g["cumple"].mean()), 6),
                "error_abs_max": (None if finite.isna().all() else float(finite.max())),
                "no_comparables": int((g["error_abs"] == float("inf")).sum()),
            }
    return filas, resumen


# ---------------------------------------------------------------------------
# 4) AS-IS manual
# ---------------------------------------------------------------------------

def manual_status() -> dict:
    path = common.eval_path("data", "tiempos_manual.csv")
    if not path.is_file():
        return {"estado": "pendiente", "motivo": "no existe data/tiempos_manual.csv"}
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    completas = [r for r in rows if (r.get("segundos") or "").strip()
                 or ((r.get("inicio") or "").strip() and (r.get("fin") or "").strip())]
    if not rows or len(completas) < len(rows):
        return {"estado": "pendiente", "filas": len(rows), "filas_completas": len(completas),
                "motivo": "data/tiempos_manual.csv no está completo; no se calcula la "
                          "comparación (no se inventan tiempos)."}
    return {"estado": "completo", "filas": len(rows),
            "nota": "Completo: implementar comparación en una corrida posterior."}


# ---------------------------------------------------------------------------
# Resumen y figuras
# ---------------------------------------------------------------------------

def summarize(registros: list[dict]) -> dict:
    def block(rs):
        ok36 = [r.get("estado") == "ok" and 3 <= r.get("n_vistas", 0) <= 6 for r in rs]
        lat = [r["latencia_s"] for r in rs if "latencia_s" in r]
        lat_ok = [r["latencia_s"] for r in rs if r.get("estado") == "ok"]
        return {
            "consultas": len(rs),
            "sin_error": sum(r.get("estado") == "ok" for r in rs),
            "con_3_a_6_vistas_sin_error": sum(ok36),
            "pct_3_a_6_vistas_sin_error": metrics.rate(ok36),
            "vistas_promedio": (sum(r.get("n_vistas", 0) for r in rs if r.get("estado") == "ok")
                                / max(1, sum(r.get("estado") == "ok" for r in rs))),
            "latencia_p50_s": metrics.p50(lat),
            "latencia_p95_s": metrics.p95(lat),
            "latencia_media_s": (sum(lat) / len(lat)) if lat else None,
            "latencia_p50_s_solo_ok": metrics.p50(lat_ok),
            "latencia_p95_s_solo_ok": metrics.p95(lat_ok),
        }

    out = {}
    for nombre, rs in (("test", [r for r in registros if r["split"] == "test"]),
                       ("todas", registros)):
        b = {"global": block(rs), "por_tipo": {}, "por_perfil": {}}
        for t in sorted({r["tipo"] for r in rs}):
            b["por_tipo"][t] = block([r for r in rs if r["tipo"] == t])
        for p in sorted({r["perfil"] for r in rs}):
            b["por_perfil"][p] = block([r for r in rs if r["perfil"] == p])
        b["distribucion_vistas_por_perfil"] = {
            p: dict(Counter(r.get("n_vistas", 0) for r in rs if r["perfil"] == p))
            for p in sorted({r["perfil"] for r in rs})}
        b["tipos_grafico"] = dict(Counter(t for r in rs for t in r.get("tipos", [])))
        out[nombre] = b
    return out


def causa_fallo(rec: dict) -> str:
    """Clasificación de la causa de un fallo de la métrica 3–6 vistas sin error."""
    est = rec.get("estado")
    err = (rec.get("error") or "").lower()
    fetch_err = " ".join((f.get("error") or "") for f in rec.get("fetches", [])).lower()
    if est == "fuera_de_dominio":
        return "fuera_de_dominio_indebido (negativa a una consulta del dominio)"
    if est == "aclaracion":
        return "aclaracion_indebida (pidió aclarar una consulta con respuesta esperada)"
    if est == "abortado_presupuesto":
        return "abortado_por_presupuesto"
    if est == "error":
        if "nodata" in fetch_err or "sin datos" in err or "no devolvió observaciones" in err \
                or "sin datos" in fetch_err or "no devolvió observaciones" in fetch_err:
            return f"sin_datos (HTTP {rec.get('http_status')})"
        if rec.get("http_status") == 502 or fetch_err:
            return f"error_fuente_bcrp (HTTP {rec.get('http_status')})"
        if rec.get("http_status") == 500:
            return "error_no_controlado (HTTP 500)"
        return f"error (HTTP {rec.get('http_status')})"
    n = rec.get("n_vistas", 0)
    if not 3 <= n <= 6:
        return f"vistas_fuera_de_rango ({n})"
    return "otro"


def rule_rates(filas: list[dict], key="regla") -> dict:
    agg: dict = {}
    for f in filas:
        a = agg.setdefault(f[key], {"verificaciones": 0, "cumplen": 0})
        a["verificaciones"] += 1
        a["cumplen"] += int(f["cumple"])
    for a in agg.values():
        a["tasa"] = a["cumplen"] / a["verificaciones"] if a["verificaciones"] else None
    return dict(sorted(agg.items(), key=lambda kv: (len(kv[0]), kv[0])))


def make_figures(registros: list[dict], stem: str, prefijo: str = "oe2",
                 etiqueta: str = "todas las instancias") -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figdir = common.eval_path(common.load_config()["rutas"]["figuras"])
    figdir.mkdir(parents=True, exist_ok=True)
    colors = {"ciudadano": "#2a78d6", "estudiante": "#eb6834", "profesional": "#1baf7a"}
    ink, muted = "#0b0b0b", "#52514e"
    paths = []

    # Distribución de vistas por perfil (barras agrupadas)
    perfiles = ["ciudadano", "estudiante", "profesional"]
    ks = list(range(0, 8))
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    w = 0.26
    for j, p in enumerate(perfiles):
        cnt = Counter(r.get("n_vistas", 0) for r in registros if r["perfil"] == p)
        xs = [k + (j - 1) * w for k in ks]
        ax.bar(xs, [cnt.get(k, 0) for k in ks], width=w - 0.03, color=colors[p], label=p)
    ax.axvspan(2.5, 6.5, color="#f0efec", zorder=0)
    ax.text(4.5, ax.get_ylim()[1] * 0.95, "rango meta 3–6", ha="center", va="top",
            color=muted, fontsize=9)
    ax.set_xticks(ks)
    ax.set_xlabel("Número de vistas generadas (0 = error)", color=ink)
    ax.set_ylabel("Consultas", color=ink)
    ax.set_title(f"OE2 · Vistas por consulta según perfil ({etiqueta})",
                 color=ink, fontsize=11, loc="left")
    ax.legend(frameon=False)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#e6e5e0", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    p1 = figdir / f"{prefijo}_vistas_por_perfil_{stem}.png"
    fig.savefig(p1)
    plt.close(fig)
    paths.append(str(p1))

    # Latencia por tipo (boxplot)
    tipos = sorted({r["tipo"] for r in registros if "latencia_s" in r})
    data = [[r["latencia_s"] for r in registros if r["tipo"] == t and "latencia_s" in r]
            for t in tipos]
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    bp = ax.boxplot(data, patch_artist=True, widths=0.5)
    for b in bp["boxes"]:
        b.set_facecolor("#cde2fb")
        b.set_edgecolor("#2a78d6")
    for el in ("whiskers", "caps"):
        for l in bp[el]:
            l.set_color(muted)
    for l in bp["medians"]:
        l.set_color("#184f95")
        l.set_linewidth(2)
    ax.set_xticks(range(1, len(tipos) + 1))
    ax.set_xticklabels([f"{t}\n(n={len(d)})" for t, d in zip(tipos, data)])
    ax.set_ylabel("Latencia de la consulta completa (s)", color=ink)
    ax.set_title(f"OE2 · Latencia de extremo a extremo por tipo de consulta ({etiqueta})",
                 color=ink, fontsize=11, loc="left")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#e6e5e0", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    p2 = figdir / f"{prefijo}_latencia_por_tipo_{stem}.png"
    fig.savefig(p2)
    plt.close(fig)
    paths.append(str(p2))
    return paths


# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite", type=int, default=None)
    ap.add_argument("--presupuesto", type=float, default=0.50)
    ap.add_argument("--sin-pipeline", action="store_true")
    ap.add_argument("--golden", default=None,
                    help="ruta relativa a evaluation/ (por defecto: golden_set_activo)")
    ap.add_argument("--split", default="test", help="split a medir ('todos' = sin filtro)")
    ap.add_argument("--prefijo", default="oe2_v2test", help="prefijo de resultados/figuras")
    ap.add_argument("--series-por-estrato", type=int, default=4)
    ap.add_argument("--reusar-crudo", default=None,
                    help="JSON oe2_*_crudo de una corrida previa: no se vuelven a ejecutar las "
                         "consultas; se recalculan reglas, transformaciones y figuras")
    args = ap.parse_args()

    cfg = common.load_config()
    common.load_backend_env()
    proveedor_web_original = os.getenv("WEB_CONTEXT_PROVIDER") or "openai (por defecto)"
    os.environ["WEB_CONTEXT_PROVIDER"] = "ddg"
    common.add_backend_to_path()
    os.chdir(common.BACKEND_DIR)

    tracker = common.CostTracker.from_config()
    tracker.budget_usd = args.presupuesto
    _install_sdk_counter(tracker.prices)

    golden_rel = args.golden or cfg.get("golden_set_activo") or cfg["golden_set"]["ruta"]
    golden_path = common.eval_path(golden_rel)
    golden = [json.loads(line) for line in golden_path.read_text(encoding="utf-8").splitlines()
              if line.strip()]
    if args.split != "todos":
        golden = [g for g in golden if g.get("split") == args.split]
    items = [g for g in golden if g.get("analisis_esperado")
             and g["tipo"] not in ("conceptual", "fuera_de_dominio")
             and g.get("comportamiento_esperado") != "aclarar"]
    if args.limite:
        items = items[: args.limite]

    registros, estado, abortado = [], {}, None
    origen_crudo = None
    if args.reusar_crudo:
        crudo_path = Path(args.reusar_crudo).resolve()
        crudo = json.loads(crudo_path.read_text(encoding="utf-8"))
        ids = {it["id"] for it in items}
        registros = [r for r in crudo["resultados"]["registros"] if r["id"] in ids]
        # El resumen de la misma corrida comparte el diccionario de procedencia (fecha_utc).
        prev, res_prev = {}, None
        fecha = (crudo.get("procedencia") or {}).get("fecha_utc")
        pref = crudo_path.name.split("_crudo_")[0]
        for cand in sorted(crudo_path.parent.glob(f"{pref}_resumen_*.json")):
            dj = json.loads(cand.read_text(encoding="utf-8"))
            if fecha and (dj.get("procedencia") or {}).get("fecha_utc") == fecha \
                    and not (dj.get("procedencia") or {}).get("reuso_crudo"):
                prev, res_prev = dj["resultados"], cand
                break
        estado = prev.get("estado_backend") or {}
        abortado = prev.get("abortado")
        _sdk_usage.update({k: v for k, v in (prev.get("costo_sdk_todas_las_llamadas")
                                             or {}).items() if k == "llamadas"})
        _sdk_usage["usd"] = float((prev.get("costo_sdk_todas_las_llamadas") or {})
                                  .get("gasto_estimado_usd", 0.0))
        _sdk_usage["por_modelo"] = (prev.get("costo_sdk_todas_las_llamadas") or {}
                                    ).get("por_modelo", {})
        if prev.get("costo"):
            for m, v in prev["costo"].get("por_modelo", {}).items():
                tracker.por_modelo[m] = dict(v)
            tracker.total_usd = float(prev["costo"].get("gasto_estimado_usd", 0.0))
            tracker.llamadas = int(prev["costo"].get("llamadas", 0))
        origen_crudo = {
            "crudo": str(crudo_path.relative_to(common.REPO_DIR)).replace("\\", "/"),
            "crudo_sha256": common.file_sha256(crudo_path),
            "resumen_origen": (str(res_prev.relative_to(common.REPO_DIR)).replace("\\", "/")
                               if res_prev else None),
            "procedencia_corrida_origen": crudo.get("procedencia"),
            "nota": "Las consultas NO se volvieron a ejecutar: registros, latencias y gasto "
                    "provienen de la corrida de origen; aquí solo se recalculan reglas, "
                    "transformaciones y figuras."}
    elif not args.sin_pipeline:
        registros, estado, abortado = asyncio.run(
            run_pipeline(items, tracker, budget_stop=args.presupuesto * 0.9))

    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    real_rules, real_trans = check_real_rules(registros, cat)
    synth = run_synthetic()
    tol = float(cfg["tolerancias"]["transformaciones_abs"])
    codigos_respuestas = []
    for r in registros:
        for c in (r.get("series_codes") or []):
            if c not in codigos_respuestas:
                codigos_respuestas.append(c)
    trans_rows, trans_sum = run_transforms(cat, items, cfg["semilla"], tol,
                                           extra_codes=codigos_respuestas,
                                           por_estrato=args.series_por_estrato,
                                           completar_azar=False)

    real_trans_sum = {}
    for modo in sorted({r["modo"] for r in real_trans}):
        g = [r for r in real_trans if r["modo"] == modo]
        real_trans_sum[modo] = {
            "valores": len(g), "consultas": len({r["id"] for r in g}),
            "error_abs_max": max(r["error_abs"] for r in g),
            "cumplen_1e-9": sum(r["error_abs"] <= tol for r in g),
            "cumplen_1e-9_vs_redondeo4": sum(r["error_abs_vs_redondeo4"] <= tol for r in g),
        }

    resumen = {
        "pipeline": summarize(registros) if registros else None,
        "reglas": {k: v for k, v in REGLAS.items()},
        "conformidad_real": {
            "todas": rule_rates(real_rules),
            "test": rule_rates([f for f in real_rules if f["split"] == "test"]),
        },
        "conformidad_sintetica": rule_rates(synth),
        "conformidad_sintetica_por_control": {
            r: rule_rates([s for s in synth if s["regla"] == r], key="control")
            for r in sorted({s["regla"] for s in synth})},
        "transformaciones_series": trans_sum,
        "transformaciones_graficos_reales": real_trans_sum,
        "manual_as_is": manual_status(),
        "costo": tracker.summary(),
        "costo_sdk_todas_las_llamadas": {
            "gasto_estimado_usd": round(_sdk_usage["usd"], 6),
            "llamadas": _sdk_usage["llamadas"],
            "por_modelo": {k: {**v, "usd": round(v["usd"], 6)}
                           for k, v in _sdk_usage["por_modelo"].items()},
            "modelos_sin_precio": sorted(set(_sdk_usage["sin_precio"])),
            "nota": "Conteo de todas las llamadas create() del SDK de OpenAI en el proceso "
                    "(incluye clasificador de dominio, resolutor de comparación, embeddings "
                    "y economista) × precios de config.yaml."},
        "abortado": abortado,
        "estado_backend": estado,
        "fallos": [{"id": r["id"], "tipo": r["tipo"], "split": r["split"],
                    "perfil": r["perfil"], "estado": r.get("estado"),
                    "http_status": r.get("http_status"), "n_vistas": r.get("n_vistas"),
                    "error": r.get("error"),
                    "causa": causa_fallo(r),
                    "texto": r.get("texto"),
                    "analisis_esperado": r.get("analisis_esperado"),
                    "descargas": [{"series": [(c, getattr(cat.get(c), "frequency", None))
                                              for c in f["codes"]],
                                   "rango": f"{f['date_from']}..{f['date_to']}",
                                   "error": f.get("error")} for f in r.get("fetches", [])]}
                   for r in registros
                   if r.get("estado") != "ok" or not 3 <= r.get("n_vistas", 0) <= 6],
        "incumplimientos_reales": [f for f in real_rules if not f["cumple"]][:200],
        "incumplimientos_sinteticos": [s for s in synth if not s["cumple"]][:200],
    }

    prov = common.provenance(extra={
        "script": "evaluation/run_oe2.py",
        "modo_ejecucion": "en proceso: main.nl_query(NLQueryRequest, username='eval_oe2'); "
                          "POST /query exige token Bearer y el arnés no inicia sesión",
        "contexto_web": {"proveedor_produccion": proveedor_web_original,
                         "proveedor_evaluacion": "ddg",
                         "motivo": "presupuesto de la corrida (web_search de OpenAI excluido)"},
        "modelo_llm_plataforma": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        "adaptacion_desenlaces": (
            "nl_query puede devolver kind=out_of_domain o kind=clarification (HTTP 200, sin "
            "gráficos); se registran como estado fuera_de_dominio/aclaracion con 0 vistas "
            "(fallo para la métrica 3–6). Esas respuestas no incluyen openai_usage, por lo "
            "que su gasto LLM (si lo hubo) no entra en el estimado."),
        "presupuesto_usd_corrida": args.presupuesto,
        "instancias": len(items),
        "reuso_crudo": origen_crudo,
        "golden_set_ruta": f"evaluation/{golden_rel}",
        "golden_set_sha256": common.file_sha256(golden_path),
        "golden_set_split": args.split,
        "golden_set_nota": ("golden_set_sha256 corresponde al archivo efectivamente leído "
                            "(golden_set_activo); reemplaza al hash de golden_set.ruta (v1) "
                            "que common.provenance() calcula por defecto."),
        "filtro_instancias": ("analisis_esperado no nulo; tipo ∉ {conceptual, "
                              "fuera_de_dominio}; comportamiento_esperado ≠ 'aclarar' "
                              "(las ambiguas a aclarar se miden en OE4)"),
        "transformaciones_muestra": ("series_relevantes de las instancias medidas + series "
                                     "usadas en sus respuestas; estratos frecuencia × "
                                     f"(nivel|%), hasta {args.series_por_estrato} por estrato, "
                                     "orden aleatorio con la semilla"),
    })
    rows = []
    for r in registros:
        rows.append({k: r.get(k) for k in (
            "id", "tipo", "split", "perfil", "analisis_esperado", "analysis_type", "estado",
            "http_status", "n_vistas", "latencia_s", "overview", "frequency", "date_from",
            "date_to", "tokens_entrada", "tokens_salida", "gasto_sdk_usd", "error")} |
            {"tipos": "|".join(r.get("tipos", [])),
             "series_codes": "|".join(r.get("series_codes") or [])})
    pf = args.prefijo
    p_res = common.save_results(f"{pf}_resumen", resumen, prov=prov, rows=rows)
    p_raw = ({"json": Path(args.reusar_crudo).resolve()} if args.reusar_crudo else
             common.save_results(f"{pf}_crudo", {"registros": registros}, prov=prov))
    p_rules = common.save_results(f"{pf}_reglas", {"reales": real_rules, "sinteticas": synth},
                                  prov=prov, rows=real_rules + [
                                      {**s, "id": "sintetico", "tipo": "sintetico"}
                                      for s in synth])
    p_tr = common.save_results(f"{pf}_transformaciones",
                               {"series": trans_rows, "graficos_reales": real_trans},
                               prov=prov, rows=trans_rows)
    figs = make_figures(registros, p_res["json"].stem.replace(f"{pf}_resumen_", ""),
                        prefijo=pf, etiqueta=f"golden v2, split {args.split}, "
                                             f"n={len(registros)}") if registros else []
    print(json.dumps({"archivos": {k: {kk: str(vv) for kk, vv in v.items()} for k, v in {
        "resumen": p_res, "crudo": p_raw, "reglas": p_rules, "transformaciones": p_tr}.items()},
        "figuras": figs, "costo": tracker.summary(),
        "costo_sdk_usd": round(_sdk_usage["usd"], 6), "abortado": abortado},
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
