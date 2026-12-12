from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from time import perf_counter
from typing import Literal, cast

from pydantic import SecretStr
from redis.asyncio import Redis
from redis.asyncio.connection import (
    AbstractConnection,
    ConnectionPool,
    ConnectionPoolInterface,
)
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

REDIS_TIMEOUT_SECONDS = 0.25

type RedisPhase = Literal["acquisition", "establishment", "command"]


@dataclass
class RedisTiming:
    phase: RedisPhase = "command"
    failure_phase: RedisPhase | None = None
    acquisition_ms: float = 0.0
    establishment_ms: float = 0.0

    @contextmanager
    def measure(self, phase: RedisPhase) -> Iterator[None]:
        previous = self.phase
        self.phase = phase
        started = perf_counter()
        try:
            yield
        except BaseException:
            # Preserve the innermost phase when an outer deadline cancels checkout.
            if self.failure_phase is None:
                self.failure_phase = phase
            raise
        finally:
            elapsed = (perf_counter() - started) * 1000
            if phase == "acquisition":
                self.acquisition_ms += elapsed
            else:
                self.establishment_ms += elapsed
            self.phase = previous


redis_timing: ContextVar[RedisTiming | None] = ContextVar("redis_timing", default=None)


class RateLimitPool(ConnectionPool):
    async def get_connection(
        self, *_keys: object, **_options: object
    ) -> AbstractConnection:
        parent = cast(ConnectionPoolInterface, super())
        timing = redis_timing.get()
        if timing is None:
            return await parent.get_connection()
        with timing.measure("acquisition"):
            return await parent.get_connection()

    async def ensure_connection(self, connection: AbstractConnection) -> None:
        timing = redis_timing.get()
        if timing is None:
            await super().ensure_connection(connection)
        else:
            with timing.measure("establishment"):
                await super().ensure_connection(connection)


def redis_pool(
    url: SecretStr,
    *,
    rate_limit: bool = False,
    timeout_seconds: float = REDIS_TIMEOUT_SECONDS,
) -> Redis:
    pool_type = RateLimitPool if rate_limit else ConnectionPool
    pool = pool_type.from_url(
        url.get_secret_value(),
        socket_connect_timeout=timeout_seconds,
        socket_timeout=timeout_seconds,
        max_connections=32 if rate_limit else 4,
        protocol=2,
        retry=Retry(NoBackoff(), 0),
    )
    return Redis.from_pool(pool)
