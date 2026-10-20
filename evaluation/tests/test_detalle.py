"""Pruebas de las funciones puras de run_detalle.py con valores calculados A MANO."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from run_detalle import evaluar_item, holm, mcnemar_exacto, periodo_correcto  # noqa: E402


def test_periodo_mensual_exacto_y_tolerancia():
    per = {"desde": "2023-01", "hasta": "2023-12", "tolerancia_meses": 0, "granularidad": "mes"}
    assert periodo_correcto(per, "2023-01", "2023-12") is True
    assert periodo_correcto(per, "2023-01-01", "2023-12-31") is True      # solo cuenta AAAA-MM
    assert periodo_correcto(per, "2023-02", "2023-12") is False
    per1 = dict(per, tolerancia_meses=1)
    assert periodo_correcto(per1, "2022-12", "2024-01") is True           # ±1 mes en cada extremo
    assert periodo_correcto(per1, "2022-11", "2023-12") is False
    assert periodo_correcto(per, None, "2023-12") is False
    assert periodo_correcto(None, "2023-01", "2023-12") is None


def test_periodo_granularidad_anual():
    per = {"desde": "2022-01", "hasta": "2022-12", "tolerancia_meses": 0, "granularidad": "anio"}
    assert periodo_correcto(per, "2022-01", "2022-01") is True
    assert periodo_correcto(per, "2021-12", "2022-12") is False


def _item(**kw):
    base = {"id": "x", "nivel": "N6", "relevantes": [["A1", "A2"], ["B1"]],
            "principal_aceptable": ["A1", "B1"], "periodo_esperado": None,
            "tipo_esperado": "comparison", "n_series_min": 2}
    base.update(kw)
    return base


def test_evaluar_item_n6_cobertura_y_principal():
    rec = {"resultado": "respondida", "plan_ejecutado": {"series": ["A2", "B1", "Z9"], "analysis_type": "comparison"},
           "n_vistas": 5, "respuesta_meta": {"series_codes": ["A2", "B1"]}, "n_vistas_relacionales": 2}
    f = evaluar_item(_item(), rec)
    assert f["acierto_serie"] is True
    assert f["acierto_principal"] is False          # A2 es relevante pero no principal
    assert f["cobertura_multiserie"] is True         # A2 cubre el grupo 1 y B1 el grupo 2
    assert f["n_relevantes_en_plan"] == 2 and f["series_suficientes"] is True
    assert f["tipo_correcto"] is True and f["vistas_3_6"] is True
    assert f["relacionales_si_2_series"] is True
    assert f["periodo_correcto"] is None


def test_evaluar_item_aclaracion_cuenta_como_fallo():
    rec = {"resultado": "aclaracion", "plan_ejecutado": None, "n_vistas": 0, "respuesta_meta": {}}
    f = evaluar_item(_item(nivel="N2", relevantes=["A1"], principal_aceptable=["A1"], n_series_min=1,
                           tipo_esperado=["evolution", "variation"]), rec)
    assert f["acierto_serie"] is False and f["acierto_principal"] is False
    assert f["cobertura_multiserie"] is None and f["series_suficientes"] is None
    assert f["tipo_correcto"] is False and f["vistas_3_6"] is False
    assert f["relacionales_si_2_series"] is None


def test_mcnemar_exacto_a_mano():
    # b=0, c=5: p = 2 * 0,5^5 = 0,0625
    assert mcnemar_exacto(0, 5) == pytest.approx(0.0625)
    # b=1, c=1: p = 1
    assert mcnemar_exacto(1, 1) == pytest.approx(1.0)
    assert mcnemar_exacto(0, 0) is None


def test_holm_a_mano():
    # p ordenados 0,01 (×3=0,03), 0,02 (×2=0,04), 0,04 (×1=0,04, monótono)
    adj = holm({"a": 0.04, "b": 0.01, "c": 0.02, "d": None})
    assert adj["b"] == pytest.approx(0.03)
    assert adj["c"] == pytest.approx(0.04)
    assert adj["a"] == pytest.approx(0.04)
    assert adj["d"] is None


# --- Instrumento 2: «no verificable» ----------------------------------------------------------

from run_detalle import clasificar_cifras  # noqa: E402


def _g(correcta, api):
    return {"correcta": correcta, "api": api, "chart_type": "line", "codigo": "X", "fecha": "2024-01",
            "origen": "valor_graficado", "mostrado": 1.0, "causa_probable": None}


def _d(correcta, api, ranura="first"):
    return {"correcta": correcta, "api_recalculado": api, "ranura": ranura, "chart_type": "line",
            "codigo": "X", "plantilla": "evolucion", "mostrado": "1.00"}


def test_sin_verdad_es_no_verificable_en_instrumento_2():
    graf = [_g(True, 1.0), _g(False, 2.0), _g(False, None), _g(False, None)]
    descs = [_d(True, 1.0), _d(False, None), _d(False, None, "no_reconocida")]
    v1 = clasificar_cifras(graf, descs, instrumento=1)
    assert v1["cifras_graficadas"] == {"n": 4, "incorrectas": 3}
    assert v1["ranuras_descripcion"] == {"n": 3, "incorrectas": 2, "no_reconocidas": 1}
    v2 = clasificar_cifras(graf, descs, instrumento=2)
    assert v2["cifras_graficadas"] == {"n": 2, "incorrectas": 1, "no_verificables": 2, "n_mostradas": 4}
    assert v2["ranuras_descripcion"] == {"n": 1, "incorrectas": 0, "no_verificables": 2,
                                         "no_reconocidas": 1, "n_mostradas": 3}
    motivos = [e["motivo"] for e in v2["ejemplos_no_verificables"]]
    assert motivos == ["sin_dato_api", "sin_dato_api", "sin_verdad_api", "plantilla_no_reconocida"]


def test_solo_no_verificables_no_aplica():
    rec = {"resultado": "respondida", "plan_ejecutado": {"series": ["A1"]}, "n_vistas": 3,
           "respuesta_meta": {"series_codes": ["A1"]},
           "verificacion": {"estado": "ok", **clasificar_cifras([_g(False, None)], [], instrumento=2)}}
    f = evaluar_item(_item(nivel="N5", relevantes=["A1"], principal_aceptable=["A1"], n_series_min=1,
                           tipo_esperado=None), rec)
    assert f["sin_errores_numericos"] is None     # 0 verificables: ni acierto ni error


# --- Subgrupo «periodo depende de conocimiento» (detalle_v3) ----------------------------------

import json  # noqa: E402

import validar_detalle as vd  # noqa: E402
from run_detalle import (agregar_conocimiento, aclaracion_pide_fechas, banderas_conocimiento,  # noqa: E402
                         comparar_conocimiento, markdown_comparacion, markdown_resumen)

RESULTADOS = Path(__file__).resolve().parents[1] / "results"


def test_aclaracion_pide_fechas_texto_y_opciones():
    assert aclaracion_pide_fechas({"resultado": "respondida"}) is None
    por_texto = {"resultado": "aclaracion", "aclaracion": {"pregunta": "¿Qué periodo te interesa?"}}
    assert aclaracion_pide_fechas(por_texto) == {"pide": True, "criterio": "texto"}
    # Mismas series, dos rangos de fechas distintos → pide el periodo aunque el texto no lo diga.
    por_opciones = {"resultado": "aclaracion", "aclaracion": {"pregunta": "¿Cuál prefieres?"},
                    "planificador": {"opciones": [
                        {"series": ["A1"], "date_from": "2018-03", "date_to": "2020-11"},
                        {"series": ["A1"], "date_from": "2016-07", "date_to": "2018-03"}]}}
    assert aclaracion_pide_fechas(por_opciones) == {"pide": True, "criterio": "opciones_por_periodo"}
    # Elegir entre series distintas no es pedir fechas.
    por_series = {"resultado": "aclaracion", "aclaracion": {"pregunta": "¿Cuál indicador?"},
                  "planificador": {"opciones": [
                      {"series": ["A1"], "date_from": "2021-01", "date_to": "2025-12"},
                      {"series": ["B1"], "date_from": "2020-01", "date_to": "2025-12"}]}}
    assert aclaracion_pide_fechas(por_series) == {"pide": False, "criterio": None}


def _item_c(**kw):
    base = {"id": "k1", "nivel": "N3", "relevantes": ["A1"], "principal_aceptable": ["A1"],
            "periodo_esperado": {"desde": "2018-03", "hasta": "2020-11", "tolerancia_meses": 1,
                                 "granularidad": "mes"},
            "tipo_esperado": None, "n_series_min": 1, "periodo_depende_de_conocimiento": True}
    base.update(kw)
    return base


def test_banderas_conocimiento_solo_items_marcados():
    rec = {"resultado": "respondida", "plan_ejecutado": {"series": ["A1"], "date_from": "2018-04",
                                                         "date_to": "2020-11"}, "n_vistas": 3}
    it = _item_c()
    rec["banderas"] = evaluar_item(it, rec)
    c = banderas_conocimiento(it, rec)
    assert c["respondida"] is True and c["aclaracion"] is False and c["aclaracion_pide_fechas"] is False
    assert c["periodo_correcto"] is True and c["periodo_etiquetado"] is True
    assert c["periodo_plan"] == "2018-04→2020-11"
    sin_marca = {k: v for k, v in it.items() if k != "periodo_depende_de_conocimiento"}
    assert banderas_conocimiento(sin_marca, rec) is None


def test_agregar_conocimiento_a_mano():
    def reg(i, res, per_ok, etiq, pide=False, nivel="N3"):
        return {"id": i, "nivel": nivel, "resultado": res, "banderas": {"periodo_correcto": per_ok},
                "conocimiento": {"respondida": res == "respondida", "aclaracion": res == "aclaracion",
                                 "aclaracion_pide_fechas": pide, "criterio_aclaracion": None,
                                 "periodo_correcto": per_ok, "periodo_etiquetado": etiq, "periodo_plan": None}}
    regs = [reg("k1", "respondida", True, True), reg("k2", "respondida", False, True),
            reg("k3", "aclaracion", False, True, pide=True), reg("k4", "respondida", None, False, nivel="N6"),
            {"id": "r1", "nivel": "N3", "resultado": "respondida", "banderas": {"periodo_correcto": True}},
            {"id": "r2", "nivel": "N2", "resultado": "respondida", "banderas": {"periodo_correcto": None}}]
    ag = agregar_conocimiento(regs, reps=200, seed=1)
    assert ag["n"] == 4 and ag["por_nivel"]["N3"] == 3 and ag["por_nivel"]["N6"] == 1
    assert (ag["respondida"]["aciertos"], ag["respondida"]["n_aplicable"]) == (3, 4)
    assert (ag["aclaracion_pide_fechas"]["aciertos"], ag["aclaracion_pide_fechas"]["n_aplicable"]) == (1, 4)
    assert (ag["periodo_correcto"]["aciertos"], ag["periodo_correcto"]["n_aplicable"]) == (1, 3)  # k4 sin periodo
    assert ag["sin_periodo_etiquetado"]["ids"] == ["k4"]
    assert (ag["control_resto_periodo_correcto"]["aciertos"],
            ag["control_resto_periodo_correcto"]["n_aplicable"]) == (1, 1)
    assert agregar_conocimiento([r for r in regs if "conocimiento" not in r], reps=10, seed=1) is None
    # Comparación pareada del subgrupo: k2 mejora el periodo en B.
    rb = {r["id"]: json.loads(json.dumps(r)) for r in regs}
    rb["k2"]["conocimiento"]["periodo_correcto"] = True
    cmp_ = comparar_conocimiento({r["id"]: r for r in regs}, rb, sorted(rb))
    assert cmp_["n"] == 4 and cmp_["binarias"]["periodo_correcto"]["ids_mejora"] == ["k2"]
    assert cmp_["binarias"]["periodo_correcto"]["mejora"] == 1


def test_corridas_v1_v2_guardadas_se_reproducen_sin_subgrupo():
    """Las corridas guardadas de detalle_v1/v2 no tienen el subgrupo y su markdown se regenera igual."""
    nombres = ["detalle_v2_despues_20261018-012026_06e0f2a", "detalle_v2_antes_20261018-004247_2357779",
               "detalle_v1_despues_reverificado_20261018-002839_e32dda0"]
    for n in nombres:
        p = RESULTADOS / f"{n}.json"
        doc = json.loads(p.read_text(encoding="utf-8"))
        assert "subgrupo_conocimiento" not in doc["resultados"]
        assert agregar_conocimiento(doc["resultados"]["registros"], reps=10, seed=1) is None
        assert markdown_resumen(doc, p.name) == p.with_suffix(".md").read_text(encoding="utf-8")
    p = RESULTADOS / "detalle_v2_comparacion_antes_vs_despues_20261018-012036_06e0f2a.json"
    data = json.loads(p.read_text(encoding="utf-8"))["resultados"]
    assert markdown_comparacion(data) == p.with_suffix(".md").read_text(encoding="utf-8")


def test_detalle_v3_congelado_y_subgrupo_valido():
    set_path, manifest = vd.rutas_conjunto("detalle_v3")
    m = vd.verificar_congelado(set_path, manifest)
    items = vd.cargar_conjunto(set_path)
    assert m["n_items"] == len(items) == 90
    conoc = [i for i in items if i.get("periodo_depende_de_conocimiento") is True]
    assert len(conoc) >= 8 and all(str(i.get("fuente_periodo") or "").strip() for i in conoc)
    assert {i["nivel"] for i in conoc} >= {"N1", "N3", "N4", "N5", "N6"}


def test_validador_exige_fuente_periodo_en_subgrupo():
    it = {"id": "x9", "nivel": "N3", "pregunta": "Inflación de prueba xq durante el mandato ficticio zz",
          "relevantes": ["PN01273PM"], "principal_aceptable": ["PN01273PM"],
          "periodo_esperado": {"desde": "2018-03", "hasta": "2020-11", "tolerancia_meses": 1,
                               "granularidad": "mes", "relativo": False},
          "tipo_esperado": "evolution", "n_series_min": 1, "nota": "", "periodo_depende_de_conocimiento": True}
    errores = vd.validar([it], "detalle_v1")["errores"]
    assert any("fuente_periodo" in e for e in errores)
    ok = dict(it, fuente_periodo="fuente de prueba")
    assert not any("fuente_periodo" in e for e in vd.validar([ok], "detalle_v1")["errores"])
    malo = dict(ok, periodo_depende_de_conocimiento="si")
    assert any("debe ser true" in e for e in vd.validar([malo], "detalle_v1")["errores"])


# ---------------------------------------------------------------------------
# detalle_v4: subgrupo «pregunta simple», medidor de OpenAI y caché de periodos aislada
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402
import types  # noqa: E402

from run_detalle import (MedidorOpenAI, agregar_simple, banderas_simple, costo_estimado,  # noqa: E402
                         envolver_cliente, instalar_cache_periodos)

PRECIOS = {"gpt-4o-mini": {"entrada": 0.15, "salida": 0.60}, "gpt-4o": {"entrada": 2.50, "salida": 10.00},
           "text-embedding-3-small": {"entrada": 0.02, "salida": 0.0}}


def test_detalle_v4_congelado_subgrupos_validos():
    set_path, manifest = vd.rutas_conjunto("detalle_v4")
    m = vd.verificar_congelado(set_path, manifest)
    items = vd.cargar_conjunto(set_path)
    assert m["n_items"] == len(items) == 90
    assert all(sum(1 for i in items if i["nivel"] == n) == 15 for n in vd.NIVELES)
    conoc = [i for i in items if i.get("periodo_depende_de_conocimiento") is True]
    assert len(conoc) >= 12 and all(i["periodo_esperado"] and str(i.get("fuente_periodo") or "").strip()
                                    for i in conoc)
    assert not any("actual presidente" in i["pregunta"].lower() for i in items)
    simples = [i for i in items if i.get("pregunta_simple") is True]
    assert len(simples) == 20 and {i["nivel"] for i in simples} == {"N2", "N3", "N4", "N5"}
    assert vd.validar(items, "detalle_v4")["errores"] == []


def test_banderas_y_agregado_simple_a_mano():
    it = {"pregunta_simple": True}
    r1 = {"id": "a", "nivel": "N2", "resultado": "aclaracion",
          "banderas": {"acierto_serie": False, "acierto_principal": False}}
    r2 = {"id": "b", "nivel": "N3", "resultado": "respondida",
          "banderas": {"acierto_serie": True, "acierto_principal": False}}
    assert banderas_simple({}, r1) is None
    r1["simple"], r2["simple"] = banderas_simple(it, r1), banderas_simple(it, r2)
    r3 = {"id": "c", "nivel": "N4", "resultado": "respondida",
          "banderas": {"acierto_serie": True, "acierto_principal": True}}
    r4 = {"id": "d", "nivel": "N6", "resultado": "aclaracion",
          "banderas": {"acierto_serie": False, "acierto_principal": False}}
    ag = agregar_simple([r1, r2, r3, r4], 200, 42)
    assert ag["n"] == 2 and ag["aclaracion"]["aciertos"] == 1 and ag["respondida"]["tasa"] == 0.5
    assert ag["acierto_serie"]["aciertos"] == 1 and ag["acierto_principal"]["aciertos"] == 0
    assert ag["control_resto_n2_n5"]["n"] == 1          # r4 es N6: fuera del control
    assert ag["control_resto_n2_n5"]["aclaracion"]["aciertos"] == 0
    assert agregar_simple([r3, r4], 200, 42) is None


def test_costo_estimado_a_mano():
    estado = {"por_modelo": {
        "gpt-4o-mini-2024-07-18": {"llamadas": 3, "tokens_entrada": 1_000_000, "tokens_salida": 100_000},
        "text-embedding-3-small": {"llamadas": 2, "tokens_entrada": 500_000, "tokens_salida": 0},
        "modelo-raro": {"llamadas": 1, "tokens_entrada": 1_000, "tokens_salida": 0}},
        "busquedas_web": {"gpt-4o-mini-2024-07-18": 2}}
    c = costo_estimado(estado, PRECIOS)
    mini = c["por_modelo"]["gpt-4o-mini-2024-07-18"]
    # 1e6*0.15/1e6 + 1e5*0.60/1e6 = 0.15 + 0.06 = 0.21; bloque 2*8000*0.15/1e6 = 0.0024
    assert mini["precio_de"] == "gpt-4o-mini" and mini["usd_tokens"] == pytest.approx(0.21)
    assert mini["usd_bloque_busqueda"] == pytest.approx(0.0024)
    assert mini["usd_central"] == pytest.approx(0.21 + 0.0024 + 0.02)
    assert mini["usd_cota_superior"] == pytest.approx(0.21 + 0.0024 + 0.05)
    assert c["por_modelo"]["text-embedding-3-small"]["usd_central"] == pytest.approx(0.01)
    assert c["modelos_sin_precio"] == ["modelo-raro"]       # valorado con el más caro (gpt-4o): 0.0025
    assert c["usd_estimado_central"] == pytest.approx(0.2324 + 0.01 + 0.0025)


def test_envolver_cliente_registra_uso_y_busquedas():
    class Recurso:
        def __init__(self, resp):
            self.resp = resp

        async def create(self, *a, **k):
            return self.resp

    u_chat = types.SimpleNamespace(prompt_tokens=10, completion_tokens=5)
    u_resp = types.SimpleNamespace(input_tokens=7, output_tokens=3)
    salida = [types.SimpleNamespace(type="web_search_call"), types.SimpleNamespace(type="message")]
    cliente = types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=Recurso(types.SimpleNamespace(model="gpt-4o-mini", usage=u_chat))),
        responses=Recurso(types.SimpleNamespace(model="gpt-4o-mini", usage=u_resp, output=salida)),
        embeddings=Recurso(types.SimpleNamespace(model="text-embedding-3-small",
                                                 usage=types.SimpleNamespace(prompt_tokens=4))))
    med = MedidorOpenAI()
    for _ in range(3):              # el backend reutiliza el cliente (lru_cache): envolver es idempotente
        envolver_cliente(cliente, med)

    async def llamar():
        await cliente.chat.completions.create(model="x")
        await cliente.responses.create(model="x")
        await cliente.embeddings.create(model="x")

    asyncio.run(llamar())
    e = med.estado()
    assert e["por_modelo"]["gpt-4o-mini"]["tokens_entrada"] == 17
    assert e["por_modelo"]["gpt-4o-mini"]["tokens_salida"] == 8
    assert e["por_modelo"]["gpt-4o-mini"]["llamadas"] == 2
    assert e["busquedas_web"] == {"gpt-4o-mini": 1}
    assert e["por_modelo"]["text-embedding-3-small"]["tokens_entrada"] == 4


def test_cache_periodos_aislada_no_toca_la_persistente():
    persistente = {"durante el gobierno de x": {"expression": "durante el gobierno de x"}}
    llamadas = {"persistente": 0}

    class Periodo:
        def __init__(self, expression, date_from="2001-07", date_to="2006-07", ongoing=False, method="web"):
            self.expression, self.date_from, self.date_to = expression, date_from, date_to
            self.ongoing, self.method, self.label, self.sources, self.resolved_at = ongoing, method, "", [], ""

        def to_dict(self):
            return dict(self.__dict__)

        @classmethod
        def from_dict(cls, d):
            return cls(d["expression"], d["date_from"], d["date_to"], d["ongoing"], d["method"])

    temporal = types.SimpleNamespace(ResolvedPeriod=Periodo, cache_key=lambda e: e.lower().strip(),
                                     current_month=lambda: "2026-10")

    async def cache_get(expression):
        llamadas["persistente"] += 1
        return Periodo(expression, method="cache") if expression in persistente else None

    async def cache_put(period):
        persistente[period.expression] = period.to_dict()

    async def resolve_entity_period(expression, query_text="", *, llm_available=None):
        hit = await temporal.cache_get(expression)
        if hit is not None:
            hit.method = "cache"
            return hit, {}
        per = Periodo(expression)
        await temporal.cache_put(per)
        return per, {"total_tokens": 9}

    temporal.cache_get, temporal.cache_put = cache_get, cache_put
    temporal.resolve_entity_period = resolve_entity_period
    registro, stats = [], {"consultas": 0, "aciertos": 0, "escrituras": 0}
    desc = instalar_cache_periodos(temporal, "aislada", registro, stats)
    assert desc.startswith("aislada")

    async def correr():
        a = await temporal.resolve_entity_period("durante el gobierno de x", "q")   # está en la persistente
        b = await temporal.resolve_entity_period("durante el gobierno de x", "q")   # ahora en memoria
        return a, b

    (a, _), (b, _) = asyncio.run(correr())
    assert llamadas["persistente"] == 0                      # la caché persistente no se consultó
    assert a.method == "web" and b.method == "cache"
    assert stats == {"consultas": 2, "aciertos": 1, "escrituras": 1}
    assert len(persistente) == 1                             # ni se escribió en la persistente
    assert [r["metodo"] for r in registro] == ["web", "cache"] and registro[0]["tokens"] == 9


# ---------------------------------------------------------------------------
# detalle_v5: N6 con orden explícito (grupos ordenados) y conjunto congelado
# ---------------------------------------------------------------------------

from run_detalle import agregar_orden, banderas_orden  # noqa: E402


def test_banderas_orden_a_mano():
    it = {"orden_explicito": True, "relevantes": [["A1", "A2"], ["B1"], ["C1"]]}
    def rec(series, res="respondida"):
        return {"resultado": res, "plan_ejecutado": {"series": series}}
    assert banderas_orden({"relevantes": [["A1"], ["B1"]]}, rec(["A1"])) is None     # sin la marca
    o = banderas_orden(it, rec(["A2", "X", "B1", "C1"]))
    assert o["posiciones"] == [0, 2, 3] and o["orden_correcto"] and o["primera_es_primero"] and o["cobertura"]
    o = banderas_orden(it, rec(["B1", "A1", "C1"]))
    assert o["posiciones"] == [1, 0, 2] and o["cobertura"] and not o["orden_correcto"]
    assert not o["primera_es_primero"]
    o = banderas_orden(it, rec(["A1", "C1"]))                                        # falta B
    assert o["posiciones"] == [0, None, 1] and not o["cobertura"] and not o["orden_correcto"]
    o = banderas_orden(it, rec([], "aclaracion"))
    assert o["posiciones"] == [None, None, None] and not o["respondida"] and not o["primera_es_primero"]
    o = banderas_orden(it, rec(["A1", "A1", "B1", "C1"]))                             # duplicados no cuentan
    assert o["posiciones"] == [0, 1, 2] and o["orden_correcto"] and o["n_grupos"] == 3


def test_agregado_orden_a_mano():
    it2 = {"orden_explicito": True, "relevantes": [["A"], ["B"]]}
    it3 = {"orden_explicito": True, "relevantes": [["A"], ["B"], ["C"]]}
    regs = []
    for iid, it, series in (("x", it2, ["A", "B"]), ("y", it2, ["B", "A"]), ("z", it3, ["A", "B", "C"])):
        r = {"id": iid, "resultado": "respondida", "plan_ejecutado": {"series": series},
             "banderas": {"acierto_principal": series[0] == "A"}}
        r["orden"] = banderas_orden(it, r)
        regs.append(r)
    ag = agregar_orden(regs + [{"id": "w", "resultado": "respondida"}], 200, 42)
    assert ag["n"] == 3 and ag["orden_correcto"]["aciertos"] == 2 and ag["cobertura"]["aciertos"] == 3
    assert ag["primera_es_primero"]["aciertos"] == 2 and ag["acierto_principal"]["aciertos"] == 2
    assert ag["por_n_grupos"]["2"]["n"] == 2 and ag["por_n_grupos"]["2"]["orden_correcto"]["aciertos"] == 1
    assert ag["por_n_grupos"]["3"]["n"] == 1 and ag["por_n_grupos"]["3"]["orden_correcto"]["aciertos"] == 1
    assert agregar_orden([{"id": "w"}], 200, 42) is None


def test_validador_orden_explicito():
    base = {"id": "t6", "nivel": "N6", "pregunta": "Primero el oro y luego la plata, en ese orden xyz",
            "relevantes": [["PN01654XM"], ["PN01655XM"]], "principal_aceptable": ["PN01654XM"],
            "periodo_esperado": None, "tipo_esperado": "comparison", "n_series_min": 2, "nota": "",
            "orden_explicito": True}
    assert not [e for e in vd.validar([base], "detalle_v1")["errores"] if "orden" in e]
    malo = dict(base, principal_aceptable=["PN01655XM"])
    assert any("fuera del primer grupo" in e for e in vd.validar([malo], "detalle_v1")["errores"])
    malo = dict(base, relevantes=[["PN01654XM"], ["PN01654XM", "PN01655XM"]])
    assert any("repetidos entre grupos" in e for e in vd.validar([malo], "detalle_v1")["errores"])
    malo = dict(base, nivel="N5", relevantes=["PN01654XM"], n_series_min=1)
    assert any("solo aplica a N6" in e for e in vd.validar([malo], "detalle_v1")["errores"])


def test_detalle_v5_congelado_subgrupos_validos():
    set_path, manifest = vd.rutas_conjunto("detalle_v5")
    m = vd.verificar_congelado(set_path, manifest)
    items = vd.cargar_conjunto(set_path)
    assert m["n_items"] == len(items) == 120 and m["estado"].startswith("conjunto de prueba (held-out) v5")
    assert all(sum(1 for i in items if i["nivel"] == n) == 20 for n in vd.NIVELES)
    conoc = [i for i in items if i.get("periodo_depende_de_conocimiento") is True]
    assert len(conoc) >= 15 and all(i["periodo_esperado"] and str(i.get("fuente_periodo") or "").strip()
                                    for i in conoc)
    assert all(i["periodo_esperado"]["desde"] < "2025-01" for i in conoc)     # hechos anteriores a 2025
    assert not any("actual presidente" in i["pregunta"].lower() for i in items)
    simples = [i for i in items if i.get("pregunta_simple") is True]
    assert len(simples) >= 30 and {i["nivel"] for i in simples} == {"N2", "N3", "N4", "N5"}
    n6 = [i for i in items if i["nivel"] == "N6"]
    assert all(i.get("orden_explicito") is True for i in n6)
    assert sorted(len(i["relevantes"]) for i in n6).count(2) >= 1 and any(len(i["relevantes"]) == 3 for i in n6)
    assert all(set(i["principal_aceptable"]) <= set(i["relevantes"][0]) for i in n6)
    inf = vd.validar(items, "detalle_v5")
    assert inf["errores"] == []
    assert all(v < 0.70 for v in inf["similitud_maxima_con_golden_v1"].values())


# ---------------------------------------------------------------------------
# Compatibilidad: las corridas guardadas de detalle_v1–v5 se regeneran igual tras la extensión multifuente
# ---------------------------------------------------------------------------

# Originales de detalle_v1 medidos con el instrumento 1 y un markdown anterior (sustituidos por sus
# «_reverificado»): sus banderas se reproducen, pero no su .md ni sus agregados (ya no coincidían antes).
_V1_ORIGINALES = {"detalle_v1_antes_20261017-232537_02d9fcf", "detalle_v1_despues_20261018-001840_eb051b5",
                  "detalle_v1_comparacion_antes_vs_despues_20261018-001856_eb051b5"}


def test_corridas_guardadas_v1_v5_se_regeneran_identicas():
    from run_detalle import agregar

    archivos = sorted(RESULTADOS.glob("detalle_v*.json"))
    assert len(archivos) >= 30
    for p in archivos:
        doc = json.loads(p.read_text(encoding="utf-8"))
        d = doc["resultados"]
        if "registros" not in d:
            if p.stem not in _V1_ORIGINALES:
                assert markdown_comparacion(d) == p.with_suffix(".md").read_text(encoding="utf-8"), p.name
            continue
        conj = Path(d["conjunto"]["ruta"]).stem
        items = {i["id"]: i for i in vd.cargar_conjunto(vd.rutas_conjunto(conj)[0])}
        for r in d["registros"]:
            assert evaluar_item(items[r["id"]], r) == r["banderas"], (p.name, r["id"])
            assert "multifuente" not in r
        if p.stem not in _V1_ORIGINALES:
            assert agregar(d["registros"], 10000, 42) == d["agregados"], p.name
            assert markdown_resumen(doc, p.name) == p.with_suffix(".md").read_text(encoding="utf-8"), p.name


# ---------------------------------------------------------------------------
# Multifuente: fuente esperada por concepto y códigos con espacio de nombres
# ---------------------------------------------------------------------------

from run_detalle import agregar_multifuente, banderas_multifuente, etiquetas_por_codigo  # noqa: E402

_CONCEPTOS = [
    {"concepto_esperado": "PBI per cápita Perú", "fuente_esperada": "WB", "codigos_aceptables": ["WB:NY.GDP.PCAP.KD:PER"],
     "palabras_clave": [], "alternativas_otras_fuentes": ["IMF:NGDPDPC:PER"]},
    {"concepto_esperado": "Deuda pública MEF", "fuente_esperada": "MEF", "codigos_aceptables": [],
     "palabras_clave": [["deuda"], ["public"]], "alternativas_otras_fuentes": ["PN03371FQ"]},
    {"concepto_esperado": "Tasa de referencia", "fuente_esperada": "BCRP", "codigos_aceptables": ["PD04722MM"],
     "palabras_clave": [], "alternativas_otras_fuentes": []},
]


def _item_mf():
    return {"id": "f9", "nivel": "N6", "relevantes": [c["codigos_aceptables"] for c in _CONCEPTOS],
            "principal_aceptable": ["WB:NY.GDP.PCAP.KD:PER"], "periodo_esperado": None, "tipo_esperado": "comparison",
            "n_series_min": 3, "conceptos": _CONCEPTOS}


def test_fuente_y_coincidencia_de_codigos():
    assert vd.fuente_de_codigo("WB:NY.GDP.PCAP.KD:PER") == "WB"
    assert vd.fuente_de_codigo("imf:NGDP_RPCH:PER") == "IMF"
    assert vd.fuente_de_codigo("PN01273PM") == "BCRP" and vd.fuente_de_codigo("BCRP:PN01273PM") == "BCRP"
    assert vd.fuente_de_codigo("MEF:deuda_spnf") == "MEF" and vd.fuente_de_codigo("xyz") == "OTRA"
    assert vd.coincide_codigo("WB:PER:NY.GDP.PCAP.KD", "WB:NY.GDP.PCAP.KD:PER")       # otro orden
    assert not vd.coincide_codigo("WB:NY.GDP.PCAP.KD:CHL", "WB:NY.GDP.PCAP.KD:PER")   # otro país
    assert not vd.coincide_codigo("IMF:NY.GDP.PCAP.KD:PER", "WB:NY.GDP.PCAP.KD:PER")  # otra fuente
    assert vd.coincide_codigo("BCRP:PD04722MM", "PD04722MM")
    mef = _CONCEPTOS[1]
    assert vd.coincide_concepto(mef, "MEF:saldo_deuda", "Saldo de la deuda pública (millones S/)")
    assert not vd.coincide_concepto(mef, "MEF:saldo_deuda", "Saldo de la deuda")      # falta «public»
    assert not vd.coincide_concepto(mef, "PN03371FQ", "Deuda Pública")                 # fuente distinta
    assert vd.coincide_concepto(mef, "PN03371FQ", "Deuda Pública", laxo=True)          # alternativa de otra fuente


def test_evaluar_item_y_banderas_multifuente_a_mano():
    rec = {"resultado": "respondida", "n_vistas": 4, "respuesta_meta": {"series_codes": ["a", "b"]},
           "n_vistas_relacionales": 1,
           "plan_ejecutado": {"series": ["IMF:NGDPDPC:PER", "MEF:x1", "PD04722MM"], "analysis_type": "comparison"},
           "etiquetas_por_codigo": {"MEF:x1": "Deuda pública total"}}
    f = evaluar_item(_item_mf(), rec)
    # IMF no es la fuente esperada del concepto 1 → principal falla; MEF y BCRP aciertan.
    assert f["acierto_serie"] is True and f["acierto_principal"] is False
    assert f["cobertura_multiserie"] is False and f["n_relevantes_en_plan"] == 2
    assert f["series_suficientes"] is False                    # 2 < n_series_min = 3
    m = banderas_multifuente(_item_mf(), rec)
    assert [c["estricto"] for c in m["conceptos"]] == [False, True, True]
    assert [c["laxo"] for c in m["conceptos"]] == [True, True, True]
    assert [c["fuente_presente"] for c in m["conceptos"]] == [False, True, True]
    assert m["fuentes_en_plan"] == ["IMF", "MEF", "BCRP"] and m["combina_fuentes"] is True
    assert m["todos_los_conceptos"] is False and m["todas_las_fuentes"] is False
    assert banderas_multifuente(_item(), rec) is None          # ítems sin conceptos: sin banderas


def test_agregar_multifuente_a_mano():
    rec_ok = {"id": "a", "resultado": "respondida",
              "plan_ejecutado": {"series": ["WB:NY.GDP.PCAP.KD:PER", "MEF:x1", "PD04722MM"]},
              "etiquetas_por_codigo": {"MEF:x1": "Deuda pública"}}
    rec_mal = {"id": "b", "resultado": "negativa", "plan_ejecutado": None}
    regs = []
    for r in (rec_ok, rec_mal):
        r = dict(r)
        r["multifuente"] = banderas_multifuente(_item_mf(), r)
        regs.append(r)
    ag = agregar_multifuente(regs, reps=10, seed=1)
    assert ag["n"] == 2 and ag["n_conceptos"] == 6
    for f in ("WB", "MEF", "BCRP"):
        assert (ag["por_fuente"][f]["estricto"]["aciertos"], ag["por_fuente"][f]["estricto"]["n_aplicable"]) == (1, 2)
    t = ag["por_pregunta"]["todas"]
    assert (t["todos_los_conceptos"]["aciertos"], t["todas_las_fuentes"]["aciertos"]) == (1, 1)
    assert ag["fuentes_en_planes"]["WB"] == 1 and ag["fuentes_en_planes"]["OTRA"] == 0
    assert agregar_multifuente([{"id": "x"}], reps=10, seed=1) is None


def test_etiquetas_por_codigo():
    payload = {"metadata": {"series_code": "MEF:x1", "api_name": "Deuda pública"},
               "charts": [{"title": "Comparación", "metadata": {"series_codes": ["MEF:x1", "PD04722MM"]},
                           "series": [{"name": "Saldo de deuda"}, {"name": "Tasa de referencia"}]},
                          {"title": "Deuda (nivel)", "metadata": {"series_code": "MEF:x1"}, "series": [{"name": "s"}]}]}
    e = etiquetas_por_codigo(payload)
    assert e["MEF:x1"] == "Deuda pública | Saldo de deuda | Deuda (nivel) | s"
    assert e["PD04722MM"] == "Tasa de referencia"


def test_multifuente_v1_congelado_y_valido():
    import common

    set_path, manifest = vd.rutas_conjunto("multifuente_v1")
    m = vd.verificar_congelado(set_path, manifest)
    items = vd.cargar_conjunto(set_path)
    assert m["n_items"] == len(items) == 44
    inf = vd.validar(items, "multifuente_v1")
    assert inf["errores"] == []
    por_fuente = inf["subgrupo_multifuente"]["conceptos_por_fuente"]
    assert all(por_fuente[f] >= 7 for f in vd.FUENTES)
    assert inf["subgrupo_multifuente"]["items_que_combinan_fuentes"] >= 8
    assert m["metadatos_indicadores_sha256"] == vd.sha256_canonico(
        common.eval_path("data", "multifuente_v1_indicadores.json"))
