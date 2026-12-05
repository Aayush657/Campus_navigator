from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SavedRoute, User
from tests.conftest import PASSWORD, login_headers

API = "/api/v1"
SECRET = "test-secret-that-is-long-enough-0123456789"


# ---------------------------------------------------------------- registration and login


def test_register_login_me(client: TestClient, db: Session) -> None:
    r = client.post(
        f"{API}/auth/register",
        json={"email": "New@Example.com", "password": "pass-word-1", "display_name": "Neha"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["email"] == "new@example.com" and body["role"] == "user"
    assert "password" not in r.text and "hash" not in r.text

    stored = db.scalar(select(User).where(User.email == "new@example.com"))
    assert stored is not None
    assert stored.password_hash.startswith("$argon2id$")  # never plaintext
    assert "pass-word-1" not in stored.password_hash

    token = client.post(
        f"{API}/auth/login", json={"email": "new@example.com", "password": "pass-word-1"}
    ).json()
    assert token["token_type"] == "bearer" and token["expires_in"] == 3600
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token['access_token']}"})
    assert me.status_code == 200 and me.json()["display_name"] == "Neha"


def test_register_duplicate_email_case_insensitive(
    client: TestClient, make_user: Callable[..., User]
) -> None:
    make_user("dup@example.com")
    r = client.post(
        f"{API}/auth/register",
        json={"email": "DUP@example.com", "password": "pass-word-1", "display_name": "X"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "password": "pass-word-1", "display_name": "X"},
        {"email": "a@example.com", "password": "short1", "display_name": "X"},
        {"email": "a@example.com", "password": "onlyletters", "display_name": "X"},
        {"email": "a@example.com", "password": "pass-word-1", "display_name": ""},
        # Mass assignment: a client cannot make itself an administrator.
        {"email": "a@example.com", "password": "pass-word-1", "display_name": "X", "role": "admin"},
    ],
)
def test_register_validation(client: TestClient, body: dict[str, str]) -> None:
    r = client.post(f"{API}/auth/register", json=body)
    assert r.status_code == 422


def test_login_wrong_password_and_unknown_email_look_the_same(
    client: TestClient, make_user: Callable[..., User]
) -> None:
    make_user("real@example.com")
    wrong = client.post(f"{API}/auth/login", json={"email": "real@example.com", "password": "nope-nope-1"})
    unknown = client.post(f"{API}/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-1"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.headers["www-authenticate"] == "Bearer"


def test_disabled_account_cannot_login(client: TestClient, make_user: Callable[..., User]) -> None:
    make_user("off@example.com", active=False)
    r = client.post(f"{API}/auth/login", json={"email": "off@example.com", "password": PASSWORD})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "account_disabled"


def test_login_is_rate_limited(client: TestClient, make_user: Callable[..., User]) -> None:
    make_user("rl@example.com")
    codes = [
        client.post(
            f"{API}/auth/login", json={"email": "rl@example.com", "password": "bad-pass-1"}
        ).status_code
        for _ in range(12)
    ]
    assert codes[:10] == [401] * 10
    assert codes[10:] == [429, 429]


# ---------------------------------------------------------------- tokens


def test_me_requires_token(client: TestClient) -> None:
    r = client.get(f"{API}/auth/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "not_authenticated"


def _token(sub: str, *, secret: str = SECRET, minutes: int = 5, alg: str = "HS256", **extra: object) -> str:
    now = datetime.now(UTC)
    claims = {"sub": sub, "type": "access", "iat": now, "exp": now + timedelta(minutes=minutes), **extra}
    return jwt.encode(claims, secret, algorithm=alg)


def test_rejects_expired_forged_and_malformed_tokens(
    client: TestClient, make_user: Callable[..., User]
) -> None:
    user = make_user("tok@example.com")
    good = _token(str(user.id))
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {good}"}).status_code == 200

    bad_tokens = [
        _token(str(user.id), minutes=-1),  # expired
        _token(str(user.id), secret="a-different-secret-of-sufficient-length"),  # forged signature
        _token(str(user.id), type="refresh"),  # wrong token type
        _token("999999"),  # user does not exist
        jwt.encode({"sub": str(user.id), "type": "access"}, SECRET, algorithm="HS256"),  # no expiry
        "not.a.jwt",
    ]
    # alg=none: unsigned token claiming to be this user
    unsigned = jwt.encode(
        {"sub": str(user.id), "type": "access", "exp": 9999999999}, key=None, algorithm="none"
    )
    for token in [*bad_tokens, unsigned]:
        r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401, token
        assert r.json()["error"]["code"] == "invalid_token"


def test_deactivated_user_token_stops_working(
    client: TestClient, make_user: Callable[..., User], db: Session
) -> None:
    user = make_user("bye@example.com")
    headers = login_headers(client, "bye@example.com")
    user.is_active = False
    db.commit()
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 401


# ---------------------------------------------------------------- saved routes


def _save(
    client: TestClient, headers: dict[str, str], place_ids: dict[str, str], name: str = "To class"
) -> dict[str, object]:
    r = client.post(
        f"{API}/saved-routes",
        json={
            "name": name,
            "source_id": place_ids["Main Gate"],
            "destination_id": place_ids["Main Block"],
            "transport_mode": "cycle",
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    body: dict[str, object] = r.json()
    return body


def test_saved_routes_crud(
    client: TestClient, user_headers: dict[str, str], place_ids: dict[str, str]
) -> None:
    saved = _save(client, user_headers, place_ids)
    assert saved["distance_m"] > 0  # type: ignore[operator]

    listing = client.get(f"{API}/saved-routes", headers=user_headers).json()
    assert listing["total"] == 1 and listing["items"][0]["name"] == "To class"

    detail = client.get(f"{API}/saved-routes/{saved['id']}", headers=user_headers).json()
    assert detail["current_route"]["distance_m"] == pytest.approx(saved["distance_m"], abs=0.01)
    assert detail["changed_since_saved"] is False

    assert client.delete(f"{API}/saved-routes/{saved['id']}", headers=user_headers).status_code == 204
    assert client.get(f"{API}/saved-routes/{saved['id']}", headers=user_headers).status_code == 404


def test_saved_route_duplicate_name(
    client: TestClient, user_headers: dict[str, str], place_ids: dict[str, str]
) -> None:
    _save(client, user_headers, place_ids)
    r = client.post(
        f"{API}/saved-routes",
        json={
            "name": "To class",
            "source_id": place_ids["Main Gate"],
            "destination_id": place_ids["Library"],
        },
        headers=user_headers,
    )
    assert r.status_code == 409


def test_saved_route_with_unknown_location(client: TestClient, user_headers: dict[str, str]) -> None:
    r = client.post(
        f"{API}/saved-routes",
        json={"name": "x", "source_id": "a", "destination_id": "b"},
        headers=user_headers,
    )
    assert r.status_code == 404


def test_saved_routes_require_login(client: TestClient) -> None:
    assert client.get(f"{API}/saved-routes").status_code == 401
    assert client.post(f"{API}/saved-routes", json={}).status_code in (401, 422)
    assert client.delete(f"{API}/saved-routes/1").status_code == 401


def test_users_cannot_see_or_delete_each_others_routes(
    client: TestClient,
    user_headers: dict[str, str],
    other_headers: dict[str, str],
    place_ids: dict[str, str],
    db: Session,
) -> None:
    mine = _save(client, user_headers, place_ids)
    assert client.get(f"{API}/saved-routes", headers=other_headers).json()["total"] == 0
    # 404, not 403: the API does not confirm that someone else's id exists.
    assert client.get(f"{API}/saved-routes/{mine['id']}", headers=other_headers).status_code == 404
    assert client.delete(f"{API}/saved-routes/{mine['id']}", headers=other_headers).status_code == 404
    assert db.get(SavedRoute, mine["id"]) is not None
