"""Repositories of users and their refresh tokens."""

from datetime import datetime

from sqlalchemy import update

from app.models import RefreshToken, User
from app.repositories.base import Repository


class UserRepository(Repository[User]):
    model = User
    entity_name = "user"

    def find_by_email(self, email: str) -> User | None:
        """Find a user by email; addresses are stored in lower case."""
        return self.find_one(email=email.lower())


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
