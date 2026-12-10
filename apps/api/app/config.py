import re
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAFE_FINDER_",
        env_file=".env",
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
