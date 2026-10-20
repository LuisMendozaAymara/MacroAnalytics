
from __future__ import annotations

import asyncio
import os
import ssl
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Awaitable, Callable, TypeVar
from urllib.parse import SplitResult, parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from sqlalchemy import event, exc, text

from app.core.runtime_log import debug, warn

_LOCAL_DATABASE_URL = "postgresql+asyncpg://macroanalytics:macroanalytics@localhost:5432/macroanalytics"

# `or` y no default de getenv: env_file de Docker exporta DATABASE_URL="" si está vacío.
_RAW_DATABASE_URL: str = os.getenv("DATABASE_URL") or _LOCAL_DATABASE_URL
if _RAW_DATABASE_URL == _LOCAL_DATABASE_URL:
    warn(
        "DATABASE_URL no está definido en backend/.env: se intentará Postgres en localhost. "
        "Para Supabase copia la cadena del Transaction pooler; para Docker local usa "
        "...@db:5432/macroanalytics con --profile local-db."
    )


def _normalize_db_url(raw: str) -> tuple[str, SplitResult]:
    """
    Normaliza la URL para el driver asyncpg y devuelve (url, split_parts).
    - Acepta esquemas postgres:// y postgresql:// (Supabase entrega estos).
    - Fuerza el driver +asyncpg.
    - Elimina parámetros que asyncpg no entiende (sslmode, channel_binding).
    """
    raw = raw.strip()
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    if raw.startswith("postgresql://"):
        raw = "postgresql+asyncpg://" + raw[len("postgresql://"):]

    parts = urlsplit(raw)
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in ("sslmode", "channel_binding")
    ]
    normalized = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
    )
    return normalized, parts


def _build_connect_args(parts: SplitResult, pooler: bool) -> dict:
    """SSL y compatibilidad con el pooler (pgBouncer) de Supabase para asyncpg."""
    host = parts.hostname or ""
    # "db" es el servicio Postgres del perfil Docker local-db (sin SSL).
    is_local = host in ("localhost", "127.0.0.1", "::1", "", "db")

    connect_args: dict = {}

    is_supabase = "supabase" in host

    # SSL: requerido por Supabase / hosts remotos. DB_SSL = auto | require | disable
    db_ssl = os.getenv("DB_SSL", "auto").lower()
    want_ssl = db_ssl == "require" or (db_ssl == "auto" and not is_local)
    if want_ssl:
        root_cert = os.getenv("DB_SSL_ROOT_CERT", "").strip()
        insecure = os.getenv("DB_SSL_INSECURE", "false").lower() == "true"

        if root_cert:
            # Verificación total contra el certificado CA descargado de Supabase
            # (Dashboard → Database → SSL configuration → Download certificate).
            ctx = ssl.create_default_context(cafile=root_cert)
        elif insecure or is_supabase:
            # El pooler de Supabase presenta un certificado AUTO-FIRMADO por su
            # propia CA (no pública): ni certifi ni el almacén del SO lo validan.
            # Ciframos el tráfico pero sin exigir verificación de la cadena, que es
            # el comportamiento estándar (equivalente a sslmode=require de libpq).
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            if is_supabase and not insecure:
                debug(
                    "Supabase detectado: TLS activo sin verificación de CA "
                    "(equivale a sslmode=require). Para verificación total define "
                    "DB_SSL_ROOT_CERT con el certificado del proyecto."
                )
        else:
            # Host remoto genérico: intentar el almacén nativo del SO y luego certifi.
            try:
                import truststore
                ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            except Exception:
                try:
                    import certifi
                    ctx = ssl.create_default_context(cafile=certifi.where())
                except Exception:
                    ctx = ssl.create_default_context()

        connect_args["ssl"] = ctx

    # Pooler en modo transaction (pgBouncer): desactivar caché de prepared statements
    # y usar nombres únicos (asyncpg + Supabase pooler 6543).
    if pooler:
        connect_args["statement_cache_size"] = 0
        # Caché de sentencias preparadas del adaptador de SQLAlchemy (distinta de la de
        # asyncpg): con un pool local la conexión vive entre transacciones y pgBouncer
        # puede asignar otra conexión de servidor, donde la sentencia ya no existe.
        connect_args["prepared_statement_cache_size"] = 0
        connect_args["prepared_statement_name_func"] = (
            lambda: f"__asyncpg_{uuid4().hex}__"
        )

    return connect_args


def _uses_transaction_pooler(parts: SplitResult) -> bool:
    host = parts.hostname or ""
    return (
        parts.port == 6543
        or "pooler.supabase" in host
        or os.getenv("DB_DISABLE_STATEMENT_CACHE", "false").lower() == "true"
    )


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


# Modo de verificación de conexiones al sacarlas del pool (DB_POOL_PRE_PING):
#   idle   (defecto) → solo se verifican las que estuvieron inactivas más de
#                      DB_POOL_PING_IDLE_S segundos (las recién usadas no pagan el ping);
#   always → pool_pre_ping de SQLAlchemy en cada préstamo (BEGIN + «;» + ROLLBACK:
#            varias idas y vueltas por consulta a través del pooler remoto);
#   off    → sin verificación (solo pool_recycle y el reintento de run_with_retry).
_PRE_PING_MODE = os.getenv("DB_POOL_PRE_PING", "idle").strip().lower()
_PING_IDLE_S = float(os.getenv("DB_POOL_PING_IDLE_S", "30"))


def _engine_kwargs(parts: SplitResult) -> dict:
    """
    Configuración completa del engine según el destino, decidida en un solo lugar
    para que connect_args y pool no puedan quedar desalineados.

    Con el pooler de Supabase (pgBouncer, modo transaction) antes se usaba NullPool:
    cada acceso abría una conexión TLS nueva (~1–3 s a través del pooler remoto) y una
    consulta con LLM abría ~8. Ahora se mantiene un pool local pequeño de conexiones
    al pooler: es compatible con el modo transaction porque toda sentencia se prepara y
    ejecuta dentro de la misma transacción (nombres únicos, sin caché de sentencias en
    asyncpg ni en el adaptador de SQLAlchemy). ``DB_POOL=null`` restablece NullPool.
    """
    pooler = _uses_transaction_pooler(parts)
    kwargs: dict = {"echo": False, "connect_args": _build_connect_args(parts, pooler)}
    if os.getenv("DB_POOL", "").strip().lower() == "null":
        kwargs["poolclass"] = NullPool
    else:
        kwargs.update(
            pool_size=_env_int("DB_POOL_SIZE", 5),
            max_overflow=_env_int("DB_MAX_OVERFLOW", 5),
            pool_timeout=_env_int("DB_POOL_TIMEOUT_S", 15),
            # Edad máxima de una conexión: reabrirla cuesta ~1–4 s con el pooler remoto, así
            # que se recicla con poca frecuencia; las inactivas se validan con un ping.
            pool_recycle=_env_int("DB_POOL_RECYCLE_S", 1800),
            # LIFO: se reutiliza la conexión más reciente (caliente); las demás envejecen
            # y se reciclan, así el pool no retiene conexiones de más.
            pool_use_lifo=True,
            pool_pre_ping=_PRE_PING_MODE == "always",
        )

    debug(
        f"Destino BD: {parts.hostname or 'local'} | "
        f"SSL: {'sí' if 'ssl' in kwargs['connect_args'] else 'no'} | "
        f"pooler: {'sí' if pooler else 'no'} | "
        f"pool: {'NullPool' if 'poolclass' in kwargs else 'QueuePool'}"
    )
    return kwargs


DATABASE_URL, _url_parts = _normalize_db_url(_RAW_DATABASE_URL)
engine = create_async_engine(DATABASE_URL, **_engine_kwargs(_url_parts))


def _running_loop_id() -> int | None:
    try:
        return id(asyncio.get_running_loop())
    except RuntimeError:
        return None


@event.listens_for(engine.sync_engine, "connect")
def _on_connect(dbapi_connection, connection_record) -> None:
    connection_record.info["loop_id"] = _running_loop_id()


@event.listens_for(engine.sync_engine, "checkin")
def _on_checkin(dbapi_connection, connection_record) -> None:
    connection_record.info["checkin_at"] = time.monotonic()


@event.listens_for(engine.sync_engine, "checkout")
def _on_checkout(dbapi_connection, connection_record, connection_proxy) -> None:
    """Descarta conexiones que no sirven antes de entregarlas.

    - Conexión creada en OTRO bucle de eventos (p. ej. scripts que llaman varias veces a
      ``asyncio.run``): asyncpg no puede usarla en el bucle actual.
    - Conexión inactiva más de ``DB_POOL_PING_IDLE_S`` (modo ``idle``): un ping la valida;
      si el pooler la cerró, se reemplaza.
    ``DisconnectionError`` hace que el pool la invalide y pruebe con otra (hasta 3 veces).
    """
    loop_id = _running_loop_id()
    if connection_record.info.get("loop_id") not in (None, loop_id):
        raise exc.DisconnectionError("Conexión creada en otro bucle de eventos.")
    if _PRE_PING_MODE != "idle":
        return
    last = connection_record.info.get("checkin_at")
    if last is not None and time.monotonic() - last > _PING_IDLE_S:
        try:
            _light_ping(dbapi_connection)
        except Exception as error:
            raise exc.DisconnectionError(f"Ping fallido ({type(error).__name__}).") from error


def _light_ping(dbapi_connection) -> None:
    """Ping de una sola ida y vuelta (protocolo simple, sin sentencia preparada ni
    transacción explícita). El ping de SQLAlchemy hace BEGIN + «;» + ROLLBACK."""
    raw = getattr(dbapi_connection, "driver_connection", None)
    await_ = getattr(dbapi_connection, "await_", None)
    if raw is None or await_ is None or not hasattr(raw, "execute"):
        dbapi_connection.ping()
        return
    await_(raw.execute(";"))


_DISCONNECT_HINTS = (
    "connection is closed",
    "connection was closed",
    "connection reset",
    "terminating connection",
    "server closed the connection",
    "connection has been released",
    "underlying connection is closed",
    "otro bucle de eventos",
)


def is_disconnect_error(error: BaseException) -> bool:
    """True si el error indica una conexión caída (reintentable con otra conexión)."""
    if isinstance(error, (exc.DisconnectionError, ConnectionError)):
        return True
    if isinstance(error, exc.DBAPIError) and error.connection_invalidated:
        return True
    msg = str(error).lower()
    if "prepared statement" in msg and "does not exist" in msg:
        return True  # sentencia asignada por pgBouncer a otra conexión de servidor
    return any(h in msg for h in _DISCONNECT_HINTS)


async def warm_pool(n: int | None = None) -> int:
    """Abre ``n`` conexiones a la vez y las deja en el pool (arranque de la API): la
    primera consulta con búsquedas en paralelo no paga varias conexiones TLS nuevas."""
    n = _env_int("DB_POOL_WARM", 4) if n is None else n
    if n <= 0 or not _db_available or isinstance(engine.pool, NullPool):
        return 0

    async def _one() -> bool:
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    ok = await asyncio.gather(*(_one() for _ in range(n)))
    return sum(ok)


T = TypeVar("T")


async def run_with_retry(
    work: Callable[[AsyncSession], Awaitable[T]], *, attempts: int = 2
) -> T:
    """Ejecuta ``work(session)`` en una sesión y la repite (con otra conexión del pool)
    si la conexión se cayó a mitad de camino. Solo para unidades idempotentes (lecturas)."""
    for attempt in range(1, attempts + 1):
        try:
            async with get_session() as session:
                return await work(session)
        except Exception as error:
            if attempt >= attempts or not is_disconnect_error(error):
                raise
            warn(f"Conexión a la BD caída ({type(error).__name__}); reintento {attempt}/{attempts - 1}.")
    raise RuntimeError("run_with_retry: sin intentos")  # inalcanzable

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


_db_available: bool = False


def is_db_available() -> bool:
    return _db_available


async def init_db() -> None:
    """
    Crea tablas y verifica la conexión al arrancar FastAPI.
    Si postgres no está disponible, marca _db_available=False y continúa.
    """
    global _db_available
    try:
        # Importar aquí para evitar import circular con models.py
        from app.core.models import Base as ModelsBase  # noqa: F401

        async with engine.begin() as conn:
            await conn.run_sync(ModelsBase.metadata.create_all)
            await _migrate_user_queries(conn)
            await _migrate_perception_ratings(conn)
            await _migrate_series_metadata(conn)
            await _migrate_rag_fuentes(conn)
            await _migrate_rag_indexes(conn)

        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

        _db_available = True
        debug("PostgreSQL conectado. Tablas verificadas.")

        from app.security.auth import seed_admin_db
        await seed_admin_db()
        from app.admin.event_log import log_event
        await log_event(level="info", category="system", message="Plataforma iniciada — tablas verificadas")
    except Exception as exc:
        _db_available = False
        warn(f"Base de datos no disponible ({type(exc).__name__}). Algunas funciones quedarán limitadas.")
        from app.security.auth import seed_admin_memory
        seed_admin_memory()


async def _migrate_user_queries(conn) -> None:
    """Añade columnas analíticas a user_queries en instalaciones existentes."""
    alters = (
        "ALTER TABLE user_queries ADD COLUMN IF NOT EXISTS username VARCHAR(64)",
        "ALTER TABLE user_queries ADD COLUMN IF NOT EXISTS success BOOLEAN DEFAULT TRUE",
        "ALTER TABLE user_queries ADD COLUMN IF NOT EXISTS rag_used BOOLEAN DEFAULT FALSE",
        "ALTER TABLE user_queries ADD COLUMN IF NOT EXISTS chart_count INTEGER",
        "ALTER TABLE user_queries ADD COLUMN IF NOT EXISTS tokens_total INTEGER",
        "ALTER TABLE user_queries ADD COLUMN IF NOT EXISTS estimated_cost_usd DOUBLE PRECISION",
        "ALTER TABLE user_queries ADD COLUMN IF NOT EXISTS error_message TEXT",
        "ALTER TABLE user_queries ADD COLUMN IF NOT EXISTS web_context_used BOOLEAN DEFAULT FALSE",
        """
        CREATE TABLE IF NOT EXISTS web_search_logs (
            id SERIAL PRIMARY KEY,
            query_text TEXT NOT NULL,
            search_query TEXT NOT NULL,
            snippet_count INTEGER NOT NULL DEFAULT 0,
            snippets_json TEXT,
            duration_ms INTEGER,
            username VARCHAR(64),
            session_id VARCHAR(64),
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_web_search_logs_created_at ON web_search_logs (created_at)",
    )
    for stmt in alters:
        await conn.execute(text(stmt))


async def _migrate_perception_ratings(conn) -> None:
    """Columnas de análisis de sentimiento en valoraciones existentes."""
    alters = (
        "ALTER TABLE perception_ratings ADD COLUMN IF NOT EXISTS sentiment_label VARCHAR(16)",
        "ALTER TABLE perception_ratings ADD COLUMN IF NOT EXISTS sentiment_score DOUBLE PRECISION",
        "ALTER TABLE perception_ratings ADD COLUMN IF NOT EXISTS sentiment_theme VARCHAR(120)",
        "ALTER TABLE perception_ratings ADD COLUMN IF NOT EXISTS sentiment_analyzed_at TIMESTAMP",
    )
    for stmt in alters:
        await conn.execute(text(stmt))


async def _migrate_series_metadata(conn) -> None:
    """Tabla del catálogo BCRP (metadatos de series)."""
    await conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS series_metadata (
                series_code VARCHAR(24) PRIMARY KEY,
                name TEXT NOT NULL,
                name_short TEXT NOT NULL,
                category VARCHAR(80) NOT NULL,
                category_label TEXT NOT NULL,
                "group" TEXT NOT NULL DEFAULT '',
                unit VARCHAR(80) NOT NULL DEFAULT '—',
                frequency VARCHAR(24) NOT NULL,
                value_kind VARCHAR(24) NOT NULL DEFAULT 'level',
                date_start VARCHAR(32) NOT NULL DEFAULT '',
                date_end VARCHAR(32) NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'BCRP',
                updated_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
            """
        )
    )
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_series_metadata_category ON series_metadata (category)"))
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_series_metadata_frequency ON series_metadata (frequency)"))
    await conn.execute(text("ALTER TABLE series_metadata ALTER COLUMN source TYPE TEXT"))
    await conn.execute(text("ALTER TABLE series_metadata ALTER COLUMN unit TYPE TEXT"))
    # Columnas del CSV que antes se descartaban (geografía RE/PE, descripción, fecha de
    # actualización): las usa la resolución de consultas basada en el catálogo.
    for stmt in (
        "ALTER TABLE series_metadata ADD COLUMN IF NOT EXISTS geography VARCHAR(8) NOT NULL DEFAULT ''",
        "ALTER TABLE series_metadata ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE series_metadata ADD COLUMN IF NOT EXISTS catalog_updated VARCHAR(32) NOT NULL DEFAULT ''",
    ):
        await conn.execute(text(stmt))


async def _migrate_rag_fuentes(conn) -> None:
    """Tabla de fragmentos de documentos oficiales (BCRP, INEI), aparte de rag_documents.

    Idempotente: ``create_all`` ya la crea si falta; aquí se asegura también en bases
    donde ``create_all`` se omitió y se añade el índice por período (filtro temporal).
    Sin índice vectorial a propósito: la búsqueda es exacta sobre unos miles de filas y
    no comparte grafo HNSW con las fichas de series (ver ``app.core.models.RagFuente``).
    """
    from app.core.models import RagFuente

    await conn.run_sync(lambda sync_conn: RagFuente.__table__.create(sync_conn, checkfirst=True))
    await conn.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_rag_fuentes_period ON rag_fuentes (period_start, period_end)"
    ))


async def _migrate_rag_indexes(conn) -> None:
    """Índice HNSW para búsqueda vectorial rápida en rag_documents.

    ef_construction = 200: con 64, un índice construido de cero sobre las ~17 000 fichas
    (muchas casi idénticas) dejaba regiones mal conectadas y la búsqueda filtrada por
    ``doc_type`` caía a recall@10 = 0,71 frente a la búsqueda exacta (30 consultas de
    prueba); con 200, 0,96. Solo afecta a instalaciones nuevas (IF NOT EXISTS).
    """
    try:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_rag_documents_embedding_hnsw
                ON rag_documents USING hnsw (embedding vector_cosine_ops)
                WITH (m = 16, ef_construction = 200)
                """
            )
        )
    except Exception as exc:
        warn(f"Índice HNSW RAG no creado ({type(exc).__name__}): {exc}")


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Context manager para obtener una sesión async."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
