"""A* search: Dijkstra that also looks ahead with a straight-line estimate of the remaining cost.

Heuristic: h(n) = haversine(n, target) x min_cost_factor(mode).

Why this is admissible (never overestimates) for our cost model:
  - every edge costs at least  length x f_min,  where f_min is the smallest factor the mode can
    apply (0.9 for cycling on cycleways, 1 for walking and skateboarding; see ModeConfig);
    closures only remove edges and the alternative-route penalty only multiplies by >= 1;
  - every edge length is the haversine distance between its endpoints, and haversine is a metric,
    so the length of any path from n to the target is >= haversine(n, target).
  Hence true remaining cost >= f_min x path length >= f_min x haversine(n, target) = h(n).

Why it is also consistent (monotone):  h(u) <= cost(u, v) + h(v)  follows from the triangle
inequality haversine(u, t) <= haversine(u, v) + haversine(v, t) and cost(u, v) >= f_min x haversine(u, v).
Consistency is what lets the search finalise a node the first time it is popped, so A* returns
the same optimal cost as Dijkstra (up to floating-point rounding) while settling fewer nodes.

Using the raw haversine (f_min = 1) for cycling would NOT be admissible: a 0.9-factor cycleway
makes the true cost lower than the straight-line distance.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.routing.dijkstra import CostFn, PathResult, best_first_search
from app.routing.geo import LatLng, haversine
from app.routing.models import Edge


def astar(
    adj: Mapping[str, Sequence[Edge]],
    coords: Mapping[str, LatLng],
    source: str,
    target: str,
    cost: CostFn,
    min_cost_factor: float,
) -> PathResult | None:
    if target not in coords:
        return None
    goal = coords[target]
    return best_first_search(
        adj, source, target, cost, lambda n: haversine(coords[n], goal) * min_cost_factor
    )
