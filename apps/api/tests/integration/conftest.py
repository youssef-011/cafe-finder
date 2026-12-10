import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Engine

from app.db import DatabaseSettings, create_db_engine

TEST_ROLE = "cafe_finder_test"


@pytest.fixture
def empty_database() -> Iterator[DatabaseSettings]:
    port = os.getenv("CAFE_FINDER_TEST_POSTGRES_PORT")
    password = os.getenv("CAFE_FINDER_TEST_POSTGRES_PASSWORD")
    if port is None and password is None:
        pytest.skip("Dedicated PostgreSQL test server is not configured")
    if not port or not port.isdecimal() or int(port) == 5432 or not password:
        pytest.fail("Set the dedicated test server's mapped port and password")

    admin_settings = DatabaseSettings(
        _env_file=None,
        host="127.0.0.1",
        port=int(port),
        db=TEST_ROLE,
        user=TEST_ROLE,
        password=SecretStr(password),
    )
    database_name = f"{TEST_ROLE}_{uuid4().hex}"
    engine = create_db_engine(admin_settings)
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as admin:
            admin.exec_driver_sql(
                f'CREATE DATABASE "{database_name}" TEMPLATE template0'
            )
            try:
                yield admin_settings.model_copy(update={"db": database_name})
            finally:
                admin.exec_driver_sql(f'DROP DATABASE "{database_name}"')
    finally:
        engine.dispose()


@pytest.fixture
def engine(empty_database: DatabaseSettings) -> Iterator[Engine]:
    engine = create_db_engine(empty_database)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def migrations(engine: Engine) -> Iterator[Config]:
    ini_path = Path(__file__).resolve().parents[2] / "alembic.ini"
    with engine.connect() as connection:
        yield Config(str(ini_path), attributes={"connection": connection})


@pytest.fixture
def migrated_database(
    empty_database: DatabaseSettings, migrations: Config
) -> DatabaseSettings:
    command.upgrade(migrations, "head")
    return empty_database
