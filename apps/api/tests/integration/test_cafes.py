import pytest
from alembic import command
from alembic.config import Config
from geoalchemy2 import WKTElement
from psycopg import errors
from sqlalchemy import Engine, insert, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.db import DatabaseSettings, create_session_factory
from app.models.cafe import Cafe
from app.repositories.cafes import CafeRepository
from app.schemas.cafe import CafeCreate, CafeResponse

pytestmark = pytest.mark.integration


def test_cafe_migration_round_trip(migrations: Config, engine: Engine) -> None:
    command.upgrade(migrations, "0002_create_users")
    assert inspect(engine).has_table("users")
    assert not inspect(engine).has_table("cafes")

    command.upgrade(migrations, "head")
    command.check(migrations)
    with engine.connect() as connection:
        index_ddl = connection.scalar(
            text("""
            SELECT indexdef FROM pg_indexes
            WHERE schemaname = 'public' AND tablename = 'cafes'
              AND indexname = 'ix_cafes_location'
        """)
        )
        assert index_ddl is not None and "USING gist (location)" in index_ddl

    command.downgrade(migrations, "0002_create_users")
    assert not inspect(engine).has_table("cafes")
    assert inspect(engine).has_table("users")
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT PostGIS_Version()"))

    command.upgrade(migrations, "head")
    command.check(migrations)
    assert inspect(engine).has_table("cafes")


def test_cafe_persists_with_longitude_as_x_and_latitude_as_y(
    migrated_database: DatabaseSettings, engine: Engine
) -> None:
    cafe = CafeCreate(
        name="Cairo test cafe",
        address="Test address, Cairo",
        latitude=30.0444,
        longitude=31.2357,
        rating=4.5,
        price_level=2,
        tags=["wifi", "outdoor"],
        google_place_id="OpaqueTestPlace_1",
    )
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        cafe_id = CafeRepository(session).add(cafe).id

    with sessions() as session:
        stored = session.scalars(select(Cafe).where(Cafe.id == cafe_id)).one()
        assert stored.location.srid == 4326
        coords = (
            session.execute(
                text("""
            SELECT ST_SRID(location::geometry) AS srid,
                   ST_X(location::geometry) AS longitude,
                   ST_Y(location::geometry) AS latitude
            FROM cafes WHERE id = :cafe_id
        """),
                {"cafe_id": cafe_id},
            )
            .mappings()
            .one()
        )
        response = CafeResponse(
            id=stored.id,
            name=stored.name,
            address=stored.address,
            latitude=coords["latitude"],
            longitude=coords["longitude"],
            rating=stored.rating,
            price_level=stored.price_level,
            tags=stored.tags,
            google_place_id=stored.google_place_id,
        )

    assert coords["srid"] == 4326
    assert response.longitude == pytest.approx(cafe.longitude)
    assert response.latitude == pytest.approx(cafe.latitude)
    assert response.model_dump(
        exclude={"id", "longitude", "latitude"}
    ) == cafe.model_dump(exclude={"longitude", "latitude"})


def test_geography_distance_and_radius_use_meters(
    migrated_database: DatabaseSettings, engine: Engine
) -> None:
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        cafe_id = (
            CafeRepository(session)
            .add(
                CafeCreate(
                    name="Equator test cafe",
                    address="Synthetic test address",
                    latitude=0,
                    longitude=1,
                )
            )
            .id
        )

    with engine.connect() as connection:
        result = (
            connection.execute(
                text("""
            SELECT ST_Distance(location, origin) AS distance_m,
                   ST_DWithin(location, origin, 111000) AS inside_111km,
                   ST_DWithin(location, origin, 112000) AS inside_112km
            FROM cafes CROSS JOIN (SELECT ST_GeogFromText('SRID=4326;POINT(0 0)') AS origin) point
            WHERE id = :cafe_id
        """),
                {"cafe_id": cafe_id},
            )
            .mappings()
            .one()
        )

    assert result["distance_m"] == pytest.approx(111_319.49, abs=0.2)
    assert result["inside_111km"] is False
    assert result["inside_112km"] is True


def test_cafe_database_constraints(
    migrated_database: DatabaseSettings, engine: Engine
) -> None:
    values = {
        "name": "Test cafe",
        "address": "Test address",
        "location": WKTElement("POINT(31 30)", srid=4326),
    }
    sessions = create_session_factory(engine)
    for changes, constraint in (
        ({"name": "  \t"}, "ck_cafes_name_not_blank"),
        ({"address": ""}, "ck_cafes_address_not_blank"),
        (
            {"location": WKTElement("POINT EMPTY", srid=4326)},
            "ck_cafes_location_not_empty",
        ),
        ({"rating": 5.01}, "ck_cafes_rating_range"),
        ({"price_level": 5}, "ck_cafes_price_level_range"),
        ({"google_place_id": "  invalid"}, "ck_cafes_google_place_id_nonblank"),
    ):
        with pytest.raises(IntegrityError) as error, sessions.begin() as session:
            session.execute(insert(Cafe).values(values | changes))
        assert isinstance(error.value.orig, errors.CheckViolation)
        assert error.value.orig.diag.constraint_name == constraint

    with pytest.raises(IntegrityError) as error, sessions.begin() as session:
        session.execute(insert(Cafe).values(values | {"location": None}))
    assert isinstance(error.value.orig, errors.NotNullViolation)
    assert error.value.orig.diag.column_name == "location"


def test_place_ids_are_optional_case_sensitive_and_unique(
    migrated_database: DatabaseSettings, engine: Engine
) -> None:
    data = CafeCreate(
        name="Test Cafe", address="Test address", latitude=30, longitude=31
    )
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        repo = CafeRepository(session)
        for place_id in (None, None, "OpaquePlaceId", "opaqueplaceid"):
            repo.add(data.model_copy(update={"google_place_id": place_id}))

    with pytest.raises(IntegrityError) as error, sessions.begin() as session:
        CafeRepository(session).add(
            data.model_copy(update={"google_place_id": "OpaquePlaceId"})
        )
    assert isinstance(error.value.orig, errors.UniqueViolation)
    assert error.value.orig.diag.constraint_name == "uq_cafes_google_place_id"
