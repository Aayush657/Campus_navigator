"""Measures the routing engine on the real campus graph (no database, no HTTP).

    python scripts/benchmark.py

Prints graph build time and, per mode and algorithm, the median and 95th-percentile time and the
average number of nodes settled for a fixed sample of place pairs. Numbers depend on the machine:
run it yourself rather than quoting someone else's.
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.routing.directions import build_directions
from app.routing.graph import load_network
from app.routing.restrictions import MODES, ModeId
from app.routing.route_generator import Algorithm, RoutingError, find_route

DATA = Path(__file__).resolve().parents[2] / "frontend" / "src" / "data"


def main() -> None:
    started = time.perf_counter()
    net = load_network(DATA)
    print(f"graph build: {(time.perf_counter() - started) * 1000:.0f} ms "
          f"({len(net.adj)} nodes, {net.edge_count} directed edges, {len(net.places)} places)")  # fmt: skip

    ids = [p.id for p in net.places]
    pairs = [(ids[i], ids[(i + k) % len(ids)]) for i in range(len(ids)) for k in (5, 23)]
    print(f"{len(pairs)} place pairs per row")
    print("times include anchoring, all anchor-pair searches and 1 alternative\n")
    print(f"{'mode':6} {'algorithm':9} {'median ms':>10} {'p95 ms':>8} {'avg settled':>12}")
    for mode in ModeId:
        for algorithm in Algorithm:
            times, settled = [], []
            for a, b in pairs:
                t = time.perf_counter()
                try:
                    r = find_route(net, a, b, MODES[mode], algorithm=algorithm)
                except RoutingError:
                    continue
                times.append((time.perf_counter() - t) * 1000)
                settled.append(r.settled_total)
            p95 = statistics.quantiles(times, n=20)[-1]
            median, avg = statistics.median(times), statistics.mean(settled)
            print(f"{mode.value:6} {algorithm.value:9} {median:10.1f} {p95:8.1f} {avg:12.0f}")

    route = find_route(net, ids[0], ids[40], MODES[ModeId.WALK]).route
    t = time.perf_counter()
    for _ in range(20):
        build_directions(route, net)
    print(f"\ndirections for one route: {(time.perf_counter() - t) / 20 * 1000:.1f} ms")


if __name__ == "__main__":
    main()
