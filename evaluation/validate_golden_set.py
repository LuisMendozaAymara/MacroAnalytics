"""Valida el golden set. Termina con código 1 si encuentra cualquier error.

Uso:  python evaluation/validate_golden_set.py [ruta_opcional.jsonl]        (v1)
      python evaluation/validate_golden_set.py --v2 [ruta_opcional.jsonl]   (v2)

Comprueba (v1 y v2):
- campos obligatorios (exactamente los del esquema) y tipos/enumeraciones válidos;
- ids únicos;
- que todo código de serie exista en ``backend/data/BCRPData-metadata.csv``;
- que todo documento (``glossary:<ref_id>`` / ``methodology:<ref_id>``) exista en
  ``backend/app/analysis/rag_corpus.py``;
- coherencia por tipo (p. ej. fuera de dominio → negarse; conceptual → con documentos);
- cantidades mínimas por tipo y partición dev/test (solo sobre el archivo completo).

Además, en modo ``--v2`` (parámetros en ``config.yaml :: golden_set_v2``):
- dev = las instancias de v1 sin cambios salvo ``split``; test = solo ids con prefijo ``t2_``;
- ningún texto test es casi idéntico a un texto dev ni a otro texto test (ratio de
  ``difflib`` o Jaccard de palabras sobre el texto normalizado, sin tildes ni puntuación);
- cantidades mínimas test por tipo, perfiles equilibrados, ambiguas con ambos comportamientos;
- cobertura: nº mínimo de series distintas, todos los documentos del glosario y de la
  metodología citados al menos una vez por las conceptuales test;
- ``periodo_esperado`` dentro de la cobertura (fechas de inicio/fin del catálogo) de cada
  serie de grado 2, y series de grado 2 vigentes (fin ≥ ``fin_minimo_serie``) cuando la
  consulta no fija un periodo cerrado.
"""

from __future__ import annotations

import csv
import difflib
import json
import re
import sys
import unicodedata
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


# ---------------------------------------------------------------------------
# Golden set v2: similitud de textos, cobertura del catálogo y reglas adicionales
# ---------------------------------------------------------------------------

_MESES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8,
    "set": 9, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}


def normalize_text(texto: str) -> str:
    """Minúsculas, sin tildes ni puntuación, espacios simples."""
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def text_similarity(a: str, b: str) -> tuple[float, float]:
    """(ratio de ``difflib`` sobre caracteres, Jaccard de palabras) de los textos normalizados."""
    na, nb = normalize_text(a), normalize_text(b)
    ratio = difflib.SequenceMatcher(None, na, nb, autojunk=False).ratio()
    ta, tb = set(na.split()), set(nb.split())
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 1.0
    return ratio, jac


def find_near_duplicates(
    textos: list[str],
    referencia: Optional[list[str]],
    umbral_ratio: float,
    umbral_jaccard: float,
) -> list[tuple[int, int, float, float]]:
    """Pares (i, j, ratio, jaccard) casi duplicados.

    Con ``referencia``: cada ``textos[i]`` contra cada ``referencia[j]``. Sin ella: los pares
    i < j dentro de ``textos``. Un par es casi duplicado si ratio ≥ umbral_ratio o
    Jaccard ≥ umbral_jaccard.
    """
    pares = []
    for i, a in enumerate(textos):
        otros = referencia if referencia is not None else textos[i + 1:]
        base = 0 if referencia is not None else i + 1
        for k, b in enumerate(otros):
            ratio, jac = text_similarity(a, b)
            if ratio >= umbral_ratio or jac >= umbral_jaccard:
                pares.append((i, base + k, ratio, jac))
    return pares


def parse_fecha_catalogo(valor: str, inicio: bool) -> Optional[str]:
    """Fecha del catálogo → ``AAAA-MM``. Acepta ``Ene-1992``, ``T3-2005``, ``2005`` y
    ``1997-01-02``. Para trimestres y años usa el primer mes (inicio) o el último (fin)."""
    v = (valor or "").strip()
    if not v:
        return None
    m = re.fullmatch(r"([A-Za-z]{3})-(\d{4})", v)
    if m and m.group(1).lower() in _MESES:
        return f"{m.group(2)}-{_MESES[m.group(1).lower()]:02d}"
    m = re.fullmatch(r"T([1-4])-(\d{4})", v)
    if m:
        q = int(m.group(1))
        return f"{m.group(2)}-{(3 * q - 2 if inicio else 3 * q):02d}"
    m = re.fullmatch(r"(\d{4})", v)
    if m:
        return f"{v}-{'01' if inicio else '12'}"
    m = re.fullmatch(r"(\d{4})-(\d{2})-\d{2}", v)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return None


def load_catalog_coverage(csv_path: Path) -> dict[str, tuple[Optional[str], Optional[str]]]:
    """Código → (inicio, fin) en ``AAAA-MM`` según las columnas de fecha del catálogo."""
    out: dict[str, tuple[Optional[str], Optional[str]]] = {}
    with Path(csv_path).open(encoding="latin-1", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        header = next(reader, [])
        i_ini = header.index("Fecha de inicio") if "Fecha de inicio" in header else 15
        i_fin = header.index("Fecha de fin") if "Fecha de fin" in header else 16
        for row in reader:
            if not row or not row[0].strip() or len(row) <= i_fin:
                continue
            out[row[0].strip().upper()] = (
                parse_fecha_catalogo(row[i_ini], True), parse_fecha_catalogo(row[i_fin], False),
            )
    return out


def coverage_errors(
    rec: dict, cobertura: dict[str, tuple[Optional[str], Optional[str]]], fin_minimo: str,
) -> list[str]:
    """Periodo dentro de la cobertura de cada serie de grado 2 y series vigentes si el
    periodo queda abierto."""
    errs = []
    per = rec.get("periodo_esperado")
    desde = per.get("desde") if isinstance(per, dict) else None
    hasta = per.get("hasta") if isinstance(per, dict) else None
    for s in rec.get("series_relevantes") or []:
        if not isinstance(s, dict) or s.get("grado") != 2:
            continue
        code = str(s.get("codigo", "")).upper()
        ini, fin = cobertura.get(code, (None, None))
        if ini is None or fin is None:
            errs.append(f"{rec['id']}: {code} sin fechas de cobertura en el catálogo")
            continue
        if desde and desde < ini:
            errs.append(f"{rec['id']}: periodo desde {desde} anterior al inicio de {code} ({ini})")
        if hasta and hasta > fin:
            errs.append(f"{rec['id']}: periodo hasta {hasta} posterior al fin de {code} ({fin})")
        if desde and desde > fin:
            errs.append(f"{rec['id']}: periodo desde {desde} posterior al fin de {code} ({fin})")
        if hasta is None and fin < fin_minimo:
            errs.append(
                f"{rec['id']}: {code} termina en {fin} (< {fin_minimo}) y la consulta no cierra "
                f"el periodo"
            )
    return errs


def validate_v2(
    records: list[dict],
    v1_records: list[dict],
    codigos: set[str],
    documentos: set[str],
    cobertura: dict[str, tuple[Optional[str], Optional[str]]],
    cfg_v2: dict,
) -> list[str]:
    """Errores del golden set v2 (además de las reglas por instancia de v1)."""
    errs = validate_records(records, codigos, documentos)
    prefijo = cfg_v2["prefijo_test"]
    dev = [r for r in records if r.get("split") == "dev"]
    test = [r for r in records if r.get("split") == "test"]

    # dev = v1 intacto salvo split
    v1_por_id = {r["id"]: r for r in v1_records}
    if len(dev) != len(v1_records):
        errs.append(f"dev tiene {len(dev)} instancias; se esperaban las {len(v1_records)} de v1")
    for r in dev:
        orig = v1_por_id.get(r.get("id"))
        if orig is None:
            errs.append(f"{r.get('id')}: instancia dev que no está en v1")
        elif {k: v for k, v in r.items() if k != "split"} != {
            k: v for k, v in orig.items() if k != "split"
        }:
            errs.append(f"{r['id']}: instancia dev modificada respecto de v1 (solo cambia split)")
        if str(r.get("id", "")).startswith(prefijo):
            errs.append(f"{r.get('id')}: id con prefijo {prefijo} en dev")
    for r in test:
        if not str(r.get("id", "")).startswith(prefijo):
            errs.append(f"{r.get('id')}: instancia test sin prefijo {prefijo}")

    # Casi duplicados
    ur, uj = cfg_v2["umbral_similitud_ratio"], cfg_v2["umbral_similitud_jaccard"]
    t_txt = [r.get("texto", "") for r in test]
    d_txt = [r.get("texto", "") for r in dev]
    for i, j, ratio, jac in find_near_duplicates(t_txt, d_txt, ur, uj):
        errs.append(
            f"{test[i]['id']}: casi duplicado de {dev[j]['id']} (ratio={ratio:.2f}, jaccard={jac:.2f})"
        )
    for i, j, ratio, jac in find_near_duplicates(t_txt, None, ur, uj):
        errs.append(
            f"{test[i]['id']}: casi duplicado de {test[j]['id']} (ratio={ratio:.2f}, jaccard={jac:.2f})"
        )

    # Cantidades mínimas test por tipo
    por_tipo = Counter(r.get("tipo") for r in test)
    for tipo, minimo in cfg_v2["minimos_test"].items():
        if por_tipo.get(tipo, 0) < minimo:
            errs.append(f"test {tipo}: {por_tipo.get(tipo, 0)} instancias < mínimo {minimo}")

    # Perfiles equilibrados (en test y dentro de cada tipo, diferencia máx. 1 por tipo)
    if test:
        por_perfil = Counter(r.get("perfil") for r in test)
        for perfil in PERFILES:
            prop = por_perfil.get(perfil, 0) / len(test)
            if prop < cfg_v2["proporcion_min_perfil"]:
                errs.append(f"test: perfil {perfil} con {prop:.0%} < {cfg_v2['proporcion_min_perfil']:.0%}")
        for tipo in por_tipo:
            c = Counter(r.get("perfil") for r in test if r.get("tipo") == tipo)
            cuentas = [c.get(p, 0) for p in PERFILES]
            if max(cuentas) - min(cuentas) > 1:
                errs.append(f"test {tipo}: perfiles desequilibrados {dict(zip(PERFILES, cuentas))}")

    # Ambiguas: deben existir ambos comportamientos
    comps_amb = {r.get("comportamiento_esperado") for r in test if r.get("tipo") == "ambigua"}
    if test and not {"aclarar", "responder"} <= comps_amb:
        errs.append(f"test ambigua: se esperan 'aclarar' y 'responder', hay {sorted(comps_amb)}")

    # Cobertura de series y documentos
    codigos_test = {
        str(s.get("codigo")).upper()
        for r in test for s in (r.get("series_relevantes") or []) if isinstance(s, dict)
    }
    if len(codigos_test) < cfg_v2["min_series_distintas_test"]:
        errs.append(
            f"test: {len(codigos_test)} series distintas < mínimo {cfg_v2['min_series_distintas_test']}"
        )
    docs_test = {d for r in test if r.get("tipo") == "conceptual" for d in r.get("documentos_relevantes") or []}
    faltan_docs = sorted(documentos - docs_test)
    if test and faltan_docs:
        errs.append(f"test conceptual: documentos del corpus nunca citados: {faltan_docs}")

    # Periodo dentro de la cobertura del catálogo
    for r in test:
        errs.extend(coverage_errors(r, cobertura, cfg_v2["fin_minimo_serie"]))
    return errs


def resumen_v2(records: list[dict]) -> dict:
    """Conteos agregados (sin textos) para informes y README."""
    test = [r for r in records if r.get("split") == "test"]
    codigos = {s["codigo"] for r in test for s in r["series_relevantes"]}
    return {
        "por_tipo_split": Counter((r["tipo"], r["split"]) for r in records),
        "perfil_test": Counter(r["perfil"] for r in test),
        "comportamiento_test": Counter((r["tipo"], r["comportamiento_esperado"]) for r in test),
        "series_distintas_test": len(codigos),
        "series_grado2_distintas_test": len(
            {s["codigo"] for r in test for s in r["series_relevantes"] if s["grado"] == 2}
        ),
        "documentos_distintos_test": len({d for r in test for d in r["documentos_relevantes"]}),
    }


def main_v2(argv: list[str]) -> int:
    from common import catalog_csv_path, eval_path, load_config

    cfg = load_config()
    cfg_v2 = cfg["golden_set_v2"]
    path = Path(argv[0]) if argv else eval_path(cfg_v2["ruta"])
    csv_path = catalog_csv_path()
    for p, nombre in ((path, "golden set v2"), (csv_path, "catálogo")):
        if not p.is_file():
            print(f"ERROR: no existe el {nombre} {p}")
            return 1
    records, errs = read_jsonl(path)
    v1_records, errs_v1 = read_jsonl(eval_path(cfg_v2["ruta_dev_origen"]))
    errs += errs_v1
    errs += validate_v2(
        records, v1_records, load_catalog_codes(csv_path), load_corpus_doc_ids(),
        load_catalog_coverage(csv_path), cfg_v2,
    )
    if errs:
        print(f"Golden set v2 INVÁLIDO ({len(errs)} errores):")
        for e in errs:
            print(f"  - {e}")
        return 1
    res = resumen_v2(records)
    print(f"Golden set v2 válido: {len(records)} instancias ({path})")
    for tipo in TIPOS:
        print(f"  {tipo:18s} dev={res['por_tipo_split'][(tipo, 'dev')]:2d} "
              f"test={res['por_tipo_split'][(tipo, 'test')]:3d}")
    print(f"  perfiles test: {dict(res['perfil_test'])}")
    print(f"  series distintas test: {res['series_distintas_test']} "
          f"(grado 2: {res['series_grado2_distintas_test']}); "
          f"documentos distintos test: {res['documentos_distintos_test']}")
    return 0


def main(argv: list[str]) -> int:
    from common import catalog_csv_path, eval_path, load_config

    if len(argv) > 1 and argv[1] == "--v2":
        return main_v2(argv[2:])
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
