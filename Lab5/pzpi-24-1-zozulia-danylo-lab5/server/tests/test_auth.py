"""Tests of the session life cycle: login, refresh token rotation and logout."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutils import utc_now
from app.models import RefreshToken
from tests.conftest import PASSWORD

API = "/api/v1"
EMAIL = "session@example.com"


def _login(client: TestClient) -> dict:
    client.post(
        f"{API}/auth/register",
        json={"email": EMAIL, "password": PASSWORD, "full_name": "Session User", "consent": True},
    )
    response = client.post(f"{API}/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()


def _refresh(client: TestClient, refresh_token: str):
    return client.post(f"{API}/auth/refresh", json={"refresh_token": refresh_token})


def test_login_returns_token_pair(client: TestClient) -> None:
    tokens = _login(client)
    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] == 60 * 60
    assert tokens["refresh_token"] and tokens["refresh_token"] != tokens["access_token"]


def test_refresh_rotates_tokens(client: TestClient) -> None:
    first = _login(client)
    response = _refresh(client, first["refresh_token"])
    assert response.status_code == 200
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    me = client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {second['access_token']}"})
    assert me.status_code == 200


def test_reused_refresh_token_ends_all_sessions(client: TestClient) -> None:
    first = _login(client)
    second = _refresh(client, first["refresh_token"]).json()
    # Replaying the already used token looks like theft: every session is closed.
    replay = _refresh(client, first["refresh_token"])
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "invalid_refresh_token"
    assert _refresh(client, second["refresh_token"]).status_code == 401


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    tokens = _login(client)
    assert (
        client.post(f"{API}/auth/logout", json={"refresh_token": tokens["refresh_token"]}).status_code == 204
    )
    assert _refresh(client, tokens["refresh_token"]).status_code == 401


def test_unknown_and_expired_refresh_tokens_are_rejected(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    assert _refresh(client, "not-a-real-token").status_code == 401
    tokens = _login(client)
    with session_factory() as session:
        stored = session.query(RefreshToken).one()
        stored.expires_at = utc_now() - timedelta(minutes=1)
        session.commit()
    assert _refresh(client, tokens["refresh_token"]).status_code == 401


def test_refresh_tokens_are_deleted_with_account(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    tokens = _login(client)
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.delete(f"{API}/users/me", headers=headers).status_code == 204
    with session_factory() as session:
        assert session.query(RefreshToken).count() == 0
