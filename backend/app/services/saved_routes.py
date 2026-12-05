from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import SavedRoute, User
from app.routing.restrictions import ModeId
from app.routing.route_generator import Algorithm
from app.schemas.saved_routes import SavedRouteCreate, SavedRouteDetail, SavedRouteOut
from app.services.routing import RoutingService


def create(db: Session, routing: RoutingService, user: User, data: SavedRouteCreate) -> SavedRoute:
    # Route it first: a trip that cannot be routed is not worth saving, and we keep its distance.
    result, _, _ = routing.run(
        db, data.source_id, data.destination_id, data.transport_mode, data.algorithm, 0
    )
    saved = SavedRoute(
        user_id=user.id,
        name=data.name,
        source_id=data.source_id,
        destination_id=data.destination_id,
        transport_mode=data.transport_mode.value,
        algorithm=data.algorithm.value,
        distance_m=round(result.route.distance, 2),
    )
    db.add(saved)
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        raise ConflictError("You already have a saved route with this name.", code="duplicate_name") from err
    return saved


def list_for(db: Session, user: User, limit: int, offset: int) -> tuple[list[SavedRoute], int]:
    owned = SavedRoute.user_id == user.id
    total = db.scalar(select(func.count()).select_from(SavedRoute).where(owned)) or 0
    rows = db.scalars(
        select(SavedRoute).where(owned).order_by(SavedRoute.id.desc()).limit(limit).offset(offset)
    )
    return list(rows), total


def get_owned(db: Session, user: User, saved_id: int) -> SavedRoute:
    # The ownership check is part of the query. Someone else's route gives 404, not 403,
    # so the API does not even confirm that the id exists.
    saved = db.scalar(select(SavedRoute).where(SavedRoute.id == saved_id, SavedRoute.user_id == user.id))
    if saved is None:
        raise NotFoundError("Saved route not found.")
    return saved


def detail(db: Session, routing: RoutingService, saved: SavedRoute) -> SavedRouteDetail:
    """The saved trip plus its route as it is today (closures may have changed it)."""
    base = SavedRouteOut.model_validate(saved).model_dump()
    try:
        result, _, _ = routing.run(
            db,
            saved.source_id,
            saved.destination_id,
            ModeId(saved.transport_mode),
            Algorithm(saved.algorithm),
            0,
        )
    except AppError as err:
        return SavedRouteDetail(
            **base, current_route=None, current_error=err.message, changed_since_saved=True
        )
    option = routing.option(result.route)
    return SavedRouteDetail(
        **base,
        current_route=option,
        current_error=None,
        changed_since_saved=abs(option.distance_m - saved.distance_m) > 1,
    )


def delete(db: Session, user: User, saved_id: int) -> None:
    db.delete(get_owned(db, user, saved_id))
    db.commit()
