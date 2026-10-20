"""Corrida de MICRODATOS del INEI (catálogo, descargas, recetas, validación, series).

Es el MISMO trabajo que hace la actualización programada de catálogos de fuentes dentro
del proveedor INEI (``app.sources.inei_micro.proceso.run``); comparte su candado.

Uso (desde backend/, con el venv activo):

    python -m scripts.inei_microdatos                    # corrida normal (incremental)
    python -m scripts.inei_microdatos --semilla          # además copia catálogo y series a data/catalogos/
    python -m scripts.inei_microdatos --solo-calculo     # recalcula con lo descargado, sin red
    python -m scripts.inei_microdatos --max-peticiones 3000

Después, ``python -m scripts.actualizar_catalogos_fuentes --proveedores INEI`` publica los
indicadores en el catálogo y en el índice denso (no repite la corrida si es reciente).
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
    parser = argparse.ArgumentParser(description="Corrida de MICRODATOS del INEI")
    parser.add_argument("--semilla", action="store_true", help="Escribir también en data/catalogos/ (versionado)")
    parser.add_argument("--solo-calculo", action="store_true", help="Sin red: recalcular con los ZIP descargados")
    parser.add_argument("--max-peticiones", type=int, default=None, help="Tope de peticiones al selector")
    args = parser.parse_args()

    from app.sources.inei_micro import proceso

    summary = await proceso.run(trigger="script", seed=args.semilla, compute_only=args.solo_calculo,
                                max_requests=args.max_peticiones)
    brief = {k: v for k, v in summary.items() if k not in ("validacion_resumen",)}
    print(json.dumps(brief, ensure_ascii=False, indent=1)[:6000])
    for row in summary.get("validacion_resumen") or []:
        print(f"{row['receta']:10} {row['indicador']:22} {row['fecha']}  calc={row['calculado']!s:>10.10}  "
              f"ref={row['referencia']!s:>8.8}  dif={row['diferencia']!s:>8.8}  {row['estado']}  {row['motivo'][:90]}")
    return 0 if summary.get("ok") or summary.get("omitida") else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
