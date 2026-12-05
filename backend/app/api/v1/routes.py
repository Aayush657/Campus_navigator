from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.api.deps import DB, OptionalUser, RoutingDep
from app.schemas.routes import RouteRequest, RouteResponse

router = APIRouter(prefix="/routes", tags=["routes"])


@router.post("", status_code=status.HTTP_201_CREATED, summary="Plan a route")
def create_route(req: RouteRequest, db: DB, routing: RoutingDep, user: OptionalUser) -> RouteResponse:
    """Computes the route with the closures in force now and stores it, so it can be fetched
    again by id. Signing in is optional. Errors: 404 unknown location; 422 invalid request or no
    acceptable route (`error.code` says why: no_access, unreachable, mostly_estimated)."""
    return routing.compute(db, req, user)


@router.get("/{route_id}", summary="A previously computed route")
def get_route(route_id: uuid.UUID, db: DB, routing: RoutingDep) -> RouteResponse:
    return routing.get(db, route_id)
