import logging
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg.errors import ForeignKeyViolation, UniqueViolation
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.db import Database
from app.models.review import REVIEW_CAFE_FK, REVIEW_USER_CAFE_UNIQUE, REVIEW_USER_FK
from app.repositories.reviews import ReviewRepository
from app.schemas.cafe import MAX_CAFE_OFFSET
from app.schemas.review import ReviewPage, ReviewPageQuery, ReviewResponse, ReviewWrite
from app.services.cafes import CafeNotFound
from app.services.tokens import InvalidAuthentication

logger = logging.getLogger("uvicorn.error")


class ReviewNotFound(Exception):
    """No review matches the requested cafe, ID, and any required owner."""


class DuplicateReview(Exception):
    """The user already reviewed the cafe."""


class ReviewsUnavailable(Exception):
    """The reviews operation could not be completed."""


class ReviewService:
    def __init__(self, database: Database) -> None:
        self._database = database

    @contextmanager
    def _transaction(self) -> Iterator[ReviewRepository]:
        try:
            with self._database.sessions().begin() as session:
                yield ReviewRepository(session)
        except (SQLAlchemyError, ValidationError) as exc:
            if isinstance(exc, IntegrityError):
                original = exc.orig
                if isinstance(original, ForeignKeyViolation):
                    if original.diag.constraint_name == REVIEW_CAFE_FK:
                        raise CafeNotFound from None
                    if original.diag.constraint_name == REVIEW_USER_FK:
                        raise InvalidAuthentication from None
                if (
                    isinstance(original, UniqueViolation)
                    and original.diag.constraint_name == REVIEW_USER_CAFE_UNIQUE
                ):
                    raise DuplicateReview from None
            logger.error('{"event":"reviews.database_error"}')
            raise ReviewsUnavailable from None

    def create(self, cafe_id: UUID, user_id: UUID, data: ReviewWrite) -> ReviewResponse:
        with self._transaction() as repository:
            return repository.add(cafe_id, user_id, data)

    def get(self, cafe_id: UUID, review_id: UUID) -> ReviewResponse:
        with self._transaction() as repository:
            review = repository.get(cafe_id, review_id)
            if review is None:
                raise ReviewNotFound
            return review

    def for_owner(self, cafe_id: UUID, user_id: UUID) -> ReviewResponse:
        with self._transaction() as repository:
            review = repository.for_owner(cafe_id, user_id)
            if review is None:
                raise ReviewNotFound
            return review

    def replace(
        self, cafe_id: UUID, review_id: UUID, user_id: UUID, data: ReviewWrite
    ) -> ReviewResponse:
        with self._transaction() as repository:
            review = repository.replace(cafe_id, review_id, user_id, data)
            if review is None:
                raise ReviewNotFound
            return review

    def remove(self, cafe_id: UUID, review_id: UUID, user_id: UUID) -> None:
        with self._transaction() as repository:
            if not repository.remove(cafe_id, review_id, user_id):
                raise ReviewNotFound

    def list_for_cafe(self, cafe_id: UUID, query: ReviewPageQuery) -> ReviewPage:
        with self._transaction() as repository:
            page = repository.list_for_cafe(cafe_id, query)
            if page is None:
                raise CafeNotFound
            aggregate, reviews = page
        following = query.offset + query.limit
        return ReviewPage(
            items=reviews[: query.limit],
            review_rating=aggregate,
            offset=query.offset,
            limit=query.limit,
            next_offset=(
                following
                if len(reviews) > query.limit and following <= MAX_CAFE_OFFSET
                else None
            ),
        )
