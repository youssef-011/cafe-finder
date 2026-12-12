from collections.abc import AsyncIterator
from datetime import UTC, datetime
from secrets import token_hex
from uuid import uuid4

import jwt
import pytest
from argon2 import extract_parameters
from httpx import ASGITransport, AsyncClient, Response
from pydantic import SecretStr

from app.config import JwtSettings
from app.db import DatabaseSettings
from app.main import create_app
from app.services.passwords import PasswordWork

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
EMAIL = "visitor@example.com"
PASSWORD = "auth-only-test-password"


@pytest.fixture
def signing_key() -> str:
    return token_hex(32)


@pytest.fixture
async def auth_client(
    migrated_database: DatabaseSettings, signing_key: str
) -> AsyncIterator[AsyncClient]:
    app = create_app(
        migrated_database, JwtSettings(_env_file=None, secret=SecretStr(signing_key))
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


@pytest.fixture
async def registered_user(auth_client: AsyncClient) -> str:
    response = await auth_client.post(
        "/users/register", json={"email": EMAIL, "password": PASSWORD}
    )
    assert response.status_code == 201
    return str(response.json()["id"])


async def test_login_me_and_refresh(
    auth_client: AsyncClient,
    registered_user: str,
    signing_key: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    login = await auth_client.post(
        "/auth/login", json={"email": EMAIL.upper(), "password": PASSWORD}
    )
    assert login.status_code == 200
    assert login.headers["cache-control"] == "no-store"
    pair = login.json()
    assert set(pair) == {"access_token", "refresh_token", "token_type"}
    assert pair["token_type"] == "bearer"
    for kind in ("access_token", "refresh_token"):
        assert set(jwt.decode(pair[kind], options={"verify_signature": False})) == {
            "sub",
            "iss",
            "aud",
            "iat",
            "exp",
            "jti",
            *({"sid"} if kind == "refresh_token" else set()),
        }

    me = await auth_client.get(
        "/me", headers={"Authorization": f"Bearer {pair['access_token']}"}
    )
    assert me.status_code == 200
    assert set(me.json()) == {"id", "email", "created_at"}
    assert me.json()["id"] == registered_user and me.json()["email"] == EMAIL

    refreshed = await auth_client.post(
        "/auth/refresh", json={"refresh_token": pair["refresh_token"]}
    )
    assert refreshed.status_code == 200
    assert refreshed.headers["cache-control"] == "no-store"
    assert set(refreshed.json()) == {"access_token", "refresh_token", "token_type"}
    access = refreshed.json()["access_token"]
    assert access != pair["access_token"]
    next_me = await auth_client.get(
        "/me", headers={"Authorization": f"Bearer {access}"}
    )
    assert next_me.json() == me.json()
    for sensitive in (
        PASSWORD,
        signing_key,
        "$argon2",
        pair["access_token"],
        pair["refresh_token"],
        access,
    ):
        assert sensitive not in caplog.text
        assert sensitive not in me.text


async def test_wrong_password_and_unknown_account_do_equivalent_argon2_work(
    auth_client: AsyncClient, registered_user: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert registered_user
    observed_hashes: list[str] = []
    original_verify = PasswordWork.verify

    def record_verification(
        worker: PasswordWork, encoded_hash: str, password: str
    ) -> bool:
        observed_hashes.append(encoded_hash)
        return original_verify(worker, encoded_hash, password)

    monkeypatch.setattr(PasswordWork, "verify", record_verification)
    wrong = await auth_client.post(
        "/auth/login", json={"email": EMAIL, "password": "wrong"}
    )
    missing = await auth_client.post(
        "/auth/login", json={"email": "missing@example.com", "password": "wrong"}
    )
    assert wrong.status_code == missing.status_code == 401
    assert (
        wrong.json()
        == missing.json()
        == {"detail": "Invalid authentication credentials."}
    )
    assert (
        wrong.headers["www-authenticate"]
        == missing.headers["www-authenticate"]
        == "Bearer"
    )
    real_hash, dummy_hash = observed_hashes
    assert real_hash != dummy_hash
    assert extract_parameters(real_hash) == extract_parameters(dummy_hash)


async def test_me_and_refresh_reject_invalid_credentials(
    auth_client: AsyncClient, registered_user: str, signing_key: str
) -> None:
    login = await auth_client.post(
        "/auth/login", json={"email": EMAIL, "password": PASSWORD}
    )
    assert login.status_code == 200
    pair = login.json()
    claims = jwt.decode(pair["access_token"], options={"verify_signature": False})
    assert claims["sub"] == registered_user
    now = int(datetime.now(UTC).timestamp())
    key = bytes.fromhex(signing_key)
    expired = jwt.encode(
        claims | {"exp": now - 60, "iat": now - 120},
        key,
        algorithm="HS256",
        headers={"typ": "at+jwt"},
    )
    missing_user = jwt.encode(
        claims | {"sub": str(uuid4())},
        key,
        algorithm="HS256",
        headers={"typ": "at+jwt"},
    )
    head, payload, signature = pair["access_token"].split(".")
    tampered_signature = ("A" if signature[0] != "A" else "B") + signature[1:]
    for headers in (
        {},
        {"Authorization": "Basic unrelated"},
        *(
            {"Authorization": f"Bearer {token}"}
            for token in (
                "malformed.token",
                expired,
                missing_user,
                f"{head}.{payload}.{tampered_signature}",
                pair["refresh_token"],
            )
        ),
    ):
        response = await auth_client.get("/me", headers=headers)
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid authentication credentials."}
        assert response.headers["www-authenticate"] == "Bearer"

    refresh_claims = jwt.decode(
        pair["refresh_token"], options={"verify_signature": False}
    )
    expired_refresh = jwt.encode(
        refresh_claims | {"exp": now - 60, "iat": now - 120},
        key,
        algorithm="HS256",
        headers={"typ": "rt+jwt"},
    )
    for token in (pair["access_token"], expired_refresh, "malformed.token"):
        response = await auth_client.post(
            "/auth/refresh", json={"refresh_token": token}
        )
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid authentication credentials."}


async def test_validation_responses_never_echo_sensitive_inputs(
    auth_client: AsyncClient,
) -> None:
    login = await auth_client.post(
        "/auth/login", json={"email": "invalid", "password": PASSWORD}
    )
    refresh = await auth_client.post(
        "/auth/refresh", json={"refresh_token": {"invalid": PASSWORD}}
    )
    for response in (login, refresh):
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid authentication request."}
        assert PASSWORD not in response.text


async def test_rotation_replay_and_logout(
    auth_client: AsyncClient, registered_user: str
) -> None:
    import asyncio

    async def login_token() -> str:
        response = await auth_client.post(
            "/auth/login", json={"email": EMAIL, "password": PASSWORD}
        )
        return str(response.json()["refresh_token"])

    original = await login_token()
    independent = await login_token()

    async def rotate(token: str) -> Response:
        return await auth_client.post("/auth/refresh", json={"refresh_token": token})

    responses = await asyncio.gather(rotate(original), rotate(original))
    assert sorted(r.status_code for r in responses) == [200, 401]
    replacement = next(
        r.json()["refresh_token"] for r in responses if r.status_code == 200
    )
    assert (await rotate(replacement)).status_code == 401
    active = (await rotate(independent)).json()["refresh_token"]
    assert (
        await auth_client.post("/auth/logout", json={"refresh_token": active})
    ).status_code == 204
    assert (await rotate(active)).status_code == 401
