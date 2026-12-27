"""Repositories of IoT devices, sensors and measurements."""

from collections.abc import Iterator, Sequence
from datetime import datetime

from sqlalchemy import or_, select

from app.models import Device, Measurement, Sensor, SensorType
from app.repositories.base import Repository

READ_PORTION = 1000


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

    def find_level_sensor(self, garden_id: int) -> Sensor | None:
        """The water level sensor of the garden tank."""
        statement = (
            select(Sensor)
            .join(Device)
            .where(Device.garden_id == garden_id, Sensor.type == SensorType.WATER_LEVEL)
            .order_by(Sensor.id)
        )
        return self.session.scalars(statement).first()

    def find_light_sensor(self, garden_id: int, bed_id: int) -> Sensor | None:
        """The light sensor of the bed or, if there is none, the common sensor of the garden."""
        statement = (
            select(Sensor)
            .join(Device)
            .where(
                Device.garden_id == garden_id,
                Sensor.type == SensorType.LIGHT,
                or_(Sensor.bed_id == bed_id, Sensor.bed_id.is_(None)),
            )
            .order_by(Sensor.bed_id.is_(None), Sensor.id)
        )
        return self.session.scalars(statement).first()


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

    def series(
        self, sensor_id: int, start: datetime, end: datetime, *, include_start: bool = True
    ) -> list[tuple[datetime, float]]:
        """Pairs (time, normalized value) for the period in chronological order."""
        after_start = Measurement.measured_at >= start if include_start else Measurement.measured_at > start
        statement = (
            select(Measurement.measured_at, Measurement.value)
            .where(Measurement.sensor_id == sensor_id, after_start, Measurement.measured_at <= end)
            .order_by(Measurement.measured_at)
        )
        return [(measured_at, value) for measured_at, value in self.session.execute(statement)]

    def iterate_for_garden(
        self, garden_id: int, start: datetime, end: datetime
    ) -> Iterator[tuple[int, int | None, SensorType, datetime, float, float]]:
        """Rows (sensor, bed, type, time, raw value, value) of all sensors, read in portions."""
        statement = (
            select(
                Sensor.id,
                Sensor.bed_id,
                Sensor.type,
                Measurement.measured_at,
                Measurement.raw_value,
                Measurement.value,
            )
            .join(Sensor, Measurement.sensor_id == Sensor.id)
            .join(Device, Sensor.device_id == Device.id)
            .where(
                Device.garden_id == garden_id,
                Measurement.measured_at >= start,
                Measurement.measured_at < end,
            )
            .order_by(Measurement.measured_at, Measurement.id)
        )
        for row in self.session.execute(statement.execution_options(yield_per=READ_PORTION)):
            yield tuple(row)

    def add_many(self, measurements: Sequence[Measurement]) -> None:
        """Insert a batch of readings in one flush."""
        self.session.add_all(measurements)
        self.flush()
