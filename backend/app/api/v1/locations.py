from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import NetworkDep
from app.core.errors import NotFoundError
from app.routing.search import normalise, search_places
from app.schemas.common import Page
from app.schemas.locations import LocationOut

router = APIRouter(prefix="/locations", tags=["locations"])


@router.get("", summary="List campus locations")
def list_locations(
    net: NetworkDep,
    q: Annotated[str | None, Query(max_length=100, description="Filter by name (substring)")] = None,
    category: Annotated[str | None, Query(max_length=32)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[LocationOut]:
    places = sorted(net.places, key=lambda p: p.name.casefold())
    if category:
        places = [p for p in places if p.category == category]
    if q and (needle := normalise(q)):
        places = [p for p in places if needle in normalise(p.name)]
    page = places[offset : offset + limit]
    return Page(items=[LocationOut.of(p) for p in page], total=len(places), limit=limit, offset=offset)


# Declared before /{location_id}, otherwise "search" would be taken as an id.
@router.get("/search", summary="Ranked search, as used by the place picker")
def search(
    net: NetworkDep,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=50)] = 8,
) -> list[LocationOut]:
    return [LocationOut.of(p) for p in search_places(net.places, q, limit)]


@router.get("/{location_id}", summary="One location")
def get_location(location_id: str, net: NetworkDep) -> LocationOut:
    place = net.place_by_id.get(location_id)
    if place is None:
        raise NotFoundError(f"Unknown location '{location_id}'.", code="location_not_found")
    return LocationOut.of(place)
