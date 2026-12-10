from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, event
from sqlalchemy.orm import Session

from app.clients.google_places import GooglePlacesClient, open_google_places
from app.config import JwtSettings, PlacesSettings
from app.db import DatabaseSettings, create_session_factory
from app.main import create_app
from app.repositories.cafes import CafeRepository
from app.schemas.cafe import CafeCreate, CafeSearchQuery

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


class GoogleStub:
    def __init__(self) -> None:
        self.calls: list[httpx.Request] = []
        self.status = 200

    def respond(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        return httpx.Response(
            self.status,
            json={
                "id": "GoogleId",
                "displayName": {"text": "Live Google name", "languageCode": "en"},
                "formattedAddress": "Live Google address",
                "attributions": [
                    {
                        "provider": "Provider example",
                        "providerUri": "https://example.com/source",
                    }
                ],
            },
        )


@pytest.fixture
def google() -> GoogleStub:
    return GoogleStub()


@pytest.fixture
def google_enabled() -> bool:
    return True


@pytest.fixture
async def client(
    migrated_database: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
    google: GoogleStub,
    google_enabled: bool,
) -> AsyncIterator[AsyncClient]:
    @asynccontextmanager
    async def mocked_places(
        settings: PlacesSettings,
    ) -> AsyncIterator[GooglePlacesClient | None]:
        async with open_google_places(
            settings, transport=httpx.MockTransport(google.respond)
        ) as client:
            yield client

    monkeypatch.setattr("app.main.open_google_places", mocked_places)
    settings = PlacesSettings(
        _env_file=None,
        api_key=SecretStr("synthetic-key") if google_enabled else None,
        redis_url=None,
        max_attempts=1,
    )
    app = create_app(migrated_database, JwtSettings(_env_file=None), settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        yield client


def cafe(
    name: str,
    *,
    tags: list[str] | None = None,
    rating: float | None = None,
    price_level: int | None = None,
    place_id: str | None = None,
) -> CafeCreate:
    return CafeCreate(
        name=name,
        address="Catalogue address",
        latitude=30.05,
        longitude=31.24,
        tags=tags or [],
        rating=rating,
        price_level=price_level,
        google_place_id=place_id,
    )


def add_cafes(engine: Engine, *records: CafeCreate) -> list[UUID]:
    with create_session_factory(engine).begin() as session:
        repository = CafeRepository(session)
        return [repository.add(record).id for record in records]


async def test_details_preserve_local_record_and_only_enrich_on_request(
    client: AsyncClient, engine: Engine, google: GoogleStub
) -> None:
    [cafe_id] = add_cafes(engine, cafe("Catalogue Cafe", place_id="GoogleId"))
    path = f"/cafes/{cafe_id}"
    basic = await client.get(path)
    assert basic.status_code == 200
    assert basic.json()["cafe"]["name"] == "Catalogue Cafe"
    assert basic.json()["cafe"]["latitude"] == pytest.approx(30.05)
    assert basic.json()["cafe"]["longitude"] == pytest.approx(31.24)
    assert (
        basic.json()["google_status"] == "not_requested"
        and basic.json()["google"] is None
    )
    assert google.calls == []

    enriched = await client.get(path, params={"include_google": "true"})
    assert enriched.status_code == 200
    assert enriched.headers["Cache-Control"] == "no-store"
    body = enriched.json()
    assert body["cafe"] == basic.json()["cafe"]
    assert body["google_status"] == "available"
    assert body["google"]["displayName"]["text"] == "Live Google name"
    assert body["google"]["attributions"] == [
        {"provider": "Provider example", "providerUri": "https://example.com/source"}
    ]
    [request] = google.calls
    assert request.url.path == "/v1/places/GoogleId"
    assert "attributions" in request.headers["x-goog-fieldmask"]
    assert (await client.get(path)).json() == basic.json()


async def test_missing_or_unlinked_cafe_avoids_google(
    client: AsyncClient, engine: Engine, google: GoogleStub
) -> None:
    response = await client.get(f"/cafes/{uuid4()}", params={"include_google": "true"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Cafe not found."}
    [cafe_id] = add_cafes(engine, cafe("Unlinked cafe"))
    response = await client.get(f"/cafes/{cafe_id}", params={"include_google": "true"})
    assert response.status_code == 200
    assert response.json()["google_status"] == "not_linked"
    assert google.calls == []


@pytest.mark.parametrize("google_enabled", [False])
async def test_details_survive_missing_places_key(
    client: AsyncClient, engine: Engine, google: GoogleStub
) -> None:
    [cafe_id] = add_cafes(engine, cafe("Catalogue Cafe", place_id="GoogleId"))
    response = await client.get(f"/cafes/{cafe_id}", params={"include_google": "true"})
    assert response.status_code == 200
    assert (
        response.json()["google_status"] == "not_configured"
        and response.json()["google"] is None
    )
    assert google.calls == []


@pytest.mark.parametrize("status", [403, 404, 503])
async def test_details_survive_upstream_errors(
    client: AsyncClient, engine: Engine, google: GoogleStub, status: int
) -> None:
    [cafe_id] = add_cafes(engine, cafe("Catalogue Cafe", place_id="GoogleId"))
    google.status = status
    response = await client.get(f"/cafes/{cafe_id}", params={"include_google": "true"})
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert (
        response.json()["google_status"] == "unavailable"
        and response.json()["google"] is None
    )
    assert response.json()["cafe"]["name"] == "Catalogue Cafe"
    assert len(google.calls) == 1


async def test_search_matches_names_and_exact_tags_case_insensitively(
    client: AsyncClient, engine: Engine, google: GoogleStub
) -> None:
    add_cafes(
        engine,
        cafe("Mocha High", tags=["WiFi"], rating=4.5, price_level=2),
        cafe("Mocha Low", tags=["wifi"], rating=3, price_level=2),
        cafe("Mocha Premium", tags=["wifi"], rating=4.5, price_level=4),
        cafe("Mocha Without Tag", tags=["wifi-outdoor"], rating=5, price_level=2),
        cafe("Cafe Mocha", tags=["WiFi"], rating=5, price_level=2),
    )
    names = await client.get("/cafes/search", params={"q": "  mOcHA  "})
    assert names.status_code == 200
    assert [item["name"] for item in names.json()["items"]] == [
        "Mocha High",
        "Mocha Low",
        "Mocha Premium",
        "Mocha Without Tag",
    ]
    tags = await client.get("/cafes/search", params={"tag": "WIFI"})
    assert [item["name"] for item in tags.json()["items"]] == [
        "Cafe Mocha",
        "Mocha High",
        "Mocha Low",
        "Mocha Premium",
    ]
    combined = await client.get(
        "/cafes/search",
        params={"q": "MOCHA", "tag": "wifi", "min_rating": 4, "price_level": 2},
    )
    assert [item["name"] for item in combined.json()["items"]] == ["Mocha High"]
    assert google.calls == []


async def test_search_sort_pagination_and_empty_results(
    client: AsyncClient, engine: Engine
) -> None:
    first_tie, second_tie, unrated, top = add_cafes(
        engine,
        cafe("Cafe same", rating=3),
        cafe("CAFE SAME", rating=3),
        cafe("Cafe Unrated"),
        cafe("Cafe Top", rating=5),
    )
    expected = [
        str(top),
        *(str(item) for item in sorted([first_tie, second_tie])),
        str(unrated),
    ]
    first = await client.get(
        "/cafes/search", params={"q": "ca", "sort": "rating", "limit": 2}
    )
    assert first.json()["next_offset"] == 2
    assert [item["id"] for item in first.json()["items"]] == expected[:2]
    second = await client.get(
        "/cafes/search", params={"q": "ca", "sort": "rating", "limit": 2, "offset": 2}
    )
    assert second.json()["next_offset"] is None
    assert [item["id"] for item in second.json()["items"]] == expected[2:]
    empty = await client.get("/cafes/search", params={"q": "nothing"})
    assert empty.status_code == 200
    assert empty.json() == {"items": [], "offset": 0, "limit": 20, "next_offset": None}


async def test_search_treats_sql_metacharacters_as_input(
    client: AsyncClient, engine: Engine
) -> None:
    add_cafes(engine, cafe("50%_/Cafe", tags=["%_"]), cafe("50AB/Cafe", tags=["wifi"]))
    literal = await client.get("/cafes/search", params={"q": "50%_/", "tag": "%_"})
    assert literal.status_code == 200
    assert [item["name"] for item in literal.json()["items"]] == ["50%_/Cafe"]
    for params in ({"q": "%' OR 1=1 --"}, {"tag": "wifi') OR 1=1 --"}):
        response = await client.get("/cafes/search", params=params)
        assert response.status_code == 200 and response.json()["items"] == []


@pytest.mark.parametrize(
    ("query", "index"),
    [
        (CafeSearchQuery(q="test"), "ix_cafes_name_prefix"),
        (CafeSearchQuery(tag="WiFi"), "ix_cafes_search_tags"),
    ],
)
def test_search_indexes_are_eligible(
    migrated_database: DatabaseSettings,
    engine: Engine,
    query: CafeSearchQuery,
    index: str,
) -> None:
    add_cafes(engine, cafe("Test Cafe", tags=["WiFi"]))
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
        connection.exec_driver_sql("SET LOCAL enable_seqscan = off")
        event.listen(connection, "before_cursor_execute", record_select)
        try:
            with Session(connection) as session:
                assert len(CafeRepository(session).search(query)) == 1
        finally:
            event.remove(connection, "before_cursor_execute", record_select)
        [(statement, parameters)] = executed
        pattern = query.q + "%" if query.q is not None else query.tag
        assert pattern in parameters.values()
        plan = connection.exec_driver_sql(
            "EXPLAIN (COSTS OFF) " + statement, parameters
        ).scalars()
        assert any(index in line for line in plan)
