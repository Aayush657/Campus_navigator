"""Python engine vs the original TypeScript engine on the real campus.

tests/fixtures/js_parity.json is produced by `npm run parity:export` (scripts/export-parity.ts),
which runs the frontend's findRoute + buildDirections for a fixed sample of place pairs in every
mode. Regenerate it whenever routing rules or campus data change.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.routing.directions import build_directions
from app.routing.models import Network
from app.routing.restrictions import MODES, ModeId
from app.routing.route_generator import RoutingError, find_route

FIXTURE = Path(__file__).parent.parent / "fixtures" / "js_parity.json"
CASES: list[dict[str, Any]] = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


def test_fixture_covers_every_mode_and_failure() -> None:
    assert len(CASES) > 700
    assert {c["mode"] for c in CASES} == {"walk", "cycle", "skate"}
    assert any(not c["ok"] for c in CASES)


def test_every_case_matches_typescript(campus_net: Network) -> None:
    mismatches: list[str] = []
    for c in CASES:
        label = f"{c['from']} -> {c['to']} ({c['mode']})"
        try:
            result = find_route(campus_net, c["from"], c["to"], MODES[ModeId(c["mode"])])
        except RoutingError as err:
            if c["ok"] or err.reason.value != _PY_REASON[c["reason"]] or err.message != c["message"]:
                mismatches.append(f"{label}: python failed with {err.reason}")
            continue
        if not c["ok"]:
            mismatches.append(f"{label}: typescript failed ({c['reason']}), python found a route")
            continue
        r = result.route
        if list(r.nodes) != c["nodes"]:
            mismatches.append(f"{label}: different nodes")
        if r.distance != pytest.approx(c["distance"], abs=1e-6) or r.estimated_distance != pytest.approx(
            c["estimatedDistance"], abs=1e-6
        ):
            mismatches.append(f"{label}: different distance")
        steps = [s.text for s in build_directions(r, campus_net)[0]]
        if steps != c["steps"]:
            mismatches.append(f"{label}: different directions")
        alt = result.alternatives[0] if result.alternatives else None
        expected_alt = c["alternative"]
        if (alt is None) != (expected_alt is None) or (alt and list(alt.nodes) != expected_alt["nodes"]):
            mismatches.append(f"{label}: different alternative")
    assert not mismatches, f"{len(mismatches)} of {len(CASES)} differ:\n" + "\n".join(mismatches[:20])


_PY_REASON = {
    "same": "same_location",
    "no-access": "no_access",
    "unreachable": "unreachable",
    "guess": "mostly_estimated",
}
