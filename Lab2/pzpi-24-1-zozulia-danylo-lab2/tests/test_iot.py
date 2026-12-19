"""Tests of devices, sensors, the IoT protocol, watering and care tasks."""

import pytest
from fastapi.testclient import TestClient

from app.services.normalization import moisture_percent

API = "/api/v1"


@pytest.fixture
def setup(client: TestClient, owner_headers: dict[str, str], garden: dict) -> dict:
    """Garden with one bed, one device and a moisture sensor bound to the bed."""
    bed = client.post(
        f"{API}/gardens/{garden['id']}/beds", json={"name": "Bed A", "area_m2": 1}, headers=owner_headers
    ).json()
    device = client.post(
        f"{API}/gardens/{garden['id']}/devices",
        json={"serial": "ESP32-0001", "name": "Controller"},
        headers=owner_headers,
    ).json()
    sensor = client.post(
        f"{API}/devices/{device['id']}/sensors",
        json={
            "type": "soil_moisture",
            "channel": 0,
            "bed_id": bed["id"],
            "calib_dry": 3000,
            "calib_wet": 1000,
        },
        headers=owner_headers,
    ).json()
    return {"bed": bed, "device": device, "sensor": sensor, "key": {"X-Device-Key": device["api_key"]}}


def test_moisture_percent_formula() -> None:
    assert moisture_percent(3000, 3000, 1000) == 0
    assert moisture_percent(2000, 3000, 1000) == 50
    assert moisture_percent(500, 3000, 1000) == 100  # clamped to the valid range


def test_device_key_is_required(client: TestClient) -> None:
    assert client.get(f"{API}/iot/config").status_code == 401
    assert client.get(f"{API}/iot/config", headers={"X-Device-Key": "fake"}).status_code == 401


def test_device_gets_config(client: TestClient, setup: dict) -> None:
    config = client.get(f"{API}/iot/config", headers=setup["key"]).json()
    assert config["device_id"] == setup["device"]["id"]
    assert config["sensors"][0]["bed_id"] == setup["bed"]["id"]


def test_measurements_are_normalized_and_stored(
    client: TestClient, owner_headers: dict[str, str], setup: dict
) -> None:
    batch = {
        "firmware_version": "0.1.0",
        "readings": [
            {"channel": 0, "measured_at": "2026-11-18T10:00:00Z", "raw_value": 2000},
            {"channel": 7, "measured_at": "2026-11-18T10:00:00Z", "raw_value": 1},
        ],
    }
    result = client.post(f"{API}/iot/measurements", json=batch, headers=setup["key"]).json()
    assert result == {"accepted": 1, "skipped": 1}

    readings = client.get(f"{API}/sensors/{setup['sensor']['id']}/measurements", headers=owner_headers).json()
    assert readings[0]["value"] == 50
    device = client.get(f"{API}/devices/{setup['device']['id']}", headers=owner_headers).json()
    assert device["firmware_version"] == "0.1.0"
    assert device["last_seen_at"] is not None


def test_manual_watering_command_cycle(
    client: TestClient, owner_headers: dict[str, str], setup: dict
) -> None:
    bed_id = setup["bed"]["id"]
    command = client.post(
        f"{API}/beds/{bed_id}/watering-commands", json={"volume_l": 5}, headers=owner_headers
    ).json()
    assert command["status"] == "pending"

    delivered = client.get(f"{API}/iot/commands", headers=setup["key"]).json()
    assert [item["id"] for item in delivered] == [command["id"]]
    assert client.get(f"{API}/iot/commands", headers=setup["key"]).json() == []  # not delivered twice

    ack = client.post(
        f"{API}/iot/commands/{command['id']}/ack",
        json={"success": True, "volume_l": 5, "duration_s": 200},
        headers=setup["key"],
    )
    assert ack.json()["status"] == "done"
    events = client.get(f"{API}/beds/{bed_id}/watering-events", headers=owner_headers).json()
    assert events[0]["volume_l"] == 5 and events[0]["trigger"] == "manual"


def test_watering_volume_limit(client: TestClient, owner_headers: dict[str, str], setup: dict) -> None:
    response = client.post(
        f"{API}/beds/{setup['bed']['id']}/watering-commands", json={"volume_l": 500}, headers=owner_headers
    )
    assert response.status_code == 422


def test_rotated_key_replaces_old_one(client: TestClient, owner_headers: dict[str, str], setup: dict) -> None:
    rotated = client.post(f"{API}/devices/{setup['device']['id']}/rotate-key", headers=owner_headers).json()
    assert client.get(f"{API}/iot/config", headers=setup["key"]).status_code == 401
    assert client.get(f"{API}/iot/config", headers={"X-Device-Key": rotated["api_key"]}).status_code == 200


def test_care_task_completion(client: TestClient, owner_headers: dict[str, str], garden: dict) -> None:
    task = client.post(
        f"{API}/gardens/{garden['id']}/tasks",
        json={"type": "refill_tank", "title": "Refill the barrel", "due_at": "2026-11-20T08:00:00+02:00"},
        headers=owner_headers,
    ).json()
    assert task["due_at"].startswith("2026-11-20T06:00:00")  # stored in UTC

    done = client.patch(f"{API}/tasks/{task['id']}", json={"status": "done"}, headers=owner_headers).json()
    assert done["status"] == "done" and done["completed_at"] is not None

    open_tasks = client.get(f"{API}/gardens/{garden['id']}/tasks?status=open", headers=owner_headers).json()
    assert open_tasks == []
