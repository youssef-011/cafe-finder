import os
from secrets import token_hex
from uuid import uuid4

import pytest

from app.services.rate_limit import Policy, RateLimiter


@pytest.fixture(autouse=True)
def isolate_service_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in os.environ.copy():
        if name.upper().startswith(
            (
                "POSTGRES_",
                "CAFE_FINDER_JWT_",
                "CAFE_FINDER_PLACES_",
                "CAFE_FINDER_RATE_",
            )
        ):
            monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def rate_limit_for_regressions(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    isolate_service_environment: None,
) -> None:
    if request.node.get_closest_marker("rate_limit") is not None:
        return
    port = os.getenv("CAFE_FINDER_TEST_REDIS_PORT")
    if request.node.get_closest_marker("integration") is not None and port is not None:
        if not port.isdecimal() or not 1 <= int(port) <= 65535 or int(port) == 6379:
            pytest.fail("Use the isolated Redis server's mapped port")
        monkeypatch.setenv("CAFE_FINDER_RATE_REDIS_URL", f"redis://127.0.0.1:{port}/1")
        monkeypatch.setenv("CAFE_FINDER_RATE_KEY_SECRET", token_hex(32))
        monkeypatch.setenv("CAFE_FINDER_RATE_NAMESPACE", uuid4().hex)
        return

    async def admit(_: RateLimiter, _policy: Policy, _identity: str) -> None:
        pass

    monkeypatch.setattr(RateLimiter, "check", admit)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
