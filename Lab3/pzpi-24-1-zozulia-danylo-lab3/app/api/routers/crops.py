"""Reference data of crop profiles; changes are allowed to administrators only."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import AdminUser, CropProfileServiceDep, CurrentUser
from app.models import CropProfile
from app.schemas import CropProfileCreate, CropProfileRead

router = APIRouter(prefix="/crop-profiles", tags=["crop profiles"])


@router.get("", response_model=list[CropProfileRead])
def list_crop_profiles(
    service: CropProfileServiceDep,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Sequence[CropProfile]:
    """List crop profiles in the alphabetical order of the user's language."""
    return service.list_profiles(user.locale, limit=limit, offset=offset)


@router.get("/{profile_id}", response_model=CropProfileRead)
def read_crop_profile(profile_id: int, service: CropProfileServiceDep, _: CurrentUser) -> CropProfile:
    return service.get_profile(profile_id)


@router.post("", response_model=CropProfileRead, status_code=status.HTTP_201_CREATED)
def create_crop_profile(
    payload: CropProfileCreate, service: CropProfileServiceDep, admin: AdminUser
) -> CropProfile:
    return service.create_profile(admin, payload)


@router.put("/{profile_id}", response_model=CropProfileRead)
def replace_crop_profile(
    profile_id: int, payload: CropProfileCreate, service: CropProfileServiceDep, admin: AdminUser
) -> CropProfile:
    return service.replace_profile(admin, profile_id, payload)


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_crop_profile(profile_id: int, service: CropProfileServiceDep, admin: AdminUser) -> Response:
    service.delete_profile(admin, profile_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
