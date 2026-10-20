"""Cliente HTTP cortés para proyectos.inei.gob.pe.

- Consulta ``robots.txt`` al empezar cada corrida y respeta sus reglas (404 = sin
  restricciones; 401/403 = todo prohibido, como indica el estándar).
- Una petición a la vez, con pausa mínima de 2 s (``pausa_s`` de la configuración, nunca
  menos), agente de usuario que identifica al proyecto de tesis y solo dominios autorizados.
- Detección de bloqueos (403/429/503, páginas anti-bots, captcha): se detiene y lo informa;
  nunca intenta evadirlos ni resuelve captchas.
- Tope de bytes por corrida: una descarga que no cabe no se empieza.
"""
from __future__ import annotations

import asyncio
import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.fuentes.descubrimiento import es_bloqueo, motivo_bloqueo

MIN_PAUSE_S = 2.0


class AccesoBloqueado(Exception):
    """robots.txt lo prohíbe o el sitio respondió con una protección: se detiene la corrida."""


class PresupuestoAgotado(Exception):
    """La descarga no cabe en el tope de MB de la corrida."""


def encode_form(params: dict[str, str], encoding: str) -> bytes:
    """Cuerpo ``application/x-www-form-urlencoded`` en la codificación del sitio (cp1252):
    los valores de los combos llevan tildes y rayas largas («EPEN – CIUDADES»)."""
    parts = [f"{quote(str(k), safe='')}={quote(str(v).encode(encoding, 'replace'), safe='')}"
             for k, v in params.items()]
    return "&".join(parts).encode("ascii")


@dataclass
class ClienteInei:
    config: dict
    transport: Any = None  # httpx.MockTransport en las pruebas
    max_bytes: float = float("inf")
    peticiones: int = 0
    bytes_descargados: int = 0
    _ultimo: float = 0.0
    _client: Optional[httpx.AsyncClient] = None
    _robots: Optional[RobotFileParser] = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    sleep: Any = None  # inyectable (pruebas sin espera real)

    @property
    def pausa(self) -> float:
        return max(MIN_PAUSE_S, float(self.config.get("pausa_s", MIN_PAUSE_S)))

    async def __aenter__(self) -> "ClienteInei":
        self._client = httpx.AsyncClient(
            headers={"User-Agent": self.config.get("user_agent", "MacroAnalytics (tesis UNMSM)"),
                     "Accept-Language": "es-PE,es;q=0.9"},
            timeout=float(self.config.get("timeout_s", 120)),
            follow_redirects=False,
            transport=self.transport,
        )
        await self._load_robots()
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client is not None:
            await self._client.aclose()

    # -- reglas de acceso ------------------------------------------------------
    async def _load_robots(self) -> None:
        url = self.config.get("robots") or f"{self.config.get('sitio', '').rstrip('/')}/robots.txt"
        rp = RobotFileParser()
        resp = await self._send("GET", url, check_robots=False)
        if resp.status_code in (401, 403):
            rp.disallow_all = True
        elif resp.status_code >= 400:
            rp.allow_all = True  # sin robots.txt: no hay restricciones declaradas
        else:
            rp.parse(resp.content.decode("utf-8", "ignore").splitlines())
        self._robots = rp
        self.robots_estado = f"HTTP {resp.status_code}" + (" (sin robots.txt)" if resp.status_code == 404 else "")

    def _check(self, url: str) -> None:
        host = (urlsplit(url).hostname or "").lower()
        allowed = [d.lower() for d in self.config.get("dominios_permitidos") or []]
        if urlsplit(url).scheme != "https" or not any(host == d or host.endswith("." + d) for d in allowed):
            raise AccesoBloqueado(f"dominio no autorizado: {host}")
        ua = self.config.get("user_agent", "*")
        if self._robots is not None and not self._robots.can_fetch(ua, url):
            raise AccesoBloqueado(f"robots.txt no permite {urlsplit(url).path}")

    async def _pause(self) -> None:
        wait = self.pausa - (time.monotonic() - self._ultimo)
        if wait > 0:
            await (self.sleep or asyncio.sleep)(wait)
        self._ultimo = time.monotonic()

    async def _send(self, method: str, url: str, *, content: bytes | None = None,
                    headers: dict | None = None, check_robots: bool = True) -> httpx.Response:
        if check_robots:
            self._check(url)
        assert self._client is not None
        tries = 1 + int(self.config.get("reintentos", 2))
        last: Exception | None = None
        async with self._lock:  # secuencial: nunca dos peticiones a la vez
            for attempt in range(tries):
                await self._pause()
                self.peticiones += 1
                try:
                    resp = await self._client.request(method, url, content=content, headers=headers)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last = exc
                    if attempt + 1 < tries:
                        await (self.sleep or asyncio.sleep)(self.pausa * (attempt + 2))
                    continue
                if resp.status_code >= 500 and resp.status_code != 503 and attempt + 1 < tries:
                    last = IOError(f"HTTP {resp.status_code}")
                    await (self.sleep or asyncio.sleep)(self.pausa * (attempt + 2))
                    continue
                if check_robots:
                    self._detect_block(resp)
                return resp
        raise IOError(f"{type(last).__name__}: {last}")

    def _detect_block(self, resp: httpx.Response) -> None:
        head = resp.content[:60000]
        ctype = resp.headers.get("content-type", "")
        if es_bloqueo(resp.status_code, ctype, head, self.config.get("marcas_bloqueo") or []):
            raise AccesoBloqueado(f"{urlsplit(str(resp.url)).hostname}: "
                                  f"{motivo_bloqueo(resp.status_code, head, self.config.get('marcas_bloqueo') or [])}")

    # -- operaciones -------------------------------------------------------------
    async def post_form(self, url: str, params: dict[str, str]) -> str:
        enc = self.config.get("codificacion", "cp1252")
        resp = await self._send("POST", url, content=encode_form(params, enc),
                                headers={"Content-Type": "application/x-www-form-urlencoded"})
        if resp.status_code >= 400:
            raise IOError(f"HTTP {resp.status_code} en {urlsplit(url).path}")
        return resp.content.decode(enc, "replace")

    async def get_text(self, url: str) -> str:
        resp = await self._send("GET", url)
        if resp.status_code >= 400:
            raise IOError(f"HTTP {resp.status_code} en {urlsplit(url).path}")
        return resp.content.decode(self.config.get("codificacion", "cp1252"), "replace")

    async def head(self, url: str) -> dict:
        """Tamaño, ETag, Last-Modified y redirección (sin seguirla) de un recurso."""
        resp = await self._send("HEAD", url)
        return {
            "status": resp.status_code,
            "bytes": int(resp.headers.get("content-length") or 0),
            "etag": resp.headers.get("etag") or "",
            "last_modified": resp.headers.get("last-modified") or "",
            "location": resp.headers.get("location") or "",
        }

    async def zip_members(self, url: str) -> list[tuple[str, int]]:
        """(nombre, bytes) de los archivos de un ZIP remoto leyendo SOLO su directorio central
        (dos peticiones Range): sirve para inspeccionar productos de cientos de MB sin bajarlos."""
        import struct

        head = await self.head(url)
        size = head["bytes"]
        if head["status"] >= 400 or size < 22:
            raise IOError(f"HTTP {head['status']} al inspeccionar {urlsplit(url).path}")
        tail = await self._range(url, max(0, size - 65536), size - 1)
        i = tail.rfind(b"PK\x05\x06")
        if i < 0:
            raise IOError("no se encontró el directorio central del ZIP")
        _sig, _d, _cd, _n1, _n, cd_size, cd_off, _c = struct.unpack("<IHHHHIIH", tail[i:i + 22])
        cd = await self._range(url, cd_off, cd_off + cd_size - 1)
        out: list[tuple[str, int]] = []
        p = 0
        while p + 46 <= len(cd) and cd[p:p + 4] == b"PK\x01\x02":
            usize = struct.unpack("<I", cd[p + 24:p + 28])[0]
            nl, el, cl = struct.unpack("<HHH", cd[p + 28:p + 34])
            name = cd[p + 46:p + 46 + nl].decode("cp437", "replace")
            if not name.endswith("/"):
                out.append((name, usize))
            p += 46 + nl + el + cl
        return out

    async def _range(self, url: str, start: int, end: int) -> bytes:
        resp = await self._send("GET", url, headers={"Range": f"bytes={start}-{end}"})
        if resp.status_code != 206:
            raise IOError(f"el servidor no admite lecturas parciales (HTTP {resp.status_code})")
        self.bytes_descargados += len(resp.content)
        return resp.content

    async def download(self, url: str, dest: Path, *, max_file_bytes: float) -> tuple[str, int]:
        """Descarga a ``dest`` (archivo temporal + renombrado) → (sha256, bytes)."""
        self._check(url)
        assert self._client is not None
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        sha = hashlib.sha256()
        size = 0
        async with self._lock:
            await self._pause()
            self.peticiones += 1
            async with self._client.stream("GET", url) as resp:
                if resp.status_code >= 400:
                    body = await resp.aread()
                    if es_bloqueo(resp.status_code, resp.headers.get("content-type", ""), body[:60000],
                                  self.config.get("marcas_bloqueo") or []):
                        raise AccesoBloqueado(motivo_bloqueo(resp.status_code, body[:60000],
                                                             self.config.get("marcas_bloqueo") or []))
                    raise IOError(f"HTTP {resp.status_code} al descargar {urlsplit(url).path}")
                declared = int(resp.headers.get("content-length") or 0)
                if declared and declared > max_file_bytes:
                    raise PresupuestoAgotado(f"archivo de {declared / 1e6:.0f} MB supera el tope por archivo")
                if declared and self.bytes_descargados + declared > self.max_bytes:
                    raise PresupuestoAgotado("no cabe en el tope de MB de la corrida")
                ctype = resp.headers.get("content-type", "")
                with tmp.open("wb") as fh:
                    first = True
                    async for chunk in resp.aiter_bytes():
                        if first:
                            first = False
                            if "html" in ctype.lower() and es_bloqueo(resp.status_code, ctype, chunk[:60000],
                                                                       self.config.get("marcas_bloqueo") or []):
                                raise AccesoBloqueado("página anti-bots en lugar del archivo")
                        size += len(chunk)
                        if size > max_file_bytes or self.bytes_descargados + size > self.max_bytes:
                            fh.close()
                            tmp.unlink(missing_ok=True)
                            raise PresupuestoAgotado("la descarga superó el tope de MB")
                        sha.update(chunk)
                        fh.write(chunk)
        self.bytes_descargados += size
        tmp.replace(dest)
        return sha.hexdigest(), size
