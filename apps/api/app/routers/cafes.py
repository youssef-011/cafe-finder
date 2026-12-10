from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.openapi import (
    CAFE_EXAMPLE,
    CAFE_NOT_FOUND,
    DETAIL_EXAMPLES,
    PAGE,
    RATE_LIMITED,
    CafeId,
    error_doc,
    json_example,
    unavailable,
)
from app.routers.protection import client_identity, get_rate_limiter, limit_client
from app.routers.validation import RedactedValidationRoute
from app.schemas.cafe import (
    CafeDetailResponse,
    CafeSearchPage,
    CafeSearchQuery,
    NearbyCafePage,
    NearbyCafeQuery,
)
from app.services.cafes import (
    CafeCatalogueUnavailable,
    CafeNotFound,
    CafeService,
)


class NearbyCafeRoute(RedactedValidationRoute):
    validation_message = "Invalid nearby search parameters."


class CafeRoute(RedactedValidationRoute):
    validation_message = "Invalid cafe request parameters."


router = APIRouter(
    prefix="/cafes",
    tags=["cafes"],
    route_class=CafeRoute,
    dependencies=[Depends(limit_client("catalogue"))],
)
nearby_router = APIRouter(route_class=NearbyCafeRoute)
INVALID_CAFE = error_doc(
    "Invalid cafe UUID or query parameters.", CafeRoute.validation_message
)


def get_cafe_service(request: Request) -> CafeService:
    return cast(CafeService, request.app.state.cafes)


@contextmanager
def _translate_read_errors(operation: str) -> Iterator[None]:
    try:
        yield
    except CafeCatalogueUnavailable:
        raise HTTPException(
            status_code=503, detail=f"{operation} is unavailable."
        ) from None
    except CafeNotFound:
        raise HTTPException(status_code=404, detail="Cafe not found.") from None


@nearby_router.get(
    "/nearby",
    summary="Find cafes within a radius",
    description=(
        "Pass latitude as `lat` and longitude as `lng` in WGS 84 degrees. "
        "The radius is inclusive and measured in meters. PostGIS filters by radius and "
        "sorts by spheroidal `distance_m`, then cafe UUID. "
        "Use `next_offset` for the next page when it is non-null."
    ),
    responses={
        200: json_example(
            "A page ordered by distance.",
            {
                **PAGE,
                "items": [{**CAFE_EXAMPLE, "distance_m": 0.0}],
            },
        ),
        422: error_doc(
            "Invalid coordinates, radius, or pagination.",
            NearbyCafeRoute.validation_message,
        ),
        429: RATE_LIMITED,
        503: unavailable("Nearby search is unavailable."),
    },
)
def nearby_cafes(
    query: Annotated[NearbyCafeQuery, Query()],
    service: Annotated[CafeService, Depends(get_cafe_service)],
) -> NearbyCafePage:
    with _translate_read_errors("Nearby search"):
        return service.nearby(query)


router.include_router(nearby_router)


@router.get(
    "/search",
    summary="Search the local catalogue",
    description=(
        "Supply a case-insensitive literal name prefix `q`, an exact case-insensitive tag, "
        "or both. Optional minimum catalogue rating and exact price level filters combine "
        "with AND. Sort by name or descending catalogue rating, with unrated cafes last "
        "for rating sort. Name and UUID break rating ties. Use `next_offset` to continue."
    ),
    responses={
        200: json_example(
            "A page of catalogue matches.", {**PAGE, "items": [CAFE_EXAMPLE]}
        ),
        422: INVALID_CAFE,
        429: RATE_LIMITED,
        503: unavailable("Cafe search is unavailable."),
    },
)
def search_cafes(
    query: Annotated[CafeSearchQuery, Query()],
    service: Annotated[CafeService, Depends(get_cafe_service)],
) -> CafeSearchPage:
    with _translate_read_errors("Cafe search"):
        return service.search(query)


@router.get(
    "/{id}",
    summary="Read a cafe and optionally request live Google details",
    description=(
        "Get an independent catalogue record by UUID. Opt-in Google enrichment can incur "
        "Place Details charges for a linked cafe. Live content and third-party attributions "
        "are returned separately and are never stored by this endpoint. "
        "Missing links, missing configuration, and provider failures retain the local "
        "record with an explanatory `google_status`. Apply current Google Maps attribution "
        "and display rules before rendering live content."
    ),
    responses={
        200: {
            "description": "Cafe details with optional enrichment.",
            "content": {"application/json": {"examples": DETAIL_EXAMPLES}},
            "headers": {
                "Cache-Control": {
                    "description": "Set to no-store when include_google is true.",
                    "schema": {"type": "string", "enum": ["no-store"]},
                }
            },
        },
        404: CAFE_NOT_FOUND,
        422: INVALID_CAFE,
        429: RATE_LIMITED,
        503: unavailable("Cafe lookup is unavailable."),
    },
)
async def cafe_details(
    id: CafeId,
    request: Request,
    response: Response,
    service: Annotated[CafeService, Depends(get_cafe_service)],
    include_google: Annotated[
        bool,
        Query(
            description="Opt in to a live Google lookup for a linked, configured cafe.",
            examples=[False],
        ),
    ] = False,
) -> CafeDetailResponse:
    async def google_budget() -> None:
        await get_rate_limiter(request).check("google", client_identity(request))

    with _translate_read_errors("Cafe lookup"):
        result = await service.details(id, include_google, google_budget)
    if include_google:
        response.headers["Cache-Control"] = "no-store"
    return result
