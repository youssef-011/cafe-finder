import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[1]
ROOT_ENV = API_DIR.parents[1] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAFE_FINDER_",
        env_file=(ROOT_ENV, API_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="Cafe Finder API", min_length=1)
    environment: Literal["development", "test", "production"] = "development"


class JwtSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAFE_FINDER_JWT_",
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    secret: SecretStr | None = None
    access_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    refresh_ttl_seconds: int = Field(default=604_800, ge=3601, le=2_592_000)

    @field_validator("secret")
    @classmethod
    def validate_signing_key(cls, secret: SecretStr | None) -> SecretStr | None:
        if secret is not None and not re.fullmatch(
            r"[0-9a-fA-F]{64}", secret.get_secret_value()
        ):
            raise ValueError(
                "JWT signing key must contain exactly 64 hexadecimal characters"
            )
        return secret


class PlacesSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAFE_FINDER_PLACES_",
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    api_key: SecretStr | None = None
    redis_url: SecretStr | None = None
    timeout_seconds: float = Field(default=3, ge=0.1, le=10)
    max_attempts: int = Field(default=3, ge=1, le=3)
    id_cache_ttl_seconds: int = Field(default=86_400, ge=1, le=2_592_000)

    @field_validator("api_key")
    @classmethod
    def validate_api_key(cls, key: SecretStr | None) -> SecretStr | None:
        if key is not None and not re.fullmatch(
            r"[A-Za-z0-9_-]+", key.get_secret_value()
        ):
            raise ValueError(
                "Places API key must contain only letters, digits, hyphens or underscores"
            )
        return key

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, url: SecretStr | None) -> SecretStr | None:
        return _validate_redis_url(url)


def _validate_redis_url(url: SecretStr | None) -> SecretStr | None:
    if url is None:
        return None
    raw_url = url.get_secret_value()
    message = "Redis URL must be a redis:// or rediss:// host with an optional database number"
    try:
        parts = urlsplit(raw_url)
        port = parts.port
    except ValueError:
        raise ValueError(message) from None
    if (
        parts.scheme not in {"redis", "rediss"}
        or not parts.hostname
        or port == 0
        or not re.fullmatch(r"(?:/[0-9]+)?", parts.path)
        or "?" in raw_url
        or "#" in raw_url
        or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in raw_url)
    ):
        raise ValueError(message)
    return url


class RateLimitSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAFE_FINDER_RATE_",
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    redis_url: SecretStr | None = None
    key_secret: SecretStr | None = None
    namespace: str = Field(default="default", pattern=r"^[a-zA-Z0-9_-]{1,32}$")
    admission_deadline_ms: int = Field(default=250, ge=250, le=500)
    window_seconds: int = Field(default=60, ge=1, le=3600)
    registration_limit: int = Field(default=5, ge=1, le=100_000)
    login_limit: int = Field(default=10, ge=1, le=100_000)
    refresh_limit: int = Field(default=30, ge=1, le=100_000)
    session_limit: int = Field(default=120, ge=1, le=100_000)
    catalogue_limit: int = Field(default=60, ge=1, le=100_000)
    write_limit: int = Field(default=30, ge=1, le=100_000)
    google_limit: int = Field(default=10, ge=1, le=100_000)
    auth_global_limit: int = Field(default=120, ge=1, le=100000)
    google_global_limit: int = Field(default=300, ge=1, le=100_000)
    google_global_window_seconds: int = Field(default=3600, ge=1, le=86_400)

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, url: SecretStr | None) -> SecretStr | None:
        return _validate_redis_url(url)

    @field_validator("key_secret")
    @classmethod
    def validate_key_secret(cls, secret: SecretStr | None) -> SecretStr | None:
        if secret is not None and not re.fullmatch(
            r"[0-9a-fA-F]{64}", secret.get_secret_value()
        ):
            raise ValueError(
                "Rate limit key secret must contain 64 hexadecimal characters"
            )
        return secret
