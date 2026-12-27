"""Business logic of watering: plan of a garden, drying forecast and light of a bed."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, IrrigationServiceDep
from app.models import WateringCommand
from app.schemas import WateringCommandRead
from app.schemas.irrigation import BedLightRead, ForecastRead, GardenPlanRead

router = APIRouter(tags=["irrigation"])


@router.get("/gardens/{garden_id}/irrigation-plan", response_model=GardenPlanRead)
def preview_plan(garden_id: int, user: CurrentUser, service: IrrigationServiceDep) -> GardenPlanRead:
    """Calculate doses of all beds and divide the available water; nothing is sent to devices."""
    return service.preview_plan(user, garden_id)


@router.post(
    "/gardens/{garden_id}/irrigation-plan/apply",
    response_model=list[WateringCommandRead],
    status_code=status.HTTP_201_CREATED,
)
def apply_plan(garden_id: int, user: CurrentUser, service: IrrigationServiceDep) -> Sequence[WateringCommand]:
    """Recalculate the plan and create watering commands without waiting for the scheduler."""
    return service.apply_plan(user, garden_id)


@router.get("/beds/{bed_id}/forecast", response_model=ForecastRead)
def read_forecast(bed_id: int, user: CurrentUser, service: IrrigationServiceDep) -> ForecastRead:
    """Predict when the bed dries out (least squares over the readings after the last watering)."""
    return service.bed_forecast(user, bed_id)


@router.get("/beds/{bed_id}/light", response_model=BedLightRead)
def read_light(
    bed_id: int,
    user: CurrentUser,
    service: IrrigationServiceDep,
    days: Annotated[int, Query(ge=1, le=31)] = 7,
) -> BedLightRead:
    """Daily light sums and hours of bright light compared with the need of the crop."""
    return service.bed_light(user, bed_id, days)
