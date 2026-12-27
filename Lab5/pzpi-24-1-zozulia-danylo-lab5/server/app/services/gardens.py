"""Gardens and their members (shared access with roles)."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.timeutils import utc_now
from app.models import Garden, GardenMember, MemberRole, User, UserRole
from app.repositories import GardenMemberRepository, GardenRepository, UserRepository
from app.schemas import GardenCreate, GardenUpdate, MemberAdd, MemberRead
from app.services.base import BaseService


class GardenService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.gardens = GardenRepository(session)
        self.members = GardenMemberRepository(session)
        self.users = UserRepository(session)

    # ------------------------------------------------------------ gardens
    def list_gardens(self, user: User, *, limit: int, offset: int) -> Sequence[Garden]:
        """Gardens where the user is a member; administrators see all gardens."""
        if user.role == UserRole.ADMIN:
            return self.gardens.list(limit=limit, offset=offset)
        return self.gardens.list_for_member(user.id, limit=limit, offset=offset)

    def create_garden(self, user: User, payload: GardenCreate) -> Garden:
        """Create a garden; its creator becomes the owner."""
        garden = Garden(**payload.model_dump())
        garden.members.append(GardenMember(user_id=user.id, role=MemberRole.OWNER, joined_at=utc_now()))
        self.gardens.add(garden)
        self.audit(user, "garden.create", "garden", garden.id, garden_id=garden.id)
        self.commit()
        return garden

    def get_garden(self, user: User, garden_id: int) -> Garden:
        return self.access.garden(garden_id, user, MemberRole.VIEWER)

    def update_garden(self, user: User, garden_id: int, payload: GardenUpdate) -> Garden:
        garden = self.access.garden(garden_id, user, MemberRole.OWNER)
        data = payload.model_dump(exclude_unset=True)
        self.gardens.update(garden, data)
        self.audit(user, "garden.update", "garden", garden.id, garden_id=garden.id, fields=sorted(data))
        self.commit()
        return garden

    def delete_garden(self, user: User, garden_id: int) -> None:
        """Delete the garden together with beds, devices, measurements and tasks."""
        garden = self.access.garden(garden_id, user, MemberRole.OWNER)
        self.gardens.delete(garden)
        self.audit(user, "garden.delete", "garden", garden_id)
        self.commit()

    # ------------------------------------------------------------ members
    def list_members(self, user: User, garden_id: int) -> list[MemberRead]:
        garden = self.access.garden(garden_id, user, MemberRole.VIEWER)
        return [_member_read(member) for member in sorted(garden.members, key=lambda item: item.user_id)]

    def add_member(self, user: User, garden_id: int, payload: MemberAdd) -> MemberRead:
        """Invite a registered user to the garden by email."""
        self.access.garden(garden_id, user, MemberRole.OWNER)
        invited = self.users.find_by_email(payload.email)
        if invited is None:
            raise NotFoundError("user")
        member = GardenMember(garden_id=garden_id, user_id=invited.id, role=payload.role, joined_at=utc_now())
        self.members.add(member)
        self._audit_member(user, "member.add", member)
        self.commit()
        return _member_read(member)

    def change_member_role(self, user: User, garden_id: int, member_id: int, role: MemberRole) -> MemberRead:
        garden = self.access.garden(garden_id, user, MemberRole.OWNER)
        member = self.members.get_membership(garden_id, member_id)
        if role != MemberRole.OWNER:
            _ensure_other_owner_remains(garden, member)
        self.members.update(member, {"role": role})
        self._audit_member(user, "member.update", member)
        self.commit()
        return _member_read(member)

    def remove_member(self, user: User, garden_id: int, member_id: int) -> None:
        """Remove a member; any member may also leave the garden themselves."""
        required_role = MemberRole.VIEWER if member_id == user.id else MemberRole.OWNER
        garden = self.access.garden(garden_id, user, required_role)
        member = self.members.get_membership(garden_id, member_id)
        _ensure_other_owner_remains(garden, member)
        self.members.delete(member)
        self._audit_member(user, "member.remove", member)
        self.commit()

    def _audit_member(self, actor: User, action: str, member: GardenMember) -> None:
        self.audit(actor, action, "user", member.user_id, garden_id=member.garden_id, role=member.role.value)


def _member_read(member: GardenMember) -> MemberRead:
    return MemberRead(
        user_id=member.user_id,
        full_name=member.user.full_name,
        email=member.user.email,
        role=member.role,
        joined_at=member.joined_at,
    )


def _ensure_other_owner_remains(garden: Garden, member: GardenMember) -> None:
    """A garden must always keep at least one owner."""
    owners = [item for item in garden.members if item.role == MemberRole.OWNER]
    if member.role == MemberRole.OWNER and len(owners) == 1:
        raise ConflictError("last_owner")
