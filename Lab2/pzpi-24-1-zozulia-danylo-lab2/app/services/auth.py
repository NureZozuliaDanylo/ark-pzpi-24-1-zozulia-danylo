"""Authentication of users (password, JWT, refresh tokens) and of IoT devices (API key)."""

from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConsentRequiredError, UnauthorizedError
from app.core.security import (
    access_token_ttl_seconds,
    create_access_token,
    decode_access_token,
    generate_secret_token,
    hash_password,
    hash_secret_token,
    verify_password,
)
from app.core.timeutils import utc_now
from app.models import Device, DeviceStatus, RefreshToken, User
from app.repositories import DeviceRepository, RefreshTokenRepository, UserRepository
from app.schemas import RegisterRequest, TokenResponse
from app.services.base import BaseService


class AuthService(BaseService):
    """Registration, login, token refresh and logout; resolution of credentials."""

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)
        self.devices = DeviceRepository(session)

    # ------------------------------------------------------------ users
    def register(self, payload: RegisterRequest) -> User:
        """Create a user account; explicit consent to data processing is mandatory."""
        if not payload.consent:
            raise ConsentRequiredError()
        data = payload.model_dump(exclude={"password", "consent"})
        data["email"] = payload.email.lower()
        data["password_hash"] = hash_password(payload.password)
        data["consent_given_at"] = utc_now()
        user = self.users.create(data)
        self.commit()
        return user

    def login(self, email: str, password: str) -> TokenResponse:
        """Check credentials and open a new session (a pair of tokens)."""
        user = self.users.find_by_email(email)
        if user is None or not user.is_active or not verify_password(password, user.password_hash):
            raise UnauthorizedError("invalid_credentials")
        tokens = self._issue_tokens(user)
        self.commit()
        return tokens

    def refresh(self, refresh_token: str) -> TokenResponse:
        """Exchange a refresh token for a new pair of tokens (rotation).

        A token that was already used or revoked is a sign of theft: either the
        attacker or the user is replaying it. In that case every session of the
        user is ended, and both parties have to sign in with the password again.
        """
        stored = self.refresh_tokens.find_by_hash(hash_secret_token(refresh_token))
        if stored is None:
            raise UnauthorizedError("invalid_refresh_token")
        now = utc_now()
        if stored.revoked_at is not None:
            self.refresh_tokens.revoke_all_for_user(stored.user_id, now)
            self.commit()
            raise UnauthorizedError("invalid_refresh_token")
        if stored.expires_at <= now or not stored.user.is_active:
            raise UnauthorizedError("invalid_refresh_token")
        stored.revoked_at = now
        tokens = self._issue_tokens(stored.user)
        self.commit()
        return tokens

    def logout(self, refresh_token: str) -> None:
        """End the session of the given refresh token; an unknown token is ignored."""
        stored = self.refresh_tokens.find_by_hash(hash_secret_token(refresh_token))
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = utc_now()
            self.commit()

    def user_from_access_token(self, access_token: str) -> User:
        """Resolve the active user from a JWT access token."""
        user_id = decode_access_token(access_token)
        user = self.users.find(user_id) if user_id is not None else None
        if user is None or not user.is_active:
            raise UnauthorizedError()
        return user

    def _issue_tokens(self, user: User) -> TokenResponse:
        """Create an access token and store the hash of a new refresh token."""
        refresh_token = generate_secret_token()
        expires_at = utc_now() + timedelta(days=get_settings().refresh_ttl_days)
        self.refresh_tokens.add(
            RefreshToken(user_id=user.id, token_hash=hash_secret_token(refresh_token), expires_at=expires_at)
        )
        return TokenResponse(
            access_token=create_access_token(user.id),
            refresh_token=refresh_token,
            expires_in=access_token_ttl_seconds(),
        )

    # ------------------------------------------------------------ devices
    def device_from_key(self, api_key: str | None) -> Device:
        """Resolve an active device by its API key and record the time of contact."""
        if not api_key:
            raise UnauthorizedError("invalid_device_key")
        device = self.devices.find_by_key_hash(hash_secret_token(api_key))
        if device is None or device.status != DeviceStatus.ACTIVE:
            raise UnauthorizedError("invalid_device_key")
        device.last_seen_at = utc_now()
        self.commit()
        return device
