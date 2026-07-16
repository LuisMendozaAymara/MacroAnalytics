"""Conceptos económicos/fiscales → series BCRP concretas (antes de RAG genérico)."""
from __future__ import annotations

from dataclasses import dataclass

from app.nlq.query_planner import normalize_text


@dataclass(frozen=True)
class ConceptPlan:
    codes: list[str]
    labels: list[str]
    analysis_type: str
    interpretation: str
    concept_key: str


_CONCEPTS: tuple[tuple[str, tuple[str, ...], tuple[str, ...], tuple[str, ...], str], ...] = (
    (
        "canon_minero",
        (
            "canon minero",
            "canon minera",
            "canones mineros",
            "canon y regalias",
            "canon y regalías",
            "regalias mineras",
            "regalías mineras",
            "regalias minera",
            "que es el canon minero",
            "que es canon minero",
        ),
        ("PN37897FM", "PN37904FM", "PM05873FA"),
        (
            "Canon y regalías (mill. S/)",
            "Canon y regalías — gobierno general",
            "Canon petrolero (anual)",
        ),
        "overview",
    ),
    (
        "reservas_internacionales",
        (
            "reservas internacionales",
            "reservas del bcrp",
            "activos de reserva",
        ),
        ("PD09978MA", "PD09983MA"),
        ("Reservas internacionales netas", "Reservas internacionales brutas"),
        "evolution",
    ),
    (
        "canasta_basica",
        (
            "canasta basica",
            "canasta básica",
            "canasta alimentaria",
        ),
        ("PN01270PM", "PN01271PM"),
        ("IPC Lima Metropolitana", "Inflación mensual Lima"),
        "evolution",
    ),
)


def _is_concept_query(q: str) -> bool:
    """Evita que «canon minero» active rutas de producción minera regional."""
    return any(
        token in q
        for token in (
            "canon minero",
            "canon minera",
            "canon y regalia",
            "regalia minera",
            "regalias mineras",
        )
    )


def plan_concept(query: str) -> ConceptPlan | None:
    q = normalize_text(query)
    for key, aliases, codes, labels, atype in _CONCEPTS:
        if any(alias in q for alias in aliases):
            from app.catalog.metadata_catalog import get_catalog

            cat = get_catalog()
            valid_codes: list[str] = []
            valid_labels: list[str] = []
            for code, label in zip(codes, labels):
                if cat.get(code):
                    valid_codes.append(code)
                    valid_labels.append(label)
            if not valid_codes:
                continue
            if len(valid_codes) == 1:
                atype = "evolution"
            interp = {
                "canon_minero": (
                    "Ingresos por canon y regalías (mineras y otras) publicados por el BCRP. "
                    "Complementa la lectura con producción minera si te interesa el volumen extraído."
                ),
                "reservas_internacionales": "Evolución de las reservas internacionales del BCRP.",
                "canasta_basica": "Evolución del costo de vida en Lima (IPC BCRP).",
            }.get(key, f"Indicadores relacionados con «{aliases[0]}».")
            return ConceptPlan(
                codes=valid_codes[:4],
                labels=valid_labels[:4],
                analysis_type=atype,
                interpretation=interp,
                concept_key=key,
            )
    return None


def rag_should_skip_for_concept(query: str) -> bool:
    """Si hay concepto fiscal claro, no dejar que RAG elija series irrelevantes."""
    return _is_concept_query(normalize_text(query))
