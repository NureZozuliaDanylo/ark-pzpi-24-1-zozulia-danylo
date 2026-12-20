"""IoT devices of a garden and sensors connected to them."""

from collections.abc import Sequence
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DeviceServiceDep
from app.models import Device, Measurement, Sensor
from app.schemas import (
    DeviceCreate,
    DeviceRead,
    DeviceUpdate,
    DeviceWithKey,
    MeasurementRead,
    SensorCreate,
    SensorRead,
    SensorUpdate,
)

router = APIRouter(tags=["devices"])


# ------------------------------------------------------------------ devices
@router.get("/gardens/{garden_id}/devices", response_model=list[DeviceRead])
def list_devices(garden_id: int, user: CurrentUser, service: DeviceServiceDep) -> Sequence[Device]:
    return service.list_devices(user, garden_id)


@router.post(
    "/gardens/{garden_id}/devices", response_model=DeviceWithKey, status_code=status.HTTP_201_CREATED
)
def register_device(
    garden_id: int, payload: DeviceCreate, user: CurrentUser, service: DeviceServiceDep
) -> DeviceWithKey:
    """Register a controller; the API key is returned once and stored only as a hash."""
    return service.register_device(user, garden_id, payload)


@router.get("/devices/{device_id}", response_model=DeviceRead)
def read_device(device_id: int, user: CurrentUser, service: DeviceServiceDep) -> Device:
    return service.get_device(user, device_id)


@router.patch("/devices/{device_id}", response_model=DeviceRead)
def update_device(
    device_id: int, payload: DeviceUpdate, user: CurrentUser, service: DeviceServiceDep
) -> Device:
    return service.update_device(user, device_id, payload)


@router.post("/devices/{device_id}/rotate-key", response_model=DeviceWithKey)
def rotate_device_key(device_id: int, user: CurrentUser, service: DeviceServiceDep) -> DeviceWithKey:
    """Issue a new API key; the previous key stops working immediately."""
    return service.rotate_key(user, device_id)


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(device_id: int, user: CurrentUser, service: DeviceServiceDep) -> Response:
    service.delete_device(user, device_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ sensors
@router.get("/devices/{device_id}/sensors", response_model=list[SensorRead])
def list_sensors(device_id: int, user: CurrentUser, service: DeviceServiceDep) -> Sequence[Sensor]:
    return service.list_sensors(user, device_id)


@router.post("/devices/{device_id}/sensors", response_model=SensorRead, status_code=status.HTTP_201_CREATED)
def create_sensor(
    device_id: int, payload: SensorCreate, user: CurrentUser, service: DeviceServiceDep
) -> Sensor:
    return service.create_sensor(user, device_id, payload)


@router.patch("/sensors/{sensor_id}", response_model=SensorRead)
def update_sensor(
    sensor_id: int, payload: SensorUpdate, user: CurrentUser, service: DeviceServiceDep
) -> Sensor:
    """Bind the sensor to a bed or change its calibration values."""
    return service.update_sensor(user, sensor_id, payload)


@router.delete("/sensors/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sensor(sensor_id: int, user: CurrentUser, service: DeviceServiceDep) -> Response:
    service.delete_sensor(user, sensor_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sensors/{sensor_id}/measurements", response_model=list[MeasurementRead])
def list_measurements(
    sensor_id: int,
    user: CurrentUser,
    service: DeviceServiceDep,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Sequence[Measurement]:
    """Return sensor readings for a period, newest first. Dates are interpreted in UTC."""
    return service.list_measurements(
        user, sensor_id, date_from=date_from, date_to=date_to, limit=limit, offset=offset
    )
