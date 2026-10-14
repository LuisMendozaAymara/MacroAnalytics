"""Contexto complementario vía búsqueda web (hechos narrativos; cifras oficiales = BCRP)."""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from app.core.runtime_log import debug, warn
from app.nlq.query_planner import detect_presidential_period, normalize_text

_CONTEXT_SIGNALS = (
    "ilegal",
    "pobreza",
    "impacto economico",
    "impacto económico",
    "gobierno de",
    "presidencia de",
    "mandato de",
    "crisis",
    "conflicto",
    "protesta",
    "corrupcion",
    "corrupción",
    "pandemia",
    "covid",
    "dashboard",
    "panorama",
    "sector minero",
    "mineria ilegal",
    "minería ilegal",
    "actividad ilegal",
    "deforestacion",
    "deforestación",
    "formalizacion",
    "formalización",
)

_TOPIC_QUERIES: dict[str, str] = {
    "mineria ilegal": "impacto económico minería ilegal Perú formalización",
    "minería ilegal": "impacto económico minería ilegal Perú",
    "pobreza": "pobreza Perú evolución indicadores",
}


@dataclass
class WebSnippet:
    title: str
    snippet: str
    url: str
    source: str = "web"

    def to_dict(self) -> dict:
        return asdict(self)

    def to_public_dict(self) -> dict:
        """Formato limpio para la UI (sin URLs como título)."""
        clean = _clean_url(self.url)
        headline = self.display_title()
        excerpt = self.snippet.strip()
        excerpt = _clean_excerpt(excerpt)
        if excerpt.startswith("http") or excerpt == headline:
            excerpt = ""
        return {
            "title": headline,
            "publisher": _publisher_from_url(clean),
            "url": clean,
            "snippet": excerpt[:280] if excerpt else "",
        }

    def display_title(self) -> str:
        title = (self.title or "").strip()
        if title and not title.startswith("http"):
            return title[:200]
        headline = _headline_from_url(self.url)
        if headline:
            return headline
        return _publisher_from_url(self.url) or "Fuente externa"


@dataclass
class WebContextBundle:
    """Resultado de búsqueda web: síntesis narrativa + fuentes para notas al pie."""
    synthesis: str = ""
    sources: list[WebSnippet] = field(default_factory=list)

    def has_content(self) -> bool:
        return bool(self.synthesis.strip() or self.sources)

    def to_source_dicts(self) -> list[dict]:
        seen: set[str] = set()
        out: list[dict] = []
        for src in self.sources:
            pub = src.to_public_dict()
            key = pub.get("url") or pub.get("title", "")
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(pub)
        return out


_PUBLISHER_NAMES: dict[str, str] = {
    "rpp.pe": "RPP Noticias",
    "elcomercio.pe": "El Comercio",
    "peru21.pe": "Perú 21",
    "gestion.pe": "Gestión",
    "larepublica.pe": "La República",
    "andina.pe": "Agencia Andina",
    "spain.mit.edu": "MIT",
    "oecd.org": "OCDE",
    "imf.org": "FMI",
    "bcrp.gob.pe": "BCRP",
}


def _clean_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parts = urlparse(url)
        qs = parse_qs(parts.query, keep_blank_values=True)
        for key in list(qs.keys()):
            if key.lower().startswith("utm_"):
                qs.pop(key, None)
        clean_qs = urlencode({k: v[0] for k, v in qs.items() if v}, doseq=False)
        return urlunparse((parts.scheme, parts.netloc, parts.path, parts.params, clean_qs, ""))
    except Exception:
        return url.split("?")[0]


def _clean_excerpt(text: str) -> str:
    """Quita marcado markdown de citas inline de OpenAI."""
    if not text:
        return ""
    cleaned = re.sub(r"\(\[[^\]]+\]\([^)]+\)\)", "", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _publisher_from_url(url: str) -> str:
    try:
        host = urlparse(_clean_url(url)).netloc.lower().replace("www.", "")
        if host in _PUBLISHER_NAMES:
            return _PUBLISHER_NAMES[host]
        for domain, name in _PUBLISHER_NAMES.items():
            if host.endswith(domain):
                return name
        if host:
            return host.split(".")[0].capitalize()
    except Exception:
        pass
    return ""


def _headline_from_url(url: str) -> str:
    try:
        path = urlparse(_clean_url(url)).path.strip("/")
        if not path:
            return ""
        slug = path.split("/")[-1]
        slug = re.sub(r"-noticia-\d+$", "", slug, flags=re.I)
        slug = re.sub(r"\.html?$", "", slug, flags=re.I)
        slug = re.sub(r"^noticia-?", "", slug, flags=re.I)
        words = slug.replace("-", " ").strip()
        if not words:
            return ""
        words = re.sub(r"\s+", " ", words)
        if len(words) > 90:
            words = words[:90].rsplit(" ", 1)[0] + "…"
        return words[0].upper() + words[1:] if words else ""
    except Exception:
        return ""


def is_web_context_enabled() -> bool:
    return os.getenv("WEB_CONTEXT_ENABLED", "true").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )


def _web_provider() -> str:
    """openai (GPT + web_search) | ddg (solo DuckDuckGo)."""
    return os.getenv("WEB_CONTEXT_PROVIDER", "openai").strip().lower()


def should_enrich_with_web(query: str, *, analysis_type: str | None = None) -> bool:
    if not query or not query.strip():
        return False
    if analysis_type in ("overview",):
        return True
    q = normalize_text(query)
    if detect_presidential_period(query):
        return True
    if any(sig in q for sig in _CONTEXT_SIGNALS):
        return True
    broad_topics = (
        "inflacion", "inflación", "empleo", "desempleo", "mineria", "minería",
        "exportacion", "exportación", "importacion", "importación", "pbi", "pib",
        "crecimiento", "recesion", "recesión", "castillo", "boluarte", "vizcarra",
        "tipo de cambio", "politica monetaria", "política monetaria", "sector",
        "como evoluciono", "cómo evolucionó", "impacto", "economico", "económico",
        "economia", "economía", "ultimos", "últimos", "anos", "años",
    )
    if any(t in q for t in broad_topics):
        return True
    if len(query.split()) >= 5:
        return True
    return False


def build_search_query(query: str) -> str:
    """Construye una consulta de búsqueda enfocada en Perú."""
    q_norm = normalize_text(query)
    period = detect_presidential_period(query)

    for key, template in _TOPIC_QUERIES.items():
        if normalize_text(key) in q_norm:
            if period:
                return f"{template} {period[2]} {period[0]}"
            return template

    if period:
        focus = _extract_focus_phrase(query)
        if focus:
            return f"{focus} Perú {period[2]} gobierno"
        return f"economía Perú {period[2]} {period[0]}"

    cleaned = re.sub(
        r"\b(dashboard|grafico|graficos|muestrame|muestra|dame|consulta|analiza)\b",
        "",
        query,
        flags=re.I,
    ).strip()
    return f"{cleaned} Perú economía coyuntura noticias".strip()


def build_openai_search_prompt(
    query: str,
    *,
    indicator_labels: list[str] | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> str:
    """Instrucción para GPT con herramienta web_search."""
    lines = [
        "Busca en la web noticias, hechos y contexto de coyuntura en Perú que ayuden a "
        "interpretar la evolución de indicadores económicos.",
        "Prioriza fuentes peruanas en español (prensa, organismos, análisis económico).",
        "Enfócate en políticas, shocks externos, conflictos sociales, commodities o eventos "
        "relevantes en el período consultado.",
        f"\nPregunta del usuario: {query.strip()}",
    ]
    if indicator_labels:
        lines.append(f"\nIndicadores mostrados en MacroAnalytics: {', '.join(indicator_labels[:6])}")
    if date_from and date_to:
        lines.append(f"\nPeríodo analizado en los gráficos: {date_from} a {date_to}")
    lines.append(
        "\nResume hallazgos concretos (no inventes cifras oficiales; esas vienen del BCRP)."
    )
    return "\n".join(lines)


def _extract_focus_phrase(query: str) -> str:
    q = normalize_text(query)
    for topic in ("pobreza", "inflacion", "inflación", "empleo", "pbi", "crecimiento", "economia"):
        if topic in q:
            return topic.replace("inflacion", "inflación").replace("economia", "economía")
    return ""


def _max_results() -> int:
    try:
        return max(1, min(5, int(os.getenv("WEB_CONTEXT_MAX_RESULTS", "3"))))
    except ValueError:
        return 3


def _dedupe_snippets(items: list[WebSnippet]) -> list[WebSnippet]:
    seen: set[str] = set()
    out: list[WebSnippet] = []
    for item in items:
        key = (item.url or item.title).lower().strip()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _attr(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _parse_openai_web_response(response: Any, max_results: int) -> tuple[list[WebSnippet], str]:
    """Extrae síntesis narrativa y fuentes citables de una respuesta Responses API."""
    sources: list[WebSnippet] = []
    output_text = (_attr(response, "output_text") or "").strip()
    output_items = _attr(response, "output") or []
    seen_urls: set[str] = set()

    def add_source(url: str, title: str, excerpt: str) -> None:
        clean = _clean_url(url)
        if not clean or clean in seen_urls:
            return
        seen_urls.add(clean)
        sources.append(
            WebSnippet(
                title=title[:200],
                snippet=(excerpt or "")[:420],
                url=clean,
                source="openai_web",
            )
        )

    for item in output_items:
        if _attr(item, "type") != "message":
            continue
        for block in _attr(item, "content") or []:
            text = (_attr(block, "text") or "").strip()
            for ann in _attr(block, "annotations") or []:
                if _attr(ann, "type") != "url_citation":
                    continue
                url = (_attr(ann, "url") or "").strip()
                title = (_attr(ann, "title") or "").strip()
                start = int(_attr(ann, "start_index") or 0)
                end = int(_attr(ann, "end_index") or len(text))
                excerpt = text[start:end].strip() if text else ""
                excerpt = _clean_excerpt(excerpt)
                if not title or title.startswith("http"):
                    title = _headline_from_url(url) or _publisher_from_url(url)
                add_source(url, title, excerpt)

    if len(sources) < max_results:
        for item in output_items:
            if _attr(item, "type") != "web_search_call":
                continue
            action = _attr(item, "action") or {}
            for src in _attr(action, "sources") or []:
                url = (_attr(src, "url") or "").strip()
                title = (_attr(src, "title") or "").strip()
                if not title or title.startswith("http"):
                    title = _headline_from_url(url) or _publisher_from_url(url)
                add_source(url, title, "")
                if len(sources) >= max_results:
                    break

    synthesis = output_text
    if synthesis and len(synthesis) > 600:
        synthesis = synthesis[:597] + "…"

    return _dedupe_snippets(sources)[:max_results], synthesis


async def _search_openai_web(
    prompt: str,
    *,
    max_results: int,
) -> tuple[list[WebSnippet], str]:
    from app.nlq.llm_orchestrator import get_openai_client, is_openai_available

    if not is_openai_available():
        return [], ""

    model = (
        os.getenv("OPENAI_WEB_SEARCH_MODEL", "").strip()
        or os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        or "gpt-4o-mini"
    )
    search_size = os.getenv("WEB_CONTEXT_SEARCH_SIZE", "medium").strip() or "medium"
    if search_size not in ("low", "medium", "high"):
        search_size = "medium"

    tools: list[dict[str, Any]] = [
        {
            "type": "web_search",
            "search_context_size": search_size,
            "user_location": {
                "type": "approximate",
                "country": "PE",
            },
        }
    ]

    try:
        client = get_openai_client()
        response = await client.responses.create(
            model=model,
            tools=tools,
            tool_choice="required",
            include=["web_search_call.action.sources"],
            input=prompt,
            # La búsqueda web es más lenta que una completación normal.
            timeout=float(os.getenv("OPENAI_WEB_SEARCH_TIMEOUT_S", "45")),
        )
        sources, synthesis = _parse_openai_web_response(response, max_results)
        if sources or synthesis:
            debug(
                f"OpenAI web_search: {len(sources)} fuentes, "
                f"síntesis {len(synthesis)} chars"
            )
        return sources, synthesis
    except Exception as exc:
        warn(f"Búsqueda web OpenAI (GPT) no disponible: {exc}")
        return [], ""


def _search_duckduckgo(query: str, max_results: int) -> list[WebSnippet]:
    """Fallback opcional si OpenAI web_search no está disponible."""
    try:
        from ddgs import DDGS as DDGSClient
    except ImportError:
        try:
            from duckduckgo_search import DDGS as DDGSClient  # noqa: PLC0415
        except ImportError as exc:
            warn(
                "DuckDuckGo no instalado (pip install ddgs). "
                "Use WEB_CONTEXT_PROVIDER=openai con OPENAI_API_KEY."
            )
            return []

    try:
        rows = DDGSClient().text(query, max_results=max_results, region="pe-es")
        out: list[WebSnippet] = []
        for row in rows:
            title = (row.get("title") or "").strip()
            body = (row.get("body") or row.get("snippet") or "").strip()
            url = (row.get("href") or row.get("url") or "").strip()
            if title and body:
                out.append(WebSnippet(title=title[:200], snippet=body[:420], url=url, source="ddg"))
        return out
    except Exception as exc:
        warn(f"Búsqueda DuckDuckGo falló: {exc}")
        return []


async def fetch_web_context(
    query_text: str,
    *,
    analysis_type: str | None = None,
    username: str | None = None,
    session_id: str | None = None,
    indicator_labels: list[str] | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> WebContextBundle:
    """Recupera síntesis y fuentes web (best-effort, no bloquea la consulta)."""
    import time

    if not is_web_context_enabled() or not should_enrich_with_web(
        query_text, analysis_type=analysis_type
    ):
        return WebContextBundle()

    search_q = build_search_query(query_text)
    max_r = _max_results()
    t0 = time.monotonic()
    synthesis = ""
    snippets: list[WebSnippet] = []
    provider = _web_provider()

    if provider != "ddg":
        prompt = build_openai_search_prompt(
            query_text,
            indicator_labels=indicator_labels,
            date_from=date_from,
            date_to=date_to,
        )
        snippets, synthesis = await _search_openai_web(prompt, max_results=max_r)

    ddg_fallback = os.getenv("WEB_CONTEXT_DDG_FALLBACK", "1").lower() not in ("0", "false", "no")
    if len(snippets) < max_r and (provider == "ddg" or ddg_fallback):
        ddg = await asyncio.to_thread(_search_duckduckgo, search_q, max_r - len(snippets))
        snippets = _dedupe_snippets(snippets + ddg)

    duration_ms = int((time.monotonic() - t0) * 1000)
    bundle = WebContextBundle(synthesis=synthesis, sources=snippets[:max_r])

    if bundle.has_content():
        debug(f"Contexto web: {len(bundle.sources)} fuentes para: {search_q[:80]}")
        from app.admin.web_search_log import log_web_search

        log_payload = [
            {**s.to_public_dict(), "source": s.source} for s in bundle.sources
        ]
        if synthesis:
            log_payload.insert(0, {"title": "Síntesis", "snippet": synthesis[:500], "url": ""})
        await log_web_search(
            query_text=query_text,
            search_query=search_q,
            snippets=log_payload,
            duration_ms=duration_ms,
            username=username,
            session_id=session_id,
        )

    return bundle


def format_web_context_for_economist(bundle: WebContextBundle) -> str:
    """Texto legible para el prompt del economista (sin URLs crudas)."""
    if not bundle.has_content():
        return ""
    parts: list[str] = []
    if bundle.synthesis.strip():
        parts.append(
            "Resumen de coyuntura reciente en Perú (búsqueda web):\n"
            f"{bundle.synthesis.strip()}"
        )
    if bundle.sources:
        lines = ["Hechos o titulares de referencia:"]
        for s in bundle.sources:
            headline = s.display_title()
            pub = _publisher_from_url(s.url)
            label = f"{pub}: {headline}" if pub else headline
            excerpt = s.snippet.strip()
            if excerpt and not excerpt.startswith("http"):
                lines.append(f"- {label} — {excerpt[:220]}")
            else:
                lines.append(f"- {label}")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def format_web_context_block(snippets: list[WebSnippet]) -> str:
    """Compatibilidad con código que aún pasa listas de snippets."""
    if not snippets:
        return ""
    return format_web_context_for_economist(WebContextBundle(sources=snippets))
