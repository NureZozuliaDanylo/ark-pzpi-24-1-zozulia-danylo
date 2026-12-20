"""Manual watering commands and the watering history of beds."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, InvalidValueError
from app.core.timeutils import utc_now
from app.logic.dosing import split_into_pulses
from app.logic.safety import SafetyViolation, find_violation
from app.models import Bed, DeviceStatus, MemberRole, User, WateringCommand, WateringEvent, WateringTrigger
from app.repositories import (
    GardenRepository,
    SensorRepository,
    WateringCommandRepository,
    WateringEventRepository,
)
from app.services.base import BaseService
from app.services.garden_state import GardenStateReader
from app.services.irrigation import new_command
from app.services.system_settings import SystemSettingsService


class WateringService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.gardens = GardenRepository(session)
        self.sensors = SensorRepository(session)
        self.commands = WateringCommandRepository(session)
        self.events = WateringEventRepository(session)

    def create_manual_command(self, user: User, bed_id: int, volume_l: float) -> WateringCommand:
        """Queue manual watering of a bed; the device receives it on its next poll.

        The command is addressed to the device whose soil moisture sensor is bound to the
        bed. A person chooses the volume, but cannot break the safety rules.
        """
        bed = self.access.bed(bed_id, user, MemberRole.CARETAKER)
        self.gardens.lock(bed.garden_id)
        self._check_safety(bed, volume_l)
        sensor = self.sensors.find_soil_sensor_of_bed(bed.id)
        if sensor is None or sensor.device.status != DeviceStatus.ACTIVE:
            raise ConflictError("no_active_device")
        command = new_command(
            bed,
            device_id=sensor.device_id,
            volume_l=volume_l,
            pulses=split_into_pulses(volume_l, bed.area_m2, bed.soil_type, sensor.device.pump_flow_lpm),
            trigger=WateringTrigger.MANUAL,
            actor=user,
        )
        self.commands.add(command)
        self.audit(
            user,
            "watering.manual",
            "watering_command",
            command.id,
            garden_id=bed.garden_id,
            bed_id=bed.id,
            volume_l=volume_l,
        )
        self.commit()
        return command

    def list_commands(self, user: User, bed_id: int, *, limit: int, offset: int) -> Sequence[WateringCommand]:
        self.access.bed(bed_id, user, MemberRole.VIEWER)
        return self.commands.list_for_bed(bed_id, limit=limit, offset=offset)

    def list_events(self, user: User, bed_id: int, *, limit: int, offset: int) -> Sequence[WateringEvent]:
        self.access.bed(bed_id, user, MemberRole.VIEWER)
        return self.events.list_for_bed(bed_id, limit=limit, offset=offset)

    def _check_safety(self, bed: Bed, volume_l: float) -> None:
        """Compare the volume with the state of the bed, the tank and the daily limit."""
        parameters = SystemSettingsService(self.session).current()
        reader = GardenStateReader(self.session, parameters, utc_now())
        garden, state = bed.garden, reader.bed_state(bed)
        is_fresh = state.measured_at is not None and not reader.is_stale(state.measured_at)
        tank_level = reader.tank_level(garden)
        violation = find_violation(
            volume_l=volume_l,
            max_single_volume_l=parameters.max_single_volume_l,
            moisture=state.moisture if is_fresh else None,
            upper_limit=state.upper_limit,
            tank_level_l=tank_level - reader.reserved_by_commands(garden) if tank_level is not None else None,
            reserve_l=garden.reserve_l,
            daily_remainder_l=garden.daily_limit_l - reader.used_today(garden),
        )
        if violation == SafetyViolation.VOLUME_TOO_BIG:
            raise InvalidValueError("volume_l")
        if violation is not None:
            raise ConflictError(violation.value)
