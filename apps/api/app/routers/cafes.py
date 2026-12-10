from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.routers.validation import RedactedValidationRoute
from app.schemas.cafe import (
    CafeDetailResponse,
    CafeSearchPage,
    CafeSearchQuery,
    NearbyCafePage,
    NearbyCafeQuery,
)
from app.schemas.user import ErrorResponse
from app.services.cafes import (
    CafeCatalogueUnavailable,
    CafeNotFound,
    CafeRateLimited,
    CafeService,
)


class NearbyCafeRoute(RedactedValidationRoute):
    validation_message = "Invalid nearby search parameters."


class CafeRoute(RedactedValidationRoute):
    validation_message = "Invalid cafe request parameters."


router = APIRouter(prefix="/cafes", tags=["cafes"], route_class=CafeRoute)
nearby_router = APIRouter(route_class=NearbyCafeRoute)
READ_ERRORS: dict[int | str, dict[str, object]] = {
    422: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


def get_cafe_service(request: Request) -> CafeService:
    return cast(CafeService, request.app.state.cafes)


def _client_address(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


@contextmanager
def _translate_read_errors(operation: str) -> Iterator[None]:
    try:
        yield
    except CafeRateLimited as exc:
        raise HTTPException(
            status_code=429,
            detail=f"{operation} rate limit exceeded.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
    except CafeCatalogueUnavailable:
        raise HTTPException(
            status_code=503, detail=f"{operation} is unavailable."
        ) from None
    except CafeNotFound:
        raise HTTPException(status_code=404, detail="Cafe not found.") from None


@nearby_router.get("/nearby", responses=READ_ERRORS)
def nearby_cafes(
    request: Request,
    query: Annotated[NearbyCafeQuery, Query()],
    service: Annotated[CafeService, Depends(get_cafe_service)],
) -> NearbyCafePage:
    with _translate_read_errors("Nearby search"):
        return service.nearby(query, _client_address(request))


router.include_router(nearby_router)


@router.get("/search", responses=READ_ERRORS)
def search_cafes(
    request: Request,
    query: Annotated[CafeSearchQuery, Query()],
    service: Annotated[CafeService, Depends(get_cafe_service)],
) -> CafeSearchPage:
    with _translate_read_errors("Cafe search"):
        return service.search(query, _client_address(request))


@router.get("/{id}", responses=READ_ERRORS | {404: {"model": ErrorResponse}})
async def cafe_details(
    id: UUID,
    request: Request,
    response: Response,
    service: Annotated[CafeService, Depends(get_cafe_service)],
    include_google: Annotated[bool, Query()] = False,
) -> CafeDetailResponse:
    with _translate_read_errors("Cafe lookup"):
        result = await service.details(id, include_google, _client_address(request))
    if include_google:
        response.headers["Cache-Control"] = "no-store"
    return result
