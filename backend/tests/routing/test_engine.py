"""Routing engine tests: algorithms, mode rules, anchoring, alternatives and closures.

Most cases mirror src/lib/routing.test.ts so both engines are held to the same behaviour.
"""

from __future__ import annotations

import math
import random
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.routing.astar import astar
from app.routing.dijkstra import dijkstra
from app.routing.geo import haversine
from app.routing.graph import build_network
from app.routing.models import Edge, Network
from app.routing.restrictions import MODES, CostModel, ModeId, edge_cost, travel_seconds
from app.routing.route_generator import Algorithm, RouteFailure, RoutingError, find_route

WALK, CYCLE, SKATE = MODES[ModeId.WALK], MODES[ModeId.CYCLE], MODES[ModeId.SKATE]


def place(pid: str, lat: float, lon: float, **extra: Any) -> dict[str, Any]:
    return {
        "id": pid,
        "name": pid,
        "category": "landmark",
        "lat": lat,
        "lon": lon,
        "rings": [],
        "osm": "test",
        **extra,
    }


# A-B-D is short but B-D is a no-bicycle footway; A-C-D is a longer road. X-Y is an island.
#   A ---- B ---- D
#    \           /
#     ---- C ----
TOY: dict[str, Any] = {
    "nodes": {
        "A": [0, 0],
        "B": [0, 0.001],
        "D": [0, 0.002],
        "C": [-0.001, 0.001],
        "X": [0.01, 0.01],
        "Y": [0.01, 0.011],
    },
    "gates": {},
    "ways": [
        {"id": 1, "nodes": ["A", "B"], "tags": {"highway": "service"}},
        {"id": 2, "nodes": ["B", "D"], "tags": {"highway": "footway", "bicycle": "no"}},
        {"id": 3, "nodes": ["A", "C", "D"], "tags": {"highway": "service"}},
        {"id": 4, "nodes": ["X", "Y"], "tags": {"highway": "footway"}},
    ],
    "places": [],
}
TOY_PLACES = [place("pA", 0, -0.00005), place("pD", 0, 0.00205), place("pX", 0.01, 0.00995)]


@pytest.fixture(scope="module")
def toy() -> Network:
    return build_network(TOY, {"nodes": {}, "ways": [], "places": TOY_PLACES})


def walk_cost(e: Edge) -> float | None:
    return edge_cost(e, WALK)


def edge_between(net: Network, a: str, b: str) -> Edge:
    return next(e for e in net.adj[a] if e.to_node == b)


# ---------------------------------------------------------------- Dijkstra


class TestDijkstra:
    def test_shortest_path_and_length(self, toy: Network) -> None:
        r = dijkstra(toy.adj, "A", "D", walk_cost)
        assert r is not None
        assert r.nodes == ("A", "B", "D")
        assert r.cost == pytest.approx(haversine((0, 0), (0, 0.002)), abs=1e-6)
        assert r.length == pytest.approx(r.cost)  # walking: cost equals physical length

    def test_source_equals_target(self, toy: Network) -> None:
        r = dijkstra(toy.adj, "A", "A", walk_cost)
        assert r is not None
        assert (r.nodes, r.edges, r.cost) == (("A",), (), 0)

    def test_unreachable_and_unknown_nodes(self, toy: Network) -> None:
        assert dijkstra(toy.adj, "A", "X", walk_cost) is None
        assert dijkstra(toy.adj, "A", "nope", walk_cost) is None

    def test_multiple_paths_picks_cheaper_under_cost(self, toy: Network) -> None:
        # Cycling cannot use B-D (bicycle=no), so it must take the longer A-C-D road.
        r = dijkstra(toy.adj, "A", "D", lambda e: edge_cost(e, CYCLE))
        assert r is not None
        assert r.nodes == ("A", "C", "D")

    def test_matches_bellman_ford_on_real_campus(self, campus_net: Network) -> None:
        """Independent reference: Bellman-Ford distances from one source to every node."""
        ids = list(campus_net.adj)
        src = ids[0]
        dist = dict.fromkeys(ids, math.inf)
        dist[src] = 0.0
        edges = [e for es in campus_net.adj.values() for e in es]
        for _ in range(len(ids)):
            changed = False
            for e in edges:
                c = edge_cost(e, CYCLE)
                if c is not None and dist[e.from_node] + c < dist[e.to_node]:
                    dist[e.to_node] = dist[e.from_node] + c
                    changed = True
            if not changed:
                break
        rng = random.Random(7)
        for target in rng.sample(ids, 60):
            r = dijkstra(campus_net.adj, src, target, lambda e: edge_cost(e, CYCLE))
            if math.isinf(dist[target]):
                assert r is None
            else:
                assert r is not None
                assert r.cost == pytest.approx(dist[target], abs=1e-6)


# ---------------------------------------------------------------- A*


class TestAStar:
    @pytest.mark.parametrize("mode_id", list(ModeId))
    def test_agrees_with_dijkstra_on_real_campus(self, campus_net: Network, mode_id: ModeId) -> None:
        mode = MODES[mode_id]
        ids = list(campus_net.adj)
        rng = random.Random(42)
        for _ in range(80):
            s, t = rng.choice(ids), rng.choice(ids)
            d = dijkstra(campus_net.adj, s, t, lambda e, m=mode: edge_cost(e, m))
            a = astar(
                campus_net.adj,
                campus_net.coords,
                s,
                t,
                lambda e, m=mode: edge_cost(e, m),
                mode.min_cost_factor,
            )
            assert (d is None) == (a is None)
            if d and a:
                assert a.cost == pytest.approx(d.cost, rel=1e-9, abs=1e-6)
                assert a.settled <= d.settled

    def test_settles_fewer_nodes_on_long_routes(self, campus_net: Network) -> None:
        ids = list(campus_net.adj)
        far = max(
            ((s, t) for s in ids[:40] for t in ids[-40:]),
            key=lambda p: haversine(campus_net.coords[p[0]], campus_net.coords[p[1]]),
        )
        d = dijkstra(campus_net.adj, *far, walk_cost)
        a = astar(campus_net.adj, campus_net.coords, *far, walk_cost, 1.0)
        assert d is not None and a is not None
        assert a.settled < d.settled

    def test_heuristic_is_admissible(self) -> None:
        # The cycling heuristic must be scaled by 0.9: a cycleway is cheaper than its length.
        assert CYCLE.min_cost_factor == pytest.approx(0.9)
        assert WALK.min_cost_factor == 1
        assert SKATE.min_cost_factor == 1

    def test_heuristic_is_consistent_on_every_campus_edge(self, campus_net: Network) -> None:
        """h(u) <= cost(u,v) + h(v) for every usable edge, towards a few targets."""
        for mode in MODES.values():
            for target in list(campus_net.adj)[::200]:
                goal = campus_net.coords[target]
                for edges in campus_net.adj.values():
                    for e in edges:
                        c = edge_cost(e, mode)
                        if c is None:
                            continue
                        hu = haversine(campus_net.coords[e.from_node], goal) * mode.min_cost_factor
                        hv = haversine(campus_net.coords[e.to_node], goal) * mode.min_cost_factor
                        assert hu <= c + hv + 1e-6


@st.composite
def random_graph(draw: st.DrawFn) -> dict[str, Any]:
    n = draw(st.integers(2, 12))
    nodes = {str(i): [draw(st.floats(0, 0.004)), draw(st.floats(0, 0.004))] for i in range(n)}
    pairs = draw(st.lists(st.tuples(st.integers(0, n - 1), st.integers(0, n - 1)), min_size=1, max_size=30))
    highway = st.sampled_from(["footway", "cycleway", "service", "path", "steps"])
    ways = [
        {
            "id": k,
            "nodes": [str(a), str(b)],
            "tags": {"highway": draw(highway), "oneway": draw(st.sampled_from(["no", "yes"]))},
        }
        for k, (a, b) in enumerate(pairs)
        if a != b
    ]
    return {"nodes": nodes, "gates": {}, "ways": ways, "places": []}


@settings(max_examples=150, deadline=None)
@given(random_graph(), st.sampled_from(list(ModeId)), st.data())
def test_property_astar_equals_dijkstra(graph: dict[str, Any], mode_id: ModeId, data: st.DataObject) -> None:
    """On arbitrary small graphs, A* (with the mode's scaled heuristic) finds the same optimal cost."""
    net = build_network(graph)
    if not net.adj:
        return
    ids = list(net.adj)
    s, t = data.draw(st.sampled_from(ids)), data.draw(st.sampled_from(ids))
    mode = MODES[mode_id]
    d = dijkstra(net.adj, s, t, lambda e: edge_cost(e, mode))
    a = astar(net.adj, net.coords, s, t, lambda e: edge_cost(e, mode), mode.min_cost_factor)
    assert (d is None) == (a is None)
    if d and a:
        assert a.cost == pytest.approx(d.cost, rel=1e-9, abs=1e-9)
        # Path consistency: the reported cost is the sum of its edges' costs.
        assert sum(edge_cost(e, mode) or 0 for e in a.edges) == pytest.approx(a.cost, abs=1e-9)


# ---------------------------------------------------------------- mode rules


class TestModes:
    def test_cyclists_avoid_bicycle_no_footway_walkers_use(self, toy: Network) -> None:
        bd = edge_between(toy, "B", "D")
        assert edge_cost(bd, WALK) == pytest.approx(bd.length)
        assert edge_cost(bd, CYCLE) is None

    def test_skateboards_refuse_steps_and_unpaved(self) -> None:
        net = build_network(
            {
                "nodes": {"a": [0, 0], "b": [0, 0.001], "c": [0, 0.002]},
                "gates": {},
                "ways": [
                    {"id": 1, "nodes": ["a", "b"], "tags": {"highway": "steps"}},
                    {"id": 2, "nodes": ["b", "c"], "tags": {"highway": "footway", "surface": "gravel"}},
                ],
                "places": [],
            }
        )
        steps, gravel = edge_between(net, "a", "b"), edge_between(net, "b", "c")
        assert edge_cost(steps, SKATE) is None
        assert edge_cost(gravel, SKATE) is None
        assert edge_cost(steps, CYCLE) is None
        assert edge_cost(steps, WALK) is not None

    def test_cyclists_obey_oneway_walkers_do_not(self) -> None:
        net = build_network(
            {
                "nodes": {"a": [0, 0], "b": [0, 0.001]},
                "gates": {},
                "ways": [{"id": 1, "nodes": ["a", "b"], "tags": {"highway": "service", "oneway": "yes"}}],
                "places": [],
            }
        )
        assert edge_cost(edge_between(net, "a", "b"), CYCLE) is not None
        assert edge_cost(edge_between(net, "b", "a"), CYCLE) is None
        assert edge_cost(edge_between(net, "b", "a"), WALK) is not None

    def test_oneway_minus_one_reverses_direction(self) -> None:
        net = build_network(
            {
                "nodes": {"a": [0, 0], "b": [0, 0.001]},
                "gates": {},
                "ways": [{"id": 1, "nodes": ["a", "b"], "tags": {"highway": "service", "oneway": "-1"}}],
                "places": [],
            }
        )
        assert edge_cost(edge_between(net, "a", "b"), CYCLE) is None
        assert edge_cost(edge_between(net, "b", "a"), CYCLE) is not None

    def test_specific_access_tag_beats_general(self) -> None:
        net = build_network(
            {
                "nodes": {"a": [0, 0], "b": [0, 0.001]},
                "gates": {},
                "ways": [
                    {
                        "id": 1,
                        "nodes": ["a", "b"],
                        "tags": {"highway": "service", "access": "private", "foot": "yes"},
                    }
                ],
                "places": [],
            }
        )
        e = edge_between(net, "a", "b")
        assert edge_cost(e, WALK) is not None
        assert edge_cost(e, CYCLE) is None

    def test_gate_barrier_blocks_mode(self) -> None:
        net = build_network(
            {
                "nodes": {"a": [0, 0], "b": [0, 0.001]},
                "gates": {"b": {"barrier": "gate", "bicycle": "no"}},
                "ways": [{"id": 1, "nodes": ["a", "b"], "tags": {"highway": "service"}}],
                "places": [],
            }
        )
        e = edge_between(net, "a", "b")
        assert edge_cost(e, CYCLE) is None
        assert edge_cost(e, WALK) is not None

    def test_cost_never_changes_physical_length(self, toy: Network) -> None:
        bd = edge_between(toy, "B", "D")
        cost = edge_cost(bd, SKATE)  # footway, unknown surface: factor 1.15
        assert cost == pytest.approx(bd.length * 1.15)
        assert bd.length == pytest.approx(haversine((0, 0.001), (0, 0.002)))

    def test_travel_time_from_speed(self) -> None:
        assert travel_seconds(1000, WALK) == pytest.approx(720)
        assert travel_seconds(1000, CYCLE) == pytest.approx(240)
        assert travel_seconds(1000, SKATE) == pytest.approx(360)


# ---------------------------------------------------------------- find_route


class TestFindRoute:
    def test_rejects_same_start_and_destination(self, toy: Network) -> None:
        with pytest.raises(RoutingError) as err:
            find_route(toy, "pA", "pA", WALK)
        assert err.value.reason is RouteFailure.SAME

    def test_unknown_place_raises_key_error(self, toy: Network) -> None:
        with pytest.raises(KeyError):
            find_route(toy, "pA", "nope", WALK)

    def test_island_place_has_no_access(self, toy: Network) -> None:
        # pX only touches the X-Y island, which is not the main component.
        with pytest.raises(RoutingError) as err:
            find_route(toy, "pA", "pX", WALK)
        assert err.value.reason is RouteFailure.NO_ACCESS

    def test_connectors_are_included_in_distance(self, toy: Network) -> None:
        r = find_route(toy, "pA", "pD", WALK).route
        network = sum(e.length for e in r.edges)
        assert r.distance == pytest.approx(network + r.start_connector.length + r.end_connector.length)
        assert r.estimated_distance == pytest.approx(r.start_connector.length + r.end_connector.length)
        assert r.seconds == pytest.approx(travel_seconds(r.distance, WALK))

    def test_distance_is_physical_not_cost(self, toy: Network) -> None:
        # Skating A-B-D: footway costs 1.15x, but the reported distance must stay in metres.
        r = find_route(toy, "pA", "pD", SKATE).route
        assert r.cost > sum(e.length for e in r.edges)
        assert r.distance == pytest.approx(
            sum(e.length for e in r.edges) + r.start_connector.length + r.end_connector.length
        )

    @pytest.mark.parametrize("algorithm", list(Algorithm))
    def test_both_algorithms_give_same_route_on_campus(
        self, campus_net: Network, algorithm: Algorithm
    ) -> None:
        ids = [p.id for p in campus_net.places]
        ref = find_route(campus_net, ids[0], ids[40], CYCLE)
        other = find_route(campus_net, ids[0], ids[40], CYCLE, algorithm=algorithm)
        assert other.route.distance == pytest.approx(ref.route.distance, abs=1e-6)

    def test_mostly_guessed_cycle_route_refused_but_walk_works(self) -> None:
        # Two places far from a short path: most of the route would be straight-line guess.
        graph = {
            "nodes": {"a": [0, 0], "b": [0, 0.0001]},
            "gates": {},
            "ways": [{"id": 1, "nodes": ["a", "b"], "tags": {"highway": "service"}}],
            "places": [place("p1", 0.0005, 0), place("p2", 0.0005, 0.0001)],
        }
        net = build_network(graph)
        with pytest.raises(RoutingError) as err:
            find_route(net, "p1", "p2", CYCLE)
        assert err.value.reason is RouteFailure.GUESS
        assert find_route(net, "p1", "p2", WALK).route.distance > 0

    def test_entrance_is_used_instead_of_outline(self) -> None:
        graph = {
            "nodes": {"a": [0, 0], "b": [0, 0.002]},
            "gates": {},
            "ways": [{"id": 1, "nodes": ["a", "b"], "tags": {"highway": "footway"}}],
            "places": [place("p1", 0.0001, 0), place("p2", 0.0001, 0.001)],
        }
        net = build_network(graph, edits={"entrances": {"p2": [[0.0001, 0.002]]}})
        r = find_route(net, "p1", "p2", WALK).route
        assert r.nodes[-1] == "b"
        assert r.path[-1] == (0.0001, 0.002)


# ---------------------------------------------------------------- alternatives


@pytest.fixture(scope="module")
def ladder() -> Network:
    """Three parallel corridors of nearly equal length between two places."""
    nodes = {"s": [0, 0], "t": [0, 0.004]}
    ways = []
    for k, lat in enumerate([0.0003, 0.0, -0.0003]):
        nodes[f"m{k}"] = [lat, 0.002]
        ways.append({"id": 10 + k, "nodes": ["s", f"m{k}", "t"], "tags": {"highway": "footway"}})
    return build_network(
        {
            "nodes": nodes,
            "gates": {},
            "ways": ways,
            "places": [place("P", 0, -0.00005), place("Q", 0, 0.00405)],
        }
    )


class TestAlternatives:
    def test_one_alternative_by_default(self, ladder: Network) -> None:
        r = find_route(ladder, "P", "Q", WALK)
        assert len(r.alternatives) == 1
        assert set(r.alternatives[0].segments).isdisjoint(r.route.segments)

    def test_several_distinct_alternatives(self, ladder: Network) -> None:
        r = find_route(ladder, "P", "Q", WALK, max_alternatives=3)
        routes = [r.route, *r.alternatives]
        assert len(routes) == 3  # only three corridors exist; a fourth would repeat one
        middles = {x.nodes[1] for x in routes}
        assert middles == {"m0", "m1", "m2"}

    def test_zero_alternatives(self, ladder: Network) -> None:
        assert find_route(ladder, "P", "Q", WALK, max_alternatives=0).alternatives == ()

    def test_too_long_alternative_is_dropped(self, toy: Network) -> None:
        # The only other way round (A-C-D) is ~1.41x as long: accepted under the 1.5 stretch limit,
        # so a tighter limit must drop it.
        from app.routing.route_generator import RoutingConfig

        assert len(find_route(toy, "pA", "pD", WALK).alternatives) == 1
        tight = RoutingConfig(alternative_max_stretch=1.2)
        assert find_route(toy, "pA", "pD", WALK, cfg=tight).alternatives == ()

    def test_campus_alternatives_respect_limits(self, campus_net: Network) -> None:
        ids = [p.id for p in campus_net.places]
        for i in range(0, len(ids) - 5, 9):
            try:
                r = find_route(campus_net, ids[i], ids[i + 5], WALK, max_alternatives=3)
            except RoutingError:
                continue
            for alt in r.alternatives:
                assert alt.distance <= r.route.distance * 1.5 + 1e-9
                shared = sum(e.length for e in alt.edges if e.segment in set(r.route.segments))
                assert shared <= sum(e.length for e in r.route.edges) * 0.6 + 1e-9


# ---------------------------------------------------------------- closures


class TestClosures:
    def test_closed_segment_forces_detour(self, toy: Network) -> None:
        open_route = find_route(toy, "pA", "pD", WALK).route
        assert "2:1" in open_route.segments  # B-D
        closed = find_route(toy, "pA", "pD", WALK, closed_segments=frozenset({"2:1"})).route
        assert "2:1" not in closed.segments
        assert closed.distance > open_route.distance

    def test_closure_does_not_modify_graph(self, toy: Network) -> None:
        before = toy.edge_count
        find_route(toy, "pA", "pD", WALK, closed_segments=frozenset({"2:1"}))
        assert toy.edge_count == before
        assert find_route(toy, "pA", "pD", WALK).route.nodes == ("A", "B", "D")

    def test_closing_every_way_makes_route_unreachable(self, toy: Network) -> None:
        with pytest.raises(RoutingError):
            find_route(toy, "pA", "pD", WALK, closed_segments=frozenset({"2:1", "3:1", "3:2", "1:1"}))

    def test_cost_model_applies_closure_to_both_directions(self, toy: Network) -> None:
        model = CostModel(WALK, frozenset({"2:1"}))
        assert model.cost(edge_between(toy, "B", "D")) is None
        assert model.cost(edge_between(toy, "D", "B")) is None
        assert model.cost(edge_between(toy, "A", "B")) is not None


# ---------------------------------------------------------------- survey edits


class TestSurvey:
    BASE: dict[str, Any] = {
        "nodes": {"a": [0, 0], "b": [0, 0.001], "c": [0, 0.002]},
        "gates": {},
        "ways": [{"id": 7, "nodes": ["a", "b", "c"], "tags": {"highway": "footway", "bicycle": "no"}}],
        "places": [],
    }

    def test_no_blocks_one_mode_yes_lifts_guessed_rules(self) -> None:
        net = build_network(self.BASE, edits={"paths": {"7:1": {"skate": "no"}, "7:2": {"cycle": "yes"}}})
        ab, bc = edge_between(net, "a", "b"), edge_between(net, "b", "c")
        assert edge_cost(ab, SKATE) is None
        assert edge_cost(ab, WALK) is not None
        assert edge_cost(bc, CYCLE) == pytest.approx(bc.length)  # bicycle=no overridden by survey

    def test_segment_verdict_beats_whole_way(self) -> None:
        net = build_network(self.BASE, edits={"paths": {"7": {"cycle": "yes"}, "7:2": {"cycle": "no"}}})
        assert edge_cost(edge_between(net, "a", "b"), CYCLE) is not None
        assert edge_cost(edge_between(net, "b", "c"), CYCLE) is None

    def test_cycle_paths_count_as_skate_paths_unless_marked_no(self) -> None:
        net = build_network(
            self.BASE, edits={"paths": {"7:1": {"cycle": "yes"}, "7:2": {"cycle": "yes", "skate": "no"}}}
        )
        ab, bc = edge_between(net, "a", "b"), edge_between(net, "b", "c")
        assert edge_cost(ab, SKATE) == pytest.approx(ab.length)
        assert edge_cost(bc, SKATE) is None

    def test_new_path_splits_existing_segment(self) -> None:
        mid = [0.0, 0.0005]  # lies on segment a-b
        net = build_network(
            self.BASE,
            edits={
                "newPaths": [{"id": "p:x", "points": [mid, [0.001, 0.0005]], "tags": {"highway": "footway"}}]
            },
        )
        assert {e.to_node for e in net.adj["a"]} == {"p:x:0"}
        assert {e.to_node for e in net.adj["p:x:0"]} == {"a", "b", "p:x:1"}
        # The split pieces keep the original segment id, so verdicts and closures still apply.
        assert {e.segment for e in net.adj["p:x:0"] if e.way_id == "7"} == {"7:1"}

    def test_moved_renamed_hidden_places(self) -> None:
        data = {**self.BASE, "places": [place("q", 1, 1, rings=[[[1, 1], [1, 2], [2, 2]]]), place("h", 0, 0)]}
        net = build_network(
            data, edits={"moved": {"q": [0.0001, 0.001]}, "renamed": {"q": "Q Block"}, "hidden": ["h"]}
        )
        assert [p.id for p in net.places] == ["q"]
        q = net.place_by_id["q"]
        assert (q.lat, q.lon, q.rings, q.name) == (0.0001, 0.001, (), "Q Block")
