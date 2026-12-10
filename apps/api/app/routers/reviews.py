from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.routers.auth import get_current_user
from app.routers.cafes import client_address
from app.routers.validation import RedactedValidationRoute
from app.schemas.review import ReviewPage, ReviewPageQuery, ReviewResponse, ReviewWrite
from app.schemas.user import ErrorResponse, UserResponse
from app.services.cafes import CafeNotFound, CafeRateLimited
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
READ_ERRORS = ERRORS | {429: {"model": ErrorResponse}}
WRITE_ERRORS = ERRORS | {401: {"model": ErrorResponse}}


def get_review_service(request: Request) -> ReviewService:
    return cast(ReviewService, request.app.state.reviews)


ReviewServiceDep = Annotated[ReviewService, Depends(get_review_service)]
ReviewOwner = Annotated[UserResponse, Depends(get_current_user)]


@contextmanager
def _translate_review_errors() -> Iterator[None]:
    try:
        yield
    except CafeRateLimited as exc:
        raise HTTPException(
            status_code=429,
            detail="Review read rate limit exceeded.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None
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


@router.get("", responses=READ_ERRORS)
def list_reviews(
    cafe_id: UUID,
    query: Annotated[ReviewPageQuery, Query()],
    request: Request,
    service: ReviewServiceDep,
) -> ReviewPage:
    with _translate_review_errors():
        return service.list_for_cafe(cafe_id, query, client_address(request))


@router.get("/{review_id}", responses=READ_ERRORS)
def get_review(
    cafe_id: UUID,
    review_id: UUID,
    request: Request,
    service: ReviewServiceDep,
) -> ReviewResponse:
    with _translate_review_errors():
        return service.get(cafe_id, review_id, client_address(request))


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
