"""Tests of localized error messages."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.errors import CONFLICT_REASONS, ENTITY_NAMES, MESSAGES
from app.repositories.base import Repository

API = "/api/v1"


def test_catalogs_cover_all_locales_and_entities() -> None:
    locales = set(get_settings().supported_locales)
    for catalog in (MESSAGES, ENTITY_NAMES, CONFLICT_REASONS):
        assert all(set(texts) == locales for texts in catalog.values())
    assert {repository.entity_name for repository in Repository.__subclasses__()} <= set(ENTITY_NAMES)


def test_message_parameters_are_localized(
    client: TestClient, owner_headers: dict[str, str], garden: dict
) -> None:
    def error_message(method: str, path: str, language: str) -> str:
        headers = {**owner_headers, "Accept-Language": language}
        return client.request(method, f"{API}{path}", headers=headers).json()["error"]["message"]

    assert error_message("GET", "/gardens/999", "uk") == "Об'єкт «Город» не знайдено."
    assert error_message("GET", "/gardens/999", "en") == "Entity 'Garden' was not found."

    owner_id = client.get(f"{API}/users/me", headers=owner_headers).json()["id"]
    membership = f"/gardens/{garden['id']}/members/{owner_id}"
    assert "принаймні одного власника" in error_message("DELETE", membership, "uk")
    assert "at least one owner" in error_message("DELETE", membership, "en")
