from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.cafe import CafeCreate, CafeResponse

CAFE = {"name": "Test cafe", "address": "Test address", "latitude": 30, "longitude": 31}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("latitude", -90.0001),
        ("latitude", 90.0001),
        ("longitude", -180.0001),
        ("longitude", 180.0001),
        ("latitude", float("nan")),
        ("longitude", float("inf")),
        ("latitude", True),
        ("name", "   "),
        ("address", "\t"),
        ("rating", 5.01),
        ("price_level", -1),
        ("tags", [" "]),
        ("google_place_id", ""),
        ("google_place_id", " padded"),
    ],
)
def test_cafe_schema_rejects_invalid_fields(field: str, value: object) -> None:
    with pytest.raises(ValidationError) as error:
        CafeCreate.model_validate(CAFE | {field: value})
    assert error.value.errors()[0]["loc"][0] == field


@pytest.mark.parametrize(("latitude", "longitude"), [(-90, -180), (90, 180)])
def test_cafe_schema_accepts_coordinate_boundaries(
    latitude: int, longitude: int
) -> None:
    cafe = CafeCreate.model_validate(
        CAFE | {"latitude": latitude, "longitude": longitude}
    )
    assert (cafe.latitude, cafe.longitude) == (latitude, longitude)
    assert cafe.tags == []
    assert (
        cafe.rating is None
        and cafe.price_level is None
        and cafe.google_place_id is None
    )


def test_cafe_response_uses_named_coordinates() -> None:
    cafe_id = uuid4()
    response = CafeResponse.model_validate(CAFE | {"id": cafe_id, "tags": [" wifi "]})
    assert response.model_dump(mode="json") == {
        "id": str(cafe_id),
        **CAFE,
        "rating": None,
        "price_level": None,
        "tags": ["wifi"],
        "google_place_id": None,
    }
