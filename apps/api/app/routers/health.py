from typing import Literal, cast

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.db import Database
from app.openapi import json_example, unavailable
from app.routers.protection import get_rate_limiter

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get(
    "/health",
    summary="Check API liveness",
    description="Check that the API responds without contacting PostgreSQL, Redis, or Google Places.",
    responses={200: json_example("The API is responding.", {"status": "ok"})},
)
async def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/ready",
    summary="Check serving readiness",
    description="Check the runtime schema, authentication configuration and Redis without consuming quota.",
    responses={
        200: json_example("Ready.", {"status": "ok"}),
        503: unavailable("Service unavailable."),
    },
)
async def ready(request: Request) -> HealthResponse:
    if (
        request.app.state.authentication is None
        or not await get_rate_limiter(request).ready()
    ):
        raise HTTPException(503, "Service unavailable.")
    try:
        await run_in_threadpool(
            cast(Database, request.app.state.database).check_runtime_schema
        )
    except (SQLAlchemyError, ValidationError):
        raise HTTPException(503, "Service unavailable.") from None
    return HealthResponse(status="ok")
