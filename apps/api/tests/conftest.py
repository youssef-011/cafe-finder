import os

import pytest


@pytest.fixture(autouse=True)
def isolate_service_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in os.environ.copy():
        if name.upper().startswith(
            ("POSTGRES_", "CAFE_FINDER_JWT_", "CAFE_FINDER_PLACES_")
        ):
            monkeypatch.delenv(name)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
