"""Tests of registration, authentication, gardens, members and beds."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import NotFoundError
from app.services.users import UserService
from tests.conftest import PASSWORD, register_and_login

API = "/api/v1"


def test_register_requires_consent(client: TestClient) -> None:
    response = client.post(
        f"{API}/auth/register",
        json={"email": "a@example.com", "password": PASSWORD, "full_name": "A", "consent": False},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "consent_required"


def test_duplicate_email_is_rejected_with_localized_message(client: TestClient) -> None:
    register_and_login(client, "dup@example.com")
    response = client.post(
        f"{API}/auth/register",
        json={"email": "DUP@example.com", "password": PASSWORD, "full_name": "B", "consent": True},
        headers={"Accept-Language": "uk"},
    )
    assert response.status_code == 409
    assert "вже існує" in response.json()["error"]["message"]


def test_login_with_wrong_password_fails(client: TestClient) -> None:
    register_and_login(client, "user@example.com")
    response = client.post(f"{API}/auth/login", json={"email": "user@example.com", "password": "wrong-pass"})
    assert response.status_code == 401


def test_protected_endpoint_requires_token(client: TestClient) -> None:
    assert client.get(f"{API}/users/me").status_code == 401


def test_profile_update_validates_timezone(client: TestClient, owner_headers: dict[str, str]) -> None:
    bad = client.patch(f"{API}/users/me", json={"timezone": "Mars/Base"}, headers=owner_headers)
    assert bad.status_code == 422
    good = client.patch(f"{API}/users/me", json={"timezone": "America/New_York"}, headers=owner_headers)
    assert good.json()["timezone"] == "America/New_York"


def test_garden_crud_and_isolation(client: TestClient, owner_headers: dict[str, str], garden: dict) -> None:
    garden_url = f"{API}/gardens/{garden['id']}"
    assert client.get(garden_url, headers=owner_headers).json()["name"] == "Dacha"

    updated = client.patch(garden_url, json={"daily_limit_l": 80}, headers=owner_headers)
    assert updated.json()["daily_limit_l"] == 80

    stranger = register_and_login(client, "stranger@example.com")
    assert client.get(garden_url, headers=stranger).status_code == 404
    assert client.get(f"{API}/gardens", headers=stranger).json() == []

    assert client.delete(garden_url, headers=owner_headers).status_code == 204
    assert client.get(garden_url, headers=owner_headers).status_code == 404


def test_members_roles(client: TestClient, owner_headers: dict[str, str], garden: dict) -> None:
    viewer = register_and_login(client, "viewer@example.com")
    members_url = f"{API}/gardens/{garden['id']}/members"
    added = client.post(
        members_url, json={"email": "viewer@example.com", "role": "viewer"}, headers=owner_headers
    )
    assert added.status_code == 201

    # A viewer can read the garden but cannot create beds.
    assert client.get(f"{API}/gardens/{garden['id']}", headers=viewer).status_code == 200
    bed = {"name": "Tomatoes", "area_m2": 2}
    assert client.post(f"{API}/gardens/{garden['id']}/beds", json=bed, headers=viewer).status_code == 403

    # The only owner cannot leave the garden.
    owner_id = client.get(f"{API}/users/me", headers=owner_headers).json()["id"]
    assert client.delete(f"{members_url}/{owner_id}", headers=owner_headers).status_code == 409


def test_bed_crud_and_validation(client: TestClient, owner_headers: dict[str, str], garden: dict) -> None:
    beds_url = f"{API}/gardens/{garden['id']}/beds"
    tomato = client.get(f"{API}/crop-profiles", headers=owner_headers).json()[0]

    created = client.post(
        beds_url,
        json={"name": "Bed 1", "area_m2": 1.5, "crop_profile_id": tomato["id"]},
        headers=owner_headers,
    )
    assert created.status_code == 201
    bed_id = created.json()["id"]

    duplicate = client.post(beds_url, json={"name": "Bed 1", "area_m2": 1}, headers=owner_headers)
    assert duplicate.status_code == 409

    wrong_range = client.patch(
        f"{API}/beds/{bed_id}", json={"moisture_min": 80, "moisture_max": 60}, headers=owner_headers
    )
    assert wrong_range.status_code == 422

    assert client.get(beds_url, headers=owner_headers).json()[0]["name"] == "Bed 1"
    assert client.delete(f"{API}/beds/{bed_id}", headers=owner_headers).status_code == 204


def test_crop_profiles_are_managed_by_admin(
    client: TestClient, owner_headers: dict[str, str], admin_headers: dict[str, str]
) -> None:
    profile = {
        "code": "garlic",
        "name_uk": "Часник",
        "name_en": "Garlic",
        "moisture_min": 50,
        "moisture_max": 70,
        "root_depth_m": 0.2,
    }
    assert client.post(f"{API}/crop-profiles", json=profile, headers=owner_headers).status_code == 403
    assert client.post(f"{API}/crop-profiles", json=profile, headers=admin_headers).status_code == 201


def test_personal_data_export_and_account_deletion(
    client: TestClient, owner_headers: dict[str, str], garden: dict
) -> None:
    export = client.get(f"{API}/users/me/export", headers=owner_headers).json()
    assert export["user"]["email"] == "owner@example.com"
    assert [item["id"] for item in export["gardens"]] == [garden["id"]]

    assert client.delete(f"{API}/users/me", headers=owner_headers).status_code == 204
    assert client.get(f"{API}/users/me", headers=owner_headers).status_code == 401


def test_registered_user_can_be_promoted_to_admin(
    client: TestClient, owner_headers: dict[str, str], session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as session:
        service = UserService(session)
        service.promote_to_admin("OWNER@example.com")
        with pytest.raises(NotFoundError):
            service.promote_to_admin("unknown@example.com")
    assert client.get(f"{API}/users/me", headers=owner_headers).json()["role"] == "admin"
