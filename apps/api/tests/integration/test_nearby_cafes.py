from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import monotonic
from uuid import UUID

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, event, func, select
from sqlalchemy.orm import Session, aliased

from app.clients.google_places import GooglePlacesClient, open_google_places
from app.config import JwtSettings, PlacesSettings
from app.db import DatabaseSettings, create_session_factory
from app.main import create_app
from app.models.cafe import Cafe
from app.repositories.cafes import CafeRepository
from app.schemas.cafe import CafeCreate, NearbyCafeQuery

pytestmark = pytest.mark.integration
URL = "/cafes/nearby"
ORIGIN = {"lat": 0, "lng": 10, "radius": 2500}


@pytest.fixture
async def nearby_client(
    migrated_database: DatabaseSettings, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    def unexpected_google_call(_: httpx.Request) -> httpx.Response:
        pytest.fail("Nearby search made a Google Places request")

    @asynccontextmanager
    async def mocked_places(
        settings: PlacesSettings,
    ) -> AsyncIterator[GooglePlacesClient | None]:
        async with open_google_places(
            settings, transport=httpx.MockTransport(unexpected_google_call)
        ) as client:
            yield client

    monkeypatch.setattr("app.main.open_google_places", mocked_places)
    app = create_app(
        migrated_database,
        JwtSettings(_env_file=None),
        PlacesSettings(
            _env_file=None, api_key=SecretStr("synthetic-key"), redis_url=None
        ),
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


def cafe(name: str, lng: float, *, place_id: str | None = None) -> CafeCreate:
    return CafeCreate(
        name=name,
        address="Synthetic address",
        latitude=0,
        longitude=lng,
        google_place_id=place_id,
    )


def add_cafes(engine: Engine, *cafes: CafeCreate) -> list[UUID]:
    with create_session_factory(engine).begin() as session:
        repository = CafeRepository(session)
        return [repository.add(item).id for item in cafes]


@pytest.mark.anyio
async def test_nearby_search_filters_and_returns_exact_distances(
    nearby_client: AsyncClient, engine: Engine
) -> None:
    add_cafes(
        engine,
        cafe("Outside", 10.04),
        cafe("Second", 10.02),
        cafe("Closest", 10.01, place_id="LinkedPlaceOnly"),
        cafe("At origin", 10),
    )

    response = await nearby_client.get(URL, params=ORIGIN)

    assert response.status_code == 200
    page = response.json()
    assert (page["limit"], page["offset"], page["next_offset"]) == (20, 0, None)
    items = page["items"]
    assert [item["name"] for item in items] == ["At origin", "Closest", "Second"]
    assert [item["distance_m"] for item in items] == pytest.approx(
        [0, 1113.1949, 2226.3898], abs=0.001
    )
    assert items[1]["latitude"] == 0
    assert items[1]["longitude"] == pytest.approx(10.01)
    assert items[1]["google_place_id"] == "LinkedPlaceOnly"


@pytest.mark.anyio
async def test_radius_is_inclusive(nearby_client: AsyncClient, engine: Engine) -> None:
    center_id, boundary_id = add_cafes(
        engine, cafe("At origin", 10), cafe("At boundary", 10.01)
    )
    center = aliased(Cafe)
    with engine.connect() as connection:
        radius = connection.execute(
            select(func.ST_Distance(Cafe.location, center.location, True))
            .select_from(Cafe)
            .join(center, center.id == center_id)
            .where(Cafe.id == boundary_id)
        ).scalar_one()

    at_boundary = await nearby_client.get(URL, params=ORIGIN | {"radius": radius})
    below_boundary = await nearby_client.get(
        URL, params=ORIGIN | {"radius": radius - 0.0000001}
    )
    assert at_boundary.status_code == below_boundary.status_code == 200
    assert [item["id"] for item in at_boundary.json()["items"]] == [
        str(center_id),
        str(boundary_id),
    ]
    assert [item["id"] for item in below_boundary.json()["items"]] == [str(center_id)]


@pytest.mark.anyio
async def test_nearby_paginates_with_uuid_tie_break_and_empty_tail(
    nearby_client: AsyncClient, engine: Engine
) -> None:
    far, *same_distance = add_cafes(
        engine,
        cafe("Far", 10.02),
        cafe("One", 10.01),
        cafe("Two", 10.01),
        cafe("Three", 10.01),
    )
    expected = [str(cafe_id) for cafe_id in sorted(same_distance) + [far]]

    first = await nearby_client.get(URL, params=ORIGIN | {"limit": 2})
    assert first.status_code == 200
    assert first.json()["next_offset"] == 2
    assert [item["id"] for item in first.json()["items"]] == expected[:2]

    second = await nearby_client.get(URL, params=ORIGIN | {"limit": 2, "offset": 2})
    assert second.status_code == 200
    assert second.json()["next_offset"] is None
    assert [item["id"] for item in second.json()["items"]] == expected[2:]

    empty = await nearby_client.get(URL, params=ORIGIN | {"limit": 2, "offset": 4})
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "limit": 2, "offset": 4, "next_offset": None}


@pytest.mark.anyio
async def test_empty_catalogue_and_route_rate_limit(
    nearby_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.nearby_cafes.REQUESTS_PER_WINDOW", 1)
    first = await nearby_client.get(URL, params=ORIGIN)
    assert first.status_code == 200
    assert first.json() == {"items": [], "limit": 20, "offset": 0, "next_offset": None}
    second = await nearby_client.get(URL, params=ORIGIN)
    assert second.status_code == 429
    assert 1 <= int(second.headers["Retry-After"]) <= 60
    monkeypatch.setattr("app.services.nearby_cafes.monotonic", lambda: monotonic() + 61)
    assert (await nearby_client.get(URL, params=ORIGIN)).status_code == 200


def test_nearby_repository_uses_one_bound_query_with_gist_eligible_filter(
    migrated_database: DatabaseSettings, engine: Engine
) -> None:
    add_cafes(engine, cafe("Closest", 10.01))
    executed: list[tuple[str, dict[str, object]]] = []

    def record_select(
        conn: Connection,
        cursor: object,
        statement: str,
        parameters: dict[str, object],
        context: object,
        executemany: bool,
    ) -> None:
        if statement.lstrip().startswith("SELECT"):
            executed.append((statement, parameters))

    with engine.begin() as connection:
        # A small fixture normally favors a sequential scan. Prove index eligibility.
        connection.exec_driver_sql("SET LOCAL enable_seqscan = off")
        event.listen(connection, "before_cursor_execute", record_select)
        try:
            with Session(connection) as session:
                rows = CafeRepository(session).find_nearby(
                    NearbyCafeQuery(lat=0, lng=10, radius=2500, limit=1)
                )
        finally:
            event.remove(connection, "before_cursor_execute", record_select)

        assert len(rows) == 1
        [(statement, parameters)] = executed
        assert "ST_DWithin" in statement and "ST_Distance" in statement
        assert {10, 2500.000001}.issubset(parameters.values())
        plan = connection.exec_driver_sql(
            "EXPLAIN (COSTS OFF) " + statement, parameters
        ).scalars()
        assert any("ix_cafes_location" in line for line in plan)
