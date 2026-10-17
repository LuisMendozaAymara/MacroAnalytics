"""Informe del analista con RAG: medición antes/después sobre el conjunto de DESARROLLO.

Solo usa el golden set v1 (``data/golden_set.jsonl``, desarrollo). NO abre el golden set v2
ni resultados ``*v2test*`` (test reservado de la tesis).

Diseño:

- Instancias: TODAS las de tipo ``canonica``, ``regional`` y ``comparacion`` del golden set v1
  (32), ordenadas por id.
- Generación: ``main.nl_query`` en el mismo proceso (pipeline real), con
  ``WEB_CONTEXT_PROVIDER=ddg`` y ``audience_level`` = perfil de la instancia.
- Para aislar el efecto del cambio en el informe, todo lo que NO es el informe se reproduce
  idéntico entre fases mediante cachés en disco:
    * llamadas de chat a OpenAI → caché de repetición por solicitud exacta (el planificador
      recibe la misma solicitud en ambas fases y obtiene la misma respuesta);
    * DuckDuckGo → caché por (consulta, nº de resultados);
    * BCRPData → caché por (códigos, desde, hasta).
  Solo cambia la llamada del economista (otra solicitud en la fase "despues").
- Juez: el MISMO de ``run_oe3.py`` (condición INF): ``construir_prompt_juez``,
  ``mensaje_juez`` y ``juzgar`` (gpt-4o, temperatura 0, seed 42, JSON validado, 1 reintento),
  una respuesta por llamada y orden aleatorio con la semilla de ``config.yaml``. El material
  de referencia (a) es el mensaje de usuario que recibió el redactor del informe.
- Escrituras en la BD desactivadas en el proceso (``rag_query_logs``, ``user_queries``,
  eventos y búsquedas web).

Línea base ("antes"): debe ser el informe de d1f9077 (sin RAG). Dos formas equivalentes en
la solicitud al economista (verificado: sin documentos, prompt y contexto son idénticos):
  1) estricta: copia del repo en d1f9077 (``git worktree add <dir> d1f9077``), copiar este
     script a ``<dir>/evaluation/`` y correrlo desde allí con ``--cache-dir`` y
     ``--resultados-dir`` apuntando a las carpetas de ESTE repo (cachés compartidas); el
     .env se carga en el proceso (p. ej. ``python -c "from dotenv import load_dotenv;
     load_dotenv(r'<repo>/backend/.env'); import runpy, sys; sys.argv=[...];
     runpy.run_path(r'<dir>/evaluation/informe_rag_dev.py', run_name='__main__')"``) y
     ``BCRP_METADATA_CSV`` apunta al catálogo de este repo;
  2) ablación en el mismo commit: ``ECONOMIST_REPORT_RAG=0`` en la fase "antes".

Uso (desde la raíz del repo):
    env\\Scripts\\python.exe evaluation/informe_rag_dev.py --fase antes --presupuesto 0.25
    env\\Scripts\\python.exe evaluation/informe_rag_dev.py --fase despues --presupuesto 0.25
    env\\Scripts\\python.exe evaluation/informe_rag_dev.py --fase comparar \\
        --antes results/informe_rag_dev_antes_....json --despues results/informe_rag_dev_despues_....json
"""

from __future__ import annotations

import argparse
import asyncio
import contextvars
import json
import os
import random
import re
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from common import CostTracker, DiskCache, PresupuestoExcedido, eval_path, file_sha256, load_config  # noqa: E402

GOLDEN_REL = "data/golden_set.jsonl"  # v1 = desarrollo (fijo a propósito)
TIPOS = ["canonica", "regional", "comparacion"]
PREFIJO = "informe_rag_dev"

_etiqueta: contextvars.ContextVar[str] = contextvars.ContextVar("etiqueta_inf", default="")
_sumidero: contextvars.ContextVar[Optional[list]] = contextvars.ContextVar("sumidero_inf", default=None)
_STOP: dict[str, Any] = {"exc": None}
_VERSIONES: dict[str, set] = {}
_CACHE_TOKENS: dict[str, int] = {"entrada": 0, "entrada_en_cache_openai": 0}
# --cache-dir: permite compartir las cachés con una copia del repo en otro commit.
_DIRS: dict[str, Optional[Path]] = {"cache": None}


def _cache(name: str) -> DiskCache:
    return DiskCache(f"{PREFIJO}_{name}", directory=_DIRS["cache"])


def cargar_items() -> list[dict]:
    path = eval_path(*GOLDEN_REL.split("/"))
    assert "v2" not in path.name, "Este script solo usa el golden set v1 (desarrollo)"
    items = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return sorted((i for i in items if i["tipo"] in TIPOS), key=lambda i: i["id"])


# ---------------------------------------------------------------------------
# Interceptores: repetición (replay) + costo + captura
# ---------------------------------------------------------------------------

def _kwargs_json(kwargs: dict) -> dict:
    keep = ("model", "temperature", "max_tokens", "messages", "response_format", "seed",
            "tools", "tool_choice")
    return json.loads(json.dumps({k: kwargs[k] for k in keep if k in kwargs}, default=str))


def instalar_interceptores(tracker: CostTracker, cache_chat: DiskCache) -> None:
    from openai.resources.chat.completions import AsyncCompletions
    from openai.resources.embeddings import AsyncEmbeddings
    from openai.resources.responses import AsyncResponses
    from openai.types.chat import ChatCompletion

    orig_chat = AsyncCompletions.create
    orig_emb = AsyncEmbeddings.create

    async def chat_create(self, *args, **kwargs):
        if _STOP["exc"] is not None:
            raise _STOP["exc"]
        sol = _kwargs_json(kwargs)
        key = DiskCache.make_key("chat", sol)
        hit = cache_chat.get(key)
        sink = _sumidero.get()
        if hit is not None:
            resp = ChatCompletion.model_validate(hit)
            desde_cache = True
        else:
            model = kwargs.get("model")
            est_in = sum(len(str(m.get("content", ""))) for m in kwargs.get("messages") or []) // 3 + 50
            try:
                tracker.ensure_can_spend(model, est_in, int(kwargs.get("max_tokens") or 1000))
            except PresupuestoExcedido as exc:
                _STOP["exc"] = exc
                raise
            resp = await orig_chat(self, *args, **kwargs)
            u = resp.usage
            _VERSIONES.setdefault(model, set()).add(getattr(resp, "model", None))
            det = getattr(u, "prompt_tokens_details", None)
            _CACHE_TOKENS["entrada"] += int(u.prompt_tokens or 0)
            _CACHE_TOKENS["entrada_en_cache_openai"] += int(getattr(det, "cached_tokens", 0) or 0)
            try:
                tracker.register(model, u.prompt_tokens, u.completion_tokens, etiqueta=_etiqueta.get())
            except PresupuestoExcedido as exc:
                _STOP["exc"] = exc
                raise
            cache_chat.set(key, resp.model_dump(mode="json"))
            desde_cache = False
        if sink is not None:
            sink.append({"tipo": "chat", "solicitud": sol,
                         "respuesta": resp.choices[0].message.content,
                         "finish_reason": resp.choices[0].finish_reason,
                         "desde_cache": desde_cache})
        return resp

    async def emb_create(self, *args, **kwargs):
        if _STOP["exc"] is not None:
            raise _STOP["exc"]
        model = kwargs.get("model")
        inp = kwargs.get("input")
        n_chars = sum(len(x) for x in inp) if isinstance(inp, list) else len(str(inp))
        tracker.ensure_can_spend(model, n_chars // 3 + 10, 0)
        resp = await orig_emb(self, *args, **kwargs)
        tokens = int(getattr(resp.usage, "total_tokens", 0) or 0) or n_chars // 3
        tracker.register(model, tokens, 0, etiqueta=f"emb:{_etiqueta.get()}")
        return resp

    async def responses_bloqueado(self, *args, **kwargs):
        raise RuntimeError("Responses API (búsqueda web OpenAI) bloqueada: se usa WEB_CONTEXT_PROVIDER=ddg")

    AsyncCompletions.create = chat_create
    AsyncEmbeddings.create = emb_create
    AsyncResponses.create = responses_bloqueado


def instalar_caches_externas() -> None:
    """DuckDuckGo y BCRPData con caché en disco: mismas entradas en ambas fases."""
    import main
    import app.analysis.web_context as wc

    cache_ddg = _cache("ddg")
    cache_bcrp = _cache("bcrp")
    orig_ddg = wc._search_duckduckgo
    orig_fetch = main.fetch_series_async

    def ddg_cacheado(query: str, max_results: int):
        key = DiskCache.make_key("ddg", query, max_results)
        hit = cache_ddg.get(key)
        if hit is None:
            out = orig_ddg(query, max_results)
            if not out:  # un reintento (límite de tasa ocasional)
                time.sleep(2)
                out = orig_ddg(query, max_results)
            hit = [s.to_dict() for s in out]
            cache_ddg.set(key, hit)
        return [wc.WebSnippet(**s) for s in hit]

    async def fetch_cacheado(codes, date_from, date_to, language="esp"):
        key = DiskCache.make_key("fetch_series_async", list(codes), date_from, date_to, language)
        hit = cache_bcrp.get(key)
        if hit is not None:
            return hit
        res = await orig_fetch(codes, date_from, date_to, language)
        cache_bcrp.set(key, res)
        return res

    wc._search_duckduckgo = ddg_cacheado
    main.fetch_series_async = fetch_cacheado


def desactivar_escrituras() -> None:
    import run_oe3
    import app.admin.web_search_log as wsl

    run_oe3.desactivar_escrituras_bd()

    async def _noop(*a, **k):
        return None

    wsl.log_web_search = _noop


# ---------------------------------------------------------------------------
# Generación
# ---------------------------------------------------------------------------

_ECON_PREFIJO = "Eres economista"
_FECHA_RE = re.compile(r"^\d{4}(-\d{2})?")


def _resumen_graficos(charts: list[dict]) -> list[dict]:
    out = []
    for c in charts or []:
        fechas = [d for s in c.get("series") or [] for d in (s.get("dates") or [])
                  if isinstance(d, str) and _FECHA_RE.match(d)]
        out.append({"titulo": c.get("title"), "tipo": c.get("chart_type"),
                    "series": [s.get("name") for s in c.get("series") or []],
                    "fecha_min": min(fechas) if fechas else None,
                    "fecha_max": max(fechas) if fechas else None})
    return out


async def generar(item: dict, fase: str) -> dict:
    import main

    sink: list = []
    t_s = _sumidero.set(sink)
    t_e = _etiqueta.set(f"gen:{fase}:{item['id']}")
    t0 = time.monotonic()
    error = None
    payload: dict = {}
    try:
        req = main.NLQueryRequest(query_text=item["texto"], audience_level=item["perfil"],
                                  session_id=f"{PREFIJO}_{fase}")
        payload = await main.nl_query(req, username=PREFIJO)
    except Exception as exc:  # se registra; no se imputa respuesta
        error = f"{type(exc).__name__}: {getattr(exc, 'detail', exc)}"
    finally:
        _sumidero.reset(t_s)
        _etiqueta.reset(t_e)
    if _STOP["exc"] is not None:
        raise _STOP["exc"]
    chats = [c for c in sink if c["tipo"] == "chat"]
    econ = [c for c in chats
            if str(c["solicitud"]["messages"][0]["content"]).startswith(_ECON_PREFIJO)]
    meta = (payload or {}).get("metadata") or {}
    sol = econ[-1]["solicitud"] if econ else None
    return {
        "id": item["id"], "fase": fase, "tipo": item["tipo"], "perfil": item["perfil"],
        "texto": item["texto"], "kind": (payload or {}).get("kind"),
        "respuesta": (payload or {}).get("economist_analysis", "") if not error else "",
        "used_llm": meta.get("economist_used_llm"),
        "contexto": sol["messages"][1]["content"] if sol else "",
        "system_prompt": sol["messages"][0]["content"] if sol else None,
        "solicitud_llm": sol, "finish_reason": econ[-1]["finish_reason"] if econ else None,
        "economista_desde_cache": econ[-1]["desde_cache"] if econ else None,
        "llamadas_chat": len(chats), "llamadas_chat_desde_cache": sum(c["desde_cache"] for c in chats),
        "analysis_type": meta.get("analysis_type"), "series_codes": meta.get("series_codes"),
        "api_name": meta.get("api_name"), "date_from": meta.get("date_from"),
        "date_to": meta.get("date_to"), "period_note": meta.get("period_note"),
        "web_context_used": meta.get("web_context_used"),
        "n_web_sources": len(meta.get("web_sources") or []),
        "report_sources": meta.get("report_sources"), "report_checks": meta.get("report_checks"),
        "graficos": _resumen_graficos((payload or {}).get("charts") or []),
        "error": error, "latencia_ms": int((time.monotonic() - t0) * 1000),
    }


# ---------------------------------------------------------------------------
# Fase antes / después
# ---------------------------------------------------------------------------

def _tokens_aprox(txt: str) -> int:
    return len(txt) // 4 + 1


async def correr_fase(fase: str, tracker: CostTracker, solo_generar: bool) -> dict:
    import run_oe3
    import app.core.db as dbmod

    try:  # el ping de init_backend usó otro bucle de eventos
        await dbmod.engine.dispose()
    except Exception:
        pass
    import main  # noqa: F401
    desactivar_escrituras()
    instalar_caches_externas()

    cfg = load_config()
    seed = int(cfg["semilla"])
    items = cargar_items()
    gens: dict[str, dict] = {}
    for it in items:
        gens[it["id"]] = await generar(it, fase)
        g = gens[it["id"]]
        print(f"  {fase} {it['id']} kind={g['kind']} llm={g['used_llm']} "
              f"econ_cache={g['economista_desde_cache']} gasto={tracker.total_usd:.4f}", flush=True)

    system = run_oe3.construir_prompt_juez()
    rec_juez = {i: {**g, "condicion": run_oe3.COND_INF} for i, g in gens.items()}
    tareas = sorted(i for i, g in gens.items() if (g["respuesta"] or "").strip())
    items_by_id = {i["id"]: i for i in items}
    proy_in = sum(_tokens_aprox(system) + _tokens_aprox(run_oe3.mensaje_juez(items_by_id[i], rec_juez[i]))
                  for i in tareas)
    proyeccion = tracker.cost(cfg["modelos"]["juez"], proy_in, 260 * len(tareas))
    print(f"  proyección juez: {len(tareas)} llamadas, ~{proy_in} tokens de entrada, "
          f"~{proyeccion:.4f} USD (precio de lista)", flush=True)

    juicios: dict[str, dict] = {}
    if not solo_generar:
        orden = list(tareas)
        random.Random(seed).shuffle(orden)
        cache_juez = _cache("juez")
        for pos, iid in enumerate(orden, start=1):
            j = await run_oe3.juzgar(items_by_id[iid], rec_juez[iid], system, cache_juez)
            j["orden_evaluacion"] = pos
            juicios[iid] = j
            print(f"  juez {pos}/{len(orden)} {iid} cache={j.get('desde_cache')} "
                  f"gasto={tracker.total_usd:.4f}", flush=True)

    scores = {i: {c: j["juicio"][c]["puntaje"] for c in run_oe3.CRITERIOS}
              for i, j in juicios.items() if j["evaluado"]}
    return {
        "fase": fase, "golden_set": GOLDEN_REL, "tipos": TIPOS,
        "instancias": [i["id"] for i in items],
        "generaciones": list(gens.values()),
        "juicios": [{"id": i, **j} for i, j in juicios.items()],
        "puntajes": [{"id": i, **s} for i, s in sorted(scores.items())],
        "sin_respuesta": [i for i, g in gens.items() if not (g["respuesta"] or "").strip()],
        "proyeccion_juez_usd_lista": proyeccion,
        "prompt_juez_sha256": __import__("hashlib").sha256(system.encode()).hexdigest(),
    }


# ---------------------------------------------------------------------------
# Comparación pareada
# ---------------------------------------------------------------------------

_CITA_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def _norm(txt: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", txt or "")
                   if unicodedata.category(ch) != "Mn").lower()


def _chequeo_offline(g: dict, item: dict) -> dict:
    """Mismo chequeo determinista del backend, aplicado igual a ambas fases.

    Entradas tomadas de la respuesta de la API (no del prompt): periodo efectivo
    (metadata.date_from/date_to), rango de fechas de los gráficos y nombres de las series
    graficadas (comparaciones).
    """
    common.add_backend_to_path()
    from app.analysis.economist_analyst import check_report

    fechas = [x for gr in g.get("graficos") or [] for x in (gr["fecha_min"], gr["fecha_max"]) if x]
    nombres: list[str] = []
    for gr in g.get("graficos") or []:
        for n in gr["series"]:
            if n and n not in nombres:
                nombres.append(n)
    es_comp = g.get("analysis_type") == "comparison"
    res = check_report(
        g["respuesta"],
        date_from=g.get("date_from") or "", date_to=g.get("date_to") or "",
        data_dates=fechas,
        series_labels=nombres if es_comp else [],
        n_sources=len(g.get("report_sources") or []),
    )
    pe = item.get("periodo_esperado") or None
    if pe:
        ref = check_report(g["respuesta"], date_from=pe["desde"], date_to=pe["hasta"])
        res["golden_years_outside"] = ref["years_outside"]
        res["golden_period_ok"] = ref["period_ok"]
    return res


def comparar(ruta_antes: Path, ruta_despues: Path) -> dict:
    import run_oe3
    from metrics import mean_ignoring_none

    cfg = load_config()
    seed, reps = int(cfg["semilla"]), int(cfg["oe3"]["bootstrap_reps"])
    A = json.loads(ruta_antes.read_text(encoding="utf-8"))
    D = json.loads(ruta_despues.read_text(encoding="utf-8"))
    items = {i["id"]: i for i in cargar_items()}
    ga = {g["id"]: g for g in A["resultados"]["generaciones"]}
    gd = {g["id"]: g for g in D["resultados"]["generaciones"]}
    scores: dict[tuple, dict] = {}
    for fase, R in (("antes", A), ("despues", D)):
        for p in R["resultados"]["puntajes"]:
            s = {c: p[c] for c in run_oe3.CRITERIOS}
            s["promedio_4"] = sum(s.values()) / 4
            scores[(p["id"], fase)] = s
    ids = sorted(i for i in items if (i, "antes") in scores and (i, "despues") in scores)
    crit = [*run_oe3.CRITERIOS, "promedio_4"]
    comp = {c: run_oe3._comparar_un_criterio(scores, ids, "despues", "antes", c, reps, seed) for c in crit}
    for c in crit:  # nombres explícitos (la función de run_oe3 usa A/B)
        comp[c]["media_despues"] = comp[c].pop("media_A")
        comp[c]["media_antes"] = comp[c].pop("media_B")
        comp[c]["gana_despues"] = comp[c].pop("gana_A")
        comp[c]["gana_antes"] = comp[c].pop("gana_B")
        comp[c]["nota_diferencia"] = "diferencia = despues - antes"

    por_tipo = {}
    for tipo in TIPOS:
        ids_t = [i for i in ids if items[i]["tipo"] == tipo]
        por_tipo[tipo] = {"n": len(ids_t), **{c: {
            "media_antes": mean_ignoring_none(scores[(i, "antes")][c] for i in ids_t),
            "media_despues": mean_ignoring_none(scores[(i, "despues")][c] for i in ids_t)}
            for c in crit}}

    chequeos = {}
    for fase, gs in (("antes", ga), ("despues", gd)):
        filas = []
        for iid in sorted(items):
            g = gs.get(iid)
            if not g or not (g.get("respuesta") or "").strip():
                continue
            ch = _chequeo_offline(g, items[iid])
            filas.append({"id": iid, "tipo": items[iid]["tipo"], "analysis_type": g.get("analysis_type"),
                          "n_citas": len(_CITA_RE.findall(g["respuesta"])), **ch})
        comp_rows = [f for f in filas if f["comparison_ok"] is not None]
        gold_rows = [f for f in filas if "golden_period_ok" in f]
        chequeos[fase] = {
            "n_informes": len(filas),
            "proporcion_con_citas": (sum(f["n_citas"] > 0 for f in filas) / len(filas)) if filas else None,
            "citas_media": mean_ignoring_none(f["n_citas"] for f in filas),
            "periodo_fuera_de_rango": sum(not f["period_ok"] for f in filas),
            "tasa_periodo_fuera_de_rango": (sum(not f["period_ok"] for f in filas) / len(filas)) if filas else None,
            "n_comparaciones_graficadas": len(comp_rows),
            "comparacion_omite_serie": sum(not f["comparison_ok"] for f in comp_rows),
            "tasa_comparacion_omite_serie": (sum(not f["comparison_ok"] for f in comp_rows) / len(comp_rows))
            if comp_rows else None,
            "n_con_periodo_golden": len(gold_rows),
            "fuera_periodo_golden": sum(not f["golden_period_ok"] for f in gold_rows),
            "citas_invalidas": sum(len(f["invalid_citations"]) for f in filas),
            "por_informe": filas,
        }
    cambio_contexto = {
        "series_iguales": sum(ga[i].get("series_codes") == gd[i].get("series_codes") for i in ids),
        "periodo_igual": sum((ga[i].get("date_from"), ga[i].get("date_to"))
                             == (gd[i].get("date_from"), gd[i].get("date_to")) for i in ids),
        "n": len(ids),
    }
    longitudes = {f: {"palabras_media": mean_ignoring_none(len(g["respuesta"].split()) for g in gs.values()
                                                            if g["respuesta"])}
                  for f, gs in (("antes", ga), ("despues", gd))}
    fuentes = [len(g.get("report_sources") or []) for g in gd.values() if g["respuesta"]]
    return {
        "archivos": {"antes": ruta_antes.name, "despues": ruta_despues.name},
        "commits": {"antes": A["procedencia"]["git"]["commit_corto"],
                    "despues": D["procedencia"]["git"]["commit_corto"]},
        "conjunto": "DESARROLLO (golden set v1: canonica + regional + comparacion)",
        "n_pares": len(ids), "ids": ids,
        "comparacion_pareada": comp, "por_tipo": por_tipo, "chequeos": chequeos,
        "fuentes_del_informe_despues": {"media": mean_ignoring_none(fuentes),
                                        "informes_con_fuentes": sum(f > 0 for f in fuentes)},
        "entradas_identicas_entre_fases": cambio_contexto,
        "longitudes": longitudes,
        "costo": {"antes": A["procedencia"].get("costo"), "despues": D["procedencia"].get("costo")},
    }


def _fmt(v, d=2):
    return "—" if v is None else f"{v:.{d}f}"


def resumen_md(res: dict) -> str:
    etiquetas = {"fidelidad": "Fidelidad", "relevancia": "Relevancia",
                 "adecuacion_perfil": "Adecuación al perfil", "prudencia": "Prudencia",
                 "promedio_4": "Promedio 4 criterios"}
    L = [
        "# Informe del analista con RAG — antes vs. después (DESARROLLO)",
        "",
        "> **Conjunto de DESARROLLO** (golden set v1, tipos canónica/regional/comparación). "
        "No es el test reservado de la tesis (golden set v2).",
        "",
        f"- Archivos: `{res['archivos']['antes']}` (antes, commit {res['commits']['antes']}) y "
        f"`{res['archivos']['despues']}` (después, commit {res['commits']['despues']}).",
        f"- Pares evaluados: {res['n_pares']}. Juez gpt-4o (rúbrica `rubric.md`, código de `run_oe3.py`, "
        "condición INF), temperatura 0, seed 42; IC 95 % bootstrap (10 000 réplicas) de la diferencia "
        "pareada; Wilcoxon de rangos con signo (bilateral).",
        f"- Entradas idénticas entre fases (cachés de planificador, DuckDuckGo y BCRPData): series "
        f"{res['entradas_identicas_entre_fases']['series_iguales']}/{res['n_pares']}, periodo "
        f"{res['entradas_identicas_entre_fases']['periodo_igual']}/{res['n_pares']}.",
        "",
        "## Puntajes del juez (1–5)",
        "",
        "| Criterio | Antes | Después | Diferencia | IC 95 % | Wilcoxon p | gana después / empate / gana antes |",
        "|---|---|---|---|---|---|---|",
    ]
    for c, nom in etiquetas.items():
        r = res["comparacion_pareada"][c]
        ic = r["ic95_bootstrap_diferencia"]
        L.append(f"| {nom} | {_fmt(r['media_antes'])} | {_fmt(r['media_despues'])} | "
                 f"{r['diferencia_media']:+.2f} | [{ic[0]:+.2f}, {ic[1]:+.2f}] | "
                 f"{_fmt(r['wilcoxon'].get('p_valor'), 3)} | "
                 f"{r['gana_despues']} / {r['empate']} / {r['gana_antes']} |")
    L += ["", "## Por tipo de consulta (medias antes → después)", "",
          "| Tipo | n | Fidelidad | Relevancia | Adecuación | Prudencia |", "|---|---|---|---|---|---|"]
    for t, r in res["por_tipo"].items():
        celdas = " | ".join(f"{_fmt(r[c]['media_antes'])} → {_fmt(r[c]['media_despues'])}"
                            for c in ("fidelidad", "relevancia", "adecuacion_perfil", "prudencia"))
        L.append(f"| {t} | {r['n']} | {celdas} |")
    ca, cd = res["chequeos"]["antes"], res["chequeos"]["despues"]

    def pct(x):
        return "—" if x is None else f"{100 * x:.0f} %"

    L += ["", "## Chequeos deterministas (mismo chequeo aplicado a ambas fases)", "",
          "| Indicador | Antes | Después |", "|---|---|---|",
          f"| Informes con citas [n] | {pct(ca['proporcion_con_citas'])} | {pct(cd['proporcion_con_citas'])} |",
          f"| Citas por informe (media) | {_fmt(ca['citas_media'])} | {_fmt(cd['citas_media'])} |",
          f"| Citas a números inexistentes | {ca['citas_invalidas']} | {cd['citas_invalidas']} |",
          f"| Menciona años fuera del periodo graficado | {ca['periodo_fuera_de_rango']}/{ca['n_informes']} "
          f"({pct(ca['tasa_periodo_fuera_de_rango'])}) | {cd['periodo_fuera_de_rango']}/{cd['n_informes']} "
          f"({pct(cd['tasa_periodo_fuera_de_rango'])}) |",
          f"| Menciona años fuera del periodo esperado (golden) | {ca['fuera_periodo_golden']}/{ca['n_con_periodo_golden']} "
          f"| {cd['fuera_periodo_golden']}/{cd['n_con_periodo_golden']} |",
          f"| Comparación que omite una serie graficada | {ca['comparacion_omite_serie']}/{ca['n_comparaciones_graficadas']} "
          f"({pct(ca['tasa_comparacion_omite_serie'])}) | {cd['comparacion_omite_serie']}/{cd['n_comparaciones_graficadas']} "
          f"({pct(cd['tasa_comparacion_omite_serie'])}) |",
          "", f"Fuentes del informe (después): media {_fmt(res['fuentes_del_informe_despues']['media'])} por informe; "
          f"{res['fuentes_del_informe_despues']['informes_con_fuentes']} informes con al menos una fuente.",
          "", f"Longitud media (palabras): antes {_fmt(res['longitudes']['antes']['palabras_media'], 0)}, "
          f"después {_fmt(res['longitudes']['despues']['palabras_media'], 0)}.", ""]
    ga = (res["costo"]["antes"] or {}).get("gasto_estimado_usd") or 0
    gd = (res["costo"]["despues"] or {}).get("gasto_estimado_usd") or 0
    L += [f"Gasto estimado (precio de lista): antes {ga:.4f} USD, después {gd:.4f} USD, total {ga + gd:.4f} USD.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main_cli() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fase", choices=["antes", "despues", "comparar"], required=True)
    ap.add_argument("--presupuesto", type=float, default=0.25)
    ap.add_argument("--solo-generar", action="store_true", help="genera y proyecta el costo del juez sin juzgar")
    ap.add_argument("--antes")
    ap.add_argument("--despues")
    ap.add_argument("--cache-dir", help="directorio de cachés (por defecto evaluation/.cache)")
    ap.add_argument("--resultados-dir", help="directorio de resultados (por defecto evaluation/results)")
    a = ap.parse_args()
    if a.cache_dir:
        _DIRS["cache"] = Path(a.cache_dir).resolve()
    if a.resultados_dir:
        destino = Path(a.resultados_dir).resolve()
        destino.mkdir(parents=True, exist_ok=True)
        common.results_dir = lambda: destino

    if a.fase == "comparar":
        common.add_backend_to_path()
        ra, rd = eval_path(*a.antes.split("/")), eval_path(*a.despues.split("/"))
        res = comparar(ra, rd)
        prov = common.provenance(corpus={"nota": "comparación offline; ver procedencia de cada fase"},
                                 extra={"script": "informe_rag_dev.py", "fase": "comparar",
                                        "golden_set_ruta": GOLDEN_REL,
                                        "golden_set_sha256": file_sha256(eval_path(*GOLDEN_REL.split("/")))})
        paths = common.save_results(f"{PREFIJO}_comparacion", res, prov=prov)
        md = paths["json"].with_suffix(".md")
        md.write_text(resumen_md(res), encoding="utf-8")
        print(json.dumps({"archivos": [str(paths["json"]), str(md)]}, ensure_ascii=False, indent=2))
        return 0

    # Proveedor web gratuito y determinista vía caché; se fija ANTES de cargar el .env.
    os.environ["WEB_CONTEXT_PROVIDER"] = "ddg"
    os.environ["WEB_CONTEXT_ENABLED"] = "true"
    estado = common.init_backend(db=True)
    if not estado.get("bd") or not estado.get("openai"):
        print(f"Falta BD u OpenAI (bd={estado.get('bd')}, openai={estado.get('openai')}); no se ejecuta.")
        return 2
    cfg = load_config()
    corpus = common.corpus_fingerprint()
    tracker = CostTracker(budget_usd=a.presupuesto, prices=cfg["precios_usd_por_millon"])
    instalar_interceptores(tracker, _cache("chat"))
    t0 = time.time()
    error = None
    try:
        res = asyncio.run(correr_fase(a.fase, tracker, a.solo_generar))
    except PresupuestoExcedido as exc:
        res, error = {}, f"PresupuestoExcedido: {exc}"
    prov = common.provenance(corpus=corpus, extra={
        "script": "informe_rag_dev.py", "fase": a.fase,
        "conjunto": "DESARROLLO: golden set v1 (no se usa el v2)",
        "golden_set_ruta": GOLDEN_REL,
        "golden_set_sha256": file_sha256(eval_path(*GOLDEN_REL.split("/"))),
        "web_context_provider": "ddg (resultados cacheados por consulta)",
        "modelo_generador_plataforma_env": os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
        "versiones_modelo_devueltas_por_api": {k: sorted(x for x in v if x) for k, v in _VERSIONES.items()},
        "costo": tracker.summary(),
        "tokens_entrada_en_cache_openai": dict(_CACHE_TOKENS),
        "sha256_fuentes": {r: file_sha256(common.BACKEND_DIR / r) for r in (
            "main.py", "app/analysis/economist_analyst.py", "app/analysis/rag.py")},
        "rubric_sha256": file_sha256(eval_path("rubric.md")),
        "run_oe3_sha256": file_sha256(eval_path("run_oe3.py")),
        "script_sha256": file_sha256(Path(__file__).resolve()),
        "solo_generar": a.solo_generar,
        # 0/false = informe sin RAG (solicitud idéntica a d1f9077; ver tests/test_informe_rag.py)
        "ECONOMIST_REPORT_RAG": os.getenv("ECONOMIST_REPORT_RAG", "(no definido: activo si existe)"),
        "cache_dir": str(_DIRS["cache"] or eval_path(cfg["rutas"]["cache"])),
        "duracion_s": round(time.time() - t0, 1),
        "error": error,
    })
    nombre = f"{PREFIJO}_{a.fase}" + ("_borrador" if a.solo_generar else "")
    paths = common.save_results(nombre, res, prov=prov, rows=res.get("puntajes") or None)
    print(json.dumps({"costo": tracker.summary(), "cache_openai": _CACHE_TOKENS,
                      "archivos": {k: str(v) for k, v in paths.items()}, "error": error},
                     ensure_ascii=False, indent=2))
    return 1 if error else 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
