import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from socket import AF_INET, SOCK_STREAM, socket

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError
from redis.asyncio import Redis
from redis.exceptions import MaxConnectionsError, ResponseError

from app.clients.redis_pool import RateLimitPool, redis_pool
from app.config import JwtSettings, PlacesSettings, RateLimitSettings
from app.main import create_app
from app.services.rate_limit import RateLimiter, RateLimitExceeded, RateLimitUnavailable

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
    for invalid in (249, 501):
        with pytest.raises(ValidationError):
            RateLimitSettings(_env_file=None, admission_deadline_ms=invalid)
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


def redis_failures(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    return [
        json.loads(record.getMessage())
        for record in caplog.records
        if "rate_limit.redis_failure" in record.getMessage()
    ]


async def test_redis_connection_refusal_blocks_all_authentication_operations(
    caplog: pytest.LogCaptureFixture,
) -> None:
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
    failures = redis_failures(caplog)
    assert len(failures) == 4
    assert {item["phase"] for item in failures} == {"establishment"}
    assert all(
        item["failure"] in {"connection_error", "deadline_timeout", "socket_timeout"}
        for item in failures
    )


@pytest.mark.parametrize(
    ("phase", "code", "error"),
    [
        ("acquisition", "pool_exhausted", MaxConnectionsError),
        ("command", "redis_reply_error", ResponseError),
    ],
)
async def test_redis_failure_diagnostics_are_sanitized(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    phase: str,
    code: str,
    error: type[Exception],
) -> None:
    def unavailable() -> None:
        raise error("private-error")

    async def denied(*_args: object) -> int:
        raise error("private-error")

    settings = RateLimitSettings(_env_file=None, key_secret=SecretStr("aa" * 32))
    async with redis_pool(SecretStr("redis://127.0.0.1:1"), rate_limit=True) as redis:
        pool = redis.connection_pool
        assert isinstance(pool, RateLimitPool)
        if phase == "acquisition":
            monkeypatch.setattr(pool, "get_available_connection", unavailable)
        else:
            monkeypatch.setattr(redis, "eval", denied)
        with pytest.raises(RateLimitUnavailable):
            await RateLimiter(settings, redis).check("catalogue", "private-identity")
    [failure] = redis_failures(caplog)
    assert (failure["phase"], failure["failure"]) == (phase, code)
    assert set(failure) == {
        "event",
        "policy",
        "phase",
        "failure",
        "elapsed_ms",
        "checkout_ms",
        "establishment_ms",
    }
    assert "private-" not in caplog.text
