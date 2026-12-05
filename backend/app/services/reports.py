"""Community obstacle reports and their review by administrators.

Workflow:  pending --approve--> approved --resolve--> resolved
                   \\--reject--> rejected
Approving a blocked/construction/inaccessible report on a path segment creates a closure in the
same transaction; resolving the report lifts it. A user's report never changes routing by itself.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFoundError
from app.models import EdgeClosure, ObstacleReport, ReportStatus, ReportStatusHistory, User
from app.models.report import TRANSITIONS
from app.routing.models import Network
from app.schemas.reports import ApproveRequest, ReportCreate
from app.services.closures import create_closure, utcnow


def create(db: Session, net: Network, reporter: User, data: ReportCreate) -> ObstacleReport:
    # The graph lives in JSON, not the database, so these references are checked here, not by foreign keys.
    if data.location_id and data.location_id not in net.place_by_id:
        raise NotFoundError(f"Unknown location '{data.location_id}'.", code="location_not_found")
    if data.segment_id and data.segment_id not in net.segments:
        raise NotFoundError(f"Path segment {data.segment_id} does not exist.", code="segment_not_found")
    report = ObstacleReport(
        reporter_id=reporter.id,
        category=data.category,
        description=data.description,
        location_id=data.location_id,
        segment_id=data.segment_id,
        status=ReportStatus.PENDING,
    )
    report.history.append(
        ReportStatusHistory(from_status=None, to_status=ReportStatus.PENDING, changed_by_id=reporter.id)
    )
    db.add(report)
    db.commit()
    return report


def list_reports(
    db: Session, limit: int, offset: int, *, reporter: User | None = None, status: ReportStatus | None = None
) -> tuple[list[ObstacleReport], int]:
    query = select(ObstacleReport)
    if reporter is not None:
        query = query.where(ObstacleReport.reporter_id == reporter.id)
    if status is not None:
        query = query.where(ObstacleReport.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(ObstacleReport.created_at.desc(), ObstacleReport.id.desc()).limit(limit).offset(offset)
    )
    return list(rows), total


def get_visible(db: Session, viewer: User, report_id: int) -> ObstacleReport:
    """Reporters see their own reports, administrators see all; anyone else gets 404."""
    report = db.scalar(
        select(ObstacleReport)
        .options(selectinload(ObstacleReport.history))
        .where(ObstacleReport.id == report_id)
    )
    if report is None or (not viewer.is_admin and report.reporter_id != viewer.id):
        raise NotFoundError("Report not found.")
    return report


def _transition(
    db: Session, admin: User, report_id: int, to: ReportStatus, note: str | None
) -> ObstacleReport:
    # SELECT ... FOR UPDATE: two admins approving the same report at once are serialised here,
    # so the second one sees "approved" and gets a 409 instead of creating a second closure.
    report = db.scalar(select(ObstacleReport).where(ObstacleReport.id == report_id).with_for_update())
    if report is None:
        raise NotFoundError("Report not found.")
    if to not in TRANSITIONS[report.status]:
        raise ConflictError(
            f"A {report.status.value} report cannot be {to.value}.", code="invalid_transition"
        )
    report.history.append(
        ReportStatusHistory(from_status=report.status, to_status=to, changed_by_id=admin.id, note=note)
    )
    report.status = to
    report.reviewed_by_id = admin.id
    report.reviewed_at = utcnow()
    report.review_note = note
    return report


def approve(db: Session, net: Network, admin: User, report_id: int, data: ApproveRequest) -> ObstacleReport:
    report = _transition(db, admin, report_id, ReportStatus.APPROVED, data.note)
    if report.category.closes_path and report.segment_id:
        create_closure(
            db,
            net,
            admin,
            report.segment_id,
            data.closure_reason or report.description,
            data.starts_at,
            data.ends_at,
            report_id=report.id,
        )
    db.commit()  # status change, history row and closure land together or not at all
    return report


def reject(db: Session, admin: User, report_id: int, note: str | None) -> ObstacleReport:
    report = _transition(db, admin, report_id, ReportStatus.REJECTED, note)
    db.commit()
    return report


def resolve(db: Session, admin: User, report_id: int, note: str | None) -> ObstacleReport:
    """The obstacle is gone: mark the report resolved and lift any closure it created."""
    report = _transition(db, admin, report_id, ReportStatus.RESOLVED, note)
    closure = db.scalar(
        select(EdgeClosure).where(EdgeClosure.report_id == report.id, EdgeClosure.lifted_at.is_(None))
    )
    if closure is not None:
        closure.lifted_at = utcnow()
        closure.lifted_by_id = admin.id
    db.commit()
    return report
