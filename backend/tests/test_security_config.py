"""Unit tests for password hashing, tokens, settings and the rate limiter (no database needed)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from tests.conftest import make_settings


def test_hash_is_salted_and_verifies() -> None:
    a, b = hash_password("same-password-1"), hash_password("same-password-1")
    assert a != b  # random salt per hash
    assert verify_password("same-password-1", a)
    assert not verify_password("other-password-1", a)
    assert not verify_password("anything", None)
    assert not verify_password("anything", "not-a-hash")


def test_token_round_trip_and_tamper() -> None:
    settings = make_settings()
    token, lifetime = create_access_token(42, settings)
    assert lifetime == 3600
    assert decode_access_token(token, settings) == 42
    assert decode_access_token(token[:-2] + "xx", settings) is None
    other = make_settings(jwt_secret="another-secret-that-is-long-enough-xyz")
    assert decode_access_token(token, other) is None


def test_settings_refuse_weak_or_missing_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError):
        make_settings(jwt_secret="short")
    monkeypatch.delenv("DATABASE_URL", raising=False)  # CI sets it for other steps
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret="x" * 40)  # type: ignore[call-arg]  # no DATABASE_URL
    with pytest.raises(ValidationError):
        make_settings(cors_origins=["*"])


def test_secret_is_not_printed() -> None:
    settings = make_settings()
    assert "test-secret" not in repr(settings)
    assert "test-secret" not in str(settings.model_dump())


def test_rate_limiter_window() -> None:
    limiter = RateLimiter()
    assert all(limiter.allow("k", 3, 60) for _ in range(3))
    assert not limiter.allow("k", 3, 60)
    assert limiter.allow("other", 3, 60)
    assert limiter.allow("short", 1, 0.0)  # an expired window admits again
    assert limiter.allow("short", 1, 0.0)
