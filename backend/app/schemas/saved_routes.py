from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.routing.restrictions import ModeId
from app.routing.route_generator import Algorithm
from app.schemas.common import RequestModel
from app.schemas.routes import RouteOption


class SavedRouteCreate(RequestModel):
    name: str = Field(min_length=1, max_length=80)
    source_id: str = Field(min_length=1, max_length=64)
    destination_id: str = Field(min_length=1, max_length=64)
    transport_mode: ModeId = ModeId.WALK
    algorithm: Algorithm = Algorithm.DIJKSTRA


class SavedRouteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    source_id: str
    destination_id: str
    transport_mode: ModeId
    algorithm: Algorithm
    distance_m: float
    created_at: datetime


class SavedRouteDetail(SavedRouteOut):
    current_route: RouteOption | None
    """The route recomputed now, with today's closures. None if it can no longer be routed."""
    current_error: str | None
    changed_since_saved: bool
    """True when the current distance differs from the saved one by more than a metre."""
