from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import DB, CurrentUser, RoutingDep
from app.schemas.common import Page
from app.schemas.saved_routes import SavedRouteCreate, SavedRouteDetail, SavedRouteOut
from app.services import saved_routes as service

router = APIRouter(prefix="/saved-routes", tags=["saved routes"])


@router.post("", status_code=status.HTTP_201_CREATED, summary="Save a trip")
def create(data: SavedRouteCreate, db: DB, routing: RoutingDep, user: CurrentUser) -> SavedRouteOut:
    return SavedRouteOut.model_validate(service.create(db, routing, user, data))


@router.get("", summary="Your saved trips")
def list_saved(
    db: DB,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[SavedRouteOut]:
    rows, total = service.list_for(db, user, limit, offset)
    return Page(
        items=[SavedRouteOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get("/{saved_id}", summary="A saved trip, with its route as it is now")
def get_saved(saved_id: int, db: DB, routing: RoutingDep, user: CurrentUser) -> SavedRouteDetail:
    return service.detail(db, routing, service.get_owned(db, user, saved_id))


@router.delete("/{saved_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a saved trip")
def delete(saved_id: int, db: DB, user: CurrentUser) -> Response:
    service.delete(db, user, saved_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
