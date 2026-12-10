import asyncio
from collections.abc import AsyncIterator
from datetime import datetime
from threading import Barrier
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher, Type, extract_parameters
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Engine, event, func, inspect, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import JwtSettings
from app.db import DatabaseSettings, create_db_engine, create_session_factory
from app.main import create_app
from app.models.user import User
from app.repositories.users import UserRepository

pytestmark = pytest.mark.integration

REGISTER = "/users/register"
PASSWORD = "only-a-test-password-2026"


@pytest.fixture
async def client(migrated_database: DatabaseSettings) -> AsyncIterator[AsyncClient]:
    app = create_app(migrated_database, JwtSettings(_env_file=None))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


def persisted_users(engine: Engine) -> list[User]:
    with create_session_factory(engine)() as session:
        return list(session.scalars(select(User)))


def test_users_migration_round_trip(migrations: Config, engine: Engine) -> None:
    with engine.connect() as connection:
        assert not connection.scalar(
            text("SELECT to_regprocedure('postgis_version()')")
        )

    command.upgrade(migrations, "head")
    command.check(migrations)
    unique_constraints = inspect(engine).get_unique_constraints("users")
    assert any(
        item["name"] == "uq_users_email" and item["column_names"] == ["email"]
        for item in unique_constraints
    )
    command.downgrade(migrations, "0001_enable_postgis")
    assert not inspect(engine).has_table("users")
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT PostGIS_Version()"))
    command.upgrade(migrations, "head")
    command.check(migrations)


@pytest.mark.anyio
async def test_register_persists_a_user_and_argon2id_hash(
    client: AsyncClient, engine: Engine
) -> None:
    response = await client.post(
        REGISTER, json={"email": "Visitor@Example.com", "password": PASSWORD}
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "email", "created_at"}
    assert PASSWORD not in response.text
    [user] = persisted_users(engine)
    assert UUID(body["id"]) == user.id
    assert body["email"] == user.email == "visitor@example.com"
    assert datetime.fromisoformat(body["created_at"]) == user.created_at
    assert user.password_hash != PASSWORD
    assert extract_parameters(user.password_hash).type == Type.ID
    assert PasswordHasher().verify(user.password_hash, PASSWORD)
    assert user.password_hash not in response.text


@pytest.mark.anyio
async def test_invalid_registration_reports_no_input(
    client: AsyncClient, engine: Engine
) -> None:
    for response in (
        await client.post(REGISTER, json={"email": "invalid", "password": PASSWORD}),
        await client.post(
            REGISTER, json={"email": "user@example.com", "password": "short-secret"}
        ),
        await client.post(
            REGISTER,
            json={"email": "user@example.com", "password": {"nested": PASSWORD}},
        ),
        await client.post(
            REGISTER,
            content=f'{{"password":"{PASSWORD}"',
            headers={"content-type": "application/json"},
        ),
        await client.post(
            REGISTER,
            content=f'{{"email":"visitor@example.com","password":"{PASSWORD}\\ud800"}}',
            headers={"content-type": "application/json"},
        ),
    ):
        assert response.status_code == 422
        assert set(response.json()) == {"detail"}
        assert PASSWORD not in response.text
        assert "short-secret" not in response.text
    assert persisted_users(engine) == []


@pytest.mark.anyio
async def test_duplicate_email_returns_conflict(
    client: AsyncClient, engine: Engine
) -> None:
    first = await client.post(
        REGISTER, json={"email": "visitor@example.com", "password": PASSWORD}
    )
    duplicate = await client.post(
        REGISTER, json={"email": "VISITOR@EXAMPLE.COM", "password": PASSWORD}
    )
    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Email is already registered."}
    assert len(persisted_users(engine)) == 1


@pytest.mark.anyio
async def test_concurrent_registrations_use_one_pool_and_create_one_user(
    migrated_database: DatabaseSettings, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    barrier = Barrier(2)
    add_user = UserRepository.add
    created_engines: list[Engine] = []
    disposed_engines: list[Engine] = []

    def synchronized_add(
        repository: UserRepository, email: str, password_hash: str
    ) -> User:
        barrier.wait(timeout=10)
        return add_user(repository, email, password_hash)

    def track_engine(settings: DatabaseSettings | None) -> Engine:
        registered_engine = create_db_engine(settings)
        created_engines.append(registered_engine)
        event.listen(registered_engine, "engine_disposed", disposed_engines.append)
        return registered_engine

    monkeypatch.setattr(UserRepository, "add", synchronized_add)
    monkeypatch.setattr("app.db.create_db_engine", track_engine)
    app = create_app(migrated_database, JwtSettings(_env_file=None))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        health = await client.get("/health")
        assert health.status_code == 200
        assert created_engines == []
        first, second = await asyncio.gather(
            client.post(
                REGISTER, json={"email": "visitor@example.com", "password": PASSWORD}
            ),
            client.post(
                REGISTER, json={"email": "VISITOR@example.com", "password": PASSWORD}
            ),
        )
        assert len(created_engines) == 1
        assert disposed_engines == []
    assert disposed_engines == created_engines
    assert sorted([first.status_code, second.status_code]) == [201, 409]
    assert len(persisted_users(engine)) == 1


@pytest.mark.anyio
async def test_error_after_flush_rolls_back_and_redacts(
    client: AsyncClient,
    engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    add_user = UserRepository.add
    with monkeypatch.context() as patcher:

        def fail_after_insert(
            repository: UserRepository, email: str, password_hash: str
        ) -> User:
            add_user(repository, email, password_hash)
            assert (
                repository.session.scalar(select(func.count()).select_from(User)) == 1
            )
            raise SQLAlchemyError(
                f"Simulated sensitive database error: {password_hash}"
            )

        patcher.setattr(UserRepository, "add", fail_after_insert)
        response = await client.post(
            REGISTER, json={"email": "visitor@example.com", "password": PASSWORD}
        )

    assert response.status_code == 503
    assert response.json() == {"detail": "Registration is unavailable."}
    assert PASSWORD not in response.text
    assert "$argon2" not in response.text and "$argon2" not in caplog.text
    assert persisted_users(engine) == []

    retry = await client.post(
        REGISTER, json={"email": "visitor@example.com", "password": PASSWORD}
    )
    assert retry.status_code == 201
    assert len(persisted_users(engine)) == 1
