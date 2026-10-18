"""Importación y carga del catálogo BCRP desde Supabase (PostgreSQL)."""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.catalog.metadata_catalog import (
    DEFAULT_CSV,
    MetadataCatalog,
    SeriesMeta,
    normalize_geography,
    parse_csv_file,
    refine_unit_and_kind,
    set_catalog,
)
from app.core.db import get_session, is_db_available
from app.core.runtime_log import debug, warn

_CATALOG: MetadataCatalog | None = None
_BATCH = 400
_LOAD_PAGE = 2000
_LOAD_RETRIES = 3


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_catalog_instance() -> MetadataCatalog | None:
    return _CATALOG


def set_catalog_instance(catalog: MetadataCatalog) -> None:
    global _CATALOG
    _CATALOG = catalog
    set_catalog(catalog)
    # El índice BM25 se construye desde el catálogo en memoria: se descarta para que la
    # próxima consulta lo rehaga con las series nuevas (el ranker se indexa por
    # instancia de catálogo y se renueva solo).
    try:
        from app.analysis.rag import reset_series_bm25_index

        reset_series_bm25_index()
    except Exception:
        pass


async def count_metadata_rows() -> int:
    if not is_db_available():
        return 0
    from app.core.models import SeriesMetadata

    async with get_session() as session:
        return int(await session.scalar(select(func.count()).select_from(SeriesMetadata)) or 0)


def _meta_to_row(meta: SeriesMeta) -> dict[str, Any]:
    return {
        "series_code": meta.code,
        "name": meta.name,
        "name_short": meta.name_short,
        "category": meta.category,
        "category_label": meta.category_label,
        "group": meta.group,
        "unit": meta.unit,
        "frequency": meta.frequency,
        "value_kind": meta.value_kind,
        "date_start": meta.date_start,
        "date_end": meta.date_end,
        "source": meta.source,
        "geography": meta.geography,
        "description": meta.description,
        "catalog_updated": meta.updated,
        "updated_at": _utcnow(),
    }


def _row_to_meta(row) -> SeriesMeta:
    unit, value_kind = refine_unit_and_kind(row.name, row.group, row.unit, row.value_kind)
    return SeriesMeta(
        code=row.series_code,
        name=row.name,
        name_short=row.name_short,
        category=row.category,
        category_label=row.category_label,
        group=row.group,
        unit=unit,
        frequency=row.frequency,
        value_kind=value_kind,
        date_start=row.date_start,
        date_end=row.date_end,
        source=row.source,
        geography=normalize_geography(getattr(row, "geography", "") or "", row.series_code),
        description=getattr(row, "description", "") or "",
        updated=getattr(row, "catalog_updated", "") or "",
    )


async def count_rows_with_catalog_details() -> int:
    """Filas con geografía o descripción: 0 indica una tabla importada antes de esas columnas."""
    if not is_db_available():
        return 0
    from app.core.models import SeriesMetadata

    async with get_session() as session:
        stmt = select(func.count()).select_from(SeriesMetadata).where(
            (SeriesMetadata.geography != "") | (SeriesMetadata.description != "")
        )
        return int(await session.scalar(stmt) or 0)


async def import_csv_to_db(
    csv_path: Path | None = None, *, replace: bool = False, reindex: bool = True
) -> dict[str, Any]:
    """Importa el CSV BCRP a la tabla series_metadata en PostgreSQL (upsert por código)."""
    if not is_db_available():
        raise RuntimeError("PostgreSQL no disponible. Configure DATABASE_URL.")

    path = Path(csv_path or os.environ.get("BCRP_METADATA_CSV", DEFAULT_CSV))
    records, categories, columns, _header = parse_csv_file(path)
    if not records:
        raise ValueError(f"El CSV no contiene series válidas: {path}")

    from app.core.models import SeriesMetadata

    rows = [_meta_to_row(meta) for meta in records.values()]

    async with get_session() as session:
        if replace:
            await session.execute(text("TRUNCATE TABLE series_metadata"))

        for i in range(0, len(rows), _BATCH):
            batch = rows[i : i + _BATCH]
            stmt = pg_insert(SeriesMetadata).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=[SeriesMetadata.series_code],
                set_={
                    "name": stmt.excluded.name,
                    "name_short": stmt.excluded.name_short,
                    "category": stmt.excluded.category,
                    "category_label": stmt.excluded.category_label,
                    "group": stmt.excluded.group,
                    "unit": stmt.excluded.unit,
                    "frequency": stmt.excluded.frequency,
                    "value_kind": stmt.excluded.value_kind,
                    "date_start": stmt.excluded.date_start,
                    "date_end": stmt.excluded.date_end,
                    "source": stmt.excluded.source,
                    "geography": stmt.excluded.geography,
                    "description": stmt.excluded.description,
                    "catalog_updated": stmt.excluded.catalog_updated,
                    "updated_at": stmt.excluded.updated_at,
                },
            )
            await session.execute(stmt)

    result: dict[str, Any] = {
        "ok": True,
        "imported": len(rows),
        "source_file": path.name,
        "categories": len(categories),
        "columns_detected": list(columns.keys()),
    }

    catalog = await load_catalog_from_db()
    set_catalog_instance(catalog)

    rag_stats = await _reindex_rag_after_import(replace=replace) if reindex else None
    if rag_stats is not None:
        result["rag_reindex"] = rag_stats

    return result


async def _reindex_rag_after_import(*, replace: bool) -> dict[str, Any] | None:
    """Reindexa el corpus RAG tras importar metadatos (series nuevas o actualizadas)."""
    auto = os.getenv("BCRP_RAG_AUTO_REINDEX", "1").lower() not in ("0", "false", "no")
    if not auto:
        return None
    try:
        from app.analysis.rag import is_rag_available, reindex_all
    except Exception:
        return None
    if not is_rag_available():
        warn("RAG no disponible; omitiendo reindex tras import de catálogo.")
        return None
    debug("Reindexando RAG tras import de series_metadata…")
    stats = await reindex_all(include_series=True, force=replace)
    return stats


async def _fetch_metadata_page(after: str, limit: int) -> list:
    """Una página de series_metadata ordenada por código (paginación por clave)."""
    from app.core.models import SeriesMetadata

    stmt = (
        select(SeriesMetadata)
        .where(SeriesMetadata.series_code > after)
        .order_by(SeriesMetadata.series_code)
        .limit(limit)
    )
    last_exc: Exception | None = None
    for intento in range(_LOAD_RETRIES):
        try:
            async with get_session() as session:
                result = await session.execute(stmt)
                return list(result.scalars().all())
        except Exception as exc:  # conexión del pooler cortada a mitad de lectura
            last_exc = exc
            warn(f"Lectura de series_metadata interrumpida (intento {intento + 1}/{_LOAD_RETRIES}): {type(exc).__name__}")
            await asyncio.sleep(1.5 * (intento + 1))
    assert last_exc is not None
    raise last_exc


async def load_catalog_from_db() -> MetadataCatalog:
    # Por páginas: una sola consulta de ~17 000 filas (con descripciones) hace que el
    # pooler de Supabase corte la conexión; cada página se reintenta por separado.
    db_rows: list = []
    after = ""
    while True:
        page = await _fetch_metadata_page(after, _LOAD_PAGE)
        db_rows.extend(page)
        if len(page) < _LOAD_PAGE:
            break
        after = page[-1].series_code

    records = {row.series_code: _row_to_meta(row) for row in db_rows}
    categories: dict[str, str] = {}
    for meta in records.values():
        categories[meta.category] = meta.category_label

    return MetadataCatalog.from_records(
        records,
        categories=categories,
        columns={},
        source="supabase:series_metadata",
    )


async def bootstrap_metadata_catalog() -> MetadataCatalog:
    """
    Carga el catálogo al arrancar:
    1. Si hay filas en series_metadata → Supabase
    2. Si la tabla está vacía y existe CSV → importa y carga desde Supabase
       (si tiene filas sin geografía/descripción, las completa desde el CSV)
    3. Si no hay BD → CSV local (solo desarrollo)
    """
    csv_path = Path(os.environ.get("BCRP_METADATA_CSV", DEFAULT_CSV))
    auto_import = os.getenv("BCRP_METADATA_AUTO_IMPORT", "1").lower() not in ("0", "false", "no")

    if is_db_available():
        count = await count_metadata_rows()
        if count == 0 and auto_import and csv_path.is_file():
            debug(f"Catálogo vacío en Supabase; importando {csv_path.name}…")
            stats = await import_csv_to_db(csv_path)
            debug(f"Importadas {stats['imported']} series a series_metadata")
            count = stats["imported"]
        elif count > 0 and auto_import and csv_path.is_file() and await count_rows_with_catalog_details() == 0:
            # Tabla importada antes de las columnas geografía/descripción/fecha: la migración
            # las crea vacías y el ranker las necesita. Upsert idempotente desde el CSV; sin
            # reindexar el RAG (los textos de las series no cambian y requeriría OpenAI).
            debug(f"series_metadata sin geografía ni descripción; completando desde {csv_path.name}…")
            stats = await import_csv_to_db(csv_path, reindex=False)
            debug(f"Actualizadas {stats['imported']} series en series_metadata")

        if count > 0:
            try:
                catalog = await load_catalog_from_db()
            except Exception as exc:
                # La API no debe caerse por un corte de red: el CSV local tiene el mismo catálogo.
                if not csv_path.is_file():
                    raise
                warn(f"No se pudo leer series_metadata ({type(exc).__name__}); se usa el CSV local.")
            else:
                set_catalog_instance(catalog)
                debug(f"Catálogo cargado desde Supabase: {catalog.size} series")
                return catalog

        if count == 0:
            warn(
                "PostgreSQL disponible pero series_metadata está vacía y no hay CSV local. "
                f"Ejecute: python -m scripts.import_metadata_catalog"
            )

    if csv_path.is_file():
        catalog = MetadataCatalog.from_csv(csv_path)
        set_catalog_instance(catalog)
        warn(f"Catálogo cargado desde CSV local ({catalog.size} series). Importe a Supabase cuando pueda.")
        return catalog

    raise FileNotFoundError(
        "No hay catálogo en Supabase ni CSV local. "
        "Coloque BCRPData-metadata.csv en backend/data/ y ejecute "
        "python -m scripts.import_metadata_catalog"
    )
