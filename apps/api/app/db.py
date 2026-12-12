from pathlib import Path
from threading import Lock

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="POSTGRES_",
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=5432, ge=1, le=65535)
    db: str = Field(default="cafe_finder", min_length=1)
    user: str = Field(default="cafe_finder", min_length=1)
    password: SecretStr = Field(min_length=1)

    pool_size: int = Field(default=5, ge=1, le=32)
    max_overflow: int = Field(default=2, ge=0, le=16)

    @property
    def url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.db,
        )


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def create_db_engine(
    settings: DatabaseSettings | None = None, *, hostaddr: str | None = None
) -> Engine:
    database = settings if settings is not None else DatabaseSettings()
    connect_args = {
        "options": "-csearch_path=public -cstatement_timeout=5000 -clock_timeout=2500",
        "connect_timeout": "3",
    }
    if hostaddr is not None:
        connect_args["hostaddr"] = hostaddr
    return create_engine(
        database.url,
        connect_args=connect_args,
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=database.pool_size,
        max_overflow=database.max_overflow,
        pool_timeout=3,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine)


class Database:
    """Own a lazy engine and its session factory for one application lifespan."""

    def __init__(self, settings: DatabaseSettings | None) -> None:
        self._settings = settings
        self._lock = Lock()
        self._engine: Engine | None = None
        self._sessions: sessionmaker[Session] | None = None

    def sessions(self) -> sessionmaker[Session]:
        with self._lock:
            if self._sessions is None:
                self._engine = create_db_engine(self._settings)
                self._sessions = create_session_factory(self._engine)
            return self._sessions

    def check_runtime_schema(self) -> None:
        with self.sessions()() as session:
            session.execute(text("SELECT id FROM refresh_sessions LIMIT 0"))

    def dispose(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
