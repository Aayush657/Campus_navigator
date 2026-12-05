"""Dijkstra's shortest-path algorithm over an adjacency list, using heapq as the priority queue.

The search core is written once as a best-first search that takes an optional heuristic:
with no heuristic it is exactly Dijkstra; astar.py supplies an admissible one.

Complexity, V nodes and E directed edges:
  time   O((V + E) log V)  - each relaxation may push one heap entry (lazy deletion instead of
                             decrease-key), so the heap holds at most E entries and log E = O(log V).
  space  O(V + E)          - dist/predecessor maps are O(V); stale heap entries are O(E) worst case.
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from app.routing.models import Edge

Heuristic = Callable[[str], float]
CostFn = Callable[[Edge], float | None]


@dataclass(frozen=True, slots=True)
class PathResult:
    nodes: tuple[str, ...]
    edges: tuple[Edge, ...]
    cost: float
    """Sum of routing costs. NOT the physical distance: use sum(e.length) for that."""
    settled: int
    """Nodes taken off the heap and finalised; lets you compare how much work A* saves."""

    @property
    def length(self) -> float:
        return sum(e.length for e in self.edges)


def best_first_search(
    adj: Mapping[str, Sequence[Edge]],
    source: str,
    target: str,
    cost: CostFn,
    heuristic: Heuristic | None = None,
) -> PathResult | None:
    """Cheapest path from source to target, or None if there is none.

    cost(edge) returns a non-negative cost, or None when the edge may not be used. With a
    consistent heuristic, a node's cost is final when it is first popped, so the "settled"
    set stays valid for A* exactly as for Dijkstra.
    """
    if source not in adj or target not in adj:
        return None
    h = heuristic or (lambda _n: 0.0)
    dist: dict[str, float] = {source: 0.0}
    via: dict[str, Edge] = {}  # the edge used to reach each node on its best known path
    settled: set[str] = set()
    tie = itertools.count()  # FIFO among equal priorities, so results are deterministic
    heap: list[tuple[float, int, str]] = [(h(source), next(tie), source)]

    while heap:
        _, _, u = heapq.heappop(heap)
        if u in settled:
            continue  # stale entry: u was pushed again later with a shorter distance
        settled.add(u)
        if u == target:
            break
        du = dist[u]
        for e in adj[u]:
            c = cost(e)
            if c is None or e.to_node in settled:
                continue
            nd = du + c
            if nd < dist.get(e.to_node, math.inf):
                dist[e.to_node] = nd
                via[e.to_node] = e
                heapq.heappush(heap, (nd + h(e.to_node), next(tie), e.to_node))

    if target not in settled:
        return None
    edges: list[Edge] = []
    n = target
    while n != source:
        e = via[n]
        edges.append(e)
        n = e.from_node
    edges.reverse()
    return PathResult(
        nodes=(source, *(e.to_node for e in edges)),
        edges=tuple(edges),
        cost=dist[target],
        settled=len(settled),
    )


def dijkstra(adj: Mapping[str, Sequence[Edge]], source: str, target: str, cost: CostFn) -> PathResult | None:
    """Plain Dijkstra: best-first search ordered by distance from the source alone."""
    return best_first_search(adj, source, target, cost)
