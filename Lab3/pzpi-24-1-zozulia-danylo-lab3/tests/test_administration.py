"""Tests of the administration functions."""

from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.csv_tools import read_csv, write_csv
from app.core.errors import ConflictError, ImportFormatError
from app.core.maintenance import maintenance_lock
from app.core.timeutils import utc_now
from app.scheduler import run_tick
from app.services import backups
from app.services.backups import BackupService
from tests.conftest import PASSWORD, register_and_login

API = "/api/v1"
ADMIN = f"{API}/admin"


@pytest.fixture(autouse=True)
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    return tmp_path


def my_id(client: TestClient, headers: dict[str, str]) -> int:
    return client.get(f"{API}/users/me", headers=headers).json()["id"]


def actions(client: TestClient, headers: dict[str, str], prefix: str) -> list[dict]:
    return client.get(f"{ADMIN}/audit", params={"action": prefix}, headers=headers).json()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/users"),
        ("GET", "/devices"),
        ("GET", "/settings"),
        ("GET", "/audit"),
        ("GET", "/monitoring"),
        ("GET", "/backups"),
        ("GET", "/certificate"),
        ("GET", "/crop-profiles.csv"),
        ("POST", "/automation/run"),
        ("POST", "/backups"),
    ],
)
def test_administration_is_closed_for_users(
    client: TestClient, owner_headers: dict[str, str], method: str, path: str
) -> None:
    assert client.request(method, ADMIN + path, headers=owner_headers).status_code == 403
    assert client.request(method, ADMIN + path).status_code == 401


# ------------------------------------------------------------------ users
def test_block_and_unblock_user(
    client: TestClient, admin_headers: dict[str, str], owner_headers: dict[str, str]
) -> None:
    owner_id = my_id(client, owner_headers)
    credentials = {"email": "owner@example.com", "password": PASSWORD}
    refresh_token = client.post(f"{API}/auth/login", json=credentials).json()["refresh_token"]
    blocked = client.patch(f"{ADMIN}/users/{owner_id}", json={"is_active": False}, headers=admin_headers)
    assert blocked.json()["is_active"] is False
    assert client.get(f"{API}/users/me", headers=owner_headers).status_code == 401
    assert client.post(f"{API}/auth/login", json=credentials).status_code == 401
    refresh = client.post(f"{API}/auth/refresh", json={"refresh_token": refresh_token})
    assert refresh.status_code == 401
    client.patch(f"{ADMIN}/users/{owner_id}", json={"is_active": True}, headers=admin_headers)
    assert client.post(f"{API}/auth/login", json=credentials).status_code == 200
    assert [item["details"] for item in actions(client, admin_headers, "user.update")] == [
        {"is_active": True},
        {"is_active": False},
    ]


def test_admin_cannot_change_own_account(client: TestClient, admin_headers: dict[str, str]) -> None:
    path = f"{ADMIN}/users/{my_id(client, admin_headers)}"
    assert client.patch(path, json={"role": "user"}, headers=admin_headers).status_code == 409
    assert client.patch(path, json={"is_active": False}, headers=admin_headers).status_code == 409


def test_user_search(
    client: TestClient, admin_headers: dict[str, str], owner_headers: dict[str, str]
) -> None:
    def emails(**params) -> list[str]:
        users = client.get(f"{ADMIN}/users", params=params, headers=admin_headers).json()
        return [item["email"] for item in users]

    assert emails(text="OWNER") == ["owner@example.com"]
    assert emails(role="admin") == ["admin@example.com"]
    assert emails(text="%") == []  # wildcards of the query language are ordinary characters


# ------------------------------------------------------------------ devices and parameters
def test_blocked_device_loses_access(
    client: TestClient, admin_headers: dict[str, str], owner_headers: dict[str, str], garden: dict
) -> None:
    device = client.post(
        f"{API}/gardens/{garden['id']}/devices",
        json={"serial": "ESP32-0001", "name": "Controller"},
        headers=owner_headers,
    ).json()
    key = {"X-Device-Key": device["api_key"]}
    assert client.get(f"{API}/iot/config", headers=key).status_code == 200
    assert client.get(f"{ADMIN}/devices", headers=admin_headers).json()[0]["online"] is True
    path = f"{ADMIN}/devices/{device['id']}"
    assert client.patch(path, json={"status": "blocked"}, headers=admin_headers).status_code == 200
    assert client.get(f"{API}/iot/config", headers=key).status_code == 401


def test_system_parameters(client: TestClient, admin_headers: dict[str, str]) -> None:
    path = f"{ADMIN}/settings/max_single_volume_l"
    changed = client.put(path, json={"value": 20}, headers=admin_headers).json()
    assert (changed["value"], changed["default"]) == (20, 50)
    assert client.put(path, json={"value": 5000}, headers=admin_headers).status_code == 422
    assert (
        client.put(f"{ADMIN}/settings/unknown", json={"value": 1}, headers=admin_headers).status_code == 422
    )

    values = client.get(f"{ADMIN}/settings/export", headers=admin_headers).json()["values"]
    assert values["max_single_volume_l"] == 20
    wrong = {"values": {"min_dose_l": 1, "ema_alpha": 7}}
    assert client.post(f"{ADMIN}/settings/import", json=wrong, headers=admin_headers).status_code == 422
    assert client.get(f"{ADMIN}/settings/export", headers=admin_headers).json()["values"] == values

    assert client.delete(path, headers=admin_headers).status_code == 204
    settings = {item["key"]: item for item in client.get(f"{ADMIN}/settings", headers=admin_headers).json()}
    assert settings["max_single_volume_l"]["value"] == 50
    assert settings["ema_alpha"]["description"] == "Коефіцієнт експоненційного згладжування"


# ------------------------------------------------------------------ journal and monitoring
def test_monitoring_and_automation(client: TestClient, admin_headers: dict[str, str], garden: dict) -> None:
    cycle = client.post(f"{ADMIN}/automation/run", headers=admin_headers).json()
    assert (cycle["gardens"], cycle["failed_gardens"]) == (1, 0)
    state = client.get(f"{ADMIN}/monitoring", headers=admin_headers).json()
    assert (state["users_total"], state["gardens_total"]) == (2, 1)
    assert state["last_cycle"]["gardens"] == 1
    journal = client.get(f"{ADMIN}/audit.csv", headers=admin_headers)
    assert journal.headers["content-type"].startswith("text/csv")
    assert "garden.create" in journal.text and "automation.run" in journal.text


def test_maintenance_operations_exclude_each_other(
    client: TestClient, admin_headers: dict[str, str], session_factory: sessionmaker[Session]
) -> None:
    engine = session_factory.kw["bind"]
    with maintenance_lock(engine):
        response = client.post(f"{ADMIN}/automation/run", headers=admin_headers)
        assert response.status_code == 409
        with pytest.raises(ConflictError), maintenance_lock(engine):
            pass
    assert client.post(f"{ADMIN}/automation/run", headers=admin_headers).status_code == 200


def test_scheduler_tick_survives_errors(
    session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run_tick(session_factory) == 300

    def fail(*_args) -> None:
        raise RuntimeError("test failure")

    monkeypatch.setattr("app.scheduler.run_automation_cycle", fail)
    monkeypatch.setattr(BackupService, "create_scheduled_backup", fail)
    assert run_tick(session_factory) == 300


# ------------------------------------------------------------------ backups
def test_backups_need_postgresql_tools(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.post(f"{ADMIN}/backups", headers=admin_headers)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "backup_unavailable"


def test_backup_files(
    client: TestClient,
    admin_headers: dict[str, str],
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    data_dir: Path,
) -> None:
    """The external program is replaced, everything else works as usual."""

    def fake_tool(_self: BackupService, tool: str, *arguments: str) -> None:
        assert tool == "pg_dump"
        target = next(item for item in arguments if item.startswith("--file="))
        Path(target.removeprefix("--file=")).write_bytes(b"dump")

    monkeypatch.setattr(BackupService, "_run_tool", fake_tool)
    monkeypatch.setattr(BackupService, "is_available", lambda _self: True)
    client.put(f"{ADMIN}/settings/backup_keep_count", json={"value": 2}, headers=admin_headers)
    names = [client.post(f"{ADMIN}/backups", headers=admin_headers).json()["name"] for _ in range(3)]
    stored = [item["name"] for item in client.get(f"{ADMIN}/backups", headers=admin_headers).json()]
    assert stored == [names[2], names[1]]  # the oldest one is deleted
    assert client.get(f"{ADMIN}/backups/{names[2]}", headers=admin_headers).content == b"dump"
    assert client.delete(f"{ADMIN}/backups/{names[1]}", headers=admin_headers).status_code == 204

    (data_dir / "secret.txt").write_text("secret")
    for name in ("..%2Fsecret.txt", "secret.txt", names[0]):
        assert client.get(f"{ADMIN}/backups/{name}", headers=admin_headers).status_code == 404

    with session_factory() as session:
        service = BackupService(session)
        assert service.create_scheduled_backup(utc_now()) is None
        assert service.create_scheduled_backup(utc_now() + timedelta(hours=25)) is not None


def test_password_is_not_in_command_line(
    session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    url = make_url("postgresql+psycopg://bedwise:s3cret@db:5433/garden")
    monkeypatch.setattr(BackupService, "is_available", lambda _self: True)
    monkeypatch.setattr(BackupService, "engine", SimpleNamespace(url=url))
    monkeypatch.setattr(
        backups.subprocess, "run", lambda command, **options: calls.append((command, options))
    )
    with session_factory() as session:
        BackupService(session)._run_tool("pg_dump", "--format=custom")
    command, options = calls[0]
    assert command == ["pg_dump", "--dbname=garden", "--format=custom"]
    assert options["env"]["PGPASSWORD"] == "s3cret" and options["env"]["PGPORT"] == "5433"


# ------------------------------------------------------------------ certificates
def test_certificates(client: TestClient, admin_headers: dict[str, str], data_dir: Path) -> None:
    path = f"{ADMIN}/certificate"
    assert client.get(path, headers=admin_headers).status_code == 404
    created = client.post(
        f"{path}/self-signed", json={"domain": "bedwise.local", "valid_days": 30}, headers=admin_headers
    ).json()
    assert created["domains"] == ["bedwise.local"] and created["self_signed"] and created["days_left"] == 29
    assert (
        client.get(path, headers=admin_headers).json()["fingerprint_sha256"] == created["fingerprint_sha256"]
    )

    directory = data_dir / "certificates"
    certificate, key = (directory / "fullchain.pem").read_text(), (directory / "privkey.pem").read_text()
    pair = {"certificate_pem": certificate, "private_key_pem": key}
    assert client.put(path, json=pair, headers=admin_headers).status_code == 200

    foreign_key = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    wrong_key = client.put(
        path, json={**pair, "private_key_pem": foreign_key.decode()}, headers=admin_headers
    )
    assert wrong_key.status_code == 422 and "не відповідає" in wrong_key.json()["error"]["message"]
    damaged = client.put(path, json={**pair, "certificate_pem": "text"}, headers=admin_headers)
    assert damaged.status_code == 422
    assert "PRIVATE KEY" not in client.get(path, headers=admin_headers).text


# ------------------------------------------------------------------ CSV
def test_crop_profiles_csv(client: TestClient, admin_headers: dict[str, str]) -> None:
    path = f"{ADMIN}/crop-profiles.csv"
    headers = {**admin_headers, "Content-Type": "text/csv"}
    content = client.get(path, headers=admin_headers).content.decode("utf-8-sig")
    content = content.replace("tomato,Томат", "tomato,Помідор") + "basil,Базилік,Basil,50,70,0.15,1,6\r\n"
    result = client.put(path, content=content.encode(), headers=headers)
    assert result.json() == {"created": 1, "updated": 9}
    names = [item["name_uk"] for item in client.get(f"{API}/crop-profiles", headers=admin_headers).json()]
    assert "Помідор" in names and names[0] == "Базилік"

    wrong = content + "dill,Кріп,Dill,90,70,0.15,1,6\r\n"
    assert client.put(path, content=wrong.encode(), headers=headers).status_code == 422
    assert client.put(path, content=b"\xff\xfe", headers=headers).status_code == 422
    assert client.put(path, content=b"code\r\ndill\r\n", headers=headers).status_code == 422


def test_csv_cells_cannot_become_formulas() -> None:
    text = write_csv(["name", "value"], [["=1+1", -5]])
    assert text == "\ufeffname,value\r\n'=1+1,-5\r\n"
    assert read_csv(text.encode(), ["name"]) == [(2, {"name": "=1+1", "value": "-5"})]
    with pytest.raises(ImportFormatError):
        read_csv(b"name,value\r\nonly one\r\n", ["name"])


def test_second_admin_can_be_demoted(client: TestClient, admin_headers: dict[str, str]) -> None:
    second = register_and_login(client, "second@example.com")
    path = f"{ADMIN}/users/{my_id(client, second)}"
    assert client.patch(path, json={"role": "admin"}, headers=admin_headers).json()["role"] == "admin"
    assert client.get(f"{ADMIN}/users", headers=second).status_code == 200
    assert client.patch(path, json={"role": "user"}, headers=admin_headers).json()["role"] == "user"
