"""Settings of the deployed server."""

import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    "given",
    [
        "postgres://bedwise:secret@db.internal/bedwise",
        "postgresql://bedwise:secret@db.internal/bedwise",
        "postgresql+psycopg://bedwise:secret@db.internal/bedwise",
    ],
)
def test_database_url_of_a_hosting_service_gets_the_psycopg_driver(given: str) -> None:
    settings = Settings(database_url=given, _env_file=None)

    assert settings.database_url == "postgresql+psycopg://bedwise:secret@db.internal/bedwise"


def test_other_databases_are_left_as_they_are() -> None:
    settings = Settings(database_url="sqlite:///:memory:", _env_file=None)

    assert settings.database_url == "sqlite:///:memory:"
