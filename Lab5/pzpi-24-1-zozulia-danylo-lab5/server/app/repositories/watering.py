"""Repositories of watering commands, watering events and care tasks."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, or_, select

from app.models import (
    Bed,
    CareTask,
    CommandStatus,
    TaskStatus,
    TaskType,
    WateringCommand,
    WateringEvent,
)
from app.repositories.base import Repository

OPEN_STATUSES = (CommandStatus.PENDING, CommandStatus.SENT)


class WateringCommandRepository(Repository[WateringCommand]):
    model = WateringCommand
    entity_name = "watering_command"

    def list_pending_for_device(self, device_id: int) -> Sequence[WateringCommand]:
        """Commands not yet delivered to the device, oldest first."""
        statement = select(WateringCommand).where(
            WateringCommand.device_id == device_id, WateringCommand.status == CommandStatus.PENDING
        )
        return self.session.scalars(statement.order_by(WateringCommand.created_at)).all()

    def list_for_bed(self, bed_id: int, *, limit: int, offset: int) -> Sequence[WateringCommand]:
        """Commands of a bed, newest first."""
        return self.list(
            order_by=(WateringCommand.created_at.desc(),), limit=limit, offset=offset, bed_id=bed_id
        )

    def list_open_for_garden(self, garden_id: int) -> Sequence[WateringCommand]:
        """Commands of the garden that are not completed yet."""
        statement = (
            select(WateringCommand)
            .join(Bed, WateringCommand.bed_id == Bed.id)
            .where(Bed.garden_id == garden_id, WateringCommand.status.in_(OPEN_STATUSES))
        )
        return self.session.scalars(statement.order_by(WateringCommand.id)).all()


class WateringEventRepository(Repository[WateringEvent]):
    model = WateringEvent
    entity_name = "watering_event"

    def list_for_bed(self, bed_id: int, *, limit: int, offset: int) -> Sequence[WateringEvent]:
        """Watering history of a bed, newest first."""
        return self.list(
            order_by=(WateringEvent.started_at.desc(),), limit=limit, offset=offset, bed_id=bed_id
        )

    def volume_between(self, garden_id: int, start: datetime, end: datetime) -> float:
        """Water spent by the garden during the period, liters."""
        statement = (
            select(func.sum(WateringEvent.volume_l))
            .join(Bed, WateringEvent.bed_id == Bed.id)
            .where(
                Bed.garden_id == garden_id, WateringEvent.started_at >= start, WateringEvent.started_at <= end
            )
        )
        return self.session.scalar(statement) or 0.0

    def total_volume(self, start: datetime) -> float:
        """Water spent by all gardens since the given moment, liters."""
        statement = select(func.sum(WateringEvent.volume_l)).where(WateringEvent.started_at >= start)
        return self.session.scalar(statement) or 0.0

    def find_last_for_bed(self, bed_id: int) -> WateringEvent | None:
        return next(iter(self.list_for_bed(bed_id, limit=1, offset=0)), None)

    def list_for_garden(self, garden_id: int, start: datetime, end: datetime) -> Sequence[WateringEvent]:
        statement = (
            select(WateringEvent)
            .join(Bed, WateringEvent.bed_id == Bed.id)
            .where(
                Bed.garden_id == garden_id, WateringEvent.started_at >= start, WateringEvent.started_at < end
            )
        )
        return self.session.scalars(statement.order_by(WateringEvent.started_at)).all()

    def list_unchecked(self, garden_id: int, started_before: datetime) -> Sequence[WateringEvent]:
        """Events whose result has not been checked yet."""
        statement = (
            select(WateringEvent)
            .join(Bed, WateringEvent.bed_id == Bed.id)
            .where(
                Bed.garden_id == garden_id,
                WateringEvent.checked_at.is_(None),
                WateringEvent.started_at <= started_before,
            )
        )
        return self.session.scalars(statement.order_by(WateringEvent.started_at)).all()


class CareTaskRepository(Repository[CareTask]):
    model = CareTask
    entity_name = "care_task"

    def list_for_garden(
        self, garden_id: int, task_status: TaskStatus | None, *, limit: int, offset: int
    ) -> Sequence[CareTask]:
        """Tasks of a garden ordered by due date, optionally filtered by status."""
        statement = select(CareTask).where(CareTask.garden_id == garden_id)
        if task_status is not None:
            statement = statement.where(CareTask.status == task_status)
        return self.list(statement, order_by=(CareTask.due_at, CareTask.id), limit=limit, offset=offset)

    def list_assigned_to(self, user_id: int) -> Sequence[CareTask]:
        """All tasks assigned to the user (used by the personal data export)."""
        statement = select(CareTask).where(CareTask.assignee_id == user_id).order_by(CareTask.id)
        return self.session.scalars(statement).all()

    def list_open(self, garden_id: int) -> Sequence[CareTask]:
        statement = select(CareTask).where(
            CareTask.garden_id == garden_id, CareTask.status == TaskStatus.OPEN
        )
        return self.session.scalars(statement.order_by(CareTask.due_at)).all()

    def list_beds_to_inspect(self, garden_id: int) -> Sequence[int]:
        """Ids of beds with an open inspection task."""
        statement = select(CareTask.bed_id).where(
            CareTask.garden_id == garden_id,
            CareTask.type == TaskType.INSPECT_BED,
            CareTask.status == TaskStatus.OPEN,
            CareTask.bed_id.is_not(None),
        )
        return self.session.scalars(statement.distinct()).all()

    def has_recent(
        self, garden_id: int, task_type: TaskType, bed_id: int | None, closed_after: datetime
    ) -> bool:
        """Whether the same task is still open or was closed only a short time ago."""
        statement = select(CareTask.id).where(
            CareTask.garden_id == garden_id,
            CareTask.type == task_type,
            CareTask.bed_id == bed_id if bed_id is not None else CareTask.bed_id.is_(None),
            or_(
                CareTask.status == TaskStatus.OPEN,
                CareTask.completed_at >= closed_after,
                CareTask.created_at >= closed_after,
            ),
        )
        return self.session.scalars(statement.limit(1)).first() is not None
