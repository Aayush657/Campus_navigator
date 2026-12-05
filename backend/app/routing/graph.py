"""Builds the routing graph from the version-controlled campus data.

Port of src/lib/network.ts. Inputs are the same three JSON files the frontend reads:
  - campus.json  (generated from OpenStreetMap)
  - manual.json  (hand-added paths and places, flagged "estimated")
  - edits.json   (survey corrections: entrances, verdicts, new paths, moves, renames, hidden places)

Every pair of consecutive nodes on a way becomes two directed edges, one per direction, so that
one-way rules can be applied per mode at search time instead of being baked into the graph.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from app.routing.geo import LatLng, haversine, point_to_segment
from app.routing.models import Edge, Network, Place

JOIN_METRES = 0.5
"""A surveyed path point this close (metres) to a node or a path joins it there."""


class CampusDataError(ValueError):
    """The campus data files are inconsistent (e.g. a way references a node with no coordinates)."""


def js_key_order(obj: Mapping[str, Any]) -> list[str]:
    """Keys in the order JavaScript's Object.entries() returns them.

    JS lists "array index" keys (canonical integers below 2**32 - 1) first in ascending numeric order,
    then the remaining keys in insertion order. OSM node ids are mostly such integers, and the order
    decides which node a surveyed point joins when two are within JOIN_METRES, so we replicate it.
    """
    index_keys = [k for k in obj if k.isdigit() and str(int(k)) == k and int(k) < 2**32 - 1]
    index_set = set(index_keys)
    return sorted(index_keys, key=int) + [k for k in obj if k not in index_set]


def _latlng(p: Iterable[float]) -> LatLng:
    lat, lon = p
    return (float(lat), float(lon))


@dataclass
class _BuildWay:
    id: str
    nodes: list[str]
    tags: dict[str, str]
    estimated: bool
    splits: dict[int, list[tuple[str, float]]] = field(default_factory=dict)


def _survey_tags(edits: Mapping[str, Any], way_id: str, segment: int, tags: dict[str, str]) -> dict[str, str]:
    """Survey verdicts become "survey:cycle" / "survey:skate" tags; a segment key beats a whole-way key."""
    paths = edits.get("paths", {})
    verdict = {**paths.get(way_id, {}), **paths.get(f"{way_id}:{segment}", {})}
    if not verdict:
        return tags
    return {**tags, **{f"survey:{k}": v for k, v in verdict.items()}}


def _add_survey_ways(
    ways: list[_BuildWay], coords: dict[str, LatLng], drawn: list[Mapping[str, Any]]
) -> None:
    """Each surveyed point reuses an existing node, splits the path it sits on, or becomes a new node."""
    for d in drawn:
        node_ids: list[str] = []
        for k, raw in enumerate(d["points"]):
            pt = _latlng(raw)
            node_ids.append(_join_point(ways, coords, f"{d['id']}:{k}", pt))
        ways.append(_BuildWay(id=str(d["id"]), nodes=node_ids, tags=dict(d["tags"]), estimated=False))


def _join_point(ways: list[_BuildWay], coords: dict[str, LatLng], new_id: str, pt: LatLng) -> str:
    for node_id, c in coords.items():
        if haversine(c, pt) <= JOIN_METRES:
            return node_id
    coords[new_id] = pt
    for b in ways:
        for i in range(1, len(b.nodes)):
            hit = point_to_segment(pt, coords[b.nodes[i - 1]], coords[b.nodes[i]])
            if hit.distance <= JOIN_METRES:
                b.splits[i] = sorted([*b.splits.get(i, []), (new_id, hit.t)], key=lambda s: s[1])
                return new_id
    return new_id


def _place(raw: Mapping[str, Any]) -> Place:
    return Place(
        id=str(raw["id"]),
        name=str(raw["name"]),
        category=str(raw["category"]),
        lat=float(raw["lat"]),
        lon=float(raw["lon"]),
        rings=tuple(tuple(_latlng(p) for p in ring) for ring in raw.get("rings", [])),
        source=str(raw.get("osm", "")),
    )


def build_network(
    campus: Mapping[str, Any],
    manual: Mapping[str, Any] | None = None,
    edits: Mapping[str, Any] | None = None,
) -> Network:
    """Build the immutable routing graph. O(N + S) for N nodes and S segments, plus O(P x N) for
    the handful of surveyed points P that must be joined to the existing network."""
    manual = manual or {"nodes": {}, "ways": [], "places": []}
    edits = edits or {}

    merged_nodes = {**campus["nodes"], **manual.get("nodes", {})}
    coords: dict[str, LatLng] = {k: _latlng(merged_nodes[k]) for k in js_key_order(merged_nodes)}
    gates: Mapping[str, dict[str, str]] = campus.get("gates", {})

    ways = [
        _BuildWay(id=str(w["id"]), nodes=[str(n) for n in w["nodes"]], tags=dict(w["tags"]), estimated=est)
        for source, est in ((campus["ways"], False), (manual.get("ways", []), True))
        for w in source
    ]
    for w in ways:
        for n in w.nodes:
            if n not in coords:
                raise CampusDataError(f"Way {w.id} uses node {n} with no coordinates")
    _add_survey_ways(ways, coords, list(edits.get("newPaths", [])))

    adj: dict[str, list[Edge]] = {}

    def add(e: Edge) -> None:
        adj.setdefault(e.from_node, [])
        adj.setdefault(e.to_node, [])
        adj[e.from_node].append(e)

    segments: set[str] = set()
    for w in ways:
        # oneway=-1 means the allowed direction is against the order of the nodes.
        oneway = 1 if w.tags.get("oneway") == "yes" else -1 if w.tags.get("oneway") == "-1" else 0
        for i in range(1, len(w.nodes)):
            segments.add(f"{w.id}:{i}")
            tags = _survey_tags(edits, w.id, i, w.tags)
            # A drawn path joining mid-segment splits it; the pieces keep the segment's id and verdicts.
            chain = [w.nodes[i - 1], *(node for node, _ in w.splits.get(i, [])), w.nodes[i]]
            for k in range(1, len(chain)):
                a, b = chain[k - 1], chain[k]
                common: dict[str, Any] = {
                    "length": haversine(coords[a], coords[b]),
                    "way_id": w.id,
                    "tags": tags,
                    "estimated": w.estimated,
                    "barrier": gates.get(a) or gates.get(b),
                }
                add(Edge(id=f"{w.id}:{i}:f", from_node=a, to_node=b, against_oneway=oneway == -1, **common))
                add(Edge(id=f"{w.id}:{i}:b", from_node=b, to_node=a, against_oneway=oneway == 1, **common))

    hidden = set(edits.get("hidden", []))
    moved: Mapping[str, list[float]] = edits.get("moved", {})
    renamed: Mapping[str, str] = edits.get("renamed", {})
    entrances: Mapping[str, list[list[float]]] = edits.get("entrances", {})
    places: list[Place] = []
    for raw in [*campus["places"], *manual.get("places", []), *edits.get("places", [])]:
        p = _place(raw)
        if p.id in hidden:
            continue
        changes: dict[str, Any] = {}
        if p.id in moved:
            # A moved place drops its OSM outline, so routes use the new spot (or its doors).
            lat, lon = _latlng(moved[p.id])
            changes.update(lat=lat, lon=lon, rings=())
        if renamed.get(p.id):
            changes["name"] = renamed[p.id]
        if entrances.get(p.id):
            changes["entrances"] = tuple(_latlng(d) for d in entrances[p.id])
        places.append(replace(p, **changes) if changes else p)

    return Network(
        coords=coords,
        adj={k: tuple(v) for k, v in adj.items()},
        places=tuple(places),
        place_by_id={p.id: p for p in places},
        segments=frozenset(segments),
        shapes_count=len(campus.get("shapes", [])),
    )


def load_network(data_dir: Path) -> Network:
    """Read campus.json, manual.json and edits.json from data_dir and build the graph."""

    def read(name: str) -> Any:
        path = data_dir / name
        with path.open(encoding="utf-8") as f:
            return json.load(f)

    manual_path = data_dir / "manual.json"
    edits_path = data_dir / "edits.json"
    return build_network(
        read("campus.json"),
        read("manual.json") if manual_path.exists() else None,
        read("edits.json") if edits_path.exists() else None,
    )
