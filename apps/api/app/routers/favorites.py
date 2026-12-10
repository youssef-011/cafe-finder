from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from app.routers.auth import get_current_user, get_current_writer
from app.routers.protection import RATE_LIMIT_RESPONSE
from app.routers.validation import RedactedValidationRoute
from app.schemas.favorite import FavoritePage, FavoritePageQuery
from app.schemas.user import ErrorResponse, UserResponse
from app.services.favorites import FavoriteService


class FavoriteRoute(RedactedValidationRoute):
    validation_message = "Invalid favorites request parameters."


router = APIRouter(prefix="/favorites", tags=["favorites"], route_class=FavoriteRoute)
ERRORS: dict[int | str, dict[str, object]] = {
    **RATE_LIMIT_RESPONSE,
    401: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}
MUTATION_ERRORS = ERRORS | {404: {"model": ErrorResponse}}


def get_favorite_service(request: Request) -> FavoriteService:
    return cast(FavoriteService, request.app.state.favorites)


async def favorite_cafe_not_found_handler(_: Request, _exc: Exception) -> JSONResponse:
    error = ErrorResponse(detail="Cafe not found.")
    return JSONResponse(status_code=404, content=error.model_dump())


async def favorites_unavailable_handler(_: Request, _exc: Exception) -> JSONResponse:
    error = ErrorResponse(detail="Favorites are unavailable.")
    return JSONResponse(status_code=503, content=error.model_dump())


@router.put("/{cafe_id}", status_code=204, responses=MUTATION_ERRORS)
def add_favorite(
    cafe_id: UUID,
    user: Annotated[UserResponse, Depends(get_current_writer)],
    service: Annotated[FavoriteService, Depends(get_favorite_service)],
) -> Response:
    service.add(user.id, cafe_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.delete("/{cafe_id}", status_code=204, responses=MUTATION_ERRORS)
def remove_favorite(
    cafe_id: UUID,
    user: Annotated[UserResponse, Depends(get_current_writer)],
    service: Annotated[FavoriteService, Depends(get_favorite_service)],
) -> Response:
    service.remove(user.id, cafe_id)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("", responses=ERRORS)
def list_favorites(
    query: Annotated[FavoritePageQuery, Query()],
    user: Annotated[UserResponse, Depends(get_current_user)],
    service: Annotated[FavoriteService, Depends(get_favorite_service)],
    response: Response,
) -> FavoritePage:
    response.headers["Cache-Control"] = "no-store"
    return service.list_for_user(user.id, query)
