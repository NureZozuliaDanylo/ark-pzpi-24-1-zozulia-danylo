"""Repositories of gardens, garden members, beds and crop profiles."""

from collections.abc import Sequence

from sqlalchemy import select

from app.models import Bed, CropProfile, Garden, GardenMember, MemberRole
from app.repositories.base import Repository


class GardenRepository(Repository[Garden]):
    model = Garden
    entity_name = "garden"

    def list_for_member(self, user_id: int, *, limit: int, offset: int) -> Sequence[Garden]:
        """Gardens where the user is a member, ordered by id."""
        statement = select(Garden).join(GardenMember).where(GardenMember.user_id == user_id)
        return self.list(statement, limit=limit, offset=offset)

    def list_all(self) -> Sequence[Garden]:
        return self.session.scalars(select(Garden).order_by(Garden.id)).all()

    def lock(self, garden_id: int) -> None:
        """Lock the garden row, so that parallel requests cannot spend the same water twice."""
        self.session.execute(select(Garden.id).where(Garden.id == garden_id).with_for_update())

    def list_all_for_member(self, user_id: int) -> Sequence[Garden]:
        """All gardens of the user without paging (used by the personal data export)."""
        statement = select(Garden).join(GardenMember).where(GardenMember.user_id == user_id)
        return self.session.scalars(statement.order_by(Garden.id)).all()


class GardenMemberRepository(Repository[GardenMember]):
    model = GardenMember
    entity_name = "garden_member"

    def find_membership(self, garden_id: int, user_id: int) -> GardenMember | None:
        return self.find({"garden_id": garden_id, "user_id": user_id})

    def get_membership(self, garden_id: int, user_id: int) -> GardenMember:
        return self.get({"garden_id": garden_id, "user_id": user_id})

    def owned_garden_ids(self, user_id: int) -> Sequence[int]:
        """Ids of gardens where the user has the owner role."""
        statement = select(GardenMember.garden_id).where(
            GardenMember.user_id == user_id, GardenMember.role == MemberRole.OWNER
        )
        return self.session.scalars(statement).all()

    def list_other_members(self, garden_id: int, user_id: int) -> Sequence[GardenMember]:
        """Members of the garden except the given user."""
        statement = select(GardenMember).where(
            GardenMember.garden_id == garden_id, GardenMember.user_id != user_id
        )
        return self.session.scalars(statement).all()


class BedRepository(Repository[Bed]):
    model = Bed
    entity_name = "bed"

    def list_for_garden(self, garden_id: int) -> Sequence[Bed]:
        return self.session.scalars(select(Bed).where(Bed.garden_id == garden_id).order_by(Bed.id)).all()


class CropProfileRepository(Repository[CropProfile]):
    model = CropProfile
    entity_name = "crop_profile"

    def list_all(self) -> Sequence[CropProfile]:
        return self.session.scalars(select(CropProfile).order_by(CropProfile.id)).all()

    def find_by_code(self, code: str) -> CropProfile | None:
        return self.find_one(code=code)
