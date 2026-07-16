"""Reindexa el corpus RAG (glosario, metodología y series BCRP).

Uso (desde backend/, con el venv activo):

    python -m scripts.reindex_rag

Opciones:
    python -m scripts.reindex_rag --force
    python -m scripts.reindex_rag --no-series
"""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Reindexar documentos RAG en PostgreSQL")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-embeber todos los documentos aunque no hayan cambiado",
    )
    parser.add_argument(
        "--no-series",
        action="store_true",
        help="Omitir series del catálogo (solo glosario/metodología)",
    )
    args = parser.parse_args()

    from app.core.db import init_db, is_db_available
    from app.analysis.rag import is_rag_available, reindex_all, rag_stats
    from app.nlq.llm_orchestrator import is_openai_available

    await init_db()

    from app.catalog.catalog_store import bootstrap_metadata_catalog
    cat = await bootstrap_metadata_catalog()
    print(f"[RAG] Catálogo: {cat.size} series ({cat.source_label})")

    if not is_db_available():
        print("[RAG] Error: PostgreSQL no disponible. Revise DATABASE_URL en backend/.env")
        return
    if not is_openai_available():
        print("[RAG] Error: OPENAI_API_KEY no configurada. Se necesita para embeddings.")
        return
    if not is_rag_available():
        print("[RAG] Error: RAG no disponible (BD u OpenAI).")
        return

    before = await rag_stats()
    print(f"[RAG] Documentos actuales: {before.get('counts', {})}")

    result = await reindex_all(
        include_series=not args.no_series,
        force=args.force,
    )
    if not result.get("ok"):
        print(f"[RAG] Falló: {result.get('reason', result)}")
        return

    after = await rag_stats()
    print(f"[RAG] Indexado OK: {result}")
    print(f"[RAG] Documentos finales: {after.get('counts', {})} (total={after.get('total', 0)})")


if __name__ == "__main__":
    asyncio.run(main())
