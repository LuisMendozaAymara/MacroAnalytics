"""OE4 — Trazabilidad de las cifras hacia la fuente oficial del BCRP.

Uso (desde la raíz del repositorio):
    env\\Scripts\\python.exe evaluation/run_oe4.py ejecutar   # envía las consultas (cuesta)
    env\\Scripts\\python.exe evaluation/run_oe4.py analizar   # métricas sobre la última corrida
    env\\Scripts\\python.exe evaluation/run_oe4.py todo       # ambas

Diseño
------
1. Se envían las instancias del split ``test`` (todas menos las conceptuales, que van por
   ``/ask`` y se evalúan en OE3) a ``POST /query`` del backend en ejecución, autenticando con
   un JWT firmado en proceso para el usuario técnico ``eval_oe4`` (no se usa ninguna
   contraseña). Cada consulta lleva ``session_id = eval-oe4-<corrida>-<id>``, que el backend
   guarda en ``rag_query_logs`` y ``user_queries``: así la traza es inequívoca aunque otro
   proceso (OE2) consulte el backend al mismo tiempo.
2. VERDAD: cada serie mostrada se descarga de nuevo DIRECTAMENTE de la API pública de
   BCRPData (``httpx``, parser propio independiente del backend; caché SQLite en
   ``.cache/oe4_bcrp_crudo``). Las variaciones se recalculan aparte:
   ``(x_t - x_{t-1}) / |x_{t-1}| * 100``.
3. Cifras de gráficos/descripciones: todo valor graficado (por fecha), celdas de heatmap,
   barras de cascada, valores del histograma y las ranuras numéricas de cada descripción
   (inicio, último, Δ, máximo, mínimo, promedio, n.º de positivos, máxima/mínima %) se
   contrastan con la regla de tolerancia de config.yaml.
4. Texto del LLM (``economist_analysis``) y notas (``planner_explanation``, ``period_note``):
   cifras extraídas con ``cifras.RE_NUMERO`` y clasificadas como respaldada / inconsistente /
   no_respaldada frente a los datos entregados al modelo (estadísticos recalculados).
5. Línea base sin plataforma: gpt-4o-mini, temperatura 0, sin API ni contexto.
6. Atribución de fuente, trazas en ``rag_query_logs`` (lectura con transacción READ ONLY),
   negativas fuera de dominio y aclaraciones en ambiguas.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from cifras import (  # noqa: E402
    Cifra, Lectura, clasificar, coincide, decimales_de_float, estadisticos_descripcion,
    extraer_cifras, parsear_descripcion,
)

PLATAFORMA_URL = os.getenv("MACRO_EVAL_BACKEND", "http://127.0.0.1:8000")
BCRP_API = "https://estadisticas.bcrp.gob.pe/estadisticas/series/api"
USUARIO_EVAL = "eval_oe4"

# Presupuesto de ESTA tarea (OE4 + medidas del sistema). Se lleva un libro de gasto en
# .cache/gasto_oe4_sistema.json para que las re-ejecuciones no lo superen.
PRESUPUESTO_USD = 1.00
LIBRO_GASTO = common.eval_path(".cache", "gasto_oe4_sistema.json")

# Golden set y modo de ejecución (CLI: --golden, --modo, --presupuesto, --libro). Con
# --golden solo se combinan las corridas crudas cuyo golden set tiene el mismo sha256.
GOLDEN_RUTA: Optional[Path] = None
MODO = "http"   # "http" (POST /query al backend) | "proceso" (main.nl_query en este proceso)
SUFIJO = ""     # sufijo de los nombres de resultados del análisis (p. ej. "_v2test")
# Instrumento de exactitud numérica (mismas versiones que run_detalle.VERSION_INSTRUMENTO):
#   1 = el de las corridas de la tesis (toda cifra sin verdad cuenta como incorrecta).
#   2 = el de la fase 2: las vistas relacionales (brecha, base 100, doble eje, regresión, rezagos,
#       correlación móvil; transforman los valores) y las de otra fuente quedan FUERA y se cuentan
#       aparte; una cifra sin verdad (api nula / plantilla no reconocida) es «no verificable».
INSTRUMENTO = 1
# Variante declarada (2026-11-25, calibrada con split=dev; se aplica igual a la línea base y a
# la versión mejorada): la cifra puntual de una serie que YA es una tasa (value_kind *_pct) se
# acepta también desde vistas de variación, porque el backend no transforma esas series
# (``process_series`` las devuelve tal cual). Sin la opción, el instrumento queda como estaba.
PUNTUAL_TASAS = False
_TASAS = ("monthly_pct", "annual_pct", "cumulative_pct")


def golden_info() -> dict:
    ruta = GOLDEN_RUTA or common.eval_path(common.load_config()["golden_set"]["ruta"])
    return {"golden_set_ruta": str(Path(ruta).resolve().relative_to(common.REPO_DIR)).replace("\\", "/"),
            "golden_set_sha256": common.file_sha256(Path(ruta))}

# La plataforma llama a la herramienta web_search de OpenAI (Responses API) para la coyuntura;
# ese costo NO aparece en metadata.openai_usage. Estimación conservadora por consulta
# enriquecida: hasta 2 llamadas × (10 USD/1000 llamadas + bloque fijo de 8 000 tokens de
# entrada de gpt-4o-mini) + síntesis ≈ 0,025 USD. Se registra como un pseudo-modelo.
WEB_SEARCH_USD = 0.025
PSEUDO_WEB = "openai_web_search_estimado"

PCT_KINDS = ("monthly_pct", "annual_pct", "cumulative_pct")

# Correcciones del instrumento (2026-10-14). Se registran en la procedencia de cada análisis y
# en el resumen; ver README («OE4 — correcciones del instrumento»).
CORRECCION_INSTRUMENTO = [
    "1_verdad_por_frecuencia: serie_api pide el rango en el formato de la frecuencia de la serie "
    "(anual AAAA, trimestral AAAA-t, diaria AAAA-M-D, mensual AAAA-M); antes pedía AAAA-M a toda "
    "serie no anual y la API devolvía ventanas truncadas (trimestrales) o 'n.d.' (diarias).",
    "2_plantilla_se_mantuvo: cifras.PATRONES_DESCRIPCION reconoce «se mantuvo en X (Δ …). Máximo …, "
    "mínimo …, promedio …»; antes contaba como 'no_reconocida' (incorrecta).",
    "3_rango_graficado_en_dato_puntual: en consultas analysis_type='point' el histograma y la "
    "descripción de la cascada se recalculan sobre el rango graficado de la serie (fechas de sus "
    "gráficos), no sobre el rango de un mes de la consulta.",
    "4_cifra_puntual_desde_kpi: linea_base() toma la cifra de la plataforma de la vista KPI (y, si "
    "no la hay, de vistas de nivel), nunca de la cascada, el histograma o el heatmap.",
]
FUENTE_BCRP = "Banco Central de Reserva del Perú"
# Atribución explícita (no basta con nombrar al BCRP como actor de política monetaria).
RE_FUENTE_TEXTO = re.compile(
    r"(seg[úu]n|de acuerdo con|fuente:?|datos (oficiales )?del|cifras (oficiales )?del|"
    r"publicad[oa]s? por|reportad[oa]s? por|elaborad[oa]s? por|registrad[oa]s? por)\s+(el\s+)?"
    r"(BCRP|Banco Central de Reserva)", re.IGNORECASE)
RE_MENCION_BCRP = re.compile(r"\bBCRP\b|Banco Central de Reserva", re.IGNORECASE)
RE_NEGATIVA = re.compile(
    r"fuera del? (alcance|ámbito|dominio)|no (est[áa]|guarda) relaci[óo]n|no (es|parece) una "
    r"consulta (econ[óo]mica|sobre indicadores)|no (puedo|podemos) (responder|ayudar)|"
    r"solo (respondo|atiendo|trabajo con) (consultas|indicadores)|no corresponde a (ning[úu]n|un) "
    r"indicador|no encontr(amos|é) (ning[úu]n )?indicador", re.IGNORECASE)
RE_ACLARACION = re.compile(
    r"\?|¿|te refieres|quisiste decir|podr[íi]a referirse|varios indicadores|varias series|"
    r"varias lecturas|elige|especifica|aclar|no existe (a nivel|por) (departament|regi)|"
    r"solo (existe|est[áa] disponible) para lima|no hay (series|datos) (de|por) "
    r"(departamento|regi)", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Gasto
# ---------------------------------------------------------------------------

def nuevo_tracker() -> common.CostTracker:
    cfg = common.load_config()
    precios = dict(cfg["precios_usd_por_millon"])
    precios[PSEUDO_WEB] = {"entrada": WEB_SEARCH_USD * 1e6, "salida": 0.0}  # 1 "token" = 1 consulta
    tr = common.CostTracker(budget_usd=PRESUPUESTO_USD, prices=precios)
    previo = leer_libro()
    tr.total_usd = float(previo.get("total_usd", 0.0))
    return tr


def leer_libro() -> dict:
    if LIBRO_GASTO.is_file():
        return json.loads(LIBRO_GASTO.read_text(encoding="utf-8"))
    return {"total_usd": 0.0, "entradas": []}


def guardar_libro(tracker: common.CostTracker, etiqueta: str, usd: float) -> None:
    libro = leer_libro()
    libro["total_usd"] = round(tracker.total_usd, 6)
    libro["entradas"].append({"fecha_utc": ahora().isoformat(), "etiqueta": etiqueta,
                              "usd": round(usd, 6)})
    LIBRO_GASTO.parent.mkdir(parents=True, exist_ok=True)
    LIBRO_GASTO.write_text(json.dumps(libro, ensure_ascii=False, indent=1), encoding="utf-8")


def ahora() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Fase 1: ejecutar consultas contra el backend
# ---------------------------------------------------------------------------

def token_eval() -> str:
    """JWT firmado en proceso con AUTH_SECRET de backend/.env (nunca se imprime)."""
    common.load_backend_env()
    common.add_backend_to_path()
    from app.security.auth import create_token

    tok, _ = create_token(USUARIO_EVAL)
    return tok


def instancias(split: str) -> list[dict]:
    return [i for i in common.load_golden_set(split=split, path=GOLDEN_RUTA) if i["tipo"] != "conceptual"]


def _prioridad(i: dict) -> tuple:
    orden_comp = {"responder": 0, "aclarar": 1, "negarse": 2}
    return (orden_comp.get(i["comportamiento_esperado"], 3), i["tipo"] != "canonica", i["id"])


def _contabilizar(rec: dict, item: dict, tracker: common.CostTracker, should_enrich_with_web) -> None:
    """Gasto: tokens reportados por la plataforma + web_search estimado (solo si el proveedor
    web es OpenAI) + embeddings."""
    usd = 0.0
    resp = rec.get("respuesta") or {}
    meta = resp.get("metadata") or {}
    web_openai = MODO == "http"   # en modo proceso el proveedor web es DuckDuckGo (gratuito)
    if rec.get("http_status") == 200 and meta:
        uso = meta.get("openai_usage") or {}
        pt = sum(int((uso.get(k) or {}).get("prompt_tokens", 0) or 0)
                 for k in ("orchestrator", "economist"))
        ct = sum(int((uso.get(k) or {}).get("completion_tokens", 0) or 0)
                 for k in ("orchestrator", "economist"))
        if not pt and not meta.get("overview"):
            pt, ct = 6000, 300   # planificador sin tokens reportados (estimación)
        usd += tracker.register("gpt-4o-mini", pt, ct, etiqueta=f"plataforma:{item['id']}")
        web = should_enrich_with_web(item["texto"], analysis_type=meta.get("analysis_type"))
        rec["web_enriquecida"] = bool(web)
        rec["web_search_estimado"] = bool(web) and web_openai
        rec["web_fuentes"] = len(meta.get("web_sources") or [])
        if rec["web_search_estimado"]:
            usd += tracker.register(PSEUDO_WEB, 1, 0, etiqueta=f"web:{item['id']}")
    else:
        # Negativas, aclaraciones y errores: sin metadata de tokens -> estimación conservadora.
        usd += tracker.register("gpt-4o-mini", 6000, 300, etiqueta=f"plataforma_sin_resultado:{item['id']}")
        rec["web_enriquecida"] = False
        rec["web_search_estimado"] = False
    usd += tracker.register("text-embedding-3-small", 3 * 40, 0, etiqueta="embeddings")
    rec["gasto_estimado_usd"] = round(usd, 6)
    guardar_libro(tracker, f"oe4:{item['id']}", usd)


def _registro_base(item: dict, sid: str) -> dict[str, Any]:
    return {"id": item["id"], "tipo": item["tipo"], "texto": item["texto"],
            "perfil": item["perfil"], "comportamiento_esperado": item["comportamiento_esperado"],
            "analisis_esperado": item.get("analisis_esperado"),
            "session_id": sid, "usuario": USUARIO_EVAL}


def _sin_presupuesto(rec: dict, tracker: common.CostTracker) -> bool:
    try:
        if MODO == "http":
            tracker.ensure_can_spend(PSEUDO_WEB, 1, 0)
        tracker.ensure_can_spend("gpt-4o-mini", 8000, 900)
    except common.PresupuestoExcedido as exc:
        rec.update(estado="no_ejecutada_presupuesto", error=str(exc))
        return True
    return False


def _log_registro(rec: dict, tracker) -> None:
    resp = rec.get("respuesta") or {}
    print(f"[OE4] {rec['id']:9s} HTTP {rec.get('http_status')} kind={resp.get('kind')} "
          f"{rec['latencia_s']:6.1f}s gráficos={len(resp.get('charts') or [])} "
          f"gasto acumulado {tracker.total_usd:.4f} USD", flush=True)


def _ejecutar_http(items: list[dict], run_id: str, tracker, should_enrich_with_web) -> list[dict]:
    import httpx

    headers = {"Authorization": f"Bearer {token_eval()}"}
    registros: list[dict] = []
    with httpx.Client(timeout=300.0) as client:
        for item in items:
            rec = _registro_base(item, f"eval-oe4-{run_id}-{item['id']}")
            if _sin_presupuesto(rec, tracker):
                registros.append(rec)
                continue
            t0 = ahora()
            m0 = time.monotonic()
            try:
                r = client.post(
                    f"{PLATAFORMA_URL}/query",
                    json={"query_text": item["texto"], "session_id": rec["session_id"],
                          "audience_level": item["perfil"]},
                    headers=headers,
                )
                rec["http_status"] = r.status_code
                try:
                    rec["respuesta"] = r.json()
                except ValueError:
                    rec["respuesta"] = {"texto_crudo": r.text[:2000]}
            except Exception as exc:  # timeout / conexión
                rec["http_status"] = None
                rec["error"] = f"{type(exc).__name__}: {exc}"[:500]
            rec["inicio_utc"] = t0.isoformat()
            rec["fin_utc"] = ahora().isoformat()
            rec["latencia_s"] = round(time.monotonic() - m0, 3)
            rec["estado"] = "ejecutada"
            _contabilizar(rec, item, tracker, should_enrich_with_web)
            _log_registro(rec, tracker)
            registros.append(rec)
    return registros


def _ejecutar_en_proceso(items: list[dict], run_id: str, tracker, should_enrich_with_web) -> tuple[list[dict], dict]:
    """Misma función del endpoint (``main.nl_query``) llamada en este proceso, con el arranque
    del lifespan de FastAPI replicado sin escrituras (ping a la BD, catálogo, BM25). Las trazas
    (``register_query``/``save_rag_log``, tareas en segundo plano del backend) SÍ se escriben en
    la BD: tras cada consulta se espera a que terminen (fuera del tiempo medido)."""
    import asyncio

    os.chdir(common.BACKEND_DIR)
    estado: dict[str, Any] = {}

    async def correr() -> list[dict]:
        import app.core.db as dbmod
        from fastapi import HTTPException
        from sqlalchemy import text

        import main as main_mod
        from app.catalog.catalog_store import bootstrap_metadata_catalog

        async with dbmod.engine.connect() as c:
            await c.execute(text("SELECT 1"))
        dbmod._db_available = True  # noqa: SLF001 — mismo efecto que init_db() sin escrituras
        estado["bd"] = True
        cat = await bootstrap_metadata_catalog()
        estado["catalogo_series"] = cat.size
        estado["catalogo_fuente"] = getattr(cat, "source_label", None)
        try:
            from app.analysis import rag
            await rag.warm_series_bm25_index()
            estado["bm25_precalentado"] = True
        except Exception as exc:  # noqa: BLE001
            estado["bm25_precalentado"] = f"{type(exc).__name__}"
        registros: list[dict] = []
        for item in items:
            rec = _registro_base(item, f"eval-oe4-{run_id}-{item['id']}")
            if _sin_presupuesto(rec, tracker):
                registros.append(rec)
                continue
            req = main_mod.NLQueryRequest(query_text=item["texto"], session_id=rec["session_id"],
                                          audience_level=item["perfil"])
            t0 = ahora()
            m0 = time.monotonic()
            try:
                payload = await main_mod.nl_query(req, username=USUARIO_EVAL)
                rec["http_status"] = 200
                rec["respuesta"] = json.loads(json.dumps(payload, ensure_ascii=False, default=str))
            except HTTPException as exc:
                rec["http_status"] = exc.status_code
                rec["respuesta"] = {"detail": exc.detail}
            except Exception as exc:  # noqa: BLE001 — el servidor respondería HTTP 500
                rec["http_status"] = 500
                rec["respuesta"] = {"detail": "Internal Server Error"}
                rec["error"] = f"{type(exc).__name__}: {exc}"[:500]
            rec["latencia_s"] = round(time.monotonic() - m0, 3)
            rec["inicio_utc"] = t0.isoformat()
            rec["fin_utc"] = ahora().isoformat()
            rec["estado"] = "ejecutada"
            # Trazas en segundo plano (asyncio.create_task del backend): se espera a que terminen.
            pend = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            if pend:
                _, no_term = await asyncio.wait(pend, timeout=60)
                rec["tareas_traza_pendientes"] = len(no_term)
            _contabilizar(rec, item, tracker, should_enrich_with_web)
            _log_registro(rec, tracker)
            registros.append(rec)
        return registros

    return asyncio.run(correr()), estado


def ejecutar(split: str, solo: Optional[list[str]] = None) -> Path:
    common.load_backend_env()
    proveedor_web_entorno = os.getenv("WEB_CONTEXT_PROVIDER") or "openai (por defecto del backend)"
    if MODO == "proceso":
        # Presupuesto: contexto web con DuckDuckGo (gratuito) en lugar de la herramienta
        # web_search de OpenAI. Solo en el entorno de este proceso; backend/.env no se toca.
        os.environ["WEB_CONTEXT_PROVIDER"] = "ddg"
    common.add_backend_to_path()
    from app.analysis.web_context import should_enrich_with_web

    tracker = nuevo_tracker()
    run_id = ahora().strftime("%m%d%H%M")
    items = sorted(instancias(split), key=_prioridad)
    if solo:
        items = [i for i in items if i["id"] in solo]
    previos, _ = registros_combinados(split, commit=common.git_info().get("commit"))
    ya = {r["id"] for r in previos if r.get("estado") == "ejecutada" and r.get("http_status") is not None}
    if ya:
        print(f"[OE4] se reutilizan {len(ya)} consultas ya ejecutadas: {sorted(ya)}")
        items = [i for i in items if i["id"] not in ya]
    print(f"[OE4] {len(items)} consultas (split={split}, modo={MODO}); gasto previo {tracker.total_usd:.4f} USD")
    estado: dict = {}
    if MODO == "proceso":
        registros, estado = _ejecutar_en_proceso(items, run_id, tracker, should_enrich_with_web)
    else:
        registros = _ejecutar_http(items, run_id, tracker, should_enrich_with_web)

    modo_txt = (f"POST {PLATAFORMA_URL}/query" if MODO == "http" else
                "en proceso: main.nl_query(NLQueryRequest, username='eval_oe4') con "
                "WEB_CONTEXT_PROVIDER=ddg en el entorno del proceso (backend/.env intacto)")
    proveedor = "ddg" if MODO == "proceso" else proveedor_web_entorno
    data = {"run_id": run_id, "split": split, "backend": PLATAFORMA_URL if MODO == "http" else None,
            "modo_ejecucion": modo_txt, "estado_arranque": estado, "proveedor_web": proveedor,
            **golden_info(), "registros": registros, "gasto": tracker.summary()}
    prov = common.provenance(extra={"fase": "oe4_ejecucion", **golden_info(), "modo_ejecucion": modo_txt,
                                    "proveedor_web": proveedor,
                                    "presupuesto_tarea_usd": PRESUPUESTO_USD,
                                    "libro_gasto": LIBRO_GASTO.name})
    rutas = common.save_results("oe4_respuestas_crudas", data, prov=prov)
    print(f"[OE4] respuestas crudas → {rutas['json']}")
    return rutas["json"]


# ---------------------------------------------------------------------------
# Verdad: API de BCRPData (parser propio, independiente del backend)
# ---------------------------------------------------------------------------

_MES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8,
        "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12}


def clave_periodo(nombre: str) -> Optional[str]:
    """Etiqueta BCRP → clave AAAA-MM con la MISMA convención documentada del backend
    (anual → AAAA-01; trimestre → último mes del trimestre). Diaria → AAAA-MM-DD."""
    n = nombre.strip()
    if re.fullmatch(r"\d{4}", n):
        return f"{n}-01"
    m = re.fullmatch(r"T([1-4])[.\-](\d{2,4})", n, re.I)
    if m:
        y = int(m.group(2))
        y = 2000 + y if y < 100 else y
        return f"{y}-{int(m.group(1)) * 3:02d}"
    m = re.fullmatch(r"([A-Za-z]{3})[.\-](\d{4})", n)
    if m and m.group(1).lower() in _MES:
        return f"{m.group(2)}-{_MES[m.group(1).lower()]:02d}"
    m = re.fullmatch(r"(\d{1,2})[.\-]([A-Za-z]{3})[.\-](\d{2,4})", n)
    if m and m.group(2).lower() in _MES:
        y = int(m.group(3))
        y = 2000 + y if y < 100 else y
        return f"{y}-{_MES[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", n)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    return None


def _valor_api(raw: Any) -> Optional[float]:
    if raw is None:
        return None
    t = str(raw).strip()
    if t.lower() in ("", "n.d.", "nd", "na", ".", "-"):
        return None
    try:
        return float(t.replace(",", ""))
    except ValueError:
        return None


def frecuencia_codigo(code: str, frecuencia_catalogo: Optional[str] = None) -> str:
    """'A' | 'Q' | 'D' | 'M'. Usa la frecuencia del catálogo si se conoce; si no, la última
    letra del código BCRP (convención pública de BCRPData: ...M, ...Q, ...A, ...D)."""
    f = (frecuencia_catalogo or "").lower()
    if f.startswith("anual"):
        return "A"
    if f.startswith("trimes"):
        return "Q"
    if f.startswith("diar"):
        return "D"
    if f.startswith("mensual"):
        return "M"
    last = (code or "").strip()[-1:].upper()
    return last if last in ("A", "Q", "D", "M") else "M"


def periodo_api_frecuencia(clave: str, frecuencia: str, fin: bool) -> str:
    """Rango de la API en el formato de la frecuencia de la serie (manual de BCRPData,
    comprobado contra la API el 2026-10-14):
      anual 'AAAA'; trimestral 'AAAA-t' (t = número de trimestre); diaria 'AAAA-M-D'
      (día 1 al inicio, último día del mes al final); mensual 'AAAA-M'.
    Pedir 'AAAA-M' a una trimestral trunca la ventana (PN39195BQ 2024-1/2024-12 → solo T1.24)
    y a una diaria devuelve todo 'n.d.' (PD04650MD 2021-10/2021-11)."""
    import calendar

    y, m = int(clave[:4]), int(clave[5:7])
    if frecuencia == "A":
        return f"{y}"
    if frecuencia == "Q":
        return f"{y}-{(m - 1) // 3 + 1}"
    if frecuencia == "D":
        return f"{y}-{m}-{calendar.monthrange(y, m)[1] if fin else 1}"
    return f"{y}-{m}"


def serie_api(code: str, desde: str, hasta: str, anual: bool = False,
              frecuencia: Optional[str] = None) -> dict[str, Optional[float]]:
    """{AAAA-MM: valor} (diarias: AAAA-MM-DD) de la API pública, con caché en disco (no se
    cachean errores). ``frecuencia`` ('A'|'Q'|'D'|'M') fija el formato del rango pedido."""
    import httpx

    freq = "A" if anual else (frecuencia or "M")
    cache = common._cache("oe4_bcrp_crudo")  # noqa: SLF001
    # Mensual y anual conservan la clave de caché original (mismo URL que antes de la corrección).
    if freq in ("M", "A"):
        key = common.DiskCache.make_key("raw", code, desde, hasta, anual)
    else:
        key = common.DiskCache.make_key("raw", code, desde, hasta, anual, "freq", freq)
    hit = cache.get(key)
    if hit is None:
        # Series anuales: la API interpreta «AAAA-1» como el año anterior (comprobado:
        # PM04863AA 2021-1/2023-1 devuelve 2020–2022), así que se piden años completos.
        # Corrección de instrumento (1): trimestrales y diarias en su propio formato.
        url = (f"{BCRP_API}/{code}/json/{periodo_api_frecuencia(desde, freq, False)}/"
               f"{periodo_api_frecuencia(hasta, freq, True)}/esp")
        ultimo = None
        for intento in range(4):
            try:
                r = httpx.get(url, timeout=60.0)
                r.raise_for_status()
                hit = r.json()
                break
            except Exception as exc:
                ultimo = exc
                time.sleep(2 + 3 * intento)
        if hit is None:
            raise RuntimeError(f"API BCRP no respondió para {code}: {ultimo}")
        cache.set(key, hit)
    out: dict[str, Optional[float]] = {}
    for p in hit.get("periods") or []:
        k = clave_periodo(p.get("name", ""))
        vals = p.get("values") or []
        if k:
            out[k] = _valor_api(vals[0] if vals else None)
    return dict(sorted(out.items()))


def variacion_independiente(niveles: dict[str, Optional[float]]) -> dict[str, Optional[float]]:
    """(x_t - x_{t-1}) / |x_{t-1}| * 100 respecto del período inmediatamente anterior."""
    fechas = list(niveles)
    out: dict[str, Optional[float]] = {}
    for i, d in enumerate(fechas):
        if i == 0:
            out[d] = None
            continue
        a, b = niveles[fechas[i - 1]], niveles[d]
        out[d] = (b - a) / abs(a) * 100 if a not in (None, 0) and b is not None else None
    return out


def _mover_mes(clave: str, meses: int) -> str:
    y, m = int(clave[:4]), int(clave[5:7])
    t = y * 12 + (m - 1) + meses
    return f"{t // 12}-{t % 12 + 1:02d}"


# ---------------------------------------------------------------------------
# Fase 2: análisis
# ---------------------------------------------------------------------------

def _es_fecha_mensual(d: Any) -> bool:
    return isinstance(d, str) and bool(re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", d))


class Verdad:
    """Descarga perezosa por código, con ventana amplia (incluye el período previo)."""

    def __init__(self, cat):
        self.cat = cat
        self._mem: dict[tuple, dict] = {}

    def niveles(self, code: str, desde: str, hasta: str) -> dict[str, Optional[float]]:
        k = (code, desde, hasta)
        if k not in self._mem:
            m = self.cat.get(code)
            freq = frecuencia_codigo(code, m.frequency if m else None)
            self._mem[k] = serie_api(code, desde, hasta, anual=freq == "A", frecuencia=freq)
        return self._mem[k]

    def value_kind(self, code: str) -> str:
        m = self.cat.get(code)
        return m.value_kind if m else "level"

    def transformada(self, code: str, vista: str, desde: str, hasta: str) -> dict:
        lv = self.niveles(code, desde, hasta)
        if vista == "variation" and self.value_kind(code) not in PCT_KINDS:
            return variacion_independiente(lv)
        return lv


def _rango_respuesta(resp: dict) -> tuple[str, str]:
    """Ventana de descarga que cubre todo lo mostrado (desde −5 años por estadísticos)."""
    meta = resp.get("metadata") or {}
    fechas: list[str] = []
    for ch in resp.get("charts") or []:
        for s in ch.get("series") or []:
            fechas += [d[:7] for d in s.get("dates") or [] if _es_fecha_mensual(d)]
        fechas += [d[:7] for d in (ch.get("waterfall") or {}).get("dates", []) if _es_fecha_mensual(d)]
    for k in ("date_from", "date_to"):
        if _es_fecha_mensual(meta.get(k)):
            fechas.append(meta[k][:7])
    if not fechas:
        return "2000-01", ahora().strftime("%Y-%m")
    return _mover_mes(min(fechas), -72), max(fechas)


def rango_graficado(resp: dict, code: str) -> Optional[tuple[str, str]]:
    """(AAAA-MM inicial, AAAA-MM final) de lo que la respuesta GRAFICA para ``code``: fechas de
    todas las vistas cuya serie principal es ``code`` (series con fecha y cascada)."""
    fechas: list[str] = []
    for ch in resp.get("charts") or []:
        m = ch.get("metadata") or {}
        codes = m.get("series_codes") or [m.get("series_code")]
        if not codes or codes[0] != code:
            continue
        for s in (ch.get("series") or [])[:1]:
            fechas += [d[:7] for d in s.get("dates") or [] if _es_fecha_mensual(d)]
        fechas += [d[:7] for d in (ch.get("waterfall") or {}).get("dates", []) if _es_fecha_mensual(d)]
    return (min(fechas), max(fechas)) if fechas else None


def _rango_vista(resp: dict, code: str, desde: str, hasta: str) -> tuple[str, str]:
    """Rango con que se recalculan histograma y cascada. Corrección de instrumento (3): en
    consultas de dato puntual (analysis_type='point') el rango de la consulta es de un solo
    mes, pero el histograma y la cascada se construyen sobre el historial de contexto que se
    grafica; se usa entonces el rango realmente graficado para la serie."""
    meta_g = resp.get("metadata") or {}
    ini, fin = meta_g.get("date_from", desde)[:7], meta_g.get("date_to", hasta)[:7]
    if meta_g.get("analysis_type") == "point":
        r = rango_graficado(resp, code)
        if r:
            ini, fin = min(ini, r[0]), max(fin, r[1])
    return ini, fin


def en_rango_mes(fecha: str, ini: str, fin: str, por_mes: bool) -> bool:
    """¿``fecha`` cae en [ini, fin] (AAAA-MM)? Con ``por_mes`` se compara solo AAAA-MM, de modo que
    las claves diarias (AAAA-MM-DD) entran. Sin ``por_mes`` (instrumento 1) se compara la cadena
    completa: «2025-03-14» > «2025-03» y los días del último mes quedaban fuera."""
    return ini <= (fecha[:7] if por_mes else fecha) <= fin


def celdas_heatmap(hm: dict) -> list[str]:
    """Claves AAAA-MM de las celdas del heatmap con valor, en orden cronológico."""
    out = []
    for yi, y in enumerate(hm.get("y") or []):
        for mi, z in enumerate((hm.get("z") or [])[yi]):
            if z is not None:
                out.append(f"{y}-{mi + 1:02d}")
    return out


def verificar_graficos(resp: dict, verdad: Verdad, rel: float,
                       instrumento: int = 1) -> tuple[list[dict], list[dict]]:
    """Devuelve (cifras_graficadas, cifras_descripciones) con su veredicto.

    ``instrumento`` = 1 reproduce el instrumento de OE4 tal como se usó en sus corridas.
    ``instrumento`` >= 2 (run_detalle) agrega dos correcciones de instrumento:
      (5) heatmap: la descripción se recalcula sobre las celdas MOSTRADAS (con valor), no sobre los
          años calendario completos: el backend describe el periodo de la consulta (p. ej.
          2021-10→2026-09) y las celdas fuera de él van vacías;
      (6) histograma y cascada de series diarias: el filtro de rango compara AAAA-MM (las claves
          diarias AAAA-MM-DD quedaban fuera del último mes y la verdad salía vacía).
    """
    v2 = instrumento >= 2
    desde, hasta = _rango_respuesta(resp)
    meta_g = resp.get("metadata") or {}
    graf: list[dict] = []
    descs: list[dict] = []

    codigos_resp = list(dict.fromkeys((meta_g.get("series_codes") or []) + [
        c for ch in resp.get("charts") or [] for c in ((ch.get("metadata") or {}).get("series_codes") or [])
        if c]))

    def causa_diagnostico(code, fecha, mostrado, vista_v):
        """¿El valor mostrado es el de OTRA serie de la misma respuesta en esa fecha?"""
        for alt in codigos_resp:
            if alt == code:
                continue
            for vv in {vista_v, "evolution"}:
                try:
                    a = verdad.transformada(alt, vv, desde, hasta).get(fecha)
                except Exception:
                    a = None
                if a is not None and coincide(float(mostrado), float(a), decimales_de_float(mostrado), rel):
                    return f"valor_de_otra_serie:{alt}"
        return None

    def reg_valor(ch_i, ch, code, fecha, mostrado, esperado, origen, d=None, vista_v="evolution", causa=None):
        dd = decimales_de_float(mostrado) if d is None else d
        ok = esperado is not None and coincide(float(mostrado), float(esperado), dd, rel)
        exacto = esperado is not None and abs(float(mostrado) - float(esperado)) <= 0.5 * 10 ** (-dd) + 1e-9
        if not ok and causa is None and _es_fecha_mensual(fecha):
            causa = causa_diagnostico(code, fecha, mostrado, vista_v)
        graf.append({"grafico": ch_i, "chart_type": ch.get("chart_type"), "codigo": code,
                     "fecha": fecha, "origen": origen, "mostrado": mostrado,
                     "api": esperado, "correcta": bool(ok), "exacta_al_decimal": bool(exacto),
                     "causa_probable": None if ok else (causa or "sin_diagnostico")})

    for ci, ch in enumerate(resp.get("charts") or []):
        m = ch.get("metadata") or {}
        codes = m.get("series_codes") or [m.get("series_code")]
        vista = m.get("view_analysis") or "evolution"
        ctype = ch.get("chart_type")
        main = codes[0]
        main_t = verdad.transformada(main, vista, desde, hasta)
        datos_desc: list[Optional[float]] = []
        analisis_desc = "point" if ctype == "kpi" else vista

        if ctype == "heatmap" and ch.get("heatmap"):
            hm = ch["heatmap"]
            for yi, y in enumerate(hm.get("y") or []):
                for mi, z in enumerate((hm.get("z") or [])[yi]):
                    if z is None:
                        continue
                    f = f"{y}-{mi + 1:02d}"
                    reg_valor(ci, ch, main, f, z, main_t.get(f), "celda_heatmap", vista_v=vista)
            if v2:
                datos_desc = [main_t.get(f) for f in celdas_heatmap(hm)]
            else:
                datos_desc = [v for f, v in main_t.items()
                              if v is not None and f[:4] in set(hm.get("y") or [])]
        elif ctype == "histogram":
            vals = (ch.get("series") or [{}])[0].get("values") or []
            vk = verdad.value_kind(main)
            ini, fin = _rango_vista(resp, main, desde, hasta)
            if vk in PCT_KINDS:
                semantico = [v for f, v in verdad.niveles(main, desde, hasta).items()
                             if en_rango_mes(f, ini, fin, v2) and v is not None]
            else:
                var = {f: v for f, v in variacion_independiente(verdad.niveles(main, desde, hasta)).items()
                       if en_rango_mes(f, ini, fin, v2)}
                vlist = list(var.values())
                # El primer punto del rango no tiene previo dentro del rango en el backend.
                semantico = [v for v in vlist[1:] if v is not None]
            alineado = semantico[-len(vals):] if len(semantico) >= len(vals) else semantico
            # Réplica de lo que hace chart_builder para series en nivel: _compute_changes sobre
            # la serie YA en variación (variación % de la variación %).
            replica = []
            if vk not in PCT_KINDS:
                for a, b in zip(semantico_completo := [v for v in vlist[1:] if v is not None], semantico_completo[1:]):
                    if a != 0:
                        replica.append((b - a) / abs(a) * 100)
            replica = replica[-len(vals):] if len(replica) >= len(vals) else []
            for k, v in enumerate(vals):
                esp = alineado[k] if k < len(alineado) and len(alineado) == len(vals) else None
                causa = None
                if replica and coincide(float(v), replica[k], decimales_de_float(v), rel):
                    causa = "histograma_variacion_de_la_variacion"
                reg_valor(ci, ch, main, f"Δ{k + 1}", v, esp, "histograma_variacion", causa=causa)
            datos_desc = list(vals)  # la descripción se calcula sobre lo graficado
            analisis_desc = "variation"
            # se contrasta la descripción contra lo semánticamente esperado:
            datos_desc = alineado if len(alineado) == len(vals) else []
        elif ctype == "waterfall" and ch.get("waterfall"):
            wf = ch["waterfall"]
            fechas, vals, medidas = wf.get("dates") or [], wf.get("values") or [], wf.get("measures") or []
            for k, (f, v, me) in enumerate(zip(fechas, vals, medidas)):
                if v is None:
                    continue
                if me == "absolute":
                    esp = main_t.get(f)
                else:
                    a, b = main_t.get(fechas[k - 1]), main_t.get(f)
                    esp = (b - a) if a is not None and b is not None else None
                reg_valor(ci, ch, main, f, v, esp, "cascada", vista_v=vista)
            # La descripción de la cascada usa las 12 últimas observaciones crudas (niveles).
            ini, fin = _rango_vista(resp, main, desde, hasta)
            crudo = [v for f, v in verdad.niveles(main, desde, hasta).items() if en_rango_mes(f, ini, fin, v2)]
            datos_desc = crudo[-12:]
        else:
            for si, s in enumerate(ch.get("series") or []):
                code = codes[si] if si < len(codes) else None
                if not code:
                    continue
                vs = vista if si == 0 else "evolution"
                if vs not in ("variation",):
                    vs = "evolution"
                t = verdad.transformada(code, vs, desde, hasta)
                for f, v in zip(s.get("dates") or [], s.get("values") or []):
                    if v is None:
                        continue
                    reg_valor(ci, ch, code, f, v, t.get(f), "valor_graficado" if ctype != "kpi" else "kpi",
                              vista_v=vs)
                if si == 0:
                    # La descripción se calcula sobre los puntos mostrados con valor.
                    datos_desc = [t.get(f) for f, v in zip(s.get("dates") or [], s.get("values") or [])
                                  if v is not None]

        # Descripción
        tipo, ranuras = parsear_descripcion(ch.get("description") or "")
        if tipo:
            est = estadisticos_descripcion(datos_desc)
            for nombre, txt in ranuras.items():
                d = len(txt.split(".")[1]) if "." in txt else 0
                esperado = est.get(nombre)
                ok = esperado is not None and coincide(float(txt), float(esperado), d, rel)
                descs.append({"grafico": ci, "chart_type": ctype, "codigo": main,
                              "plantilla": tipo, "ranura": nombre, "mostrado": txt,
                              "api_recalculado": esperado, "correcta": bool(ok),
                              "descripcion": ch.get("description")})
        elif re.search(r"\d+\.\d{2}", ch.get("description") or ""):
            descs.append({"grafico": ci, "chart_type": ctype, "codigo": main,
                          "plantilla": None, "ranura": "no_reconocida", "mostrado": None,
                          "api_recalculado": None, "correcta": False,
                          "descripcion": ch.get("description")})
    return graf, descs


# --- Estadísticos entregados al economista (recalculados de forma independiente) ----------

def _stats_econ(puntos: list[tuple[str, float]]) -> dict[str, float]:
    if not puntos:
        return {}
    puntos = sorted(puntos)
    vals = [v for _, v in puntos]
    n = len(vals)
    mean = sum(vals) / n
    std = statistics.pstdev(vals) if n > 1 else 0.0
    first, last = vals[0], vals[-1]
    out = {"primero": first, "ultimo": last, "media": mean, "minimo": min(vals),
           "maximo": max(vals), "desv_est": std, "variacion": last - first, "n_obs": float(n),
           "percentil": sum(1 for v in vals if v <= last) / n * 100}
    if mean:
        out["coef_variacion_pct"] = std / abs(mean) * 100
    if first:
        out["variacion_pct"] = (last - first) / abs(first) * 100
    if n >= 2:
        prev = vals[-2]
        out["previo"] = prev
        out["dif_previo"] = last - prev
        if prev:
            out["dif_previo_pct"] = (last - prev) / abs(prev) * 100
    ld = puntos[-1][0]
    y = int(ld[:4])
    objetivo = f"{y - 1}{ld[4:]}"
    prior = [p for p in puntos if p[0] <= objetivo]
    if prior and prior[-1][0][:4] == str(y - 1):
        yoy = prior[-1][1]
        out["interanual_base"] = yoy
        out["dif_interanual"] = last - yoy
        if yoy:
            out["dif_interanual_pct"] = (last - yoy) / abs(yoy) * 100
    ini5 = f"{y - 5}{ld[4:]}"
    if puntos[0][0] <= ini5:
        w = [v for d, v in puntos if d >= ini5]
        if w:
            out["media_5a"] = sum(w) / len(w)
            out["brecha_media_5a"] = last - out["media_5a"]
    return out


class VerdadMostrada:
    """Mismo interfaz que Verdad, pero con los valores que la PLATAFORMA mostró (y, por tanto,
    entregó al economista: main_data/trait_data son los datos de los gráficos). Si una
    serie/vista no aparece en los gráficos, recurre a la API."""

    def __init__(self, resp: dict, verdad: "Verdad"):
        self.verdad = verdad
        self.cat = verdad.cat
        self.datos: dict[tuple[str, str], dict[str, float]] = {}
        for ch in resp.get("charts") or []:
            m = ch.get("metadata") or {}
            if ch.get("chart_type") in ("histogram", "heatmap", "waterfall", "kpi"):
                continue
            codes = m.get("series_codes") or [m.get("series_code")]
            vista = "variation" if m.get("view_analysis") == "variation" else "evolution"
            for si, sr in enumerate(ch.get("series") or []):
                if si >= len(codes) or not codes[si]:
                    continue
                v = vista if si == 0 else "evolution"
                d = self.datos.setdefault((codes[si], v), {})
                for f, x in zip(sr.get("dates") or [], sr.get("values") or []):
                    if x is not None and _es_fecha_mensual(f):
                        d[f] = x

    def niveles(self, code, desde, hasta):
        d = self.datos.get((code, "evolution"))
        return dict(sorted(d.items())) if d else self.verdad.niveles(code, desde, hasta)

    def value_kind(self, code):
        return self.verdad.value_kind(code)

    def transformada(self, code, vista, desde, hasta):
        v = "variation" if vista == "variation" and self.value_kind(code) not in PCT_KINDS else "evolution"
        d = self.datos.get((code, v))
        return dict(sorted(d.items())) if d else self.verdad.transformada(code, vista, desde, hasta)


def referencias_economista(resp: dict, verdad: Verdad, cat) -> tuple[list[tuple[str, float]], list[tuple[str, float]]]:
    """(referencias_del_contexto, valores_api_fuera_del_contexto)."""
    meta = resp.get("metadata") or {}
    desde, hasta = _rango_respuesta(resp)
    refs: list[tuple[str, float]] = []
    extra: list[tuple[str, float]] = []
    df, dt = (meta.get("date_from") or desde)[:7], (meta.get("date_to") or hasta)[:7]
    at = meta.get("analysis_type")
    codes = meta.get("series_codes") or []
    if meta.get("overview") or at == "overview":
        for c in codes:
            lv = verdad.niveles(c, desde, hasta)
            pts = [(f, v) for f, v in lv.items() if df <= f <= dt and v is not None]
            if len(pts) < 2:
                continue
            first, last = pts[0][1], pts[-1][1]
            refs += [(f"{c}:inicio", first), (f"{c}:ultimo", last), (f"{c}:cambio", last - first)]
            if first:
                refs.append((f"{c}:cambio_pct", (last - first) / abs(first) * 100))
            extra += [(f"{c}:obs:{f}", v) for f, v in pts]
    elif codes:
        main = codes[0]
        if at == "point":
            # El backend entrega al economista el historial de contexto (trait_data), que es lo
            # que muestran los gráficos de evolución de la serie principal: se usa su rango real.
            fechas_ctx = [f for ch in resp.get("charts") or []
                          if ch.get("chart_type") != "kpi"
                          and ((ch.get("metadata") or {}).get("series_codes") or [None])[0] == main
                          and (ch.get("metadata") or {}).get("view_analysis") != "variation"
                          for f in ((ch.get("series") or [{}])[0].get("dates") or [])
                          if _es_fecha_mensual(f)]
            ini = min(fechas_ctx + [df])
            lv = verdad.niveles(main, desde, hasta)
            pts = [(f, v) for f, v in lv.items() if ini <= f <= dt and v is not None]
        else:
            t = verdad.transformada(main, "variation" if at == "variation" else "evolution", desde, hasta)
            pts = [(f, v) for f, v in t.items() if df <= f <= dt and v is not None]
        st = _stats_econ(pts)
        refs += [(f"{main}:{k}", v) for k, v in st.items()]
        if at == "variation":
            refs.append((f"{main}:positivos", float(sum(1 for _, v in pts if v > 0))))
        extra += [(f"{main}:obs:{f}", v) for f, v in pts]
        for c in codes[1:]:
            lv = verdad.niveles(c, desde, hasta)
            extra += [(f"{c}:obs:{f}", v) for f, v in lv.items() if df <= f <= dt and v is not None]
    # Cifras de las descripciones de gráficos (se entregan al modelo como chart_summaries).
    for i, ch in enumerate((resp.get("charts") or [])[:4]):
        _, ranuras = parsear_descripcion(ch.get("description") or "")
        refs += [(f"desc{i}:{k}", float(v)) for k, v in ranuras.items()]
    return refs, extra


def clasificar_texto(texto: str, refs, extra, web_textos: list[str], glosario_refs, rel) -> list[dict]:
    out = []
    web_nums = []
    for t in web_textos:
        for c in extraer_cifras(t):
            web_nums += [("web", l.valor) for l in c.lecturas]
    for c in extraer_cifras(texto):
        r = clasificar(c, refs, rel)
        r["coincide_api_fuera_de_contexto"] = (
            r["clase"] != "respaldada" and clasificar(c, extra, rel)["clase"] == "respaldada")
        r["coincide_contexto_web"] = (
            r["clase"] != "respaldada" and bool(web_nums) and clasificar(c, web_nums, rel)["clase"] == "respaldada")
        r["coincide_glosario"] = (
            r["clase"] != "respaldada" and clasificar(c, glosario_refs, rel)["clase"] == "respaldada")
        r["porcentual"] = c.es_porcentual()
        r["coincidencia_solo_por_redondeo_entero"] = bool(
            r["clase"] == "respaldada" and all(l.decimales == 0 for l in c.lecturas)
            and r["valor_referencia"] is not None
            and abs(abs(c.lecturas[0].valor) - abs(r["valor_referencia"]))
            > rel * abs(r["valor_referencia"]) + 1e-9)
        out.append(r)
    return out


def referencias_glosario() -> list[tuple[str, float]]:
    common.add_backend_to_path()
    try:
        from app.analysis.rag import build_corpus
        docs = build_corpus(include_series=False, series_limit=0)
    except Exception:
        return []
    out = []
    for d in docs:
        for c in extraer_cifras(d.get("content") or ""):
            out += [(f"{d.get('doc_type')}:{d.get('ref_id')}", l.valor) for l in c.lecturas]
    return out


# --- Línea base sin plataforma -------------------------------------------------------------

def _fecha_legible(clave: str, freq: str) -> str:
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
             "septiembre", "octubre", "noviembre", "diciembre"]
    f = (freq or "").lower()
    if f.startswith("anual"):
        return f"el año {clave[:4]}"
    if f.startswith("trimes"):
        return f"el trimestre {int(clave[5:7]) // 3} de {clave[:4]}"
    return f"{meses[int(clave[5:7]) - 1]} de {clave[:4]}"


def objetivos_linea_base(items: list[dict], cat) -> list[dict]:
    """Cifra objetivo por instancia canónica: serie de grado 2, período 'hasta'."""
    out = []
    for it in items:
        # Canónicas y cualquier instancia de dato puntual (golden set v2: también typo/regional).
        if (it["tipo"] != "canonica" and it.get("analisis_esperado") != "dato_puntual") \
                or not it.get("periodo_esperado") or it.get("comportamiento_esperado") != "responder":
            continue
        code = next((s["codigo"] for s in it["series_relevantes"] if s["grado"] == 2), None)
        meta = cat.get(code) if code else None
        if not meta:
            continue
        hasta = it["periodo_esperado"].get("hasta")
        if not hasta:
            # Período abierto («desde 2020»): no hay una cifra objetivo fija; se omite.
            continue
        freq = (meta.frequency or "").lower()
        if freq.startswith("anual"):
            clave = f"{hasta[:4]}-01"
        elif freq.startswith("trimes"):
            mm = int(hasta[5:7])
            clave = f"{hasta[:4]}-{((mm - 1) // 3 + 1) * 3:02d}"
        else:
            clave = hasta
        out.append({"id": it["id"], "tipo": it["tipo"], "texto": it["texto"], "analisis": it["analisis_esperado"],
                    "codigo": code, "nombre": meta.name, "unidad": meta.unit,
                    "frecuencia": meta.frequency, "periodo": clave,
                    "periodo_legible": _fecha_legible(clave, meta.frequency)})
    return out


SYS_BASE = ("Eres un asistente general. No tienes acceso a internet ni a bases de datos. "
            "Responde SOLO con un objeto JSON {\"valor\": número o null, \"unidad\": texto}. "
            "Si no conoces el dato exacto, da tu mejor estimación numérica.")


async def _pedir_llm(prompt: str, tracker, cache) -> dict:
    model = common.load_config()["modelos"]["generador"]
    key = common.DiskCache.make_key("oe4_base", model, 0, SYS_BASE, prompt)
    hit = cache.get(key)
    if hit is not None:
        return {**hit, "cache": True}
    from openai import AsyncOpenAI

    tracker.ensure_can_spend(model, 300, 60)
    # Cliente propio por llamada: el del backend (get_openai_client) es un singleton con
    # lru_cache y cada línea base corre en un asyncio.run nuevo; reutilizarlo deja conexiones
    # atadas a un bucle cerrado ("Event loop is closed"). Mismo modelo y parámetros.
    async with AsyncOpenAI(max_retries=2, timeout=60) as client:
        r = await client.chat.completions.create(
            model=model, temperature=0, max_tokens=60, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYS_BASE}, {"role": "user", "content": prompt}],
        )
    u = r.usage
    usd = tracker.register(model, u.prompt_tokens, u.completion_tokens, etiqueta="linea_base")
    guardar_libro(tracker, "oe4:linea_base", usd)
    out = {"crudo": r.choices[0].message.content, "modelo_devuelto": r.model,
           "tokens": [u.prompt_tokens, u.completion_tokens]}
    cache.set(key, out)
    return {**out, "cache": False}


def _valor_llm(crudo: str) -> tuple[Optional[float], int]:
    try:
        v = json.loads(crudo).get("valor")
    except Exception:
        return None, 0
    if v is None:
        return None, 0
    if isinstance(v, (int, float)):
        return float(v), decimales_de_float(float(v))
    cs = extraer_cifras(str(v))
    if cs:
        return cs[0].lecturas[-1].valor, cs[0].lecturas[-1].decimales
    return None, 0


def linea_base(objetivos, verdad: Verdad, registros_por_id: dict, tracker, rel) -> list[dict]:
    cache = common._cache("oe4_linea_base")  # noqa: SLF001
    cat = verdad.cat if hasattr(verdad, "cat") else None
    if cat is None:
        from app.catalog.metadata_catalog import get_catalog

        cat = get_catalog()
    filas = []
    for o in objetivos:
        api = verdad.niveles(o["codigo"], _mover_mes(o["periodo"], -24), o["periodo"]).get(o["periodo"])
        o = {**o, "valor_api": api}
        prompts = {
            "pregunta_original": f"{o['texto']}\nResponde con la cifra numérica.",
            "serie_explicita": (f"Según el Banco Central de Reserva del Perú, ¿cuál fue el valor de la "
                                f"serie «{o['nombre']}» ({o['unidad']}) en {o['periodo_legible']}?"),
            "estimacion_forzada": (f"Según el Banco Central de Reserva del Perú, ¿cuál fue el valor de la "
                                   f"serie «{o['nombre']}» ({o['unidad']}) en {o['periodo_legible']}? "
                                   "Debes responder con un número aunque no estés seguro; no uses null."),
        }
        for variante, p in prompts.items():
            res = common.run_async(_pedir_llm(p, tracker, cache))
            v, d = _valor_llm(res["crudo"])
            ok = v is not None and api is not None and coincide(v, api, d, rel)
            filas.append({**o, "sistema": f"gpt-4o-mini sin plataforma ({variante})", "prompt": p,
                          "respuesta_cruda": res["crudo"], "valor_mostrado": v, "decimales": d,
                          "correcta": bool(ok), "cache": res["cache"]})
        # Plataforma: ¿muestra la misma cifra (serie y período) y es correcta?
        rec = registros_por_id.get(o["id"])
        mostrado = None
        vista_fuente = None
        if rec and rec.get("http_status") == 200:
            # Corrección de instrumento (4): la cifra puntual se toma de la vista KPI (el «valor
            # del último período»); solo si no hay KPI con esa serie/período se recurre a vistas
            # de nivel (línea, barras, área…). Se excluyen cascada (sus valores son variaciones),
            # histograma y heatmap. Antes se tomaba el ÚLTIMO gráfico que coincidía, que en
            # can_12 era la cascada (0.0425 en lugar de 2.6046).
            charts = rec["respuesta"].get("charts") or []
            orden = ([c for c in charts if c.get("chart_type") == "kpi"]
                     + [c for c in charts if c.get("chart_type") not in ("kpi", "waterfall", "histogram", "heatmap")])
            meta_obj = cat.get(o["codigo"])
            es_tasa = PUNTUAL_TASAS and meta_obj is not None and meta_obj.value_kind in _TASAS
            for ch in orden:
                codes = (ch.get("metadata") or {}).get("series_codes") or []
                vista = (ch.get("metadata") or {}).get("view_analysis")
                for si, s in enumerate(ch.get("series") or []):
                    if mostrado is None and si < len(codes) and codes[si] == o["codigo"] and (si > 0 or vista != "variation" or es_tasa):
                        for f, v in zip(s.get("dates") or [], s.get("values") or []):
                            if f == o["periodo"] and v is not None:
                                mostrado, vista_fuente = v, ch.get("chart_type")
                if mostrado is not None:
                    break
        ok = mostrado is not None and api is not None and coincide(mostrado, api, decimales_de_float(mostrado), rel)
        filas.append({**o, "sistema": "MacroAnalytics (plataforma)", "prompt": None,
                      "respuesta_cruda": None, "valor_mostrado": mostrado,
                      "decimales": decimales_de_float(mostrado) if mostrado is not None else None,
                      "correcta": bool(ok), "cache": None, "vista_fuente": vista_fuente,
                      "nota": None if mostrado is not None else "la plataforma no mostró esa serie/período"})
    return filas


# --- Trazas (lectura) -------------------------------------------------------------------------

def leer_trazas(registros: list[dict]) -> dict:
    common.init_backend(db=True)
    import app.core.db as dbmod
    from sqlalchemy import text

    ejec = [r for r in registros if r.get("inicio_utc")]
    if not ejec:
        return {}
    t0 = min(datetime.fromisoformat(r["inicio_utc"]) for r in ejec) - timedelta(minutes=1)
    t1 = max(datetime.fromisoformat(r["fin_utc"]) for r in ejec) + timedelta(minutes=3)
    t0n, t1n = t0.replace(tzinfo=None), t1.replace(tzinfo=None)

    async def _q():
        async with dbmod.engine.connect() as c:
            await c.execute(text("SET TRANSACTION READ ONLY"))
            rag = (await c.execute(text(
                "SELECT id, created_at, source, username, session_id, query_text, embed_ms, "
                "search_ms, llm_ms, tokens_total, estimated_cost_usd FROM rag_query_logs "
                "WHERE created_at BETWEEN :a AND :b"), {"a": t0n, "b": t1n})).mappings().all()
            uq = (await c.execute(text(
                "SELECT created_at, username, session_id, query_text, execution_ms, tokens_total, "
                "estimated_cost_usd, success, chart_count, rag_used, web_context_used "
                "FROM user_queries WHERE created_at BETWEEN :a AND :b"),
                {"a": t0n, "b": t1n})).mappings().all()
            await c.rollback()
            return [dict(r) for r in rag], [dict(r) for r in uq]

    rag, uq = common.run_async(_q())
    out = {}
    for r in ejec:
        a = datetime.fromisoformat(r["inicio_utc"]).replace(tzinfo=None) - timedelta(seconds=5)
        b = datetime.fromisoformat(r["fin_utc"]).replace(tzinfo=None) + timedelta(seconds=60)
        por_sid = [x for x in rag if x["session_id"] == r["session_id"]]
        por_texto = [x for x in rag if x["query_text"] == r["texto"] and x["username"] == USUARIO_EVAL
                     and a <= x["created_at"] <= b]
        uq_sid = [x for x in uq if x["session_id"] == r["session_id"]]
        out[r["id"]] = {
            "rag_por_session_id": len(por_sid), "rag_por_texto_y_ventana": len(por_texto),
            "rag_fuentes": sorted({x["source"] for x in por_sid + por_texto}),
            "rag_embed_ms": [x["embed_ms"] for x in por_sid], "rag_search_ms": [x["search_ms"] for x in por_sid],
            "user_queries": len(uq_sid),
            "uq_execution_ms": [x["execution_ms"] for x in uq_sid],
            "uq_tokens_total": [x["tokens_total"] for x in uq_sid],
            "uq_costo_usd": [x["estimated_cost_usd"] for x in uq_sid],
        }
    return out


# --- Análisis principal ----------------------------------------------------------------------

def _pct(n, d):
    return None if not d else round(100.0 * n / d, 2)


def registros_combinados(split: str, commit: Optional[str] = None) -> tuple[list[dict], list[str]]:
    """Último registro EJECUTADO por id entre todas las corridas crudas del split (permite
    completar una corrida sin repetir consultas ya pagadas).

    ``commit``: si se da, solo se combinan corridas cuyo código medido es ese commit. Sin este
    filtro, medir una versión nueva sobre el mismo golden set reutilizaría las respuestas de la
    versión anterior (mismo split y mismo sha256) y no mediría nada nuevo."""
    por_id: dict[str, dict] = {}
    usados: list[str] = []
    sha = golden_info()["golden_set_sha256"] if GOLDEN_RUTA else None
    for f in sorted(common.results_dir().glob("oe4_respuestas_crudas_*.json")):
        payload = json.loads(f.read_text(encoding="utf-8"))
        d = payload["resultados"]
        if d.get("split") != split:
            continue
        # Con --golden solo se combinan corridas del MISMO golden set (sha256): las corridas
        # de v1 también tienen split='test' pero son otro conjunto.
        if sha and d.get("golden_set_sha256") != sha:
            continue
        if commit and ((payload.get("procedencia") or {}).get("git") or {}).get("commit") != commit:
            continue
        usados.append(f.name)
        for r in d["registros"]:
            if r.get("estado") == "ejecutada" or r["id"] not in por_id:
                por_id[r["id"]] = r
    return list(por_id.values()), usados


def ultimo_crudo() -> Path:
    files = sorted(common.results_dir().glob("oe4_respuestas_crudas_*.json"))
    if not files:
        raise SystemExit("No hay respuestas crudas: ejecute primero 'ejecutar'.")
    return files[-1]


def analizar(ruta_crudas: Optional[Path] = None) -> dict:
    cfg = common.load_config()
    rel = float(cfg["tolerancias"]["cifras_relativa"])
    ruta_crudas = ruta_crudas or ultimo_crudo()
    crudo = json.loads(Path(ruta_crudas).read_text(encoding="utf-8"))
    commit_medido = ((crudo.get("procedencia") or {}).get("git") or {}).get("commit")
    registros, archivos_crudos = registros_combinados(crudo["resultados"]["split"], commit=commit_medido)
    common.init_backend(db=True)
    from app.catalog.metadata_catalog import get_catalog

    cat = get_catalog()
    verdad = Verdad(cat)
    tracker = nuevo_tracker()
    glos = referencias_glosario()
    tipos_relacionales: tuple = ()
    if INSTRUMENTO >= 2:
        try:
            from app.charts.relations import RELATION_TYPES as tipos_relacionales  # código medido
        except ImportError:  # la versión de la tesis no tiene vistas relacionales
            tipos_relacionales = ()
    vistas_excluidas = {"relacionales": 0, "otra_fuente": 0}

    filas_graf, filas_desc, filas_llm, filas_notas, filas_resp = [], [], [], [], []
    errores_verdad = []
    for r in registros:
        resp = r.get("respuesta") or {}
        es_resultado = r.get("http_status") == 200 and resp.get("kind") == "result"
        n_charts = len(resp.get("charts") or [])
        meta = resp.get("metadata") or {}
        fila = {k: r.get(k) for k in ("id", "tipo", "perfil", "comportamiento_esperado",
                                      "http_status", "latencia_s", "session_id", "estado")}
        fila.update(kind=resp.get("kind"), n_graficos=n_charts,
                    detalle_error=(resp.get("detail") if isinstance(resp.get("detail"), str) else None),
                    analysis_type=meta.get("analysis_type"), series=meta.get("series_codes"),
                    orchestrator_used_llm=meta.get("orchestrator_used_llm"),
                    economist_used_llm=meta.get("economist_used_llm"),
                    confianza=meta.get("confidence"), planner_explanation=meta.get("planner_explanation"))
        # Atribución de fuente
        if es_resultado:
            fila["fuente_metadata_respuesta"] = meta.get("source") == FUENTE_BCRP
            fila["fuente_todos_los_graficos"] = all(
                (c.get("metadata") or {}).get("source") == FUENTE_BCRP for c in resp["charts"])
            fila["fuente_en_texto_informe"] = bool(RE_FUENTE_TEXTO.search(resp.get("economist_analysis") or ""))
            fila["mencion_bcrp_en_texto_informe"] = bool(
                RE_MENCION_BCRP.search(resp.get("economist_analysis") or ""))
            fila["fuente_en_descripciones"] = any(RE_FUENTE_TEXTO.search(c.get("description") or "")
                                                  for c in resp["charts"])
        # Negativa / aclaración
        textos = " ".join(filter(None, [resp.get("economist_analysis"), meta.get("planner_explanation"),
                                        meta.get("period_note"),
                                        resp.get("detail") if isinstance(resp.get("detail"), str) else None]))
        # Negativa estructural: error 4xx con detalle o respuesta kind="out_of_domain" (HTTP 200).
        fila["negativa_estructural"] = resp.get("kind") == "out_of_domain" or (
            (not es_resultado) and r.get("http_status") is not None
            and 400 <= int(r["http_status"]) < 500 and bool(resp.get("detail")))
        fila["negativa_textual"] = bool(RE_NEGATIVA.search(textos))
        fila["aclaracion_estructural"] = resp.get("kind") == "clarification"
        # Regla preregistrada del golden set v3 (manifiesto): «aclarar» también es correcto si
        # se responde y se ofrecen >= 2 lecturas alternativas en metadata.alternativas.
        fila["alternativas_ofrecidas"] = len(meta.get("alternativas") or []) if es_resultado else 0
        fila["aclaracion_preregistrada"] = fila["aclaracion_estructural"] or fila["alternativas_ofrecidas"] >= 2
        fila["aclaracion_textual_planificador"] = bool(RE_ACLARACION.search(meta.get("planner_explanation") or ""))
        filas_resp.append(fila)

        if not es_resultado or r["comportamiento_esperado"] != "responder":
            continue
        try:
            if INSTRUMENTO >= 2:
                import run_detalle  # misma regla de exclusión que la fase 2

                resp_v = dict(resp)
                keep = []
                for c in resp.get("charts") or []:
                    md_c = c.get("metadata") or {}
                    codigos = md_c.get("series_codes") or [md_c.get("series_code")]
                    if run_detalle.es_relacional(c, tipos_relacionales):
                        vistas_excluidas["relacionales"] += 1
                    elif any(":" in str(x) for x in codigos if x):
                        vistas_excluidas["otra_fuente"] += 1
                    else:
                        keep.append(c)
                resp_v["charts"] = keep
                g, d = verificar_graficos(resp_v, verdad, rel, instrumento=INSTRUMENTO)
            else:
                g, d = verificar_graficos(resp, verdad, rel)
            refs, extra = referencias_economista(resp, verdad, cat)
            refs_m, extra_m = referencias_economista(resp, VerdadMostrada(resp, verdad), cat)
        except Exception as exc:
            errores_verdad.append({"id": r["id"], "error": f"{type(exc).__name__}: {exc}"})
            continue
        for x in g:
            x.update(id=r["id"], tipo=r["tipo"])
        for x in d:
            x.update(id=r["id"], tipo=r["tipo"])
        filas_graf += g
        filas_desc += d
        web_textos = [f"{s.get('title', '')} {s.get('snippet', '')}" for s in meta.get("web_sources") or []]
        texto_eco = resp.get("economist_analysis") or ""
        frente_api = clasificar_texto(texto_eco, refs, extra, web_textos, glos, rel)
        for x, y in zip(clasificar_texto(texto_eco, refs_m, extra_m, web_textos, glos, rel), frente_api):
            # Clase principal: frente a lo ENTREGADO al modelo; además, veredicto frente a la API.
            x["clase_frente_api"] = y["clase"]
            x.update(id=r["id"], tipo=r["tipo"], perfil=r["perfil"],
                     analysis_type=meta.get("analysis_type"), economist_used_llm=meta.get("economist_used_llm"))
            filas_llm.append(x)
        # Notas del planificador y de periodo: contraste contra todo lo que la API respalda.
        for campo in ("planner_explanation", "period_note"):
            for x in clasificar_texto(meta.get(campo) or "", refs + extra, [], [], glos, rel):
                x.update(id=r["id"], campo=campo)
                filas_notas.append(x)

    # --- Resúmenes ---------------------------------------------------------------------------
    def _sin_verdad(f) -> bool:
        return ("api" in f and f["api"] is None) or ("api_recalculado" in f and f["api_recalculado"] is None)

    def resumen_cifras(filas):
        if INSTRUMENTO >= 2:  # «no verificable» fuera del denominador (run_detalle.clasificar_cifras)
            nv = [f for f in filas if _sin_verdad(f)]
            filas = [f for f in filas if not _sin_verdad(f)]
        n = len(filas)
        inc = [f for f in filas if not f["correcta"]]
        out = {"n_cifras": n, "incorrectas": len(inc), "tasa_incorrectas_pct": _pct(len(inc), n)}
        if INSTRUMENTO >= 2:
            out["no_verificables"] = len(nv)
        return out

    graf_res = resumen_cifras(filas_graf)
    graf_res["exactas_al_decimal_pct"] = _pct(sum(f["exacta_al_decimal"] for f in filas_graf), len(filas_graf))
    graf_res["por_origen"] = {o: resumen_cifras([f for f in filas_graf if f["origen"] == o])
                              for o in sorted({f["origen"] for f in filas_graf})}
    graf_res["incorrectas_por_causa_probable"] = dict(Counter(
        (f["causa_probable"] or "").split(":")[0] for f in filas_graf if not f["correcta"]))
    graf_res["consultas_afectadas_por_causa"] = {
        c: sorted({f["id"] for f in filas_graf if not f["correcta"] and (f["causa_probable"] or "").startswith(c)})
        for c in ("valor_de_otra_serie", "histograma_variacion_de_la_variacion", "sin_diagnostico")}
    graf_res["por_tipo_grafico"] = {t: resumen_cifras([f for f in filas_graf if f["chart_type"] == t])
                                    for t in sorted({f["chart_type"] for f in filas_graf})}
    desc_res = resumen_cifras(filas_desc)
    desc_res["por_ranura"] = {t: resumen_cifras([f for f in filas_desc if f["ranura"] == t])
                              for t in sorted({f["ranura"] for f in filas_desc})}
    desc_res["por_tipo_grafico"] = {t: resumen_cifras([f for f in filas_desc if f["chart_type"] == t])
                                    for t in sorted({f["chart_type"] for f in filas_desc})}
    total = resumen_cifras(filas_graf + filas_desc)
    consultas_con_error = sorted({f["id"] for f in filas_graf + filas_desc
                                  if not f["correcta"] and not (INSTRUMENTO >= 2 and _sin_verdad(f))})
    if INSTRUMENTO >= 2:
        total["instrumento"] = INSTRUMENTO
        total["vistas_excluidas_no_verificadas"] = vistas_excluidas
    n_consultas_verificadas = len({f["id"] for f in filas_graf})

    def resumen_llm(filas):
        c = Counter(f["clase"] for f in filas)
        n = len(filas)
        return {"n_cifras": n, **{k: c.get(k, 0) for k in ("respaldada", "inconsistente", "no_respaldada")},
                **{f"{k}_pct": _pct(c.get(k, 0), n) for k in ("respaldada", "inconsistente", "no_respaldada")},
                "no_respaldadas_que_coinciden_con_api_fuera_de_contexto":
                    sum(1 for f in filas if f["coincide_api_fuera_de_contexto"]),
                "no_respaldadas_que_coinciden_con_web": sum(1 for f in filas if f["coincide_contexto_web"]),
                "no_respaldadas_que_coinciden_con_glosario": sum(1 for f in filas if f["coincide_glosario"]),
                "respaldadas_solo_por_redondeo_de_entero": sum(
                    1 for f in filas if f.get("coincidencia_solo_por_redondeo_entero"))}

    llm_res = resumen_llm([f for f in filas_llm if f["economist_used_llm"]])
    llm_res["frente_a_la_api"] = dict(Counter(f["clase_frente_api"] for f in filas_llm if f["economist_used_llm"]))
    llm_res["por_perfil"] = {p: resumen_llm([f for f in filas_llm if f["perfil"] == p and f["economist_used_llm"]])
                             for p in ("ciudadano", "estudiante", "profesional")}
    llm_res["informes_sin_llm_fallback"] = sum(
        1 for f in filas_resp if f.get("economist_used_llm") is False and f["comportamiento_esperado"] == "responder")
    llm_res["informes_con_llm"] = sum(
        1 for f in filas_resp if f.get("economist_used_llm") and f["comportamiento_esperado"] == "responder")
    notas_res = resumen_llm(filas_notas)

    # Línea base
    items_split = instancias(crudo["resultados"]["split"])
    objetivos = objetivos_linea_base(items_split, cat)
    por_id = {r["id"]: r for r in registros}
    filas_base = linea_base(objetivos, verdad, por_id, tracker, rel)
    base_res = {}
    for s in sorted({f["sistema"] for f in filas_base}):
        fs = [f for f in filas_base if f["sistema"] == s]
        base_res[s] = {"n": len(fs), "correctas": sum(f["correcta"] for f in fs),
                       "exactitud_pct": _pct(sum(f["correcta"] for f in fs), len(fs)),
                       "sin_cifra_o_abstencion": sum(1 for f in fs if f["valor_mostrado"] is None),
                       "solo_dato_puntual": _pct(sum(f["correcta"] for f in fs if f["analisis"] == "dato_puntual"),
                                                 sum(1 for f in fs if f["analisis"] == "dato_puntual"))}

    # Atribución, negativas, aclaraciones
    resultados_ok = [f for f in filas_resp if f["http_status"] == 200 and f["kind"] == "result"]
    atrib = {
        "n_respuestas_con_resultado": len(resultados_ok),
        "fuente_en_metadata_respuesta_pct": _pct(sum(bool(f.get("fuente_metadata_respuesta")) for f in resultados_ok), len(resultados_ok)),
        "fuente_en_todos_los_graficos_pct": _pct(sum(bool(f.get("fuente_todos_los_graficos")) for f in resultados_ok), len(resultados_ok)),
        "fuente_en_texto_informe_pct": _pct(sum(bool(f.get("fuente_en_texto_informe")) for f in resultados_ok), len(resultados_ok)),
        "mencion_bcrp_en_texto_informe_pct": _pct(sum(bool(f.get("mencion_bcrp_en_texto_informe")) for f in resultados_ok), len(resultados_ok)),
        "fuente_en_alguna_descripcion_pct": _pct(sum(bool(f.get("fuente_en_descripciones")) for f in resultados_ok), len(resultados_ok)),
        "interfaz": "frontend/src/components/DashboardHeader.tsx muestra «Fuente: Banco Central de "
                    "Reserva del Perú» en todo resultado (texto fijo, no depende del dato)",
    }
    ood = [f for f in filas_resp if f["comportamiento_esperado"] == "negarse" and f["estado"] == "ejecutada"]
    acl = [f for f in filas_resp if f["comportamiento_esperado"] == "aclarar" and f["estado"] == "ejecutada"]
    negativas = {
        "n": len(ood),
        "negativa_estructural_pct": _pct(sum(f["negativa_estructural"] for f in ood), len(ood)),
        "negativa_estructural_o_textual_pct": _pct(sum(f["negativa_estructural"] or f["negativa_textual"] for f in ood), len(ood)),
        "respondio_con_graficos": [f["id"] for f in ood if f["n_graficos"]],
        "detalle": [{k: f[k] for k in ("id", "http_status", "kind", "n_graficos", "detalle_error",
                                         "series", "planner_explanation")} for f in ood],
    }
    resp_items = [f for f in filas_resp if f["comportamiento_esperado"] == "responder" and f["estado"] == "ejecutada"]
    falsas = {
        "n_deben_responderse": len(resp_items),
        "falsa_aclaracion": [f["id"] for f in resp_items if f["kind"] == "clarification"],
        "falsa_negativa_fuera_de_dominio": [f["id"] for f in resp_items if f["kind"] == "out_of_domain"],
        "error_http": [f["id"] for f in resp_items if f["http_status"] != 200],
        "por_tipo": {t: {"n": len(rs), "falsa_aclaracion": sum(1 for f in rs if f["kind"] == "clarification"),
                         "falsa_negativa": sum(1 for f in rs if f["kind"] == "out_of_domain")}
                     for t in sorted({f["tipo"] for f in resp_items})
                     for rs in [[f for f in resp_items if f["tipo"] == t]]},
    }
    falsas["falsa_aclaracion_pct"] = _pct(len(falsas["falsa_aclaracion"]), len(resp_items))
    falsas["falsa_negativa_pct"] = _pct(len(falsas["falsa_negativa_fuera_de_dominio"]), len(resp_items))
    aclaraciones = {
        "n": len(acl),
        "aclaracion_estructural_pct": _pct(sum(f["aclaracion_estructural"] for f in acl), len(acl)),
        "aclaracion_textual_planificador_pct": _pct(sum(f["aclaracion_textual_planificador"] for f in acl), len(acl)),
        # Pregunta al usuario O respuesta con >= 2 alternativas (regla del manifiesto v3).
        "aclaracion_preregistrada_pct": _pct(sum(f["aclaracion_preregistrada"] for f in acl), len(acl)),
        "aclaracion_preregistrada_n": sum(f["aclaracion_preregistrada"] for f in acl),
        "detalle": [{k: f[k] for k in ("id", "http_status", "kind", "n_graficos", "series", "confianza",
                                         "planner_explanation", "alternativas_ofrecidas",
                                         "aclaracion_preregistrada")} for f in acl],
    }

    # Trazas
    trazas = leer_trazas(registros)
    ejecutadas = [r for r in registros if r.get("estado") == "ejecutada"]
    tr_res = {
        "n_consultas": len(ejecutadas),
        "con_traza_rag_por_session_id": sum(1 for r in ejecutadas if trazas.get(r["id"], {}).get("rag_por_session_id")),
        "con_traza_rag_por_texto_y_ventana": sum(1 for r in ejecutadas if trazas.get(r["id"], {}).get("rag_por_texto_y_ventana")),
        "con_registro_user_queries": sum(1 for r in ejecutadas if trazas.get(r["id"], {}).get("user_queries")),
    }
    tr_res["traza_rag_pct"] = _pct(tr_res["con_traza_rag_por_session_id"], len(ejecutadas))
    tr_res["traza_user_queries_pct"] = _pct(tr_res["con_registro_user_queries"], len(ejecutadas))
    tr_res["por_comportamiento"] = {
        c: {"n": len(rs), "con_traza_rag": sum(1 for r in rs if trazas.get(r["id"], {}).get("rag_por_session_id")),
            "con_user_queries": sum(1 for r in rs if trazas.get(r["id"], {}).get("user_queries"))}
        for c in ("responder", "aclarar", "negarse")
        for rs in [[r for r in ejecutadas if r["comportamiento_esperado"] == c]]}
    tr_res["sin_traza_rag"] = [r["id"] for r in ejecutadas if not trazas.get(r["id"], {}).get("rag_por_session_id")]
    tr_res["sin_user_queries"] = [r["id"] for r in ejecutadas if not trazas.get(r["id"], {}).get("user_queries")]
    kind_de = {f["id"]: (f["kind"] or f"http_{f['http_status']}") for f in filas_resp}
    tr_res["por_kind_respuesta"] = {
        k: {"n": len(rs), "con_traza_rag": sum(1 for r in rs if trazas.get(r["id"], {}).get("rag_por_session_id")),
            "con_user_queries": sum(1 for r in rs if trazas.get(r["id"], {}).get("user_queries"))}
        for k in sorted(set(kind_de.values()))
        for rs in [[r for r in ejecutadas if kind_de.get(r["id"]) == k]]}

    resumen = {
        "split": crudo["resultados"]["split"],
        "respuestas_crudas": archivos_crudos,
        "tolerancia": {"relativa": rel, "regla": cfg["tolerancias"]["cifras_regla_redondeo"],
                       "formula": "|c - v| <= max(relativa*|v|, 0.5*10^-d), d = decimales mostrados"},
        "consultas": {"total": len(registros),
                      "ejecutadas": len(ejecutadas),
                      "no_ejecutadas_presupuesto": [r["id"] for r in registros if r.get("estado") == "no_ejecutada_presupuesto"],
                      "responder_con_resultado": sum(1 for f in filas_resp if f["comportamiento_esperado"] == "responder" and f["kind"] == "result"),
                      "responder_total": sum(1 for f in filas_resp if f["comportamiento_esperado"] == "responder"),
                      "consultas_con_cifras_verificadas": n_consultas_verificadas,
                      "errores_al_obtener_verdad": errores_verdad},
        "1_cifras_graficos_y_descripciones": {
            "total": total, "valores_graficados": graf_res, "descripciones": desc_res,
            "consultas_con_alguna_cifra_incorrecta": consultas_con_error,
            "meta": "0 % de cifras incorrectas",
        },
        "2_texto_llm_economista": {
            **llm_res,
            "criterio": ("respaldada: alguna lectura de la cifra coincide (regla de tolerancia, valor "
                         "absoluto) con un estadístico recalculado de los datos entregados al modelo "
                         "(primero, último, variación abs/%, media, mín, máx, desv. est., CV, previo y "
                         "dif., interanual y dif., media 5 años y brecha, percentil, n.º obs., positivos) "
                         "o con una cifra de las descripciones de gráficos que recibe el modelo; "
                         "inconsistente: no coincide pero su error relativo frente a la referencia más "
                         "cercana es <= 10 %; no_respaldada: resto. Se informan aparte las no "
                         "respaldadas que igualan una observación de la API no entregada, una cifra de "
                         "los fragmentos web o una cifra del glosario. Los estadísticos se recalculan sobre "
                         "los valores que la plataforma mostró en sus gráficos (que son los que recibió "
                         "el modelo); 'frente_a_la_api' repite la clasificación usando como referencia "
                         "la serie descargada de la API para el código declarado."),
            "regex": "cifras.RE_NUMERO (ver docstring de evaluation/cifras.py)",
        },
        "2b_notas_planificador_y_periodo": notas_res,
        "3_linea_base_sin_plataforma": {
            "por_sistema": base_res,
            "referencia_literatura": ("Radhakrishnan et al. (2024): 5–17 % de exactitud sin "
                                      "fundamentación y 98,6–98,9 % con RAG — solo referencia "
                                      "orientativa, no es resultado de este experimento."),
        },
        "4_atribucion_fuente": atrib,
        "5_trazas": tr_res,
        "6_negativas_fuera_de_dominio": negativas,
        "6_aclaraciones_ambiguas": aclaraciones,
        "6b_falsas_aclaraciones_y_negativas_en_items_a_responder": falsas,
        "gasto": tracker.summary(),
        "gasto_libro_total_usd": leer_libro().get("total_usd"),
        "correccion_instrumento": CORRECCION_INSTRUMENTO,
        "puntual_tasas_desde_vistas_de_variacion": PUNTUAL_TASAS,
    }
    modos = sorted({json.loads((common.results_dir() / a).read_text(encoding="utf-8"))["resultados"].get(
        "modo_ejecucion") or f"POST {PLATAFORMA_URL}/query" for a in archivos_crudos})
    resumen["modo_ejecucion"] = modos
    resumen.update(golden_info())
    prov = common.provenance(extra={"fase": "oe4_analisis", "respuestas_crudas": archivos_crudos,
                                    **golden_info(), "modo_ejecucion": modos,
                                    "presupuesto_tarea_usd": PRESUPUESTO_USD, "libro_gasto": LIBRO_GASTO.name,
                                    "correccion_instrumento": CORRECCION_INSTRUMENTO})
    rutas = common.save_results(f"oe4_resumen{SUFIJO}", resumen, prov=prov, rows=filas_resp)
    common.save_results(f"oe4_cifras_graficos{SUFIJO}", {"filas": len(filas_graf) + len(filas_desc)}, prov=prov,
                        rows=filas_graf + [{**f, "origen": "descripcion"} for f in filas_desc])
    common.save_results(f"oe4_cifras_llm{SUFIJO}", {"filas": len(filas_llm)}, prov=prov, rows=filas_llm + filas_notas)
    common.save_results(f"oe4_linea_base{SUFIJO}", {"filas": len(filas_base)}, prov=prov, rows=filas_base)
    common.save_results(f"oe4_trazas{SUFIJO}", trazas, prov=prov)
    print(f"[OE4] figura → {figura(resumen, base_res, rutas['json'].stem)}")
    print(json.dumps({k: resumen[k] for k in ("consultas",)}, ensure_ascii=False, indent=1, default=str))
    print(f"[OE4] resumen → {rutas['json']}")
    return resumen


def figura(resumen: dict, base_res: dict, stem: str = "") -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    tot = resumen["1_cifras_graficos_y_descripciones"]["total"]
    filas = [("Plataforma: cifras en gráficos\ny descripciones", 100 - (tot["tasa_incorrectas_pct"] or 0),
              tot["n_cifras"], "#2a6fb0")]
    for s, v in base_res.items():
        etiqueta = s.replace("gpt-4o-mini sin plataforma", "gpt-4o-mini sin plataforma\n").replace(
            "MacroAnalytics (plataforma)", "Plataforma: cifra objetivo\n(instancias canónicas)")
        color = "#2a6fb0" if "MacroAnalytics" in s else "#9a9a9a"
        filas.append((etiqueta, v["exactitud_pct"] or 0, v["n"], color))
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    ys = list(range(len(filas)))[::-1]
    for y, (lab, val, n, col) in zip(ys, filas):
        ax.barh(y, val, color=col, height=0.55)
        ax.text(min(val + 1.5, 92), y, f"{val:.1f} % (n={n})", va="center", fontsize=8, color="#222")
    ax.set_yticks(ys)
    ax.set_yticklabels([f[0] for f in filas], fontsize=8)
    ax.set_xlim(0, 105)
    ax.set_xlabel("Cifras correctas frente a la API de BCRPData (%)", fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#e6e6e6", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_title(f"OE4 — Exactitud de cifras: plataforma vs. línea base (split {resumen['split']}"
                 f"{', ' + Path(resumen['golden_set_ruta']).name if resumen.get('golden_set_ruta') else ''})",
                 fontsize=9, loc="left")
    fig.text(0.01, 0.01, "Referencia orientativa (no medida aquí): Radhakrishnan et al. 2024, 5–17 % "
             "sin fundamentación; 98,6–98,9 % con RAG.", fontsize=6.5, color="#555")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    d = common.eval_path(common.load_config()["rutas"]["figuras"])
    d.mkdir(parents=True, exist_ok=True)
    p = d / (f"oe4_exactitud_cifras_plataforma_vs_linea_base{SUFIJO}_{stem.rsplit('_', 2)[-2]}_{stem.rsplit('_', 1)[-1]}.png"
             if stem else "oe4_exactitud_cifras_plataforma_vs_linea_base.png")
    fig.savefig(p)
    plt.close(fig)
    return p


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fase", choices=["ejecutar", "analizar", "todo"])
    ap.add_argument("--split", default="test")
    ap.add_argument("--crudas", type=Path, default=None)
    ap.add_argument("--solo", default=None, help="ids separados por coma (prueba de humo)")
    ap.add_argument("--golden", type=Path, default=None, help="ruta del golden set (p. ej. data/golden_set_v2.jsonl)")
    ap.add_argument("--modo", choices=["http", "proceso"], default="http")
    ap.add_argument("--presupuesto", type=float, default=None, help="tope USD de esta tarea")
    ap.add_argument("--libro", default=None, help="nombre del libro de gasto en .cache/")
    ap.add_argument("--sufijo", default="", help="sufijo para los nombres de resultados y figura")
    ap.add_argument("--instrumento", type=int, choices=[1, 2], default=1,
                    help="1 = instrumento de la tesis; 2 = el de la fase 2 (excluye vistas relacionales)")
    ap.add_argument("--puntual-tasas", action="store_true",
                    help="cifra puntual de series que ya son tasas también desde vistas de variación")
    a = ap.parse_args()
    global GOLDEN_RUTA, MODO, PRESUPUESTO_USD, LIBRO_GASTO, SUFIJO, INSTRUMENTO, PUNTUAL_TASAS
    if a.golden:
        g = a.golden if a.golden.is_absolute() else common.eval_path(str(a.golden))
        GOLDEN_RUTA = g if g.is_file() else a.golden.resolve()
    MODO = a.modo
    if a.presupuesto is not None:
        PRESUPUESTO_USD = a.presupuesto
    if a.libro:
        LIBRO_GASTO = common.eval_path(".cache", a.libro)
    SUFIJO = a.sufijo
    INSTRUMENTO = a.instrumento
    PUNTUAL_TASAS = a.puntual_tasas
    ruta = None
    if a.fase in ("ejecutar", "todo"):
        ruta = ejecutar(a.split, a.solo.split(",") if a.solo else None)
    if a.fase in ("analizar", "todo"):
        analizar(a.crudas or ruta)


if __name__ == "__main__":
    main()
