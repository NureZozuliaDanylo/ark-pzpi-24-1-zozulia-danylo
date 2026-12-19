"""Beds (watering zones) of a garden."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import BedServiceDep, CurrentUser
from app.models import Bed
from app.schemas import BedCreate, BedRead, BedUpdate

router = APIRouter(tags=["beds"])


@router.get("/gardens/{garden_id}/beds", response_model=list[BedRead])
def list_beds(
    garden_id: int,
    user: CurrentUser,
    service: BedServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Sequence[Bed]:
    return service.list_beds(user, garden_id, limit=limit, offset=offset)


@router.post("/gardens/{garden_id}/beds", response_model=BedRead, status_code=status.HTTP_201_CREATED)
def create_bed(garden_id: int, payload: BedCreate, user: CurrentUser, service: BedServiceDep) -> Bed:
    return service.create_bed(user, garden_id, payload)


@router.get("/beds/{bed_id}", response_model=BedRead)
def read_bed(bed_id: int, user: CurrentUser, service: BedServiceDep) -> Bed:
    return service.get_bed(user, bed_id)


@router.patch("/beds/{bed_id}", response_model=BedRead)
def update_bed(bed_id: int, payload: BedUpdate, user: CurrentUser, service: BedServiceDep) -> Bed:
    return service.update_bed(user, bed_id, payload)


@router.delete("/beds/{bed_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bed(bed_id: int, user: CurrentUser, service: BedServiceDep) -> Response:
    service.delete_bed(user, bed_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
