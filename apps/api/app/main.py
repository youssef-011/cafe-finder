import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings
from app.routers.health import router as health_router

logger = logging.getLogger("uvicorn.error")


def create_app() -> FastAPI:
    settings = Settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            json.dumps({"event": "api.started", "environment": settings.environment})
        )
        yield

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.include_router(health_router)
    return app
