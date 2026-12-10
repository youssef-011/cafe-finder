from datetime import UTC, datetime
from secrets import token_bytes, token_hex
from uuid import uuid4

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.config import JwtSettings
from app.main import create_app
from app.services.tokens import InvalidAuthentication, JwtTokens


def test_jwt_settings_validate_and_mask_environment_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CAFE_FINDER_JWT_SECRET", "invalid-test-key")
    with pytest.raises(ValidationError, match="64 hexadecimal") as error:
        JwtSettings(_env_file=None)
    assert "invalid-test-key" not in str(error.value)

    key = token_hex(32)
    monkeypatch.setenv("CAFE_FINDER_JWT_SECRET", key)
    monkeypatch.setenv("CAFE_FINDER_JWT_ACCESS_TTL_SECONDS", "600")
    settings = JwtSettings(_env_file=None)
    assert settings.secret is not None
    assert settings.secret.get_secret_value() == key
    assert key not in repr(settings)
    assert settings.access_ttl_seconds == 600


def test_token_kinds_are_mutually_exclusive() -> None:
    tokens = JwtTokens(token_bytes(32), 900, 604_800)
    subject = uuid4()
    access = tokens.issue(subject, "access")
    refresh = tokens.issue(subject, "refresh")
    assert tokens.subject(access, "access") == subject
    assert tokens.subject(refresh, "refresh") == subject
    with pytest.raises(InvalidAuthentication):
        tokens.subject(access, "refresh")
    with pytest.raises(InvalidAuthentication):
        tokens.subject(refresh, "access")


@pytest.mark.parametrize("missing", ["exp", "iat", "sub", "iss", "aud", "jti"])
def test_token_requires_every_claim(missing: str) -> None:
    key = token_bytes(32)
    tokens = JwtTokens(key, 900, 604_800)
    claims = jwt.decode(
        tokens.issue(uuid4(), "access"), options={"verify_signature": False}
    )
    del claims[missing]
    token = jwt.encode(claims, key, algorithm="HS256", headers={"typ": "at+jwt"})
    with pytest.raises(InvalidAuthentication):
        tokens.subject(token, "access")


@pytest.mark.parametrize(
    ("claim", "value"),
    [
        ("sub", "invalid-uuid"),
        ("iss", "different-issuer"),
        ("aud", "wrong-audience"),
        ("aud", ["cafe-finder-api"]),
        ("exp", {"bad": True}),
        ("iat", "1"),
    ],
)
def test_token_rejects_invalid_claim_values(claim: str, value: object) -> None:
    key = token_bytes(32)
    tokens = JwtTokens(key, 900, 604_800)
    claims = jwt.decode(
        tokens.issue(uuid4(), "access"), options={"verify_signature": False}
    )
    claims[claim] = value
    token = jwt.encode(claims, key, algorithm="HS256", headers={"typ": "at+jwt"})
    with pytest.raises(InvalidAuthentication):
        tokens.subject(token, "access")


def test_token_rejects_wrong_type_algorithm_expiry_and_key() -> None:
    key = token_bytes(32)
    tokens = JwtTokens(key, 900, 604_800)
    claims = jwt.decode(
        tokens.issue(uuid4(), "access"), options={"verify_signature": False}
    )
    now = int(datetime.now(UTC).timestamp())
    for token in (
        jwt.encode(claims, key, algorithm="HS256", headers={"typ": "rt+jwt"}),
        jwt.encode(
            claims, token_bytes(64), algorithm="HS512", headers={"typ": "at+jwt"}
        ),
        jwt.encode(
            claims, token_bytes(32), algorithm="HS256", headers={"typ": "at+jwt"}
        ),
        jwt.encode(
            claims | {"iat": now - 120, "exp": now - 60},
            key,
            algorithm="HS256",
            headers={"typ": "at+jwt"},
        ),
        "malformed.token",
    ):
        with pytest.raises(InvalidAuthentication):
            tokens.subject(token, "access")


@pytest.mark.anyio
async def test_liveness_works_without_signing_key() -> None:
    app = create_app(jwt_settings=JwtSettings(_env_file=None))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/me")).status_code == 401
        response = await client.post(
            "/auth/login",
            json={"email": "test@example.com", "password": "test-password"},
        )
        assert response.status_code == 503
