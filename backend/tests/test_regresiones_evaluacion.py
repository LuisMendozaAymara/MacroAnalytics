"""Regresiones de los errores detectados en la evaluación de la tesis (rama ajuste-rag)."""

import asyncio

import httpx

from app.bcrp import bcrp_client


def _mock_bcrp(monkeypatch, handler):
    """Sustituye los clientes httpx del módulo por unos con transporte simulado."""
    transport = httpx.MockTransport(handler)
    real_async, real_sync = httpx.AsyncClient, httpx.Client
    monkeypatch.setattr(
        bcrp_client.httpx, "AsyncClient",
        lambda **kw: real_async(transport=transport, **kw),
    )
    monkeypatch.setattr(
        bcrp_client.httpx, "Client",
        lambda **kw: real_sync(transport=transport, **kw),
    )


# Respuestas reales de la API: cada código devuelve su propia columna.
_SERIES = {
    "PN01276PM": ("IPC SAE (var% mensual)", "0.009"),
    "PN01277PM": ("IPC SAE (var% 12 meses)", "2.86"),
}


def _handler_por_codigo(request: httpx.Request) -> httpx.Response:
    codes = request.url.path.split("/api/")[1].split("/")[0].split("-")
    # Simula el comportamiento real: columnas ordenadas por código, no por la URL.
    codes = sorted(codes)
    return httpx.Response(200, json={
        "config": {"series": [{"name": _SERIES[c][0]} for c in codes]},
        "periods": [{"name": "Ene.2024", "values": [_SERIES[c][1] for c in codes]}],
    })


def test_bug1_series_no_se_intercambian(monkeypatch):
    _mock_bcrp(monkeypatch, _handler_por_codigo)
    codes = ["PN01277PM", "PN01276PM"]
    for fetched in (
        bcrp_client.fetch_series(codes, "2024-01", "2024-01"),
        asyncio.run(bcrp_client.fetch_series_async(codes, "2024-01", "2024-01")),
    ):
        assert fetched["observations"]["PN01277PM"][0]["value"] == 2.86
        assert fetched["observations"]["PN01276PM"][0]["value"] == 0.009
        assert "12 meses" in fetched["api_names"]["PN01277PM"]
        assert "mensual" in fetched["api_names"]["PN01276PM"]


def test_bug1_una_serie_sin_datos_no_tumba_las_demas(monkeypatch):
    def handler(request):
        if "PN01276PM" in request.url.path:
            return httpx.Response(200, json={"config": {}, "periods": []})
        return _handler_por_codigo(request)

    _mock_bcrp(monkeypatch, handler)
    fetched = asyncio.run(
        bcrp_client.fetch_series_async(["PN01277PM", "PN01276PM"], "2024-01", "2024-01")
    )
    assert fetched["observations"]["PN01276PM"] == []
    assert fetched["observations"]["PN01277PM"][0]["value"] == 2.86
