"""Perfil de latencia por etapa de ``POST /query`` (en proceso, consultas reales).

Uso (desde la raíz del repositorio; el backend/.env se carga sin leerlo ni mostrarlo, o el de
``EVAL_BACKEND_ENV`` si el árbol no tiene .env propio):

    env\\Scripts\\python.exe backend/scripts/perf_perfil.py --etiqueta antes --salida perfil_antes.json
    env\\Scripts\\python.exe backend/scripts/perf_perfil.py --etiqueta despues --modo-informe diferido \\
        --salida perfil_despues.json
    env\\Scripts\\python.exe backend/scripts/perf_perfil.py comparar perfil_antes.json perfil_despues.json

Muestra fija de 12 preguntas de los conjuntos de DESARROLLO (``detalle_v1`` y ``detalle_v2``: dos por
nivel N1–N6). Se ejecutan en serie con ``main.nl_query`` (misma función del endpoint), en modo LLM, con
el contexto web apagado y la caché de periodos aislada (como ``evaluation/run_detalle.py``).

La instrumentación es EXTERNA (envolturas instaladas por este script sobre funciones del backend), de
modo que el mismo script mide el código sin modificar («antes») y el optimizado («después»). Cada
envoltura registra un intervalo [inicio, fin] en una ContextVar propia de la consulta (las tareas en
segundo plano heredan el contexto y también quedan registradas). Por etapa se informa la UNIÓN de sus
intervalos (tiempo de pared cubierto por la etapa; las llamadas concurrentes no se suman dos veces).

Trazas a la BD: en lugar de escribir (``register_query``, ``log_event``, ``save_rag_log``,
``log_web_search``) se ejecuta una SONDA equivalente en latencia (abre sesión y ``SELECT 1``), sin
contaminar las tablas; así se ve si la escritura está en el camino crítico de la respuesta.
"""

from __future__ import annotations

import argparse
import asyncio
import functools
import inspect
import json
import os
import statistics
import sys
import time
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Optional

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "evaluation"))

MUESTRA = [
    ("detalle_v1", "d1_01"), ("detalle_v2", "p1_05"),
    ("detalle_v1", "d2_02"), ("detalle_v2", "p2_04"),
    ("detalle_v1", "d3_03"), ("detalle_v2", "p3_06"),
    ("detalle_v1", "d4_01"), ("detalle_v2", "p4_08"),
    ("detalle_v1", "d5_04"), ("detalle_v2", "p5_01"),
    ("detalle_v1", "d6_01"), ("detalle_v2", "p6_04"),
]

_SPANS: ContextVar[Optional[list]] = ContextVar("perf_spans", default=None)


def _registrar(nombre: str, ini: float, fin: float) -> None:
    spans = _SPANS.get()
    if spans is not None:
        spans.append((nombre, ini, fin))


def envolver(obj: Any, attr: str, nombre: str) -> bool:
    """Reemplaza ``obj.attr`` por una envoltura cronometrada (async o sync). False si no existe."""
    orig = getattr(obj, attr, None)
    if orig is None or getattr(orig, "_perf_envuelto", False):
        return False
    if inspect.iscoroutinefunction(orig):
        @functools.wraps(orig)
        async def w(*a, **k):
            t = time.perf_counter()
            try:
                return await orig(*a, **k)
            finally:
                _registrar(nombre, t, time.perf_counter())
    else:
        @functools.wraps(orig)
        def w(*a, **k):
            t = time.perf_counter()
            try:
                return orig(*a, **k)
            finally:
                _registrar(nombre, t, time.perf_counter())
    w._perf_envuelto = True  # type: ignore[attr-defined]
    setattr(obj, attr, w)
    return True


def _union_ms(intervalos: list[tuple[float, float]], hasta: Optional[float] = None) -> float:
    iv = sorted((a, min(b, hasta) if hasta is not None else b) for a, b in intervalos)
    iv = [(a, b) for a, b in iv if b > a]
    total, cur_a, cur_b = 0.0, None, None
    for a, b in iv:
        if cur_b is None or a > cur_b:
            if cur_b is not None:
                total += cur_b - cur_a
            cur_a, cur_b = a, b
        else:
            cur_b = max(cur_b, b)
    if cur_b is not None:
        total += cur_b - cur_a
    return total * 1000


def resumen_spans(spans: list, t0: float, t_resp: float) -> dict:
    por: dict[str, list[tuple[float, float]]] = {}
    for nombre, a, b in spans:
        por.setdefault(nombre, []).append((a, b))
    out = {}
    for nombre, iv in sorted(por.items()):
        out[nombre] = {
            "n": len(iv),
            "union_ms": round(_union_ms(iv), 1),
            # Parte de la etapa ocurrida antes de que nl_query devolviera (camino crítico).
            "antes_respuesta_ms": round(_union_ms(iv, hasta=t_resp), 1),
            "suma_ms": round(sum(b - a for a, b in iv) * 1000, 1),
            "inicio_ms": round((min(a for a, _ in iv) - t0) * 1000, 1),
        }
    return out


def instalar_sondas(medidor, costo_mod) -> dict:
    """Envuelve las funciones del backend que interesan. Devuelve un registro de lo instalado."""
    import asyncpg
    import httpx
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

    import app.core.db as dbmod
    import main as main_mod
    import app.admin.event_log as event_log
    import app.admin.rag_log as rag_log
    import app.admin.web_search_log as wsl
    import app.analysis.economist_analyst as econ
    import app.analysis.rag as rag
    import app.nlq.frame as frame
    import app.nlq.llm_orchestrator as orq
    import app.nlq.rag_enrichment as enr
    import app.nlq.retrieval_plan as rp
    import app.nlq.selection as sel
    import app.nlq.temporal as temporal

    instalado: dict[str, bool] = {}

    # --- BD: conexión física (asyncpg), ejecución de sentencias y sesión completa ---
    instalado["bd.conexion"] = envolver(asyncpg, "connect", "bd.conexion")
    instalado["bd.ejecucion"] = envolver(AsyncSession, "execute", "bd.ejecucion")
    envolver(AsyncConnection, "execute", "bd.ejecucion")
    orig_gs = dbmod.get_session
    if not getattr(orig_gs, "_perf_envuelto", False):
        @asynccontextmanager
        async def get_session_medida(*a, **k):
            t = time.perf_counter()
            try:
                async with orig_gs(*a, **k) as s:
                    yield s
            finally:
                _registrar("bd.sesion", t, time.perf_counter())
        get_session_medida._perf_envuelto = True  # type: ignore[attr-defined]
        dbmod.get_session = get_session_medida
        instalado["bd.sesion"] = True

    # --- Trazas: sonda de latencia equivalente (sesión + SELECT 1), sin escribir ---
    async def sonda_traza(*a, **k):
        t = time.perf_counter()
        try:
            if dbmod.is_db_available():
                async with dbmod.get_session() as s:
                    await s.execute(text("SELECT 1"))
        except Exception:
            pass
        finally:
            _registrar("trazas.bd", t, time.perf_counter())

    main_mod.register_query = sonda_traza
    main_mod.log_event = sonda_traza
    event_log.log_event = sonda_traza
    rag_log.save_rag_log = sonda_traza
    wsl.log_web_search = sonda_traza

    # --- OpenAI: medidor de costo del arnés + cronómetro por endpoint ---
    from run_detalle import envolver_cliente

    build_orig = orq._build_openai_client

    def build_medido():
        client = envolver_cliente(build_orig(), medidor)
        for ruta, nombre in ((("chat", "completions"), "openai.chat"), (("embeddings",), "openai.embeddings"),
                             (("responses",), "openai.responses")):
            obj = client
            try:
                for a in ruta:
                    obj = getattr(obj, a)
            except AttributeError:
                continue
            envolver(obj, "create", nombre)
        return client

    orq._build_openai_client = build_medido

    # --- BCRPData: cada petición HTTP por serie ---
    orig_get = httpx.AsyncClient.get
    if not getattr(orig_get, "_perf_envuelto", False):
        @functools.wraps(orig_get)
        async def get_medido(self, url, *a, **k):
            t = time.perf_counter()
            try:
                return await orig_get(self, url, *a, **k)
            finally:
                if "bcrp" in str(url):
                    _registrar("bcrp.http_serie", t, time.perf_counter())
        get_medido._perf_envuelto = True  # type: ignore[attr-defined]
        httpx.AsyncClient.get = get_medido

    etapas = [
        (main_mod, "plan_query", "planificacion"),
        (frame, "build_llm_frame", "llm.marco"),
        (temporal, "resolve_entity_period", "periodo.entidad"),
        (rp, "retrieve_candidates", "recuperacion"),
        (rag, "retrieve_by_vector", "pgvector.busqueda"),
        (rag, "bm25_rank_series", "bm25"),
        (sel, "select_with_llm", "llm.seleccion"),
        (enr, "enrich_query_with_rag", "enriquecimiento_rag"),
        (main_mod, "_fetch_with_fallback", "bcrp.datos"),
        (main_mod, "fetch_series_async", "bcrp.fetch"),
        (main_mod, "_point_history", "bcrp.historial_puntual"),
        (main_mod, "process_series", "datos.proceso"),
        (main_mod, "traits_from_points", "graficos.rasgos"),
        (main_mod, "pair_relation_from_raw", "graficos.relacion_par"),
        (main_mod, "plan_chart_views", "graficos.plan"),
        (main_mod, "build_all_charts", "graficos.construccion"),
        (main_mod, "build_chart_config", "graficos.construccion"),
        (main_mod, "build_overview_combined", "graficos.construccion"),
        (main_mod, "build_overview_pair_chart", "graficos.construccion"),
        (main_mod, "humanize_charts", "graficos.etiquetas"),
        (main_mod, "refresh_relation_texts", "graficos.textos_relacion"),
        (main_mod, "fetch_web_context", "contexto_web"),
        (main_mod, "generate_economist_report", "informe"),
        (main_mod, "generate_overview_analysis", "informe"),
        (econ, "_report_documents", "informe.rag"),
        (econ, "_rag_context", "informe.rag"),
        (econ, "_analyze_with_openai", "llm.informe"),
        (econ, "_overview_with_openai", "llm.informe"),
    ]
    for obj, attr, nombre in etapas:
        instalado[f"{nombre}:{attr}"] = envolver(obj, attr, nombre)
    return instalado


def cargar_muestra() -> list[dict]:
    import validar_detalle as vd

    por_conjunto: dict[str, dict] = {}
    items = []
    for conjunto, iid in MUESTRA:
        if conjunto not in por_conjunto:
            set_path, manifest_path = vd.rutas_conjunto(conjunto)
            vd.verificar_congelado(set_path, manifest_path)
            por_conjunto[conjunto] = {i["id"]: i for i in vd.cargar_conjunto(set_path)}
        it = por_conjunto[conjunto][iid]
        items.append({"conjunto": conjunto, "id": iid, "nivel": it["nivel"], "pregunta": it["pregunta"]})
    return items


def _pct(vals: list[float], q: float) -> Optional[float]:
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def tabla_markdown(doc: dict) -> str:
    regs = [r for r in doc["registros"] if r.get("spans")]
    n = len(regs)
    total_pared = sum(r["pared_s"] for r in regs) * 1000
    etapas = sorted({e for r in regs for e in r["spans"]})
    filas = []
    for e in etapas:
        vals = [r["spans"][e]["union_ms"] for r in regs if e in r["spans"]]
        crit = [r["spans"][e]["antes_respuesta_ms"] for r in regs if e in r["spans"]]
        nllam = sum(r["spans"][e]["n"] for r in regs if e in r["spans"])
        filas.append((e, len(vals), nllam, statistics.median(vals), statistics.mean(vals), _pct(vals, 0.95),
                      100 * sum(crit) / total_pared if total_pared else 0))
    out = [f"Consultas: {n}; modo de informe: {doc['modo_informe']}", "",
           "| Etapa | Consultas | Llamadas | Mediana (ms) | Media (ms) | p95 (ms) | % del tiempo de respuesta |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for e, nq, nl, med, mean, p95, pct in filas:
        out.append(f"| {e} | {nq} | {nl} | {med:.0f} | {mean:.0f} | {p95:.0f} | {pct:.1f} % |")
    pared = [r["pared_s"] for r in regs]
    out += ["", f"Tiempo de respuesta de nl_query: p50 {_pct(pared, .5):.1f} s · p95 {_pct(pared, .95):.1f} s · "
                f"media {statistics.mean(pared):.1f} s"]
    listos = [r["informe_listo_s"] for r in regs if r.get("informe_listo_s") is not None]
    if listos:
        out.append(f"Informe listo (diferido): p50 {_pct(listos, .5):.1f} s · p95 {_pct(listos, .95):.1f} s")
    return "\n".join(out)


async def _esperar_informe(main_mod, payload: dict, timeout: float = 90.0) -> Optional[float]:
    """En modo diferido, espera a que el informe quede listo; devuelve el instante (perf_counter)."""
    qid = (payload.get("metadata") or {}).get("report", {}).get("query_id") if isinstance(
        (payload.get("metadata") or {}).get("report"), dict) else None
    if not qid:
        return None
    from app.analysis import report_jobs

    await report_jobs.wait(qid, timeout=timeout)
    return time.perf_counter()


def tabla_comparacion(antes: dict, despues: dict, pasada: int = 1) -> str:
    """Mediana por etapa (unión de intervalos, ms) antes y después, y tiempos de respuesta."""
    def regs(doc):
        return [r for r in doc["registros"] if r.get("spans") and r.get("pasada", 1) == pasada]

    ra, rb = regs(antes), regs(despues)
    etapas = sorted({e for r in ra + rb for e in r["spans"]})
    out = [f"| Etapa | Antes: mediana (ms) | Después: mediana (ms) | Antes: llamadas | Después: llamadas |",
           "|---|---:|---:|---:|---:|"]
    for e in etapas:
        va = [r["spans"][e]["union_ms"] for r in ra if e in r["spans"]]
        vb = [r["spans"][e]["union_ms"] for r in rb if e in r["spans"]]
        na = sum(r["spans"][e]["n"] for r in ra if e in r["spans"])
        nb = sum(r["spans"][e]["n"] for r in rb if e in r["spans"])
        fa = f"{statistics.median(va):.0f}" if va else "—"
        fb = f"{statistics.median(vb):.0f}" if vb else "—"
        out.append(f"| {e} | {fa} | {fb} | {na} | {nb} |")
    for nombre, doc, rr in (("antes", antes, ra), ("después", despues, rb)):
        pared = [r["pared_s"] for r in rr]
        if not pared:
            continue
        linea = (f"- {nombre} ({doc['modo_informe']}): respuesta p50 {_pct(pared, .5):.1f} s · "
                 f"p95 {_pct(pared, .95):.1f} s")
        listos = [r["informe_listo_s"] for r in rr if r.get("informe_listo_s") is not None]
        if listos:
            linea += f" · informe listo p50 {_pct(listos, .5):.1f} s · p95 {_pct(listos, .95):.1f} s"
        out.append(linea)
    return "\n".join(out)


def main() -> None:
    if len(sys.argv) >= 4 and sys.argv[1] == "comparar":
        a = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        b = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
        print(tabla_comparacion(a, b, pasada=int(sys.argv[4]) if len(sys.argv) > 4 else 1))
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--etiqueta", required=True)
    ap.add_argument("--salida", required=True, help="Ruta del JSON de resultados (fuera del repositorio)")
    ap.add_argument("--modo-informe", choices=["sincrono", "diferido"], default="sincrono")
    ap.add_argument("--pasadas", type=int, default=1, help="Repeticiones de la muestra en el mismo proceso")
    ap.add_argument("--pausa", type=float, default=1.0)
    ap.add_argument("--presupuesto-usd", type=float, default=0.15)
    ap.add_argument("--solo", nargs="*")
    args = ap.parse_args()

    os.environ["WEB_CONTEXT_ENABLED"] = "false"
    os.environ["BCRP_METADATA_AUTO_IMPORT"] = "0"
    os.environ["BCRP_RAG_AUTO_REINDEX"] = "0"
    import common

    common.load_backend_env()
    common.add_backend_to_path()
    os.chdir(common.BACKEND_DIR)
    cfg = common.load_config()
    precios = cfg["precios_usd_por_millon"]
    items = cargar_muestra()
    if args.solo:
        items = [i for i in items if i["id"] in args.solo]

    from run_detalle import MedidorOpenAI, costo_estimado, instalar_cache_periodos

    medidor = MedidorOpenAI()
    registros: list[dict] = []
    arranque: dict[str, Any] = {}

    async def correr() -> None:
        from sqlalchemy import text

        import app.core.db as dbmod

        t = time.perf_counter()
        try:
            async with dbmod.engine.connect() as c:
                await c.execute(text("SELECT 1"))
            dbmod._db_available = True  # noqa: SLF001
        except Exception as exc:  # noqa: BLE001
            dbmod._db_available = False  # noqa: SLF001
            arranque["bd_error"] = type(exc).__name__
        arranque["bd_ping_ms"] = round((time.perf_counter() - t) * 1000)
        if hasattr(dbmod, "warm_pool"):  # mismo arranque que el lifespan de la API
            arranque["bd_pool_precalentado"] = await dbmod.warm_pool()
        import main as main_mod
        from app.analysis import rag
        from app.catalog.catalog_store import bootstrap_metadata_catalog
        from app.nlq.llm_orchestrator import is_openai_available
        import app.nlq.temporal as temporal_mod

        t = time.perf_counter()
        cat = await bootstrap_metadata_catalog()
        arranque["catalogo"] = {"series": cat.size, "fuente": getattr(cat, "source_label", None),
                                "ms": round((time.perf_counter() - t) * 1000)}
        await rag.warm_series_bm25_index()
        instalar_cache_periodos(temporal_mod, "aislada", [], {"consultas": 0, "aciertos": 0, "escrituras": 0})
        arranque["sondas"] = instalar_sondas(medidor, None)
        arranque["openai"] = bool(is_openai_available())
        if not arranque["openai"]:
            raise SystemExit("[PERF] is_openai_available() = False: el perfil se mide en modo LLM.")

        k_total = len(items) * args.pasadas
        k = 0
        for pasada in range(1, args.pasadas + 1):
            for it in items:
                k += 1
                usd = costo_estimado(medidor.estado(), precios)["usd_estimado_central"]
                if usd > args.presupuesto_usd:
                    print(f"[PERF] presupuesto alcanzado ({usd:.4f} USD): se detiene.", flush=True)
                    return
                spans: list = []
                _SPANS.set(spans)
                kwargs: dict[str, Any] = dict(query_text=it["pregunta"], session_id=f"perf-{args.etiqueta}-{it['id']}",
                                              audience_level="ciudadano")
                if args.modo_informe == "diferido":
                    kwargs["report_mode"] = "deferred"
                req = main_mod.NLQueryRequest(**kwargs)
                rec: dict[str, Any] = {"pasada": pasada, **it}
                t0 = time.perf_counter()
                payload = None
                try:
                    payload = await main_mod.nl_query(req, username="perf_perfil")
                    rec["resultado"] = payload.get("kind")
                except Exception as exc:  # noqa: BLE001
                    rec["resultado"] = f"error:{type(exc).__name__}:{str(getattr(exc, 'detail', exc))[:120]}"
                t_resp = time.perf_counter()
                rec["pared_s"] = round(t_resp - t0, 3)
                if payload is not None:
                    tj = time.perf_counter()
                    cuerpo = json.dumps(payload, ensure_ascii=False, default=str)
                    rec["json_kb"] = round(len(cuerpo.encode("utf-8")) / 1024, 1)
                    rec["json_ms"] = round((time.perf_counter() - tj) * 1000, 1)
                    rec["n_graficos"] = len(payload.get("charts") or [])
                    rec["series"] = (payload.get("metadata") or {}).get("series_codes")
                    if args.modo_informe == "diferido":
                        listo = await _esperar_informe(main_mod, payload)
                        if listo is not None:
                            rec["informe_listo_s"] = round(listo - t0, 3)
                pend = [x for x in asyncio.all_tasks() if x is not asyncio.current_task()]
                if pend:
                    await asyncio.wait(pend, timeout=30)
                rec["fin_tareas_s"] = round(time.perf_counter() - t0, 3)
                _SPANS.set(None)
                rec["spans"] = resumen_spans(spans, t0, t_resp)
                registros.append(rec)
                print(f"[PERF] {k:2d}/{k_total} {it['id']} {rec['resultado']:<12} {rec['pared_s']:6.2f}s"
                      + (f" informe {rec['informe_listo_s']:.2f}s" if rec.get("informe_listo_s") else "")
                      + f" {rec.get('series')}", flush=True)
                if args.pausa > 0:
                    await asyncio.sleep(args.pausa)

    asyncio.run(correr())
    doc = {"etiqueta": args.etiqueta, "modo_informe": args.modo_informe, "pasadas": args.pasadas,
           "commit": common.git_info().get("commit"), "arranque": arranque,
           "costo_openai": costo_estimado(medidor.estado(), precios), "registros": registros}
    Path(args.salida).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    for pasada in range(1, args.pasadas + 1):
        sub = {**doc, "registros": [r for r in registros if r["pasada"] == pasada]}
        print(f"\n## Pasada {pasada}\n")
        print(tabla_markdown(sub))
    print(f"\n[PERF] costo estimado: {doc['costo_openai']['usd_estimado_central']:.4f} USD · resultados → {args.salida}")


if __name__ == "__main__":
    main()
