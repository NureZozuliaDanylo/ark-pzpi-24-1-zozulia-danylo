"""Statistics, the journal, export and import of garden data."""

from collections.abc import Sequence
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, JournalServiceDep, StatisticsServiceDep, TransferServiceDep
from app.api.responses import csv_response
from app.models import AuditRecord, Garden
from app.schemas import GardenRead
from app.schemas.irrigation import AuditRead, GardenTransfer, StatisticsPeriod, StatisticsRead

router = APIRouter(prefix="/gardens", tags=["reports"])


@router.get("/{garden_id}/statistics", response_model=StatisticsRead)
def read_statistics(
    garden_id: int,
    user: CurrentUser,
    service: StatisticsServiceDep,
    group_by: StatisticsPeriod = "day",
    date_from: date | None = None,
    date_to: date | None = None,
) -> StatisticsRead:
    """Water per bed and per area unit, soil moisture; 30 last days by default."""
    return service.garden_statistics(user, garden_id, group_by, date_from, date_to)


@router.get("/{garden_id}/statistics.csv", response_class=Response)
def export_statistics(
    garden_id: int,
    user: CurrentUser,
    service: StatisticsServiceDep,
    group_by: StatisticsPeriod = "day",
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    content = service.statistics_csv(user, garden_id, group_by, date_from, date_to)
    return csv_response(content, f"garden-{garden_id}-statistics.csv")


@router.get("/{garden_id}/measurements.csv", response_class=Response)
def export_measurements(
    garden_id: int,
    user: CurrentUser,
    service: StatisticsServiceDep,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    """Readings of all sensors for at most 92 days."""
    content = service.measurements_csv(user, garden_id, date_from, date_to)
    return csv_response(content, f"garden-{garden_id}-measurements.csv")


@router.get("/{garden_id}/journal", response_model=list[AuditRead])
def read_journal(
    garden_id: int,
    user: CurrentUser,
    service: JournalServiceDep,
    action: Annotated[str | None, Query(max_length=50, description="Beginning of the action name")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Sequence[AuditRecord]:
    """Actions of people and of the system in the garden, newest first."""
    return service.garden_journal(user, garden_id, action=action, limit=limit, offset=offset)


@router.get("/{garden_id}/export", response_model=GardenTransfer)
def export_garden(garden_id: int, user: CurrentUser, service: TransferServiceDep) -> GardenTransfer:
    """Settings, beds and open tasks of the garden in one file."""
    return service.export_garden(user, garden_id)


@router.post("/import", response_model=GardenRead, status_code=status.HTTP_201_CREATED)
def import_garden(payload: GardenTransfer, user: CurrentUser, service: TransferServiceDep) -> Garden:
    """Create a new garden from an exported file."""
    return service.import_garden(user, payload)
