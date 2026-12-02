# -*- coding: utf-8 -*-
"""
Inserta usuarios de demostración y valoraciones ciudadanas en Supabase
para probar el panel /admin y las estrellas en consultas.

Uso:
    cd backend
    python -m scripts.seed_demo_users_ratings

Credenciales demo (se imprimen al final):
    admin                              → ADMIN_PASSWORD en .env
    demo1, demo2, estudiante, analista → DEMO_PASSWORD en .env; si no está definida, se
                                         genera una contraseña aleatoria por usuario.
El repositorio no guarda ninguna contraseña de demostración.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import os
import secrets

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

DEMO_USERNAMES = ("demo1", "demo2", "estudiante", "analista")


def _demo_password() -> str:
    return os.getenv("DEMO_PASSWORD") or secrets.token_urlsafe(12)


DEMO_USERS: list[tuple[str, str]] = [(u, _demo_password()) for u in DEMO_USERNAMES]

DEMO_RATINGS: list[tuple[str, str, int, str]] = [
    (
        "PN01270PM",
        "user:demo1",
        4,
        "La inflación subió más de lo que sentía en el mercado; útil ver el dato oficial.",
    ),
    (
        "PN01271PM",
        "user:demo1",
        3,
        "IPC Lima refleja bien los precios del súper, aunque no incluye mi provincia.",
    ),
    (
        "PN01217PM",
        "user:demo2",
        5,
        "Sigo el tipo de cambio a diario; el gráfico ayuda a explicarlo en clase.",
    ),
    (
        "PN01218PM",
        "user:demo2",
        4,
        "Interesante comparar venta y compra del dólar en una sola vista.",
    ),
    (
        "PN01652XM",
        "user:estudiante",
        2,
        "El cobre internacional sube pero en mi región no se nota tanto empleo.",
    ),
    (
        "RD12957DM",
        "user:estudiante",
        4,
        "Producción de cobre en Cusco: dato claro para el trabajo de minería regional.",
    ),
    (
        "RD12966DM",
        "user:analista",
        3,
        "Puno tiene poca producción de cobre; igual es bueno tener la serie desagregada.",
    ),
    (
        "RD12954DM",
        "user:analista",
        5,
        "Arequipa concentra mucha minería; la serie cuadra con lo que reporta el MEM.",
    ),
    (
        "PN01873AM",
        "user:demo1",
        4,
        "Producción nacional de cobre muy relevante para exportaciones.",
    ),
    (
        "PD04722MM",
        "user:demo2",
        3,
        "La tasa de referencia explicada en lenguaje simple me sirve para ciudadanos.",
    ),
    (
        "PN01270PM",
        "user:estudiante",
        5,
        "Excelente para la tesis: datos BCRP sin Excel.",
    ),
    (
        "PN01217PM",
        "v-anon-001",
        4,
        "Visitante anónimo: me gustó consultar sin registrarme primero.",
    ),
    (
        "RD12957DM",
        "v-anon-002",
        2,
        "Esperaba más detalle histórico, pero la visualización es clara.",
    ),
    (
        "PN01271PM",
        "v-anon-003",
        3,
        None,
    ),
]

DEMO_QUERIES: list[dict] = [
    {
        "query_text": "¿Cómo ha evolucionado la inflación en los últimos 5 años?",
        "series_codes": ["PN01270PM"],
        "series_names": ["Inflación interanual"],
        "username": "demo1",
        "analysis_type": "evolution",
        "chart_type": "line",
        "success": True,
        "rag_used": True,
        "chart_count": 4,
        "tokens_total": 890,
        "estimated_cost_usd": 0.0004,
        "execution_ms": 3200,
    },
    {
        "query_text": "cobre en Cusco",
        "series_codes": ["RD12957DM"],
        "series_names": ["Cobre - Cusco (tm.f)"],
        "username": "estudiante",
        "analysis_type": "evolution",
        "chart_type": "line",
        "success": True,
        "rag_used": False,
        "chart_count": 3,
        "tokens_total": 620,
        "estimated_cost_usd": 0.0003,
        "execution_ms": 2800,
    },
    {
        "query_text": "tipo de cambio y reservas internacionales",
        "series_codes": ["PN01217PM", "PD39793AM"],
        "series_names": ["Tipo de cambio", "Reservas internacionales"],
        "username": "analista",
        "analysis_type": "comparison",
        "chart_type": "line",
        "success": True,
        "rag_used": True,
        "chart_count": 5,
        "tokens_total": 1100,
        "estimated_cost_usd": 0.0005,
        "execution_ms": 4100,
    },
    {
        "query_text": "zinc por regiones",
        "series_codes": ["RD13030DM", "RD13031DM", "RD13032DM"],
        "series_names": ["Zinc - Cusco", "Zinc - Arequipa", "Zinc - Cajamarca"],
        "username": "demo2",
        "analysis_type": "overview",
        "chart_type": "line",
        "success": True,
        "rag_used": True,
        "chart_count": 6,
        "tokens_total": 980,
        "estimated_cost_usd": 0.0004,
        "execution_ms": 3600,
    },
]


async def seed_admin_user(hash_fn) -> None:
    """Crea admin si no existe (sin depender del módulo jwt)."""
    import os

    from sqlalchemy import select

    from app.core.db import get_session, is_db_available
    from app.core.models import User

    admin_user = os.getenv("ADMIN_USERNAME", "admin").strip().lower()
    admin_pass = os.getenv("ADMIN_PASSWORD", "admin123")
    if not is_db_available():
        return
    async with get_session() as session:
        exists = await session.execute(select(User.id).where(User.username == admin_user))
        if exists.scalar_one_or_none() is None:
            session.add(User(username=admin_user, password_hash=hash_fn(admin_pass)))
            print(f"  [users] Creado admin: {admin_user}")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def _seed_users() -> int:
    import hashlib
    import secrets

    from sqlalchemy import select

    from app.core.db import get_session, init_db, is_db_available
    from app.core.models import User

    def _hash_password(password: str) -> str:
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt.encode(), 260000
        ).hex()
        return f"pbkdf2_sha256$260000${salt}${digest}"

    await init_db()
    if not is_db_available():
        print("[seed] BD no disponible. Revisa DATABASE_URL en backend/.env")
        return 0

    await seed_admin_user(_hash_password)
    created = 0
    async with get_session() as session:
        for username, password in DEMO_USERS:
            exists = await session.execute(
                select(User.id).where(User.username == username)
            )
            if exists.scalar_one_or_none() is not None:
                print(f"  [users] Ya existe: {username}")
                continue
            session.add(User(username=username, password_hash=_hash_password(password)))
            created += 1
            print(f"  [users] Creado: {username}")
    return created


async def _seed_ratings() -> int:
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from app.core.db import get_session, is_db_available
    from app.core.models import PerceptionRating

    if not is_db_available():
        return 0

    now = _utcnow()
    upserted = 0
    async with get_session() as session:
        for series_code, voter_id, stars, comment in DEMO_RATINGS:
            stmt = (
                pg_insert(PerceptionRating)
                .values(
                    series_code=series_code.upper(),
                    voter_id=voter_id,
                    stars=max(1, min(5, stars)),
                    comment=comment,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_update(
                    constraint="uq_perception_series_voter",
                    set_={
                        "stars": max(1, min(5, stars)),
                        "comment": comment,
                        "updated_at": now,
                    },
                )
            )
            await session.execute(stmt)
            upserted += 1
    return upserted


async def _seed_queries() -> int:
    from sqlalchemy import func, select

    from app.core.db import get_session, is_db_available
    from app.core.models import UserQuery

    if not is_db_available():
        return 0

    async with get_session() as session:
        existing = await session.scalar(
            select(func.count())
            .select_from(UserQuery)
            .where(UserQuery.session_id.like("seed-session-%"))
        )
        if existing:
            print(f"  [queries] Ya hay {existing} consultas demo; se omite.")
            return 0

    base = _utcnow() - timedelta(days=14)
    inserted = 0
    async with get_session() as session:
        for i, q in enumerate(DEMO_QUERIES):
            session.add(
                UserQuery(
                    query_id=uuid.uuid4(),
                    query_text=q["query_text"],
                    series_codes=q["series_codes"],
                    series_names=q["series_names"],
                    date_from="2020-01",
                    date_to="2025-12",
                    analysis_type=q["analysis_type"],
                    chart_type=q["chart_type"],
                    session_id=f"seed-session-{i}",
                    username=q["username"],
                    success=q["success"],
                    rag_used=q["rag_used"],
                    web_context_used=False,
                    chart_count=q["chart_count"],
                    tokens_total=q["tokens_total"],
                    estimated_cost_usd=q["estimated_cost_usd"],
                    execution_ms=q["execution_ms"],
                    created_at=base + timedelta(days=i * 3, hours=i),
                )
            )
            inserted += 1
    return inserted


async def _print_summary() -> None:
    from sqlalchemy import func, select

    from app.core.db import get_session, is_db_available
    from app.core.models import PerceptionRating, User, UserQuery

    if not is_db_available():
        return

    async with get_session() as session:
        users = await session.scalar(select(func.count()).select_from(User)) or 0
        ratings = await session.scalar(select(func.count()).select_from(PerceptionRating)) or 0
        queries = await session.scalar(select(func.count()).select_from(UserQuery)) or 0
        avg = await session.scalar(select(func.avg(PerceptionRating.stars)))

    print("\n--- Resumen en Supabase ---")
    print(f"  Usuarios:      {users}")
    print(f"  Valoraciones:  {ratings}")
    print(f"  Consultas:     {queries}")
    print(f"  Promedio estrellas: {round(float(avg), 2) if avg else '—'}")


async def main() -> None:
    print("=== Seed demo: usuarios + valoraciones + consultas ===\n")
    n_users = await _seed_users()
    n_ratings = await _seed_ratings()
    n_queries = await _seed_queries()
    await _print_summary()

    print("\n--- Como probar ---")
    print("  1. Admin:  inicia sesion como admin (ADMIN_PASSWORD en .env)")
    print("             -> /admin -> pestana Feedback / KPI Valoraciones")
    print("  2. Usuario: inicia sesion como demo1 (contrasena impresa abajo)")
    print("             -> consulta inflacion o tipo de cambio -> estrellas bajo el grafico")
    print("  3. Visitante: consulta estructurada -> tambien ve valoraciones agregadas")
    print("\n--- Credenciales demo (validas solo para los usuarios creados ahora) ---")
    print("  admin      -> ver ADMIN_PASSWORD en backend/.env")
    for u, p in DEMO_USERS:
        print(f"  {u:<12} -> {p}")
    print(f"\n[seed] Usuarios nuevos: {n_users} | Valoraciones: {n_ratings} | Consultas demo: {n_queries}")


if __name__ == "__main__":
    asyncio.run(main())
