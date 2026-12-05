"""Immutable value types for the routing graph.

Everything here is frozen: the graph is built once at startup and shared by every request thread,
so nothing may change it afterwards. Dynamic restrictions (closures) are passed alongside the graph
instead of being written into it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from app.routing.geo import LatLng

Tags = Mapping[str, str]


@dataclass(frozen=True, slots=True)
class Place:
    """A selectable campus location (building, ground, gate...). Places are not graph nodes."""

    id: str
    name: str
    category: str
    lat: float
    lon: float
    rings: tuple[tuple[LatLng, ...], ...]
    """Building or area outlines; empty for point features."""
    source: str
    """OSM reference such as "way/123", "manual", or "survey"."""
    entrances: tuple[LatLng, ...] = ()
    """Surveyed door positions. When set, routes start and end only at these."""

    @property
    def point(self) -> LatLng:
        return (self.lat, self.lon)


@dataclass(frozen=True, slots=True)
class Edge:
    """One direction of travel along one segment of a way."""

    id: str
    """"wayId:n:f" or "wayId:n:b". Pieces of a segment split by a surveyed path share the id."""
    from_node: str
    to_node: str
    length: float
    """Physical length in metres (haversine). Never multiplied by a cost factor."""
    way_id: str
    tags: Tags
    estimated: bool
    """True for hand-added connections that are not in OpenStreetMap."""
    against_oneway: bool
    barrier: Tags | None = None
    """Tags of a gate at either end of the segment."""

    @property
    def segment(self) -> str:
        """ "wayId:n": the unit that survey verdicts and closures apply to (both directions)."""
        return self.id.rsplit(":", 1)[0]


@dataclass(frozen=True, slots=True)
class Network:
    """Adjacency-list graph plus the place index.

    adj maps every node id to its outgoing edges; dict insertion order matches the frontend's
    Map insertion order, which keeps tie-breaking identical between the two engines.
    """

    coords: Mapping[str, LatLng]
    adj: Mapping[str, tuple[Edge, ...]]
    places: tuple[Place, ...]
    place_by_id: Mapping[str, Place]
    segments: frozenset[str]
    """Every segment id in the graph, for validating closures and reports."""
    shapes_count: int = 0
    cache: dict[Any, Any] = field(default_factory=dict, compare=False, repr=False)
    """Derived data (main component, place anchors) per (mode, closures), filled lazily by the router.
    Values are computed from immutable inputs, so a race only means computing the same value twice."""

    @property
    def edge_count(self) -> int:
        return sum(len(edges) for edges in self.adj.values())
