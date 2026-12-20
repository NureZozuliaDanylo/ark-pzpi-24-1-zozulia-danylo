"""IoT devices of a garden, sensors connected to them and stored measurements."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import InvalidValueError
from app.core.security import generate_secret_token, hash_secret_token
from app.core.timeutils import to_utc
from app.models import Device, Measurement, MemberRole, Sensor, User
from app.repositories import BedRepository, DeviceRepository, MeasurementRepository, SensorRepository
from app.schemas import DeviceCreate, DeviceRead, DeviceUpdate, DeviceWithKey, SensorCreate, SensorUpdate
from app.services.base import BaseService


class DeviceService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.devices = DeviceRepository(session)
        self.sensors = SensorRepository(session)
        self.measurements = MeasurementRepository(session)
        self.beds = BedRepository(session)

    # ------------------------------------------------------------ devices
    def list_devices(self, user: User, garden_id: int) -> Sequence[Device]:
        self.access.garden(garden_id, user, MemberRole.VIEWER)
        return self.devices.list(garden_id=garden_id, limit=100)

    def register_device(self, user: User, garden_id: int, payload: DeviceCreate) -> DeviceWithKey:
        """Register a controller; the API key is returned once and stored only as a hash."""
        self.access.garden(garden_id, user, MemberRole.OWNER)
        api_key = generate_secret_token()
        data = {**payload.model_dump(), "garden_id": garden_id, "api_key_hash": hash_secret_token(api_key)}
        device = self.devices.create(data)
        self._audit_device(user, "device.register", device)
        self.commit()
        return _with_key(device, api_key)

    def get_device(self, user: User, device_id: int) -> Device:
        return self.access.device(device_id, user, MemberRole.VIEWER)

    def update_device(self, user: User, device_id: int, payload: DeviceUpdate) -> Device:
        device = self.access.device(device_id, user, MemberRole.OWNER)
        data = payload.model_dump(exclude_unset=True)
        self.devices.update(device, data)
        self._audit_device(user, "device.update", device, fields=sorted(data))
        self.commit()
        return device

    def rotate_key(self, user: User, device_id: int) -> DeviceWithKey:
        """Issue a new API key; the previous key stops working immediately."""
        device = self.access.device(device_id, user, MemberRole.OWNER)
        api_key = generate_secret_token()
        self.devices.update(device, {"api_key_hash": hash_secret_token(api_key)})
        self._audit_device(user, "device.rotate_key", device)
        self.commit()
        return _with_key(device, api_key)

    def delete_device(self, user: User, device_id: int) -> None:
        device = self.access.device(device_id, user, MemberRole.OWNER)
        self.devices.delete(device)
        self._audit_device(user, "device.delete", device)
        self.commit()

    # ------------------------------------------------------------ sensors
    def list_sensors(self, user: User, device_id: int) -> Sequence[Sensor]:
        self.access.device(device_id, user, MemberRole.VIEWER)
        return self.sensors.list(device_id=device_id, limit=100)

    def create_sensor(self, user: User, device_id: int, payload: SensorCreate) -> Sensor:
        device = self.access.device(device_id, user, MemberRole.OWNER)
        self._check_bed_in_garden(payload.bed_id, device.garden_id)
        sensor = self.sensors.create({**payload.model_dump(), "device_id": device_id})
        self._audit_device(user, "sensor.create", device, sensor_id=sensor.id)
        self.commit()
        return sensor

    def update_sensor(self, user: User, sensor_id: int, payload: SensorUpdate) -> Sensor:
        """Bind the sensor to a bed or change its calibration values."""
        sensor = self.access.sensor(sensor_id, user, MemberRole.OWNER)
        self._check_bed_in_garden(payload.bed_id, sensor.device.garden_id)
        data = payload.model_dump(exclude_unset=True)
        self.sensors.update(sensor, data)
        self._audit_device(user, "sensor.update", sensor.device, sensor_id=sensor.id, fields=sorted(data))
        self.commit()
        return sensor

    def delete_sensor(self, user: User, sensor_id: int) -> None:
        sensor = self.access.sensor(sensor_id, user, MemberRole.OWNER)
        self._audit_device(user, "sensor.delete", sensor.device, sensor_id=sensor.id)
        self.sensors.delete(sensor)
        self.commit()

    def list_measurements(
        self,
        user: User,
        sensor_id: int,
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        limit: int,
        offset: int,
    ) -> Sequence[Measurement]:
        """Readings of a sensor for a period, newest first; bounds are converted to UTC."""
        self.access.sensor(sensor_id, user, MemberRole.VIEWER)
        return self.measurements.list_for_sensor(
            sensor_id,
            date_from=to_utc(date_from) if date_from else None,
            date_to=to_utc(date_to) if date_to else None,
            limit=limit,
            offset=offset,
        )

    def _audit_device(self, actor: User, action: str, device: Device, **details: Any) -> None:
        self.audit(actor, action, "device", device.id, garden_id=device.garden_id, **details)

    def _check_bed_in_garden(self, bed_id: int | None, garden_id: int) -> None:
        """A sensor can be bound only to a bed of the same garden."""
        if bed_id is None:
            return
        bed = self.beds.find(bed_id)
        if bed is None or bed.garden_id != garden_id:
            raise InvalidValueError("bed_id")


def _with_key(device: Device, api_key: str) -> DeviceWithKey:
    return DeviceWithKey(**DeviceRead.model_validate(device).model_dump(), api_key=api_key)
