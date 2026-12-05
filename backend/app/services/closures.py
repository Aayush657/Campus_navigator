"""Dynamic path closures: the bridge between the database and the routing engine."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.models import EdgeClosure, User
from app.routing.models import Network
from app.schemas.reports import ActiveClosureOut


def utcnow() -> datetime:
    return datetime.now(UTC)


def _active_filter(now: datetime):  # type: ignore[no-untyped-def]
    return (
        EdgeClosure.lifted_at.is_(None),
        EdgeClosure.starts_at <= now,
        or_(EdgeClosure.ends_at.is_(None), EdgeClosure.ends_at > now),
    )


def active_closed_segments(db: Session, now: datetime | None = None) -> frozenset[str]:
    """Segment ids closed right now. Called on every route request.

    Reading this per request (one small indexed query) instead of caching it in memory means:
    expired closures stop applying on their own, every worker process sees the same state, and a
    request can never observe a half-applied update. The graph itself is never modified.
    """
    rows = db.scalars(select(EdgeClosure.segment_id).where(*_active_filter(now or utcnow())))
    return frozenset(rows)


def list_active(db: Session, net: Network) -> list[ActiveClosureOut]:
    closures = db.scalars(select(EdgeClosure).where(*_active_filter(utcnow())).order_by(EdgeClosure.id))
    return [
        ActiveClosureOut(
            id=c.id,
            segment_id=c.segment_id,
            reason=c.reason,
            starts_at=c.starts_at,
            ends_at=c.ends_at,
            coordinates=segment_coordinates(net, c.segment_id),
        )
        for c in closures
    ]


def segment_coordinates(net: Network, segment_id: str) -> list[tuple[float, float]]:
    """Polyline of a segment's forward pieces (a surveyed path may have split it)."""
    pieces = [e for edges in net.adj.values() for e in edges if e.id == f"{segment_id}:f"]
    if not pieces:
        return []
    # Pieces chain from the segment's first node to its last; walk them in order.
    by_start = {e.from_node: e for e in pieces}
    ends = {e.to_node for e in pieces}
    node = next(e.from_node for e in pieces if e.from_node not in ends)
    coords = [net.coords[node]]
    while node in by_start:
        node = by_start[node].to_node
        coords.append(net.coords[node])
    return coords


def validate_window(starts_at: datetime | None, ends_at: datetime | None) -> tuple[datetime, datetime | None]:
    start = starts_at or utcnow()
    if start.tzinfo is None or (ends_at is not None and ends_at.tzinfo is None):
        raise UnprocessableError("Times must include a timezone, e.g. 2026-12-01T09:00:00+05:30.")
    if ends_at is not None and ends_at <= start:
        raise UnprocessableError("ends_at must be after starts_at.")
    if ends_at is not None and ends_at <= utcnow():
        raise UnprocessableError("ends_at is in the past, so the closure would never apply.")
    return start, ends_at


def create_closure(
    db: Session,
    net: Network,
    admin: User,
    segment_id: str,
    reason: str,
    starts_at: datetime | None,
    ends_at: datetime | None,
    report_id: int | None = None,
) -> EdgeClosure:
    """Adds the closure to the session; the caller commits (so a report approval and its closure
    are written in one transaction)."""
    if segment_id not in net.segments:
        raise NotFoundError(f"Path segment {segment_id} does not exist.", code="segment_not_found")
    start, end = validate_window(starts_at, ends_at)
    closure = EdgeClosure(
        segment_id=segment_id,
        reason=reason,
        starts_at=start,
        ends_at=end,
        report_id=report_id,
        approved_by_id=admin.id,
        approved_at=utcnow(),
    )
    db.add(closure)
    return closure


def lift_closure(db: Session, admin: User, closure_id: int) -> EdgeClosure:
    closure = db.get(EdgeClosure, closure_id, with_for_update=True)
    if closure is None:
        raise NotFoundError("Closure not found.")
    if closure.lifted_at is not None:
        raise ConflictError("This closure has already been lifted.")
    closure.lifted_at = utcnow()
    closure.lifted_by_id = admin.id
    db.commit()
    return closure


def list_all(db: Session, active_only: bool) -> list[EdgeClosure]:
    query = select(EdgeClosure).order_by(EdgeClosure.id.desc())
    if active_only:
        query = query.where(*_active_filter(utcnow()))
    return list(db.scalars(query))
