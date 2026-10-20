"""MICRODATOS del INEI: catálogo, descargas incrementales, recetas y compuerta de validación.

Sin red: los ZIP (CSV y Stata) se construyen en la prueba con valores calculables a mano y
el sitio se simula con ``httpx.MockTransport`` (HTML con la misma estructura que el real).
"""
from __future__ import annotations

import asyncio
import copy
import io
import json
import zipfile
from pathlib import Path

import httpx
import pandas as pd
import pytest

from app.sources.inei_micro import catalogo as K
from app.sources.inei_micro import config as C
from app.sources.inei_micro import descargas as D
from app.sources.inei_micro import proceso as P
from app.sources.inei_micro import recetas as R
from app.sources.inei_micro import validacion as V
from app.sources.inei_micro.cliente import AccesoBloqueado, ClienteInei, encode_form

SITE = "https://proyectos.inei.gob.pe"


def _run(coro):
    return asyncio.run(coro)


async def _no_sleep(_s):
    return None


# ---------------------------------------------------------------------------
# Datos sintéticos
# ---------------------------------------------------------------------------

# Cuatro hogares: pesos de personas = FACTOR07 × MIEPERHO = 20, 20, 60 y 50.
SUMARIA = [
    # pobreza, factor07, mieperho, ubigeo, estrato, dominio, gashog2d, inghog1d, gru11hd, gru21hd
    (1, 10.0, 2, "010101", 6, 4, 1200.0, 2400.0, 1000.0, 200.0),   # rural, Amazonas, pobre extremo
    (2, 5.0, 4, "150101", 1, 8, 4800.0, 6000.0, 4000.0, 800.0),    # urbano (Lima Metropolitana), pobre
    (3, 20.0, 3, "150101", 2, 8, 7200.0, 9000.0, 6000.0, 1200.0),  # urbano, no pobre
    (3, 25.0, 2, "010101", 7, 4, 2400.0, 3600.0, 2000.0, 400.0),   # rural, no pobre
]


def sumaria_csv(rows=SUMARIA, *, factor_col="FACTOR07") -> bytes:
    head = f"AÑO,POBREZA,{factor_col},MIEPERHO,UBIGEO,ESTRATO,DOMINIO,GASHOG2D,INGHOG1D,GRU11HD,GRU21HD\r\n"
    body = "".join("2024," + ",".join(str(v) for v in r) + "\r\n" for r in rows)
    return (head + body).encode("latin-1")


def deflactores_zip() -> bytes:
    """ZIP interno «ConstVarGasto» con deflactores (Stata) como el del INEI."""
    defl = pd.DataFrame({"aniorec": [2024, 2024, 2023, 2023], "dpto": [1, 15, 1, 15],
                         **{f"i0{k}": [1.0, 1.0, 0.5, 0.5] for k in range(9)}})
    desp = pd.DataFrame({"dominioA": list(range(1, 18)), "ld": [1.0] * 17})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, df in (("Gasto2024/Bases/deflactores_base2024_new.dta", defl),
                         ("Gasto2024/Bases/despacial_ldnew.dta", desp)):
            b = io.BytesIO()
            df.to_stata(b, write_index=False)
            z.writestr(name, b.getvalue())
    return buf.getvalue()


def module_zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def sumaria_zip(year=2024, rows=SUMARIA, **kw) -> bytes:
    return module_zip({f"9-Modulo34/Sumaria-{year}.csv": sumaria_csv(rows, **kw),
                       "9-Modulo34/ConstVarGasto-Metodologia actualizada.zip": deflactores_zip(),
                       "9-Modulo34/FichaTecnica.pdf": b"%PDF-1.4 ficha"})


EMPLEO = [
    # ocu500, fac500a, p204, p205, p206, p208a, ubigeo, estrato, dominio
    (1, 100.0, 1, 2, "", 30, "150101", 1, 8),
    (1, 100.0, 1, 2, "", 40, "010101", 6, 4),
    (2, 50.0, 1, 2, "", 25, "150101", 1, 8),
    (4, 80.0, 1, 2, "", 70, "150101", 1, 8),
    (2, 999.0, 1, 1, 2, 30, "150101", 1, 8),   # no residente: fuera del universo
    (1, 999.0, 1, 2, "", 12, "150101", 1, 8),  # menor de 14: fuera del universo
]


def empleo_zip(year=2024, factor="FAC500A") -> bytes:
    head = f"UBIGEO,DOMINIO,ESTRATO,P204,P205,P206,P208A,OCU500,{factor}\r\n"
    body = "".join(f"{r[6]},{r[8]},{r[7]},{r[2]},{r[3]},{r[4]},{r[5]},{r[0]},{r[1]}\r\n" for r in EMPLEO)
    return module_zip({f"9-Modulo05/Enaho01a-{year}-500.csv": (head + body).encode("latin-1")})


def enaho_recipe() -> dict:
    rec = json.loads((C.recipes_dir() / "enaho.json").read_text(encoding="utf-8"))
    rec["minimo_observaciones"] = 1  # la muestra sintética tiene 4 hogares
    # Solo lo que trae la Sumaria sintética: componentes del gasto en 2 grupos.
    rec["tablas"]["sumaria"]["variables_mismo_nombre"] = ["gru11hd", "gru21hd"]
    rec["tablas"]["sumaria"]["cero_si_falta"] = []
    d = rec["tablas"]["sumaria"]["derivadas"]
    d.update({"gn1": "gru11hd", "gn2": "gru21hd", "gn3": "0", "gn4": "0", "gn5": "0", "gn6": "0", "gn7": "0",
              "gn8": "0"})
    return rec


def _write(tmp: Path, name: str, data: bytes) -> Path:
    p = tmp / name
    p.write_bytes(data)
    return p


# ---------------------------------------------------------------------------
# Fórmulas ponderadas (ejemplo calculable a mano)
# ---------------------------------------------------------------------------


def test_pobreza_ponderada_por_factor07_por_mieperho(tmp_path):
    rec = enaho_recipe()
    files = {"sumaria": _write(tmp_path, "s.zip", sumaria_zip()), "empleo": _write(tmp_path, "e.zip", empleo_zip())}
    res = R.compute_period(rec, files, 2024, "55")
    assert not {k: v for k, v in res.errores.items() if k != "EMPLEO_INFORMAL"}, res.errores
    pt, pe = res.valores["POBREZA_TOTAL"], res.valores["POBREZA_EXTREMA"]
    # Pesos 20, 20, 60, 50 (total 150): pobres 40/150, extremos 20/150.
    assert pt["NACIONAL"]["valor"] == pytest.approx(100 * 40 / 150)
    assert pe["NACIONAL"]["valor"] == pytest.approx(100 * 20 / 150)
    # Urbano: hogares 2 y 3 (Lima Metropolitana) → 20/80; rural: 1 y 4 → 20/70.
    assert pt["URBANO"]["valor"] == pytest.approx(25.0)
    assert pt["RURAL"]["valor"] == pytest.approx(100 * 20 / 70)
    assert pt["DEP_15"]["valor"] == pytest.approx(25.0) and pt["DEP_01"]["valor"] == pytest.approx(100 * 20 / 70)
    # Gasto real per cápita: gasto / (12 × MIEPERHO × ld) con deflactores = 1 (año base).
    g = res.valores["GASTO_REAL_PC"]["NACIONAL"]["valor"]
    pcs = [1200 / 24, 4800 / 48, 7200 / 36, 2400 / 24]
    assert g == pytest.approx(sum(w * x for w, x in zip([20, 20, 60, 50], pcs)) / 150)
    # Comprobaciones internas: partición = 100, nacional = agregado de urbano/rural y departamentos.
    tipos = {(c["tipo"], c.get("desglose")): c["ok"] for c in res.comprobaciones}
    assert tipos[("particion", None)] and tipos[("orden", None)] and tipos[("identidad", None)]
    assert tipos[("agregacion", "AREA")] and tipos[("agregacion", "DEPARTAMENTO")]


def test_empleo_universo_residentes_14_y_mas(tmp_path):
    rec = enaho_recipe()
    files = {"sumaria": _write(tmp_path, "s.zip", sumaria_zip()), "empleo": _write(tmp_path, "e.zip", empleo_zip())}
    res = R.compute_period(rec, files, 2024, "55")
    # PEA residente ≥14: ocupados 200, desocupados 50 → 20 %; PEA ocupada 0,2 miles.
    assert res.valores["DESEMPLEO"]["NACIONAL"]["valor"] == pytest.approx(20.0)
    assert res.valores["PEA_OCUPADA"]["NACIONAL"]["valor"] == pytest.approx(0.2)
    # OCUPINF es opcional: su ausencia solo invalida la informalidad, a viva voz.
    assert "ocupinf" in res.errores["EMPLEO_INFORMAL"]


def test_deflactores_por_anio_y_departamento(tmp_path):
    """2023 con deflactores 0,5 (base 2024): el gasto real se duplica; la unión es por año."""
    rec = enaho_recipe()
    join = _write(tmp_path, "s24.zip", sumaria_zip(2024))
    files = {"sumaria": _write(tmp_path, "s23.zip", sumaria_zip(2023))}
    r23 = R.compute_period(rec, files, 2023, "55", {"sumaria": join})
    r24 = R.compute_period(rec, {"sumaria": join}, 2024, "55")
    assert r23.valores["GASTO_REAL_PC"]["NACIONAL"]["valor"] == pytest.approx(
        2 * r24.valores["GASTO_REAL_PC"]["NACIONAL"]["valor"])


# ---------------------------------------------------------------------------
# Mapeo de variables entre años
# ---------------------------------------------------------------------------


def test_mapeo_de_variables_por_anio_y_patron(tmp_path):
    rec = enaho_recipe()
    rec["tablas"]["empleo"]["variables"]["fac500a"] = ["FAC500A"]
    rec["tablas"]["empleo"]["por_anio"] = {"2004-2011": {"fac500a": ["FAC500A7"]}}
    old = _write(tmp_path, "e07.zip", empleo_zip(2007, factor="FAC500A7"))
    res = R.compute_period(rec, {"empleo": old}, 2007, "55")
    assert res.mapeo["empleo"]["variables"]["fac500a"] == "FAC500A7"
    assert res.valores["DESEMPLEO"]["NACIONAL"]["valor"] == pytest.approx(20.0)
    # El mismo archivo en un año fuera del rango: falla a viva voz (variable obligatoria).
    res2 = R.compute_period(rec, {"empleo": old}, 2015, "55")
    assert "fac500a" in res2.errores["empleo"] and "FAC500A" in res2.errores["empleo"]
    assert "DESEMPLEO" not in res2.valores
    # Patrones: el factor de la EPEN cambia de nombre en cada trimestre (fa_ond25, fa_jas25…).
    assert R.match_column(["ANIO", "fa_ond25", "OCUP300"], ["re:^fa_[a-z]{3}\\d{2}$"]) == "fa_ond25"
    with pytest.raises(R.RecetaError):
        R.match_column(["fa_ond25", "fa_jas25"], ["re:^fa_"])


def test_lectura_stata_equivale_a_csv(tmp_path):
    rec = enaho_recipe()
    df = pd.DataFrame([dict(zip(["pobreza", "factor07", "mieperho", "ubigeo", "estrato", "dominio", "gashog2d",
                                 "inghog1d", "gru11hd", "gru21hd"], r)) for r in SUMARIA])
    df["ubigeo"] = df["ubigeo"].astype(str)
    b = io.BytesIO()
    df.to_stata(b, write_index=False)
    zdta = module_zip({"9-Modulo34/sumaria-2024.dta": b.getvalue(),
                       "9-Modulo34/ConstVarGasto.zip": deflactores_zip()})
    r_dta = R.compute_period(rec, {"sumaria": _write(tmp_path, "d.zip", zdta)}, 2024, "55")
    r_csv = R.compute_period(rec, {"sumaria": _write(tmp_path, "c.zip", sumaria_zip())}, 2024, "55")
    assert r_dta.valores["POBREZA_TOTAL"] == r_csv.valores["POBREZA_TOTAL"]


def test_csv_con_punto_y_coma_y_coma_decimal(tmp_path):
    """Desde la ENAHO 2025 el INEI publica CSV con «;» y coma decimal."""
    rec = enaho_recipe()
    raw = sumaria_csv().decode("latin-1").replace(",", ";")
    raw = raw.replace("1200.0", "1200,0").replace("10.0", "10,0")
    z = module_zip({"9-Modulo34/Sumaria-2024.csv": raw.encode("latin-1"),
                    "9-Modulo34/ConstVarGasto.zip": deflactores_zip()})
    res = R.compute_period(rec, {"sumaria": _write(tmp_path, "pc.zip", z)}, 2024, "55")
    assert res.valores["POBREZA_TOTAL"]["NACIONAL"]["valor"] == pytest.approx(100 * 40 / 150)


def test_expresiones_seguras():
    s = pd.Series([1.0, 7.0, 8.0])
    env = {"x": s}
    assert list(R.evaluate("si(x == 8, 1, x * 2)", env)) == [2.0, 14.0, 1.0]
    assert list(R.evaluate("en(x, [7, 8]) & (x > 7)", env)) == [False, False, True]
    for bad in ("__import__('os')", "x.__class__", "open('f')"):
        with pytest.raises(R.RecetaError):
            R.evaluate(bad, env)


# ---------------------------------------------------------------------------
# Compuerta de validación
# ---------------------------------------------------------------------------


def _period(rec, tmp_path, year=2024):
    files = {"sumaria": _write(tmp_path, f"s{year}.zip", sumaria_zip(year)),
             "empleo": _write(tmp_path, f"e{year}.zip", empleo_zip(year))}
    from dataclasses import asdict

    return asdict(R.compute_period(rec, files, year, "55", {"sumaria": files["sumaria"]}))


def test_compuerta_publica_si_coincide_con_la_referencia(tmp_path):
    rec = enaho_recipe()
    per = _period(rec, tmp_path)
    refs = {"WB:SI.POV.NAHC:PER": {"2024-01": 26.7}, "WB:SL.UEM.TOTL.NE.ZS:PER": {"2024-01": 20.1}}
    g = V.gate(rec, per, refs)["indicadores"]
    assert g["POBREZA_TOTAL"]["estado"] == V.EXTERNAL and g["POBREZA_TOTAL"]["diferencia"] == pytest.approx(-0.0333, abs=1e-3)
    assert g["POBREZA_TOTAL"]["celdas"]["NACIONAL"]["estado"] == V.EXTERNAL
    assert g["POBREZA_TOTAL"]["celdas"]["DEP_15"]["estado"] == V.INTERNAL
    assert g["POBREZA_EXTREMA"]["estado"] == V.INTERNAL
    assert g["EMPLEO_INFORMAL"]["estado"] == "retenido"


def test_compuerta_retiene_si_difiere_o_falta_la_referencia(tmp_path):
    rec = enaho_recipe()
    per = _period(rec, tmp_path)
    g = V.gate(rec, per, {"WB:SI.POV.NAHC:PER": {"2024-01": 27.1}})["indicadores"]
    assert g["POBREZA_TOTAL"]["estado"] == "retenido" and "tolerancia ±0.3 pp" in g["POBREZA_TOTAL"]["motivo"]
    # El ancla falló: toda la Sumaria de ese año queda retenida (departamentos, extrema, gasto).
    for iid in ("POBREZA_EXTREMA", "GASTO_REAL_PC", "INGRESO_REAL_PC"):
        assert g[iid]["estado"] == "retenido" and "ancla" in g[iid]["motivo"]
    # El empleo es otra tabla; su comparación con el Banco Mundial es solo informativa.
    assert g["DESEMPLEO"]["estado"] == V.INTERNAL and "informativa" in g["DESEMPLEO"]["motivo"]
    # Referencia obligatoria ausente: se retiene.
    g2 = V.gate(rec, per, {})["indicadores"]
    assert g2["POBREZA_TOTAL"]["estado"] == "retenido" and "sin cifra de referencia" in g2["POBREZA_TOTAL"]["motivo"]


def test_compuerta_retiene_si_falla_una_comprobacion_interna(tmp_path):
    rec = enaho_recipe()
    per = _period(rec, tmp_path)
    per = copy.deepcopy(per)
    for c in per["comprobaciones"]:
        if c["tipo"] == "particion":
            c["ok"] = False
    g = V.gate(rec, per, {"WB:SI.POV.NAHC:PER": {"2024-01": 26.7}})["indicadores"]
    assert g["POBREZA_TOTAL"]["estado"] == "retenido" and "particion" in g["POBREZA_TOTAL"]["motivo"]


def test_celdas_con_pocas_observaciones_no_se_publican(tmp_path):
    rec = enaho_recipe()
    rec["minimo_observaciones"] = 3  # cada departamento sintético tiene 2 hogares
    per = _period(rec, tmp_path)
    g = V.gate(rec, per, {"WB:SI.POV.NAHC:PER": {"2024-01": 26.7}})["indicadores"]
    assert "DEP_15" not in g["POBREZA_TOTAL"]["celdas"] and "DEP_15" in g["POBREZA_TOTAL"]["celdas_retenidas"]
    assert "NACIONAL" in g["POBREZA_TOTAL"]["celdas"]


# ---------------------------------------------------------------------------
# Descargas incrementales
# ---------------------------------------------------------------------------


def test_decision_de_descarga_incremental():
    prev = {"sha256": "a", "etag": '"1"', "bytes": 10, "last_modified": "x"}
    assert D.needs_download(None, {}, None) == (True, "nuevo")
    assert D.needs_download(prev, {"etag": '"1"', "bytes": 10, "last_modified": "x"}, "a") == (False, "sin cambios")
    assert D.needs_download(prev, {"etag": '"2"', "bytes": 10}, "a")[1] == "cambiado (ETag)"
    assert D.needs_download(prev, {"bytes": 11}, "a")[1] == "cambiado (tamaño)"
    assert D.needs_download(prev, {"etag": '"1"', "bytes": 10}, "otro")[0]  # copia local alterada


# ---------------------------------------------------------------------------
# Sitio simulado (estructura real de los formularios) y corrida completa
# ---------------------------------------------------------------------------

CONSULTA = """<form name="frmConsultaEncuesta">
<select size="1" name="cmbEncuesta0" id="cmbEncuesta0ID" onchange="cambiaEnc0()">
<option value="" selected>(Elija una Encuesta)</option>
<option value="2" >ENAHO Metodolog&iacute;a ACTUALIZADA</option>
<option value="MAPA DE POBREZA" >MAPA DE POBREZA
</option>
</select>
<div id="ENAHON"><select name="cmbEncuestaN" onchange="cambiaEncA(this.value)">
<option value="">(Elija una Encuesta)</option>
<option value="Condiciones de Vida y Pobreza - ENAHO" >Condiciones de Vida y Pobreza - ENAHO
</option></select></div>
<div id="EPE"><select name="cmbEncuesta_EPE"><option value="">(Elija)</option></select></div>
</form>"""


def _modules_html(year: int, ce: str) -> str:
    rows = []
    for i, (code, name) in enumerate([("5", "Empleo e Ingresos"), ("34", "Sumarias ( Variables Calculadas )")], 1):
        mod = f"{int(code):02d}"
        rows.append(f"""<tr><td class="Estilo1">{i}</td><td>{year}</td><td>55</td><td>{ce}</td>
<td>Condiciones de Vida y Pobreza - ENAHO</td><td>{code}</td><td><a href="javascript:VerPreguntas()">{name}</a></td>
<td><a href="javascript:VerFicha('{ce}','{mod}')">f</a></td>
<td><a href="/iinei/srienaho/descarga/STATA/{ce}-Modulo{mod}.zip">s</a></td>
<td><a href="/iinei/srienaho/descarga/CSV/{ce}-Modulo{mod}.zip">c</a></td></tr>""")
    return "<table><tr><td>Nro</td><td>Año</td></tr>" + "".join(rows) + "</table>"


class FakeSite:
    """Sitio MICRODATOS simulado: años 2023 y 2024 de la ENAHO; ETag por archivo."""

    def __init__(self):
        self.files = {"/iinei/srienaho/descarga/CSV/966-Modulo34.zip": sumaria_zip(2024),
                      "/iinei/srienaho/descarga/CSV/966-Modulo05.zip": empleo_zip(2024),
                      "/iinei/srienaho/descarga/CSV/906-Modulo34.zip": sumaria_zip(2023),
                      "/iinei/srienaho/descarga/CSV/906-Modulo05.zip": empleo_zip(2023)}
        self.etag = {k: '"v1"' for k in self.files}
        self.requests: list[tuple[str, str]] = []
        self.robots = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append((request.method, path))
        form = dict(httpx.QueryParams(request.content.decode("ascii"))) if request.method == "POST" else {}
        if path == "/robots.txt":
            return httpx.Response(200, text=self.robots) if self.robots else httpx.Response(404, text="no")
        if path.endswith("Consulta_por_Encuesta.asp"):
            return httpx.Response(200, content=CONSULTA.encode("cp1252"))
        if path.endswith("CambiaEnc.asp"):
            years = ["2023", "2024"] if "ENAHO" in form.get("_cmbEncuesta", "") else ["2018"]
            return httpx.Response(200, text="<select name=cmbAnno>" + "".join(
                f'<option value="{y}" >{y}</option>' for y in years) + "</select>")
        if path.endswith("CambiaAnio.asp"):
            return httpx.Response(200, text='<select><option value="55" >Anual - (Ene-Dic)\n</option></select>')
        if path.endswith("cambiaPeriodo.asp"):
            year = int(form["_cmbAnno"])
            return httpx.Response(200, text=_modules_html(year, "966" if year == 2024 else "906"))
        if path.endswith("CambiaPeriodoDoc.asp"):
            return httpx.Response(200, text='<table><tr><td>1</td><td>2024</td><td>55</td><td>966</td><td>E</td>'
                                            '<td>2</td><td>Ficha Técnica</td><td><a href="/iinei/srienaho/descarga/'
                                            'DocumentosZIP/2024-55/2_FichaTecnica.zip">z</a></td></tr></table>')
        if path.endswith("VerificaFicha.asp"):
            ce = request.url.params.get("CE")
            return httpx.Response(302, headers={"location": f"/iinei/srienaho/Descarga/FichaTecnica/{ce}-Ficha.pdf"})
        if path in self.files:
            data = self.files[path]
            headers = {"etag": self.etag[path], "content-length": str(len(data)),
                       "last-modified": "Thu, 14 May 2026 15:20:24 GMT", "content-type": "application/x-zip-compressed"}
            if request.method == "HEAD":
                return httpx.Response(200, headers=headers)
            return httpx.Response(200, content=data, headers=headers)
        return httpx.Response(404, text="no")


@pytest.fixture
def sitio(tmp_path, monkeypatch):
    raw = tmp_path / "fuentes" / "inei_microdatos"
    monkeypatch.setattr(C, "RAW_DIR", raw)
    monkeypatch.setattr(C, "ZIP_DIR", raw / "zip")
    monkeypatch.setattr(C, "REPORT_DIR", raw / "validacion")
    monkeypatch.setattr(C, "LOCK_PATH", raw / ".corrida.lock")
    monkeypatch.setattr(C, "STATE_PATH", raw / "estado.json")
    monkeypatch.setattr(C, "MANIFEST_PATH", tmp_path / "manifest.json")
    monkeypatch.setattr(C, "SEED_DIR", tmp_path / "semilla")
    monkeypatch.setattr(C, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(P, "RESULTS_PATH", raw / "resultados.json")
    monkeypatch.setenv("INEI_MICRODATOS", "1")
    return FakeSite()


REFS = {"WB:SI.POV.NAHC:PER": {"2024-01": 26.7, "2023-01": 26.6},
        "WB:SL.UEM.TOTL.NE.ZS:PER": {"2024-01": 20.0, "2023-01": 20.0}}


def test_corrida_completa_incremental_y_publicacion(sitio):
    rec = enaho_recipe()
    s1 = _run(P.run(trigger="prueba", transport=httpx.MockTransport(sitio), recipes=[rec], references=REFS,
                    sleep=_no_sleep))
    assert s1["ok"], s1["errores"]
    assert s1["descargas"]["descargados"] == 4 and s1["robots"].startswith("HTTP 404")
    series = P.load_series()["series"]
    assert series["INEI:POBREZA_TOTAL.NACIONAL:PER"]["observaciones"] == [
        ["2023-01", pytest.approx(100 * 40 / 150, abs=1e-3)], ["2024-01", pytest.approx(100 * 40 / 150, abs=1e-3)]]
    assert "referencia externa" in series["INEI:POBREZA_TOTAL.NACIONAL:PER"]["validacion"]
    assert series["INEI:POBREZA_TOTAL.DEP_15:PER"]["validacion"] == V.INTERNAL
    assert "INEI:EMPLEO_INFORMAL.NACIONAL:PER" not in series
    # Manifiesto: url, sha256, tamaño y año de cada ZIP.
    man = D.load_manifest()["archivos"]["CSV/966-Modulo34.zip"]
    assert man["anio"] == 2024 and len(man["sha256"]) == 64 and man["bytes"] > 0 and man["url"].startswith(SITE)
    # Ficha técnica resuelta (URL estática) y catálogo de encuestas indexable.
    fichas = P.ficha_candidates()
    assert any(f["url"].endswith("/966-Ficha.pdf") for f in fichas)
    docs = K.survey_documents(P.load_catalog(), C.load())
    assert any("2023–2024" in d["content"] and d["ref_id"].startswith("INEI_ENCUESTA:") for d in docs)
    # Informe de validación por corrida.
    assert (C.RAW_DIR.parent.parent / s1["informe_validacion"]).exists()

    # Segunda corrida: nada cambió → sin descargas ni recálculo.
    sitio.requests.clear()
    s2 = _run(P.run(trigger="prueba", transport=httpx.MockTransport(sitio), recipes=[rec], references=REFS,
                    sleep=_no_sleep))
    assert s2["descargas"]["descargados"] == 0 and s2["descargas"]["sin_cambios"] == 4
    assert not any(m == "GET" and p.endswith(".zip") for m, p in sitio.requests)

    # El INEI reemplaza la Sumaria 2024 (nuevo ETag): solo ese archivo se vuelve a bajar.
    sitio.files["/iinei/srienaho/descarga/CSV/966-Modulo34.zip"] = sumaria_zip(2024, rows=SUMARIA[:3])
    sitio.etag["/iinei/srienaho/descarga/CSV/966-Modulo34.zip"] = '"v2"'
    s3 = _run(P.run(trigger="prueba", transport=httpx.MockTransport(sitio), recipes=[rec], references=REFS,
                    sleep=_no_sleep))
    assert s3["descargas"]["descargados"] == 1
    # Sin el hogar 4 la pobreza 2024 es 40/100 = 40 %: difiere de la referencia → retenida.
    obs = dict(map(tuple, P.load_series()["series"]["INEI:POBREZA_TOTAL.NACIONAL:PER"]["observaciones"]))
    assert "2024-01" not in obs and "2023-01" in obs
    estado = P.status()
    assert estado["recetas"]["enaho"]["periodos_procesados"] == 2 and estado["validacion"]


def test_indicadores_del_proveedor_desde_series_publicadas(sitio):
    from app.sources.inei import microdata_indicators

    _run(P.run(trigger="prueba", transport=httpx.MockTransport(sitio), recipes=[enaho_recipe()], references=REFS,
               sleep=_no_sleep))
    inds = {i.key: i for i in microdata_indicators(P.load_series())}
    ind = inds["INEI:POBREZA_TOTAL.DEP_15"]
    assert ind.unit == "% de la población" and ind.coverage["PER"] == ["2023", "2024"]
    assert "Lima" in ind.name and "INEI – ENAHO (microdatos)" in ind.source_label
    assert ind.extra["microdatos"] and "validado internamente" in ind.extra["validacion"]


def test_corrida_con_tope_de_mb_deja_pendientes(sitio, monkeypatch):
    monkeypatch.setenv("INEI_MICRODATOS_MAX_MB_INICIAL", str(len(sumaria_zip()) * 1.5 / 1e6))
    s = _run(P.run(trigger="prueba", transport=httpx.MockTransport(sitio), recipes=[enaho_recipe()],
                   references=REFS, sleep=_no_sleep))
    assert s["descargas"]["pendientes_presupuesto"] >= 1 and s["descargas"]["descargados"] >= 1


def test_robots_prohibe_y_se_detiene(sitio):
    sitio.robots = "User-agent: *\nDisallow: /microdatos/\n"
    s = _run(P.run(trigger="prueba", transport=httpx.MockTransport(sitio), recipes=[enaho_recipe()],
                   references=REFS, sleep=_no_sleep))
    assert not s["ok"] and "robots.txt" in s["bloqueado"]
    assert not any(p.endswith(".asp") for _m, p in sitio.requests)


def test_bloqueo_antibots_no_se_evade(sitio):
    def blocked(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(403, text="<html>Request Rejected captcha</html>", headers={"content-type": "text/html"})

    s = _run(P.run(trigger="prueba", transport=httpx.MockTransport(blocked), recipes=[enaho_recipe()],
                   references=REFS, sleep=_no_sleep))
    assert not s["ok"] and "HTTP 403" in s["bloqueado"]


def test_cliente_secuencial_con_pausa_minima_y_codificacion():
    waits: list[float] = []

    async def fake_sleep(s):
        waits.append(s)

    async def go():
        async with ClienteInei({"pausa_s": 0.1, "dominios_permitidos": ["proyectos.inei.gob.pe"],
                                "robots": f"{SITE}/robots.txt"},
                               transport=httpx.MockTransport(lambda r: httpx.Response(404 if "robots" in r.url.path else 200, text="ok")),
                               sleep=fake_sleep) as cli:
            await cli.get_text(f"{SITE}/microdatos/a.asp")
            await cli.get_text(f"{SITE}/microdatos/b.asp")
            with pytest.raises(AccesoBloqueado):
                await cli.get_text("https://example.com/x")

    _run(go())
    assert waits and min(waits) >= 1.9  # nunca menos de 2 s entre peticiones (pausa_s 0,1 se ignora)
    assert encode_form({"_cmbEncuesta": "EPEN – CIUDADES"}, "cp1252") == b"_cmbEncuesta=EPEN%20%96%20CIUDADES"


def test_asistente_consulta_el_catalogo_de_encuestas_solo_si_se_pregunta(monkeypatch):
    from app.analysis import assistant, rag

    pedidos: list[list[str]] = []

    async def fake_retrieve(question, *, k, doc_types, return_metrics):
        pedidos.append(list(doc_types))
        return [], {"embed_ms": 0, "search_ms": 0}

    monkeypatch.setattr(rag, "retrieve", fake_retrieve)
    monkeypatch.setattr(rag, "is_rag_available", lambda: True)
    _run(assistant.answer_question("¿Qué encuestas del INEI hay sobre empleo?"))
    _run(assistant.answer_question("¿Qué es la inflación?"))
    assert "series_ext" in pedidos[0] and "series_ext" not in pedidos[1]


def test_lectura_del_selector_real():
    html = CONSULTA
    rules = C.load()["reglas"]
    enc = K.parse_surveys(html, rules)
    assert [e["clave"] for e in enc] == ["2|Condiciones de Vida y Pobreza - ENAHO", "|MAPA DE POBREZA"]
    assert enc[0]["grupo_nombre"] == "ENAHO Metodología ACTUALIZADA"
    rows = K.parse_rows(_modules_html(2024, "966"), rules)
    assert rows[1]["codigo"] == "34" and rows[1]["formatos"] == ["STATA", "CSV"]
    assert K.module_url(C.load(), rows[1], ["CSV"]) == ("CSV", f"{SITE}/iinei/srienaho/descarga/CSV/966-Modulo34.zip")
