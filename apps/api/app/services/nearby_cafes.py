import logging
from math import ceil
from threading import Lock
from time import monotonic

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.db import Database
from app.repositories.cafes import CafeRepository
from app.schemas.cafe import MAX_NEARBY_OFFSET, NearbyCafePage, NearbyCafeQuery

logger = logging.getLogger("uvicorn.error")
REQUESTS_PER_WINDOW = 60
WINDOW_SECONDS = 60
MAX_TRACKED_CLIENTS = 4096


class NearbySearchUnavailable(Exception):
    """The catalogue could not complete a nearby search."""


class NearbySearchRateLimited(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__("Nearby search rate limit exceeded")


class NearbyCafeService:
    def __init__(self, database: Database) -> None:
        self._database = database
        self._rate_lock = Lock()
        self._window_end = monotonic() + WINDOW_SECONDS
        self._counts: dict[str, int] = {}

    def _allow_search(self, client: str) -> None:
        with self._rate_lock:
            now = monotonic()
            if now >= self._window_end:
                self._window_end = now + WINDOW_SECONDS
                self._counts.clear()
            count = self._counts.get(client, 0)
            if count >= REQUESTS_PER_WINDOW or (
                count == 0 and len(self._counts) >= MAX_TRACKED_CLIENTS
            ):
                raise NearbySearchRateLimited(ceil(self._window_end - now))
            self._counts[client] = count + 1

    def search(self, query: NearbyCafeQuery, client: str) -> NearbyCafePage:
        self._allow_search(client)
        try:
            with self._database.sessions()() as session:
                cafes = CafeRepository(session).find_nearby(query)
        except (SQLAlchemyError, ValidationError):
            logger.error('{"event":"cafes.nearby_search_failed"}')
            raise NearbySearchUnavailable from None

        next_offset = query.offset + query.limit
        return NearbyCafePage(
            items=cafes[: query.limit],
            limit=query.limit,
            offset=query.offset,
            next_offset=next_offset
            if len(cafes) > query.limit and next_offset <= MAX_NEARBY_OFFSET
            else None,
        )
