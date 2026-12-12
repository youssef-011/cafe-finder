from typing import Annotated, cast

from fastapi import APIRouter, Body, Depends, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool

from app.openapi import (
    ACCESS_EXAMPLE,
    CREDENTIALS_EXAMPLE,
    INVALID_AUTH,
    NO_STORE_HEADER,
    RATE_LIMITED,
    REFRESH_EXAMPLE,
    USER_EXAMPLE,
    error_doc,
    json_example,
    unavailable,
)
from app.routers.protection import get_rate_limiter, limit_client
from app.routers.validation import RedactedValidationRoute
from app.schemas.auth import RefreshRequest, TokenPairResponse
from app.schemas.user import ErrorResponse, UserCredentials, UserResponse
from app.services.authentication import AuthenticationService, AuthenticationUnavailable
from app.services.tokens import InvalidAuthentication

router = APIRouter(tags=["authentication"], route_class=RedactedValidationRoute)
bearer = HTTPBearer(
    auto_error=False,
    bearerFormat="JWT",
    description="Access JWT from POST /auth/login or POST /auth/refresh.",
)
AUTH_VALIDATION = error_doc(
    "The JSON body is missing or invalid.",
    RedactedValidationRoute.validation_message,
)
AUTH_UNAVAILABLE = unavailable("Authentication is unavailable.")


def get_authentication_service(request: Request) -> AuthenticationService:
    service = cast(AuthenticationService | None, request.app.state.authentication)
    if service is None:
        raise AuthenticationUnavailable
    return service


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    _admitted: Annotated[None, Depends(limit_client("session"))],
) -> UserResponse:
    if credentials is None:
        raise InvalidAuthentication
    return await run_in_threadpool(
        get_authentication_service(request).current_user, credentials.credentials
    )


async def get_current_writer(
    request: Request, user: Annotated[UserResponse, Depends(get_current_user)]
) -> UserResponse:
    await get_rate_limiter(request).check("write", str(user.id))
    return user


async def invalid_authentication_handler(
    _: Request, _exception: Exception
) -> JSONResponse:
    error = ErrorResponse(detail="Invalid authentication credentials.")
    return JSONResponse(
        status_code=401,
        content=error.model_dump(),
        headers={"WWW-Authenticate": "Bearer"},
    )


async def unavailable_authentication_handler(
    _: Request, _exception: Exception
) -> JSONResponse:
    error = ErrorResponse(detail="Authentication is unavailable.")
    return JSONResponse(status_code=503, content=error.model_dump())


@router.post(
    "/auth/login",
    summary="Sign in and issue tokens",
    description=(
        "Use the registered email and password to obtain an access JWT and a refresh JWT. "
        "An unknown email and an incorrect password produce the same error."
    ),
    dependencies=[Depends(limit_client("login"))],
    responses={
        200: {
            **json_example(
                "Access and refresh tokens.", ACCESS_EXAMPLE | REFRESH_EXAMPLE
            ),
            "headers": NO_STORE_HEADER,
        },
        401: INVALID_AUTH,
        422: AUTH_VALIDATION,
        429: RATE_LIMITED,
        503: AUTH_UNAVAILABLE,
    },
)
def login(
    credentials: Annotated[UserCredentials, Body(openapi_examples=CREDENTIALS_EXAMPLE)],
    response: Response,
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
) -> TokenPairResponse:
    response.headers["Cache-Control"] = "no-store"
    return service.login(credentials)


@router.post(
    "/auth/refresh",
    summary="Issue a new access token",
    description=(
        "Rotate a valid refresh JWT and replace both credentials. "
        "Reuse revokes this login session. The refresh deadline stays fixed."
    ),
    dependencies=[Depends(limit_client("refresh"))],
    responses={
        200: {
            **json_example("Replacement tokens.", ACCESS_EXAMPLE | REFRESH_EXAMPLE),
            "headers": NO_STORE_HEADER,
        },
        401: INVALID_AUTH,
        422: AUTH_VALIDATION,
        429: RATE_LIMITED,
        503: AUTH_UNAVAILABLE,
    },
)
def refresh(
    body: Annotated[
        RefreshRequest, Body(openapi_examples={"example": {"value": REFRESH_EXAMPLE}})
    ],
    response: Response,
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
) -> TokenPairResponse:
    response.headers["Cache-Control"] = "no-store"
    return service.refresh(body.refresh_token.get_secret_value())


@router.post(
    "/auth/logout",
    status_code=204,
    summary="Revoke the refresh session",
    description="Revoke this login across workers. Existing access tokens expire at their original deadline.",
    dependencies=[Depends(limit_client("refresh"))],
    responses={
        401: INVALID_AUTH,
        422: AUTH_VALIDATION,
        429: RATE_LIMITED,
        503: AUTH_UNAVAILABLE,
    },
)
def logout(
    body: Annotated[
        RefreshRequest, Body(openapi_examples={"example": {"value": REFRESH_EXAMPLE}})
    ],
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
) -> Response:
    service.logout(body.refresh_token.get_secret_value())
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get(
    "/me",
    summary="Read the current account",
    description="Resolve the access token's subject and return the current account profile.",
    responses={
        200: json_example("The authenticated user's profile.", USER_EXAMPLE),
        401: INVALID_AUTH,
        429: RATE_LIMITED,
        503: AUTH_UNAVAILABLE,
    },
)
def me(user: Annotated[UserResponse, Depends(get_current_user)]) -> UserResponse:
    return user
