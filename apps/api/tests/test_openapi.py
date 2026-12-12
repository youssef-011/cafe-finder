from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.openapi.models import OpenAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.config import JwtSettings, PlacesSettings, RateLimitSettings
from app.main import create_app
from app.routers.health import HealthResponse
from app.schemas.auth import RefreshRequest, TokenPairResponse
from app.schemas.cafe import CafeDetailResponse, CafeSearchPage, NearbyCafePage
from app.schemas.favorite import FavoritePage
from app.schemas.review import ReviewPage, ReviewResponse, ReviewWrite
from app.schemas.user import (
    ErrorResponse,
    UserCredentials,
    UserRegistration,
    UserResponse,
)

Operation = tuple[str, str]
CATALOGUE = {422, 429, 503}
SESSION = {401, 429, 503}
FAVORITES = SESSION | {422}
REVIEWS = CATALOGUE | {404}

# Expected public contract independent of the router documentation metadata.
OPERATIONS: dict[Operation, tuple[int, type[BaseModel] | None, set[int]]] = {
    ("get", "/ready"): (200, HealthResponse, {503}),
    ("get", "/health"): (200, HealthResponse, set()),
    ("post", "/users/register"): (201, UserResponse, CATALOGUE | {409}),
    ("post", "/auth/login"): (200, TokenPairResponse, SESSION | {422}),
    ("post", "/auth/refresh"): (200, TokenPairResponse, SESSION | {422}),
    ("post", "/auth/logout"): (204, None, SESSION | {422}),
    ("get", "/me"): (200, UserResponse, SESSION),
    ("get", "/cafes/nearby"): (200, NearbyCafePage, CATALOGUE),
    ("get", "/cafes/search"): (200, CafeSearchPage, CATALOGUE),
    ("get", "/cafes/{id}"): (200, CafeDetailResponse, CATALOGUE | {404}),
    ("get", "/favorites"): (200, FavoritePage, FAVORITES),
    ("put", "/favorites/{cafe_id}"): (204, None, FAVORITES | {404}),
    ("delete", "/favorites/{cafe_id}"): (204, None, FAVORITES | {404}),
    ("post", "/cafes/{cafe_id}/reviews"): (201, ReviewResponse, REVIEWS | {401, 409}),
    ("get", "/cafes/{cafe_id}/reviews"): (200, ReviewPage, REVIEWS),
    ("get", "/cafes/{cafe_id}/reviews/mine"): (200, ReviewResponse, REVIEWS | {401}),
    ("get", "/cafes/{cafe_id}/reviews/{review_id}"): (200, ReviewResponse, REVIEWS),
    ("put", "/cafes/{cafe_id}/reviews/{review_id}"): (
        200,
        ReviewResponse,
        REVIEWS | {401},
    ),
    ("delete", "/cafes/{cafe_id}/reviews/{review_id}"): (204, None, REVIEWS | {401}),
}
PROTECTED = {
    ("get", "/cafes/{cafe_id}/reviews/mine"),
    ("get", "/me"),
    ("get", "/favorites"),
    ("put", "/favorites/{cafe_id}"),
    ("delete", "/favorites/{cafe_id}"),
    ("post", "/cafes/{cafe_id}/reviews"),
    ("put", "/cafes/{cafe_id}/reviews/{review_id}"),
    ("delete", "/cafes/{cafe_id}/reviews/{review_id}"),
}
BODIES: dict[Operation, type[BaseModel]] = {
    ("post", "/users/register"): UserRegistration,
    ("post", "/auth/login"): UserCredentials,
    ("post", "/auth/refresh"): RefreshRequest,
    ("post", "/auth/logout"): RefreshRequest,
    ("post", "/cafes/{cafe_id}/reviews"): ReviewWrite,
    ("put", "/cafes/{cafe_id}/reviews/{review_id}"): ReviewWrite,
}
JSON = "application/json"


@pytest.fixture
def app() -> FastAPI:
    return create_app(
        jwt_settings=JwtSettings(_env_file=None),
        places_settings=PlacesSettings(_env_file=None),
        rate_settings=RateLimitSettings(_env_file=None),
    )


def test_openapi_operations_and_bearer_requirements(app: FastAPI) -> None:
    document = app.openapi()
    parsed = OpenAPI.model_validate(document)
    assert parsed.openapi == "3.1.0"
    tags = {tag["name"] for tag in document["tags"]}
    paths = document["paths"]
    assert {(method, path) for path, ops in paths.items() for method in ops} == set(
        OPERATIONS
    )
    assert "HTTPValidationError" not in document["components"]["schemas"]
    scheme = document["components"]["securitySchemes"]["HTTPBearer"]
    assert (scheme["type"], scheme["scheme"], scheme["bearerFormat"]) == (
        "http",
        "bearer",
        "JWT",
    )
    operation_ids = set()
    for method, path in OPERATIONS:
        operation = paths[path][method]
        assert operation["summary"] and operation["description"]
        assert len(operation["tags"]) == 1 and set(operation["tags"]) <= tags
        assert operation["operationId"] not in operation_ids
        operation_ids.add(operation["operationId"])
        if (method, path) in PROTECTED:
            assert operation["security"] == [{"HTTPBearer": []}]
        else:
            assert not operation.get("security")
        for parameter in operation.get("parameters", []):
            assert parameter["description"] and parameter["schema"]["examples"]
            if parameter["in"] == "path":
                assert parameter["required"] and parameter["schema"]["format"] == "uuid"

    nearby = {p["name"]: p for p in paths["/cafes/nearby"]["get"]["parameters"]}
    assert {name for name, p in nearby.items() if p["required"]} == {
        "lat",
        "lng",
        "radius",
    }
    assert nearby["radius"]["schema"]["maximum"] == 50_000
    assert nearby["limit"]["schema"]["maximum"] == 100
    assert nearby["offset"]["schema"]["maximum"] == 10_000


def test_openapi_status_schemas_and_examples(app: FastAPI) -> None:
    paths = app.openapi()["paths"]
    for (method, path), (status, model, expected_errors) in OPERATIONS.items():
        operation = paths[path][method]
        responses = operation["responses"]
        assert {int(code) for code in responses} == expected_errors | {status, 500}
        success = responses[str(status)]
        if model is None:
            assert "content" not in success
        else:
            media = success["content"][JSON]
            assert media["schema"]["$ref"].endswith("/" + model.__name__)
            examples = (
                [example["value"] for example in media["examples"].values()]
                if "examples" in media
                else [media["example"]]
            )
            for value in examples:
                example = model.model_validate(value)
                assert example.model_dump(mode="json", by_alias=True) == value

        body = BODIES.get((method, path))
        if body is None:
            assert "requestBody" not in operation
        else:
            payload = operation["requestBody"]["content"][JSON]
            assert operation["requestBody"]["required"]
            assert payload["schema"]["$ref"].endswith("/" + body.__name__)
            body.model_validate(payload["examples"]["example"]["value"])

        for code in expected_errors | {500}:
            media = responses[str(code)]["content"][JSON]
            assert media["schema"]["$ref"] == "#/components/schemas/ErrorResponse"
            values = (
                [example["value"] for example in media["examples"].values()]
                if code == 503
                else [media["example"]]
            )
            for value in values:
                assert ErrorResponse.model_validate(value).model_dump() == value
            if code == 503:
                assert {"detail": "Request protection is unavailable."} in values
        if 429 in expected_errors:
            assert (
                responses["429"]["headers"]["Retry-After"]["schema"]["type"]
                == "integer"
            )
        if 401 in expected_errors:
            assert "WWW-Authenticate" in responses["401"]["headers"]


@pytest.mark.anyio
async def test_documentation_pages_expose_the_validated_schema(app: FastAPI) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        spec = await client.get("/openapi.json")
        assert spec.status_code == 200 and spec.json() == app.openapi()
        for path, marker in (("/docs", "SwaggerUIBundle"), ("/redoc", "<redoc")):
            response = await client.get(path)
            assert response.status_code == 200
            assert "text/html" in response.headers["content-type"]
            assert "/openapi.json" in response.text and marker in response.text


@pytest.mark.anyio
async def test_validation_error_matches_documented_example(app: FastAPI) -> None:
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        invalid = await client.get("/cafes/nearby", params={"lat": "invalid"})
    documented: dict[str, Any] = app.openapi()["paths"]["/cafes/nearby"]["get"][
        "responses"
    ]
    assert invalid.status_code == 422
    assert invalid.json() == documented["422"]["content"][JSON]["example"]


@pytest.mark.anyio
async def test_body_limit_and_dependency_readiness(app: FastAPI) -> None:
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client,
    ):
        assert (
            await client.post("/auth/login", content=b"a" * 16385)
        ).status_code == 413
        assert (await client.get("/ready")).status_code == 503
        assert (await client.get("/health")).status_code == 200
