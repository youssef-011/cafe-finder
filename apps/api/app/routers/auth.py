from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.routers.validation import RedactedValidationRoute
from app.schemas.auth import AccessTokenResponse, RefreshRequest, TokenPairResponse
from app.schemas.user import ErrorResponse, UserCredentials, UserResponse
from app.services.authentication import AuthenticationService, AuthenticationUnavailable
from app.services.tokens import InvalidAuthentication

router = APIRouter(tags=["authentication"], route_class=RedactedValidationRoute)
bearer = HTTPBearer(auto_error=False)


def get_authentication_service(request: Request) -> AuthenticationService:
    service = cast(AuthenticationService | None, request.app.state.authentication)
    if service is None:
        raise AuthenticationUnavailable
    return service


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UserResponse:
    if credentials is None:
        raise InvalidAuthentication
    return get_authentication_service(request).current_user(credentials.credentials)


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
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def login(
    credentials: UserCredentials,
    response: Response,
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
) -> TokenPairResponse:
    response.headers["Cache-Control"] = "no-store"
    return service.login(credentials)


@router.post(
    "/auth/refresh",
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def refresh(
    body: RefreshRequest,
    response: Response,
    service: Annotated[AuthenticationService, Depends(get_authentication_service)],
) -> AccessTokenResponse:
    response.headers["Cache-Control"] = "no-store"
    return service.refresh(body.refresh_token.get_secret_value())


@router.get(
    "/me", responses={401: {"model": ErrorResponse}, 503: {"model": ErrorResponse}}
)
def me(user: Annotated[UserResponse, Depends(get_current_user)]) -> UserResponse:
    return user
