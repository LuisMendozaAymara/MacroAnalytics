
from __future__ import annotations

import os
import re

from app.nlq.llm_orchestrator import OrchestrationResult, get_openai_client, is_openai_available
from app.core.runtime_log import debug, warn


async def _rag_context(query: str, k: int = 3) -> str:
    """Contexto conceptual (glosario/metodología) recuperado por RAG. Best-effort."""
    try:
        from app.analysis.rag import retrieve, is_rag_available
        if not is_rag_available():
            return ""
        docs = await retrieve(query, k=k, doc_types=["glossary", "methodology"])
        if not docs:
            return ""
        return "\n".join(f"- {d['title']}: {d['content']}" for d in docs)
    except Exception:
        return ""

_ECONOMIST_SYSTEM = """\
Eres economista del BCRP. El usuario YA ve varios gráficos con los datos numéricos.

Escribe un informe breve pero completo (4 a 6 oraciones, hasta ~180 palabras):
- Oraciones 1-2: tendencia o patrón principal del período según los datos (sin repetir cifras exactas).
- Oraciones siguientes: integra de forma natural hechos de contexto peruano \
(noticias, políticas, shocks sectoriales o regionales) cuando se proporcionen. \
Redáctalo como parte del informe, sin decir "según la web", "fuentes externas" ni citar URLs.
- Cierra con una lectura sintética (implicación o perspectiva), sin dejar la idea a medias.
- Las cifras oficiales son las de los gráficos BCRP; el contexto web solo explica el entorno.

Reglas:
- Español claro, tono institucional.
- Usa el nombre legible del indicador (ej. «precio del oro»), NUNCA el título técnico del catálogo.
- No repitas lo obvio en los gráficos (niveles, picos, fechas puntuales).
- No cites fuente ni menciones "BCRPData".
- Sin markdown ni listas. Texto corrido que termine en punto final.
"""

_LEVEL_STYLE = {
    "ciudadano": "Lenguaje cotidiano, sin tecnicismos innecesarios.",
    "estudiante": "Términos económicos correctos pero accesibles.",
    "profesional": "Tono técnico conciso, sin simplificar en exceso.",
}


async def generate_economist_analysis(
    query_text: str,
    orchestration: OrchestrationResult,
    main_label: str,
    unit: str,
    category_label: str,
    date_from: str,
    date_to: str,
    data_summary: str,
    chart_summaries: list[str],
    audience_level: str = "ciudadano",
    web_context: list | object | None = None,
) -> tuple[str, bool, dict[str, int]]:
    """
    Retorna (texto, used_llm, tokens).
    """
    from app.analysis.web_context import (
        WebContextBundle,
        WebSnippet,
        format_web_context_for_economist,
    )

    web_block = ""
    if isinstance(web_context, WebContextBundle):
        web_block = format_web_context_for_economist(web_context)
    elif web_context:
        snippets = [
            s if isinstance(s, WebSnippet) else WebSnippet(**s) for s in web_context
        ]
        web_block = format_web_context_for_economist(WebContextBundle(sources=snippets))

    context_block = _build_context(
        query_text=query_text,
        orchestration=orchestration,
        main_label=main_label,
        unit=unit,
        category_label=category_label,
        date_from=date_from,
        date_to=date_to,
        data_summary=data_summary,
        chart_summaries=chart_summaries,
        audience_level=audience_level,
        web_block=web_block,
    )

    if is_openai_available():
        try:
            text, usage = await _analyze_with_openai(
                context_block, audience_level, has_web_context=bool(web_block)
            )
            debug(
                f"Análisis economista: {usage['total_tokens']} tokens "
                f"(modelo {usage.get('model', 'gpt-4o-mini')})"
            )
            return text, True, usage
        except Exception as exc:
            warn(f"Error OpenAI en análisis economista: {exc}. Usando análisis local.")

    return _fallback_analysis(
        main_label=main_label,
        unit=unit,
        category_label=category_label,
        date_from=date_from,
        date_to=date_to,
        data_summary=data_summary,
        chart_summaries=chart_summaries,
    ), False, {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0}


_OVERVIEW_SYSTEM = """\
Eres economista del BCRP y divulgador. A partir de los indicadores entregados, \
redacta un PANORAMA de la economía peruana en 4 a 6 oraciones, en lenguaje claro \
para público general.

Reglas:
- Usa los nombres legibles de los indicadores tal como vienen en el contexto \
(ej. «precio del cobre», «inflación»), nunca títulos técnicos largos del catálogo.
- Explica qué señala cada indicador y conéctalos en una lectura de conjunto.
- Si hay contexto de coyuntura (noticias o hechos recientes), incorpóralo en 1 o 2 oraciones \
de forma narrativa, sin citar URLs ni decir "según internet". Las cifras oficiales son las del BCRP.
- Si usas un término técnico, acláralo en pocas palabras.
- Tono institucional y educativo. Español claro.
- Sin markdown, sin listas, sin viñetas. Solo texto corrido.
- No cites la fuente (ya aparece en la interfaz).
"""


async def generate_overview_analysis(
    query_text: str,
    indicators: list[dict],
    date_from: str,
    date_to: str,
    audience_level: str = "ciudadano",
    web_context: list | object | None = None,
) -> tuple[str, bool, dict[str, int]]:
    """Síntesis narrativa multi-indicador para el panorama macroeconómico."""
    from app.analysis.web_context import (
        WebContextBundle,
        WebSnippet,
        format_web_context_for_economist,
    )

    lines = []
    for ind in indicators:
        change = ind["last"] - ind["first"]
        lines.append(
            f"{ind['label']} ({ind.get('category', '')}): valor actual "
            f"{ind['last']:.2f} {ind.get('unit', '')} al {ind['last_date']}; "
            f"cambio de {change:+.2f} en el período."
        )
    data_block = "\n".join(f"- {l}" for l in lines)

    web_block = ""
    if isinstance(web_context, WebContextBundle):
        web_block = format_web_context_for_economist(web_context)
    elif web_context:
        snippets = [
            s if isinstance(s, WebSnippet) else WebSnippet(**s) for s in web_context
        ]
        web_block = format_web_context_for_economist(WebContextBundle(sources=snippets))

    if is_openai_available():
        try:
            rag_ctx = await _rag_context(query_text or "panorama económico del Perú", k=3)
            text, usage = await _overview_with_openai(
                query_text, data_block, date_from, date_to, rag_ctx, audience_level, web_block
            )
            debug(f"Panorama: {usage['total_tokens']} tokens")
            return text, True, usage
        except Exception as exc:
            warn(f"Error OpenAI en panorama: {exc}. Usando síntesis local.")

    intro = (
        f"Panorama macroeconómico del Perú ({date_from}–{date_to}), "
        f"a partir de indicadores clave del BCRP. "
    )
    body_parts = []
    for ind in indicators[:5]:
        body_parts.append(
            f"{ind['label']} se ubica en {ind['last']:.2f} {ind.get('unit', '')} "
            f"(al {ind['last_date']})."
        )
    tail = (
        " En conjunto, estos indicadores ofrecen una lectura general del rumbo de la "
        "economía: precios, valor de la moneda y política monetaria."
    )
    return intro + " ".join(body_parts) + tail, False, {
        "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0,
    }


async def _overview_with_openai(
    query_text: str,
    data_block: str,
    date_from: str,
    date_to: str,
    rag_ctx: str = "",
    audience_level: str = "ciudadano",
    web_block: str = "",
) -> tuple[str, dict[str, int]]:
    client = get_openai_client()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    style = _LEVEL_STYLE.get(audience_level, _LEVEL_STYLE["ciudadano"])
    context = (
        f"Consulta del usuario: {query_text}\n"
        f"Perfil de audiencia: {audience_level}. {style}\n"
        f"Período: {date_from} a {date_to}\n\n"
        f"Indicadores del panorama:\n{data_block}"
    )
    if rag_ctx:
        context += (
            "\n\nContexto conceptual de referencia (definiciones del glosario y notas "
            f"metodológicas del BCRP; úsalo solo para explicar términos con precisión):\n{rag_ctx}"
        )
    if web_block:
        context += (
            "\n\nCoyuntura reciente en Perú (para enriquecer la lectura; NO sustituye las cifras BCRP):\n"
            f"{web_block}"
        )

    response = await client.chat.completions.create(
        model=model,
        temperature=0.4,
        max_tokens=380,
        messages=[
            {"role": "system", "content": _OVERVIEW_SYSTEM},
            {"role": "user", "content": context},
        ],
    )
    text = (response.choices[0].message.content or "").strip()
    if not text:
        raise ValueError("OpenAI devolvió panorama vacío.")

    u = getattr(response, "usage", None)
    usage = {
        "prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
        "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
        "total_tokens": int(getattr(u, "total_tokens", 0) or 0),
        "calls": 1,
        "model": model,
    }
    return text[:1200], usage


def _build_context(
    *,
    query_text: str,
    orchestration: OrchestrationResult,
    main_label: str,
    unit: str,
    category_label: str,
    date_from: str,
    date_to: str,
    data_summary: str,
    chart_summaries: list[str],
    audience_level: str = "ciudadano",
    web_block: str = "",
) -> str:
    charts_text = "\n".join(f"- {s}" for s in chart_summaries)
    style = _LEVEL_STYLE.get(audience_level, _LEVEL_STYLE["ciudadano"])
    block = (
        f"Consulta del usuario: {query_text}\n"
        f"Perfil de audiencia: {audience_level}. {style}\n"
        f"Serie principal (nombre legible): {main_label} ({category_label})\n"
        f"Unidad: {unit}\n"
        f"Período: {date_from} a {date_to}\n"
        f"Tipo de análisis identificado: {orchestration.analysis_type}\n"
        f"Códigos BCRP: {', '.join(orchestration.series)}\n\n"
        f"Resumen estadístico:\n{data_summary}\n\n"
        f"Vistas gráficas generadas:\n{charts_text}"
    )
    if web_block:
        block += (
            "\n\nCoyuntura reciente en Perú (para enriquecer la lectura; NO sustituye las cifras BCRP):\n"
            f"{web_block}"
        )
    return block


_SENTENCE_END = re.compile(r"[.!?…](?=\s|$)")


def _trim_to_last_sentence(text: str) -> str:
    """
    Si el modelo se cortó por max_tokens, termina el texto en la última oración
    completa. Solo cuenta un punto seguido de espacio o fin de texto, así no corta
    dentro de números como 3.75.
    """
    ends = [m.end() for m in _SENTENCE_END.finditer(text)]
    cut = ends[-1] if ends else 0
    return text[:cut] if cut > len(text) // 2 else text


async def _analyze_with_openai(
    context: str,
    audience_level: str = "ciudadano",
    *,
    has_web_context: bool = False,
) -> tuple[str, dict[str, int]]:
    client = get_openai_client()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    style = _LEVEL_STYLE.get(audience_level, _LEVEL_STYLE["ciudadano"])
    system = f"{_ECONOMIST_SYSTEM}\n\nAdapta el registro al perfil: {style}"

    response = await client.chat.completions.create(
        model=model,
        temperature=0.3,
        # ~180 palabras (~250 tokens en español) con margen; más si hay contexto web.
        max_tokens=420 if has_web_context else 320,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": context},
        ],
    )
    choice = response.choices[0]
    text = (choice.message.content or "").strip()
    if not text:
        raise ValueError("OpenAI devolvió análisis vacío.")
    if choice.finish_reason == "length":
        text = _trim_to_last_sentence(text)

    u = getattr(response, "usage", None)
    usage = {
        "prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
        "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
        "total_tokens": int(getattr(u, "total_tokens", 0) or 0),
        "calls": 1,
        "model": model,
    }
    return text, usage


def _fallback_analysis(
    *,
    main_label: str,
    unit: str,
    category_label: str,
    date_from: str,
    date_to: str,
    data_summary: str,
    chart_summaries: list[str],
) -> str:
    return (
        f"En {date_from}–{date_to}, «{main_label}» muestra un comportamiento acorde al contexto consultado. "
        f"Consulte los gráficos para el detalle numérico."
    )
