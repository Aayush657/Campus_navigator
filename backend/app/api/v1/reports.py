from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import DB, CurrentUser, NetworkDep, rate_limited
from app.models import ReportStatus
from app.schemas.common import Page
from app.schemas.reports import ReportCreate, ReportDetail, ReportOut
from app.services import reports as service

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limited("report", per_ip=False))],
    summary="Report an obstacle or a data error",
)
def create(data: ReportCreate, db: DB, net: NetworkDep, user: CurrentUser) -> ReportOut:
    """The report is stored as **pending**. It changes nothing until an administrator approves it."""
    return ReportOut.model_validate(service.create(db, net, user, data))


@router.get("", summary="Your reports")
def list_mine(
    db: DB,
    user: CurrentUser,
    status_filter: Annotated[ReportStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ReportOut]:
    rows, total = service.list_reports(db, limit, offset, reporter=user, status=status_filter)
    return Page(items=[ReportOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/{report_id}", summary="One report with its status history")
def get_report(report_id: int, db: DB, user: CurrentUser) -> ReportDetail:
    return ReportDetail.model_validate(service.get_visible(db, user, report_id))
