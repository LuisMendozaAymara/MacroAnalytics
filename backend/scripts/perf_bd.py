"""Diagnóstico del pool de conexiones contra la BD configurada (Supabase vía pooler).

Uso (desde la raíz del repositorio; carga backend/.env o ``EVAL_BACKEND_ENV`` sin mostrarlo):

    env\\Scripts\\python.exe backend/scripts/perf_bd.py

Mide: primera conexión, consultas secuenciales reutilizando el pool, consultas concurrentes
(búsqueda pgvector real sobre ``rag_documents``), varias transacciones seguidas con la misma
conexión (compatibilidad con pgBouncer en modo transaction: sentencias preparadas con nombre
único y sin caché) y el cambio de bucle de eventos (dos ``asyncio.run`` seguidos).
"""
from __future__ import annotations

import asyncio
import os
import statistics
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "evaluation"))


def main() -> None:
    import common

    common.load_backend_env()
    common.add_backend_to_path()
    os.chdir(common.BACKEND_DIR)

    import app.core.db as dbmod
    from sqlalchemy import text

    print(f"[BD] pool: {type(dbmod.engine.pool).__name__}")

    async def una(sql: str = "SELECT 1") -> float:
        t = time.perf_counter()
        async with dbmod.get_session() as s:
            await s.execute(text(sql))
        return (time.perf_counter() - t) * 1000

    async def busqueda_vectorial() -> float:
        from app.analysis.rag import EMBED_DIM, retrieve_by_vector

        t = time.perf_counter()
        await retrieve_by_vector([0.01] * EMBED_DIM, k=10, doc_types=["series"], max_distance=2.0)
        return (time.perf_counter() - t) * 1000

    async def ronda(etiqueta: str) -> None:
        primera = await una()
        seq = [await una() for _ in range(5)]
        # Misma sentencia en transacciones distintas (falla si se reutilizara una
        # sentencia preparada que pgBouncer ya asignó a otra conexión de servidor).
        repetida = [await una("SELECT count(*) FROM series_metadata WHERE frequency = 'Mensual'")
                    for _ in range(3)]
        t = time.perf_counter()
        conc = await asyncio.gather(*(busqueda_vectorial() for _ in range(4)))
        pared = (time.perf_counter() - t) * 1000
        print(f"[BD] {etiqueta}: primera {primera:.0f} ms · secuenciales p50 {statistics.median(seq):.0f} ms · "
              f"repetida p50 {statistics.median(repetida):.0f} ms · 4 pgvector concurrentes "
              f"{[round(x) for x in conc]} ms (pared {pared:.0f} ms) · pool {dbmod.engine.pool.status()}")

    asyncio.run(ronda("bucle 1"))
    # Segundo bucle: las conexiones del primero deben descartarse, no reutilizarse.
    asyncio.run(ronda("bucle 2"))

    async def cerrar() -> None:
        await dbmod.engine.dispose()

    asyncio.run(cerrar())


if __name__ == "__main__":
    main()
