"""FastAPI dependencies: database session, current user, role checks, services, rate limits.

Dependencies are how FastAPI does dependency injection: an endpoint declares what it needs
(`user: User = Depends(current_user)`), FastAPI builds it per request, and tests can swap any
of them with `app.dependency_overrides`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ForbiddenError, TooManyRequestsError, UnauthorizedError
from app.core.rate_limit import RateLimiter
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User
from app.routing.models import Network
from app.services.routing import RoutingService

DB = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False)


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_network(request: Request) -> Network:
    network: Network = request.app.state.network
    return network


def get_routing(request: Request) -> RoutingService:
    service: RoutingService = request.app.state.routing
    return service


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
NetworkDep = Annotated[Network, Depends(get_network)]
RoutingDep = Annotated[RoutingService, Depends(get_routing)]


def optional_user(
    db: DB, settings: SettingsDep, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> User | None:
    """The signed-in user, or None for anonymous requests. A bad token is an error, not anonymous."""
    if creds is None:
        return None
    user_id = decode_access_token(creds.credentials, settings)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None or not user.is_active:
        raise UnauthorizedError(
            "Your session is invalid or has expired. Please sign in again.", code="invalid_token"
        )
    return user


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise UnauthorizedError("Sign in to do this.", code="not_authenticated")
    return user


def admin_user(user: Annotated[User, Depends(current_user)]) -> User:
    if not user.is_admin:
        raise ForbiddenError("Administrators only.", code="admin_required")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]
AdminUser = Annotated[User, Depends(admin_user)]


def client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy_headers and (fwd := request.headers.get("x-forwarded-for")):
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limited(bucket: str, per_ip: bool = True) -> Callable[..., None]:
    """Dependency factory: limit by client IP (login, register) or by user (reports)."""

    def check(request: Request, settings: SettingsDep, user: OptionalUser) -> None:
        limiter: RateLimiter = request.app.state.rate_limiter
        if per_ip:
            key, limit, window = f"{bucket}:{client_ip(request, settings)}", settings.login_rate_limit, 60
        else:
            key, limit, window = (
                f"{bucket}:user:{user.id if user else 'anon'}",
                settings.report_rate_limit,
                3600,
            )
        if not limiter.allow(key, limit, window):
            raise TooManyRequestsError("Too many attempts. Please wait and try again.")

    return check
