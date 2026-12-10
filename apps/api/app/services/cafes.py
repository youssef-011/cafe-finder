import logging
from collections.abc import Iterator
from contextlib import contextmanager
from math import ceil
from threading import Lock
from time import monotonic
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
REQUESTS_PER_WINDOW = 60
WINDOW_SECONDS = 60
MAX_TRACKED_CLIENTS = 4096


class CafeCatalogueUnavailable(Exception):
    """The catalogue could not complete a read."""


class CafeRateLimited(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__("Cafe catalogue rate limit exceeded")


class CafeNotFound(Exception):
    """The independent catalogue does not contain this cafe."""


class CafeReadLimiter:
    def __init__(self) -> None:
        self._rate_lock = Lock()
        self._window_end = monotonic() + WINDOW_SECONDS
        self._counts: dict[str, int] = {}

    def allow(self, client: str) -> None:
        with self._rate_lock:
            now = monotonic()
            if now >= self._window_end:
                self._window_end = now + WINDOW_SECONDS
                self._counts.clear()
            count = self._counts.get(client, 0)
            if count >= REQUESTS_PER_WINDOW or (
                count == 0 and len(self._counts) >= MAX_TRACKED_CLIENTS
            ):
                raise CafeRateLimited(ceil(self._window_end - now))
            self._counts[client] = count + 1


class CafeService:
    def __init__(
        self,
        database: Database,
        google_places: GooglePlacesClient | None,
        read_limiter: CafeReadLimiter,
    ) -> None:
        self._database = database
        self._google_places = google_places
        self._read_limiter = read_limiter

    @contextmanager
    def _repository(self, client: str, failure_event: str) -> Iterator[CafeRepository]:
        self._read_limiter.allow(client)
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

    def nearby(self, query: NearbyCafeQuery, client: str) -> NearbyCafePage:
        with self._repository(client, "cafes.nearby_search_failed") as repository:
            cafes = repository.find_nearby(query)
        return NearbyCafePage(
            items=cafes[: query.limit],
            limit=query.limit,
            offset=query.offset,
            next_offset=self._next_offset(query.offset, query.limit, len(cafes)),
        )

    def search(self, query: CafeSearchQuery, client: str) -> CafeSearchPage:
        with self._repository(client, "cafes.search_failed") as repository:
            cafes = repository.search(query)
        return CafeSearchPage(
            items=cafes[: query.limit],
            limit=query.limit,
            offset=query.offset,
            next_offset=self._next_offset(query.offset, query.limit, len(cafes)),
        )

    def _get(self, cafe_id: UUID, client: str) -> CafeResponse:
        with self._repository(client, "cafes.details_failed") as repository:
            cafe = repository.get(cafe_id)
        if cafe is None:
            raise CafeNotFound
        return cafe

    async def details(
        self, cafe_id: UUID, include_google: bool, client: str
    ) -> CafeDetailResponse:
        cafe = await run_in_threadpool(self._get, cafe_id, client)
        if not include_google:
            return CafeDetailResponse(cafe=cafe, google_status="not_requested")
        if cafe.google_place_id is None:
            return CafeDetailResponse(cafe=cafe, google_status="not_linked")
        if self._google_places is None:
            return CafeDetailResponse(cafe=cafe, google_status="not_configured")

        try:
            google = await self._google_places.get_place(
                PlaceDetailsRequest(place_id=cafe.google_place_id)
            )
        except (PlacesError, ValidationError):
            logger.warning('{"event":"cafes.google_details_unavailable"}')
            return CafeDetailResponse(cafe=cafe, google_status="unavailable")
        return CafeDetailResponse(cafe=cafe, google_status="available", google=google)
