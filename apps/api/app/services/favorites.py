import logging
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg.errors import ForeignKeyViolation
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.db import Database
from app.models.favorite import FAVORITE_CAFE_FK, FAVORITE_USER_FK
from app.repositories.favorites import FavoriteRepository
from app.schemas.cafe import MAX_CAFE_OFFSET
from app.schemas.favorite import FavoritePage, FavoritePageQuery
from app.services.tokens import InvalidAuthentication

logger = logging.getLogger("uvicorn.error")


class FavoriteCafeNotFound(Exception):
    """The requested cafe does not exist in the catalogue."""


class FavoritesUnavailable(Exception):
    """The favorite operation could not be completed."""


class FavoriteService:
    def __init__(self, database: Database) -> None:
        self._database = database

    @contextmanager
    def _transaction(self) -> Iterator[FavoriteRepository]:
        try:
            with self._database.sessions().begin() as session:
                yield FavoriteRepository(session)
        except (SQLAlchemyError, ValidationError) as exc:
            if isinstance(exc, IntegrityError) and isinstance(
                exc.orig, ForeignKeyViolation
            ):
                if exc.orig.diag.constraint_name == FAVORITE_CAFE_FK:
                    raise FavoriteCafeNotFound from None
                if exc.orig.diag.constraint_name == FAVORITE_USER_FK:
                    raise InvalidAuthentication from None
            logger.error('{"event":"favorites.database_error"}')
            raise FavoritesUnavailable from None

    def add(self, user_id: UUID, cafe_id: UUID) -> None:
        with self._transaction() as repository:
            repository.add(user_id, cafe_id)

    def remove(self, user_id: UUID, cafe_id: UUID) -> None:
        with self._transaction() as repository:
            if not repository.remove(user_id, cafe_id):
                raise FavoriteCafeNotFound

    def list_for_user(self, user_id: UUID, query: FavoritePageQuery) -> FavoritePage:
        with self._transaction() as repository:
            favorites = repository.list_for_user(user_id, query)
        following = query.offset + query.limit
        return FavoritePage(
            items=favorites[: query.limit],
            offset=query.offset,
            limit=query.limit,
            next_offset=(
                following
                if len(favorites) > query.limit and following <= MAX_CAFE_OFFSET
                else None
            ),
        )
