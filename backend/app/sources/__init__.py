"""Fuentes de datos: BCRP (sin prefijo) + Banco Mundial, FMI, MEF e INEI (con prefijo).

``fetch_series_async`` reparte los códigos por proveedor, consulta cada uno en paralelo y
une las observaciones con la misma forma que BCRPData; si todas las series fallan propaga
el error (``BcrpNoDataError`` si fue falta de datos), como el cliente del BCRP.
"""
from __future__ import annotations

import asyncio
from datetime import date
from typing import Iterable, Optional

from app.sources.base import (
    EXTERNAL_PROVIDERS,
    HOME_COUNTRY,
    Provider,
    SourceError,
    SourceNoDataError,
    is_external,
    provider_of,
    split_code,
)
from app.sources.catalog import PROVIDER_LABELS, PROVIDER_SHORT, get_external_catalog

__all__ = [
    "EXTERNAL_PROVIDERS", "PROVIDER_LABELS", "PROVIDER_SHORT", "SourceError", "SourceNoDataError",
    "fetch_series_async", "get_provider", "is_external", "provider_of", "source_label",
    "sources_text", "allows_future", "max_month", "publisher_phrase",
]

_providers: dict[str, Provider] = {}


def get_provider(key: str) -> Provider:
    if not _providers:
        from app.sources.bcrp import BcrpProvider
        from app.sources.imf import ImfProvider
        from app.sources.inei import IneiProvider
        from app.sources.mef import MefProvider
        from app.sources.worldbank import WorldBankProvider

        for cls in (BcrpProvider, WorldBankProvider, ImfProvider, MefProvider, IneiProvider):
            _providers[cls.key] = cls()
    return _providers[key]


async def fetch_series_async(codes: list[str], date_from: str, date_to: str, language: str = "esp") -> dict:
    """Observaciones de códigos de cualquier proveedor (orden de ``codes`` conservado)."""
    from app.bcrp.bcrp_client import BcrpApiError, BcrpNoDataError

    codes = list(codes)
    groups: dict[str, list[str]] = {}
    for c in codes:
        groups.setdefault(provider_of(c), []).append(c)
    if list(groups) == ["BCRP"]:
        from app.bcrp import bcrp_client

        return await bcrp_client.fetch_series_async(codes, date_from, date_to, language)

    async def run(key: str, group: list[str]):
        try:
            return await get_provider(key).fetch(group, date_from, date_to)
        except BcrpApiError as exc:
            return exc
        except Exception as exc:  # un proveedor defectuoso no debe tumbar la consulta
            return SourceError(f"Error de la fuente {PROVIDER_SHORT.get(key, key)}: {type(exc).__name__}")

    keys = list(groups)
    results = await asyncio.gather(*(run(k, groups[k]) for k in keys))
    observations: dict[str, list[dict]] = {}
    api_names: dict[str, str] = {}
    errors: list[BcrpApiError] = []
    for k, res in zip(keys, results):
        if isinstance(res, BcrpApiError):
            errors.append(res)
            for c in groups[k]:
                observations[c] = []
            continue
        observations.update(res.get("observations") or {})
        api_names.update(res.get("api_names") or {})
    if errors and len(errors) == len(keys):
        no_data = [e for e in errors if isinstance(e, BcrpNoDataError)]
        raise no_data[0] if len(no_data) == len(errors) else next(
            e for e in errors if not isinstance(e, BcrpNoDataError))
    return {"observations": {c: observations.get(c, []) for c in codes}, "api_names": api_names}


# ---------------------------------------------------------------------------
# Etiquetas de fuente (gráficos, cabecera, informe)
# ---------------------------------------------------------------------------


def source_label(code: str) -> str:
    """«Banco Central de Reserva del Perú», «Banco Mundial (WDI)», «FMI — World Economic
    Outlook (October 2026)», «MEF — Servicio de deuda - Saldo adeudado»…"""
    p = provider_of(code)
    if p == "BCRP":
        return PROVIDER_LABELS["BCRP"]
    ind = get_external_catalog().indicator(code)
    return (ind.source_label if ind and ind.source_label else PROVIDER_LABELS.get(p, p))


def sources_text(codes: Iterable[Optional[str]]) -> str:
    """Fuentes distintas de un conjunto de series, en orden («A; B»)."""
    labels: list[str] = []
    for c in codes:
        if not c:
            continue
        lbl = source_label(c)
        if lbl not in labels:
            labels.append(lbl)
    return "; ".join(labels) or PROVIDER_LABELS["BCRP"]


def publisher_phrase(codes: Iterable[str]) -> str:
    """«el BCRP», «el Banco Mundial» o «las fuentes» (textos de avisos al usuario)."""
    provs = {provider_of(c) for c in codes if c}
    if len(provs) == 1:
        p = provs.pop()
        return {"BCRP": "el BCRP", "WB": "el Banco Mundial", "IMF": "el FMI", "MEF": "el MEF",
                "INEI": "el INEI"}.get(p, "la fuente")
    return "las fuentes"


def allows_future(codes: Iterable[str]) -> bool:
    """Alguna serie publica proyecciones (FMI WEO): se admiten periodos futuros."""
    cat = get_external_catalog()
    for c in codes:
        if provider_of(c) == "BCRP":
            continue
        ind = cat.indicator(c)
        if ind is not None and ind.projections_from:
            return True
    return False


def max_month(codes: Iterable[str]) -> str:
    """Último mes que se puede pedir: hoy, o el fin de las proyecciones del FMI."""
    today = date.today()
    limit = f"{today.year}-{today.month:02d}"
    cat = get_external_catalog()
    for c in codes:
        ind = cat.indicator(c) if is_external(c) else None
        if ind is None or not ind.projections_from:
            continue
        _p, _i, country = split_code(c)
        cov = ind.coverage.get(country) or ind.coverage.get(HOME_COUNTRY) or []
        if len(cov) == 2 and str(cov[1])[:4].isdigit():
            limit = max(limit, f"{str(cov[1])[:4]}-12")
    return limit
