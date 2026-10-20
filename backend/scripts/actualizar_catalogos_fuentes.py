"""Actualiza los catálogos de las fuentes externas (Banco Mundial, FMI, MEF, INEI).

Ejecuta EXACTAMENTE el mismo trabajo que el programador del backend
(``app.sources.refresh.run_refresh``): descubrimiento por las APIs, diferencias
incrementales, índice BM25 y denso (solo fichas nuevas o cambiadas, con tope de costo),
estado en ``data/cache/catalogos/estado.json`` y registro de eventos. Comparte el candado
de archivo con la API: si hay una corrida en curso, esta se omite.

Uso (desde backend/, con el venv activo):

    python -m scripts.actualizar_catalogos_fuentes
    python -m scripts.actualizar_catalogos_fuentes --proveedores WB IMF
    python -m scripts.actualizar_catalogos_fuentes --semilla      # reescribe data/catalogos/
    python -m scripts.actualizar_catalogos_fuentes --sin-denso    # sin embeddings
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parent.parent
load_dotenv(os.getenv("MACRO_ENV_FILE") or (BACKEND / ".env"))
sys.path.insert(0, str(BACKEND))


async def main() -> int:
    parser = argparse.ArgumentParser(description="Actualizar catálogos de fuentes externas")
    parser.add_argument("--proveedores", nargs="*", choices=["WB", "IMF", "MEF", "INEI"],
                        help="Solo estos proveedores (por defecto, todos los habilitados)")
    parser.add_argument("--semilla", action="store_true",
                        help="Escribir en data/catalogos/ (semilla versionada) en vez de la caché")
    parser.add_argument("--sin-denso", action="store_true", help="No actualizar el índice denso")
    args = parser.parse_args()

    if not args.sin_denso:
        try:
            from app.core.db import init_db

            await init_db()
        except Exception as exc:
            print(f"BD no disponible ({type(exc).__name__}); se sigue sin índice denso.")
    from app.sources.base import aclose_client
    from app.sources.refresh import run_refresh

    try:
        summary = await run_refresh(args.proveedores, trigger="script", seed=args.semilla,
                                    dense=not args.sin_denso)
    finally:
        await aclose_client()
    brief = {k: v for k, v in summary.items() if k != "proveedores"}
    brief["proveedores"] = {
        k: {kk: vv for kk, vv in v.items() if kk not in ("stats",)} for k, v in summary.get("proveedores", {}).items()
    }
    print(json.dumps(brief, ensure_ascii=False, indent=1))
    return 0 if summary.get("ok") or summary.get("omitida") else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
