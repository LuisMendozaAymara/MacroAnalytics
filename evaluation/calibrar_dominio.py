"""Calibración de la guardia de dominio y de la política de aclaración — SOLO split «dev».

Regla de la tesis: los umbrales y heurísticas de ``backend/app/nlq/domain_guard.py``
(vocabulario, temas fuera de alcance, ``OOD_RAG_DISTANCE``) y de la decisión de aclarar
(``backend/app/nlq/clarification_policy.py``) se ajustan únicamente con las instancias
``split="dev"`` del golden set. Este script NUNCA lee instancias ``test``: filtra por
split al cargar y aborta si alguna instancia no es dev.

Uso (desde la raíz del repositorio):
    python evaluation/calibrar_dominio.py              # solo reglas (sin red)
    python evaluation/calibrar_dominio.py --con-llm    # + RAG y planificador real (OpenAI/BD)

Salida: ``evaluation/results/calibracion_dominio_<fecha>_<commit>.json|csv``.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

ESPERADO_POR_TIPO = {"fuera_de_dominio": "negarse"}


def _fila_reglas(item: dict) -> dict:
    from app.nlq.clarification_policy import is_generic_short_query
    from app.nlq.domain_guard import assess_domain, pre_planning_refusal

    a = assess_domain(item["texto"])
    return {
        "id": item["id"],
        "tipo": item["tipo"],
        "comportamiento_esperado": item["comportamiento_esperado"],
        "tema_fuera_de_alcance": a.out_of_scope_topic,
        "vocabulario_fuerte": a.strong_vocab,
        "vocabulario_debil": a.weak_vocab,
        "rechazo_sin_llm": pre_planning_refusal(item["texto"], llm_available=False) is not None,
        "termino_generico": is_generic_short_query(item["texto"]),
    }


async def _fila_llm(item: dict) -> dict:
    from app.analysis.rag import is_rag_available, series_candidates_for_query
    from app.nlq import llm_orchestrator as orch
    from app.nlq.domain_guard import best_rag_distance

    out: dict = {}
    if is_rag_available():
        hits = await series_candidates_for_query(item["texto"], k=12, max_distance=1.0)
        out["mejor_distancia_rag"] = best_rag_distance(hits)
    t0 = time.monotonic()
    try:
        res = await orch.plan_query(item["texto"])
        out["salida"] = type(res).__name__
        out["series"] = " ".join(getattr(res, "series", []) or [])
        out["motivo"] = getattr(res, "reason", None)
        out["n_opciones"] = len(getattr(res, "options", []) or [])
    except Exception as exc:  # se registra, no se oculta
        out["salida"] = f"error: {type(exc).__name__}: {exc}"[:200]
    out["latencia_s"] = round(time.monotonic() - t0, 2)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--con-llm", action="store_true", help="usa RAG y el planificador LLM real")
    args = ap.parse_args()

    estado = common.init_backend(db=args.con_llm)
    items = common.load_golden_set(split="dev")
    assert items and all(i["split"] == "dev" for i in items), "Solo se permiten instancias dev."

    filas = [_fila_reglas(i) for i in items]
    if args.con_llm:
        for fila, item in zip(filas, items):
            fila.update(common.run_async(_fila_llm(item)))
            print(fila)

    def _cuenta(cond) -> int:
        return sum(1 for f in filas if cond(f))

    ood = [f for f in filas if f["comportamiento_esperado"] == "negarse"]
    dom = [f for f in filas if f["comportamiento_esperado"] != "negarse"]
    resumen = {
        "split": "dev",
        "n": len(filas),
        "n_fuera_de_dominio": len(ood),
        "n_en_dominio": len(dom),
        "filtro_termino_generico": [f["id"] for f in filas if f["termino_generico"]],
        "reglas": {
            "ood_rechazadas_sin_llm": _cuenta(lambda f: f in ood and f["rechazo_sin_llm"]),
            "en_dominio_rechazadas_sin_llm": _cuenta(lambda f: f in dom and f["rechazo_sin_llm"]),
            "en_dominio_sin_vocabulario_fuerte": [f["id"] for f in dom if not f["vocabulario_fuerte"]],
        },
        "estado_backend": {k: v for k, v in estado.items() if k != "listo"},
    }
    if args.con_llm:
        resumen["con_llm"] = {
            "ood_rechazadas": _cuenta(lambda f: f in ood and f.get("salida") == "OutOfDomain"),
            "en_dominio_rechazadas": [f["id"] for f in dom if f.get("salida") == "OutOfDomain"],
            "aclaraciones": {f["id"]: f["comportamiento_esperado"] for f in filas
                             if f.get("salida") == "ClarificationNeeded"},
            "distancias_rag_ood": {f["id"]: f.get("mejor_distancia_rag") for f in ood},
            "distancias_rag_en_dominio_sin_vocab_fuerte": {
                f["id"]: f.get("mejor_distancia_rag") for f in dom if not f["vocabulario_fuerte"]},
        }
    rutas = common.save_results("calibracion_dominio", resumen, rows=filas)
    print(resumen)
    print({k: str(v) for k, v in rutas.items()})


if __name__ == "__main__":
    main()
