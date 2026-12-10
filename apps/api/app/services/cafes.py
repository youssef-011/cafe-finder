import logging
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.clients.google_places import GooglePlacesClient, PlacesError
from app.db import Database
from app.repositories.cafes import CafeRepository
from app.schemas.cafe import (
    MAX_CAFE_OFFSET,
    CafeDetailResponse,
    CafeResponse,
    CafeSearchPage,
    CafeSearchQuery,
    NearbyCafePage,
    NearbyCafeQuery,
)
from app.schemas.places import PlaceDetailsRequest

logger = logging.getLogger("uvicorn.error")


class CafeCatalogueUnavailable(Exception):
    """The catalogue could not complete a read."""


class CafeNotFound(Exception):
    """The independent catalogue does not contain this cafe."""


class CafeService:
    def __init__(
        self,
        database: Database,
        google_places: GooglePlacesClient | None,
    ) -> None:
        self._database = database
        self._google_places = google_places

    @contextmanager
    def _repository(self, failure_event: str) -> Iterator[CafeRepository]:
        try:
            with self._database.sessions()() as session:
                yield CafeRepository(session)
        except (SQLAlchemyError, ValidationError):
            logger.error('{"event":"%s"}', failure_event)
            raise CafeCatalogueUnavailable from None

    @staticmethod
    def _next_offset(offset: int, limit: int, count: int) -> int | None:
        following = offset + limit
        return following if count > limit and following <= MAX_CAFE_OFFSET else None

    def nearby(self, query: NearbyCafeQuery) -> NearbyCafePage:
        with self._repository("cafes.nearby_search_failed") as repository:
            cafes = repository.find_nearby(query)
        return NearbyCafePage(
            items=cafes[: query.limit],
            limit=query.limit,
            offset=query.offset,
            next_offset=self._next_offset(query.offset, query.limit, len(cafes)),
        )

    def search(self, query: CafeSearchQuery) -> CafeSearchPage:
        with self._repository("cafes.search_failed") as repository:
            cafes = repository.search(query)
        return CafeSearchPage(
            items=cafes[: query.limit],
            limit=query.limit,
            offset=query.offset,
            next_offset=self._next_offset(query.offset, query.limit, len(cafes)),
        )

    def _get(self, cafe_id: UUID) -> CafeResponse:
        with self._repository("cafes.details_failed") as repository:
            cafe = repository.get(cafe_id)
        if cafe is None:
            raise CafeNotFound
        return cafe

    async def details(
        self,
        cafe_id: UUID,
        include_google: bool,
        google_budget: Callable[[], Awaitable[None]],
    ) -> CafeDetailResponse:
        cafe = await run_in_threadpool(self._get, cafe_id)
        if not include_google:
            return CafeDetailResponse(cafe=cafe, google_status="not_requested")
        if cafe.google_place_id is None:
            return CafeDetailResponse(cafe=cafe, google_status="not_linked")
        if self._google_places is None:
            return CafeDetailResponse(cafe=cafe, google_status="not_configured")

        try:
            google = await self._google_places.get_place(
                PlaceDetailsRequest(place_id=cafe.google_place_id),
                before_attempt=google_budget,
            )
        except (PlacesError, ValidationError):
            logger.warning('{"event":"cafes.google_details_unavailable"}')
            return CafeDetailResponse(cafe=cafe, google_status="unavailable")
        return CafeDetailResponse(cafe=cafe, google_status="available", google=google)
