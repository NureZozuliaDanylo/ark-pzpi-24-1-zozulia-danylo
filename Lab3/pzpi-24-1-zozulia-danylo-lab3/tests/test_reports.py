"""Tests of the business logic through the API: plans, safety rules, statistics, transfer of data."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.i18n import collation_key
from app.core.timeutils import utc_now
from app.models import GardenMember, MemberRole, SensorType, User, WateringCommand
from app.services.automation import AutomationService
from tests.builders import GardenBuilder
from tests.conftest import register_and_login

API = "/api/v1"
DEVICE_KEY = {"X-Device-Key": "key"}
TANK_REASON = "watering would take the tank below the reserve."


@pytest.fixture
def ids(client: TestClient, session_factory: sessionmaker[Session]) -> dict[str, int]:
    """Garden with a dry bed, a full tank and readings of the last hours."""
    with session_factory() as session:
        builder = GardenBuilder(session, utc_now())
        bed = builder.add_bed("Bed", crop="lettuce")
        builder.moisture(bed, [70 - hour for hour in range(12)])
        builder.readings(builder.add_sensor(SensorType.WATER_LEVEL), [150] * 3)
        return {"garden": builder.garden.id, "bed": bed.id}


@pytest.fixture
def headers(
    client: TestClient, ids: dict[str, int], session_factory: sessionmaker[Session]
) -> dict[str, str]:
    """A registered user who becomes an owner of the prepared garden."""
    authorization = register_and_login(client, "user@example.com")
    with session_factory() as session:
        user = session.query(User).filter_by(email="user@example.com").one()
        session.add(GardenMember(garden_id=ids["garden"], user_id=user.id, role=MemberRole.OWNER))
        session.commit()
    return authorization


def test_plan_is_applied_and_executed(client: TestClient, ids: dict[str, int], headers: dict) -> None:
    plan = client.get(f"{API}/gardens/{ids['garden']}/irrigation-plan", headers=headers).json()
    item = plan["beds"][0]
    assert (item["decision"], plan["tank_level_l"], plan["available_l"]) == ("water", 150, 100)
    assert item["pump_s"] == item["pulse_count"] * item["pulse_s"] > 0

    commands = client.post(f"{API}/gardens/{ids['garden']}/irrigation-plan/apply", headers=headers).json()
    assert commands[0]["volume_l"] == item["allocated_l"] and commands[0]["trigger"] == "auto"
    delivered = client.get(f"{API}/iot/commands", headers=DEVICE_KEY).json()
    assert delivered[0]["pulse_count"] == item["pulse_count"]
    after = client.get(f"{API}/gardens/{ids['garden']}/irrigation-plan", headers=headers).json()
    assert after["beds"][0]["decision"] == "command_open"
    journal = client.get(f"{API}/gardens/{ids['garden']}/journal?action=watering", headers=headers).json()
    assert journal[0]["action"] == "watering.plan"


def test_manual_watering_follows_safety_rules(client: TestClient, ids: dict[str, int], headers: dict) -> None:
    def water(volume: float) -> tuple[int, str]:
        response = client.post(
            f"{API}/beds/{ids['bed']}/watering-commands",
            json={"volume_l": volume},
            headers={**headers, "Accept-Language": "en"},
        )
        return response.status_code, response.json().get("error", {}).get("message", "")

    garden = f"{API}/gardens/{ids['garden']}"
    assert water(51)[0] == 422
    client.patch(garden, json={"reserve_l": 120}, headers=headers)
    assert water(40) == (409, "The operation cannot be performed: " + TANK_REASON)
    client.patch(garden, json={"reserve_l": 10, "daily_limit_l": 30}, headers=headers)
    assert "daily water limit" in water(40)[1]
    assert water(20)[0] == 201
    assert "daily water limit" in water(20)[1]  # the open command has already reserved 20 L
    client.patch(f"{API}/beds/{ids['bed']}", json={"moisture_min": 10, "moisture_max": 20}, headers=headers)
    assert "already wet" in water(5)[1]


def test_late_report_about_expired_command(
    client: TestClient, ids: dict[str, int], headers: dict, session_factory: sessionmaker[Session]
) -> None:
    command = client.post(f"{API}/gardens/{ids['garden']}/irrigation-plan/apply", headers=headers).json()[0]
    with session_factory() as session:
        session.get(WateringCommand, command["id"]).created_at -= timedelta(hours=7)
        session.commit()
        assert AutomationService(session).run_cycle().commands_expired == 1
    report = {"success": True, "volume_l": 5, "duration_s": 200}
    path = f"{API}/iot/commands/{command['id']}/ack"
    assert client.post(path, json=report, headers=DEVICE_KEY).json()["status"] == "done"
    assert client.post(path, json=report, headers=DEVICE_KEY).status_code == 409


def test_forecast(client: TestClient, ids: dict[str, int], headers: dict) -> None:
    client.patch(f"{API}/beds/{ids['bed']}", json={"moisture_min": 50}, headers=headers)
    forecast = client.get(f"{API}/beds/{ids['bed']}/forecast", headers=headers).json()
    assert forecast["rate_per_hour"] == pytest.approx(1)
    assert forecast["hours_to_limit"] == pytest.approx(9, abs=0.1)
    assert forecast["r_squared"] == pytest.approx(1)
    light = client.get(f"{API}/beds/{ids['bed']}/light", headers=headers).json()
    assert (light["required_hours"], light["days"]) == (4, [])


def test_statistics_in_user_units(client: TestClient, ids: dict[str, int], headers: dict) -> None:
    for minutes in (10, 5):
        started_at = (utc_now() - timedelta(minutes=minutes)).isoformat()
        report = {"bed_id": ids["bed"], "started_at": started_at, "duration_s": 60, "volume_l": 7.571}
        assert client.post(f"{API}/iot/watering-events", json=report, headers=DEVICE_KEY).status_code == 201
    path = f"{API}/gardens/{ids['garden']}/statistics"
    metric = client.get(path, params={"group_by": "season"}, headers=headers).json()
    assert metric["total_volume"] == 15.14 and metric["volume_unit"] == "l"
    assert sum(row["watering_count"] for row in metric["rows"]) == 2
    client.patch(f"{API}/users/me", json={"unit_system": "imperial"}, headers=headers)
    imperial = client.get(path, params={"group_by": "season"}, headers=headers).json()
    assert imperial["total_volume"] == 4 and imperial["area_unit"] == "ft2"

    table = client.get(f"{path}.csv", headers=headers).content.decode("utf-8")
    assert table.startswith("\ufeffperiod_start,bed,watering_count,volume_gal,volume_gal_per_ft2")
    readings = client.get(f"{API}/gardens/{ids['garden']}/measurements.csv", headers=headers)
    assert len(readings.text.splitlines()) == 1 + 12 + 3
    too_long = {"date_from": "2020-01-01", "date_to": "2026-01-01"}
    assert client.get(path, params=too_long, headers=headers).status_code == 422


def test_garden_export_and_import(client: TestClient, ids: dict[str, int], headers: dict) -> None:
    task = {"type": "other", "title": "Weeding", "due_at": "2026-01-01T08:00:00Z", "bed_id": ids["bed"]}
    client.post(f"{API}/gardens/{ids['garden']}/tasks", json=task, headers=headers)
    exported = client.get(f"{API}/gardens/{ids['garden']}/export", headers=headers).json()
    assert exported["beds"][0]["crop_code"] == "lettuce" and exported["tasks"][0]["bed"] == "Bed"
    assert "api_key" not in str(exported)

    created = client.post(f"{API}/gardens/import", json=exported, headers=headers)
    assert created.status_code == 201 and created.json()["id"] != ids["garden"]
    copy = client.get(f"{API}/gardens/{created.json()['id']}/export", headers=headers).json()
    assert (copy["garden"], copy["beds"]) == (exported["garden"], exported["beds"])

    gardens = len(client.get(f"{API}/gardens", headers=headers).json())
    for change in ({"crop_code": "unknown"}, {"moisture_min": 90, "moisture_max": 10}):
        wrong = {**exported, "beds": [{**exported["beds"][0], **change}]}
        assert client.post(f"{API}/gardens/import", json=wrong, headers=headers).status_code == 422
    assert len(client.get(f"{API}/gardens", headers=headers).json()) == gardens


def test_notifications_belong_to_their_user(
    client: TestClient, ids: dict[str, int], headers: dict, session_factory: sessionmaker[Session]
) -> None:
    client.patch(f"{API}/gardens/{ids['garden']}", json={"reserve_l": 160}, headers=headers)
    with session_factory() as session:
        AutomationService(session).run_cycle()
    items = client.get(f"{API}/notifications", headers=headers).json()
    low_tank = next(item for item in items if item["type"] == "low_tank")
    assert "150 л" in low_tank["message"]
    stranger = register_and_login(client, "stranger@example.com")
    path = f"{API}/notifications/{low_tank['id']}/read"
    assert client.post(path, headers=stranger).status_code == 404
    assert client.post(path, headers=headers).json()["read_at"] is not None
    unread = client.get(f"{API}/notifications?unread_only=true", headers=headers).json()
    assert low_tank["id"] not in [item["id"] for item in unread]
    personal_data = client.get(f"{API}/users/me/export", headers=headers).json()
    assert len(personal_data["notifications"]) == len(items) and personal_data["actions"]


def test_locales_and_alphabetical_order(client: TestClient, owner_headers: dict[str, str]) -> None:
    locales = {item["code"]: item for item in client.get(f"{API}/locales").json()}
    assert (locales["uk"]["first_weekday"], locales["en"]["first_weekday"]) == (1, 7)
    assert locales["uk"]["text_direction"] == "ltr"
    words = ["Їжак", "Яблуко", "Ґанок", "Гарбуз", "Єнот", "Диня", "Індик"]
    expected = ["Гарбуз", "Ґанок", "Диня", "Єнот", "Індик", "Їжак", "Яблуко"]
    assert sorted(words, key=lambda word: collation_key(word, "uk")) == expected

    def crops() -> list[dict]:
        return client.get(f"{API}/crop-profiles", headers=owner_headers).json()

    assert crops()[0]["name_uk"] == "Капуста"
    client.patch(f"{API}/users/me", json={"locale": "en"}, headers=owner_headers)
    assert crops()[0]["name_en"] == "Cabbage"
