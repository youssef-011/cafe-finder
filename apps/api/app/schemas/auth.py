from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    refresh_token: SecretStr = Field(min_length=1, max_length=2048)


class AccessTokenResponse(BaseModel):
    access_token: str = Field(repr=False)
    token_type: Literal["bearer"] = "bearer"


class TokenPairResponse(AccessTokenResponse):
    refresh_token: str = Field(repr=False)
