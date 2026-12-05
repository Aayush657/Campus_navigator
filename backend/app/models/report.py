from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, str_enum
from app.models.user import User


class ReportCategory(StrEnum):
    BLOCKED_PATH = "blocked_path"
    CONSTRUCTION = "construction"
    INACCESSIBLE_PATH = "inaccessible_path"
    INCORRECT_LOCATION = "incorrect_location"
    INCORRECT_CONNECTION = "incorrect_connection"

    @property
    def closes_path(self) -> bool:
        """Approving these on a path segment closes that segment for routing."""
        return self in (
            ReportCategory.BLOCKED_PATH,
            ReportCategory.CONSTRUCTION,
            ReportCategory.INACCESSIBLE_PATH,
        )


class ReportStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    RESOLVED = "resolved"


# The only legal status changes. Anything else is a 409 Conflict.
TRANSITIONS: dict[ReportStatus, frozenset[ReportStatus]] = {
    ReportStatus.PENDING: frozenset({ReportStatus.APPROVED, ReportStatus.REJECTED}),
    ReportStatus.APPROVED: frozenset({ReportStatus.RESOLVED}),
    ReportStatus.REJECTED: frozenset(),
    ReportStatus.RESOLVED: frozenset(),
}


class ObstacleReport(TimestampMixin, Base):
    __tablename__ = "obstacle_reports"
    __table_args__ = (
        CheckConstraint("location_id IS NOT NULL OR segment_id IS NOT NULL", name="has_target"),
        CheckConstraint("char_length(description) BETWEEN 5 AND 1000", name="description_length"),
        Index("ix_obstacle_reports_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reporter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    category: Mapped[ReportCategory] = mapped_column(str_enum(ReportCategory, "report_category"))
    description: Mapped[str] = mapped_column(Text)
    location_id: Mapped[str | None] = mapped_column(String(64))
    """A place id from the campus data (validated by the app; the graph is not in the database)."""
    segment_id: Mapped[str | None] = mapped_column(String(64), index=True)
    """A path segment "wayId:n", the same id the survey data uses."""
    status: Mapped[ReportStatus] = mapped_column(
        str_enum(ReportStatus, "report_status"),
        default=ReportStatus.PENDING,
        server_default=ReportStatus.PENDING.value,
    )
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)

    reporter: Mapped[User | None] = relationship(foreign_keys=[reporter_id])
    history: Mapped[list[ReportStatusHistory]] = relationship(
        back_populates="report", cascade="all, delete-orphan", order_by="ReportStatusHistory.id"
    )


class ReportStatusHistory(Base):
    """Append-only audit trail: one row per status change, including creation."""

    __tablename__ = "report_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("obstacle_reports.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[ReportStatus | None] = mapped_column(str_enum(ReportStatus, "history_from_status"))
    to_status: Mapped[ReportStatus] = mapped_column(str_enum(ReportStatus, "history_to_status"))
    changed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    report: Mapped[ObstacleReport] = relationship(back_populates="history")
