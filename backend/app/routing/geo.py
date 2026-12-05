"""Geometry on a small area of the Earth: distances, bearings and point-to-segment tests.

Port of src/lib/geo.ts. Coordinates are (lat, lon) tuples in degrees.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

LatLng = tuple[float, float]

EARTH_RADIUS_M = 6371008.8  # mean Earth radius in metres (same constant as the frontend)


def js_round(x: float) -> int:
    """Math.round from JavaScript: halves round up. Python's round() rounds halves to even."""
    return math.floor(x + 0.5)


def haversine(a: LatLng, b: LatLng) -> float:
    """Great-circle distance in metres. This is a true metric, which A* relies on (triangle inequality)."""
    d_lat = math.radians(b[0] - a[0])
    d_lon = math.radians(b[1] - a[1])
    h = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(d_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def bearing(a: LatLng, b: LatLng) -> float:
    """Initial compass bearing from a to b, 0-360 degrees clockwise from north."""
    lat_a, lat_b = math.radians(a[0]), math.radians(b[0])
    d_lon = math.radians(b[1] - a[1])
    y = math.sin(d_lon) * math.cos(lat_b)
    x = math.cos(lat_a) * math.sin(lat_b) - math.sin(lat_a) * math.cos(lat_b) * math.cos(d_lon)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def turn_angle(in_bearing: float, out_bearing: float) -> float:
    """Signed turn in degrees, -180..180; positive is a right turn."""
    return ((out_bearing - in_bearing + 540) % 360) - 180


_COMPASS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")


def compass(b: float) -> str:
    return _COMPASS[js_round(b / 45) % 8]


def _to_xy(p: LatLng, lat0: float) -> tuple[float, float]:
    # Flat local projection: accurate to well under 1% over a campus.
    return (
        math.radians(p[1]) * EARTH_RADIUS_M * math.cos(math.radians(lat0)),
        math.radians(p[0]) * EARTH_RADIUS_M,
    )


@dataclass(frozen=True, slots=True)
class SegmentHit:
    distance: float
    t: float
    """0..1 position of the closest point along the segment."""
    point: LatLng
    side: float
    """Positive when p lies to the right of the direction a -> b."""


def point_to_segment(p: LatLng, a: LatLng, b: LatLng) -> SegmentHit:
    lat0 = a[0]
    px, py = _to_xy(p, lat0)
    ax, ay = _to_xy(a, lat0)
    bx, by = _to_xy(b, lat0)
    dx, dy = bx - ax, by - ay
    len2 = dx * dx + dy * dy
    t = 0.0 if len2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len2))
    cx, cy = ax + t * dx, ay + t * dy
    return SegmentHit(
        distance=math.hypot(px - cx, py - cy),
        t=t,
        point=(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])),
        side=-(dx * (py - ay) - dy * (px - ax)),
    )


def inside_ring(p: LatLng, ring: list[LatLng]) -> bool:
    """Ray-casting point-in-polygon test."""
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        yi, xi = ring[i]
        yj, xj = ring[j]
        if (yi > p[0]) != (yj > p[0]) and p[1] < ((xj - xi) * (p[0] - yi)) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def point_to_ring(p: LatLng, ring: list[LatLng]) -> tuple[float, LatLng]:
    """Distance in metres from p to a polygon outline (0 when inside), and the nearest point on it."""
    best_d, best_point = math.inf, p
    for i in range(1, len(ring)):
        hit = point_to_segment(p, ring[i - 1], ring[i])
        if hit.distance < best_d:
            best_d, best_point = hit.distance, hit.point
    return (0.0, best_point) if inside_ring(p, ring) else (best_d, best_point)
