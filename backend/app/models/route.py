from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.user import User

MODES_SQL = "('walk', 'cycle', 'skate')"
ALGORITHMS_SQL = "('dijkstra', 'astar')"


class ComputedRoute(Base):
    """Snapshot of a route response, so GET /routes/{id} returns exactly what was computed.

    The id is a random UUID: knowing it is what grants read access (like a share link).
    Rows are disposable; `python -m app.cli purge-routes` deletes old ones.
    """

    __tablename__ = "computed_routes"
    __table_args__ = (
        CheckConstraint(f"transport_mode IN {MODES_SQL}", name="transport_mode"),
        CheckConstraint(f"algorithm IN {ALGORITHMS_SQL}", name="algorithm"),
        CheckConstraint("distance_m >= 0", name="distance_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    source_id: Mapped[str] = mapped_column(String(64))
    destination_id: Mapped[str] = mapped_column(String(64))
    transport_mode: Mapped[str] = mapped_column(String(16))
    algorithm: Mapped[str] = mapped_column(String(16))
    distance_m: Mapped[float] = mapped_column(Float)
    result: Mapped[dict[str, Any]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class SavedRoute(TimestampMixin, Base):
    """A user's named trip. Stores the request, not the path: it is recomputed when opened,
    so it always reflects the current campus data and any closures in force."""

    __tablename__ = "saved_routes"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_saved_routes_user_name"),
        CheckConstraint(f"transport_mode IN {MODES_SQL}", name="transport_mode"),
        CheckConstraint(f"algorithm IN {ALGORITHMS_SQL}", name="algorithm"),
        CheckConstraint("source_id <> destination_id", name="distinct_endpoints"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    source_id: Mapped[str] = mapped_column(String(64))
    destination_id: Mapped[str] = mapped_column(String(64))
    transport_mode: Mapped[str] = mapped_column(String(16))
    algorithm: Mapped[str] = mapped_column(String(16), default="dijkstra", server_default="dijkstra")
    distance_m: Mapped[float] = mapped_column(Float)
    """Distance when saved; compared with the current route to flag changes (e.g. a closure)."""

    user: Mapped[User] = relationship()
