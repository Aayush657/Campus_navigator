from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.report import ReportCategory, ReportStatus
from app.schemas.common import LatLngOut, RequestModel


class ReportCreate(RequestModel):
    category: ReportCategory
    description: str = Field(min_length=5, max_length=1000)
    location_id: str | None = Field(default=None, max_length=64)
    segment_id: str | None = Field(default=None, max_length=64, pattern=r"^[\w:-]+:\d+$")

    @model_validator(mode="after")
    def _target_matches_category(self) -> ReportCreate:
        if self.category.closes_path and not self.segment_id:
            raise ValueError(f"a {self.category.value} report must name the path segment (segment_id)")
        if self.category is ReportCategory.INCORRECT_LOCATION and not self.location_id:
            raise ValueError("an incorrect_location report must name the location (location_id)")
        if not self.location_id and not self.segment_id:
            raise ValueError("give a location_id or a segment_id")
        return self


class StatusChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_status: ReportStatus | None
    to_status: ReportStatus
    note: str | None
    changed_at: datetime


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category: ReportCategory
    description: str
    location_id: str | None
    segment_id: str | None
    status: ReportStatus
    reporter_id: int | None
    created_at: datetime
    reviewed_at: datetime | None
    review_note: str | None


class ReportDetail(ReportOut):
    history: list[StatusChangeOut]


class ApproveRequest(RequestModel):
    note: str | None = Field(default=None, max_length=500)
    closure_reason: str | None = Field(default=None, min_length=3, max_length=500)
    """Shown to users; defaults to the report's description."""
    starts_at: datetime | None = None
    """Defaults to now."""
    ends_at: datetime | None = None
    """Leave empty for a closure that lasts until the report is resolved."""


class ReviewNote(RequestModel):
    note: str | None = Field(default=None, max_length=500)


class ClosureCreate(RequestModel):
    segment_id: str = Field(max_length=64, pattern=r"^[\w:-]+:\d+$")
    reason: str = Field(min_length=3, max_length=500)
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class ClosureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    segment_id: str
    reason: str
    starts_at: datetime
    ends_at: datetime | None
    report_id: int | None
    approved_at: datetime
    lifted_at: datetime | None


class ActiveClosureOut(BaseModel):
    """Public view of a closure, with the segment's geometry for drawing on the map."""

    id: int
    segment_id: str
    reason: str
    starts_at: datetime
    ends_at: datetime | None
    coordinates: list[LatLngOut]
