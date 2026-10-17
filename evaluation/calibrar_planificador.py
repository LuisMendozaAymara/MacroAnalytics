"""Calibración del planificador NLQ (OE2/OE4) con el golden set v1 — datos de DESARROLLO.

Regla de la tesis: este script SOLO lee ``data/golden_set.jsonl`` (v1, 70 instancias, que
pasan a ser íntegramente datos de desarrollo). El conjunto de prueba retenido
(``golden_set_v2.jsonl``) NO se abre aquí: la ruta está fijada y se verifica al cargar.

Qué hace: ejecuta cada instancia por el MISMO camino que ``POST /query``
(``main.nl_query``: planificador + datos BCRPData + gráficos) dentro de este proceso y
registra, por instancia:

- tipo de salida (``result`` / ``clarification`` / ``out_of_domain`` / error HTTP) frente al
  ``comportamiento_esperado``;
- si la primera serie del plan está entre las ``series_relevantes``;
- si el periodo coincide con ``periodo_esperado``;
- el código HTTP y los códigos duplicados del plan.

Para no gastar ni escribir en la BD de producción:
- el informe del economista y el contexto web se sustituyen por stubs (no se evalúan aquí);
- ``register_query``, ``log_event`` y ``save_rag_log`` se anulan dentro del proceso;
- cada llamada a OpenAI (chat y embeddings) pasa por una caché en disco
  (``.cache/calibracion_planificador_llm.sqlite``) y por un ``CostTracker`` con tope
  acumulado de 0,25 USD (libro ``.cache/gasto_calibracion_planificador.json``).

Uso (desde la raíz del repositorio):
    python evaluation/calibrar_planificador.py ejecutar --etiqueta antes
    python evaluation/calibrar_planificador.py ejecutar --etiqueta despues [--solo can_04 typ_07]
    python evaluation/calibrar_planificador.py comparar results/A.json results/B.json

Salida: ``results/calibracion_planificador_<etiqueta>_<fecha>_<commit>.json|csv`` y, al
comparar, ``results/calibracion_planificador_comparacion_<fecha>_<commit>.json|md``.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

GOLDEN_V1 = common.eval_path("data", "golden_set.jsonl")
PRESUPUESTO_USD = 0.25
LIBRO = common.eval_path(".cache", "gasto_calibracion_planificador.json")
USUARIO = "eval_calibracion"
# Trazas que la plataforma habría escrito (user_queries / rag_query_logs), por session_id.
TRAZAS: list[dict] = []
KIND_ESPERADO = {"responder": "result", "aclarar": "clarification", "negarse": "out_of_domain"}


# ---------------------------------------------------------------------------
# Golden set v1 (solo desarrollo)
# ---------------------------------------------------------------------------

def cargar_v1() -> list[dict]:
    assert GOLDEN_V1.name == "golden_set.jsonl", "Solo se permite el golden set v1."
    items = [json.loads(l) for l in GOLDEN_V1.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(items) == 70, f"Se esperaban 70 instancias v1, hay {len(items)}"
    return items


# ---------------------------------------------------------------------------
# Gasto e interceptor de OpenAI (caché + tope)
# ---------------------------------------------------------------------------

def gasto_previo() -> float:
    try:
        return float(json.loads(LIBRO.read_text(encoding="utf-8"))["usd"])
    except (FileNotFoundError, KeyError, ValueError):
        return 0.0


def guardar_gasto(total: float, detalle: dict) -> None:
    LIBRO.parent.mkdir(parents=True, exist_ok=True)
    LIBRO.write_text(json.dumps({"usd": round(total, 6), "ultimo": detalle}, ensure_ascii=False,
                                indent=2), encoding="utf-8")


def _precio_modelo(model: str, prices: dict) -> str:
    if model in prices:
        return model
    for k in sorted(prices, key=len, reverse=True):
        if model.startswith(k):
            return k
    raise KeyError(f"Sin precio para {model!r} en config.yaml")


def instalar_interceptor(tracker: common.CostTracker) -> dict:
    """Envuelve chat.completions.create y embeddings.create del cliente del backend."""
    from app.nlq import llm_orchestrator as orch

    stats = {"chat_llamadas": 0, "chat_cache": 0, "emb_llamadas": 0, "emb_cache": 0}
    if not orch.is_openai_available():
        return stats
    client = orch.get_openai_client()
    cache = common.DiskCache("calibracion_planificador_llm")
    chat_orig = client.chat.completions.create
    emb_orig = client.embeddings.create

    async def chat(**kw: Any):
        key = cache.make_key("chat", kw.get("model"), kw.get("messages"), kw.get("temperature"),
                             kw.get("max_tokens"), kw.get("response_format"))
        hit = cache.get(key)
        if hit is not None:
            stats["chat_cache"] += 1
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=hit["content"]))],
                usage=SimpleNamespace(**hit["usage"]),
            )
        model = _precio_modelo(str(kw.get("model")), tracker.prices)
        est_in = sum(len(str(m.get("content", ""))) for m in kw.get("messages", [])) // 3
        tracker.ensure_can_spend(model, est_in, int(kw.get("max_tokens") or 900))
        resp = await chat_orig(**kw)
        u = resp.usage
        usage = {"prompt_tokens": int(u.prompt_tokens or 0),
                 "completion_tokens": int(u.completion_tokens or 0),
                 "total_tokens": int(u.total_tokens or 0)}
        tracker.register(model, usage["prompt_tokens"], usage["completion_tokens"], "chat")
        stats["chat_llamadas"] += 1
        cache.set(key, {"content": resp.choices[0].message.content or "{}", "usage": usage})
        return resp

    async def embeddings(**kw: Any):
        key = cache.make_key("emb", kw.get("model"), kw.get("input"), kw.get("dimensions"))
        hit = cache.get(key)
        if hit is not None:
            stats["emb_cache"] += 1
            return SimpleNamespace(
                data=[SimpleNamespace(embedding=v) for v in hit["vecs"]],
                usage=SimpleNamespace(prompt_tokens=hit["tokens"], total_tokens=hit["tokens"]),
            )
        model = _precio_modelo(str(kw.get("model")), tracker.prices)
        resp = await emb_orig(**kw)
        tokens = int(getattr(resp.usage, "total_tokens", 0) or 0)
        tracker.register(model, tokens, 0, "embedding")
        stats["emb_llamadas"] += 1
        cache.set(key, {"vecs": [list(d.embedding) for d in resp.data], "tokens": tokens})
        return resp

    async def bloqueado(**_kw: Any):
        raise RuntimeError("API Responses bloqueada durante la calibración.")

    client.chat.completions.create = chat
    client.embeddings.create = embeddings
    try:
        client.responses.create = bloqueado
    except Exception:
        pass
    return stats


# ---------------------------------------------------------------------------
# Stubs: sin informe del economista, sin web y sin escrituras en la BD
# ---------------------------------------------------------------------------

def precargar_backend() -> list[str]:
    """Importa de entrada todos los módulos del backend usados por /query.

    Muchos imports del planificador son perezosos (dentro de funciones): precargarlos fija
    el código de la corrida al momento de arrancar, aunque se editen archivos durante ella.
    """
    import importlib
    import pkgutil

    import app

    cargados = []
    for paquete in ("app.nlq", "app.bcrp", "app.catalog", "app.analysis", "app.charts",
                    "app.admin", "app.tracking"):
        mod = importlib.import_module(paquete)
        for info in pkgutil.iter_modules(mod.__path__, prefix=f"{paquete}."):
            try:
                importlib.import_module(info.name)
                cargados.append(info.name)
            except Exception:
                pass
    del app
    return cargados


def instalar_stubs(capturas: dict) -> Any:
    precargar_backend()
    import main
    import app.admin.event_log as event_log
    import app.admin.rag_log as rag_log
    import app.tracking.query_tracker as tracker_mod
    from app.analysis.web_context import WebContextBundle

    vacio = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0}

    async def economista(**_kw):
        return "(informe omitido en la calibración)", False, dict(vacio)

    async def economista_informe(**_kw):
        from app.analysis.economist_analyst import EconomistReport
        return EconomistReport(text="(informe omitido en la calibración)", used_llm=False,
                               usage=dict(vacio))

    async def web(*_a, **_kw):
        return WebContextBundle()

    async def nada(*_a, **_kw):
        return None

    async def registrar(*_a, **kw):
        TRAZAS.append({"tabla": "user_queries", **{
            k: kw.get(k) for k in ("analysis_type", "success", "session_id", "error_message")}})

    async def registrar_rag(*_a, **kw):
        TRAZAS.append({"tabla": "rag_query_logs", "source": kw.get("source"),
                       "session_id": kw.get("session_id")})

    main.generate_economist_analysis = economista
    main.generate_economist_report = economista_informe
    main.generate_overview_analysis = economista
    main.fetch_web_context = web
    main.log_event = nada
    main.register_query = registrar
    tracker_mod.register_query = registrar
    event_log.log_event = nada
    rag_log.save_rag_log = registrar_rag

    plan_orig = main.plan_query

    async def plan(*a, **kw):
        out = await plan_orig(*a, **kw)
        capturas["plan"] = out
        return out

    main.plan_query = plan
    return main


# ---------------------------------------------------------------------------
# Ejecución
# ---------------------------------------------------------------------------

def _periodo_ok(esperado: Optional[dict], desde: Optional[str], hasta: Optional[str]) -> Optional[bool]:
    if not esperado:
        return None
    if not desde:
        return False
    ok = desde[:7] == esperado["desde"]
    if esperado.get("hasta"):
        ok = ok and (hasta or "")[:7] == esperado["hasta"]
    return ok


async def _una(main, item: dict, capturas: dict) -> dict:
    from fastapi import HTTPException

    capturas.clear()
    req = main.NLQueryRequest(query_text=item["texto"], session_id=f"calib-{item['id']}",
                              audience_level=item["perfil"])
    t0 = time.monotonic()
    status, payload, detalle = 200, {}, None
    try:
        payload = await main.nl_query(req, username=USUARIO)
    except HTTPException as exc:
        status, detalle = exc.status_code, str(exc.detail)
    except Exception as exc:  # se registra, no se oculta
        status, detalle = 500, f"{type(exc).__name__}: {exc}"
    latencia = round(time.monotonic() - t0, 2)

    plan = capturas.get("plan")
    plan_series = list(getattr(plan, "series", []) or [])
    if not plan_series and getattr(plan, "options", None):
        plan_series = [c for o in plan.options for c in o.series]
    meta = (payload or {}).get("metadata") or {}
    kind = (payload or {}).get("kind") if status == 200 else f"http_{status}"
    series_resp = list(meta.get("series_codes") or [])
    rel = common.relevance_map(item)
    top1 = series_resp[0] if series_resp else (plan_series[0] if plan_series else None)
    desde = meta.get("date_from") or getattr(plan, "date_from", None)
    hasta = meta.get("date_to") or getattr(plan, "date_to", None)
    esperado = KIND_ESPERADO[item["comportamiento_esperado"]]
    return {
        "id": item["id"],
        "tipo": item["tipo"],
        "texto": item["texto"],
        "esperado": esperado,
        "obtenido": kind,
        "comportamiento_ok": kind == esperado,
        "http": status,
        "detalle": (detalle or "")[:200] or None,
        "plan_tipo": type(plan).__name__ if plan is not None else None,
        "plan_series": plan_series,
        "plan_duplicados": len(plan_series) - len(set(plan_series)),
        "plan_desde": getattr(plan, "date_from", None),
        "plan_hasta": getattr(plan, "date_to", None),
        "plan_used_llm": getattr(plan, "used_llm", None),
        "series_respuesta": series_resp,
        "top1": top1,
        "top1_grado": rel.get(top1, 0) if top1 else None,
        "top1_relevante": (top1 in rel) if (rel and top1) else None,
        "periodo_esperado": item["periodo_esperado"],
        "desde": desde,
        "hasta": hasta,
        "periodo_ok": _periodo_ok(item["periodo_esperado"], desde, hasta),
        "nota_periodo": meta.get("period_note"),
        "registros_traza": [],  # se completa al final por session_id
        "latencia_s": latencia,
    }


def resumen(filas: list[dict]) -> dict:
    def n(cond) -> int:
        return sum(1 for f in filas if cond(f))

    con_rel = [f for f in filas if f["top1_relevante"] is not None and f["esperado"] == "result"]
    con_per = [f for f in filas if f["periodo_ok"] is not None and f["obtenido"] == "result"]
    return {
        "n": len(filas),
        "comportamiento_ok": n(lambda f: f["comportamiento_ok"]),
        "http_200": n(lambda f: f["http"] == 200),
        "http_error": {f["id"]: f["http"] for f in filas if f["http"] != 200},
        "top1_relevante": f"{sum(1 for f in con_rel if f['top1_relevante'])}/{len(con_rel)}",
        "periodo_ok": f"{sum(1 for f in con_per if f['periodo_ok'])}/{len(con_per)}",
        "planes_con_duplicados": [f["id"] for f in filas if f["plan_duplicados"]],
        "sin_traza": [f["id"] for f in filas if f["http"] == 200 and not f["registros_traza"]],
        "fallos_comportamiento": {f["id"]: f"{f['esperado']}→{f['obtenido']}"
                                  for f in filas if not f["comportamiento_ok"]},
    }


def ejecutar(etiqueta: str, solo: Optional[list[str]]) -> None:
    # Commit del código evaluado: se fija ANTES de precargar el backend (los nombres de
    # archivo de resultados llevan el commit del momento de guardar).
    commit_codigo = common.git_info()
    estado = common.init_backend(db=True)
    items = cargar_v1()
    if solo:
        items = [i for i in items if i["id"] in solo]

    previo = gasto_previo()
    tracker = common.CostTracker(budget_usd=max(0.0, PRESUPUESTO_USD - previo),
                                 prices=common.load_config()["precios_usd_por_millon"])
    print(f"[calib] {len(items)} instancias; gasto previo {previo:.4f} USD "
          f"(tope {PRESUPUESTO_USD:.2f} USD)")

    capturas: dict = {}
    filas: list[dict] = []

    async def _todo():
        stats = instalar_interceptor(tracker)
        main = instalar_stubs(capturas)
        for item in items:
            try:
                fila = await _una(main, item, capturas)
            except common.PresupuestoExcedido as exc:
                print(f"[calib] presupuesto agotado: {exc}")
                break
            await asyncio.sleep(0.05)  # deja correr las tareas de registro en segundo plano
            fila["registros_traza"] = [
                {k: v for k, v in t.items() if k != "session_id"}
                for t in TRAZAS if t.get("session_id") == f"calib-{item['id']}"
            ]
            filas.append(fila)
            print(f"[calib] {fila['id']:7s} {fila['esperado']:>13s} → {fila['obtenido']:<14s} "
                  f"top1={fila['top1']} rel={fila['top1_relevante']} "
                  f"periodo={fila['periodo_ok']} {fila['desde']}..{fila['hasta']} "
                  f"({fila['latencia_s']}s)")
        return stats

    try:
        stats = common.run_async(_todo())
    finally:
        guardar_gasto(previo + tracker.total_usd, {"etiqueta": etiqueta, **tracker.summary()})

    res = {"etiqueta": etiqueta, "golden_set": str(GOLDEN_V1.name), "resumen": resumen(filas),
           "interceptor": stats, "gasto_corrida": tracker.summary(),
           "gasto_acumulado_usd": round(previo + tracker.total_usd, 6),
           "estado_backend": {k: v for k, v in estado.items() if k != "listo"},
           "filas": filas}
    prov = common.provenance(extra={"fase": "calibracion_planificador", "etiqueta": etiqueta,
                                    "git_codigo_evaluado": commit_codigo})
    filas_csv = [{k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
                  for k, v in f.items()} for f in filas]
    rutas = common.save_results(f"calibracion_planificador_{etiqueta}", res, rows=filas_csv,
                                prov=prov)
    print(json.dumps(res["resumen"], ensure_ascii=False, indent=1))
    print(f"[calib] gasto corrida {tracker.total_usd:.4f} USD; acumulado "
          f"{previo + tracker.total_usd:.4f} USD; {stats}")
    print({k: str(v) for k, v in rutas.items()})


# ---------------------------------------------------------------------------
# Comparación antes/después
# ---------------------------------------------------------------------------

def _filas(ruta: str) -> tuple[str, dict[str, dict]]:
    d = json.loads(Path(ruta).read_text(encoding="utf-8"))["resultados"]
    return d["etiqueta"], {f["id"]: f for f in d["filas"]}


def comparar(ruta_a: str, ruta_b: str) -> None:
    ea, a = _filas(ruta_a)
    eb, b = _filas(ruta_b)
    ids = [i["id"] for i in cargar_v1() if i["id"] in a or i["id"] in b]

    def celda(f: Optional[dict]) -> str:
        if not f:
            return "—"
        rel = {True: "✓", False: "✗", None: "·"}
        return (f"{f['obtenido']} · {f['top1'] or '—'}{rel[f['top1_relevante']]} · "
                f"per{rel[f['periodo_ok']]} · {f['http']}")

    lineas = [
        f"# Calibración del planificador (golden set v1, desarrollo): {ea} → {eb}",
        "",
        "Celda: salida · top-1 (✓ relevante / ✗ no / · n.a.) · periodo · HTTP",
        "",
        "| id | esperado | antes | después | cambio |",
        "|---|---|---|---|---|",
    ]
    cambios = []
    for i in ids:
        fa, fb = a.get(i), b.get(i)
        esp = (fa or fb)["esperado"]

        def puntos(f):
            if not f:
                return 0
            return (int(f["comportamiento_ok"]) + int(bool(f["top1_relevante"]))
                    + int(bool(f["periodo_ok"])) + int(f["http"] == 200))

        delta = puntos(fb) - puntos(fa)
        marca = "mejora" if delta > 0 else ("empeora" if delta < 0 else "")
        if marca:
            cambios.append((i, marca))
        lineas.append(f"| {i} | {esp} | {celda(fa)} | {celda(fb)} | {marca} |")

    ra = resumen(list(a.values()))
    rb = resumen(list(b.values()))
    lineas += ["", "## Resumen", "", "| métrica | antes | después |", "|---|---|---|"]
    for k in ("n", "comportamiento_ok", "http_200", "top1_relevante", "periodo_ok"):
        lineas.append(f"| {k} | {ra[k]} | {rb[k]} |")
    lineas.append(f"| planes con duplicados | {len(ra['planes_con_duplicados'])} | "
                  f"{len(rb['planes_con_duplicados'])} |")
    lineas.append(f"| errores HTTP | {ra['http_error']} | {rb['http_error']} |")
    md = "\n".join(lineas)
    print(md)
    data = {"antes": ruta_a, "despues": ruta_b, "resumen_antes": ra, "resumen_despues": rb,
            "cambios": dict(cambios)}
    rutas = common.save_results("calibracion_planificador_comparacion", data,
                                prov=common.provenance(extra={"fase": "calibracion_comparacion"}))
    md_path = Path(str(rutas["json"]).replace(".json", ".md"))
    md_path.write_text(md + "\n", encoding="utf-8")
    print({k: str(v) for k, v in rutas.items()}, md_path)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("ejecutar")
    e.add_argument("--etiqueta", required=True)
    e.add_argument("--solo", nargs="*")
    c = sub.add_parser("comparar")
    c.add_argument("antes")
    c.add_argument("despues")
    args = ap.parse_args()
    if args.cmd == "ejecutar":
        ejecutar(args.etiqueta, args.solo)
    else:
        comparar(args.antes, args.despues)


if __name__ == "__main__":
    main()
