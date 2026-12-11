from uuid import UUID

from sqlalchemy import delete, func, select, true, update
from sqlalchemy.orm import Session

from app.models.cafe import Cafe
from app.models.review import Review
from app.schemas.review import (
    ReviewPageQuery,
    ReviewRating,
    ReviewResponse,
    ReviewWrite,
)


class ReviewRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, cafe_id: UUID, user_id: UUID, data: ReviewWrite) -> ReviewResponse:
        review = Review(
            cafe_id=cafe_id, user_id=user_id, rating=data.rating, comment=data.comment
        )
        self.session.add(review)
        self.session.flush()
        return ReviewResponse.model_validate(review)

    def get(self, cafe_id: UUID, review_id: UUID) -> ReviewResponse | None:
        review = self.session.scalar(
            select(Review).where(Review.cafe_id == cafe_id, Review.id == review_id)
        )
        return ReviewResponse.model_validate(review) if review is not None else None

    def for_owner(self, cafe_id: UUID, user_id: UUID) -> ReviewResponse | None:
        review = self.session.scalar(
            select(Review).where(Review.cafe_id == cafe_id, Review.user_id == user_id)
        )
        return ReviewResponse.model_validate(review) if review is not None else None

    def replace(
        self, cafe_id: UUID, review_id: UUID, user_id: UUID, data: ReviewWrite
    ) -> ReviewResponse | None:
        review = self.session.scalar(
            update(Review)
            .where(
                Review.cafe_id == cafe_id,
                Review.id == review_id,
                Review.user_id == user_id,
            )
            .values(
                rating=data.rating,
                comment=data.comment,
                updated_at=func.statement_timestamp(),
            )
            .returning(Review)
        )
        return ReviewResponse.model_validate(review) if review is not None else None

    def remove(self, cafe_id: UUID, review_id: UUID, user_id: UUID) -> bool:
        removed = self.session.scalar(
            delete(Review)
            .where(
                Review.cafe_id == cafe_id,
                Review.id == review_id,
                Review.user_id == user_id,
            )
            .returning(Review.id)
        )
        return removed is not None

    def list_for_cafe(
        self, cafe_id: UUID, query: ReviewPageQuery
    ) -> tuple[ReviewRating, list[ReviewResponse]] | None:
        stats = (
            select(
                func.count().label("count"), func.avg(Review.rating).label("average")
            )
            .where(Review.cafe_id == cafe_id)
            .subquery()
        )
        page = (
            select(
                Review.id,
                Review.cafe_id,
                Review.rating,
                Review.comment,
                Review.created_at,
                Review.updated_at,
            )
            .where(Review.cafe_id == cafe_id)
            .order_by(Review.created_at.desc(), Review.id.desc())
            .limit(query.limit + 1)
            .offset(query.offset)
            .subquery()
        )
        # A single statement gives the page and aggregate the same snapshot.
        # An existing cafe still yields aggregate data when its page is empty.
        statement = (
            select(stats.c["count"], stats.c.average, *page.c)
            .select_from(Cafe)
            .join(stats, true())
            .outerjoin(page, true())
            .where(Cafe.id == cafe_id)
            .order_by(page.c.created_at.desc(), page.c.id.desc())
        )
        rows = self.session.execute(statement).mappings().all()
        if not rows:
            return None
        aggregate = ReviewRating(count=rows[0]["count"], average=rows[0]["average"])
        items = [
            ReviewResponse.model_validate(row) for row in rows if row["id"] is not None
        ]
        return aggregate, items
