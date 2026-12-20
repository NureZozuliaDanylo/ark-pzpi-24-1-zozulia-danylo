"""Care tasks for garden members."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.errors import InvalidValueError
from app.core.timeutils import utc_now
from app.models import CareTask, MemberRole, TaskStatus, User
from app.repositories import BedRepository, CareTaskRepository, GardenMemberRepository
from app.schemas import TaskCreate, TaskUpdate
from app.services.base import BaseService


class TaskService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.tasks = CareTaskRepository(session)
        self.beds = BedRepository(session)
        self.members = GardenMemberRepository(session)

    def list_tasks(
        self, user: User, garden_id: int, task_status: TaskStatus | None, *, limit: int, offset: int
    ) -> Sequence[CareTask]:
        """Tasks of the garden ordered by due date, optionally filtered by status."""
        self.access.garden(garden_id, user, MemberRole.VIEWER)
        return self.tasks.list_for_garden(garden_id, task_status, limit=limit, offset=offset)

    def create_task(self, user: User, garden_id: int, payload: TaskCreate) -> CareTask:
        self.access.garden(garden_id, user, MemberRole.CARETAKER)
        self._check_references(garden_id, payload.bed_id, payload.assignee_id)
        task = self.tasks.create({**payload.model_dump(), "garden_id": garden_id, "created_by_id": user.id})
        self._audit_task(user, "task.create", task)
        self.commit()
        return task

    def update_task(self, user: User, task_id: int, payload: TaskUpdate) -> CareTask:
        """Edit a task or confirm its completion (status=done fixes the completion time)."""
        task = self.tasks.get(task_id)
        self.access.garden(task.garden_id, user, MemberRole.CARETAKER)
        data = payload.model_dump(exclude_unset=True)
        self._check_references(task.garden_id, None, data.get("assignee_id"))
        if data.get("status") == TaskStatus.DONE and task.status != TaskStatus.DONE:
            data["completed_at"] = utc_now()
        self.tasks.update(task, data)
        self._audit_task(user, "task.update", task)
        self.commit()
        return task

    def delete_task(self, user: User, task_id: int) -> None:
        task = self.tasks.get(task_id)
        self.access.garden(task.garden_id, user, MemberRole.OWNER)
        self.tasks.delete(task)
        self._audit_task(user, "task.delete", task)
        self.commit()

    def _audit_task(self, actor: User, action: str, task: CareTask) -> None:
        self.audit(actor, action, "care_task", task.id, garden_id=task.garden_id, status=task.status.value)

    def _check_references(self, garden_id: int, bed_id: int | None, assignee_id: int | None) -> None:
        """The bed and the assignee must belong to the same garden as the task."""
        if bed_id is not None:
            bed = self.beds.find(bed_id)
            if bed is None or bed.garden_id != garden_id:
                raise InvalidValueError("bed_id")
        if assignee_id is not None and self.members.find_membership(garden_id, assignee_id) is None:
            raise InvalidValueError("assignee_id")
