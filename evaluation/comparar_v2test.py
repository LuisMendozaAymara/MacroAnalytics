"""Tesis frente a versión actual sobre el MISMO test reservado (golden set v2, 150 consultas).

Lee los resultados guardados de dos corridas (identificadas por el commit corto que llevan en el
nombre del archivo) y compara por consulta, con pruebas pareadas:

- OE1 recuperación (configuración de la plataforma): MRR@12 y R@8 por consulta → diferencia
  media con IC 95 % bootstrap pareado y Wilcoxon (``run_oe1.comparar_pareado``).
- OE1 planificador de extremo a extremo (``oe1_planificador_*.csv``): serie principal relevante,
  alguna serie relevante, periodo exacto, tipo de análisis, comportamiento esperado → McNemar exacto.
- OE2: consulta con 3–6 vistas sin error (``oe2_*_crudo``) → McNemar; latencia p50/p95.
- OE4: cifra puntual correcta (``oe4_linea_base_*.csv``, filas de la plataforma), negativa fuera de
  dominio y aclaración en ambiguas (``oe4_resumen_*``) → McNemar; cifras erróneas (descriptivo).
- Holm entre las métricas binarias y continuas comparadas (una familia).

No ejecuta el sistema ni llama a ninguna API.

Uso (desde la raíz del repositorio):
    env\\Scripts\\python.exe evaluation/comparar_v2test.py --actual <commit_corto>
        [--tesis 59afd5f] [--prefijo-oe2-actual oe2_v2test_actual] [--sufijo-oe4-actual _v2test_actual]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
import metrics as M  # noqa: E402
from run_detalle import holm, mcnemar_exacto  # noqa: E402
from run_oe1 import comparar_pareado  # noqa: E402

PLATAFORMA = "MacroAnalytics (plataforma)"


# ---------------------------------------------------------------------------
# Carga
# ---------------------------------------------------------------------------

def _uno(patron: str) -> Path:
    fs = sorted(common.results_dir().glob(patron))
    if not fs:
        raise SystemExit(f"No hay resultados que coincidan con {patron}")
    return fs[-1]  # el más reciente de ese commit


def _json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))["resultados"]


def _csv(p: Path) -> list[dict]:
    with p.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _bool(v: Any) -> Optional[bool]:
    if v in (None, "", "None", "nan"):
        return None
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "1")


def cargar(commit: str, prefijo_oe2: str, sufijo_oe4: str, commit_oe4: Optional[str] = None) -> dict:
    """``commit_oe4``: commit que lleva en el nombre el análisis OE4 cuando se re-analizaron las
    respuestas de una versión con otro commit del arnés (p. ej. la tesis con el instrumento 2)."""
    commit_oe4 = commit_oe4 or commit
    # «_2*»: tras el prefijo/sufijo viene la marca de tiempo (2026…), de modo que
    # «_v2test_actual» no captura también «_v2test_actual_i1».
    archivos = {
        "oe1_recuperacion": _uno(f"oe1_recuperacion_2*_{commit}.json"),
        "oe1_planificador": _uno(f"oe1_planificador_2*_{commit}.csv"),
        "oe2_crudo": _uno(f"{prefijo_oe2}_crudo_2*_{commit}.json"),
        "oe4_resumen": _uno(f"oe4_resumen{sufijo_oe4}_2*_{commit_oe4}.json"),
        "oe4_linea_base": _uno(f"oe4_linea_base{sufijo_oe4}_2*_{commit_oe4}.csv"),
    }
    rec = _json(archivos["oe1_recuperacion"])
    oe4 = _json(archivos["oe4_resumen"])
    d: dict[str, Any] = {"archivos": {k: v.name for k, v in archivos.items()}}
    d["recuperacion"] = {c["id"]: c["metricas"]["plataforma"] for c in rec["por_consulta"]}
    d["recuperacion_bm25"] = {c["id"]: c["metricas"]["bm25"] for c in rec["por_consulta"]}
    d["planificador"] = {r["id"]: r for r in _csv(archivos["oe1_planificador"]) if r.get("split") == "test"}
    d["oe2"] = {r["id"]: r for r in _json(archivos["oe2_crudo"])["registros"]}
    d["puntual"] = {r["id"]: _bool(r["correcta"]) for r in _csv(archivos["oe4_linea_base"])
                    if r.get("sistema") == PLATAFORMA}
    d["negativas"] = {x["id"]: (x.get("kind") == "out_of_domain"
                                or (x.get("http_status") is not None and 400 <= int(x["http_status"]) < 500))
                      for x in oe4["6_negativas_fuera_de_dominio"]["detalle"]}
    # Regla preregistrada (v3): pregunta al usuario o >= 2 alternativas; los resúmenes
    # anteriores a la regla no traen el campo y equivalen a kind == "clarification".
    d["aclaraciones"] = {x["id"]: x.get("aclaracion_preregistrada", x.get("kind") == "clarification")
                         for x in oe4["6_aclaraciones_ambiguas"]["detalle"]}
    d["cifras"] = oe4["1_cifras_graficos_y_descripciones"]["total"]
    d["oe4_publicado"] = {"negativa_estructural_pct": oe4["6_negativas_fuera_de_dominio"].get("negativa_estructural_pct"),
                          "aclaracion_estructural_pct": oe4["6_aclaraciones_ambiguas"].get("aclaracion_estructural_pct"),
                          "puntual": oe4["3_linea_base_sin_plataforma"]["por_sistema"].get(PLATAFORMA)}
    return d


# ---------------------------------------------------------------------------
# Comparaciones
# ---------------------------------------------------------------------------

def binaria(a: dict, b: dict, nombre: str) -> dict:
    ids = sorted(i for i in a if i in b and a[i] is not None and b[i] is not None)
    va = [bool(a[i]) for i in ids]
    vb = [bool(b[i]) for i in ids]
    empeora = sum(x and not y for x, y in zip(va, vb))
    mejora = sum(y and not x for x, y in zip(va, vb))
    return {"metrica": nombre, "tipo": "binaria", "n": len(ids), "tesis": sum(va), "actual": sum(vb),
            "empeora": empeora, "mejora": mejora,
            "ids_mejora": [i for i, x, y in zip(ids, va, vb) if y and not x],
            "ids_empeora": [i for i, x, y in zip(ids, va, vb) if x and not y],
            "p": mcnemar_exacto(empeora, mejora) if (empeora + mejora) else None, "prueba": "McNemar exacto"}


def continua(a: dict, b: dict, campo: str, nombre: str, semilla: int) -> dict:
    ids = sorted(i for i in a if i in b and a[i].get(campo) is not None and b[i].get(campo) is not None)
    xs = [float(b[i][campo]) for i in ids]  # actual − tesis
    ys = [float(a[i][campo]) for i in ids]
    c = comparar_pareado(xs, ys, semilla)
    return {"metrica": nombre, "tipo": "continua", "n": c["n"], "tesis": c["media_y"], "actual": c["media_x"],
            "diferencia": c["diferencia_media"], "ic95": c["ic95_bootstrap"],
            "p": (c.get("wilcoxon") or {}).get("p_valor"), "prueba": "Wilcoxon pareado"}


def _plan_col(d: dict, col: str) -> dict:
    return {i: _bool(r.get(col)) for i, r in d["planificador"].items()}


def _ok36(d: dict) -> dict:
    return {i: (r.get("estado") == "ok" and 3 <= int(r.get("n_vistas") or 0) <= 6) for i, r in d["oe2"].items()}


def _lat(d: dict) -> dict:
    lat = [float(r["latencia_s"]) for r in d["oe2"].values() if r.get("latencia_s") is not None]
    return {"p50_s": M.p50(lat), "p95_s": M.p95(lat), "n": len(lat)}


def comparar(tesis: dict, actual: dict, semilla: int) -> dict:
    filas = [
        continua(tesis["recuperacion"], actual["recuperacion"], "mrr@12", "OE1 MRR@12 (recuperación, consulta completa)", semilla),
        continua(tesis["recuperacion"], actual["recuperacion"], "r@8", "OE1 R@8 (recuperación, consulta completa)", semilla),
        binaria(_plan_col(tesis, "top1_relevante"), _plan_col(actual, "top1_relevante"), "OE1 serie principal relevante"),
        binaria(_plan_col(tesis, "alguna_relevante"), _plan_col(actual, "alguna_relevante"), "OE1 alguna serie relevante"),
        binaria(_plan_col(tesis, "periodo_exacto"), _plan_col(actual, "periodo_exacto"), "OE1 periodo exacto"),
        binaria(_plan_col(tesis, "analisis_ok"), _plan_col(actual, "analisis_ok"), "OE1 tipo de análisis"),
        binaria(_plan_col(tesis, "comportamiento_ok"), _plan_col(actual, "comportamiento_ok"),
                "Comportamiento esperado (responder/aclarar/negarse)"),
        binaria(_ok36(tesis), _ok36(actual), "OE2 consultas con 3–6 vistas sin error"),
        binaria(tesis["puntual"], actual["puntual"], "OE4 cifra puntual correcta"),
        binaria(tesis["negativas"], actual["negativas"], "OE4 negativa fuera de dominio"),
        binaria(tesis["aclaraciones"], actual["aclaraciones"], "OE4 aclaración en ambiguas"),
    ]
    ajust = holm({f["metrica"]: f["p"] for f in filas})
    for f in filas:
        f["p_holm"] = ajust[f["metrica"]]
    return {"filas": filas,
            "latencia_oe2": {"tesis": _lat(tesis), "actual": _lat(actual)},
            "cifras_oe4": {"tesis": tesis["cifras"], "actual": actual["cifras"]},
            "control_publicado_tesis": tesis["oe4_publicado"]}


# ---------------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------------

def _f(x, d=3):
    if x is None:
        return "—"
    return f"{x:.{d}f}".replace(".", ",")


def markdown(res: dict, meta: dict) -> str:
    L = ["# Test v2 (150 consultas): versión de la tesis frente a la versión actual", "",
         f"- Tesis: commit `{meta['tesis']}`; actual: commit `{meta['actual']}`. Mismo conjunto reservado "
         f"(sha256 `{meta['golden_sha'][:12]}`), una corrida por versión.",
         "- Pruebas pareadas por consulta; Holm entre todas las métricas de la tabla.", "",
         "| Métrica | n | Tesis | Actual | Mejora / empeora o diferencia [IC 95 %] | p | p Holm |",
         "|---|---|---|---|---|---|---|"]
    for f in res["filas"]:
        if f["tipo"] == "binaria":
            cambio = f"+{f['mejora']} / −{f['empeora']}"
            t, a = f"{f['tesis']}/{f['n']}", f"{f['actual']}/{f['n']}"
        else:
            cambio = f"{_f(f['diferencia'])} [{_f(f['ic95'][0])}; {_f(f['ic95'][1])}]"
            t, a = _f(f["tesis"]), _f(f["actual"])
        L.append(f"| {f['metrica']} | {f['n']} | {t} | {a} | {cambio} | {_f(f['p'])} | {_f(f['p_holm'])} |")
    lt, la = res["latencia_oe2"]["tesis"], res["latencia_oe2"]["actual"]
    ct, ca = res["cifras_oe4"]["tesis"], res["cifras_oe4"]["actual"]
    L += ["", "## Descriptivo", "",
          f"- Latencia OE2 p50 / p95: tesis {_f(lt['p50_s'], 1)} / {_f(lt['p95_s'], 1)} s; "
          f"actual {_f(la['p50_s'], 1)} / {_f(la['p95_s'], 1)} s.",
          f"- Cifras numéricamente erróneas (OE4): tesis {ct.get('incorrectas')} de {ct.get('n_cifras')}; "
          f"actual {ca.get('incorrectas')} de {ca.get('n_cifras')}"
          + (f" (instrumento {ca.get('instrumento')}; vistas no verificadas: {ca.get('vistas_excluidas_no_verificadas')})"
             if ca.get("instrumento") else "") + ".",
          "", "## Cautelas", "",
          "- OE1 recuperación mide el componente con la consulta completa; la versión actual recupera además por "
          "concepto dentro del planificador (eso lo reflejan las filas del planificador).",
          "- En la versión actual las preguntas sobre otros países pueden responderse con el Banco Mundial y el FMI: "
          "la negativa fuera de dominio se puntúa con las etiquetas originales del conjunto.",
          "- Los fallos de la tesis en este conjunto se leyeron al redactarla (no se usaron para ajustar): riesgo "
          "leve de contaminación, declarado.",
          "- La verdad de BCRPData se descargó el día de cada corrida."]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tesis", default="59afd5f")
    ap.add_argument("--actual", required=True, help="commit corto de la corrida actual")
    ap.add_argument("--prefijo-oe2-tesis", default="oe2_v2test")
    ap.add_argument("--prefijo-oe2-actual", default="oe2_v2test_actual")
    ap.add_argument("--sufijo-oe4-tesis", default="_v2test")
    ap.add_argument("--sufijo-oe4-actual", default="_v2test_actual")
    ap.add_argument("--commit-oe4-tesis", default=None,
                    help="commit en el nombre del análisis OE4 de la tesis re-analizado (p. ej. con instrumento 2)")
    a = ap.parse_args(argv)
    cfg = common.load_config()
    tesis = cargar(a.tesis, a.prefijo_oe2_tesis, a.sufijo_oe4_tesis, a.commit_oe4_tesis)
    actual = cargar(a.actual, a.prefijo_oe2_actual, a.sufijo_oe4_actual)
    res = comparar(tesis, actual, cfg["semilla"])
    golden = common.eval_path("data", "golden_set_v2.jsonl")
    meta = {"tesis": a.tesis, "actual": a.actual, "golden_sha": common.file_sha256(golden) or "",
            "archivos_tesis": tesis["archivos"], "archivos_actual": actual["archivos"]}
    prov = common.provenance(corpus={"nota": "no aplica: compara resultados guardados"},
                             extra={"script": "comparar_v2test.py", **meta})
    rutas = common.save_results("comparacion_v2test_tesis_vs_actual", {"meta": meta, **res}, prov=prov,
                                rows=[{k: v for k, v in f.items() if not k.startswith("ids_")} for f in res["filas"]])
    md = rutas["json"].with_suffix(".md")
    md.write_text(markdown(res, meta), encoding="utf-8")
    print(md.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
