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
from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation
from pydantic import SecretStr
from sqlalchemy import Engine, delete, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.clients.google_places import GooglePlacesClient, open_google_places
from app.config import JwtSettings, PlacesSettings
from app.db import DatabaseSettings, create_session_factory
from app.main import create_app
from app.models.cafe import Cafe
from app.models.review import (
    REVIEW_CAFE_FK,
    REVIEW_USER_CAFE_UNIQUE,
    REVIEW_USER_FK,
    Review,
)
from app.models.user import User
from app.repositories.cafes import CafeRepository
from app.repositories.reviews import ReviewRepository
from app.schemas.cafe import CafeCreate
from app.schemas.review import ReviewResponse, ReviewWrite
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
        pytest.fail("Review operation contacted Google Places")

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
def users(migrated_database: DatabaseSettings, engine: Engine) -> list[UUID]:
    with create_session_factory(engine).begin() as session:
        records = [
            User(
                email=f"reviewer{number}@example.com",
                password_hash="private-test-value",
            )
            for number in range(3)
        ]
        session.add_all(records)
        session.flush()
        return [user.id for user in records]


@pytest.fixture
def cafes(migrated_database: DatabaseSettings, engine: Engine) -> list[UUID]:
    with create_session_factory(engine).begin() as session:
        repository = CafeRepository(session)
        return [
            repository.add(
                CafeCreate(
                    name=f"Cafe {number}",
                    address="Catalogue address",
                    latitude=30.05,
                    longitude=31.24,
                    rating=3.5,
                    google_place_id=f"TestPlace{number}",
                )
            ).id
            for number in range(2)
        ]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def tokens(signing_key: str) -> JwtTokens:
    return JwtTokens(bytes.fromhex(signing_key), access_ttl=900, refresh_ttl=3600)


@pytest.fixture
def owners(tokens: JwtTokens, users: list[UUID]) -> list[dict[str, str]]:
    return [bearer(tokens.issue(user, "access")) for user in users]


def review_path(cafe_id: UUID) -> str:
    return f"/cafes/{cafe_id}/reviews"


async def test_review_lifecycle_and_aggregate(
    client: AsyncClient,
    cafes: list[UUID],
    owners: list[dict[str, str]],
    users: list[UUID],
) -> None:
    path = review_path(cafes[0])
    empty = await client.get(path)
    assert empty.status_code == 200
    assert empty.json() == {
        "items": [],
        "review_rating": {"average": None, "count": 0},
        "limit": 20,
        "offset": 0,
        "next_offset": None,
    }

    comment = "<b>قهوة</b>"
    created = await client.post(
        path, headers=owners[0], json={"rating": 1, "comment": f" {comment} "}
    )
    assert created.status_code == 201
    review = created.json()
    assert review["rating"] == 1 and review["comment"] == comment
    assert (
        review["cafe_id"] == str(cafes[0])
        and review["created_at"] == review["updated_at"]
    )
    assert set(review) == {
        "id",
        "cafe_id",
        "rating",
        "comment",
        "created_at",
        "updated_at",
    }
    item_path = f"{path}/{review['id']}"
    fetched = await client.get(item_path)
    assert fetched.status_code == 200 and fetched.json() == review
    assert fetched.headers["content-type"] == "application/json"
    assert str(users[0]) not in fetched.text
    assert "reviewer0@example.com" not in fetched.text
    assert "private-test-value" not in fetched.text

    second = await client.post(
        path, headers=owners[1], json={"rating": 5, "comment": "أ" * 2000}
    )
    assert second.status_code == 201
    page = (await client.get(path, params={"limit": 1})).json()
    assert len(page["items"]) == page["next_offset"] == 1
    assert page["review_rating"] == {"average": 3, "count": 2}

    changed = await client.put(item_path, headers=owners[0], json={"rating": 4})
    assert changed.status_code == 200
    assert changed.json()["comment"] is None
    assert changed.json()["created_at"] == review["created_at"]
    assert datetime.fromisoformat(
        changed.json()["updated_at"]
    ) > datetime.fromisoformat(review["updated_at"])
    assert (await client.get(path)).json()["review_rating"] == {
        "average": 4.5,
        "count": 2,
    }
    local = await client.get(f"/cafes/{cafes[0]}")
    assert local.json()["cafe"]["rating"] == 3.5

    removed = await client.delete(item_path, headers=owners[0])
    assert removed.status_code == 204 and removed.content == b""
    assert (await client.get(item_path)).status_code == 404
    assert (await client.get(path)).json()["review_rating"] == {
        "average": 5,
        "count": 1,
    }
    assert (
        await client.delete(f"{path}/{second.json()['id']}", headers=owners[1])
    ).status_code == 204
    assert (await client.get(path)).json() == empty.json()


async def test_review_ownership_and_cafe_scope(
    client: AsyncClient, cafes: list[UUID], owners: list[dict[str, str]]
) -> None:
    path = review_path(cafes[0])
    created = await client.post(path, headers=owners[0], json={"rating": 4})
    assert created.status_code == 201
    review = created.json()
    url = f"{path}/{review['id']}"
    mine = review_path(cafes[0]) + "/mine"
    assert (await client.get(mine)).status_code == 401
    absent = await client.get(mine, headers=owners[1])
    assert absent.status_code == 404
    assert absent.headers["cache-control"] == "private, no-store"
    owned = await client.get(mine, headers=owners[0])
    assert owned.json() == review
    assert owned.headers["cache-control"] == "private, no-store"
    other_cafe = f"{review_path(cafes[1])}/{review['id']}"
    for target, headers in ((url, owners[1]), (other_cafe, owners[0])):
        assert (
            await client.put(target, headers=headers, json={"rating": 1})
        ).status_code == 404
        assert (await client.delete(target, headers=headers)).status_code == 404
    assert (await client.get(other_cafe)).status_code == 404
    assert (await client.get(url)).json() == review
    duplicate = await client.post(path, headers=owners[0], json={"rating": 1})
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "You already reviewed this cafe."}
    assert (
        await client.post(review_path(cafes[1]), headers=owners[0], json={"rating": 1})
    ).status_code == 201


async def test_missing_review_and_cafe(
    client: AsyncClient, cafes: list[UUID], owners: list[dict[str, str]]
) -> None:
    missing_cafe = review_path(uuid4())
    missing_review = f"{review_path(cafes[0])}/{uuid4()}"
    assert (await client.get(missing_cafe)).json() == {"detail": "Cafe not found."}
    response = await client.post(missing_cafe, headers=owners[0], json={"rating": 3})
    assert response.status_code == 404 and response.json() == {
        "detail": "Cafe not found."
    }
    for response in (
        await client.get(missing_review),
        await client.put(missing_review, headers=owners[0], json={"rating": 3}),
        await client.delete(missing_review, headers=owners[0]),
    ):
        assert response.status_code == 404 and response.json() == {
            "detail": "Review not found."
        }


async def test_review_writes_require_valid_access_tokens(
    client: AsyncClient,
    cafes: list[UUID],
    users: list[UUID],
    signing_key: str,
    tokens: JwtTokens,
) -> None:
    claims = jwt.decode(
        tokens.issue(users[0], "access"), options={"verify_signature": False}
    )
    now = int(datetime.now(UTC).timestamp())
    expired = jwt.encode(
        claims | {"iat": now - 120, "exp": now - 60},
        bytes.fromhex(signing_key),
        algorithm=TOKEN_ALGORITHM,
        headers={"typ": TOKEN_TYPES["access"]},
    )
    path = review_path(cafes[0])
    item = f"{path}/{uuid4()}"
    for credentials in (
        {},
        bearer("invalid"),
        bearer(expired),
        bearer(tokens.issue(users[0], "refresh")),
    ):
        for method, url in (("POST", path), ("PUT", item), ("DELETE", item)):
            response = await client.request(
                method, url, headers=credentials, json={"rating": 5}
            )
            assert response.status_code == 401
            assert response.headers["www-authenticate"] == "Bearer"
    assert (await client.get(path)).json()["review_rating"]["count"] == 0


async def test_concurrent_submissions_persist_only_one_review(
    client: AsyncClient,
    cafes: list[UUID],
    owners: list[dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = review_path(cafes[0])
    original = ReviewRepository.add
    ready = Barrier(2, timeout=8)

    def overlap(
        repository: ReviewRepository, cafe: UUID, user: UUID, data: ReviewWrite
    ) -> ReviewResponse:
        ready.wait()
        return original(repository, cafe, user, data)

    monkeypatch.setattr(ReviewRepository, "add", overlap)
    responses = await gather(
        *(
            client.post(path, headers=owners[0], json={"rating": rating})
            for rating in (1, 5)
        )
    )
    assert sorted(response.status_code for response in responses) == [201, 409]
    success = next(
        response.json() for response in responses if response.status_code == 201
    )
    page = (await client.get(path)).json()
    assert page["items"] == [success]
    assert page["review_rating"] == {"average": success["rating"], "count": 1}


async def test_failed_review_update_rolls_back_its_rating(
    client: AsyncClient,
    cafes: list[UUID],
    owners: list[dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = review_path(cafes[0])
    original = ReviewRepository.replace

    def fail_after_write(
        repository: ReviewRepository,
        cafe: UUID,
        review: UUID,
        user: UUID,
        data: ReviewWrite,
    ) -> ReviewResponse | None:
        result = original(repository, cafe, review, user, data)
        assert result is not None
        repository.session.execute(text("SELECT 1 / 0"))
        return result

    created = await client.post(path, headers=owners[0], json={"rating": 2})
    assert created.status_code == 201
    url = f"{path}/{created.json()['id']}"
    with monkeypatch.context() as patch:
        patch.setattr(ReviewRepository, "replace", fail_after_write)
        response = await client.put(url, headers=owners[0], json={"rating": 5})
    assert response.status_code == 503
    assert response.json() == {"detail": "Reviews are unavailable."}
    assert (await client.get(url)).json() == created.json()
    assert (await client.get(path)).json()["review_rating"] == {
        "average": 2,
        "count": 1,
    }
    assert (
        await client.put(url, headers=owners[0], json={"rating": 5})
    ).status_code == 200
    assert (await client.get(path)).json()["review_rating"] == {
        "average": 5,
        "count": 1,
    }


async def test_review_pagination_and_aggregate_use_all_cafe_reviews(
    client: AsyncClient, cafes: list[UUID], users: list[UUID], engine: Engine
) -> None:
    path = review_path(cafes[0])
    now = datetime.now(UTC)
    reviews = [
        Review(
            id=uuid4(),
            cafe_id=cafes[0],
            user_id=user,
            rating=rating,
            created_at=created_at,
        )
        for user, rating, created_at in zip(
            users, (1, 2, 5), (now, now, now + timedelta(seconds=1)), strict=True
        )
    ]
    first, second, latest = [review.id for review in reviews]
    with create_session_factory(engine).begin() as session:
        session.add_all(
            reviews + [Review(cafe_id=cafes[1], user_id=users[0], rating=1)]
        )

    for offset, review_id in enumerate(
        [latest, *sorted((first, second), reverse=True)]
    ):
        response = await client.get(path, params={"limit": 1, "offset": offset})
        assert response.status_code == 200
        page = response.json()
        assert [item["id"] for item in page["items"]] == [str(review_id)]
        assert page["next_offset"] == (offset + 1 if offset < 2 else None)
        assert page["review_rating"]["count"] == 3
        assert page["review_rating"]["average"] == pytest.approx(8 / 3)
    page = (await client.get(path, params={"offset": 3})).json()
    assert page["items"] == [] and page["next_offset"] is None
    assert page["review_rating"]["count"] == 3


def test_review_constraints_and_parent_cascades(
    engine: Engine, cafes: list[UUID], users: list[UUID]
) -> None:
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        session.add_all(
            [
                Review(cafe_id=cafes[0], user_id=users[0], rating=1),
                Review(cafe_id=cafes[0], user_id=users[1], rating=5),
                Review(cafe_id=cafes[1], user_id=users[0], rating=3),
                Review(cafe_id=cafes[1], user_id=users[1], rating=2),
            ]
        )
    for review, error, constraint in (
        (
            Review(cafe_id=cafes[0], user_id=users[0], rating=3),
            UniqueViolation,
            REVIEW_USER_CAFE_UNIQUE,
        ),
        (
            Review(cafe_id=uuid4(), user_id=users[0], rating=3),
            ForeignKeyViolation,
            REVIEW_CAFE_FK,
        ),
        (
            Review(cafe_id=cafes[0], user_id=uuid4(), rating=3),
            ForeignKeyViolation,
            REVIEW_USER_FK,
        ),
        (
            Review(cafe_id=cafes[0], user_id=users[2], rating=0),
            CheckViolation,
            "ck_reviews_rating_range",
        ),
        (
            Review(cafe_id=cafes[0], user_id=users[2], rating=6),
            CheckViolation,
            "ck_reviews_rating_range",
        ),
        (
            Review(cafe_id=cafes[0], user_id=users[2], rating=3, comment=" "),
            CheckViolation,
            "ck_reviews_comment_valid",
        ),
        (
            Review(cafe_id=cafes[0], user_id=users[2], rating=3, comment="x" * 2001),
            CheckViolation,
            "ck_reviews_comment_valid",
        ),
    ):
        with pytest.raises(IntegrityError) as failure, sessions.begin() as session:
            session.add(review)
        original = failure.value.orig
        assert isinstance(original, error)
        assert original.diag.constraint_name == constraint
    with sessions.begin() as session:
        session.execute(delete(User).where(User.id == users[0]))
        assert list(session.scalars(select(Review.user_id))) == [users[1], users[1]]
        session.execute(delete(Cafe).where(Cafe.id == cafes[0]))
        assert list(session.scalars(select(Review.cafe_id))) == [cafes[1]]


def test_review_migration_round_trip(migrations: Config, engine: Engine) -> None:
    command.upgrade(migrations, "head")
    schema = inspect(engine)
    assert schema.get_pk_constraint("reviews")["constrained_columns"] == ["id"]
    assert any(
        index["column_names"] == ["cafe_id", "created_at", "id"]
        for index in schema.get_indexes("reviews")
    )
    command.check(migrations)
    command.downgrade(migrations, "0005_create_favorites")
    assert not inspect(engine).has_table("reviews")
    assert inspect(engine).has_table("favorites")
    command.upgrade(migrations, "head")
    assert inspect(engine).has_table("reviews")
    command.check(migrations)
