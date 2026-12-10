from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

REVIEW_USER_FK = "fk_reviews_user_id_users"
REVIEW_CAFE_FK = "fk_reviews_cafe_id_cafes"
REVIEW_USER_CAFE_UNIQUE = "uq_reviews_user_id_cafe_id"


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "cafe_id", name=REVIEW_USER_CAFE_UNIQUE),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        CheckConstraint(
            "char_length(comment) BETWEEN 1 AND 2000 AND comment ~ '[^[:space:]]'",
            name="comment_valid",
        ),
        Index("ix_reviews_cafe_feed", "cafe_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", name=REVIEW_USER_FK, ondelete="CASCADE")
    )
    cafe_id: Mapped[UUID] = mapped_column(
        ForeignKey("cafes.id", name=REVIEW_CAFE_FK, ondelete="CASCADE")
    )
    rating: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
