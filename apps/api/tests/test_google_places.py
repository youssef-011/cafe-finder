import logging
from asyncio import sleep
from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from app.clients.google_places import PlacesError, PlacesFailure, open_google_places
from app.config import PlacesSettings
from app.schemas.places import PlaceDetailsRequest

API_KEY = "synthetic-places-test-key"
PLACE_ID = "private-test-request-id"
REQUEST = PlaceDetailsRequest(place_id=PLACE_ID)


@pytest.fixture
def settings() -> PlacesSettings:
    return PlacesSettings(_env_file=None, api_key=SecretStr(API_KEY))


@pytest.mark.anyio
async def test_live_details_use_field_mask_and_keep_attribution(
    settings: PlacesSettings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    calls: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "id": "current-id",
                "displayName": {"text": "Test cafe", "languageCode": "en"},
                "formattedAddress": "Test address",
                "location": {"latitude": 30.0444, "longitude": 31.2357},
                "attributions": [
                    {
                        "provider": "Test data provider",
                        "providerUri": "https://example.com/notice",
                    }
                ],
            },
        )

    async with open_google_places(
        settings, transport=httpx.MockTransport(respond)
    ) as client:
        assert client is not None
        place = await client.get_place(REQUEST)

    [request] = calls
    assert request.method == "GET"
    assert request.url == f"https://places.googleapis.com/v1/places/{PLACE_ID}"
    assert request.headers["x-goog-api-key"] == API_KEY
    assert (
        request.headers["x-goog-fieldmask"]
        == "id,displayName,formattedAddress,location,attributions"
    )
    assert place.id == "current-id"
    assert place.display_name is not None and place.display_name.text == "Test cafe"
    assert place.formatted_address == "Test address"
    assert place.location is not None and place.location.longitude == 31.2357
    assert place.attributions[0].provider == "Test data provider"
    assert place.attributions[0].provider_uri == "https://example.com/notice"
    assert PLACE_ID not in caplog.text and API_KEY not in caplog.text


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (400, PlacesFailure.INVALID_REQUEST),
        (401, PlacesFailure.AUTHENTICATION),
        (403, PlacesFailure.AUTHENTICATION),
        (404, PlacesFailure.NOT_FOUND),
        (429, PlacesFailure.QUOTA),
        (302, PlacesFailure.INVALID_REQUEST),
    ],
)
async def test_permanent_errors_are_not_retried_or_leaked(
    settings: PlacesSettings,
    status: int,
    expected: PlacesFailure,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    calls = 0

    def respond(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            status,
            json={"private_data": API_KEY},
            headers={"location": "https://example.com"},
        )

    async with open_google_places(
        settings, transport=httpx.MockTransport(respond)
    ) as client:
        assert client is not None
        with pytest.raises(PlacesError) as error:
            await client.get_place(REQUEST)
    assert error.value.kind == expected
    assert calls == 1
    assert error.value.args == (expected.value,)
    assert PLACE_ID not in caplog.text and API_KEY not in caplog.text


@pytest.mark.anyio
@pytest.mark.parametrize(
    "content",
    [
        b"{broken",
        b"{}",
        b'{"id":3}',
        b'{"id":"valid","location":{"latitude":91,"longitude":0}}',
    ],
)
async def test_invalid_response_is_not_retried(
    settings: PlacesSettings, content: bytes
) -> None:
    calls = 0

    def respond(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, content=content)

    async with open_google_places(
        settings, transport=httpx.MockTransport(respond)
    ) as client:
        assert client is not None
        with pytest.raises(PlacesError) as error:
            await client.get_place(REQUEST)
    assert error.value.kind == PlacesFailure.MALFORMED_RESPONSE
    assert calls == 1


@pytest.mark.anyio
async def test_transient_failures_retry_with_exponential_backoff(
    settings: PlacesSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    backoff = AsyncMock()
    monkeypatch.setattr("app.clients.google_places.sleep", backoff)
    statuses = iter((503, 502, 200))

    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(next(statuses), json={"id": "current-id"})

    async with open_google_places(
        settings, transport=httpx.MockTransport(respond)
    ) as client:
        assert client is not None
        assert (await client.resolve_place_id(REQUEST)).id == "current-id"
    assert [item.args[0] for item in backoff.await_args_list] == [0.25, 0.5]


@pytest.mark.anyio
@pytest.mark.parametrize("failure", [PlacesFailure.TIMEOUT, PlacesFailure.UNAVAILABLE])
async def test_retries_stop_at_attempt_limit(
    settings: PlacesSettings, failure: PlacesFailure, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    backoff = AsyncMock()
    monkeypatch.setattr("app.clients.google_places.sleep", backoff)

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if failure == PlacesFailure.TIMEOUT:
            raise httpx.ReadTimeout(API_KEY, request=request)
        return httpx.Response(503)

    async with open_google_places(
        settings, transport=httpx.MockTransport(respond)
    ) as client:
        assert client is not None
        with pytest.raises(PlacesError) as error:
            await client.get_place(REQUEST)
    assert calls == 3 and backoff.await_count == 2
    assert error.value.kind == failure
    assert error.value.args == (failure.value,)
    assert error.value.__suppress_context__ is True or error.value.__context__ is None


@pytest.mark.anyio
async def test_request_deadline_includes_transport_wait(
    settings: PlacesSettings,
) -> None:
    settings = settings.model_copy(update={"timeout_seconds": 0.1, "max_attempts": 1})

    async def respond(_: httpx.Request) -> httpx.Response:
        await sleep(2)
        return httpx.Response(200, json={"id": "too-late"})

    async with open_google_places(
        settings, transport=httpx.MockTransport(respond)
    ) as client:
        assert client is not None
        with pytest.raises(PlacesError) as error:
            await client.get_place(REQUEST)
    assert error.value.kind == PlacesFailure.TIMEOUT


@pytest.mark.anyio
async def test_redis_unavailability_falls_back_to_live_id(
    settings: PlacesSettings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = settings.model_copy(
        update={"redis_url": SecretStr("redis://127.0.0.1:6399/0")}
    )
    get = AsyncMock(side_effect=RedisConnectionError(API_KEY))
    put = AsyncMock(side_effect=RedisConnectionError(API_KEY))
    monkeypatch.setattr(Redis, "get", get)
    monkeypatch.setattr(Redis, "set", put)

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-fieldmask"] == "id"
        return httpx.Response(
            200, json={"id": "current-id", "displayName": {"text": "restricted"}}
        )

    async with open_google_places(
        settings, transport=httpx.MockTransport(respond)
    ) as client:
        assert client is not None
        assert (await client.resolve_place_id(REQUEST)).model_dump() == {
            "id": "current-id"
        }
    get.assert_awaited_once()
    put.assert_awaited_once()
    assert put.await_args is not None
    assert put.await_args.args[1] == '{"id":"current-id"}'
    assert put.await_args.kwargs["ex"] == 86_400
    assert (
        "places.cache_read_failed" in caplog.text
        and "places.cache_write_failed" in caplog.text
    )
    assert API_KEY not in caplog.text and PLACE_ID not in caplog.text


@pytest.mark.anyio
async def test_client_lifecycle_closes_transport_and_needs_no_default_key(
    settings: PlacesSettings,
) -> None:
    class TrackingTransport(httpx.MockTransport):
        closed = False

        async def aclose(self) -> None:
            self.closed = True
            await super().aclose()

    def unexpected_request(_: httpx.Request) -> httpx.Response:
        pytest.fail("Starting a Places client must not make a request")

    transport = TrackingTransport(unexpected_request)
    async with open_google_places(
        PlacesSettings(_env_file=None), transport=transport
    ) as client:
        assert client is None
    async with open_google_places(settings, transport=transport) as client:
        assert client is not None and not transport.closed
    assert transport.closed


@pytest.mark.parametrize(
    ("field", "invalid"),
    [
        ("API_KEY", "bad key"),
        ("REDIS_URL", "https://private.example"),
        ("REDIS_URL", "rediss://private.example/2?ssl_cert_reqs=none"),
        ("MAX_ATTEMPTS", "4"),
        ("ID_CACHE_TTL_SECONDS", "2592001"),
        ("TIMEOUT_SECONDS", "0"),
    ],
)
def test_config_validation_hides_inputs(
    monkeypatch: pytest.MonkeyPatch, field: str, invalid: str
) -> None:
    monkeypatch.setenv(f"CAFE_FINDER_PLACES_{field}", invalid)
    with pytest.raises(ValidationError) as error:
        PlacesSettings(_env_file=None)
    assert "input_value" not in str(error.value)
