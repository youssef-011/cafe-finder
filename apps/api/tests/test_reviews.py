import json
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
from app.repositories.reviews import ReviewRepository
from app.routers.auth import get_current_user
from app.schemas.review import ReviewPageQuery
from app.schemas.user import UserResponse

pytestmark = pytest.mark.anyio


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app(
        jwt_settings=JwtSettings(_env_file=None),
        places_settings=PlacesSettings(_env_file=None),
    )
    user = UserResponse(
        id=uuid4(), email="review-test@example.com", created_at=datetime.now(UTC)
    )
    app.dependency_overrides[get_current_user] = lambda: user
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


async def test_review_validation_never_opens_a_session(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_database(_: Database) -> sessionmaker[Session]:
        pytest.fail("Invalid review request reached the database")

    monkeypatch.setattr(Database, "sessions", unexpected_database)
    path = f"/cafes/{uuid4()}/reviews"
    for body in (
        {"rating": 0},
        {"rating": 6},
        {"rating": True},
        {"rating": 1.5},
        {"rating": "5"},
        {"rating": 5, "comment": "  "},
        {"rating": 5, "comment": "á" * 2001},
        {"rating": 5, "comment": "a\0b"},
        {"rating": 5, "comment": "a\ud800b"},
        {"rating": 5, "user_id": str(uuid4())},
    ):
        for method, url in (("POST", path), ("PUT", f"{path}/{uuid4()}")):
            response = await client.request(
                method,
                url,
                content=json.dumps(body),
                headers={"Content-Type": "application/json"},
            )
            assert response.status_code == 422
            assert response.json() == {"detail": "Invalid review request."}

    for query in ({"limit": 101}, {"offset": 10001}, {"offset": -1}, {"limit": 0}):
        assert (await client.get(path, params=query)).status_code == 422
    for url in ("/cafes/invalid/reviews", f"{path}/invalid"):
        assert (await client.get(url)).status_code == 422


async def test_review_database_errors_are_sanitized_and_public_reads_are_limited(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken_read(_: ReviewRepository, _cafe: UUID, _query: ReviewPageQuery) -> None:
        raise OperationalError("private SQL", {}, RuntimeError("private data"))

    monkeypatch.setattr(ReviewRepository, "list_for_cafe", broken_read)
    monkeypatch.setattr(Database, "sessions", lambda _: sessionmaker())
    monkeypatch.setattr("app.services.cafes.REQUESTS_PER_WINDOW", 1)
    path = f"/cafes/{uuid4()}/reviews"
    response = await client.get(path)
    assert response.status_code == 503
    assert response.json() == {"detail": "Reviews are unavailable."}
    assert "reviews.database_error" in caplog.text
    assert "private" not in caplog.text + response.text

    limited = await client.get(f"{path}/{uuid4()}")
    assert limited.status_code == 429
    assert 1 <= int(limited.headers["retry-after"]) <= 60
