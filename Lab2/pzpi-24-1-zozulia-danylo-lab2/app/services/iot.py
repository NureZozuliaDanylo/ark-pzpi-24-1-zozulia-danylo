"""Server side of the protocol with IoT controllers.

Typical device cycle:
    1. download settings on start-up;
    2. send buffered readings;
    3. receive pending watering commands;
    4. report the result of each command;
    5. report watering performed autonomously.
"""

from collections.abc import Mapping, Sequence

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, InvalidValueError, NotFoundError
from app.core.timeutils import utc_now
from app.models import (
    Bed,
    CommandStatus,
    Device,
    Measurement,
    Sensor,
    WateringCommand,
    WateringEvent,
    WateringTrigger,
)
from app.repositories import (
    BedRepository,
    MeasurementRepository,
    WateringCommandRepository,
    WateringEventRepository,
)
from app.schemas import (
    IotBatchResult,
    IotCommandAck,
    IotConfig,
    IotMeasurementsBatch,
    IotSensorConfig,
    IotWateringReport,
)
from app.services.base import BaseService
from app.services.normalization import normalize_reading

OPEN_COMMAND_STATUSES = (CommandStatus.PENDING, CommandStatus.SENT)


class IotService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.beds = BedRepository(session)
        self.measurements = MeasurementRepository(session)
        self.commands = WateringCommandRepository(session)
        self.events = WateringEventRepository(session)

    def get_config(self, device: Device) -> IotConfig:
        """Settings the device keeps in flash memory for autonomous operation."""
        sensors = sorted(device.sensors, key=lambda item: item.channel)
        return IotConfig(
            device_id=device.id,
            measure_interval_s=device.measure_interval_s,
            pump_flow_lpm=device.pump_flow_lpm,
            daily_limit_l=device.garden.daily_limit_l,
            reserve_l=device.garden.reserve_l,
            server_time=utc_now(),
            sensors=[self._sensor_config(sensor) for sensor in sensors],
        )

    def store_measurements(self, device: Device, payload: IotMeasurementsBatch) -> IotBatchResult:
        """Normalize and store a batch of readings; readings of unknown channels are skipped."""
        if len(payload.readings) > get_settings().max_measurements_batch:
            raise InvalidValueError("readings")
        sensors_by_channel: Mapping[int, Sensor] = {sensor.channel: sensor for sensor in device.sensors}
        measurements = [
            Measurement(
                sensor_id=sensors_by_channel[reading.channel].id,
                measured_at=reading.measured_at,
                raw_value=reading.raw_value,
                value=normalize_reading(sensors_by_channel[reading.channel], reading.raw_value),
            )
            for reading in payload.readings
            if reading.channel in sensors_by_channel
        ]
        self.measurements.add_many(measurements)
        if payload.firmware_version:
            device.firmware_version = payload.firmware_version
        self.commit()
        return IotBatchResult(accepted=len(measurements), skipped=len(payload.readings) - len(measurements))

    def deliver_commands(self, device: Device) -> Sequence[WateringCommand]:
        """Return pending commands and mark them as sent to the device."""
        commands = self.commands.list_pending_for_device(device.id)
        sent_at = utc_now()
        for command in commands:
            command.status = CommandStatus.SENT
            command.sent_at = sent_at
        self.commit()
        return commands

    def acknowledge_command(self, device: Device, command_id: int, payload: IotCommandAck) -> WateringCommand:
        """Close a command; on success a watering event is recorded in the same transaction."""
        command = self.commands.find(command_id)
        if command is None or command.device_id != device.id:
            raise NotFoundError("watering_command")
        if command.status not in OPEN_COMMAND_STATUSES:
            raise ConflictError("the command is already completed")
        command.completed_at = utc_now()
        if payload.success:
            command.status = CommandStatus.DONE
            self.events.add(
                WateringEvent(
                    bed_id=command.bed_id,
                    device_id=device.id,
                    command_id=command.id,
                    started_at=payload.started_at or command.completed_at,
                    duration_s=payload.duration_s,
                    volume_l=payload.volume_l,
                    trigger=command.trigger,
                )
            )
        else:
            command.status = CommandStatus.REJECTED
            command.reject_reason = payload.reject_reason
        self.commit()
        return command

    def record_local_watering(self, device: Device, payload: IotWateringReport) -> WateringEvent:
        """Record watering that the device performed in autonomous mode."""
        bed = self.beds.find(payload.bed_id)
        if bed is None or bed.garden_id != device.garden_id:
            raise InvalidValueError("bed_id")
        event = WateringEvent(
            bed_id=bed.id,
            device_id=device.id,
            started_at=payload.started_at,
            duration_s=payload.duration_s,
            volume_l=payload.volume_l,
            trigger=WateringTrigger.LOCAL,
        )
        self.events.add(event)
        self.commit()
        return event

    def _sensor_config(self, sensor: Sensor) -> IotSensorConfig:
        bed = self.beds.find(sensor.bed_id) if sensor.bed_id is not None else None
        low, high = moisture_range(bed)
        return IotSensorConfig(
            sensor_id=sensor.id,
            type=sensor.type,
            channel=sensor.channel,
            bed_id=sensor.bed_id,
            calib_dry=sensor.calib_dry,
            calib_wet=sensor.calib_wet,
            moisture_min=low,
            moisture_max=high,
        )


def moisture_range(bed: Bed | None) -> tuple[float | None, float | None]:
    """Target moisture range of a bed: user overrides first, then the crop profile."""
    if bed is None:
        return None, None
    profile = bed.crop_profile
    low = bed.moisture_min if bed.moisture_min is not None else (profile.moisture_min if profile else None)
    high = bed.moisture_max if bed.moisture_max is not None else (profile.moisture_max if profile else None)
    return low, high
