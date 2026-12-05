"""Routing service: validates a route request, applies closures, runs the engine, stores the result.

The HTTP layer only parses and returns; the engine (app/routing) knows nothing about HTTP or SQL.
This class is the glue between them.
"""

from __future__ import annotations

import time
import uuid

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import NotFoundError, UnprocessableError
from app.models import ComputedRoute, User
from app.routing.directions import build_directions
from app.routing.models import Network
from app.routing.restrictions import MODES, ModeId
from app.routing.route_generator import Algorithm, Route, RouteResult, RoutingError, find_route
from app.schemas.locations import LocationRef
from app.schemas.routes import (
    ConnectorOut,
    LandmarkOut,
    RouteMeta,
    RouteOption,
    RouteRequest,
    RouteResponse,
    StepOut,
)
from app.services.closures import active_closed_segments, utcnow


class RoutingService:
    def __init__(self, network: Network, settings: Settings) -> None:
        self.network = network
        self.settings = settings

    def _check_location(self, location_id: str, field: str) -> None:
        if location_id not in self.network.place_by_id:
            raise NotFoundError(
                f"Unknown location '{location_id}'.", code="location_not_found", details={"field": field}
            )

    def run(
        self,
        db: Session,
        source_id: str,
        destination_id: str,
        mode: ModeId,
        algorithm: Algorithm,
        alternatives: int,
    ) -> tuple[RouteResult, int, float]:
        """Validate, then route with the closures in force now. Returns (result, closures, milliseconds)."""
        self._check_location(source_id, "source_id")
        self._check_location(destination_id, "destination_id")
        if alternatives > self.settings.max_alternatives:
            raise UnprocessableError(
                f"At most {self.settings.max_alternatives} alternatives can be requested.",
                code="too_many_alternatives",
            )
        closed = active_closed_segments(db)
        started = time.perf_counter()
        try:
            result = find_route(
                self.network,
                source_id,
                destination_id,
                MODES[mode],
                algorithm=algorithm,
                max_alternatives=alternatives,
                closed_segments=closed,
            )
        except RoutingError as err:
            # A valid question with no acceptable answer: 422, with a reason the client can act on.
            raise UnprocessableError(err.message, code=err.reason.value) from err
        return result, len(closed), (time.perf_counter() - started) * 1000

    def compute(self, db: Session, req: RouteRequest, user: User | None) -> RouteResponse:
        result, closures, ms = self.run(
            db, req.source_id, req.destination_id, req.transport_mode, req.algorithm, req.alternatives
        )
        response = RouteResponse(
            id=uuid.uuid4(),
            created_at=utcnow(),
            source=self._ref(req.source_id),
            destination=self._ref(req.destination_id),
            transport_mode=req.transport_mode,
            algorithm=req.algorithm,
            route=self.option(result.route),
            alternatives=[self.option(r) for r in result.alternatives],
            meta=RouteMeta(
                closures_applied=closures,
                nodes_settled=result.settled_total,
                compute_ms=round(ms, 2),
                speed_kmh=MODES[req.transport_mode].speed_kmh,
            ),
        )
        db.add(
            ComputedRoute(
                id=response.id,
                user_id=user.id if user else None,
                source_id=req.source_id,
                destination_id=req.destination_id,
                transport_mode=req.transport_mode.value,
                algorithm=req.algorithm.value,
                distance_m=result.route.distance,
                result=response.model_dump(mode="json"),
                created_at=response.created_at,
            )
        )
        db.commit()
        return response

    def get(self, db: Session, route_id: uuid.UUID) -> RouteResponse:
        row = db.get(ComputedRoute, route_id)
        if row is None:
            raise NotFoundError("Route not found.", code="route_not_found")
        return RouteResponse.model_validate(row.result)

    def _ref(self, location_id: str) -> LocationRef:
        p = self.network.place_by_id[location_id]
        return LocationRef(id=p.id, name=p.name)

    def option(self, route: Route) -> RouteOption:
        """Engine Route -> API model. Distances are physical metres, never routing cost."""
        steps, landmarks = build_directions(route, self.network)
        return RouteOption(
            coordinates=list(route.path),
            nodes=list(route.nodes),
            segments=route.segments,
            distance_m=round(route.distance, 2),
            estimated_distance_m=round(route.estimated_distance, 2),
            duration_s=round(route.seconds, 1),
            start_connector=ConnectorOut(
                start=route.start_connector.start,
                end=route.start_connector.end,
                length_m=round(route.start_connector.length, 2),
            ),
            end_connector=ConnectorOut(
                start=route.end_connector.start,
                end=route.end_connector.end,
                length_m=round(route.end_connector.length, 2),
            ),
            steps=[
                StepOut(
                    kind=s.kind,
                    text=s.text,
                    at=s.at,
                    distance_m=round(s.distance, 2),
                    place_id=s.place_id,
                    estimated=s.estimated,
                    turn=s.turn,
                )
                for s in steps
            ],
            landmarks=[
                LandmarkOut(
                    location_id=lm.place.id,
                    name=lm.place.name,
                    side=lm.side,
                    distance_m=round(lm.distance, 2),
                )
                for lm in landmarks
            ],
        )
