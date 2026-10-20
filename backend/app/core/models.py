
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ARRAY, Boolean, Float, Integer, String, Text, TIMESTAMP, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from pgvector.sqlalchemy import Vector

from app.core.db import Base

EMBED_DIM = 1024


class User(Base):
    """Cuenta de acceso a funciones completas."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )


class UserQuery(Base):
    """Registro de cada consulta realizada por un usuario."""

    __tablename__ = "user_queries"

    query_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    series_codes: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    series_names: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    date_from: Mapped[str | None] = mapped_column(String(7), nullable=True)
    date_to: Mapped[str | None] = mapped_column(String(7), nullable=True)
    analysis_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    chart_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rag_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    web_context_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    chart_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )
    execution_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class RagQueryLog(Base):
    """Traza detallada de recuperación RAG + contexto enviado al LLM."""

    __tablename__ = "rag_query_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    docs_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_sent: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    embed_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    search_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False, index=True
    )


class WebSearchLog(Base):
    """Traza de búsquedas web complementarias (DuckDuckGo/Wikipedia)."""

    __tablename__ = "web_search_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    search_query: Mapped[str] = mapped_column(Text, nullable=False)
    snippet_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    snippets_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False, index=True
    )


class SystemEvent(Base):
    """Registro de eventos del sistema (consultas, errores, admin)."""

    __tablename__ = "system_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False, index=True
    )


class EntityPeriodCache(Base):
    """Periodos de entidades o eventos («gobierno de X», «la pandemia») resueltos por el
    LLM con búsqueda web. Es una caché con caducidad, no una tabla de referencia: el
    programa no guarda gobiernos ni eventos (ver ``app.nlq.temporal``)."""

    __tablename__ = "entity_period_cache"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )


class SeriesPopularity(Base):
    """Contador de popularidad de cada serie (por cuántas consultas fue solicitada)."""

    __tablename__ = "series_popularity"

    series_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    series_name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(Text, nullable=True)
    query_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_queried_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)


class SeriesMetadata(Base):
    """Catálogo BCRP importado desde el CSV de metadatos (Supabase / PostgreSQL)."""

    __tablename__ = "series_metadata"

    series_code: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_short: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    category_label: Mapped[str] = mapped_column(Text, nullable=False)
    group: Mapped[str] = mapped_column(Text, nullable=False, default="")
    unit: Mapped[str] = mapped_column(Text, nullable=False, default="—")
    frequency: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    value_kind: Mapped[str] = mapped_column(String(24), nullable=False, default="level")
    date_start: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    date_end: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    source: Mapped[str] = mapped_column(Text, nullable=False, default="BCRP")
    geography: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    catalog_updated: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )


class PerceptionRating(Base):
    """Valoración de percepción ciudadana sobre un indicador (1 a 5 estrellas)."""

    __tablename__ = "perception_ratings"
    __table_args__ = (
        UniqueConstraint("series_code", "voter_id", name="uq_perception_series_voter"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    series_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    voter_id: Mapped[str] = mapped_column(String(80), nullable=False)
    stars: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    sentiment_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    sentiment_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    sentiment_theme: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sentiment_analyzed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )


class RagDocument(Base):
    """Documento del corpus RAG con su embedding para búsqueda semántica (pgvector)."""

    __tablename__ = "rag_documents"
    __table_args__ = (
        UniqueConstraint("doc_type", "ref_id", name="uq_rag_type_ref"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)  # glossary | methodology | series
    ref_id: Mapped[str] = mapped_column(String(120), nullable=False)  # slug del término / código de serie
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBED_DIM), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )


class RagFuente(Base):
    """Fragmento de un documento oficial (BCRP, INEI) para el informe del analista.

    Tabla APARTE de ``rag_documents`` a propósito: el índice HNSW de ``rag_documents`` es
    aproximado y filtra por ``doc_type`` DESPUÉS de recorrer el grafo; con ~2 300
    fragmentos de informes en él, algunas búsquedas de series («inflación de alimentos»,
    «producción minera de cobre») recibían solo fragmentos y devolvían 0 series (medido).
    Aquí la búsqueda es exacta (sin índice vectorial: son pocos miles de filas).
    """

    __tablename__ = "rag_fuentes"
    __table_args__ = (UniqueConstraint("ref_id", name="uq_rag_fuentes_ref"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # reporte_inflacion | programa_monetario | glosario | inei_tecnico
    doc_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    ref_id: Mapped[str] = mapped_column(String(120), nullable=False)  # «<doc_id>#<n.º de fragmento>»
    doc_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    doc_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)  # serie documental
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBED_DIM), nullable=False)
    source: Mapped[str | None] = mapped_column(String(40), nullable=True)  # BCRP | INEI
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    published: Mapped[str | None] = mapped_column(String(10), nullable=True)  # YYYY-MM-DD
    period_start: Mapped[str | None] = mapped_column(String(7), nullable=True)  # YYYY-MM analizado
    period_end: Mapped[str | None] = mapped_column(String(7), nullable=True)
    pages: Mapped[str | None] = mapped_column(String(24), nullable=True)  # «4» o «4-5»
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), nullable=False
    )
