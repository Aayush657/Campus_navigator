from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.routing.restrictions import ModeId
from app.routing.route_generator import Algorithm
from app.schemas.common import LatLngOut, RequestModel
from app.schemas.locations import LocationRef


class RouteRequest(RequestModel):
    source_id: str = Field(min_length=1, max_length=64, examples=["w1028320602"])
    destination_id: str = Field(min_length=1, max_length=64, examples=["s:mx1uf532"])
    transport_mode: ModeId = ModeId.WALK
    algorithm: Algorithm = Algorithm.DIJKSTRA
    alternatives: int = Field(default=1, ge=0, description="How many alternative routes to look for.")

    @model_validator(mode="after")
    def _distinct(self) -> RouteRequest:
        if self.source_id == self.destination_id:
            raise ValueError("source_id and destination_id must be different")
        return self


class ConnectorOut(BaseModel):
    start: LatLngOut
    end: LatLngOut
    length_m: float


class StepOut(BaseModel):
    kind: Literal["start", "turn", "pass", "arrive"]
    text: str
    at: LatLngOut
    distance_m: float
    place_id: str | None
    estimated: bool
    turn: str | None


class LandmarkOut(BaseModel):
    location_id: str
    name: str
    side: Literal["left", "right"]
    distance_m: float


class RouteOption(BaseModel):
    coordinates: list[LatLngOut]
    """Full polyline: start connector, path, end connector."""
    nodes: list[str]
    segments: list[str]
    """Path segment ids ("wayId:n") in travel order; use these to report a problem on the route."""
    distance_m: float
    estimated_distance_m: float
    """Part of the distance that is a straight-line guess between a building and the nearest path."""
    duration_s: float
    start_connector: ConnectorOut
    end_connector: ConnectorOut
    steps: list[StepOut]
    landmarks: list[LandmarkOut]


class RouteMeta(BaseModel):
    closures_applied: int
    """Closed path segments in force when this route was computed."""
    nodes_settled: int
    """Nodes the search algorithm finalised, summed over every search for this request."""
    compute_ms: float
    speed_kmh: float


class RouteResponse(BaseModel):
    id: uuid.UUID
    created_at: datetime
    source: LocationRef
    destination: LocationRef
    transport_mode: ModeId
    algorithm: Algorithm
    route: RouteOption
    alternatives: list[RouteOption]
    meta: RouteMeta
