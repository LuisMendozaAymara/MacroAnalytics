
from __future__ import annotations

import asyncio
import calendar
import os
import re
import time
from collections import OrderedDict
from datetime import date
from typing import Optional

import httpx

BCRP_API_BASE = "https://estadisticas.bcrp.gob.pe/estadisticas/series/api"
DEFAULT_TIMEOUT = 45.0
MAX_SERIES_PER_REQUEST = 10

# Caché en memoria de las respuestas por serie (clave = URL: código, periodo en el formato
# BCRP de su frecuencia e idioma). El BCRP publica con rezago de días o semanas, así que
# reutilizar una respuesta unas horas no cambia las cifras y evita pedir de nuevo la misma
# serie en consultas repetidas o solapadas (popular, vistas previas, comparaciones).
_CACHE_TTL_S = float(os.getenv("BCRP_CACHE_TTL_S", str(6 * 3600)))
# «Sin datos para ese rango» se guarda menos tiempo (puede publicarse un dato nuevo).
_CACHE_NODATA_TTL_S = float(os.getenv("BCRP_CACHE_NODATA_TTL_S", "900"))
_CACHE_MAX = int(os.getenv("BCRP_CACHE_MAX", "512"))
# Peticiones simultáneas a BCRPData por proceso (una por código; cortesía con la API).
_MAX_CONCURRENCY = max(1, int(os.getenv("BCRP_MAX_CONCURRENCY", "4")))

# Abreviaturas de mes que usa BCRPData. Septiembre aparece como "Sep" en las series
# mensuales y como "Set" (de "setiembre") en las diarias ("15.Set.25"); se aceptan
# también "Sept" y "Seti" para no descartar observaciones por una variante.
_MONTH_MAP = {
    "ene": "01", "feb": "02", "mar": "03", "abr": "04",
    "may": "05", "jun": "06", "jul": "07", "ago": "08",
    "sep": "09", "set": "09", "sept": "09", "seti": "09",
    "oct": "10", "nov": "11", "dic": "12",
}


class BcrpApiError(Exception):
    """Error al consultar la API del BCRP."""


class BcrpNoDataError(BcrpApiError):
    """La API respondió, pero sin observaciones para la serie y el rango pedidos.

    Se distingue del resto de errores (red, HTTP 5xx) porque no es una falla de la
    fuente: el plan puede cambiar de serie o de rango en lugar de responder 502.
    """


def series_frequency(code: str) -> str:
    """Frecuencia según la última letra del código BCRP: M, Q (trimestral), A (anual), D (diaria)."""
    last = (code or "").strip()[-1:].upper()
    return last if last in ("M", "Q", "A", "D") else "M"


def to_bcrp_period(yyyy_mm: str, frequency: str = "M", is_end: bool = False) -> str:
    """
    Convierte 'AAAA-MM' (o 'AAAA-MM-DD') al formato de rango del manual BCRP según frecuencia:
    mensual '2018-1', trimestral '2018-1' (número de trimestre), anual '2018',
    diaria '2018-1-31' (primer día del mes al inicio, último día al final).
    Enviar 'AAAA-M' a una serie anual devuelve vacío o desplaza un año, y el mes
    a una trimestral se interpreta como trimestre (verificado contra la API).
    """
    parts = yyyy_mm.split("-")
    year, month = int(parts[0]), int(parts[1]) if len(parts) > 1 else 1
    if frequency == "A":
        return f"{year}"
    if frequency == "Q":
        return f"{year}-{(month - 1) // 3 + 1}"
    if frequency == "D":
        if len(parts) > 2:
            day = int(parts[2])
        else:
            day = calendar.monthrange(year, month)[1] if is_end else 1
        return f"{year}-{month}-{day}"
    return f"{year}-{month}"


def parse_bcrp_period(name: str) -> Optional[str]:
    """
    Convierte etiquetas BCRP a YYYY-MM (mes representativo del periodo).
    Las series diarias ('02.Ene.24') se devuelven como YYYY-MM-DD; el resto del
    sistema filtra por mes con date[:7] y el frontend acepta ese formato.
    """
    name = name.strip()

    # Diaria: 02.Ene.24 (año de dos dígitos) o 02.Ene.2024
    match = re.match(r"^(\d{1,2})\.([A-Za-z]{3,4})\.(\d{2}|\d{4})$", name)
    if match:
        month = _MONTH_MAP.get(match.group(2).lower())
        if month:
            year_raw = match.group(3)
            if len(year_raw) == 2:
                # Pivote: años posteriores al actual se asumen del siglo XX.
                year = 2000 + int(year_raw)
                if year > date.today().year:
                    year -= 100
            else:
                year = int(year_raw)
            return f"{year}-{month}-{int(match.group(1)):02d}"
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

    match = re.match(r"^([A-Za-z]{3,4})\.(\d{4})$", name)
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
        # Las peticiones son de un solo código o de códigos de igual frecuencia.
        freq = series_frequency(codes[0])
        parts.append(to_bcrp_period(date_from, freq))
        parts.append(to_bcrp_period(date_to, freq, is_end=True))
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
        raise BcrpNoDataError(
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
            raise BcrpNoDataError(f"Sin datos parseables para la serie {code}.")

    return result, api_names


def _http_error(exc: Exception) -> BcrpApiError:
    """Traduce errores httpx/JSON a mensajes para el usuario."""
    if isinstance(exc, httpx.TimeoutException):
        return BcrpApiError(
            "Tiempo de espera agotado al consultar los datos. Intente un rango más corto."
        )
    if isinstance(exc, httpx.HTTPStatusError):
        # Diagnóstico de bloqueos (p. ej. el WAF delante de BCRPData): estado, cabeceras
        # de la CDN y el inicio del cuerpo, sin datos del usuario.
        from app.core.runtime_log import warn

        resp = exc.response
        cdn = {k: resp.headers.get(k) for k in ("x-cdn", "x-iinfo", "server") if resp.headers.get(k)}
        body = " ".join((resp.text or "")[:400].split())
        warn(f"[BCRP] HTTP {resp.status_code} en {resp.request.url.path} · {cdn} · {body}")
        return BcrpApiError(
            f"Error al consultar los datos (HTTP {exc.response.status_code})."
        )
    if isinstance(exc, httpx.RequestError):
        return BcrpApiError(
            "No se pudo conectar con la fuente de datos. Verifique su acceso a Internet."
        )
    return BcrpApiError("Respuesta inválida desde la fuente de datos.")


def _check_payload(payload) -> dict:
    if not isinstance(payload, dict):
        raise BcrpApiError("Formato de respuesta inesperado desde la fuente de datos.")
    return payload


def _merge_per_code(codes: list[str], results: list) -> dict:
    """
    Une las respuestas individuales (una petición por código).

    La API BCRP no respeta el orden de la URL en las columnas de una petición
    múltiple (p. ej. PN01277PM-PN01276PM devuelve primero PN01276PM) y el JSON no
    incluye el código de cada columna; por eso se pide cada serie por separado.
    Si alguna serie falla pero otras tienen datos, queda vacía (como antes, cuando
    la columna venía sin valores); si todas fallan se propaga el primer error.
    """
    observations: dict[str, list[dict]] = {}
    api_names: dict[str, str] = {}
    errors: list[BcrpApiError] = []
    for code, res in zip(codes, results):
        if isinstance(res, BcrpApiError):
            errors.append(res)
            observations[code] = []
            continue
        obs, names = res
        observations[code] = obs[code]
        api_names.update(names)
    if errors and len(errors) == len(codes):
        # Si TODAS las series vinieron vacías, el error es de falta de datos (no de red).
        no_data = [e for e in errors if isinstance(e, BcrpNoDataError)]
        raise no_data[0] if len(no_data) == len(errors) else next(
            e for e in errors if not isinstance(e, BcrpNoDataError)
        )
    return {"observations": observations, "api_names": api_names}


def _validate_codes(codes: list[str]) -> None:
    if not codes or len(codes) > MAX_SERIES_PER_REQUEST:
        raise BcrpApiError(
            f"Se requiere entre 1 y {MAX_SERIES_PER_REQUEST} códigos de serie."
        )


_cache: "OrderedDict[str, tuple[float, object]]" = OrderedDict()
_cache_stats = {"aciertos": 0, "fallos": 0}


def clear_cache() -> None:
    """Vacía la caché de respuestas (pruebas o tras reindexar)."""
    _cache.clear()
    _cache_stats.update(aciertos=0, fallos=0)


def cache_stats() -> dict:
    return {**_cache_stats, "entradas": len(_cache)}


def _copy_result(res: tuple[dict, dict]) -> tuple[dict, dict]:
    """Copia de (observaciones, nombres): quien llama puede modificar las listas."""
    obs, names = res
    return {c: [dict(p) for p in pts] for c, pts in obs.items()}, dict(names)


def _cache_get(url: str):
    entry = _cache.get(url)
    if entry is None:
        _cache_stats["fallos"] += 1
        return None
    expires, value = entry
    if time.monotonic() >= expires:
        _cache.pop(url, None)
        _cache_stats["fallos"] += 1
        return None
    _cache.move_to_end(url)
    _cache_stats["aciertos"] += 1
    if isinstance(value, BcrpNoDataError):
        return BcrpNoDataError(str(value))
    return _copy_result(value)


def _cache_put(url: str, value) -> None:
    if _CACHE_TTL_S <= 0:
        return
    if isinstance(value, BcrpNoDataError):
        ttl = _CACHE_NODATA_TTL_S
    elif isinstance(value, BcrpApiError):
        return  # errores de red/HTTP: no se guardan
    else:
        ttl = _CACHE_TTL_S
        value = _copy_result(value)
    if ttl <= 0:
        return
    _cache[url] = (time.monotonic() + ttl, value)
    _cache.move_to_end(url)
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)


# Cliente HTTP compartido (conexiones keep-alive a BCRPData) y semáforo de concurrencia.
# Se recrean si cambia el bucle de eventos (scripts con varios asyncio.run) o la clase
# del cliente (pruebas que la sustituyen por una con transporte simulado).
_shared: dict = {"loop": None, "factory": None, "client": None, "sem": None}


def _shared_client() -> tuple[httpx.AsyncClient, asyncio.Semaphore]:
    loop = asyncio.get_running_loop()
    factory = httpx.AsyncClient
    client = _shared["client"]
    if (
        client is None
        or _shared["loop"] is not loop
        or _shared["factory"] is not factory
        or getattr(client, "is_closed", False)
    ):
        client = factory(
            timeout=DEFAULT_TIMEOUT,
            limits=httpx.Limits(max_keepalive_connections=8, keepalive_expiry=120),
        )
        _shared.update(loop=loop, factory=factory, client=client,
                       sem=asyncio.Semaphore(_MAX_CONCURRENCY))
    return client, _shared["sem"]


async def aclose_shared_client() -> None:
    """Cierra el cliente compartido (apagado de la API)."""
    client = _shared.get("client")
    _shared.update(loop=None, factory=None, client=None, sem=None)
    if client is not None:
        try:
            await client.aclose()
        except Exception:
            pass


async def fetch_series_async(
    codes: list[str],
    date_from: str,
    date_to: str,
    language: str = "esp",
) -> dict:
    """Consulta cada código por separado (en paralelo, acotado) y une los resultados.

    Una petición por código (la API reordena las columnas de una petición múltiple). Las
    respuestas válidas se guardan en caché unas horas (``BCRP_CACHE_TTL_S``).
    """
    _validate_codes(codes)
    client, sem = _shared_client()

    async def _one(code: str):
        url = _build_get_url([code], date_from, date_to, language)
        cached = _cache_get(url)
        if cached is not None:
            return cached
        async with sem:
            try:
                response = await client.get(url)
                response.raise_for_status()
                payload = _check_payload(response.json())
            except (httpx.HTTPError, ValueError) as exc:
                return _http_error(exc)
            except BcrpApiError as exc:
                return exc
        try:
            result = _parse_response(payload, [code])
        except BcrpApiError as exc:
            _cache_put(url, exc)
            return exc
        _cache_put(url, result)
        return result

    results = await asyncio.gather(*(_one(c) for c in codes))
    return _merge_per_code(codes, list(results))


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
    _validate_codes(codes)
    results: list = []
    with httpx.Client(timeout=DEFAULT_TIMEOUT) as client:
        for code in codes:
            url = _build_get_url([code], date_from, date_to, language)
            try:
                response = client.get(url)
                response.raise_for_status()
                payload = _check_payload(response.json())
                results.append(_parse_response(payload, [code]))
            except (httpx.HTTPError, ValueError) as exc:
                results.append(_http_error(exc))
            except BcrpApiError as exc:
                results.append(exc)
    return _merge_per_code(codes, results)
