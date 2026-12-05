"""Password hashing (Argon2) and JWT access tokens (PyJWT)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings

# Argon2id with the library's recommended parameters. The salt is random per hash and stored
# inside the hash string, so two users with the same password get different hashes.
_hasher = PasswordHasher()

# Verified against when the email is unknown, so a failed login takes the same time either way
# (otherwise response time would reveal which emails have accounts).
_DUMMY_HASH = _hasher.hash("timing-equaliser-not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: int, settings: Settings) -> tuple[str, int]:
    """Signed token whose subject is the user id. Returns (token, lifetime in seconds).

    The role is deliberately NOT trusted from the token: every request reloads the user, so a
    demoted or deactivated account loses access immediately instead of when the token expires.
    """
    lifetime = settings.access_token_minutes * 60
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "type": "access", "iat": now, "exp": now + timedelta(seconds=lifetime)}
    token = jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm)
    return token, lifetime


def decode_access_token(token: str, settings: Settings) -> int | None:
    """User id from a valid, unexpired access token; None for anything else."""
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],  # a fixed list blocks the "alg": "none" attack
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "access" or not str(payload["sub"]).isdigit():
        return None
    return int(payload["sub"])
