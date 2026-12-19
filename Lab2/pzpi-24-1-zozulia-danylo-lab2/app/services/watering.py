"""Manual watering commands and the watering history of beds."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, InvalidValueError
from app.models import DeviceStatus, MemberRole, User, WateringCommand, WateringEvent, WateringTrigger
from app.repositories import SensorRepository, WateringCommandRepository, WateringEventRepository
from app.services.base import BaseService


class WateringService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.sensors = SensorRepository(session)
        self.commands = WateringCommandRepository(session)
        self.events = WateringEventRepository(session)

    def create_manual_command(self, user: User, bed_id: int, volume_l: float) -> WateringCommand:
        """Queue manual watering of a bed; the device receives it on its next poll.

        The command is addressed to the device whose soil moisture sensor is bound
        to the bed. Budget and safety rules are applied by the business logic layer
        (laboratory work 3) and by the device itself.
        """
        bed = self.access.bed(bed_id, user, MemberRole.CARETAKER)
        if volume_l > get_settings().max_watering_volume_l:
            raise InvalidValueError("volume_l")
        sensor = self.sensors.find_soil_sensor_of_bed(bed.id)
        if sensor is None or sensor.device.status != DeviceStatus.ACTIVE:
            raise ConflictError("no active device is bound to the bed")
        command = WateringCommand(
            bed_id=bed.id,
            device_id=sensor.device_id,
            created_by_id=user.id,
            volume_l=volume_l,
            trigger=WateringTrigger.MANUAL,
        )
        self.commands.add(command)
        self.commit()
        return command

    def list_commands(self, user: User, bed_id: int, *, limit: int, offset: int) -> Sequence[WateringCommand]:
        self.access.bed(bed_id, user, MemberRole.VIEWER)
        return self.commands.list_for_bed(bed_id, limit=limit, offset=offset)

    def list_events(self, user: User, bed_id: int, *, limit: int, offset: int) -> Sequence[WateringEvent]:
        self.access.bed(bed_id, user, MemberRole.VIEWER)
        return self.events.list_for_bed(bed_id, limit=limit, offset=offset)
