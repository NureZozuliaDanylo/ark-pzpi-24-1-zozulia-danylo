"""Registration, login and the life cycle of user sessions."""

from fastapi import APIRouter, Response, status

from app.api.deps import AuthServiceDep
from app.models import User
from app.schemas import LoginRequest, RefreshRequest, RegisterRequest, TokenResponse, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, auth: AuthServiceDep) -> User:
    """Create a user account; explicit consent to data processing is mandatory."""
    return auth.register(payload)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, auth: AuthServiceDep) -> TokenResponse:
    """Check credentials and issue an access token and a refresh token."""
    return auth.login(payload.email, payload.password)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, auth: AuthServiceDep) -> TokenResponse:
    """Exchange a refresh token for a new pair of tokens; the old refresh token is revoked."""
    return auth.refresh(payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: RefreshRequest, auth: AuthServiceDep) -> Response:
    """End the session: the refresh token can no longer be used."""
    auth.logout(payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
