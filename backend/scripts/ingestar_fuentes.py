"""Ingesta de documentos oficiales (BCRP, INEI) para el informe del analista.

Misma tarea que corre la API en segundo plano (``DOC_INGEST_INTERVAL_HOURS``) y que lanza
``POST /admin/fuentes/actualizar``: descubre las publicaciones en las páginas índice de
``data/fuentes_documentos.json``, descarga solo las nuevas o cambiadas (URL + sha256),
las fragmenta, embebe (con tope de costo) e indexa en ``rag_documents``. Idempotente: una
segunda ejecución sin publicaciones nuevas no descarga ni embebe nada.

Uso (desde backend/, con el venv activo):

    python -m scripts.ingestar_fuentes
    python -m scripts.ingestar_fuentes --max-usd 0.05 --solo inei_precios
    python -m scripts.ingestar_fuentes --estado

``--env-file`` permite usar el ``backend/.env`` de otra copia del repositorio (p. ej. desde
un worktree): se carga sin leerlo ni mostrarlo.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from dotenv import load_dotenv


async def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestar documentos oficiales (BCRP, INEI)")
    parser.add_argument("--max-usd", type=float, default=None,
                        help="Tope de costo de embeddings de esta ejecución (por defecto DOC_INGEST_MAX_USD)")
    parser.add_argument("--solo", nargs="*", default=None, help="Ids de fuentes a procesar")
    parser.add_argument("--estado", action="store_true", help="Solo mostrar el estado y salir")
    parser.add_argument("--reprocesar", action="store_true",
                        help="Volver a procesar también lo ya indexado (cambio de reglas)")
    parser.add_argument("--env-file", default=None, help="Ruta a un backend/.env alternativo")
    args = parser.parse_args()

    env = Path(args.env_file) if args.env_file else Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(env, override=False)

    from app.fuentes import ingesta

    if args.estado:
        print(json.dumps(ingesta.estado_publico(), ensure_ascii=False, indent=1))
        return

    from app.core.db import init_db

    await init_db()
    try:
        result = await ingesta.ejecutar_ingesta(
            motivo="cli", max_usd=args.max_usd, solo=args.solo, forzar=args.reprocesar
        )
    except ingesta.IngestaEnCurso:
        print("[Fuentes] Ya hay una ingesta en curso (API u otro proceso). Nada que hacer.")
        return
    print(json.dumps({k: v for k, v in result.items() if k != "nuevos"}, ensure_ascii=False, indent=1))
    print(f"[Fuentes] Documentos nuevos o actualizados: {len(result['nuevos'])}")
    for n in result["nuevos"]:
        print(f"  - {n['fuente_id']} · {n['periodo']} · {n['fragmentos']} fragmentos · {n['titulo']}")


if __name__ == "__main__":
    asyncio.run(main())
