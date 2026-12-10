import logging
from asyncio import timeout
from hashlib import sha256

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.clients.redis_pool import REDIS_TIMEOUT_SECONDS
from app.schemas.places import PlaceIdCacheEntry, PlaceIdentifier

logger = logging.getLogger("uvicorn.error")
CACHE_PREFIX = "cafe-finder:places:v1:place-id:"


class PlaceIdCache:
    def __init__(self, redis: Redis, ttl_seconds: int) -> None:
        self._redis = redis
        self._ttl_seconds = ttl_seconds

    @staticmethod
    def key(requested_id: str) -> str:
        return CACHE_PREFIX + sha256(requested_id.encode()).hexdigest()

    async def get(self, requested_id: str) -> PlaceIdentifier | None:
        try:
            async with timeout(REDIS_TIMEOUT_SECONDS):
                cached = await self._redis.get(self.key(requested_id))
        except (RedisError, TimeoutError):
            logger.warning('{"event":"places.cache_read_failed"}')
            return None
        if cached is None:
            return None
        try:
            return PlaceIdCacheEntry.model_validate_json(cached)
        except ValidationError:
            logger.warning('{"event":"places.cache_entry_invalid"}')
            return None

    async def put(self, requested_id: str, place: PlaceIdentifier) -> None:
        # Serialize only the exempt identifier, even when given a richer subtype.
        payload = PlaceIdCacheEntry(id=place.id).model_dump_json()
        try:
            async with timeout(REDIS_TIMEOUT_SECONDS):
                await self._redis.set(
                    self.key(requested_id), payload, ex=self._ttl_seconds
                )
        except (RedisError, TimeoutError):
            logger.warning('{"event":"places.cache_write_failed"}')
