"""Repositories of users and their refresh tokens."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import or_, select, update

from app.models import RefreshToken, User, UserRole
from app.repositories.base import Repository


class UserRepository(Repository[User]):
    model = User
    entity_name = "user"

    def find_by_email(self, email: str) -> User | None:
        """Find a user by email; addresses are stored in lower case."""
        return self.find_one(email=email.lower())

    def search(
        self, *, text: str | None, role: UserRole | None, is_active: bool | None, limit: int, offset: int
    ) -> Sequence[User]:
        """Users whose name or email contains the text."""
        statement = select(User)
        if text:
            statement = statement.where(
                or_(
                    User.email.icontains(text, autoescape=True),
                    User.full_name.icontains(text, autoescape=True),
                )
            )
        if role is not None:
            statement = statement.where(User.role == role)
        if is_active is not None:
            statement = statement.where(User.is_active == is_active)
        return self.list(statement, limit=limit, offset=offset)

    def lock_admins(self) -> Sequence[User]:
        """Active administrators; rows are locked, so two of them cannot demote each other at once."""
        statement = select(User).where(User.role == UserRole.ADMIN, User.is_active).order_by(User.id)
        return self.session.scalars(statement.with_for_update()).all()


class RefreshTokenRepository(Repository[RefreshToken]):
    model = RefreshToken
    entity_name = "refresh_token"

    def find_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.find_one(token_hash=token_hash)

    def revoke_all_for_user(self, user_id: int, revoked_at: datetime) -> None:
        """Revoke every active refresh token of the user (ends all sessions)."""
        statement = (
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=revoked_at)
        )
        self.session.execute(statement)

    def revoke_all(self, revoked_at: datetime) -> None:
        """End the sessions of all users."""
        statement = update(RefreshToken).where(RefreshToken.revoked_at.is_(None))
        self.session.execute(statement.values(revoked_at=revoked_at))
