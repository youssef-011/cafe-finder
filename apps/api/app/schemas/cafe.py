from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.places import GooglePlaceDetails

type Tag = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
]

MAX_CAFE_OFFSET = 10_000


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


class NearbyCafeQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: float = Field(
        ge=-90,
        le=90,
        allow_inf_nan=False,
        description="WGS 84 latitude in degrees.",
        examples=[30.0636],
    )
    lng: float = Field(
        ge=-180,
        le=180,
        allow_inf_nan=False,
        description="WGS 84 longitude in degrees.",
        examples=[31.2199],
    )
    radius: float = Field(
        ge=1,
        le=50_000,
        allow_inf_nan=False,
        description="Inclusive radius in meters.",
        examples=[3000.0],
    )
    limit: int = Field(
        default=20, ge=1, le=100, description="Maximum page size.", examples=[20]
    )
    offset: int = Field(
        default=0, ge=0, le=MAX_CAFE_OFFSET, description="Rows to skip.", examples=[0]
    )


class NearbyCafe(CafeResponse):
    distance_m: float = Field(ge=0, allow_inf_nan=False)


class CafePage[Item: CafeResponse](BaseModel):
    items: list[Item]
    limit: int
    offset: int
    next_offset: int | None


class NearbyCafePage(CafePage[NearbyCafe]):
    """A page ordered by distance from the search origin."""


class CafeSearchPage(CafePage[CafeResponse]):
    """A page of independently sourced catalogue matches."""


class CafeSearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    q: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
        description="Case-insensitive literal name prefix.",
        examples=["example"],
    )
    tag: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        description="Case-insensitive exact tag.",
        examples=["wifi"],
    )
    min_rating: float | None = Field(
        default=None,
        ge=0,
        le=5,
        allow_inf_nan=False,
        description="Minimum catalogue rating.",
        examples=[4.5],
    )
    price_level: int | None = Field(
        default=None,
        ge=0,
        le=4,
        description="Exact catalogue price level.",
        examples=[2],
    )
    sort: Literal["name", "rating"] = Field(
        default="name",
        description="Name ascending or rating descending.",
        examples=["name"],
    )
    limit: int = Field(
        default=20, ge=1, le=100, description="Maximum page size.", examples=[20]
    )
    offset: int = Field(
        default=0, ge=0, le=MAX_CAFE_OFFSET, description="Rows to skip.", examples=[0]
    )

    @field_validator("q", "tag")
    @classmethod
    def validate_search_text(cls, value: str | None) -> str | None:
        if value is not None and any(
            ord(char) < 32 or ord(char) == 127 for char in value
        ):
            raise ValueError("Search text must not contain control characters")
        return value

    @model_validator(mode="after")
    def require_search_term(self) -> Self:
        if self.q is None and self.tag is None:
            raise ValueError("Provide a name prefix or tag")
        return self


class CafeDetailResponse(BaseModel):
    cafe: CafeResponse
    google_status: Literal[
        "not_requested", "not_linked", "not_configured", "unavailable", "available"
    ] = Field(
        description=(
            "Whether a live lookup was requested, linked, configured, and successful. "
            "Unavailable indicates a failed upstream lookup."
        )
    )
    google: GooglePlaceDetails | None = Field(
        default=None, description="Live Google data with any third-party attributions."
    )
