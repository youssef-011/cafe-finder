import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.config import API_DIR, ROOT_ENV, JwtSettings, Settings
from app.main import create_app


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(
        Settings.model_config, "env_file", (tmp_path / "root.env", tmp_path / "api.env")
    )
    monkeypatch.delenv("CAFE_FINDER_APP_NAME", raising=False)
    monkeypatch.delenv("CAFE_FINDER_ENVIRONMENT", raising=False)


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app(jwt_settings=JwtSettings(_env_file=None)))
    async with AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as test_client:
        yield test_client


@pytest.mark.anyio
async def test_health_reports_ok(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.anyio
async def test_health_rejects_post(client: AsyncClient) -> None:
    response = await client.post("/health")

    assert response.status_code == 405
    assert response.headers["allow"] == "GET"


@pytest.mark.anyio
async def test_settings_load_dotenv_and_process_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "root.env").write_text(
        "CAFE_FINDER_APP_NAME=Root Cafe API\nCAFE_FINDER_ENVIRONMENT=development\n",
        encoding="utf-8",
    )
    assert Settings().app_name == "Root Cafe API"
    (tmp_path / "api.env").write_text(
        "CAFE_FINDER_APP_NAME=Local Cafe API\nCAFE_FINDER_ENVIRONMENT=development\n",
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text(
        "CAFE_FINDER_APP_NAME=Ignored Cafe API\n", encoding="utf-8"
    )
    monkeypatch.setenv("CAFE_FINDER_ENVIRONMENT", "test")
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    app = create_app(jwt_settings=JwtSettings(_env_file=None))
    async with app.router.lifespan_context(app):
        assert app.openapi()["info"]["title"] == "Local Cafe API"

    startup_events = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "uvicorn.error"
    ]
    assert startup_events == [{"event": "api.started", "environment": "test"}]


def test_default_app_dotenv_paths_are_anchored() -> None:
    assert ROOT_ENV.is_absolute() and API_DIR.is_absolute()
    assert ROOT_ENV.parent == API_DIR.parents[1]


def test_invalid_environment_prevents_app_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CAFE_FINDER_ENVIRONMENT", "invalid")

    with pytest.raises(ValidationError, match="environment"):
        create_app()
