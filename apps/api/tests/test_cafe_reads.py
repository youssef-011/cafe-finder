from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.config import JwtSettings, PlacesSettings
from app.db import Database
from app.main import create_app


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app(
        jwt_settings=JwtSettings(_env_file=None),
        places_settings=PlacesSettings(_env_file=None),
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


@pytest.mark.anyio
@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": " "},
        {"q": "a"},
        {"q": "a" * 101},
        {"q": "ab\0cd"},
        {"tag": "z" * 65},
        {"q": "mo", "limit": "101"},
        {"q": "mo", "offset": "10001"},
        {"tag": "wifi", "price_level": "5"},
        {"tag": "wifi", "min_rating": "nan"},
        {"q": "mo", "sort": "rating;DROP"},
        {"tag": "wifi", "include_google": "true"},
    ],
)
async def test_invalid_search_never_uses_database(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, params: dict[str, str]
) -> None:
    def unexpected_database(_: Database) -> sessionmaker[Session]:
        pytest.fail("Invalid search reached the database")

    monkeypatch.setattr(Database, "sessions", unexpected_database)
    response = await client.get("/cafes/search", params=params)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid cafe request parameters."}


@pytest.mark.anyio
async def test_details_reject_invalid_uuid_and_opt_in(client: AsyncClient) -> None:
    for response in (
        await client.get("/cafes/not-a-uuid"),
        await client.get(f"/cafes/{uuid4()}", params={"include_google": "maybe"}),
    ):
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid cafe request parameters."}


@pytest.mark.anyio
async def test_search_and_details_database_errors_are_sanitized(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def unavailable(_: Database) -> sessionmaker[Session]:
        raise OperationalError(
            "private SQL", {}, RuntimeError("private database details")
        )

    monkeypatch.setattr(Database, "sessions", unavailable)
    search = await client.get("/cafes/search", params={"q": "ab"})
    details = await client.get(f"/cafes/{uuid4()}")
    assert search.status_code == details.status_code == 503
    assert search.json() == {"detail": "Cafe search is unavailable."}
    assert details.json() == {"detail": "Cafe lookup is unavailable."}
    assert (
        "cafes.search_failed" in caplog.text and "cafes.details_failed" in caplog.text
    )
    assert "private" not in caplog.text
