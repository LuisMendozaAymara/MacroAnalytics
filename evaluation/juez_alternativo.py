"""OE3 — Segundo juez de otro proveedor sobre las respuestas YA guardadas de la medición final.

Objetivo: mitigar el sesgo de autopreferencia declarado en el artículo (el juez gpt-4o es del
mismo proveedor que el generador gpt-4o-mini) sin evaluación humana. NO se generan respuestas
nuevas: se toman tal cual de ``results/oe3_explicacion_v2_test_*.json`` y un juez de otro
proveedor las vuelve a calificar con:

- el MISMO prompt de sistema (``prompt_juez`` guardado en el resultado; se verifica su sha256),
- el MISMO mensaje de usuario (``run_oe3.mensaje_juez``: pregunta, perfil, material de
  referencia y respuesta, sin etiqueta de condición),
- la MISMA validación del JSON (``run_oe3.validar_juicio``; 1 reintento; si falla, la instancia
  queda "no evaluada" y no se imputa puntaje),
- el mismo orden aleatorio con la semilla de config.yaml, una respuesta por llamada.

Salidas (en ``results/``):
1. Acuerdo entre jueces por criterio: kappa ponderado cuadrático, Spearman, acuerdo exacto,
   acuerdo a ±1 punto y diferencia media (juez 2 − juez 1).
2. Réplica de la comparación A (con RAG) vs B (sin RAG) con el juez 2: medias, IC 95 %
   bootstrap, Wilcoxon y corrección de Holm entre los 4 criterios (igual que en run_oe3).
3. Correlación longitud–puntaje medio con el juez 2 (sesgo de verbosidad).

Uso (desde la raíz del repo):

    # 1) Ver cuántas llamadas haría y un costo aproximado, sin llamar a ninguna API
    env\\Scripts\\python.exe evaluation/juez_alternativo.py --simular

    # 2) Gemini, plan gratuito (por defecto: gemini-3.6-flash; GEMINI_API_KEY en backend/.env).
    #    --pausa espacia las llamadas para no chocar con el límite por minuto del plan gratuito.
    env\\Scripts\\python.exe evaluation/juez_alternativo.py --pausa 6

    # 3) Claude (ANTHROPIC_API_KEY en el entorno o en backend/.env, o un perfil de `ant auth login`)
    env\\Scripts\\python.exe evaluation/juez_alternativo.py --proveedor anthropic

    # 4) Otra API compatible con la de OpenAI
    env\\Scripts\\python.exe evaluation/juez_alternativo.py --proveedor compatible \\
        --base-url <url> --modelo <id> --env-clave <VARIABLE> \\
        --precio-entrada <USD/1M> --precio-salida <USD/1M>

Plan gratuito de Gemini: Google indica que el contenido enviado puede usarse para mejorar sus
productos. Aquí solo se envían preguntas del conjunto de prueba, respuestas generadas y
documentos públicos del BCRP (sin datos personales).

Por defecto se juzgan A y B (60 llamadas). ``--incluir-b2`` añade la condición de sensibilidad
B2 y ``--incluir-informes`` los 10 informes del economista. Las llamadas se guardan en
``.cache/oe3_juez_alternativo.sqlite``: repetir la corrida no vuelve a gastar.

Decisiones:
- Claude: sin ``temperature`` (los modelos actuales la rechazan con 400); pensamiento adaptativo
  (por defecto en el modelo) con ``effort`` explícito; salida JSON forzada con
  ``output_config.format`` (json_schema) además de la validación propia.
- Sin respaldo automático a otro modelo ante una negativa (``fallbacks``): mezclaría jueces
  distintos en la misma medición. Una negativa se registra como "no evaluada".
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Optional, Protocol

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from common import DiskCache, eval_path, file_sha256, load_config  # noqa: E402
from metrics import mean_ignoring_none, spearman, weighted_kappa_quadratic  # noqa: E402
from run_detalle import holm  # noqa: E402
from run_oe3 import (  # noqa: E402
    COND_A,
    COND_B,
    COND_B2,
    COND_INF,
    CRITERIOS,
    _comparar_un_criterio,
    mensaje_juez,
    validar_juicio,
)

RESULTADO_DEFECTO = "results/oe3_explicacion_v2_test_20261014-071728_59afd5f.json"
GOLDEN_DEFECTO = "data/golden_set_v2.jsonl"
MODELO_ANTHROPIC_DEFECTO = "claude-opus-5-5"
# 3.8 y 3.7 Flash no respondían en el plan gratuito (tiempo de espera agotado, 2026-11-24);
# 3.6 Flash es estable y respondía en ~3 s.
MODELO_GEMINI_DEFECTO = "gemini-3.6-flash"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

# Tarifas publicadas de Gemini (USD por 1M, nivel estándar pagado; consultadas el 2026-11-24).
# Se usan las MÁS ALTAS anunciadas (Carbon sube el 2026-12-01; 3.8 Flash el 2027-01-01) para que
# el tope de gasto sea conservador. En el plan gratuito de 3.8 Flash el costo real es 0.
PRECIOS_GEMINI = {
    "gemini-3.8-flash": (1.50, 7.50),
    "gemini-3.6-flash": (1.50, 7.50),  # tarifa no consultada: se asume la de 3.8 Flash como cota superior
    "gemini-4-carbon": (4.00, 20.00),
}

# USD por millón de tokens (tarifas publicadas de Anthropic; solo para estimar y cortar gasto).
PRECIOS_ANTHROPIC = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

_CRITERIO_SCHEMA = {
    "type": "object",
    "properties": {
        "razonamiento": {"type": "string"},
        "puntaje": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
    },
    "required": ["razonamiento", "puntaje"],
    "additionalProperties": False,
}
ESQUEMA_JUICIO = {
    "type": "object",
    "properties": {
        **{c: _CRITERIO_SCHEMA for c in CRITERIOS},
        "cifras_no_respaldadas": {"type": "array", "items": {"type": "string"}},
    },
    "required": [*CRITERIOS, "cifras_no_respaldadas"],
    "additionalProperties": False,
}


class PresupuestoAgotado(RuntimeError):
    pass


class CuotaAgotada(RuntimeError):
    """429 que persiste tras los reintentos del SDK (p. ej. cuota diaria del plan gratuito).

    Lo ya juzgado queda en la caché: volver a correr el mismo comando continúa donde quedó."""


# ---------------------------------------------------------------------------
# Proveedores
# ---------------------------------------------------------------------------

class Respuesta(dict):
    """{"texto", "modelo", "fin", "tokens_entrada", "tokens_salida", "costo_usd"}"""


class Juez(Protocol):
    proveedor: str
    modelo: str

    def llamar(self, system: str, usuario: str) -> Respuesta: ...

    def parametros(self) -> dict: ...


class JuezAnthropic:
    proveedor = "anthropic"

    def __init__(self, modelo: str, esfuerzo: str, precios: Optional[tuple[float, float]]):
        import anthropic

        self._cliente = anthropic.Anthropic()
        self.modelo = modelo
        self.esfuerzo = esfuerzo
        self.precios = precios or PRECIOS_ANTHROPIC.get(modelo)
        if self.precios is None:
            raise SystemExit(f"Sin tarifa conocida para {modelo}: pase --precio-entrada y --precio-salida.")

    def parametros(self) -> dict:
        return {"proveedor": self.proveedor, "modelo": self.modelo, "effort": self.esfuerzo,
                "thinking": "adaptativo (por defecto del modelo)", "salida": "output_config.format json_schema",
                "max_tokens": 16000}

    def llamar(self, system: str, usuario: str) -> Respuesta:
        import anthropic

        try:
            r = self._cliente.messages.create(
                model=self.modelo,
                max_tokens=16000,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": usuario}],
                output_config={"effort": self.esfuerzo,
                               "format": {"type": "json_schema", "schema": ESQUEMA_JUICIO}},
            )
        except anthropic.RateLimitError as exc:
            raise CuotaAgotada(str(exc)[:400]) from exc
        u = r.usage
        creados = getattr(u, "cache_creation_input_tokens", 0) or 0
        leidos = getattr(u, "cache_read_input_tokens", 0) or 0
        entrada_equiv = u.input_tokens + 1.25 * creados + 0.10 * leidos
        pe, ps = self.precios
        texto = "".join(b.text for b in r.content if b.type == "text")
        return Respuesta(texto=texto, modelo=r.model, fin=r.stop_reason,
                         tokens_entrada=u.input_tokens + creados + leidos, tokens_salida=u.output_tokens,
                         costo_usd=(entrada_equiv * pe + u.output_tokens * ps) / 1e6,
                         request_id=getattr(r, "_request_id", None))


class JuezCompatible:
    """Proveedor con API compatible con la de chat de OpenAI (Gemini u otro).

    - Sin ``seed`` (la capa compatible de Gemini no lo documenta); temperatura 0.
    - ``max_tokens`` holgado: en los modelos con razonamiento el pensamiento se cobra como salida.
    - El SDK reintenta los 429 por minuto respetando ``retry-after``; si el 429 persiste (cuota
      diaria del plan gratuito: 20 solicitudes por día y modelo en Gemini) se lanza ``CuotaAgotada``.
    """

    def __init__(self, modelo: str, base_url: str, env_clave: str, precios: tuple[float, float],
                 proveedor: str = "compatible", esfuerzo: Optional[str] = None, formato: str = "json_schema"):
        from openai import OpenAI

        clave = os.getenv(env_clave)
        if not clave:
            raise SystemExit(f"Falta la variable de entorno {env_clave} (puede ir en backend/.env).")
        if "openai.com" in base_url:
            raise SystemExit("El segundo juez debe ser de OTRO proveedor: base_url no puede ser OpenAI.")
        # timeout por intento: un modelo saturado puede no responder nunca
        self._cliente = OpenAI(api_key=clave, base_url=base_url, max_retries=3, timeout=180)
        self.modelo, self.base_url, self.precios = modelo, base_url, precios
        self.proveedor, self.esfuerzo, self.formato = proveedor, esfuerzo, formato

    def parametros(self) -> dict:
        return {"proveedor": self.proveedor, "base_url": self.base_url, "modelo": self.modelo,
                "temperature": 0, "reasoning_effort": self.esfuerzo, "response_format": self.formato,
                "max_tokens": 16000}

    def _formato(self) -> dict:
        if self.formato == "json_object":
            return {"type": "json_object"}
        return {"type": "json_schema", "json_schema": {"name": "juicio", "schema": ESQUEMA_JUICIO, "strict": True}}

    def llamar(self, system: str, usuario: str) -> Respuesta:
        import openai

        extra = {"reasoning_effort": self.esfuerzo} if self.esfuerzo else {}
        try:
            r = self._cliente.chat.completions.create(
                model=self.modelo, temperature=0, max_tokens=16000, response_format=self._formato(),
                messages=[{"role": "system", "content": system}, {"role": "user", "content": usuario}],
                **extra,
            )
        except openai.RateLimitError as exc:
            raise CuotaAgotada(str(exc)[:400]) from exc
        u = r.usage
        pe, ps = self.precios
        te, ts = (u.prompt_tokens, u.completion_tokens) if u else (0, 0)
        return Respuesta(texto=r.choices[0].message.content or "", modelo=r.model,
                         fin=r.choices[0].finish_reason, tokens_entrada=te, tokens_salida=ts,
                         costo_usd=(te * pe + ts * ps) / 1e6, request_id=getattr(r, "id", None))


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------

def cargar_entrada(ruta_resultado: Path, ruta_golden: Path) -> dict:
    payload = json.loads(ruta_resultado.read_text(encoding="utf-8"))
    res, prov = payload["resultados"], payload["procedencia"]
    system = res["prompt_juez"]
    sha_sys = hashlib.sha256(system.encode()).hexdigest()
    shas_guardados = {j.get("sha_prompt_juez") for j in res["juicios"]} - {None}
    if shas_guardados and shas_guardados != {sha_sys}:
        raise SystemExit("El prompt_juez guardado no coincide con el sha de los juicios originales.")
    sha_golden = file_sha256(ruta_golden)
    if prov.get("golden_set_sha256") and prov["golden_set_sha256"] != sha_golden:
        raise SystemExit(f"El golden set {ruta_golden} no es el que usó la corrida original (sha256 distinto).")
    items = {}
    with ruta_golden.open(encoding="utf-8") as f:
        for linea in f:
            if linea.strip():
                it = json.loads(linea)
                items[it["id"]] = it
    gens = {(g["id"], g["condicion"]): g for g in res["generaciones"]}
    juez1 = {(p["id"], p["condicion"]): {c: p[c] for c in CRITERIOS} for p in res["puntajes"]}
    return {"system": system, "sha_system": sha_sys, "items": items, "gens": gens, "juez1": juez1,
            "ids_test": res["instancias"]["conceptuales_test"],
            "ids_informes": res["instancias"]["informes_test_muestra"],
            "procedencia_original": {k: prov.get(k) for k in ("fecha_utc", "git", "modelos", "golden_set_sha256")}}


def tareas(entrada: dict, conds: list[str], seed: int) -> list[tuple[str, str]]:
    claves = [k for k in entrada["gens"] if k[1] in conds and k in entrada["juez1"]
              and (entrada["gens"][k].get("respuesta") or "").strip()]
    orden = sorted(claves)
    random.Random(seed).shuffle(orden)
    return orden


# ---------------------------------------------------------------------------
# Juicio
# ---------------------------------------------------------------------------

def juzgar(juez: Juez, item: dict, rec: dict, system: str, cache: DiskCache,
           gasto: dict, presupuesto: float, pausa_s: float = 0.0) -> dict:
    usuario = mensaje_juez(item, rec)
    clave = DiskCache.make_key("oe3_juez_alt", juez.parametros(), system, usuario)
    hit = cache.get(clave)
    if hit is not None:
        return {**hit, "desde_cache": True}
    intentos, juicio = [], None
    for intento in (1, 2):
        if gasto["usd"] >= presupuesto:
            raise PresupuestoAgotado(f"gasto {gasto['usd']:.4f} USD ≥ tope {presupuesto:.2f} USD")
        if pausa_s and gasto["llamadas"]:
            time.sleep(pausa_s)  # respeta los límites por minuto del plan gratuito
        r = juez.llamar(system, usuario)
        gasto["usd"] += r["costo_usd"]
        gasto["llamadas"] += 1
        if r["fin"] == "refusal":
            err = "negativa del modelo (stop_reason=refusal)"
            obj = None
        elif r["fin"] in ("max_tokens", "length"):
            err, obj = f"salida truncada ({r['fin']})", None
        else:
            try:
                obj = json.loads(r["texto"])
                err = validar_juicio(obj)
            except json.JSONDecodeError as exc:
                obj, err = None, f"JSON inválido: {exc}"
        intentos.append({"intento": intento, "salida_cruda": r["texto"], "error_validacion": err,
                         "modelo_devuelto": r["modelo"], "fin": r["fin"], "costo_usd": r["costo_usd"],
                         "request_id": r.get("request_id")})
        if err is None:
            juicio = obj
            break
        if r["fin"] == "refusal":
            break
    out = {"id": item["id"], "condicion": rec["condicion"], "juicio": juicio,
           "evaluado": juicio is not None, "intentos": intentos}
    cache.set(clave, out)
    return {**out, "desde_cache": False}


# ---------------------------------------------------------------------------
# Análisis
# ---------------------------------------------------------------------------

def acuerdo(j1: dict, j2: dict, claves: list) -> dict:
    out = {}
    comunes = [k for k in claves if k in j1 and k in j2]
    for c in CRITERIOS:
        a = [j1[k][c] for k in comunes]
        b = [j2[k][c] for k in comunes]
        n = len(a)
        kappa = weighted_kappa_quadratic(a, b) if n else None
        out[c] = {
            "n": n,
            # indefinido (NaN) si un juez da el mismo puntaje a todo: se reporta como None
            "kappa_ponderado_cuadratico": None if kappa is None or math.isnan(kappa) else kappa,
            "spearman": spearman(a, b),
            "acuerdo_exacto": (sum(x == y for x, y in zip(a, b)) / n) if n else None,
            "acuerdo_mas_menos_1": (sum(abs(x - y) <= 1 for x, y in zip(a, b)) / n) if n else None,
            "media_juez1": mean_ignoring_none(a), "media_juez2": mean_ignoring_none(b),
            "diferencia_media_juez2_menos_juez1": mean_ignoring_none(y - x for x, y in zip(a, b)),
        }
    return out


def replicar_comparacion(scores: dict, ids: list[str], cond_b: str, reps: int, seed: int) -> dict:
    comp = {c: _comparar_un_criterio(scores, ids, COND_A, cond_b, c, reps, seed) for c in CRITERIOS}
    ajust = holm({c: comp[c]["wilcoxon"]["p_valor"] for c in CRITERIOS})
    for c in CRITERIOS:
        comp[c]["p_holm"] = ajust[c]
    prom = {k: {"promedio_4": sum(v.values()) / 4} for k, v in scores.items()}
    comp["promedio_4_criterios"] = _comparar_un_criterio(prom, ids, COND_A, cond_b, "promedio_4", reps, seed)
    return comp


def analizar(entrada: dict, juicios: dict, conds: list[str], reps: int, seed: int) -> dict:
    j2 = {k: {c: j["juicio"][c]["puntaje"] for c in CRITERIOS} for k, j in juicios.items() if j["evaluado"]}
    j1 = entrada["juez1"]
    claves = sorted(juicios)
    res = {"acuerdo_global": acuerdo(j1, j2, claves),
           "acuerdo_por_condicion": {c: acuerdo(j1, j2, [k for k in claves if k[1] == c]) for c in conds},
           "replica_juez2": {}, "original_juez1": {}}
    for b in (x for x in (COND_B, COND_B2) if x in conds):
        res["replica_juez2"][f"{COND_A}_vs_{b}"] = replicar_comparacion(j2, entrada["ids_test"], b, reps, seed)
        res["original_juez1"][f"{COND_A}_vs_{b}"] = replicar_comparacion(j1, entrada["ids_test"], b, reps, seed)
    con_ambos = [k for k in j2 if k[1] != COND_INF]
    lon = [len(entrada["gens"][k]["respuesta"].split()) for k in con_ambos]
    res["spearman_longitud_vs_puntaje_medio_juez2"] = spearman(lon, [sum(j2[k].values()) / 4 for k in con_ambos])
    res["spearman_longitud_vs_puntaje_medio_juez1_mismas_respuestas"] = spearman(
        lon, [sum(j1[k].values()) / 4 for k in con_ambos])
    res["puntajes_juez2"] = [{"id": k[0], "condicion": k[1], **v} for k, v in sorted(j2.items())]
    return res


# ---------------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------------

def _f(x, d=2):
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def markdown(res: dict, meta: dict) -> str:
    L = [f"# OE3 — Segundo juez ({meta['juez']['modelo']}, {meta['juez']['proveedor']})", "",
         f"- Respuestas: `{meta['resultado_original']}` (sin regenerar).",
         f"- Juez 1: {meta['juez1']}; juez 2: {meta['juez']['modelo']}. Mismo prompt (sha256 `{meta['sha_system'][:12]}`), "
         "mismo mensaje y misma validación.",
         f"- Juzgadas: {meta['juzgadas']}; no evaluadas: {meta['no_evaluadas']}; gasto: {_f(meta['gasto_usd'], 4)} USD.",
         *([f"- **RESULTADO PARCIAL: faltan {meta['pendientes']} respuestas por juzgar. No citar estas cifras.**"]
           if meta.get("pendientes") else []), "",
         "## Acuerdo entre jueces (todas las respuestas juzgadas por ambos)", "",
         "| Criterio | n | Kappa pond. | Spearman ρ | Acuerdo exacto | Acuerdo ±1 | Media J1 | Media J2 | J2 − J1 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for c, a in res["acuerdo_global"].items():
        L.append(f"| {c} | {a['n']} | {_f(a['kappa_ponderado_cuadratico'])} | {_f(a['spearman']['rho'])} | "
                 f"{_f(a['acuerdo_exacto'] and 100 * a['acuerdo_exacto'], 1)} % | "
                 f"{_f(a['acuerdo_mas_menos_1'] and 100 * a['acuerdo_mas_menos_1'], 1)} % | "
                 f"{_f(a['media_juez1'])} | {_f(a['media_juez2'])} | {_f(a['diferencia_media_juez2_menos_juez1'])} |")
    for nombre, comp in res["replica_juez2"].items():
        orig = res["original_juez1"][nombre]
        L += ["", f"## Con RAG frente a sin RAG ({nombre}, conjunto de prueba)", "",
              "| Criterio | J1: A / B | J1: p Holm | J2: A / B | J2: diferencia [IC 95 %] | J2: p Wilcoxon | J2: p Holm |",
              "|---|---|---|---|---|---|---|"]
        for c in CRITERIOS:
            o, r = orig[c], comp[c]
            ic = r["ic95_bootstrap_diferencia"] or [None, None]
            L.append(f"| {c} | {_f(o['media_A'])} / {_f(o['media_B'])} | {_f(o['p_holm'], 3)} | "
                     f"{_f(r['media_A'])} / {_f(r['media_B'])} | {_f(r['diferencia_media'])} "
                     f"[{_f(ic[0])}; {_f(ic[1])}] | {_f(r['wilcoxon']['p_valor'], 3)} | {_f(r['p_holm'], 3)} |")
        p4 = comp["promedio_4_criterios"]
        L.append(f"| promedio de los 4 | — | — | {_f(p4['media_A'])} / {_f(p4['media_B'])} | "
                 f"{_f(p4['diferencia_media'])} | {_f(p4['wilcoxon']['p_valor'], 3)} | — |")
    s2 = res["spearman_longitud_vs_puntaje_medio_juez2"]
    s1 = res["spearman_longitud_vs_puntaje_medio_juez1_mismas_respuestas"]
    L += ["", "## Longitud de la respuesta frente al puntaje medio", "",
          f"- Juez 1: ρ = {_f(s1['rho'])} (p = {_f(s1['p_valor'], 4)}); juez 2: ρ = {_f(s2['rho'])} "
          f"(p = {_f(s2['p_valor'], 4)}).",
          "", "## Sesgo residual que este análisis NO elimina", "",
          "- La fidelidad se sigue juzgando contra el contexto recuperado por el propio RAG (mismo material de "
          "referencia para ambos jueces).",
          "- Sin evaluación humana: el acuerdo entre dos jueces automáticos no equivale a validez frente a personas."]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--resultado", default=RESULTADO_DEFECTO, help="resultado de run_oe3 (relativo a evaluation/)")
    ap.add_argument("--golden", default=GOLDEN_DEFECTO)
    ap.add_argument("--proveedor", choices=["gemini", "anthropic", "compatible"], default="gemini")
    ap.add_argument("--modelo", help=f"id del modelo (gemini: {MODELO_GEMINI_DEFECTO}; "
                                     f"anthropic: {MODELO_ANTHROPIC_DEFECTO})")
    ap.add_argument("--esfuerzo", default="high", choices=["low", "medium", "high", "xhigh", "max"],
                    help="anthropic: output_config.effort; gemini/compatible: reasoning_effort")
    ap.add_argument("--formato", default="json_schema", choices=["json_schema", "json_object"],
                    help="gemini/compatible: formato de salida pedido")
    ap.add_argument("--pausa", type=float, default=0.0, help="segundos entre llamadas (plan gratuito: p. ej. 6)")
    ap.add_argument("--base-url", help="solo compatible")
    ap.add_argument("--env-clave", default="GEMINI_API_KEY", help="gemini/compatible: variable con la clave")
    ap.add_argument("--precio-entrada", type=float, help="USD por 1M de tokens de entrada")
    ap.add_argument("--precio-salida", type=float, help="USD por 1M de tokens de salida")
    ap.add_argument("--incluir-b2", action="store_true")
    ap.add_argument("--incluir-informes", action="store_true")
    ap.add_argument("--limite", type=int, help="juzgar solo las primeras N tareas (prueba de humo)")
    ap.add_argument("--presupuesto", type=float, default=6.0, help="tope de gasto en USD (aborta al superarlo)")
    ap.add_argument("--simular", action="store_true", help="no llama a la API: muestra tareas y costo estimado")
    ap.add_argument("--nombre", default="oe3_juez_alternativo")
    return ap.parse_args(argv)


def crear_juez(a: argparse.Namespace) -> Juez:
    precios = (a.precio_entrada, a.precio_salida) if a.precio_entrada is not None and a.precio_salida is not None else None
    if a.proveedor == "anthropic":
        return JuezAnthropic(a.modelo or MODELO_ANTHROPIC_DEFECTO, a.esfuerzo, precios)
    if a.proveedor == "gemini":
        modelo = a.modelo or MODELO_GEMINI_DEFECTO
        precios = precios or PRECIOS_GEMINI.get(modelo)
        if precios is None:
            raise SystemExit(f"Sin tarifa conocida para {modelo}: pase --precio-entrada y --precio-salida.")
        return JuezCompatible(modelo, GEMINI_BASE_URL, a.env_clave, precios, proveedor="gemini",
                              esfuerzo=a.esfuerzo, formato=a.formato)
    if not (a.base_url and a.modelo and precios):
        raise SystemExit("--proveedor compatible requiere --base-url, --modelo, --precio-entrada y --precio-salida.")
    return JuezCompatible(a.modelo, a.base_url, a.env_clave, precios, esfuerzo=a.esfuerzo, formato=a.formato)


def _modelo_y_precios(a: argparse.Namespace) -> tuple[str, tuple[float, float]]:
    if a.precio_entrada is not None and a.precio_salida is not None:
        manual = (a.precio_entrada, a.precio_salida)
    else:
        manual = None
    if a.proveedor == "anthropic":
        m = a.modelo or MODELO_ANTHROPIC_DEFECTO
        return m, manual or PRECIOS_ANTHROPIC.get(m, (0.0, 0.0))
    m = a.modelo or (MODELO_GEMINI_DEFECTO if a.proveedor == "gemini" else "?")
    return m, manual or PRECIOS_GEMINI.get(m, (0.0, 0.0))


def main(argv=None, juez: Optional[Juez] = None, cache: Optional[DiskCache] = None) -> int:
    a = _args(argv)
    cfg = load_config()
    seed, reps = cfg["semilla"], int(cfg["oe3"]["bootstrap_reps"])
    ruta_res, ruta_golden = eval_path(*a.resultado.split("/")), eval_path(*a.golden.split("/"))
    entrada = cargar_entrada(ruta_res, ruta_golden)
    conds = [COND_A, COND_B] + ([COND_B2] if a.incluir_b2 else []) + ([COND_INF] if a.incluir_informes else [])
    orden = tareas(entrada, conds, seed)
    if a.limite:
        orden = orden[: a.limite]

    if a.simular:
        chars = sum(len(entrada["system"]) + len(mensaje_juez(entrada["items"][i], entrada["gens"][(i, c)]))
                    for i, c in orden)
        modelo, (pe, ps) = _modelo_y_precios(a)
        tok_in, tok_out = chars / 3.5, 2500 * len(orden)  # salida: JSON + pensamiento (estimación holgada)
        print(json.dumps({"tareas": len(orden), "por_condicion": {c: sum(k[1] == c for k in orden) for c in conds},
                          "tokens_entrada_aprox": int(tok_in), "tokens_salida_aprox": tok_out,
                          "costo_aprox_usd_sin_cache": round((tok_in * pe + tok_out * ps) / 1e6, 2),
                          "modelo": modelo}, ensure_ascii=False, indent=2))
        return 0

    if juez is None:
        common.load_backend_env()  # permite poner ANTHROPIC_API_KEY en backend/.env (ignorado por git)
        juez = crear_juez(a)
    if cache is None:  # DiskCache vacía es falsa (define __len__): no usar `or`
        cache = DiskCache("oe3_juez_alternativo")
    gasto = {"usd": 0.0, "llamadas": 0}
    juicios, error, t0 = {}, None, time.time()
    try:
        for pos, (iid, cond) in enumerate(orden, start=1):
            j = juzgar(juez, entrada["items"][iid], entrada["gens"][(iid, cond)], entrada["system"],
                       cache, gasto, a.presupuesto, a.pausa)
            j["orden_evaluacion"] = pos
            juicios[(iid, cond)] = j
            print(f"  juez2 {pos}/{len(orden)} {iid} {cond}  gasto={gasto['usd']:.4f} USD", flush=True)
    except (PresupuestoAgotado, CuotaAgotada) as exc:
        error = f"{type(exc).__name__}: {exc}"
        print(error, flush=True)
        print(f"Juzgadas {len(juicios)} de {len(orden)}. Lo juzgado quedó en la caché: vuelva a correr "
              "el mismo comando (p. ej. mañana) para continuar sin repetir llamadas.", flush=True)

    analisis = analizar(entrada, juicios, conds, reps, seed) if juicios else {}
    meta = {"juez": juez.parametros(), "juez1": cfg["modelos"]["juez"], "resultado_original": a.resultado,
            "sha_system": entrada["sha_system"], "juzgadas": len(juicios), "pendientes": len(orden) - len(juicios),
            "no_evaluadas": sum(not j["evaluado"] for j in juicios.values()), "gasto_usd": gasto["usd"]}
    datos = {"meta": meta, "condiciones": conds, "analisis": analisis, "error": error,
             "juicios": [{"clave": list(k), **v} for k, v in juicios.items()]}
    prov = common.provenance(corpus={"nota": "no aplica: se re-juzgan respuestas guardadas"}, extra={
        "script": "juez_alternativo.py", "juez_2": juez.parametros(),
        "resultado_original_sha256": file_sha256(ruta_res), "golden_set_ruta": a.golden,
        "golden_set_sha256": file_sha256(ruta_golden), "procedencia_original": entrada["procedencia_original"],
        "juez_alternativo_sha256": file_sha256(Path(__file__).resolve()),
        "llamadas_api": gasto["llamadas"], "gasto_usd": gasto["usd"], "duracion_s": round(time.time() - t0, 1),
    })
    rutas = common.save_results(a.nombre, datos, prov=prov, rows=analisis.get("puntajes_juez2") or None)
    if analisis:
        md = rutas["json"].with_suffix(".md")
        md.write_text(markdown(analisis, meta), encoding="utf-8")
        rutas["md"] = md
    print(json.dumps({"gasto_usd": round(gasto["usd"], 4), "archivos": {k: str(v) for k, v in rutas.items()},
                      "error": error}, ensure_ascii=False, indent=2))
    return 1 if error else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # la consola de Windows (cp1252) no imprime «≥», «ρ», etc.
    raise SystemExit(main())
