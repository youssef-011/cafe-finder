import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from socket import AF_INET, SOCK_STREAM, socket

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError
from redis.asyncio import Redis

from app.config import JwtSettings, PlacesSettings, RateLimitSettings
from app.main import create_app
from app.services.rate_limit import RateLimiter, RateLimitExceeded

pytestmark = [pytest.mark.anyio, pytest.mark.rate_limit]


@asynccontextmanager
async def client_for(settings: RateLimitSettings) -> AsyncIterator[AsyncClient]:
    app = create_app(
        jwt_settings=JwtSettings(_env_file=None),
        places_settings=PlacesSettings(_env_file=None),
        rate_settings=settings,
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


def test_rate_settings_validate_and_hide_sensitive_values() -> None:
    with pytest.raises(ValidationError) as error:
        RateLimitSettings(
            _env_file=None,
            redis_url=SecretStr("https://redis-password@example.com"),
            key_secret=SecretStr("invalid-secret"),
            window_seconds=0,
        )
    assert "redis_url" in str(error.value) and "key_secret" in str(error.value)
    assert "redis-password" not in str(error.value)
    assert "invalid-secret" not in str(error.value)


async def test_retry_after_rounding_and_key_redaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = RateLimitSettings(_env_file=None, key_secret=SecretStr("aa" * 32))
    writes: list[tuple[object, ...]] = []

    async def denied(*args: object) -> int:
        writes.append(args[1:])
        return 1001

    async with Redis() as redis:
        monkeypatch.setattr(redis, "eval", denied)
        limiter = RateLimiter(settings, redis)
        with pytest.raises(RateLimitExceeded) as outcome:
            await limiter.check("google", "198.51.100.17")
    assert outcome.value.retry_after == 2
    ((key_count, client, global_key, *budgets),) = writes
    assert key_count == 2
    assert isinstance(client, str) and "198.51.100.17" not in client
    assert len(client.rsplit(":", 1)[-1]) == 64
    assert global_key == "cafe-finder:rate:v1:default:google-global"
    assert budgets == [10, 60_000, 300, 3_600_000]


async def test_missing_configuration_fails_closed_and_logs_only_templates(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    async with client_for(RateLimitSettings(_env_file=None)) as client:
        response = await client.get("/cafes/private-path?input=private-query")
        assert response.status_code == 503
        assert response.json() == {"detail": "Request protection is unavailable."}
        missing = await client.get("/unknown-private-path")
        assert missing.status_code == 404 and missing.json() == {"detail": "Not Found"}
        bad_method = await client.post("/health")
        assert bad_method.status_code == 405 and bad_method.headers["allow"] == "GET"
        assert bad_method.json() == {"detail": "Method Not Allowed"}
        assert (await client.get("/health")).json() == {"status": "ok"}
    server_messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == "uvicorn.error"
    ]
    logs = [json.loads(message) for message in server_messages]
    requests = [entry for entry in logs if entry["event"] == "api.request"]
    assert [entry["status"] for entry in requests] == [503, 404, 405, 200]
    assert requests[0]["route"] == "/cafes/{id}"
    assert requests[1]["route"] is None
    assert all("private-" not in message for message in server_messages)


async def test_redis_connection_refusal_blocks_all_authentication_operations() -> None:
    with socket(AF_INET, SOCK_STREAM) as unavailable:
        unavailable.bind(("127.0.0.1", 0))
        port = unavailable.getsockname()[1]
        settings = RateLimitSettings(
            _env_file=None,
            key_secret=SecretStr("bb" * 32),
            redis_url=SecretStr(f"redis://127.0.0.1:{port}/0"),
        )
        async with client_for(settings) as client:
            for path, body in (
                (
                    "/users/register",
                    {"email": "person@example.com", "password": "test-password-only"},
                ),
                (
                    "/auth/login",
                    {"email": "person@example.com", "password": "test-password-only"},
                ),
                ("/auth/refresh", {"refresh_token": "unused-token"}),
            ):
                response = await client.post(path, json=body)
                assert response.status_code == 503
                assert response.json() == {
                    "detail": "Request protection is unavailable."
                }
            assert (await client.get("/me")).status_code == 503
            assert (await client.get("/health")).status_code == 200
