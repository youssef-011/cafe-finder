import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.db import Database, DatabaseSettings
from app.routers.health import router as health_router
from app.routers.users import router as users_router
from app.services.registration import RegistrationService

logger = logging.getLogger("uvicorn.error")


def create_app(database_settings: DatabaseSettings | None = None) -> FastAPI:
    settings = Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(database_settings)
        app.state.registration = RegistrationService(database)
        logger.info(
            json.dumps({"event": "api.started", "environment": settings.environment})
        )
        try:
            yield
        finally:
            await run_in_threadpool(database.dispose)

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.include_router(health_router)
    app.include_router(users_router)
    return app
