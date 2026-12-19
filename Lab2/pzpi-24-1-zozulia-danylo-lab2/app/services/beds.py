"""Beds (watering zones) of a garden and the reference data of crop profiles."""

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import InvalidValueError
from app.models import Bed, CropProfile, MemberRole, User
from app.repositories import BedRepository, CropProfileRepository
from app.schemas import BedCreate, BedUpdate, CropProfileCreate
from app.services.base import BaseService


class BedService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.beds = BedRepository(session)
        self.crop_profiles = CropProfileRepository(session)

    def list_beds(self, user: User, garden_id: int, *, limit: int, offset: int) -> Sequence[Bed]:
        self.access.garden(garden_id, user, MemberRole.VIEWER)
        return self.beds.list(garden_id=garden_id, limit=limit, offset=offset)

    def create_bed(self, user: User, garden_id: int, payload: BedCreate) -> Bed:
        self.access.garden(garden_id, user, MemberRole.OWNER)
        data = payload.model_dump()
        self._validate(data)
        bed = self.beds.create({**data, "garden_id": garden_id})
        self.commit()
        return bed

    def get_bed(self, user: User, bed_id: int) -> Bed:
        return self.access.bed(bed_id, user, MemberRole.VIEWER)

    def update_bed(self, user: User, bed_id: int, payload: BedUpdate) -> Bed:
        bed = self.access.bed(bed_id, user, MemberRole.OWNER)
        data = payload.model_dump(exclude_unset=True)
        self._validate(data, current=bed)
        self.beds.update(bed, data)
        self.commit()
        return bed

    def delete_bed(self, user: User, bed_id: int) -> None:
        bed = self.access.bed(bed_id, user, MemberRole.OWNER)
        self.beds.delete(bed)
        self.commit()

    def _validate(self, data: Mapping[str, Any], current: Bed | None = None) -> None:
        """Check the crop profile reference and the order of the moisture limits."""
        profile_id = data.get("crop_profile_id")
        if profile_id is not None and self.crop_profiles.find(profile_id) is None:
            raise InvalidValueError("crop_profile_id")
        low = data.get("moisture_min", current.moisture_min if current else None)
        high = data.get("moisture_max", current.moisture_max if current else None)
        if low is not None and high is not None and low >= high:
            raise InvalidValueError("moisture_min")


class CropProfileService(BaseService):
    """Reference data of crops; changes are allowed to administrators (checked by the router)."""

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.crop_profiles = CropProfileRepository(session)

    def list_profiles(self, *, limit: int, offset: int) -> Sequence[CropProfile]:
        return self.crop_profiles.list(limit=limit, offset=offset)

    def get_profile(self, profile_id: int) -> CropProfile:
        return self.crop_profiles.get(profile_id)

    def create_profile(self, payload: CropProfileCreate) -> CropProfile:
        profile = self.crop_profiles.create(payload.model_dump())
        self.commit()
        return profile

    def replace_profile(self, profile_id: int, payload: CropProfileCreate) -> CropProfile:
        profile = self.crop_profiles.update(self.crop_profiles.get(profile_id), payload.model_dump())
        self.commit()
        return profile

    def delete_profile(self, profile_id: int) -> None:
        self.crop_profiles.delete(self.crop_profiles.get(profile_id))
        self.commit()
