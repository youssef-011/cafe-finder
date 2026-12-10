from collections.abc import Iterator
from pathlib import Path
from secrets import token_hex, token_urlsafe
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from psycopg import ClientCursor
from pydantic import SecretStr
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import JwtSettings, PlacesSettings
from app.db import DatabaseSettings, create_db_engine, create_session_factory
from app.main import create_app
from app.models.cafe import Cafe
from app.models.favorite import Favorite
from app.models.review import Review
from app.models.user import User
from app.repositories.cafes import CafeRepository
from app.schemas.cafe import CafeCreate
from app.seed import DEMO_TARGET, DEMO_USERS, SeedRefused, SeedResult, main, seed_demo

pytestmark = pytest.mark.integration


@pytest.fixture
def demo_database(empty_database: DatabaseSettings) -> Iterator[DatabaseSettings]:
    password = token_urlsafe(24)
    base = empty_database
    with psycopg.connect(
        host=base.host,
        port=base.port,
        dbname=base.db,
        user=base.user,
        password=base.password.get_secret_value(),
        autocommit=True,
        cursor_factory=ClientCursor,
    ) as admin:
        admin.execute("CREATE ROLE cafe_finder_demo LOGIN PASSWORD %s", (password,))
        try:
            admin.execute(
                "CREATE DATABASE cafe_finder_demo OWNER cafe_finder_demo TEMPLATE template0"
            )
            try:
                with psycopg.connect(
                    host=base.host,
                    port=base.port,
                    dbname=DEMO_TARGET,
                    user=base.user,
                    password=base.password.get_secret_value(),
                ) as extension_owner:
                    extension_owner.execute("CREATE EXTENSION postgis")
                demo = base.model_copy(
                    update={
                        "db": DEMO_TARGET,
                        "user": DEMO_TARGET,
                        "password": SecretStr(password),
                    }
                )
                engine = create_db_engine(demo)
                try:
                    ini = Path(__file__).resolve().parents[2] / "alembic.ini"
                    with engine.connect() as connection:
                        command.upgrade(
                            Config(str(ini), attributes={"connection": connection}),
                            "head",
                        )
                finally:
                    engine.dispose()
                yield demo
            finally:
                admin.execute("DROP DATABASE cafe_finder_demo")
        finally:
            admin.execute("DROP ROLE cafe_finder_demo")


@pytest.fixture
def demo_engine(demo_database: DatabaseSettings) -> Iterator[Engine]:
    engine = create_db_engine(demo_database)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def demo_password() -> SecretStr:
    return SecretStr(token_urlsafe(24))


def row_counts(session: Session) -> tuple[int | None, ...]:
    return tuple(
        session.scalar(select(func.count()).select_from(model))
        for model in (Cafe, User, Favorite, Review)
    )


def test_seed_command_rerun_preserves_existing_rows(
    demo_database: DatabaseSettings,
    demo_engine: Engine,
    demo_password: SecretStr,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    sessions = create_session_factory(demo_engine)
    with sessions.begin() as session:
        extra = User(email="unrelated@example.com", password_hash="unrelated")
        session.add(extra)
        session.flush()
        extra_id = extra.id
    for name, value in {
        "POSTGRES_HOST": demo_database.host,
        "POSTGRES_PORT": str(demo_database.port),
        "POSTGRES_DB": demo_database.db,
        "POSTGRES_USER": demo_database.user,
        "POSTGRES_PASSWORD": demo_database.password.get_secret_value(),
        "CAFE_FINDER_ENVIRONMENT": "test",
        "CAFE_FINDER_DEMO_PASSWORD": demo_password.get_secret_value(),
    }.items():
        monkeypatch.setenv(name, value)

    assert main(["--confirm", DEMO_TARGET]) == 0
    first = capsys.readouterr()
    assert (
        first.out
        == "Inserted 34 cafes, 2 demo users, 6 favorites, and 6 fictional reviews.\n"
    )
    with sessions.begin() as session:
        assert row_counts(session) == (34, 3, 6, 6)
        account = session.get(User, DEMO_USERS["nour.demo@example.com"])
        assert account is not None and account.password_hash.startswith("$argon2id$")
        original_hash = account.password_hash
        review = session.scalar(
            select(Review).where(Review.user_id == account.id).limit(1)
        )
        assert review is not None and review.comment is not None
        assert review.comment.startswith("Fictional demo review")
        review_id = review.id
        review.comment = "Fictional demo review · Edited locally."

    assert seed_demo(demo_database, "test", None) == SeedResult(0, 0, 0, 0)
    with sessions() as session:
        assert row_counts(session) == (34, 3, 6, 6)
        unaffected = session.get(User, extra_id)
        acct = session.get(User, DEMO_USERS["nour.demo@example.com"])
        kept_review = session.get(Review, review_id)
        assert unaffected is not None and unaffected.email == "unrelated@example.com"
        assert acct is not None and acct.password_hash == original_hash
        assert (
            kept_review is not None
            and kept_review.comment == "Fictional demo review · Edited locally."
        )
        distinct_coordinates = session.scalar(
            select(func.count(func.distinct(func.ST_AsText(Cafe.location))))
        )
        assert distinct_coordinates == 34
        assert (
            session.scalar(
                select(func.count())
                .select_from(Cafe)
                .where(Cafe.google_place_id.is_not(None))
            )
            == 0
        )


def test_seed_rolls_back_after_writing_accounts_and_catalogue_rows(
    demo_database: DatabaseSettings,
    demo_engine: Engine,
    demo_password: SecretStr,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    added = CafeRepository.add

    def fail_after_insert(
        repository: CafeRepository,
        data: CafeCreate,
        *,
        cafe_id: UUID | None = None,
    ) -> Cafe:
        added(repository, data, cafe_id=cafe_id)
        raise SQLAlchemyError("forced test failure")

    with monkeypatch.context() as patch:
        patch.setattr(CafeRepository, "add", fail_after_insert)
        with pytest.raises(SQLAlchemyError, match="forced test failure"):
            seed_demo(demo_database, "test", demo_password)
    with Session(demo_engine) as session:
        assert row_counts(session) == (0, 0, 0, 0)
    assert seed_demo(demo_database, "test", demo_password) == SeedResult(34, 2, 6, 6)


def test_seed_does_not_claim_a_preexisting_account(
    demo_database: DatabaseSettings,
    demo_engine: Engine,
    demo_password: SecretStr,
) -> None:
    with create_session_factory(demo_engine).begin() as session:
        session.add(User(email="nour.demo@example.com", password_hash="unrelated"))
    with pytest.raises(SeedRefused, match="conflicts with an existing account"):
        seed_demo(demo_database, "test", demo_password)
    with Session(demo_engine) as session:
        assert row_counts(session) == (0, 1, 0, 0)


@pytest.mark.anyio
async def test_seed_supports_catalogue_and_authenticated_demo_flows(
    demo_database: DatabaseSettings,
    demo_password: SecretStr,
) -> None:
    assert seed_demo(demo_database, "test", demo_password) == SeedResult(34, 2, 6, 6)
    app = create_app(
        demo_database,
        JwtSettings(_env_file=None, secret=SecretStr(token_hex(32))),
        PlacesSettings(_env_file=None),
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        nearby = await client.get(
            "/cafes/nearby",
            params={"lat": 30.0636, "lng": 31.2199, "radius": 3000, "limit": 1},
        )
        assert nearby.status_code == 200 and nearby.json()["next_offset"] == 1
        assert nearby.json()["items"][0]["name"] == "Demo · Lantern Reading Room"
        assert nearby.json()["items"][0]["distance_m"] == pytest.approx(0)
        search = await client.get(
            "/cafes/search",
            params={
                "q": "demo",
                "tag": "wifi",
                "price_level": 2,
                "min_rating": 4.5,
            },
        )
        assert search.status_code == 200
        items = search.json()["items"]
        assert [item["name"] for item in items] == [
            "Demo · Lantern Reading Room",
            "Demo · River Reed Bakery",
        ]
        demo_id = items[0]["id"]
        details = await client.get(f"/cafes/{demo_id}?include_google=true")
        assert details.json()["google_status"] == "not_linked"
        reviews = await client.get(f"/cafes/{demo_id}/reviews")
        assert reviews.json()["review_rating"] == {"average": 4.5, "count": 2}
        assert all(
            item["comment"].startswith("Fictional demo review")
            for item in reviews.json()["items"]
        )

        login = await client.post(
            "/auth/login",
            json={
                "email": "nour.demo@example.com",
                "password": demo_password.get_secret_value(),
            },
        )
        assert login.status_code == 200
        favorites = await client.get(
            "/favorites?limit=2",
            headers={
                "Authorization": f"Bearer {login.json()['access_token']}",
            },
        )
        assert favorites.status_code == 200 and favorites.json()["next_offset"] == 2
        empty = await client.get("/cafes/search", params={"tag": "no-such-demo-tag"})
        assert empty.status_code == 200 and empty.json()["items"] == []
