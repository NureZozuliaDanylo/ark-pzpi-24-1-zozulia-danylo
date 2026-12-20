"""Profile of the current user, personal data export and account deletion (GDPR)."""

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import MemberRole, User, UserRole
from app.repositories import (
    AuditRepository,
    CareTaskRepository,
    GardenMemberRepository,
    GardenRepository,
    NotificationRepository,
    UserRepository,
)
from app.schemas import GardenRead, TaskRead, UserRead, UserUpdate
from app.schemas.irrigation import AuditRead, PersonalDataExport
from app.services.base import BaseService
from app.services.notifications import notification_read


class UserService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.users = UserRepository(session)
        self.gardens = GardenRepository(session)
        self.members = GardenMemberRepository(session)
        self.tasks = CareTaskRepository(session)
        self.notifications = NotificationRepository(session)
        self.records = AuditRepository(session)

    def update_profile(self, user: User, payload: UserUpdate) -> User:
        """Change name, interface language, unit system or time zone."""
        self.users.update(user, payload.model_dump(exclude_unset=True))
        self.commit()
        return user

    def promote_to_admin(self, email: str) -> User:
        """Give the administrator role to a registered user."""
        user = self.users.find_by_email(email)
        if user is None:
            raise NotFoundError("user")
        self.users.update(user, {"role": UserRole.ADMIN})
        self.audit(None, "user.promote", "user", user.id)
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
            notifications=[notification_read(item, user) for item in self.notifications.list_all(user.id)],
            actions=[AuditRead.model_validate(item) for item in self.records.list_all(user.id)],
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
                raise ConflictError("ownership_transfer_required")
        user_id = user.id
        self.users.delete(user)
        # The journal keeps only the number of the deleted account.
        self.audit(None, "user.delete", "user", user_id)
        self.commit()
