"""Fuentes de datos adicionales al BCRP (Banco Mundial, FMI, MEF, INEI).

Sin red: las respuestas de las APIs son grabaciones reales recortadas
(``tests/fixtures/fuentes/``, 2026-10) servidas con ``httpx.MockTransport``. Se verifica:

- descubrimiento por los endpoints de listado y filtros de la configuración;
- cifras EXACTAS de cada API (sin transformar; la suma del MEF es la documentada);
- actualización automática: candado, incremental, estado, tope de embeddings;
- planificador: países, fuente pedida, expansión por país, guardia de dominio;
- alineación de frecuencias y etiquetas de fuente en gráficos;
- rutas de administración.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
from collections import defaultdict
from pathlib import Path

import httpx
import pytest

from app.sources import base as sb
from app.sources import catalog as scat

FIX = Path(__file__).parent / "fixtures" / "fuentes"


def _json(name: str):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def _handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    path = request.url.path
    host = request.url.host
    if host == "api.worldbank.org":
        if "/topic/3/indicator" in path:
            return httpx.Response(200, json=_json("wb_topic_3.json"))
        if "/topic/" in path:
            return httpx.Response(200, json=[{"page": 1, "pages": 1, "total": 0}, []])
        if path.endswith("/es/country"):
            return httpx.Response(200, json=_json("wb_paises.json"))
        if "/country/PER/indicator/" in path and ";" in path.split("/indicator/")[1]:
            return httpx.Response(200, json=_json("wb_cobertura_PER.json"))
        if "/indicator/NY.GDP.PCAP.KD" in path:
            return httpx.Response(200, json=_json("wb_NY.GDP.PCAP.KD_CHL_PER_2015_2024.json"))
        return httpx.Response(200, json=[{"message": [{"id": "120", "value": "Sin datos"}]}])
    if host == "www.imf.org":
        tail = path.rsplit("/", 1)[-1]
        if tail == "indicators":
            return httpx.Response(200, json=_json("imf_indicadores.json"))
        if tail == "countries":
            return httpx.Response(200, json=_json("imf_paises.json"))
        f = FIX / f"imf_{tail}.json"
        if f.exists():
            return httpx.Response(200, json=_json(f.name))
        return httpx.Response(200, json={"values": {}})
    if host == "datosabiertos.mef.gob.pe" and "getRecursos" in path:
        return httpx.Response(200, json=_json("mef_getRecursos.json"))
    if host == "www.datosabiertos.gob.pe":
        if path.endswith("package_list"):
            return httpx.Response(200, json=_json("pe_package_list.json"))
        if path.endswith("package_show"):
            pid = request.url.params.get("id", "")
            if pid == "servicio-de-deuda-saldo-adeudado":
                return httpx.Response(200, json=_json("pe_package_show_saldo.json"))
            if pid == "indices-soberanos":
                return httpx.Response(200, json=_json("pe_package_show_indices.json"))
            return httpx.Response(404, text="no existe")
    if host == "fs.datosabiertos.mef.gob.pe":
        if path.endswith("DATA_DGTP_ADEUDADO.csv"):
            return httpx.Response(200, content=(FIX / "mef_DATA_DGTP_ADEUDADO.csv").read_bytes(),
                                  headers={"content-type": "text/csv"})
        return httpx.Response(404, text="no existe")
    return httpx.Response(599, text=f"sin grabación para {url}")


@pytest.fixture
def api_grabada(monkeypatch):
    """Todas las peticiones de ``app.sources`` van al transporte con las grabaciones."""
    calls: list[str] = []
    transport = httpx.MockTransport(lambda r: (calls.append(str(r.url)), _handler(r))[1])
    real = httpx.AsyncClient
    monkeypatch.setattr(sb.httpx, "AsyncClient", lambda **kw: real(transport=transport, **kw))
    monkeypatch.setattr(sb, "_RETRIES", 0)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    sb.clear_cache()
    yield calls
    sb.clear_cache()


@pytest.fixture
def catalogo_temporal(monkeypatch, tmp_path):
    """Directorios temporales para la caché, la semilla y el estado de las corridas."""
    from app.sources import refresh

    seed, cache = tmp_path / "semilla", tmp_path / "cache"
    monkeypatch.setattr(scat, "SEED_DIR", seed)
    monkeypatch.setattr(scat, "CACHE_DIR", cache)
    monkeypatch.setattr(refresh, "CACHE_DIR", cache)
    monkeypatch.setattr(refresh, "STATE_FILE", cache / "estado.json")
    monkeypatch.setattr(refresh, "LOCK_FILE", cache / ".lock")
    previo = scat.get_external_catalog()
    scat.set_external_catalog(scat.ExternalCatalog([], {}))
    yield tmp_path
    scat.set_external_catalog(previo)


def _run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# Proveedores: descubrimiento y cifras exactas
# ---------------------------------------------------------------------------


def test_banco_mundial_descubre_solo_wdi_con_datos_del_peru(api_grabada):
    from app.sources.worldbank import WorldBankProvider

    res = _run(WorldBankProvider().discover({}))
    ids = {i.id for i in res.indicators}
    assert "NY.GDP.PCAP.KD" in ids and "FP.CPI.TOTL.ZG" in ids
    listing = _json("wb_topic_3.json")[1]
    otra_fuente = next(r["id"] for r in listing if r["source"]["id"] != "2")
    assert otra_fuente not in ids  # solo la fuente WDI de la configuración
    ind = next(i for i in res.indicators if i.id == "NY.GDP.PCAP.KD")
    assert ind.name.startswith("PIB per cápita") and ind.unit == "US$ a precios constantes de 2015"
    assert ind.coverage["PER"][0] == "1960"
    assert next(i for i in res.indicators if i.id == "FP.CPI.TOTL.ZG").value_kind == "annual_pct"
    # Países en español y solo los agregados permitidos (LCN sí; «Ingreso alto» no).
    assert res.countries["PER"] == "Perú" and "LCN" in res.countries and "HIC" not in res.countries


def test_banco_mundial_cifras_exactas(api_grabada, monkeypatch):
    from app.sources import fetch_series_async

    out = _run(fetch_series_async(["WB:NY.GDP.PCAP.KD:PER", "WB:NY.GDP.PCAP.KD:CHL"], "2015-01", "2024-12"))
    rows = _json("wb_NY.GDP.PCAP.KD_CHL_PER_2015_2024.json")[1]
    esperado = {(r["countryiso3code"], f"{r['date']}-01"): r["value"] for r in rows}
    for code, iso in (("WB:NY.GDP.PCAP.KD:PER", "PER"), ("WB:NY.GDP.PCAP.KD:CHL", "CHL")):
        obs = out["observations"][code]
        assert obs and [o["date"] for o in obs] == sorted(o["date"] for o in obs)
        for o in obs:
            assert o["value"] == esperado[(iso, o["date"])]  # el valor tal cual de la API
    assert "Chile" in out["api_names"]["WB:NY.GDP.PCAP.KD:CHL"]


def test_fmi_descubre_weo_y_marca_proyecciones(api_grabada):
    from app.sources.imf import ImfProvider

    res = _run(ImfProvider().discover({}))
    ids = {i.id for i in res.indicators}
    assert ids == {"NGDP_RPCH", "PCPIPCH", "LUR"}  # HH_ALL es de otro conjunto (GDD)
    g = next(i for i in res.indicators if i.id == "NGDP_RPCH")
    assert g.projections_from and g.projections_from >= 2025
    assert g.value_kind == "annual_pct" and g.name_en == "Real GDP growth"
    assert int(g.coverage["PER"][1]) > g.projections_from  # incluye años proyectados


def test_fmi_cifras_exactas_incluidas_proyecciones(api_grabada):
    from app.sources import fetch_series_async

    out = _run(fetch_series_async(["IMF:NGDP_RPCH:PER", "IMF:NGDP_RPCH:CHL"], "2020-01", "2030-12"))
    vals = _json("imf_NGDP_RPCH.json")["values"]["NGDP_RPCH"]
    for code, iso in (("IMF:NGDP_RPCH:PER", "PER"), ("IMF:NGDP_RPCH:CHL", "CHL")):
        obs = out["observations"][code]
        assert obs[0]["date"] == "2020-01" and obs[-1]["date"] == "2030-01"
        for o in obs:
            assert o["value"] == float(vals[iso][o["date"][:4]])


def _suma_manual(filtro=None) -> dict[str, float]:
    text = (FIX / "mef_DATA_DGTP_ADEUDADO.csv").read_text(encoding="utf-8-sig")
    acc: dict[str, float] = defaultdict(float)
    for r in csv.DictReader(io.StringIO(text)):
        if filtro and r[filtro[0]] != filtro[1]:
            continue
        acc[f"{int(r['ANIO']):04d}-{int(r['MES']):02d}"] += float(r["VALOR_SDP"])
    return {k: round(v, 2) for k, v in acc.items()}


def test_mef_descubre_tablas_por_regla_y_suma_documentada(api_grabada, catalogo_temporal):
    from app.sources.mef import MefProvider

    res = _run(MefProvider().discover({}))
    ids = sorted(i.id for i in res.indicators)
    assert ids == ["DATA_DGTP_ADEUDADO.DEUDA_EXTERNA", "DATA_DGTP_ADEUDADO.DEUDA_INTERNA",
                   "DATA_DGTP_ADEUDADO.INSTRUMENTO_BONOS", "DATA_DGTP_ADEUDADO.INSTRUMENTO_CREDITOS",
                   "DATA_DGTP_ADEUDADO.TOTAL"]
    assert "indices-soberanos" in res.stats["descartados"]  # sin ficha/recursos válidos
    scat.set_external_catalog(scat.ExternalCatalog(res.indicators, {"PER": "Perú"}))
    from app.sources import fetch_series_async

    out = _run(fetch_series_async(["MEF:DATA_DGTP_ADEUDADO.TOTAL:PER",
                                   "MEF:DATA_DGTP_ADEUDADO.DEUDA_EXTERNA:PER"], "2000-01", "2030-12"))
    total = {o["date"]: o["value"] for o in out["observations"]["MEF:DATA_DGTP_ADEUDADO.TOTAL:PER"]}
    ext = {o["date"]: o["value"] for o in out["observations"]["MEF:DATA_DGTP_ADEUDADO.DEUDA_EXTERNA:PER"]}
    assert total == _suma_manual()
    assert ext == _suma_manual(("DEUDA", "Externa"))


def test_inei_sin_tablas_agregadas_queda_vacio_con_motivo(api_grabada):
    from app.sources.inei import IneiProvider

    res = _run(IneiProvider().discover({}))
    assert res.indicators == []
    assert res.stats["paquetes_inei"] >= 1 and res.stats["descartados_microdatos"] == res.stats["paquetes_inei"]
    assert "microdatos" in res.stats["motivo"]


def test_solo_dominios_autorizados():
    with pytest.raises(sb.SourceError):
        _run(sb.http_request("https://example.com/datos.csv"))
    assert sb.allowed_domain("https://fs.datosabiertos.mef.gob.pe/x.csv")
    assert not sb.allowed_domain("https://inei.gob.pe.evil.com/x")


def test_datos_en_cache_con_caducidad(api_grabada, monkeypatch):
    from app.sources import fetch_series_async

    _run(fetch_series_async(["IMF:LUR:PER"], "2020-01", "2024-12"))
    n = len(api_grabada)
    _run(fetch_series_async(["IMF:LUR:CHL"], "2015-01", "2020-12"))
    assert len(api_grabada) == n  # mismo indicador del FMI: sale de la caché
    # Al vencer la caducidad se vuelve a consultar (datos nuevos de la fuente).
    for k in list(sb._cache):
        sb._cache[k] = (0.0, sb._cache[k][1])
    _run(fetch_series_async(["IMF:LUR:PER"], "2020-01", "2024-12"))
    assert len(api_grabada) == n + 1


def test_despachador_mezcla_bcrp_y_banco_mundial(api_grabada, monkeypatch):
    from app.bcrp import bcrp_client
    from app.sources import fetch_series_async

    async def fake_bcrp(codes, date_from, date_to, language="esp"):
        return {"observations": {c: [{"date": "2020-01", "value": 1.5}] for c in codes},
                "api_names": {c: f"BCRP {c}" for c in codes}}

    monkeypatch.setattr(bcrp_client, "fetch_series_async", fake_bcrp)
    out = _run(fetch_series_async(["PN01271PM", "WB:NY.GDP.PCAP.KD:PER"], "2015-01", "2024-12"))
    assert list(out["observations"]) == ["PN01271PM", "WB:NY.GDP.PCAP.KD:PER"]
    assert out["observations"]["PN01271PM"][0]["value"] == 1.5
    assert out["observations"]["WB:NY.GDP.PCAP.KD:PER"]


# ---------------------------------------------------------------------------
# Actualización automática
# ---------------------------------------------------------------------------


def test_actualizacion_incremental_estado_y_candado(api_grabada, catalogo_temporal, monkeypatch):
    from app.sources import refresh

    eventos: list[dict] = []

    async def fake_log(**kw):
        eventos.append(kw)

    monkeypatch.setattr("app.admin.event_log.log_event", fake_log)
    s1 = _run(refresh.run_refresh(["WB", "IMF", "MEF", "INEI"], trigger="prueba", dense=False))
    assert s1["ok"], s1["errores"]
    assert s1["por_proveedor"]["WB"] >= 4 and s1["por_proveedor"]["IMF"] == 3
    assert s1["por_proveedor"]["MEF"] == 5 and s1["por_proveedor"]["INEI"] == 0
    assert s1["proveedores"]["WB"]["nuevos"] == s1["por_proveedor"]["WB"]
    assert (catalogo_temporal / "cache" / "wb.json").exists()
    estado = refresh.status()
    assert estado["ultima_corrida"]["fin"] and estado["catalogo"]["indicadores"] == s1["indicadores_totales"]
    assert eventos and eventos[0]["category"] == "fuentes_datos"
    # Segunda corrida con los mismos datos: nada nuevo ni cambiado (incremental).
    s2 = _run(refresh.run_refresh(["WB", "IMF"], trigger="prueba", dense=False))
    assert s2["proveedores"]["WB"]["nuevos"] == 0 and s2["proveedores"]["WB"]["cambiados"] == 0
    assert len(refresh.status()["historial"]) == 2
    # Candado entre procesos: con el archivo de candado vigente, la corrida se omite.
    refresh.LOCK_FILE.write_text("{}")
    s3 = _run(refresh.run_refresh(["WB"], trigger="prueba", dense=False))
    assert s3.get("omitida") and "otro proceso" in s3["motivo"]
    refresh.LOCK_FILE.unlink()


def test_dos_corridas_en_paralelo_no_se_solapan(api_grabada, catalogo_temporal, monkeypatch):
    from app.sources import refresh

    async def fake_log(**kw):
        return None

    monkeypatch.setattr("app.admin.event_log.log_event", fake_log)
    real_discover = refresh._discover_one

    async def lento(key, previous):  # la red real cede el control; el transporte simulado no
        await asyncio.sleep(0.05)
        return await real_discover(key, previous)

    monkeypatch.setattr(refresh, "_discover_one", lento)

    async def both():
        return await asyncio.gather(
            refresh.run_refresh(["IMF"], trigger="a", dense=False),
            refresh.run_refresh(["IMF"], trigger="b", dense=False),
        )

    a, b = _run(both())
    assert sum(1 for s in (a, b) if s.get("omitida")) == 1


def test_proveedor_caido_conserva_su_catalogo(catalogo_temporal, monkeypatch):
    from app.sources import refresh

    previo = sb.ExternalIndicator(provider="IMF", id="LUR", name="Tasa de desempleo", coverage={"PER": ["1980", "2031"]})
    scat.set_external_catalog(scat.ExternalCatalog([previo], {"PER": "Perú"}))

    def caido(request):
        return httpx.Response(503, text="mantenimiento")

    real = httpx.AsyncClient
    monkeypatch.setattr(sb.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(caido), **kw))
    monkeypatch.setattr(sb, "_RETRIES", 0)

    async def fake_log(**kw):
        return None

    monkeypatch.setattr("app.admin.event_log.log_event", fake_log)
    s = _run(refresh.run_refresh(["IMF"], trigger="prueba", dense=False))
    assert s["proveedores"]["IMF"]["conservado"] and not s["ok"]
    assert scat.get_external_catalog().indicator("IMF:LUR:PER") is not None


def test_tope_de_costo_de_embeddings():
    from app.sources.refresh import EMBED_USD_PER_MTOK, within_budget

    docs = [{"content": "x" * 4000} for _ in range(10)]  # ~1 008 tokens cada una
    chosen, tokens = within_budget(docs, max_usd=3 * 1008 * EMBED_USD_PER_MTOK / 1e6)
    assert len(chosen) == 3 and tokens <= 3 * 1008
    assert within_budget(docs, 0.0)[0] == []


def test_programador_desactivado_con_intervalo_cero(monkeypatch):
    from app.sources import refresh

    monkeypatch.setenv("SOURCES_CATALOG_INTERVAL_HOURS", "0")
    assert refresh.start_scheduler() is None
    assert refresh.next_run_iso({}) is None


# ---------------------------------------------------------------------------
# Planificador (catálogo semilla; sin LLM)
# ---------------------------------------------------------------------------


@pytest.fixture
def sin_llm(monkeypatch):
    from app.nlq import llm_orchestrator as orch

    monkeypatch.setenv("OPENAI_API_KEY", "")
    orch.reset_openai_circuit()
    yield orch


def test_paises_y_fuente_en_la_pregunta():
    from app.sources.planning import detect_countries, detect_source, source_intent

    assert detect_countries("PBI per cápita de Perú, Chile y Colombia") == ["PER", "CHL", "COL"]
    assert detect_countries("inflación en EE.UU. y la zona euro") == ["USA", "EUU"]
    assert detect_source("según el Banco Mundial") == "WB" and detect_source("proyección del FMI") == "IMF"
    # Temas internacionales que publica el BCRP: nombrar el país no cambia de fuente.
    assert not source_intent("tipo de cambio del real brasileño").foreign
    assert source_intent("tasa de desempleo en Francia").foreign


@pytest.mark.parametrize(("texto", "esperado", "tipo"), [
    ("PBI per cápita de Perú, Chile y Colombia",
     ["WB:NY.GDP.PCAP.CD:PER", "WB:NY.GDP.PCAP.CD:CHL", "WB:NY.GDP.PCAP.CD:COL"], "overview"),
    ("inflación de Perú vs Chile según el Banco Mundial",
     ["WB:FP.CPI.TOTL.ZG:PER", "WB:FP.CPI.TOTL.ZG:CHL"], "comparison"),
    ("tasa de desempleo en Francia", ["IMF:LUR:FRA"], "evolution"),
    ("deuda pública según el MEF", ["MEF:DATA_DGTP_ADEUDADO.TOTAL:PER"], "evolution"),
    ("esperanza de vida en el Perú", ["WB:SP.DYN.LE00.IN:PER"], "evolution"),
])
def test_planificador_elige_la_fuente_y_expande_por_pais(sin_llm, texto, esperado, tipo):
    r = asyncio.run(sin_llm.plan_query(texto))
    assert isinstance(r, sin_llm.OrchestrationResult), r
    assert r.series == esperado and r.analysis_type == tipo
    assert r.trace["recuperacion"]["fuentes"]["externos"] >= 1


def test_proyecciones_del_fmi_llegan_al_futuro(sin_llm):
    r = asyncio.run(sin_llm.plan_query("proyecciones de inflación del FMI para Perú y Chile"))
    assert r.series == ["IMF:PCPIPCH:PER", "IMF:PCPIPCH:CHL"]
    assert r.date_to > "2027-01"


@pytest.mark.parametrize(("texto", "serie"), [
    ("inflación", "PN01271PM"),
    ("¿A cuánto estuvo el dólar en 2024?", "PN01207PM"),
    ("tipo de cambio del real brasileño", None),
])
def test_consultas_del_bcrp_no_cambian_de_fuente(sin_llm, texto, serie):
    r = asyncio.run(sin_llm.plan_query(texto))
    assert isinstance(r, sin_llm.OrchestrationResult)
    assert all(":" not in c for c in r.series)
    if serie:
        assert r.series[0] == serie


def test_otro_pais_sin_datos_externos_sigue_fuera_de_dominio(sin_llm):
    r = asyncio.run(sin_llm.plan_query("precio de la vivienda en España"))
    assert isinstance(r, sin_llm.OutOfDomain) and r.reason == "economía de otro país"


# ---------------------------------------------------------------------------
# Frecuencias, fuentes en gráficos y respuesta completa
# ---------------------------------------------------------------------------


def test_alineacion_mensual_a_anual_con_periodos_completos():
    from app.catalog.metadata_catalog import get_catalog
    from app.sources.align import align_frequencies

    cat = get_catalog()
    m, a = cat.get("PN01271PM"), cat.get("WB:NY.GDP.PCAP.KD:PER")
    mensual = [{"date": f"2022-{k:02d}", "value": float(k)} for k in range(1, 13)]
    mensual += [{"date": "2023-01", "value": 50.0}]  # año incompleto: se omite
    raw = {"PN01271PM": mensual, "WB:NY.GDP.PCAP.KD:PER": [{"date": "2022-01", "value": 6600.0}]}
    out, metas, nota = align_frequencies(raw, {"PN01271PM": m, "WB:NY.GDP.PCAP.KD:PER": a})
    assert out["PN01271PM"] == [{"date": "2022-01", "value": 6.5}]
    assert out["WB:NY.GDP.PCAP.KD:PER"] == raw["WB:NY.GDP.PCAP.KD:PER"]  # la anual no se toca
    assert metas["PN01271PM"].frequency == "anual" and "promedio" in nota


def test_respuesta_con_dos_fuentes_muestra_cada_fuente(monkeypatch):
    import time

    import main
    from app.analysis import report_jobs
    from app.analysis.web_context import WebContextBundle
    from app.nlq.llm_orchestrator import OrchestrationResult, reset_openai_circuit

    monkeypatch.setenv("OPENAI_API_KEY", "")
    reset_openai_circuit()

    async def fake_fetch(codes, date_from, date_to, language="esp"):
        obs = {}
        for c in codes:
            if c.startswith("WB:"):
                obs[c] = [{"date": f"{y}-01", "value": 6000.0 + 100 * (y - 2015)} for y in range(2015, 2025)]
            else:
                obs[c] = [{"date": f"{y}-{m:02d}", "value": 2.0 + m / 10 + (y - 2015) / 5}
                          for y in range(2015, 2025) for m in range(1, 13)]
        return {"observations": obs, "api_names": {}}

    async def fake_web(*a, **k):
        return WebContextBundle()

    async def fake_register(**k):
        return None

    monkeypatch.setattr(main, "fetch_series_async", fake_fetch)
    monkeypatch.setattr(main, "fetch_web_context", fake_web)
    monkeypatch.setattr(main, "register_query", fake_register)
    report_jobs.clear()
    req = main.NLQueryRequest(query_text="inflación del Perú vs PBI per cápita según el Banco Mundial",
                              report_mode="sync")
    res = OrchestrationResult(["PN01271PM", "WB:NY.GDP.PCAP.KD:PER"], "2015-01", "2024-12",
                              "comparison", 0.9, "x", period_explicit=True)
    out = asyncio.run(main._build_query_response(req, res, time.monotonic())).model_dump()
    md = out["metadata"]
    assert "Banco Mundial (WDI)" in md["source"] and "Banco Central de Reserva del Perú" in md["source"]
    assert md["sources"]["WB:NY.GDP.PCAP.KD:PER"] == "Banco Mundial (WDI)"
    assert "promedio" in (md["period_note"] or "")  # mensual agregada a anual, con aviso
    mixed = [c for c in out["charts"] if len(c["series"]) == 2 and len(c["metadata"].get("series_codes") or []) == 2]
    assert mixed and any("(Banco Mundial)" in s["name"] for c in mixed for s in c["series"])
    report_jobs.clear()


def test_rutas_de_administracion(monkeypatch):
    from fastapi.testclient import TestClient

    import main
    from app.security.auth import require_admin
    from app.sources import refresh

    lanzadas: list = []

    async def fake_run(providers=None, **kw):
        lanzadas.append((providers, kw))
        return {"ok": True}

    monkeypatch.setattr(refresh, "run_refresh", fake_run)
    main.app.dependency_overrides[require_admin] = lambda: "admin"
    try:
        client = TestClient(main.app)
        estado = client.get("/admin/fuentes-datos/estado").json()
        assert {"ultima_corrida", "proxima_corrida", "catalogo", "en_curso", "intervalo_horas"} <= set(estado)
        assert estado["catalogo"]["por_proveedor"]["WB"] > 0
        r = client.post("/admin/fuentes-datos/actualizar", json={"proveedores": ["wb", "xx"]}).json()
        assert r["lanzada"] and r["proveedores"] == ["WB"]
    finally:
        main.app.dependency_overrides.clear()


def test_llm_con_un_concepto_que_nombra_un_solo_pais_compara_todos(monkeypatch):
    """El LLM deja UN concepto («PBI per cápita de Perú») tras quitar repetidos: los otros
    países de la pregunta se suman y no se elige una unidad en moneda nacional."""
    from app.nlq import llm_orchestrator as orch
    from tests import llm_falso

    llm_falso.install(monkeypatch, llm_falso.FakeOpenAI(
        frame=llm_falso.frame_data([{"mencion": "PBI per cápita de Perú",
                                     "indicador": "Producto Bruto Interno per cápita"}], relacion="comparar"),
        selection=llm_falso.first_candidates,
    ))
    r = asyncio.run(orch.plan_query("Compara el PBI per cápita de Perú, Chile y Colombia"))
    assert isinstance(r, orch.OrchestrationResult), r
    assert [c.split(":")[-1] for c in r.series] == ["PER", "CHL", "COL"]
    assert len({c.rsplit(":", 1)[0] for c in r.series}) == 1  # el mismo indicador
    ind = scat.get_external_catalog().indicator(r.series[0])
    assert "UMN" not in ind.unit and r.analysis_type == "overview"


def test_etiquetas_de_series_externas_llevan_el_pais():
    from app.catalog.display_labels import display_label
    from app.catalog.metadata_catalog import get_catalog

    meta = get_catalog().get("WB:NY.GDP.PCAP.KD:CHL")
    for level in ("ciudadano", "estudiante"):
        assert display_label(meta.name_short, level=level, meta=meta) == "PIB per cápita (Chile)"
    assert display_label(meta.name_short, level="profesional", meta=meta) == meta.name_short
    # Una vista derivada («Brecha») no toma el nombre de la serie externa.
    assert "Chile" not in display_label("Brecha", level="estudiante", meta=meta)
