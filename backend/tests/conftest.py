"""Shared fixtures for API and database tests.

These tests use a real PostgreSQL database (TEST_DATABASE_URL), migrated with Alembic exactly like
production, because several guarantees live in PostgreSQL itself: CHECK and UNIQUE constraints,
foreign-key cascades, row locks. SQLite would silently skip some of those.

Isolation: each test runs inside one outer transaction that is rolled back afterwards. The app's
own commits become SAVEPOINT releases (join_transaction_mode="create_savepoint"), so services
behave normally but nothing survives the test.

Start the database with:  docker compose -f docker-compose.dev.yml up -d
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, create_engine
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import Settings
from app.core.security import hash_password
from app.main import create_app
from app.models import Role, User

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://navigator:navigator-dev-password@127.0.0.1:5433/navigator_test"
)
PASSWORD = "correct-horse-9"


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": TEST_DATABASE_URL,
        "jwt_secret": "test-secret-that-is-long-enough-0123456789",
        "environment": "test",
        "log_level": "WARNING",
        **overrides,
    }
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture(scope="session")
def migrated_engine() -> Iterator[object]:
    """Fresh schema from the migrations (downgrade then upgrade, so migrations are tested too)."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(TEST_DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def app_client(migrated_engine: object) -> Iterator[TestClient]:
    app = create_app(make_settings())
    with TestClient(app) as client:  # runs the lifespan: graph loaded once for the whole session
        yield client


@pytest.fixture
def connection(migrated_engine: object) -> Iterator[Connection]:
    engine = migrated_engine
    with engine.connect() as conn:  # type: ignore[attr-defined]
        outer = conn.begin()
        yield conn
        outer.rollback()


@pytest.fixture
def db(connection: Connection) -> Iterator[Session]:
    with Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    ) as session:
        yield session


@pytest.fixture
def client(app_client: TestClient, connection: Connection) -> Iterator[TestClient]:
    """The app, with every request's session joined to this test's transaction."""
    app = app_client.app
    original = app.state.session_factory  # type: ignore[attr-defined]
    app.state.session_factory = lambda: Session(  # type: ignore[attr-defined]
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    app.state.rate_limiter.reset()  # type: ignore[attr-defined]
    yield app_client
    app.state.session_factory = original  # type: ignore[attr-defined]


@pytest.fixture
def make_user(db: Session) -> Callable[..., User]:
    def make(email: str = "student@example.com", role: Role = Role.USER, active: bool = True) -> User:
        user = User(
            email=email,
            password_hash=hash_password(PASSWORD),
            display_name=email.split("@")[0],
            role=role,
            is_active=active,
        )
        db.add(user)
        db.commit()
        return user

    return make


def login_headers(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def user_headers(client: TestClient, make_user: Callable[..., User]) -> dict[str, str]:
    make_user("student@example.com")
    return login_headers(client, "student@example.com")


@pytest.fixture
def other_headers(client: TestClient, make_user: Callable[..., User]) -> dict[str, str]:
    make_user("other@example.com")
    return login_headers(client, "other@example.com")


@pytest.fixture
def admin_headers(client: TestClient, make_user: Callable[..., User]) -> dict[str, str]:
    make_user("admin@example.com", role=Role.ADMIN)
    return login_headers(client, "admin@example.com")


@pytest.fixture(scope="session")
def place_ids(app_client: TestClient) -> dict[str, str]:
    """Location name -> id, from the real campus data."""
    r = app_client.get("/api/v1/locations", params={"limit": 200})
    return {p["name"]: p["id"] for p in r.json()["items"]}
