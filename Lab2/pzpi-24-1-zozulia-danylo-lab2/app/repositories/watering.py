"""Repositories of watering commands, watering events and care tasks."""

from collections.abc import Sequence

from sqlalchemy import select

from app.models import CareTask, CommandStatus, TaskStatus, WateringCommand, WateringEvent
from app.repositories.base import Repository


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


class WateringEventRepository(Repository[WateringEvent]):
    model = WateringEvent
    entity_name = "watering_event"

    def list_for_bed(self, bed_id: int, *, limit: int, offset: int) -> Sequence[WateringEvent]:
        """Watering history of a bed, newest first."""
        return self.list(
            order_by=(WateringEvent.started_at.desc(),), limit=limit, offset=offset, bed_id=bed_id
        )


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
