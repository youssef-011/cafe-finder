from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.config import JwtSettings, PlacesSettings
from app.db import Database
from app.main import create_app
from app.repositories.favorites import FavoriteRepository
from app.routers.auth import get_current_user
from app.schemas.favorite import FavoritePageQuery
from app.schemas.user import UserResponse

pytestmark = pytest.mark.anyio


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app(
        jwt_settings=JwtSettings(_env_file=None),
        places_settings=PlacesSettings(_env_file=None),
    )
    user = UserResponse(
        id=uuid4(), email="favorite-test@example.com", created_at=datetime.now(UTC)
    )
    app.dependency_overrides[get_current_user] = lambda: user
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


async def test_invalid_parameters_do_not_open_sessions(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_database(_: Database) -> sessionmaker[Session]:
        pytest.fail("Invalid request reached the database")

    monkeypatch.setattr(Database, "sessions", unexpected_database)
    for params in (
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"offset": 10001},
        {"user_id": str(uuid4())},
    ):
        response = await client.get("/favorites", params=params)
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid favorites request parameters."}
    for method in ("PUT", "DELETE"):
        response = await client.request(method, "/favorites/not-a-uuid")
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid favorites request parameters."}


async def test_database_failures_are_sanitized(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken_list(
        _: FavoriteRepository, _user: UUID, _query: FavoritePageQuery
    ) -> None:
        raise OperationalError("private SQL", {}, RuntimeError("private data"))

    monkeypatch.setattr(FavoriteRepository, "list_for_user", broken_list)
    monkeypatch.setattr(Database, "sessions", lambda _: sessionmaker())
    response = await client.get("/favorites")
    assert response.status_code == 503
    assert response.json() == {"detail": "Favorites are unavailable."}
    assert "favorites.database_error" in caplog.text
    assert "private" not in caplog.text + response.text
