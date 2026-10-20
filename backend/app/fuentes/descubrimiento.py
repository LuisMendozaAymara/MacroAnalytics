"""Descubrimiento de publicaciones en las páginas índice oficiales y cliente HTTP respetuoso.

Nada de listas fijas de documentos: en cada ejecución se leen las páginas índice de
``data/fuentes_documentos.json`` y se siguen sus enlaces según reglas (expresiones
regulares) tolerantes a cambios de maquetación. Si un índice no devuelve enlaces se
registra y se sigue con las demás fuentes.

El cliente solo visita dominios permitidos, se identifica como proyecto de tesis, hace
una petición a la vez con pausa entre peticiones y, si un sitio responde con una página
anti-bots (Imperva/Incapsula, captcha…), marca el dominio como bloqueado en esa
ejecución y NO intenta evadirlo.
"""
from __future__ import annotations

import asyncio
import html as _html
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin, urlsplit, urlunsplit

from app.fuentes.texto import fecha_es, meses_mencionados
from app.paths import DATA_DIR

CONFIG_PATH = DATA_DIR / "fuentes_documentos.json"


def cargar_config(path: Path | None = None) -> dict:
    return json.loads((path or CONFIG_PATH).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Lectura de páginas índice y de detalle (funciones puras)
# ---------------------------------------------------------------------------

_A_RE = re.compile(r"<a\b([^>]*)>(.*?)</a\s*>", re.I | re.S)
_HREF_RE = re.compile(r"""href\s*=\s*(["'])(.*?)\1""", re.I | re.S)
_ALT_RE = re.compile(r"""alt\s*=\s*(["'])(.*?)\1""", re.I | re.S)


def _plano(fragment: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def enlaces(html: str, base_url: str) -> list[tuple[str, str]]:
    """Enlaces ``<a href>`` absolutos con su texto, en orden y sin repetir URL."""
    out: list[tuple[str, str]] = []
    pos: dict[str, int] = {}
    for m in _A_RE.finditer(html or ""):
        h = _HREF_RE.search(m.group(1))
        if not h:
            continue
        href = _html.unescape(h.group(2).strip())
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        url = urljoin(base_url, href)
        text = _plano(m.group(2))
        if not text:  # enlace de imagen: su texto alternativo
            alt = _ALT_RE.search(m.group(2))
            text = _plano(alt.group(2)) if alt else ""
        if url in pos:
            # El mismo enlace puede aparecer dos veces (imagen y título): se completa el texto.
            if not out[pos[url]][1] and text:
                out[pos[url]] = (url, text)
            continue
        pos[url] = len(out)
        out.append((url, text))
    return out


def _norm(text: str) -> str:
    import unicodedata

    t = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in t if not unicodedata.combining(ch)).lower()


@dataclass
class Candidato:
    """Publicación descubierta en un índice (aún sin descargar)."""

    fuente_id: str
    url: str  # página de detalle o documento directo
    texto: str = ""
    directo: bool = False  # True si ``url`` ya es el documento (PDF/HTML)


def descubrir_en_listado(html: str, base_url: str, fuente: dict) -> list[Candidato]:
    """Candidatos de una página índice según las reglas de la fuente.

    - ``enlace_documento``: regex de enlaces directos al documento (p. ej. PDF del BCRP).
    - ``enlace_detalle``: regex de páginas de detalle (p. ej. gob.pe), de las que luego se
      toma el PDF con ``enlace_pdf``.
    - Respaldo tolerante: si ninguna regla encuentra nada, se aceptan enlaces a PDF cuyo
      texto o URL contenga alguna de ``palabras_clave``.
    Se respeta el orden de la página (las páginas índice listan primero lo más reciente).
    """
    links = enlaces(html, base_url)
    out: list[Candidato] = []
    seen: set[str] = set()

    def add(url: str, text: str, directo: bool) -> None:
        key = url.split("#")[0]
        if key not in seen:
            seen.add(key)
            out.append(Candidato(fuente["id"], key, text, directo))

    doc_re = re.compile(fuente["enlace_documento"], re.I) if fuente.get("enlace_documento") else None
    det_re = re.compile(fuente["enlace_detalle"], re.I) if fuente.get("enlace_detalle") else None
    for url, text in links:
        path = urlsplit(url).path + (f"?{urlsplit(url).query}" if urlsplit(url).query else "")
        if doc_re and doc_re.search(path):
            add(url, text, True)
        elif det_re and det_re.search(path) and re.search(r"[a-z]", path.rsplit("/", 1)[-1]):
            add(url, text, False)
    if not out:
        claves = [_norm(k) for k in fuente.get("palabras_clave", [])]
        for url, text in links:
            blob = _norm(f"{url} {text}").replace("-", " ")
            if re.search(r"\.pdf(?:$|\?)", url, re.I) and any(k.replace("-", " ") in blob for k in claves):
                add(url, text, True)
    return out


_H_TITULO_RE = re.compile(r"<h([12])\b[^>]*>(.*?)</h\1\s*>", re.I | re.S)


@dataclass
class Detalle:
    """Lo que se toma de una página de detalle: el PDF, su título y la fecha."""

    pdf_url: Optional[str]
    pdf_texto: str = ""
    titulo: str = ""
    publicado: Optional[str] = None


def analizar_detalle(html: str, url: str, fuente: dict) -> Detalle:
    """PDF (primer enlace que cumple ``enlace_pdf``), título y fecha de publicación.

    Título: el encabezado ``<h1>/<h2>`` más largo que no sea el nombre de la institución
    (o ``<title>``). Fecha: la primera «d de mes de aaaa» tras el título.
    """
    pdf_re = re.compile(fuente.get("enlace_pdf") or r"\.pdf(?:\?|$)", re.I)
    pdf_url, pdf_texto = None, ""
    for link, text in enlaces(html, url):
        if pdf_re.search(link):
            pdf_url, pdf_texto = link, text
            break
    titulos = [_plano(m.group(2)) for m in _H_TITULO_RE.finditer(html or "")]
    titulos = [t for t in titulos if t and not re.search(r"^instituto|^banco central", _norm(t))]
    titulo = max(titulos, key=len) if titulos else ""
    if not titulo:
        m = re.search(r"<title>(.*?)</title>", html or "", re.I | re.S)
        titulo = _plano(m.group(1)).split(" - ")[0] if m else ""
    pos = (html or "").find(titulo[:40]) if titulo else -1
    resto = _plano((html or "")[pos:] if pos >= 0 else (html or ""))
    return Detalle(pdf_url=pdf_url, pdf_texto=pdf_texto, titulo=titulo, publicado=fecha_es(resto[:3000]))


def fecha_desde_url(url: str) -> Optional[str]:
    """Fecha aproximada a partir de la URL (``nota-informativa-2024-09-12.pdf``,
    ``.../2024/setiembre/...``) → ``YYYY-MM-DD`` o ``YYYY-MM-01``."""
    m = re.search(r"(20\d{2})-(\d{2})-(\d{2})", url)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    path = re.sub(r"[/_.-]", " ", urlsplit(url).path)
    meses = meses_mencionados(path)
    if meses:
        return f"{meses[-1]}-01"
    # «/2024/setiembre/»: año antes del mes.
    m = re.search(r"\b(20\d{2})\s+([a-z]+)\b", _norm(path))
    if m and meses_mencionados(f"{m.group(2)} {m.group(1)}"):
        return f"{meses_mencionados(f'{m.group(2)} {m.group(1)}')[0]}-01"
    return None


# ---------------------------------------------------------------------------
# Cliente HTTP
# ---------------------------------------------------------------------------

class SitioBloqueado(Exception):
    """El sitio respondió con una protección anti-bots: no se reintenta ni se evade."""


class DominioNoPermitido(Exception):
    pass


def dominio_permitido(url: str, permitidos: list[str]) -> bool:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(host == d or host.endswith(f".{d}") for d in permitidos)


def es_bloqueo(status: int, content_type: str, body_head: bytes, marcas: list[str]) -> bool:
    """Página anti-bots en lugar del contenido (solo se mira el inicio de respuestas HTML)."""
    if "html" not in (content_type or "").lower() and not body_head.lstrip().startswith(b"<"):
        return False
    head = body_head[:60000].decode("utf-8", "ignore").lower()
    if status in (403, 429, 503) and len(head) < 60000:
        return True
    return any(m.lower() in head for m in marcas) and len(body_head) < 60000


def motivo_bloqueo(status: int, body_head: bytes, marcas: list[str]) -> str:
    """Descripción legible del bloqueo (para el estado y el manifiesto)."""
    head = body_head[:60000].decode("utf-8", "ignore").lower()
    marca = next((m for m in marcas if m.lower() in head), None)
    return f"HTTP {status}" + (f", página anti-bots («{marca}»)" if marca else "")


def sin_query(url: str) -> str:
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


@dataclass
class Respuesta:
    url: str
    status: int
    content_type: str
    body: bytes


@dataclass
class ClienteFuentes:
    """Cliente secuencial: una petición a la vez, pausa entre peticiones, reintentos
    con espera creciente ante errores de red o 5xx (nunca ante un bloqueo)."""

    config: dict
    peticiones: int = 0
    bytes_descargados: int = 0
    bloqueados: set[str] = field(default_factory=set)
    motivos: dict[str, str] = field(default_factory=dict)
    _ultimo: float = 0.0
    _client: Any = None

    async def __aenter__(self) -> "ClienteFuentes":
        import httpx

        self._client = httpx.AsyncClient(
            headers={"User-Agent": self.config.get("user_agent", "MacroAnalytics-tesis"),
                     "Accept-Language": "es-PE,es;q=0.9"},
            timeout=float(self.config.get("timeout_s", 60)),
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client is not None:
            await self._client.aclose()

    async def _pausa(self) -> None:
        espera = float(self.config.get("pausa_s", 2.0)) - (time.monotonic() - self._ultimo)
        if espera > 0:
            await asyncio.sleep(espera)
        self._ultimo = time.monotonic()

    async def get(self, url: str, *, max_bytes: Optional[int] = None) -> Respuesta:
        permitidos = self.config.get("dominios_permitidos", [])
        if not dominio_permitido(url, permitidos):
            raise DominioNoPermitido(url)
        host = (urlsplit(url).hostname or "").lower()
        if host in self.bloqueados:
            raise SitioBloqueado(f"{host}: {self.motivos.get(host, 'bloqueado en esta ejecución')}")
        limit = max_bytes or int(float(self.config.get("max_mb_por_archivo", 40)) * 1024 * 1024)
        intentos = 1 + int(self.config.get("reintentos", 2))
        ultimo_error: Exception | None = None
        for intento in range(intentos):
            await self._pausa()
            try:
                self.peticiones += 1
                async with self._client.stream("GET", url) as resp:
                    final = str(resp.url)
                    if not dominio_permitido(final, permitidos):
                        raise DominioNoPermitido(final)
                    chunks: list[bytes] = []
                    total = 0
                    async for part in resp.aiter_bytes():
                        total += len(part)
                        if total > limit:
                            raise ValueError(f"archivo mayor a {limit // (1024 * 1024)} MB")
                        chunks.append(part)
                    body = b"".join(chunks)
                    self.bytes_descargados += total
                    ctype = resp.headers.get("content-type", "")
                    if es_bloqueo(resp.status_code, ctype, body[:60000], self.config.get("marcas_bloqueo", [])):
                        self.bloqueados.add(host)
                        self.motivos[host] = motivo_bloqueo(
                            resp.status_code, body[:60000], self.config.get("marcas_bloqueo", [])
                        )
                        raise SitioBloqueado(f"{host}: {self.motivos[host]}")
                    if resp.status_code >= 500:
                        raise IOError(f"HTTP {resp.status_code}")
                    return Respuesta(final, resp.status_code, ctype, body)
            except (SitioBloqueado, DominioNoPermitido, ValueError):
                raise
            except Exception as exc:  # red o 5xx: reintento con espera creciente
                ultimo_error = exc
                if intento + 1 < intentos:
                    await asyncio.sleep(2.0 * (intento + 1))
        raise IOError(f"{type(ultimo_error).__name__}: {ultimo_error}")
