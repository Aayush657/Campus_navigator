from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Role, User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse


def register(db: Session, data: RegisterRequest) -> User:
    # New accounts are always ordinary users; the role cannot come from the request.
    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        display_name=data.display_name,
        role=Role.USER,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as err:
        # The unique constraint is the real guard: checking first and inserting after would race.
        db.rollback()
        raise ConflictError("An account with this email already exists.", code="email_taken") from err
    return user


def login(db: Session, data: LoginRequest, settings: Settings) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    # Same message for "no such email" and "wrong password", so the API does not reveal accounts.
    if not verify_password(data.password, user.password_hash if user else None) or user is None:
        raise UnauthorizedError("Incorrect email or password.", code="invalid_credentials")
    if not user.is_active:
        raise UnauthorizedError("This account is disabled.", code="account_disabled")
    token, lifetime = create_access_token(user.id, settings)
    return TokenResponse(access_token=token, expires_in=lifetime)
