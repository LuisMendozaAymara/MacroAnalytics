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
