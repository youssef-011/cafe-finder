from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.routers.auth import get_current_writer
from app.routers.protection import RATE_LIMIT_RESPONSE, limit_client
from app.routers.validation import RedactedValidationRoute
from app.schemas.review import ReviewPage, ReviewPageQuery, ReviewResponse, ReviewWrite
from app.schemas.user import ErrorResponse, UserResponse
from app.services.cafes import CafeNotFound
from app.services.reviews import (
    DuplicateReview,
    ReviewNotFound,
    ReviewService,
    ReviewsUnavailable,
)


class ReviewRoute(RedactedValidationRoute):
    validation_message = "Invalid review request."


router = APIRouter(
    prefix="/cafes/{cafe_id}/reviews", tags=["reviews"], route_class=ReviewRoute
)
ERRORS: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}
READ_ERRORS = ERRORS | RATE_LIMIT_RESPONSE
WRITE_ERRORS = READ_ERRORS | {401: {"model": ErrorResponse}}
CATALOGUE_LIMIT = [Depends(limit_client("catalogue"))]


def get_review_service(request: Request) -> ReviewService:
    return cast(ReviewService, request.app.state.reviews)


ReviewServiceDep = Annotated[ReviewService, Depends(get_review_service)]
ReviewOwner = Annotated[UserResponse, Depends(get_current_writer)]


@contextmanager
def _translate_review_errors() -> Iterator[None]:
    try:
        yield
    except CafeNotFound:
        raise HTTPException(status_code=404, detail="Cafe not found.") from None
    except ReviewNotFound:
        raise HTTPException(status_code=404, detail="Review not found.") from None
    except DuplicateReview:
        raise HTTPException(
            status_code=409, detail="You already reviewed this cafe."
        ) from None
    except ReviewsUnavailable:
        raise HTTPException(
            status_code=503, detail="Reviews are unavailable."
        ) from None


@router.post(
    "", status_code=201, responses=WRITE_ERRORS | {409: {"model": ErrorResponse}}
)
def create_review(
    cafe_id: UUID,
    data: ReviewWrite,
    user: ReviewOwner,
    service: ReviewServiceDep,
) -> ReviewResponse:
    with _translate_review_errors():
        return service.create(cafe_id, user.id, data)


@router.get("", responses=READ_ERRORS, dependencies=CATALOGUE_LIMIT)
def list_reviews(
    cafe_id: UUID,
    query: Annotated[ReviewPageQuery, Query()],
    service: ReviewServiceDep,
) -> ReviewPage:
    with _translate_review_errors():
        return service.list_for_cafe(cafe_id, query)


@router.get("/{review_id}", responses=READ_ERRORS, dependencies=CATALOGUE_LIMIT)
def get_review(
    cafe_id: UUID,
    review_id: UUID,
    service: ReviewServiceDep,
) -> ReviewResponse:
    with _translate_review_errors():
        return service.get(cafe_id, review_id)


@router.put("/{review_id}", responses=WRITE_ERRORS)
def replace_review(
    cafe_id: UUID,
    review_id: UUID,
    data: ReviewWrite,
    user: ReviewOwner,
    service: ReviewServiceDep,
) -> ReviewResponse:
    with _translate_review_errors():
        return service.replace(cafe_id, review_id, user.id, data)


@router.delete("/{review_id}", status_code=204, responses=WRITE_ERRORS)
def delete_review(
    cafe_id: UUID,
    review_id: UUID,
    user: ReviewOwner,
    service: ReviewServiceDep,
) -> Response:
    with _translate_review_errors():
        service.remove(cafe_id, review_id, user.id)
    return Response(status_code=204)
