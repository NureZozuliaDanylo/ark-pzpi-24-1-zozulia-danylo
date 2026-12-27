"""Protocol of interaction with IoT controllers (authentication by X-Device-Key).

Typical device cycle:
    1. GET  /iot/config            - download settings on start-up;
    2. POST /iot/measurements      - send buffered readings;
    3. GET  /iot/commands          - receive pending watering commands;
    4. POST /iot/commands/{id}/ack - report the result of a command;
    5. POST /iot/watering-events   - report watering performed autonomously.
"""

from collections.abc import Sequence

from fastapi import APIRouter, status

from app.api.deps import CurrentDevice, IotServiceDep
from app.models import WateringCommand, WateringEvent
from app.schemas import (
    IotBatchResult,
    IotCommandAck,
    IotConfig,
    IotMeasurementsBatch,
    IotWateringReport,
    WateringCommandRead,
    WateringEventRead,
)

router = APIRouter(prefix="/iot", tags=["iot"])


@router.get("/config", response_model=IotConfig)
def get_config(device: CurrentDevice, service: IotServiceDep) -> IotConfig:
    """Return the settings the device keeps in flash for autonomous operation."""
    return service.get_config(device)


@router.post("/measurements", response_model=IotBatchResult, status_code=status.HTTP_201_CREATED)
def upload_measurements(
    payload: IotMeasurementsBatch, device: CurrentDevice, service: IotServiceDep
) -> IotBatchResult:
    """Store a batch of readings; readings of unknown channels are skipped."""
    return service.store_measurements(device, payload)


@router.get("/commands", response_model=list[WateringCommandRead])
def fetch_commands(device: CurrentDevice, service: IotServiceDep) -> Sequence[WateringCommand]:
    """Return pending commands and mark them as sent to the device."""
    return service.deliver_commands(device)


@router.post("/commands/{command_id}/ack", response_model=WateringCommandRead)
def acknowledge_command(
    command_id: int, payload: IotCommandAck, device: CurrentDevice, service: IotServiceDep
) -> WateringCommand:
    """Close a command: on success a watering event is recorded."""
    return service.acknowledge_command(device, command_id, payload)


@router.post("/watering-events", response_model=WateringEventRead, status_code=status.HTTP_201_CREATED)
def report_local_watering(
    payload: IotWateringReport, device: CurrentDevice, service: IotServiceDep
) -> WateringEvent:
    """Record watering that the device performed in autonomous mode."""
    return service.record_local_watering(device, payload)
