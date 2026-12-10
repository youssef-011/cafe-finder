from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.cafe import MAX_CAFE_OFFSET, CafeResponse


class FavoritePageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(
        default=20, ge=1, le=100, description="Maximum page size.", examples=[20]
    )
    offset: int = Field(
        default=0, ge=0, le=MAX_CAFE_OFFSET, description="Rows to skip.", examples=[0]
    )


class FavoriteResponse(BaseModel):
    cafe: CafeResponse
    favorited_at: datetime


class FavoritePage(BaseModel):
    items: list[FavoriteResponse]
    limit: int
    offset: int
    next_offset: int | None
