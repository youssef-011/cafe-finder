import os

import pytest


@pytest.fixture(autouse=True)
def isolate_postgres_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in os.environ.copy():
        if name.upper().startswith("POSTGRES_"):
            monkeypatch.delenv(name)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
