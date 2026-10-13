"""Valida ``data/golden_set.jsonl``. Termina con código 1 si encuentra cualquier error.

Uso:  python evaluation/validate_golden_set.py [ruta_opcional.jsonl]

Comprueba:
- campos obligatorios (exactamente los del esquema) y tipos/enumeraciones válidos;
- ids únicos;
- que todo código de serie exista en ``backend/data/BCRPData-metadata.csv``;
- que todo documento (``glossary:<ref_id>`` / ``methodology:<ref_id>``) exista en
  ``backend/app/analysis/rag_corpus.py``;
- coherencia por tipo (p. ej. fuera de dominio → negarse; conceptual → con documentos);
- cantidades mínimas por tipo y partición dev/test (solo sobre el archivo completo).
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable, Optional

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

CAMPOS = (
    "id", "tipo", "texto", "perfil", "series_relevantes", "documentos_relevantes",
    "periodo_esperado", "analisis_esperado", "respuesta_referencia",
    "comportamiento_esperado", "split", "estado_anotacion",
)
TIPOS = ("canonica", "regional", "comparacion", "conceptual", "ambigua", "typo", "fuera_de_dominio")
TIPOS_SERIES = ("canonica", "regional", "comparacion", "ambigua", "typo")
PERFILES = ("ciudadano", "estudiante", "profesional")
ANALISIS = ("evolucion", "variacion", "comparacion", "dato_puntual", "panorama")
COMPORTAMIENTOS = ("responder", "aclarar", "negarse")
SPLITS = ("dev", "test")
ESTADOS = ("borrador_claude_pendiente_revision", "revisado_autor", "revisado_asesor")
TIPOS_DOC = ("glossary", "methodology")
MINIMOS = {
    "canonica": 12, "regional": 10, "comparacion": 10, "conceptual": 12,
    "ambigua": 8, "typo": 8, "fuera_de_dominio": 10,
}
TOTAL_MINIMO = 70
_RE_PERIODO = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


# ---------------------------------------------------------------------------
# Fuentes de verdad
# ---------------------------------------------------------------------------

def load_catalog_codes(csv_path: Path) -> set[str]:
    """Códigos de serie de la primera columna del CSV de BCRPData (latin-1, ';')."""
    with Path(csv_path).open(encoding="latin-1", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        next(reader, None)
        return {row[0].strip().upper() for row in reader if row and row[0].strip()}


def load_corpus_doc_ids() -> set[str]:
    """Ids ``<doc_type>:<ref_id>`` del glosario y la metodología de ``rag_corpus.py``."""
    from common import add_backend_to_path

    add_backend_to_path()
    from app.analysis.rag_corpus import glossary_documents, methodology_documents

    return {f"{d['doc_type']}:{d['ref_id']}" for d in glossary_documents() + methodology_documents()}


# ---------------------------------------------------------------------------
# Validación
# ---------------------------------------------------------------------------

def _nonempty_str(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def validate_record(rec: dict, codigos: set[str], documentos: set[str]) -> list[str]:
    """Errores de una instancia (lista vacía si es válida)."""
    errs: list[str] = []
    rid = rec.get("id", "<sin id>") if isinstance(rec, dict) else "<no es objeto>"
    if not isinstance(rec, dict):
        return [f"{rid}: la línea no es un objeto JSON"]

    faltan = [c for c in CAMPOS if c not in rec]
    sobran = [c for c in rec if c not in CAMPOS]
    if faltan:
        errs.append(f"{rid}: faltan campos {faltan}")
    if sobran:
        errs.append(f"{rid}: campos no permitidos {sobran}")
    if faltan:
        return errs

    if not _nonempty_str(rec["id"]):
        errs.append(f"{rid}: id vacío")
    if rec["tipo"] not in TIPOS:
        errs.append(f"{rid}: tipo inválido {rec['tipo']!r}")
    if not _nonempty_str(rec["texto"]):
        errs.append(f"{rid}: texto vacío")
    if rec["perfil"] not in PERFILES:
        errs.append(f"{rid}: perfil inválido {rec['perfil']!r}")
    if rec["analisis_esperado"] is not None and rec["analisis_esperado"] not in ANALISIS:
        errs.append(f"{rid}: analisis_esperado inválido {rec['analisis_esperado']!r}")
    if rec["comportamiento_esperado"] not in COMPORTAMIENTOS:
        errs.append(f"{rid}: comportamiento_esperado inválido {rec['comportamiento_esperado']!r}")
    if rec["split"] not in SPLITS:
        errs.append(f"{rid}: split inválido {rec['split']!r}")
    if rec["estado_anotacion"] not in ESTADOS:
        errs.append(f"{rid}: estado_anotacion inválido {rec['estado_anotacion']!r}")
    if not _nonempty_str(rec["respuesta_referencia"]):
        errs.append(f"{rid}: respuesta_referencia vacía")

    # Series relevantes
    series = rec["series_relevantes"]
    if not isinstance(series, list):
        errs.append(f"{rid}: series_relevantes debe ser una lista")
        series = []
    vistos: set[str] = set()
    for s in series:
        if not isinstance(s, dict) or set(s) != {"codigo", "grado"}:
            errs.append(f"{rid}: serie mal formada {s!r} (se espera {{codigo, grado}})")
            continue
        code = str(s["codigo"]).strip().upper()
        if s["grado"] not in (1, 2) or isinstance(s["grado"], bool):
            errs.append(f"{rid}: grado inválido {s['grado']!r} para {code} (1 o 2)")
        if code not in codigos:
            errs.append(f"{rid}: código de serie inexistente en el catálogo: {code}")
        if code in vistos:
            errs.append(f"{rid}: código repetido {code}")
        vistos.add(code)

    # Documentos relevantes
    docs = rec["documentos_relevantes"]
    if not isinstance(docs, list):
        errs.append(f"{rid}: documentos_relevantes debe ser una lista")
        docs = []
    for d in docs:
        if not isinstance(d, str) or ":" not in d or d.split(":", 1)[0] not in TIPOS_DOC:
            errs.append(f"{rid}: documento mal formado {d!r} (se espera glossary:<id> o methodology:<id>)")
        elif d not in documentos:
            errs.append(f"{rid}: documento inexistente en rag_corpus.py: {d}")
    if len(set(docs)) != len(docs):
        errs.append(f"{rid}: documentos repetidos")

    # Periodo
    per = rec["periodo_esperado"]
    if per is not None:
        if not isinstance(per, dict) or set(per) != {"desde", "hasta"}:
            errs.append(f"{rid}: periodo_esperado debe ser null o {{desde, hasta}}")
        else:
            for k in ("desde", "hasta"):
                v = per[k]
                if v is not None and not (isinstance(v, str) and _RE_PERIODO.match(v)):
                    errs.append(f"{rid}: periodo_esperado.{k} inválido {v!r} (AAAA-MM o null)")
            if per["desde"] is None and per["hasta"] is None:
                errs.append(f"{rid}: periodo_esperado sin límites: use null")
            elif (isinstance(per["desde"], str) and isinstance(per["hasta"], str)
                  and per["desde"] > per["hasta"]):
                errs.append(f"{rid}: periodo_esperado con desde > hasta")

    # Coherencia por tipo
    tipo, comp = rec["tipo"], rec["comportamiento_esperado"]
    grados = [s.get("grado") for s in series if isinstance(s, dict)]
    if tipo == "fuera_de_dominio":
        if comp != "negarse":
            errs.append(f"{rid}: fuera_de_dominio debe tener comportamiento 'negarse'")
        if series or docs:
            errs.append(f"{rid}: fuera_de_dominio no debe tener series ni documentos relevantes")
    if tipo == "conceptual" and not docs:
        errs.append(f"{rid}: conceptual requiere al menos un documento relevante")
    if tipo in TIPOS_SERIES and comp == "responder":
        if 2 not in grados:
            errs.append(f"{rid}: consulta de series a responder sin ninguna serie de grado 2")
        if rec["analisis_esperado"] is None:
            errs.append(f"{rid}: consulta de series a responder sin analisis_esperado")
    if comp == "negarse" and tipo != "fuera_de_dominio":
        errs.append(f"{rid}: 'negarse' solo se espera en fuera_de_dominio")
    return errs


def validate_records(
    records: Iterable[dict],
    codigos: set[str],
    documentos: set[str],
    *,
    check_counts: bool = False,
    prop_dev: Optional[float] = None,
) -> list[str]:
    """Errores de todo el conjunto: por instancia, ids duplicados y (opcional) cantidades."""
    records = list(records)
    errs: list[str] = []
    for rec in records:
        errs.extend(validate_record(rec, codigos, documentos))

    ids = [r.get("id") for r in records if isinstance(r, dict)]
    for iid, n in Counter(ids).items():
        if n > 1:
            errs.append(f"id duplicado: {iid} ({n} veces)")

    if check_counts:
        por_tipo = Counter(r.get("tipo") for r in records if isinstance(r, dict))
        for tipo, minimo in MINIMOS.items():
            if por_tipo.get(tipo, 0) < minimo:
                errs.append(f"tipo {tipo}: {por_tipo.get(tipo, 0)} instancias < mínimo {minimo}")
        if len(records) < TOTAL_MINIMO:
            errs.append(f"total {len(records)} < mínimo {TOTAL_MINIMO}")
        if prop_dev is not None:
            for tipo in por_tipo:
                grupo = [r for r in records if r.get("tipo") == tipo]
                n_dev = sum(1 for r in grupo if r.get("split") == "dev")
                esperado = int(round(len(grupo) * prop_dev))
                if n_dev != esperado:
                    errs.append(
                        f"tipo {tipo}: {n_dev} instancias dev, se esperaban {esperado} "
                        f"(estratificación {prop_dev:.0%})"
                    )
    return errs


def read_jsonl(path: Path) -> tuple[list[dict], list[str]]:
    records, errs = [], []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            errs.append(f"línea {n}: JSON inválido ({exc})")
    return records, errs


def main(argv: list[str]) -> int:
    from common import catalog_csv_path, eval_path, load_config

    cfg = load_config()
    path = Path(argv[1]) if len(argv) > 1 else eval_path(cfg["golden_set"]["ruta"])
    if not path.is_file():
        print(f"ERROR: no existe {path}")
        return 1
    csv_path = catalog_csv_path()
    if not csv_path.is_file():
        print(f"ERROR: no existe el catálogo {csv_path}")
        return 1

    records, errs = read_jsonl(path)
    errs += validate_records(
        records,
        load_catalog_codes(csv_path),
        load_corpus_doc_ids(),
        check_counts=True,
        prop_dev=cfg["golden_set"]["proporcion_dev"],
    )
    if errs:
        print(f"Golden set INVÁLIDO ({len(errs)} errores):")
        for e in errs:
            print(f"  - {e}")
        return 1

    tabla = Counter((r["tipo"], r["split"]) for r in records)
    print(f"Golden set válido: {len(records)} instancias ({path})")
    for tipo in TIPOS:
        print(f"  {tipo:18s} dev={tabla[(tipo, 'dev')]:2d} test={tabla[(tipo, 'test')]:2d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
