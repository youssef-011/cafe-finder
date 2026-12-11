from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, cast

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response

from app.openapi import (
    CAFE_NOT_FOUND,
    INVALID_AUTH,
    PAGE,
    RATE_LIMITED,
    REVIEW_EXAMPLE,
    REVIEW_INPUT,
    CafeId,
    ReviewId,
    error_doc,
    json_example,
    unavailable,
)
from app.routers.auth import get_current_user, get_current_writer
from app.routers.protection import limit_client
from app.routers.validation import RedactedValidationRoute
from app.schemas.review import ReviewPage, ReviewPageQuery, ReviewResponse, ReviewWrite
from app.schemas.user import UserResponse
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
    422: error_doc(
        "Invalid review content, UUID, or pagination.", ReviewRoute.validation_message
    ),
    429: RATE_LIMITED,
    503: unavailable("Reviews are unavailable."),
}
REVIEW_NOT_FOUND = error_doc(
    "No review matches the cafe and review UUIDs, or the caller does not own the review for a write.",
    "Review not found.",
)
WRITE_ERRORS = ERRORS | {401: INVALID_AUTH}
CATALOGUE_LIMIT = [Depends(limit_client("catalogue"))]


def get_review_service(request: Request) -> ReviewService:
    return cast(ReviewService, request.app.state.reviews)


ReviewServiceDep = Annotated[ReviewService, Depends(get_review_service)]
ReviewOwner = Annotated[UserResponse, Depends(get_current_writer)]
ReviewBody = Annotated[
    ReviewWrite, Body(openapi_examples={"example": {"value": REVIEW_INPUT}})
]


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
    "",
    status_code=201,
    summary="Create a review",
    description="Create one review per cafe for the authenticated account. Comments are public untrusted text.",
    responses=WRITE_ERRORS
    | {
        201: json_example("The created review.", REVIEW_EXAMPLE),
        404: CAFE_NOT_FOUND,
        409: error_doc(
            "The caller already reviewed this cafe.", "You already reviewed this cafe."
        ),
    },
)
def create_review(
    cafe_id: CafeId,
    data: ReviewBody,
    user: ReviewOwner,
    service: ReviewServiceDep,
) -> ReviewResponse:
    with _translate_review_errors():
        return service.create(cafe_id, user.id, data)


@router.get(
    "",
    dependencies=CATALOGUE_LIMIT,
    summary="List reviews and the app rating",
    description=(
        "Read reviews for a cafe in descending creation time and UUID order. "
        "The average and count cover all app reviews for the cafe, independent of "
        "pagination, catalogue ratings, and Google Places. The average is null when "
        "the count is zero. Reviewer account identifiers and private fields are omitted."
    ),
    responses=ERRORS
    | {
        200: json_example(
            "A page and the cafe's app-review aggregate.",
            {
                **PAGE,
                "items": [REVIEW_EXAMPLE],
                "review_rating": {"count": 2, "average": 4.5},
            },
        ),
        404: CAFE_NOT_FOUND,
    },
)
def list_reviews(
    cafe_id: CafeId,
    query: Annotated[ReviewPageQuery, Query()],
    service: ReviewServiceDep,
) -> ReviewPage:
    with _translate_review_errors():
        return service.list_for_cafe(cafe_id, query)


@router.get(
    "/mine",
    summary="Read your review",
    description="Find the signed-in account's review for this cafe. No author data is returned.",
    responses=WRITE_ERRORS
    | {
        200: json_example("Your review.", REVIEW_EXAMPLE),
        404: error_doc("You have no review for this cafe.", "Review not found."),
    },
)
def get_my_review(
    cafe_id: CafeId,
    user: Annotated[UserResponse, Depends(get_current_user)],
    service: ReviewServiceDep,
    response: Response,
) -> ReviewResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with _translate_review_errors():
        try:
            return service.for_owner(cafe_id, user.id)
        except ReviewNotFound:
            raise HTTPException(
                status_code=404,
                detail="Review not found.",
                headers={"Cache-Control": "private, no-store"},
            ) from None


@router.get(
    "/{review_id}",
    dependencies=CATALOGUE_LIMIT,
    summary="Read a review",
    description="Read a public review by cafe and review UUID. Render its comment as untrusted text.",
    responses=ERRORS
    | {
        200: json_example("The requested review.", REVIEW_EXAMPLE),
        404: REVIEW_NOT_FOUND,
    },
)
def get_review(
    cafe_id: CafeId,
    review_id: ReviewId,
    service: ReviewServiceDep,
) -> ReviewResponse:
    with _translate_review_errors():
        return service.get(cafe_id, review_id)


@router.put(
    "/{review_id}",
    summary="Replace your review",
    description="Replace the caller's rating and comment. A missing or null comment clears the previous comment.",
    responses=WRITE_ERRORS
    | {
        200: json_example(
            "The updated review.",
            REVIEW_EXAMPLE
            | {
                "updated_at": "2026-12-10T13:00:00Z",
            },
        ),
        404: REVIEW_NOT_FOUND,
    },
)
def replace_review(
    cafe_id: CafeId,
    review_id: ReviewId,
    data: ReviewBody,
    user: ReviewOwner,
    service: ReviewServiceDep,
) -> ReviewResponse:
    with _translate_review_errors():
        return service.replace(cafe_id, review_id, user.id, data)


@router.delete(
    "/{review_id}",
    status_code=204,
    summary="Delete your review",
    description="Delete the caller's own review. A missing or non-owned review returns 404.",
    responses=WRITE_ERRORS
    | {204: {"description": "The review was deleted."}, 404: REVIEW_NOT_FOUND},
)
def delete_review(
    cafe_id: CafeId,
    review_id: ReviewId,
    user: ReviewOwner,
    service: ReviewServiceDep,
) -> Response:
    with _translate_review_errors():
        service.remove(cafe_id, review_id, user.id)
    return Response(status_code=204)
