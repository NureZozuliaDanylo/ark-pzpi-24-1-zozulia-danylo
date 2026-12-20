"""Export of a garden to a file and creation of a garden from such a file."""

from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.errors import ImportFormatError
from app.core.timeutils import utc_now
from app.models import Bed, CareTask, Garden, GardenMember, MemberRole, User
from app.repositories import CareTaskRepository, CropProfileRepository, GardenRepository
from app.schemas.irrigation import BedTransfer, GardenSettings, GardenTransfer, TaskTransfer
from app.services.base import BaseService


class TransferService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.gardens = GardenRepository(session)
        self.crop_profiles = CropProfileRepository(session)
        self.tasks = CareTaskRepository(session)

    def export_garden(self, user: User, garden_id: int) -> GardenTransfer:
        """Collect settings, beds and open tasks; references are replaced with names and codes."""
        garden = self.access.garden(garden_id, user, MemberRole.OWNER)
        bed_names = {bed.id: bed.name for bed in garden.beds}
        return GardenTransfer(
            garden=GardenSettings.model_validate(garden),
            beds=[
                BedTransfer(
                    name=bed.name,
                    area_m2=bed.area_m2,
                    soil_type=bed.soil_type,
                    crop_code=bed.crop_profile.code if bed.crop_profile else None,
                    moisture_min=bed.moisture_min,
                    moisture_max=bed.moisture_max,
                )
                for bed in sorted(garden.beds, key=lambda item: item.id)
            ],
            tasks=[
                TaskTransfer(
                    type=task.type,
                    title=task.title,
                    description=task.description,
                    due_at=task.due_at,
                    bed=bed_names.get(task.bed_id),
                )
                for task in self.tasks.list_open(garden.id)
            ],
        )

    def import_garden(self, user: User, payload: GardenTransfer) -> Garden:
        """Create a new garden from the file; the user becomes its owner. All or nothing is saved."""
        garden = Garden(**payload.garden.model_dump())
        garden.members.append(GardenMember(user_id=user.id, role=MemberRole.OWNER, joined_at=utc_now()))
        self.gardens.add(garden)
        beds: dict[str, Bed] = {}
        for index, item in enumerate(payload.beds):
            if item.name in beds:
                raise ImportFormatError(f"beds.{index}.name")
            beds[item.name] = self._build_bed(garden, item, f"beds.{index}")
        garden.beds.extend(beds.values())
        self.session.flush()
        for index, task in enumerate(payload.tasks):
            if task.bed is not None and task.bed not in beds:
                raise ImportFormatError(f"tasks.{index}.bed")
            self.session.add(self._build_task(garden, user, task, beds))
        self.audit(
            user,
            "garden.import",
            "garden",
            garden.id,
            garden_id=garden.id,
            beds=len(payload.beds),
            tasks=len(payload.tasks),
        )
        self.commit()
        return garden

    def _build_bed(self, garden: Garden, item: BedTransfer, place: str) -> Bed:
        low, high = item.moisture_min, item.moisture_max
        if low is not None and high is not None and low >= high:
            raise ImportFormatError(f"{place}.moisture_min")
        profile = self.crop_profiles.find_by_code(item.crop_code) if item.crop_code else None
        if item.crop_code and profile is None:
            raise ImportFormatError(f"{place}.crop_code")
        return Bed(**item.model_dump(exclude={"crop_code"}), garden_id=garden.id, crop_profile=profile)

    @staticmethod
    def _build_task(garden: Garden, user: User, item: TaskTransfer, beds: dict[str, Bed]) -> CareTask:
        # Old due dates of the file would cause a flood of notifications about overdue tasks.
        due_at = max(item.due_at, utc_now() + timedelta(days=1))
        return CareTask(
            **item.model_dump(exclude={"bed", "due_at"}),
            garden_id=garden.id,
            bed_id=beds[item.bed].id if item.bed else None,
            assignee_id=user.id,
            created_by_id=user.id,
            due_at=due_at,
        )
