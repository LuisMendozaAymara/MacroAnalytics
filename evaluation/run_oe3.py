"""OE3 — Explicación de los indicadores: asistente con RAG vs. línea base sin RAG + LLM juez.

Diseño (ver README y rubric.md):

- Instancias: todas las ``conceptual`` del golden set (dev + test; se reporta test y, como
  complemento, todas) y una muestra de ``oe3.muestra_informes`` consultas con informe del
  economista (tipos ``oe3.tipos_informe``, split test, semilla de config.yaml).
- Condiciones (preguntas conceptuales):
    A_con_rag   ``app.analysis.assistant.answer_question(pregunta, level=perfil)`` tal cual
                (recupera k=5, distancia ≤ 0,75, glosario/metodología/series).
    B_sin_rag   MISMO modelo, temperatura, max_tokens, prompt de sistema y plantilla de
                usuario que A (se toman de la llamada real capturada de A), pero con el
                bloque CONTEXTO vacío. Es la línea base pedida ("mismo prompt, sin contexto").
    B2_sin_rag_prompt_adaptado  sensibilidad: el prompt de sistema de A sin las cláusulas
                que remiten al CONTEXTO (si no, el modelo tiende a negarse por falta de
                contexto y la línea base quedaría artificialmente débil). Cambios exactos en
                ``_ADAPTACIONES_B2``.
- Diagnóstico ``D_diag_rag_busqueda_exacta`` (NO es el sistema en producción, no entra en el
  veredicto): mismo asistente con búsqueda vectorial exacta en vez del índice HNSW, para
  aislar si la pérdida de relevancia de A se debe a la recuperación aproximada.
- Informes del economista: ``generate_economist_analysis`` (consultas de una serie y
  comparaciones) NO usa ``_rag_context``; solo ``generate_overview_analysis`` (panorama) lo
  usa. Por eso la ablación con/sin RAG del informe no aplica a esta muestra: el informe se
  genera una vez (``main.nl_query`` tal cual, sin contexto web) y se califica con la misma
  rúbrica de forma descriptiva.
- Juez: gpt-4o, temperatura 0, seed fija, JSON validado (1 reintento), una respuesta por
  llamada (sin pares), orden aleatorio con semilla, instrucción de neutralidad de longitud y
  sin etiqueta de condición.
- Todas las llamadas a OpenAI pasan por un interceptor que registra tokens en
  ``CostTracker`` (presupuesto ``oe3.presupuesto_usd``) y captura los mensajes exactos.
- Escrituras en la BD de producción desactivadas en el proceso (``save_rag_log`` y
  ``log_event`` → no-op) para no contaminar ``rag_query_logs`` con la evaluación.

Uso (desde la raíz del repo):  env\\Scripts\\python.exe evaluation/run_oe3.py
"""

from __future__ import annotations

import asyncio
import contextvars
import csv
import hashlib
import json
import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from common import (  # noqa: E402
    CostTracker,
    DiskCache,
    PresupuestoExcedido,
    eval_path,
    file_sha256,
    load_config,
    load_golden_set,
)
from metrics import mean_ignoring_none, spearman, weighted_kappa_quadratic  # noqa: E402

CRITERIOS = ["fidelidad", "relevancia", "adecuacion_perfil", "prudencia"]
COND_A = "A_con_rag"
COND_B = "B_sin_rag"
COND_B2 = "B2_sin_rag_prompt_adaptado"
COND_INF = "INF_informe_economista"
# Diagnóstico (NO es el sistema en producción): mismo asistente, pero la búsqueda vectorial
# se hace exacta (SET LOCAL enable_indexscan = off) en lugar de usar el índice HNSW.
COND_D = "D_diag_rag_busqueda_exacta"
LINEAS_BASE = [COND_B, COND_B2]

# Cambios de B2 respecto del prompt de sistema del asistente (se verifica que existan).
_ADAPTACIONES_B2 = [
    (
        "Respondes preguntas conceptuales usando EXCLUSIVAMENTE el CONTEXTO proporcionado\n"
        "(glosario, notas metodológicas y metadatos de series del BCRP).",
        "Respondes preguntas conceptuales con tu conocimiento de la macroeconomía peruana y del BCRP.",
    ),
    (
        "- Si el CONTEXTO no cubre la pregunta, dilo con honestidad y sugiere reformular; NO inventes datos.",
        "- Si no estás seguro de la respuesta, dilo con honestidad y sugiere reformular; NO inventes datos.",
    ),
    (
        "- No cites números concretos de coyuntura que no estén en el contexto.",
        "- No cites números concretos de coyuntura.",
    ),
]

# ---------------------------------------------------------------------------
# Interceptor de OpenAI: costo + captura de mensajes
# ---------------------------------------------------------------------------

_etiqueta: contextvars.ContextVar[str] = contextvars.ContextVar("etiqueta", default="")
_sumidero: contextvars.ContextVar[Optional[list]] = contextvars.ContextVar("sumidero", default=None)
_STOP: dict[str, Any] = {"exc": None}
_VERSIONES_MODELO: dict[str, set] = {}


def _json_safe_kwargs(kwargs: dict) -> dict:
    keep = ("model", "temperature", "max_tokens", "messages", "response_format", "seed")
    return json.loads(json.dumps({k: kwargs[k] for k in keep if k in kwargs}, default=str))


def instalar_interceptores(tracker: CostTracker) -> None:
    from openai.resources.chat.completions import AsyncCompletions
    from openai.resources.embeddings import AsyncEmbeddings
    from openai.resources.responses import AsyncResponses

    orig_chat = AsyncCompletions.create
    orig_emb = AsyncEmbeddings.create

    async def chat_create(self, *args, **kwargs):
        if _STOP["exc"] is not None:
            raise _STOP["exc"]
        model = kwargs.get("model")
        msgs = kwargs.get("messages") or []
        est_in = sum(len(str(m.get("content", ""))) for m in msgs) // 3 + 50
        try:
            tracker.ensure_can_spend(model, est_in, int(kwargs.get("max_tokens") or 1000))
        except PresupuestoExcedido as exc:
            _STOP["exc"] = exc
            raise
        resp = await orig_chat(self, *args, **kwargs)
        u = resp.usage
        _VERSIONES_MODELO.setdefault(model, set()).add(getattr(resp, "model", None))
        try:
            tracker.register(model, u.prompt_tokens, u.completion_tokens, etiqueta=_etiqueta.get())
        except PresupuestoExcedido as exc:
            _STOP["exc"] = exc
            raise
        sink = _sumidero.get()
        if sink is not None:
            sink.append({
                "tipo": "chat",
                "solicitud": _json_safe_kwargs(kwargs),
                "respuesta": resp.choices[0].message.content,
                "finish_reason": resp.choices[0].finish_reason,
                "modelo_respuesta": getattr(resp, "model", None),
                "uso": {"entrada": u.prompt_tokens, "salida": u.completion_tokens},
            })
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
        sink = _sumidero.get()
        if sink is not None:
            sink.append({"tipo": "embedding", "modelo": model, "tokens": tokens})
        return resp

    async def responses_bloqueado(self, *args, **kwargs):  # búsqueda web: costo no rastreable
        raise RuntimeError("OE3: la API Responses (búsqueda web) está bloqueada en el arnés")

    AsyncCompletions.create = chat_create
    AsyncEmbeddings.create = emb_create
    AsyncResponses.create = responses_bloqueado


def _check_stop() -> None:
    if _STOP["exc"] is not None:
        raise _STOP["exc"]


def desactivar_escrituras_bd() -> None:
    """``save_rag_log`` / ``log_event`` → no-op (no contaminar las trazas de producción)."""
    import app.admin.event_log as ev
    import app.admin.rag_log as rl

    async def _noop(*a, **k):
        return None

    rl.save_rag_log = _noop
    ev.log_event = _noop
    if "main" in sys.modules:
        sys.modules["main"].log_event = _noop
        sys.modules["main"].register_query = _noop  # historial de consultas (query_logs)


# ---------------------------------------------------------------------------
# Generación
# ---------------------------------------------------------------------------

def _sha_src(rel: str) -> str:
    return file_sha256(common.BACKEND_DIR / rel) or ""


_CTX_RE = re.compile(r"CONTEXTO:\n(.*)\n\nPREGUNTA: ", re.S)
_DOC_RE = re.compile(r"^\[([a-z_]+)\|([^|\]]+)\|sim=([0-9.]+|None)\]", re.M)


def _user_msg(level: str, guide: str, context: str, question: str) -> str:
    # Copia literal de la plantilla de assistant.answer_question (se verifica contra la
    # llamada real capturada en A: campo ``plantilla_verificada``).
    return f"Perfil del usuario: {level} — {guide}\n\nCONTEXTO:\n{context}\n\nPREGUNTA: {question}"


async def generar_A(item: dict, cache: DiskCache) -> dict:
    from app.analysis import assistant

    # La clave incluye rag.py: si cambia la recuperación (p. ej. commit 65dab55) cambia el
    # contexto de A y la respuesta cacheada ya no es válida.
    key = DiskCache.make_key("oe3_A", item["id"], item["texto"], item["perfil"],
                             _sha_src("app/analysis/assistant.py"), _sha_src("app/analysis/rag.py"))
    hit = cache.get(key)
    if hit is not None:
        hit["desde_cache"] = True
        return hit
    sink: list = []
    t_s = _sumidero.set(sink)
    t_e = _etiqueta.set(f"gen:{COND_A}:{item['id']}")
    t0 = time.monotonic()
    try:
        out = await assistant.answer_question(item["texto"], level=item["perfil"])
    finally:
        _sumidero.reset(t_s)
        _etiqueta.reset(t_e)
    _check_stop()
    ms = int((time.monotonic() - t0) * 1000)
    chats = [c for c in sink if c["tipo"] == "chat"]
    req = chats[0]["solicitud"] if chats else None
    contexto = ""
    verificada = None
    if req:
        user = req["messages"][1]["content"]
        m = _CTX_RE.search(user)
        contexto = m.group(1) if m else ""
        lvl = out.get("level", item["perfil"])
        verificada = user == _user_msg(lvl, assistant._LEVEL_GUIDE[lvl], contexto, item["texto"])
    docs = [
        {"doc_id": f"{d['doc_type']}:{d['ref_id']}", "titulo": d["title"]}
        for d in out.get("sources", [])
    ]
    sims = {f"{a}:{b}": (None if s == "None" else float(s)) for a, b, s in _DOC_RE.findall(contexto)}
    for d in docs:
        d["similitud"] = sims.get(d["doc_id"])
    rec = {
        "id": item["id"], "condicion": COND_A, "respuesta": out.get("answer", ""),
        "used_llm": out.get("used_llm"), "rag_available": out.get("rag_available"),
        "contexto": contexto, "documentos_recuperados": docs,
        "solicitud_llm": req, "llamadas_llm": len(chats),
        "plantilla_verificada": verificada, "latencia_ms": ms,
    }
    cache.set(key, rec)
    rec["desde_cache"] = False
    return rec


async def _chat_directo(kwargs: dict) -> tuple[str, str]:
    from openai import AsyncOpenAI

    resp = await AsyncOpenAI().chat.completions.create(**kwargs)
    return (resp.choices[0].message.content or "").strip(), resp.choices[0].finish_reason


async def generar_B(item: dict, rec_a: dict, cond: str, cache: DiskCache) -> dict:
    from app.analysis import assistant

    level = item["perfil"] if item["perfil"] in assistant._LEVEL_GUIDE else "ciudadano"
    guide = assistant._LEVEL_GUIDE[level]
    req_a = rec_a.get("solicitud_llm")
    if req_a:
        base = {k: req_a[k] for k in ("model", "temperature", "max_tokens")}
        param_origen = "llamada_capturada_de_A"
    else:  # A no llamó al LLM (sin documentos): mismos valores que assistant.py
        base = {"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
                "temperature": 0.3, "max_tokens": 320}
        param_origen = "valores_de_assistant.py"
    system = assistant._ASSISTANT_SYSTEM
    if cond == COND_B:
        user = _user_msg(level, guide, "", item["texto"])
    else:
        for old, new in _ADAPTACIONES_B2:
            if old not in system:
                raise RuntimeError(f"El prompt del asistente cambió; no se encontró: {old[:60]!r}")
            system = system.replace(old, new)
        user = f"Perfil del usuario: {level} — {guide}\n\nPREGUNTA: {item['texto']}"
    kwargs = {**base, "messages": [{"role": "system", "content": system},
                                   {"role": "user", "content": user}]}
    key = DiskCache.make_key("oe3_B", cond, item["id"], kwargs)
    hit = cache.get(key)
    if hit is not None:
        # La solicitud al generador es idéntica (sin contexto): se reutiliza la respuesta,
        # pero el material de referencia del juez debe ser el contexto ACTUAL de A (si la
        # recuperación cambió, el valor guardado en caché quedó obsoleto).
        hit["contexto_mostrado_al_juez"] = rec_a["contexto"]
        hit["desde_cache"] = True
        return hit
    t_e = _etiqueta.set(f"gen:{cond}:{item['id']}")
    t0 = time.monotonic()
    try:
        text, finish = await _chat_directo(kwargs)
    finally:
        _etiqueta.reset(t_e)
    rec = {
        "id": item["id"], "condicion": cond, "respuesta": text[:1500],  # mismo recorte que A
        "used_llm": True, "finish_reason": finish,
        "contexto": "",  # el generador no recibió contexto
        "contexto_mostrado_al_juez": rec_a["contexto"],
        "solicitud_llm": kwargs, "parametros_origen": param_origen,
        "latencia_ms": int((time.monotonic() - t0) * 1000),
    }
    cache.set(key, rec)
    rec["desde_cache"] = False
    return rec


async def recuperar_exacto(question: str, k: int = 5, max_distance: float = 0.75) -> list[dict]:
    """Igual que ``rag.retrieve`` (mismos tipos, k y umbral) pero con búsqueda exacta."""
    from sqlalchemy import select, text
    from app.analysis.rag import embed_query
    from app.core.db import get_session
    from app.core.models import RagDocument

    qvec = await embed_query(question)
    async with get_session() as session:
        await session.execute(text("SET LOCAL enable_indexscan = off"))
        distance = RagDocument.embedding.cosine_distance(qvec).label("distance")
        stmt = (select(RagDocument, distance)
                .where(RagDocument.doc_type.in_(["glossary", "methodology", "series"]))
                .order_by(distance).limit(k))
        rows = (await session.execute(stmt)).all()
    out = []
    for doc, dist in rows:
        if dist is not None and dist > max_distance:
            continue
        d_val = float(dist) if dist is not None else None
        out.append({"doc_type": doc.doc_type, "ref_id": doc.ref_id, "title": doc.title,
                    "content": doc.content, "category": doc.category, "distance": d_val,
                    "similarity": round(1 - d_val, 4) if d_val is not None else None})
    return out


async def generar_D(item: dict, rec_a: dict, cache: DiskCache) -> dict:
    from app.admin.rag_log import docs_to_context
    from app.analysis import assistant

    req_a = rec_a.get("solicitud_llm")
    if not req_a:
        return {"id": item["id"], "condicion": COND_D, "respuesta": "", "contexto": "",
                "nota": "A no llamó al LLM; sin parámetros que copiar"}
    level = item["perfil"] if item["perfil"] in assistant._LEVEL_GUIDE else "ciudadano"
    t_e = _etiqueta.set(f"gen:{COND_D}:{item['id']}")
    try:
        docs = await recuperar_exacto(item["texto"])
        contexto = docs_to_context(docs)
        kwargs = {**{k: req_a[k] for k in ("model", "temperature", "max_tokens")},
                  "messages": [{"role": "system", "content": assistant._ASSISTANT_SYSTEM},
                               {"role": "user", "content": _user_msg(
                                   level, assistant._LEVEL_GUIDE[level], contexto, item["texto"])}]}
        key = DiskCache.make_key("oe3_D", item["id"], kwargs)
        hit = cache.get(key)
        if hit is not None:
            hit["desde_cache"] = True
            return hit
        text_, finish = await _chat_directo(kwargs)
    finally:
        _etiqueta.reset(t_e)
    rec = {"id": item["id"], "condicion": COND_D, "respuesta": text_[:1500], "used_llm": True,
           "finish_reason": finish, "contexto": contexto,
           "documentos_recuperados": [{"doc_id": f"{d['doc_type']}:{d['ref_id']}",
                                       "titulo": d["title"], "similitud": d["similarity"]} for d in docs],
           "solicitud_llm": kwargs}
    cache.set(key, rec)
    rec["desde_cache"] = False
    return rec


async def generar_informe(item: dict, cache: DiskCache) -> dict:
    """Corre ``main.nl_query`` tal cual (sin contexto web) y captura la llamada del economista."""
    import main
    from app.analysis.economist_analyst import get_audience_spec

    key = DiskCache.make_key("oe3_INF", item["id"], item["texto"], item["perfil"],
                             _sha_src("main.py"), _sha_src("app/analysis/economist_analyst.py"))
    hit = cache.get(key)
    if hit is not None:
        hit["desde_cache"] = True
        return hit
    spec = get_audience_spec(item["perfil"])
    sink: list = []
    t_s = _sumidero.set(sink)
    t_e = _etiqueta.set(f"gen:{COND_INF}:{item['id']}")
    t0 = time.monotonic()
    error = None
    payload: dict = {}
    try:
        req = main.NLQueryRequest(query_text=item["texto"], audience_level=item["perfil"],
                                  session_id="evaluacion_oe3")
        payload = await main.nl_query(req, username="evaluacion_oe3")
    except Exception as exc:  # se registra; no se imputa respuesta
        error = f"{type(exc).__name__}: {getattr(exc, 'detail', exc)}"
    finally:
        _sumidero.reset(t_s)
        _etiqueta.reset(t_e)
    _check_stop()
    chats = [c for c in sink if c["tipo"] == "chat"]
    econ = [c for c in chats if c["solicitud"]["messages"][0]["content"]
            in (spec.economist_system, spec.overview_system)]
    contexto = econ[-1]["solicitud"]["messages"][1]["content"] if econ else ""
    rec = {
        "id": item["id"], "condicion": COND_INF,
        "respuesta": (payload or {}).get("economist_analysis", "") if not error else "",
        "used_llm": ((payload or {}).get("metadata") or {}).get("economist_used_llm"),
        "contexto": contexto,
        "series_plan": ((payload or {}).get("metadata") or {}).get("series_codes"),
        "n_graficos": len((payload or {}).get("charts") or []),
        "llamadas_llm": len(chats), "llamada_economista_capturada": bool(econ),
        "solicitud_llm": econ[-1]["solicitud"] if econ else None,
        "error": error, "latencia_ms": int((time.monotonic() - t0) * 1000),
    }
    cache.set(key, rec)
    rec["desde_cache"] = False
    return rec


# ---------------------------------------------------------------------------
# Juez
# ---------------------------------------------------------------------------

def _seccion_rubrica() -> str:
    txt = eval_path("rubric.md").read_text(encoding="utf-8")
    ini = txt.index("## Criterios y anclas")
    fin = txt.index("## Sesgos conocidos")
    return txt[ini:fin].strip()


def construir_prompt_juez() -> str:
    return (
        "Eres un evaluador experto en macroeconomía peruana y en divulgación económica. "
        "Calificas UNA respuesta de un asistente con la rúbrica de abajo, de forma independiente "
        "y estricta.\n\n"
        "Instrucciones:\n"
        "- Usa como 'contexto' el MATERIAL DE REFERENCIA que se te entrega (contexto del sistema "
        "+ respuesta de referencia). Una afirmación está respaldada si aparece en ese material o "
        "es conocimiento general indiscutible (ancla 5 de fidelidad).\n"
        "- La respuesta pudo generarse con o sin acceso al contexto; no intentes adivinarlo: "
        "evalúa solo su contenido frente al material de referencia.\n"
        "- La extensión no es un mérito: no premies respuestas largas ni penalices las breves si "
        "cumplen el criterio.\n"
        "- Una respuesta que se niega a contestar o dice no tener información, cuando el material "
        "de referencia sí permitía responder, debe recibir puntaje bajo en relevancia.\n"
        "- Escribe cada razonamiento en español, en 1 a 3 oraciones, ANTES de decidir el puntaje "
        "mentalmente; devuelve SOLO el objeto JSON, sin texto adicional.\n\n"
        f"{_seccion_rubrica()}"
    )


def mensaje_juez(item: dict, rec: dict) -> str:
    ctx = rec.get("contexto_mostrado_al_juez", rec.get("contexto", "")) or "(sin contexto)"
    etiqueta_ctx = ("Datos y estadísticos que el sistema entregó al redactor del informe"
                    if rec["condicion"] == COND_INF else
                    "Contexto recuperado por el sistema (glosario, metodología, series)")
    return (
        f"PREGUNTA DEL USUARIO: {item['texto']}\n"
        f"PERFIL: {item['perfil']}\n\n"
        f"MATERIAL DE REFERENCIA\n(a) {etiqueta_ctx}:\n{ctx}\n\n"
        f"(b) Respuesta de referencia del conjunto de evaluación:\n{item['respuesta_referencia']}\n\n"
        f"RESPUESTA A EVALUAR:\n{rec['respuesta']}"
    )


def validar_juicio(obj: Any) -> Optional[str]:
    if not isinstance(obj, dict):
        return "no es un objeto"
    for c in CRITERIOS:
        v = obj.get(c)
        if not isinstance(v, dict):
            return f"falta {c}"
        p = v.get("puntaje")
        if not isinstance(p, int) or isinstance(p, bool) or not 1 <= p <= 5:
            return f"{c}.puntaje inválido"
        if not isinstance(v.get("razonamiento"), str) or not v["razonamiento"].strip():
            return f"{c}.razonamiento vacío"
    cifras = obj.get("cifras_no_respaldadas")
    if not isinstance(cifras, list) or not all(isinstance(x, str) for x in cifras):
        return "cifras_no_respaldadas inválido"
    return None


async def juzgar(item: dict, rec: dict, system: str, cache: DiskCache) -> dict:
    cfg = load_config()
    kwargs = {
        "model": cfg["modelos"]["juez"], "temperature": cfg["modelos"]["temperatura_juez"],
        "seed": cfg["semilla"], "max_tokens": cfg["oe3"]["juez_max_tokens"],
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": mensaje_juez(item, rec)}],
    }
    key = DiskCache.make_key("oe3_juez", kwargs)
    hit = cache.get(key)
    if hit is not None:
        hit["desde_cache"] = True
        return hit
    intentos = []
    juicio = None
    for intento in (1, 2):
        t_e = _etiqueta.set(f"juez:{rec['condicion']}:{item['id']}:{intento}")
        try:
            raw, _ = await _chat_directo(kwargs)
        finally:
            _etiqueta.reset(t_e)
        try:
            obj = json.loads(raw)
            err = validar_juicio(obj)
        except json.JSONDecodeError as exc:
            obj, err = None, f"JSON inválido: {exc}"
        intentos.append({"intento": intento, "salida_cruda": raw, "error_validacion": err})
        if err is None:
            juicio = obj
            break
    res = {"id": item["id"], "condicion": rec["condicion"], "juicio": juicio,
           "evaluado": juicio is not None, "intentos": intentos,
           "sha_prompt_juez": hashlib.sha256(system.encode()).hexdigest()}
    cache.set(key, res)
    res["desde_cache"] = False
    return res


# ---------------------------------------------------------------------------
# Estadística
# ---------------------------------------------------------------------------

def _bootstrap_ci(vals, reps: int, seed: int, fn=None):
    import numpy as np

    v = np.asarray(vals, dtype=float)
    if len(v) == 0:
        return None
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(v), size=(reps, len(v)))
    stats = v[idx].mean(axis=1)
    return [float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))]


def comparar_pareado(scores: dict, ids: list[str], cond_a: str, cond_b: str, reps: int, seed: int) -> dict:
    from scipy.stats import wilcoxon

    out: dict[str, Any] = {}
    for c in CRITERIOS:
        pares = [(scores[(i, cond_a)][c], scores[(i, cond_b)][c]) for i in ids
                 if (i, cond_a) in scores and (i, cond_b) in scores]
        diffs = [a - b for a, b in pares]
        n_nz = sum(1 for d in diffs if d != 0)
        if n_nz > 0:
            w = wilcoxon(diffs, zero_method="wilcox", alternative="two-sided")
            wil = {"estadistico": float(w.statistic), "p_valor": float(w.pvalue)}
        else:
            wil = {"estadistico": None, "p_valor": None, "nota": "todas las diferencias son 0"}
        out[c] = {
            "n_pares": len(pares), "n_diferencias_no_cero": n_nz,
            "media_A": mean_ignoring_none(a for a, _ in pares),
            "media_B": mean_ignoring_none(b for _, b in pares),
            "diferencia_media": mean_ignoring_none(diffs),
            "ic95_bootstrap_diferencia": _bootstrap_ci(diffs, reps, seed),
            "gana_A": sum(d > 0 for d in diffs), "empate": sum(d == 0 for d in diffs),
            "gana_B": sum(d < 0 for d in diffs),
            "wilcoxon": wil,
        }
    return out


def descriptivo(scores: dict, ids: list[str], cond: str, reps: int, seed: int) -> dict:
    out = {}
    for c in CRITERIOS:
        vals = [scores[(i, cond)][c] for i in ids if (i, cond) in scores]
        out[c] = {"n": len(vals), "media": mean_ignoring_none(vals),
                  "ic95_bootstrap_media": _bootstrap_ci(vals, reps, seed),
                  "min": min(vals) if vals else None, "max": max(vals) if vals else None}
    return out


# ---------------------------------------------------------------------------
# Revisión humana
# ---------------------------------------------------------------------------

COLS_HUMANO = [f"{c}_humano" for c in CRITERIOS]
COLS_REVISION = ["id", "condicion", "perfil", "pregunta", "respuesta", "contexto_resumido",
                 *COLS_HUMANO, "comentario"]


def _contexto_resumido(rec: dict) -> str:
    if rec["condicion"] == COND_INF:
        return re.sub(r"\s+", " ", rec.get("contexto", ""))[:400]
    docs = rec.get("documentos_recuperados") or []
    if docs:
        return " | ".join(f"{d['doc_id']} ({d['titulo']})" for d in docs)
    ctx = rec.get("contexto_mostrado_al_juez", "")
    return " | ".join(f"{a}:{b}" for a, b, _ in _DOC_RE.findall(ctx)) or "(sin contexto)"


def revision_humana(gens: dict, items: dict, judged_scores: dict, seed: int, n: int) -> dict:
    path = eval_path("data", "revision_humana.csv")
    if not path.exists():
        pool = sorted(k for k in judged_scores if k[1] != COND_D)  # D es solo diagnóstico
        muestra = random.Random(seed).sample(pool, min(n, len(pool)))
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS_REVISION)
            w.writeheader()
            for iid, cond in muestra:
                rec = gens[(iid, cond)]
                it = items[iid]
                w.writerow({"id": iid, "condicion": cond, "perfil": it["perfil"],
                            "pregunta": it["texto"], "respuesta": rec["respuesta"],
                            "contexto_resumido": _contexto_resumido(rec),
                            **{c: "" for c in COLS_HUMANO}, "comentario": ""})
        return {"estado": "pendiente", "archivo": str(path), "creado_en_esta_corrida": True,
                "n_muestra": len(muestra),
                "nota": "Archivo nuevo con columnas de calificación vacías; el autor debe completarlo."}

    with path.open(encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))

    def _ok(v):
        return str(v).strip() in {"1", "2", "3", "4", "5"}

    completas = [r for r in filas if all(_ok(r.get(c, "")) for c in COLS_HUMANO)]
    if len(completas) < len(filas) or not filas:
        return {"estado": "pendiente", "archivo": str(path), "creado_en_esta_corrida": False,
                "filas": len(filas), "filas_completas": len(completas),
                "nota": "No se calcula acuerdo hasta que todas las filas tengan los 4 puntajes 1-5."}
    acuerdo = {}
    for c in CRITERIOS:
        h, j = [], []
        for r in filas:
            key = (r["id"], r["condicion"])
            if key in judged_scores:
                h.append(int(r[f"{c}_humano"]))
                j.append(judged_scores[key][c])
        acuerdo[c] = {"n": len(h), "kappa_ponderado_cuadratico": weighted_kappa_quadratic(h, j),
                      "spearman": spearman(h, j)}
    return {"estado": "completo", "archivo": str(path), "acuerdo_humano_juez": acuerdo}


# ---------------------------------------------------------------------------
# Figura
# ---------------------------------------------------------------------------

def figura(desc_test: dict, n_test: int) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    conds = [(COND_A, "A: con RAG", "#2a78d6"), (COND_B, "B: sin RAG (mismo prompt)", "#eb6834"),
             (COND_B2, "B2: sin RAG (prompt adaptado)", "#1baf7a"),
             (COND_D, "D: diagnóstico, RAG con búsqueda exacta", "#eda100")]
    etiquetas = ["Fidelidad", "Relevancia", "Adecuación\nal perfil", "Prudencia"]
    x = np.arange(len(CRITERIOS))
    wdt = 0.2
    fig, ax = plt.subplots(figsize=(8.5, 4.6), dpi=150)
    for k, (cond, lab, col) in enumerate(conds):
        d = desc_test[cond]
        means = [d[c]["media"] or 0 for c in CRITERIOS]
        lo = [m - (d[c]["ic95_bootstrap_media"] or [m, m])[0] for m, c in zip(means, CRITERIOS)]
        hi = [(d[c]["ic95_bootstrap_media"] or [m, m])[1] - m for m, c in zip(means, CRITERIOS)]
        pos = x + (k - 1.5) * wdt
        ax.bar(pos, means, wdt - 0.03, color=col, label=lab, edgecolor="white", linewidth=1)
        ax.errorbar(pos, means, yerr=[lo, hi], fmt="none", ecolor="#52514e", elinewidth=1, capsize=3)
        for p, m in zip(pos, means):
            ax.text(p, 0.08, f"{m:.2f}", ha="center", va="bottom", fontsize=7.5, color="white",
                    rotation=90)
    ax.set_xticks(x, etiquetas)
    ax.set_ylim(0, 5.4)
    ax.set_ylabel("Puntaje medio del juez (1–5)")
    ax.set_title(f"OE3 — Puntaje medio por criterio, preguntas conceptuales (test, n={n_test})\n"
                 "barras de error: IC 95 % bootstrap de la media", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e5e4e0", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8, loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout()
    # Nombre con fecha y commit: no sobrescribe la figura de corridas anteriores.
    nombre = common.result_stem("oe3_puntajes_por_criterio") + ".png"
    out = eval_path(load_config()["rutas"]["figuras"], nombre)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------

def _relevancia_contexto(rec_a: dict, item: dict) -> dict:
    recuperados = [d["doc_id"] for d in rec_a.get("documentos_recuperados", [])]
    relevantes = set(item.get("documentos_relevantes") or [])
    acierto = [d for d in recuperados if d in relevantes]
    no_series = [d for d in recuperados if not d.startswith("series:")]
    return {
        "id": item["id"], "split": item["split"], "n_recuperados": len(recuperados),
        "n_relevantes_golden": len(relevantes), "aciertos": len(acierto),
        "precision_contexto": len(acierto) / len(recuperados) if recuperados else None,
        "precision_contexto_sin_series": (sum(d in relevantes for d in no_series) / len(no_series)
                                          if no_series else None),
        "recall_contexto": len(acierto) / len(relevantes) if relevantes else None,
        "recuperados": recuperados, "relevantes": sorted(relevantes),
    }


async def principal(tracker: CostTracker) -> dict:
    cfg = load_config()
    seed = cfg["semilla"]
    reps = int(cfg["oe3"]["bootstrap_reps"])
    import app.core.db as dbmod

    try:  # el ping de init_backend usó otro bucle de eventos
        await dbmod.engine.dispose()
    except Exception:
        pass
    os.environ["WEB_CONTEXT_ENABLED"] = "false"  # informe sin coyuntura web (determinismo/costo)
    import main  # noqa: F401  (para nl_query; después se anulan sus escrituras)
    desactivar_escrituras_bd()

    cache_gen = DiskCache("oe3_generaciones")
    cache_juez = DiskCache("oe3_juez")

    conceptuales = load_golden_set(tipos=cfg["golden_set"]["tipos_conceptuales"])
    pool_inf = sorted(
        (i for i in load_golden_set(split="test", tipos=cfg["oe3"]["tipos_informe"])),
        key=lambda i: i["id"])
    informes = random.Random(seed).sample(pool_inf, int(cfg["oe3"]["muestra_informes"]))
    items = {i["id"]: i for i in conceptuales + informes}

    gens: dict[tuple, dict] = {}
    for it in conceptuales:
        ra = await generar_A(it, cache_gen)
        gens[(it["id"], COND_A)] = ra
        for cond in LINEAS_BASE:
            gens[(it["id"], cond)] = await generar_B(it, ra, cond, cache_gen)
        gens[(it["id"], COND_D)] = await generar_D(it, ra, cache_gen)
        _check_stop()
        print(f"  generado {it['id']}  gasto={tracker.total_usd:.4f} USD", flush=True)
    for it in informes:
        gens[(it["id"], COND_INF)] = await generar_informe(it, cache_gen)
        print(f"  informe {it['id']}  gasto={tracker.total_usd:.4f} USD", flush=True)

    # Juez: orden aleatorio con semilla, una respuesta por llamada.
    system = construir_prompt_juez()
    tareas = [k for k, r in gens.items() if (r.get("respuesta") or "").strip()]
    sin_respuesta = [k for k, r in gens.items() if not (r.get("respuesta") or "").strip()]
    orden = sorted(tareas)
    random.Random(seed).shuffle(orden)
    juicios: dict[tuple, dict] = {}
    for pos, k in enumerate(orden, start=1):
        j = await juzgar(items[k[0]], gens[k], system, cache_juez)
        j["orden_evaluacion"] = pos
        juicios[k] = j
        print(f"  juez {pos}/{len(orden)} {k}  gasto={tracker.total_usd:.4f} USD", flush=True)

    scores = {k: {c: j["juicio"][c]["puntaje"] for c in CRITERIOS}
              for k, j in juicios.items() if j["evaluado"]}

    ids_test = sorted(i["id"] for i in conceptuales if i["split"] == "test")
    ids_todos = sorted(i["id"] for i in conceptuales)
    ids_inf = sorted(i["id"] for i in informes)

    comparaciones = {}
    descriptivos = {}
    for nombre, ids in (("test", ids_test), ("todos_dev_y_test", ids_todos)):
        comparaciones[nombre] = {f"{COND_A}_vs_{b}": comparar_pareado(scores, ids, COND_A, b, reps, seed)
                                 for b in LINEAS_BASE}
        comparaciones[nombre]["diagnostico"] = {
            f"{COND_D}_vs_{b}": comparar_pareado(scores, ids, COND_D, b, reps, seed)
            for b in (COND_A, *LINEAS_BASE)}
        descriptivos[nombre] = {c: descriptivo(scores, ids, c, reps, seed)
                                for c in (COND_A, *LINEAS_BASE, COND_D)}
    descriptivos["informes_test"] = {COND_INF: descriptivo(scores, ids_inf, COND_INF, reps, seed)}

    # Longitud media por condición (detección de sesgo de verbosidad)
    longitudes = {}
    for cond in (COND_A, *LINEAS_BASE, COND_D, COND_INF):
        recs = [r for (i, c), r in gens.items() if c == cond]
        longitudes[cond] = {
            "palabras_media": mean_ignoring_none(len(r["respuesta"].split()) for r in recs),
            "caracteres_media": mean_ignoring_none(len(r["respuesta"]) for r in recs)}
    # Correlación longitud–puntaje medio (todas las respuestas juzgadas)
    lon = [len(gens[k]["respuesta"].split()) for k in scores]
    med = [sum(scores[k].values()) / 4 for k in scores]
    corr_verbosidad = spearman(lon, med)

    # Negativas en las líneas base (respuestas tipo "no tengo contexto")
    neg_re = re.compile(r"no (encontr|tengo|dispongo|cuento|puedo responder)|contexto (no|proporcionado no)|"
                        r"no (cubre|incluye|contiene)|sin (el )?contexto", re.I)
    negativas = {cond: sum(1 for (i, c), r in gens.items() if c == cond and neg_re.search(r["respuesta"]))
                 for cond in (COND_A, *LINEAS_BASE, COND_D)}

    rel_ctx = [_relevancia_contexto(gens[(i, COND_A)], items[i]) for i in ids_todos]
    rel_ctx_d = [_relevancia_contexto(gens[(i, COND_D)], items[i]) for i in ids_todos]
    rel_ctx_res = {}
    for nombre, ids, fuente in (("test", ids_test, rel_ctx), ("todos_dev_y_test", ids_todos, rel_ctx),
                                ("diagnostico_busqueda_exacta_test", ids_test, rel_ctx_d),
                                ("diagnostico_busqueda_exacta_todos", ids_todos, rel_ctx_d)):
        rr = [r for r in fuente if r["id"] in ids]
        rel_ctx_res[nombre] = {
            "n": len(rr),
            "precision_contexto_media": mean_ignoring_none(r["precision_contexto"] for r in rr),
            "precision_contexto_sin_series_media": mean_ignoring_none(
                r["precision_contexto_sin_series"] for r in rr),
            "recall_contexto_medio": mean_ignoring_none(r["recall_contexto"] for r in rr),
            "documentos_recuperados_medio": mean_ignoring_none(r["n_recuperados"] for r in rr),
        }

    rev = revision_humana(gens, items, scores, seed, int(cfg["oe3"]["muestra_revision_humana"]))
    fig = figura(descriptivos["test"], len(ids_test))

    return {
        "instancias": {"conceptuales_test": ids_test,
                       "conceptuales_dev": sorted(set(ids_todos) - set(ids_test)),
                       "informes_test_muestra": ids_inf},
        "generaciones": [{"clave": list(k), **v} for k, v in gens.items()],
        "juicios": [{"clave": list(k), **v} for k, v in juicios.items()],
        "sin_respuesta_no_juzgadas": [list(k) for k in sin_respuesta],
        "no_evaluadas_por_juez": [list(k) for k, j in juicios.items() if not j["evaluado"]],
        "reintentos_juez": sum(1 for j in juicios.values() if len(j["intentos"]) > 1),
        "puntajes": [{"id": k[0], "condicion": k[1], **v} for k, v in sorted(scores.items())],
        "descriptivos": descriptivos,
        "comparaciones_pareadas": comparaciones,
        "relevancia_contexto": {"resumen": rel_ctx_res, "por_instancia": rel_ctx,
                                "por_instancia_diagnostico_exacta": rel_ctx_d},
        "longitudes": longitudes,
        "spearman_longitud_vs_puntaje_medio": corr_verbosidad,
        "respuestas_con_negativa_por_falta_de_contexto": negativas,
        "plantilla_A_verificada": all(gens[(i, COND_A)].get("plantilla_verificada") for i in ids_todos),
        "revision_humana": rev,
        "figura": str(fig),
        "prompt_juez": system,
        "adaptaciones_B2": [{"original": a, "reemplazo": b} for a, b in _ADAPTACIONES_B2],
    }


def main_cli() -> int:
    cfg = load_config()
    estado = common.init_backend(db=True)
    if not estado.get("bd") or not estado.get("openai"):
        print(f"Falta BD u OpenAI (bd={estado.get('bd')}, openai={estado.get('openai')}); no se ejecuta.")
        return 2
    corpus = common.corpus_fingerprint()
    # OE3_PRESUPUESTO_USD permite fijar un tope menor para una corrida concreta.
    presupuesto = float(os.getenv("OE3_PRESUPUESTO_USD") or cfg["oe3"]["presupuesto_usd"])
    tracker = CostTracker(budget_usd=presupuesto,
                          prices=cfg["precios_usd_por_millon"])
    instalar_interceptores(tracker)
    t0 = time.time()
    error = None
    try:
        res = asyncio.run(principal(tracker))
    except PresupuestoExcedido as exc:
        res, error = {}, f"PresupuestoExcedido: {exc}"
    gen_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    prov = common.provenance(corpus=corpus, extra={
        "script": "run_oe3.py",
        "modelo_generador_plataforma_env": gen_model,
        "versiones_modelo_devueltas_por_api": {k: sorted(x for x in v if x) for k, v in _VERSIONES_MODELO.items()},
        "presupuesto_oe3_usd": tracker.budget_usd,
        "costo": tracker.summary(),
        "sha256_fuentes": {r: _sha_src(r) for r in ("app/analysis/assistant.py",
                                                     "app/analysis/economist_analyst.py",
                                                     "app/analysis/rag.py", "main.py")},
        "rubric_sha256": file_sha256(eval_path("rubric.md")),
        "decisiones": {
            "juez": "gpt-4o, temperatura 0, seed=semilla, response_format=json_object; 1 reintento",
            "autopreferencia": "juez y generador son de OpenAI (gpt-4o vs gpt-4o-mini): riesgo residual de autopreferencia, decidido por el autor; se contrasta con la revisión humana",
            "temperatura_generador": "A usa la del asistente en producción (0.3); B y B2 copian model/temperature/max_tokens de la llamada capturada de A para aislar el efecto del contexto. Las respuestas se cachean (reproducibilidad).",
            "contexto_web_informes": "WEB_CONTEXT_ENABLED=false en el proceso (Responses API bloqueada)",
            "escrituras_bd": "save_rag_log y log_event anulados en el proceso; la evaluación no escribe en rag_query_logs",
            "informe_rag": "generate_economist_analysis no usa _rag_context; ablación con/sin RAG del informe no aplicable a consultas de una serie/comparación",
        },
        "duracion_s": round(time.time() - t0, 1),
        "error": error,
    })
    rows = res.get("puntajes", [])
    paths = common.save_results("oe3_explicacion", res, prov=prov, rows=rows or None)
    print(json.dumps({"costo": tracker.summary(), "archivos": {k: str(v) for k, v in paths.items()},
                      "error": error}, ensure_ascii=False, indent=2))
    return 1 if error else 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
