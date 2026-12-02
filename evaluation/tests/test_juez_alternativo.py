"""Pruebas de evaluation/juez_alternativo.py sin llamar a ninguna API.

La prueba central usa un "juez 2" falso que devuelve exactamente los juicios guardados del
juez 1: el script debe dar acuerdo perfecto y reproducir las p de la medición final
(fidelidad p = 0,005 y p de Holm = 0,015; prudencia p de Holm = 0,007).
"""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import common  # noqa: E402
import juez_alternativo as ja  # noqa: E402
from common import DiskCache, eval_path  # noqa: E402
from run_oe3 import COND_A, COND_B, CRITERIOS, mensaje_juez, validar_juicio  # noqa: E402

RESULTADO = eval_path(*ja.RESULTADO_DEFECTO.split("/"))
pytestmark = pytest.mark.skipif(not RESULTADO.exists(), reason="falta el resultado OE3 de la medición final")


class JuezFalso:
    proveedor = "falso"
    modelo = "eco-juez-1"

    def __init__(self, respuestas, fin="end_turn", costo=0.001):
        self.respuestas = respuestas  # mensaje de usuario -> texto devuelto
        self.fin, self.costo, self.llamadas = fin, costo, 0

    def parametros(self):
        return {"proveedor": self.proveedor, "modelo": self.modelo, "fin": self.fin}

    def llamar(self, system, usuario):
        self.llamadas += 1
        return ja.Respuesta(texto=self.respuestas(usuario), modelo=self.modelo, fin=self.fin,
                            tokens_entrada=1, tokens_salida=1, costo_usd=self.costo)


@pytest.fixture(scope="module")
def entrada():
    return ja.cargar_entrada(RESULTADO, eval_path(*ja.GOLDEN_DEFECTO.split("/")))


@pytest.fixture
def guardado(monkeypatch):
    capturado = {}

    def falso_save(nombre, datos, *, prov=None, rows=None):
        capturado.update(nombre=nombre, datos=datos, prov=prov, rows=rows)
        return {"json": Path("no_escrito.json")}

    monkeypatch.setattr(common, "save_results", falso_save)
    monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: None)  # no escribir el .md
    return capturado


def _eco(entrada):
    """Juez falso que responde con el juicio guardado del juez 1 para cada mensaje."""
    payload = json.loads(RESULTADO.read_text(encoding="utf-8"))["resultados"]
    por_mensaje = {}
    for j in payload["juicios"]:
        k = (j["id"], j["condicion"])
        if j["evaluado"] and k in entrada["gens"]:
            por_mensaje[mensaje_juez(entrada["items"][k[0]], entrada["gens"][k])] = json.dumps(j["juicio"])
    return por_mensaje.__getitem__


def test_eco_del_juez1_da_acuerdo_perfecto_y_replica_las_p(entrada, guardado, tmp_path):
    juez = JuezFalso(_eco(entrada))
    assert ja.main([], juez=juez, cache=DiskCache("t", directory=tmp_path)) == 0
    an = guardado["datos"]["analisis"]
    for c in CRITERIOS:
        a = an["acuerdo_global"][c]
        assert a["n"] == 60
        assert a["acuerdo_exacto"] == 1.0
        assert a["diferencia_media_juez2_menos_juez1"] == 0
    rep = an["replica_juez2"][f"{COND_A}_vs_{COND_B}"]
    assert rep["fidelidad"]["wilcoxon"]["p_valor"] == pytest.approx(0.006915320405171572)
    assert rep["fidelidad"]["p_holm"] == pytest.approx(0.0277, abs=1e-3)
    assert rep["prudencia"]["p_holm"] == pytest.approx(0.0639, abs=1e-3)
    assert rep["fidelidad"]["media_A"] == pytest.approx(4.667, abs=1e-3)
    assert rep["fidelidad"]["media_B"] == pytest.approx(4.033, abs=1e-3)
    assert juez.llamadas == 60


def test_cache_evita_volver_a_gastar(entrada, guardado, tmp_path):
    cache = DiskCache("t", directory=tmp_path)
    ja.main(["--limite", "5"], juez=JuezFalso(_eco(entrada)), cache=cache)
    segundo = JuezFalso(_eco(entrada))
    ja.main(["--limite", "5"], juez=segundo, cache=cache)
    assert segundo.llamadas == 0


def test_negativa_no_se_imputa_ni_se_reintenta(entrada, guardado, tmp_path):
    juez = JuezFalso(lambda u: "", fin="refusal")
    ja.main(["--limite", "3"], juez=juez, cache=DiskCache("t", directory=tmp_path))
    js = guardado["datos"]["juicios"]
    assert len(js) == 3 and not any(j["evaluado"] for j in js)
    assert juez.llamadas == 3
    assert guardado["datos"]["analisis"]["acuerdo_global"]["fidelidad"]["n"] == 0


def test_json_invalido_se_reintenta_una_vez(entrada, guardado, tmp_path):
    juez = JuezFalso(lambda u: "{no es json")
    ja.main(["--limite", "2"], juez=juez, cache=DiskCache("t", directory=tmp_path))
    assert juez.llamadas == 4
    assert all(len(j["intentos"]) == 2 for j in guardado["datos"]["juicios"])


def test_presupuesto_corta_la_corrida(entrada, guardado, tmp_path):
    juez = JuezFalso(_eco(entrada), costo=1.0)
    rc = ja.main(["--presupuesto", "2.5"], juez=juez, cache=DiskCache("t", directory=tmp_path))
    assert rc == 1
    assert juez.llamadas == 3
    assert guardado["datos"]["error"].startswith("PresupuestoAgotado")


def test_cuota_agotada_guarda_lo_avanzado_y_se_reanuda(entrada, guardado, tmp_path):
    eco = _eco(entrada)

    class JuezConCuota(JuezFalso):
        def llamar(self, system, usuario):
            if self.llamadas >= 4:
                raise ja.CuotaAgotada("429 cuota diaria")
            return super().llamar(system, usuario)

    cache = DiskCache("t", directory=tmp_path)
    rc = ja.main([], juez=JuezConCuota(eco), cache=cache)
    assert rc == 1
    assert guardado["datos"]["error"].startswith("CuotaAgotada")
    assert guardado["datos"]["meta"]["juzgadas"] == 4 and guardado["datos"]["meta"]["pendientes"] == 56
    segundo = JuezFalso(eco)  # "al día siguiente": continúa sin repetir las 4 ya juzgadas
    assert ja.main([], juez=segundo, cache=cache) == 0
    assert segundo.llamadas == 56


def test_orden_es_reproducible(entrada):
    conds = [COND_A, COND_B]
    assert ja.tareas(entrada, conds, 42) == ja.tareas(entrada, conds, 42)
    assert ja.tareas(entrada, conds, 42) != sorted(ja.tareas(entrada, conds, 42))


def test_esquema_coincide_con_la_validacion():
    ejemplo = {c: {"razonamiento": "ok", "puntaje": 4} for c in CRITERIOS}
    ejemplo["cifras_no_respaldadas"] = []
    assert validar_juicio(ejemplo) is None
    assert set(ja.ESQUEMA_JUICIO["required"]) == set(ejemplo)
    assert ja.ESQUEMA_JUICIO["properties"]["fidelidad"]["properties"]["puntaje"]["enum"] == [1, 2, 3, 4, 5]


def test_compatible_no_acepta_openai(monkeypatch):
    monkeypatch.setenv("CLAVE_PRUEBA", "x")
    with pytest.raises(SystemExit):
        ja.JuezCompatible("m", "https://api.openai.com/v1", "CLAVE_PRUEBA", (1.0, 1.0))


def test_gemini_por_defecto_es_flash_gratuito_sin_seed(monkeypatch):
    monkeypatch.setenv("CLAVE_PRUEBA", "x")
    juez = ja.crear_juez(ja._args(["--env-clave", "CLAVE_PRUEBA"]))
    p = juez.parametros()
    assert (p["proveedor"], p["modelo"], p["base_url"]) == ("gemini", "gemini-3.6-flash", ja.GEMINI_BASE_URL)
    assert "seed" not in p and p["reasoning_effort"] == "high"
    assert juez._formato()["json_schema"]["schema"] is ja.ESQUEMA_JUICIO


def test_gemini_sin_clave_avisa(monkeypatch):
    monkeypatch.delenv("CLAVE_INEXISTENTE", raising=False)
    with pytest.raises(SystemExit, match="CLAVE_INEXISTENTE"):
        ja.crear_juez(ja._args(["--env-clave", "CLAVE_INEXISTENTE"]))
