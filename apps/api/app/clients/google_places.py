import logging
from asyncio import sleep, timeout
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from enum import StrEnum
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from app.clients.place_id_cache import PlaceIdCache
from app.clients.redis_pool import redis_pool
from app.config import PlacesSettings
from app.schemas.places import GooglePlaceDetails, PlaceDetailsRequest, PlaceIdentifier

PLACES_URL = "https://places.googleapis.com/v1/places/"
PLACE_ID_MASK = "id"
PLACE_DETAILS_MASK = "id,displayName,formattedAddress,location,attributions"

_places_request: ContextVar[bool] = ContextVar("places_request", default=False)


class _SuppressPlacesWireLogs(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not _places_request.get()


# HTTPX logs URLs at INFO, and HTTP Core can trace request/response data at DEBUG.
# Suppress these records only while issuing a Places request in the current task.
for _name in (
    "httpx",
    "httpcore.connection",
    "httpcore.http11",
    "httpcore.http2",
    "httpcore.proxy",
    "httpcore.socks",
):
    logging.getLogger(_name).addFilter(_SuppressPlacesWireLogs())


class PlacesFailure(StrEnum):
    INVALID_REQUEST = "invalid_request"
    AUTHENTICATION = "authentication"
    NOT_FOUND = "not_found"
    QUOTA = "quota"
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    MALFORMED_RESPONSE = "malformed_response"


class PlacesError(Exception):
    """A sanitized error for server callers of Google Places."""

    def __init__(self, kind: PlacesFailure) -> None:
        self.kind = kind
        super().__init__(kind.value)


_FAILURES_BY_STATUS = {
    400: PlacesFailure.INVALID_REQUEST,
    401: PlacesFailure.AUTHENTICATION,
    403: PlacesFailure.AUTHENTICATION,
    404: PlacesFailure.NOT_FOUND,
    408: PlacesFailure.TIMEOUT,
    429: PlacesFailure.QUOTA,
    500: PlacesFailure.UNAVAILABLE,
    502: PlacesFailure.UNAVAILABLE,
    503: PlacesFailure.UNAVAILABLE,
    504: PlacesFailure.UNAVAILABLE,
}
_RETRYABLE = {PlacesFailure.TIMEOUT, PlacesFailure.UNAVAILABLE}


class GooglePlacesClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        settings: PlacesSettings,
        cache: PlaceIdCache | None = None,
    ) -> None:
        if settings.api_key is None:
            raise ValueError("A Places API key is required to create the client")
        self._http = http
        self._api_key = settings.api_key
        self._timeout = settings.timeout_seconds
        self._max_attempts = settings.max_attempts
        self._cache = cache

    async def resolve_place_id(self, request: PlaceDetailsRequest) -> PlaceIdentifier:
        if self._cache is not None:
            cached = await self._cache.get(request.place_id)
            if cached is not None:
                return cached

        place = await self._fetch(request, PLACE_ID_MASK, PlaceIdentifier)
        if self._cache is not None:
            await self._cache.put(request.place_id, place)
        return place

    async def get_place(
        self,
        request: PlaceDetailsRequest,
        *,
        before_attempt: Callable[[], Awaitable[None]] | None = None,
    ) -> GooglePlaceDetails:
        return await self._fetch(
            request, PLACE_DETAILS_MASK, GooglePlaceDetails, before_attempt
        )

    async def _fetch[Result: PlaceIdentifier](
        self,
        request: PlaceDetailsRequest,
        field_mask: str,
        schema: type[Result],
        before_attempt: Callable[[], Awaitable[None]] | None = None,
    ) -> Result:
        for attempt in range(1, self._max_attempts):
            try:
                return await self._attempt(request, field_mask, schema, before_attempt)
            except PlacesError as error:
                if error.kind not in _RETRYABLE:
                    raise
                await sleep(0.25 * 2 ** (attempt - 1))
        return await self._attempt(request, field_mask, schema, before_attempt)

    async def _attempt[Result: PlaceIdentifier](
        self,
        request: PlaceDetailsRequest,
        field_mask: str,
        schema: type[Result],
        before_attempt: Callable[[], Awaitable[None]] | None,
    ) -> Result:
        if before_attempt is not None:
            await before_attempt()
        context_token = _places_request.set(True)
        try:
            async with timeout(self._timeout):
                response = await self._http.get(
                    PLACES_URL + quote(request.place_id, safe=""),
                    headers={
                        "X-Goog-Api-Key": self._api_key.get_secret_value(),
                        "X-Goog-FieldMask": field_mask,
                    },
                    timeout=self._timeout,
                    follow_redirects=False,
                )
        except (httpx.TimeoutException, TimeoutError):
            raise PlacesError(PlacesFailure.TIMEOUT) from None
        except (httpx.NetworkError, httpx.RemoteProtocolError):
            raise PlacesError(PlacesFailure.UNAVAILABLE) from None
        except httpx.RequestError:
            raise PlacesError(PlacesFailure.INVALID_REQUEST) from None
        finally:
            _places_request.reset(context_token)

        if response.status_code != 200:
            raise PlacesError(
                _FAILURES_BY_STATUS.get(
                    response.status_code, PlacesFailure.INVALID_REQUEST
                )
            )
        try:
            return schema.model_validate_json(response.content)
        except ValidationError:
            raise PlacesError(PlacesFailure.MALFORMED_RESPONSE) from None


@asynccontextmanager
async def open_google_places(
    settings: PlacesSettings, *, transport: httpx.AsyncBaseTransport | None = None
) -> AsyncIterator[GooglePlacesClient | None]:
    if settings.api_key is None:
        yield None
        return

    async with AsyncExitStack() as stack:
        http = await stack.enter_async_context(
            httpx.AsyncClient(transport=transport, trust_env=False)
        )
        cache = None
        if settings.redis_url is not None:
            redis = await stack.enter_async_context(redis_pool(settings.redis_url))
            cache = PlaceIdCache(redis, settings.id_cache_ttl_seconds)
        yield GooglePlacesClient(http, settings, cache)
