from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.routers.validation import RedactedValidationRoute
from app.schemas.cafe import NearbyCafePage, NearbyCafeQuery
from app.schemas.user import ErrorResponse
from app.services.nearby_cafes import (
    NearbyCafeService,
    NearbySearchRateLimited,
    NearbySearchUnavailable,
)


class NearbyCafeRoute(RedactedValidationRoute):
    validation_message = "Invalid nearby search parameters."


router = APIRouter(prefix="/cafes", tags=["cafes"], route_class=NearbyCafeRoute)


def get_nearby_service(request: Request) -> NearbyCafeService:
    return cast(NearbyCafeService, request.app.state.nearby_cafes)


@router.get(
    "/nearby",
    responses={
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def nearby_cafes(
    request: Request,
    query: Annotated[NearbyCafeQuery, Query()],
    service: Annotated[NearbyCafeService, Depends(get_nearby_service)],
) -> NearbyCafePage:
    client = request.client.host if request.client is not None else "unknown"
    try:
        return service.search(query, client)
    except NearbySearchRateLimited as exc:
        raise HTTPException(
            status_code=429,
            detail="Nearby search rate limit exceeded.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except NearbySearchUnavailable:
        raise HTTPException(
            status_code=503, detail="Nearby search is unavailable."
        ) from None
