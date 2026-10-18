"""Nivel de detalle de extremo a extremo: consulta → plan → datos BCRPData → vistas → descripciones.

Uso (desde la raíz del repositorio):
    env\\Scripts\\python.exe evaluation/run_detalle.py ejecutar --etiqueta antes            # sin LLM
    env\\Scripts\\python.exe evaluation/run_detalle.py ejecutar --etiqueta despues
    env\\Scripts\\python.exe evaluation/run_detalle.py ejecutar --etiqueta antes_llm --modo llm
    env\\Scripts\\python.exe evaluation/run_detalle.py resumen results/detalle_v1_antes_<ts>.json
    env\\Scripts\\python.exe evaluation/run_detalle.py comparar results/A.json results/B.json
    env\\Scripts\\python.exe evaluation/run_detalle.py ejecutar --etiqueta antes --conjunto detalle_v2
    env\\Scripts\\python.exe evaluation/run_detalle.py reverificar results/detalle_v1_antes_<ts>.json

    env\\Scripts\\python.exe evaluation/run_detalle.py ejecutar --etiqueta antes --conjunto detalle_v3

Conjuntos: ``data/detalle_v1.jsonl`` y ``data/detalle_v2.jsonl`` (60 preguntas cada uno, hoy de
desarrollo) y ``data/detalle_v3.jsonl`` (90 preguntas, prueba held-out), N1–N6, congelados en
``data/<conjunto>.manifest.json``; el arnés se niega a correr si el sha256 no coincide.

Subgrupo «periodo depende de conocimiento» (ítems con ``periodo_depende_de_conocimiento: true``,
p. ej. «durante el gobierno de Vizcarra»): además de las métricas de siempre (que NO cambian), cada
registro lleva ``conocimiento`` = {respondida, aclaracion, aclaracion_pide_fechas, periodo_correcto,
periodo_etiquetado, periodo_plan} y el resultado ``subgrupo_conocimiento`` agrega esas tasas (IC
bootstrap) y, como control, el periodo correcto del resto de ítems con periodo. «Aclaración que pide
fechas»: la consulta terminó en aclaración y (a) el texto de la pregunta de aclaración menciona el
periodo (``RE_PIDE_FECHAS``) o (b) las opciones ofrecidas difieren en el periodo y no en las series.
Para conjuntos sin ese campo (detalle_v1, detalle_v2) no se agrega nada: sus archivos y markdown se
reproducen igual.

``reverificar``: vuelve a puntuar la exactitud numérica de una corrida guardada a partir de su
``_crudo.json.gz`` (respuestas completas) SIN volver a ejecutar el sistema, con la versión actual
del instrumento y la misma caché de la verdad (API BCRPData) de la corrida original. Como control,
recalcula también con el instrumento 1 y comprueba que reproduce exactamente la verificación
guardada. Escribe archivos nuevos ``<conjunto>_<etiqueta>_reverificado_<ts>_<commit>``; nunca
sobrescribe los originales.

Ejecución (en proceso, misma función del endpoint ``POST /query``)
------------------------------------------------------------------
Se llama ``main.nl_query(NLQueryRequest, username='eval_detalle')`` en este proceso, con el
arranque del lifespan replicado sin escrituras (ping a la BD, catálogo, BM25), como
``run_oe4.py --modo proceso``. Las trazas (``register_query``, ``log_event``, ``save_rag_log``,
``log_web_search``) se anulan (no-op) como en ``run_system.py`` para no contaminar la BD.
Las consultas van en serie, con pausa (``--pausa``, 1 s por defecto) por cortesía con BCRPData.

Modo sin LLM (``--modo sin_llm``, por defecto) — determinista y documentado
---------------------------------------------------------------------------
``OPENAI_API_KEY`` se fija a cadena vacía en el entorno de ESTE proceso antes de cargar
``backend/.env`` (python-dotenv no sobrescribe variables existentes; el archivo no se lee ni se
modifica desde el arnés). Así ``llm_orchestrator.is_openai_available()`` = False y
``rag.is_rag_available()`` = False: el planificador usa reglas + catálogo + BM25 y el informe es
local. Es el mismo mecanismo del escenario «sin_clave» de ``run_system.py``. El arnés verifica la
condición tras arrancar y aborta si no se cumple. Con ``--modo llm`` no se toca la clave y se
exige ``is_openai_available()`` = True. El contexto web queda apagado en ambos modos
(``WEB_CONTEXT_ENABLED=false``) salvo ``--web``; ``BCRP_METADATA_AUTO_IMPORT=0`` y
``BCRP_RAG_AUTO_REINDEX=0`` evitan escrituras al arrancar.

Métricas (por pregunta; agregadas por nivel y global con IC 95 % bootstrap percentil)
-------------------------------------------------------------------------------------
Plan = ``OrchestrationResult`` que entra a ``_build_query_response`` (tras el enriquecimiento),
capturado en proceso. Si la consulta termina en aclaración o negativa no hay plan: las métricas de
plan cuentan como fallo (la plataforma no llegó a ese nivel de detalle).
- acierto_serie: algún código del plan ∈ relevantes.
- acierto_principal: primer código del plan ∈ principal_aceptable.
- cobertura_multiserie (ítems con >=2 grupos, N6): cada grupo de relevantes tiene un código en el plan.
- series_suficientes (n_series_min >= 2): n.º de códigos relevantes distintos en el plan >= n_series_min.
- periodo_correcto (solo con periodo_esperado): |Δ meses| <= tolerancia_meses en ``desde`` y
  ``hasta`` (AAAA-MM del plan). Granularidad «anio»: basta coincidir el año en ambos extremos.
- tipo_correcto (solo con tipo_esperado): analysis_type del plan ∈ tipos aceptables.
- vistas_3_6: respuesta con resultado y entre 3 y 6 gráficos (sobre todas las preguntas).
- relacionales_si_2_series (respondidas con >=2 series en metadata.series_codes): algún gráfico
  con ``metadata.relations``.
- Exactitud numérica: instrumento de OE4 (``run_oe4.verificar_graficos``) contra una descarga
  independiente de la API de BCRPData: cifras graficadas y ranuras de las descripciones;
  errores/total agregado (IC bootstrap por conglomerados = preguntas). Las vistas relacionales
  (brecha, base 100, doble eje, regresión, rezagos, correlación móvil) quedan FUERA del
  instrumento (transforman los valores) y se cuentan aparte.
  Instrumento 2 (``VERSION_INSTRUMENTO``): una cifra o ranura cuya verdad no existe (``api`` /
  ``api_recalculado`` nulo, o plantilla de descripción no reconocida) se cuenta como «no
  verificable» y queda fuera del denominador, en vez de contarse como incorrecta; además
  corrige la ventana del heatmap y el rango de las series diarias (ver ``CAMBIOS_INSTRUMENTO``).
- Latencia p50/p95 (tiempo de pared de ``nl_query``; no incluye la verificación).

``comparar``: pares por id de pregunta; prueba exacta de McNemar (binomial bilateral sobre los
pares discordantes) por métrica binaria y corrección de Holm entre métricas.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import gzip
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
import metrics  # noqa: E402
import validar_detalle as vd  # noqa: E402

USUARIO = "eval_detalle"
NIVELES = vd.NIVELES
METRICAS_BINARIAS = [
    ("respondida", "Respondida (kind=result)"),
    ("acierto_serie", "Acierto de serie"),
    ("acierto_principal", "Acierto de serie principal"),
    ("cobertura_multiserie", "Cobertura multi-serie (todos los conceptos)"),
    ("series_suficientes", "Series suficientes (>= n_series_min)"),
    ("periodo_correcto", "Periodo correcto"),
    ("tipo_correcto", "Tipo de análisis correcto"),
    ("vistas_3_6", "Vistas 3–6 sin error"),
    ("relacionales_si_2_series", "Vistas relacionales cuando hay >= 2 series"),
    ("sin_errores_numericos", "Sin cifras incorrectas (gráficos + descripciones)"),
]

# Versión del instrumento de exactitud numérica. 1 = el de las corridas originales de detalle_v1.
VERSION_INSTRUMENTO = 2
CAMBIOS_INSTRUMENTO = {
    1: ["run_oe4.verificar_graficos tal como en OE4; toda cifra sin verdad cuenta como incorrecta."],
    2: [
        "No verificable: cifra graficada con api nula o ranura de descripción con api_recalculado nulo "
        "(incluye plantillas no reconocidas) → se cuenta aparte y no entra al denominador.",
        "Heatmap: la descripción se recalcula sobre las celdas mostradas (periodo de la consulta), no "
        "sobre los años calendario completos (run_oe4, corrección 5).",
        "Series diarias: el rango del histograma y de la cascada compara AAAA-MM, de modo que la verdad "
        "diaria (descargada con el formato de periodo diario AAAA-M-D) entra (run_oe4, corrección 6).",
    ],
}
ARCHIVOS_INSTRUMENTO = ("run_detalle.py", "run_oe4.py", "cifras.py", "common.py", "metrics.py",
                        "validar_detalle.py")


def huella_instrumento(version: int = VERSION_INSTRUMENTO, commit: Optional[str] = None) -> dict:
    """Versión, cambios y sha256 de los archivos del arnés (identifica el instrumento aunque se
    ejecute desde otro árbol de trabajo)."""
    return {"version": version, "cambios": CAMBIOS_INSTRUMENTO[version],
            "commit_instrumento": commit or common.git_info().get("commit"),
            "sha256_archivos": {n: common.file_sha256(common.eval_path(n)) for n in ARCHIVOS_INSTRUMENTO}}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _mes_idx(aaaamm: str) -> int:
    return int(aaaamm[:4]) * 12 + int(aaaamm[5:7]) - 1


def periodo_correcto(per: Optional[dict], desde: Optional[str], hasta: Optional[str]) -> Optional[bool]:
    if per is None:
        return None
    if not desde or not hasta:
        return False
    d, h = str(desde)[:7], str(hasta)[:7]
    try:
        if per.get("granularidad") == "anio":
            return d[:4] == per["desde"][:4] and h[:4] == per["hasta"][:4]
        tol = int(per.get("tolerancia_meses", 0))
        return (abs(_mes_idx(d) - _mes_idx(per["desde"])) <= tol
                and abs(_mes_idx(h) - _mes_idx(per["hasta"])) <= tol)
    except (ValueError, IndexError):
        return False


def evaluar_item(it: dict, rec: dict) -> dict:
    """Banderas por pregunta a partir del registro de ejecución (función pura)."""
    plan = rec.get("plan_ejecutado") or {}
    serie_plan = list(dict.fromkeys(plan.get("series") or []))
    rel = set(vd.relevantes_planos(it))
    grupos = vd.grupos_relevantes(it)
    ppal = set(it["principal_aceptable"])
    resp = rec.get("resultado") == "respondida"
    f: dict[str, Any] = {"respondida": resp}
    f["acierto_serie"] = any(c in rel for c in serie_plan)
    f["acierto_principal"] = bool(serie_plan) and serie_plan[0] in ppal
    f["cobertura_multiserie"] = (all(any(c in g for c in serie_plan) for g in grupos)
                                 if len(grupos) >= 2 else None)
    f["n_relevantes_en_plan"] = len({c for c in serie_plan if c in rel})
    f["series_suficientes"] = (f["n_relevantes_en_plan"] >= int(it["n_series_min"])
                               if int(it["n_series_min"]) >= 2 else None)
    f["periodo_correcto"] = (periodo_correcto(it["periodo_esperado"], plan.get("date_from"), plan.get("date_to"))
                             if it["periodo_esperado"] is not None else None)
    tipos = vd.tipos_aceptables(it)
    f["tipo_correcto"] = (plan.get("analysis_type") in tipos) if tipos is not None else None
    n_vistas = rec.get("n_vistas") or 0
    f["vistas_3_6"] = resp and 3 <= n_vistas <= 6
    series_resp = (rec.get("respuesta_meta") or {}).get("series_codes") or []
    f["relacionales_si_2_series"] = (bool(rec.get("n_vistas_relacionales")) if resp and len(series_resp) >= 2
                                     else None)
    ver = rec.get("verificacion") or {}
    if resp and ver.get("estado") == "ok":
        tot = ver["cifras_graficadas"]["n"] + ver["ranuras_descripcion"]["n"]
        inc = ver["cifras_graficadas"]["incorrectas"] + ver["ranuras_descripcion"]["incorrectas"]
        f["sin_errores_numericos"] = inc == 0 if tot else None
    else:
        f["sin_errores_numericos"] = None
    return f


# ---------------------------------------------------------------------------
# Subgrupo «periodo depende de conocimiento del mundo»
# ---------------------------------------------------------------------------

CAMPO_CONOCIMIENTO = vd.CAMPO_CONOCIMIENTO
RE_PIDE_FECHAS = re.compile(
    r"\b(periodos?|per[ií]odos?|fechas?|años?|meses|mes|desde|hasta|rango|cu[aá]ndo|trimestres?|semestres?)\b",
    re.IGNORECASE)
CLAVES_CONOCIMIENTO = [
    ("respondida", "Respondida (kind=result)"),
    ("aclaracion", "Terminó en aclaración"),
    ("aclaracion_pide_fechas", "Aclaración que pide el periodo"),
    ("periodo_correcto", "Periodo correcto (ítems con periodo etiquetado)"),
]


def es_de_conocimiento(item_o_esperado: Optional[dict]) -> bool:
    return bool(item_o_esperado) and item_o_esperado.get(CAMPO_CONOCIMIENTO) is True


def aclaracion_pide_fechas(rec: dict) -> Optional[dict]:
    """None si la consulta no terminó en aclaración; si terminó, {pide, criterio} (función pura).
    (a) texto: la pregunta de aclaración (respuesta o planificador) menciona el periodo;
    (b) opciones: >= 2 rangos de fechas distintos entre opciones con las mismas series."""
    if rec.get("resultado") != "aclaracion":
        return None
    plan = rec.get("planificador") or {}
    texto = " ".join(str(x or "") for x in ((rec.get("aclaracion") or {}).get("pregunta"), plan.get("pregunta")))
    if RE_PIDE_FECHAS.search(texto):
        return {"pide": True, "criterio": "texto"}
    opciones = plan.get("opciones") or []
    rangos = {(o.get("date_from"), o.get("date_to")) for o in opciones}
    series = {tuple(o.get("series") or []) for o in opciones}
    if len(opciones) >= 2 and len(rangos) >= 2 and len(series) == 1:
        return {"pide": True, "criterio": "opciones_por_periodo"}
    return {"pide": False, "criterio": None}


def banderas_conocimiento(it: dict, rec: dict) -> Optional[dict]:
    """Banderas del subgrupo para un ítem marcado (None si no lo está). Requiere rec['banderas']."""
    if not es_de_conocimiento(it):
        return None
    plan = rec.get("plan_ejecutado") or {}
    acl = aclaracion_pide_fechas(rec)
    return {"respondida": rec.get("resultado") == "respondida",
            "aclaracion": rec.get("resultado") == "aclaracion",
            "aclaracion_pide_fechas": bool(acl and acl["pide"]),
            "criterio_aclaracion": (acl or {}).get("criterio"),
            "periodo_correcto": rec["banderas"]["periodo_correcto"],
            "periodo_etiquetado": it.get("periodo_esperado") is not None,
            "periodo_plan": (f"{plan.get('date_from')}→{plan.get('date_to')}" if plan else None)}


def agregar_conocimiento(registros: list[dict], reps: int, seed: int) -> Optional[dict]:
    """Agregado del subgrupo (None si ningún registro lo tiene, p. ej. detalle_v1/v2)."""
    fs = [r for r in registros if r.get("conocimiento")]
    if not fs:
        return None

    def tasa(vals: list[Optional[bool]]) -> dict:
        aplic = [v for v in vals if v is not None]
        return {"aciertos": sum(1 for v in aplic if v), "n_aplicable": len(aplic),
                "tasa": metrics.rate(vals), "ic95": _ic_media(vals, reps, seed)}

    out: dict[str, Any] = {"n": len(fs), "ids": [r["id"] for r in fs],
                           "por_nivel": {n: sum(1 for r in fs if r["nivel"] == n) for n in NIVELES}}
    for k, _ in CLAVES_CONOCIMIENTO:
        out[k] = tasa([r["conocimiento"][k] for r in fs])
    sin = [r for r in fs if not r["conocimiento"]["periodo_etiquetado"]]
    out["sin_periodo_etiquetado"] = {"n": len(sin), "ids": [r["id"] for r in sin],
                                     **{k: tasa([r["conocimiento"][k] for r in sin])
                                        for k in ("respondida", "aclaracion", "aclaracion_pide_fechas")}}
    resto = [r for r in registros if not r.get("conocimiento")]
    out["control_resto_periodo_correcto"] = tasa([(r.get("banderas") or {}).get("periodo_correcto") for r in resto])
    out["nota"] = ("aclaracion_pide_fechas: ver RE_PIDE_FECHAS y el criterio de opciones en run_detalle.py; "
                   "periodo_correcto solo aplica a ítems con periodo etiquetado. control_resto_periodo_correcto: "
                   "misma métrica en los ítems con periodo explícito del mismo conjunto.")
    return out


def _ic_media(vals: list[Optional[bool]], reps: int, seed: int) -> Optional[list[float]]:
    import numpy as np

    v = np.array([float(x) for x in vals if x is not None])
    if v.size == 0:
        return None
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, v.size, size=(reps, v.size))
    m = v[idx].mean(axis=1)
    return [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))]


def _ic_razon(num: list[int], den: list[int], reps: int, seed: int) -> Optional[list[float]]:
    """IC bootstrap por conglomerados (preguntas) de sum(num)/sum(den)."""
    import numpy as np

    n, d = np.array(num, dtype=float), np.array(den, dtype=float)
    if n.size == 0 or d.sum() == 0:
        return None
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n.size, size=(reps, n.size))
    dd = d[idx].sum(axis=1)
    r = np.divide(n[idx].sum(axis=1), dd, out=np.zeros_like(dd), where=dd > 0)
    return [float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))]


def agregar(filas: list[dict], reps: int, seed: int) -> dict:
    """Agregados por nivel y global: tasas con IC, exactitud numérica y latencias."""
    grupos = {n: [f for f in filas if f["nivel"] == n] for n in NIVELES}
    grupos["Global"] = filas
    out: dict[str, Any] = {}
    for g, fs in grupos.items():
        if not fs:
            continue
        a: dict[str, Any] = {"n": len(fs),
                             "resultados": {k: sum(1 for f in fs if f["resultado"] == k)
                                            for k in ("respondida", "aclaracion", "negativa", "error")}}
        for k, _ in METRICAS_BINARIAS:
            vals = [f["banderas"][k] for f in fs]
            aplic = [v for v in vals if v is not None]
            a[k] = {"aciertos": sum(1 for v in aplic if v), "n_aplicable": len(aplic),
                    "tasa": metrics.rate(vals), "ic95": _ic_media(vals, reps, seed)}
        for clave in ("cifras_graficadas", "ranuras_descripcion"):
            num = [((f.get("verificacion") or {}).get(clave) or {}).get("incorrectas", 0) for f in fs
                   if (f.get("verificacion") or {}).get("estado") == "ok"]
            den = [((f.get("verificacion") or {}).get(clave) or {}).get("n", 0) for f in fs
                   if (f.get("verificacion") or {}).get("estado") == "ok"]
            nover = [((f.get("verificacion") or {}).get(clave) or {}).get("no_verificables", 0) for f in fs
                     if (f.get("verificacion") or {}).get("estado") == "ok"]
            a[clave] = {"incorrectas": int(sum(num)), "total": int(sum(den)),
                        "tasa_error": (sum(num) / sum(den)) if sum(den) else None,
                        "ic95": _ic_razon(num, den, reps, seed), "preguntas_verificadas": len(num),
                        "no_verificables": int(sum(nover))}
        a["vistas_relacionales_no_verificadas"] = sum(
            ((f.get("verificacion") or {}).get("vistas_excluidas") or 0) for f in fs)
        a["verificacion_con_error"] = sum(1 for f in fs if (f.get("verificacion") or {}).get("estado") == "error")
        lat = [f["latencia_s"] for f in fs if f.get("latencia_s") is not None]
        a["latencia_s"] = {"p50": metrics.p50(lat), "p95": metrics.p95(lat), "n": len(lat)}
        a["n_vistas_media_respondidas"] = metrics.mean_ignoring_none(
            [f["n_vistas"] for f in fs if f["resultado"] == "respondida"])
        out[g] = a
    return out


# ---------------------------------------------------------------------------
# Ejecución
# ---------------------------------------------------------------------------

def preparar_entorno(modo: str, web: bool) -> dict:
    """Fija el entorno de ESTE proceso antes de importar el backend (nunca lee/escribe .env)."""
    forzado: dict[str, str] = {}
    if modo == "sin_llm":
        os.environ["OPENAI_API_KEY"] = ""
        forzado["OPENAI_API_KEY"] = "'' (vacía en el entorno del proceso; dotenv no la sobrescribe)"
    if not web:
        os.environ["WEB_CONTEXT_ENABLED"] = "false"
        forzado["WEB_CONTEXT_ENABLED"] = "false"
    for k in ("BCRP_METADATA_AUTO_IMPORT", "BCRP_RAG_AUTO_REINDEX"):
        os.environ[k] = "0"
        forzado[k] = "0"
    return forzado


def _plan_dict(res: Any) -> dict:
    return {"series": list(getattr(res, "series", []) or []),
            "date_from": getattr(res, "date_from", None), "date_to": getattr(res, "date_to", None),
            "analysis_type": getattr(res, "analysis_type", None),
            "used_llm": getattr(res, "used_llm", None), "confidence": getattr(res, "confidence", None),
            "period_explicit": getattr(res, "period_explicit", None),
            "explicacion": (getattr(res, "explanation", None) or "")[:300]}


def _salida_planificador(out: Any) -> dict:
    nombre = type(out).__name__
    if nombre == "OrchestrationResult":
        return {"tipo": nombre, **_plan_dict(out)}
    if nombre == "ClarificationNeeded":
        return {"tipo": nombre, "ask_user": out.ask_user, "pregunta": (out.question or "")[:300],
                "opciones": [{"label": o.label, "series": list(o.series), "date_from": o.date_from,
                              "date_to": o.date_to, "analysis_type": o.analysis_type} for o in out.options]}
    if nombre == "OutOfDomain":
        return {"tipo": nombre, "reason": out.reason, "mensaje": (out.message or "")[:300]}
    return {"tipo": nombre}


def _vistas(payload: dict, relation_types: tuple) -> list[dict]:
    out = []
    for ch in payload.get("charts") or []:
        m = ch.get("metadata") or {}
        out.append({"chart_type": ch.get("chart_type"), "titulo": (ch.get("title") or "")[:160],
                    "series_codes": m.get("series_codes") or [m.get("series_code")],
                    "n_series": len(ch.get("series") or []),
                    "relacional": bool(m.get("relations")) or ch.get("chart_type") in relation_types,
                    "con_relations": bool(m.get("relations")),
                    "descripcion": (ch.get("description") or "")[:400]})
    return out


def es_relacional(ch: dict, relation_types: tuple) -> bool:
    return bool((ch.get("metadata") or {}).get("relations")) or ch.get("chart_type") in relation_types


_CAMPOS_G = ("chart_type", "codigo", "fecha", "origen", "mostrado", "api", "causa_probable")
_CAMPOS_D = ("chart_type", "codigo", "plantilla", "ranura", "mostrado", "api_recalculado")


def clasificar_cifras(graf: list[dict], descs: list[dict], instrumento: int = VERSION_INSTRUMENTO) -> dict:
    """Conteos de la verificación a partir de los veredictos de ``run_oe4.verificar_graficos``
    (función pura). Instrumento 1: toda cifra no correcta es incorrecta (comportamiento original).
    Instrumento >= 2: sin verdad (``api``/``api_recalculado`` nulo) = «no verificable»: fuera del
    denominador ``n`` y de ``incorrectas``."""
    malas_g = [g for g in graf if not g["correcta"]]
    malas_d = [d for d in descs if not d["correcta"]]
    no_rec = sum(1 for d in descs if d["ranura"] == "no_reconocida")
    if instrumento < 2:
        return {
            "cifras_graficadas": {"n": len(graf), "incorrectas": len(malas_g)},
            "ranuras_descripcion": {"n": len(descs), "incorrectas": len(malas_d), "no_reconocidas": no_rec},
            "ejemplos_incorrectas": ([{k: g.get(k) for k in _CAMPOS_G} for g in malas_g[:5]]
                                     + [{k: d.get(k) for k in _CAMPOS_D} for d in malas_d[:5]]),
        }
    nv_g = [g for g in graf if g.get("api") is None]
    nv_d = [d for d in descs if d.get("api_recalculado") is None]
    mal_g = [g for g in malas_g if g.get("api") is not None]
    mal_d = [d for d in malas_d if d.get("api_recalculado") is not None]
    return {
        "cifras_graficadas": {"n": len(graf) - len(nv_g), "incorrectas": len(mal_g),
                              "no_verificables": len(nv_g), "n_mostradas": len(graf)},
        "ranuras_descripcion": {"n": len(descs) - len(nv_d), "incorrectas": len(mal_d),
                                "no_verificables": len(nv_d), "no_reconocidas": no_rec,
                                "n_mostradas": len(descs)},
        "ejemplos_incorrectas": ([{k: g.get(k) for k in _CAMPOS_G} for g in mal_g[:5]]
                                 + [{k: d.get(k) for k in _CAMPOS_D} for d in mal_d[:5]]),
        "ejemplos_no_verificables": (
            [{**{k: g.get(k) for k in _CAMPOS_G}, "motivo": "sin_dato_api"} for g in nv_g[:5]]
            + [{**{k: d.get(k) for k in _CAMPOS_D},
                "motivo": "plantilla_no_reconocida" if d["ranura"] == "no_reconocida" else "sin_verdad_api"}
               for d in nv_d[:5]]),
    }


def _verificar(payload: dict, verdad, rel: float, relation_types: tuple = (),
               excluir: Optional[list[bool]] = None, instrumento: int = VERSION_INSTRUMENTO) -> dict:
    """Instrumento OE4 sobre las vistas no relacionales de la respuesta. ``excluir`` (una bandera
    por gráfico) reemplaza a ``relation_types`` al reverificar (se usa la marca ``relacional``
    registrada en la corrida, calculada con los RELATION_TYPES del código medido)."""
    import run_oe4

    resp = copy.deepcopy(payload)
    charts = resp.get("charts") or []
    if excluir is None:
        excluir = [es_relacional(c, relation_types) for c in charts]
    keep = [c for c, x in zip(charts, excluir) if not x]
    resp["charts"] = keep
    try:
        graf, descs = run_oe4.verificar_graficos(resp, verdad, rel, instrumento=instrumento)
    except Exception as exc:  # noqa: BLE001 — se registra; no se corrige el backend
        return {"estado": "error", "detalle": f"{type(exc).__name__}: {exc}"[:400],
                "vistas_excluidas": len(charts) - len(keep)}
    out = {"estado": "ok", "vistas_verificadas": len(keep), "vistas_excluidas": len(charts) - len(keep)}
    out.update(clasificar_cifras(graf, descs, instrumento))
    if instrumento >= 2:
        out["instrumento"] = instrumento
    return out


def ejecutar(etiqueta: str, modo: str, audiencia: str, pausa: float, web: bool,
             solo: Optional[list[str]], verificar: bool, conjunto: str = vd.CONJUNTO_DEFECTO,
             commit_instrumento: Optional[str] = None) -> dict[str, Path]:
    set_path, manifest_path = vd.rutas_conjunto(conjunto)
    manifiesto = vd.verificar_congelado(set_path, manifest_path)
    items = vd.cargar_conjunto(set_path)
    instrumento = huella_instrumento(VERSION_INSTRUMENTO, commit_instrumento)
    if solo:
        items = [i for i in items if i["id"] in solo]
    forzado = preparar_entorno(modo, web)
    estado = common.init_backend(db=False)        # carga .env sin sobrescribir lo fijado arriba
    os.chdir(common.BACKEND_DIR)

    cfg = common.load_config()
    rel_tol = float(cfg["tolerancias"]["cifras_relativa"])
    reps, seed = int(cfg["oe3"]["bootstrap_reps"]), int(cfg["semilla"])
    run_id = ahora().strftime("%m%d%H%M")
    registros: list[dict] = []
    arranque: dict[str, Any] = {"env_cargado": estado.get("env_cargado")}
    crudos: dict[str, Any] = {}

    async def correr() -> None:
        import app.core.db as dbmod
        from fastapi import HTTPException
        from sqlalchemy import text

        try:
            async with dbmod.engine.connect() as c:
                await c.execute(text("SELECT 1"))
            dbmod._db_available = True  # noqa: SLF001 — mismo efecto que init_db() sin escrituras
        except Exception as exc:  # noqa: BLE001
            dbmod._db_available = False  # noqa: SLF001
            arranque["bd_error"] = type(exc).__name__
        arranque["bd"] = bool(dbmod.is_db_available())

        import main as main_mod
        import app.admin.event_log as event_log
        import app.admin.rag_log as rag_log
        import app.admin.web_search_log as wsl
        from app.analysis import rag
        from app.analysis.rag import is_rag_available
        from app.catalog.catalog_store import bootstrap_metadata_catalog
        from app.catalog.metadata_catalog import get_catalog
        from app.charts.relations import RELATION_TYPES
        from app.nlq.llm_orchestrator import is_openai_available

        async def _noop(*a, **k):
            return None

        # Contador de clientes OpenAI construidos (get_openai_client → _build_openai_client):
        # evidencia directa de que en modo sin LLM no hubo llamadas (la bandera used_llm del plan
        # no sirve: _auto_execute_from_options la fija en True sin llamar al modelo).
        import app.nlq.llm_orchestrator as orq

        build_client_orig = orq._build_openai_client
        arranque["clientes_openai_construidos"] = 0

        def build_client_contado():
            arranque["clientes_openai_construidos"] += 1
            return build_client_orig()

        orq._build_openai_client = build_client_contado

        main_mod.register_query = _noop
        main_mod.log_event = _noop
        event_log.log_event = _noop
        rag_log.save_rag_log = _noop
        wsl.log_web_search = _noop

        cat = await bootstrap_metadata_catalog()
        arranque.update(catalogo_series=cat.size, catalogo_fuente=getattr(cat, "source_label", None))
        try:
            await rag.warm_series_bm25_index()
            arranque["bm25_precalentado"] = True
        except Exception as exc:  # noqa: BLE001
            arranque["bm25_precalentado"] = type(exc).__name__
        arranque["is_openai_available"] = bool(is_openai_available())
        arranque["is_rag_available"] = bool(is_rag_available())
        esperado = modo == "llm"
        if arranque["is_openai_available"] != esperado:
            raise SystemExit(f"[DETALLE] modo={modo} pero is_openai_available()="
                             f"{arranque['is_openai_available']}: se aborta.")

        # Captura del plan: salida del planificador y plan que entra a la construcción.
        captura: dict[str, Any] = {}
        plan_query_orig = main_mod.plan_query
        build_orig = main_mod._build_query_response

        async def plan_query_cap(*a, **k):
            out = await plan_query_orig(*a, **k)
            captura["planificador"] = _salida_planificador(out)
            return out

        async def build_cap(req, result, t0, username=None):
            captura["plan_ejecutado"] = _plan_dict(result)
            return await build_orig(req, result, t0, username=username)

        main_mod.plan_query = plan_query_cap
        main_mod._build_query_response = build_cap

        verdad = None
        if verificar:
            import run_oe4

            # Caché de la «verdad» propia de este arnés y del día (no reutiliza la de OE4).
            nombre_cache = f"detalle_bcrp_crudo_{ahora().strftime('%Y%m%d')}"
            orig_cache = common._cache  # noqa: SLF001
            common._cache = lambda n: orig_cache(nombre_cache if n == "oe4_bcrp_crudo" else n)  # noqa: SLF001
            arranque["cache_verdad"] = nombre_cache
            verdad = run_oe4.Verdad(get_catalog())

        for k, it in enumerate(items):
            captura.clear()
            sid = f"eval-detalle-{etiqueta}-{run_id}-{it['id']}"
            req = main_mod.NLQueryRequest(query_text=it["pregunta"], session_id=sid, audience_level=audiencia)
            rec: dict[str, Any] = {"id": it["id"], "nivel": it["nivel"], "pregunta": it["pregunta"],
                                   "session_id": sid, "inicio_utc": ahora().isoformat()}
            payload: Optional[dict] = None
            m0 = time.monotonic()
            try:
                payload = await main_mod.nl_query(req, username=USUARIO)
                payload = json.loads(json.dumps(payload, ensure_ascii=False, default=str))
                kind = payload.get("kind")
                rec["resultado"] = {"result": "respondida", "clarification": "aclaracion",
                                    "out_of_domain": "negativa"}.get(kind, f"otro:{kind}")
                rec["http_status"] = 200
            except HTTPException as exc:
                rec.update(resultado="error", http_status=exc.status_code, detalle=str(exc.detail)[:400])
            except Exception as exc:  # noqa: BLE001 — el servidor respondería 500
                rec.update(resultado="error", http_status=500, detalle=f"{type(exc).__name__}: {exc}"[:400])
            rec["latencia_s"] = round(time.monotonic() - m0, 3)
            pend = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            if pend:
                await asyncio.wait(pend, timeout=30)
            rec["planificador"] = captura.get("planificador")
            rec["plan_ejecutado"] = captura.get("plan_ejecutado")
            if payload is not None:
                meta = payload.get("metadata") or {}
                rec["respuesta_meta"] = {k: meta.get(k) for k in (
                    "series_codes", "date_from", "date_to", "analysis_type", "period_note",
                    "orchestrator_used_llm", "economist_used_llm", "confidence", "frequency", "n_points",
                    "openai_usage")}
                vistas = _vistas(payload, RELATION_TYPES)
                rec["vistas"] = vistas
                rec["n_vistas"] = len(vistas) if rec["resultado"] == "respondida" else 0
                rec["tipos_grafico"] = [v["chart_type"] for v in vistas]
                rec["n_vistas_relacionales"] = sum(1 for v in vistas if v["relacional"])
                rec["metadata_relations_presente"] = any(v["con_relations"] for v in vistas)
                if rec["resultado"] == "aclaracion":
                    rec["aclaracion"] = {"pregunta": (payload.get("question") or "")[:300],
                                         "opciones": [{"label": o.get("label"), "series": o.get("series_codes")}
                                                      for o in payload.get("options") or []]}
                if rec["resultado"] == "negativa":
                    rec["negativa"] = {"reason": payload.get("reason"),
                                       "mensaje": (payload.get("message") or "")[:300]}
                crudos[it["id"]] = payload
            else:
                rec.update(n_vistas=0, tipos_grafico=[], n_vistas_relacionales=0,
                           metadata_relations_presente=False)
            if verdad is not None and rec["resultado"] == "respondida":
                rec["verificacion"] = _verificar(payload, verdad, rel_tol, RELATION_TYPES)
            rec["banderas"] = evaluar_item(it, rec)
            conoc = banderas_conocimiento(it, rec)
            if conoc is not None:            # solo ítems marcados: v1/v2 no cambian
                rec["conocimiento"] = conoc
            registros.append(rec)
            b = rec["banderas"]
            ver = rec.get("verificacion") or {}
            print(f"[DETALLE] {k + 1:2d}/{len(items)} {it['id']} {rec['resultado']:10s} "
                  f"{rec['latencia_s']:6.1f}s plan={((rec.get('plan_ejecutado') or {}).get('series') or [])[:4]} "
                  f"serie={b['acierto_serie']} ppal={b['acierto_principal']} per={b['periodo_correcto']} "
                  f"tipo={b['tipo_correcto']} vistas={rec['n_vistas']} ver={ver.get('estado')}", flush=True)
            if pausa > 0 and k + 1 < len(items):
                await asyncio.sleep(pausa)

    t_ini = ahora()
    asyncio.run(correr())
    for r in registros:
        it = next(i for i in items if i["id"] == r["id"])
        r["esperado"] = {k: it[k] for k in ("periodo_esperado", "tipo_esperado", "n_series_min")}
        if es_de_conocimiento(it):
            r["esperado"][CAMPO_CONOCIMIENTO] = True

    agregados = agregar(registros, reps, seed)
    subgrupo = agregar_conocimiento(registros, reps, seed)
    git = common.git_info()
    ultimo_backend = common._git("log", "-1", "--format=%H", "--", "backend", "frontend")  # noqa: SLF001
    uso_llm = sum(1 for r in registros if (r.get("plan_ejecutado") or {}).get("used_llm"))
    llamadas = sum(int((((r.get("respuesta_meta") or {}).get("openai_usage") or {}).get("total_calls") or 0))
                   for r in registros)
    datos = {
        "etiqueta": etiqueta, "modo": modo, "audiencia": audiencia, "run_id": run_id,
        "inicio_utc": t_ini.isoformat(timespec="seconds"), "fin_utc": ahora().isoformat(timespec="seconds"),
        "conjunto": {"ruta": f"evaluation/data/{conjunto}.jsonl", "sha256": manifiesto["sha256"],
                     "estado": manifiesto["estado"], "n_items": len(items), "subconjunto": solo},
        "arranque": arranque, "planes_marcados_used_llm": uso_llm,
        "llamadas_openai_reportadas": llamadas,
        "clientes_openai_construidos": arranque.get("clientes_openai_construidos"),
        "nota_used_llm": ("La bandera used_llm del plan no prueba una llamada al modelo: "
                          "llm_orchestrator._auto_execute_from_options la fija en True. Evidencia del modo: "
                          "is_openai_available(), clientes OpenAI construidos y metadata.openai_usage."),
        "agregados": agregados, "registros": registros,
    }
    if subgrupo is not None:
        datos["subgrupo_conocimiento"] = subgrupo
    corpus = ({"nota": "no aplica (modo sin LLM no usa embeddings)"} if modo == "sin_llm"
              else common.corpus_fingerprint_local())
    prov = common.provenance(corpus=corpus, extra={
        "fase": conjunto, "etiqueta": etiqueta,
        "modo": modo, "modo_como_se_fuerza": forzado,
        "audiencia": audiencia, "pausa_s": pausa, "contexto_web": web,
        "ejecucion": "en proceso: main.nl_query(NLQueryRequest, username='eval_detalle'); trazas a BD anuladas",
        "conjunto_sha256": manifiesto["sha256"], "conjunto_estado": manifiesto["estado"],
        "commit_codigo_medido": git.get("commit"),
        "ultimo_commit_backend_frontend": ultimo_backend,
        "is_openai_available": arranque.get("is_openai_available"),
        "is_rag_available": arranque.get("is_rag_available"),
        "bd_disponible": arranque.get("bd"), "catalogo_fuente": arranque.get("catalogo_fuente"),
        "verificacion_numerica": ("run_oe4.verificar_graficos (instrumento OE4, versión "
                                  f"{VERSION_INSTRUMENTO} de run_detalle) con caché propia "
                                  f"{arranque.get('cache_verdad')}; vistas relacionales excluidas")
        if verificar else "omitida (--sin-verificacion)",
        "instrumento": instrumento,
        "backend_env": ("externo vía EVAL_BACKEND_ENV (árbol medido sin .env propio; no se lee ni se muestra)"
                        if os.environ.get("EVAL_BACKEND_ENV") else "backend/.env del árbol medido"),
        "arbol_medido": common.REPO_DIR.name,
        "tolerancia_cifras_relativa": rel_tol, "bootstrap_reps": reps, "semilla": seed,
        "comando": " ".join(sys.argv),
    })
    rutas = common.save_results(f"{conjunto}_{etiqueta}", datos, prov=prov)
    crudo_path = rutas["json"].with_name(rutas["json"].stem + "_crudo.json.gz")
    with gzip.open(crudo_path, "wt", encoding="utf-8") as f:
        json.dump({"procedencia": {"resultado": rutas["json"].name}, "respuestas": crudos}, f,
                  ensure_ascii=False, default=str)
    rutas["crudo"] = crudo_path
    md = rutas["json"].with_suffix(".md")
    md.write_text(markdown_resumen(json.loads(rutas["json"].read_text(encoding="utf-8")), rutas["json"].name),
                  encoding="utf-8")
    rutas["md"] = md
    print(f"[DETALLE] resultados → {rutas['json']}\n[DETALLE] resumen → {md}")
    return rutas


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

def _pct(x: Optional[float]) -> str:
    return "—" if x is None else f"{100 * x:.0f} %"


def _celda(m: dict) -> str:
    if not m or not m.get("n_aplicable"):
        return "n/a"
    ic = m.get("ic95")
    ic_txt = f" [{100 * ic[0]:.0f}–{100 * ic[1]:.0f}]" if ic else ""
    return f"{m['aciertos']}/{m['n_aplicable']} · {_pct(m['tasa'])}{ic_txt}"


def _celda_err(m: dict) -> str:
    if not m or not m.get("total"):
        return "n/a"
    ic = m.get("ic95")
    ic_txt = f" [{100 * ic[0]:.1f}–{100 * ic[1]:.1f}]" if ic else ""
    nv = m.get("no_verificables")
    nv_txt = f" (+{nv} no verificables)" if nv else ""
    return f"{m['incorrectas']}/{m['total']} · {100 * m['tasa_error']:.1f} %{ic_txt}{nv_txt}"


def markdown_resumen(doc: dict, nombre: str) -> str:
    d, p = doc["resultados"], doc["procedencia"]
    ag = d["agregados"]
    filas = list(NIVELES) + ["Global"]
    cols = [("respondida", "Respondidas"), ("acierto_serie", "Acierto serie"),
            ("acierto_principal", "Acierto principal"), ("cobertura_multiserie", "Cobertura multi-serie"),
            ("series_suficientes", "Series suficientes"), ("periodo_correcto", "Periodo correcto"),
            ("tipo_correcto", "Tipo correcto"), ("vistas_3_6", "Vistas 3–6"),
            ("relacionales_si_2_series", "Relacionales si ≥2 series")]
    ins = p.get("instrumento") or {}
    rev = d.get("reverificacion")
    out = [f"# Nivel de detalle — corrida «{d['etiqueta']}» ({d['modo']})", "",
           f"Archivo: `results/{nombre}` · generado por `run_detalle.py` (no editar a mano).", "",
           f"- Instrumento de exactitud numérica: versión {ins.get('version', 1)} "
           f"(commit del instrumento `{ins.get('commit_instrumento', p.get('commit_codigo_medido'))}`); "
           "celdas de cifras «incorrectas/verificables · tasa [IC] (+no verificables)»."]
    if rev:
        out += [f"- REVERIFICADO sin volver a ejecutar el sistema: respuestas de `{rev['crudo_original']}` "
                f"(corrida original `{rev['archivo_original']}`), verdad de la caché `{rev['cache_verdad']}`; "
                f"control instrumento 1 = original en {rev['control_v1']['coinciden']}/{rev['control_v1']['n']} "
                f"preguntas; descargas nuevas a la API: {rev['descargas_api_nuevas']}."]
    out += ["",
           f"- Commit medido: `{p.get('commit_codigo_medido')}` (último commit en backend/frontend: "
           f"`{p.get('ultimo_commit_backend_frontend')}`); código de producción modificado: "
           f"{p['git'].get('codigo_produccion_modificado')}",
           f"- Fecha (UTC): {d['inicio_utc']} → {d['fin_utc']}",
           f"- Conjunto: `{d['conjunto']['ruta']}` sha256 `{d['conjunto']['sha256']}` ({d['conjunto']['estado']})",
           f"- Modo: {d['modo']} (is_openai_available={p.get('is_openai_available')}, "
           f"is_rag_available={p.get('is_rag_available')}; clientes OpenAI construidos: "
           f"{d.get('clientes_openai_construidos')}; llamadas OpenAI reportadas: {d.get('llamadas_openai_reportadas')}; "
           f"planes con bandera used_llm: {d.get('planes_marcados_used_llm')} — ver nota_used_llm); "
           f"audiencia: {d['audiencia']}; contexto web: {p.get('contexto_web')}; BD: {p.get('bd_disponible')}; "
           f"catálogo: {p.get('catalogo_fuente')}",
           f"- IC 95 %: bootstrap percentil ({p.get('bootstrap_reps')} réplicas, semilla {p.get('semilla')}) "
           "sobre preguntas; celdas «aciertos/aplicables · tasa [IC]».", "",
           "## Plan y vistas por nivel", "",
           "| Nivel | n | " + " | ".join(c[1] for c in cols) + " |",
           "|---|---|" + "---|" * len(cols)]
    for g in filas:
        if g not in ag:
            continue
        a = ag[g]
        out.append(f"| {g} | {a['n']} | " + " | ".join(_celda(a[k]) for k, _ in cols) + " |")
    out += ["", "## Resultado, exactitud numérica y latencia por nivel", "",
            "| Nivel | respondida / aclaración / negativa / error | Cifras graficadas incorrectas | "
            "Ranuras de descripción incorrectas | Vistas relacionales no verificadas | Vistas medias (respondidas) | "
            "Latencia p50 / p95 (s) |", "|---|---|---|---|---|---|---|"]
    for g in filas:
        if g not in ag:
            continue
        a = ag[g]
        r = a["resultados"]
        lat = a["latencia_s"]
        nv = a.get("n_vistas_media_respondidas")
        nv_txt = "—" if nv is None else f"{nv:.1f}"
        p50 = "—" if lat["p50"] is None else f"{lat['p50']:.1f}"
        p95 = "—" if lat["p95"] is None else f"{lat['p95']:.1f}"
        out.append(
            f"| {g} | {r['respondida']} / {r['aclaracion']} / {r['negativa']} / {r['error']} | "
            f"{_celda_err(a['cifras_graficadas'])} | {_celda_err(a['ranuras_descripcion'])} | "
            f"{a['vistas_relacionales_no_verificadas']} | {nv_txt} | {p50} / {p95} |")
    out += ["", "## Detalle por pregunta", "",
            "| id | resultado | plan (primeras series) | periodo plan | tipo plan | vistas (relac.) | serie | ppal | "
            "multi | periodo | tipo | cifras mal |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]

    def s(v):
        return "—" if v is None else ("✔" if v else "✘")

    for r in d["registros"]:
        pl = r.get("plan_ejecutado") or {}
        b = r["banderas"]
        ver = r.get("verificacion") or {}
        mal = (f"{ver['cifras_graficadas']['incorrectas'] + ver['ranuras_descripcion']['incorrectas']}/"
               f"{ver['cifras_graficadas']['n'] + ver['ranuras_descripcion']['n']}") if ver.get("estado") == "ok" else (
            "error" if ver.get("estado") == "error" else "—")
        per = f"{pl.get('date_from')}→{pl.get('date_to')}" if pl else "—"
        out.append(f"| {r['id']} | {r['resultado']} | {', '.join((pl.get('series') or [])[:3]) or '—'} | {per} | "
                   f"{pl.get('analysis_type') or '—'} | {r.get('n_vistas', 0)} ({r.get('n_vistas_relacionales', 0)}) | "
                   f"{s(b['acierto_serie'])} | {s(b['acierto_principal'])} | {s(b['cobertura_multiserie'])} | "
                   f"{s(b['periodo_correcto'])} | {s(b['tipo_correcto'])} | {mal} |")
    if d.get("subgrupo_conocimiento"):
        out += markdown_conocimiento(d["subgrupo_conocimiento"], d["registros"])
    return "\n".join(out) + "\n"


def markdown_conocimiento(sg: dict, registros: list[dict]) -> list[str]:
    """Sección del subgrupo «periodo depende de conocimiento» (solo si el conjunto lo tiene)."""
    def s(v):
        return "—" if v is None else ("✔" if v else "✘")

    sin = sg["sin_periodo_etiquetado"]
    out = ["", "## Subgrupo: el periodo depende de conocimiento del mundo", "",
           f"{sg['n']} preguntas ({', '.join(f'{n}: {k}' for n, k in sg['por_nivel'].items() if k)}); "
           f"{sin['n']} sin periodo etiquetado ({', '.join(sin['ids']) or '—'}). {sg['nota']}", "",
           "| Métrica | Subgrupo | Sin periodo etiquetado |", "|---|---|---|"]
    for k, nombre in CLAVES_CONOCIMIENTO:
        out.append(f"| {nombre} | {_celda(sg[k])} | {_celda(sin[k]) if k in sin else 'n/a'} |")
    out.append(f"| Control: periodo correcto en el resto de ítems con periodo | "
               f"{_celda(sg['control_resto_periodo_correcto'])} | |")
    out += ["", "| id | nivel | periodo esperado | periodo del plan | resultado | aclaración pide periodo | "
            "periodo correcto |", "|---|---|---|---|---|---|---|"]
    for r in registros:
        c = r.get("conocimiento")
        if not c:
            continue
        pe = (r.get("esperado") or {}).get("periodo_esperado")
        pe_txt = f"{pe['desde']}→{pe['hasta']}" if pe else "null"
        acl = (f"{s(c['aclaracion_pide_fechas'])} ({c['criterio_aclaracion']})" if c["criterio_aclaracion"]
               else (s(c["aclaracion_pide_fechas"]) if c["aclaracion"] else "—"))
        out.append(f"| {r['id']} | {r['nivel']} | {pe_txt} | {c['periodo_plan'] or '—'} | {r['resultado']} | "
                   f"{acl} | {s(c['periodo_correcto'])} |")
    return out


# ---------------------------------------------------------------------------
# Comparación pareada
# ---------------------------------------------------------------------------

def mcnemar_exacto(b: int, c: int) -> Optional[float]:
    """p bilateral de la prueba exacta de McNemar (binomial de min(b,c) con n=b+c, p=0,5)."""
    if b + c == 0:
        return None
    from scipy.stats import binomtest

    return float(binomtest(min(b, c), b + c, 0.5, alternative="two-sided").pvalue)


def holm(pvals: dict[str, Optional[float]]) -> dict[str, Optional[float]]:
    """p ajustados de Holm–Bonferroni (los None se ignoran)."""
    items = sorted(((k, p) for k, p in pvals.items() if p is not None), key=lambda x: x[1])
    m = len(items)
    out: dict[str, Optional[float]] = {k: None for k in pvals}
    prev = 0.0
    for i, (k, p) in enumerate(items):
        adj = min(1.0, max(prev, (m - i) * p))
        out[k] = adj
        prev = adj
    return out


def comparar(ruta_a: Path, ruta_b: Path) -> dict[str, Path]:
    A = json.loads(Path(ruta_a).read_text(encoding="utf-8"))
    B = json.loads(Path(ruta_b).read_text(encoding="utf-8"))
    da, db = A["resultados"], B["resultados"]
    avisos = []
    if da["conjunto"]["sha256"] != db["conjunto"]["sha256"]:
        avisos.append("Los conjuntos tienen sha256 distinto: la comparación no es válida.")
    if da["modo"] != db["modo"]:
        avisos.append(f"Modos distintos ({da['modo']} vs {db['modo']}).")
    if da["audiencia"] != db["audiencia"]:
        avisos.append(f"Audiencias distintas ({da['audiencia']} vs {db['audiencia']}).")
    va = (A["procedencia"].get("instrumento") or {}).get("version", 1)
    vb = (B["procedencia"].get("instrumento") or {}).get("version", 1)
    if va != vb:
        avisos.append(f"Versiones del instrumento numérico distintas ({va} vs {vb}): la exactitud "
                      "numérica no es comparable.")
    conj = Path(da["conjunto"]["ruta"]).stem
    ra = {r["id"]: r for r in da["registros"]}
    rb = {r["id"]: r for r in db["registros"]}
    ids = sorted(set(ra) & set(rb))
    res: dict[str, Any] = {}
    grupos = {"Global": ids, **{n: [i for i in ids if ra[i]["nivel"] == n] for n in NIVELES}}
    for g, gids in grupos.items():
        res[g] = {}
        for k, _ in METRICAS_BINARIAS:
            pares = [(ra[i]["banderas"][k], rb[i]["banderas"][k]) for i in gids]
            pares = [(x, y) for x, y in pares if x is not None and y is not None]
            b = sum(1 for x, y in pares if x and not y)
            c = sum(1 for x, y in pares if not x and y)
            res[g][k] = {"n_pares": len(pares), "a": sum(1 for x, _ in pares if x),
                         "b": sum(1 for _, y in pares if y), "empeora": b, "mejora": c,
                         "p_mcnemar_exacto": mcnemar_exacto(b, c),
                         "ids_mejora": [i for i in gids if ra[i]["banderas"][k] is False and rb[i]["banderas"][k] is True],
                         "ids_empeora": [i for i in gids if ra[i]["banderas"][k] is True and rb[i]["banderas"][k] is False]}
    holm_g = holm({k: res["Global"][k]["p_mcnemar_exacto"] for k, _ in METRICAS_BINARIAS})
    for k, _ in METRICAS_BINARIAS:
        res["Global"][k]["p_holm"] = holm_g[k]
    lat = {}
    for etq, d, rr in (("a", da, ra), ("b", db, rb)):
        v = [rr[i]["latencia_s"] for i in ids if rr[i].get("latencia_s") is not None]
        lat[etq] = {"p50": metrics.p50(v), "p95": metrics.p95(v)}
    num = {etq: {c: d["agregados"]["Global"][c] for c in ("cifras_graficadas", "ranuras_descripcion")}
           for etq, d in (("a", da), ("b", db))}
    data = {"a": {"archivo": Path(ruta_a).name, "etiqueta": da["etiqueta"],
                  "commit": A["procedencia"].get("commit_codigo_medido"), "instrumento": va},
            "b": {"archivo": Path(ruta_b).name, "etiqueta": db["etiqueta"],
                  "commit": B["procedencia"].get("commit_codigo_medido"), "instrumento": vb},
            "conjunto": conj,
            "n_pares": len(ids), "avisos": avisos, "binarias": res, "latencia_s": lat,
            "exactitud_numerica": num,
            "metodo": "McNemar exacto (binomial bilateral sobre pares discordantes); Holm entre las "
                      f"{len(METRICAS_BINARIAS)} métricas binarias del nivel Global; por nivel, p sin ajustar."}
    sub = comparar_conocimiento(ra, rb, ids)
    if sub is not None:
        data["subgrupo_conocimiento"] = sub
    prov = common.provenance(corpus={"nota": "comparación de resultados guardados"},
                             extra={"fase": f"{conj}_comparacion", "a": data["a"], "b": data["b"],
                                    "instrumento": huella_instrumento()})
    sufijo = "_reverificado" if da.get("reverificacion") and db.get("reverificacion") else ""
    rutas = common.save_results(f"{conj}_comparacion_{da['etiqueta']}_vs_{db['etiqueta']}{sufijo}", data, prov=prov)
    md = rutas["json"].with_suffix(".md")
    md.write_text(markdown_comparacion(data), encoding="utf-8")
    rutas["md"] = md
    print(f"[DETALLE] comparación → {rutas['json']}\n[DETALLE] markdown → {md}")
    return rutas


def comparar_conocimiento(ra: dict, rb: dict, ids: list[str]) -> Optional[dict]:
    """Pares del subgrupo «periodo depende de conocimiento» (None si no hay ítems marcados en ambos)."""
    ids_c = [i for i in ids if ra[i].get("conocimiento") and rb[i].get("conocimiento")]
    if not ids_c:
        return None
    out: dict[str, Any] = {"n": len(ids_c), "ids": ids_c, "binarias": {}}
    for k, _ in CLAVES_CONOCIMIENTO:
        pares = [(i, ra[i]["conocimiento"][k], rb[i]["conocimiento"][k]) for i in ids_c]
        pares = [(i, x, y) for i, x, y in pares if x is not None and y is not None]
        b = sum(1 for _, x, y in pares if x and not y)
        c = sum(1 for _, x, y in pares if not x and y)
        out["binarias"][k] = {"n_pares": len(pares), "a": sum(1 for _, x, _ in pares if x),
                              "b": sum(1 for _, _, y in pares if y), "empeora": b, "mejora": c,
                              "p_mcnemar_exacto": mcnemar_exacto(b, c),
                              "ids_mejora": [i for i, x, y in pares if not x and y],
                              "ids_empeora": [i for i, x, y in pares if x and not y]}
    out["nota"] = ("Descriptivo (p sin ajustar). En «aclaracion» y «aclaracion_pide_fechas» "
                   "un cambio a ✘ no es necesariamente un empeoramiento: depende de si la respuesta "
                   "acertó el periodo.")
    return out


def markdown_comparacion(data: dict) -> str:
    a, b = data["a"], data["b"]
    g = data["binarias"]["Global"]

    def p(x):
        return "—" if x is None else f"{x:.3f}"

    out = [f"# Nivel de detalle — comparación «{a['etiqueta']}» vs «{b['etiqueta']}»", "",
           f"- A: `{a['archivo']}` (commit medido `{a['commit']}`, instrumento {a.get('instrumento', 1)})",
           f"- B: `{b['archivo']}` (commit medido `{b['commit']}`, instrumento {b.get('instrumento', 1)})",
           f"- Pares (misma pregunta): {data['n_pares']}. {data['metodo']}"]
    out += [f"- AVISO: {x}" for x in data["avisos"]]
    out += ["", "## Global", "", "| Métrica | n pares | A | B | empeora (A✔ B✘) | mejora (A✘ B✔) | p McNemar | p Holm |",
            "|---|---|---|---|---|---|---|---|"]
    for k, nombre in METRICAS_BINARIAS:
        m = g[k]
        out.append(f"| {nombre} | {m['n_pares']} | {m['a']} | {m['b']} | {m['empeora']} | {m['mejora']} | "
                   f"{p(m['p_mcnemar_exacto'])} | {p(m['p_holm'])} |")
    out += ["", "## Por nivel (A → B, aciertos/pares; p sin ajustar)", "",
            "| Nivel | " + " | ".join(n for _, n in METRICAS_BINARIAS) + " |", "|---|" + "---|" * len(METRICAS_BINARIAS)]
    for nivel in NIVELES:
        r = data["binarias"].get(nivel) or {}
        celdas = []
        for k, _ in METRICAS_BINARIAS:
            m = r.get(k) or {}
            celdas.append("n/a" if not m.get("n_pares") else
                          f"{m['a']}→{m['b']}/{m['n_pares']} (p={p(m['p_mcnemar_exacto'])})")
        out.append(f"| {nivel} | " + " | ".join(celdas) + " |")
    ex = data["exactitud_numerica"]
    lat = data["latencia_s"]
    out += ["", "## Exactitud numérica y latencia (descriptivo)", "",
            "| | A | B |", "|---|---|---|",
            f"| Cifras graficadas incorrectas | {_celda_err(ex['a']['cifras_graficadas'])} | {_celda_err(ex['b']['cifras_graficadas'])} |",
            f"| Ranuras de descripción incorrectas | {_celda_err(ex['a']['ranuras_descripcion'])} | {_celda_err(ex['b']['ranuras_descripcion'])} |",
            f"| Latencia p50 / p95 (s) | {lat['a']['p50']:.1f} / {lat['a']['p95']:.1f} | {lat['b']['p50']:.1f} / {lat['b']['p95']:.1f} |"]
    out += ["", "## Preguntas que cambian (Global)", ""]
    for k, nombre in METRICAS_BINARIAS:
        m = g[k]
        if m["ids_mejora"] or m["ids_empeora"]:
            out.append(f"- {nombre}: mejora {', '.join(m['ids_mejora']) or '—'}; empeora {', '.join(m['ids_empeora']) or '—'}")
    sg = data.get("subgrupo_conocimiento")
    if sg:
        out += ["", f"## Subgrupo: el periodo depende de conocimiento del mundo ({sg['n']} pares)", "",
                sg["nota"], "", "| Métrica | n pares | A | B | A✔ B✘ | A✘ B✔ | p McNemar | cambian (A✘→B✔ / A✔→B✘) |",
                "|---|---|---|---|---|---|---|---|"]
        for k, nombre in CLAVES_CONOCIMIENTO:
            m = sg["binarias"][k]
            out.append(f"| {nombre} | {m['n_pares']} | {m['a']} | {m['b']} | {m['empeora']} | {m['mejora']} | "
                       f"{p(m['p_mcnemar_exacto'])} | {', '.join(m['ids_mejora']) or '—'} / "
                       f"{', '.join(m['ids_empeora']) or '—'} |")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Reverificación de una corrida guardada (sin volver a ejecutar el sistema)
# ---------------------------------------------------------------------------

def reverificar(ruta: Path) -> dict[str, Path]:
    """Vuelve a puntuar la exactitud numérica de ``ruta`` con el instrumento actual, a partir de
    su ``_crudo.json.gz``. Los demás campos (plan, vistas, latencias) se conservan tal cual."""
    import httpx

    import run_oe4

    ruta = Path(ruta)
    doc = json.loads(ruta.read_text(encoding="utf-8"))
    d = copy.deepcopy(doc["resultados"])
    if d.get("reverificacion"):
        raise SystemExit("[DETALLE] El archivo ya es una reverificación: use la corrida original.")
    conjunto = Path(d["conjunto"]["ruta"]).stem
    set_path, _ = vd.rutas_conjunto(conjunto)
    if vd.sha256_canonico(set_path) != d["conjunto"]["sha256"]:
        raise SystemExit("[DETALLE] El conjunto actual no coincide con el sha256 de la corrida.")
    items = {i["id"]: i for i in vd.cargar_conjunto(set_path)}
    crudo_path = ruta.with_name(ruta.stem + "_crudo.json.gz")
    with gzip.open(crudo_path, "rt", encoding="utf-8") as f:
        crudos = json.load(f)["respuestas"]

    # Misma «verdad» que la corrida original: su caché de BCRPData (descargas nuevas se cuentan).
    cache_verdad = d["arranque"].get("cache_verdad")
    if not cache_verdad:
        raise SystemExit("[DETALLE] La corrida no registró caché de verdad (¿--sin-verificacion?).")
    orig_cache = common._cache  # noqa: SLF001
    common._cache = lambda n: orig_cache(cache_verdad if n == "oe4_bcrp_crudo" else n)  # noqa: SLF001
    descargas = {"n": 0}
    get_orig = httpx.get

    def get_contado(*a, **k):
        descargas["n"] += 1
        return get_orig(*a, **k)

    httpx.get = get_contado
    common.add_backend_to_path()
    from app.catalog.metadata_catalog import get_catalog  # catálogo del CSV (sin BD ni .env)

    verdad = run_oe4.Verdad(get_catalog())
    cfg = common.load_config()
    rel_tol = float(cfg["tolerancias"]["cifras_relativa"])
    reps, seed = int(cfg["oe3"]["bootstrap_reps"]), int(cfg["semilla"])
    control = {"n": 0, "coinciden": 0, "difieren": []}
    try:
        for rec in d["registros"]:
            original = rec.get("verificacion")
            if rec.get("resultado") != "respondida" or original is None:
                continue
            payload = crudos[rec["id"]]
            excluir = [bool(v.get("relacional")) for v in rec.get("vistas") or []]
            if len(excluir) != len(payload.get("charts") or []):
                raise SystemExit(f"[DETALLE] {rec['id']}: vistas registradas != gráficos del crudo.")
            v1 = _verificar(payload, verdad, rel_tol, excluir=excluir, instrumento=1)
            control["n"] += 1
            if v1 == original:
                control["coinciden"] += 1
            else:
                control["difieren"].append(rec["id"])
            rec["verificacion_original"] = original
            rec["verificacion"] = _verificar(payload, verdad, rel_tol, excluir=excluir,
                                             instrumento=VERSION_INSTRUMENTO)
            rec["banderas"] = evaluar_item(items[rec["id"]], rec)
    finally:
        httpx.get = get_orig
        common._cache = orig_cache  # noqa: SLF001

    d["agregados"] = agregar(d["registros"], reps, seed)
    if d.get("subgrupo_conocimiento") is not None:
        d["subgrupo_conocimiento"] = agregar_conocimiento(d["registros"], reps, seed)
    d["reverificacion"] = {
        "archivo_original": ruta.name, "sha256_original": common.file_sha256(ruta),
        "crudo_original": crudo_path.name, "sha256_crudo": common.file_sha256(crudo_path),
        "cache_verdad": cache_verdad, "descargas_api_nuevas": descargas["n"],
        "control_v1": control,
        "nota": ("Exactitud numérica recalculada con el instrumento actual sobre las respuestas "
                 "guardadas; plan, vistas, latencias y resultados no cambian (no se ejecutó el sistema). "
                 "verificacion_original conserva la verificación de la corrida. control_v1: el instrumento 1 "
                 "reproduce la verificación original (misma verdad y catálogo)."),
    }
    prov = copy.deepcopy(doc["procedencia"])
    prov["procedencia_reverificacion"] = {
        "fecha_utc": ahora().isoformat(timespec="seconds"), "git": common.git_info(),
        "comando": " ".join(sys.argv), "catalogo_verdad": "CSV local (get_catalog, sin BD)",
    }
    prov["instrumento"] = huella_instrumento()
    prov["verificacion_numerica"] = (f"run_oe4.verificar_graficos, instrumento {VERSION_INSTRUMENTO} "
                                     f"(reverificación), caché {cache_verdad}; vistas relacionales excluidas")
    rutas = common.save_results(f"{conjunto}_{d['etiqueta']}_reverificado", d, prov=prov)
    md = rutas["json"].with_suffix(".md")
    md.write_text(markdown_resumen(json.loads(rutas["json"].read_text(encoding="utf-8")), rutas["json"].name),
                  encoding="utf-8")
    rutas["md"] = md
    print(f"[DETALLE] control instrumento 1: {control['coinciden']}/{control['n']} coinciden "
          f"(difieren: {control['difieren']}); descargas nuevas: {descargas['n']}")
    print(f"[DETALLE] reverificado → {rutas['json']}\n[DETALLE] resumen → {md}")
    return rutas


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="accion", required=True)
    e = sub.add_parser("ejecutar", help="corre el conjunto en el pipeline real (en proceso)")
    e.add_argument("--etiqueta", required=True, help="p. ej. antes / despues")
    e.add_argument("--modo", choices=["sin_llm", "llm"], default="sin_llm")
    e.add_argument("--audiencia", default="profesional", choices=["ciudadano", "estudiante", "profesional"])
    e.add_argument("--pausa", type=float, default=1.0, help="segundos entre preguntas (cortesía BCRPData)")
    e.add_argument("--web", action="store_true", help="habilita el contexto web (apagado por defecto)")
    e.add_argument("--solo", default=None, help="ids separados por comas (depuración)")
    e.add_argument("--sin-verificacion", action="store_true", help="omite la verificación numérica OE4")
    e.add_argument("--conjunto", default=vd.CONJUNTO_DEFECTO, help="detalle_v1 (defecto), detalle_v2 o detalle_v3")
    e.add_argument("--commit-instrumento", default=None,
                   help="commit del arnés cuando se ejecuta desde otro árbol (p. ej. un worktree del código medido)")
    v = sub.add_parser("reverificar", help="vuelve a puntuar la exactitud numérica desde el _crudo.json.gz")
    v.add_argument("archivo", type=Path)
    r = sub.add_parser("resumen", help="regenera el markdown de una corrida guardada")
    r.add_argument("archivo", type=Path)
    r.add_argument("--salida", type=Path, default=None)
    c = sub.add_parser("comparar", help="comparación pareada A vs B")
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    a = ap.parse_args()

    def _ruta(p: Path) -> Path:
        if p.is_file():
            return p
        alt = common.eval_path(str(p))
        return alt if alt.is_file() else common.results_dir() / p.name

    if a.accion == "ejecutar":
        ejecutar(a.etiqueta, a.modo, a.audiencia, a.pausa, a.web,
                 [x.strip() for x in a.solo.split(",")] if a.solo else None, not a.sin_verificacion,
                 conjunto=a.conjunto, commit_instrumento=a.commit_instrumento)
    elif a.accion == "reverificar":
        reverificar(_ruta(a.archivo))
    elif a.accion == "resumen":
        src = _ruta(a.archivo)
        doc = json.loads(src.read_text(encoding="utf-8"))
        dst = a.salida or src.with_suffix(".md")
        dst.write_text(markdown_resumen(doc, src.name), encoding="utf-8")
        print(f"[DETALLE] resumen → {dst}")
    else:
        comparar(_ruta(a.a), _ruta(a.b))


if __name__ == "__main__":
    main()
