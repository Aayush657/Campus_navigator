from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.deps import DB, CurrentUser, SettingsDep, rate_limited
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limited("register"))],
    summary="Create an account",
)
def register(data: RegisterRequest, db: DB) -> UserOut:
    return UserOut.model_validate(auth_service.register(db, data))


@router.post("/login", dependencies=[Depends(rate_limited("login"))], summary="Get an access token")
def login(data: LoginRequest, db: DB, settings: SettingsDep) -> TokenResponse:
    return auth_service.login(db, data, settings)


@router.get("/me", summary="The signed-in user")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
