from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from app.openapi import (
    CAFE_EXAMPLE,
    CAFE_NOT_FOUND,
    CREATED_AT,
    INVALID_AUTH,
    NO_STORE_HEADER,
    PAGE,
    RATE_LIMITED,
    CafeId,
    error_doc,
    json_example,
    unavailable,
)
from app.routers.auth import get_current_user, get_current_writer
from app.routers.validation import RedactedValidationRoute
from app.schemas.favorite import FavoritePage, FavoritePageQuery
from app.schemas.user import ErrorResponse, UserResponse
from app.services.favorites import FavoriteService


class FavoriteRoute(RedactedValidationRoute):
    validation_message = "Invalid favorites request parameters."


router = APIRouter(prefix="/favorites", tags=["favorites"], route_class=FavoriteRoute)
ERRORS: dict[int | str, dict[str, object]] = {
    401: INVALID_AUTH,
    422: error_doc(
        "Invalid cafe UUID or pagination.", FavoriteRoute.validation_message
    ),
    429: RATE_LIMITED,
    503: unavailable("Favorites are unavailable."),
}
MUTATION_ERRORS = ERRORS | {404: CAFE_NOT_FOUND}


def get_favorite_service(request: Request) -> FavoriteService:
    return cast(FavoriteService, request.app.state.favorites)


async def favorite_cafe_not_found_handler(_: Request, _exc: Exception) -> JSONResponse:
    error = ErrorResponse(detail="Cafe not found.")
    return JSONResponse(status_code=404, content=error.model_dump())


async def favorites_unavailable_handler(_: Request, _exc: Exception) -> JSONResponse:
    error = ErrorResponse(detail="Favorites are unavailable.")
    return JSONResponse(status_code=503, content=error.model_dump())


@router.put(
    "/{cafe_id}",
    status_code=204,
    summary="Save a cafe",
    description="Save a cafe for the authenticated account. Repeating the request preserves the original save time.",
    responses=MUTATION_ERRORS
    | {
        204: {"description": "The cafe is saved.", "headers": NO_STORE_HEADER},
    },
)
def add_favorite(
    cafe_id: CafeId,
    user: Annotated[UserResponse, Depends(get_current_writer)],
    service: Annotated[FavoriteService, Depends(get_favorite_service)],
) -> Response:
    service.add(user.id, cafe_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.delete(
    "/{cafe_id}",
    status_code=204,
    summary="Remove a saved cafe",
    description="Remove the authenticated account's favorite. An existing cafe that was already unsaved also returns 204.",
    responses=MUTATION_ERRORS
    | {
        204: {"description": "The cafe is unsaved.", "headers": NO_STORE_HEADER},
    },
)
def remove_favorite(
    cafe_id: CafeId,
    user: Annotated[UserResponse, Depends(get_current_writer)],
    service: Annotated[FavoriteService, Depends(get_favorite_service)],
) -> Response:
    service.remove(user.id, cafe_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get(
    "",
    summary="List saved cafes",
    description="List only the caller's favorites, newest first with descending cafe UUID as the tie-breaker.",
    responses=ERRORS
    | {
        200: {
            **json_example(
                "A page of the caller's favorites.",
                {
                    **PAGE,
                    "items": [{"cafe": CAFE_EXAMPLE, "favorited_at": CREATED_AT}],
                },
            ),
            "headers": NO_STORE_HEADER,
        },
    },
)
def list_favorites(
    query: Annotated[FavoritePageQuery, Query()],
    user: Annotated[UserResponse, Depends(get_current_user)],
    service: Annotated[FavoriteService, Depends(get_favorite_service)],
    response: Response,
) -> FavoritePage:
    response.headers["Cache-Control"] = "no-store"
    return service.list_for_user(user.id, query)
