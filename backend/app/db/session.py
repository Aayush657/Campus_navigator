"""Database engine and per-request sessions.

One Session per request (the "unit of work"): services add/modify objects and call commit() once
when the operation is complete; if anything raises before that, nothing is written.
"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(url: str) -> Engine:
    # pool_pre_ping replaces connections the database closed (restart, idle timeout) instead of failing.
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    # expire_on_commit=False: objects stay readable after commit, so responses can be built from them.
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI dependency: a session that is always closed (and rolled back if uncommitted)."""
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session
