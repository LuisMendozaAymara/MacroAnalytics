"""Calibración de la recuperación híbrida de series (OE1) — golden set v1 como desarrollo.

Regla: este script SOLO lee ``data/golden_set.jsonl`` (v1, 70 instancias; todas se usan como
desarrollo, sin distinguir ``split``). El conjunto de prueba retenido (v2) no se abre aquí.

Compara, sobre las instancias de los 5 tipos de series (``config.yaml :: tipos_series``):

- ``bm25`` / ``bm25_exp``: BM25 de producción (``app.analysis.rag.bm25_rank_series``, misma
  tokenización que ``run_oe1.py``) con la consulta original / expandida.
- ``denso`` / ``denso_exp``: ``retrieve(..., k=50, max_distance=1.0)`` con la consulta original /
  expandida (``expand_query_for_rag``).
- ``plataforma_previa``: réplica del pipeline anterior de ``series_candidates_for_query``
  (denso expandido top-24 con distancia <= 0,72 + ``_rerank_series_hits`` +
  ``expand_regional_candidates``).
- ``hib_*``: ``fuse_series_candidates`` (RRF denso + BM25, profundidad 50) variando: texto denso
  (orig/exp), texto BM25 (orig/exp), reordenamiento heurístico (con/sin), expansión regional
  (con/sin) y k de RRF (30/60). Umbral de distancia 0,72 y k=12, como el planificador.

Métricas (``metrics.py``): MRR@12, R@8, nDCG@8 (y P@5, R@12) global y por tipo. Además:
- tiempo de construcción del índice BM25 y tiempo por consulta (BM25 y llamada completa);
- consistencia del corpus BM25 (catálogo) con ``rag_documents`` (huella sha256);
- efecto sobre la guardia de dominio: para las 70 instancias se compara, entre el pipeline
  previo y la configuración elegida, si la lista queda vacía y la mejor distancia RAG.

Configuración elegida (``--elegido``, por defecto ``orig orig False True 60``): denso y BM25
con la consulta original, sin reordenamiento heurístico, con expansión regional y RRF k=60.
Criterio: la más simple entre las de mejor MRR@12/R@8/nDCG@8 (las diferencias entre las
mejores variantes son de 1–2 consultas de 48, es decir, ruido). El script verifica además que
la llamada real ``series_candidates_for_query`` reproduce esa variante.

Costo: solo embeddings de consulta (caché en disco ``embeddings_consulta``); tope 0,20 USD.

Uso (desde la raíz del repositorio)::

    env\\Scripts\\python.exe evaluation/calibrar_hibrido.py
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
import metrics as M  # noqa: E402

PROFUNDIDAD = 50
K = 12
UMBRAL = 0.72
KS_TABLA = ["mrr@12", "r@8", "ndcg@8", "p@5", "r@12"]


RUTA_V1 = common.eval_path("data", "golden_set.jsonl")


def cargar_v1() -> list[dict]:
    """Lee SOLO el golden set v1 (ruta fija, independiente de ``golden_set_activo``)."""
    items = [json.loads(linea) for linea in RUTA_V1.read_text(encoding="utf-8").splitlines()
             if linea.strip()]
    if len(items) != 70 or any(str(i["id"]).startswith("t2_") for i in items):
        raise SystemExit("Se esperaba el golden set v1 (70 instancias de desarrollo).")
    return items


def metricas(codigos: list[str], rel: dict[str, int]) -> dict:
    return {
        "mrr@12": M.reciprocal_rank(codigos, rel, 12),
        "r@8": M.recall_at_k(codigos, rel, 8),
        "ndcg@8": M.ndcg_at_k(codigos, rel, 8),
        "p@5": M.precision_at_k(codigos, rel, 5),
        "r@12": M.recall_at_k(codigos, rel, 12),
    }


async def _con_reintentos(fn, *args, intentos: int = 4):
    for i in range(intentos):
        try:
            return await fn(*args)
        except Exception as exc:
            if i == intentos - 1:
                raise
            print(f"[HIB] reintento {i + 1} tras {type(exc).__name__}")
            await asyncio.sleep(3 * (i + 1))


async def denso_cacheado(texto: str, huella: str) -> list[dict]:
    """Ranking denso a profundidad 50 (sin umbral), cacheado por texto y huella del corpus."""
    from app.analysis.rag import retrieve

    cache = common._cache("hibrido_denso")  # noqa: SLF001
    key = common.DiskCache.make_key("denso", texto, PROFUNDIDAD, huella)
    hit = cache.get(key)
    if hit is not None:
        return hit

    async def _run():
        docs = await retrieve(texto, k=PROFUNDIDAD, doc_types=["series"], max_distance=1.0)
        return [{"ref_id": str(d["ref_id"]).strip().upper(), "distance": d["distance"]}
                for d in docs]

    out = await _con_reintentos(_run)
    cache.set(key, out)
    return out


def plataforma_previa(query: str, denso_exp: list[dict]) -> list[dict]:
    """Réplica del pipeline anterior (commit 405663a) a partir del ranking denso expandido."""
    from app.analysis.rag import _rerank_series_hits, expand_regional_candidates
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    out: list[dict] = []
    for d in denso_exp[: max(K * 2, 16)]:
        if d["distance"] > UMBRAL:
            continue
        meta = cat.get(d["ref_id"])
        if not meta:
            continue
        row = meta.to_api_dict()
        row["rag_distance"] = round(float(d["distance"]), 4)
        out.append(row)
    if not out:
        return []
    out = _rerank_series_hits(query, out)
    out = expand_regional_candidates(query, out, limit=max(K * 2, 20))
    return out[:K]


def nombre_variante(dt: str, bt: str, rr: bool, reg: bool, rk: int) -> str:
    return f"hib_d{dt}_b{bt}_{'rr' if rr else 'sinrr'}_{'reg' if reg else 'sinreg'}_k{rk}"


async def principal(args, huella_bd: dict, huella_local: dict) -> dict:
    import app.admin.rag_log as rag_log
    import app.analysis.rag as rag
    from app.nlq.domain_guard import OOD_RAG_DISTANCE, best_rag_distance

    tracker = common.CostTracker.from_config()
    tracker.budget_usd = args.presupuesto

    async def _noop(**_kw):
        return None

    rag_log.save_rag_log = _noop

    async def _embed(texto: str) -> list[float]:
        return await common.embed_query_cached(texto, tracker)

    rag.embed_query = _embed

    huella = huella_bd.get("hash") or huella_local["hash"]

    # Índice BM25 de producción (construcción perezosa medida aquí)
    rag.reset_series_bm25_index()
    t0 = time.monotonic()
    idx = rag.get_series_bm25_index()
    bm25_build_s = time.monotonic() - t0

    cfg = common.load_config()
    tipos_series = cfg["golden_set"]["tipos_series"]
    todos = cargar_v1()  # v1 completo (70) = desarrollo
    items = [i for i in todos if i["tipo"] in tipos_series]
    items.sort(key=lambda i: (i["tipo"], i["id"]))
    print(f"[HIB] {len(items)} instancias de series (de {len(todos)} en v1)")

    variantes_hib = list(itertools.product(
        ("orig", "exp"), ("orig", "exp"), (False, True), (False, True), (30, 60)
    ))

    filas: list[dict] = []
    tiempos_bm25_ms: list[float] = []
    codigos_elegido: dict[str, list[str]] = {}
    for n, it in enumerate(todos, 1):
        q = it["texto"]
        q_exp = rag.expand_query_for_rag(q)
        dens = {"orig": await denso_cacheado(q, huella), "exp": await denso_cacheado(q_exp, huella)}
        t1 = time.monotonic()
        bm = {"orig": idx.rank(q, PROFUNDIDAD)}
        tiempos_bm25_ms.append((time.monotonic() - t1) * 1000)
        bm["exp"] = idx.rank(q_exp, PROFUNDIDAD)

        rankings: dict[str, list[str]] = {
            "bm25": [c for c, _ in bm["orig"]],
            "bm25_exp": [c for c, _ in bm["exp"]],
            "denso": [d["ref_id"] for d in dens["orig"]],
            "denso_exp": [d["ref_id"] for d in dens["exp"]],
        }
        previa = plataforma_previa(q, dens["exp"])
        rankings["plataforma_previa"] = [r["code"] for r in previa]
        extra: dict[str, list[dict]] = {"plataforma_previa": previa}
        for dt, bt, rr, reg, rk in variantes_hib:
            nombre = nombre_variante(dt, bt, rr, reg, rk)
            rows = rag.fuse_series_candidates(
                q, dens[dt], bm[bt], k=K, max_distance=UMBRAL, rrf_k=rk, rerank=rr, regional=reg
            )
            rankings[nombre] = [r["code"] for r in rows]
            extra[nombre] = rows

        codigos_elegido[it["id"]] = rankings[nombre_variante(*args.elegido)]
        rel = common.relevance_map(it)
        for conf, cods in rankings.items():
            fila = {"id": it["id"], "tipo": it["tipo"], "configuracion": conf,
                    "n_devueltos": len(cods), "vacio": not cods}
            if it["tipo"] in tipos_series:
                fila.update(metricas(cods, rel))
            if conf in extra:
                fila["mejor_distancia_rag"] = best_rag_distance(extra[conf])
            filas.append(fila)
        if n % 10 == 0:
            print(f"[HIB] {n}/{len(todos)}")

    # Agregados (solo tipos de series)
    confs = sorted({f["configuracion"] for f in filas})
    resumen, por_tipo = {}, {}
    for c in confs:
        recs = [f for f in filas if f["configuracion"] == c and f["tipo"] in tipos_series]
        resumen[c] = M.aggregate(recs, KS_TABLA)
        por_tipo[c] = M.aggregate_by(recs, "tipo", KS_TABLA)

    elegido = nombre_variante(*args.elegido)
    # Guardia de dominio: pipeline previo vs elegido en las 70 instancias
    guardia = []
    for it in todos:
        a = next(f for f in filas if f["id"] == it["id"] and f["configuracion"] == "plataforma_previa")
        b = next(f for f in filas if f["id"] == it["id"] and f["configuracion"] == elegido)
        guardia.append({"id": it["id"], "tipo": it["tipo"],
                        "vacio_previo": a["vacio"], "vacio_elegido": b["vacio"],
                        "dist_previa": a.get("mejor_distancia_rag"),
                        "dist_elegido": b.get("mejor_distancia_rag")})
    cambios_guardia = [g for g in guardia if g["vacio_previo"] != g["vacio_elegido"]
                       or g["dist_previa"] != g["dist_elegido"]]

    def _lejos(d):  # criterio de post_planning_refusal: sin distancia o > OOD_RAG_DISTANCE
        return d is None or d > OOD_RAG_DISTANCE

    cruces_ood = [g for g in guardia if _lejos(g["dist_previa"]) != _lejos(g["dist_elegido"])]

    # Latencia (embeddings ya en caché): llamada completa de producción y, como referencia,
    # solo la consulta a pgvector con la profundidad previa (24) y la nueva (50).
    lat_ms: list[float] = []
    lat_pg24_ms: list[float] = []
    lat_pg50_ms: list[float] = []
    coincide = 0
    for it in items:
        for prof, dest in ((24, lat_pg24_ms), (PROFUNDIDAD, lat_pg50_ms)):
            t1 = time.monotonic()
            await _con_reintentos(lambda q=it["texto"], p=prof: rag.retrieve(
                q, k=p, doc_types=["series"], max_distance=1.0))
            dest.append((time.monotonic() - t1) * 1000)
        t1 = time.monotonic()
        rows = await _con_reintentos(
            lambda q=it["texto"]: rag.series_candidates_for_query(q, k=K, max_distance=UMBRAL)
        )
        lat_ms.append((time.monotonic() - t1) * 1000)
        # La llamada real debe reproducir la variante elegida calculada con fuse_series_candidates
        coincide += int([r["code"] for r in rows] == codigos_elegido[it["id"]])

    return {
        "n_instancias_series": len(items),
        "n_instancias_v1": len(todos),
        "corpus": {"bd": huella_bd, "local": huella_local,
                   "bm25_coincide_con_bd": huella_bd.get("hash") == huella_local["hash"]},
        "bm25": {"n_documentos": len(idx.codes), "segundos_construccion": round(bm25_build_s, 3),
                 "ms_por_consulta_p50": M.p50(tiempos_bm25_ms),
                 "ms_por_consulta_p95": M.p95(tiempos_bm25_ms)},
        "latencia_series_candidates_ms": {"p50": M.p50(lat_ms), "p95": M.p95(lat_ms),
                                          "nota": "embeddings en caché; incluye pgvector + BM25"},
        "latencia_pgvector_ms": {"k24_p50": M.p50(lat_pg24_ms), "k50_p50": M.p50(lat_pg50_ms),
                                 "k24_p95": M.p95(lat_pg24_ms), "k50_p95": M.p95(lat_pg50_ms)},
        "llamada_produccion_reproduce_elegido": f"{coincide}/{len(items)}",
        "resumen": resumen,
        "por_tipo": por_tipo,
        "elegido": elegido,
        "guardia_dominio_cambios": cambios_guardia,
        "guardia_dominio_cruces_umbral_ood": cruces_ood,
        "umbral_ood": OOD_RAG_DISTANCE,
        "costo": tracker.summary(),
        "_filas": filas,
    }


def imprimir(res: dict, filtro: list[str]) -> None:
    print(f"\n{'configuracion':42s} " + " ".join(f"{k:>7s}" for k in KS_TABLA))
    for c in filtro:
        r = res["resumen"][c]
        print(f"{c:42s} " + " ".join(f"{(r[k] or 0):7.3f}" for k in KS_TABLA))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--presupuesto", type=float, default=0.20)
    ap.add_argument("--elegido", nargs=5, default=["orig", "orig", "False", "True", "60"],
                    help="dt bt rerank regional rrf_k de la configuración elegida")
    ap.add_argument("--no-guardar", action="store_true")
    args = ap.parse_args()
    dt, bt, rr, reg, rk = args.elegido
    args.elegido = (dt, bt, rr == "True", reg == "True", int(rk))

    # Inicialización síncrona (usa asyncio.run internamente): fuera del bucle principal.
    estado = common.init_backend(db=True)
    if not estado.get("bd") or not estado.get("openai"):
        raise SystemExit(f"Se requiere BD y OpenAI: {estado}")
    huella_bd = common.corpus_fingerprint_db() or {}
    huella_local = common.corpus_fingerprint_local()
    res = asyncio.run(principal(args, huella_bd, huella_local))
    filas = res.pop("_filas")
    orden = sorted(res["resumen"], key=lambda c: -(res["resumen"][c]["mrr@12"] or 0))
    imprimir(res, orden)
    print("\nPor tipo (MRR@12 / R@8 / nDCG@8):")
    base = ["bm25", "denso", "denso_exp", "plataforma_previa", res["elegido"]]
    for c in base:
        pt = res["por_tipo"][c]
        print(f"  {c:42s} " + "  ".join(
            f"{t}={pt[t]['mrr@12']:.2f}/{pt[t]['r@8']:.2f}/{pt[t]['ndcg@8']:.2f}" for t in pt))
    print(f"\nBM25: {res['bm25']}")
    print(f"Latencia series_candidates_for_query: {res['latencia_series_candidates_ms']}")
    print(f"pgvector solo: {res['latencia_pgvector_ms']}")
    print(f"Reproduce variante elegida: {res['llamada_produccion_reproduce_elegido']}")
    print(f"Cruces del umbral OOD ({res['umbral_ood']}): {res['guardia_dominio_cruces_umbral_ood']}")
    print(f"Corpus BM25 == rag_documents: {res['corpus']['bm25_coincide_con_bd']}")
    print(f"Cambios en guardia de dominio: {len(res['guardia_dominio_cambios'])}")
    for g in res["guardia_dominio_cambios"]:
        print(f"   {g}")
    print(f"Costo: {res['costo']['gasto_estimado_usd']} USD")
    if not args.no_guardar:
        rutas = common.save_results(
            "calibracion_hibrido", res,
            prov=common.provenance(corpus=res["corpus"]["bd"] or res["corpus"]["local"]),
            rows=filas,
        )
        print(f"Guardado: {rutas}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
