from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.cafe import Cafe
from app.models.favorite import Favorite
from app.repositories.cafes import CAFE_RESPONSE_COLUMNS
from app.schemas.cafe import CafeResponse
from app.schemas.favorite import FavoritePageQuery, FavoriteResponse


class FavoriteRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, user_id: UUID, cafe_id: UUID) -> None:
        self.session.execute(
            insert(Favorite)
            .values(user_id=user_id, cafe_id=cafe_id)
            .on_conflict_do_nothing(index_elements=[Favorite.user_id, Favorite.cafe_id])
        )

    def remove(self, user_id: UUID, cafe_id: UUID) -> bool:
        """Remove this user's favorite and report whether the cafe exists."""
        removed = self.session.scalar(
            delete(Favorite)
            .where(Favorite.user_id == user_id, Favorite.cafe_id == cafe_id)
            .returning(Favorite.cafe_id)
        )
        if removed is not None:
            return True
        return (
            self.session.scalar(select(Cafe.id).where(Cafe.id == cafe_id)) is not None
        )

    def list_for_user(
        self, user_id: UUID, query: FavoritePageQuery
    ) -> list[FavoriteResponse]:
        statement = (
            select(*CAFE_RESPONSE_COLUMNS, Favorite.created_at.label("favorited_at"))
            .select_from(Favorite)
            .join(Cafe, Cafe.id == Favorite.cafe_id)
            .where(Favorite.user_id == user_id)
            .order_by(Favorite.created_at.desc(), Favorite.cafe_id.desc())
            .limit(query.limit + 1)
            .offset(query.offset)
        )
        favorites: list[FavoriteResponse] = []
        for row in self.session.execute(statement).mappings():
            cafe_fields = dict(row)
            favorited_at = cafe_fields.pop("favorited_at")
            favorites.append(
                FavoriteResponse(
                    cafe=CafeResponse.model_validate(cafe_fields),
                    favorited_at=favorited_at,
                )
            )
        return favorites
