from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.cafe import MAX_CAFE_OFFSET

type Rating = Annotated[int, Field(strict=True, ge=1, le=5)]


class ReviewWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Rating
    comment: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
        ]
        | None
    ) = None

    @field_validator("comment")
    @classmethod
    def reject_control_characters(cls, value: str | None) -> str | None:
        if value is not None and any(
            (ord(char) < 32 and char not in "\t\r\n")
            or 127 <= ord(char) <= 159
            or 0xD800 <= ord(char) <= 0xDFFF
            for char in value
        ):
            raise ValueError("Invalid review comment characters")
        return value


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    cafe_id: UUID
    rating: Rating
    comment: str | None
    created_at: datetime
    updated_at: datetime


class ReviewPageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(
        default=20, ge=1, le=100, description="Maximum page size.", examples=[20]
    )
    offset: int = Field(
        default=0, ge=0, le=MAX_CAFE_OFFSET, description="Rows to skip.", examples=[0]
    )


class ReviewRating(BaseModel):
    count: int = Field(ge=0)
    average: float | None = Field(ge=1, le=5, allow_inf_nan=False)


class ReviewPage(BaseModel):
    items: list[ReviewResponse]
    review_rating: ReviewRating
    limit: int
    offset: int
    next_offset: int | None
