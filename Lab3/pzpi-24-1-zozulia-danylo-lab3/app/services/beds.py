"""Beds (watering zones) of a garden and the reference data of crop profiles."""

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.csv_tools import read_csv, write_csv
from app.core.errors import ImportFormatError, InvalidValueError
from app.core.i18n import collation_key
from app.models import Bed, CropProfile, MemberRole, User
from app.repositories import BedRepository, CropProfileRepository
from app.schemas import BedCreate, BedUpdate, CropProfileCreate
from app.schemas.admin import ImportResult
from app.services.base import BaseService

# Columns of the CSV file with crop profiles.
CSV_COLUMNS = tuple(CropProfileCreate.model_fields)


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
        self.audit(user, "bed.create", "bed", bed.id, garden_id=garden_id)
        self.commit()
        return bed

    def get_bed(self, user: User, bed_id: int) -> Bed:
        return self.access.bed(bed_id, user, MemberRole.VIEWER)

    def update_bed(self, user: User, bed_id: int, payload: BedUpdate) -> Bed:
        bed = self.access.bed(bed_id, user, MemberRole.OWNER)
        data = payload.model_dump(exclude_unset=True)
        self._validate(data, current=bed)
        self.beds.update(bed, data)
        self.audit(user, "bed.update", "bed", bed.id, garden_id=bed.garden_id, fields=sorted(data))
        self.commit()
        return bed

    def delete_bed(self, user: User, bed_id: int) -> None:
        bed = self.access.bed(bed_id, user, MemberRole.OWNER)
        self.beds.delete(bed)
        self.audit(user, "bed.delete", "bed", bed_id, garden_id=bed.garden_id)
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

    def list_profiles(self, locale: str, *, limit: int, offset: int) -> Sequence[CropProfile]:
        """Profiles in the alphabetical order of the user's language."""
        profiles = sorted(
            self.crop_profiles.list_all(),
            key=lambda item: collation_key(item.name_uk if locale == "uk" else item.name_en, locale),
        )
        return profiles[offset : offset + limit]

    def get_profile(self, profile_id: int) -> CropProfile:
        return self.crop_profiles.get(profile_id)

    def create_profile(self, actor: User, payload: CropProfileCreate) -> CropProfile:
        profile = self.crop_profiles.create(payload.model_dump())
        self._audit_profile(actor, "create", profile)
        self.commit()
        return profile

    def replace_profile(self, actor: User, profile_id: int, payload: CropProfileCreate) -> CropProfile:
        profile = self.crop_profiles.update(self.crop_profiles.get(profile_id), payload.model_dump())
        self._audit_profile(actor, "update", profile)
        self.commit()
        return profile

    def delete_profile(self, actor: User, profile_id: int) -> None:
        profile = self.crop_profiles.get(profile_id)
        self.crop_profiles.delete(profile)
        self._audit_profile(actor, "delete", profile)
        self.commit()

    def export_csv(self) -> str:
        profiles = self.crop_profiles.list_all()
        return write_csv(CSV_COLUMNS, ([getattr(item, name) for name in CSV_COLUMNS] for item in profiles))

    def import_csv(self, actor: User, content: bytes) -> ImportResult:
        """Add or update profiles by code; a wrong line cancels the whole import."""
        result = ImportResult(created=0, updated=0)
        for line, row in read_csv(content, CSV_COLUMNS):
            data = _parse_profile(line, row)
            existing = self.crop_profiles.find_by_code(data["code"])
            if existing is None:
                self.crop_profiles.create(data)
                result.created += 1
            else:
                self.crop_profiles.update(existing, data)
                result.updated += 1
        self.audit(actor, "crop_profile.import", "crop_profile", **result.model_dump())
        self.commit()
        return result

    def _audit_profile(self, actor: User, action: str, profile: CropProfile) -> None:
        self.audit(actor, f"crop_profile.{action}", "crop_profile", profile.id, code=profile.code)


def _parse_profile(line: int, row: Mapping[str, str]) -> dict[str, Any]:
    """Validate a line of the file by the same rules as a request to the API."""
    try:
        return CropProfileCreate(**{name: row[name] for name in CSV_COLUMNS}).model_dump()
    except ValidationError as error:
        field = ".".join(str(item) for item in error.errors()[0]["loc"])
        raise ImportFormatError(f"{line} {field}".strip()) from error
