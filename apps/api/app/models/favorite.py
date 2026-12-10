from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

FAVORITE_USER_FK = "fk_favorites_user_id_users"
FAVORITE_CAFE_FK = "fk_favorites_cafe_id_cafes"


class Favorite(Base):
    __tablename__ = "favorites"
    __table_args__ = (
        Index("ix_favorites_user_feed", "user_id", "created_at", "cafe_id"),
        Index("ix_favorites_cafe_id", "cafe_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", name=FAVORITE_USER_FK, ondelete="CASCADE"),
        primary_key=True,
    )
    cafe_id: Mapped[UUID] = mapped_column(
        ForeignKey("cafes.id", name=FAVORITE_CAFE_FK, ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
