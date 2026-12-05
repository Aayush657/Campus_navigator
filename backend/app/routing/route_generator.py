"""Turns "from place A to place B by mode M" into routes on the graph.

Port of src/lib/router.ts, with two additions: a choice of search algorithm, and up to
`max_alternatives` alternative routes instead of exactly one.

Places are not graph nodes. Each place is anchored to nearby usable nodes by a short straight
"connector" (marked estimated), every anchor pair is searched, and the cheapest total wins.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum

from app.routing.astar import astar
from app.routing.dijkstra import CostFn, PathResult, dijkstra
from app.routing.geo import LatLng, haversine, point_to_ring
from app.routing.models import Edge, Network, Place
from app.routing.restrictions import CostModel, ModeConfig, travel_seconds


@dataclass(frozen=True)
class RoutingConfig:
    max_snap_metres: float = 150
    """A place further than this from any usable path is unreachable in that mode."""
    anchor_slack_metres: float = 20
    """Besides the nearest path, also try other paths up to this much further away..."""
    anchor_choices: int = 3
    """...one point per path, at most this many in all."""
    max_guess_share: float = 0.5
    """Cycle/skate routes are refused when more than this share is straight-line guess."""
    alternative_penalty: float = 3
    """Cost multiplier on already-used segments when searching for an alternative."""
    alternative_max_stretch: float = 1.5
    """An alternative is offered only if at most this much longer than the primary route..."""
    alternative_max_overlap: float = 0.6
    """...and it shares at most this fraction of the length of every route already offered."""


ROUTING = RoutingConfig()


class Algorithm(StrEnum):
    DIJKSTRA = "dijkstra"
    ASTAR = "astar"


class RouteFailure(StrEnum):
    SAME = "same_location"
    NO_ACCESS = "no_access"
    UNREACHABLE = "unreachable"
    GUESS = "mostly_estimated"


@dataclass(frozen=True, slots=True)
class Connector:
    """The estimated straight link between a place and the network."""

    start: LatLng
    end: LatLng
    length: float


@dataclass(frozen=True, slots=True)
class Route:
    place_from: Place
    place_to: Place
    mode: ModeConfig
    nodes: tuple[str, ...]
    edges: tuple[Edge, ...]
    path: tuple[LatLng, ...]
    """Full polyline: start connector, network path, end connector."""
    start_connector: Connector
    end_connector: Connector
    distance: float
    """Physical metres, connectors included. Computed from lengths, never from routing cost."""
    estimated_distance: float
    """Metres on connectors and hand-added edges, i.e. not verified by OpenStreetMap."""
    seconds: float
    cost: float
    settled: int

    @property
    def segments(self) -> list[str]:
        return list(dict.fromkeys(e.segment for e in self.edges))


@dataclass(frozen=True, slots=True)
class RouteResult:
    route: Route
    alternatives: tuple[Route, ...]
    settled_total: int
    """Nodes settled across every search made for this request (all anchor pairs + alternatives)."""


class RoutingError(Exception):
    def __init__(self, reason: RouteFailure, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


# ---------------------------------------------------------------- connected component


def _reach(start: str, nxt: Callable[[str], Iterable[str]]) -> dict[str, None]:
    """Iterative DFS. Returns an insertion-ordered set (dict) in discovery order, like a JS Set."""
    seen: dict[str, None] = {start: None}
    stack = [start]
    while stack:
        for n in nxt(stack.pop()):
            if n not in seen:
                seen[n] = None
                stack.append(n)
    return seen


def main_component(net: Network, costs: CostModel) -> dict[str, None]:
    """Nodes of the largest connected part of the network usable under these costs.

    For modes that obey one-way roads it is the strongly connected core: nodes you can both
    reach and leave. Cached per (mode, closures); the graph itself is never modified.
    """
    key = ("component", costs.mode.id, costs.closed_segments)
    cached: dict[str, None] | None = net.cache.get(key)
    if cached is not None:
        return cached

    # Treat an edge usable in either direction as a link, so one-way roads do not split the network.
    links: dict[str, list[str]] = {}
    for edges in net.adj.values():
        for e in edges:
            if costs.cost(e) is None:
                continue
            links.setdefault(e.from_node, []).append(e.to_node)
            links.setdefault(e.to_node, []).append(e.from_node)
    best: dict[str, None] = {}
    seen: set[str] = set()
    for s in links:
        if s in seen:
            continue
        comp = _reach(s, lambda n: links[n])
        seen.update(comp)
        if len(comp) > len(best):
            best = comp

    if costs.mode.obeys_oneway:

        def out(n: str) -> list[str]:
            return [e.to_node for e in net.adj.get(n, ()) if costs.cost(e) is not None]

        into: dict[str, list[str]] = {}
        for n in best:
            for m in out(n):
                into.setdefault(m, []).append(n)
        # If a strongly connected core holds more than half the nodes it is the unique largest,
        # so the first seed that finds such a core has found it.
        for seed in best:
            fwd = _reach(seed, out)
            core = {n: None for n in _reach(seed, lambda n: into.get(n, [])) if n in fwd}
            if len(core) * 2 > len(best):
                best = core
                break

    _remember(net, key, best)
    return best


def _remember(net: Network, key: tuple[object, ...], value: object) -> None:
    if len(net.cache) > 2048:  # bound memory if many different closure sets come and go
        net.cache.clear()
    net.cache[key] = value


# ---------------------------------------------------------------- anchoring places


@dataclass(frozen=True, slots=True)
class Anchor:
    node: str
    connector: Connector


def _nearest_nodes(
    net: Network,
    costs: CostModel,
    probe: Callable[[LatLng], tuple[float, LatLng]],
    cfg: RoutingConfig,
    slack: float = 0,
    limit: int = 1,
) -> list[Anchor]:
    """The nearest usable node, then the nearest node of each other path within `slack` metres of it."""
    candidates: list[Anchor] = []
    for node_id in main_component(net, costs):
        p = net.coords[node_id]
        d, at = probe(p)
        if d <= cfg.max_snap_metres:
            candidates.append(Anchor(node_id, Connector(start=at, end=p, length=d)))
    candidates.sort(key=lambda a: a.connector.length)  # stable, as in JS
    picked: list[Anchor] = []
    ways: set[str] = set()
    for a in candidates:
        if len(picked) >= limit or (picked and a.connector.length > picked[0].connector.length + slack):
            break
        own = [e.way_id for e in net.adj.get(a.node, ())]
        if all(w in ways for w in own):
            continue
        ways.update(own)
        picked.append(a)
    return picked


def anchors(net: Network, place: Place, costs: CostModel, cfg: RoutingConfig = ROUTING) -> list[Anchor]:
    """One link per surveyed entrance, or else links from the nearest point of the place's
    outline (its centre if it has none) to the few nearest paths. Cached per (place, mode, closures)."""
    key = ("anchors", place.id, costs.mode.id, costs.closed_segments, cfg)
    cached: list[Anchor] | None = net.cache.get(key)
    if cached is None:
        cached = _anchors(net, place, costs, cfg)
        _remember(net, key, cached)
    return cached


def _anchors(net: Network, place: Place, costs: CostModel, cfg: RoutingConfig) -> list[Anchor]:
    if place.entrances:
        found: list[Anchor] = []
        for door in place.entrances:

            def door_probe(p: LatLng, door: LatLng = door) -> tuple[float, LatLng]:
                return haversine(p, door), door

            found += _nearest_nodes(net, costs, door_probe, cfg)
        return found

    centre = place.point

    def probe(p: LatLng) -> tuple[float, LatLng]:
        d, at = haversine(p, centre), centre
        for ring in place.rings:
            ring_d, ring_point = point_to_ring(p, list(ring))
            if ring_d < d:
                d, at = ring_d, (p if ring_d == 0 else ring_point)
        return d, at

    return _nearest_nodes(net, costs, probe, cfg, cfg.anchor_slack_metres, cfg.anchor_choices)


# ---------------------------------------------------------------- routes


def _search(
    net: Network, costs: CostModel, algorithm: Algorithm
) -> Callable[[str, str, CostFn], PathResult | None]:
    if algorithm is Algorithm.ASTAR:
        factor = costs.mode.min_cost_factor
        return lambda s, t, c: astar(net.adj, net.coords, s, t, c, factor)
    return lambda s, t, c: dijkstra(net.adj, s, t, c)


def _build_route(
    net: Network, a: Place, b: Place, costs: CostModel, s: Connector, t: Connector, p: PathResult
) -> Route:
    network_length = sum(e.length for e in p.edges)
    distance = s.length + network_length + t.length
    estimated = s.length + t.length + sum(e.length for e in p.edges if e.estimated)
    return Route(
        place_from=a,
        place_to=b,
        mode=costs.mode,
        nodes=p.nodes,
        edges=p.edges,
        path=(s.start, *(net.coords[n] for n in p.nodes), t.start),
        start_connector=s,
        end_connector=Connector(start=t.end, end=t.start, length=t.length),
        distance=distance,
        estimated_distance=estimated,
        seconds=travel_seconds(distance, costs.mode),
        cost=p.cost,
        settled=p.settled,
    )


def _shared_length(route_edges: Iterable[Edge], segments: set[str]) -> float:
    return sum(e.length for e in route_edges if e.segment in segments)


def find_route(
    net: Network,
    from_id: str,
    to_id: str,
    mode: ModeConfig,
    *,
    algorithm: Algorithm = Algorithm.DIJKSTRA,
    max_alternatives: int = 1,
    closed_segments: frozenset[str] = frozenset(),
    cfg: RoutingConfig = ROUTING,
) -> RouteResult:
    """Shortest suitable route plus up to max_alternatives meaningfully different ones.

    Raises KeyError for unknown place ids and RoutingError when no acceptable route exists.
    """
    start, end = net.place_by_id[from_id], net.place_by_id[to_id]
    if start.id == end.id:
        raise RoutingError(RouteFailure.SAME, "Start and destination are the same place.")
    costs = CostModel(mode, closed_segments)
    label = mode.label.lower()

    starts, ends = anchors(net, start, costs, cfg), anchors(net, end, costs, cfg)
    if not starts or not ends:
        which = start.name if not starts else end.name
        raise RoutingError(RouteFailure.NO_ACCESS, f"{which} is not near any path usable for {label}.")

    search = _search(net, costs, algorithm)
    settled_total = 0
    # Try every anchor pair (a handful at most) and keep the cheapest, connectors included.
    pick: tuple[Anchor, Anchor, PathResult, float] | None = None
    for a in starts:
        for b in ends:
            best = search(a.node, b.node, costs.cost)
            if best is None:
                continue
            settled_total += best.settled
            total = best.cost + a.connector.length + b.connector.length
            if pick is None or total < pick[3]:
                pick = (a, b, best, total)
    if pick is None:
        raise RoutingError(RouteFailure.UNREACHABLE, f"No {label} route connects these places.")
    a, b, best, _ = pick
    route = _build_route(net, start, end, costs, a.connector, b.connector, best)
    if mode.id != "walk" and route.estimated_distance > route.distance * cfg.max_guess_share:
        raise RoutingError(RouteFailure.GUESS, f"There's no proper {label} path between these places.")

    alternatives, settled_alt = _alternatives(
        net, start, end, costs, a, b, route, search, max_alternatives, cfg
    )
    return RouteResult(
        route=route, alternatives=tuple(alternatives), settled_total=settled_total + settled_alt
    )


def _alternatives(
    net: Network,
    start: Place,
    end: Place,
    costs: CostModel,
    a: Anchor,
    b: Anchor,
    primary: Route,
    search: Callable[[str, str, CostFn], PathResult | None],
    limit: int,
    cfg: RoutingConfig,
) -> tuple[list[Route], int]:
    """Penalty method, generalised to several alternatives.

    Make every segment already offered `alternative_penalty` times as expensive and search again.
    Keep the result only if it is not much longer than the primary route and overlaps every
    route already offered by at most `alternative_max_overlap` of that route's length.
    With limit=1 this is exactly the frontend's behaviour.
    """
    if not primary.edges or limit <= 0:
        return [], 0
    offered = [primary]
    used = set(primary.segments)
    found: list[Route] = []
    settled = 0
    while len(found) < limit:
        penalised = frozenset(used)

        def penalised_cost(e: Edge, penalised: frozenset[str] = penalised) -> float | None:
            c = costs.cost(e)
            return None if c is None else c * cfg.alternative_penalty if e.segment in penalised else c

        path = search(a.node, b.node, penalised_cost)
        if path is None:
            break
        settled += path.settled
        alt = _build_route(net, start, end, costs, a.connector, b.connector, path)
        too_long = alt.distance > primary.distance * cfg.alternative_max_stretch
        too_similar = any(
            _shared_length(alt.edges, set(r.segments))
            > sum(e.length for e in r.edges) * cfg.alternative_max_overlap
            for r in offered
        )
        if too_long or too_similar:
            break  # the same penalties would give the same path again, so stop here
        found.append(alt)
        offered.append(alt)
        used.update(alt.segments)
    return found, settled
