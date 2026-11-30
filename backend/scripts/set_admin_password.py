"""
Sincroniza la contraseña de la cuenta administradora en la BD con ADMIN_PASSWORD.

`seed_admin_db` solo crea el admin si no existe: cambiar ADMIN_PASSWORD en backend/.env
(o en el panel del despliegue) NO cambia la contraseña de un admin ya creado. Este script
la actualiza. Se niega a usar contraseñas débiles o por defecto y nunca las muestra.

Uso (después de poner una ADMIN_PASSWORD nueva en backend/.env):
  cd backend
  python -m scripts.set_admin_password
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

_WEAK = {"admin123", "cambiar-en-produccion"}


async def main() -> int:
    from sqlalchemy import select

    from app.core.db import get_session, init_db, is_db_available
    from app.core.models import User
    from app.security.auth import DEFAULT_ADMIN_USERNAME, hash_password, verify_password

    password = os.getenv("ADMIN_PASSWORD") or ""
    if len(password) < 12 or password in _WEAK:
        print("ADMIN_PASSWORD es débil o la de por defecto: pon una propia de 12+ caracteres en backend/.env.")
        return 1

    await init_db()
    if not is_db_available():
        print("No hay conexión con la base de datos (DATABASE_URL).")
        return 1

    async with get_session() as session:
        user = (
            await session.execute(select(User).where(User.username == DEFAULT_ADMIN_USERNAME))
        ).scalar_one_or_none()
        if user is None:
            session.add(User(username=DEFAULT_ADMIN_USERNAME, password_hash=hash_password(password)))
            print(f"Cuenta '{DEFAULT_ADMIN_USERNAME}' creada con la ADMIN_PASSWORD de backend/.env.")
        elif verify_password(password, user.password_hash):
            print(f"La contraseña de '{DEFAULT_ADMIN_USERNAME}' ya coincide con ADMIN_PASSWORD; sin cambios.")
        else:
            user.password_hash = hash_password(password)
            print(f"Contraseña de '{DEFAULT_ADMIN_USERNAME}' actualizada con la ADMIN_PASSWORD de backend/.env.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
