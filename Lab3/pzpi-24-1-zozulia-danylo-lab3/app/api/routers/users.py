"""Profile of the current user, personal data export and account deletion."""

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, UserServiceDep
from app.models import User
from app.schemas import UserRead, UserUpdate
from app.schemas.irrigation import PersonalDataExport

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserRead)
def read_me(user: CurrentUser) -> User:
    """Return the profile of the authenticated user."""
    return user


@router.patch("/me", response_model=UserRead)
def update_me(payload: UserUpdate, user: CurrentUser, service: UserServiceDep) -> User:
    """Change name, interface language, unit system or time zone."""
    return service.update_profile(user, payload)


@router.get("/me/export", response_model=PersonalDataExport)
def export_my_data(user: CurrentUser, service: UserServiceDep) -> PersonalDataExport:
    """Export all personal data of the user in a machine-readable form (GDPR)."""
    return service.export_personal_data(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(user: CurrentUser, service: UserServiceDep) -> Response:
    """Delete the account (right to erasure); shared gardens must be transferred first."""
    service.delete_account(user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
