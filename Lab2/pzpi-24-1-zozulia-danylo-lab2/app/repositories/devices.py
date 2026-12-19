"""Repositories of IoT devices, sensors and measurements."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select

from app.models import Device, Measurement, Sensor, SensorType
from app.repositories.base import Repository


class DeviceRepository(Repository[Device]):
    model = Device
    entity_name = "device"

    def find_by_key_hash(self, api_key_hash: str) -> Device | None:
        return self.find_one(api_key_hash=api_key_hash)


class SensorRepository(Repository[Sensor]):
    model = Sensor
    entity_name = "sensor"

    def find_soil_sensor_of_bed(self, bed_id: int) -> Sensor | None:
        """The soil moisture sensor bound to the bed (its device waters the bed)."""
        return self.find_one(bed_id=bed_id, type=SensorType.SOIL_MOISTURE)


class MeasurementRepository(Repository[Measurement]):
    model = Measurement
    entity_name = "measurement"

    def list_for_sensor(
        self,
        sensor_id: int,
        *,
        date_from: datetime | None,
        date_to: datetime | None,
        limit: int,
        offset: int,
    ) -> Sequence[Measurement]:
        """Readings of a sensor for a period (UTC bounds), newest first."""
        statement = select(Measurement).where(Measurement.sensor_id == sensor_id)
        if date_from is not None:
            statement = statement.where(Measurement.measured_at >= date_from)
        if date_to is not None:
            statement = statement.where(Measurement.measured_at <= date_to)
        return self.list(statement, order_by=(Measurement.measured_at.desc(),), limit=limit, offset=offset)

    def add_many(self, measurements: Sequence[Measurement]) -> None:
        """Insert a batch of readings in one flush."""
        self.session.add_all(measurements)
        self.flush()
