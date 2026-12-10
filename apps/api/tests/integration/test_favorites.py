from asyncio import gather
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from secrets import token_hex
from threading import Barrier
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from pydantic import SecretStr
from sqlalchemy import Engine, delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.clients.google_places import GooglePlacesClient, open_google_places
from app.config import JwtSettings, PlacesSettings
from app.db import DatabaseSettings, create_session_factory
from app.main import create_app
from app.models.cafe import Cafe
from app.models.favorite import FAVORITE_CAFE_FK, FAVORITE_USER_FK, Favorite
from app.models.user import User
from app.repositories.cafes import CafeRepository
from app.repositories.favorites import FavoriteRepository
from app.schemas.cafe import CafeCreate
from app.services.tokens import TOKEN_ALGORITHM, TOKEN_TYPES, JwtTokens

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def signing_key() -> str:
    return token_hex(32)


@pytest.fixture
async def client(
    migrated_database: DatabaseSettings,
    signing_key: str,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[AsyncClient]:
    def unexpected_google(_: httpx.Request) -> httpx.Response:
        pytest.fail("Favorites made a Google Places request")

    @asynccontextmanager
    async def mocked_places(
        settings: PlacesSettings,
    ) -> AsyncIterator[GooglePlacesClient | None]:
        async with open_google_places(
            settings, transport=httpx.MockTransport(unexpected_google)
        ) as places:
            yield places

    monkeypatch.setattr("app.main.open_google_places", mocked_places)
    app = create_app(
        migrated_database,
        JwtSettings(_env_file=None, secret=SecretStr(signing_key)),
        PlacesSettings(_env_file=None, api_key=SecretStr("synthetic-test-key")),
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


@pytest.fixture
def user_ids(migrated_database: DatabaseSettings, engine: Engine) -> tuple[UUID, UUID]:
    with create_session_factory(engine).begin() as session:
        users = [
            User(email=f"{name}@example.com", password_hash="unused-test-value")
            for name in ("first", "second")
        ]
        session.add_all(users)
        session.flush()
        return users[0].id, users[1].id


@pytest.fixture
def cafes(migrated_database: DatabaseSettings, engine: Engine) -> list[UUID]:
    with create_session_factory(engine).begin() as session:
        repository = CafeRepository(session)
        return [
            repository.add(
                CafeCreate(
                    name=f"Cafe {number}",
                    address="Independent catalogue address",
                    latitude=30.05,
                    longitude=31.24,
                    google_place_id=f"TestPlace{number}",
                )
            ).id
            for number in range(3)
        ]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def tokens(key: str) -> JwtTokens:
    return JwtTokens(bytes.fromhex(key), access_ttl=900, refresh_ttl=3600)


@pytest.fixture
def headers(signing_key: str, user_ids: tuple[UUID, UUID]) -> dict[str, str]:
    return bearer(tokens(signing_key).issue(user_ids[0], "access"))


def count_favorites(engine: Engine) -> int | None:
    with engine.connect() as connection:
        return connection.scalar(select(func.count()).select_from(Favorite))


async def test_favorite_lifecycle_and_user_isolation(
    client: AsyncClient,
    engine: Engine,
    user_ids: tuple[UUID, UUID],
    cafes: list[UUID],
    headers: dict[str, str],
    signing_key: str,
) -> None:
    cafe_id = cafes[0]
    path = f"/favorites/{cafe_id}"
    other = bearer(tokens(signing_key).issue(user_ids[1], "access"))
    first_add = await client.put(path, headers=headers)
    assert first_add.status_code == 204 and first_add.content == b""
    first_list = await client.get("/favorites", headers=headers)
    assert (
        first_list.status_code == 200
        and first_list.headers["cache-control"] == "no-store"
    )
    (item,) = first_list.json()["items"]
    assert set(item) == {"cafe", "favorited_at"}
    assert item["cafe"]["id"] == str(cafe_id)
    assert item["cafe"]["name"] == "Cafe 0"
    assert item["cafe"]["latitude"] == pytest.approx(30.05)
    assert item["cafe"]["longitude"] == pytest.approx(31.24)
    assert datetime.fromisoformat(item["favorited_at"]).utcoffset() == timedelta(0)

    repeat = await client.put(path, headers=headers)
    assert repeat.status_code == 204
    foreign_list = await client.get("/favorites", headers=other)
    assert foreign_list.json()["items"] == []
    foreign_filter = await client.get(
        "/favorites", headers=other, params={"user_id": str(user_ids[0])}
    )
    assert foreign_filter.status_code == 422
    assert (await client.delete(path, headers=other)).status_code == 204
    assert (await client.get("/favorites", headers=headers)).json() == first_list.json()
    assert count_favorites(engine) == 1

    assert (await client.put(path, headers=other)).status_code == 204
    assert count_favorites(engine) == 2
    for _ in range(2):
        response = await client.delete(path, headers=headers)
        assert response.status_code == 204 and response.content == b""
    assert (await client.get("/favorites", headers=headers)).json()["items"] == []
    assert (await client.get("/favorites", headers=other)).json()["items"]
    assert count_favorites(engine) == 1


async def test_favorites_require_a_valid_access_token(
    client: AsyncClient,
    cafes: list[UUID],
    user_ids: tuple[UUID, UUID],
    signing_key: str,
    engine: Engine,
) -> None:
    signer = tokens(signing_key)
    claims = jwt.decode(
        signer.issue(user_ids[0], "access"), options={"verify_signature": False}
    )
    now = int(datetime.now(UTC).timestamp())
    expired = jwt.encode(
        claims | {"iat": now - 120, "exp": now - 60},
        bytes.fromhex(signing_key),
        algorithm=TOKEN_ALGORITHM,
        headers={"typ": TOKEN_TYPES["access"]},
    )
    path = f"/favorites/{cafes[0]}"
    for credentials in (
        {},
        bearer("invalid-token"),
        bearer(expired),
        bearer(signer.issue(user_ids[0], "refresh")),
        bearer(signer.issue(uuid4(), "access")),
    ):
        for method, url in (("GET", "/favorites"), ("PUT", path), ("DELETE", path)):
            response = await client.request(method, url, headers=credentials)
            assert response.status_code == 401
            assert response.headers["www-authenticate"] == "Bearer"
            assert response.json() == {"detail": "Invalid authentication credentials."}
    assert count_favorites(engine) == 0


async def test_missing_cafe_returns_404_for_both_mutations(
    client: AsyncClient, headers: dict[str, str], engine: Engine
) -> None:
    for method in ("PUT", "DELETE"):
        response = await client.request(
            method, f"/favorites/{uuid4()}", headers=headers
        )
        assert response.status_code == 404
        assert response.json() == {"detail": "Cafe not found."}
    assert count_favorites(engine) == 0


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
async def test_concurrent_favorite_retries(
    client: AsyncClient,
    engine: Engine,
    cafes: list[UUID],
    headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    path = f"/favorites/{cafes[0]}"
    if method == "DELETE":
        assert (await client.put(path, headers=headers)).status_code == 204
    operation = "add" if method == "PUT" else "remove"
    original = FavoriteRepository.add if method == "PUT" else FavoriteRepository.remove
    ready = Barrier(2, timeout=8)

    def overlap(
        repository: FavoriteRepository, user_id: UUID, cafe_id: UUID
    ) -> bool | None:
        ready.wait()
        return original(repository, user_id, cafe_id)

    monkeypatch.setattr(FavoriteRepository, operation, overlap)
    responses = await gather(
        client.request(method, path, headers=headers),
        client.request(method, path, headers=headers),
    )
    assert [response.status_code for response in responses] == [204, 204]
    assert count_favorites(engine) == (1 if method == "PUT" else 0)


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
async def test_failed_write_is_rolled_back_and_retry_works(
    client: AsyncClient,
    engine: Engine,
    cafes: list[UUID],
    headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    path = f"/favorites/{cafes[0]}"
    if method == "DELETE":
        assert (await client.put(path, headers=headers)).status_code == 204
    operation = "add" if method == "PUT" else "remove"
    original = FavoriteRepository.add if method == "PUT" else FavoriteRepository.remove

    def fail_after_write(
        repository: FavoriteRepository, user_id: UUID, cafe_id: UUID
    ) -> None:
        original(repository, user_id, cafe_id)
        repository.session.execute(text("SELECT 1 / 0"))

    with monkeypatch.context() as patch:
        patch.setattr(FavoriteRepository, operation, fail_after_write)
        failure = await client.request(method, path, headers=headers)
    assert failure.status_code == 503
    assert failure.json() == {"detail": "Favorites are unavailable."}
    assert count_favorites(engine) == (0 if method == "PUT" else 1)
    assert (await client.request(method, path, headers=headers)).status_code == 204
    assert count_favorites(engine) == (1 if method == "PUT" else 0)


async def test_favorites_order_newest_first_and_break_ties_with_cafe_id(
    client: AsyncClient,
    engine: Engine,
    user_ids: tuple[UUID, UUID],
    cafes: list[UUID],
    headers: dict[str, str],
) -> None:
    tied = datetime.now(UTC)
    with create_session_factory(engine).begin() as session:
        for cafe_id in cafes[:2]:
            session.add(Favorite(user_id=user_ids[0], cafe_id=cafe_id, created_at=tied))
        session.add(
            Favorite(
                user_id=user_ids[0],
                cafe_id=cafes[2],
                created_at=tied + timedelta(seconds=1),
            )
        )

    expected = [cafes[2], *sorted(cafes[:2], reverse=True)]
    for offset, cafe_id in enumerate(expected):
        page = await client.get(
            "/favorites", headers=headers, params={"limit": 1, "offset": offset}
        )
        assert page.status_code == 200
        data = page.json()
        assert data["offset"] == offset and data["limit"] == 1
        assert data["next_offset"] == (offset + 1 if offset < 2 else None)
        assert [item["cafe"]["id"] for item in data["items"]] == [str(cafe_id)]
    empty = await client.get("/favorites", headers=headers, params={"offset": 3})
    assert empty.json() == {"items": [], "limit": 20, "offset": 3, "next_offset": None}


def test_favorite_constraints_and_cascade(
    engine: Engine, user_ids: tuple[UUID, UUID], cafes: list[UUID]
) -> None:
    sessions = create_session_factory(engine)
    first, second = user_ids
    with sessions.begin() as session:
        session.add_all(
            [
                Favorite(user_id=first, cafe_id=cafes[0]),
                Favorite(user_id=second, cafe_id=cafes[0]),
                Favorite(user_id=second, cafe_id=cafes[1]),
            ]
        )
    for user_id, cafe_id, error, constraint in (
        (first, cafes[0], UniqueViolation, "pk_favorites"),
        (uuid4(), cafes[0], ForeignKeyViolation, FAVORITE_USER_FK),
        (first, uuid4(), ForeignKeyViolation, FAVORITE_CAFE_FK),
    ):
        with pytest.raises(IntegrityError) as failure, sessions.begin() as session:
            session.add(Favorite(user_id=user_id, cafe_id=cafe_id))
        original = failure.value.orig
        assert isinstance(original, error)
        assert original.diag.constraint_name == constraint
    assert count_favorites(engine) == 3

    with sessions.begin() as session:
        session.execute(delete(User).where(User.id == first))
    assert count_favorites(engine) == 2
    with sessions.begin() as session:
        session.execute(delete(Cafe).where(Cafe.id == cafes[0]))
    with sessions() as session:
        assert list(session.execute(select(Favorite.user_id, Favorite.cafe_id))) == [
            (second, cafes[1])
        ]


def test_favorite_migration_round_trip(migrations: Config, engine: Engine) -> None:
    command.upgrade(migrations, "head")
    schema = inspect(engine)
    assert schema.get_pk_constraint("favorites")["constrained_columns"] == [
        "user_id",
        "cafe_id",
    ]
    assert {
        index["name"]: index["column_names"]
        for index in schema.get_indexes("favorites")
    } == {
        "ix_favorites_user_feed": ["user_id", "created_at", "cafe_id"],
        "ix_favorites_cafe_id": ["cafe_id"],
    }
    command.check(migrations)
    command.downgrade(migrations, "0004_index_cafe_search")
    assert not inspect(engine).has_table("favorites")
    assert inspect(engine).has_table("cafes")
    assert inspect(engine).has_table("users")
    command.upgrade(migrations, "head")
    assert inspect(engine).has_table("favorites")
    command.check(migrations)
