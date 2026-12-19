"""Password hashing, JWT access tokens and random secret tokens.

Random secret tokens are used in two places: API keys of IoT devices and
refresh tokens of user sessions. Only their SHA-256 hashes are stored, so a
leaked database does not reveal working credentials.
"""

import hashlib
import secrets
from datetime import timedelta

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.timeutils import utc_now

SECRET_TOKEN_BYTES = 32
# bcrypt uses only the first 72 bytes and recent versions reject longer input.
BCRYPT_MAX_BYTES = 72
SECONDS_PER_MINUTE = 60


def _password_bytes(password: str) -> bytes:
    """Encode the password and cut it to the part bcrypt actually uses."""
    return password.encode("utf-8")[:BCRYPT_MAX_BYTES]


def hash_password(password: str) -> str:
    """Return a salted bcrypt hash of the password."""
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Check the password against the stored bcrypt hash."""
    try:
        return bcrypt.checkpw(_password_bytes(password), password_hash.encode("ascii"))
    except ValueError:
        # A malformed hash in the database must not crash the login endpoint.
        return False


def access_token_ttl_seconds() -> int:
    """Lifetime of an access token in seconds (returned to clients as expires_in)."""
    return get_settings().jwt_ttl_minutes * SECONDS_PER_MINUTE


def create_access_token(user_id: int) -> str:
    """Create a signed short-lived JWT access token for the user."""
    settings = get_settings()
    now = utc_now()
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(seconds=access_token_ttl_seconds()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int | None:
    """Return the user id from a valid token or None if the token is invalid or expired."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def generate_secret_token() -> str:
    """Generate a random URL-safe secret (device API key or refresh token)."""
    return secrets.token_urlsafe(SECRET_TOKEN_BYTES)


def hash_secret_token(token: str) -> str:
    """Return the SHA-256 hash of a secret token; only the hash is stored in the database.

    A fast hash is enough here, unlike passwords: the token has 256 bits of
    entropy, so brute force over the hash is infeasible.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
