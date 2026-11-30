
from __future__ import annotations

import hashlib
import os
import secrets
import time
from typing import Optional

import jwt
from fastapi import Header, HTTPException, Depends

DEFAULT_ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin").strip().lower()
# `or`: un ADMIN_PASSWORD vacío en .env no debe dejar la cuenta sin contraseña.
_DEFAULT_ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD") or "admin123"

_WEAK_SECRETS = frozenset({"", "macro-analytics-dev-secret", "changeme", "secret"})
_TOKEN_TTL_HOURS = int(os.getenv("AUTH_TOKEN_TTL_HOURS", "168"))  # 7 días
_TOKEN_TTL = _TOKEN_TTL_HOURS * 3600
_PBKDF2_ITER = int(os.getenv("PBKDF2_ITERATIONS", "260000"))
_ALGO = "HS256"

_MAX_FAILED = int(os.getenv("AUTH_MAX_FAILED", "5"))
_LOCKOUT_SECONDS = int(os.getenv("AUTH_LOCKOUT_SECONDS", "900"))  # 15 min
_ATTEMPT_WINDOW = int(os.getenv("AUTH_ATTEMPT_WINDOW", "900"))

_MIN_PASSWORD = 8
_COMMON_PASSWORDS = frozenset({
    "password", "contrasena", "contraseña", "12345678", "123456789", "qwerty123",
    "admin123", "password1", "111111111", "iloveyou", "qwertyuiop", "1q2w3e4r",
})


_PLACEHOLDER_ADMIN_PASSWORDS = frozenset({"admin123", "cambiar-en-produccion"})


def _is_production() -> bool:
    return os.getenv("APP_ENV", "").strip().lower() in ("production", "produccion", "producción", "prod")


def _check_production_settings() -> None:
    """En producción (APP_ENV=production) la API no arranca con secretos débiles o por defecto."""
    if not _is_production():
        return
    problems = []
    secret = os.getenv("AUTH_SECRET", "").strip()
    if secret in _WEAK_SECRETS or len(secret) < 32:
        problems.append("AUTH_SECRET debe tener al menos 32 caracteres aleatorios")
    if _DEFAULT_ADMIN_PASSWORD in _PLACEHOLDER_ADMIN_PASSWORDS or len(_DEFAULT_ADMIN_PASSWORD) < 12:
        problems.append("ADMIN_PASSWORD debe ser propia y tener al menos 12 caracteres")
    if problems:
        raise RuntimeError("Configuración insegura para producción: " + "; ".join(problems) + ".")


_check_production_settings()


def _load_secret() -> str:
    s = os.getenv("AUTH_SECRET", "").strip()
    if s in _WEAK_SECRETS:
        s = secrets.token_urlsafe(48)
        print(
            "[AUTH] ADVERTENCIA: AUTH_SECRET no configurado (o es débil). Se generó uno "
            "aleatorio temporal: las sesiones se invalidarán al reiniciar. Define un "
            "AUTH_SECRET fuerte en backend/.env para producción."
        )
    elif len(s) < 32:
        print("[AUTH] ADVERTENCIA: AUTH_SECRET es corto; usa al menos 32 caracteres aleatorios.")
    return s


_AUTH_SECRET = _load_secret()

# Estado en memoria (fallback sin BD y estructuras de seguridad)
_memory_users: dict[str, str] = {}
_revoked_jti: set[str] = set()
# username → (conteo_fallos, primer_intento_ts, bloqueado_hasta_ts)
_failed_attempts: dict[str, tuple[int, float, float]] = {}



def _pbkdf2(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = _pbkdf2(password, salt, _PBKDF2_ITER)
    return f"pbkdf2_sha256${_PBKDF2_ITER}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    """Verifica soportando el formato nuevo (versionado) y el antiguo (salt$digest)."""
    try:
        if stored.startswith("pbkdf2_sha256$"):
            _algo, iter_s, salt, digest = stored.split("$", 3)
            iterations = int(iter_s)
        else:
            # Formato antiguo: "salt$digest" con 100000 iteraciones
            salt, digest = stored.split("$", 1)
            iterations = 100_000
    except (ValueError, AttributeError):
        return False
    check = _pbkdf2(password, salt, iterations)
    return secrets.compare_digest(check, digest)


# Hash "señuelo" para igualar tiempos cuando el usuario no existe (anti-enumeración/timing)
_DUMMY_HASH = hash_password(secrets.token_hex(16))



def create_token(username: str) -> tuple[str, int]:
    """Devuelve (token, expires_in_segundos)."""
    now = int(time.time())
    payload = {
        "sub": username,
        "iat": now,
        "nbf": now,
        "exp": now + _TOKEN_TTL,
        "jti": secrets.token_hex(12),
    }
    token = jwt.encode(payload, _AUTH_SECRET, algorithm=_ALGO)
    return token, _TOKEN_TTL


def get_username_from_token(token: Optional[str]) -> Optional[str]:
    if not token:
        return None
    try:
        data = jwt.decode(
            token,
            _AUTH_SECRET,
            algorithms=[_ALGO],
            options={"require": ["exp", "sub", "jti"]},
        )
    except jwt.PyJWTError:
        return None
    if data.get("jti") in _revoked_jti:
        return None
    return data.get("sub")


def revoke_token(token: Optional[str]) -> None:
    """Revoca un token (logout). En memoria; los tokens también expiran solos."""
    if not token:
        return
    try:
        data = jwt.decode(
            token, _AUTH_SECRET, algorithms=[_ALGO],
            options={"verify_exp": False},
        )
    except jwt.PyJWTError:
        return
    jti = data.get("jti")
    if jti:
        _revoked_jti.add(jti)



def _assert_not_locked(username: str) -> None:
    entry = _failed_attempts.get(username)
    if not entry:
        return
    _count, _first, locked_until = entry
    now = time.time()
    if locked_until and now < locked_until:
        wait = int(locked_until - now)
        minutes = max(1, -(-wait // 60))  # ceil
        raise HTTPException(
            status_code=429,
            detail=f"Demasiados intentos fallidos. Inténtalo de nuevo en {minutes} minuto(s).",
        )


def _record_failure(username: str) -> None:
    now = time.time()
    count, first, locked_until = _failed_attempts.get(username, (0, now, 0.0))
    if now - first > _ATTEMPT_WINDOW:
        count, first, locked_until = 0, now, 0.0
    count += 1
    if count >= _MAX_FAILED:
        locked_until = now + _LOCKOUT_SECONDS
    _failed_attempts[username] = (count, first, locked_until)


def _clear_failures(username: str) -> None:
    _failed_attempts.pop(username, None)



def _validate_username(username: str) -> str:
    username = username.strip().lower()
    if len(username) < 3 or len(username) > 32:
        raise HTTPException(status_code=400, detail="El usuario debe tener entre 3 y 32 caracteres.")
    if not all(c.isalnum() or c in "._-" for c in username):
        raise HTTPException(
            status_code=400,
            detail="El usuario solo puede contener letras, números y . _ -",
        )
    return username


def _validate_password(password: str) -> None:
    if len(password) < _MIN_PASSWORD:
        raise HTTPException(
            status_code=400,
            detail=f"La contraseña debe tener al menos {_MIN_PASSWORD} caracteres.",
        )
    if len(password) > 128:
        raise HTTPException(status_code=400, detail="La contraseña es demasiado larga.")
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise HTTPException(
            status_code=400,
            detail="La contraseña debe combinar letras y números.",
        )
    if password.lower() in _COMMON_PASSWORDS:
        raise HTTPException(
            status_code=400,
            detail="Esa contraseña es demasiado común. Elige una más segura.",
        )



def _warn_default_admin() -> None:
    if _DEFAULT_ADMIN_PASSWORD == "admin123":
        print(
            "[AUTH] ADVERTENCIA: la contraseña del admin es la de por defecto (admin123). "
            "Define ADMIN_PASSWORD en backend/.env para asegurar la cuenta administradora."
        )


def seed_admin_memory() -> None:
    if DEFAULT_ADMIN_USERNAME not in _memory_users:
        _memory_users[DEFAULT_ADMIN_USERNAME] = hash_password(_DEFAULT_ADMIN_PASSWORD)
        _warn_default_admin()


async def seed_admin_db() -> None:
    from app.core.db import is_db_available, get_session
    from app.core.models import User
    from sqlalchemy import select

    if not is_db_available():
        seed_admin_memory()
        return

    async with get_session() as session:
        result = await session.execute(
            select(User).where(User.username == DEFAULT_ADMIN_USERNAME)
        )
        if result.scalar_one_or_none() is None:
            session.add(
                User(
                    username=DEFAULT_ADMIN_USERNAME,
                    password_hash=hash_password(_DEFAULT_ADMIN_PASSWORD),
                )
            )
            _warn_default_admin()


# Registro / autenticación

async def register_user(username: str, password: str) -> tuple[str, str, int]:
    """Devuelve (token, username, expires_in)."""
    username = _validate_username(username)
    _validate_password(password)

    from app.core.db import is_db_available, get_session
    from app.core.models import User
    from sqlalchemy import select

    if is_db_available():
        async with get_session() as session:
            existing = await session.execute(
                select(User).where(User.username == username)
            )
            if existing.scalar_one_or_none():
                raise HTTPException(status_code=409, detail="Ese usuario ya está registrado.")
            session.add(User(username=username, password_hash=hash_password(password)))
            await session.flush()
    else:
        if username in _memory_users:
            raise HTTPException(status_code=409, detail="Ese usuario ya está registrado.")
        _memory_users[username] = hash_password(password)

    token, ttl = create_token(username)
    return token, username, ttl


async def authenticate_user(username: str, password: str) -> tuple[str, str, int]:
    """Devuelve (token, username, expires_in)."""
    username = username.strip().lower()
    _assert_not_locked(username)

    stored_hash: Optional[str] = None
    from app.core.db import is_db_available, get_session
    from app.core.models import User
    from sqlalchemy import select

    if is_db_available():
        async with get_session() as session:
            result = await session.execute(
                select(User).where(User.username == username)
            )
            user = result.scalar_one_or_none()
            if user:
                stored_hash = user.password_hash
    else:
        stored_hash = _memory_users.get(username)

    # Verificación en tiempo (casi) constante: si el usuario no existe, comparamos
    # contra un hash señuelo para no revelar su existencia por diferencias de tiempo.
    if not stored_hash:
        verify_password(password, _DUMMY_HASH)
        _record_failure(username)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos.")

    if not verify_password(password, stored_hash):
        _record_failure(username)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos.")

    _clear_failures(username)
    token, ttl = create_token(username)
    return token, username, ttl


async def require_auth(authorization: Optional[str] = Header(None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Inicia sesión para usar esta función.",
        )
    token = authorization[7:].strip()
    username = get_username_from_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Sesión inválida o expirada.")
    return username


def is_admin(username: str) -> bool:
    return username.strip().lower() == DEFAULT_ADMIN_USERNAME


async def require_admin(username: str = Depends(require_auth)) -> str:
    if not is_admin(username):
        raise HTTPException(status_code=403, detail="Acceso reservado al administrador.")
    return username
