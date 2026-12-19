"""Profile of the current user, personal data export and account deletion (GDPR)."""

from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.models import MemberRole, User
from app.repositories import CareTaskRepository, GardenMemberRepository, GardenRepository, UserRepository
from app.schemas import GardenRead, PersonalDataExport, TaskRead, UserRead, UserUpdate
from app.services.base import BaseService


class UserService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.users = UserRepository(session)
        self.gardens = GardenRepository(session)
        self.members = GardenMemberRepository(session)
        self.tasks = CareTaskRepository(session)

    def update_profile(self, user: User, payload: UserUpdate) -> User:
        """Change name, interface language, unit system or time zone."""
        self.users.update(user, payload.model_dump(exclude_unset=True))
        self.commit()
        return user

    def export_personal_data(self, user: User) -> PersonalDataExport:
        """Collect all personal data of the user in a machine-readable form (right of access)."""
        return PersonalDataExport(
            user=UserRead.model_validate(user),
            gardens=[
                GardenRead.model_validate(garden) for garden in self.gardens.list_all_for_member(user.id)
            ],
            tasks_assigned=[TaskRead.model_validate(task) for task in self.tasks.list_assigned_to(user.id)],
        )

    def delete_account(self, user: User) -> None:
        """Delete the account (right to erasure) in one transaction.

        Gardens where the user is the only member are deleted with all their data.
        A shared garden must keep an owner, so the user has to transfer the owner
        role first; otherwise other members would lose control over shared data.
        """
        for garden_id in self.members.owned_garden_ids(user.id):
            other_members = self.members.list_other_members(garden_id, user.id)
            if not other_members:
                self.gardens.delete(self.gardens.get(garden_id))
            elif not any(member.role == MemberRole.OWNER for member in other_members):
                raise ConflictError("transfer ownership of shared gardens first")
        self.users.delete(user)
        self.commit()
