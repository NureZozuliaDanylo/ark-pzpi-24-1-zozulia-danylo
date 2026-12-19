"""Entry point of the BedWise server part (FastAPI application)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.api.routers import auth, beds, crops, devices, gardens, iot, tasks, users, watering
from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.errors import AppError, app_error_handler, validation_error_handler
from app.models import Base
from app.seed import seed_crop_profiles

ROUTERS = (auth, users, crops, gardens, beds, devices, watering, tasks, iot)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Create missing tables and load reference data on start-up."""
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        seed_crop_profiles(session)
    yield


def create_app(*, init_database: bool = True) -> FastAPI:
    """Build the application; tests pass init_database=False and use their own database."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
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
