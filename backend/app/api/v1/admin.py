"""Administrator endpoints. The admin check is declared once, on the router, so no endpoint can forget it."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import DB, AdminUser, NetworkDep, admin_user
from app.models import ReportStatus
from app.schemas.common import Page
from app.schemas.reports import ApproveRequest, ClosureCreate, ClosureOut, ReportOut, ReviewNote
from app.services import closures as closure_service
from app.services import reports as report_service

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_user)])


@router.get("/reports", summary="Reports to review (default: pending)")
def list_reports(
    db: DB,
    status_filter: Annotated[ReportStatus | None, Query(alias="status")] = ReportStatus.PENDING,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ReportOut]:
    rows, total = report_service.list_reports(db, limit, offset, status=status_filter)
    return Page(items=[ReportOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("/reports/{report_id}/approve", summary="Approve; closes the path for path obstacles")
def approve(report_id: int, data: ApproveRequest, db: DB, net: NetworkDep, admin: AdminUser) -> ReportOut:
    return ReportOut.model_validate(report_service.approve(db, net, admin, report_id, data))


@router.post("/reports/{report_id}/reject", summary="Reject a pending report")
def reject(report_id: int, data: ReviewNote, db: DB, admin: AdminUser) -> ReportOut:
    return ReportOut.model_validate(report_service.reject(db, admin, report_id, data.note))


@router.post("/reports/{report_id}/resolve", summary="Mark fixed; lifts the closure it created")
def resolve(report_id: int, data: ReviewNote, db: DB, admin: AdminUser) -> ReportOut:
    return ReportOut.model_validate(report_service.resolve(db, admin, report_id, data.note))


@router.get("/closures", summary="All closures, newest first")
def list_closures(db: DB, active: bool = False) -> list[ClosureOut]:
    return [ClosureOut.model_validate(c) for c in closure_service.list_all(db, active)]


@router.post("/closures", status_code=status.HTTP_201_CREATED, summary="Close a path segment directly")
def create_closure(data: ClosureCreate, db: DB, net: NetworkDep, admin: AdminUser) -> ClosureOut:
    closure = closure_service.create_closure(
        db, net, admin, data.segment_id, data.reason, data.starts_at, data.ends_at
    )
    db.commit()
    return ClosureOut.model_validate(closure)


@router.post("/closures/{closure_id}/lift", summary="Reopen a closed path")
def lift_closure(closure_id: int, db: DB, admin: AdminUser) -> ClosureOut:
    return ClosureOut.model_validate(closure_service.lift_closure(db, admin, closure_id))
