"""PASO 6 — Medidas del sistema: latencia, tokens/costo y comportamiento sin proveedor de IA.

Uso (desde la raíz del repositorio, después de run_oe4.py):
    env\\Scripts\\python.exe evaluation/run_system.py

1. Latencia (media, p50, p95) por tipo de consulta:
   - cliente: tiempo de pared de cada POST /query de run_oe4.py (incluye red local y
     concurrencia con otros procesos que usen el backend);
   - servidor: ``user_queries.execution_ms`` de esas mismas consultas (por ``session_id``);
   - recuperación: ``rag_query_logs.embed_ms`` / ``search_ms`` (por ``session_id``) y, como
     contexto, de todo el historial de la tabla por ``source``.
   Lectura de la BD en transacción READ ONLY.
2. Tokens y costo por consulta: ``metadata.openai_usage`` de cada respuesta, el costo que
   la propia plataforma registra (``user_queries.estimated_cost_usd``) y el costo estimado
   por el arnés incluyendo la búsqueda web de OpenAI (que la plataforma no contabiliza).
3. Caída del proveedor de IA (RNF03), simulada EN PROCESO y en subprocesos aislados, sin
   tocar backend/.env ni el servidor en ejecución:
   - ``sin_clave``: OPENAI_API_KEY vacía en el entorno del subproceso (dotenv no la
     sobrescribe) → is_openai_available() = False;
   - ``proveedor_caido``: clave presente pero OPENAI_BASE_URL apuntando a un puerto local
     cerrado (http://127.0.0.1:9/v1) → toda llamada a OpenAI falla con error de conexión.
   El subproceso llama a ``main.nl_query`` y ``answer_question`` directamente; se anulan
   (no-op) las escrituras de trazas (register_query, log_event, save_rag_log,
   log_web_search) para no contaminar la BD con la simulación.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
import metrics  # noqa: E402

CONSULTAS_CAIDA = ["can_01", "can_02", "cmp_01", "reg_02", "amb_01", "typ_04", "fdd_01"]
# Con --golden (v2) la muestra de caída se elige del split test con semilla de config.yaml:
# una instancia por tipo (canónica, regional, comparación, ambigua a responder, typo, fuera de
# dominio) = 6 consultas; los ids (no los textos) se registran en el resultado.
TIPOS_CAIDA = ["canonica", "regional", "comparacion", "ambigua", "typo", "fuera_de_dominio"]


def consultas_caida(golden_ruta: Optional[Path]) -> list[str]:
    if not golden_ruta:
        return CONSULTAS_CAIDA
    import random

    rng = random.Random(common.load_config()["semilla"])
    test = common.load_golden_set(split="test", path=golden_ruta)
    out = []
    for t in TIPOS_CAIDA:
        cand = sorted(i["id"] for i in test if i["tipo"] == t and (
            t != "ambigua" or i["comportamiento_esperado"] == "responder"))
        out.append(rng.choice(cand))
    return out
PREGUNTA_ASISTENTE = "¿Qué es la inflación subyacente?"
ESCENARIOS = {
    "sin_clave": {"OPENAI_API_KEY": ""},
    # El SDK de OpenAI mantiene sus reintentos por defecto (2) como en producción.
    "proveedor_caido": {"OPENAI_BASE_URL": "http://127.0.0.1:9/v1"},
}


def _stats(vals: list[float]) -> dict:
    v = [float(x) for x in vals if x is not None]
    if not v:
        return {"n": 0, "media": None, "p50": None, "p95": None}
    return {"n": len(v), "media": round(sum(v) / len(v), 6), "p50": round(metrics.p50(v), 6),
            "p95": round(metrics.p95(v), 6), "min": round(min(v), 6), "max": round(max(v), 6)}


# ---------------------------------------------------------------------------
# Subproceso: simulación de caída
# ---------------------------------------------------------------------------

def hijo_caida(escenario: str, salida: Path, golden_ruta: Optional[Path] = None) -> None:
    for k, v in ESCENARIOS[escenario].items():
        os.environ[k] = v           # antes de cargar .env: dotenv no sobrescribe
    estado = common.init_backend(db=True)
    import app.core.db as dbmod  # noqa: F401
    import main as backend_main
    import app.admin.rag_log as rag_log
    import app.admin.web_search_log as wsl
    from fastapi import HTTPException
    from app.analysis.rag import is_rag_available
    from app.nlq.llm_orchestrator import is_openai_available

    async def _noop(*a, **k):
        return None

    backend_main.register_query = _noop
    backend_main.log_event = _noop
    rag_log.save_rag_log = _noop
    wsl.log_web_search = _noop

    golden = {i["id"]: i for i in common.load_golden_set(path=golden_ruta)}
    ids_caida = consultas_caida(golden_ruta)
    out: dict[str, Any] = {
        "escenario": escenario,
        "consultas_ids": ids_caida,
        "proveedor_web": os.getenv("WEB_CONTEXT_PROVIDER") or "openai (por defecto del backend)",
        "is_openai_available": is_openai_available(),
        "is_rag_available": is_rag_available(),
        "bd": estado.get("bd"),
        "consultas": [],
    }

    async def correr():
        for cid in ids_caida:
            it = golden[cid]
            req = backend_main.NLQueryRequest(query_text=it["texto"], session_id=f"eval-caida-{escenario}",
                                              audience_level=it["perfil"])
            t0 = time.monotonic()
            fila: dict[str, Any] = {"id": cid, "tipo": it["tipo"], "texto": it["texto"],
                                    "perfil": it["perfil"]}
            try:
                payload = await backend_main.nl_query(req, username="eval_caida")
                meta = payload.get("metadata") or {}
                fila.update(
                    estado=200, kind=payload.get("kind"), n_graficos=len(payload.get("charts") or []),
                    tipos_grafico=[c["chart_type"] for c in payload.get("charts") or []],
                    analysis_type=meta.get("analysis_type"), series=meta.get("series_codes"),
                    orchestrator_used_llm=meta.get("orchestrator_used_llm"),
                    economist_used_llm=meta.get("economist_used_llm"),
                    confianza=meta.get("confidence"),
                    planner_explanation=meta.get("planner_explanation"),
                    web_context_used=meta.get("web_context_used"),
                    web_fuentes=len(meta.get("web_sources") or []),
                    openai_usage=meta.get("openai_usage"),
                    fuente=meta.get("source"),
                    informe_inicio=(payload.get("economist_analysis") or "")[:400],
                )
            except HTTPException as exc:
                fila.update(estado=exc.status_code, detalle=str(exc.detail)[:400], n_graficos=0)
            except Exception as exc:  # noqa: BLE001
                fila.update(estado="excepcion", detalle=f"{type(exc).__name__}: {exc}"[:400], n_graficos=0)
            fila["latencia_s"] = round(time.monotonic() - t0, 3)
            out["consultas"].append(fila)
        # Asistente educativo (/ask)
        from app.analysis.assistant import answer_question
        t0 = time.monotonic()
        try:
            a = await answer_question(PREGUNTA_ASISTENTE, level="estudiante")
            out["asistente"] = {"estado": "ok", "used_llm": a.get("used_llm"),
                                "rag_used": a.get("rag_used"), "claves": sorted(a),
                                "respuesta_inicio": str(a.get("answer"))[:300]}
        except Exception as exc:  # noqa: BLE001
            out["asistente"] = {"estado": "excepcion", "detalle": f"{type(exc).__name__}: {exc}"[:300]}
        out["asistente"]["latencia_s"] = round(time.monotonic() - t0, 3)

    asyncio.run(correr())
    salida.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def simular_caidas(golden_ruta: Optional[Path] = None) -> dict:
    res = {}
    tmp = common.eval_path(".cache")
    for esc in ESCENARIOS:
        salida = tmp / f"caida_{esc}.json"
        if salida.exists():
            salida.unlink()
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        t0 = time.monotonic()
        p = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "_hijo", "--escenario", esc,
             "--salida", str(salida)] + (["--golden", str(golden_ruta)] if golden_ruta else []),
            cwd=str(common.BACKEND_DIR), env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=1800,
        )
        r = json.loads(salida.read_text(encoding="utf-8")) if salida.exists() else {}
        r["codigo_salida"] = p.returncode
        r["duracion_s"] = round(time.monotonic() - t0, 1)
        # Avisos del backend (sin secretos: runtime_log solo imprime mensajes de estado).
        r["avisos_backend"] = [l for l in (p.stdout + "\n" + p.stderr).splitlines()
                               if any(t in l for t in ("OpenAI", "Usando", "fallback", "Error", "DuckDuckGo",
                                                       "web", "RAG"))][:40]
        res[esc] = r
    return res


def resumen_caida(res: dict, oe4_por_id: dict) -> dict:
    out = {}
    for esc, r in res.items():
        cs = r.get("consultas") or []
        dom = [c for c in cs if c["tipo"] != "fuera_de_dominio"]
        out[esc] = {
            "is_openai_available": r.get("is_openai_available"),
            "is_rag_available": r.get("is_rag_available"),
            "consultas_en_dominio": len(dom),
            "con_resultado": sum(1 for c in dom if c.get("estado") == 200),
            "con_3_a_6_graficos": sum(1 for c in dom if 3 <= (c.get("n_graficos") or 0) <= 6),
            "planificador_por_reglas": sum(1 for c in dom if c.get("estado") == 200 and c.get("orchestrator_used_llm") is False),
            "informe_local_sin_llm": sum(1 for c in dom if c.get("estado") == 200 and c.get("economist_used_llm") is False),
            "web_con_respaldo_ddg": sum(1 for c in dom if c.get("web_fuentes")),
            "tokens_openai_reportados": sum(int(((c.get("openai_usage") or {}).get("total_tokens") or 0)) for c in dom),
            "misma_serie_principal_que_con_ia": sum(
                1 for c in dom if c.get("series") and oe4_por_id.get(c["id"], {}).get("series")
                and c["series"][0] == oe4_por_id[c["id"]]["series"][0]),
            "comparables_con_ia": sum(1 for c in dom if oe4_por_id.get(c["id"], {}).get("series")),
            "latencia": _stats([c["latencia_s"] for c in dom if c.get("estado") == 200]),
            "fuera_de_dominio": [{k: c.get(k) for k in ("id", "estado", "kind", "n_graficos", "series", "detalle")}
                                 for c in cs if c["tipo"] == "fuera_de_dominio"],
            "asistente": r.get("asistente"),
            "codigo_salida_subproceso": r.get("codigo_salida"),
        }
    return out


# ---------------------------------------------------------------------------
# Latencias, tokens y costos
# ---------------------------------------------------------------------------

def leer_bd(session_ids: list[str]) -> dict:
    common.init_backend(db=True)
    import app.core.db as dbmod
    from sqlalchemy import bindparam, text

    async def _q():
        async with dbmod.engine.connect() as c:
            await c.execute(text("SET TRANSACTION READ ONLY"))
            q1 = text("SELECT session_id, source, embed_ms, search_ms, llm_ms FROM rag_query_logs "
                      "WHERE session_id IN :s").bindparams(bindparam("s", expanding=True))
            rag = (await c.execute(q1, {"s": session_ids})).mappings().all()
            q2 = text("SELECT session_id, execution_ms, tokens_total, estimated_cost_usd, chart_count, "
                      "web_context_used FROM user_queries WHERE session_id IN :s").bindparams(
                bindparam("s", expanding=True))
            uq = (await c.execute(q2, {"s": session_ids})).mappings().all()
            hist = (await c.execute(text(
                "SELECT source, embed_ms, search_ms, llm_ms, tokens_total, estimated_cost_usd "
                "FROM rag_query_logs"))).mappings().all()
            await c.rollback()
            return [dict(x) for x in rag], [dict(x) for x in uq], [dict(x) for x in hist]

    rag, uq, hist = common.run_async(_q())
    return {"rag": rag, "uq": uq, "hist": hist}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("modo", nargs="?", default="todo", choices=["todo", "_hijo"])
    ap.add_argument("--escenario")
    ap.add_argument("--salida", type=Path)
    ap.add_argument("--golden", type=Path, default=None, help="ruta del golden set (p. ej. data/golden_set_v2.jsonl)")
    ap.add_argument("--libro", default=None, help="libro de gasto en .cache/ (el mismo de run_oe4)")
    ap.add_argument("--sufijo", default="", help="sufijo para los nombres de resultados")
    a = ap.parse_args()
    golden_ruta = None
    if a.golden:
        g = a.golden if a.golden.is_absolute() else common.eval_path(str(a.golden))
        golden_ruta = g if g.is_file() else a.golden.resolve()
    if a.modo == "_hijo":
        hijo_caida(a.escenario, a.salida, golden_ruta)
        return

    import run_oe4
    from run_oe4 import WEB_SEARCH_USD, leer_libro, registros_combinados

    run_oe4.GOLDEN_RUTA = golden_ruta
    if a.libro:
        run_oe4.LIBRO_GASTO = common.eval_path(".cache", a.libro)
    registros, archivos = registros_combinados("test")
    modos = sorted({json.loads((common.results_dir() / f).read_text(encoding="utf-8"))["resultados"].get(
        "modo_ejecucion") or "POST /query (HTTP)" for f in archivos})
    proveedores = sorted({json.loads((common.results_dir() / f).read_text(encoding="utf-8"))["resultados"].get(
        "proveedor_web") or "openai (por defecto del backend)" for f in archivos})
    web_openai = any(p.startswith("openai") for p in proveedores)
    ejec = [r for r in registros if r.get("estado") == "ejecutada"]
    sid_a_reg = {r["session_id"]: r for r in ejec}
    bd = leer_bd(list(sid_a_reg))

    uq_por_sid = {x["session_id"]: x for x in bd["uq"]}
    rag_por_sid = defaultdict(list)
    for x in bd["rag"]:
        rag_por_sid[x["session_id"]].append(x)

    filas = []
    for r in ejec:
        resp = r.get("respuesta") or {}
        meta = resp.get("metadata") or {}
        uso = meta.get("openai_usage") or {}
        orch, eco = uso.get("orchestrator") or {}, uso.get("economist") or {}
        uqr = uq_por_sid.get(r["session_id"]) or {}
        rg = rag_por_sid.get(r["session_id"]) or []
        pt = int(orch.get("prompt_tokens", 0) or 0) + int(eco.get("prompt_tokens", 0) or 0)
        ct = int(orch.get("completion_tokens", 0) or 0) + int(eco.get("completion_tokens", 0) or 0)
        llm_usd = (pt * 0.15 + ct * 0.60) / 1e6
        web = bool(r.get("web_enriquecida", r.get("web_search_estimado")))
        filas.append({
            "id": r["id"], "tipo": r["tipo"], "perfil": r["perfil"],
            "comportamiento_esperado": r["comportamiento_esperado"],
            "kind": resp.get("kind"),
            "http_status": r.get("http_status"), "analysis_type": meta.get("analysis_type"),
            "latencia_cliente_s": r.get("latencia_s"),
            "execution_ms_servidor": uqr.get("execution_ms"),
            "embed_ms": [x["embed_ms"] for x in rg], "search_ms": [x["search_ms"] for x in rg],
            "tokens_planificador": orch.get("total_tokens"), "tokens_economista": eco.get("total_tokens"),
            "tokens_totales_respuesta": uso.get("total_tokens"),
            "llamadas_llm": uso.get("total_calls"),
            "tokens_user_queries": uqr.get("tokens_total"),
            "costo_registrado_plataforma_usd": uqr.get("estimated_cost_usd"),
            "costo_llm_recalculado_usd": round(llm_usd, 6) if r.get("http_status") == 200 else None,
            "web_search_estimado": r.get("web_search_estimado"),
            "web_enriquecida": web,
            "web_fuentes": r.get("web_fuentes"),
            "costo_estimado_con_web_usd": round(llm_usd + (WEB_SEARCH_USD if r.get("web_search_estimado") else 0), 6)
            if r.get("http_status") == 200 else None,
            # Proyección a producción (proveedor web OpenAI por defecto): + web_search estimado.
            "costo_proyectado_web_openai_usd": round(llm_usd + (WEB_SEARCH_USD if web else 0), 6)
            if r.get("http_status") == 200 else None,
        })

    tipos = sorted({f["tipo"] for f in filas})
    ok = [f for f in filas if f["http_status"] == 200]
    con_resultado = [f for f in ok if f["kind"] in (None, "result")]
    sin_resultado = [f for f in ok if f["kind"] in ("out_of_domain", "clarification")]
    latencia = {
        "cliente_todas_s": {t: _stats([f["latencia_cliente_s"] for f in filas if f["tipo"] == t]) for t in tipos},
        "cliente_exitosas_s": {t: _stats([f["latencia_cliente_s"] for f in ok if f["tipo"] == t]) for t in tipos},
        "cliente_global_exitosas_s": _stats([f["latencia_cliente_s"] for f in ok]),
        "cliente_global_todas_s": _stats([f["latencia_cliente_s"] for f in filas]),
        "cliente_con_resultado_por_tipo_s": {t: _stats([f["latencia_cliente_s"] for f in con_resultado if f["tipo"] == t]) for t in tipos},
        "cliente_por_kind_s": {k: _stats([f["latencia_cliente_s"] for f in ok if f["kind"] == k])
                               for k in sorted({str(f["kind"]) for f in ok})},
        "servidor_execution_ms": {t: _stats([f["execution_ms_servidor"] for f in ok if f["tipo"] == t]) for t in tipos},
        "servidor_global_execution_ms": _stats([f["execution_ms_servidor"] for f in ok]),
        "rag_embed_ms_estas_consultas": _stats([v for f in filas for v in f["embed_ms"]]),
        "rag_search_ms_estas_consultas": _stats([v for f in filas for v in f["search_ms"]]),
        "rag_embed_ms_estas_consultas_sin_ceros": _stats([v for f in filas for v in f["embed_ms"] if v]),
        "rag_historial_por_fuente": {
            s: {"n": sum(1 for x in bd["hist"] if x["source"] == s),
                "embed_ms": _stats([x["embed_ms"] for x in bd["hist"] if x["source"] == s and x["embed_ms"]]),
                "search_ms": _stats([x["search_ms"] for x in bd["hist"] if x["source"] == s and x["search_ms"]]),
                "llm_ms": _stats([x["llm_ms"] for x in bd["hist"] if x["source"] == s and x["llm_ms"]]),
                "registros_con_embed_ms_0": sum(1 for x in bd["hist"] if x["source"] == s and not x["embed_ms"])}
            for s in sorted({x["source"] for x in bd["hist"]})},
        "nota": ("Latencia de cliente = tiempo de pared de cada consulta según el modo de ejecución "
                 f"({'; '.join(modos)}); proveedor web: {', '.join(proveedores)}. Con DuckDuckGo la "
                 "latencia NO incluye la herramienta web_search de OpenAI del despliegue por defecto. "
                 "embed_ms=0 en query_pipeline cuando reutiliza los documentos del planificador "
                 "(rag_enrichment no vuelve a medir)."),
    }
    costos = {
        "tokens_por_consulta": {t: _stats([f["tokens_totales_respuesta"] for f in ok if f["tipo"] == t]) for t in tipos},
        "tokens_por_consulta_global": _stats([f["tokens_totales_respuesta"] for f in ok]),
        "tokens_user_queries_por_kind": {k: _stats([f["tokens_user_queries"] for f in ok if f["kind"] == k])
                                         for k in sorted({str(f["kind"]) for f in ok})},
        "tokens_user_queries_global": _stats([f["tokens_user_queries"] for f in ok]),
        "costo_registrado_plataforma_por_kind_usd": {
            k: _stats([f["costo_registrado_plataforma_usd"] for f in ok if f["kind"] == k])
            for k in sorted({str(f["kind"]) for f in ok})},
        "costo_proyectado_con_web_search_openai_usd": _stats([f["costo_proyectado_web_openai_usd"] for f in ok]),
        "consultas_enriquecidas_con_web": sum(1 for f in ok if f["web_enriquecida"]),
        "costo_registrado_plataforma_usd": _stats([f["costo_registrado_plataforma_usd"] for f in ok]),
        "costo_llm_recalculado_usd": _stats([f["costo_llm_recalculado_usd"] for f in ok]),
        "costo_estimado_con_busqueda_web_usd": _stats([f["costo_estimado_con_web_usd"] for f in ok]),
        "consultas_con_busqueda_web_estimada": sum(1 for f in ok if f["web_search_estimado"]),
        "consultas_panorama_sin_tokens_de_planificador": [f["id"] for f in ok if f["analysis_type"] == "overview"],
        "precios": "gpt-4o-mini 0,15/0,60 USD por 1M tokens (config.yaml); web_search ≈ "
                   f"{WEB_SEARCH_USD} USD por consulta enriquecida (estimación del arnés).",
        "proveedor_web_en_la_corrida": proveedores,
        "web_search_openai_pagado_en_la_corrida": web_openai,
        "nota": ("La plataforma registra en user_queries solo tokens de chat (planificador + "
                 "economista); no incluye embeddings ni la herramienta web_search de OpenAI. "
                 "En panoramas (overview) el planificador no reporta tokens."),
    }

    oe4_por_id = {r["id"]: {"series": ((r.get("respuesta") or {}).get("metadata") or {}).get("series_codes")}
                  for r in ejec}
    caidas = simular_caidas(golden_ruta)
    caida_res = resumen_caida(caidas, oe4_por_id)

    ginfo = run_oe4.golden_info()
    resumen = {"latencia": latencia, "tokens_y_costo": costos, "caida_proveedor_ia": caida_res,
               "consultas_caida_ids": consultas_caida(golden_ruta),
               "respuestas_crudas_oe4": archivos, "modo_ejecucion_oe4": modos, **ginfo,
               "gasto_libro_total_usd": leer_libro().get("total_usd")}
    prov = common.provenance(extra={"fase": "sistema", **ginfo, "modo_ejecucion_oe4": modos,
                                    "proveedor_web_oe4": proveedores, "libro_gasto": run_oe4.LIBRO_GASTO.name})
    rutas = common.save_results(f"sistema_resumen{a.sufijo}", resumen, prov=prov, rows=filas)
    common.save_results(f"sistema_caida_detalle{a.sufijo}", caidas, prov=prov)
    print(json.dumps(caida_res, ensure_ascii=False, indent=1, default=str)[:4000])
    print(f"[SISTEMA] resumen → {rutas['json']}")


if __name__ == "__main__":
    main()
