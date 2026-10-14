"""OE3 — Comparación antes/después del ajuste de recuperación (commit 65dab55).

Lee dos resultados guardados de ``run_oe3.py`` (no llama a ninguna API, costo 0) y escribe
``results/oe3_comparacion_antes_despues_<fecha>_<commit>.json|md`` con:

- medias por criterio (split test) de A antes vs. A después, y de A después vs. B / B2;
- diferencias pareadas con IC 95 % bootstrap y Wilcoxon (semilla y repeticiones de config.yaml);
- precisión / recall de contexto antes vs. después;
- respuestas de A que declaran que el contexto no cubre la pregunta, antes vs. después;
- informes del economista antes vs. después (misma muestra de 8 consultas).

Uso (desde la raíz del repo):
    env\\Scripts\\python.exe evaluation/comparar_oe3.py <antes.json> <despues.json>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
from common import load_config  # noqa: E402
from metrics import mean_ignoring_none  # noqa: E402
from run_oe3 import (  # noqa: E402
    COND_A, COND_B, COND_B2, COND_D, COND_INF, CRITERIOS, comparar_pareado, descriptivo,
)

# Frase literal pedida ("el contexto no cubre") y el patrón amplio que ya usa run_oe3.py.
FRASE_NO_CUBRE = re.compile(r"contexto[^.]{0,40}no (cubre|incluye|contiene|menciona|aborda)", re.I)
PATRON_NEGATIVA_RUN_OE3 = re.compile(
    r"no (encontr|tengo|dispongo|cuento|puedo responder)|contexto (no|proporcionado no)|"
    r"no (cubre|incluye|contiene)|sin (el )?contexto", re.I)

NOMBRES = {
    COND_A: "A con RAG", COND_B: "B sin RAG (mismo prompt)",
    COND_B2: "B2 sin RAG (prompt adaptado)", COND_D: "D diagnóstico búsqueda exacta",
    COND_INF: "Informe del economista",
}
CRIT_NOMBRE = {"fidelidad": "Fidelidad", "relevancia": "Relevancia",
               "adecuacion_perfil": "Adecuación al perfil", "prudencia": "Prudencia"}


def _cargar(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _scores(res: dict) -> dict:
    return {(p["id"], p["condicion"]): {c: p[c] for c in CRITERIOS} for p in res["puntajes"]}


def _gens(res: dict) -> dict:
    return {tuple(g["clave"]): g for g in res["generaciones"]}


def _renombrar(scores: dict, cond_origen: str, cond_destino: str) -> dict:
    return {(i, cond_destino): v for (i, c), v in scores.items() if c == cond_origen}


def _negativas(gens: dict, ids: list[str], cond: str, patron) -> dict:
    hits = sorted(i for i in ids if (i, cond) in gens and patron.search(gens[(i, cond)]["respuesta"]))
    return {"n": len(hits), "de": len(ids), "ids": hits}


def _docs_no_series(gens: dict, i: str) -> list[str]:
    return [d["doc_id"] for d in gens[(i, COND_A)].get("documentos_recuperados", [])
            if not d["doc_id"].startswith("series:")]


def comparar(antes_path: Path, despues_path: Path) -> dict:
    cfg = load_config()
    seed, reps = cfg["semilla"], int(cfg["oe3"]["bootstrap_reps"])
    ant, des = _cargar(antes_path), _cargar(despues_path)
    ra, rd = ant["resultados"], des["resultados"]
    if ra["instancias"] != rd["instancias"]:
        raise SystemExit("Las corridas no usan las mismas instancias; no son comparables.")
    ids_test = rd["instancias"]["conceptuales_test"]
    ids_todos = sorted(ids_test + rd["instancias"]["conceptuales_dev"])
    ids_inf = rd["instancias"]["informes_test_muestra"]
    sa, sd = _scores(ra), _scores(rd)
    ga, gd = _gens(ra), _gens(rd)

    # Condiciones "antes" renombradas para poder compararlas en un único diccionario.
    A_ANT, B_ANT, B2_ANT, INF_ANT = (f"{COND_A}__antes", f"{COND_B}__antes",
                                     f"{COND_B2}__antes", f"{COND_INF}__antes")
    todo = {**sd, **_renombrar(sa, COND_A, A_ANT), **_renombrar(sa, COND_B, B_ANT),
            **_renombrar(sa, COND_B2, B2_ANT), **_renombrar(sa, COND_INF, INF_ANT)}

    medias = {}
    for nombre, ids in (("test", ids_test), ("todos_dev_y_test", ids_todos)):
        medias[nombre] = {
            "A_antes": descriptivo(todo, ids, A_ANT, reps, seed),
            "A_despues": descriptivo(todo, ids, COND_A, reps, seed),
            "B_antes_juez_con_contexto_A_antes": descriptivo(todo, ids, B_ANT, reps, seed),
            "B_despues": descriptivo(todo, ids, COND_B, reps, seed),
            "B2_antes_juez_con_contexto_A_antes": descriptivo(todo, ids, B2_ANT, reps, seed),
            "B2_despues": descriptivo(todo, ids, COND_B2, reps, seed),
            "D_despues": descriptivo(todo, ids, COND_D, reps, seed),
        }

    pareadas = {}
    for nombre, ids in (("test", ids_test), ("todos_dev_y_test", ids_todos)):
        pareadas[nombre] = {
            "A_despues_vs_A_antes": comparar_pareado(todo, ids, COND_A, A_ANT, reps, seed),
            "A_despues_vs_B_despues": comparar_pareado(todo, ids, COND_A, COND_B, reps, seed),
            "A_despues_vs_B2_despues": comparar_pareado(todo, ids, COND_A, COND_B2, reps, seed),
            "A_antes_vs_B_antes (referencia, primera corrida)": comparar_pareado(
                todo, ids, A_ANT, B_ANT, reps, seed),
            "A_despues_vs_D_despues (diagnóstico)": comparar_pareado(
                todo, ids, COND_A, COND_D, reps, seed),
        }
    informes = {
        "medias": {"antes": descriptivo(todo, ids_inf, INF_ANT, reps, seed),
                   "despues": descriptivo(todo, ids_inf, COND_INF, reps, seed)},
        "despues_vs_antes": comparar_pareado(todo, ids_inf, COND_INF, INF_ANT, reps, seed),
        "prompt_sistema_economista_identico": {
            i: ((ga[(i, COND_INF)].get("solicitud_llm") or {}).get("messages", [{}])[0].get("content")
                == (gd[(i, COND_INF)].get("solicitud_llm") or {}).get("messages", [{}])[0].get("content"))
            for i in ids_inf},
        "datos_entregados_al_redactor_identicos": {
            i: ga[(i, COND_INF)].get("contexto") == gd[(i, COND_INF)].get("contexto") for i in ids_inf},
        "sha256_economist_analyst_identico": (
            ant["procedencia"]["sha256_fuentes"]["app/analysis/economist_analyst.py"]
            == des["procedencia"]["sha256_fuentes"]["app/analysis/economist_analyst.py"]),
    }

    contexto = {
        "antes": ra["relevancia_contexto"]["resumen"],
        "despues": rd["relevancia_contexto"]["resumen"],
        "por_instancia": [
            {"id": i, "split": "test" if i in ids_test else "dev",
             "recall_antes": next(r["recall_contexto"] for r in ra["relevancia_contexto"]["por_instancia"] if r["id"] == i),
             "recall_despues": next(r["recall_contexto"] for r in rd["relevancia_contexto"]["por_instancia"] if r["id"] == i),
             "no_series_antes": _docs_no_series(ga, i), "no_series_despues": _docs_no_series(gd, i),
             "contexto_A_despues_igual_a_D": (
                 [d["doc_id"] for d in gd[(i, COND_A)]["documentos_recuperados"]]
                 == [d["doc_id"] for d in gd[(i, COND_D)]["documentos_recuperados"]])}
            for i in ids_todos],
    }

    negativas = {}
    for nombre, ids in (("test", ids_test), ("todos_dev_y_test", ids_todos)):
        negativas[nombre] = {
            "frase_contexto_no_cubre": {
                "A_antes": _negativas(ga, ids, COND_A, FRASE_NO_CUBRE),
                "A_despues": _negativas(gd, ids, COND_A, FRASE_NO_CUBRE)},
            "patron_amplio_run_oe3": {
                "A_antes": _negativas(ga, ids, COND_A, PATRON_NEGATIVA_RUN_OE3),
                "A_despues": _negativas(gd, ids, COND_A, PATRON_NEGATIVA_RUN_OE3)},
        }

    longitud = {
        "palabras_media_A_antes": mean_ignoring_none(len(ga[(i, COND_A)]["respuesta"].split()) for i in ids_todos),
        "palabras_media_A_despues": mean_ignoring_none(len(gd[(i, COND_A)]["respuesta"].split()) for i in ids_todos),
        "palabras_media_B": mean_ignoring_none(len(gd[(i, COND_B)]["respuesta"].split()) for i in ids_todos),
    }

    puntajes_instancia = [
        {"id": i, "split": "test" if i in ids_test else "dev",
         **{f"A_antes_{c}": todo.get((i, A_ANT), {}).get(c) for c in CRITERIOS},
         **{f"A_despues_{c}": todo.get((i, COND_A), {}).get(c) for c in CRITERIOS},
         **{f"B_despues_{c}": todo.get((i, COND_B), {}).get(c) for c in CRITERIOS}}
        for i in ids_todos]

    gen_d = [g for g in rd["generaciones"]]
    return {
        "corridas": {"antes": str(antes_path), "despues": str(despues_path),
                     "commit_antes": ant["procedencia"]["git"]["commit_corto"],
                     "commit_despues": des["procedencia"]["git"]["commit_corto"]},
        "controles": {
            "mismas_instancias": True,
            "mismo_prompt_juez": ra["prompt_juez"] == rd["prompt_juez"],
            "misma_rubrica": ant["procedencia"]["rubric_sha256"] == des["procedencia"]["rubric_sha256"],
            "mismo_config": ant["procedencia"]["config_sha256"] == des["procedencia"]["config_sha256"],
            "mismo_golden_set": ant["procedencia"]["golden_set_sha256"] == des["procedencia"]["golden_set_sha256"],
            "mismo_corpus": ant["procedencia"]["corpus"]["hash"] == des["procedencia"]["corpus"]["hash"],
            "semilla": seed, "bootstrap_reps": reps,
            "versiones_modelo_antes": ant["procedencia"]["versiones_modelo_devueltas_por_api"],
            "versiones_modelo_despues": des["procedencia"]["versiones_modelo_devueltas_por_api"],
            "A_regenerada_sin_cache": all(not g.get("desde_cache") for g in gen_d if g["condicion"] == COND_A),
            "B_B2_respuesta_identica_a_primera_corrida": all(
                ga[k]["respuesta"] == gd[k]["respuesta"] for k in gd if k[1] in (COND_B, COND_B2)),
            "B_B2_juez_con_contexto_A_despues": all(
                gd[k].get("contexto_mostrado_al_juez") == gd[(k[0], COND_A)]["contexto"]
                for k in gd if k[1] in (COND_B, COND_B2)),
            "informes_regenerados_sin_cache": all(
                not g.get("desde_cache") for g in gen_d if g["condicion"] == COND_INF),
        },
        "medias_por_criterio": medias,
        "comparaciones_pareadas": pareadas,
        "relevancia_contexto": contexto,
        "respuestas_contexto_no_cubre": negativas,
        "longitudes": longitud,
        "informes_economista": informes,
        "puntajes_por_instancia": puntajes_instancia,
        "revision_humana": {
            "archivo": "evaluation/data/revision_humana.csv",
            "estado_en_corrida_despues": rd["revision_humana"].get("estado"),
            "nota": ("La muestra humana (20 respuestas) se extrajo de la PRIMERA corrida "
                     f"({Path(antes_path).name}); no se regeneró ni se sobrescribió. Sus filas de "
                     "A e INF corresponden a respuestas que ya no son las de la segunda corrida: "
                     "el acuerdo humano-juez debe calcularse contra los juicios de la primera corrida."),
        },
        "figura_despues": rd["figura"],
        "costo_corrida_despues": des["procedencia"]["costo"],
    }


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

def _f(x, d=2):
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def _ic(ic):
    return "—" if not ic else f"[{_f(ic[0])}; {_f(ic[1])}]"


def _p(w):
    p = w.get("p_valor")
    return "—" if p is None else _f(p, 3)


def _tabla_medias(m: dict, cols: list[tuple[str, str]]) -> list[str]:
    out = ["| Criterio | " + " | ".join(t for _, t in cols) + " |",
           "|---|" + "---|" * len(cols)]
    for c in CRITERIOS:
        celdas = [f"{_f(m[k][c]['media'])} {_ic(m[k][c]['ic95_bootstrap_media'])}" for k, _ in cols]
        out.append(f"| {CRIT_NOMBRE[c]} | " + " | ".join(celdas) + " |")
    return out


def _tabla_pareada(comp: dict, eti_a: str, eti_b: str) -> list[str]:
    out = [f"| Criterio | n | {eti_a} | {eti_b} | Dif. media | IC 95 % bootstrap | gana {eti_a} / empate / gana {eti_b} | Wilcoxon p |",
           "|---|---|---|---|---|---|---|---|"]
    for c in CRITERIOS:
        r = comp[c]
        out.append(f"| {CRIT_NOMBRE[c]} | {r['n_pares']} | {_f(r['media_A'])} | {_f(r['media_B'])} | "
                   f"{_f(r['diferencia_media'])} | {_ic(r['ic95_bootstrap_diferencia'])} | "
                   f"{r['gana_A']} / {r['empate']} / {r['gana_B']} | {_p(r['wilcoxon'])} |")
    return out


def markdown(res: dict, veredicto: list[str]) -> str:
    m = res["medias_por_criterio"]["test"]
    pc = res["comparaciones_pareadas"]["test"]
    ctx = res["relevancia_contexto"]
    neg = res["respuestas_contexto_no_cubre"]
    inf = res["informes_economista"]
    L = ["# OE3 — Comparación antes / después del ajuste de recuperación", "",
         f"- Antes: `{Path(res['corridas']['antes']).name}` (commit {res['corridas']['commit_antes']}, índice HNSW para todos los tipos).",
         f"- Después: `{Path(res['corridas']['despues']).name}` (commit {res['corridas']['commit_despues']}; incluye 65dab55: glosario/metodología con búsqueda exacta, series con HNSW).",
         "- Mismas instancias (8 conceptuales test + 4 dev; 8 informes test), semilla 42, juez gpt-4o a temperatura 0, misma rúbrica y prompt del juez, mismas condiciones A / B / B2 (+ D diagnóstico).",
         "- IC 95 %: bootstrap de 10 000 réplicas (semilla 42). Wilcoxon de rangos con signo, bilateral, sin las diferencias nulas (zero_method=wilcox).",
         "", "## Veredicto", "", *veredicto, "",
         "## Controles de la corrida", ""]
    for k, v in res["controles"].items():
        L.append(f"- `{k}`: {v}")
    L += ["", "Nota sobre B y B2: el generador recibe exactamente la misma solicitud que en la primera corrida, "
          "por lo que se reutilizó la respuesta cacheada (texto idéntico). Lo que cambia es el material de "
          "referencia del juez, que es el contexto que recupera A; por eso B y B2 se volvieron a juzgar con el "
          "contexto nuevo de A. Las columnas \"B antes\" muestran el juicio de la primera corrida.", "",
          "## Medias por criterio (test, n = 8) — media [IC 95 % bootstrap]", ""]
    L += _tabla_medias(m, [("A_antes", "A antes"), ("A_despues", "A después"),
                           ("B_despues", "B después"), ("B2_despues", "B2 después"),
                           ("B_antes_juez_con_contexto_A_antes", "B antes"),
                           ("D_despues", "D (diag.)")])
    L += ["", "Complemento, dev + test (n = 12):", ""]
    L += _tabla_medias(res["medias_por_criterio"]["todos_dev_y_test"],
                       [("A_antes", "A antes"), ("A_despues", "A después"),
                        ("B_despues", "B después"), ("B2_despues", "B2 después")])
    L += ["", "## A después vs. A antes (test, pareado)", ""]
    L += _tabla_pareada(pc["A_despues_vs_A_antes"], "A después", "A antes")
    L += ["", "## A después vs. B sin RAG (test, pareado)", ""]
    L += _tabla_pareada(pc["A_despues_vs_B_despues"], "A", "B")
    L += ["", "Complemento, dev + test (n = 12):", ""]
    L += _tabla_pareada(res["comparaciones_pareadas"]["todos_dev_y_test"]["A_despues_vs_B_despues"], "A", "B")
    L += ["", "## A después vs. B2 sin RAG, prompt adaptado (test, pareado)", ""]
    L += _tabla_pareada(pc["A_despues_vs_B2_despues"], "A", "B2")
    L += ["", "## Referencia: A antes vs. B antes (primera corrida, test)", ""]
    L += _tabla_pareada(pc["A_antes_vs_B_antes (referencia, primera corrida)"], "A", "B")
    L += ["", "## Relevancia del contexto recuperado por A", "",
          "| Conjunto | Precisión antes | Precisión después | Precisión sin series antes | Precisión sin series después | Recall antes | Recall después |",
          "|---|---|---|---|---|---|---|"]
    for nombre in ("test", "todos_dev_y_test"):
        a, d = ctx["antes"][nombre], ctx["despues"][nombre]
        L.append(f"| {nombre} (n={d['n']}) | {_f(a['precision_contexto_media'])} | {_f(d['precision_contexto_media'])} | "
                 f"{_f(a['precision_contexto_sin_series_media'])} | {_f(d['precision_contexto_sin_series_media'])} | "
                 f"{_f(a['recall_contexto_medio'])} | {_f(d['recall_contexto_medio'])} |")
    L += ["", "| Instancia | Split | Recall antes | Recall después | Glosario/metodología antes | Glosario/metodología después | Lista completa igual a D |",
          "|---|---|---|---|---|---|---|"]
    for r in ctx["por_instancia"]:
        L.append(f"| {r['id']} | {r['split']} | {_f(r['recall_antes'])} | {_f(r['recall_despues'])} | "
                 f"{', '.join(r['no_series_antes']) or '(ninguno)'} | {', '.join(r['no_series_despues']) or '(ninguno)'} | "
                 f"{'sí' if r['contexto_A_despues_igual_a_D'] else 'no'} |")
    L += ["", "\"Lista completa igual a D\" compara los 5 documentos (incluidas las series). Donde difiere, "
          "la diferencia está en las series (HNSW en A, exacta en D) y, por arrastre, en cuántos documentos "
          "de glosario/metodología entran en el top 5: como las series de HNSW pueden quedar más lejos que "
          "las exactas, A a veces conserva MÁS documentos de glosario/metodología que D, nunca menos pertinentes "
          "(el recall de A después iguala o supera al de D).", ""]
    L += ["", "## Respuestas de A que dicen que el contexto no cubre la pregunta", "",
          "| Conjunto | Criterio de detección | Antes | Después |", "|---|---|---|---|"]
    for nombre in ("test", "todos_dev_y_test"):
        for crit, eti in (("frase_contexto_no_cubre", "frase \"contexto … no cubre/incluye/…\""),
                          ("patron_amplio_run_oe3", "patrón amplio de run_oe3.py")):
            a, d = neg[nombre][crit]["A_antes"], neg[nombre][crit]["A_despues"]
            L.append(f"| {nombre} | {eti} | {a['n']}/{a['de']} ({', '.join(a['ids']) or '—'}) | "
                     f"{d['n']}/{d['de']} ({', '.join(d['ids']) or '—'}) |")
    lg = res["longitudes"]
    L += ["", f"Longitud media (palabras, 12 conceptuales): A antes {_f(lg['palabras_media_A_antes'], 1)}, "
          f"A después {_f(lg['palabras_media_A_despues'], 1)}, B {_f(lg['palabras_media_B'], 1)}.", "",
          "## Informes del economista (8 consultas test, regenerados)", ""]
    L += _tabla_pareada(inf["despues_vs_antes"], "después", "antes")
    L += ["", f"- `economist_analyst.py` idéntico entre corridas (sha256): {inf['sha256_economist_analyst_identico']}.",
          f"- Prompt de sistema del economista idéntico por consulta: {inf['prompt_sistema_economista_identico']}.",
          f"- Datos entregados al redactor idénticos por consulta: {inf['datos_entregados_al_redactor_identicos']}.",
          "", "## Revisión humana", "", res["revision_humana"]["nota"], "",
          "## Figura", "", f"`{Path(res['figura_despues']).name}` (puntaje medio por criterio y condición, test, corrida después).",
          "", "## Costo de la corrida después", "",
          f"{_f(res['costo_corrida_despues']['gasto_estimado_usd'], 4)} USD estimados "
          f"({res['costo_corrida_despues']['llamadas']} llamadas). La comparación en sí no llama a ninguna API."]
    return "\n".join(L) + "\n"


def _veredicto(res: dict) -> list[str]:
    pc = res["comparaciones_pareadas"]["test"]
    lin = []
    for comp, eti in (("A_despues_vs_B_despues", "B"), ("A_despues_vs_B2_despues", "B2"),
                      ("A_despues_vs_A_antes", "A antes")):
        partes = []
        for c in CRITERIOS:
            r = pc[comp][c]
            p = r["wilcoxon"].get("p_valor")
            sig = "" if p is None or p >= 0.05 else " (p<0,05)"
            partes.append(f"{CRIT_NOMBRE[c].lower()} {r['diferencia_media']:+.3f}{sig}".replace(".", ","))
        lin.append(f"- A después − {eti} (test, n=8): " + "; ".join(partes) + ".")
    return lin


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    antes, despues = Path(sys.argv[1]), Path(sys.argv[2])
    res = comparar(antes, despues)
    veredicto = _veredicto(res)
    res["veredicto_automatico"] = veredicto
    prov = common.provenance(corpus=_cargar(despues)["procedencia"]["corpus"],
                             extra={"script": "comparar_oe3.py", "costo_usd": 0.0})
    paths = common.save_results("oe3_comparacion_antes_despues", res, prov=prov)
    md = paths["json"].with_suffix(".md")
    md.write_text(markdown(res, veredicto), encoding="utf-8")
    print(json.dumps({"json": str(paths["json"]), "md": str(md)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
