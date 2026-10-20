"""Etapa 3 — Selección de series entre las candidatas recuperadas.

- **Con LLM:** una llamada que recibe el ``QueryFrame`` y, por concepto, la lista de
  candidatas con sus metadatos (código, nombre, grupo, unidad, frecuencia, cobertura). La
  salida estructurada restringe los códigos a un ``enum`` con las candidatas y, además,
  cada código se valida contra la lista DE SU concepto: lo que no está en ella se
  descarta (y el concepto vuelve a la elección del ranker).
- **Sin LLM:** la elección del ranker de metadatos (``ConceptCandidates.pick``).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

from app.nlq.frame import ANALYSIS_TYPES, QueryFrame
from app.nlq.retrieval_plan import ConceptCandidates


@dataclass
class Selection:
    codes: list[list[str]]  # por concepto, en el orden del marco
    analysis_type: str = ""
    explanation: str = ""
    justifications: list[str] = field(default_factory=list)
    used_llm: bool = False
    usage: dict = field(default_factory=dict)
    clarify_concept: Optional[int] = None  # índice del concepto que el LLM pide aclarar
    rejected: list[str] = field(default_factory=list)  # códigos del LLM fuera de sus candidatas


def select_without_llm(frame: QueryFrame, concepts: list[ConceptCandidates]) -> Selection:
    return Selection(
        codes=[list(cc.pick[: max(1, cc.max_pick)]) for cc in concepts],
        explanation=" ".join(cc.note for cc in concepts if cc.note)[:500],
    )


# Margen mínimo (puntaje del ranker) de la elección sobre la mejor serie de OTRA lectura
# para omitir el LLM de selección; cobertura mínima del concepto por la serie. Calibrado
# en los conjuntos de desarrollo (ver docs/analisis_errores_plan.md).
SKIP_MARGIN = float(os.getenv("SELECTION_SKIP_MARGIN", "0.05"))
SKIP_COVERAGE = 0.9


def selection_skip_mode() -> str:
    """``SELECTION_SKIP``: «omitir» (defecto), «sombra» (solo registra en la traza si se
    habría omitido) o «nunca»."""
    raw = os.getenv("SELECTION_SKIP", "1").strip().lower()
    if raw in ("0", "off", "no", "nunca", "false"):
        return "nunca"
    if raw in ("sombra", "shadow"):
        return "sombra"
    return "omitir"


def decisive_reason(frame: QueryFrame, concepts: list[ConceptCandidates]) -> str:
    """Motivo para omitir el LLM de selección ('' si hace falta).

    Con 1 a 3 conceptos de indicador concreto (sin tema, geografía, desglose, componente
    ni ambigüedad, y sin panorama) en los que, para CADA uno, la elección del ranker:
    - coincide con la serie de un plan validado para una consulta casi idéntica, o
    - es la primera candidata, cubre el concepto (≥ 0,9) y aventaja en ≥ ``SKIP_MARGIN``
      a la mejor serie de otra lectura (las variantes de la misma serie no compiten).
    """
    if not 1 <= len(concepts) <= 3 or frame.overview:
        return ""
    reasons = [_concept_decisive(cc) for cc in concepts]
    if not all(reasons):
        return ""
    return reasons[0] if len(set(reasons)) == 1 else "ranker con margen"


def _concept_decisive(cc: ConceptCandidates) -> str:
    c = cc.concept
    if (c.is_theme or c.departments or c.regional_breakdown or c.ambiguous or c.component
            or cc.status != "ok" or not cc.pick or cc.max_pick != 1):
        return ""
    hint = cc.cache_hint or {}
    if hint:
        from app.nlq import plan_cache

        if hint.get("series", [])[:1] == cc.pick[:1] and hint.get("similitud", 0) >= plan_cache.same_similarity():
            return "plan validado casi idéntico"
        return ""  # hay un plan similar distinto de la elección: decide el LLM
    if cc.margin is None or cc.margin < SKIP_MARGIN:
        return ""
    first = cc.candidates[0] if cc.candidates else None
    if first is None or first.code != cc.pick[0] or first.coverage < SKIP_COVERAGE:
        return ""
    return "ranker con margen"


_SELECTION_SYSTEM = """\
Eliges series estadísticas del BCRP para responder una pregunta. Para cada concepto \
recibes una lista de candidatas recuperadas del catálogo (ordenadas por pertinencia según \
sus metadatos). Reglas:
- Elige SOLO códigos de la lista de ESE concepto; nunca inventes códigos.
- La columna rec marca con «*» la serie recomendada por los metadatos del catálogo. \
Consérvala salvo que contradiga un calificador explícito de la pregunta (moneda, \
departamento, frecuencia, tipo de valor, componente o entidad). No cambies a una serie \
trimestral o anual, a otra unidad o a un sub-ítem si la pregunta no lo pide.
- Elige la serie que mide exactamente lo pedido con sus calificadores (moneda, \
departamento, frecuencia, tipo de valor, componente). Si no hay calificadores, prefiere la \
serie agregada de referencia del concepto (nacional, mensual, vigente) y no un sub-ítem.
- Si ningún código está marcado con «*», elige tú la candidata que mide el concepto \
(aunque no sea la primera de la lista). Deja codigos vacío solo si ninguna candidata \
mide lo pedido (no elijas una serie de otro tema).
- Su cobertura (desde/hasta) debe incluir el periodo pedido.
- Para un concepto marcado como TEMA elige de 3 a 5 series del Perú que den un panorama del \
tema (distintos cuadros, sin repetir variantes de la misma serie).
- No elijas series de otros países salvo que la pregunta los nombre.
- Respeta el máximo de series por concepto indicado.
- aclarar=true solo si un concepto es un término genérico que abarca indicadores distintos \
sin lectura dominante; indica su índice en concepto_a_aclarar (si no, -1). Una pregunta que \
nombra un indicador concreto no se aclara: elige la mejor candidata.
- tipo_analisis: evolution, variation (variaciones), comparison (2 series), point (un \
valor puntual) u overview (3 a 6 series).
- Sé breve: justificacion de 15 palabras como máximo por concepto; explicacion, una frase.
"""


def _concept_block(i: int, cc: ConceptCandidates) -> str:
    c = cc.concept
    quals = []
    if c.is_theme:
        quals.append("TEMA")
    for label, value in (("moneda", c.currency), ("frecuencia", c.frequency),
                         ("tipo de valor", c.value_kind), ("componente", c.component),
                         ("lectura", c.reading)):
        if value:
            quals.append(f"{label}={value}")
    if c.departments:
        quals.append("departamentos=" + ", ".join(c.departments))
    if c.regional_breakdown:
        quals.append("desglose por departamentos")
    lines = [
        f"Concepto {i}: «{c.text}» ({'; '.join(quals) or 'sin calificadores'}); "
        f"máximo {max(1, cc.max_pick)} serie(s).",
    ]
    if cc.cache_hint:
        lines.append(
            f"Plan validado de una consulta parecida («{cc.cache_hint.get('consulta', '')}», "
            f"similitud {cc.cache_hint.get('similitud', 0):.2f}) usó: "
            + ", ".join(cc.cache_hint.get("series", [])) + ". Úsalo solo si mide lo pedido aquí."
        )
    lines.append("codigo|rec|nombre|grupo|categoria|unidad|frecuencia|desde|hasta|geo")
    limit = 15 if c.is_theme or cc.max_pick > 1 else 8
    for cand in cc.candidates[:limit]:
        r = cand.row()
        rec = "*" if cand.code in cc.pick else ""
        lines.append("|".join([str(r.get("code", "")), rec] + [str(r.get(k, "")) for k in (
            "name", "group", "category", "unit", "frequency", "start", "end", "geo"
        )]))
    return "\n".join(lines)


def selection_schema(concepts: list[ConceptCandidates]) -> dict[str, Any]:
    codes = sorted({
        c.code for cc in concepts
        for c in cc.candidates[: 15 if cc.concept.is_theme or cc.max_pick > 1 else 8]
    })
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "selecciones": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "concepto": {"type": "integer"},
                        "codigos": {"type": "array", "items": {"type": "string", "enum": codes}},
                        "justificacion": {"type": "string"},
                    },
                    "required": ["concepto", "codigos", "justificacion"],
                },
            },
            "tipo_analisis": {"type": "string", "enum": ["", *ANALYSIS_TYPES]},
            "explicacion": {"type": "string"},
            "aclarar": {"type": "boolean"},
            "concepto_a_aclarar": {"type": "integer"},
        },
        "required": ["selecciones", "tipo_analisis", "explicacion", "aclarar", "concepto_a_aclarar"],
    }


def build_selection_messages(frame: QueryFrame, concepts: list[ConceptCandidates],
                             context: str = "") -> list[dict[str, str]]:
    p = frame.period
    period = f"{p.date_from} a {p.date_to}" + ("" if p.explicit else " (por defecto)")
    blocks = "\n\n".join(_concept_block(i, cc) for i, cc in enumerate(concepts))
    if any(":" in c.code for cc in concepts for c in cc.candidates):
        # Solo si hay candidatas de otras fuentes: el prompt de las consultas BCRP no cambia.
        blocks += (
            "\n\nNota: hay candidatas de otras fuentes (Banco Mundial, FMI, MEF); la columna "
            "grupo indica la fuente y geo el país. En una comparación entre países elige UN "
            "indicador: se graficará para cada país pedido; evita unidades en moneda nacional "
            "(UMN), que no son comparables entre países."
        )
    user = (
        f"{context}"
        f"Fecha de hoy: {date.today().isoformat()}\n"
        f"Pregunta: {frame.query.strip()}\n"
        f"Interpretación: {frame.interpretation or '-'}\n"
        f"Relación pedida: {frame.relation or 'ninguna'}; periodo: {period}\n\n"
        f"{blocks}"
    )
    return [
        {"role": "system", "content": _SELECTION_SYSTEM},
        {"role": "user", "content": user},
    ]


def parse_selection(data: dict, concepts: list[ConceptCandidates]) -> Selection:
    """Valida la respuesta: cada código debe pertenecer a las candidatas de su concepto."""
    chosen: list[list[str]] = [[] for _ in concepts]
    justifications = ["" for _ in concepts]
    rejected: list[str] = []
    for item in data.get("selecciones") or []:
        if not isinstance(item, dict):
            continue
        try:
            i = int(item.get("concepto"))
        except (TypeError, ValueError):
            continue
        if not 0 <= i < len(concepts):
            continue
        allowed = set(concepts[i].codes)
        for raw in item.get("codigos") or []:
            code = str(raw).strip().upper()
            if code in allowed and code not in chosen[i]:
                chosen[i].append(code)
            elif code not in allowed:
                rejected.append(code)
        chosen[i] = chosen[i][: max(1, concepts[i].max_pick)]
        justifications[i] = str(item.get("justificacion") or "")[:300]
    for i, cc in enumerate(concepts):
        if not chosen[i]:
            chosen[i] = list(cc.pick[: max(1, cc.max_pick)])
    clarify = None
    if data.get("aclarar"):
        try:
            k = int(data.get("concepto_a_aclarar"))
            clarify = k if 0 <= k < len(concepts) else None
        except (TypeError, ValueError):
            clarify = None
    analysis = str(data.get("tipo_analisis") or "")
    return Selection(
        codes=chosen,
        analysis_type=analysis if analysis in ANALYSIS_TYPES else "",
        explanation=str(data.get("explicacion") or "")[:500],
        justifications=justifications,
        used_llm=True,
        clarify_concept=clarify,
        rejected=rejected,
    )


async def select_with_llm(frame: QueryFrame, concepts: list[ConceptCandidates],
                          context: str = "") -> Selection:
    from app.nlq.llm_orchestrator import get_openai_client, openai_model, usage_from_response

    if not any(cc.candidates for cc in concepts):
        return select_without_llm(frame, concepts)
    client = get_openai_client()
    response = await client.chat.completions.create(
        model=openai_model(),
        temperature=0,
        max_tokens=700,
        messages=build_selection_messages(frame, concepts, context),
        response_format={"type": "json_schema", "json_schema": {
            "name": "seleccion_series", "schema": selection_schema(concepts), "strict": True,
        }},
    )
    raw = response.choices[0].message.content or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"El LLM devolvió una selección inválida: {raw[:200]}") from exc
    selection = parse_selection(data, concepts)
    selection.usage = usage_from_response(response)
    return selection
