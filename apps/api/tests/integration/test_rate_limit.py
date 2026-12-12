import json
import os
from asyncio import gather, sleep, timeout
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from secrets import token_hex
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy import Engine

from app.clients.google_places import GooglePlacesClient, open_google_places
from app.config import JwtSettings, PlacesSettings, RateLimitSettings
from app.db import DatabaseSettings, create_session_factory
from app.main import create_app
from app.models.user import User
from app.repositories.cafes import CafeRepository
from app.schemas.cafe import CafeCreate, CafeResponse, NearbyCafePage, NearbyCafeQuery
from app.services.cafes import CafeService
from app.services.tokens import JwtTokens

pytestmark = [pytest.mark.integration, pytest.mark.anyio, pytest.mark.rate_limit]
NEARBY = "/cafes/nearby?lat=30&lng=31&radius=100"
FIRST_CLIENT = "198.51.100.7"
SECOND_CLIENT = "198.51.100.8"


@pytest.fixture
def rate_settings() -> RateLimitSettings:
    port = os.getenv("CAFE_FINDER_TEST_REDIS_PORT")
    if port is None:
        pytest.skip("Dedicated Redis test server is not configured")
    if not port.isdecimal() or not 1 <= int(port) <= 65535 or int(port) == 6379:
        pytest.fail("Use the isolated Redis server's mapped port")
    return RateLimitSettings(
        _env_file=None,
        redis_url=SecretStr(f"redis://127.0.0.1:{port}/1"),
        key_secret=SecretStr(token_hex(32)),
        namespace=uuid4().hex,
    )


@pytest.fixture
def stub_nearby(monkeypatch: pytest.MonkeyPatch) -> None:
    def nearby(_: CafeService, query: NearbyCafeQuery) -> NearbyCafePage:
        return NearbyCafePage(
            items=[], limit=query.limit, offset=query.offset, next_offset=None
        )

    monkeypatch.setattr(CafeService, "nearby", nearby)


def application(settings: RateLimitSettings) -> FastAPI:
    return create_app(
        jwt_settings=JwtSettings(_env_file=None),
        places_settings=PlacesSettings(_env_file=None),
        rate_settings=settings,
    )


@asynccontextmanager
async def client_for(
    app: FastAPI, address: str = FIRST_CLIENT
) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app, client=(address, 12345)),
        base_url="http://testserver",
    ) as client:
        yield client


def assert_limited(response: Response, maximum_seconds: int) -> None:
    assert response.status_code == 429
    assert response.json() == {"detail": "Rate limit exceeded."}
    assert 1 <= int(response.headers["Retry-After"]) <= maximum_seconds
    assert response.headers["Cache-Control"] == "no-store"


async def test_atomic_shared_quotas_and_untrusted_forwarding(
    rate_settings: RateLimitSettings, stub_nearby: None
) -> None:
    settings = rate_settings.model_copy(update={"catalogue_limit": 3})
    first, second = application(settings), application(settings)
    async with (
        first.router.lifespan_context(first),
        second.router.lifespan_context(second),
        client_for(first) as first_client,
        client_for(second) as second_client,
        client_for(second, SECOND_CLIENT) as independent_client,
    ):
        responses = await gather(
            *(client.get(NEARBY) for client in (first_client, second_client) * 10)
        )
        histogram = Counter(response.status_code for response in responses)
        assert sum(response.status_code == 200 for response in responses) == 3, (
            histogram
        )
        assert set(histogram) == {200, 429}, histogram
        for response in responses:
            if response.status_code != 200:
                assert_limited(response, 60)
        spoofed = {
            "X-Forwarded-For": SECOND_CLIENT,
            "Forwarded": f"for={SECOND_CLIENT}",
        }
        assert_limited(await first_client.get(NEARBY, headers=spoofed), 60)
        assert_limited(await second_client.get(f"/cafes/{uuid4()}/reviews"), 60)
        assert (await independent_client.get(NEARBY)).status_code == 200


async def test_window_expires_and_rejected_requests_do_not_extend_it(
    rate_settings: RateLimitSettings, stub_nearby: None
) -> None:
    settings = rate_settings.model_copy(
        update={"catalogue_limit": 1, "window_seconds": 2}
    )
    app = application(settings)
    assert settings.redis_url is not None
    async with (
        app.router.lifespan_context(app),
        client_for(app) as client,
        Redis.from_url(settings.redis_url.get_secret_value()) as redis,
    ):
        assert (await client.get(NEARBY)).status_code == 200
        [key] = [
            key
            async for key in redis.scan_iter(
                match=f"*:{settings.namespace}:catalogue:*"
            )
        ]
        ttl = await redis.pttl(key)
        assert 0 < ttl <= 2000
        await sleep(0.2)
        blocked = await client.get(NEARBY)
        assert_limited(blocked, 2)
        remaining = await redis.pttl(key)
        assert 0 < remaining < ttl
        assert int(blocked.headers["Retry-After"]) >= (remaining + 999) // 1000
        assert await redis.get(key) == b"1"
        async with timeout(4):
            while await redis.exists(key):
                await sleep(0.05)
        assert (await client.get(NEARBY)).status_code == 200


async def test_authentication_quotas_do_not_store_request_inputs(
    rate_settings: RateLimitSettings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = rate_settings.model_copy(
        update={
            "registration_limit": 1,
            "login_limit": 1,
            "refresh_limit": 1,
        }
    )
    app = application(settings)
    assert settings.redis_url is not None
    caplog.set_level("INFO", logger="uvicorn.error")
    async with (
        app.router.lifespan_context(app),
        client_for(app) as client,
        Redis.from_url(settings.redis_url.get_secret_value()) as redis,
    ):
        user_input = {"email": "private@example.com", "password": "private-pw"}
        # A validation failure still uses the operation's client budget.
        assert (
            await client.post("/users/register", json=user_input)
        ).status_code == 422
        for path, body in (
            ("/auth/login", user_input),
            ("/auth/refresh", {"refresh_token": "private-refresh-token"}),
        ):
            # This application intentionally has no JWT signing key.
            assert (await client.post(path, json=body)).status_code == 503
            assert_limited(await client.post(path, json=body), 60)
        assert_limited(await client.post("/users/register", json=user_input), 60)
        keys = [key async for key in redis.scan_iter(match=f"*:{settings.namespace}:*")]
        assert len(keys) == 4
        assert sum(key.endswith(b":auth-global") for key in keys) == 1
        stored_keys = b" ".join(keys).decode()
        logs = " ".join(
            r.getMessage() for r in caplog.records if r.name == "uvicorn.error"
        )
        for sensitive in (*user_input.values(), "private-refresh-token", FIRST_CLIENT):
            assert sensitive not in stored_keys + logs


async def test_write_quota_is_shared_per_validated_user(
    rate_settings: RateLimitSettings,
    migrated_database: DatabaseSettings,
    engine: Engine,
) -> None:
    settings = rate_settings.model_copy(update={"write_limit": 1})
    signing_key = token_hex(32)
    tokens = JwtTokens(bytes.fromhex(signing_key), 900, 3600)
    with create_session_factory(engine).begin() as session:
        users = [
            User(email=f"writer{i}@example.com", password_hash="unused")
            for i in range(2)
        ]
        session.add_all(users)
        cafe = CafeRepository(session).add(
            CafeCreate(
                name="Cafe", address="Local address", latitude=30.0, longitude=31.0
            )
        )
        headers = [
            {"Authorization": f"Bearer {tokens.issue(user.id, 'access')}"}
            for user in users
        ]
        cafe_id = cafe.id
    app = create_app(
        migrated_database,
        JwtSettings(_env_file=None, secret=SecretStr(signing_key)),
        PlacesSettings(_env_file=None),
        settings,
    )
    async with (
        app.router.lifespan_context(app),
        client_for(app) as client,
        client_for(app, SECOND_CLIENT) as other_address,
    ):
        path = f"/favorites/{cafe_id}"
        assert (await client.put(path, headers=headers[0])).status_code == 204
        assert_limited(await other_address.delete(path, headers=headers[0]), 60)
        reviews = f"/cafes/{cafe_id}/reviews"
        assert_limited(
            await client.post(reviews, headers=headers[0], json={"rating": 4}), 60
        )
        assert (
            await client.post(reviews, headers=headers[1], json={"rating": 4})
        ).status_code == 201
        assert (
            len((await client.get("/favorites", headers=headers[0])).json()["items"])
            == 1
        )


async def test_google_budget_covers_retries_and_all_clients(
    rate_settings: RateLimitSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = rate_settings.model_copy(
        update={"google_limit": 1, "google_global_limit": 2}
    )
    calls: list[httpx.Request] = []

    def google(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"id": "linked-place"})

    @asynccontextmanager
    async def mocked_places(
        config: PlacesSettings,
    ) -> AsyncIterator[GooglePlacesClient | None]:
        async with open_google_places(
            config, transport=httpx.MockTransport(google)
        ) as client:
            yield client

    def cafe(_: CafeService, cafe_id: UUID) -> CafeResponse:
        return CafeResponse(
            id=cafe_id,
            name="Local cafe",
            address="Local address",
            latitude=30.0,
            longitude=31.0,
            google_place_id="linked-place",
        )

    monkeypatch.setattr("app.main.open_google_places", mocked_places)
    monkeypatch.setattr(CafeService, "_get", cafe)
    app = create_app(
        jwt_settings=JwtSettings(_env_file=None),
        places_settings=PlacesSettings(
            _env_file=None, api_key=SecretStr("synthetic-only")
        ),
        rate_settings=settings,
    )
    async with (
        app.router.lifespan_context(app),
        client_for(app) as first,
        client_for(app, SECOND_CLIENT) as second,
        client_for(app, "198.51.100.9") as third,
    ):
        path = f"/cafes/{uuid4()}"
        assert (await first.get(path)).status_code == 200
        assert calls == []
        enriched = f"{path}?include_google=true"
        assert_limited(await first.get(enriched), 60)
        assert len(calls) == 1
        assert (await second.get(enriched)).json()["google_status"] == "available"
        assert len(calls) == 2
        denied = await third.get(enriched)
        assert_limited(denied, 3600)
        assert int(denied.headers["Retry-After"]) > 60
        assert len(calls) == 2
        assert (await third.get(path)).status_code == 200


@pytest.mark.parametrize("deadline_ms", [250, 500])
async def test_redis_timeout_fails_closed_and_pool_recovers(
    deadline_ms: int,
    rate_settings: RateLimitSettings,
    stub_nearby: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = application(
        rate_settings.model_copy(update={"admission_deadline_ms": deadline_ms})
    )
    assert rate_settings.redis_url is not None
    async with (
        app.router.lifespan_context(app),
        client_for(app) as client,
        Redis.from_url(rate_settings.redis_url.get_secret_value()) as control,
    ):
        assert (await client.get(NEARBY)).status_code == 200
        assert await control.client_pause(800)
        unavailable = await client.get(NEARBY)
        assert unavailable.status_code == 503
        assert unavailable.json() == {"detail": "Request protection is unavailable."}
        [message] = [
            json.loads(record.getMessage())
            for record in caplog.records
            if "rate_limit.redis_failure" in record.getMessage()
        ]
        assert message["phase"] == "command"
        assert message["failure"] in {"deadline_timeout", "socket_timeout"}
        assert message["elapsed_ms"] >= 200
        assert (await client.get("/health")).status_code == 200
        await sleep(1)
        assert (await client.get(NEARBY)).status_code == 200


async def test_global_auth_budget_spans_clients_and_workers(
    rate_settings: RateLimitSettings,
) -> None:
    settings = rate_settings.model_copy(update={"auth_global_limit": 1})
    first, second = application(settings), application(settings)
    async with (
        first.router.lifespan_context(first),
        second.router.lifespan_context(second),
        client_for(first) as a,
        client_for(second, SECOND_CLIENT) as b,
    ):
        assert (await a.post("/users/register", json={})).status_code == 422
        assert_limited(await b.post("/auth/login", json={}), 60)
