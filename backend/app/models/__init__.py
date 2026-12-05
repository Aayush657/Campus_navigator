"""SQLAlchemy ORM models. Importing this package registers every table on Base.metadata (Alembic reads it)."""

from app.models.base import Base
from app.models.closure import EdgeClosure
from app.models.report import ObstacleReport, ReportCategory, ReportStatus, ReportStatusHistory
from app.models.route import ComputedRoute, SavedRoute
from app.models.user import Role, User

__all__ = [
    "Base",
    "ComputedRoute",
    "EdgeClosure",
    "ObstacleReport",
    "ReportCategory",
    "ReportStatus",
    "ReportStatusHistory",
    "Role",
    "SavedRoute",
    "User",
]
