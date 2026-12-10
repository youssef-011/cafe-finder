from pathlib import Path

import pytest
from pydantic import ValidationError

from app.db import DatabaseSettings, create_db_engine, create_session_factory


def test_database_settings_read_dotenv_and_allow_environment_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "POSTGRES_HOST=localhost\nPOSTGRES_PORT=5433\nPOSTGRES_DB=local_cafes\n"
        "POSTGRES_USER=local_dev\nPOSTGRES_PASSWORD='test@local:%/secret'\nREDIS_PORT=6379\n",
        encoding="utf-8",
    )
    for field in ("HOST", "PORT", "DB", "USER", "PASSWORD"):
        monkeypatch.delenv(f"POSTGRES_{field}", raising=False)
    monkeypatch.setenv("POSTGRES_PORT", "5434")

    settings = DatabaseSettings(_env_file=dotenv)

    assert settings.url.drivername == "postgresql+psycopg"
    assert settings.url.host == "localhost"
    assert settings.url.port == 5434
    assert settings.url.database == "local_cafes"
    assert settings.url.username == "local_dev"
    assert settings.url.password == "test@local:%/secret"
    assert "test@local:%/secret" not in str(settings.url)


def test_database_settings_reject_empty_password(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "")

    with pytest.raises(ValidationError, match="password"):
        DatabaseSettings(_env_file=None)


def test_session_factory_binds_to_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-password")
    engine = create_db_engine(DatabaseSettings(_env_file=None))
    try:
        with create_session_factory(engine)() as session:
            assert session.get_bind() is engine
    finally:
        engine.dispose()
