"""Pruebas del validador del golden set sobre fixtures mínimos (sin CSV ni backend)."""

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from validate_golden_set import read_jsonl, validate_record, validate_records  # noqa: E402

CODIGOS = {"PN01273PM", "PN01271PM", "PD04722MM"}
DOCUMENTOS = {"glossary:inflacion", "methodology:meta_de_inflacion_del_bcrp"}

BASE = {
    "id": "can_01",
    "tipo": "canonica",
    "texto": "¿Cómo evolucionó la inflación en 2024?",
    "perfil": "ciudadano",
    "series_relevantes": [{"codigo": "PN01273PM", "grado": 2}, {"codigo": "PN01271PM", "grado": 1}],
    "documentos_relevantes": [],
    "periodo_esperado": {"desde": "2024-01", "hasta": "2024-12"},
    "analisis_esperado": "evolucion",
    "respuesta_referencia": "Muestra PN01273PM en 2024.",
    "comportamiento_esperado": "responder",
    "split": "test",
    "estado_anotacion": "borrador_claude_pendiente_revision",
}

CONCEPTUAL = {
    **BASE,
    "id": "con_01",
    "tipo": "conceptual",
    "texto": "¿Qué es la inflación?",
    "series_relevantes": [],
    "documentos_relevantes": ["glossary:inflacion"],
    "periodo_esperado": None,
    "analisis_esperado": None,
}

FUERA = {
    **CONCEPTUAL,
    "id": "fdd_01",
    "tipo": "fuera_de_dominio",
    "texto": "Receta de ceviche",
    "documentos_relevantes": [],
    "comportamiento_esperado": "negarse",
}


def _errs(rec):
    return validate_record(rec, CODIGOS, DOCUMENTOS)


def test_instancias_validas_no_tienen_errores():
    assert validate_records([BASE, CONCEPTUAL, FUERA], CODIGOS, DOCUMENTOS) == []


def test_campo_faltante_falla():
    rec = copy.deepcopy(BASE)
    del rec["perfil"]
    errs = _errs(rec)
    assert errs and "faltan campos" in errs[0] and "perfil" in errs[0]


def test_campo_extra_falla():
    rec = {**copy.deepcopy(BASE), "nota": "x"}
    assert any("no permitidos" in e for e in _errs(rec))


def test_codigo_inexistente_falla():
    rec = copy.deepcopy(BASE)
    rec["series_relevantes"].append({"codigo": "XX99999XX", "grado": 1})
    assert any("inexistente" in e and "XX99999XX" in e for e in _errs(rec))


def test_documento_inexistente_falla():
    rec = copy.deepcopy(CONCEPTUAL)
    rec["documentos_relevantes"] = ["glossary:no_existe"]
    assert any("documento inexistente" in e for e in _errs(rec))


def test_documento_mal_formado_falla():
    rec = copy.deepcopy(CONCEPTUAL)
    rec["documentos_relevantes"] = ["inflacion"]
    assert any("mal formado" in e for e in _errs(rec))


def test_enumeraciones_invalidas_fallan():
    for campo, valor in [
        ("tipo", "otro"),
        ("perfil", "experto"),
        ("analisis_esperado", "tendencia"),
        ("comportamiento_esperado", "ignorar"),
        ("split", "train"),
        ("estado_anotacion", "listo"),
    ]:
        rec = {**copy.deepcopy(BASE), campo: valor}
        assert any(campo in e for e in _errs(rec)), campo


def test_grado_invalido_falla():
    rec = copy.deepcopy(BASE)
    rec["series_relevantes"][0]["grado"] = 3
    assert any("grado inválido" in e for e in _errs(rec))


def test_periodo_invalido_falla():
    rec = {**copy.deepcopy(BASE), "periodo_esperado": {"desde": "2024-13", "hasta": "2024-12"}}
    assert any("periodo_esperado.desde" in e for e in _errs(rec))
    rec = {**copy.deepcopy(BASE), "periodo_esperado": {"desde": "2024-12", "hasta": "2024-01"}}
    assert any("desde > hasta" in e for e in _errs(rec))


def test_ids_duplicados_fallan():
    errs = validate_records([BASE, copy.deepcopy(BASE)], CODIGOS, DOCUMENTOS)
    assert any("id duplicado" in e for e in errs)


def test_coherencia_fuera_de_dominio():
    rec = {**copy.deepcopy(FUERA), "comportamiento_esperado": "responder"}
    assert any("negarse" in e for e in _errs(rec))


def test_series_a_responder_requieren_grado_2():
    rec = copy.deepcopy(BASE)
    rec["series_relevantes"] = [{"codigo": "PN01271PM", "grado": 1}]
    assert any("grado 2" in e for e in _errs(rec))


def test_conceptual_requiere_documentos():
    rec = {**copy.deepcopy(CONCEPTUAL), "documentos_relevantes": []}
    assert any("al menos un documento" in e for e in _errs(rec))


def test_cantidades_minimas_y_estratificacion():
    errs = validate_records([BASE], CODIGOS, DOCUMENTOS, check_counts=True, prop_dev=0.3)
    assert any("mínimo" in e for e in errs)


def test_read_jsonl_detecta_json_invalido(tmp_path):
    p = tmp_path / "g.jsonl"
    p.write_text(json.dumps(BASE, ensure_ascii=False) + "\n{no es json\n", encoding="utf-8")
    records, errs = read_jsonl(p)
    assert len(records) == 1 and len(errs) == 1


def test_golden_set_real_es_valido():
    """El archivo real del repositorio pasa el validador completo (si el CSV existe)."""
    import pytest

    from common import catalog_csv_path, eval_path, load_config
    from validate_golden_set import load_catalog_codes, load_corpus_doc_ids

    cfg = load_config()
    gpath = eval_path(cfg["golden_set"]["ruta"])
    if not catalog_csv_path().is_file() or not gpath.is_file():
        pytest.skip("Falta el catálogo CSV o el golden set")
    records, errs = read_jsonl(gpath)
    errs += validate_records(
        records, load_catalog_codes(catalog_csv_path()), load_corpus_doc_ids(),
        check_counts=True, prop_dev=cfg["golden_set"]["proporcion_dev"],
    )
    assert errs == []


# ---------------------------------------------------------------------------
# Golden set v2 (fixtures sintéticos; no se usan textos del conjunto test)
# ---------------------------------------------------------------------------

from validate_golden_set import (  # noqa: E402
    coverage_errors,
    find_near_duplicates,
    normalize_text,
    parse_fecha_catalogo,
    text_similarity,
    validate_v2,
)

CFG_V2 = {
    "prefijo_test": "t2_",
    "minimos_test": {"canonica": 1},
    "umbral_similitud_ratio": 0.80,
    "umbral_similitud_jaccard": 0.70,
    "min_series_distintas_test": 1,
    "fin_minimo_serie": "2023-12",
    "proporcion_min_perfil": 0.0,
}
COBERTURA = {"PN01273PM": ("1950-01", "2025-12"), "PN01271PM": ("1950-01", "2025-12"),
             "PD04722MM": ("2004-01", "2025-12")}


def test_normalize_text_quita_tildes_y_puntuacion():
    assert normalize_text("¿Cómo   está la INFLACIÓN?") == "como esta la inflacion"


def test_casi_duplicados_detecta_parafrasis_superficial():
    a = "¿Cómo evolucionó la inflación en 2024?"
    b = "como evoluciono la inflacion en 2024"
    ratio, jac = text_similarity(a, b)
    assert ratio == 1.0 and jac == 1.0
    assert find_near_duplicates([b], [a], 0.8, 0.7) == [(0, 0, 1.0, 1.0)]
    assert find_near_duplicates(["receta de pan"], [a], 0.8, 0.7) == []
    # dentro de un mismo conjunto, solo pares i < j
    assert [(i, j) for i, j, *_ in find_near_duplicates([a, "x y z", b], None, 0.8, 0.7)] == [(0, 2)]


def test_parse_fecha_catalogo():
    assert parse_fecha_catalogo("Ene-1992", True) == "1992-01"
    assert parse_fecha_catalogo("Dic-2025", False) == "2025-12"
    assert parse_fecha_catalogo("T1-2005", True) == "2005-01"
    assert parse_fecha_catalogo("T4-2025", False) == "2025-12"
    assert parse_fecha_catalogo("2005", True) == "2005-01"
    assert parse_fecha_catalogo("2025", False) == "2025-12"
    assert parse_fecha_catalogo("1997-01-02", True) == "1997-01"
    assert parse_fecha_catalogo("", True) is None


def test_coverage_errors_periodo_fuera_de_la_serie():
    rec = copy.deepcopy(BASE)
    assert coverage_errors(rec, COBERTURA, "2023-12") == []
    rec["periodo_esperado"] = {"desde": "2024-01", "hasta": "2026-03"}
    assert any("posterior al fin" in e for e in coverage_errors(rec, COBERTURA, "2023-12"))
    rec["periodo_esperado"] = None
    vieja = {"PN01273PM": ("1950-01", "2019-12")}
    assert any("no cierra" in e for e in coverage_errors(rec, vieja, "2023-12"))


def _v2_fixture():
    v1 = [BASE, CONCEPTUAL, FUERA]
    dev = [{**copy.deepcopy(r), "split": "dev"} for r in v1]
    nuevo = {**copy.deepcopy(BASE), "id": "t2_can_01", "split": "test",
             "texto": "Tasa de referencia del BCRP durante 2023",
             "series_relevantes": [{"codigo": "PD04722MM", "grado": 2}],
             "periodo_esperado": {"desde": "2023-01", "hasta": "2023-12"}}
    return v1, dev, nuevo


def test_validate_v2_conjunto_valido():
    v1, dev, nuevo = _v2_fixture()
    concep = {**copy.deepcopy(CONCEPTUAL), "id": "t2_con_01", "split": "test",
              "texto": "Para qué sirve el esquema de metas",
              "documentos_relevantes": sorted(DOCUMENTOS)}
    amb_r = {**copy.deepcopy(nuevo), "id": "t2_amb_01", "tipo": "ambigua", "texto": "zzz"}
    amb_a = {**copy.deepcopy(amb_r), "id": "t2_amb_02", "texto": "qqq www",
             "series_relevantes": [], "analisis_esperado": None,
             "comportamiento_esperado": "aclarar", "perfil": "estudiante"}
    test = [nuevo, concep, amb_r, amb_a]
    assert validate_v2(dev + test, v1, CODIGOS, DOCUMENTOS, COBERTURA, CFG_V2) == []
    # Sin ambiguas ni conceptuales: lo señala
    errs = validate_v2(dev + [nuevo], v1, CODIGOS, DOCUMENTOS, COBERTURA, CFG_V2)
    assert any("ambigua" in e for e in errs) and any("nunca citados" in e for e in errs)


def test_validate_v2_detecta_casi_duplicado_y_dev_modificado():
    v1, dev, nuevo = _v2_fixture()
    nuevo["texto"] = "como evoluciono la inflacion en 2024"  # = texto dev normalizado
    dev[0]["perfil"] = "profesional"                         # dev alterado
    errs = validate_v2(dev + [nuevo], v1, CODIGOS, DOCUMENTOS, COBERTURA, CFG_V2)
    assert any("casi duplicado de can_01" in e for e in errs)
    assert any("modificada respecto de v1" in e for e in errs)


def test_validate_v2_prefijo_y_minimos():
    v1, dev, nuevo = _v2_fixture()
    nuevo["id"] = "can_99"
    cfg = {**CFG_V2, "minimos_test": {"canonica": 2}}
    errs = validate_v2(dev + [nuevo], v1, CODIGOS, DOCUMENTOS, COBERTURA, cfg)
    assert any("sin prefijo t2_" in e for e in errs)
    assert any("< mínimo 2" in e for e in errs)


def test_golden_set_v2_real_es_valido():
    """El golden set v2 del repositorio pasa la validación v2 completa (si el CSV existe)."""
    import pytest

    from common import catalog_csv_path, eval_path, load_config
    from validate_golden_set import load_catalog_codes, load_catalog_coverage, load_corpus_doc_ids

    cfg = load_config()
    cfg_v2 = cfg["golden_set_v2"]
    gpath = eval_path(cfg_v2["ruta"])
    if not catalog_csv_path().is_file() or not gpath.is_file():
        pytest.skip("Falta el catálogo CSV o el golden set v2")
    records, errs = read_jsonl(gpath)
    v1, errs_v1 = read_jsonl(eval_path(cfg_v2["ruta_dev_origen"]))
    errs += errs_v1 + validate_v2(
        records, v1, load_catalog_codes(catalog_csv_path()), load_corpus_doc_ids(),
        load_catalog_coverage(catalog_csv_path()), cfg_v2,
    )
    assert errs == []
