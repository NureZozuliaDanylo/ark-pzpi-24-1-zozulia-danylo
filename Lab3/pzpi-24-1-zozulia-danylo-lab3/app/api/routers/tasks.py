"""Care tasks for garden members."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, TaskServiceDep
from app.models import CareTask, TaskStatus
from app.schemas import TaskCreate, TaskRead, TaskUpdate

router = APIRouter(tags=["care tasks"])


@router.get("/gardens/{garden_id}/tasks", response_model=list[TaskRead])
def list_tasks(
    garden_id: int,
    user: CurrentUser,
    service: TaskServiceDep,
    task_status: Annotated[TaskStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Sequence[CareTask]:
    """List tasks of the garden ordered by due date, optionally filtered by status."""
    return service.list_tasks(user, garden_id, task_status, limit=limit, offset=offset)


@router.post("/gardens/{garden_id}/tasks", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(garden_id: int, payload: TaskCreate, user: CurrentUser, service: TaskServiceDep) -> CareTask:
    return service.create_task(user, garden_id, payload)


@router.patch("/tasks/{task_id}", response_model=TaskRead)
def update_task(task_id: int, payload: TaskUpdate, user: CurrentUser, service: TaskServiceDep) -> CareTask:
    """Edit a task or confirm its completion (status=done fixes the completion time)."""
    return service.update_task(user, task_id, payload)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, user: CurrentUser, service: TaskServiceDep) -> Response:
    service.delete_task(user, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
