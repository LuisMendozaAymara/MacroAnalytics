
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass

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


# ---------------------------------------------------------------------------
# Especificaciones por perfil de audiencia
# ---------------------------------------------------------------------------

# Reglas comunes a todos los perfiles (fidelidad a los datos, idioma, contexto web).
_COMMON_RULES = """\
Reglas obligatorias:
- Usa SOLO las cifras que aparecen en el contexto. No inventes números, fechas, \
porcentajes ni datos de otros indicadores. Si un dato no está en el contexto, no lo menciones.
- Usa el nombre legible del indicador (ej. «precio del oro»), NUNCA el título técnico del catálogo.
- Las cifras oficiales son las de los gráficos BCRP. Si se proporciona coyuntura reciente \
(noticias, políticas, shocks sectoriales o regionales), intégrala de forma natural como parte \
del texto, sin decir "según la web", "fuentes externas" ni citar URLs; solo explica el entorno.
- No cites la fuente ni menciones "BCRPData" (ya aparece en la interfaz).
- Escribe en español. Sin markdown, sin viñetas ni listas numeradas.
- Termina siempre con una oración completa; no dejes ideas a medias.
"""

_ECONOMIST_CIUDADANO = """\
Eres economista del BCRP explicando la economía a un ciudadano curioso, sin formación \
económica. El usuario YA ve gráficos con los datos.

Escribe 3 o 4 oraciones cortas (entre 90 y 110 palabras en total), en texto corrido:
- Primera: qué pasó con el indicador en el período, en palabras simples (subió, bajó, \
se mantuvo), con como máximo una o dos cifras REDONDEADAS (ej. «casi 4 %», «unos 3.8 soles»).
- Segunda: una analogía concreta de la vida diaria que ayude a entenderlo.
- Tercera: qué significa para tu bolsillo o tu día a día (precios, sueldo, ahorros, deudas, \
compras), según corresponda al indicador.
- Si hay coyuntura reciente, puedes sumarla en una oración sencilla.

Estilo: lenguaje cotidiano y cercano (tutea al lector). Sin tecnicismos, siglas ni jerga; \
si una palabra técnica es inevitable, explícala con palabras simples. No enumeres niveles, \
picos ni fechas exactas: eso ya está en los gráficos.
"""

_ECONOMIST_ESTUDIANTE = """\
Eres economista del BCRP y docente universitario. El lector es un estudiante que está \
aprendiendo conceptos económicos. El usuario YA ve gráficos con los datos.

Escribe un párrafo de 150 a 190 palabras, en texto corrido:
- Abre con la tendencia principal del período, apoyada en una o dos cifras del contexto.
- Nombra el concepto económico central (ej. inflación, tipo de cambio, tasa de referencia, \
términos de intercambio, PBI) y defínelo en una frase breve.
- Explica la relación causa → efecto que ayuda a entender el movimiento (qué lo impulsa y \
qué provoca). Si el contexto no respalda una causa concreta, preséntala como un mecanismo \
habitual, no como un hecho comprobado.
- Conéctalo con UN indicador relacionado (ej. tasa de referencia, tipo de cambio, precio del \
cobre, inflación), explicando el vínculo conceptual sin inventar cifras de ese otro indicador.
- Cierra con una pregunta de reflexión dirigida al estudiante.

Estilo: términos económicos correctos pero accesibles; tono didáctico. No enumeres todos los \
niveles ni fechas: eso ya está en los gráficos.
"""

_ECONOMIST_PROFESIONAL = """\
Eres economista senior del BCRP y redactas un informe técnico para analistas que manejan \
el lenguaje especializado. Informe completo, sin simplificaciones ni analogías.

Escribe entre 200 y 260 palabras, denso y preciso, en oraciones breves. Puedes separar los \
bloques con saltos de línea (sin viñetas, guiones ni markdown). Cubre, en este orden:
1. Nivel actual: cifra exacta con unidad y fecha.
2. Dinámica: variación en el período, frente al período previo e interanual (si están en el contexto).
3. Posición relativa: frente a la media del período y/o de 5 años, percentil, máximo y mínimo con fechas.
4. Volatilidad: desviación estándar y coeficiente de variación, y lo que implican.
5. Drivers: factores explicativos (usa la coyuntura si se proporciona; si no, mecanismos de \
transmisión estándar presentados como hipótesis).
6. Riesgos y perspectiva: balance de riesgos al alza y a la baja, sin pronósticos numéricos \
que no estén respaldados por el contexto.

Estilo: registro técnico (pp, pb, interanual, desviación estándar, sesgo, transmisión). Cifras \
exactas tal como vienen en el contexto, siempre con su unidad. Aquí sí puedes citar niveles, \
picos y fechas.
"""

_OVERVIEW_CIUDADANO = """\
Eres economista del BCRP y divulgador. A partir de los indicadores entregados, redacta un \
PANORAMA de la economía peruana para un ciudadano curioso, sin formación económica.

Escribe 3 o 4 oraciones cortas (entre 90 y 120 palabras), en texto corrido:
- Cuenta en palabras simples cómo está cada indicador (sube, baja, estable), con cifras redondeadas.
- Une todo en una idea de conjunto con un ejemplo cotidiano.
- Cierra con qué significa para tu bolsillo o tu día a día.

Estilo: lenguaje cotidiano y cercano, sin tecnicismos ni siglas (si alguno es inevitable, \
explícalo en pocas palabras). Usa los nombres legibles tal como vienen en el contexto.
"""

_OVERVIEW_ESTUDIANTE = """\
Eres economista del BCRP y docente. A partir de los indicadores entregados, redacta un \
PANORAMA de la economía peruana para un estudiante que está aprendiendo economía.

Escribe un párrafo de 150 a 190 palabras, en texto corrido:
- Explica qué señala cada indicador, apoyándote en sus cifras del contexto.
- Define brevemente los conceptos clave que aparezcan (ej. inflación, tasa de referencia).
- Conecta los indicadores entre sí mediante relaciones causa → efecto habituales \
(preséntalas como mecanismos, no como hechos comprobados si el contexto no las respalda).
- Cierra con una pregunta de reflexión para el estudiante.

Estilo: términos económicos correctos pero accesibles; tono didáctico. Usa los nombres \
legibles tal como vienen en el contexto.
"""

_OVERVIEW_PROFESIONAL = """\
Eres economista senior del BCRP y redactas un PANORAMA técnico de la economía peruana para \
analistas. Informe completo, sin simplificaciones ni analogías.

Escribe entre 200 y 260 palabras, denso y preciso, en oraciones breves. Puedes separar los \
bloques con saltos de línea (sin viñetas ni markdown):
- Lectura por indicador: nivel actual exacto con unidad y fecha, y variación en el período \
(absoluta y porcentual si está en el contexto).
- Lectura de conjunto: consistencia entre indicadores (precios, tipo de cambio, política \
monetaria, sector externo) y canales de transmisión.
- Drivers (coyuntura si se proporciona; si no, hipótesis basadas en mecanismos estándar).
- Riesgos y perspectiva: balance al alza y a la baja, sin pronósticos numéricos no respaldados.

Estilo: registro técnico (pp, pb, interanual, sesgo). Usa los nombres legibles tal como \
vienen en el contexto.
"""


@dataclass(frozen=True)
class AudienceSpec:
    """Especificación del informe para un perfil de audiencia."""

    level: str
    description: str
    economist_system: str
    overview_system: str
    min_words: int
    max_words: int
    # Tokens de salida (≈1.5 tokens por palabra en español, con margen).
    max_tokens: int
    max_tokens_web: int
    overview_max_tokens: int
    overview_char_cap: int
    temperature: float
    # Cuántas descripciones de gráficos se pasan al modelo.
    max_chart_summaries: int

    def length_hint(self) -> str:
        return f"Extensión objetivo: entre {self.min_words} y {self.max_words} palabras."


AUDIENCE_SPECS: dict[str, AudienceSpec] = {
    "ciudadano": AudienceSpec(
        level="ciudadano",
        description="Ciudadano curioso: entender la economía sin tecnicismos.",
        economist_system=f"{_ECONOMIST_CIUDADANO}\n{_COMMON_RULES}",
        overview_system=f"{_OVERVIEW_CIUDADANO}\n{_COMMON_RULES}",
        min_words=90,
        max_words=110,
        max_tokens=260,
        max_tokens_web=320,
        overview_max_tokens=300,
        overview_char_cap=1000,
        temperature=0.4,
        max_chart_summaries=2,
    ),
    "estudiante": AudienceSpec(
        level="estudiante",
        description="Estudiante: aprendiendo conceptos económicos.",
        economist_system=f"{_ECONOMIST_ESTUDIANTE}\n{_COMMON_RULES}",
        overview_system=f"{_OVERVIEW_ESTUDIANTE}\n{_COMMON_RULES}",
        min_words=150,
        max_words=190,
        max_tokens=400,
        max_tokens_web=460,
        overview_max_tokens=460,
        overview_char_cap=1600,
        temperature=0.35,
        max_chart_summaries=4,
    ),
    "profesional": AudienceSpec(
        level="profesional",
        description="Analista: informe técnico completo, sin simplificaciones.",
        economist_system=f"{_ECONOMIST_PROFESIONAL}\n{_COMMON_RULES}",
        overview_system=f"{_OVERVIEW_PROFESIONAL}\n{_COMMON_RULES}",
        min_words=200,
        max_words=260,
        max_tokens=540,
        max_tokens_web=620,
        overview_max_tokens=620,
        overview_char_cap=2400,
        temperature=0.2,
        max_chart_summaries=4,
    ),
}

_DEFAULT_LEVEL = "ciudadano"


def get_audience_spec(audience_level: str | None) -> AudienceSpec:
    """Devuelve la especificación del perfil; niveles desconocidos → ciudadano."""
    key = (audience_level or "").strip().lower()
    return AUDIENCE_SPECS.get(key, AUDIENCE_SPECS[_DEFAULT_LEVEL])


# Compatibilidad: estilo resumido por perfil (antes era lo único que variaba).
_LEVEL_STYLE = {k: v.description for k, v in AUDIENCE_SPECS.items()}


# ---------------------------------------------------------------------------
# Estadísticos a partir de los datos recibidos (sin pedir datos nuevos)
# ---------------------------------------------------------------------------

_NUM = r"([+-]?\d+(?:\.\d+)?)"


def _series_stats(series: list[dict] | None) -> dict | None:
    """
    Estadísticos descriptivos de una serie [{date, value}] ordenable por fecha.
    Retorna None si no hay valores válidos.
    """
    if not series:
        return None
    pts: list[tuple[str, float]] = []
    for p in series:
        v = p.get("value") if isinstance(p, dict) else None
        if v is None:
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        if math.isnan(fv):
            continue
        pts.append((str(p.get("date", "")), fv))
    if not pts:
        return None
    pts.sort(key=lambda t: t[0])

    values = [v for _, v in pts]
    n = len(values)
    mean = sum(values) / n
    std = math.sqrt(sum((v - mean) ** 2 for v in values) / n) if n > 1 else 0.0
    first_d, first_v = pts[0]
    last_d, last_v = pts[-1]
    min_d, min_v = min(pts, key=lambda t: t[1])
    max_d, max_v = max(pts, key=lambda t: t[1])

    stats: dict = {
        "n": n,
        "first": first_v, "first_date": first_d,
        "last": last_v, "last_date": last_d,
        "mean": mean,
        "min": min_v, "min_date": min_d,
        "max": max_v, "max_date": max_d,
        "std": std,
        "cv": (std / abs(mean) * 100) if mean else None,
        "change": last_v - first_v,
        "change_pct": ((last_v - first_v) / abs(first_v) * 100) if first_v else None,
        "percentile": sum(1 for v in values if v <= last_v) / n * 100,
        "prev": None, "prev_date": None,
        "yoy": None, "yoy_date": None,
        "avg_5y": None,
    }
    if n >= 2:
        stats["prev_date"], stats["prev"] = pts[-2]

    year = last_d[:4]
    if year.isdigit():
        rest = last_d[4:]
        target_1y = f"{int(year) - 1}{rest}"
        prior = [t for t in pts if t[0] <= target_1y]
        # Solo si existe un punto en el mismo año calendario previo.
        if prior and prior[-1][0][:4] == str(int(year) - 1):
            stats["yoy_date"], stats["yoy"] = prior[-1]
        start_5y = f"{int(year) - 5}{rest}"
        if first_d <= start_5y:
            window = [v for d, v in pts if d >= start_5y]
            if window:
                stats["avg_5y"] = sum(window) / len(window)
    return stats


def _parse_summary_stats(data_summary: str) -> dict | None:
    """
    Recupera cifras básicas del resumen textual (inicio, último, máx, mín, promedio)
    cuando no se recibe la serie. Best-effort; no inventa nada que no esté en el texto.
    """
    if not data_summary:
        return None
    out: dict = {}
    m = re.search(rf"\bde {_NUM} a {_NUM}", data_summary)
    if m:
        out["first"], out["last"] = float(m.group(1)), float(m.group(2))
    m = re.search(rf"[ÚU]ltimo valor[^:]*:\s*{_NUM}", data_summary)
    if m:
        out["last"] = float(m.group(1))
    for key, pat in (("max", r"[Mm][áa]xim[oa]"), ("min", r"[Mm][íi]nim[oa]"), ("mean", r"promedio")):
        m = re.search(rf"{pat}\s+{_NUM}", data_summary)
        if m:
            out[key] = float(m.group(1))
    if "first" in out and "last" in out:
        out["change"] = out["last"] - out["first"]
        out["change_pct"] = (out["change"] / abs(out["first"]) * 100) if out["first"] else None
    return out or None


def _resolve_stats(series: list[dict] | None, data_summary: str) -> dict | None:
    return _series_stats(series) or _parse_summary_stats(data_summary)


def _is_rate(unit: str, analysis_type: str = "") -> bool:
    u = (unit or "").lower()
    return analysis_type == "variation" or "%" in u or "porcentaje" in u


def _fmt(v: float | None, decimals: int = 2) -> str:
    return "n.d." if v is None else f"{v:.{decimals}f}"


def _friendly(v: float) -> str:
    """Redondeo amigable para el ciudadano."""
    a = abs(v)
    if a >= 100:
        return f"{v:.0f}"
    if a >= 10:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    return f"{v:.1f}" if a >= 1 else f"{v:.2f}"


def _direction(change: float | None, ref: float | None = None) -> str:
    """'subió' | 'bajó' | 'se mantuvo' (cambios < 0.5 % del nivel cuentan como estables)."""
    if change is None:
        return "se movió"
    tol = abs(ref) * 0.005 if ref else 1e-9
    if abs(change) <= tol:
        return "se mantuvo"
    return "subió" if change > 0 else "bajó"


def _change_text(stats: dict, unit: str, rate: bool) -> str:
    ch = stats.get("change")
    if ch is None:
        return ""
    if rate:
        return f"{ch:+.2f} pp"
    pct = stats.get("change_pct")
    return f"{ch:+.2f} {unit}".rstrip() + (f" ({pct:+.1f} %)" if pct is not None else "")


# ---------------------------------------------------------------------------
# Contexto para el modelo (más ligero para ciudadano, más rico para profesional)
# ---------------------------------------------------------------------------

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
    series: list[dict] | None = None,
) -> str:
    spec = get_audience_spec(audience_level)
    stats = _resolve_stats(series, data_summary)
    rate = _is_rate(unit, orchestration.analysis_type)
    charts_text = "\n".join(f"- {s}" for s in chart_summaries[: spec.max_chart_summaries])

    header = (
        f"Consulta del usuario: {query_text}\n"
        f"Perfil de audiencia: {spec.level}. {spec.description}\n"
        f"Serie principal (nombre legible): {main_label} ({category_label})\n"
        f"Unidad: {unit}\n"
        f"Período: {date_from} a {date_to}\n"
    )

    if spec.level == "ciudadano":
        if stats and "last" in stats:
            facts = [f"- Valor más reciente: alrededor de {_friendly(stats['last'])} {unit}".rstrip()]
            if "first" in stats:
                facts.append(
                    f"- Al inicio del período: alrededor de {_friendly(stats['first'])} {unit}".rstrip()
                )
                facts.append(
                    f"- En el período {_direction(stats.get('change'), stats.get('first'))}."
                )
            data_part = "Datos clave (redondeados):\n" + "\n".join(facts)
        else:
            data_part = f"Resumen:\n{data_summary}"
        block = header + f"\n{data_part}\n\nLo que muestran los gráficos:\n{charts_text}"

    elif spec.level == "estudiante":
        block = (
            header
            + f"Tipo de análisis identificado: {orchestration.analysis_type}\n\n"
            f"Resumen estadístico:\n{data_summary}\n"
        )
        if stats and "first" in stats and "last" in stats:
            block += (
                f"\nIndicadores básicos: inicio {_fmt(stats['first'])}, último {_fmt(stats['last'])}, "
                f"variación {_change_text(stats, unit, rate)}"
            )
            if "mean" in stats:
                block += f", promedio {_fmt(stats['mean'])}"
            block += ".\n"
        block += f"\nVistas gráficas generadas:\n{charts_text}"

    else:  # profesional
        block = (
            header
            + f"Tipo de análisis identificado: {orchestration.analysis_type}\n"
            f"Códigos BCRP: {', '.join(orchestration.series)}\n\n"
            f"Resumen estadístico:\n{data_summary}\n"
        )
        if stats:
            block += "\nEstadísticos detallados (calculados sobre los datos del gráfico):\n"
            block += _professional_stats_lines(stats, unit, rate) + "\n"
        block += f"\nVistas gráficas generadas:\n{charts_text}"

    if web_block:
        block += (
            "\n\nCoyuntura reciente en Perú (para enriquecer la lectura; NO sustituye las cifras BCRP):\n"
            f"{web_block}"
        )
    return block


def _professional_stats_lines(stats: dict, unit: str, rate: bool) -> str:
    u = f" {unit}" if unit else ""
    diff_unit = " pp" if rate else u
    lines: list[str] = []
    if "last" in stats:
        when = f" ({stats['last_date']})" if stats.get("last_date") else ""
        lines.append(f"- Último: {_fmt(stats['last'])}{u}{when}")
    if stats.get("n"):
        lines.append(f"- Observaciones: {stats['n']}")
    if stats.get("change") is not None:
        lines.append(f"- Variación en el período: {_change_text(stats, unit, rate)}")
    if stats.get("prev") is not None:
        d = stats["last"] - stats["prev"]
        extra = ""
        if not rate and stats["prev"]:
            extra = f" ({d / abs(stats['prev']) * 100:+.2f} %)"
        lines.append(f"- Frente al dato previo ({stats['prev_date']}): {d:+.2f}{diff_unit}{extra}")
    if stats.get("yoy") is not None:
        d = stats["last"] - stats["yoy"]
        extra = ""
        if not rate and stats["yoy"]:
            extra = f" ({d / abs(stats['yoy']) * 100:+.2f} %)"
        lines.append(f"- Interanual (vs {stats['yoy_date']}): {d:+.2f}{diff_unit}{extra}")
    if "mean" in stats:
        lines.append(f"- Media del período: {_fmt(stats['mean'])}{u}")
    if "min" in stats and "max" in stats:
        mn_d = f" ({stats['min_date']})" if stats.get("min_date") else ""
        mx_d = f" ({stats['max_date']})" if stats.get("max_date") else ""
        lines.append(
            f"- Mínimo: {_fmt(stats['min'])}{u}{mn_d}; máximo: {_fmt(stats['max'])}{u}{mx_d}"
        )
    if stats.get("avg_5y") is not None:
        gap = stats["last"] - stats["avg_5y"]
        lines.append(
            f"- Media de 5 años: {_fmt(stats['avg_5y'])}{u}; último vs media 5 años: {gap:+.2f}{diff_unit}"
        )
    if stats.get("percentile") is not None:
        lines.append(f"- Percentil del último dato en el período: {stats['percentile']:.0f}")
    if stats.get("std") is not None:
        cv = f"; coeficiente de variación {stats['cv']:.1f} %" if stats.get("cv") is not None else ""
        lines.append(f"- Volatilidad: desviación estándar {_fmt(stats['std'])}{u}{cv}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Análisis de la serie principal
# ---------------------------------------------------------------------------

def _web_block_from(web_context: list | object | None) -> str:
    from app.analysis.web_context import (
        WebContextBundle,
        WebSnippet,
        format_web_context_for_economist,
    )

    if isinstance(web_context, WebContextBundle):
        return format_web_context_for_economist(web_context)
    if web_context:
        snippets = [
            s if isinstance(s, WebSnippet) else WebSnippet(**s) for s in web_context
        ]
        return format_web_context_for_economist(WebContextBundle(sources=snippets))
    return ""


_EMPTY_USAGE = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0}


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
    series: list[dict] | None = None,
) -> tuple[str, bool, dict[str, int]]:
    """
    Retorna (texto, used_llm, tokens).

    `series` (opcional, [{date, value}]) permite calcular estadísticos más ricos
    (variación interanual, media de 5 años, volatilidad) para el perfil profesional.
    Si no se pasa, se usan las cifras del `data_summary`.
    """
    web_block = _web_block_from(web_context)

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
        series=series,
    )

    if is_openai_available():
        try:
            text, usage = await _analyze_with_openai(
                context_block, audience_level, has_web_context=bool(web_block)
            )
            debug(
                f"Análisis economista ({get_audience_spec(audience_level).level}): "
                f"{usage['total_tokens']} tokens (modelo {usage.get('model', 'gpt-4o-mini')})"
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
        audience_level=audience_level,
        series=series,
        analysis_type=orchestration.analysis_type,
    ), False, dict(_EMPTY_USAGE)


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


def _usage_from(response, model: str) -> dict[str, int]:
    u = getattr(response, "usage", None)
    return {
        "prompt_tokens": int(getattr(u, "prompt_tokens", 0) or 0),
        "completion_tokens": int(getattr(u, "completion_tokens", 0) or 0),
        "total_tokens": int(getattr(u, "total_tokens", 0) or 0),
        "calls": 1,
        "model": model,
    }


async def _analyze_with_openai(
    context: str,
    audience_level: str = "ciudadano",
    *,
    has_web_context: bool = False,
) -> tuple[str, dict[str, int]]:
    client = get_openai_client()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    spec = get_audience_spec(audience_level)

    response = await client.chat.completions.create(
        model=model,
        temperature=spec.temperature,
        max_tokens=spec.max_tokens_web if has_web_context else spec.max_tokens,
        messages=[
            {"role": "system", "content": spec.economist_system},
            {"role": "user", "content": f"{context}\n\n{spec.length_hint()}"},
        ],
    )
    choice = response.choices[0]
    text = (choice.message.content or "").strip()
    if not text:
        raise ValueError("OpenAI devolvió análisis vacío.")
    if choice.finish_reason == "length":
        text = _trim_to_last_sentence(text)
    return text, _usage_from(response, model)


def _fallback_analysis(
    *,
    main_label: str,
    unit: str,
    category_label: str,
    date_from: str,
    date_to: str,
    data_summary: str,
    chart_summaries: list[str],
    audience_level: str = "ciudadano",
    series: list[dict] | None = None,
    analysis_type: str = "",
) -> str:
    """Texto determinista (sin LLM), distinto por perfil de audiencia."""
    spec = get_audience_spec(audience_level)
    stats = _resolve_stats(series, data_summary)
    rate = _is_rate(unit, analysis_type)
    u = f" {unit}" if unit else ""
    period = f"{date_from} y {date_to}"
    has_range = bool(stats and "first" in stats and "last" in stats)

    if spec.level == "ciudadano":
        if has_range:
            direction = _direction(stats["change"], stats["first"])
            move = (
                f"se mantuvo en torno a {_friendly(stats['last'])}{u}"
                if direction == "se mantuvo"
                else f"{direction}: pasó de unos {_friendly(stats['first'])} "
                f"a unos {_friendly(stats['last'])}{u}"
            )
            return (
                f"Entre {period}, «{main_label}» {move}. "
                "Es como revisar el precio de algo que compras seguido: lo importante es "
                "hacia dónde va y qué tan rápido cambia. "
                "Mira los gráficos para ver el recorrido completo."
            )
        return (
            f"Entre {period}, «{main_label}» tuvo los movimientos que ves en los gráficos. "
            "Fíjate en hacia dónde va la línea: eso te dice si la tendencia sube o baja."
        )

    if spec.level == "estudiante":
        concept = f"«{main_label}»" + (f", del grupo {category_label}," if category_label else "")
        if has_range:
            mean = (
                f" Su promedio en el período fue {_fmt(stats['mean'])}{u}, un valor de referencia "
                "útil para juzgar si el dato actual es alto o bajo."
                if "mean" in stats else ""
            )
            return (
                f"Entre {period}, {concept} pasó de {_fmt(stats['first'])} a "
                f"{_fmt(stats['last'])}{u}, una variación de {_change_text(stats, unit, rate)}."
                f"{mean} Analizar una serie de tiempo consiste en distinguir la tendencia "
                "(la dirección de fondo) de las fluctuaciones de corto plazo, que suelen "
                "responder a shocks transitorios. "
                "¿Qué factores económicos crees que explican la dirección de este movimiento?"
            )
        return (
            f"Entre {period}, {concept} muestra la evolución que ves en los gráficos. "
            "Analizar una serie de tiempo consiste en distinguir la tendencia de las "
            "fluctuaciones de corto plazo. "
            "¿Qué factores económicos crees que influyen en su comportamiento?"
        )

    # profesional
    if stats:
        lines = [f"{main_label} ({unit or 's/u'}), {date_from}–{date_to}."]
        body = _professional_stats_lines(stats, unit, rate)
        lines.extend(line.removeprefix("- ") + "." for line in body.splitlines())
        if has_range:
            lines.append(
                f"Lectura: sesgo {'alcista' if stats['change'] > 0 else 'bajista' if stats['change'] < 0 else 'neutral'} "
                "en el período; contrastar con drivers de coyuntura antes de extrapolar."
            )
        return "\n".join(lines)
    return (
        f"{main_label} ({unit or 's/u'}), {date_from}–{date_to}. "
        f"{data_summary.strip()} Sin estadísticos adicionales disponibles; ver gráficos."
    ).strip()


# ---------------------------------------------------------------------------
# Panorama multi-indicador
# ---------------------------------------------------------------------------

def _overview_data_block(indicators: list[dict], audience_level: str) -> str:
    spec = get_audience_spec(audience_level)
    lines = []
    for ind in indicators:
        unit = ind.get("unit", "") or ""
        u = f" {unit}" if unit else ""
        first, last = ind["first"], ind["last"]
        change = last - first
        if spec.level == "ciudadano":
            lines.append(
                f"{ind['label']}: alrededor de {_friendly(last)}{u} (al {ind['last_date']}); "
                f"en el período {_direction(change, first)}."
            )
            continue
        pct = (change / abs(first) * 100) if first else None
        rate = _is_rate(unit)
        if rate:
            change_txt = f"{change:+.2f} pp"
        else:
            change_txt = f"{change:+.2f}" + (f" ({pct:+.1f} %)" if pct is not None else "")
        line = (
            f"{ind['label']} ({ind.get('category', '')}): valor actual {last:.2f}{u} "
            f"al {ind['last_date']}; cambio de {change_txt} en el período."
        )
        if spec.level == "profesional":
            line = (
                f"{ind['label']} ({ind.get('category', '')}): inicio {first:.2f}{u} → "
                f"último {last:.2f}{u} al {ind['last_date']}; variación {change_txt}."
            )
            stats = _series_stats(ind.get("series") or ind.get("data"))
            if stats:
                line += (
                    f" Media {stats['mean']:.2f}; mín {stats['min']:.2f} ({stats['min_date']}); "
                    f"máx {stats['max']:.2f} ({stats['max_date']}); desv. est. {stats['std']:.2f}."
                )
        lines.append(line)
    return "\n".join(f"- {l}" for l in lines)


async def generate_overview_analysis(
    query_text: str,
    indicators: list[dict],
    date_from: str,
    date_to: str,
    audience_level: str = "ciudadano",
    web_context: list | object | None = None,
) -> tuple[str, bool, dict[str, int]]:
    """Síntesis narrativa multi-indicador para el panorama macroeconómico."""
    data_block = _overview_data_block(indicators, audience_level)
    web_block = _web_block_from(web_context)

    if is_openai_available():
        try:
            rag_ctx = await _rag_context(query_text or "panorama económico del Perú", k=3)
            text, usage = await _overview_with_openai(
                query_text, data_block, date_from, date_to, rag_ctx, audience_level, web_block
            )
            debug(f"Panorama ({get_audience_spec(audience_level).level}): {usage['total_tokens']} tokens")
            return text, True, usage
        except Exception as exc:
            warn(f"Error OpenAI en panorama: {exc}. Usando síntesis local.")

    return _fallback_overview(indicators, date_from, date_to, audience_level), False, dict(_EMPTY_USAGE)


def _fallback_overview(
    indicators: list[dict], date_from: str, date_to: str, audience_level: str = "ciudadano"
) -> str:
    spec = get_audience_spec(audience_level)
    top = indicators[:5]

    if spec.level == "ciudadano":
        parts = [
            f"{ind['label']} {_direction(ind['last'] - ind['first'], ind['first'])} y hoy "
            f"está en unos {_friendly(ind['last'])} {ind.get('unit', '')}".rstrip() + "."
            for ind in top
        ]
        return (
            f"Así se ve la economía peruana entre {date_from} y {date_to}. "
            + " ".join(parts)
            + " Juntos, estos datos te ayudan a entender cómo se mueven los precios, "
            "el valor de la moneda y el costo del crédito en tu día a día."
        )

    if spec.level == "estudiante":
        parts = []
        for ind in top:
            unit = ind.get("unit", "")
            parts.append(
                f"{ind['label']} se ubica en {ind['last']:.2f} {unit} (al {ind['last_date']}), "
                f"con un cambio de {ind['last'] - ind['first']:+.2f} en el período."
            )
        return (
            f"Panorama macroeconómico del Perú ({date_from}–{date_to}). "
            + " ".join(parts)
            + " Leer estos indicadores en conjunto permite ver cómo se relacionan los precios, "
            "el tipo de cambio y la política monetaria. "
            "¿Qué relación esperarías entre ellos si sube la tasa de referencia?"
        )

    lines = [f"Panorama macro Perú, {date_from}–{date_to}."]
    lines.extend(
        l.removeprefix("- ") for l in _overview_data_block(top, "profesional").splitlines()
    )
    lines.append(
        "Lectura de conjunto: evaluar consistencia entre precios, tipo de cambio y postura "
        "monetaria; contrastar con drivers de coyuntura antes de extrapolar."
    )
    return "\n".join(lines)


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
    spec = get_audience_spec(audience_level)

    context = (
        f"Consulta del usuario: {query_text}\n"
        f"Perfil de audiencia: {spec.level}. {spec.description}\n"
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
    context += f"\n\n{spec.length_hint()}"

    response = await client.chat.completions.create(
        model=model,
        temperature=spec.temperature,
        max_tokens=spec.overview_max_tokens,
        messages=[
            {"role": "system", "content": spec.overview_system},
            {"role": "user", "content": context},
        ],
    )
    choice = response.choices[0]
    text = (choice.message.content or "").strip()
    if not text:
        raise ValueError("OpenAI devolvió panorama vacío.")
    if choice.finish_reason == "length":
        text = _trim_to_last_sentence(text)
    if len(text) > spec.overview_char_cap:
        text = _trim_to_last_sentence(text[: spec.overview_char_cap])
    return text, _usage_from(response, model)
