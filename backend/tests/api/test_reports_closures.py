"""Community reporting end to end: report -> admin review -> closure -> rerouting -> resolution."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import EdgeClosure

API = "/api/v1"


@pytest.fixture
def trip(place_ids: dict[str, str]) -> dict[str, str]:
    return {
        "source_id": place_ids["Main Gate"],
        "destination_id": place_ids["Main Block"],
        "transport_mode": "walk",
    }


def first_segment_of_route(client: TestClient, trip: dict[str, str]) -> tuple[str, float]:
    route = client.post(f"{API}/routes", json=trip).json()["route"]
    middle = route["segments"][len(route["segments"]) // 2]
    return middle, route["distance_m"]


def report(
    client: TestClient, headers: dict[str, str], segment: str, category: str = "construction"
) -> dict[str, object]:
    r = client.post(
        f"{API}/reports",
        json={"category": category, "description": "Dug up for new pipes", "segment_id": segment},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    body: dict[str, object] = r.json()
    return body


# ---------------------------------------------------------------- submission


def test_report_requires_login(client: TestClient) -> None:
    r = client.post(
        f"{API}/reports", json={"category": "construction", "description": "blocked", "segment_id": "1:1"}
    )
    assert r.status_code == 401


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"category": "construction", "description": "no segment given", "location_id": "x"}, 422),
        ({"category": "incorrect_location", "description": "where is it", "segment_id": "1:1"}, 422),
        ({"category": "blocked_path", "description": "hi", "segment_id": "1:1"}, 422),  # too short
        ({"category": "teleporter", "description": "unknown category", "segment_id": "1:1"}, 422),
        (
            {
                "category": "blocked_path",
                "description": "status smuggling",
                "segment_id": "1:1",
                "status": "approved",
            },
            422,
        ),
        ({"category": "blocked_path", "description": "segment that is not real", "segment_id": "999:1"}, 404),
        (
            {
                "category": "incorrect_location",
                "description": "location that is not real",
                "location_id": "nope",
            },
            404,
        ),
    ],
)
def test_invalid_reports(
    client: TestClient, user_headers: dict[str, str], body: dict[str, str], status: int
) -> None:
    assert client.post(f"{API}/reports", json=body, headers=user_headers).status_code == status


def test_report_starts_pending_and_does_not_affect_routing(
    client: TestClient, user_headers: dict[str, str], trip: dict[str, str]
) -> None:
    segment, distance = first_segment_of_route(client, trip)
    created = report(client, user_headers, segment)
    assert created["status"] == "pending"
    route = client.post(f"{API}/routes", json=trip).json()
    assert route["route"]["distance_m"] == distance  # an unverified report changes nothing
    assert route["meta"]["closures_applied"] == 0


def test_reporters_see_only_their_reports(
    client: TestClient,
    user_headers: dict[str, str],
    other_headers: dict[str, str],
    admin_headers: dict[str, str],
    trip: dict[str, str],
) -> None:
    segment, _ = first_segment_of_route(client, trip)
    mine = report(client, user_headers, segment)
    assert client.get(f"{API}/reports", headers=user_headers).json()["total"] == 1
    assert client.get(f"{API}/reports", headers=other_headers).json()["total"] == 0
    assert client.get(f"{API}/reports/{mine['id']}", headers=other_headers).status_code == 404
    detail = client.get(f"{API}/reports/{mine['id']}", headers=admin_headers).json()
    assert [h["to_status"] for h in detail["history"]] == ["pending"]


# ---------------------------------------------------------------- authorization


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/admin/reports"),
        ("post", "/admin/reports/1/approve"),
        ("post", "/admin/reports/1/reject"),
        ("post", "/admin/reports/1/resolve"),
        ("get", "/admin/closures"),
        ("post", "/admin/closures"),
        ("post", "/admin/closures/1/lift"),
    ],
)
def test_admin_endpoints_refuse_ordinary_users(
    client: TestClient, user_headers: dict[str, str], method: str, path: str
) -> None:
    r = getattr(client, method)(
        f"{API}{path}", headers=user_headers, **({"json": {}} if method == "post" else {})
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "admin_required"
    anonymous = getattr(client, method)(f"{API}{path}", **({"json": {}} if method == "post" else {}))
    assert anonymous.status_code == 401


# ---------------------------------------------------------------- the full workflow


def test_approved_closure_reroutes_and_resolution_restores(
    client: TestClient, user_headers: dict[str, str], admin_headers: dict[str, str], trip: dict[str, str]
) -> None:
    segment, original_distance = first_segment_of_route(client, trip)
    created = report(client, user_headers, segment)

    pending = client.get(f"{API}/admin/reports", headers=admin_headers).json()
    assert [r["id"] for r in pending["items"]] == [created["id"]]

    approved = client.post(
        f"{API}/admin/reports/{created['id']}/approve",
        json={"note": "Checked on site"},
        headers=admin_headers,
    )
    assert approved.status_code == 200 and approved.json()["status"] == "approved"

    # The closure is public and drawn on the map...
    closures = client.get(f"{API}/closures").json()
    assert [c["segment_id"] for c in closures] == [segment]
    assert len(closures[0]["coordinates"]) >= 2
    # ...and routing avoids it.
    rerouted = client.post(f"{API}/routes", json=trip).json()
    assert segment not in rerouted["route"]["segments"]
    assert rerouted["meta"]["closures_applied"] == 1
    assert rerouted["route"]["distance_m"] >= original_distance

    resolved = client.post(f"{API}/admin/reports/{created['id']}/resolve", json={}, headers=admin_headers)
    assert resolved.json()["status"] == "resolved"
    assert client.get(f"{API}/closures").json() == []
    restored = client.post(f"{API}/routes", json=trip).json()
    assert restored["route"]["distance_m"] == original_distance

    history = client.get(f"{API}/reports/{created['id']}", headers=user_headers).json()["history"]
    assert [(h["from_status"], h["to_status"]) for h in history] == [
        (None, "pending"),
        ("pending", "approved"),
        ("approved", "resolved"),
    ]


def test_saved_route_flags_change_after_closure(
    client: TestClient, user_headers: dict[str, str], admin_headers: dict[str, str], trip: dict[str, str]
) -> None:
    segment, _ = first_segment_of_route(client, trip)
    saved = client.post(f"{API}/saved-routes", json={"name": "Daily", **trip}, headers=user_headers).json()
    client.post(
        f"{API}/admin/closures", json={"segment_id": segment, "reason": "Fallen tree"}, headers=admin_headers
    )
    detail = client.get(f"{API}/saved-routes/{saved['id']}", headers=user_headers).json()
    assert segment not in detail["current_route"]["segments"]
    assert detail["changed_since_saved"] is True


def test_rejecting_creates_no_closure(
    client: TestClient, user_headers: dict[str, str], admin_headers: dict[str, str], trip: dict[str, str]
) -> None:
    segment, _ = first_segment_of_route(client, trip)
    created = report(client, user_headers, segment)
    r = client.post(
        f"{API}/admin/reports/{created['id']}/reject", json={"note": "Path is fine"}, headers=admin_headers
    )
    assert r.json()["status"] == "rejected"
    assert client.get(f"{API}/closures").json() == []


def test_data_error_report_approval_does_not_close_anything(
    client: TestClient, user_headers: dict[str, str], admin_headers: dict[str, str], place_ids: dict[str, str]
) -> None:
    r = client.post(
        f"{API}/reports",
        json={
            "category": "incorrect_location",
            "description": "Marker is on the wrong building",
            "location_id": place_ids["Main Block"],
        },
        headers=user_headers,
    )
    client.post(f"{API}/admin/reports/{r.json()['id']}/approve", json={}, headers=admin_headers)
    assert client.get(f"{API}/closures").json() == []


@pytest.mark.parametrize(
    ("first", "second"),
    [("approve", "approve"), ("reject", "approve"), ("reject", "resolve"), ("approve", "reject")],
)
def test_invalid_status_transitions(
    client: TestClient,
    user_headers: dict[str, str],
    admin_headers: dict[str, str],
    trip: dict[str, str],
    first: str,
    second: str,
) -> None:
    segment, _ = first_segment_of_route(client, trip)
    created = report(client, user_headers, segment)
    assert (
        client.post(
            f"{API}/admin/reports/{created['id']}/{first}", json={}, headers=admin_headers
        ).status_code
        == 200
    )
    r = client.post(f"{API}/admin/reports/{created['id']}/{second}", json={}, headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "invalid_transition"


def test_resolve_pending_is_invalid(
    client: TestClient, user_headers: dict[str, str], admin_headers: dict[str, str], trip: dict[str, str]
) -> None:
    segment, _ = first_segment_of_route(client, trip)
    created = report(client, user_headers, segment)
    assert (
        client.post(
            f"{API}/admin/reports/{created['id']}/resolve", json={}, headers=admin_headers
        ).status_code
        == 409
    )


def test_unknown_report(client: TestClient, admin_headers: dict[str, str]) -> None:
    assert (
        client.post(f"{API}/admin/reports/99999/approve", json={}, headers=admin_headers).status_code == 404
    )


# ---------------------------------------------------------------- closure time windows


def test_expired_and_future_closures_do_not_apply(
    client: TestClient, admin_headers: dict[str, str], trip: dict[str, str], db: Session
) -> None:
    segment, distance = first_segment_of_route(client, trip)
    now = datetime.now(UTC)
    db.add_all(
        [
            EdgeClosure(
                segment_id=segment,
                reason="Over",
                starts_at=now - timedelta(days=2),
                ends_at=now - timedelta(days=1),
                approved_at=now,
            ),
            EdgeClosure(
                segment_id=segment, reason="Not yet", starts_at=now + timedelta(days=1), approved_at=now
            ),
        ]
    )
    db.commit()
    route = client.post(f"{API}/routes", json=trip).json()
    assert route["meta"]["closures_applied"] == 0
    assert route["route"]["distance_m"] == distance
    assert client.get(f"{API}/closures").json() == []
    assert len(client.get(f"{API}/admin/closures", headers=admin_headers).json()) == 2


@pytest.mark.parametrize(
    "window",
    [
        {
            "starts_at": "2030-01-02T00:00:00+00:00",
            "ends_at": "2030-01-01T00:00:00+00:00",
        },  # ends before start
        {"ends_at": "2020-01-01T00:00:00+00:00"},  # already over
        {"starts_at": "2030-01-01T00:00:00"},  # no timezone
    ],
)
def test_closure_window_validation(
    client: TestClient, admin_headers: dict[str, str], trip: dict[str, str], window: dict[str, str]
) -> None:
    segment, _ = first_segment_of_route(client, trip)
    r = client.post(
        f"{API}/admin/closures",
        json={"segment_id": segment, "reason": "Event", **window},
        headers=admin_headers,
    )
    assert r.status_code == 422


def test_admin_direct_closure_and_lift(
    client: TestClient, admin_headers: dict[str, str], trip: dict[str, str]
) -> None:
    segment, distance = first_segment_of_route(client, trip)
    closure = client.post(
        f"{API}/admin/closures", json={"segment_id": segment, "reason": "Convocation"}, headers=admin_headers
    )
    assert closure.status_code == 201
    assert client.post(f"{API}/routes", json=trip).json()["route"]["distance_m"] > distance
    lifted = client.post(f"{API}/admin/closures/{closure.json()['id']}/lift", headers=admin_headers)
    assert lifted.status_code == 200 and lifted.json()["lifted_at"] is not None
    assert (
        client.post(f"{API}/admin/closures/{closure.json()['id']}/lift", headers=admin_headers).status_code
        == 409
    )
    assert client.post(f"{API}/routes", json=trip).json()["route"]["distance_m"] == distance


def test_admin_closure_unknown_segment(client: TestClient, admin_headers: dict[str, str]) -> None:
    r = client.post(
        f"{API}/admin/closures", json={"segment_id": "123:4", "reason": "Nope"}, headers=admin_headers
    )
    assert r.status_code == 404


def test_report_rate_limit(client: TestClient, user_headers: dict[str, str], trip: dict[str, str]) -> None:
    segment, _ = first_segment_of_route(client, trip)
    codes = [
        client.post(
            f"{API}/reports",
            json={"category": "blocked_path", "description": f"report number {i}", "segment_id": segment},
            headers=user_headers,
        ).status_code
        for i in range(21)
    ]
    assert codes[:20] == [201] * 20 and codes[20] == 429
