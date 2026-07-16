
from __future__ import annotations

import re
from typing import Optional

import httpx

BCRP_API_BASE = "https://estadisticas.bcrp.gob.pe/estadisticas/series/api"
DEFAULT_TIMEOUT = 45.0
MAX_SERIES_PER_REQUEST = 10

_MONTH_MAP = {
    "ene": "01", "feb": "02", "mar": "03", "abr": "04",
    "may": "05", "jun": "06", "jul": "07", "ago": "08",
    "sep": "09", "oct": "10", "nov": "11", "dic": "12",
}


class BcrpApiError(Exception):
    """Error al consultar la API del BCRP."""


def to_bcrp_period(yyyy_mm: str) -> str:
    """Convierte '2018-01' → '2018-1' según el manual BCRP."""
    year, month = yyyy_mm.split("-")
    return f"{year}-{int(month)}"


def parse_bcrp_period(name: str) -> Optional[str]:
    """Convierte etiquetas BCRP a YYYY-MM (mes representativo del periodo)."""
    name = name.strip()
    if re.fullmatch(r"\d{4}", name):
        return f"{name}-01"

    # Trimestral: T1.20, T3.25, T1.2024, T1-2001
    match = re.match(r"^T([1-4])[\.\-](\d{2,4})$", name, re.IGNORECASE)
    if match:
        quarter = int(match.group(1))
        year_raw = match.group(2)
        year = 2000 + int(year_raw) if len(year_raw) == 2 else int(year_raw)
        month = {1: 3, 2: 6, 3: 9, 4: 12}[quarter]
        return f"{year}-{month:02d}"

    match = re.match(r"^([A-Za-z]{3})\.(\d{4})$", name)
    if match:
        month_key = match.group(1).lower()
        year = match.group(2)
        month = _MONTH_MAP.get(month_key)
        if month:
            return f"{year}-{month}"

    match = re.match(r"^(\d{4})-(\d{1,2})$", name)
    if match:
        return f"{match.group(1)}-{int(match.group(2)):02d}"

    return None


def _parse_value(raw: str) -> Optional[float]:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() in ("nd", "n.d.", "na", "."):
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def _build_get_url(
    codes: list[str],
    date_from: Optional[str],
    date_to: Optional[str],
    language: str = "esp",
) -> str:
    if not codes or len(codes) > MAX_SERIES_PER_REQUEST:
        raise BcrpApiError(
            f"Se requiere entre 1 y {MAX_SERIES_PER_REQUEST} códigos de serie."
        )

    parts = ["-".join(codes), "json"]
    if date_from and date_to:
        parts.append(to_bcrp_period(date_from))
        parts.append(to_bcrp_period(date_to))
    parts.append(language)
    return f"{BCRP_API_BASE}/{'/'.join(parts)}"


def _api_names_by_code(payload: dict, codes: list[str]) -> dict[str, str]:
    """Nombres oficiales por código (orden de la URL = orden en config.series)."""
    config_series = (payload.get("config") or {}).get("series") or []
    names: dict[str, str] = {}
    for i, code in enumerate(codes):
        if i < len(config_series):
            name = config_series[i].get("name") or ""
            if name:
                names[code] = name.strip()
    title = (payload.get("config") or {}).get("title") or ""
    if title and len(codes) == 1 and codes[0] not in names:
        names[codes[0]] = title.strip()
    return names


def _parse_response(payload: dict, codes: list[str]) -> tuple[dict[str, list[dict]], dict[str, str]]:
    """Convierte JSON BCRP → observaciones y nombres oficiales por código."""
    periods = payload.get("periods") or []
    if not periods:
        raise BcrpApiError(
            "La API no devolvió observaciones para el rango solicitado. "
            "Verifique que las fechas estén dentro del período publicado de la serie."
        )

    result: dict[str, list[dict]] = {code: [] for code in codes}
    api_names = _api_names_by_code(payload, codes)

    for period in periods:
        date_key = parse_bcrp_period(period.get("name", ""))
        if not date_key:
            continue

        values = period.get("values") or []
        for i, code in enumerate(codes):
            if i >= len(values):
                result[code].append({"date": date_key, "value": None})
                continue
            result[code].append({
                "date": date_key,
                "value": _parse_value(values[i]),
            })

    for code in codes:
        if not result[code]:
            raise BcrpApiError(f"Sin datos parseables para la serie {code}.")

    return result, api_names


async def fetch_series_async(
    codes: list[str],
    date_from: str,
    date_to: str,
    language: str = "esp",
) -> dict[str, list[dict]]:
    url = _build_get_url(codes, date_from, date_to, language)
    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.get(url)
            response.raise_for_status()
            payload = response.json()
    except httpx.TimeoutException as exc:
        raise BcrpApiError(
            "Tiempo de espera agotado al consultar los datos. Intente un rango más corto."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise BcrpApiError(
            f"Error al consultar los datos (HTTP {exc.response.status_code})."
        ) from exc
    except httpx.RequestError as exc:
        raise BcrpApiError(
            "No se pudo conectar con la fuente de datos. Verifique su acceso a Internet."
        ) from exc
    except ValueError as exc:
        raise BcrpApiError("Respuesta inválida desde la fuente de datos.") from exc

    if not isinstance(payload, dict):
        raise BcrpApiError("Formato de respuesta inesperado desde la fuente de datos.")

    observations, api_names = _parse_response(payload, codes)
    return {"observations": observations, "api_names": api_names}


def fetch_series(
    codes: list[str],
    date_from: str,
    date_to: str,
    language: str = "esp",
) -> dict:
    """
    Versión síncrona. Retorna:
      observations: dict[código] → [{date, value}, ...]
      api_names: dict[código] → nombre oficial BCRP
    """
    url = _build_get_url(codes, date_from, date_to, language)
    try:
        with httpx.Client(timeout=DEFAULT_TIMEOUT) as client:
            response = client.get(url)
            response.raise_for_status()
            payload = response.json()
    except httpx.TimeoutException as exc:
        raise BcrpApiError(
            "Tiempo de espera agotado al consultar los datos. Intente un rango más corto."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise BcrpApiError(
            f"Error al consultar los datos (HTTP {exc.response.status_code})."
        ) from exc
    except httpx.RequestError as exc:
        raise BcrpApiError(
            "No se pudo conectar con la fuente de datos. Verifique su acceso a Internet."
        ) from exc
    except ValueError as exc:
        raise BcrpApiError("Respuesta inválida desde la fuente de datos.") from exc

    if not isinstance(payload, dict):
        raise BcrpApiError("Formato de respuesta inesperado desde la fuente de datos.")

    observations, api_names = _parse_response(payload, codes)
    return {"observations": observations, "api_names": api_names}
