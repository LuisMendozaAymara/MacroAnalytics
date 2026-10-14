"""OE1 — Eficacia en la localización de series del catálogo BCRP.

Experimento numérico sobre las instancias del golden set cuyo ``tipo`` está en
``config.yaml :: golden_set.tipos_series`` (canonica, regional, comparacion, ambigua, typo).

Golden set: por defecto el ACTIVO (``config.yaml :: golden_set_activo``, v2); ``--golden`` permite
otra ruta. ``--splits`` (por defecto ``test``) limita las instancias evaluadas: con v2, ``dev`` son
las 70 instancias de v1 (ya usadas para calibrar) y ``test`` las 150 nuevas retenidas, que son las
cifras de la tesis. El sha256 del golden set usado queda en la procedencia.

Configuraciones comparadas
--------------------------
(a) ``bm25``        Línea base léxica: ``rank_bm25.BM25Okapi`` (k1=1.5, b=0.75, epsilon=0.25,
                    valores por defecto de la librería) sobre el MISMO texto (columna ``content``)
                    de los documentos ``series`` almacenados en ``rag_documents`` (es el texto que
                    se embebió). Tokenización: minúsculas -> NFKD y eliminación de diacríticos ->
                    tokens ``[a-z0-9]+``. Sin stopwords ni stemming (línea base sin ajustar).
(b) ``denso``       ``app.analysis.rag.retrieve(query, doc_types=['series'], k=PROF,
                    max_distance=1.0)``: embeddings sin expansión ni reordenamiento.
(c) ``denso_exp``   Igual que (b) pero con ``expand_query_for_rag(query)`` como texto de consulta.
(d) ``plataforma``  ``series_candidates_for_query(query, k=12, max_distance=0.72)``: desde el
                    commit 8ab1b7b es HÍBRIDA: ranking denso de la consulta SIN expansión
                    (pgvector, profundidad 50, solo entran los de distancia <= umbral) + BM25
                    en memoria sobre el mismo texto de las series (profundidad 50), fusionados
                    con RRF (k=60); sin ``_rerank_series_hits``; ``expand_regional_candidates``
                    completa la lista. Si ningún vecino denso cumple el umbral devuelve [], por
                    lo que puede devolver < k. (El planificador además corrige typos con
                    ``correct_query_typos`` antes de llamarla; (d) mide la función tal cual,
                    con la consulta original.)

Métricas (``metrics.py``): P@k, R@k, nDCG@k (graduada 2/1) para k = 5, 8, 12, y MRR@12
(rango recíproco cortado en 12 para que las cuatro configuraciones sean comparables: (d) nunca
devuelve más de 12). Se informa global y por tipo, para ``dev`` y ``test`` por separado; las
cifras de la tesis son las de ``test``. Ningún parámetro se ajusta con estos resultados.

Barrido del umbral de distancia coseno (0,60–0,85, paso 0,05, más 0,72 de referencia):
- (b): se filtra el ranking denso (profundidad PROF) por ``distancia <= t``.
- (d): ``fuse_series_candidates(query, denso, bm25, k=12, max_distance=t)`` (la misma función de
  producción que usa ``series_candidates_for_query``) sobre el ranking denso de profundidad 50 de
  la consulta original (el de (b), cacheado) y ``bm25_rank_series(query, 50)``: el ranking denso
  no depende de ``max_distance`` (se pide con 1,0), así se evitan 7 consultas pgvector por
  instancia. La equivalencia con la llamada real se verifica en t = 0,72 para cada consulta y
  se informa en ``verificacion_barrido_plataforma``.
Se reporta Recall@k y cuántos documentos descarta el umbral entre los vecinos que cada
configuración examina (top-12 para (b); top-50 denso de la consulta original para (d), que es
lo que ``series_candidates_for_query`` pide a pgvector).

Planificador de extremo a extremo (todas las instancias de los splits elegidos, incluidas
``conceptual`` y ``fuera_de_dominio``, para contrastar el tipo de resultado con
``comportamiento_esperado``; las métricas de localización del resumen ``global`` usan solo los
tipos de series): ``app.nlq.llm_orchestrator.plan_query`` (punto de entrada que
usa ``POST /query`` en ``backend/main.py``) seguido, como en main.py, de
``_auto_execute_from_clarification`` (si devolviera aclaración) y
``apply_regional_overview_if_needed``. Modelo y temperatura: los del sistema (OPENAI_MODEL,
temperatura 0,1 en el planificador; 0 en el reintento y en ``comparison_resolver``).
Cada consulta del planificador se ejecuta con ``asyncio.wait_for`` y un tiempo límite
(``--timeout-planificador``, 90 s por defecto): si lo supera se registra ``tipo_resultado =
"timeout"`` (sin plan; cuenta como fallo) y se continúa con la siguiente. Se añadió tras la
corrida de b0589c9, cuyo paso del planificador quedó detenido más de 90 min. Si una consulta
sigue bloqueada 30 s después del límite (bloqueo síncrono que ``wait_for`` no puede cancelar),
``faulthandler`` vuelca las pilas en stderr para diagnóstico. Se cuentan aparte los resultados
``fuera_de_dominio`` (``OutOfDomain``) y ``aclaracion`` (``ClarificationNeeded`` con
``ask_user=True``; sus opciones se ejecutan para medir la localización). La caché de rankings
incluye el commit, de modo que cada versión del código vuelve a consultar pgvector.

Efectos laterales neutralizados SOLO dentro de este proceso (no se modifica código de
producción): ``app.admin.rag_log.save_rag_log`` se sustituye por una función que no escribe,
para no contaminar ``rag_query_logs`` (lo usa OE4) con consultas de evaluación;
``app.analysis.rag.embed_query`` se sustituye por ``common.embed_query_cached`` (mismo modelo y
dimensión, con caché en disco y registro de costo); el cliente OpenAI del backend se envuelve para
registrar tokens en el ``CostTracker`` y abortar si se supera el presupuesto.

Uso (desde la raíz del repositorio)::

    env\\Scripts\\python.exe evaluation/run_oe1.py [--presupuesto 0.30] [--sin-planificador]
        [--golden data/golden_set_v2.jsonl] [--splits test]

Si el presupuesto se agota DURANTE el planificador, las consultas restantes se registran como
``no_ejecutada_presupuesto`` (se guardan los resultados de recuperación y los planes obtenidos).
"""

from __future__ import annotations

import argparse
import asyncio
import faulthandler
import json
import math
import re
import sys
import time
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
import metrics as M  # noqa: E402

CONFIGS = ["bm25", "denso", "denso_exp", "plataforma"]
ETIQUETAS = {
    "bm25": "(a) BM25 léxico",
    "denso": "(b) Denso",
    "denso_exp": "(c) Denso + expansión",
    "plataforma": "(d) Plataforma completa",
}
PROFUNDIDAD = int(common.load_config()["recuperacion"]["profundidad_candidatos"])  # 50
K_PLATAFORMA = int(common.load_config()["recuperacion"]["candidatas_series"]["k"])  # 12
UMBRAL_PLATAFORMA = float(common.load_config()["recuperacion"]["candidatas_series"]["distancia_maxima"])
KS = [int(k) for k in common.load_config()["recuperacion"]["valores_k"]]
KMAX = max(KS)


class AbortoPresupuesto(BaseException):
    """Hereda de BaseException para que los ``except Exception`` del backend no lo oculten."""


# ---------------------------------------------------------------------------
# Tokenización BM25
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenizar(texto: str) -> list[str]:
    """minúsculas -> NFKD sin diacríticos -> tokens alfanuméricos ``[a-z0-9]+``."""
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return _TOKEN_RE.findall(t)


# ---------------------------------------------------------------------------
# Instrumentación del backend (solo en este proceso)
# ---------------------------------------------------------------------------

LLM_LLAMADAS: list[dict] = []


def instrumentar_backend(tracker: common.CostTracker) -> None:
    import app.admin.rag_log as rag_log
    import app.analysis.rag as rag
    import app.nlq.llm_orchestrator as llm

    async def _save_rag_log_noop(**_kwargs):  # no escribe en rag_query_logs
        return None

    rag_log.save_rag_log = _save_rag_log_noop

    async def _embed_eval(text: str) -> list[float]:
        try:
            return await common.embed_query_cached(text, tracker)
        except common.PresupuestoExcedido as exc:
            raise AbortoPresupuesto(str(exc)) from exc

    rag.embed_query = _embed_eval

    client = llm.get_openai_client()  # lru_cache: la misma instancia que usa todo el backend
    completions = client.chat.completions
    original = completions.create

    async def _create(*args, **kwargs):
        model = kwargs.get("model", "")
        msgs = kwargs.get("messages") or []
        est_in = max(1, sum(len(str(m.get("content", ""))) for m in msgs) // 3)
        try:
            tracker.ensure_can_spend(model, est_in, int(kwargs.get("max_tokens") or 1000))
        except common.PresupuestoExcedido as exc:
            raise AbortoPresupuesto(str(exc)) from exc
        resp = await original(*args, **kwargs)
        u = getattr(resp, "usage", None)
        pin = int(getattr(u, "prompt_tokens", 0) or 0)
        pout = int(getattr(u, "completion_tokens", 0) or 0)
        contenido = ""
        try:
            contenido = resp.choices[0].message.content or ""
        except Exception:
            pass
        LLM_LLAMADAS.append({
            "modelo": model,
            "temperatura": kwargs.get("temperature"),
            "tokens_entrada": pin,
            "tokens_salida": pout,
            "respuesta": contenido,
        })
        try:
            tracker.register(model, pin, pout, etiqueta="planificador")
        except common.PresupuestoExcedido as exc:
            raise AbortoPresupuesto(str(exc)) from exc
        return resp

    completions.create = _create


# ---------------------------------------------------------------------------
# Recuperación por configuración
# ---------------------------------------------------------------------------

async def cargar_documentos_series() -> list[dict]:
    """Lee ``ref_id`` y ``content`` de los documentos ``series`` de ``rag_documents``."""
    from sqlalchemy import select

    from app.core.db import get_session
    from app.core.models import RagDocument

    async with get_session() as session:
        res = await session.execute(
            select(RagDocument.ref_id, RagDocument.content).where(RagDocument.doc_type == "series")
        )
        return [{"codigo": str(r).strip().upper(), "texto": c} for r, c in res.all()]


def ranking_bm25(bm25, codigos: list[str], query: str) -> list[dict]:
    import numpy as np

    scores = bm25.get_scores(tokenizar(query))
    # Orden estable: puntaje desc., desempate por código (determinista)
    idx = np.lexsort((np.array(codigos), -scores))[:PROFUNDIDAD]
    return [{"codigo": codigos[i], "puntaje": float(scores[i])} for i in idx]


HUELLA_CORPUS: dict[str, str] = {}
_CACHE_RANKINGS: Optional[common.DiskCache] = None


async def con_reintentos(nombre: str, args: tuple, fn, intentos: int = 4):
    """Caché de rankings (clave = función, argumentos, hash del corpus de la BD) y reintentos
    ante cortes de red con el pooler de Supabase. Los rankings son deterministas dado el
    corpus y el embedding de la consulta (ambos fijos), por lo que cachearlos no altera el
    resultado; solo evita repetir cientos de consultas a pgvector."""
    global _CACHE_RANKINGS
    if _CACHE_RANKINGS is None:
        _CACHE_RANKINGS = common.DiskCache("oe1_rankings")
    # La clave incluye el commit: tras cambiar el código de recuperación se vuelve a medir
    # contra pgvector en lugar de reutilizar rankings de otra versión.
    key = common.DiskCache.make_key(nombre, args, HUELLA_CORPUS.get("hash"),
                                    common.git_info().get("commit"))
    hit = _CACHE_RANKINGS.get(key)
    if hit is not None:
        return hit
    for i in range(intentos):
        try:
            out = await fn(*args)
            break
        except AbortoPresupuesto:
            raise
        except Exception as exc:
            if i == intentos - 1:
                raise
            print(f"[OE1] reintento {i + 1} de {nombre} tras {type(exc).__name__}")
            await asyncio.sleep(3 * (i + 1))
    _CACHE_RANKINGS.set(key, out)
    return out


async def ranking_denso(texto_consulta: str) -> list[dict]:
    return await con_reintentos("denso", (texto_consulta,), _ranking_denso)


async def ranking_plataforma(query: str, max_distance: float) -> list[dict]:
    return await con_reintentos("plataforma", (query, max_distance), _ranking_plataforma)


async def _ranking_denso(texto_consulta: str) -> list[dict]:
    from app.analysis.rag import retrieve

    docs = await retrieve(texto_consulta, k=PROFUNDIDAD, doc_types=["series"], max_distance=1.0)
    return [
        {"codigo": str(d["ref_id"]).strip().upper(), "distancia": d.get("distance")}
        for d in docs
    ]


async def _ranking_plataforma(query: str, max_distance: float) -> list[dict]:
    from app.analysis.rag import series_candidates_for_query

    rows = await series_candidates_for_query(query, k=K_PLATAFORMA, max_distance=max_distance)
    return _filas_plataforma(rows)


def _filas_plataforma(rows: list[dict]) -> list[dict]:
    return [
        {
            "codigo": str(r["code"]).strip().upper(),
            "distancia": r.get("rag_distance"),
            "puntaje_rrf": r.get("rag_score"),
            # rag_origen (híbrido): ambos | denso | bm25 | expansion_regional
            "origen": r.get("rag_origen") or (
                "denso" if r.get("rag_distance") is not None else "expansion_regional"),
        }
        for r in rows
    ]


async def ranking_plataforma_barrido(query: str, denso: list[dict], max_distance: float) -> list[dict]:
    """(d) con otro umbral sin repetir pgvector: misma composición que
    ``series_candidates_for_query`` (denso de la consulta original, profundidad 50, + BM25,
    ``fuse_series_candidates`` con los parámetros por defecto del módulo)."""
    import app.analysis.rag as rag

    assert not rag._HYBRID_EXPAND_DENSE and not rag._HYBRID_EXPAND_BM25  # noqa: SLF001
    assert rag._HYBRID_DEPTH == PROFUNDIDAD  # noqa: SLF001
    dense_docs = [{"ref_id": r["codigo"], "distance": r["distancia"]} for r in denso]
    bm25_hits = await rag.bm25_rank_series(query, rag._HYBRID_DEPTH)  # noqa: SLF001
    rows = rag.fuse_series_candidates(query, dense_docs, bm25_hits, k=K_PLATAFORMA,
                                      max_distance=max_distance)
    return _filas_plataforma(rows)


def metricas_consulta(codigos: list[str], rel: dict[str, int]) -> dict:
    m = M.retrieval_metrics(codigos, rel, KS)
    m.pop("rr", None)
    m["mrr@12"] = M.reciprocal_rank(codigos, rel, KMAX)
    m["n_devueltos"] = len(codigos)
    return m


def claves_metricas() -> list[str]:
    keys = ["mrr@12"]
    for k in KS:
        keys += [f"p@{k}", f"r@{k}", f"ndcg@{k}"]
    return keys + ["n_devueltos"]


# ---------------------------------------------------------------------------
# Estadística
# ---------------------------------------------------------------------------

def comparar_pareado(x: list[float], y: list[float], semilla: int, n_boot: int = 10000) -> dict:
    """Diferencia media (x - y) con IC 95 % bootstrap pareado (percentil) y Wilcoxon."""
    import numpy as np
    from scipy.stats import wilcoxon

    x_arr, y_arr = np.asarray(x, float), np.asarray(y, float)
    d = x_arr - y_arr
    rng = np.random.default_rng(semilla)
    idx = rng.integers(0, len(d), size=(n_boot, len(d)))
    medias = d[idx].mean(axis=1)
    lo, hi = np.percentile(medias, [2.5, 97.5])
    out: dict[str, Any] = {
        "n": int(len(d)),
        "media_x": float(x_arr.mean()),
        "media_y": float(y_arr.mean()),
        "diferencia_media": float(d.mean()),
        "ic95_bootstrap": [float(lo), float(hi)],
        "ic_excluye_cero": bool(lo > 0 or hi < 0),
        "n_bootstrap": n_boot,
        "semilla": semilla,
        "n_x_mejor": int((d > 0).sum()),
        "n_y_mejor": int((d < 0).sum()),
        "n_empates": int((d == 0).sum()),
    }
    if (d != 0).sum() == 0:
        out["wilcoxon"] = {"estadistico": None, "p_valor": None,
                           "nota": "todas las diferencias son cero"}
    else:
        res = wilcoxon(x_arr, y_arr, zero_method="wilcox", alternative="two-sided")
        out["wilcoxon"] = {"estadistico": float(res.statistic), "p_valor": float(res.pvalue),
                           "zero_method": "wilcox (descarta empates)",
                           "n_no_empates": int((d != 0).sum())}
    return out


# ---------------------------------------------------------------------------
# Planificador
# ---------------------------------------------------------------------------

def _mes_menos(n: int) -> str:
    hoy = date.today()
    y, m = divmod(hoy.month - 1 - n, 12)
    return f"{hoy.year + y}-{m + 1:02d}"


def evaluar_periodo(esperado: Optional[dict], desde: str, hasta: str) -> dict:
    """Criterio de coincidencia de periodo (documentado en el informe).

    - ``exacto``: ``date_from == desde`` y ``date_to == hasta`` (AAAA-MM). Si ``hasta`` es
      ``null`` (periodo abierto, p. ej. «desde 2020») se exige ``date_to`` dentro de los últimos
      12 meses respecto de la fecha de ejecución.
    - ``cubre``: el rango del plan contiene al esperado (``date_from <= desde`` y
      ``date_to >= hasta``), criterio tolerante (p. ej. pedir dic-2024 y recibir todo 2024).
    - Instancias con ``periodo_esperado = null`` no son evaluables (``None``).
    """
    if not esperado:
        return {"exacto": None, "cubre": None}
    e_desde, e_hasta = esperado.get("desde"), esperado.get("hasta")
    if e_hasta is None:
        reciente = hasta >= _mes_menos(12)
        return {"exacto": bool(desde == e_desde and reciente),
                "cubre": bool(desde <= e_desde and reciente)}
    return {"exacto": bool(desde == e_desde and hasta == e_hasta),
            "cubre": bool(desde <= e_desde and hasta >= e_hasta)}


def evaluar_analisis(esperado: Optional[str], analysis_type: str, n_series: int,
                     mapa: dict) -> Optional[bool]:
    """``panorama`` no tiene valor interno en config: acierta si analysis_type == 'overview'
    (valor que sí existe en el planificador) o si el plan trae >= 3 series."""
    if not esperado:
        return None
    if esperado == "panorama":
        return analysis_type == "overview" or n_series >= 3
    return analysis_type == mapa.get(esperado)


def _codigos_propuestos_por_llm(respuestas: list[str]) -> list[str]:
    """Códigos que el LLM escribió en su JSON (antes de la validación del backend)."""
    out: list[str] = []
    for raw in respuestas:
        try:
            data = json.loads(raw)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        for c in data.get("series") or []:
            out.append(str(c).strip().upper())
        for opt in data.get("options") or []:
            if isinstance(opt, dict):
                for c in opt.get("series") or []:
                    out.append(str(c).strip().upper())
    return out


async def ejecutar_planificador(item: dict, cache: common.DiskCache, modelo: str,
                                timeout_s: float = 90.0) -> dict:
    import app.nlq.llm_orchestrator as llm
    from app.analysis.rag import apply_regional_overview_if_needed

    key = common.DiskCache.make_key("plan_query_oe1", item["texto"], modelo,
                                    common.git_info().get("commit"))
    hit = cache.get(key)
    if hit is not None:
        hit["desde_cache"] = True
        hit.setdefault("tipo_resultado", "plan" if hit.get("error") is None else "error")
        return hit

    n0 = len(LLM_LLAMADAS)
    t0 = time.monotonic()
    error = None
    tipo_resultado = "plan"
    # Volcado de pilas si la consulta sigue bloqueada 30 s después del tiempo límite
    # (diagnóstico de bloqueos síncronos que asyncio.wait_for no puede cancelar).
    faulthandler.dump_traceback_later(timeout_s + 30, repeat=False, file=sys.stderr)
    try:
        # Tiempo límite por consulta: una consulta colgada se registra como "timeout"
        # en lugar de bloquear la corrida (la corrida de b0589c9 quedó >90 min detenida).
        outcome = await asyncio.wait_for(llm.plan_query(item["texto"]), timeout=timeout_s)
        if isinstance(outcome, llm.OutOfDomain):
            # Negativa fuera de dominio: plan sin series (se registra como tal).
            tipo_resultado = "fuera_de_dominio"
            plan = {"series": [], "date_from": "", "date_to": "",
                    "analysis_type": "fuera_de_dominio", "used_llm": bool(outcome.used_llm),
                    "confidence": None}
        else:
            if isinstance(outcome, llm.ClarificationNeeded):
                # El sistema pediría aclaración al usuario (ask_user=True); se cuenta aparte
                # y, como OE1 mide la localización de series, se ejecutan las opciones
                # ofrecidas (equivale a que el usuario acepte la lectura propuesta).
                tipo_resultado = "aclaracion" if outcome.ask_user else "plan"
                outcome = llm._auto_execute_from_clarification(item["texto"], outcome)  # noqa: SLF001
            outcome = apply_regional_overview_if_needed(item["texto"], outcome)
            plan = {
                "series": list(outcome.series),
                "date_from": outcome.date_from,
                "date_to": outcome.date_to,
                "analysis_type": outcome.analysis_type,
                "used_llm": bool(outcome.used_llm),
                "confidence": outcome.confidence,
            }
    except AbortoPresupuesto:
        raise
    except asyncio.TimeoutError:
        tipo_resultado = "timeout"
        error = f"timeout: plan_query superó {timeout_s:.0f} s"
        plan = None
    except Exception as exc:  # se registra; no se oculta
        tipo_resultado = "error"
        error = f"{type(exc).__name__}: {exc}"
        plan = None
    finally:
        faulthandler.cancel_dump_traceback_later()
    llamadas = LLM_LLAMADAS[n0:]
    res = {
        "plan": plan,
        "tipo_resultado": tipo_resultado,
        "error": error,
        "latencia_s": round(time.monotonic() - t0, 3),
        "llm_llamadas": len(llamadas),
        "llm_tokens_entrada": sum(c["tokens_entrada"] for c in llamadas),
        "llm_tokens_salida": sum(c["tokens_salida"] for c in llamadas),
        "llm_temperaturas": sorted({str(c["temperatura"]) for c in llamadas}),
        "codigos_propuestos_llm": _codigos_propuestos_por_llm([c["respuesta"] for c in llamadas]),
        "fecha_ejecucion": date.today().isoformat(),
    }
    if error is None:
        cache.set(key, res)
    res["desde_cache"] = False
    return res


# ---------------------------------------------------------------------------
# Figuras
# ---------------------------------------------------------------------------

COLORES = {"bm25": "#2a78d6", "denso": "#eb6834", "denso_exp": "#1baf7a", "plataforma": "#eda100"}


def _estilo_ejes(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color("#52514e")
    ax.spines["bottom"].set_color("#52514e")
    ax.tick_params(colors="#52514e")
    ax.yaxis.grid(True, color="#e6e5e0", linewidth=0.8)
    ax.set_axisbelow(True)


def figuras(resumen_test: dict, por_tipo_test: dict, barrido: dict, n_test: int) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    figdir = common.eval_path(common.load_config()["rutas"]["figuras"])
    figdir.mkdir(parents=True, exist_ok=True)
    out: list[Path] = []
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 11})

    # 1) Barras por configuración: métricas@8 + MRR@12
    met = [("p@8", "Precision@8"), ("r@8", "Recall@8"), ("ndcg@8", "nDCG@8"), ("mrr@12", "MRR@12")]
    fig, ax = plt.subplots(figsize=(8.5, 4.2), dpi=150)
    x = np.arange(len(met))
    w = 0.2
    for i, c in enumerate(CONFIGS):
        vals = [resumen_test[c][m] or 0 for m, _ in met]
        bars = ax.bar(x + (i - 1.5) * w, vals, w * 0.92, color=COLORES[c], label=ETIQUETAS[c])
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.2f}", ha="center",
                    va="bottom", fontsize=7, color="#52514e")
    ax.set_xticks(x, [lbl for _, lbl in met])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Valor medio")
    ax.set_title(f"OE1 — Localización de series por configuración (test, n = {n_test})")
    _estilo_ejes(ax)
    ax.legend(frameon=False, fontsize=8, ncol=2, loc="upper left")
    fig.tight_layout()
    p = figdir / f"{common.result_stem('oe1_metricas_por_configuracion')}.png"
    fig.savefig(p)
    plt.close(fig)
    out.append(p)

    # 2) MRR@12 por tipo
    tipos = sorted(next(iter(por_tipo_test.values())).keys())
    fig, ax = plt.subplots(figsize=(8.5, 4.2), dpi=150)
    x = np.arange(len(tipos))
    for i, c in enumerate(CONFIGS):
        vals = [por_tipo_test[c][t]["mrr@12"] or 0 for t in tipos]
        ax.bar(x + (i - 1.5) * w, vals, w * 0.92, color=COLORES[c], label=ETIQUETAS[c])
    ax.set_xticks(x, [f"{t}\n(n = {por_tipo_test[CONFIGS[0]][t]['n']})" for t in tipos])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("MRR@12")
    ax.set_title("OE1 — MRR@12 por tipo de consulta (test)")
    _estilo_ejes(ax)
    ax.legend(frameon=False, fontsize=8, ncol=2, loc="upper right")
    fig.tight_layout()
    p = figdir / f"{common.result_stem('oe1_mrr_por_tipo')}.png"
    fig.savefig(p)
    plt.close(fig)
    out.append(p)

    # 3) Barrido de umbral: Recall@8 y fracción descartada (dos paneles, un eje cada uno)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4), dpi=150)
    for c, nombre in (("denso", ETIQUETAS["denso"]), ("plataforma", ETIQUETAS["plataforma"])):
        filas = barrido["test"][c]
        ts = [f["umbral"] for f in filas]
        ax1.plot(ts, [f["r@8"] for f in filas], marker="o", markersize=5, linewidth=2,
                 color=COLORES[c], label=nombre)
        ax2.plot(ts, [f["fraccion_descartada"] for f in filas], marker="o", markersize=5,
                 linewidth=2, color=COLORES[c], label=nombre)
    for ax in (ax1, ax2):
        ax.axvline(UMBRAL_PLATAFORMA, color="#8a8984", linestyle="--", linewidth=1)
        ax.text(UMBRAL_PLATAFORMA + 0.003, 0.02, "0,72 (sistema)", fontsize=7, color="#52514e")
        ax.set_xlabel("Distancia coseno máxima")
        ax.set_ylim(0, 1.02)
        _estilo_ejes(ax)
    ax1.set_ylabel("Recall@8")
    ax1.set_title("Recall@8 según el umbral (test)")
    ax2.set_ylabel("Fracción de vecinos descartados")
    ax2.set_title("Documentos descartados por el umbral (test)")
    ax1.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    p = figdir / f"{common.result_stem('oe1_barrido_umbral')}.png"
    fig.savefig(p)
    plt.close(fig)
    out.append(p)
    return out


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------

def umbrales_barrido() -> list[float]:
    cfg = common.load_config()["recuperacion"]["barrido_umbral"]
    vals, t = [], float(cfg["desde"])
    while t <= float(cfg["hasta"]) + 1e-9:
        vals.append(round(t, 2))
        t += float(cfg["paso"])
    if UMBRAL_PLATAFORMA not in vals:
        vals.append(UMBRAL_PLATAFORMA)
    return sorted(vals)


async def principal_async(args, items: list[dict], tracker: common.CostTracker,
                          items_plan: list[dict]) -> dict:
    from rank_bm25 import BM25Okapi

    from app.analysis.rag import expand_query_for_rag
    from app.catalog.metadata_catalog import get_catalog

    instrumentar_backend(tracker)

    # (a) índice BM25 sobre el texto almacenado en la BD
    docs = await cargar_documentos_series()
    docs.sort(key=lambda d: d["codigo"])
    codigos = [d["codigo"] for d in docs]
    t0 = time.monotonic()
    bm25 = BM25Okapi([tokenizar(d["texto"]) for d in docs])
    info_bm25 = {"n_documentos": len(docs), "segundos_construccion": round(time.monotonic() - t0, 2),
                 "k1": bm25.k1, "b": bm25.b, "epsilon": bm25.epsilon,
                 "tokenizacion": "minúsculas + NFKD sin diacríticos + [a-z0-9]+; sin stopwords ni stemming",
                 "texto": "rag_documents.content (doc_type='series')"}
    print(f"[OE1] BM25 construido sobre {len(docs)} documentos series de rag_documents")

    umbrales = umbrales_barrido()
    por_consulta: list[dict] = []
    for n, it in enumerate(items, 1):
        q = it["texto"]
        q_exp = expand_query_for_rag(q)
        rk = {
            "bm25": ranking_bm25(bm25, codigos, q),
            "denso": await ranking_denso(q),
            "denso_exp": await ranking_denso(q_exp),
            "plataforma": await ranking_plataforma(q, UMBRAL_PLATAFORMA),
        }
        barrido_d = {}
        for t in umbrales:
            barrido_d[f"{t:.2f}"] = await ranking_plataforma_barrido(q, rk["denso"], t)
        # Verificación: la recomposición coincide con la llamada real en el umbral del sistema
        coincide = ([r["codigo"] for r in barrido_d[f"{UMBRAL_PLATAFORMA:.2f}"]]
                    == [r["codigo"] for r in rk["plataforma"]])
        if not coincide:
            print(f"[OE1] AVISO {it['id']}: recomposición del barrido != llamada real en "
                  f"{UMBRAL_PLATAFORMA}", flush=True)
        barrido_d[f"{UMBRAL_PLATAFORMA:.2f}"] = rk["plataforma"]  # en 0,72 manda la llamada real
        por_consulta.append({
            "barrido_coincide_en_umbral_sistema": coincide,
            "id": it["id"], "tipo": it["tipo"], "split": it["split"], "texto": q,
            "texto_expandido": q_exp, "relevantes": common.relevance_map(it),
            "rankings": rk, "barrido_plataforma": barrido_d,
        })
        print(f"[OE1] {n}/{len(items)} {it['id']} gasto={tracker.total_usd:.4f} USD", flush=True)

    # Planificador
    planes: dict[str, dict] = {}
    sin_presupuesto = None
    if not args.sin_planificador:
        import app.nlq.llm_orchestrator as llm

        modelo = llm._openai_model()  # noqa: SLF001
        cache = common.DiskCache("planificador_oe1")
        t_inicio = time.monotonic()
        for n, it in enumerate(items_plan, 1):
            if sin_presupuesto:
                planes[it["id"]] = {"plan": None, "tipo_resultado": "no_ejecutada_presupuesto",
                                    "error": sin_presupuesto, "latencia_s": None,
                                    "llm_llamadas": 0, "llm_tokens_entrada": 0,
                                    "llm_tokens_salida": 0, "llm_temperaturas": [],
                                    "codigos_propuestos_llm": [], "desde_cache": False}
                continue
            print(f"[OE1] plan {n}/{len(items_plan)} {it['id']} ({it['split']}/{it['tipo']}) inicio "
                  f"t+{time.monotonic() - t_inicio:.0f}s", flush=True)
            # Reintento solo si plan_query lanzó una excepción (p. ej. red); un timeout no
            # se reintenta (acota la duración de la corrida) y queda registrado como tal.
            try:
                for intento in range(3):
                    planes[it["id"]] = await ejecutar_planificador(it, cache, modelo,
                                                                   args.timeout_planificador)
                    planes[it["id"]]["intentos"] = intento + 1
                    if planes[it["id"]]["tipo_resultado"] != "error":
                        break
                    await asyncio.sleep(3)
            except AbortoPresupuesto as exc:
                sin_presupuesto = f"presupuesto agotado: {exc}"
                print(f"[OE1] PRESUPUESTO agotado en {it['id']}; resto sin ejecutar", flush=True)
                planes.pop(it["id"], None)
                planes[it["id"]] = {"plan": None, "tipo_resultado": "no_ejecutada_presupuesto",
                                    "error": sin_presupuesto, "latencia_s": None,
                                    "llm_llamadas": 0, "llm_tokens_entrada": 0,
                                    "llm_tokens_salida": 0, "llm_temperaturas": [],
                                    "codigos_propuestos_llm": [], "desde_cache": False}
                continue
            p = planes[it["id"]]
            print(f"[OE1] plan {n}/{len(items_plan)} {it['id']} -> {p['tipo_resultado']} "
                  f"{(p['plan'] or {}).get('series')} err={p['error']} "
                  f"lat={p['latencia_s']}s cache={p['desde_cache']} "
                  f"gasto={tracker.total_usd:.4f} USD", flush=True)

    return {"por_consulta": por_consulta, "planes": planes, "bm25": info_bm25,
            "umbrales": umbrales, "catalogo": get_catalog(),
            "planificador_presupuesto_agotado": sin_presupuesto}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--presupuesto", type=float, default=0.30,
                    help="Tope de gasto estimado (USD) para esta corrida")
    ap.add_argument("--sin-planificador", action="store_true")
    ap.add_argument("--timeout-planificador", type=float, default=90.0,
                    help="Tiempo límite (s) por consulta del planificador; al superarlo se "
                         "registra 'timeout' y se pasa a la siguiente")
    ap.add_argument("--golden", default=None,
                    help="Ruta del golden set (relativa a evaluation/); por defecto "
                         "config.yaml :: golden_set_activo")
    ap.add_argument("--splits", default="test",
                    help="Splits a evaluar, separados por comas (por defecto: test)")
    args = ap.parse_args()

    cfg = common.load_config()
    golden_rel = args.golden or cfg.get("golden_set_activo") or cfg["golden_set"]["ruta"]
    golden_path = common.eval_path(golden_rel)
    golden_sha = common.file_sha256(golden_path)
    splits = [s.strip() for s in args.splits.split(",") if s.strip()]
    print(f"[OE1] Golden set: {golden_path} (sha256 {golden_sha}); splits: {splits}")
    estado = common.init_backend(db=True)
    if not estado.get("bd") or not estado.get("openai"):
        print(f"[OE1] Backend no disponible (bd={estado.get('bd')}, openai={estado.get('openai')}). "
              "No se simula: abortando.")
        return 2

    import app.nlq.llm_orchestrator as llm

    modelo_gen = llm._openai_model()  # noqa: SLF001
    huella_bd = common.corpus_fingerprint_db()
    huella_local = common.corpus_fingerprint_local()
    HUELLA_CORPUS.update(huella_bd or {})
    sincronizado = bool(huella_bd and huella_bd["hash"] == huella_local["hash"])
    print(f"[OE1] Corpus BD: {huella_bd and huella_bd['n_documentos']} docs; "
          f"sincronizado con el CSV: {sincronizado}")

    tracker = common.CostTracker(budget_usd=float(args.presupuesto),
                                 prices=cfg["precios_usd_por_millon"])
    todos = [json.loads(l) for l in golden_path.read_text(encoding="utf-8").splitlines()
             if l.strip()]
    todos = [i for i in todos if i["split"] in splits]
    tipos_series = cfg["golden_set"]["tipos_series"]
    items = [i for i in todos if i["tipo"] in tipos_series]
    items.sort(key=lambda i: (i["split"], i["tipo"], i["id"]))
    # Planificador: primero los tipos de series (métricas principales), luego fuera_de_dominio
    # y conceptual (comportamiento); si el presupuesto se agota, se pierde lo menos crítico.
    orden_tipo = {t: n for n, t in enumerate(tipos_series + ["fuera_de_dominio", "conceptual"])}
    items_plan = sorted(todos, key=lambda i: (i["split"], orden_tipo.get(i["tipo"], 99),
                                              i["tipo"], i["id"]))
    print(f"[OE1] Instancias de recuperación: {len(items)}; planificador: {len(items_plan)}")

    abortado = None
    try:
        res = asyncio.run(principal_async(args, items, tracker, items_plan))
    except AbortoPresupuesto as exc:
        abortado = str(exc)
        print(f"[OE1] ABORTADO por presupuesto: {abortado}")
        res = None

    if res is None:
        common.save_results("oe1_abortado", {"motivo": abortado, "costo": tracker.summary()},
                            prov=common.provenance(corpus=huella_bd, extra={
                                "golden_set": {"ruta": golden_rel, "sha256": golden_sha},
                                "golden_set_sha256": golden_sha}))
        return 3

    por_consulta, planes, catalogo = res["por_consulta"], res["planes"], res["catalogo"]
    semilla = int(cfg["semilla"])
    keys = claves_metricas()

    # --- métricas por consulta y configuración
    filas: list[dict] = []
    for pc in por_consulta:
        rel = pc["relevantes"]
        for c in CONFIGS:
            lista = [r["codigo"] for r in pc["rankings"][c]]
            m = metricas_consulta(lista, rel)
            pc.setdefault("metricas", {})[c] = m
            filas.append({"id": pc["id"], "tipo": pc["tipo"], "split": pc["split"],
                          "configuracion": c, "texto": pc["texto"],
                          "top12": " ".join(lista[:KMAX]),
                          "relevantes": " ".join(f"{k}:{v}" for k, v in rel.items()), **m})

    resumen: dict[str, dict] = {}
    por_tipo: dict[str, dict] = {}
    for split in splits:
        resumen[split], por_tipo[split] = {}, {}
        for c in CONFIGS:
            recs = [f for f in filas if f["split"] == split and f["configuracion"] == c]
            resumen[split][c] = M.aggregate(recs, keys)
            por_tipo[split][c] = M.aggregate_by(recs, "tipo", keys)

    # --- (d) devuelve menos de k
    menos_k = {}
    for split in splits:
        ns = [len(pc["rankings"]["plataforma"]) for pc in por_consulta if pc["split"] == split]
        exp = [sum(1 for r in pc["rankings"]["plataforma"] if r["origen"] == "expansion_regional")
               for pc in por_consulta if pc["split"] == split]
        solo_bm25 = [sum(1 for r in pc["rankings"]["plataforma"] if r["origen"] == "bm25")
                     for pc in por_consulta if pc["split"] == split]
        menos_k[split] = {
            "n_consultas": len(ns),
            "media_devueltos": sum(ns) / len(ns),
            "consultas_con_menos_de_12": sum(1 for n in ns if n < 12),
            "consultas_con_menos_de_8": sum(1 for n in ns if n < 8),
            "consultas_con_menos_de_5": sum(1 for n in ns if n < 5),
            "consultas_vacias": sum(1 for n in ns if n == 0),
            "media_anadidos_por_expansion_regional": sum(exp) / len(exp),
            "media_aportados_solo_por_bm25": sum(solo_bm25) / len(solo_bm25),
        }

    # --- barrido de umbral
    barrido: dict[str, dict] = {}
    filas_barrido: list[dict] = []
    for split in splits:
        barrido[split] = {"denso": [], "plataforma": []}
        pcs = [pc for pc in por_consulta if pc["split"] == split]
        for t in res["umbrales"]:
            # (b) denso: ranking de profundidad PROFUNDIDAD filtrado por distancia <= t
            recs_b, desc_b, vacias_b = [], 0, 0
            recs_d, desc_d, vacias_d, devueltos_d = [], 0, 0, 0
            for pc in pcs:
                rb = pc["rankings"]["denso"]
                lista_b = [r["codigo"] for r in rb if r["distancia"] is not None and r["distancia"] <= t]
                desc_b += sum(1 for r in rb[:KMAX] if r["distancia"] is None or r["distancia"] > t)
                vacias_b += int(not lista_b)
                recs_b.append(metricas_consulta(lista_b, pc["relevantes"]))
                # (d) plataforma con max_distance=t; descartados entre los 24 vecinos que pide
                rd = pc["barrido_plataforma"][f"{t:.2f}"]
                lista_d = [r["codigo"] for r in rd]
                # vecinos que la plataforma híbrida pide a pgvector: top-50 de la consulta original
                vecinos = pc["rankings"]["denso"][:PROFUNDIDAD]
                desc_d += sum(1 for r in vecinos if r["distancia"] is None or r["distancia"] > t)
                vacias_d += int(not lista_d)
                devueltos_d += len(lista_d)
                recs_d.append(metricas_consulta(lista_d, pc["relevantes"]))
            n = len(pcs)
            vecinos_d = PROFUNDIDAD
            for c, recs, desc, base, vac in (("denso", recs_b, desc_b, KMAX, vacias_b),
                                             ("plataforma", recs_d, desc_d, vecinos_d, vacias_d)):
                agg = M.aggregate(recs, keys)
                fila = {"split": split, "configuracion": c, "umbral": t,
                        **{k: agg[k] for k in ("r@5", "r@8", "r@12", "mrr@12", "ndcg@8")},
                        "vecinos_examinados_por_consulta": base,
                        "descartados_total": desc,
                        "descartados_media_por_consulta": desc / n,
                        "fraccion_descartada": desc / (base * n),
                        "consultas_sin_resultados": vac,
                        "media_devueltos": agg["n_devueltos"]}
                barrido[split][c].append(fila)
                filas_barrido.append(fila)

    # --- comparaciones estadísticas (test y dev)
    estadistica: dict[str, dict] = {}
    for split in splits:
        pcs = [pc for pc in por_consulta if pc["split"] == split]
        estadistica[split] = {}
        for x, y in (("plataforma", "bm25"), ("denso", "bm25"), ("plataforma", "denso"),
                     ("denso_exp", "denso")):
            for met in ("mrr@12", "r@8"):
                xs = [pc["metricas"][x][met] for pc in pcs]
                ys = [pc["metricas"][y][met] for pc in pcs]
                estadistica[split][f"{x}_vs_{y}__{met}"] = comparar_pareado(xs, ys, semilla)

    # --- planificador
    plan_filas: list[dict] = []
    resumen_plan: dict[str, Any] = {}
    if planes:
        mapa = cfg["mapa_analisis"]
        kind_esperado = {"responder": "plan", "aclarar": "aclaracion", "negarse": "fuera_de_dominio"}
        for it in items_plan:
            pc = {"id": it["id"], "tipo": it["tipo"], "split": it["split"], "texto": it["texto"],
                  "relevantes": common.relevance_map(it)}
            p = planes[it["id"]]
            plan = p["plan"] or {}
            series = plan.get("series") or []
            validos = [c for c in series if catalogo.get(c) is not None]
            propuestos = p.get("codigos_propuestos_llm") or []
            prop_validos = [c for c in propuestos if catalogo.get(c) is not None]
            rel = pc["relevantes"]
            per = (evaluar_periodo(it.get("periodo_esperado"), plan.get("date_from", ""),
                                   plan.get("date_to", "")) if plan else
                   {"exacto": None if not it.get("periodo_esperado") else False,
                    "cubre": None if not it.get("periodo_esperado") else False})
            ana = (evaluar_analisis(it.get("analisis_esperado"), plan.get("analysis_type", ""),
                                    len(series), mapa) if plan else
                   (None if not it.get("analisis_esperado") else False))
            plan_filas.append({
                "id": pc["id"], "tipo": pc["tipo"], "split": pc["split"], "texto": pc["texto"],
                "comportamiento_esperado": it.get("comportamiento_esperado"),
                "tipo_resultado": p.get("tipo_resultado"),
                "comportamiento_ok": (None if p.get("tipo_resultado") == "no_ejecutada_presupuesto"
                                      else p.get("tipo_resultado")
                                      == kind_esperado.get(it.get("comportamiento_esperado"))),
                "error": p["error"], "series_plan": " ".join(series),
                "n_series": len(series), "n_codigos_validos": len(validos),
                "todos_validos": (len(validos) == len(series) and bool(series)) if plan else False,
                "codigos_llm_propuestos": " ".join(propuestos),
                "n_codigos_llm_propuestos": len(propuestos),
                "n_codigos_llm_validos": len(prop_validos),
                "top1": series[0] if series else None,
                "top1_relevante": (series[0] in rel) if (series and rel) else (None if not rel else False),
                "top1_idoneo": (rel.get(series[0]) == 2) if (series and rel) else (None if not rel else False),
                "alguna_relevante": bool(set(series) & set(rel)) if rel else None,
                "date_from": plan.get("date_from"), "date_to": plan.get("date_to"),
                "periodo_esperado": json.dumps(it.get("periodo_esperado"), ensure_ascii=False),
                "periodo_exacto": per["exacto"], "periodo_cubre": per["cubre"],
                "analysis_type": plan.get("analysis_type"),
                "analisis_esperado": it.get("analisis_esperado"), "analisis_ok": ana,
                "used_llm": plan.get("used_llm"), "latencia_s": p["latencia_s"],
                "llm_llamadas": p["llm_llamadas"], "llm_tokens_entrada": p["llm_tokens_entrada"],
                "llm_tokens_salida": p["llm_tokens_salida"],
                "llm_temperaturas": ",".join(p["llm_temperaturas"]),
                "desde_cache": p["desde_cache"],
            })

        def _lat(fs: list[dict]) -> list[float]:
            return [f["latencia_s"] for f in fs
                    if not f["desde_cache"] and f["latencia_s"] is not None]

        def _resumir(fs: list[dict]) -> dict:
            n_cod = sum(f["n_series"] for f in fs)
            n_val = sum(f["n_codigos_validos"] for f in fs)
            n_prop = sum(f["n_codigos_llm_propuestos"] for f in fs)
            n_prop_val = sum(f["n_codigos_llm_validos"] for f in fs)
            return {
                "n": len(fs),
                "errores": sum(1 for f in fs if f["error"]),
                "n_plan": sum(1 for f in fs if f["tipo_resultado"] == "plan"),
                "n_fuera_de_dominio": sum(1 for f in fs if f["tipo_resultado"] == "fuera_de_dominio"),
                "n_aclaracion": sum(1 for f in fs if f["tipo_resultado"] == "aclaracion"),
                "n_timeout": sum(1 for f in fs if f["tipo_resultado"] == "timeout"),
                "n_error": sum(1 for f in fs if f["tipo_resultado"] == "error"),
                "n_no_ejecutada_presupuesto": sum(1 for f in fs if f["tipo_resultado"]
                                                  == "no_ejecutada_presupuesto"),
                "pct_comportamiento_ok": M.rate(f["comportamiento_ok"] for f in fs),
                "codigos_plan_total": n_cod,
                "pct_codigos_plan_validados": (n_val / n_cod) if n_cod else None,
                "pct_planes_100pct_validos": M.rate(f["todos_validos"] for f in fs),
                "codigos_propuestos_llm_total": n_prop,
                "pct_codigos_propuestos_llm_existentes": (n_prop_val / n_prop) if n_prop else None,
                "pct_top1_relevante": M.rate(f["top1_relevante"] for f in fs),
                "n_top1_evaluables": sum(1 for f in fs if f["top1_relevante"] is not None),
                "pct_top1_idoneo": M.rate(f["top1_idoneo"] for f in fs),
                "pct_alguna_relevante_en_plan": M.rate(f["alguna_relevante"] for f in fs),
                "pct_periodo_exacto": M.rate(f["periodo_exacto"] for f in fs),
                "pct_periodo_cubre": M.rate(f["periodo_cubre"] for f in fs),
                "n_periodo_evaluables": sum(1 for f in fs if f["periodo_exacto"] is not None),
                "pct_analisis_ok": M.rate(f["analisis_ok"] for f in fs),
                "n_analisis_evaluables": sum(1 for f in fs if f["analisis_ok"] is not None),
                "pct_used_llm": M.rate(f["used_llm"] for f in fs),
                "latencia_s_p50": M.p50(_lat(fs)),
                "latencia_s_p95": M.p95(_lat(fs)),
                "latencia_s_media": (sum(_lat(fs)) / len(_lat(fs))) if _lat(fs) else None,
                "latencia_s_max": max(_lat(fs), default=None),
            }

        def _matriz(fs: list[dict]) -> dict:
            out: dict[str, dict] = {}
            for f in fs:
                e = f["comportamiento_esperado"] or "?"
                out.setdefault(e, {})
                out[e][f["tipo_resultado"]] = out[e].get(f["tipo_resultado"], 0) + 1
            return out

        for split in splits:
            fs = [f for f in plan_filas if f["split"] == split]
            fs_series = [f for f in fs if f["tipo"] in tipos_series]
            resumen_plan[split] = {
                "global": _resumir(fs_series),
                "global_todas_las_instancias": _resumir(fs),
                "comportamiento": {
                    "matriz_esperado_vs_obtenido": _matriz(fs),
                    "por_comportamiento_esperado": {
                        e: _resumir([f for f in fs if f["comportamiento_esperado"] == e])
                        for e in sorted({f["comportamiento_esperado"] for f in fs})},
                },
                "por_tipo": {t: _resumir([f for f in fs if f["tipo"] == t])
                             for t in sorted({f["tipo"] for f in fs})}}
        resumen_plan["criterios"] = {
            "codigos_validados": "código del plan final existe en el catálogo CSV (get_catalog().get). "
                                 "Se reporta también la tasa sobre los códigos que el LLM escribió en su "
                                 "JSON antes de la validación del backend.",
            "top1": "primer código del plan ∈ series_relevantes (cualquier grado); 'idóneo' = grado 2. "
                    "Instancias sin series relevantes no son evaluables.",
            "periodo": evaluar_periodo.__doc__,
            "analisis": "analysis_type == mapa_analisis[analisis_esperado] (config.yaml); "
                        + (evaluar_analisis.__doc__ or ""),
            "tipo_resultado": "plan | fuera_de_dominio (OutOfDomain: plan sin series, cuenta como "
                              "fallo en top-1/códigos) | aclaracion (ClarificationNeeded con "
                              "ask_user=True: se cuenta aparte y se ejecutan sus opciones con "
                              "_auto_execute_from_clarification para medir la localización) | "
                              "timeout (plan_query superó --timeout-planificador; sin plan, cuenta "
                              "como fallo; no se reintenta) | error (excepción tras 3 intentos).",
            "timeout_planificador_s": args.timeout_planificador,
            "comportamiento": "tipo_resultado esperado según comportamiento_esperado: responder -> "
                              "plan, aclarar -> aclaracion, negarse -> fuera_de_dominio. 'global' "
                              "resume solo los tipos de series (localización); "
                              "'global_todas_las_instancias' incluye conceptual y fuera_de_dominio.",
            "presupuesto_agotado": res.get("planificador_presupuesto_agotado"),
        }

    prov = common.provenance(corpus=huella_bd, extra={
        "modelos": {**common.provenance(corpus=huella_bd)["modelos"],
                    "generador_efectivo_backend": modelo_gen},
        "corpus_local_csv": huella_local,
        "golden_set": {"ruta": golden_rel, "sha256": golden_sha, "splits_evaluados": splits},
        "golden_set_sha256": golden_sha,  # sustituye al de config golden_set.ruta (v1)
        "script_run_oe1_sha256": common.file_sha256(Path(__file__).resolve()),
        "recuperacion_plataforma": "series_candidates_for_query híbrida (BM25 + denso, RRF; "
                                   "commit 8ab1b7b)",
        "corpus_bd_sincronizado_con_csv": sincronizado,
        "costo": tracker.summary(),
        "parametros": {"profundidad": PROFUNDIDAD, "k_plataforma": K_PLATAFORMA,
                       "umbral_plataforma": UMBRAL_PLATAFORMA, "valores_k": KS,
                       "umbrales_barrido": res["umbrales"], "bm25": res["bm25"],
                       "presupuesto_usd": args.presupuesto,
                       "timeout_planificador_s": args.timeout_planificador},
        "efectos_laterales_neutralizados": ["save_rag_log (sin escritura en rag_query_logs)"],
    })

    salida = {
        "descripcion": "OE1: BM25 vs denso vs denso+expansión vs plataforma (híbrida); barrido de "
                       "umbral; planificador",
        "golden_set": golden_rel,
        "n_instancias": {s: sum(1 for i in items if i["split"] == s) for s in splits},
        "n_instancias_planificador": {s: sum(1 for i in items_plan if i["split"] == s)
                                      for s in splits},
        "verificacion_barrido_plataforma": {
            "consultas": len(por_consulta),
            "coinciden_con_llamada_real_en_umbral_sistema": sum(
                1 for pc in por_consulta if pc["barrido_coincide_en_umbral_sistema"]),
        },
        "resumen": resumen, "por_tipo": por_tipo, "plataforma_menos_de_k": menos_k,
        "barrido_umbral": barrido, "estadistica": estadistica, "planificador": resumen_plan,
        "por_consulta": [{k: v for k, v in pc.items()} for pc in por_consulta],
        "planes_crudos": planes,
    }
    rutas = {}
    rutas["oe1"] = common.save_results("oe1_recuperacion", salida, prov=prov, rows=filas)
    rutas["barrido"] = common.save_results("oe1_barrido_umbral", barrido, prov=prov, rows=filas_barrido)
    if plan_filas:
        rutas["plan"] = common.save_results("oe1_planificador", resumen_plan, prov=prov, rows=plan_filas)
    figs = (figuras(resumen["test"], por_tipo["test"], barrido, salida["n_instancias"]["test"])
            if "test" in splits else [])

    print("\n[OE1] Archivos escritos:")
    for v in rutas.values():
        for p in v.values():
            print("  ", p)
    for f in figs:
        print("  ", f)
    print(f"[OE1] Gasto estimado: {tracker.total_usd:.4f} USD en {tracker.llamadas} llamadas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
