from uuid import RFC_4122

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine

from app.db import DatabaseSettings
from app.seed import DEMO_TARGET, DEMO_USERS, SeedRefused, main, seed_demo
from app.seed_data import load_catalogue


def test_catalogue_provenance_and_diversity() -> None:
    catalogue = load_catalogue()
    real = [cafe for cafe in catalogue.values() if "openstreetmap" in cafe.tags]
    demo = [cafe for cafe in catalogue.values() if "synthetic-demo" in cafe.tags]
    assert len(catalogue) == 34
    assert len(real) == 24 and len(demo) == 10
    assert all(cafe.rating is None and cafe.price_level is None for cafe in real)
    assert all(cafe.name.startswith("Demo · ") for cafe in demo)
    assert all(cafe.address.startswith("Fictional address · ") for cafe in demo)
    assert all(cafe.google_place_id is None for cafe in catalogue.values())
    assert all(29.94 <= cafe.latitude <= 30.12 for cafe in catalogue.values())
    assert all(31.19 <= cafe.longitude <= 31.38 for cafe in catalogue.values())
    for district in ("Zamalek", "Downtown", "Maadi", "Heliopolis", "Nasr City"):
        assert any(district in cafe.address for cafe in real)
        assert any(district in cafe.address for cafe in demo)
    assert {cafe.price_level for cafe in demo} == {0, 1, 2, 3, 4, None}
    assert all(
        user.variant == RFC_4122 and user.version == 4 for user in DEMO_USERS.values()
    )


@pytest.mark.parametrize(
    ("env", "host", "database_name", "role", "message"),
    [
        ("production", "127.0.0.1", DEMO_TARGET, DEMO_TARGET, "development or test"),
        ("development", "db.example.com", DEMO_TARGET, DEMO_TARGET, "literal loopback"),
        ("development", "localhost", DEMO_TARGET, DEMO_TARGET, "literal loopback"),
        ("development", "127.0.0.1", "cafe_finder", DEMO_TARGET, "database role"),
        ("development", "127.0.0.1", DEMO_TARGET, "postgres", "database role"),
    ],
)
def test_unsafe_target_is_refused_before_connecting(
    env: str,
    host: str,
    database_name: str,
    role: str,
    message: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(_: DatabaseSettings, *, hostaddr: str) -> Engine:
        pytest.fail("Unsafe demo target reached the database")

    monkeypatch.setattr("app.seed.create_db_engine", forbidden)
    settings = DatabaseSettings(
        _env_file=None,
        host=host,
        db=database_name,
        user=role,
        password=SecretStr("unused"),
    )
    with pytest.raises(SeedRefused, match=message):
        seed_demo(settings, env, None)


def test_confirmation_is_required(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as outcome:
        main([])
    assert outcome.value.code == 2
    assert "--confirm" in capsys.readouterr().err
