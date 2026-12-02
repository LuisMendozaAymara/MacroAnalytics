"""Compara la línea base y la versión mejorada sobre el test reservado del golden set v3.

Sigue las reglas preregistradas en ``data/golden_set_v3.manifest.json``:
- Métricas principales (McNemar exacto por consulta y Holm SOLO entre estas cuatro): serie
  principal relevante (OE1), consultas con 3–6 vistas sin error (OE2), cifra puntual correcta y
  aclaración adecuada (OE4; regla (a) pregunta o (b) >= 2 alternativas).
- El resto se reporta como secundario/exploratorio (Holm aparte, entre ellas).
- La variante declarada del instrumento de cifra puntual (``run_oe4.py --puntual-tasas``) se
  reporta como sensibilidad, con el mismo instrumento para ambas versiones.

Uso (desde la raíz del repo):
    python evaluation/comparar_v3test.py --base 1253ca4 --mejora 98b3f7e \
        [--commit-oe4-pt <commit de los análisis _pt>]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from comparar_v2test import _f, _lat, _ok36, _plan_col, binaria, cargar, continua  # noqa: E402
from run_detalle import holm  # noqa: E402


def _pt(commit: str, prefijo_oe2: str, sufijo_oe4: str, commit_oe4: Optional[str]) -> Optional[dict]:
    try:
        return cargar(commit, prefijo_oe2, sufijo_oe4 + "_pt", commit_oe4)["puntual"]
    except SystemExit:  # sin análisis *_pt
        return None


def comparar(base: dict, mejora: dict, semilla: int, pt: tuple[Optional[dict], Optional[dict]]) -> dict:
    principales = [
        binaria(_plan_col(base, "top1_relevante"), _plan_col(mejora, "top1_relevante"), "OE1 serie principal relevante"),
        binaria(_ok36(base), _ok36(mejora), "OE2 consultas con 3–6 vistas sin error"),
        binaria(base["puntual"], mejora["puntual"], "OE4 cifra puntual correcta"),
        binaria(base["aclaraciones"], mejora["aclaraciones"], "OE4 aclaración adecuada (regla preregistrada)"),
    ]
    secundarias = [
        continua(base["recuperacion"], mejora["recuperacion"], "mrr@12", "OE1 MRR@12 (recuperación)", semilla),
        binaria(_plan_col(base, "alguna_relevante"), _plan_col(mejora, "alguna_relevante"), "OE1 alguna serie relevante"),
        binaria(_plan_col(base, "periodo_exacto"), _plan_col(mejora, "periodo_exacto"), "OE1 periodo exacto"),
        binaria(_plan_col(base, "analisis_ok"), _plan_col(mejora, "analisis_ok"), "OE1 tipo de análisis"),
        binaria(_plan_col(base, "comportamiento_ok"), _plan_col(mejora, "comportamiento_ok"),
                "Comportamiento esperado (responder/aclarar/negarse)"),
        binaria(base["negativas"], mejora["negativas"], "OE4 negativa fuera de dominio"),
    ]
    if pt[0] is not None and pt[1] is not None:
        secundarias.append(binaria(pt[0], pt[1], "OE4 cifra puntual (variante --puntual-tasas)"))
    for grupo in (principales, secundarias):
        ajust = holm({f["metrica"]: f["p"] for f in grupo})
        for f in grupo:
            f["p_holm"] = ajust[f["metrica"]]
    return {"principales": principales, "secundarias": secundarias,
            "latencia_oe2": {"base": _lat(base), "mejora": _lat(mejora)},
            "cifras_oe4": {"base": base["cifras"], "mejora": mejora["cifras"]}}


def _tabla(filas: list[dict]) -> list[str]:
    L = ["| Métrica | n | Línea base | Mejorada | Mejora / empeora o diferencia [IC 95 %] | p | p Holm |",
         "|---|---|---|---|---|---|---|"]
    for f in filas:
        if f["tipo"] == "binaria":
            cambio = f"+{f['mejora']} / −{f['empeora']}"
            t, a = f"{f['tesis']}/{f['n']}", f"{f['actual']}/{f['n']}"
        else:
            cambio = f"{_f(f['diferencia'])} [{_f(f['ic95'][0])}; {_f(f['ic95'][1])}]"
            t, a = _f(f["tesis"]), _f(f["actual"])
        L.append(f"| {f['metrica']} | {f['n']} | {t} | {a} | {cambio} | {_f(f['p'])} | {_f(f['p_holm'])} |")
    return L


def markdown(res: dict, meta: dict) -> str:
    lb, lm = res["latencia_oe2"]["base"], res["latencia_oe2"]["mejora"]
    cb, cm = res["cifras_oe4"]["base"], res["cifras_oe4"]["mejora"]
    L = ["# Golden set v3 (test reservado, 100 consultas): línea base frente a versión mejorada", "",
         f"- Línea base: commit `{meta['base']}`; mejorada: commit `{meta['mejora']}`. Conjunto sha256 "
         f"`{meta['golden_sha'][:12]}`; una corrida por versión.", "",
         "## Métricas principales (preregistradas; Holm entre las cuatro)", ""]
    L += _tabla(res["principales"])
    L += ["", "## Secundarias y exploratorias (Holm aparte)", ""]
    L += _tabla(res["secundarias"])
    L += ["", "## Descriptivo", "",
          f"- Latencia OE2 p50 / p95: base {_f(lb['p50_s'], 1)} / {_f(lb['p95_s'], 1)} s; "
          f"mejorada {_f(lm['p50_s'], 1)} / {_f(lm['p95_s'], 1)} s.",
          f"- Cifras erróneas en gráficos (OE4, instrumento 2): base {cb.get('incorrectas')} de {cb.get('n_cifras')}; "
          f"mejorada {cm.get('incorrectas')} de {cm.get('n_cifras')}.",
          "", "## Cautelas", "",
          "- Las mejoras se calibraron con split=dev. El diagnóstico de la línea base mostró fallos del test "
          "(p. ej. «Lambayeque»); la regla de departamentos solos también estuvo motivada por ese fallo: declarado.",
          "- La variante --puntual-tasas se decidió después del preregistro (con dev) y se aplica igual a ambas "
          "versiones; la fila principal usa el instrumento preregistrado.",
          "- La verdad de BCRPData se descargó el día de cada corrida; el LLM no es determinista."]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="1253ca4")
    ap.add_argument("--mejora", required=True)
    ap.add_argument("--prefijo-oe2-base", default="oe2_v3test_base")
    ap.add_argument("--prefijo-oe2-mejora", default="oe2_v3test_mejora")
    ap.add_argument("--sufijo-oe4-base", default="_v3test_base")
    ap.add_argument("--sufijo-oe4-mejora", default="_v3test_mejora")
    ap.add_argument("--commit-oe4-pt", default=None, help="commit en el nombre de los análisis *_pt")
    a = ap.parse_args(argv)
    cfg = common.load_config()
    base = cargar(a.base, a.prefijo_oe2_base, a.sufijo_oe4_base)
    mejora = cargar(a.mejora, a.prefijo_oe2_mejora, a.sufijo_oe4_mejora)
    pt = (_pt(a.base, a.prefijo_oe2_base, a.sufijo_oe4_base, a.commit_oe4_pt),
          _pt(a.mejora, a.prefijo_oe2_mejora, a.sufijo_oe4_mejora, a.commit_oe4_pt))
    res = comparar(base, mejora, cfg["semilla"], pt)
    golden = common.eval_path("data", "golden_set_v3.jsonl")
    meta = {"base": a.base, "mejora": a.mejora, "golden_sha": common.file_sha256(golden) or "",
            "archivos_base": base["archivos"], "archivos_mejora": mejora["archivos"]}
    prov = common.provenance(corpus={"nota": "no aplica: compara resultados guardados"},
                             extra={"script": "comparar_v3test.py", **meta})
    filas = res["principales"] + res["secundarias"]
    rutas = common.save_results("comparacion_v3test_base_vs_mejora", {"meta": meta, **res}, prov=prov,
                                rows=[{k: v for k, v in f.items() if not k.startswith("ids_")} for f in filas])
    md = rutas["json"].with_suffix(".md")
    md.write_text(markdown(res, meta), encoding="utf-8")
    print(md.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
