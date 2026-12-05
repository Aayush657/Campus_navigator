from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class EdgeClosure(TimestampMixin, Base):
    """A dynamic restriction: path segment `segment_id` is closed between starts_at and ends_at.

    The canonical campus graph is never edited. Routing reads the active closures and treats
    those segments as unusable in both directions, for every mode. Lifting a closure sets
    lifted_at; rows are kept as history.
    """

    __tablename__ = "edge_closures"
    __table_args__ = (
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="valid_window"),
        CheckConstraint("char_length(reason) BETWEEN 3 AND 500", name="reason_length"),
        # Serves the per-request "active closures" query: only unlifted rows are ever scanned.
        Index("ix_edge_closures_active", "starts_at", "ends_at", postgresql_where=text("lifted_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    segment_id: Mapped[str] = mapped_column(String(64), index=True)
    reason: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("obstacle_reports.id", ondelete="SET NULL"), unique=True
    )
    """The report that led to this closure; NULL when an administrator closed the path directly."""
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lifted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lifted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    def is_active(self, now: datetime) -> bool:
        return (
            self.lifted_at is None and self.starts_at <= now and (self.ends_at is None or self.ends_at > now)
        )
