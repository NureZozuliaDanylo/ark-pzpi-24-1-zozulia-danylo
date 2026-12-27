"""Test fixtures: an isolated in-memory SQLite database for every test."""

import os

# Settings must point to SQLite before the application modules are imported.
os.environ.setdefault("BEDWISE_DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("BEDWISE_JWT_SECRET", "test-secret-key-with-enough-length-1234")
os.environ["BEDWISE_SCHEDULER_ENABLED"] = "false"

from collections.abc import Iterator  # noqa: E402

import bcrypt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.core.database import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base, User, UserRole  # noqa: E402
from app.seed import seed_crop_profiles  # noqa: E402

PASSWORD = "Str0ngPassw0rd"


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """The minimum bcrypt cost: tests check the logic, not the resistance to brute force."""
    real_gensalt = bcrypt.gensalt
    monkeypatch.setattr(bcrypt, "gensalt", lambda: real_gensalt(rounds=4))


@pytest.fixture
def session_factory() -> Iterator[sessionmaker[Session]]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # SQLite checks foreign keys (and ON DELETE CASCADE) only when asked to.
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_crop_profiles(session)
    yield factory
    engine.dispose()


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    app = create_app(init_database=False)

    def override_get_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client


def register_and_login(client: TestClient, email: str, full_name: str = "Test User") -> dict[str, str]:
    """Register a user and return the Authorization header for requests."""
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "full_name": full_name, "consent": True},
    )
    assert response.status_code == 201, response.text
    token = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).json()
    return {"Authorization": f"Bearer {token['access_token']}"}


@pytest.fixture
def owner_headers(client: TestClient) -> dict[str, str]:
    return register_and_login(client, "owner@example.com", "Garden Owner")


@pytest.fixture
def admin_headers(client: TestClient, session_factory: sessionmaker[Session]) -> dict[str, str]:
    headers = register_and_login(client, "admin@example.com", "Admin")
    with session_factory() as session:
        admin = session.query(User).filter_by(email="admin@example.com").one()
        admin.role = UserRole.ADMIN
        session.commit()
    return headers


@pytest.fixture
def garden(client: TestClient, owner_headers: dict[str, str]) -> dict:
    response = client.post(
        "/api/v1/gardens", json={"name": "Dacha", "city": "Kharkiv"}, headers=owner_headers
    )
    assert response.status_code == 201, response.text
    return response.json()
