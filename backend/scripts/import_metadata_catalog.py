"""
Importa el catálogo BCRP (CSV) a Supabase / PostgreSQL.

Uso:
  cd backend
  python -m scripts.import_metadata_catalog
  python -m scripts.import_metadata_catalog --replace
  python -m scripts.import_metadata_catalog --csv data/BCRPData-metadata.csv
"""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Importar metadatos BCRP a PostgreSQL (series_metadata)")
    parser.add_argument("--csv", type=str, default="", help="Ruta al CSV (default: backend/data/BCRPData-metadata.csv)")
    parser.add_argument("--replace", action="store_true", help="Vaciar la tabla antes de importar")
    args = parser.parse_args()

    from app.core.db import init_db, is_db_available
    from app.catalog.catalog_store import import_csv_to_db, load_catalog_from_db, set_catalog_instance

    await init_db()
    if not is_db_available():
        raise SystemExit("PostgreSQL no disponible. Configure DATABASE_URL en backend/.env")

    csv_path = Path(args.csv) if args.csv else None
    stats = await import_csv_to_db(csv_path, replace=args.replace)
    catalog = await load_catalog_from_db()
    set_catalog_instance(catalog)

    print(f"[OK] Importadas {stats['imported']} series desde {stats['source_file']}")
    print(f"     Tabla: series_metadata · Categorías: {stats['categories']}")
    print(f"     Catálogo en memoria: {catalog.size} series ({catalog.source_label})")


if __name__ == "__main__":
    asyncio.run(main())
