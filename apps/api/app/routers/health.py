from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.openapi import json_example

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
