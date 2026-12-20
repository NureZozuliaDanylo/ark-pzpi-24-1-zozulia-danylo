"""Base class of services: transaction boundary and access checks to garden data."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ForbiddenError, NotFoundError
from app.models import AuditRecord, Bed, Device, Garden, MemberRole, Sensor, User, UserRole
from app.repositories import (
    BedRepository,
    DeviceRepository,
    GardenMemberRepository,
    GardenRepository,
    SensorRepository,
    integrity_error_to_app_error,
)

# Access level of every garden role: a higher number grants more rights.
ROLE_LEVEL: Mapping[MemberRole, int] = {
    MemberRole.VIEWER: 1,
    MemberRole.CARETAKER: 2,
    MemberRole.OWNER: 3,
}


class AccessPolicy:
    """Checks that a user may work with a garden and the objects inside it.

    Administrators have full access. For other users a missing membership is
    reported as 404, so the API does not reveal that the garden exists.
    """

    def __init__(self, session: Session) -> None:
        self.gardens = GardenRepository(session)
        self.members = GardenMemberRepository(session)
        self.beds = BedRepository(session)
        self.devices = DeviceRepository(session)
        self.sensors = SensorRepository(session)

    def garden(self, garden_id: int, user: User, min_role: MemberRole) -> Garden:
        """Load a garden and check that the user has at least the required role in it."""
        garden = self.gardens.get(garden_id)
        if user.role == UserRole.ADMIN:
            return garden
        membership = self.members.find_membership(garden_id, user.id)
        if membership is None:
            raise NotFoundError("garden")
        if ROLE_LEVEL[membership.role] < ROLE_LEVEL[min_role]:
            raise ForbiddenError()
        return garden

    def bed(self, bed_id: int, user: User, min_role: MemberRole) -> Bed:
        bed = self.beds.get(bed_id)
        self.garden(bed.garden_id, user, min_role)
        return bed

    def device(self, device_id: int, user: User, min_role: MemberRole) -> Device:
        device = self.devices.get(device_id)
        self.garden(device.garden_id, user, min_role)
        return device

    def sensor(self, sensor_id: int, user: User, min_role: MemberRole) -> Sensor:
        sensor = self.sensors.get(sensor_id)
        self.device(sensor.device_id, user, min_role)
        return sensor


class BaseService:
    """Common part of services: one business operation is one transaction."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.access = AccessPolicy(session)

    def audit(
        self,
        actor: User | None,
        action: str,
        entity_type: str,
        entity_id: int | str | None = None,
        *,
        garden_id: int | None = None,
        **details: Any,
    ) -> None:
        """Add a journal record to the current transaction, so it is saved together with the action.

        actor is None for actions of the system. Details must not contain personal data or secrets.
        """
        self.session.add(
            AuditRecord(
                actor_id=actor.id if actor else None,
                garden_id=garden_id,
                action=action,
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id is not None else None,
                details=details,
            )
        )

    def commit(self) -> None:
        """Commit the unit of work of the current operation."""
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise integrity_error_to_app_error(error, "data") from error
