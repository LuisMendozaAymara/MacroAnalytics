"""BCRP como un proveedor más: envuelve ``app.bcrp.bcrp_client`` (códigos sin prefijo).

El catálogo del BCRP sigue viniendo del CSV de metadatos / Supabase (``catalog_store``);
aquí solo se adapta la consulta de datos a la interfaz común."""
from __future__ import annotations

from app.sources.base import DiscoveryResult, ExternalIndicator, Provider

LABEL = "Banco Central de Reserva del Perú"


class BcrpProvider(Provider):
    key = "BCRP"
    label = LABEL

    async def discover(self, previous: dict[str, ExternalIndicator]) -> DiscoveryResult:
        # El catálogo BCRP tiene su propia importación (scripts/import_metadata_catalog.py).
        return DiscoveryResult(stats={"nota": "catálogo propio (CSV/Supabase)"})

    async def fetch(self, codes: list[str], date_from: str, date_to: str) -> dict:
        from app.bcrp import bcrp_client

        return await bcrp_client.fetch_series_async(codes, date_from, date_to)
