"""Gardens and their members (shared access with roles)."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, GardenServiceDep
from app.models import Garden
from app.schemas import GardenCreate, GardenRead, GardenUpdate, MemberAdd, MemberRead, MemberUpdate

router = APIRouter(prefix="/gardens", tags=["gardens"])


@router.get("", response_model=list[GardenRead])
def list_gardens(
    user: CurrentUser,
    service: GardenServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Sequence[Garden]:
    """List gardens where the user is a member (administrators see all gardens)."""
    return service.list_gardens(user, limit=limit, offset=offset)


@router.post("", response_model=GardenRead, status_code=status.HTTP_201_CREATED)
def create_garden(payload: GardenCreate, user: CurrentUser, service: GardenServiceDep) -> Garden:
    """Create a garden; its creator becomes the owner."""
    return service.create_garden(user, payload)


@router.get("/{garden_id}", response_model=GardenRead)
def read_garden(garden_id: int, user: CurrentUser, service: GardenServiceDep) -> Garden:
    return service.get_garden(user, garden_id)


@router.patch("/{garden_id}", response_model=GardenRead)
def update_garden(
    garden_id: int, payload: GardenUpdate, user: CurrentUser, service: GardenServiceDep
) -> Garden:
    return service.update_garden(user, garden_id, payload)


@router.delete("/{garden_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_garden(garden_id: int, user: CurrentUser, service: GardenServiceDep) -> Response:
    """Delete the garden together with beds, devices, measurements and tasks."""
    service.delete_garden(user, garden_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{garden_id}/members", response_model=list[MemberRead])
def list_members(garden_id: int, user: CurrentUser, service: GardenServiceDep) -> list[MemberRead]:
    return service.list_members(user, garden_id)


@router.post("/{garden_id}/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED)
def add_member(
    garden_id: int, payload: MemberAdd, user: CurrentUser, service: GardenServiceDep
) -> MemberRead:
    """Invite a registered user to the garden by email."""
    return service.add_member(user, garden_id, payload)


@router.patch("/{garden_id}/members/{user_id}", response_model=MemberRead)
def change_member_role(
    garden_id: int, user_id: int, payload: MemberUpdate, user: CurrentUser, service: GardenServiceDep
) -> MemberRead:
    return service.change_member_role(user, garden_id, user_id, payload.role)


@router.delete("/{garden_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(garden_id: int, user_id: int, user: CurrentUser, service: GardenServiceDep) -> Response:
    """Remove a member; any member may also leave the garden themselves."""
    service.remove_member(user, garden_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
