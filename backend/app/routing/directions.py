"""Landmark-based, step-by-step directions built from a computed route.

Port of src/lib/instructions.ts. Nothing is written per route: landmarks are real places from the
campus data that the route passes within `landmark_radius` metres, and turns are measured from
the geometry at junctions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from app.routing.geo import LatLng, bearing, compass, haversine, js_round, point_to_segment, turn_angle
from app.routing.models import Network, Place, Tags
from app.routing.route_generator import Route

LANDMARK_RADIUS = 30
"""A place whose outline or point is within this distance of the route counts as passed."""
TURN_LANDMARK_RADIUS = 45
"""A turn is described "near" a place within this distance of the turn."""
MIN_TURN_DEGREES = 35
"""Direction changes smaller than this at a junction are not mentioned."""
MIN_CONNECTOR_METRES = 8
"""Connectors shorter than this are not worth a sentence."""
MERGE_TURNS_METRES = 20
"""Turns closer together than this are merged ("turn right, then left")."""

StepKind = Literal["start", "turn", "pass", "arrive"]
Turn = Literal["left", "right", "slight-left", "slight-right", "sharp-left", "sharp-right"]


@dataclass(slots=True)
class Step:
    kind: StepKind
    text: str
    at: LatLng
    distance: float
    """Metres from the start of the route."""
    place_id: str | None = None
    estimated: bool = False
    """True when the step relies on an estimated (not OSM-verified) connection."""
    turn: Turn | None = None


@dataclass(frozen=True, slots=True)
class Landmark:
    place: Place
    distance: float
    side: Literal["left", "right"]
    at: LatLng


def describe_way(tags: Tags | None) -> str:
    if not tags:
        return "path"
    if tags.get("name"):
        return tags["name"]
    highway = tags.get("highway")
    if highway in ("footway", "pedestrian"):
        return "footpath"
    if highway == "cycleway":
        return "cycle path"
    if highway in ("path", "steps"):
        return str(highway)
    if highway == "service":
        service = tags.get("service")
        return {"parking_aisle": "parking lane", "driveway": "driveway"}.get(service or "", "campus road")
    return "road"


def format_distance(m: float) -> str:
    """Same rounding as the frontend: nearest 5 m below 1 km, else km with 2 decimals."""
    if m < 1000:
        return f"{js_round(m / 5) * 5 or js_round(m)} m"
    return f"{m / 1000:.2f} km"


@dataclass(frozen=True, slots=True)
class _Segment:
    a: LatLng
    b: LatLng
    start: float
    length: float


def _segments(route: Route, net: Network) -> list[_Segment]:
    segs: list[_Segment] = []
    start = 0.0
    pairs = [
        (route.start_connector.start, route.start_connector.end),
        *((net.coords[e.from_node], net.coords[e.to_node]) for e in route.edges),
        (route.end_connector.start, route.end_connector.end),
    ]
    for a, b in pairs:
        length = haversine(a, b)
        segs.append(_Segment(a, b, start, length))
        start += length
    return [s for s in segs if s.length > 0]


def find_landmarks(route: Route, net: Network) -> list[Landmark]:
    """Places within LANDMARK_RADIUS of the route, in the order they are passed."""
    segs = _segments(route, net)
    if not segs:
        return []
    # Exact pre-filter: a probe further than the radius from the route's bounding box cannot be within
    # the radius of any segment, so it can never be the closest hit of a place that qualifies.
    # The 10% margin covers the flat-projection error of point_to_segment.
    lat_margin = LANDMARK_RADIUS * 1.1 / 111_195
    lon_margin = lat_margin / math.cos(math.radians(segs[0].a[0]))
    lats = [x for s in segs for x in (s.a[0], s.b[0])]
    lons = [x for s in segs for x in (s.a[1], s.b[1])]
    lat_lo, lat_hi = min(lats) - lat_margin, max(lats) + lat_margin
    lon_lo, lon_hi = min(lons) - lon_margin, max(lons) + lon_margin

    found: list[Landmark] = []
    for place in net.places:
        if place.id in (route.place_from.id, route.place_to.id):
            continue
        probes = [
            p
            for p in (place.point, *(p for ring in place.rings for p in ring))
            if lat_lo <= p[0] <= lat_hi and lon_lo <= p[1] <= lon_hi
        ]
        best: tuple[float, float, LatLng, float] | None = None  # distance, position, point, side
        for s in segs:
            for p in probes:
                hit = point_to_segment(p, s.a, s.b)
                if best is None or hit.distance < best[0]:
                    side = point_to_segment(place.point, s.a, s.b).side
                    best = (hit.distance, s.start + hit.t * s.length, hit.point, side)
        if best is not None and best[0] <= LANDMARK_RADIUS:
            found.append(Landmark(place, best[1], "right" if best[3] >= 0 else "left", best[2]))
    return sorted(found, key=lambda lm: lm.distance)


_TURN_LABEL: dict[Turn, str] = {
    "left": "Turn left",
    "right": "Turn right",
    "slight-left": "Bear left",
    "slight-right": "Bear right",
    "sharp-left": "Turn sharply left",
    "sharp-right": "Turn sharply right",
}


def _turn_word(angle: float) -> Turn:
    side = "right" if angle > 0 else "left"
    a = abs(angle)
    if a < 60:
        return "slight-right" if side == "right" else "slight-left"
    if a > 140:
        return "sharp-right" if side == "right" else "sharp-left"
    return "right" if side == "right" else "left"


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def build_directions(route: Route, net: Network) -> tuple[list[Step], list[Landmark]]:
    landmarks = find_landmarks(route, net)
    events: list[Step] = []

    def nearest(p: LatLng) -> Place | None:
        best: tuple[Place, float] | None = None
        for lm in landmarks:
            d = haversine(p, lm.at)
            if d <= TURN_LANDMARK_RADIUS and (best is None or d < best[1]):
                best = (lm.place, d)
        return best[0] if best else None

    # Turns happen at junctions: route nodes where three or more path segments meet.
    along = route.start_connector.length
    for i, out_e in enumerate(route.edges):
        if i > 0:
            in_e = route.edges[i - 1]
            node = out_e.from_node
            degree = len({e.to_node for e in net.adj.get(node, ())})
            c = net.coords
            angle = turn_angle(bearing(c[in_e.from_node], c[node]), bearing(c[node], c[out_e.to_node]))
            if degree >= 3 and abs(angle) >= MIN_TURN_DEGREES:
                turn = _turn_word(angle)
                near = nearest(c[node])
                # Two turns a few metres apart (a jog in the road) read better as one instruction.
                prev = events.pop() if events and along - events[-1].distance < MERGE_TURNS_METRES else None
                if prev:
                    then = _TURN_LABEL[turn].lower().removeprefix("turn ")
                    label = f"{prev.text.split(' onto ')[0]}, then {then}"
                else:
                    label = _TURN_LABEL[turn]
                events.append(
                    Step(
                        kind="turn",
                        turn=turn,
                        at=prev.at if prev else c[node],
                        distance=prev.distance if prev else along,
                        place_id=near.id if near else (prev.place_id if prev else None),
                        estimated=out_e.estimated,
                        text=f"{label} onto the {describe_way(out_e.tags)}"
                        + (f" near {near.name}" if near else ""),
                    )
                )
        along += out_e.length

    for lm in landmarks:
        # Skip a "pass" that would repeat the landmark a nearby turn already names.
        if any(
            e.kind == "turn" and e.place_id == lm.place.id and abs(e.distance - lm.distance) < 40
            for e in events
        ):
            continue
        events.append(
            Step(
                kind="pass",
                at=lm.at,
                distance=lm.distance,
                place_id=lm.place.id,
                text=f"Pass {lm.place.name} on your {lm.side}",
            )
        )
    events.sort(key=lambda e: e.distance)

    first = route.edges[0] if route.edges else None
    head = (
        f" and head {compass(bearing(net.coords[first.from_node], net.coords[first.to_node]))}"
        f" along the {describe_way(first.tags)}"
        if first
        else ""
    )
    sc = route.start_connector
    long_start = sc.length >= MIN_CONNECTOR_METRES
    start_text = (
        f"Start at {route.place_from.name}, go about {format_distance(sc.length)} to the nearest "
        f"{describe_way(first.tags if first else None)}{head}"
        if long_start
        else f"Start at {route.place_from.name}{head}"
    )
    steps = [
        Step(
            kind="start",
            at=route.path[0],
            distance=0,
            place_id=route.place_from.id,
            estimated=long_start,
            text=start_text,
        )
    ]
    last = 0.0
    for e in events:
        gap = e.distance - last
        if gap >= 10:
            e.text = f"After {format_distance(gap)}, {_lower_first(e.text)}"
        steps.append(e)
        last = e.distance
    gap = route.distance - last
    arrive = f"After {format_distance(gap)}, arrive" if gap >= 10 else "Arrive"
    steps.append(
        Step(
            kind="arrive",
            at=route.path[-1],
            distance=route.distance,
            place_id=route.place_to.id,
            estimated=route.end_connector.length >= MIN_CONNECTOR_METRES,
            text=f"{arrive} at {route.place_to.name}",
        )
    )
    return steps, landmarks
