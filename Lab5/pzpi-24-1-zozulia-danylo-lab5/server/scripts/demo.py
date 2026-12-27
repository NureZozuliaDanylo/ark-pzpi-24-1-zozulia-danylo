"""Demonstration garden: data of a simulated IoT device that go through the ordinary API.

Commands (the server must be running):
    python -m scripts.demo setup            create users, a garden, a device and the history of readings
                                            (existing users are kept, so setup may be repeated)
    python -m scripts.demo work --key KEY   receive watering commands and report that they are done

The history ends now. Three of four beds are dry. The last of them was watered three hours ago, but
its moisture did not rise, although water left the tank (a leak). Yesterday was cloudy.
"""

import argparse
import json
import math
import sys
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any
from zoneinfo import ZoneInfo

PASSWORD = "Garden2026!"
OWNER = {"email": "danylo@example.com", "full_name": "Данило Зозуля", "locale": "uk"}
CARETAKER = {
    "email": "olena@example.com",
    "full_name": "Олена Коваль",
    "locale": "en",
    "unit_system": "imperial",
}
GARDEN = {
    "garden": {
        "name": "Дача",
        "city": "Харків",
        "timezone": "Europe/Kyiv",
        "water_source": "tank",
        "tank_capacity_l": 200,
        "daily_limit_l": 60,
        "reserve_l": 20,
    },
    "beds": [
        {"name": "Томати", "area_m2": 1.2, "soil_type": "loam", "crop_code": "tomato"},
        {"name": "Салат", "area_m2": 0.8, "soil_type": "sand", "crop_code": "lettuce"},
        {"name": "Полуниця", "area_m2": 0.6, "soil_type": "loam", "crop_code": "strawberry"},
        {"name": "Пряні трави", "area_m2": 0.5, "soil_type": "clay", "crop_code": "herbs"},
    ],
}
CALIB_DRY, CALIB_WET = 3000, 1200
TANK_CHANNEL, LIGHT_CHANNEL = 4, 5

STEP = timedelta(minutes=15)
HISTORY = timedelta(hours=72)
MOISTURE_HISTORY = timedelta(hours=30)
WATERING_AGE = timedelta(hours=3)
WATERING_L = 6
TANK_LEVEL_L = 56
BATCH_SIZE = 400
# Moisture now (percent) and its loss per hour for the beds in the order of GARDEN.
MOISTURE_NOW = ((56.0, 0.6), (61.0, 0.8), (66.0, 0.6), (43.0, 0.5))


class Api:
    """Minimal JSON client of the server."""

    def __init__(self, url: str) -> None:
        self.url = f"{url}/api/v1"

    def call(self, method: str, path: str, body: Any = None, **headers: str) -> Any:
        request = urllib.request.Request(
            self.url + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", **headers},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            content = response.read()
        return json.loads(content) if content else None


def register(api: Api, user: dict[str, str]) -> None:
    """Create the account; on a server where it exists already (a repeated setup) keep the old one."""
    try:
        api.call("POST", "/auth/register", {**user, "password": PASSWORD, "consent": True})
    except urllib.error.HTTPError as error:
        if error.code != HTTPStatus.CONFLICT:
            raise


def setup(api: Api) -> None:
    for user in (OWNER, CARETAKER):
        register(api, user)
    token = api.call("POST", "/auth/login", {"email": OWNER["email"], "password": PASSWORD})["access_token"]
    owner = {"Authorization": f"Bearer {token}"}
    garden_id = api.call("POST", "/gardens/import", GARDEN, **owner)["id"]
    api.call(
        "POST", f"/gardens/{garden_id}/members", {"email": CARETAKER["email"], "role": "caretaker"}, **owner
    )
    beds = api.call("GET", f"/gardens/{garden_id}/beds", **owner)
    device = api.call(
        "POST",
        f"/gardens/{garden_id}/devices",
        {"serial": f"BW-DEMO-{garden_id}", "name": "Контролер поливу", "pump_flow_lpm": 6},
        **owner,
    )
    sensors = [
        {
            "type": "soil_moisture",
            "channel": channel,
            "bed_id": bed["id"],
            "calib_dry": CALIB_DRY,
            "calib_wet": CALIB_WET,
        }
        for channel, bed in enumerate(beds)
    ]
    sensors += [
        {"type": "water_level", "channel": TANK_CHANNEL},
        {"type": "light", "channel": LIGHT_CHANNEL},
    ]
    for sensor in sensors:
        api.call("POST", f"/devices/{device['id']}/sensors", sensor, **owner)
    send_history(api, device["api_key"], leaking_bed_id=beds[-1]["id"])
    print(f"Garden {garden_id} is ready. Users: {OWNER['email']}, {CARETAKER['email']}; password: {PASSWORD}")
    print(f"Device key: {device['api_key']}")


def send_history(api: Api, key: str, leaking_bed_id: int) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    readings = list(history(now))
    for start in range(0, len(readings), BATCH_SIZE):
        batch = {"firmware_version": "demo", "readings": readings[start : start + BATCH_SIZE]}
        api.call("POST", "/iot/measurements", batch, **{"X-Device-Key": key})
    report = {
        "bed_id": leaking_bed_id,
        "started_at": (now - WATERING_AGE).isoformat(),
        "duration_s": 60,
        "volume_l": WATERING_L,
    }
    api.call("POST", "/iot/watering-events", report, **{"X-Device-Key": key})


def history(now: datetime) -> Iterator[dict[str, Any]]:
    """Readings of all sensors with a constant step, the oldest first."""
    for index in range(HISTORY // STEP, -1, -1):
        moment = now - index * STEP
        hours_ago = index * STEP / timedelta(hours=1)
        yield reading(LIGHT_CHANNEL, moment, illuminance(moment, now))
        level = TANK_LEVEL_L + (WATERING_L if now - moment >= WATERING_AGE else 0)
        yield reading(TANK_CHANNEL, moment, level)
        if now - moment <= MOISTURE_HISTORY:
            for channel, (moisture, loss) in enumerate(MOISTURE_NOW):
                # A small periodic deviation looks like the noise of a real sensor.
                value = moisture + loss * hours_ago + 0.3 * math.sin(index)
                yield reading(channel, moment, CALIB_DRY - (CALIB_DRY - CALIB_WET) * value / 100)


def reading(channel: int, moment: datetime, raw_value: float) -> dict[str, Any]:
    return {"channel": channel, "measured_at": moment.isoformat(), "raw_value": round(raw_value, 1)}


def illuminance(moment: datetime, now: datetime) -> float:
    """Bright days from 7:00 to 19:00 local time; yesterday is cloudy."""
    zone = ZoneInfo(GARDEN["garden"]["timezone"])
    local = moment.astimezone(zone)
    hour = local.hour + local.minute / 60
    if not 7 < hour < 19:
        return 0
    is_yesterday = (now.astimezone(zone).date() - local.date()).days == 1
    return math.sin((hour - 7) / 12 * math.pi) * (9_000 if is_yesterday else 45_000)


def work(api: Api, key: str) -> None:
    """Do one cycle of the device: receive commands, run the pump and report the result."""
    headers = {"X-Device-Key": key}
    commands = api.call("GET", "/iot/commands", **headers)
    for command in commands:
        pump_s = command["pulse_count"] * command["pulse_s"]
        print(
            f"Command {command['id']}: bed {command['bed_id']}, {command['volume_l']} L = "
            f"{command['pulse_count']} x {command['pulse_s']} s, pause {command['pause_s']} s"
        )
        result = {"success": True, "volume_l": command["volume_l"], "duration_s": pump_s}
        status = api.call("POST", f"/iot/commands/{command['id']}/ack", result, **headers)["status"]
        print(f"  result: {status}")
    if not commands:
        print("No new commands")


def main() -> int:
    parser = argparse.ArgumentParser(description="Demonstration garden with a simulated device.")
    parser.add_argument("command", choices=("setup", "work"))
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--key", help="device key printed by setup")
    arguments = parser.parse_args()
    api = Api(arguments.url)
    try:
        if arguments.command == "setup":
            setup(api)
        elif arguments.key:
            work(api, arguments.key)
        else:
            parser.error("--key is required")
    except urllib.error.HTTPError as error:
        print(f"{error.url}: {error.code} {error.read().decode()}", file=sys.stderr)
        return 1
    except urllib.error.URLError as error:
        print(f"The server is not available: {error.reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
