"""Entry point of the BedWise server part (FastAPI application)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.api.routers import (
    admin,
    admin_data,
    auth,
    beds,
    crops,
    devices,
    gardens,
    iot,
    irrigation,
    notifications,
    reports,
    tasks,
    users,
    watering,
)
from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.errors import AppError, app_error_handler, validation_error_handler
from app.core.migrations import ensure_schema_is_current
from app.scheduler import scheduler
from app.seed import seed_crop_profiles

ROUTERS = (
    auth,
    users,
    crops,
    reports,
    gardens,
    beds,
    devices,
    irrigation,
    watering,
    tasks,
    notifications,
    iot,
    admin,
    admin_data,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Check the schema version, load reference data and start the scheduler."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(name)s: %(message)s")
    with engine.connect() as connection:
        ensure_schema_is_current(connection)
    with SessionLocal() as session:
        seed_crop_profiles(session)
    if get_settings().scheduler_enabled:
        async with scheduler(SessionLocal):
            yield
    else:
        yield


def create_app(*, init_database: bool = True) -> FastAPI:
    """Build the application; tests pass init_database=False and use their own database."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.3.0",
        description="REST API of the software system for robotic care of garden beds.",
        lifespan=lifespan if init_database else None,
    )
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    for module in ROUTERS:
        app.include_router(module.router, prefix=settings.api_prefix)

    @app.get("/health", tags=["service"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
