from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

API = "/api/v1"


def route_body(place_ids: dict[str, str], **extra: object) -> dict[str, object]:
    return {"source_id": place_ids["Main Gate"], "destination_id": place_ids["Main Block"], **extra}


# ---------------------------------------------------------------- health


def test_health_reports_database_and_graph(client: TestClient) -> None:
    r = client.get(f"{API}/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["database"] == "ok"
    assert body["graph"]["locations"] == 89
    assert "database_url" not in r.text and "secret" not in r.text.lower()


def test_health_reports_degraded_when_database_down(client: TestClient) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    app = client.app
    dead = create_engine(
        "postgresql+psycopg://nobody:wrong@127.0.0.1:1/none", connect_args={"connect_timeout": 1}
    )
    saved = app.state.session_factory  # type: ignore[attr-defined]
    app.state.session_factory = lambda: Session(dead)  # type: ignore[attr-defined]
    try:
        r = client.get(f"{API}/health")
        assert r.status_code == 503
        assert r.json()["database"] == "unavailable"
        # Endpoints that need the database fail cleanly too, without leaking connection details.
        r = client.get(f"{API}/closures")
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "database_unavailable"
        assert "wrong" not in r.text and "nobody" not in r.text
    finally:
        app.state.session_factory = saved  # type: ignore[attr-defined]
        dead.dispose()


# ---------------------------------------------------------------- locations


def test_list_locations_paginates(client: TestClient) -> None:
    first = client.get(f"{API}/locations", params={"limit": 10, "offset": 0}).json()
    second = client.get(f"{API}/locations", params={"limit": 10, "offset": 10}).json()
    assert first["total"] == 89 and len(first["items"]) == 10
    assert {p["id"] for p in first["items"]}.isdisjoint(p["id"] for p in second["items"])


def test_list_locations_filters(client: TestClient) -> None:
    hostels = client.get(f"{API}/locations", params={"category": "hostel", "limit": 200}).json()
    assert hostels["total"] > 0 and all(p["category"] == "hostel" for p in hostels["items"])
    named = client.get(f"{API}/locations", params={"q": "block"}).json()
    assert all("block" in p["name"].lower() for p in named["items"])


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_list_locations_rejects_bad_pagination(client: TestClient, params: dict[str, int]) -> None:
    r = client.get(f"{API}/locations", params=params)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_search_ranks_exact_match_first(client: TestClient) -> None:
    r = client.get(f"{API}/locations/search", params={"q": "main block"})
    assert r.status_code == 200
    assert r.json()[0]["name"] == "Main Block"


def test_get_location_and_missing(client: TestClient, place_ids: dict[str, str]) -> None:
    pid = place_ids["Main Block"]
    assert client.get(f"{API}/locations/{pid}").json()["name"] == "Main Block"
    r = client.get(f"{API}/locations/nowhere")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "location_not_found"


# ---------------------------------------------------------------- routes


@pytest.mark.parametrize("algorithm", ["dijkstra", "astar"])
@pytest.mark.parametrize("mode", ["walk", "cycle", "skate"])
def test_route_success(client: TestClient, place_ids: dict[str, str], mode: str, algorithm: str) -> None:
    r = client.post(f"{API}/routes", json=route_body(place_ids, transport_mode=mode, algorithm=algorithm))
    assert r.status_code == 201, r.text
    body = r.json()
    route = body["route"]
    assert body["algorithm"] == algorithm and body["transport_mode"] == mode
    assert route["distance_m"] > 0 and route["duration_s"] > 0
    assert route["steps"][0]["kind"] == "start" and route["steps"][-1]["kind"] == "arrive"
    assert len(route["coordinates"]) == len(route["nodes"]) + 2  # plus the two connectors
    assert body["meta"]["nodes_settled"] > 0


def test_dijkstra_and_astar_agree_over_http(client: TestClient, place_ids: dict[str, str]) -> None:
    d = client.post(f"{API}/routes", json=route_body(place_ids, algorithm="dijkstra")).json()
    a = client.post(f"{API}/routes", json=route_body(place_ids, algorithm="astar")).json()
    assert a["route"]["distance_m"] == pytest.approx(d["route"]["distance_m"], abs=0.01)
    assert a["meta"]["nodes_settled"] < d["meta"]["nodes_settled"]


def test_route_is_persisted_and_fetchable(client: TestClient, place_ids: dict[str, str]) -> None:
    created = client.post(f"{API}/routes", json=route_body(place_ids)).json()
    fetched = client.get(f"{API}/routes/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == created


def test_unknown_route_id(client: TestClient) -> None:
    assert client.get(f"{API}/routes/{uuid.uuid4()}").status_code == 404
    assert client.get(f"{API}/routes/not-a-uuid").status_code == 422


@pytest.mark.parametrize(
    ("patch", "code"),
    [
        ({"transport_mode": "fly"}, "validation_error"),
        ({"algorithm": "bfs"}, "validation_error"),
        ({"alternatives": -1}, "validation_error"),
        ({"alternatives": 99}, "too_many_alternatives"),
        ({"unexpected": 1}, "validation_error"),
    ],
)
def test_route_invalid_input(
    client: TestClient, place_ids: dict[str, str], patch: dict[str, object], code: str
) -> None:
    r = client.post(f"{API}/routes", json=route_body(place_ids, **patch))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == code


def test_route_missing_location(client: TestClient, place_ids: dict[str, str]) -> None:
    r = client.post(f"{API}/routes", json={"source_id": "ghost", "destination_id": place_ids["Main Block"]})
    assert r.status_code == 404
    assert r.json()["error"] == {
        "code": "location_not_found",
        "message": "Unknown location 'ghost'.",
        "details": {"field": "source_id"},
    }


def test_route_same_source_and_destination(client: TestClient, place_ids: dict[str, str]) -> None:
    pid = place_ids["Main Block"]
    r = client.post(f"{API}/routes", json={"source_id": pid, "destination_id": pid})
    assert r.status_code == 422


def test_unroutable_pair_gives_reason(client: TestClient) -> None:
    """Any place pair the engine refuses for cycling must come back as 422 with a machine-readable reason."""
    import json
    from pathlib import Path

    cases = json.loads((Path(__file__).parents[1] / "fixtures" / "js_parity.json").read_text())["cases"]
    refused = next(c for c in cases if not c["ok"] and c["mode"] == "cycle")
    r = client.post(
        f"{API}/routes",
        json={"source_id": refused["from"], "destination_id": refused["to"], "transport_mode": "cycle"},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] in {"no_access", "unreachable", "mostly_estimated"}


def test_alternatives_count_respected(client: TestClient, place_ids: dict[str, str]) -> None:
    none = client.post(f"{API}/routes", json=route_body(place_ids, alternatives=0)).json()
    assert none["alternatives"] == []
    three = client.post(f"{API}/routes", json=route_body(place_ids, alternatives=3)).json()
    assert len(three["alternatives"]) <= 3


def test_malformed_json_and_oversized_body(client: TestClient) -> None:
    r = client.post(f"{API}/routes", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422
    r = client.post(f"{API}/routes", content=b"x" * (65 * 1024), headers={"content-type": "application/json"})
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "payload_too_large"


def test_security_headers_present(client: TestClient) -> None:
    r = client.get(f"{API}/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


def test_cors_allows_only_configured_origins(client: TestClient) -> None:
    ok = client.options(
        f"{API}/routes", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"}
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    evil = client.options(
        f"{API}/routes", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in evil.headers
