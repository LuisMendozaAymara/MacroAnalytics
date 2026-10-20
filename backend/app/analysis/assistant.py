
from __future__ import annotations

import os
import re

from app.nlq.llm_orchestrator import get_openai_client, is_openai_available

# Perfiles de aprendizaje → tono/profundidad de la respuesta
_LEVEL_GUIDE = {
    "ciudadano": (
        "Público general sin formación económica. Usa lenguaje muy simple, analogías cotidianas "
        "y evita tecnicismos; si usas uno, explícalo en la misma frase."
    ),
    "estudiante": (
        "Estudiante que aprende economía. Explica con claridad, define los términos clave y "
        "puedes mencionar cómo se mide el indicador."
    ),
    "profesional": (
        "Profesional o analista. Sé preciso y técnico, menciona matices, metodología y relaciones "
        "entre variables cuando corresponda."
    ),
}

_ASSISTANT_SYSTEM = """\
Eres un asistente educativo del BCRP especializado en macroeconomía peruana.
Respondes preguntas conceptuales usando EXCLUSIVAMENTE el CONTEXTO proporcionado
(glosario, notas metodológicas y metadatos de series del BCRP).

Reglas:
- Responde en español, en 2 a 5 oraciones, sin markdown ni listas.
- Adapta el tono al perfil del usuario indicado.
- Si el CONTEXTO no cubre la pregunta, dilo con honestidad y sugiere reformular; NO inventes datos.
- No cites números concretos de coyuntura que no estén en el contexto.
- Cuando sea útil, menciona qué serie o indicador del BCRP permite analizar el tema.
"""


_SURVEY_RE = re.compile(
    r"\b(encuestas?|microdatos?|enaho|epen|endes|enapres|renamu|cenagro|censos?|inei)\b", re.IGNORECASE
)


def _fallback_answer(docs: list[dict]) -> str:
    if not docs:
        return (
            "No encontré información suficiente en el corpus para responder con precisión. "
            "Intenta reformular tu pregunta o consulta un indicador específico."
        )
    top = docs[0]
    return f"{top['title']}: {top['content']}"


async def answer_question(
    question: str,
    level: str = "ciudadano",
    k: int = 5,
) -> dict:
    """Responde una pregunta conceptual con RAG, adaptada al nivel de aprendizaje."""
    from app.analysis.rag import retrieve, is_rag_available

    level = (level or "ciudadano").strip().lower()
    if level not in _LEVEL_GUIDE:
        level = "ciudadano"

    if not is_rag_available():
        return {
            "answer": (
                "El asistente no está disponible en este momento. "
                "Inténtalo de nuevo más tarde."
            ),
            "sources": [],
            "used_llm": False,
            "rag_available": False,
        }

    import time
    from app.admin.rag_log import save_rag_log, docs_to_context

    doc_types = ["glossary", "methodology", "series"]
    if _SURVEY_RE.search(question or ""):
        # «¿Qué encuestas del INEI hay sobre…?»: fichas del catálogo de MICRODATOS (una por
        # encuesta) e indicadores calculados desde ellas (``series_ext``). Solo para estas
        # preguntas: el resto de respuestas del asistente no cambia.
        doc_types.append("series_ext")
    try:
        docs, metrics = await retrieve(
            question, k=k, doc_types=doc_types, return_metrics=True
        )
    except Exception as exc:
        # Proveedor de embeddings o BD caídos: respuesta local en vez de HTTP 500 (RNF03).
        print(f"[Assistant] RAG no disponible ({type(exc).__name__}): {exc}. Respuesta local.")
        return {
            "answer": _fallback_answer([]),
            "sources": [],
            "used_llm": False,
            "rag_available": False,
        }
    sources = [
        {"title": d["title"], "doc_type": d["doc_type"], "ref_id": d["ref_id"]}
        for d in docs
    ]

    if not docs:
        return {
            "answer": _fallback_answer(docs),
            "sources": [],
            "used_llm": False,
            "rag_available": True,
        }

    if not is_openai_available():
        return {
            "answer": _fallback_answer(docs),
            "sources": sources,
            "used_llm": False,
            "rag_available": True,
        }

    context = docs_to_context(docs)
    client = get_openai_client()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    user_msg = (
        f"Perfil del usuario: {level} — {_LEVEL_GUIDE[level]}\n\n"
        f"CONTEXTO:\n{context}\n\n"
        f"PREGUNTA: {question}"
    )

    llm_ms = 0
    tokens_total = 0
    try:
        t_llm = time.monotonic()
        response = await client.chat.completions.create(
            model=model,
            temperature=0.3,
            max_tokens=320,
            messages=[
                {"role": "system", "content": _ASSISTANT_SYSTEM},
                {"role": "user", "content": user_msg},
            ],
        )
        llm_ms = int((time.monotonic() - t_llm) * 1000)
        answer = (response.choices[0].message.content or "").strip()
        u = getattr(response, "usage", None)
        tokens_total = int(getattr(u, "total_tokens", 0) or 0)
        if not answer:
            answer = _fallback_answer(docs)
            used_llm = False
        else:
            used_llm = True
    except Exception as exc:
        print(f"[Assistant] Error OpenAI: {exc}. Usando respuesta del corpus.")
        answer = _fallback_answer(docs)
        used_llm = False

    await save_rag_log(
        query_text=question,
        source="assistant",
        docs=docs,
        context_sent=user_msg[:12000],
        response_text=answer[:8000],
        embed_ms=metrics.get("embed_ms"),
        search_ms=metrics.get("search_ms"),
        llm_ms=llm_ms,
        tokens_total=tokens_total or None,
    )

    return {
        "answer": answer[:1500],
        "sources": sources,
        "used_llm": used_llm,
        "rag_available": True,
        "level": level,
    }
