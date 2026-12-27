"""Manual watering commands and the watering history of beds."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, WateringServiceDep
from app.models import WateringCommand, WateringEvent
from app.schemas import WateringCommandCreate, WateringCommandRead, WateringEventRead

router = APIRouter(tags=["watering"])


@router.post(
    "/beds/{bed_id}/watering-commands",
    response_model=WateringCommandRead,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_watering(
    bed_id: int, payload: WateringCommandCreate, user: CurrentUser, service: WateringServiceDep
) -> WateringCommand:
    """Queue manual watering of a bed; the device receives it on its next poll."""
    return service.create_manual_command(user, bed_id, payload.volume_l)


@router.get("/beds/{bed_id}/watering-commands", response_model=list[WateringCommandRead])
def list_watering_commands(
    bed_id: int,
    user: CurrentUser,
    service: WateringServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Sequence[WateringCommand]:
    return service.list_commands(user, bed_id, limit=limit, offset=offset)


@router.get("/beds/{bed_id}/watering-events", response_model=list[WateringEventRead])
def list_watering_events(
    bed_id: int,
    user: CurrentUser,
    service: WateringServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Sequence[WateringEvent]:
    return service.list_events(user, bed_id, limit=limit, offset=offset)
