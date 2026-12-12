"""OpenAPI metadata and fictional examples shared by the API routers."""

from typing import Annotated
from uuid import UUID

from fastapi import Path

from app.schemas.user import ErrorResponse

TAGS = [
    {
        "name": "health",
        "description": "Service liveness without external dependencies.",
    },
    {"name": "users", "description": "Account registration."},
    {
        "name": "authentication",
        "description": "Issue and refresh JWTs and read the current account.",
    },
    {
        "name": "cafes",
        "description": "Read the independent catalogue and request optional live Google details.",
    },
    {
        "name": "favorites",
        "description": "Manage saved cafes for the authenticated account.",
    },
    {
        "name": "reviews",
        "description": "Read public reviews and manage your own reviews.",
    },
]

DESCRIPTION = """
Discover cafes in the independent catalogue, optionally enrich a linked cafe with live
Google Places details, and manage favorites and reviews.

Use `POST /auth/login` to get an access JWT and a refresh JWT. Send only the access
token as `Authorization: Bearer <access_token>` on protected operations. Send the
refresh token in the JSON body of `POST /auth/refresh` to rotate both tokens. POST /auth/logout revokes the refresh family.
The default access lifetime is 15 minutes and the default refresh lifetime is 7 days.

Protected operations can return `503` when Redis request protection is unavailable.
Quota responses use `429` with `Retry-After` in seconds. API errors use a JSON
object with a string `detail` field.

Default per-client quotas are 5 registrations, 10 logins, 30 refreshes, 120 Bearer
requests, and 60 catalogue or public review reads per minute. Favorite and review
writes also share a per-account quota of 30 per minute. Live Google attempts use
separate quotas of 10 per client per minute and 300 per deployment per hour.
"""

CAFE_ID = "123e4567-e89b-42d3-a456-426614174000"
REVIEW_ID = "2b36e6d1-1b86-46cf-a18f-4735f6e5fe01"
CafeId = Annotated[
    UUID, Path(description="Local catalogue cafe UUID.", examples=[CAFE_ID])
]
ReviewId = Annotated[UUID, Path(description="Review UUID.", examples=[REVIEW_ID])]
CREATED_AT = "2026-12-10T12:00:00Z"
CAFE_EXAMPLE: dict[str, object] = {
    "id": CAFE_ID,
    "name": "Example Cafe",
    "address": "Fictional address · Example Street, Zamalek, Cairo",
    "latitude": 30.0636,
    "longitude": 31.2199,
    "rating": 4.8,
    "price_level": 2,
    "tags": ["wifi", "quiet", "coffee"],
    "google_place_id": "example-place-id",
}
DETAIL_EXAMPLES = {
    "enriched": {
        "summary": "Fictional example of a linked cafe and live details",
        "value": {
            "cafe": CAFE_EXAMPLE,
            "google_status": "available",
            "google": {
                "id": "example-place-id",
                "displayName": {"text": "Provider example cafe", "languageCode": "en"},
                "formattedAddress": "Example address, Cairo",
                "location": {"latitude": 30.0636, "longitude": 31.2199},
                "attributions": [
                    {
                        "provider": "Example provider",
                        "providerUri": "https://example.com/",
                    }
                ],
            },
        },
    },
}
USER_EXAMPLE = {
    "id": "75ae9a87-38bf-4e5b-8026-2d491e003ffa",
    "email": "visitor@example.com",
    "created_at": CREATED_AT,
}
CREDENTIALS_EXAMPLE = {
    "example": {
        "value": {"email": "visitor@example.com", "password": "example-password-only"}
    }
}
ACCESS_EXAMPLE = {"access_token": "<example-access-token>", "token_type": "bearer"}
REFRESH_EXAMPLE = {"refresh_token": "<example-refresh-token>"}
REVIEW_INPUT: dict[str, object] = {
    "rating": 5,
    "comment": "Fictional demo review · Quiet in the afternoon.",
}
REVIEW_EXAMPLE: dict[str, object] = {
    **REVIEW_INPUT,
    "id": REVIEW_ID,
    "cafe_id": CAFE_ID,
    "created_at": CREATED_AT,
    "updated_at": CREATED_AT,
}
PAGE = {"limit": 1, "offset": 0, "next_offset": 1}

NO_STORE_HEADER: dict[str, object] = {
    "Cache-Control": {
        "description": "Do not store this response.",
        "schema": {"type": "string", "enum": ["no-store"]},
    }
}


def json_example(description: str, example: object) -> dict[str, object]:
    return {
        "description": description,
        "content": {"application/json": {"example": example}},
    }


def error_doc(description: str, detail: str) -> dict[str, object]:
    return {"model": ErrorResponse, **json_example(description, {"detail": detail})}


def unavailable(detail: str) -> dict[str, object]:
    return {
        "description": "Request protection is unavailable or the operation could not be served.",
        "model": ErrorResponse,
        "content": {
            "application/json": {
                "examples": {
                    "requestProtection": {
                        "value": {"detail": "Request protection is unavailable."}
                    },
                    "operation": {"value": {"detail": detail}},
                }
            }
        },
        "headers": {
            "Cache-Control": {
                "description": "Set to no-store for request-protection failures.",
                "schema": {"type": "string", "enum": ["no-store"]},
            }
        },
    }


INVALID_AUTH = {
    **error_doc("Invalid credentials or token.", "Invalid authentication credentials."),
    "headers": {"WWW-Authenticate": {"schema": {"type": "string", "enum": ["Bearer"]}}},
}
RATE_LIMITED = {
    **error_doc("A request quota was exhausted.", "Rate limit exceeded."),
    "headers": {
        **NO_STORE_HEADER,
        "Retry-After": {
            "description": "Seconds until the exhausted quota opens again, rounded up.",
            "schema": {"type": "integer", "minimum": 1},
            "example": 12,
        },
    },
}
CAFE_NOT_FOUND = error_doc("No catalogue cafe matches the UUID.", "Cafe not found.")
INTERNAL_ERROR: dict[int | str, dict[str, object]] = {
    500: error_doc("Unexpected server failure.", "Internal server error."),
}
