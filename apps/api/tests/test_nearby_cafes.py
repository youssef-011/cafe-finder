from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.config import JwtSettings, PlacesSettings
from app.db import Database
from app.main import create_app

URL = "/cafes/nearby"
DEFAULT_QUERY = {"lat": "30", "lng": "31", "radius": "1500"}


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
    ("field", "value"),
    [
        ("lat", None),
        ("lng", None),
        ("radius", None),
        ("lat", "-90.01"),
        ("lat", "90.01"),
        ("lat", "NaN"),
        ("lng", "-180.01"),
        ("lng", "180.01"),
        ("lng", "Infinity"),
        ("radius", "0"),
        ("radius", "50001"),
        ("radius", "NaN"),
        ("limit", "0"),
        ("limit", "101"),
        ("limit", "1.5"),
        ("offset", "-1"),
        ("offset", "10001"),
        ("extra", "true"),
    ],
)
async def test_invalid_query_gets_422_before_opening_database(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, field: str, value: str | None
) -> None:
    def unexpected_database(_: Database) -> sessionmaker[Session]:
        pytest.fail("Invalid search reached the database")

    monkeypatch.setattr(Database, "sessions", unexpected_database)
    params = DEFAULT_QUERY.copy()
    if value is None:
        del params[field]
    else:
        params[field] = value
    response = await client.get(URL, params=params)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid nearby search parameters."}


@pytest.mark.anyio
async def test_database_failure_is_sanitized(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def unavailable(_: Database) -> sessionmaker[Session]:
        raise OperationalError(
            "private SQL", {}, RuntimeError("private database details")
        )

    monkeypatch.setattr(Database, "sessions", unavailable)
    response = await client.get(URL, params=DEFAULT_QUERY)
    assert response.status_code == 503
    assert response.json() == {"detail": "Nearby search is unavailable."}
    assert "cafes.nearby_search_failed" in caplog.text
    assert "private" not in caplog.text
    assert (await client.get("/health")).status_code == 200
