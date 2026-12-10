from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator


class UserCredentials(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email: str) -> str:
        normalized = email.casefold()
        if len(normalized.encode("utf-8")) > 254:
            raise ValueError("Normalized email exceeds 254 bytes")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password_encoding(cls, password: SecretStr) -> SecretStr:
        try:
            password.get_secret_value().encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("Password must be valid Unicode") from None
        return password


class UserRegistration(UserCredentials):
    password: SecretStr = Field(min_length=15, max_length=128)


class UserResponse(BaseModel):
    id: UUID
    email: str
    created_at: datetime


class ErrorResponse(BaseModel):
    detail: str
