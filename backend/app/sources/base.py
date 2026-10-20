"""Tipos y utilidades comunes de los proveedores de datos (BCRP, Banco Mundial, FMI, MEF, INEI).

Cada proveedor expone la misma interfaz (``Provider``):

- ``discover()``: entradas de catálogo descubiertas con los endpoints de listado de su API
  (lo hace el trabajo de actualización, nunca una consulta de usuario);
- ``fetch(codes, date_from, date_to)``: observaciones normalizadas con la MISMA forma que
  BCRPData (``{"observations": {código: [{date, value}]}, "api_names": {código: nombre}}``).

Códigos de serie: los del BCRP siguen sin prefijo (compatibilidad); el resto lleva espacio de
nombres ``PROVEEDOR:INDICADOR:PAÍS`` (ISO3), p. ej. ``WB:NY.GDP.PCAP.KD:PER`` o
``IMF:NGDP_RPCH:CHL``. MEF e INEI publican solo el Perú (``MEF:<tabla>.<serie>:PER``).

Acceso cortés: solo dominios autorizados (``data/fuentes_config.json``), tiempo de espera,
reintentos con espera creciente, concurrencia acotada por proveedor, agente de usuario
identificable y caché de respuestas con caducidad (los datos nuevos aparecen solos al vencer).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import time
import unicodedata
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from app.bcrp.bcrp_client import BcrpApiError, BcrpNoDataError
from app.paths import DATA_DIR

CONFIG_PATH = DATA_DIR / "fuentes_config.json"
# Agente de usuario veraz: el cliente HTTP real (httpx) y el proyecto. El CDN del FMI
# rechaza (403) agentes desconocidos como «MacroAnalytics/2.0» y acepta los de bibliotecas
# HTTP conocidas; no se imita a ningún navegador.
USER_AGENT = f"python-httpx/{httpx.__version__} (MacroAnalytics; prototipo de tesis UNMSM)"
HOME_COUNTRY = "PER"


class SourceError(BcrpApiError):
    """Error al consultar una fuente externa (red, HTTP, formato)."""


class SourceNoDataError(BcrpNoDataError):
    """La fuente respondió, pero sin observaciones para la serie y el rango pedidos."""


@lru_cache(maxsize=1)
def load_config() -> dict:
    """Criterios de selección de las fuentes (``data/fuentes_config.json``)."""
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def provider_config(key: str) -> dict:
    return dict(load_config().get(key) or {})


def norm(text: str) -> str:
    """Minúsculas, sin tildes ni signos, espacios simples."""
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    t = re.sub(r"[^a-z0-9%$.]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def slug(text: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", norm(text).upper()).strip("_") or "X"


def content_hash(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Códigos con espacio de nombres
# ---------------------------------------------------------------------------

EXTERNAL_PROVIDERS = ("WB", "IMF", "MEF", "INEI")


def split_code(code: str) -> tuple[str, str, str]:
    """``WB:NY.GDP.PCAP.KD:PER`` → ("WB", "NY.GDP.PCAP.KD", "PER"); BCRP → ("BCRP", code, "PER")."""
    raw = (code or "").strip()
    parts = raw.split(":")
    if len(parts) >= 3 and parts[0].upper() in EXTERNAL_PROVIDERS:
        return parts[0].upper(), ":".join(parts[1:-1]), parts[-1].upper()
    if len(parts) == 2 and parts[0].upper() in EXTERNAL_PROVIDERS:
        return parts[0].upper(), parts[1], HOME_COUNTRY
    return "BCRP", raw, HOME_COUNTRY


def provider_of(code: str) -> str:
    return split_code(code)[0]


def is_external(code: str) -> bool:
    return provider_of(code) != "BCRP"


def make_code(provider: str, indicator: str, country: str = HOME_COUNTRY) -> str:
    return f"{provider}:{indicator}:{country}".upper()


def indicator_key(code: str) -> str:
    """Clave del indicador sin país (``WB:NY.GDP.PCAP.KD``)."""
    p, ind, _c = split_code(code)
    return f"{p}:{ind}".upper()


# ---------------------------------------------------------------------------
# Entradas de catálogo (nivel indicador)
# ---------------------------------------------------------------------------


@dataclass
class ExternalIndicator:
    """Indicador de una fuente externa (las series por país se derivan de él)."""

    provider: str  # WB | IMF | MEF | INEI
    id: str  # identificador del indicador en la API (con su capitalización original)
    name: str  # nombre en español (el de la API o traducido; ver ``name_en``)
    unit: str = ""
    frequency: str = "anual"
    category: str = ""
    description: str = ""
    topics: list[str] = field(default_factory=list)
    source_label: str = ""  # «Banco Mundial (WDI)», «FMI — World Economic Outlook (October 2026)»
    dataset: str = ""
    value_kind: str = "level"
    # Cobertura por país (ISO3 → [inicio, fin] en «AAAA» o «AAAA-MM»).
    coverage: dict[str, list[str]] = field(default_factory=dict)
    # «*»: cualquier país de la tabla de países; o lista fija (MEF/INEI → ["PER"]).
    countries: Any = "*"
    # Primer año con proyecciones o estimaciones de la fuente (FMI WEO), o None.
    projections_from: Optional[int] = None
    name_en: str = ""
    # Datos propios del proveedor para ``fetch`` (URL del recurso, filtro, columna…).
    extra: dict = field(default_factory=dict)
    updated: str = ""

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.id}".upper()

    def fingerprint(self) -> str:
        """Huella del contenido que se indexa (para reindexar solo lo nuevo o cambiado)."""
        return content_hash([self.name, self.unit, self.description, self.topics, self.category,
                             self.source_label, self.coverage.get(HOME_COUNTRY), self.name_en])

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ExternalIndicator":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in known})

    def supports(self, country: str) -> bool:
        if self.countries == "*":
            return True
        return country.upper() in {str(c).upper() for c in (self.countries or [])}


def infer_value_kind(name: str, unit: str = "") -> str:
    """Tasas de variación anual («% anual», «Annual percent change») frente a niveles."""
    blob = norm(f"{name} {unit}")
    if re.search(r"% anual|crecimiento anual|annual percent change|variacion porcentual anual", blob):
        return "annual_pct"
    return "level"


_PARENS_RE = re.compile(r"\(([^()]{1,80})\)")
_UNIT_HINT_RE = re.compile(
    r"%|\$|numero|anos|dias|personas|habitantes|indice|kg|kilogram|tonelad|"
    r"hectar|kilometr|metros|por cada|por \d|precios|moneda|dolares|ratio|puntaje|escala|"
    r"kwh|tasa|valor|base"
)


def unit_from_label(name: str, fallback: str = "") -> str:
    """Unidad del nombre: el último paréntesis que describe una medida («% del PIB»,
    «US$ a precios constantes de 2015», «años»); no las aclaraciones («estimación modelada
    de la OIT»)."""
    for raw in reversed(_PARENS_RE.findall(name or "")):
        if _UNIT_HINT_RE.search(norm(raw)) or "$" in raw or "%" in raw:
            return raw.strip()
    return fallback or "—"


# ---------------------------------------------------------------------------
# HTTP cortés
# ---------------------------------------------------------------------------

DEFAULT_TIMEOUT = float(os.getenv("SOURCES_HTTP_TIMEOUT_S", "45"))
_RETRIES = int(os.getenv("SOURCES_HTTP_RETRIES", "2"))
_PER_HOST = max(1, int(os.getenv("SOURCES_MAX_CONCURRENCY", "3")))


def allowed_domain(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    domains = [d.lower() for d in load_config().get("dominios_permitidos") or []]
    return any(host == d or host.endswith("." + d) for d in domains)


_shared: dict = {"loop": None, "client": None, "factory": None, "sems": {}}


def _client() -> httpx.AsyncClient:
    loop = asyncio.get_running_loop()
    factory = httpx.AsyncClient
    client = _shared["client"]
    if client is None or _shared["loop"] is not loop or _shared["factory"] is not factory or getattr(client, "is_closed", False):
        client = factory(
            timeout=DEFAULT_TIMEOUT,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            limits=httpx.Limits(max_keepalive_connections=8, keepalive_expiry=60),
        )
        _shared.update(loop=loop, client=client, factory=factory, sems={})
    return client


def _sem(host: str) -> asyncio.Semaphore:
    sems = _shared["sems"]
    if host not in sems:
        sems[host] = asyncio.Semaphore(_PER_HOST)
    return sems[host]


async def aclose_client() -> None:
    client = _shared.get("client")
    _shared.update(loop=None, client=None, factory=None, sems={})
    if client is not None:
        try:
            await client.aclose()
        except Exception:
            pass


async def http_request(
    url: str,
    *,
    method: str = "GET",
    params: Optional[dict] = None,
    json_body: Any = None,
    headers: Optional[dict] = None,
    max_bytes: Optional[int] = None,
) -> httpx.Response:
    """Petición con dominio autorizado, tiempo de espera y reintentos (5xx, red)."""
    if not allowed_domain(url):
        raise SourceError(f"Dominio no autorizado para descargas: {urlparse(url).hostname}")
    client = _client()
    host = urlparse(url).hostname or ""
    last: Optional[Exception] = None
    for attempt in range(_RETRIES + 1):
        try:
            async with _sem(host):
                if max_bytes is not None:
                    async with client.stream(method, url, params=params, json=json_body,
                                             headers=headers) as resp:
                        if resp.status_code >= 500:
                            raise httpx.HTTPStatusError("5xx", request=resp.request, response=resp)
                        resp.raise_for_status()
                        declared = int(resp.headers.get("content-length") or 0)
                        if declared and declared > max_bytes:
                            raise SourceError(f"Recurso demasiado grande ({declared} bytes).")
                        chunks: list[bytes] = []
                        size = 0
                        async for chunk in resp.aiter_bytes():
                            size += len(chunk)
                            if size > max_bytes:
                                raise SourceError(f"Recurso demasiado grande (> {max_bytes} bytes).")
                            chunks.append(chunk)
                        return httpx.Response(resp.status_code, headers=resp.headers,
                                              content=b"".join(chunks), request=resp.request)
                resp = await client.request(method, url, params=params, json=json_body, headers=headers)
                if resp.status_code >= 500:
                    raise httpx.HTTPStatusError("5xx", request=resp.request, response=resp)
                resp.raise_for_status()
                return resp
        except SourceError:
            raise
        except httpx.HTTPStatusError as exc:
            last = exc
            if exc.response is not None and exc.response.status_code < 500:
                raise SourceError(f"La fuente respondió HTTP {exc.response.status_code}.") from exc
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last = exc
        if attempt < _RETRIES:
            await asyncio.sleep(1.5 * (attempt + 1))
    if isinstance(last, httpx.TimeoutException):
        raise SourceError("Tiempo de espera agotado al consultar la fuente de datos.")
    raise SourceError(f"No se pudo consultar la fuente de datos ({type(last).__name__}).")


async def http_json(url: str, **kw) -> Any:
    resp = await http_request(url, **kw)
    try:
        return resp.json()
    except ValueError as exc:
        raise SourceError("Respuesta inválida (no es JSON) desde la fuente de datos.") from exc


# ---------------------------------------------------------------------------
# Caché de respuestas con caducidad (frescura de los datos)
# ---------------------------------------------------------------------------

DATA_TTL_S = float(os.getenv("SOURCES_DATA_TTL_S", str(6 * 3600)))
_CACHE_MAX = int(os.getenv("SOURCES_CACHE_MAX", "128"))
_cache: "OrderedDict[str, tuple[float, Any]]" = OrderedDict()
_locks: dict[str, asyncio.Lock] = {}


def clear_cache() -> None:
    _cache.clear()
    _locks.clear()


def cache_get(key: str) -> Any:
    entry = _cache.get(key)
    if entry is None:
        return None
    if time.monotonic() >= entry[0]:
        _cache.pop(key, None)
        return None
    _cache.move_to_end(key)
    return entry[1]


def cache_put(key: str, value: Any, ttl: float = DATA_TTL_S) -> None:
    if ttl <= 0:
        return
    _cache[key] = (time.monotonic() + ttl, value)
    _cache.move_to_end(key)
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)


async def cached(key: str, loader, ttl: float = DATA_TTL_S) -> Any:
    """Valor en caché o ``await loader()`` (una sola descarga concurrente por clave)."""
    hit = cache_get(key)
    if hit is not None:
        return hit
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        hit = cache_get(key)
        if hit is not None:
            return hit
        value = await loader()
        cache_put(key, value, ttl)
        return value


# ---------------------------------------------------------------------------
# Interfaz de proveedor
# ---------------------------------------------------------------------------


@dataclass
class DiscoveryResult:
    indicators: list[ExternalIndicator] = field(default_factory=list)
    countries: dict[str, str] = field(default_factory=dict)  # ISO3 → nombre en español
    stats: dict = field(default_factory=dict)  # descubiertos, descartados y por qué
    errors: list[str] = field(default_factory=list)
    llm_usd: float = 0.0


class Provider:
    key = ""
    label = ""

    async def discover(self, previous: dict[str, ExternalIndicator]) -> DiscoveryResult:
        raise NotImplementedError

    async def fetch(self, codes: list[str], date_from: str, date_to: str) -> dict:
        raise NotImplementedError


def year_of(ym: str) -> int:
    return int(str(ym)[:4])


def annual_date(year: int | str) -> str:
    """Fecha de una observación anual (misma convención que BCRPData: «AAAA-01»)."""
    return f"{int(year):04d}-01"


def merge_results(codes: list[str], results: list) -> dict:
    """Une resultados por código como ``bcrp_client._merge_per_code`` (si todos fallan, error)."""
    observations: dict[str, list[dict]] = {}
    api_names: dict[str, str] = {}
    errors: list[BcrpApiError] = []
    for code, res in zip(codes, results):
        if isinstance(res, BcrpApiError):
            errors.append(res)
            observations[code] = []
            continue
        if isinstance(res, BaseException):
            errors.append(SourceError(str(res)))
            observations[code] = []
            continue
        obs, name = res
        observations[code] = obs
        if name:
            api_names[code] = name
    if errors and len(errors) == len(codes):
        no_data = [e for e in errors if isinstance(e, BcrpNoDataError)]
        raise no_data[0] if len(no_data) == len(errors) else next(
            e for e in errors if not isinstance(e, BcrpNoDataError)
        )
    return {"observations": observations, "api_names": api_names}
