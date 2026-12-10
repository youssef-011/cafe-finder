import hmac
from asyncio import timeout
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.clients.redis_pool import REDIS_TIMEOUT_SECONDS, redis_pool
from app.config import RateLimitSettings

type Policy = Literal[
    "registration", "login", "refresh", "session", "catalogue", "write", "google"
]

# Each key starts its window on its first admission. Check all applicable limits
# before writing so a rejection by one bucket does not debit the other.
_ADMIT = """
local counts = {}
local wait = 0
for i, key in ipairs(KEYS) do
    local current = redis.call('GET', key)
    counts[i] = current
    if current then
        local ttl = redis.call('PTTL', key)
        if ttl < 0 then
            return redis.error_reply('rate limit counter missing expiry')
        end
        if tonumber(current) >= tonumber(ARGV[2 * i - 1]) then
            wait = math.max(wait, ttl, 1)
        end
    end
end
if wait > 0 then
    return wait
end
for i, key in ipairs(KEYS) do
    if counts[i] then
        redis.call('INCR', key)
    else
        redis.call('SET', key, 1, 'PX', ARGV[2 * i])
    end
end
return 0
"""


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__("Rate limit exceeded")


class RateLimitUnavailable(Exception):
    """The application cannot safely admit a protected operation."""


class RateLimiter:
    def __init__(self, settings: RateLimitSettings, redis: Redis | None) -> None:
        self._settings = settings
        self._redis = redis
        self._secret = (
            bytes.fromhex(settings.key_secret.get_secret_value())
            if settings.key_secret is not None
            else None
        )
        self._prefix = f"cafe-finder:rate:v1:{settings.namespace}:"
        self._limits: dict[Policy, int] = {
            "registration": settings.registration_limit,
            "login": settings.login_limit,
            "refresh": settings.refresh_limit,
            "session": settings.session_limit,
            "catalogue": settings.catalogue_limit,
            "write": settings.write_limit,
            "google": settings.google_limit,
        }

    async def check(self, policy: Policy, identity: str) -> None:
        if self._redis is None or self._secret is None:
            raise RateLimitUnavailable

        digest = hmac.digest(
            self._secret, f"{policy}:{identity}".encode(), "sha256"
        ).hex()
        keys = [f"{self._prefix}{policy}:{digest}"]
        args = [self._limits[policy], self._settings.window_seconds * 1000]
        if policy == "google":
            keys.append(f"{self._prefix}google-global")
            args.extend(
                [
                    self._settings.google_global_limit,
                    self._settings.google_global_window_seconds * 1000,
                ]
            )

        try:
            async with timeout(REDIS_TIMEOUT_SECONDS):
                wait = await self._redis.eval(_ADMIT, len(keys), *keys, *args)
        except (RedisError, TimeoutError):
            raise RateLimitUnavailable from None
        if type(wait) is not int or wait < 0:
            raise RateLimitUnavailable
        if wait:
            raise RateLimitExceeded((wait + 999) // 1000)


@asynccontextmanager
async def open_rate_limiter(settings: RateLimitSettings) -> AsyncIterator[RateLimiter]:
    if settings.redis_url is None or settings.key_secret is None:
        yield RateLimiter(settings, None)
        return
    async with redis_pool(settings.redis_url) as redis:
        yield RateLimiter(settings, redis)
