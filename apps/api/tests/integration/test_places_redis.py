import json
import os
from asyncio import sleep, timeout
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from redis.asyncio import Redis

from app.clients.google_places import open_google_places
from app.clients.place_id_cache import CACHE_PREFIX, PlaceIdCache
from app.config import PlacesSettings
from app.schemas.places import PlaceDetailsRequest

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def redis_url() -> str:
    port = os.getenv("CAFE_FINDER_TEST_REDIS_PORT")
    if port is None:
        pytest.skip("Dedicated Redis test server is not configured")
    if not port.isdecimal() or not 1 <= int(port) <= 65_535 or int(port) == 6379:
        pytest.fail("Set the dedicated Redis server's mapped port")
    return f"redis://127.0.0.1:{int(port)}/0"


async def test_redis_caches_only_ids_and_expires_them(redis_url: str) -> None:
    request = PlaceDetailsRequest(place_id=f"test-id-{uuid4().hex}")
    live_only = PlaceDetailsRequest(place_id=f"test-live-{uuid4().hex}")
    key = PlaceIdCache.key(request.place_id)
    assert key.startswith(CACHE_PREFIX) and request.place_id not in key
    calls: list[str] = []

    def respond(req: httpx.Request) -> httpx.Response:
        calls.append(req.headers["x-goog-fieldmask"])
        return httpx.Response(
            200,
            json={
                "id": "current-id",
                "displayName": {"text": "Uncached name", "languageCode": "en"},
                "location": {"latitude": 30, "longitude": 31},
                "attributions": [{"provider": "Test provider"}],
            },
        )

    config = PlacesSettings(
        _env_file=None,
        api_key=SecretStr("synthetic-places-test-key"),
        redis_url=SecretStr(redis_url),
        id_cache_ttl_seconds=2,
    )
    async with Redis.from_url(redis_url) as redis:
        try:
            async with open_google_places(
                config, transport=httpx.MockTransport(respond)
            ) as client:
                assert client is not None
                assert (await client.resolve_place_id(request)).id == "current-id"
                assert (await client.resolve_place_id(request)).id == "current-id"
                assert calls == ["id"]
                assert 0 < await redis.pttl(key) <= 2000
                payload = await redis.get(key)
                assert payload is not None and json.loads(payload) == {
                    "id": "current-id"
                }

                for _ in range(2):
                    live = await client.get_place(live_only)
                    assert (
                        live.display_name is not None
                        and live.display_name.text == "Uncached name"
                    )
                assert len(calls) == 3 and all(
                    "displayName" in mask for mask in calls[1:]
                )
                assert not await redis.exists(PlaceIdCache.key(live_only.place_id))

                async with timeout(5):
                    while await redis.exists(key):
                        await sleep(0.05)
                assert (await client.resolve_place_id(request)).id == "current-id"
                assert len(calls) == 4 and calls[-1] == "id"
        finally:
            await redis.delete(key, PlaceIdCache.key(live_only.place_id))
