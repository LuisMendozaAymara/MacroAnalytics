"""Pruebas de las funciones puras de run_porque.py con valores calculados A MANO."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_porque as rp  # noqa: E402

CONTEXTO = (
    "Pregunta: ¿por qué subió la inflación?\nDatos: inflación 8,81 % en junio; mínimo 3,2.\n\n"
    "CONTEXTO DOCUMENTAL (glosario …; cita con [n]):\n"
    "[1] Reporte de Inflación — junio 2022: los precios internacionales de alimentos y combustibles "
    "subieron por la guerra en Ucrania; la inflación alcanzó 8,1 %.\n"
    "[2] Glosario — Inflación subyacente: indicador que excluye alimentos y energía.\n\n"
    "Instrucciones finales."
)


def test_fragmentos_documentales():
    f = rp.fragmentos_documentales(CONTEXTO)
    assert sorted(f) == [1, 2]
    assert f[2].startswith("Glosario")
    assert rp.fragmentos_documentales("sin bloque [1] nada") == {}


def test_fecha_de_fuente_campos_y_titulo():
    assert rp.fecha_de_fuente({"fecha": "2023-03-15"}) == {"desde": "2023-03", "hasta": "2023-03", "origen": "fecha"}
    assert rp.fecha_de_fuente({"title": "Reporte de Inflación de junio de 2022"})["desde"] == "2022-06"
    assert rp.fecha_de_fuente({"ref_id": "ri_2023_09"})["hasta"] == "2023-09"
    t = rp.fecha_de_fuente({"title": "Nota técnica T3 2021"})
    assert (t["desde"], t["hasta"]) == ("2021-07", "2021-09")
    a = rp.fecha_de_fuente({"title": "Informe técnico 2020"})
    assert (a["desde"], a["hasta"]) == ("2020-01", "2020-12")
    r = rp.fecha_de_fuente({"periodo_desde": "2022-01", "periodo_hasta": "2022-06", "title": "x 2019"})
    assert (r["desde"], r["hasta"], r["origen"]) == ("2022-01", "2022-06", "periodo_desde/periodo_hasta")
    assert rp.fecha_de_fuente({"doc_type": "glossary", "ref_id": "inflacion", "title": "Inflación"}) is None


def test_solapa_con_margen():
    per = {"desde": "2022-01", "hasta": "2022-12"}
    assert rp.solapa({"desde": "2023-03", "hasta": "2023-03"}, per, 6) is True    # dentro del margen
    assert rp.solapa({"desde": "2023-07", "hasta": "2023-07"}, per, 6) is False   # 2022-12 + 6 = 2023-06
    assert rp.solapa({"desde": "2021-12", "hasta": "2021-12"}, per, 6) is False   # anterior al periodo
    assert rp.solapa({"desde": "2021-01", "hasta": "2022-01"}, per, 0) is True
    assert rp.solapa(None, per) is None


def test_citas_por_oracion_y_cita_suelta():
    t = "La inflación subió por los alimentos [1]. El indicador excluye energía [2, 1]. Fin. [3]"
    c = rp.citas_por_oracion(t)
    assert [x["numeros"] for x in c] == [[1], [2, 1], [3]]
    assert c[2]["oracion"].startswith("Fin.")    # la cita suelta se une a la oración anterior


def test_soporte_lexico_a_mano():
    # raíces (>=5 letras, 6 car.): precio, intern, alimen, subier → 3 de 4 en el fragmento ("subieron"→"subier" sí)
    s = rp.soporte_lexico("Los precios internacionales de alimentos subieron [1].",
                          "precios internacionales de alimentos y combustibles subieron")
    assert s == 1.0
    s2 = rp.soporte_lexico("Los precios internacionales del cobre cayeron.", "precios internacionales de alimentos")
    assert s2 == 0.5     # precio, intern ∈ fragmento; cobre (5 letras) y cayero no → 2/4
    assert rp.soporte_lexico("y de la [1]", "x") is None


def test_chequeos_deterministas_a_mano():
    item = {"id": "p01", "pregunta": "¿Por qué subió la inflación en 2022?", "periodo": {"desde": "2022-01", "hasta": "2022-12"}}
    g = {"respuesta": ("Los precios internacionales de alimentos y combustibles subieron por la guerra [1]. "
                       "La inflación llegó a 8,8 % [1]. La inflación subyacente excluye alimentos y energía [2]. "
                       "El cobre cayó 15 % [4]."),
         "contexto": CONTEXTO,
         "report_sources": [{"n": 1, "doc_type": "inflation_report", "ref_id": "ri_2022_06",
                             "title": "Reporte de Inflación junio 2022"},
                            {"n": 2, "doc_type": "glossary", "ref_id": "inflacion_subyacente", "title": "Inflación subyacente"}]}
    ch = rp.chequeos_deterministas(g, item, relativa=0.005)
    assert ch["n_citas"] == 4 and ch["n_citas_invalidas"] == 1 and ch["con_citas_validas"] is False
    v = [c["verificada"] for c in ch["citas"]]
    # 1: soporte alto y sin cifras → sí. 2: 8,8 % coincide con 8,81 de los DATOS (tolerancia de 1 decimal) → sí.
    # 3: glosario → sí. 4: cita inválida [4] → no.
    assert v == [True, True, True, False]
    assert ch["n_citas_verificadas"] == 3 and ch["tasa_citas_verificadas"] == 0.75
    assert ch["n_fuentes_con_fecha"] == 1 and ch["n_fuentes_fechadas_que_solapan"] == 1
    assert ch["prop_fuentes_fechadas_que_solapan"] == 1.0
    assert ch["n_cifras"] == 2 and ch["cifras_no_respaldadas"] == ["15 %"]


def test_agregar_chequeos_a_mano():
    f1 = {"con_citas_validas": True, "n_citas": 4, "n_citas_verificadas": 3, "n_citas_invalidas": 0, "n_fuentes": 2,
          "n_fuentes_con_fecha": 1, "n_fuentes_fechadas_que_solapan": 1, "n_cifras": 2, "n_cifras_no_respaldadas": 1}
    f2 = {"con_citas_validas": False, "n_citas": 0, "n_citas_verificadas": 0, "n_citas_invalidas": 0, "n_fuentes": 3,
          "n_fuentes_con_fecha": 0, "n_fuentes_fechadas_que_solapan": 0, "n_cifras": 0, "n_cifras_no_respaldadas": 0}
    ag = rp.agregar_chequeos([f1, f2])
    assert ag["prop_informes_con_citas_validas"] == 0.5
    assert ag["tasa_citas_verificadas_global"] == 0.75
    assert ag["prop_fuentes_fechadas_que_solapan_global"] == 1.0
    assert ag["cifras_no_respaldadas_media"] == 0.5


def test_porque_v1_congelado_y_valido():
    m = rp.verificar_congelado()
    items = rp.cargar_items()
    assert m["n_items"] == len(items) == 42
    inf = rp.validar(items)
    assert inf["errores"] == []
    assert max(inf["por_perfil"].values()) - min(inf["por_perfil"].values()) <= 1
    assert all(v < 0.70 for v in inf["similitud_maxima"].values())
