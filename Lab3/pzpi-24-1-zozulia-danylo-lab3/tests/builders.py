"""Helpers that fill the database with the state of a garden for tests of the business logic."""

from collections.abc import Iterable
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_secret_token
from app.models import (
    Bed,
    CropProfile,
    Device,
    Garden,
    GardenMember,
    Measurement,
    MemberRole,
    Sensor,
    SensorType,
    User,
    UserRole,
    WateringEvent,
    WateringTrigger,
)


class GardenBuilder:
    """Garden with a device; beds, sensors, readings and waterings are added by tests."""

    def __init__(self, session: Session, now: datetime, **garden_fields) -> None:
        self.session, self.now = session, now
        self.owner = self.add_user("owner@example.com")
        fields = {"name": "Dacha", "daily_limit_l": 100, "reserve_l": 10, "tank_capacity_l": 200}
        self.garden = Garden(**{**fields, **garden_fields})
        self.garden.members.append(GardenMember(user=self.owner, role=MemberRole.OWNER))
        self.device = Device(
            serial="ESP32-0001", name="Controller", api_key_hash=hash_secret_token("key"), last_seen_at=now
        )
        self.garden.devices.append(self.device)
        self._save(self.garden)

    def add_user(self, email: str, **fields) -> User:
        return self._save(
            User(email=email, password_hash="-", full_name="User", consent_given_at=self.now, **fields)
        )

    def add_admin(self) -> User:
        return self.add_user("admin@example.com", role=UserRole.ADMIN)

    def add_member(self, email: str, role: MemberRole, **fields) -> User:
        user = self.add_user(email, **fields)
        self.garden.members.append(GardenMember(user=user, role=role))
        self.session.commit()
        return user

    def add_bed(self, name: str, crop: str | None = "tomato", area_m2: float = 1, **fields) -> Bed:
        """Bed with a moisture sensor."""
        profile = self.session.scalar(select(CropProfile).where(CropProfile.code == crop))
        bed = Bed(garden=self.garden, name=name, area_m2=area_m2, crop_profile=profile, **fields)
        self._save(bed)
        self.add_sensor(SensorType.SOIL_MOISTURE, bed)
        return bed

    def add_sensor(self, sensor_type: SensorType, bed: Bed | None = None) -> Sensor:
        sensor = Sensor(
            device=self.device,
            type=sensor_type,
            channel=len(self.device.sensors),
            bed_id=bed.id if bed else None,
        )
        return self._save(sensor)

    def moisture(
        self,
        bed: Bed,
        values: Iterable[float],
        last: datetime | None = None,
        step: timedelta = timedelta(hours=1),
    ) -> None:
        sensor = self.session.scalar(
            select(Sensor).where(Sensor.bed_id == bed.id, Sensor.type == SensorType.SOIL_MOISTURE)
        )
        self.readings(sensor, values, last, step)

    def readings(
        self,
        sensor: Sensor,
        values: Iterable[float],
        last: datetime | None = None,
        step: timedelta = timedelta(hours=1),
    ) -> None:
        """Readings with a constant step; the last of them is taken at the given time."""
        series = list(values)
        last = last or self.now
        self.session.add_all(
            Measurement(
                sensor_id=sensor.id,
                measured_at=last - step * (len(series) - 1 - index),
                raw_value=value,
                value=value,
            )
            for index, value in enumerate(series)
        )
        self.session.commit()

    def watering(self, bed: Bed, volume_l: float, started_at: datetime) -> WateringEvent:
        return self._save(
            WateringEvent(
                bed_id=bed.id,
                device_id=self.device.id,
                started_at=started_at,
                duration_s=300,
                volume_l=volume_l,
                trigger=WateringTrigger.AUTO,
            )
        )

    def _save(self, entity):
        self.session.add(entity)
        self.session.commit()
        return entity
