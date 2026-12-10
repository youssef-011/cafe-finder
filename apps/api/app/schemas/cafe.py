from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

type Tag = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]


class CafeCreate(BaseModel):
    """Independently sourced catalogue data and an optional provider identifier."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=255)
    address: str = Field(min_length=1, max_length=500)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False, strict=True)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False, strict=True)
    rating: float | None = Field(
        default=None, ge=0, le=5, allow_inf_nan=False, strict=True
    )
    price_level: int | None = Field(default=None, ge=0, le=4, strict=True)
    tags: list[Tag] = Field(default_factory=list)
    google_place_id: str | None = None

    @field_validator("google_place_id", mode="before")
    @classmethod
    def validate_google_place_id(cls, value: object) -> object:
        if isinstance(value, str) and (
            not value or any(char.isspace() for char in value)
        ):
            raise ValueError(
                "Google place ID must be nonempty and contain no whitespace"
            )
        return value


class CafeResponse(CafeCreate):
    id: UUID
